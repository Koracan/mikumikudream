#include "operators_next/writing_family.h"

#include "core/app_paths.h"
#include "core/edit_data.h"
#include "core/export_report.h"
#include "core/file_ops.h"
#include "core/log_line.h"
#include "core/model_asset.h"
#include "core/project_value.h"
#include "core/value_doors.h"
#include "eval/vmd_draft.h"
#include "fixtures/dsl/spec_language.h"
#include "io/nanoem_support.h"
#include "io/pmx_file.h"
#include "io/text_encoding.h"
#include "io/vmd_file.h"
#include "operators_next/operator.h"
#include "operators_next/registry.h"
#include "operators_next/answer.h"
#include "operators_next/bytes_on_disk.h"
#include "operators_next/state.h"
#include "operators_next/values.h"
#include "report/digest.h"
#include "session/project_file.h"
#include "session/the_answer.h"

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

std::string the_default_spec_dir() { return executable_dir() + "/fixtures/specs"; }

std::string joined_path(const std::string &dir, const std::string &name) {
    if (dir.empty())
        return name;
    const char last = dir[dir.size() - 1];
    return (last == '/' || last == '\\') ? dir + name : dir + "/" + name;
}

std::vector<std::uint8_t> the_bytes_of(const std::string &text) {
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

std::vector<std::string> the_spec_names(const std::string &dir) {
    std::vector<std::string> names;
    std::error_code error;
    const std::filesystem::path root(io::utf8_to_wide(dir));
    for (std::filesystem::directory_iterator it(root, error), end; !error && it != end; it.increment(error)) {
        if (!it->is_regular_file(error))
            continue;
        const std::string name = it->path().filename().u8string();
        if (name.size() > 5 && name.compare(name.size() - 5, 5, ".spec") == 0)
            names.push_back(name);
    }
    std::sort(names.begin(), names.end());
    return names;
}

//   The project document this value writes: every cell comes from the three values, so a save is the value's own
//   statement about itself and never a second copy of what some host remembered.
session::ProjectDocument the_project_document(const EditData &edit, const session::View &view,
                                              const std::string &path) {
    const ProjectValue &project = edit.project();
    session::ProjectDocument doc;
    doc.format = project.format().empty() ? std::string(session::kProjectFormat) : project.format();
    doc.project_path = path;
    doc.fps = kTimelineFPS;
    doc.start_frame = static_cast<int>(edit.start_frame());
    //   The two end numbers are what a load reads back: the end this document stands on, and the end its keys reach.
    //   They are equal when the end follows the keys and differ when the document pinned it, which is the whole of how
    //   a pinned end travels through a file.
    doc.end_record = the_timeline_end(edit);
    doc.end_live = the_live_end_of(edit);
    doc.scene_camera_keys = edit.camera_keys().to_a_sequence();
    doc.objects = project.objects();
    doc.gravity = project.gravity();
    doc.viewport = project.viewport();
    const int displayed = the_display_frame(edit, view);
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
        session::ProjectModel &written = doc.models[index];
        written.identity = held->model_identity();
        written.transform = held->static_half().transform();
        written.motion = the_motion_a_draft_writes(held->motion());
        written.unknown = held->record().unknown();
        written.graph.present = held->graph().present();
        written.graph.format = written.graph.present ? std::string(session::kProjectIkGraphFormat) : std::string();
        written.graph.source = held->graph().source();
        written.graph.bytes = held->graph().text();
        const std::string &source = held->record().source_path();
        const std::string &motion_source = held->record().motion_source();
        written.reference = source.empty() ? std::string() : session::project_relative_reference(path, source);
        written.motion_source =
            motion_source.empty() ? std::string() : session::project_relative_reference(path, motion_source);
    }
    return doc;
}

//   The one sentence a refusal and a log line both read.
std::string the_unusable_target(const std::string &what, const std::string &path, const std::filesystem::path &parent) {
    return what + " " + session::quote(path) +
           ": the DIRECTORY to write into does not exist:" + session::quote(parent.string()) +
           " - create the directory first, then write; this layer does NOT create the directory for you, and leaves NO"
           " half product behind.";
}

std::string the_target_is_a_directory(const std::string &what, const std::string &path) {
    return what + " " + session::quote(path) +
           ": the target is already a DIRECTORY, so nothing can be written into it - the product path must point at a"
           " file (this layer does not guess which one you meant).";
}

Answer save_project(const Params &params, const EditData &edit, const session::View &view,
                    const session::EditStack &history, State &state) {
    Answer answer;
    answer.reading.shape = AnswerShape::Text;
    const std::string path = param_text(params, "path");
    if (path.empty()) {
        answer.refuse("save_project: refusing: this call names no path, and a project is written to a file - name one"
                      " (nothing was written)");
        answer.reading.text = answer.refusal;
        return answer;
    }
    const std::filesystem::path target = std::filesystem::u8path(path);
    std::error_code error;
    const std::filesystem::path parent = target.parent_path();
    if (!parent.empty() && !std::filesystem::is_directory(parent, error)) {
        answer.refuse(the_unusable_target("saving project", path, parent));
        answer.reading.text = answer.refusal;
        return answer;
    }
    if (std::filesystem::is_directory(target, error)) {
        answer.refuse(the_target_is_a_directory("saving project", path));
        answer.reading.text = answer.refusal;
        return answer;
    }
    const std::size_t written_model = the_current_model(edit, view).index;
    session::ProjectDocument doc = the_project_document(edit, view, path);
    std::string text;
    std::string problem;
    if (!session::project_write(doc, &text, &problem)) {
        answer.refuse("saving project " + session::quote(path) + " failed:" + problem +
                      " (nothing at all was touched before the write: the project file is written in one go)");
        answer.reading.text = answer.refusal;
        return answer;
    }
    const std::vector<std::uint8_t> bytes = the_bytes_of(text);
    if (!install_the_bytes(path, bytes, &problem)) {
        answer.refuse("saving project " + session::quote(path) + " failed:" + problem);
        answer.reading.text = answer.refusal;
        return answer;
    }
    const std::string sha = sha256_of_bytes(bytes);
    state.save_point.identity = edit.identity();
    state.project_path = path;
    answer.outputs.push_back(OperatorOutput{"project", path, static_cast<long long>(bytes.size()), sha});
    const std::string reference =
        written_model < doc.models.size() ? doc.models[written_model].reference : std::string();
    std::string message =
        "saving project " + session::quote(path) + ": " + std::to_string(bytes.size()) + " bytes sha256=" + sha +
        (doc.models.empty() ? std::string("; scene.models is EMPTY (0 model instances: the file says the same"
                                          " thing this value does - not one model was invented)")
                            : ("; model reference " + session::quote(reference)));
    message += "; the motion is EMBEDDED (camera keys " + std::to_string(doc.scene_camera_keys.size()) +
               "); end frame: the end this document stands on=" + std::to_string(doc.end_record) +
               " the end its keys reach=" + std::to_string(doc.end_live) +
               "; * saving is not an undoable action (undo depth " + std::to_string(history.depth()) + ", cursor " +
               std::to_string(history.cursor()) + " are bit-for-bit unchanged) *";
    answer.reading.text = message;
    answer.log.assign(1, log_line(LogLevel::Ok, message));
    return answer;
}

Answer export_camera(const Params &params, const EditData &edit, const session::View &, const session::EditStack &,
                     State &) {
    Answer answer;
    answer.reading.shape = AnswerShape::Text;
    const std::string path = param_text(params, "path");
    if (path.empty()) {
        answer.refuse("export camera: refusing: this call names no path, and a camera track is written to a file -"
                      " name one (nothing was written)");
        answer.reading.text = answer.refusal;
        return answer;
    }
    const std::vector<CameraKeyframe> track = edit.camera_keys().to_a_sequence();
    if (track.empty()) {
        answer.refuse("export camera " + session::quote(path) +
                      ": this scene holds no camera track at all (0 camera keys), so there is nothing to write;"
                      " nothing was written");
        answer.reading.text = answer.refusal;
        return answer;
    }
    const std::filesystem::path target = std::filesystem::u8path(path);
    std::error_code error;
    const std::filesystem::path parent = target.parent_path();
    if (!parent.empty() && !std::filesystem::is_directory(parent, error)) {
        answer.refuse(the_unusable_target("export camera", path, parent));
        answer.reading.text = answer.refusal;
        return answer;
    }
    if (std::filesystem::is_directory(target, error)) {
        answer.refuse(the_target_is_a_directory("export camera", path));
        answer.reading.text = answer.refusal;
        return answer;
    }
    io::VmdFile file;
    file.version = 2;
    file.camera_keys.reserve(track.size());
    edit.camera_keys().for_each(
        [&file](const CameraKeyframe &keyframe) { file.camera_keys.push_back(to_vmd_camera_key(keyframe)); });
    std::vector<std::uint8_t> bytes;
    std::vector<std::string> warnings;
    std::string problem;
    if (!io::write_vmd_bytes(file, bytes, &problem, &warnings)) {
        answer.refuse("export camera " + session::quote(path) +
                      ": encoding this scene's camera track into VMD"
                      " failed:" +
                      problem + " - not one byte was written out.");
        answer.reading.text = answer.refusal;
        return answer;
    }
    if (!install_the_bytes(path, bytes, &problem)) {
        answer.refuse("export camera " + session::quote(path) + ": " + problem);
        answer.reading.text = answer.refusal;
        return answer;
    }
    const std::string sha = sha256_of_bytes(bytes);
    report_export_commit(path, static_cast<long long>(bytes.size()), sha, 0);
    answer.outputs.push_back(OperatorOutput{"camera-track", path, static_cast<long long>(bytes.size()), sha});
    const std::string message =
        "export camera " + session::quote(path) + ": the product " + std::to_string(bytes.size()) +
        " bytes sha256=" + sha + "; the keys in it are " + std::to_string(track.size()) + " camera key(s) (frames " +
        std::to_string(track.front().frame) + ".." + std::to_string(track.back().frame) +
        ") and 0 bone keys, 0 morph keys - a camera track is the scene's, so not one key of"
        " the " +
        std::to_string(edit.models()) + " model instance(s) here is in it, and no model had to be named to write it";
    answer.reading.text = message;
    answer.log.assign(1, log_line(LogLevel::Ok, message));
    return answer;
}

Answer generate_fixtures(const Params &params, const EditData &, const session::View &, const session::EditStack &,
                         State &) {
    Answer answer;
    answer.reading.shape = AnswerShape::None;
    const std::string output_dir = param_text(params, "output-dir");
    if (output_dir.empty()) {
        answer.refuse("generate_fixtures: refusing: this call names no output directory, and the samples are written"
                      " into one - name it (nothing was written)");
        return answer;
    }
    std::string spec_dir = param_text(params, "spec-dir");
    if (spec_dir.empty())
        spec_dir = the_default_spec_dir();
    if (!directory_exists(spec_dir)) {
        answer.refuse("generate_fixtures: refusing: no spec dir - this call reads the .spec files of " + spec_dir +
                      (param_named(params, "spec-dir")
                           ? std::string(" (the directory this call named)")
                           : std::string(" (it sits next to the executable when --spec-dir is absent)")) +
                      ", and there is no such directory; nothing was written");
        return answer;
    }
    std::error_code error;
    std::filesystem::create_directories(std::filesystem::path(io::utf8_to_wide(output_dir)), error);
    if (!directory_exists(output_dir)) {
        answer.refuse("generate_fixtures: refusing: the output directory " + session::quote(output_dir) +
                      " cannot be created" + (error ? (":" + system_error_text(error)) : std::string()) +
                      "; nothing was written");
        return answer;
    }
    const std::vector<std::string> names = the_spec_names(spec_dir);
    if (names.empty()) {
        answer.refuse("generate_fixtures: refusing: no .spec file in " + spec_dir +
                      " (the directory holds the spec texts, one per fixture); nothing was written");
        return answer;
    }
    std::vector<std::string> lines;
    std::vector<OperatorOutput> outputs;
    bool all_ok = true;
    for (const std::string &name : names) {
        fixtures::dsl::SpecFile spec;
        fixtures::dsl::SpecDiagnostic diagnostic;
        if (!fixtures::dsl::parse_spec_file(joined_path(spec_dir, name), spec, &diagnostic)) {
            lines.push_back(log_line(LogLevel::Fail, fixtures::dsl::diagnostic_line(diagnostic)));
            all_ok = false;
            continue;
        }
        const auto write_one = [&](const std::string &suffix, const std::vector<std::uint8_t> &bytes,
                                   const char *role) {
            const std::string path = joined_path(output_dir, spec.id + suffix);
            const Sample sample = take_the_sample_name(path, bytes);
            if (!sample.ok) {
                lines.push_back(log_line(LogLevel::Fail, spec.id + suffix + ": " + sample.why));
                all_ok = false;
                return;
            }
            outputs.push_back(OperatorOutput{role, path, static_cast<long long>(bytes.size()), sha256_of_bytes(bytes)});
            lines.push_back(
                log_line(sample.written ? LogLevel::Ok : LogLevel::Info,
                         spec.id + suffix +
                             (sample.written ? std::string(": written, ") + std::to_string(bytes.size()) + " bytes"
                                             : std::string(": already on disk with the bytes this spec writes"
                                                           " (nothing was written)"))));
        };
        std::vector<std::uint8_t> pmx_bytes;
        std::string pmx_error;
        if (!io::write_pmx_bytes(spec.pmx, pmx_bytes, &pmx_error)) {
            lines.push_back(log_line(LogLevel::Fail, spec.id + ".pmx: " + pmx_error));
            all_ok = false;
        } else {
            write_one(".pmx", pmx_bytes, "sample-pmx");
        }
        std::vector<std::uint8_t> vmd_bytes;
        std::vector<std::string> warnings;
        std::string vmd_error;
        if (!io::write_vmd_bytes(spec.vmd, vmd_bytes, &vmd_error, &warnings)) {
            lines.push_back(log_line(LogLevel::Fail, spec.id + ".vmd: " + vmd_error));
            all_ok = false;
        } else {
            write_one(".vmd", vmd_bytes, "sample-vmd");
        }
    }
    const std::string tally = "generate_fixtures: " + std::to_string(names.size()) + " spec(s) read from " + spec_dir +
                              ", " + std::to_string(outputs.size()) + " sample(s) in " + output_dir;
    answer.ok = all_ok;
    lines.push_back(all_ok ? log_line(LogLevel::Ok, tally) : log_line(LogLevel::Fail, tally));
    answer.log = std::move(lines);
    answer.outputs = std::move(outputs);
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
    save.summary = "write the session to a project file: save_project(path)";
    save.params = {OperatorParam{"path", true, "where to write the project file", "", ParamType::Text, false}};
    add_operator(save);

    Operator camera = a_writing_operator("export_camera", OperatorVisibility::Visible, export_camera);
    camera.summary = "export the scene's camera track as a VMD whose keys are camera keys only (0 bone keys, 0 morph"
                     " keys): a camera track belongs to the SCENE and not to a model, so this names no model and"
                     " works in a scene that holds none. A model's own product is export_baked_vmd's business:"
                     " export_camera(path)";
    camera.params = {
        OperatorParam{"path", true, "where to write the scene's camera track as a VMD", "", ParamType::Text, false}};
    add_operator(camera);

    Operator fixtures = a_writing_operator("generate_fixtures", OperatorVisibility::Internal, generate_fixtures);
    fixtures.summary = "write the samples a spec directory declares: <id>.pmx and <id>.vmd for every .spec file";
    fixtures.params = {OperatorParam{"output-dir", true,
                                     "directory to write the samples into (created if it does not exist)", "",
                                     ParamType::Text, false},
                       OperatorParam{"spec-dir", false,
                                     "directory of .spec files (default: <exe dir>/fixtures/specs, next to the"
                                     " executable)",
                                     "", ParamType::Text, false}};
    add_operator(fixtures);
}

}
}
