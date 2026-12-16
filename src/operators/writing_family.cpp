#include "core/app_paths.h"
#include "session/edit_data.h"
#include "core/export_report.h"
#include "core/file_ops.h"
#include "core/model_asset.h"
#include "core/path_text.h"
#include "core/project_value.h"
#include "core/value_doors.h"
#include "eval/vmd_draft.h"
#include "fixtures/dsl/spec_language.h"
#include "io/nanoem_support.h"
#include "io/pmx_file.h"
#include "io/text_encoding.h"
#include "io/vmd_file.h"
#include "operators/operator.h"
#include "operators/answer.h"
#include "operators/bytes_on_disk.h"
#include "operators/door_internal.h"
#include "operators/file_calls.h"
#include "operators/state.h"
#include "operators/values.h"
#include "report/digest.h"
#include "format/project_format.h"
#include "operators/project_file.h"
#include "operators/text_lists.h"
#include "core/text_builder.h"
#include "io/text_spelling.h"

#include <algorithm>
#include <cstddef>
#include <cstdint>
#include <filesystem>
#include <iterator>
#include <string>
#include <system_error>
#include <utility>
#include <vector>

namespace mmdm {
namespace operators {

std::vector<std::string> project_encoding_choices() { return param_values(format::kEncodingNames); }

namespace {

std::string default_spec_dir() { return TextBuilder().literal(executable_dir()).literal("/assets/specs").take(); }

std::string joined_path(const std::string &dir, const std::string &name) {
    if (dir.empty())
        return name;
    const char last = dir[dir.size() - 1];
    TextBuilder path;
    path.literal(dir);
    if (last != '/' && last != '\\')
        path.literal("/");
    return path.literal(name).take();
}

std::vector<std::uint8_t> bytes_of(const std::string &text) {
    return std::vector<std::uint8_t>(text.begin(), text.end());
}

//   One sample takes its name: a file that already holds these bytes is not written again, and a file that holds
//   something else is not written over, because a file on disk is a fact this call does not stomp on.
struct Sample {
    bool ok = true;
    bool written = false;
    std::string why;
};

Sample take_sample_name(const std::string &path, const std::vector<std::uint8_t> &bytes) {
    Sample sample;
    if (file_exists(path)) {
        std::vector<std::uint8_t> on_disk;
        std::string read_error;
        if (!nanoem_support::read_binary_file(path, on_disk, read_error)) {
            sample.ok = false;
            sample.why =
                TextBuilder().literal("the file already on disk cannot be read back:").literal(read_error).take();
            return sample;
        }
        if (on_disk == bytes)
            return sample;
        sample.ok = false;
        sample.why = TextBuilder()
                         .literal("refusing to overwrite: the file on disk is not what this spec writes (on disk ")
                         .integer(static_cast<long long>(on_disk.size()))
                         .literal(" bytes sha256=")
                         .literal(sha256_of_bytes(on_disk))
                         .literal("; this spec ")
                         .integer(static_cast<long long>(bytes.size()))
                         .literal(" bytes sha256=")
                         .literal(sha256_of_bytes(bytes))
                         .literal(")")
                         .take();
        return sample;
    }
    std::string write_error;
    if (!write_bytes(path, bytes, &write_error)) {
        sample.ok = false;
        sample.why = write_error;
        return sample;
    }
    sample.written = true;
    return sample;
}

std::vector<std::string> spec_names(const std::string &dir) {
    std::vector<std::string> names;
    std::error_code error;
    const std::filesystem::path root(from_utf8(dir));
    for (std::filesystem::directory_iterator it(root, error), end; !error && it != end; it.increment(error)) {
        if (!it->is_regular_file(error))
            continue;
        const std::string name = to_utf8(it->path().filename());
        if (name.size() > 5 && name.compare(name.size() - 5, 5, ".spec") == 0)
            names.push_back(name);
    }
    std::sort(names.begin(), names.end());
    return names;
}

void write_output(OperatorData data, const std::string &role, const std::string &path, long long bytes,
                  const std::string &sha256) {
    data.begin_object();
    data.key("role").text(role);
    data.key("path").text(path);
    data.key("bytes").integer(bytes);
    data.key("sha256").text(sha256);
    data.end_object();
}

void write_outputs(OperatorData data, const std::string &role, const std::string &path, long long bytes,
                   const std::string &sha256) {
    data.key("outputs").begin_array();
    write_output(data, role, path, bytes, sha256);
    data.end_array();
}

//   The project document this value writes: every cell comes from the three values, so a save is the value's own
//   statement about itself and never a second copy of what some host remembered.
format::ProjectDocument project_document(const EditData &edit, const session::View &view, const std::string &path) {
    const ProjectValue &project = edit.project();
    format::ProjectDocument doc;
    doc.scene.timeline.start = static_cast<FrameIndex>(edit.start_frame());
    doc.scene.camera_keys = edit.camera_keys().to_a_sequence();
    doc.scene.objects = project.objects();
    doc.scene.physics.gravity = project.gravity();
    doc.scene.physics.preroll = project.preroll();
    doc.viewport = project.viewport();
    const int displayed = display_frame(edit, view);
    doc.viewport.frame = displayed < 0 ? edit.start_frame() : static_cast<FrameIndex>(displayed);
    doc.session = project.session();
    //   A save does not invent models: a value that holds none writes none.
    doc.scene.models.resize(edit.models());
    for (std::size_t index = 0; index < doc.scene.models.size(); index++) {
        const Model *held = edit.model_at(index);
        if (held == nullptr)
            continue;
        format::ProjectModel &written = doc.scene.models[index];
        written.identity = held->model_identity();
        written.motion = motion_a_draft_writes(held->motion());
        const std::string &source = held->record().source_path();
        written.reference = source.empty() ? std::string() : values::project_relative_reference(path, source);
    }
    return doc;
}

std::string unusable_target(const std::string &what, const std::string &path, const std::filesystem::path &parent) {
    return TextBuilder()
        .literal(what)
        .literal(" ")
        .literal(io::quote(path))
        .literal(": the DIRECTORY to write into does not exist:")
        .literal(io::quote(parent.string()))
        .literal(" - create the directory first, then write; this layer does NOT create the directory for you, and"
                 " leaves NO half product behind.")
        .take();
}

std::string target_is_a_directory(const std::string &what, const std::string &path) {
    return TextBuilder()
        .literal(what)
        .literal(" ")
        .literal(io::quote(path))
        .literal(": the target is already a DIRECTORY, so nothing can be written into it - the product path must"
                 " point at a file (this layer does not guess which one you meant).")
        .take();
}

//   A call that wrote nothing refuses in its own words: the answer carries no cell, so there is nothing to hand back.
Answer refused_answer(Answer answer, const TextBuilder &why) {
    answer.refuse(why);
    return answer;
}

Answer refused_answer(Answer answer, const std::string &why) {
    answer.refuse(why);
    return answer;
}

Answer save_the_project(const op::save_project &params, ReportTo<SavedProjectReport> output, const EditData &edit,
                        const session::View &view, const session::EditStack &history, State &state) {
    Answer answer;
    const std::string path{*params.path};
    if (path.empty())
        return refused_answer(answer, TextBuilder().literal("save_project: refusing: this call names no path,"
                                                            " and a project is written to a file - name one"
                                                            " (nothing was written)"));
    const std::filesystem::path target = from_utf8(path);
    std::error_code error;
    const std::filesystem::path parent = target.parent_path();
    if (!parent.empty() && !std::filesystem::is_directory(parent, error))
        return refused_answer(answer, unusable_target("saving project", path, parent));
    if (std::filesystem::is_directory(target, error))
        return refused_answer(answer, target_is_a_directory("saving project", path));
    format::Encoding encoding = format::Encoding::Binary;
    const std::string encoding_name = params.encoding ? std::string{*params.encoding} : std::string();
    if (!encoding_name.empty() && !format::encoding_from_name(encoding_name, &encoding))
        return refused_answer(answer,
                              TextBuilder()
                                  .literal("saving project ")
                                  .literal(io::quote(path))
                                  .literal(": '")
                                  .literal(encoding_name)
                                  .literal("' is not one of the two encodings this build writes (")
                                  .literal(format::encoding_name(format::Encoding::Binary))
                                  .literal(", ")
                                  .literal(format::encoding_name(format::Encoding::Text))
                                  .literal("): an unknown name is refused by name rather than falling back to one -"
                                           " nothing was written"));
    const std::size_t written_model = current_model(edit, view).index;
    format::ProjectDocument doc = project_document(edit, view, path);
    std::vector<std::uint8_t> bytes;
    std::string problem;
    if (!format::write_project(doc, encoding, &bytes, &problem))
        return refused_answer(answer, TextBuilder()
                                          .literal("saving project ")
                                          .literal(io::quote(path))
                                          .literal(" failed:")
                                          .literal(problem)
                                          .literal(" (nothing at all was touched before the write: the project file"
                                                   " is written in one go)"));
    if (!install_bytes(path, bytes, &problem))
        return refused_answer(
            answer,
            TextBuilder().literal("saving project ").literal(io::quote(path)).literal(" failed:").literal(problem));
    state.save_point.identity = edit.identity();
    state.project_path = path;
    const std::string reference =
        written_model < doc.scene.models.size() ? doc.scene.models[written_model].reference : std::string();
    SavedProjectReport report;
    report.path = path;
    report.bytes = static_cast<long long>(bytes.size());
    report.sha256 = sha256_of_bytes(bytes);
    report.instances = static_cast<long long>(doc.scene.models.size());
    report.reference = reference;
    report.camera_keys = static_cast<long long>(doc.scene.camera_keys.size());
    report.undo_depth = static_cast<long long>(history.depth());
    report.undo_cursor = static_cast<long long>(history.cursor());
    output(std::move(report));
    return answer;
}

Answer export_camera_track(const op::export_camera &params, ReportTo<ExportedCameraReport> output, const EditData &edit,
                           const session::View &, const session::EditStack &, State &) {
    Answer answer;
    const std::string path{*params.path};
    if (path.empty())
        return refused_answer(answer, TextBuilder().literal("export camera: refusing: this call names no path,"
                                                            " and a camera track is written to a file - name one"
                                                            " (nothing was written)"));
    const std::vector<CameraKeyframe> track = edit.camera_keys().to_a_sequence();
    if (track.empty())
        return refused_answer(answer, TextBuilder()
                                          .literal("export camera ")
                                          .literal(io::quote(path))
                                          .literal(": this scene holds no camera track at all (0 camera keys), so"
                                                   " there is nothing to write; nothing was written"));
    const std::filesystem::path target = from_utf8(path);
    std::error_code error;
    const std::filesystem::path parent = target.parent_path();
    if (!parent.empty() && !std::filesystem::is_directory(parent, error))
        return refused_answer(answer, unusable_target("export camera", path, parent));
    if (std::filesystem::is_directory(target, error))
        return refused_answer(answer, target_is_a_directory("export camera", path));
    io::VmdFile file;
    file.version = 2;
    file.camera_keys.reserve(track.size());
    file.camera_keys = camera_keys_as_vmd(track);
    std::vector<std::uint8_t> bytes;
    std::vector<std::string> warnings;
    std::string problem;
    if (!io::write_vmd_bytes(file, bytes, &problem, &warnings))
        return refused_answer(answer, TextBuilder()
                                          .literal("export camera ")
                                          .literal(io::quote(path))
                                          .literal(": encoding this scene's camera track into VMD failed:")
                                          .literal(problem)
                                          .literal(" - not one byte was written out."));
    if (!install_bytes(path, bytes, &problem))
        return refused_answer(
            answer, TextBuilder().literal("export camera ").literal(io::quote(path)).literal(": ").literal(problem));
    const std::string sha = sha256_of_bytes(bytes);
    report_export_commit(path, static_cast<long long>(bytes.size()), sha, 0);
    ExportedCameraReport report;
    report.path = path;
    report.bytes = static_cast<long long>(bytes.size());
    report.sha256 = sha;
    report.camera_keys = static_cast<long long>(track.size());
    report.start_frame = static_cast<long long>(track.front().frame);
    report.end_frame = static_cast<long long>(track.back().frame);
    report.instances = static_cast<long long>(edit.models());
    output(std::move(report));
    return answer;
}

Answer generate_fixtures(const op::_generate_fixtures &params, ReportTo<FixturesReport> output, const EditData &,
                         const session::View &, const session::EditStack &, State &) {
    Answer answer;
    const std::string output_dir{*params.output_dir};
    if (output_dir.empty())
        return refused_answer(answer, TextBuilder().literal("_generate_fixtures: refusing: this call names no output"
                                                            " directory, and the samples are written into one - name it"
                                                            " (nothing was written)"));
    std::string spec_dir;
    if (params.spec_dir)
        spec_dir = *params.spec_dir;
    if (spec_dir.empty())
        spec_dir = default_spec_dir();
    if (!directory_exists(spec_dir))
        return refused_answer(
            answer, TextBuilder()
                        .literal("_generate_fixtures: refusing: no spec dir - this call reads the .spec files of ")
                        .literal(spec_dir)
                        .literal(params.spec_dir ? " (the directory this call named)"
                                                 : " (it sits next to the executable when spec_dir is absent)")
                        .literal(", and there is no such directory; nothing was written"));
    std::error_code error;
    std::filesystem::create_directories(from_utf8(output_dir), error);
    if (!directory_exists(output_dir))
        return refused_answer(
            answer,
            TextBuilder()
                .literal("_generate_fixtures: refusing: the output directory ")
                .literal(io::quote(output_dir))
                .literal(" cannot be created")
                .literal(error ? TextBuilder().literal(":").literal(system_error_text(error)).take() : std::string())
                .literal("; nothing was written"));
    const std::vector<std::string> names = spec_names(spec_dir);
    if (names.empty())
        return refused_answer(answer, TextBuilder()
                                          .literal("_generate_fixtures: refusing: no .spec file in ")
                                          .literal(spec_dir)
                                          .literal(" (the directory holds the spec texts, one per fixture);"
                                                   " nothing was written"));
    std::vector<FixtureSpecReport> specs;
    std::vector<std::string> problems;
    for (const std::string &name : names) {
        FixtureSpecReport entry;
        entry.id = name;
        entry.path = joined_path(spec_dir, name);
        fixtures::dsl::SpecFile spec;
        fixtures::dsl::SpecDiagnostic diagnostic;
        if (!fixtures::dsl::parse_spec_file(entry.path, spec, &diagnostic)) {
            entry.ok = false;
            problems.push_back(fixtures::dsl::diagnostic_line(diagnostic));
            specs.push_back(std::move(entry));
            continue;
        }
        entry.id = spec.id;
        const auto write_one = [&](const std::string &suffix, const std::vector<std::uint8_t> &bytes,
                                   const char *role) {
            const std::string path = joined_path(output_dir, TextBuilder().literal(spec.id).literal(suffix).take());
            const Sample sample = take_sample_name(path, bytes);
            if (!sample.ok) {
                entry.ok = false;
                problems.push_back(
                    TextBuilder().literal(spec.id).literal(suffix).literal(": ").literal(sample.why).take());
                return;
            }
            FixtureSampleReport landed;
            landed.role = role;
            landed.path = path;
            landed.bytes = static_cast<long long>(bytes.size());
            landed.sha256 = sha256_of_bytes(bytes);
            landed.written = sample.written;
            entry.samples.push_back(std::move(landed));
        };
        std::vector<std::uint8_t> pmx_bytes;
        std::string pmx_error;
        if (!io::write_pmx_bytes(spec.pmx, pmx_bytes, &pmx_error)) {
            entry.ok = false;
            problems.push_back(TextBuilder().literal(spec.id).literal(".pmx: ").literal(pmx_error).take());
        } else {
            write_one(".pmx", pmx_bytes, "sample-pmx");
        }
        std::vector<std::uint8_t> vmd_bytes;
        std::vector<std::string> warnings;
        std::string vmd_error;
        if (!io::write_vmd_bytes(spec.vmd, vmd_bytes, &vmd_error, &warnings)) {
            entry.ok = false;
            problems.push_back(TextBuilder().literal(spec.id).literal(".vmd: ").literal(vmd_error).take());
        } else {
            write_one(".vmd", vmd_bytes, "sample-vmd");
        }
        specs.push_back(std::move(entry));
    }
    FixturesReport report;
    report.spec_dir = spec_dir;
    report.specs = std::move(specs);
    output(std::move(report));
    answer.ok = problems.empty();
    if (!problems.empty()) {
        TextBuilder why;
        write_joined(why, problems, " | ");
        answer.refuse(why);
    }
    return answer;
}

}

//   What a fixture run wrote: one object per .spec file it read (the samples it produced, and whether it produced all
//   of them) and one object per file it left on disk.
void FixturesReport::write(OperatorData data) const {
    data.key("spec_dir").text(spec_dir);
    data.key("specs").begin_array();
    for (const FixtureSpecReport &spec : data.each(specs)) {
        data.begin_object();
        data.key("id").text(spec.id);
        data.key("path").text(spec.path);
        data.key("ok").truth(spec.ok);
        data.key("samples").begin_array();
        for (const FixtureSampleReport &sample : data.each(spec.samples)) {
            data.begin_object();
            data.key("role").text(sample.role);
            data.key("path").text(sample.path);
            data.key("bytes").integer(sample.bytes);
            data.key("sha256").text(sample.sha256);
            data.key("written").truth(sample.written);
            data.end_object();
        }
        data.end_array();
        data.end_object();
    }
    data.end_array();
    data.key("outputs").begin_array();
    for (const FixtureSpecReport &spec : data.each(specs)) {
        for (const FixtureSampleReport &sample : data.each(spec.samples))
            write_output(data, sample.role, sample.path, sample.bytes, sample.sha256);
    }
    data.end_array();
}

//   What a saved project says about itself: the file it left, the keys the file carries, and the history it did not
//   touch.
void SavedProjectReport::write(OperatorData data) const {
    write_outputs(data, "project", path, bytes, sha256);
    data.key("instances").integer(instances);
    data.key("reference").text(reference);
    data.key("camera_keys").integer(camera_keys);
    data.key("undo_depth").integer(undo_depth);
    data.key("undo_cursor").integer(undo_cursor);
}

//   What an exported camera track says: the file, how many keys landed in it, the frames they span and the keys of the
//   other two kinds the product does not carry.
void ExportedCameraReport::write(OperatorData data) const {
    write_outputs(data, "camera-vmd", path, bytes, sha256);
    data.key("camera_keys").integer(camera_keys);
    data.key("bone_keys").integer(0);
    data.key("morph_keys").integer(0);
    data.key("start_frame").integer(start_frame);
    data.key("end_frame").integer(end_frame);
    data.key("instances").integer(instances);
}

MMDM_BIND(save_project, save_the_project, nullptr, declare_report<Report>,
          "write the session to a project file. Its data is the file it left"
          " and what that file says: outputs (role project, path, bytes, sha256), instances, reference and"
          " camera_keys. The encoding is binary (the default) or text")

MMDM_BIND(export_camera, export_camera_track, nullptr, declare_report<Report>,
          "export the scene's camera track as a VMD of camera keys: it names no model, because a camera track"
          " belongs to the SCENE and not to a model, so it works in a scene that holds none and the product"
          " carries 0 bone keys and 0 morph keys. A model's own product is export_baked_vmd's business."
          " Its data is the file it left and what landed in it: outputs (role camera-vmd,"
          " path, bytes, sha256), camera_keys, bone_keys, morph_keys, start_frame, end_frame and instances")

MMDM_BIND(_generate_fixtures, generate_fixtures, nullptr, declare_report<Report>,
          "write the samples a spec directory declares: <id>.pmx and <id>.vmd for every .spec file. Its"
          " data names the spec_dir it read, one specs entry per .spec file (id, path, ok, and the samples"
          " it produced with role, path, bytes, sha256 and whether this call had to write them) and"
          " outputs, one object per file it left on disk")

}
}
