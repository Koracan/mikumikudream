module;
#include "core/gesture_override.h"
#include "core/evaluation_model_sources.h"
#include "core/editor_camera.h"
#include "core/display_options.h"
#include "core/pose_set.h"
#include "operators/bind.inc"

#include "core/project_value.h"
#include "core/value_doors.h"
#include "io/nanoem_support.h"
#include "physics/physics_profile_load.h"
#include "format/project_format.h"
#include <cstdint>
#include <string>
#include <utility>
#include <vector>
#include <algorithm>
#include <optional>
#include "io/data_sink_declaring.h"
#include "core/camera.h"
#include <array>
#include <cstddef>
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
import mmdm.operator_gizmo;
import mmdm.operator_values;
import mmdm.session;
import mmdm.text;
import mmdm.types;

namespace mmdm {
namespace operators {

namespace {

void write_motion_loaded_data(OperatorData data, long long bone_keys, long long morph_keys, long long ik_keys,
                              long long skipped_camera_keys, const std::vector<LoadWarning> &warnings) {
    data.key("bone_keys").integer(bone_keys);
    data.key("morph_keys").integer(morph_keys);
    data.key("ik_keys").integer(ik_keys);
    data.key("skipped_camera_keys").integer(skipped_camera_keys);
    data.key("warnings").begin_array();
    for (const LoadWarning &warning : data.each(warnings)) {
        data.begin_object();
        data.key("code").text(warning.code);
        data.key("message").text(warning.message);
        data.end_object();
    }
    data.end_array();
}

void declare_motion_loaded_data(io::DataSink &sink) { write_motion_loaded_data(OperatorData(sink), 0, 0, 0, 0, {}); }

void write_camera_loaded_data(OperatorData data, long long camera_keys, long long skipped_bone_keys,
                              long long skipped_morph_keys) {
    data.key("camera_keys").integer(camera_keys);
    data.key("skipped_bone_keys").integer(skipped_bone_keys);
    data.key("skipped_morph_keys").integer(skipped_morph_keys);
}

void declare_camera_loaded_data(io::DataSink &sink) { write_camera_loaded_data(OperatorData(sink), 0, 0, 0); }

//   Empty edit data that keeps this run's own physics shape: a project made inside a run is stepped by the profile,
//   the substep count and the stepper the run already stands on; every other cell is the new edit data's own, except
//   the camera aspect a call names.
EditData empty_project_of_this_run(const ProjectValue &run, float camera_aspect) {
    const EditData fresh;
    const ProjectValue shaped = project_with_run_options(fresh.project(), camera_aspect, run.session().profile,
                                                         run.session().substeps, run.session().physics);
    return write_project(fresh, shaped);
}

struct ProjectLoad {
    EditData edit;
    std::string problem;
};

//   The edit data a project file holds. Every reference the file names is read before the value is handed back: a file
//   this call cannot read refuses the whole load, because taking the readable ones would silently drop models from the
//   scene it says it has.
ProjectLoad load_a_project_file(const std::string &path) {
    ProjectLoad load;
    std::vector<std::uint8_t> bytes;
    std::string read_error;
    if (!nanoem_support::read_binary_file(path, bytes, read_error)) {
        load.problem = TextBuilder()
                           .literal("opening project ")
                           .literal(io::quote(path))
                           .literal(" failed: the file cannot be read:")
                           .literal(read_error)
                           .take();
        return load;
    }
    format::ProjectDocument doc;
    std::string edit_data_error;
    if (!format::read_project(bytes, &doc, &edit_data_error)) {
        load.problem = TextBuilder()
                           .literal("opening project ")
                           .literal(io::quote(path))
                           .literal(" failed: ")
                           .literal(edit_data_error)
                           .take();
        return load;
    }
    EditData value;
    const FrameIndex start = doc.scene.timeline.start;
    //   The file's own start frame goes in here so that every number read below is read against it.
    const ProjectValue project(TimelineValue(start, kTimelineFPS), value.project().identity_cursor(),
                               doc.scene.physics.gravity, doc.scene.physics.preroll, doc.scene.objects, doc.viewport,
                               doc.session);
    value = write_project(value, project);
    if (!doc.scene.camera_keys.empty()) {
        CameraTrackWrite track;
        track.keys = doc.scene.camera_keys;
        value = write_camera_track(value, track);
    }
    std::vector<std::string> unreadable;
    for (std::size_t index = 0; index < doc.scene.models.size(); index++) {
        const format::ProjectModel &record = doc.scene.models[index];
        ModelFileCells cells;
        cells.path = values::project_resolve_reference(path, record.reference);
        cells.reference = record.reference;
        cells.motion = value_of_a_loaded_motion(record.motion);
        const ModelFileRead read = model_a_file_holds(cells);
        if (read.asset == nullptr) {
            unreadable.push_back(TextBuilder()
                                     .literal("scene.models[")
                                     .integer(static_cast<long long>(index))
                                     .literal("] reference ")
                                     .literal(io::quote(record.reference))
                                     .literal(" (resolved to ")
                                     .literal(io::quote(cells.path))
                                     .literal(") cannot be read:")
                                     .literal(read.problem)
                                     .take());
            continue;
        }
        ModelAddWrite add;
        add.model = read.model;
        add.at = index;
        add.has_an_identity = true;
        add.identity = record.identity;
        std::string add_error;
        EditData landed = add_a_model(value, add, &add_error);
        if (!add_error.empty()) {
            load.problem = TextBuilder()
                               .literal("opening project ")
                               .literal(io::quote(path))
                               .literal(" failed: scene.models[")
                               .integer(static_cast<long long>(index))
                               .literal("] cannot be added:")
                               .literal(add_error)
                               .take();
            return load;
        }
        value = std::move(landed);
    }
    if (!unreadable.empty()) {
        TextBuilder why;
        why.literal("opening project ")
            .literal(io::quote(path))
            .literal(" failed: the file names ")
            .integer(static_cast<long long>(doc.scene.models.size()))
            .literal(" model reference(s) and ")
            .integer(static_cast<long long>(unreadable.size()))
            .literal(" of them cannot be read: ");
        write_joined(why, unreadable, " | ");
        load.problem = why.literal(" (every reference the file names has to be loaded: taking only the ones that"
                                   " happen to be readable would be a silent downgrade of the scene)")
                           .take();
        return load;
    }
    load.edit = std::move(value);
    return load;
}

//   The edit data a new project stands on, and the view born with it: a session that takes new edit data stands where
//   that edit data begins, and the preview is the one this run's shape draws, exactly as the session was born the first
//   time. A view kept from the edit data before would leave the cursor on a frame the new edit data does not begin at.
VerdictWith<EditData, session::View> fresh_project(const op::new_project &params, OperatorData, const EditData &edit,
                                                   const session::View &view, const session::EditStack &,
                                                   State &state) {
    VerdictWith<EditData, session::View> answer;
    const OperatorId op = params.operator_id;
    const bool aspect_named = static_cast<bool>(params.camera_aspect);
    float aspect = edit.project().viewport().camera_aspect;
    if (aspect_named) {
        const double asked = *params.camera_aspect;
        if (!(asked > 0.0))
            return keep_both(std::move(answer), edit, view,
                             TextBuilder()
                                 .literal(name_of(op))
                                 .literal(": refusing: the camera aspect ")
                                 .number(asked)
                                 .literal(" is not a width over height (it must be greater than 0); nothing was"
                                          " opened"));
        aspect = static_cast<float>(asked);
    }
    const EditData fresh = empty_project_of_this_run(edit.project(), aspect);
    state.project_path.clear();
    state.save_point.identity = fresh.identity();
    answer.edit() = fresh;
    answer.view() = session::birth_view(fresh.start_frame(), state.real_window);
    return answer;
}

VerdictWith<EditData, session::View> project_this_call_names(const op::open_project &params, OperatorData,
                                                             const EditData &edit, const session::View &view,
                                                             const session::EditStack &, State &state) {
    VerdictWith<EditData, session::View> answer;
    const OperatorId op = params.operator_id;
    const std::string path{*params.path};
    if (path.empty())
        return keep_both(std::move(answer), edit, view,
                         TextBuilder()
                             .literal(name_of(op))
                             .literal(": refusing: this call names no path, and a"
                                      " project is read from a file - name one (nothing was read,"
                                      " and the project that is open is kept as it was)"));
    ProjectLoad load = load_a_project_file(path);
    if (!load.problem.empty())
        return keep_both(std::move(answer), edit, view,
                         TextBuilder()
                             .literal(load.problem)
                             .literal(" (the project that is open is kept as it was: not one of its cells was"
                                      " touched)"));
    state.project_path = path;
    state.save_point.identity = load.edit.identity();
    answer.edit() = std::move(load.edit);
    answer.view() = view_on_the_edit_data(answer.edit(), view);
    return answer;
}

//   A file that cannot be read is refused before anything is written, and the sentence has to say so: the motion or the
//   camera track the value carries is the one it carried when the call came in.
constexpr const char *kTheFileWasNotRead =
    " (nothing was changed: the file is read before anything is written, and not one byte of the value was written)";

constexpr const char *kNoKeyWasWritten =
    "; nothing was changed (not one key was written and the undo stack did not move)";

//   A VMD's bone, morph and IK keys, into the motion of the model the selection stands on. The asset is the one the store
//   parsed for that model, so the file's tracks are matched against the skeleton this value was built on.
VerdictWith<EditData> motion_this_call_names(const op::open_motion &params, OperatorData data, const EditData &edit,
                                             const session::View &view, const session::EditStack &) {
    VerdictWith<EditData> answer;
    const OperatorId op = params.operator_id;
    const std::string path{*params.path};
    if (path.empty())
        return keep_edit_data(std::move(answer), edit,
                              TextBuilder()
                                  .literal(name_of(op))
                                  .literal(": refusing: this call names no path, and a motion"
                                           " is read from a file - name one (nothing was added: the model"
                                           " the selection stands on keeps the motion it already had)"));
    const session::CurrentModel standing = current_model(edit, view);
    if (!standing.present) {
        if (edit.models() == 0)
            return keep_edit_data(
                std::move(answer), edit,
                TextBuilder()
                    .literal(name_of(op))
                    .literal(": refusing: opening motion ")
                    .literal(io::quote(path))
                    .literal(": this scene holds no model instance at all - what is missing is a model, because a"
                             " motion is the key set of one model and there is none here to hold these keys")
                    .literal(kNoKeyWasWritten));
        return keep_edit_data(
            std::move(answer), edit,
            TextBuilder()
                .literal(name_of(op))
                .literal(": refusing: opening motion ")
                .literal(io::quote(path))
                .literal(": this scene holds ")
                .integer(static_cast<long long>(edit.models()))
                .literal(" model instance(s) and the selection stands on none of them - what is missing is the"
                         " current model, the one cell a motion lands on (click the row of the model these keys"
                         " belong to, or import that .pmx, and the selection stands on it again)")
                .literal(kNoKeyWasWritten));
    }
    const ModelAsset *asset = asset_of(edit, standing.index);
    if (asset == nullptr)
        return keep_edit_data(std::move(answer), edit,
                              TextBuilder()
                                  .literal("opening motion ")
                                  .literal(io::quote(path))
                                  .literal(" failed: the model ")
                                  .integer(static_cast<long long>(standing.index))
                                  .literal(" of this scene has no asset this run parsed")
                                  .literal(kTheFileWasNotRead));
    const MotionFileRead read = halves_a_motion_file_holds(path, asset);
    if (!read.problem.empty())
        return keep_edit_data(std::move(answer), edit,
                              TextBuilder()
                                  .literal("opening motion ")
                                  .literal(io::quote(path))
                                  .literal(" failed:")
                                  .literal(read.problem)
                                  .literal(kTheFileWasNotRead));
    const FrameIndex shift = frame_this_session_stands_on(edit, view);
    MotionMergeWrite write;
    write.model = standing.index;
    write.motion = value_of_a_loaded_motion(read.motion);
    write.shift = shift;
    WrittenEdit written = a_motion_merged(edit, write);
    if (!written.landed())
        return keep_edit_data(std::move(answer), edit,
                              TextBuilder()
                                  .literal("opening motion ")
                                  .literal(io::quote(path))
                                  .literal(" failed: ")
                                  .literal(written.problem)
                                  .literal(kNoKeyWasWritten));
    answer.edit() = std::move(written.value);
    write_motion_loaded_data(data, static_cast<long long>(read.motion.bone_keyframe_count()),
                             static_cast<long long>(read.motion.morph_keyframe_count()),
                             static_cast<long long>(read.motion.ik_keyframe_count()),
                             static_cast<long long>(read.camera.camera_keyframes.size()), read.warnings);
    return answer;
}

//   A VMD's camera track, onto the scene: the file is read with no model behind it, because a camera key belongs to the
//   scene and this call has to work in one that holds no model at all.
VerdictWith<EditData> camera_track_this_call_names(const op::open_camera &params, OperatorData data,
                                                   const EditData &edit, const session::View &view,
                                                   const session::EditStack &) {
    VerdictWith<EditData> answer;
    const OperatorId op = params.operator_id;
    const std::string path{*params.path};
    if (path.empty())
        return keep_edit_data(std::move(answer), edit,
                              TextBuilder()
                                  .literal(name_of(op))
                                  .literal(": refusing: it has to name the .vmd whose camera"
                                           " track this scene takes (an unnamed import would write"
                                           " nothing and a green exit code would then be read as a track"
                                           " that landed); nothing was done"));
    const MotionFileRead read = halves_a_motion_file_holds(path, nullptr);
    if (!read.problem.empty())
        return keep_edit_data(std::move(answer), edit,
                              TextBuilder()
                                  .literal("opening the camera track of ")
                                  .literal(io::quote(path))
                                  .literal(" failed:")
                                  .literal(read.problem)
                                  .literal(kTheFileWasNotRead));
    const FrameIndex shift = frame_this_session_stands_on(edit, view);
    CameraTrackWrite write;
    write.keys = read.camera.camera_keyframes;
    write.shift = shift;
    WrittenEdit written = a_camera_track_merged(edit, write);
    if (!written.landed())
        return keep_edit_data(std::move(answer), edit,
                              TextBuilder()
                                  .literal("opening the camera track of ")
                                  .literal(io::quote(path))
                                  .literal(" failed: ")
                                  .literal(written.problem)
                                  .literal(kNoKeyWasWritten));
    answer.edit() = std::move(written.value);
    write_camera_loaded_data(data, static_cast<long long>(read.camera.camera_keyframes.size()),
                             static_cast<long long>(read.motion.bone_keyframe_count()),
                             static_cast<long long>(read.motion.morph_keyframe_count()));
    return answer;
}

}

MMDM_BIND(new_project, fresh_project, nullptr, declare_nothing,
          "clear the session to an empty project with the run's physics shape, the project path cleared "
          "and the view born again; nothing is answered")

MMDM_BIND(open_project, project_this_call_names, nullptr, declare_nothing,
          "open a project file as the session, reading every model reference the file names; a reference "
          "that cannot be read refuses the whole load and nothing is answered")

MMDM_BIND(open_motion, motion_this_call_names, nullptr, declare_motion_loaded_data,
          "load a VMD's bone, morph and IK keys into the current model, shifting every key by the cursor frame "
          "and replacing keys that land on the same frame; answer the file's bone, morph and IK key counts, "
          "skipped camera keys and warnings")

MMDM_BIND(open_camera, camera_track_this_call_names, nullptr, declare_camera_loaded_data,
          "load a VMD's camera track into the scene, shifting every key by the cursor frame and replacing keys "
          "that land on the same frame; answer the file's camera key count and skipped bone and morph keys")

}
}
