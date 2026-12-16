#include "session/edit_data_write.h"
#include "session/view_write.h"
#include "core/model_asset.h"
#include "core/project_value.h"
#include "core/value_doors.h"
#include "io/nanoem_support.h"
#include "operators/answer.h"
#include "operators/derived_store.h"
#include "operators/door_internal.h"
#include "operators/file_calls.h"
#include "operators/model_files.h"
#include "operators/motion_files.h"
#include "operators/operator.h"
#include "operators/state.h"
#include "operators/values.h"
#include "operators/write_gates.h"
#include "physics/physics_profile_load.h"
#include "format/project_format.h"
#include "operators/project_file.h"
#include "operators/text_lists.h"
#include "core/text_builder.h"
#include "io/text_spelling.h"

#include <cstdint>
#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace operators {

namespace {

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
AnswerWith<EditData, session::View> fresh_project(const op::new_project &params, ReportTo<NewProjectReport> output,
                                                  const EditData &edit, const session::View &view,
                                                  const session::EditStack &, State &state) {
    AnswerWith<EditData, session::View> answer;
    const bool aspect_named = static_cast<bool>(params.camera_aspect);
    float aspect = edit.project().viewport().camera_aspect;
    if (aspect_named) {
        const double asked = *params.camera_aspect;
        if (!(asked > 0.0))
            return keep_both(std::move(answer), edit, view,
                             TextBuilder()
                                 .literal("new_project: refusing: the camera aspect ")
                                 .number(asked)
                                 .literal(" is not a width over height (it must be greater than 0); nothing was"
                                          " opened"));
        aspect = static_cast<float>(asked);
    }
    const EditData fresh = empty_project_of_this_run(edit.project(), aspect);
    state.project_path.clear();
    state.save_point.identity = fresh.identity();
    NewProjectReport report;
    report.instances = static_cast<long long>(fresh.models());
    report.camera_keys = static_cast<long long>(fresh.camera_keys().size());
    report.start_frame = static_cast<long long>(fresh.start_frame());
    report.max_key_frame = static_cast<long long>(max_key_frame(fresh));
    report.profile = fresh.project().session().profile;
    report.physics = fresh.project().session().physics;
    report.aspect_named = aspect_named;
    report.camera_aspect = fresh.project().viewport().camera_aspect;
    output(std::move(report));
    answer.edit() = fresh;
    answer.view() = session::birth_view(fresh.start_frame(), state.real_window);
    return answer;
}

AnswerWith<EditData, session::View> project_this_call_names(const op::open_project &params,
                                                            ReportTo<OpenedProjectReport> output, const EditData &edit,
                                                            const session::View &view, const session::EditStack &,
                                                            State &state) {
    AnswerWith<EditData, session::View> answer;
    const std::string path{*params.path};
    if (path.empty())
        return keep_both(std::move(answer), edit, view,
                         TextBuilder().literal("open_project: refusing: this call names no path, and a"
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
    OpenedProjectReport report;
    report.path = path;
    report.instances = static_cast<long long>(answer.edit().models());
    report.camera_keys = static_cast<long long>(answer.edit().camera_keys().size());
    report.start_frame = static_cast<long long>(answer.edit().start_frame());
    report.max_key_frame = static_cast<long long>(max_key_frame(answer.edit()));
    output(std::move(report));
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
AnswerWith<EditData> motion_this_call_names(const op::open_motion &params, ReportTo<LoadedMotionReport> output,
                                            const EditData &edit, const session::View &view,
                                            const session::EditStack &) {
    AnswerWith<EditData> answer;
    const std::string path{*params.path};
    if (path.empty())
        return keep_edit_data(std::move(answer), edit,
                              TextBuilder().literal("open_motion: refusing: this call names no path, and a motion"
                                                    " is read from a file - name one (nothing was added: the model"
                                                    " the selection stands on keeps the motion it already had)"));
    const session::CurrentModel standing = current_model(edit, view);
    if (!standing.present) {
        if (edit.models() == 0)
            return keep_edit_data(
                std::move(answer), edit,
                TextBuilder()
                    .literal("open_motion: refusing: opening motion ")
                    .literal(io::quote(path))
                    .literal(": this scene holds no model instance at all - what is missing is a model, because a"
                             " motion is the key set of one model and there is none here to hold these keys")
                    .literal(kNoKeyWasWritten));
        return keep_edit_data(
            std::move(answer), edit,
            TextBuilder()
                .literal("open_motion: refusing: opening motion ")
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
    EditData landing = std::move(written.value);
    answer.edit() = landing;
    LoadedMotionReport report;
    report.path = path;
    report.model = static_cast<long long>(standing.index);
    report.identity = model_identity_cell(landing, standing.index);
    report.bone_keys = static_cast<long long>(read.motion.bone_keyframe_count());
    report.morph_keys = static_cast<long long>(read.motion.morph_keyframe_count());
    report.ik_keys = static_cast<long long>(read.motion.ik_keyframe_count());
    report.shift_frames = static_cast<long long>(shift);
    report.skipped_camera_keys = static_cast<long long>(read.camera.camera_keyframes.size());
    report.warnings.reserve(read.warnings.size());
    for (const LoadWarning &warning : read.warnings)
        report.warnings.push_back(MotionWarningReport{warning.code, warning.message});
    report.start_frame = static_cast<long long>(landing.start_frame());
    report.max_key_frame = static_cast<long long>(max_key_frame(landing));
    report.instances = static_cast<long long>(landing.models());
    output(std::move(report));
    return answer;
}

//   A VMD's camera track, onto the scene: the file is read with no model behind it, because a camera key belongs to the
//   scene and this call has to work in one that holds no model at all.
AnswerWith<EditData> camera_track_this_call_names(const op::open_camera &params, ReportTo<LoadedCameraReport> output,
                                                  const EditData &edit, const session::View &view,
                                                  const session::EditStack &) {
    AnswerWith<EditData> answer;
    const std::string path{*params.path};
    if (path.empty())
        return keep_edit_data(std::move(answer), edit,
                              TextBuilder().literal("open_camera: refusing: it has to name the .vmd whose camera"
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
    EditData landing = std::move(written.value);
    answer.edit() = landing;
    LoadedCameraReport report;
    report.path = path;
    report.camera_keys = static_cast<long long>(write.keys.size());
    report.shift_frames = static_cast<long long>(shift);
    report.start_frame = static_cast<long long>(landing.start_frame());
    report.max_key_frame = static_cast<long long>(max_key_frame(landing));
    report.skipped_bone_keys = static_cast<long long>(read.motion.bone_keyframe_count());
    report.skipped_morph_keys = static_cast<long long>(read.motion.morph_keyframe_count());
    report.instances = static_cast<long long>(landing.models());
    output(std::move(report));
    return answer;
}

}

void NewProjectReport::write(OperatorData data) const {
    data.key("instances").integer(instances);
    data.key("camera_keys").integer(camera_keys);
    data.key("start_frame").integer(start_frame);
    data.key("max_key_frame").integer(max_key_frame);
    data.key("profile").text(profile);
    data.key("physics").truth(physics);
    data.when(aspect_named).key("camera_aspect").number(camera_aspect);
}

void OpenedProjectReport::write(OperatorData data) const {
    data.key("path").text(path);
    data.key("instances").integer(instances);
    data.key("camera_keys").integer(camera_keys);
    data.key("start_frame").integer(start_frame);
    data.key("max_key_frame").integer(max_key_frame);
}

void LoadedMotionReport::write(OperatorData data) const {
    data.key("path").text(path);
    data.key("model").integer(model);
    data.key("identity").text(identity);
    data.key("bone_keys").integer(bone_keys);
    data.key("morph_keys").integer(morph_keys);
    data.key("ik_keys").integer(ik_keys);
    data.key("shift_frames").integer(shift_frames);
    data.key("skipped_camera_keys").integer(skipped_camera_keys);
    data.key("warnings").begin_array();
    for (const MotionWarningReport &warning : data.each(warnings)) {
        data.begin_object();
        data.key("code").text(warning.code);
        data.key("message").text(warning.message);
        data.end_object();
    }
    data.end_array();
    data.key("start_frame").integer(start_frame);
    data.key("max_key_frame").integer(max_key_frame);
    data.key("instances").integer(instances);
}

void LoadedCameraReport::write(OperatorData data) const {
    data.key("path").text(path);
    data.key("camera_keys").integer(camera_keys);
    data.key("shift_frames").integer(shift_frames);
    data.key("start_frame").integer(start_frame);
    data.key("max_key_frame").integer(max_key_frame);
    data.key("skipped_bone_keys").integer(skipped_bone_keys);
    data.key("skipped_morph_keys").integer(skipped_morph_keys);
    data.key("instances").integer(instances);
}

MMDM_BIND(new_project, fresh_project, nullptr, declare_report<Report>,
          "clear the session to an empty project: 0 model instance(s), 0 camera key(s), this run's physics"
          " shape, the project path cleared and the save point at the new value, and the view born again - the"
          " cursor on the frame the new edit data begins at, on the preview this run is born with. The camera"
          " aspect a call names is the one the empty edit data is laid out by, and a number that is not a width"
          " over height is refused by name; a call that names none answers exactly the cells it always did."
          " Its data is the edit data it stands on: instances, camera_keys, start_frame, max_key_frame, profile"
          " and physics, and camera_aspect when the call named one")

MMDM_BIND(open_project, project_this_call_names, nullptr, declare_report<Report>,
          "open a project file as the session. Every model reference the file names is"
          " read; a reference this call cannot read refuses the whole load. The selection lands on a model of"
          " the edit data this call opened - the one it already stood on while the edit data carries that"
          " identity, and the edit data's first model otherwise - so a session that has just opened a project"
          " stands on a model and every reading of the model is answerable; the cursor, the preview and the"
          " panels are the ones this session already had. Its data is the edit data it stands on: path,"
          " instances, camera_keys, start_frame and max_key_frame")

MMDM_BIND(open_motion, motion_this_call_names, nullptr, declare_report<Report>,
          "load a VMD's bone, morph and IK keys into the current model, folded into the action it"
          " already carries: tracks are matched by name, and every key is shifted so that the file's frame"
          " zero lands on the CURRENT frame - the current frame is the base of the import, never the"
          " edit data's start frame; a key that lands where an old key stands replaces that record. The"
          " models around it keep"
          " their own actions, and the camera keys the file carries are left out and counted (a camera"
          " track belongs to the scene and has its own door, open_camera). An import that would carry a key"
          " past the highest frame a frame number holds is refused whole."
          " Its data says what landed: path, model, identity, bone_keys, morph_keys and ik_keys for the"
          " keys this import brought, shift_frames for how far every one of them moved, start_frame,"
          " max_key_frame,"
          " instances, skipped_camera_keys for the keys of the file this door does not load, and warnings -"
          " the lines the reader said about the file (an empty list when it said none), such as a header"
          " name that does not match this model or tracks this model has no bone or morph for")

MMDM_BIND(open_camera, camera_track_this_call_names, nullptr, declare_report<Report>,
          "open the camera track of a VMD as this scene's camera track: the keys land on the SCENE, which is"
          " what the viewport and the pick sample, so this works in a scene that holds no model at all and"
          " not one key of any model is touched. A scene has one camera track, and this one is folded onto"
          " the track that was there: every key moves by as many frames as the cursor stands on, and a key"
          " that lands at a frame the track already has replaces that record. An import that would carry a"
          " key past the highest frame a frame number holds is refused whole. A file that also carries bone"
          " and morph keys drops them and the answer counts them - the door for those is open_motion. Its"
          " data says what landed: path, camera_keys for the keys this import"
          " brought, shift_frames for how far every one of them moved, start_frame, max_key_frame,"
          " instances, and skipped_bone_keys / skipped_morph_keys for the keys of the file this door does"
          " not load")

}
}
