#include "operators/writing_family.h"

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
#include "operators/registry.h"
#include "operators/answer.h"
#include "operators/bytes_on_disk.h"
#include "operators/state.h"
#include "operators/values.h"
#include "report/digest.h"
#include "operators/project_file.h"
#include "io/text_spelling.h"

#include <algorithm>
#include <cstdint>
#include <filesystem>
#include <string>
#include <system_error>
#include <utility>
#include <vector>

namespace mmdm {
namespace operators {

namespace {

std::string default_spec_dir() { return executable_dir() + "/fixtures/specs"; }

std::string joined_path(const std::string &dir, const std::string &name) {
    if (dir.empty())
        return name;
    const char last = dir[dir.size() - 1];
    return (last == '/' || last == '\\') ? dir + name : dir + "/" + name;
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

Sample take_the_sample_name(const std::string &path, const std::vector<std::uint8_t> &bytes) {
    Sample sample;
    if (file_exists(path)) {
        std::vector<std::uint8_t> on_disk;
        std::string read_error;
        if (!nanoem_support::read_binary_file(path, on_disk, read_error)) {
            sample.ok = false;
            sample.why = "the file already on disk cannot be read back:" + read_error;
            return sample;
        }
        if (on_disk == bytes)
            return sample;
        sample.ok = false;
        sample.why = "refusing to overwrite: the file on disk is not what this spec writes (on disk " +
                     std::to_string(on_disk.size()) + " bytes sha256=" + sha256_of_bytes(on_disk) + "; this spec " +
                     std::to_string(bytes.size()) + " bytes sha256=" + sha256_of_bytes(bytes) + ")";
        return sample;
    }
    std::string write_error;
    if (!write_the_bytes(path, bytes, &write_error)) {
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

//   One file this call left on disk: the role it plays in the fixture, where it stands, and the bytes that are there.
//   A file that already held exactly these bytes is on disk all the same, so it is an output and only its "written"
//   cell says this call did not have to write it.
struct FixtureSample {
    std::string role;
    std::string path;
    std::size_t bytes = 0;
    std::string sha256;
    bool written = false;
};

//   One .spec file this call read, and the samples it produced. A spec that cannot be parsed has no sample and says ok
//   false; the text of why is the answer's error, because a diagnosis is not a fact about the scene.
struct FixtureSpec {
    std::string id;
    std::string path;
    bool ok = true;
    std::vector<FixtureSample> samples;
};

void write_the_output(OperatorData data, const std::string &role, const std::string &path, std::size_t bytes,
                      const std::string &sha256) {
    data.begin_object();
    data.key("role").text(role);
    data.key("path").text(path);
    data.key("bytes").integer(static_cast<long long>(bytes));
    data.key("sha256").text(sha256);
    data.end_object();
}

void write_the_outputs(OperatorData data, const std::string &role, const std::string &path, std::size_t bytes,
                       const std::string &sha256) {
    data.key("outputs").begin_array();
    write_the_output(data, role, path, bytes, sha256);
    data.end_array();
}

//   What a fixture run wrote: one object per .spec file it read (the samples it produced, and whether it produced all
//   of them) and one object per file it left on disk.
void write_the_fixtures_data(OperatorData data, const std::string &spec_dir, const std::vector<FixtureSpec> &specs) {
    data.key("spec_dir").text(spec_dir);
    data.key("specs").begin_array();
    for (const FixtureSpec &spec : specs) {
        data.begin_object();
        data.key("id").text(spec.id);
        data.key("path").text(spec.path);
        data.key("ok").truth(spec.ok);
        data.key("samples").begin_array();
        for (const FixtureSample &sample : spec.samples) {
            data.begin_object();
            data.key("role").text(sample.role);
            data.key("path").text(sample.path);
            data.key("bytes").integer(static_cast<long long>(sample.bytes));
            data.key("sha256").text(sample.sha256);
            data.key("written").truth(sample.written);
            data.end_object();
        }
        data.end_array();
        data.end_object();
    }
    data.end_array();
    data.key("outputs").begin_array();
    for (const FixtureSpec &spec : specs) {
        for (const FixtureSample &sample : spec.samples)
            write_the_output(data, sample.role, sample.path, sample.bytes, sample.sha256);
    }
    data.end_array();
}

//   What a saved project says about itself: the file it left, the keys and the two end numbers the file carries, and the
//   history it did not touch.
void write_the_saved_project_data(OperatorData data, const std::string &path, const values::ProjectDocument &doc,
                                  std::size_t bytes, const std::string &sha256, const std::string &reference,
                                  const session::EditStack &history) {
    write_the_outputs(data, "project", path, bytes, sha256);
    data.key("instances").integer(static_cast<long long>(doc.models.size()));
    data.key("reference").text(reference);
    data.key("camera_keys").integer(static_cast<long long>(doc.scene_camera_keys.size()));
    data.key("end_record").integer(doc.end_record);
    data.key("end_live").integer(doc.end_live);
    data.key("undo_depth").integer(static_cast<long long>(history.depth()));
    data.key("undo_cursor").integer(static_cast<long long>(history.cursor()));
}

//   What an exported camera track says: the file, how many keys landed in it, the frames they span and the keys of the
//   other two kinds the product does not carry.
void write_the_exported_camera_data(OperatorData data, const std::string &path, std::size_t bytes,
                                    const std::string &sha256, std::size_t camera_keys, FrameIndex first,
                                    FrameIndex last, std::size_t instances) {
    write_the_outputs(data, "camera-vmd", path, bytes, sha256);
    data.key("camera_keys").integer(static_cast<long long>(camera_keys));
    data.key("bone_keys").integer(0);
    data.key("morph_keys").integer(0);
    data.key("start_frame").integer(static_cast<long long>(first));
    data.key("end_frame").integer(static_cast<long long>(last));
    data.key("instances").integer(static_cast<long long>(instances));
}

//   The project document this value writes: every cell comes from the three values, so a save is the value's own
//   statement about itself and never a second copy of what some host remembered.
values::ProjectDocument project_document(const EditData &edit, const session::View &view, const std::string &path) {
    const ProjectValue &project = edit.project();
    values::ProjectDocument doc;
    doc.project_path = path;
    doc.fps = kTimelineFPS;
    doc.start_frame = static_cast<int>(edit.start_frame());
    //   The two end numbers are what a load reads back: the end this document stands on, and the end its keys reach.
    //   They are equal when the end follows the keys and differ when the document pinned it, which is the whole of how
    //   a pinned end travels through a file.
    doc.end_record = timeline_end(edit);
    doc.end_live = live_end_of(edit);
    doc.scene_camera_keys = edit.camera_keys().to_a_sequence();
    doc.objects = project.objects();
    doc.gravity = project.gravity();
    doc.viewport = project.viewport();
    const int displayed = display_frame(edit, view);
    doc.viewport.frame = displayed < 0 ? edit.start_frame() : static_cast<FrameIndex>(displayed);
    doc.session = project.session();
    doc.unknown = project.unknown();
    doc.transform_unknown = project.transform_unknown();
    doc.timeline_unknown = project.timeline_unknown();
    doc.scene_unknown = project.scene_unknown();
    //   A save does not invent models: a value that holds none writes none.
    doc.models.resize(edit.models());
    for (std::size_t index = 0; index < doc.models.size(); index++) {
        const ModelValue *held = edit.model_at(index);
        if (held == nullptr)
            continue;
        values::ProjectModel &written = doc.models[index];
        written.identity = held->model_identity();
        written.transform = held->static_half().transform();
        written.motion = motion_a_draft_writes(held->motion());
        written.unknown = held->record().unknown();
        written.graph.present = held->graph().present();
        written.graph.source = held->graph().source();
        written.graph.bytes = held->graph().text();
        const std::string &source = held->record().source_path();
        const std::string &motion_source = held->record().motion_source();
        written.reference = source.empty() ? std::string() : values::project_relative_reference(path, source);
        written.motion_source =
            motion_source.empty() ? std::string() : values::project_relative_reference(path, motion_source);
    }
    return doc;
}

std::string unusable_target(const std::string &what, const std::string &path, const std::filesystem::path &parent) {
    return what + " " + io::quote(path) + ": the DIRECTORY to write into does not exist:" + io::quote(parent.string()) +
           " - create the directory first, then write; this layer does NOT create the directory for you, and leaves NO"
           " half product behind.";
}

std::string target_is_a_directory(const std::string &what, const std::string &path) {
    return what + " " + io::quote(path) +
           ": the target is already a DIRECTORY, so nothing can be written into it - the product path must point at a"
           " file (this layer does not guess which one you meant).";
}

//   A call that wrote nothing refuses in its own words: the answer carries no cell, so there is nothing to hand back.
Answer refused_answer(Answer answer, const std::string &why) {
    answer.refuse(why);
    return answer;
}

std::string joined_text(const std::vector<std::string> &lines) {
    std::string out;
    for (const std::string &line : lines)
        out += (out.empty() ? "" : " | ") + line;
    return out;
}

Answer save_project(const Params &params, OperatorData data, const EditData &edit, const session::View &view,
                    const session::EditStack &history, State &state) {
    Answer answer;
    const std::string path = param_text(params, "path");
    if (path.empty())
        return refused_answer(answer, "save_project: refusing: this call names no path, and a project is written to"
                                      " a file - name one (nothing was written)");
    const std::filesystem::path target = from_utf8(path);
    std::error_code error;
    const std::filesystem::path parent = target.parent_path();
    if (!parent.empty() && !std::filesystem::is_directory(parent, error))
        return refused_answer(answer, unusable_target("saving project", path, parent));
    if (std::filesystem::is_directory(target, error))
        return refused_answer(answer, target_is_a_directory("saving project", path));
    const std::size_t written_model = current_model(edit, view).index;
    values::ProjectDocument doc = project_document(edit, view, path);
    std::string text;
    std::string problem;
    if (!values::project_write(doc, &text, &problem))
        return refused_answer(answer, "saving project " + io::quote(path) + " failed:" + problem +
                                          " (nothing at all was touched before the write: the project file is"
                                          " written in one go)");
    const std::vector<std::uint8_t> bytes = bytes_of(text);
    if (!install_the_bytes(path, bytes, &problem))
        return refused_answer(answer, "saving project " + io::quote(path) + " failed:" + problem);
    state.save_point.identity = edit.identity();
    state.project_path = path;
    const std::string reference =
        written_model < doc.models.size() ? doc.models[written_model].reference : std::string();
    write_the_saved_project_data(data, path, doc, bytes.size(), sha256_of_bytes(bytes), reference, history);
    return answer;
}

Answer export_camera(const Params &params, OperatorData data, const EditData &edit, const session::View &,
                     const session::EditStack &, State &) {
    Answer answer;
    const std::string path = param_text(params, "path");
    if (path.empty())
        return refused_answer(answer, "export camera: refusing: this call names no path, and a camera track is"
                                      " written to a file - name one (nothing was written)");
    const std::vector<CameraKeyframe> track = edit.camera_keys().to_a_sequence();
    if (track.empty())
        return refused_answer(answer, "export camera " + io::quote(path) +
                                          ": this scene holds no camera track at all (0 camera keys), so there is"
                                          " nothing to write; nothing was written");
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
    edit.camera_keys().for_each(
        [&file](const CameraKeyframe &keyframe) { file.camera_keys.push_back(to_vmd_camera_key(keyframe)); });
    std::vector<std::uint8_t> bytes;
    std::vector<std::string> warnings;
    std::string problem;
    if (!io::write_vmd_bytes(file, bytes, &problem, &warnings))
        return refused_answer(answer, "export camera " + io::quote(path) +
                                          ": encoding this scene's camera track into VMD failed:" + problem +
                                          " - not one byte was written out.");
    if (!install_the_bytes(path, bytes, &problem))
        return refused_answer(answer, "export camera " + io::quote(path) + ": " + problem);
    const std::string sha = sha256_of_bytes(bytes);
    report_export_commit(path, static_cast<long long>(bytes.size()), sha, 0);
    write_the_exported_camera_data(data, path, bytes.size(), sha, track.size(), track.front().frame, track.back().frame,
                                   edit.models());
    return answer;
}

Answer generate_fixtures(const Params &params, OperatorData data, const EditData &, const session::View &,
                         const session::EditStack &, State &) {
    Answer answer;
    const std::string output_dir = param_text(params, "output-dir");
    if (output_dir.empty())
        return refused_answer(answer, "generate_fixtures: refusing: this call names no output directory, and the"
                                      " samples are written into one - name it (nothing was written)");
    std::string spec_dir = param_text(params, "spec-dir");
    if (spec_dir.empty())
        spec_dir = default_spec_dir();
    if (!directory_exists(spec_dir))
        return refused_answer(answer, "generate_fixtures: refusing: no spec dir - this call reads the .spec files"
                                      " of " +
                                          spec_dir +
                                          (param_named(params, "spec-dir")
                                               ? std::string(" (the directory this call named)")
                                               : std::string(" (it sits next to the executable when --spec-dir is"
                                                             " absent)")) +
                                          ", and there is no such directory; nothing was written");
    std::error_code error;
    std::filesystem::create_directories(from_utf8(output_dir), error);
    if (!directory_exists(output_dir))
        return refused_answer(answer, "generate_fixtures: refusing: the output directory " + io::quote(output_dir) +
                                          " cannot be created" +
                                          (error ? (":" + system_error_text(error)) : std::string()) +
                                          "; nothing was written");
    const std::vector<std::string> names = spec_names(spec_dir);
    if (names.empty())
        return refused_answer(answer, "generate_fixtures: refusing: no .spec file in " + spec_dir +
                                          " (the directory holds the spec texts, one per fixture); nothing was"
                                          " written");
    std::vector<FixtureSpec> specs;
    std::vector<std::string> problems;
    for (const std::string &name : names) {
        FixtureSpec entry;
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
            const std::string path = joined_path(output_dir, spec.id + suffix);
            const Sample sample = take_the_sample_name(path, bytes);
            if (!sample.ok) {
                entry.ok = false;
                problems.push_back(spec.id + suffix + ": " + sample.why);
                return;
            }
            FixtureSample landed;
            landed.role = role;
            landed.path = path;
            landed.bytes = bytes.size();
            landed.sha256 = sha256_of_bytes(bytes);
            landed.written = sample.written;
            entry.samples.push_back(std::move(landed));
        };
        std::vector<std::uint8_t> pmx_bytes;
        std::string pmx_error;
        if (!io::write_pmx_bytes(spec.pmx, pmx_bytes, &pmx_error)) {
            entry.ok = false;
            problems.push_back(spec.id + ".pmx: " + pmx_error);
        } else {
            write_one(".pmx", pmx_bytes, "sample-pmx");
        }
        std::vector<std::uint8_t> vmd_bytes;
        std::vector<std::string> warnings;
        std::string vmd_error;
        if (!io::write_vmd_bytes(spec.vmd, vmd_bytes, &vmd_error, &warnings)) {
            entry.ok = false;
            problems.push_back(spec.id + ".vmd: " + vmd_error);
        } else {
            write_one(".vmd", vmd_bytes, "sample-vmd");
        }
        specs.push_back(std::move(entry));
    }
    write_the_fixtures_data(data, spec_dir, specs);
    answer.ok = problems.empty();
    answer.error = joined_text(problems);
    return answer;
}

//   The face and the purity are read off the implementations, never written in a declaration: these lines are what
//   proves it.
static_assert(writes_of_the_implementation<decltype(&save_project)>.empty());
static_assert(writes_of_the_implementation<decltype(&export_camera)>.empty());
static_assert(writes_of_the_implementation<decltype(&generate_fixtures)>.empty());
//   These three write something outside the three values, so the state is a parameter of each and a pure one could
//   not stand in for it.
static_assert(touches_the_state_of_the_implementation<decltype(&save_project)>);
static_assert(touches_the_state_of_the_implementation<decltype(&export_camera)>);
static_assert(touches_the_state_of_the_implementation<decltype(&generate_fixtures)>);

template <class Implementation>
Operator a_writing_operator(const char *name, OperatorVisibility visibility, Implementation run) {
    Operator op{name, visibility};
    op.set_the_implementation(run);
    return op;
}

}

void register_the_writing_family() {
    Operator save = a_writing_operator("save_project", OperatorVisibility::Visible, save_project);
    save.summary = "write the session to a project file: save_project(path). Its data is the file it left and what that"
                   " file says: outputs (role project, path, bytes, sha256), instances, reference, camera_keys,"
                   " end_record, end_live, and the undo_depth / undo_cursor a save does not move";
    save.params = {OperatorParam{"path", true, "where to write the project file", "", ParamType::Text, false}};
    save.declares_the_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_the_saved_project_data(data, std::string(), values::ProjectDocument{}, 0, std::string(), std::string(),
                                     session::EditStack{});
    };
    add_operator(save);

    Operator camera = a_writing_operator("export_camera", OperatorVisibility::Visible, export_camera);
    camera.summary =
        "export the scene's camera track as a VMD of camera keys: it names no model, because a camera track"
        " belongs to the SCENE and not to a model, so it works in a scene that holds none and the product"
        " carries 0 bone keys and 0 morph keys. A model's own product is export_baked_vmd's business:"
        " export_camera(path). Its data is the file it left and what landed in it: outputs (role camera-vmd,"
        " path, bytes, sha256), camera_keys, bone_keys, morph_keys, start_frame, end_frame and instances";
    camera.params = {
        OperatorParam{"path", true, "where to write the scene's camera track as a VMD", "", ParamType::Text, false}};
    camera.declares_the_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_the_exported_camera_data(data, std::string(), 0, std::string(), 0, 0, 0, 0);
    };
    add_operator(camera);

    Operator fixtures = a_writing_operator("generate_fixtures", OperatorVisibility::Internal, generate_fixtures);
    fixtures.summary = "write the samples a spec directory declares: <id>.pmx and <id>.vmd for every .spec file. Its"
                       " data names the spec_dir it read, one specs entry per .spec file (id, path, ok, and the samples"
                       " it produced with role, path, bytes, sha256 and whether this call had to write them) and"
                       " outputs, one object per file it left on disk";
    fixtures.params = {OperatorParam{"output-dir", true,
                                     "directory to write the samples into (created if it does not exist)", "",
                                     ParamType::Text, false},
                       OperatorParam{"spec-dir", false,
                                     "directory of .spec files (default: <exe dir>/fixtures/specs, next to the"
                                     " executable)",
                                     "", ParamType::Text, false}};
    fixtures.declares_the_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_the_fixtures_data(data, std::string(), std::vector<FixtureSpec>{});
        FixtureSpec one;
        FixtureSample a_sample;
        a_sample.written = true;
        one.samples.push_back(a_sample);
        write_the_fixtures_data(data, std::string(), std::vector<FixtureSpec>{one});
    };
    add_operator(fixtures);
}

}
}
