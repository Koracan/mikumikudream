#include "operators/loaders_family.h"

#include "session/edit_data_write.h"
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
#include "operators/project_file.h"
#include "io/text_spelling.h"

#include <cstdint>
#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace operators {

namespace {

//   The two spellings this layer needs and the old session header owns: it declares them beside the session class the
//   new layers exist to replace, so they are written here as the names a value carries, until that header dies.
constexpr const char *kTheNoPhysicsSpelling = "none";
constexpr const char *kTheGraphCameInWithTheProject = "project";

std::string joined(const std::vector<std::string> &lines) {
    std::string out;
    for (const std::string &line : lines)
        out += (out.empty() ? "" : " | ") + line;
    return out;
}

//   An empty document that keeps this run's own physics shape: a project made inside a run is stepped by the profile,
//   the substep count and the stepper the run already stands on; every other cell is a new document's own.
//   The writes below build a document out of a file or out of the shape a call names; they are not edits of the value
//   the session holds, so they make no step of their own: a load is one step, and the cells it wrote are the value.
EditData empty_project_of_this_run(const ProjectValue &run) {
    const EditData fresh;
    const ProjectValue shaped =
        project_with_the_run_options(fresh.project(), fresh.project().viewport().camera_aspect, run.session().profile,
                                     run.session().substeps, run.session().physics);
    return write_the_project(fresh, shaped);
}

struct SessionShape {
    FrameIndex start = 0;
    bool end_named = false;
    FrameIndex end = 0;
    std::string profile;
    int substeps = 0;
    bool physics = true;
    float aspect = 1.0f;
};

//   The shape a call names, written over the cells an empty document already carries: a cell the call leaves out keeps
//   the default that document has. The profile is read here because the substep count and the stepper are its answers.
std::string shape_this_call_names(const Params &params, SessionShape *shape) {
    const ProjectValue fresh;
    shape->start = fresh.timeline().start_frame();
    shape->end = shape->start;
    shape->profile = fresh.session().profile;
    shape->substeps = fresh.session().substeps;
    shape->physics = fresh.session().physics;
    shape->aspect = fresh.viewport().camera_aspect;

    int start = shape->start;
    (void)param_integer(params, "open_session", "start", &start);
    if (start < 0)
        return "open_session: refusing: the start frame " + std::to_string(start) +
               " is negative, and a timeline counts whole frames from 0; nothing was opened";
    shape->start = start;
    shape->end = start;
    if (param_named(params, "end")) {
        int end = 0;
        (void)param_integer(params, "open_session", "end", &end);
        if (end < start)
            return "open_session: refusing: the end frame " + std::to_string(end) +
                   " is earlier than the start frame " + std::to_string(start) + "; nothing was opened";
        shape->end_named = true;
        shape->end = end;
    }
    double aspect = shape->aspect;
    if (param_named(params, "camera_aspect"))
        (void)param_number(params, "open_session", "camera_aspect", &aspect);
    if (!(aspect > 0.0))
        return "open_session: refusing: the camera aspect " + std::to_string(aspect) +
               " is not a width over height (it must be greater than 0); nothing was opened";
    shape->aspect = static_cast<float>(aspect);
    if (param_named(params, "profile")) {
        const std::string named = param_text(params, "profile");
        if (named == kTheNoPhysicsSpelling)
            shape->physics = false;
        else if (!named.empty())
            shape->profile = named;
    }
    const bool substeps_named = param_named(params, "substeps");
    if (substeps_named) {
        int substeps = 0;
        (void)param_integer(params, "open_session", "substeps", &substeps);
        if (substeps <= 0)
            return "open_session: refusing: " + std::to_string(substeps) +
                   " substep(s) per frame is not a count, and the substep count is part of the physical"
                   " discretisation; nothing was opened";
        shape->substeps = substeps;
    }
    if (!shape->physics)
        return {};
    const PhysicsProfileLoad loaded = resolve_physics_profile(shape->profile);
    if (!loaded.ok())
        return "open_session: refusing: the physics profile " + io::quote(shape->profile) +
               " cannot be used:" + joined(loaded.errors) + "; nothing was opened";
    if (!substeps_named) {
        shape->substeps = loaded.profile.substeps;
        return {};
    }
    if (!loaded.profile.allows_substeps(shape->substeps))
        return "open_session: refusing: " + std::to_string(shape->substeps) +
               " substep(s) per frame is not allowed by the profile " + io::quote(loaded.profile.name) + " (allowed " +
               loaded.profile.allowed_substeps_text() + "); nothing was opened";
    return {};
}

EditData empty_session_of(const SessionShape &shape) {
    const EditData fresh;
    const ProjectValue timed = project_with_the_timeline(
        fresh.project(), TimelineValue(shape.start, kTimelineFPS, shape.end_named, shape.end));
    const ProjectValue shaped =
        project_with_the_run_options(timed, shape.aspect, shape.profile, shape.substeps, shape.physics);
    return value_with_its_ends_settled(write_the_project(fresh, shaped));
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
        load.problem = "opening project " + io::quote(path) + " failed: the file cannot be read:" + read_error;
        return load;
    }
    values::ProjectDocument doc;
    std::string document_error;
    if (!values::project_read(std::string(bytes.begin(), bytes.end()), &doc, &document_error)) {
        load.problem = "opening project " + io::quote(path) + " failed: " + document_error;
        return load;
    }
    if (doc.fps != kTimelineFPS) {
        load.problem = "opening project " + io::quote(path) + " failed: its timeline.fps= is " +
                       std::to_string(doc.fps) + ", and this build has one implementation of frame number -> time (" +
                       std::to_string(kTimelineFPS) + "); reading these frame numbers by another fps is refused";
        return load;
    }
    EditData value;
    const FrameIndex start = static_cast<FrameIndex>(doc.start_frame);
    //   The two end numbers are the whole of what a file says about the timeline's end, and a saved document writes
    //   them as "the end it stands on" and "the end its keys reach": they are equal when the end follows the keys, so
    //   they differ exactly when this document pinned its end, and then the first one is the pinned frame.
    const bool pinned = doc.end_record != doc.end_live;
    //   The file's own start frame goes in here so that every number read below is read against it; the end is
    //   settled at the bottom, once every key is in.
    const ProjectValue project(TimelineValue(start, kTimelineFPS, pinned, start), value.project().identity_cursor(),
                               doc.gravity, doc.objects, doc.viewport, doc.session, doc.unknown, doc.transform_unknown,
                               doc.timeline_unknown, doc.scene_unknown, doc.end_record, doc.end_live);
    value = write_the_project(value, project);
    if (!doc.scene_camera_keys.empty()) {
        CameraTrackWrite track;
        track.keys = doc.scene_camera_keys;
        track.source = "project(" + path + ")";
        value = write_the_camera_track(value, track);
    }
    std::vector<std::string> unreadable;
    for (std::size_t index = 0; index < doc.models.size(); index++) {
        const values::ProjectModel &record = doc.models[index];
        ModelFileCells cells;
        cells.path = values::project_resolve_reference(path, record.reference);
        cells.reference = record.reference;
        cells.motion_source = record.motion_source.empty()
                                  ? std::string()
                                  : values::project_resolve_reference(path, record.motion_source);
        cells.unknown = record.unknown;
        cells.transform = record.transform;
        cells.motion = value_of_a_loaded_motion(record.motion);
        if (record.graph.present)
            cells.graph = GraphValue(record.graph.bytes, record.graph.source, kTheGraphCameInWithTheProject);
        const ModelFileRead read = model_a_file_holds(cells);
        if (read.asset == nullptr) {
            unreadable.push_back("scene.models[" + std::to_string(index) + "] reference " +
                                 io::quote(record.reference) + " (resolved to " + io::quote(cells.path) +
                                 ") cannot be read:" + read.problem);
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
            load.problem = "opening project " + io::quote(path) + " failed: scene.models[" + std::to_string(index) +
                           "] cannot be added:" + add_error;
            return load;
        }
        value = std::move(landed);
    }
    if (!unreadable.empty()) {
        load.problem = "opening project " + io::quote(path) + " failed: the file names " +
                       std::to_string(doc.models.size()) + " model reference(s) and " +
                       std::to_string(unreadable.size()) + " of them cannot be read: " + joined(unreadable) +
                       " (every reference the file names has to be loaded: taking only the ones that happen to be"
                       " readable would be a silent downgrade of the scene)";
        return load;
    }
    //   The end is decided once every key is in: the keys' reach decides it unless the file pinned it, and both
    //   numbers go in through the one settle every write that can move a key goes through.
    const FrameIndex live = live_end_of(value);
    const FrameIndex end = pinned ? static_cast<FrameIndex>(doc.end_record) : live;
    const ProjectValue timed =
        project_with_the_timeline(value.project(), TimelineValue(start, kTimelineFPS, pinned, end));
    value = value_with_its_ends_settled(write_the_project(value, timed));
    load.edit = std::move(value);
    return load;
}

//   The facts every loader of a whole document answers with: the counts it used to spell out, and the timeline it stands
//   on. A loader of keys instead writes the counts of the keys it landed and of the ones it left out.
void write_the_document_data(OperatorData data, const EditData &value) {
    data.key("instances").integer(static_cast<long long>(value.models()));
    data.key("camera_keys").integer(static_cast<long long>(value.camera_keys().size()));
    data.key("start_frame").integer(static_cast<long long>(value.start_frame()));
    data.key("end_frame").integer(static_cast<long long>(timeline_end(value)));
    data.key("end_pinned").truth(value.project().timeline().end_pinned());
}

void write_the_new_project_data(OperatorData data, const EditData &fresh) {
    write_the_document_data(data, fresh);
    data.key("profile").text(fresh.project().session().profile);
    data.key("physics").truth(fresh.project().session().physics);
}

void write_the_opened_session_data(OperatorData data, const EditData &opened) {
    write_the_document_data(data, opened);
    data.key("profile").text(opened.project().session().profile);
    data.key("substeps").integer(opened.project().session().substeps);
    data.key("physics").truth(opened.project().session().physics);
}

void write_the_opened_project_data(OperatorData data, const std::string &path, const EditData &opened) {
    data.key("path").text(path);
    write_the_document_data(data, opened);
}

AnswerWith<EditData> new_project(const Params &, OperatorData data, const EditData &edit, const session::View &,
                                 const session::EditStack &, State &state) {
    const EditData fresh = empty_project_of_this_run(edit.project());
    state.project_path.clear();
    state.save_point.identity = fresh.identity();
    write_the_new_project_data(data, fresh);
    return AnswerWith<EditData>(fresh);
}

AnswerWith<EditData> session_this_call_names(const Params &params, OperatorData data, const EditData &edit,
                                             const session::View &, const session::EditStack &, State &state) {
    AnswerWith<EditData> answer;
    SessionShape shape;
    const std::string problem = shape_this_call_names(params, &shape);
    if (!problem.empty())
        return keep_the_document(std::move(answer), edit, problem);
    const EditData opened = empty_session_of(shape);
    state.project_path.clear();
    state.save_point.identity = opened.identity();
    write_the_opened_session_data(data, opened);
    answer.edit() = opened;
    return answer;
}

AnswerWith<EditData> project_this_call_names(const Params &params, OperatorData data, const EditData &edit,
                                             const session::View &, const session::EditStack &, State &state) {
    AnswerWith<EditData> answer;
    const std::string path = param_text(params, "path");
    if (path.empty())
        return keep_the_document(std::move(answer), edit,
                                 "open_project: refusing: this call names no path, and a project is read from a file -"
                                 " name one (nothing was read, and the project that is open is kept as it was)");
    ProjectLoad load = document_a_project_file_holds(path);
    if (!load.problem.empty())
        return keep_the_document(std::move(answer), edit,
                                 load.problem + " (the project that is open is kept as it was: not one of its cells"
                                                " was touched)");
    state.project_path = path;
    state.save_point.identity = load.edit.identity();
    answer.edit() = std::move(load.edit);
    write_the_opened_project_data(data, path, answer.edit());
    return answer;
}

//   A file that cannot be read is refused before anything is written, and the sentence has to say so: the motion or the
//   camera track the value carries is the one it carried when the call came in.
constexpr const char *kTheFileWasNotRead =
    " (nothing was changed: the file is read before anything is written, and not one byte of the value was written)";

//   A VMD's bone and morph keys, into the motion of the model the selection stands on. The asset is the one the store
//   parsed for that model, so the file's tracks are matched against the skeleton this value was built on.
void write_the_loaded_motion_data(OperatorData data, const std::string &path, std::size_t model,
                                  const std::string &identity, std::size_t bone_keys, std::size_t morph_keys,
                                  std::size_t skipped_camera_keys, const EditData &landing) {
    data.key("path").text(path);
    data.key("model").integer(static_cast<long long>(model));
    data.key("identity").text(identity);
    data.key("bone_keys").integer(static_cast<long long>(bone_keys));
    data.key("morph_keys").integer(static_cast<long long>(morph_keys));
    data.key("skipped_camera_keys").integer(static_cast<long long>(skipped_camera_keys));
    data.key("start_frame").integer(static_cast<long long>(landing.start_frame()));
    data.key("end_frame").integer(static_cast<long long>(timeline_end(landing)));
    data.key("instances").integer(static_cast<long long>(landing.models()));
}

void write_the_loaded_camera_data(OperatorData data, const std::string &path, const EditData &landing,
                                  std::size_t skipped_bone_keys, std::size_t skipped_morph_keys) {
    data.key("path").text(path);
    data.key("camera_keys").integer(static_cast<long long>(landing.camera_keys().size()));
    data.key("start_frame").integer(static_cast<long long>(landing.start_frame()));
    data.key("end_frame").integer(static_cast<long long>(timeline_end(landing)));
    data.key("skipped_bone_keys").integer(static_cast<long long>(skipped_bone_keys));
    data.key("skipped_morph_keys").integer(static_cast<long long>(skipped_morph_keys));
    data.key("instances").integer(static_cast<long long>(landing.models()));
}

AnswerWith<EditData> motion_this_call_names(const Params &params, OperatorData data, const EditData &edit,
                                            const session::View &view, const session::EditStack &) {
    AnswerWith<EditData> answer;
    const std::string path = param_text(params, "path");
    if (path.empty())
        return keep_the_document(std::move(answer), edit,
                                 "open_motion: refusing: this call names no path, and a motion is read from a file -"
                                 " name one (nothing was added: the model the selection stands on keeps the motion it"
                                 " already had)");
    const session::CurrentModel standing = current_model(edit, view);
    if (!standing.present)
        return keep_the_document(
            std::move(answer), edit,
            "open_motion: refusing: opening motion " + io::quote(path) + ": " +
                (edit.models() == 0
                     ? std::string("this scene holds no model instance at all - what is missing is a model, because a"
                                   " motion is the key set of one model and there is none here to hold these keys")
                     : ("this scene holds " + std::to_string(edit.models()) +
                        " model instance(s) and the selection stands on none of them - what is missing is the current"
                        " model, the one cell a motion lands on (click the row of the model these keys belong to, or"
                        " import that .pmx, and the selection stands on it again)")) +
                "; nothing was changed (not one key was written and the undo stack did not move)");
    const ModelAsset *asset = asset_of(edit, standing.index);
    if (asset == nullptr)
        return keep_the_document(std::move(answer), edit,
                                 "opening motion " + io::quote(path) + " failed: the model " +
                                     std::to_string(standing.index) + " of this scene has no asset this run parsed" +
                                     kTheFileWasNotRead);
    const MotionFileRead read = halves_a_motion_file_holds(path, asset);
    if (!read.problem.empty())
        return keep_the_document(std::move(answer), edit,
                                 "opening motion " + io::quote(path) + " failed:" + read.problem + kTheFileWasNotRead);
    MotionWrite write;
    write.model = standing.index;
    write.motion = value_of_a_loaded_motion(read.motion);
    write.motion_source = path;
    WrittenEdit written = a_motion_written(edit, write);
    if (!written.landed())
        return keep_the_document(std::move(answer), edit,
                                 "opening motion " + io::quote(path) + " failed:" + written.problem +
                                     kTheFileWasNotRead);
    EditData landing = value_with_its_ends_settled(std::move(written.value));
    answer.edit() = landing;
    const ModelValue *landed = landing.model_at(standing.index);
    const std::size_t bone_keys = landed == nullptr ? 0 : landed->motion().bone_keyframe_count();
    const std::size_t morph_keys = landed == nullptr ? 0 : landed->motion().morph_keyframe_count();
    write_the_loaded_motion_data(data, path, standing.index, model_identity_cell(landing, standing.index), bone_keys,
                                 morph_keys, read.camera.camera_keyframes.size(), landing);
    return answer;
}

//   A VMD's camera track, onto the scene: the file is read with no model behind it, because a camera key belongs to the
//   scene and this call has to work in one that holds no model at all.
AnswerWith<EditData> camera_track_this_call_names(const Params &params, OperatorData data, const EditData &edit,
                                                  const session::View &, const session::EditStack &) {
    AnswerWith<EditData> answer;
    const std::string path = param_text(params, "path");
    if (path.empty())
        return keep_the_document(std::move(answer), edit,
                                 "open_camera: refusing: it has to name the .vmd whose camera track this scene takes"
                                 " (an unnamed import would write nothing and a green exit code would then be read as"
                                 " a track that landed); nothing was done");
    const MotionFileRead read = halves_a_motion_file_holds(path, nullptr);
    if (!read.problem.empty())
        return keep_the_document(std::move(answer), edit,
                                 "opening the camera track of " + io::quote(path) + " failed:" + read.problem +
                                     kTheFileWasNotRead);
    CameraTrackWrite write;
    write.keys = read.camera.camera_keyframes;
    write.source = write.keys.empty() ? std::string() : ("camera(" + path + ")");
    WrittenEdit written = a_camera_track_written(edit, write);
    EditData landing = value_with_its_ends_settled(std::move(written.value));
    answer.edit() = landing;
    write_the_loaded_camera_data(data, path, landing, read.motion.bone_keyframe_count(),
                                 read.motion.morph_keyframe_count());
    return answer;
}

//   The face and the purity are read off the implementations, never written in a declaration: these lines are what
//   proves it.
static_assert(writes_of_the_implementation<decltype(&new_project)> == Writes{true, false, false});
static_assert(writes_of_the_implementation<decltype(&session_this_call_names)> == Writes{true, false, false});
static_assert(writes_of_the_implementation<decltype(&project_this_call_names)> == Writes{true, false, false});
static_assert(writes_of_the_implementation<decltype(&motion_this_call_names)> == Writes{true, false, false});
static_assert(writes_of_the_implementation<decltype(&camera_track_this_call_names)> == Writes{true, false, false});
//   A loader writes this layer's state (the project path and the save point), so the state is a parameter of each and
//   a pure implementation could not stand in for it.
static_assert(touches_the_state_of_the_implementation<decltype(&new_project)>);
static_assert(touches_the_state_of_the_implementation<decltype(&session_this_call_names)>);
static_assert(touches_the_state_of_the_implementation<decltype(&project_this_call_names)>);
//   The two motion loaders write no cell of this layer's state: a file brings keys into the value and moves neither the
//   project path nor the save point, so a state-taking implementation could not stand in for either of them.
static_assert(!touches_the_state_of_the_implementation<decltype(&motion_this_call_names)>);
static_assert(!touches_the_state_of_the_implementation<decltype(&camera_track_this_call_names)>);

template <class Implementation> Operator a_loader(const char *name, OperatorVisibility visibility, Implementation run) {
    Operator op{name, visibility};
    op.set_the_implementation(run);
    return op;
}

}

void register_the_loaders_family() {
    Operator fresh = a_loader("new_project", OperatorVisibility::Visible, new_project);
    fresh.summary = "clear the session to an empty project: 0 model instance(s), 0 camera key(s), this run's physics"
                    " shape, the project path cleared and the save point at the new value. Its data is the document it"
                    " stands on: instances, camera_keys, start_frame, end_frame, end_pinned, profile and physics";
    fresh.declares_the_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_the_new_project_data(data, EditData{});
    };
    add_operator(fresh);

    Operator opened = a_loader("open_session", OperatorVisibility::Internal, session_this_call_names);
    opened.summary =
        "open the session this run's own declaration names: an empty project shaped by the profile / start / end /"
        " substeps / camera aspect cells, with no model in it (a model is added by its own operator afterwards)."
        " A cell the call leaves out keeps the default an empty document has. Its data is the document it stands on:"
        " instances, camera_keys, start_frame, end_frame, end_pinned, profile, substeps and physics";
    opened.params = {
        OperatorParam{"profile", false,
                      "the physics profile this session opens on: a profile name, a .json path, or 'none' (the"
                      " stepper off, plain FK/IK)",
                      "", ParamType::Text, false},
        OperatorParam{"start", false, "the start frame of the timeline this session opens", "", ParamType::Integer,
                      false},
        OperatorParam{"end", false,
                      "the end frame of the timeline this session opens (a pinned end: the timeline owns it)", "",
                      ParamType::Integer, false},
        OperatorParam{"substeps", false, "how many physics substeps one frame runs", "", ParamType::Integer, false},
        OperatorParam{"camera_aspect", false, "the width over height the scene camera of this session is laid out by",
                      "", ParamType::Number, false}};
    opened.declares_the_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_the_opened_session_data(data, EditData{});
    };
    add_operator(opened);

    Operator project = a_loader("open_project", OperatorVisibility::Visible, project_this_call_names);
    project.summary = "open a project file as the session: open_project(path). Every model reference the file names is"
                      " read; a reference this call cannot read refuses the whole load. Its data is the document it"
                      " stands on: path, instances, camera_keys, start_frame, end_frame and end_pinned";
    project.params = {
        OperatorParam{"path", true, "the project file to open as the session", "", ParamType::Text, false}};
    project.declares_the_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_the_opened_project_data(data, std::string(), EditData{});
    };
    add_operator(project);

    Operator motion = a_loader("open_motion", OperatorVisibility::Visible, motion_this_call_names);
    motion.summary = "load a VMD's bone and morph keys into the current model: the models around it keep their own"
                     " motions, and the camera keys the file carries are left out and counted (a camera track belongs"
                     " to the scene and has its own door, open_camera). One call is one step: undo takes the load back"
                     " and lands on the value the model carried before it: open_motion(path). Its data says what"
                     " landed: path, model, identity, bone_keys, morph_keys, start_frame, end_frame, instances, and"
                     " skipped_camera_keys for the keys of the file this door does not load";
    motion.params = {OperatorParam{"path", true,
                                   "the VMD whose bone and morph keys land on the model this scene is on; the camera"
                                   " keys it carries are left out, and the answer names how many",
                                   "", ParamType::Text, false}};
    motion.declares_the_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_the_loaded_motion_data(data, std::string(), 0, std::string(), 0, 0, 0, EditData{});
    };
    add_operator(motion);

    Operator camera = a_loader("open_camera", OperatorVisibility::Visible, camera_track_this_call_names);
    camera.summary = "open the camera track of a VMD as this scene's camera track: the keys land on the SCENE, which is"
                     " what the viewport and the pick sample, so this works in a scene that holds no model at all and"
                     " not one key of any model is touched. A scene has one camera track, so this one replaces the"
                     " track that was there. A file that also carries bone and morph keys drops them and the answer"
                     " counts them - the door for those is open_motion. One call is one step: undo puts back the camera"
                     " track the value carried before it: open_camera(path). Its data says what landed: path,"
                     " camera_keys, start_frame, end_frame, instances, and skipped_bone_keys / skipped_morph_keys for"
                     " the keys of the file this door does not load";
    camera.params = {OperatorParam{"path", true,
                                   "the VMD whose camera track this scene takes; the file's bone and morph keys are"
                                   " left out, and the answer names how many of each",
                                   "", ParamType::Text, false}};
    camera.declares_the_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_the_loaded_camera_data(data, std::string(), EditData{}, 0, 0);
    };
    add_operator(camera);
}

}
}
