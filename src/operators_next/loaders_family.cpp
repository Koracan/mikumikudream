#include "operators_next/loaders_family.h"

#include "core/edit_data_write.h"
#include "core/log_line.h"
#include "core/model_asset.h"
#include "core/project_value.h"
#include "core/value_doors.h"
#include "io/nanoem_support.h"
#include "operators_next/answer.h"
#include "operators_next/derived_store.h"
#include "operators_next/model_files.h"
#include "operators_next/motion_files.h"
#include "operators_next/operator.h"
#include "operators_next/registry.h"
#include "operators_next/state.h"
#include "operators_next/values.h"
#include "physics/physics_profile_load.h"
#include "session/project_file.h"
#include "session/the_answer.h"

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
EditData the_empty_project_of_this_run(const ProjectValue &run) {
    const EditData fresh;
    const ProjectValue shaped =
        the_project_with_the_run_options(fresh.project(), fresh.project().viewport().camera_aspect,
                                         run.session().profile, run.session().substeps, run.session().physics);
    return write_the_project(fresh, shaped, nullptr);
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
std::string the_shape_this_call_names(const Params &params, SessionShape *shape) {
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
        return "open_session: refusing: the physics profile " + session::quote(shape->profile) +
               " cannot be used:" + joined(loaded.errors) + "; nothing was opened";
    if (!substeps_named) {
        shape->substeps = loaded.profile.substeps;
        return {};
    }
    if (!loaded.profile.allows_substeps(shape->substeps))
        return "open_session: refusing: " + std::to_string(shape->substeps) +
               " substep(s) per frame is not allowed by the profile " + session::quote(loaded.profile.name) +
               " (allowed " + loaded.profile.allowed_substeps_text() + "); nothing was opened";
    return {};
}

//   The document's own two end numbers put in: the end it stands on, and the end its keys reach. They are the cells a
//   save writes and a load reads back, so they are written here as well, and no caller has to remember which is which.
ProjectValue the_project_with_its_ends(const ProjectValue &value, FrameIndex end_record, FrameIndex end_live) {
    return ProjectValue(value.timeline(), value.identity_cursor(), value.gravity(), value.objects(), value.viewport(),
                        value.session(), value.unknown(), value.transform_unknown(), value.timeline_unknown(),
                        value.scene_unknown(), value.format(), end_record, end_live);
}

//   Where a document ends is one fact written down three times: the frame a pin would stand on (the start frame unless
//   the document is pinned), the end it stands on, and the end its keys reach. A call that brings a file's keys in, and
//   a file that carries them, therefore write all three together - a value whose keys moved while its end numbers stood
//   still would go out to a file as another document, and come back as one.
EditData the_document_with_the_ends_its_keys_reach(const EditData &edit) {
    const FrameIndex live = the_live_end_of(edit);
    const bool pinned = edit.project().timeline().end_pinned();
    const FrameIndex start = edit.start_frame();
    const FrameIndex end = pinned ? edit.project().timeline().pinned_end() : live;
    const ProjectValue timed =
        the_project_with_the_timeline(edit.project(), TimelineValue(start, kTimelineFPS, pinned, pinned ? end : start));
    return write_the_project(edit, the_project_with_its_ends(timed, end, live), nullptr);
}

EditData the_empty_session_of(const SessionShape &shape) {
    const EditData fresh;
    const ProjectValue timed = the_project_with_the_timeline(
        fresh.project(), TimelineValue(shape.start, kTimelineFPS, shape.end_named, shape.end));
    const ProjectValue shaped =
        the_project_with_the_run_options(timed, shape.aspect, shape.profile, shape.substeps, shape.physics);
    return the_document_with_the_ends_its_keys_reach(write_the_project(fresh, shaped, nullptr));
}

struct ProjectLoad {
    EditData edit;
    std::string problem;
};

//   The document a project file holds. Every reference the file names is read before the value is handed back: a file
//   this call cannot read refuses the whole load, because taking the readable ones would silently drop models from the
//   scene it says it has.
ProjectLoad the_document_a_project_file_holds(const std::string &path) {
    ProjectLoad load;
    std::vector<std::uint8_t> bytes;
    std::string read_error;
    if (!nanoem_support::read_binary_file(path, bytes, read_error)) {
        load.problem = "opening project " + session::quote(path) + " failed: the file cannot be read:" + read_error;
        return load;
    }
    session::ProjectDocument doc;
    std::string document_error;
    if (!session::project_read(std::string(bytes.begin(), bytes.end()), &doc, &document_error)) {
        load.problem = "opening project " + session::quote(path) + " failed: " + document_error;
        return load;
    }
    if (doc.fps != kTimelineFPS) {
        load.problem = "opening project " + session::quote(path) + " failed: its timeline.fps= is " +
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
                               doc.timeline_unknown, doc.scene_unknown, doc.format, doc.end_record, doc.end_live);
    value = write_the_project(value, project, nullptr);
    if (!doc.scene_camera_keys.empty()) {
        CameraTrackWrite track;
        track.keys = PersistentVector<CameraKeyframe>::from_a_sequence(doc.scene_camera_keys);
        track.source = "project(" + path + ")";
        value = write_the_camera_track(value, track, nullptr);
    }
    std::vector<std::string> unreadable;
    for (std::size_t index = 0; index < doc.models.size(); index++) {
        const session::ProjectModel &record = doc.models[index];
        ModelFileCells cells;
        cells.path = session::project_resolve_reference(path, record.reference);
        cells.reference = record.reference;
        cells.motion_source = record.motion_source.empty()
                                  ? std::string()
                                  : session::project_resolve_reference(path, record.motion_source);
        cells.unknown = record.unknown;
        cells.transform = record.transform;
        cells.motion = the_value_of_a_loaded_motion(record.motion);
        if (record.graph.present)
            cells.graph = GraphValue(record.graph.bytes, record.graph.source, kTheGraphCameInWithTheProject);
        const ModelFileRead read = the_model_a_file_holds(cells);
        if (read.asset == nullptr) {
            unreadable.push_back("scene.models[" + std::to_string(index) + "] reference " +
                                 session::quote(record.reference) + " (resolved to " + session::quote(cells.path) +
                                 ") cannot be read:" + read.problem);
            continue;
        }
        ModelAddWrite add;
        add.model = read.model;
        add.at = index;
        add.has_an_identity = true;
        add.identity = record.identity;
        std::string add_error;
        EditData landed = add_a_model(value, add, nullptr, &add_error);
        if (!add_error.empty()) {
            load.problem = "opening project " + session::quote(path) + " failed: scene.models[" +
                           std::to_string(index) + "] cannot be added:" + add_error;
            return load;
        }
        value = std::move(landed);
    }
    if (!unreadable.empty()) {
        load.problem = "opening project " + session::quote(path) + " failed: the file names " +
                       std::to_string(doc.models.size()) + " model reference(s) and " +
                       std::to_string(unreadable.size()) + " of them cannot be read: " + joined(unreadable) +
                       " (every reference the file names has to be loaded: taking only the ones that happen to be"
                       " readable would be a silent downgrade of the scene)";
        return load;
    }
    //   The pin the file names goes in first, then the end numbers follow the keys it brought: the file says whether
    //   this document pinned its end and where, and the keys say how far it reaches.
    const ProjectValue pinned_end_the_file_names = the_project_with_the_timeline(
        value.project(),
        TimelineValue(start, kTimelineFPS, pinned, pinned ? static_cast<FrameIndex>(doc.end_record) : start));
    value = the_document_with_the_ends_its_keys_reach(write_the_project(value, pinned_end_the_file_names, nullptr));
    load.edit = std::move(value);
    return load;
}

AnswerWith<EditData> the_new_project(const Params &, const EditData &edit, const session::View &,
                                     const session::EditStack &, State &state) {
    AnswerWith<EditData> answer;
    answer.reading.shape = AnswerShape::Text;
    const EditData fresh = the_empty_project_of_this_run(edit.project());
    state.project_path.clear();
    state.save_point.identity = fresh.identity();
    answer.edit() = fresh;
    const std::string message =
        "new project: an empty project is open (0 model instance(s), 0 camera key(s), the timeline at frame " +
        std::to_string(fresh.start_frame()) + ", the profile " + session::quote(fresh.project().session().profile) +
        " with its stepper " + (fresh.project().session().physics ? "on" : "off") +
        "); this call wrote the edit data and nothing else: the project path is cleared, the save point is this new"
        " value (so the session stands at its save point), and the view and the undo history are the ones this"
        " session already had";
    answer.reading.text = message;
    answer.log.assign(1, log_line(LogLevel::Ok, message));
    return answer;
}

AnswerWith<EditData> the_session_this_call_names(const Params &params, const EditData &edit, const session::View &,
                                                 const session::EditStack &, State &state) {
    AnswerWith<EditData> answer;
    answer.reading.shape = AnswerShape::Text;
    SessionShape shape;
    const std::string problem = the_shape_this_call_names(params, &shape);
    if (!problem.empty())
        return keep_the_document(std::move(answer), edit, problem);
    const EditData opened = the_empty_session_of(shape);
    state.project_path.clear();
    state.save_point.identity = opened.identity();
    answer.edit() = opened;
    const std::string message =
        "open session: an empty project shaped by the cells this call named is open (0 model instance(s), 0 camera"
        " key(s), frames " +
        std::to_string(shape.start) + ".." + std::to_string(shape.end) +
        (shape.end_named ? " (a pinned end: this timeline owns it)" : " (the end is derived from the keys)") +
        ", the profile " + session::quote(shape.profile) + " with its stepper " + (shape.physics ? "on" : "off") +
        " at " + std::to_string(shape.substeps) +
        " substep(s) per frame); this call wrote the edit data and nothing else: the project path is cleared, the save"
        " point is this new value, and the view and the undo history are the ones this session already had";
    answer.reading.text = message;
    answer.log.assign(1, log_line(LogLevel::Ok, message));
    return answer;
}

AnswerWith<EditData> the_project_this_call_names(const Params &params, const EditData &edit, const session::View &,
                                                 const session::EditStack &, State &state) {
    AnswerWith<EditData> answer;
    answer.reading.shape = AnswerShape::Text;
    const std::string path = param_text(params, "path");
    if (path.empty())
        return keep_the_document(std::move(answer), edit,
                                 "open_project: refusing: this call names no path, and a project is read from a file -"
                                 " name one (nothing was read, and the project that is open is kept as it was)");
    ProjectLoad load = the_document_a_project_file_holds(path);
    if (!load.problem.empty())
        return keep_the_document(std::move(answer), edit,
                                 load.problem + " (the project that is open is kept as it was: not one of its cells"
                                                " was touched)");
    state.project_path = path;
    state.save_point.identity = load.edit.identity();
    answer.edit() = std::move(load.edit);
    const EditData &opened = answer.edit();
    const std::string message =
        "opening project " + session::quote(path) + ": format=" + session::quote(opened.project().format()) + ", " +
        std::to_string(opened.models()) + " model instance(s), " + std::to_string(opened.camera_keys().size()) +
        " camera key(s), frames " + std::to_string(opened.start_frame()) + ".." +
        std::to_string(the_timeline_end(opened)) + " (" +
        (opened.project().timeline().end_pinned() ? "the end the file pinned" : "the end the keys reach") +
        "), standing at frame " + std::to_string(opened.project().viewport().frame) +
        "; this call wrote the edit data: the project path is this file and the save point is this value";
    answer.reading.text = message;
    answer.log.assign(1, log_line(LogLevel::Ok, message));
    return answer;
}

//   What the two motion loaders say about the cells they leave alone: a file that brings keys in moves neither the
//   project path nor the save point, so the sentence is written once instead of twice.
constexpr const char *kTheCellsTheseLoadersLeftAlone =
    "; this call wrote the edit data and nothing else: the project path and the save point are the ones this session"
    " already had, and so are the view and the undo history";

//   A file that cannot be read is refused before anything is written, and the sentence has to say so: the motion or the
//   camera track the value carries is the one it carried when the call came in.
constexpr const char *kTheFileWasNotRead =
    " (nothing was changed: the file is read before anything is written, and not one byte of the value was written)";

//   A VMD's bone and morph keys, into the motion of the model the selection stands on. The asset is the one the store
//   parsed for that model, so the file's tracks are matched against the skeleton this value was built on.
AnswerWith<EditData> the_motion_this_call_names(const Params &params, const EditData &edit, const session::View &view,
                                                const session::EditStack &) {
    AnswerWith<EditData> answer;
    answer.reading.shape = AnswerShape::Text;
    const std::string path = param_text(params, "path");
    if (path.empty())
        return keep_the_document(std::move(answer), edit,
                                 "open_motion: refusing: this call names no path, and a motion is read from a file -"
                                 " name one (nothing was added: the model the selection stands on keeps the motion it"
                                 " already had)");
    const session::CurrentModel standing = the_current_model(edit, view);
    if (!standing.present)
        return keep_the_document(std::move(answer), edit,
                                 "open_motion: refusing: opening motion " + session::quote(path) +
                                     ": this scene has no model to hang a motion on (it holds " +
                                     std::to_string(edit.models()) +
                                     " model instance(s), so there is no current model either) - a motion belongs to"
                                     " one model instance, so there is nothing here to install these keys into;"
                                     " nothing was changed (first import a .pmx or open a project file, then import"
                                     " the motion onto the model it stands on)");
    const ModelAsset *asset = the_asset_of(edit, standing.index);
    if (asset == nullptr)
        return keep_the_document(std::move(answer), edit,
                                 "opening motion " + session::quote(path) + " failed: the model " +
                                     std::to_string(standing.index) + " of this scene has no asset this run parsed" +
                                     kTheFileWasNotRead);
    const MotionFileRead read = the_halves_a_motion_file_holds(path, asset);
    if (!read.problem.empty())
        return keep_the_document(std::move(answer), edit,
                                 "opening motion " + session::quote(path) + " failed:" + read.problem +
                                     kTheFileWasNotRead);
    MotionWrite write;
    write.model = standing.index;
    write.motion = the_value_of_a_loaded_motion(read.motion);
    write.motion_source = path;
    std::string problem;
    EditData landing = write_the_motion(edit, write, nullptr, &problem);
    if (!problem.empty())
        return keep_the_document(std::move(answer), edit,
                                 "opening motion " + session::quote(path) + " failed:" + problem + kTheFileWasNotRead);
    landing = the_document_with_the_ends_its_keys_reach(landing);
    answer.edit() = landing;
    const ModelValue *landed = landing.model_at(standing.index);
    const std::size_t bone_keys = landed == nullptr ? 0 : landed->motion().bone_keyframe_count();
    const std::size_t morph_keys = landed == nullptr ? 0 : landed->motion().morph_keyframe_count();
    const FrameIndex end = the_timeline_end(landing);
    const std::string message =
        "opening motion " + session::quote(path) + ": model " + std::to_string(standing.index) + " (" +
        the_model_identity_cell(landing, standing.index) + ", " +
        session::quote(the_model_reference(landing, standing.index)) + ") frame " +
        std::to_string(landing.start_frame()) + ".." + std::to_string(end) + " (" + std::to_string(end + 1) +
        " frames; the end frame is the LIVE range); bone keys " + std::to_string(bone_keys) + " / morph keys " +
        std::to_string(morph_keys) + " landed on that model; the " +
        std::to_string(read.camera.camera_keyframes.size()) +
        " camera key(s) in the file were NOT loaded (a camera track belongs to the scene, not to a model, and this"
        " door does not touch it); the other " +
        std::to_string(landing.models() - 1) + " model instance(s) keep their own motion" +
        kTheCellsTheseLoadersLeftAlone;
    answer.reading.text = message;
    answer.log.assign(1, log_line(LogLevel::Ok, message));
    return answer;
}

//   A VMD's camera track, onto the scene: the file is read with no model behind it, because a camera key belongs to the
//   scene and this call has to work in one that holds no model at all.
AnswerWith<EditData> the_camera_track_this_call_names(const Params &params, const EditData &edit, const session::View &,
                                                      const session::EditStack &) {
    AnswerWith<EditData> answer;
    answer.reading.shape = AnswerShape::Text;
    const std::string path = param_text(params, "path");
    if (path.empty())
        return keep_the_document(std::move(answer), edit,
                                 "open_camera: refusing: it has to name the .vmd whose camera track this scene takes"
                                 " (an unnamed import would write nothing and a green exit code would then be read as"
                                 " a track that landed); nothing was done");
    const MotionFileRead read = the_halves_a_motion_file_holds(path, nullptr);
    if (!read.problem.empty())
        return keep_the_document(std::move(answer), edit,
                                 "opening the camera track of " + session::quote(path) + " failed:" + read.problem +
                                     kTheFileWasNotRead);
    CameraTrackWrite write;
    write.keys = PersistentVector<CameraKeyframe>::from_a_sequence(read.camera.camera_keyframes);
    write.source = write.keys.empty() ? std::string() : ("camera(" + path + ")");
    const EditData landing = the_document_with_the_ends_its_keys_reach(write_the_camera_track(edit, write, nullptr));
    answer.edit() = landing;
    const FrameIndex end = the_timeline_end(landing);
    const std::string message =
        "opening the camera track of " + session::quote(path) + ": " + std::to_string(landing.camera_keys().size()) +
        " camera key(s) landed on the SCENE (frame " + std::to_string(landing.start_frame()) + ".." +
        std::to_string(end) + "; the track is the scene's, not a model's, so not one key of the " +
        std::to_string(landing.models()) +
        " model instance(s) here was touched and every one of them keeps its own motion); the " +
        std::to_string(read.motion.bone_keyframe_count()) + " bone key(s) and " +
        std::to_string(read.motion.morph_keyframe_count()) +
        " morph key(s) in the file were NOT loaded (a bone and a morph belong to one model instance, and the door for"
        " those is open_motion)" +
        kTheCellsTheseLoadersLeftAlone;
    answer.reading.text = message;
    answer.log.assign(1, log_line(LogLevel::Ok, message));
    return answer;
}

//   The face and the purity are read off the implementations, never written in a declaration: these lines are what
//   proves it.
static_assert(writes_of_the_implementation<decltype(&the_new_project)> == Writes{true, false, false});
static_assert(writes_of_the_implementation<decltype(&the_session_this_call_names)> == Writes{true, false, false});
static_assert(writes_of_the_implementation<decltype(&the_project_this_call_names)> == Writes{true, false, false});
static_assert(writes_of_the_implementation<decltype(&the_motion_this_call_names)> == Writes{true, false, false});
static_assert(writes_of_the_implementation<decltype(&the_camera_track_this_call_names)> == Writes{true, false, false});
//   A loader writes this layer's state (the project path and the save point), so the state is a parameter of each and
//   a pure implementation could not stand in for it.
static_assert(touches_the_state_of_the_implementation<decltype(&the_new_project)>);
static_assert(touches_the_state_of_the_implementation<decltype(&the_session_this_call_names)>);
static_assert(touches_the_state_of_the_implementation<decltype(&the_project_this_call_names)>);
//   The two motion loaders write no cell of this layer's state: a file brings keys into the value and moves neither the
//   project path nor the save point, so a state-taking implementation could not stand in for either of them.
static_assert(!touches_the_state_of_the_implementation<decltype(&the_motion_this_call_names)>);
static_assert(!touches_the_state_of_the_implementation<decltype(&the_camera_track_this_call_names)>);

template <class Implementation> Operator a_loader(const char *name, OperatorVisibility visibility, Implementation run) {
    Operator op{name, visibility};
    op.set_the_implementation(run);
    return op;
}

}

void register_the_loaders_family() {
    Operator fresh = a_loader("new_project", OperatorVisibility::Visible, the_new_project);
    fresh.summary = "clear the session to an empty project: 0 model instance(s), 0 camera key(s), this run's physics"
                    " shape, the project path cleared and the save point at the new value";
    add_operator(fresh);

    Operator opened = a_loader("open_session", OperatorVisibility::Internal, the_session_this_call_names);
    opened.summary =
        "open the session this run's own declaration names: an empty project shaped by the profile / start / end /"
        " substeps / camera aspect cells, with no model in it (a model is added by its own operator afterwards)."
        " A cell the call leaves out keeps the default an empty document has";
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
    add_operator(opened);

    Operator project = a_loader("open_project", OperatorVisibility::Visible, the_project_this_call_names);
    project.summary = "open a project file as the session: open_project(path). Every model reference the file names is"
                      " read; a reference this call cannot read refuses the whole load";
    project.params = {
        OperatorParam{"path", true, "the project file to open as the session", "", ParamType::Text, false}};
    add_operator(project);

    Operator motion = a_loader("open_motion", OperatorVisibility::Visible, the_motion_this_call_names);
    motion.summary = "load a VMD's bone and morph keys into the current model: the models around it keep their own"
                     " motions, and the camera keys the file carries are left out and counted (a camera track belongs"
                     " to the scene and has its own door, open_camera). One call is one step: undo takes the load back"
                     " and lands on the value the model carried before it: open_motion(path)";
    motion.params = {OperatorParam{"path", true,
                                   "the VMD whose bone and morph keys land on the model this scene is on; the camera"
                                   " keys it carries are left out, and the answer names how many",
                                   "", ParamType::Text, false}};
    add_operator(motion);

    Operator camera = a_loader("open_camera", OperatorVisibility::Visible, the_camera_track_this_call_names);
    camera.summary = "open the camera track of a VMD as this scene's camera track: the keys land on the SCENE, which is"
                     " what the viewport and the pick sample, so this works in a scene that holds no model at all and"
                     " not one key of any model is touched. A scene has one camera track, so this one replaces the"
                     " track that was there (the answer names the frames it now covers). A file that also carries bone"
                     " and morph keys drops them and the answer names how many - the door for those is open_motion."
                     " One call is one step: undo puts back the camera track the value carried before it:"
                     " open_camera(path)";
    camera.params = {OperatorParam{"path", true,
                                   "the VMD whose camera track this scene takes; the file's bone and morph keys are"
                                   " left out, and the answer names how many of each",
                                   "", ParamType::Text, false}};
    add_operator(camera);
}

}
}
