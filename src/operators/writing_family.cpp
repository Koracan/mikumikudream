module;
#include "core/gesture_override.h"
#include "core/evaluation_model_sources.h"
#include "core/editor_camera.h"
#include "core/display_options.h"
#include "core/pose_set.h"
#include "operators/bind.inc"

#include "core/app_paths.h"
#include "core/export_report.h"
#include "core/file_ops.h"
#include "core/path_text.h"
#include "core/project_value.h"
#include "core/value_doors.h"
#include "fixtures/dsl/spec_language.h"
#include "io/nanoem_support.h"
#include "io/pmx_file.h"
#include "io/text_encoding.h"
#include "io/vmd_file.h"
#include "report/digest.h"
#include "format/project_format.h"
#include <algorithm>
#include <cstddef>
#include <cstdint>
#include <filesystem>
#include <iterator>
#include <string>
#include <system_error>
#include <utility>
#include <vector>
#include <optional>
#include "io/data_sink_declaring.h"
#include "core/camera.h"
#include <array>
#include <string_view>
#include "core/physics_profile.h"
#include "io/declared_shape.h"
#include <concepts>
#include <type_traits>
#include "core/viewport_site.h"
#include <atomic>
#include <condition_variable>
#include <functional>
#include <memory>
#include <mutex>
#include <thread>
#include <span>

module mmdm.operators;

import mmdm.crossings;
import mmdm.edit;
import mmdm.eval;
import mmdm.gizmo;
import mmdm.math;
import mmdm.merkle;
import mmdm.model;
import mmdm.motion;
import mmdm.operator_base;
import mmdm.operator_values;
import mmdm.session;
import mmdm.text;
import mmdm.types;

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
Verdict refused_answer(Verdict answer, const TextBuilder &why) {
    answer.refuse(why);
    return answer;
}

Verdict refused_answer(Verdict answer, const std::string &why) {
    answer.refuse(why);
    return answer;
}

Verdict save_the_project(const op::save_project &params, OperatorData, const EditData &edit, const session::View &view,
                         const session::EditStack &, State &state) {
    Verdict answer;
    const OperatorId op = params.operator_id;
    const std::string path{*params.path};
    if (path.empty())
        return refused_answer(answer, TextBuilder()
                                          .literal(name_of(op))
                                          .literal(": refusing: this call names no path,"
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
    return answer;
}

Verdict export_camera_track(const op::export_camera &params, const EditData &edit, const session::View &,
                            const session::EditStack &) {
    Verdict answer;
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
    return answer;
}

Verdict generate_fixtures(const op::_generate_fixtures &params, const EditData &, const session::View &,
                          const session::EditStack &) {
    Verdict answer;
    const OperatorId op = params.operator_id;
    const std::string output_dir{*params.output_dir};
    if (output_dir.empty())
        return refused_answer(answer, TextBuilder()
                                          .literal(name_of(op))
                                          .literal(": refusing: this call names no output"
                                                   " directory, and the samples are written into one - name it"
                                                   " (nothing was written)"));
    std::string spec_dir;
    if (params.spec_dir)
        spec_dir = *params.spec_dir;
    if (spec_dir.empty())
        spec_dir = default_spec_dir();
    if (!directory_exists(spec_dir))
        return refused_answer(answer, TextBuilder()
                                          .literal(name_of(op))
                                          .literal(": refusing: no spec dir - this call reads the .spec files of ")
                                          .literal(spec_dir)
                                          .literal(params.spec_dir
                                                       ? " (the directory this call named)"
                                                       : " (it sits next to the executable when spec_dir is absent)")
                                          .literal(", and there is no such directory; nothing was written"));
    std::error_code error;
    std::filesystem::create_directories(from_utf8(output_dir), error);
    if (!directory_exists(output_dir))
        return refused_answer(
            answer,
            TextBuilder()
                .literal(name_of(op))
                .literal(": refusing: the output directory ")
                .literal(io::quote(output_dir))
                .literal(" cannot be created")
                .literal(error ? TextBuilder().literal(":").literal(system_error_text(error)).take() : std::string())
                .literal("; nothing was written"));
    const std::vector<std::string> names = spec_names(spec_dir);
    if (names.empty())
        return refused_answer(answer, TextBuilder()
                                          .literal(name_of(op))
                                          .literal(": refusing: no .spec file in ")
                                          .literal(spec_dir)
                                          .literal(" (the directory holds the spec texts, one per fixture);"
                                                   " nothing was written"));
    std::vector<std::string> problems;
    for (const std::string &name : names) {
        const std::string spec_path = joined_path(spec_dir, name);
        fixtures::dsl::SpecFile spec;
        fixtures::dsl::SpecDiagnostic diagnostic;
        if (!fixtures::dsl::parse_spec_file(spec_path, spec, &diagnostic)) {
            problems.push_back(fixtures::dsl::diagnostic_line(diagnostic));
            continue;
        }
        const auto write_one = [&](const std::string &suffix, const std::vector<std::uint8_t> &bytes) {
            const std::string path = joined_path(output_dir, TextBuilder().literal(spec.id).literal(suffix).take());
            const Sample sample = take_sample_name(path, bytes);
            if (!sample.ok)
                problems.push_back(
                    TextBuilder().literal(spec.id).literal(suffix).literal(": ").literal(sample.why).take());
        };
        std::vector<std::uint8_t> pmx_bytes;
        std::string pmx_error;
        if (!io::write_pmx_bytes(spec.pmx, pmx_bytes, &pmx_error)) {
            problems.push_back(TextBuilder().literal(spec.id).literal(".pmx: ").literal(pmx_error).take());
        } else {
            write_one(".pmx", pmx_bytes);
        }
        std::vector<std::uint8_t> vmd_bytes;
        std::vector<std::string> warnings;
        std::string vmd_error;
        if (!io::write_vmd_bytes(spec.vmd, vmd_bytes, &vmd_error, &warnings)) {
            problems.push_back(TextBuilder().literal(spec.id).literal(".vmd: ").literal(vmd_error).take());
        } else {
            write_one(".vmd", vmd_bytes);
        }
    }
    if (!problems.empty()) {
        TextBuilder why;
        write_joined(why, problems, " | ");
        answer.refuse(why);
    }
    return answer;
}

}

MMDM_BIND(save_project, save_the_project, nullptr, declare_nothing,
          "write the session to a project file; nothing is answered")

MMDM_BIND(export_camera, export_camera_track, nullptr, declare_nothing,
          "export the scene's camera track as a VMD of camera keys; nothing is answered")

MMDM_BIND(_generate_fixtures, generate_fixtures, nullptr, declare_nothing,
          "write the samples a spec directory declares: one .pmx and one .vmd for every .spec file; nothing "
          "is answered")

}
}
