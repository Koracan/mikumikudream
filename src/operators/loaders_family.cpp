#include "operators/loaders_family.h"

#include "session/edit_data_write.h"
#include "session/view_write.h"
#include "core/model_asset.h"
#include "core/project_value.h"
#include "core/value_doors.h"
#include "io/nanoem_support.h"
#include "operators/answer.h"
#include "operators/derived_store.h"
#include "operators/model_files.h"
#include "operators/motion_files.h"
#include "operators/operator.h"
#include "operators/registry.h"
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

//   An empty document that keeps this run's own physics shape: a project made inside a run is stepped by the profile,
//   the substep count and the stepper the run already stands on; every other cell is a new document's own, except the
//   camera aspect a call names.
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

//   The document a project file holds. Every reference the file names is read before the value is handed back: a file
//   this call cannot read refuses the whole load, because taking the readable ones would silently drop models from the
//   scene it says it has.
ProjectLoad document_a_project_file_holds(const std::string &path) {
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
    std::string document_error;
    if (!format::read_project(bytes, &doc, &document_error)) {
        load.problem = TextBuilder()
                           .literal("opening project ")
                           .literal(io::quote(path))
                           .literal(" failed: ")
                           .literal(document_error)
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

//   The facts every loader of a whole document answers with: the counts it used to spell out, and the timeline it stands
//   on. A loader of keys instead writes the counts of the keys it landed and of the ones it left out.
void write_document_data(OperatorData data, const EditData &value) {
    data.key("instances").integer(static_cast<long long>(value.models()));
    data.key("camera_keys").integer(static_cast<long long>(value.camera_keys().size()));
    data.key("start_frame").integer(static_cast<long long>(value.start_frame()));
    data.key("max_key_frame").integer(static_cast<long long>(max_key_frame(value)));
}

//   The document a new project stands on, and the camera aspect only when the call named one: a call that named none
//   answers exactly the cells it always did.
void write_new_project_data(OperatorData data, const EditData &fresh, bool aspect_named) {
    write_document_data(data, fresh);
    data.key("profile").text(fresh.project().session().profile);
    data.key("physics").truth(fresh.project().session().physics);
    if (aspect_named)
        data.key("camera_aspect").number(fresh.project().viewport().camera_aspect);
}

void write_opened_project_data(OperatorData data, const std::string &path, const EditData &opened) {
    data.key("path").text(path);
    write_document_data(data, opened);
}

//   The document a new project stands on, and the view born with it: a session that takes a new document stands where
//   that document begins, and the preview is the one this run's shape draws, exactly as the session was born the first
//   time. A view kept from the document before would leave the cursor on a frame the new document does not begin at.
AnswerWith<EditData, session::View> new_project(const Params &params, OperatorData data, const EditData &edit,
                                                const session::View &view, const session::EditStack &, State &state) {
    AnswerWith<EditData, session::View> answer;
    const bool aspect_named = param_named(params, "camera_aspect");
    float aspect = edit.project().viewport().camera_aspect;
    if (aspect_named) {
        const double asked = param_number(params, "camera_aspect");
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
    write_new_project_data(data, fresh, aspect_named);
    answer.edit() = fresh;
    answer.view() = session::birth_view(fresh.start_frame(), state.real_window);
    return answer;
}

AnswerWith<EditData, session::View> project_this_call_names(const Params &params, OperatorData data,
                                                            const EditData &edit, const session::View &view,
                                                            const session::EditStack &, State &state) {
    AnswerWith<EditData, session::View> answer;
    const std::string path{param_text(params, "path")};
    if (path.empty())
        return keep_both(std::move(answer), edit, view,
                         TextBuilder().literal("open_project: refusing: this call names no path, and a"
                                               " project is read from a file - name one (nothing was read,"
                                               " and the project that is open is kept as it was)"));
    ProjectLoad load = document_a_project_file_holds(path);
    if (!load.problem.empty())
        return keep_both(std::move(answer), edit, view,
                         TextBuilder()
                             .literal(load.problem)
                             .literal(" (the project that is open is kept as it was: not one of its cells was"
                                      " touched)"));
    state.project_path = path;
    state.save_point.identity = load.edit.identity();
    answer.edit() = std::move(load.edit);
    answer.view() = view_on_the_document(answer.edit(), view);
    write_opened_project_data(data, path, answer.edit());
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
void write_loaded_motion_data(OperatorData data, const std::string &path, std::size_t model,
                              const std::string &identity, std::size_t bone_keys, std::size_t morph_keys,
                              std::size_t ik_keys, FrameIndex shift, std::size_t skipped_camera_keys,
                              const EditData &landing, const std::vector<LoadWarning> &warnings) {
    data.key("path").text(path);
    data.key("model").integer(static_cast<long long>(model));
    data.key("identity").text(identity);
    data.key("bone_keys").integer(static_cast<long long>(bone_keys));
    data.key("morph_keys").integer(static_cast<long long>(morph_keys));
    data.key("ik_keys").integer(static_cast<long long>(ik_keys));
    data.key("shift_frames").integer(static_cast<long long>(shift));
    data.key("skipped_camera_keys").integer(static_cast<long long>(skipped_camera_keys));
    data.key("warnings").begin_array();
    for (const LoadWarning &warning : warnings) {
        data.begin_object();
        data.key("code").text(warning.code);
        data.key("message").text(warning.message);
        data.end_object();
    }
    data.end_array();
    data.key("start_frame").integer(static_cast<long long>(landing.start_frame()));
    data.key("max_key_frame").integer(static_cast<long long>(max_key_frame(landing)));
    data.key("instances").integer(static_cast<long long>(landing.models()));
}

void write_loaded_camera_data(OperatorData data, const std::string &path, std::size_t camera_keys, FrameIndex shift,
                              const EditData &landing, std::size_t skipped_bone_keys, std::size_t skipped_morph_keys) {
    data.key("path").text(path);
    data.key("camera_keys").integer(static_cast<long long>(camera_keys));
    data.key("shift_frames").integer(static_cast<long long>(shift));
    data.key("start_frame").integer(static_cast<long long>(landing.start_frame()));
    data.key("max_key_frame").integer(static_cast<long long>(max_key_frame(landing)));
    data.key("skipped_bone_keys").integer(static_cast<long long>(skipped_bone_keys));
    data.key("skipped_morph_keys").integer(static_cast<long long>(skipped_morph_keys));
    data.key("instances").integer(static_cast<long long>(landing.models()));
}

AnswerWith<EditData> motion_this_call_names(const Params &params, OperatorData data, const EditData &edit,
                                            const session::View &view, const session::EditStack &) {
    AnswerWith<EditData> answer;
    const std::string path{param_text(params, "path")};
    if (path.empty())
        return keep_document(std::move(answer), edit,
                             TextBuilder().literal("open_motion: refusing: this call names no path, and a motion"
                                                   " is read from a file - name one (nothing was added: the model"
                                                   " the selection stands on keeps the motion it already had)"));
    const session::CurrentModel standing = current_model(edit, view);
    if (!standing.present) {
        if (edit.models() == 0)
            return keep_document(
                std::move(answer), edit,
                TextBuilder()
                    .literal("open_motion: refusing: opening motion ")
                    .literal(io::quote(path))
                    .literal(": this scene holds no model instance at all - what is missing is a model, because a"
                             " motion is the key set of one model and there is none here to hold these keys")
                    .literal(kNoKeyWasWritten));
        return keep_document(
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
        return keep_document(std::move(answer), edit,
                             TextBuilder()
                                 .literal("opening motion ")
                                 .literal(io::quote(path))
                                 .literal(" failed: the model ")
                                 .integer(static_cast<long long>(standing.index))
                                 .literal(" of this scene has no asset this run parsed")
                                 .literal(kTheFileWasNotRead));
    const MotionFileRead read = halves_a_motion_file_holds(path, asset);
    if (!read.problem.empty())
        return keep_document(std::move(answer), edit,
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
        return keep_document(std::move(answer), edit,
                             TextBuilder()
                                 .literal("opening motion ")
                                 .literal(io::quote(path))
                                 .literal(" failed: ")
                                 .literal(written.problem)
                                 .literal(kNoKeyWasWritten));
    EditData landing = std::move(written.value);
    answer.edit() = landing;
    write_loaded_motion_data(data, path, standing.index, model_identity_cell(landing, standing.index),
                             read.motion.bone_keyframe_count(), read.motion.morph_keyframe_count(),
                             read.motion.ik_keyframe_count(), shift, read.camera.camera_keyframes.size(), landing,
                             read.warnings);
    return answer;
}

//   A VMD's camera track, onto the scene: the file is read with no model behind it, because a camera key belongs to the
//   scene and this call has to work in one that holds no model at all.
AnswerWith<EditData> camera_track_this_call_names(const Params &params, OperatorData data, const EditData &edit,
                                                  const session::View &view, const session::EditStack &) {
    AnswerWith<EditData> answer;
    const std::string path{param_text(params, "path")};
    if (path.empty())
        return keep_document(std::move(answer), edit,
                             TextBuilder().literal("open_camera: refusing: it has to name the .vmd whose camera"
                                                   " track this scene takes (an unnamed import would write"
                                                   " nothing and a green exit code would then be read as a track"
                                                   " that landed); nothing was done"));
    const MotionFileRead read = halves_a_motion_file_holds(path, nullptr);
    if (!read.problem.empty())
        return keep_document(std::move(answer), edit,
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
        return keep_document(std::move(answer), edit,
                             TextBuilder()
                                 .literal("opening the camera track of ")
                                 .literal(io::quote(path))
                                 .literal(" failed: ")
                                 .literal(written.problem)
                                 .literal(kNoKeyWasWritten));
    EditData landing = std::move(written.value);
    answer.edit() = landing;
    write_loaded_camera_data(data, path, write.keys.size(), shift, landing, read.motion.bone_keyframe_count(),
                             read.motion.morph_keyframe_count());
    return answer;
}

//   The face and the purity are read off the implementations, never written in a declaration: these lines are what
//   proves it.
static_assert(writes_of_implementation<decltype(&new_project)> == Writes{true, true, false});
static_assert(writes_of_implementation<decltype(&project_this_call_names)> == Writes{true, true, false});
static_assert(writes_of_implementation<decltype(&motion_this_call_names)> == Writes{true, false, false});
static_assert(writes_of_implementation<decltype(&camera_track_this_call_names)> == Writes{true, false, false});
//   A loader writes this layer's state (the project path and the save point), so the state is a parameter of each and
//   a pure implementation could not stand in for it.
static_assert(touches_state_of_implementation<decltype(&new_project)>);
static_assert(touches_state_of_implementation<decltype(&project_this_call_names)>);
//   The two motion loaders write no cell of this layer's state: a file brings keys into the value and moves neither the
//   project path nor the save point, so a state-taking implementation could not stand in for either of them.
static_assert(!touches_state_of_implementation<decltype(&motion_this_call_names)>);
static_assert(!touches_state_of_implementation<decltype(&camera_track_this_call_names)>);

template <class Implementation> Operator a_loader(const char *name, OperatorVisibility visibility, Implementation run) {
    Operator op{name, visibility};
    op.set_implementation(run);
    return op;
}

}

void register_loaders_family() {
    Operator fresh = a_loader("new_project", OperatorVisibility::Visible, new_project);
    fresh.summary =
        "clear the session to an empty project: 0 model instance(s), 0 camera key(s), this run's physics"
        " shape, the project path cleared and the save point at the new value, and the view born again - the"
        " cursor on the frame the new document begins at, on the preview this run is born with. The camera"
        " aspect a call names is the one the empty document is laid out by, and a number that is not a width"
        " over height is refused by name; a call that names none answers exactly the cells it always did."
        " Its data is the document it stands on: instances, camera_keys, start_frame, max_key_frame, profile"
        " and physics, and camera_aspect when the call named one";
    fresh.params = {OperatorParam{"camera_aspect", false,
                                  "the width over height the scene camera of the new document is laid out by; it has to"
                                  " be greater than 0",
                                  "", ParamType::Number, false}};
    fresh.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_new_project_data(data, EditData{}, false);
        write_new_project_data(data, EditData{}, true);
    };
    add_operator(fresh);

    Operator project = a_loader("open_project", OperatorVisibility::Visible, project_this_call_names);
    project.summary =
        "open a project file as the session: open_project(path). Every model reference the file names is"
        " read; a reference this call cannot read refuses the whole load. The selection lands on a model of"
        " the document this call opened - the one it already stood on while the document carries that"
        " identity, and the document's first model otherwise - so a session that has just opened a project"
        " stands on a model and every reading of the model is answerable; the cursor, the preview and the"
        " panels are the ones this session already had. Its data is the document it stands on: path,"
        " instances, camera_keys, start_frame and max_key_frame";
    project.params = {
        OperatorParam{"path", true, "the project file to open as the session", "", ParamType::Text, false}};
    project.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_opened_project_data(data, std::string(), EditData{});
    };
    add_operator(project);

    Operator motion = a_loader("open_motion", OperatorVisibility::Visible, motion_this_call_names);
    motion.summary = "load a VMD's bone, morph and IK keys into the current model, folded into the action it"
                     " already carries: tracks are matched by name, and every key is shifted so that the file's frame"
                     " zero lands on the CURRENT frame - the current frame is the base of the import, never the"
                     " document's start frame; a key that lands where an old key stands replaces that record. The"
                     " models around it keep"
                     " their own actions, and the camera keys the file carries are left out and counted (a camera"
                     " track belongs to the scene and has its own door, open_camera). An import that would carry a key"
                     " past the highest frame a frame number holds is refused whole: open_motion(path)."
                     " Its data says what landed: path, model, identity, bone_keys, morph_keys and ik_keys for the"
                     " keys this import brought, shift_frames for how far every one of them moved, start_frame,"
                     " max_key_frame,"
                     " instances, skipped_camera_keys for the keys of the file this door does not load, and warnings -"
                     " the lines the reader said about the file (an empty list when it said none), such as a header"
                     " name that does not match this model or tracks this model has no bone or morph for";
    motion.params = {OperatorParam{"path", true,
                                   "the VMD whose bone, morph and IK keys land on the model this scene is on; the"
                                   " camera keys it carries are left out, and the answer names how many",
                                   "", ParamType::Text, false}};
    motion.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_loaded_motion_data(data, std::string(), 0, std::string(), 0, 0, 0, 0, 0, EditData{},
                                 std::vector<LoadWarning>(1));
    };
    add_operator(motion);

    Operator camera = a_loader("open_camera", OperatorVisibility::Visible, camera_track_this_call_names);
    camera.summary = "open the camera track of a VMD as this scene's camera track: the keys land on the SCENE, which is"
                     " what the viewport and the pick sample, so this works in a scene that holds no model at all and"
                     " not one key of any model is touched. A scene has one camera track, and this one is folded onto"
                     " the track that was there: every key moves by as many frames as the cursor stands on, and a key"
                     " that lands at a frame the track already has replaces that record. An import that would carry a"
                     " key past the highest frame a frame number holds is refused whole. A file that also carries bone"
                     " and morph keys drops them and the answer counts them - the door for those is open_motion. Its"
                     " data says what landed: path, camera_keys for the keys this import"
                     " brought, shift_frames for how far every one of them moved, start_frame, max_key_frame,"
                     " instances, and skipped_bone_keys / skipped_morph_keys for the keys of the file this door does"
                     " not load: open_camera(path)";
    camera.params = {OperatorParam{"path", true,
                                   "the VMD whose camera track this scene takes; the file's bone and morph keys are"
                                   " left out, and the answer names how many of each",
                                   "", ParamType::Text, false}};
    camera.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_loaded_camera_data(data, std::string(), 0, 0, EditData{}, 0, 0);
    };
    add_operator(camera);
}

}
}
