#include "session/app_session.h"
#include "core/env.h"

#include "core/file_ops.h"
#include "eval/pose_components.h"
#include "session/digest_sources.h"
#include "session/edit_seam.h"
#include "session/file_dialogs.h"
#include "session/phase_ledger.h"
#include "session/preview_modes.h"
#include "session/session_borrow.h"
#include "io/json_writer.h"
#include "io/nanoem_support.h"
#include "io/pmx_reader.h"
#include "session/content_digest.h"
#include "session/session_decls.h"
#include "operators/progress.h"
#include "operators/registry.h"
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

using namespace mmdm::gui::app_session_detail;

namespace mmdm {
namespace gui {

AppOutcome AppSession::open_request(const TimelineRequest &request, const std::string &action) {
    AppOutcome outcome = begin("open_request", action);
    if (!request.profile.empty())
        profile_choice_ = request.profile;
    TimelineRequest opening = request;
    if (!opening.preview.empty()) {
        WorldStartPoint point = WorldStartPoint::StartFrame;
        if (!world_start_point_for(opening.preview, &point)) {
            outcome.status = "refused";
            outcome.message = "open session: --preview '" + opening.preview + "' is not one of the two previews ('" +
                              kPreviewExport + "' / '" + kPreviewRealTime + "') - nothing was done.";
            last_error_ = outcome.message;
            return finish(std::move(outcome));
        }
        preview_ = opening.preview;
    } else {
        preview_ = the_sessions_default_preview();
    }
    //   开一份会话只认会话自己的那一组参数：哪一份模型、哪一份动作各是一次调用，不在这条入口上
    //   （装载请求上已经没有它们的格子了）。
    std::string error;
    const bool loaded = !opening.project_load_path.empty()
                            ? load_project(opening.project_load_path, &error, opening.profile)
                            : open_an_empty_project(opening, &error);
    if (!loaded) {
        outcome.status = "refused";
        outcome.message = error;
        last_error_ = error;
        return finish(std::move(outcome));
    }
    carry_session_log(outcome);
    const AppState now = state();
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = "opened the session from the given parameters: " +
                      (now.from_project ? ("project '" + project_path_ + "', ") : std::string("an empty project, ")) +
                      std::to_string(now.instances) + " model instance(s), frames " + std::to_string(now.start_frame) +
                      ".." + std::to_string(now.end_frame) + " profile '" + profile_choice_ + "'" +
                      start_frame_hint(now);
    return finish(std::move(outcome));
}

bool AppSession::load_project(const std::string &path, std::string *error, const std::string &profile_override) {
    TimelineRequest request;
    request.project_load_path = path;
    request.start_frame = 0;
    request.end_frame = -1;
    request.frame_cache = true;
    request.profile = profile_choice_;
    request.profile_override = profile_override;
    request.preview = preview_;
    request.camera_aspect = kAppSessionAspect;

    auto fresh = std::make_unique<TimelineSession>();
    if (!fresh->open(request, error))
        return false;

    const int start = fresh->meta().start_frame;
    const int live_end = static_cast<int>(fresh->timeline_end());
    int target = fresh->project_frame();
    project_frame_note_.clear();
    if (target < start || target > live_end) {
        project_frame_note_ = "(the cursor recorded in the file is frame " + std::to_string(target) +
                              ", which is not in the live range [" + std::to_string(start) + ", " +
                              std::to_string(live_end) + "] => standing at the start frame " + std::to_string(start) +
                              ")";
        target = start;
    }
    fresh->go_to(static_cast<FrameIndex>(target));
    if (!fresh->last_error().empty()) {
        if (error != nullptr)
            *error = fresh->last_error();
        return false;
    }
    const std::vector<std::string> references = fresh->project_evidence(GizmoSelection{}.model).model_references;
    //   打开一份工程之后站在新选择的那一格上（adopt 把选择清成默认值）：那条注记读它，
    //   不读"文件里的第一条 reference"。
    const std::size_t standing_model = GizmoSelection{}.model;
    const std::string reference = standing_model < references.size() ? references[standing_model] : std::string();
    //   0 份模型的工程也能打开：没有可拾取的东西，所以既不问视口像素、也不建拾取会话。
    if (fresh->scene().models.empty()) {
        session_ = std::move(fresh);
        session_generation_++;
        phase_totals_reset();
        resident_assembly_.forget_the_batch();
        gizmo_.release_session();
        selected_key_ = AppSelectedKey{};
        project_path_ = path;
        project_format_note_ = session_->project_format();
        project_reference_note_.clear();
        save_point_edit_version_ = session_->edit_version();
        return true;
    }
    if (!viewport_size_known()) {
        if (error != nullptr) {
            *error = "the real widget pixels of the viewport have not been handed to the session (now " +
                     std::to_string(viewport_width_) + "x" + std::to_string(viewport_height_) +
                     "): picking (pixel -> ray) and assembly (the aspect of the camera matrix) use the SAME pair - "
                     "whoever draws hands the width()/height() of what it draws into in before every command"
                     " (the window hands the real widget's own pair every command; a host with no widget of its"
                     " own hands in the canvas it assembles for), and handing 0x0 in is how a caller says it has"
                     " none.";
        }
        return false;
    }
    const GizmoSessionRequest gizmo_request = gizmo_request_for(*fresh, viewport_width_, viewport_height_);
    if (!GizmoSession::validate_request(gizmo_request, false, error))
        return false;
    session_ = std::move(fresh);
    session_generation_++;
    phase_totals_reset();
    resident_assembly_.forget_the_batch();
    gizmo_.adopt(*session_, gizmo_request);
    project_path_ = path;
    project_format_note_ = session_->project_format();
    project_reference_note_ = reference;
    save_point_edit_version_ = session_->edit_version();
    return true;
}

std::string AppSession::suggested_project_name() const {
    if (project_path_.empty())
        return kSuggestedProjectName;
    const std::size_t slash = project_path_.find_last_of("/\\");
    return slash == std::string::npos ? project_path_ : project_path_.substr(slash + 1);
}

//   一份空工程：有会话、有工程、没有模型。它不是"没有会话"——启动窗口之后读数立刻就是它。
bool AppSession::open_an_empty_project(std::string *error) {
    TimelineRequest shape;
    shape.frame_cache = !window_no_frame_cache();
    shape.camera_aspect = kAppSessionAspect;
    return open_an_empty_project(shape, error);
}

bool AppSession::open_an_empty_project(const TimelineRequest &shape, std::string *error) {
    TimelineRequest request = shape;
    request.project_load_path.clear();
    request.empty_project = true;
    request.frame_cache = shape.frame_cache && !window_no_frame_cache();
    request.profile = profile_choice_;
    request.preview = preview_;
    auto fresh = std::make_unique<TimelineSession>();
    if (!fresh->open(request, error))
        return false;
    fresh->go_to(static_cast<FrameIndex>(fresh->meta().start_frame));
    if (!fresh->last_error().empty()) {
        if (error != nullptr)
            *error = fresh->last_error();
        return false;
    }
    session_ = std::move(fresh);
    session_generation_++;
    phase_totals_reset();
    resident_assembly_.forget_the_batch();
    //   0 份模型没有可拾取的东西：拾取会话整个松开，那一格"当前模型"因此按"没有"回答。
    gizmo_.release_session();
    selected_key_ = AppSelectedKey{};
    project_path_.clear();
    project_format_note_.clear();
    project_reference_note_.clear();
    project_frame_note_.clear();
    last_error_.clear();
    save_point_edit_version_ = session_->edit_version();
    return true;
}

AppOutcome AppSession::new_project(const std::string &action) {
    AppOutcome outcome = begin("new_project", action);
    const bool had = session_ != nullptr && !session_->scene().models.empty();
    const std::string previous_preview = preview_;
    preview_ = the_sessions_default_preview();
    std::string error;
    if (!open_an_empty_project(&error)) {
        preview_ = previous_preview;
        outcome.status = "refused";
        outcome.message = "new project: an empty project cannot be opened:" + error +
                          " (the session that was there before is kept as it was)";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    carry_session_log(outcome);
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message =
        had ? "new project: a project with no model is open (the model / motion / undo stack / selection are all"
              " cleared and the session itself stands: this is an empty project, not 'no session')"
            : "new project: a project with no model is open (it already was: this step is still a command and still"
              " records one line)";
    return finish(std::move(outcome));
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
    last_error_ = outcome.message;
    return finish(std::move(outcome));
}

AppOutcome AppSession::do_add_model(const std::string &resolved, const std::string &action,
                                    const FileDialogResult &origin) {
    AppOutcome outcome = begin("add_model", action);
    outcome.file_path = resolved;
    outcome.notes = dialog_notes(origin);
    outcome.file_source = origin.source;
    outcome.file_from_queue = origin.from_queue;
    if (session_ == nullptr) {
        outcome.status = "refused";
        outcome.message =
            "adding model " + quote(resolved) +
            ": there is no session yet (an empty project this session starts on could not be opened: " + last_error_ +
            ") - a model is appended into a session, it does not open one; nothing was"
            " changed";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    //   0 份模型的空工程还没有拾取会话：进来的这一份是第一份，画与点都要落在它上面，所以先把会话接上。
    const bool adopted = !gizmo_.has_session();
    if (adopted) {
        const GizmoSessionRequest request = gizmo_request_for(*session_, viewport_width_, viewport_height_);
        std::string why;
        if (!GizmoSession::validate_request(request, false, &why)) {
            outcome.status = "refused";
            outcome.message = "adding model " + quote(resolved) + ": " + why + " (nothing was changed)";
            last_error_ = outcome.message;
            return finish(std::move(outcome));
        }
        gizmo_.adopt(*session_, request);
    }
    ModelInstance instance;
    std::string error;
    LoadStats stats;
    if (!load_model_file(resolved, instance, error, &stats)) {
        if (adopted)
            gizmo_.release_session();
        outcome.status = "refused";
        outcome.message = "adding model " + quote(resolved) + " failed:" + error +
                          " (the scene is untouched: the file is read before anything is appended, and not one byte"
                          " was written)";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    session_->clear_gesture_override();
    const std::size_t before = session_->scene().models.size();
    EditDelta appended;
    appended.kind = EditDeltaKind::ModelAppend;
    appended.model_append.index = before;
    std::size_t index = before;
    {
        EditGesture gesture(session_->undo_stack(), "add-model");
        if (!session_->append_model(std::move(instance), &index, &error)) {
            if (adopted)
                gizmo_.release_session();
            outcome.status = "refused";
            outcome.message = "adding model " + quote(resolved) + " failed:" + error +
                              " (the scene is untouched: not one byte was written)";
            last_error_ = outcome.message;
            return finish(std::move(outcome));
        }
        //   记录带的是池刚发给这一份的那个号：重做按记录原样回来，不再向池要第二个。
        appended.model_append.model = session_->scene().models[index];
        session_->undo_stack().record(appended);
    }
    session_->note_edit_data_may_have_changed();
    //   场景多了一份实例：站在这一帧的那次求值只认得旧的几份，作废它，否则装配拿到 0 份结果对着 1 份实例，
    //   第一份模型就交不出可画的批次。与拿走一份那一处同一对调用。
    session_->refresh_after_edit(index);
    for (const SceneWarning &warning : session_->scene().models[index].warnings)
        outcome.notes.push_back("[WARN] " + warning.code + ": " + warning.message);
    gizmo_.stand_on_the_model(index);
    session_->follow_the_current_model(index);
    const AppState now = state();
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message =
        "adding model " + quote(resolved) + ": it is model " + std::to_string(index) + " (" +
        quote(session_->model_reference(index)) + "), " + std::to_string(now.bones) + " bones; the scene now holds " +
        std::to_string(now.instances) +
        " model instance(s) and the current model is the added one (the models that were there keep their indices"
        " and their motion: nothing was removed, reordered or swapped); one undo step takes it back out";
    reevaluate_after_edit(&outcome);
    return finish(std::move(outcome));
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
    if (session_ == nullptr) {
        outcome.status = "refused";
        outcome.message = "move_model: there is no session yet (first open a project, or start a new project) -"
                          " there is no order to move a model in; nothing was done";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    if (!identity.names_a_model()) {
        outcome.status = "refused";
        outcome.message = "move_model: refusing: nobody named the model to move - a move names the model the way the"
                          " readings write it down (#3), and a position is not an identity; nothing was done";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    std::size_t from = 0;
    if (!the_model_this_call_names(identity, "move_model", &outcome, &from))
        return finish(std::move(outcome));
    const int identity_number = session_->scene().models[from].identity;
    if (to < 0) {
        outcome.status = "refused";
        outcome.message = "move_model: refusing: --to " + std::to_string(to) +
                          " is not a position (positions start at 0); nothing was done";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    session_->clear_gesture_override();
    const std::vector<std::string> order_before = session_->model_order();
    const int standing_identity = identity_of_the_current_model();
    std::string problem;
    bool moved = false;
    {
        EditGesture gesture(session_->undo_stack(), "move-model");
        if (session_->move_the_model(identity_number, static_cast<std::size_t>(to), &problem)) {
            moved = true;
            //   记录带的是身份与两个位置：撤销把它从 to 挪回 from，重做再挪过去。一次手势一条记录。
            EditDelta recorded;
            recorded.kind = EditDeltaKind::ModelMove;
            recorded.model_move.identity = identity_number;
            recorded.model_move.from = from;
            recorded.model_move.to = static_cast<std::size_t>(to);
            session_->undo_stack().record(recorded);
        }
    }
    if (!moved) {
        outcome.status = "refused";
        outcome.message = "move_model: refusing: " + problem + "; nothing was done";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    //   当前模型是那一份实例，不是那个位置：跟它自己走（被挪动的正是它时它仍是当前模型）。
    const std::size_t landing = follow_the_current_model_identity(standing_identity, static_cast<std::size_t>(to));
    session_->follow_the_current_model(landing);
    outcome.ok = true;
    outcome.status = "ok";
    const std::vector<std::string> order_after = session_->model_order();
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
    reevaluate_after_edit(&outcome);
    return finish(std::move(outcome));
}

int AppSession::identity_of_the_current_model() const {
    if (session_ == nullptr)
        return 0;
    const CurrentModel standing = current_model();
    const Scene &scene = session_->scene();
    if (!standing.present || standing.index >= scene.models.size())
        return 0;
    return scene.models[standing.index].identity;
}

std::size_t AppSession::follow_the_current_model_identity(int identity, std::size_t fallback) {
    if (session_ == nullptr)
        return fallback;
    const std::size_t found = identity == 0 ? session_->scene().models.size() : session_->index_of_the_model(identity);
    if (found < session_->scene().models.size()) {
        if (found != gizmo_.model_index())
            gizmo_.the_current_model_moved_to(found);
        return found;
    }
    //   那一份实例不在了（撤销一次追加就是这条）：落到这一步之后还在的那一份上，选择跟着清空。
    if (fallback < session_->scene().models.size() && fallback != gizmo_.model_index())
        gizmo_.stand_on_the_model(fallback);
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

AppOutcome AppSession::do_import_model(const std::string &resolved, const std::string &action,
                                       const FileDialogResult &origin) {
    if (session_ == nullptr) {
        AppOutcome outcome = begin("import_model", action);
        outcome.file_path = resolved;
        outcome.notes = dialog_notes(origin);
        outcome.file_source = origin.source;
        outcome.file_from_queue = origin.from_queue;
        outcome.status = "refused";
        outcome.message =
            "importing model " + quote(resolved) +
            ": there is no session yet (the empty project this session starts on could not be opened: " + last_error_ +
            ") - a model is appended into a session, it does not open one; nothing was"
            " changed";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    if (gizmo_.has_session())
        return do_add_model(resolved, action, origin);
    //   0 份模型的空工程还没有拾取会话：进来的这一份是第一份，画与点都要落在它上面，所以先把会话接上。
    const GizmoSessionRequest request = gizmo_request_for(*session_, viewport_width_, viewport_height_);
    std::string error;
    if (!GizmoSession::validate_request(request, false, &error)) {
        AppOutcome outcome = begin("import_model", action);
        outcome.file_path = resolved;
        outcome.notes = dialog_notes(origin);
        outcome.file_source = origin.source;
        outcome.file_from_queue = origin.from_queue;
        outcome.status = "refused";
        outcome.message = "importing model " + quote(resolved) + ": " + error + " (nothing was changed)";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    gizmo_.adopt(*session_, request);
    AppOutcome outcome = do_add_model(resolved, action, origin);
    if (!outcome.ok) {
        //   一份都没加进去：把这份空工程的拾取会话原样还回去，读数与按下之前一样。
        gizmo_.release_session();
        return outcome;
    }
    return outcome;
}

AppOutcome AppSession::import_model(const std::string &path, const std::string &action) {
    if (!path.empty())
        return do_import_model(path, action, FileDialogResult());
    const FileDialogRequest request = file_dialog_request(FileDialogKind::OpenModel);
    const FileDialogResult answer = ask_for_a_path(request);
    if (!answer.answered)
        return dialog_outcome("import_model", action, answer);
    return do_import_model(answer.path, action, answer);
}

AppOutcome AppSession::do_open_motion(const std::string &resolved, const std::string &action,
                                      const FileDialogResult &origin) {
    AppOutcome outcome = begin("open_motion", action);
    outcome.file_path = resolved;
    outcome.notes = dialog_notes(origin);
    outcome.file_source = origin.source;
    outcome.file_from_queue = origin.from_queue;
    const CurrentModel standing = current_model();
    if (session_ == nullptr) {
        outcome.status = "refused";
        outcome.message = "opening motion " + quote(resolved) +
                          ": there is no session yet - a motion hangs off a model, and a scene is what holds one"
                          " (first File -> New Project, import a .pmx from File -> Import PMX . VMD, or open a"
                          " project file); this one is a NAMED REFUSAL: no silent success and no half session left"
                          " behind.";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    if (!standing.present) {
        outcome.status = "refused";
        outcome.message = "opening motion " + quote(resolved) +
                          ": this scene has no model to hang a motion on"
                          " (it holds " +
                          std::to_string(session_->scene().models.size()) +
                          " model instance(s), so there is no current model either) - a motion belongs to one model"
                          " instance, so there is nothing here to install these keys into; this one is a NAMED"
                          " REFUSAL: nothing was changed (first import a .pmx or open a project file, then import"
                          " the motion onto the model it stands on).";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    MotionInstall installed;
    std::string error;
    if (!session_->load_motion_into(standing.index, resolved, &installed, &error)) {
        outcome.status = "refused";
        outcome.message = "opening motion " + quote(resolved) + " failed:" + error;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    std::string injection_problem;
    if (!session_->finish_the_load(&injection_problem)) {
        outcome.status = "refused";
        outcome.message = "opening motion " + quote(resolved) + " failed:" + injection_problem;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    //   装动作换了一份模型的键：窗口那一侧靠这一格认出"我挂的那一份该重读了"（与从前重开会话同形）。
    session_generation_++;
    const AppState now = state();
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
        std::to_string(now.instances - 1) + " model instance(s) keep their own motion" + start_frame_hint(now);
    reevaluate_after_edit(&outcome);
    //   导入动作是装载，不是一次编辑：存盘点落在这一步之后（与从前重开会话的读法一致），撤销栈不增长。
    save_point_edit_version_ = session_->edit_version();
    return finish(std::move(outcome));
}

AppOutcome AppSession::do_open_camera(const std::string &resolved, const std::string &action,
                                      const FileDialogResult &origin) {
    AppOutcome outcome = begin("open_camera", action);
    outcome.file_path = resolved;
    outcome.notes = dialog_notes(origin);
    outcome.file_source = origin.source;
    outcome.file_from_queue = origin.from_queue;
    if (session_ == nullptr) {
        outcome.status = "refused";
        outcome.message = "opening the camera track of " + quote(resolved) +
                          ": there is no session yet - a camera track belongs to the SCENE, and a session is what"
                          " holds one (first File -> New Project, or open a project file); this one is a NAMED"
                          " REFUSAL: no silent success and no half session left behind.";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    CameraTrackInstall installed;
    std::string error;
    if (!session_->load_camera_track(resolved, &installed, &error)) {
        outcome.status = "refused";
        outcome.message = "opening the camera track of " + quote(resolved) + " failed:" + error;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    session_generation_++;
    const AppState now = state();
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
    //   导入一条轨是装载，不是一次编辑：存盘点落在这一步之后，撤销栈不增长。
    save_point_edit_version_ = session_->edit_version();
    return finish(std::move(outcome));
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
        request.suggested = suggested_export_name(current_model().index);
    return ask_for_a_path(request);
}

FileDialogResult AppSession::ask_for_a_path(const FileDialogRequest &request) {
    if (host_.ask_a_path)
        return host_.ask_a_path(request, &dialogs_);
    FileDialogResult result;
    result.source = "no-interface-layer";
    result.error =
        missing_interface_layer_reason("file dialog (" + std::string(file_dialog_kind_name(request.kind)) + ")");
    return result;
}

void AppSession::carry_session_log(AppOutcome &outcome) {
    if (!session_)
        return;
    for (const std::string &line : session_->meta().log)
        outcome.notes.push_back(line);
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
    const std::string previous_preview = preview_;
    preview_ = the_sessions_default_preview();
    std::string error;
    if (!load_project(resolved, &error)) {
        preview_ = previous_preview;
        outcome.status = "refused";
        outcome.message = "opening project " + quote(resolved) + " failed:" + error;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    carry_session_log(outcome);
    const AppState now = state();
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message =
        "opening project " + quote(resolved) + ": format=" + quote(project_format_note_) + ", " +
        ((!now.has_model)
             ? ("0 model instance(s) (the file's scene.models is empty: a project with no model, and a session that"
                " stands) ")
             : ("model reference " + quote(project_reference_note_) + " (resolved to " + quote(now.model_path) +
                ") ")) +
        std::to_string(now.bones) + " bones, frame " + std::to_string(now.start_frame) + ".." +
        std::to_string(now.end_frame) + " (LIVE range; the load record load_end=" + std::to_string(now.load_end_frame) +
        "), standing at frame " + std::to_string(now.frame) + " frame" + project_frame_note_ + start_frame_hint(now);
    return finish(std::move(outcome));
}

AppOutcome AppSession::save_project(const std::string &path, const std::string &action) {
    if (session_ == nullptr) {
        AppOutcome outcome = begin("save_project", action);
        outcome.status = "refused";
        outcome.message =
            "save project: there is no session yet (first new project / import PMX . VMD / open project) - "
            "there is nothing to save and no half file to leave behind.";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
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
    if (!session_->save_project(resolved, current_model().index, &evidence)) {
        outcome.status = "refused";
        outcome.message =
            "saving project " + quote(resolved) + " failed:" + evidence.error +
            " (this one is NAMED; nothing at all was touched before the write - the project file is written in one go by the existing implementation)";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    project_path_ = resolved;
    save_point_edit_version_ = session_->edit_version();
    outcome.ok = true;
    outcome.status = "ok";
    const std::size_t written_model = current_model().index;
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
    return finish(std::move(outcome));
}

struct ExportJob {
    std::mutex mutex;
    std::deque<OperatorProgress> pending;
    bool finished = false;
    bool abandoned = false;
    OperatorResult result;
    std::string problem;
    CallStatus status = CallStatus::Ran;
    std::string worker_exception;
};

std::string export_progress_text(const AppExportProgressReport &report) {
    std::string text =
        "; * during the export (run on a WORKER THREAD while the UI thread only pumps the event loop): frame progress " +
        std::to_string(report.frame_events) + " (" + std::to_string(report.frame_first) + ".." +
        std::to_string(report.frame_done) + " / " + std::to_string(report.frame_total) +
        " frames; +1 per frame=" + yes_no(report.frame_per_frame) +
        ", monotonically non-decreasing=" + yes_no(report.frame_monotone) + "); stage events " +
        std::to_string(report.stage_events) + " (last: " + (report.stage.empty() ? std::string("-") : report.stage) +
        " " + std::to_string(report.stage_step) + "/" + std::to_string(report.stage_steps) +
        "); the event loop was asked to turn " + std::to_string(report.pumps) +
        " times (a self-reported ledger - the evidence that the event loop really turned is the probe's own tick count);"
        "* this export CAN BE CANCELLED (the progress cell in the window carries a cancel control: a cancel is"
        " noticed at the next frame boundary, nothing half-written is left on disk, and the file that was already there"
        " is untouched byte for byte) *";
    if (report.callback_errors != 0) {
        text += "; * the progress callback threw " + std::to_string(report.callback_errors) +
                " exceptions (caught and NAMED: " + report.callback_error +
                ") - the export still ran to completion and not one byte of the product changed *";
    }
    return text;
}

void AppSession::set_export_progress_callback(ExportProgressCallback callback) {
    export_progress_callback_ = std::move(callback);
}

void AppSession::set_event_loop_pump(std::function<void()> pump) { pump_ = std::move(pump); }

void AppSession::request_export_cancel() { export_cancel_requested_.store(true); }

AppOutcome AppSession::export_baked_vmd(const ModelAddress &model, const std::string &path, const std::string &action) {
    if (export_in_progress_) {
        AppOutcome outcome = begin("export_baked_vmd", action);
        outcome.status = "refused";
        outcome.message =
            "export baked VMD: an export is ALREADY RUNNING (the previous one has not finished) - only one at a time,"
            " two bakes would land in the same temporary directory and trample the first product. Come back once it has finished"
            " (this export can be cancelled from the window's progress cell: the cancel is noticed at the next frame"
            " boundary).";
        last_error_ = outcome.message;
        outcome.export_problem = outcome.message;
        return finish(std::move(outcome));
    }
    if (session_ == nullptr) {
        AppOutcome outcome = begin("export_baked_vmd", action);
        outcome.status = "refused";
        outcome.message =
            "export baked VMD: there is no session yet (first new project / import PMX . VMD / open project) - "
            "there is no motion to collapse into pure FK and no half product to leave behind.";
        last_error_ = outcome.message;
        outcome.export_problem = outcome.message;
        return finish(std::move(outcome));
    }
    AppOutcome addressed = begin("export_baked_vmd", action);
    std::size_t target = 0;
    if (session_->scene().models.empty()) {
        addressed.status = "refused";
        addressed.message =
            "export baked VMD: this scene holds 0 model instance(s) - there is no motion yet and no model either (an"
            " empty project): what is baked is the motion of ONE model, named by the identity the readings report, so"
            " with no model there is nothing to collapse into pure FK. Import a .pmx first, or open a project that"
            " carries one.";
        last_error_ = addressed.message;
        addressed.export_problem = addressed.message;
        return finish(std::move(addressed));
    }
    if (!the_model_this_call_names(model, "export_baked_vmd", &addressed, &target))
        return finish(std::move(addressed));
    const ModelInstance &named_model = session_->scene().models[target];
    if (named_model.motion.empty() && named_model.motion_source.empty()) {
        addressed.status = "refused";
        addressed.message = "export baked VMD: " + model_cell(*session_, target) +
                            " carries no motion yet - what is baked is that model's OWN motion, and with no motion"
                            " there is nothing to collapse into pure FK. Open a .vmd on it first, or open a project"
                            " whose file carries that model's keys.";
        last_error_ = addressed.message;
        addressed.export_problem = addressed.message;
        return finish(std::move(addressed));
    }
    std::string resolved = path;
    FileDialogResult origin;
    if (resolved.empty()) {
        FileDialogRequest request = file_dialog_request(FileDialogKind::ExportBakedVmd);
        request.suggested = suggested_export_name(target);
        const FileDialogResult answer = ask_for_a_path(request);
        if (!answer.answered)
            return dialog_outcome("export_baked_vmd", action, answer);
        resolved = answer.path;
        origin = answer;
    }
    return do_export_baked_vmd(target, resolved, action, origin);
}
std::string the_export_hold_dir() {
    const char *const hold = mmdm::environment("MMDM_EXPORT_HOLD");
    return (hold == nullptr || *hold == '\0') ? std::string() : std::string(hold);
}

template <typename CancelRequested>
void hold_here_until_the_criterion_says_go(const std::string &dir, bool *held,
                                           const CancelRequested &cancel_requested) {
    if (dir.empty() || *held)
        return;
    *held = true;
    const std::filesystem::path root = std::filesystem::u8path(dir);
    std::error_code error;
    std::filesystem::create_directories(root, error);
    const std::string go_path = (root / "go").u8string();
    {
        std::ofstream marker(root / "held", std::ios::binary | std::ios::trunc);
    }
    std::fprintf(stderr,
                 "[WARN] $MMDM_EXPORT_HOLD=%s is injected: this export parks at its first frame progress"
                 " boundary until %s appears (a TEST INJECTION, not a normal path; it opens a window and"
                 " changes no answer, no product byte and no exit code).\n",
                 dir.c_str(), go_path.c_str());
    std::fflush(stderr);
    for (;;) {
        if (std::filesystem::exists(root / "go", error))
            return;
        if (cancel_requested())
            return;
        std::this_thread::yield();
    }
}

AppOutcome AppSession::do_export_baked_vmd(std::size_t model, const std::string &resolved, const std::string &action,
                                           const FileDialogResult &origin) {
    // 取消旗标残留会把下一次导出也杀掉（没人按过的取消变成静默状态）。

    export_cancel_requested_.store(false);
    AppOutcome outcome = begin("export_baked_vmd", action);
    outcome.file_path = resolved;
    outcome.notes = dialog_notes(origin);
    outcome.file_source = origin.source;
    outcome.file_from_queue = origin.from_queue;
    const auto refuse = [&outcome, this](const std::string &why) {
        outcome.status = "refused";
        outcome.message = why;
        outcome.export_problem = why;
        last_error_ = why;
        return finish(outcome);
    };

    const std::filesystem::path fs_target = std::filesystem::u8path(resolved);
    const std::filesystem::path parent = fs_target.parent_path();
    std::error_code fs_error;
    if (!parent.empty() && !std::filesystem::is_directory(parent, fs_error)) {
        return refuse("export baked VMD " + quote(resolved) +
                      ": the DIRECTORY to write into does not exist:" + quote(parent.string()) +
                      " - create the directory first, then export; this layer does NOT create the directory for you,"
                      " and leaves NO half product behind.");
    }
    if (std::filesystem::is_directory(fs_target, fs_error)) {
        return refuse("export baked VMD " + quote(resolved) +
                      ": the target is already a DIRECTORY, cannot write into it - "
                      "the product path must point at a file (this layer does not guess which one you meant).");
    }
    std::error_code target_probe_error;
    const bool target_existed = std::filesystem::is_regular_file(fs_target, target_probe_error);

    outcome.export_model = model;
    outcome.export_model_identity = session_->model_identity_cell(model);
    const std::string export_model_path = session_->scene().models[model].source_path;
    if (export_model_path.empty()) {
        return refuse("export baked VMD " + quote(resolved) + ": " + model_cell(*session_, model) +
                      " records no source file on disk, so the bones and shapes of that model cannot be read to"
                      " bake them; nothing was written out.");
    }
    outcome.export_attempted = true;
    std::vector<std::uint8_t> motion_bytes;
    std::string encode_error;
    if (!session_->write_motion_bytes(model, &motion_bytes, &encode_error)) {
        return refuse("export baked VMD: encoding the motion of " + model_cell(*session_, model) +
                      " into VMD failed:" + encode_error +
                      " (the only encoder = reproduce_motion in eval/vmd_draft.h) - not one byte was written out.");
    }
    outcome.export_motion_bytes = motion_bytes.size();
    outcome.export_motion_sha256 = sha256_of_bytes(motion_bytes);

    const std::filesystem::path temp_root = std::filesystem::temp_directory_path(fs_error);
    if (fs_error) {
        return refuse(
            "export baked VMD: cannot get the system temporary directory (" + fs_error.message() +
            ") - the operator needs an output directory and without it there is nothing to run (not one byte was written out).");
    }
    std::error_code absolute_error;
    const std::filesystem::path absolute_target = std::filesystem::absolute(fs_target, absolute_error);
    const std::string scratch_key = (absolute_error ? fs_target : absolute_target).u8string();
    const std::filesystem::path scratch =
        temp_root / ("mmdm-export-baked-vmd-" + sha256_of_text(scratch_key).substr(0, 16) + "-" + unique_suffix("run"));
    std::filesystem::remove_all(scratch, fs_error);
    std::filesystem::create_directories(scratch, fs_error);
    if (fs_error) {
        return refuse("export baked VMD: cannot create the temporary directory " + quote(scratch.string()) + ":" +
                      fs_error.message() + " (not one byte was written out)");
    }
    outcome.export_scratch = scratch.string();
    const std::filesystem::path model_motion = scratch / "model-motion.vmd";
    {
        std::string write_error;
        if (!write_binary_bytes(model_motion.string(), motion_bytes.data(), motion_bytes.size(), &write_error)) {
            std::filesystem::remove_all(scratch, fs_error);
            return refuse("export baked VMD: cannot write the temporary motion file " + quote(model_motion.string()) +
                          ":" + write_error +
                          " (the temporary directory has been deleted; not one byte was written out)");
        }
    }
    outcome.export_motion_path = model_motion.string();

    const TimelineRun &meta = session_->meta();
    const int start_frame = meta.start_frame;
    const int end_frame = static_cast<int>(session_->timeline_end());
    mmdm::Params params;
    params["model"] = export_model_path;
    params["motion"] = model_motion.string();
    params["output-dir"] = scratch.string();
    params["start"] = std::to_string(start_frame);
    params["end"] = std::to_string(end_frame);
    if (meta.profile == "none" || meta.profile.empty()) {
        params["physics"] = "off";
    } else {
        params["physics"] = "on";
        params["profile"] = meta.profile_handover.empty() ? meta.profile : meta.profile_handover;
        if (!meta.profile_sha256.empty())
            params["profile-sha256"] = meta.profile_sha256;
        params["gravity"] =
            number_text(meta.gravity.x) + "," + number_text(meta.gravity.y) + "," + number_text(meta.gravity.z);
        params["substeps"] = std::to_string(meta.substeps);
    }
    std::string params_text;
    for (const auto &entry : params) {
        if (!params_text.empty())
            params_text += " ";
        params_text += entry.first + "=" + quote(entry.second);
    }
    outcome.export_operator = "bake";
    outcome.export_params = params_text;

    const long long export_frame_total = end_frame - static_cast<long long>(start_frame) + 1;

    std::shared_ptr<ExportJob> job = std::make_shared<ExportJob>();
    const auto deliver = [&outcome, this](const OperatorProgress &event) {
        AppExportProgressReport &report = outcome.export_progress;
        if (event.kind == OperatorProgress::Kind::Frames) {
            if (report.frame_events == 0) {
                report.frame_first = event.done;
            } else {
                if (event.done < report.frame_done)
                    report.frame_monotone = false;
                if (event.done != report.frame_done + 1)
                    report.frame_per_frame = false;
            }
            ++report.frame_events;
            report.frame_done = event.done;
            report.frame_total = event.total;
        } else {
            ++report.stage_events;
            report.stage = event.stage;
            report.stage_step = event.step;
            report.stage_steps = event.steps;
        }
        if (!export_progress_callback_)
            return;
        try {
            AppExportProgress front;
            front.frame_kind = event.kind == OperatorProgress::Kind::Frames;
            front.done = event.done;
            front.total = event.total;
            front.stage = event.stage;
            front.step = event.step;
            front.steps = event.steps;
            export_progress_callback_(front);
        } catch (const std::exception &error) {
            ++report.callback_errors;
            if (report.callback_error.empty()) {
                report.callback_error = std::string("the progress callback threw an exception:") + error.what();
            }
        } catch (...) {
            ++report.callback_errors;
            if (report.callback_error.empty()) {
                report.callback_error = "the progress callback threw (not a std::exception)";
            }
        }
    };
    const auto cancel_requested = [this]() { return export_cancel_requested_.load(); };
    const std::string export_hold_dir = the_export_hold_dir();
    bool held_open = false;
    const auto drain = [&job, &deliver, &cancel_requested, &export_hold_dir, &held_open](bool *cancelled) {
        std::deque<OperatorProgress> batch;
        bool finished = false;
        {
            std::lock_guard<std::mutex> lock(job->mutex);
            batch.swap(job->pending);
            finished = job->finished;
        }
        for (const OperatorProgress &event : batch) {
            deliver(event);
            hold_here_until_the_criterion_says_go(export_hold_dir, &held_open, cancel_requested);
            if (cancel_requested()) {
                *cancelled = true;
                break;
            }
        }
        return finished;
    };

    std::thread worker;
    try {
        worker = std::thread([job, params, scratch]() {
            try {
                mmdm::set_operator_progress_sink([job](const OperatorProgress &event) {
                    std::lock_guard<std::mutex> lock(job->mutex);
                    job->pending.push_back(event);
                });
                job->status = call_operator("bake", params, job->result, Way::Execute, nullptr, &job->problem);
                mmdm::clear_operator_progress_sink();
            } catch (const std::exception &error) {
                job->worker_exception = error.what();
            } catch (...) {
                job->worker_exception = " (an exception that is not a std::exception)";
            }
            bool abandoned = false;
            {
                std::lock_guard<std::mutex> lock(job->mutex);
                abandoned = job->abandoned;
                job->finished = true;
            }
            if (abandoned) {
                std::error_code cleanup_error;
                std::filesystem::remove_all(scratch, cleanup_error);
            }
        });
    } catch (const std::exception &error) {
        std::filesystem::remove_all(scratch, fs_error);
        return refuse(
            "export baked VMD " + quote(resolved) + ": cannot start the WORKER THREAD:" + error.what() +
            " (the bake did not run - not one byte was written out by this run; the temporary directory has been deleted)");
    }
    export_in_progress_ = true;
    bool cancelled = false;
    for (;;) {
        if (pump_) {
            ++outcome.export_progress.pumps;
            try {
                pump_();
            } catch (const std::exception &error) {
                if (outcome.export_progress.callback_error.empty()) {
                    outcome.export_progress.callback_error =
                        std::string("the event loop pump threw an exception:") + error.what();
                }
            } catch (...) {
                if (outcome.export_progress.callback_error.empty()) {
                    outcome.export_progress.callback_error = "the event loop pump threw (not a std::exception)";
                }
            }
        } else {
            std::this_thread::sleep_for(std::chrono::milliseconds(2));
        }
        if (cancel_requested()) {
            cancelled = true;
            break;
        }
        if (drain(&cancelled))
            break;
        if (cancelled)
            break;
    }
    if (cancelled) {
        bool finished = false;
        {
            std::lock_guard<std::mutex> lock(job->mutex);
            finished = job->finished;
        }
        if (finished) {
            worker.join();
        } else {
            {
                std::lock_guard<std::mutex> lock(job->mutex);
                job->abandoned = true;
            }
            worker.detach();
        }
        export_in_progress_ = false;
        std::filesystem::remove_all(scratch, fs_error);
        outcome.export_ran_operator = true;
        outcome.export_cancelled = true;
        outcome.export_cancel_frame = outcome.export_progress.frame_done;
        const AppState now = state();
        const AppExportProgressReport &export_report = outcome.export_progress;
        std::string cancelled_at;
        if (export_report.frame_done <= 0) {
            cancelled_at = "before frame 1 of " + std::to_string(export_frame_total);
        } else if (export_report.stage_events > 0 && !export_report.stage.empty() &&
                   export_report.frame_done >= export_frame_total) {
            cancelled_at = "after frame " + std::to_string(export_report.frame_done) + " of " +
                           std::to_string(export_frame_total) + " (the frame bake was complete), inside the '" +
                           export_report.stage + "' stage at step " + std::to_string(export_report.stage_step) + "/" +
                           std::to_string(export_report.stage_steps);
        } else {
            cancelled_at =
                "at frame " + std::to_string(export_report.frame_done) + " of " + std::to_string(export_frame_total);
        }
        const std::string why =
            "export baked VMD " + quote(resolved) + ": CANCELLED " + cancelled_at +
            " (the cancel control in the window's progress cell was pressed) - NOTHING WAS INSTALLED: the target " +
            quote(resolved) +
            (target_existed
                 ? " was not written by a single byte (the file that was already there still holds the same bytes)"
                 : " was not created at all (this run wrote no file there)") +
            ", no .part file was left behind, the temporary directory " + quote(scratch.string()) +
            " and the motion it held were deleted, and the session's undo stack is unchanged (depth " +
            std::to_string(now.undo_depth) + " cursor " + std::to_string(now.undo_cursor) +
            " -- an export was never an undoable action). The operator call that was already in flight is discarded:"
            " a listener cannot break the bake (see src/operators/progress.h), so its product is thrown away and never"
            " reaches the target. The session is free for another export.";
        outcome.status = "cancelled";
        outcome.message = why;
        outcome.export_problem = why;
        last_error_ = why;
        return finish(std::move(outcome));
    }
    worker.join();
    export_in_progress_ = false;

    outcome.export_ran_operator = true;
    OperatorResult result = std::move(job->result);
    const std::string problem = job->problem;
    const CallStatus status = job->status;
    if (!job->worker_exception.empty()) {
        std::filesystem::remove_all(scratch, fs_error);
        return refuse("export baked VMD " + quote(resolved) +
                      ": an exception was thrown INSIDE THE WORKER THREAD:" + job->worker_exception +
                      " (the bake did not finish - the temporary directory has been deleted;"
                      " NOT ONE BYTE WAS WRITTEN OUT)");
    }
    outcome.export_operator_lines = result.log.size();
    for (const std::string &line : result.log)
        outcome.notes.push_back(line);
    if (status != CallStatus::Ran || !result.ok) {
        std::filesystem::remove_all(scratch, fs_error);
        const std::string why = problem.empty() ? unnamed_operator_failure(result) : problem;
        return refuse("export baked VMD " + quote(resolved) + ": the bake operator did not run (" +
                      (status == CallStatus::Ran ? std::string("the execute verdict is negative")
                                                 : std::string("the operator entry refused")) +
                      ": " + why + " (the temporary directory has been deleted; NOT ONE BYTE WAS WRITTEN OUT)");
    }

    const std::filesystem::path product_file = scratch / (file_stem(export_model_path) + "_baked.vmd");
    std::vector<std::uint8_t> product;
    std::string read_error;
    if (!nanoem_support::read_binary_file(product_file.string(), product, read_error)) {
        std::filesystem::remove_all(scratch, fs_error);
        return refuse("export baked VMD " + quote(resolved) + ": the operator reports success, yet its product " +
                      quote(product_file.string()) + " cannot be read back:" + read_error +
                      " (the temporary directory has been deleted; NOT ONE BYTE WAS WRITTEN OUT)");
    }
    if (product.empty()) {
        std::filesystem::remove_all(scratch, fs_error);
        return refuse(
            "export baked VMD " + quote(resolved) +
            ": the product the operator wrote is an EMPTY file (0 bytes) - "
            "an empty product is not green (the temporary directory has been deleted; NOT ONE BYTE WAS WRITTEN OUT)");
    }
    const OperatorOutput *declared = nullptr;
    for (const OperatorOutput &output : result.outputs) {
        if (output.role == "baked_vmd") {
            declared = &output;
            break;
        }
    }
    if (declared == nullptr) {
        std::filesystem::remove_all(scratch, fs_error);
        return refuse(
            "export baked VMD " + quote(resolved) +
            ": the operator reports success, yet it did NOT NAME which"
            " product it wrote (role=baked_vmd) - without that ledger entry there is nothing to reconcile the one on disk against; it is not installed,"
            " and success is not reported (the temporary directory has been deleted; NOT ONE BYTE WAS WRITTEN OUT)");
    }
    const std::filesystem::path declared_path = std::filesystem::u8path(declared->path);
    if (declared_path.lexically_normal() != product_file.lexically_normal()) {
        std::filesystem::remove_all(scratch, fs_error);
        return refuse(
            "export baked VMD " + quote(resolved) + ": the product path reported by the operator " +
            quote(declared->path) + " is not the one it should have written " + quote(product_file.string()) +
            " (the ledger does not match so nothing is installed; the temporary directory has been deleted; NOT ONE BYTE WAS WRITTEN OUT)");
    }
    const std::string disk_sha = sha256_of_bytes(product);
    if (declared->bytes != static_cast<long long>(product.size()) || declared->sha256 != disk_sha) {
        std::filesystem::remove_all(scratch, fs_error);
        return refuse(
            "export baked VMD " + quote(resolved) + ": the product reported by the operator is " +
            std::to_string(declared->bytes) + " bytes sha256=" + declared->sha256 + ", the one on disk is " +
            std::to_string(product.size()) + " bytes sha256=" + disk_sha +
            " - the two are not the same batch of bytes (what was read is not the one the operator just wrote); it is not installed and success is not reported"
            " (the temporary directory has been deleted; NOT ONE BYTE WAS WRITTEN OUT)");
    }
    const std::string part_path = resolved + "." + unique_suffix("part");
    std::string write_error;
    if (!write_binary_bytes(part_path, product.data(), product.size(), &write_error)) {
        std::filesystem::remove(std::filesystem::u8path(part_path), fs_error);
        std::filesystem::remove_all(scratch, fs_error);
        return refuse("export baked VMD " + quote(resolved) + ": writing to disk failed:" + write_error +
                      " (the temporary file " + quote(part_path) +
                      " has been deleted - NO half product is left; the file that was there on disk"
                      " is untouched by a single byte)");
    }
    std::filesystem::rename(std::filesystem::u8path(part_path), fs_target, fs_error);
    if (fs_error) {
        const std::string why = system_error_text(fs_error);
        std::filesystem::remove(std::filesystem::u8path(part_path), fs_error);
        std::filesystem::remove_all(scratch, fs_error);
        return refuse(
            "export baked VMD " + quote(resolved) + ": renaming the temporary file into the product failed:" + why +
            " (the temporary file has been deleted - NO half product is left; the file that was there on disk is untouched by a single byte)");
    }
    report_export_commit(resolved, static_cast<long long>(product.size()), disk_sha,
                         outcome.export_progress.frame_events + outcome.export_progress.stage_events);
    std::filesystem::remove_all(scratch, fs_error);

    outcome.export_ok = true;
    outcome.export_product_path = resolved;
    outcome.export_product_bytes = product.size();
    outcome.export_product_sha256 = disk_sha;
    outcome.ok = true;
    outcome.status = "ok";
    outcome.product_summary = "export baked VMD: the product " + quote(resolved) + " " +
                              std::to_string(outcome.export_product_bytes) +
                              " bytes sha256=" + outcome.export_product_sha256;
    outcome.message =
        "export baked VMD " + quote(resolved) + ": the product " + std::to_string(outcome.export_product_bytes) +
        " bytes sha256=" + outcome.export_product_sha256 +
        "; what run_operator(\"bake\") through the OPERATOR ENTRY runs is"
        " is the SAME operator (arguments:" +
        params_text + "); it baked " + model_cell(*session_, model) + ", whose source is " + quote(export_model_path) +
        "; the motion handed to the operator is THAT MODEL'S OWN MOTION (materialised " +
        std::to_string(outcome.export_motion_bytes) + " bytes sha256=" + outcome.export_motion_sha256 +
        ", the single encoder reproduce_motion) - its bone and morph keys and no camera key at all, because the"
        " scene's camera track is the scene's and has its own door (export_camera): " +
        std::to_string(session_->scene().camera_keyframes.size()) +
        " of them stayed out of this product; * the source PMX / source VMD "
        "are not written by a single byte, and the product directory holds exactly one more file (the operator manifest is written into the temporary directory and"
        " was deleted along with it) *" +
        export_progress_text(outcome.export_progress);
    return finish(std::move(outcome));
}

AppOutcome AppSession::export_camera(const std::string &path, const std::string &action) {
    AppOutcome outcome = begin("export_camera", action);
    if (session_ == nullptr) {
        outcome.status = "refused";
        outcome.message = "export camera: there is no session yet (first File -> New Project, or open a project"
                          " file) - a camera track belongs to the SCENE, and a session is what holds one.";
        last_error_ = outcome.message;
        outcome.export_problem = outcome.message;
        return finish(std::move(outcome));
    }
    return do_export_camera(path, action);
}

AppOutcome AppSession::do_export_camera(const std::string &resolved, const std::string &action) {
    AppOutcome outcome = begin("export_camera", action);
    outcome.file_path = resolved;
    const auto refuse = [&outcome, this](const std::string &why) {
        outcome.status = "refused";
        outcome.message = why;
        outcome.export_problem = why;
        last_error_ = why;
        return finish(outcome);
    };
    if (resolved.empty()) {
        return refuse("export camera: this call names no path, and a camera track is written to a file - name one"
                      " (nothing was written)");
    }
    const std::vector<CameraKeyframe> &track = session_->scene().camera_keyframes;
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
    if (!session_->write_camera_bytes(&bytes, &encode_error)) {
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
                      std::to_string(session_->scene().models.size()) +
                      " model instance(s) here is in it, and no model had to be named to write it";
    return finish(std::move(outcome));
}

std::string AppSession::suggested_export_name(std::size_t model) const {
    //   建议的名字出自要点名那一份模型自己的来源：别的模型的文件名不该冒充这一份的产物名。
    const Scene &scene = session_->scene();
    const std::string &source = model < scene.models.size() ? scene.models[model].source_path : std::string();
    const std::string stem = file_stem(source.empty() ? std::string("model") : source);
    return stem + "_baked.vmd";
}

}
}
