#include "session/app_session.h"
#include "session/readings.h"
#include "core/env.h"

#include "core/file_ops.h"
#include "eval/pose_components.h"
#include "session/digest_sources.h"
#include "session/edit_seam.h"
#include "session/file_dialogs.h"
#include "session/phase_ledger.h"
#include "session/session_borrow.h"
#include "session_next/view_write.h"
#include "io/json_writer.h"
#include "io/nanoem_support.h"
#include "io/pmx_reader.h"
#include "session/content_digest.h"
#include "bake/engine.h"
#include "core/progress.h"
#include "core/__TO_REMOVE_operator_call.h"
#include "report/digest.h"

#include <cctype>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <deque>
#include <filesystem>
#include <fstream>
#include <memory>
#include <mutex>
#include <thread>
#include <utility>

#include "session/app_session_internal.h"

using namespace mmdm::session::app_session_detail;

namespace mmdm {
namespace session {

namespace {

//   The carrier verdict of a load, said in the answer that carries it: the reproducer either matched the source bytes,
//   or it named the first difference, or it could not be run at all. It is one sentence, written once, here.
std::string carrier_verdict_clause(const CarrierVerdict &verdict) {
    if (!verdict.checked)
        return verdict.unchecked_reason.empty() ? std::string() : ("; " + verdict.unchecked_reason);
    if (!verdict.ok)
        return "; the carrier self-check cannot run to the end (" + verdict.error +
               "), so whether this motion reproduces byte for byte has no verdict";
    return verdict.matches_source ? "; " + carrier_identical_text(verdict)
                                  : "; " + carrier_not_reproducible_text(verdict);
}

}

AppOutcome AppSession::open_request(const TimelineRequest &request, const std::string &action) {
    AppOutcome outcome = begin("open_request", action);
    TimelineRequest opening = request;
    std::string problem;
    const std::string preview = opening.preview.empty() ? the_run_mode_of_this_host().preview : opening.preview;
    opening.preview = preview;
    if (!the_preview_is_now(preview, nullptr, &problem)) {
        outcome.status = "refused";
        outcome.message = "open session: " + problem +
                          " - nothing was loaded (the project that was open is kept as it was: not one of its cells was"
                          " touched).";
        return finish(std::move(outcome), the_state(*this), &the_verdict_);
    }
    //   开一份会话只认会话自己的那一组参数：哪一份模型、哪一份动作各是一次调用，不在这条入口上
    //   （装载请求上已经没有它们的格子了）。
    std::string error;
    const bool loaded = !opening.project_load_path.empty()
                            ? load_project(opening.project_load_path, &error, opening.profile, preview)
                            : open_an_empty_project(opening, &error);
    if (!loaded) {
        outcome.status = "refused";
        outcome.message = error;
        return finish(std::move(outcome), the_state(*this), &the_verdict_);
    }
    const AppState now = the_state(*this);
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = "opened the session from the given parameters: " +
                      (now.from_project ? ("project '" + project_path() + "', ") : std::string("an empty project, ")) +
                      std::to_string(now.instances) + " model instance(s), frames " + std::to_string(now.start_frame) +
                      ".." + std::to_string(now.end_frame) + " profile '" +
                      timeline_session().edit().project().session().profile + "'" + start_frame_hint(now);
    return finish(std::move(outcome), the_state(*this), &the_verdict_);
}

bool AppSession::load_project(const std::string &path, std::string *error, const std::string &profile_override,
                              const std::string &preview, ProjectLoadNotes *notes, CarrierVerdict *carrier) {
    TimelineRequest request;
    request.project_load_path = path;
    request.start_frame = 0;
    request.end_frame = -1;
    request.frame_cache = true;
    request.profile = the_run_mode_of_this_host().profile;
    request.profile_override = profile_override;
    request.preview = preview;
    request.camera_aspect = kAppSessionAspect;

    auto fresh = std::make_unique<TimelineSession>(derived_);
    if (!fresh->open(request, error, carrier))
        return false;

    const int start = fresh->meta().start_frame;
    const int live_end = static_cast<int>(fresh->timeline_end());
    int target = fresh->project_frame();
    std::string frame_note;
    if (target < start || target > live_end) {
        frame_note = "(the cursor recorded in the file is frame " + std::to_string(target) +
                     ", which is not in the live range [" + std::to_string(start) + ", " + std::to_string(live_end) +
                     "] => standing at the start frame " + std::to_string(start) + ")";
        target = start;
    }
    const TimelineFrameSample reached =
        fresh->go_to(static_cast<FrameIndex>(target), fresh->the_start_point_of_the_preview());
    if (!reached.problem.empty()) {
        if (error != nullptr)
            *error = reached.problem;
        return false;
    }
    const std::vector<std::string> references = fresh->project_evidence(0).model_references;
    //   打开一份工程之后站在新选择的那一格上（adopt 把选择清成默认值）：那条注记读它，
    //   不读"文件里的第一条 reference"。
    const std::size_t standing_model = 0;
    const std::string reference = standing_model < references.size() ? references[standing_model] : std::string();
    //   装载这一条不问画布多大：像素随每一次调用进来，装配与拾取各自在自己那一次调用上拒绝 0x0。
    const GizmoSessionRequest gizmo_request = gizmo_request_for(*fresh);
    //   这一层的每一格在换进来之前就落定：建不起来的那一层一格都碰不到现在这一份。
    auto built = std::make_unique<ProjectLayer>(the_layer_hosting(), std::move(fresh), gizmo_request);
    built->the_project_is(path);
    if (notes != nullptr) {
        notes->format = built->timeline().project_format();
        notes->reference = reference;
        notes->frame = frame_note;
    }
    built->timeline().undo_stack().start_the_history_over(built->timeline().edit());
    built->note_the_save_point(built->timeline().edit().identity());
    //   装载之后视图站在这一份文档的第一个模型上：换一份文档就是换一份视图，游标与选择都从头落定。
    if (built->timeline().models() > 0 && built->timeline().model_at(0) != nullptr)
        built->gizmo().stand_on_the_model(0);
    //   换文档不换这台机器看的方式：面板、显示开关、叠加层与视角附着从此刻那一份视图搬进新的一份。
    keep_the_ways_of_looking(built->timeline());
    swap_the_project(std::move(built));
    return true;
}

void AppSession::keep_the_ways_of_looking(TimelineSession &fresh) {
    if (the_project_ == nullptr)
        return;
    const View &standing = the_project_->timeline().view();
    if (standing.attached())
        fresh.set_the_view_attachment(true);
    fresh.take_the_view(write_the_ways_of_looking(fresh.view(), standing));
}

std::string AppSession::suggested_project_name() const {
    if (project_path().empty())
        return kSuggestedProjectName;
    const std::size_t slash = project_path().find_last_of("/\\");
    return slash == std::string::npos ? project_path() : project_path().substr(slash + 1);
}

//   一份空工程：有会话、有工程、没有模型。项目出生与新建项目都落到这一处，读数立刻就是它。
bool AppSession::open_an_empty_project(std::string *error) {
    TimelineRequest shape;
    shape.frame_cache = true;
    shape.camera_aspect = kAppSessionAspect;
    return open_an_empty_project(shape, error);
}

bool AppSession::open_an_empty_project(const TimelineRequest &shape, std::string *error) {
    TimelineRequest request = shape;
    request.project_load_path.clear();
    request.empty_project = true;
    request.frame_cache = shape.frame_cache;
    //   The profile of a new document is the one the shape names: the birth names this host's run mode, an
    //   open_session names what that call named.
    request.profile = shape.profile;
    auto fresh = std::make_unique<TimelineSession>(derived_);
    if (!fresh->open(request, error))
        return false;
    const TimelineFrameSample reached =
        fresh->go_to(static_cast<FrameIndex>(fresh->meta().start_frame), fresh->the_start_point_of_the_preview());
    if (!reached.problem.empty()) {
        if (error != nullptr)
            *error = reached.problem;
        return false;
    }
    //   0 份模型的一层也有拾取会话：它这一刻拾取不到任何东西，而"当前模型"那一格仍按"没有"回答，
    //   因为下标 0 上没有模型（那一格只由下标上有没有模型决定）。
    auto built = std::make_unique<ProjectLayer>(the_layer_hosting(), std::move(fresh), gizmo_request_for(*fresh));
    built->timeline().undo_stack().start_the_history_over(built->timeline().edit());
    built->note_the_save_point(built->timeline().edit().identity());
    //   新建一份工程也不换这台机器看的方式：面板、显示开关、叠加层与视角附着从此刻那一份视图搬进新的一份。
    keep_the_ways_of_looking(built->timeline());
    swap_the_project(std::move(built));
    return true;
}

bool AppSession::start_the_project(std::string *error) {
    RunMode mode = the_run_mode_of_this_host();
    take_the_run_mode(mode);
    TimelineRequest shape;
    shape.frame_cache = true;
    shape.camera_aspect = kAppSessionAspect;
    shape.preview = mode.preview;
    //   The physics shape of a new document is the one this session already runs: a profile named on the command line
    //   is a declaration of the run, and a new project inside that run keeps it. A session that has no document yet
    //   (the birth) takes the host's shape.
    if (the_project_ != nullptr) {
        const ProjectSessionOptions &current = timeline_session().edit().project().session();
        shape.profile = current.profile;
        shape.substeps = current.substeps;
        shape.physics = current.physics;
    } else {
        shape.profile = mode.profile;
    }
    if (open_an_empty_project(shape, error))
        return true;
    //   宿主形状兑现不了时项目仍然要有：出生值退回不读任何文件的那一形。
    mode = the_offscreen_run_mode();
    take_the_run_mode(mode);
    shape.preview = mode.preview;
    shape.profile = mode.profile;
    std::string ignored;
    return open_an_empty_project(shape, &ignored);
}

AppOutcome AppSession::new_project(const std::string &action) {
    AppOutcome outcome = begin("new_project", action);
    std::string error;
    if (!start_the_project(&error)) {
        outcome.status = "refused";
        outcome.message = "new project: an empty project cannot be opened:" + error +
                          " (the project that was there before is kept as it was: not one of its cells was touched)";
        return finish(std::move(outcome), the_state(*this), &the_verdict_);
    }
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = "new project: a project with no model is open (the model / motion / undo stack / selection /"
                      " key selection / project path are all cleared, and the session itself stands: this is an"
                      " empty project, not a missing one)";
    return finish(std::move(outcome), the_state(*this), &the_verdict_);
}

AppOutcome AppSession::dialog_outcome(const char *command, const std::string &action, const FileDialogResult &answer) {
    AppOutcome outcome = begin(command, action);
    outcome.file_from_queue = answer.from_queue;
    outcome.file_source = answer.source;
    outcome.notes = dialog_notes(answer);
    if (answer.answered) {
        outcome.file_path = answer.path;
        return outcome;
    }
    outcome.status = "refused";
    outcome.message = without_fail_prefix(answer.error);
    return finish(std::move(outcome), the_state(*this), &the_verdict_);
}

AppOutcome AppSession::do_add_model(const std::string &resolved, const std::string &action,
                                    const FileDialogResult &origin) {
    AppOutcome outcome = begin("add_model", action);
    outcome.file_path = resolved;
    outcome.notes = dialog_notes(origin);
    outcome.file_source = origin.source;
    outcome.file_from_queue = origin.from_queue;
    std::string error;
    LoadStats stats;
    //   这一份文件在本会话里装第二次时，下面这一步不读盘也不解析：拿回来的是同一个 asset（同一份共享资产）。
    const std::shared_ptr<const ModelAsset> asset = timeline_session().bind_the_model_file(resolved, &error, &stats);
    if (asset == nullptr) {
        outcome.status = "refused";
        outcome.message = "adding model " + quote(resolved) + " failed:" + error +
                          " (the scene is untouched: the file is read before anything is appended, and not one byte"
                          " was written)";
        return finish(std::move(outcome), the_state(*this), &the_verdict_);
    }
    timeline_session().clear_gesture_override();
    std::size_t index = 0;
    {
        ModelValue model(0, StaticValue(InstanceTransform{}), MotionValue(), GraphValue(),
                         ModelRecord(asset->key.path, resolved, std::string(), std::vector<ProjectUnknownMember>()));
        EditDelta appended;
        if (!timeline_session().append_the_model(std::move(model), &index, &appended, &error)) {
            outcome.status = "refused";
            outcome.message = "adding model " + quote(resolved) + " failed:" + error +
                              " (the scene is untouched: not one byte was written)";
            return finish(std::move(outcome), the_state(*this), &the_verdict_);
        }
    }
    for (const LoadWarning &warning : timeline_session().asset_of(index)->warnings)
        outcome.notes.push_back("[WARN] " + warning.code + ": " + warning.message);
    gizmo().stand_on_the_model(index);
    const AppState now = the_state(*this);
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message =
        "adding model " + quote(resolved) + ": it is model " + std::to_string(index) + " (" +
        quote(timeline_session().model_reference(index)) + "), " + std::to_string(now.bones) +
        " bones; the scene now holds " + std::to_string(now.instances) +
        " model instance(s) and the current model is the added one (the models that were there keep their indices"
        " and their motion: nothing was removed, reordered or swapped); one undo step takes it back out";
    return finish(std::move(outcome), the_state(*this), &the_verdict_);
}

namespace {

std::string order_text(const std::vector<std::string> &order) {
    std::string out;
    for (const std::string &identity : order)
        out += (out.empty() ? "" : ",") + identity;
    return out.empty() ? std::string("(none)") : out;
}

}

AppOutcome AppSession::move_model(const ModelAddress &identity, long long to, const std::string &action) {
    AppOutcome outcome = begin("move_model", action);
    if (!identity.names_a_model()) {
        outcome.status = "refused";
        outcome.message = "move_model: refusing: nobody named the model to move - a move names the model the way the"
                          " readings write it down (#3), and a position is not an identity; nothing was done";
        return finish(std::move(outcome), the_state(*this), &the_verdict_);
    }
    std::size_t from = 0;
    if (!the_model_this_call_names(identity, "move_model", &outcome, &from))
        return finish(std::move(outcome), the_state(*this), &the_verdict_);
    const int identity_number = timeline_session().edit().model_at(from)->model_identity();
    if (to < 0) {
        outcome.status = "refused";
        outcome.message = "move_model: refusing: --to " + std::to_string(to) +
                          " is not a position (positions start at 0); nothing was done";
        return finish(std::move(outcome), the_state(*this), &the_verdict_);
    }
    timeline_session().clear_gesture_override();
    const std::vector<std::string> order_before = timeline_session().model_order();
    const CurrentModel standing_now = the_current_model(timeline_session());
    const int standing_identity = (!standing_now.present || standing_now.index >= timeline_session().models())
                                      ? 0
                                      : timeline_session().edit().model_at(standing_now.index)->model_identity();
    std::string problem;
    bool moved = false;
    {
        if (timeline_session().move_the_model(identity_number, static_cast<std::size_t>(to), &problem)) {
            moved = true;
        }
    }
    if (!moved) {
        outcome.status = "refused";
        outcome.message = "move_model: refusing: " + problem + "; nothing was done";
        return finish(std::move(outcome), the_state(*this), &the_verdict_);
    }
    //   当前模型是那一份实例，不是那个位置：跟它自己走（被挪动的正是它时它仍是当前模型）。
    const std::size_t landing = follow_the_current_model_identity(standing_identity, static_cast<std::size_t>(to));
    outcome.ok = true;
    outcome.status = "ok";
    const std::vector<std::string> order_after = timeline_session().model_order();
    outcome.message =
        "move_model: identity " + model_identity_text(identity_number) + " moved from " + std::to_string(from) +
        " to " + std::to_string(to) + "; the order before: " + order_text(order_before) +
        "; the order after: " + order_text(order_after) + "; the current model is " +
        (standing_identity == 0
             ? std::string("none")
             : (model_identity_text(standing_identity) + " at position " + std::to_string(landing))) +
        " (the current model is an instance, not a position, so a move never puts you on another model); one undo"
        " step puts the order back, and nothing else moved with it: every model keeps its own number, its own"
        " motion, its own transform and its own constraint graph";
    return finish(std::move(outcome), the_state(*this), &the_verdict_);
}

std::size_t AppSession::follow_the_current_model_identity(int identity, std::size_t fallback) {
    const std::size_t found =
        identity == 0 ? timeline_session().models() : timeline_session().index_of_the_model(identity);
    if (found < timeline_session().models())
        return found;
    //   那一份实例不在了（撤销一次追加就是这条）：落到这一步之后还在的那一份上，选择跟着清空。
    if (fallback < timeline_session().models() && fallback != gizmo().model_index())
        gizmo().stand_on_the_model(fallback);
    return fallback;
}

AppOutcome AppSession::add_model(const std::string &path, const std::string &action) {
    if (!path.empty())
        return do_add_model(path, action, FileDialogResult());
    const FileDialogRequest request = file_dialog_request(FileDialogKind::OpenModel);
    const FileDialogResult answer = ask_for_a_path(request);
    if (!answer.answered)
        return dialog_outcome("add_model", action, answer);
    return do_add_model(answer.path, action, answer);
}

AppOutcome AppSession::do_open_motion(const std::string &resolved, const std::string &action,
                                      const FileDialogResult &origin) {
    AppOutcome outcome = begin("open_motion", action);
    outcome.file_path = resolved;
    outcome.notes = dialog_notes(origin);
    outcome.file_source = origin.source;
    outcome.file_from_queue = origin.from_queue;
    const CurrentModel standing = the_current_model(timeline_session());
    if (!standing.present) {
        outcome.status = "refused";
        outcome.message = "opening motion " + quote(resolved) +
                          ": this scene has no model to hang a motion on"
                          " (it holds " +
                          std::to_string(timeline_session().models()) +
                          " model instance(s), so there is no current model either) - a motion belongs to one model"
                          " instance, so there is nothing here to install these keys into; this one is a NAMED"
                          " REFUSAL: nothing was changed (first import a .pmx or open a project file, then import"
                          " the motion onto the model it stands on).";
        return finish(std::move(outcome), the_state(*this), &the_verdict_);
    }
    MotionInstall installed;
    std::string error;
    if (!timeline_session().load_motion_into(standing.index, resolved, &installed, &error, &outcome.carrier)) {
        outcome.status = "refused";
        outcome.message = "opening motion " + quote(resolved) + " failed:" + error;
        return finish(std::move(outcome), the_state(*this), &the_verdict_);
    }
    //   装动作换了一份模型的键：窗口那一侧靠这一格认出"我挂的那一份该重读了"（与从前重开会话同形）。
    the_project_->note_the_generation_moved();
    const AppState now = the_state(*this);
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message =
        "opening motion " + quote(resolved) + ": model " + std::to_string(standing.index) + " (" + now.model_identity +
        ", " + quote(now.model_reference) + ") frame " + std::to_string(now.start_frame) + ".." +
        std::to_string(now.end_frame) + " (" + std::to_string(now.end_frame + 1) +
        " frames; the end frame is the LIVE range); bone keys " + std::to_string(installed.bone_keys) +
        " / morph keys " + std::to_string(installed.morph_keys) + " landed on that model; the " +
        std::to_string(installed.camera_keys_left_out) +
        " camera key(s) in the file were NOT loaded (a camera track belongs to the scene, not to a model, and this"
        " door does not touch it); the other " +
        std::to_string(now.instances - 1) + " model instance(s) keep their own motion" + start_frame_hint(now) +
        carrier_verdict_clause(outcome.carrier);
    return finish(std::move(outcome), the_state(*this), &the_verdict_);
}

AppOutcome AppSession::do_open_camera(const std::string &resolved, const std::string &action,
                                      const FileDialogResult &origin) {
    AppOutcome outcome = begin("open_camera", action);
    outcome.file_path = resolved;
    outcome.notes = dialog_notes(origin);
    outcome.file_source = origin.source;
    outcome.file_from_queue = origin.from_queue;
    CameraTrackInstall installed;
    std::string error;
    if (!timeline_session().load_camera_track(resolved, &installed, &error)) {
        outcome.status = "refused";
        outcome.message = "opening the camera track of " + quote(resolved) + " failed:" + error;
        return finish(std::move(outcome), the_state(*this), &the_verdict_);
    }
    the_project_->note_the_generation_moved();
    const AppState now = the_state(*this);
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message =
        "opening the camera track of " + quote(resolved) + ": " + std::to_string(installed.camera_keys) +
        " camera key(s) landed on the SCENE (frame " + std::to_string(now.start_frame) + ".." +
        std::to_string(now.end_frame) + "; the track is the scene's, not a model's, so not one key of the " +
        std::to_string(now.instances) +
        " model instance(s) here was touched and every one of them keeps its own motion); the " +
        std::to_string(installed.bone_keys_left_out) + " bone key(s) and " +
        std::to_string(installed.morph_keys_left_out) +
        " morph key(s) in the file were NOT loaded (a bone and a morph belong to one model instance, and the door"
        " for those is open_motion)";
    return finish(std::move(outcome), the_state(*this), &the_verdict_);
}

AppOutcome AppSession::open_camera(const std::string &path, const std::string &action) {
    return do_open_camera(path, action, FileDialogResult());
}

AppOutcome AppSession::open_motion(const std::string &path, const std::string &action) {
    if (!path.empty())
        return do_open_motion(path, action, FileDialogResult());
    const FileDialogRequest request = file_dialog_request(FileDialogKind::OpenMotion);
    const FileDialogResult answer = ask_for_a_path(request);
    if (!answer.answered)
        return dialog_outcome("open_motion", action, answer);
    return do_open_motion(answer.path, action, answer);
}

FileDialogResult AppSession::ask_the_user_for_a_path(FileDialogKind kind) {
    FileDialogRequest request = file_dialog_request(kind);
    if (kind == FileDialogKind::SaveProject)
        request.suggested = suggested_project_name();
    if (kind == FileDialogKind::ExportBakedVmd)
        request.suggested = suggested_export_name(the_current_model(timeline_session()).index);
    return ask_for_a_path(request);
}

FileDialogResult AppSession::ask_for_a_path(const FileDialogRequest &request) {
    if (host_.ask_a_path)
        return host_.ask_a_path(request);
    FileDialogResult result;
    result.source = "no-interface-layer";
    result.error =
        missing_interface_layer_reason("file dialog (" + std::string(file_dialog_kind_name(request.kind)) + ")");
    return result;
}

AppOutcome AppSession::open_project(const std::string &path, const std::string &action) {
    std::string resolved = path;
    std::vector<std::string> notes;
    FileDialogResult origin;
    if (resolved.empty()) {
        const FileDialogRequest request = file_dialog_request(FileDialogKind::OpenProject);
        const FileDialogResult answer = ask_for_a_path(request);
        if (!answer.answered)
            return dialog_outcome("open_project", action, answer);
        resolved = answer.path;
        notes = dialog_notes(answer);
        origin = answer;
    }
    AppOutcome outcome = begin("open_project", action);
    outcome.file_path = resolved;
    outcome.notes = notes;
    outcome.file_source = origin.source;
    outcome.file_from_queue = origin.from_queue;
    const std::string wanted_preview = the_run_mode_of_this_host().preview;
    std::string error;
    ProjectLoadNotes loaded;
    if (!load_project(resolved, &error, std::string(), wanted_preview, &loaded, &outcome.carrier)) {
        outcome.status = "refused";
        outcome.message = "opening project " + quote(resolved) + " failed:" + error +
                          " (the project that was open is kept as it was: not one of its cells was touched)";
        return finish(std::move(outcome), the_state(*this), &the_verdict_);
    }
    const AppState now = the_state(*this);
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message =
        "opening project " + quote(resolved) + ": format=" + quote(loaded.format) + ", " +
        ((!now.has_model)
             ? ("0 model instance(s) (the file's scene.models is empty: a project with no model, and a session that"
                " stands) ")
             : ("model reference " + quote(loaded.reference) + " (resolved to " + quote(now.model_path) + ") ")) +
        std::to_string(now.bones) + " bones, frame " + std::to_string(now.start_frame) + ".." +
        std::to_string(now.end_frame) + " (LIVE range; the load record load_end=" + std::to_string(now.load_end_frame) +
        "), standing at frame " + std::to_string(now.frame) + " frame" + loaded.frame + start_frame_hint(now) +
        carrier_verdict_clause(outcome.carrier);
    return finish(std::move(outcome), the_state(*this), &the_verdict_);
}

AppOutcome AppSession::save_project(const std::string &path, const std::string &action) {
    std::string resolved = path;
    std::vector<std::string> notes;
    FileDialogResult origin;
    if (resolved.empty()) {
        FileDialogRequest request = file_dialog_request(FileDialogKind::SaveProject);
        request.suggested = suggested_project_name();
        const FileDialogResult answer = ask_for_a_path(request);
        if (!answer.answered)
            return dialog_outcome("save_project", action, answer);
        resolved = answer.path;
        notes = dialog_notes(answer);
        origin = answer;
    }
    AppOutcome outcome = begin("save_project", action);
    outcome.file_path = resolved;
    outcome.notes = notes;
    outcome.file_source = origin.source;
    outcome.file_from_queue = origin.from_queue;
    ProjectEvidence evidence;
    if (!timeline_session().save_project(resolved, the_current_model(timeline_session()).index, &evidence)) {
        outcome.status = "refused";
        outcome.message =
            "saving project " + quote(resolved) + " failed:" + evidence.error +
            " (this one is NAMED; nothing at all was touched before the write - the project file is written in one go by the existing implementation)";
        return finish(std::move(outcome), the_state(*this), &the_verdict_);
    }
    the_project_->the_project_is(resolved);
    the_project_->note_the_save_point(timeline_session().edit().identity());
    outcome.ok = true;
    outcome.status = "ok";
    const std::size_t written_model = the_current_model(timeline_session()).index;
    const std::string written_reference =
        written_model < evidence.model_references.size() ? evidence.model_references[written_model] : std::string();
    outcome.message = "saving project " + quote(resolved) + ":" + std::to_string(evidence.document_bytes) +
                      " bytes sha256=" + evidence.document_sha256 +
                      (evidence.model_references.empty()
                           ? std::string("; scene.models is EMPTY (0 model instances: the file says the same thing"
                                         " this scene does - not one model was invented)")
                           : ("; model reference " + quote(written_reference))) +
                      "; the motion is EMBEDDED (bone keys " + std::to_string(evidence.bone_keys) + " / morph keys " +
                      std::to_string(evidence.morph_keys) + " / camera keys " + std::to_string(evidence.camera_keys) +
                      "); end frame: the load record end=" + std::to_string(evidence.record_end) +
                      " the live value end_live=" + std::to_string(evidence.live_end) +
                      "; * saving is not an undoable action (stack depth " +
                      std::to_string(evidence.stack_depth_before) + " -> " +
                      std::to_string(evidence.stack_depth_after) + " is bit-for-bit unchanged) *";
    return finish(std::move(outcome), the_state(*this), &the_verdict_);
}

AppOutcome AppSession::export_camera(const std::string &path, const std::string &action) {
    AppOutcome outcome = begin("export_camera", action);
    return do_export_camera(path, action);
}

AppOutcome AppSession::do_export_camera(const std::string &resolved, const std::string &action) {
    AppOutcome outcome = begin("export_camera", action);
    outcome.file_path = resolved;
    const auto refuse = [&outcome, this](const std::string &why) {
        outcome.status = "refused";
        outcome.message = why;
        outcome.export_problem = why;
        return finish(outcome, the_state(*this), &the_verdict_);
    };
    if (resolved.empty()) {
        return refuse("export camera: this call names no path, and a camera track is written to a file - name one"
                      " (nothing was written)");
    }
    const std::vector<CameraKeyframe> track = timeline_session().edit().camera_keys().to_a_sequence();
    if (track.empty()) {
        return refuse("export camera " + quote(resolved) +
                      ": this scene holds no camera track at all (0 camera keys), so there is nothing to write - the"
                      " door that loads one is open_camera; this one writes the track the scene already has, and it"
                      " did not touch " +
                      quote(resolved));
    }
    const std::filesystem::path fs_target = std::filesystem::u8path(resolved);
    std::error_code fs_error;
    const std::filesystem::path parent = fs_target.parent_path();
    if (!parent.empty() && !std::filesystem::is_directory(parent, fs_error)) {
        return refuse("export camera " + quote(resolved) +
                      ": the DIRECTORY to write into does not exist:" + quote(parent.string()) +
                      " - create the directory first, then export; this layer does NOT create the directory for you,"
                      " and leaves NO half product behind.");
    }
    if (std::filesystem::is_directory(fs_target, fs_error)) {
        return refuse("export camera " + quote(resolved) +
                      ": the target is already a DIRECTORY, cannot write into it - the product path must point at a"
                      " file (this layer does not guess which one you meant).");
    }
    std::vector<std::uint8_t> bytes;
    std::string encode_error;
    if (!timeline_session().write_camera_bytes(&bytes, &encode_error)) {
        return refuse("export camera " + quote(resolved) + ": encoding this scene's camera track into VMD failed:" +
                      encode_error + " - not one byte was written out.");
    }
    const std::string part_path = resolved + "." + unique_suffix("part");
    std::string write_error;
    if (!write_binary_bytes(part_path, bytes.data(), bytes.size(), &write_error)) {
        std::filesystem::remove(std::filesystem::u8path(part_path), fs_error);
        return refuse("export camera " + quote(resolved) + ": writing to disk failed:" + write_error +
                      " (the temporary file " + quote(part_path) + " has been deleted - NO half product is left)");
    }
    std::filesystem::rename(std::filesystem::u8path(part_path), fs_target, fs_error);
    if (fs_error) {
        const std::string why = system_error_text(fs_error);
        std::filesystem::remove(std::filesystem::u8path(part_path), fs_error);
        return refuse("export camera " + quote(resolved) + ": renaming the temporary file into the product failed:" +
                      why + " (the temporary file has been deleted - NO half product is left)");
    }
    const std::string disk_sha = sha256_of_bytes(bytes);
    report_export_commit(resolved, static_cast<long long>(bytes.size()), disk_sha, 0);
    outcome.export_ok = true;
    outcome.export_product_path = resolved;
    outcome.export_product_bytes = bytes.size();
    outcome.export_product_sha256 = disk_sha;
    outcome.ok = true;
    outcome.status = "ok";
    outcome.product_summary = "export camera: the product " + quote(resolved) + " " +
                              std::to_string(outcome.export_product_bytes) +
                              " bytes sha256=" + outcome.export_product_sha256;
    outcome.message = "export camera " + quote(resolved) + ": the product " + std::to_string(bytes.size()) +
                      " bytes sha256=" + disk_sha + "; the keys in it are " + std::to_string(track.size()) +
                      " camera key(s) (frames " + std::to_string(track.front().frame) + ".." +
                      std::to_string(track.back().frame) +
                      ") and 0 bone keys, 0 morph keys - a camera track is the scene's, so not one key of the " +
                      std::to_string(timeline_session().models()) +
                      " model instance(s) here is in it, and no model had to be named to write it";
    return finish(std::move(outcome), the_state(*this), &the_verdict_);
}

std::string AppSession::suggested_export_name(std::size_t model) const {
    //   建议的名字出自要点名那一份模型自己的来源：别的模型的文件名不该冒充这一份的产物名。
    const EditData &edit = timeline_session().edit();
    const std::string source = model < edit.models() ? edit.model_at(model)->record().source_path() : std::string();
    const std::string stem = file_stem(source.empty() ? std::string("model") : source);
    return stem + "_baked.vmd";
}

}
}
