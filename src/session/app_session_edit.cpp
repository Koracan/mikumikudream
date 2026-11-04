#include "session/app_session.h"

#include "core/file_ops.h"
#include "eval/pose_components.h"
#include "session/digest_sources.h"
#include "session/edit_seam.h"
#include "session/file_dialogs.h"
#include "session/phase_ledger.h"
#include "session/selection.h"
#include "session/session_borrow.h"
#include "io/json_writer.h"
#include "io/nanoem_support.h"
#include "session/content_digest.h"
#include "session/session_decls.h"
#include "operators/progress.h"
#include "operators/registry.h"
#include "report/digest.h"

#include <algorithm>
#include <cctype>
#include <chrono>
#include <cmath>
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

AppOutcome AppSession::set_frame(int frame, const std::string &action) {
    AppOutcome outcome = begin("set_frame", action);
    if (timeline_session() == nullptr) {
        outcome.status = "refused";
        outcome.message =
            "set_frame(" + std::to_string(frame) +
            "): there is no session yet (first new project / import a model) - there is nowhere to put the frame number";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    timeline_session()->go_to(static_cast<FrameIndex>(frame));
    if (!timeline_session()->last_error().empty()) {
        outcome.status = "refused";
        outcome.message = "set_frame(" + std::to_string(frame) + ") was refused:" + timeline_session()->last_error();
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message =
        "set_frame(" + std::to_string(frame) + "): " + timeline_session()->the_world_and_the_cursor_text();
    return finish(std::move(outcome));
}

AppOutcome AppSession::step_frame(int frames, const std::string &action) {
    AppOutcome outcome = begin("step_frame", action);
    if (timeline_session() == nullptr) {
        outcome.status = "refused";
        outcome.message = "step_frame(" + std::to_string(frames) +
                          "): there is no session yet (first new project / import a model) - there is no cursor"
                          " to move";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const int start = timeline_session()->meta().start_frame;
    const int live_end = static_cast<int>(timeline_session()->timeline_end());
    const int end = live_end < start ? start : live_end;
    const int before = timeline_session()->display_frame() >= 0 ? timeline_session()->display_frame() : start;
    const long long asked = static_cast<long long>(before) + static_cast<long long>(frames);
    long long target = asked;
    if (target < start)
        target = start;
    if (target > end)
        target = end;
    const bool clamped = target != asked;
    timeline_session()->go_to(static_cast<FrameIndex>(target));
    if (!timeline_session()->last_error().empty()) {
        outcome.status = "refused";
        outcome.message = "step_frame(" + std::to_string(frames) + ") was refused:" + timeline_session()->last_error();
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = "step_frame(" + std::to_string(frames) +
                      "): " + timeline_session()->the_world_and_the_cursor_text() + " (the step went from frame " +
                      std::to_string(before) + " to frame " + std::to_string(target) +
                      (clamped ? ", asked for frame " + std::to_string(asked) + " and clamped to the " +
                                     (target == start ? std::string("first") : std::string("last")) + " frame"
                               : std::string()) +
                      ")";
    return finish(std::move(outcome));
}

AppOutcome AppSession::build_ik_graph(bool force, const ModelAddress &model, const std::string &action) {
    AppOutcome outcome = begin("build_ik_graph", action);
    if (timeline_session() == nullptr) {
        outcome.status = "refused";
        outcome.message =
            "build_ik_graph: there is no session yet (first new project / import a model) - there is no PMX IK to "
            "derive a constraint graph from, and nothing was written";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    std::size_t target = 0;
    if (!the_model_this_call_names(model, "build_ik_graph", &outcome, &target))
        return finish(std::move(outcome));
    IkGraphBuildReport report;
    std::string problem;
    if (!timeline_session()->build_ik_graph_from_model(target, force, &report, &problem)) {
        outcome.status = "refused";
        outcome.message = problem;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = "build_ik_graph: the constraint graph of " + model_cell(*timeline_session(), target) +
                      " was derived from its own PMX IK: constraints=" + std::to_string(report.constraints) + " from " +
                      std::to_string(report.ik_bones) +
                      " enabled IK bone(s), chain links=" + std::to_string(report.links) +
                      ", limit boxes=" + std::to_string(report.limit_boxes) + ", source=" + report.source +
                      (report.replaced_a_different_graph
                           ? std::string("; the graph this session held was not the one a derivation produces, and "
                                         "force replaced it")
                           : std::string()) +
                      ". One undo step puts back the graph this session held before, source and all."
                      " What this does NOT say: that the solver's order matches MikuMikuDance's - it only says where"
                      " the graph comes from";
    return finish(std::move(outcome));
}

AppOutcome AppSession::build_controllers(bool force, const ModelAddress &model, const std::string &action) {
    AppOutcome outcome = begin("build_controllers", action);
    if (timeline_session() == nullptr) {
        outcome.status = "refused";
        outcome.message =
            "build_controllers: there is no session yet (first new project / import a model) - there is no skeleton"
            " to recognize a chain in, and nothing was written";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    std::size_t target = 0;
    if (!the_model_this_call_names(model, "build_controllers", &outcome, &target))
        return finish(std::move(outcome));
    IkControllerBuildReport report;
    std::string problem;
    if (!timeline_session()->build_controllers_from_model(target, force, &report, &problem)) {
        outcome.status = "refused";
        outcome.message = problem;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    outcome.ok = true;
    outcome.status = "ok";
    std::string chains;
    for (const std::string &line : report.chain_lines)
        chains += (chains.empty() ? "" : "; ") + line;
    std::string controllers;
    for (const std::string &name : report.controllers)
        controllers += (controllers.empty() ? "" : ", ") + name;
    std::string skipped;
    for (const std::string &line : report.refused)
        skipped += (skipped.empty() ? "" : "; ") + line;
    outcome.message =
        "build_controllers: for " + model_cell(*timeline_session(), target) + ", " + std::to_string(report.generated) +
        " constraint(s) were generated (source=controller)"
        " over " +
        std::to_string(report.chains) + " chain(s): " + chains + "; the graph now holds " +
        std::to_string(report.constraints) + " constraint(s), " + std::to_string(report.derived) +
        " of them derived from this model's own IK (untouched), " + std::to_string(report.generated) +
        " generated; controllers " +
        (controllers.empty() ? std::string("(none new: they were already there)") : controllers) +
        (skipped.empty() ? std::string() : "; left alone: " + skipped) + "; source=" + report.source +
        (report.replaced_a_different_graph
             ? std::string("; the graph this session held was not the one this action produces, and force replaced it")
             : std::string()) +
        ". Generation writes no key: the action is untouched. One undo step puts back the graph and the controller"
        " tracks this session held before.";
    return finish(std::move(outcome));
}

AppOutcome AppSession::collapse_controllers(const ModelAddress &model, const std::string &action) {
    AppOutcome outcome = begin("collapse_controllers", action);
    if (timeline_session() == nullptr) {
        outcome.status = "refused";
        outcome.message = "collapse_controllers: there is no session yet (first new project / import a model) - there"
                          " is no controller to fold and nothing was written";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    std::size_t target = 0;
    if (!the_model_this_call_names(model, "collapse_controllers", &outcome, &target))
        return finish(std::move(outcome));
    ControllerFoldReport report;
    std::string problem;
    if (!timeline_session()->collapse_controllers_into_plain_fk(target, &report, &problem)) {
        outcome.status = "refused";
        outcome.message = problem;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    std::string bones;
    for (const std::string &name : report.bones)
        bones += (bones.empty() ? "" : ", ") + name;
    std::string controllers;
    for (const std::string &name : report.controllers)
        controllers += (controllers.empty() ? "" : ", ") + name;
    std::string skipped;
    for (const std::string &line : report.skipped)
        skipped += (skipped.empty() ? "" : "; ") + line;
    char buffer[1400];
    std::snprintf(
        buffer, sizeof(buffer),
        "collapse_controllers: %zu of %zu frame(s) the graph's controllers drove were folded into plain FK (%zu"
        " solve(s), %zu link key(s) on [%s], worst residual %.9g, requested_goal=(%.9g,%.9g,%.9g)"
        " requested_distance=%.9g), and in the SAME transaction %zu controller key(s)"
        " of [%s] were dropped, so no controller of this graph says anything about the folded frames any more;"
        " %zu constraint(s) were read, %zu driven frame(s) were left alone%s. Collapsing again changes no byte (the"
        " folded frames are no longer driven); one undo step puts the bone keys and the controller keys back"
        " together",
        report.folded_frames, report.driven_frames, report.solves, report.bone_keys,
        bones.empty() ? "(none)" : bones.c_str(), static_cast<double>(report.worst_residual),
        static_cast<double>(report.requested_goal.x), static_cast<double>(report.requested_goal.y),
        static_cast<double>(report.requested_goal.z), static_cast<double>(report.worst_requested_distance),
        report.controller_keys, controllers.empty() ? "(none)" : controllers.c_str(), report.constraints,
        report.driven_frames - report.folded_frames, skipped.empty() ? "" : (" (" + skipped + ")").c_str());
    outcome.message = std::string(buffer) + " | " + model_cell(*timeline_session(), target);
    if (report.folded_frames == 0 && report.controller_keys == 0) {
        outcome.ok = true;
        outcome.status = "ok";
        outcome.message = std::string(buffer) + " (nothing was changed and no undo entry was made) | " +
                          model_cell(*timeline_session(), target);
        return finish(std::move(outcome));
    }
    timeline_session()->refresh_after_edit(target);
    const std::string note = reevaluate_at_the_live_frame();
    outcome.ok = true;
    outcome.status = "ok";
    outcome.edit_attempted = true;
    outcome.edit_ok = true;
    outcome.edit_wrote = true;
    outcome.edit_operator = "collapse_controllers";
    outcome.edit_status = "ok";
    outcome.message = std::string(buffer) + " | " + model_cell(*timeline_session(), target) + " | undo stack depth " +
                      std::to_string(timeline_session()->undo_depth()) + " / cursor " +
                      std::to_string(timeline_session()->undo_cursor()) + note;
    return finish(std::move(outcome));
}

std::string AppSession::reevaluate_at_the_live_frame() {
    if (timeline_session() == nullptr)
        return std::string();
    const int start = timeline_session()->meta().start_frame;
    const int live_end = static_cast<int>(timeline_session()->timeline_end());
    int target = timeline_session()->display_frame();
    std::string note;
    if (target < start || target > live_end) {
        const int old = target;
        target = start;
        note = "(this step made the live range [" + std::to_string(start) + ", " + std::to_string(live_end) +
               "], and the frame it stood at before, " + std::to_string(old) +
               ", is not inside it => the session stands at the start frame " + std::to_string(start) + ")";
    }
    timeline_session()->go_to(static_cast<FrameIndex>(target));
    if (!timeline_session()->last_error().empty()) {
        note += "(the re-evaluation failed:" + timeline_session()->last_error() + ")";
    }
    return note;
}

void AppSession::reevaluate_after_edit(AppOutcome *outcome) {
    if (outcome == nullptr)
        return;
    outcome->message += reevaluate_at_the_live_frame();
}

std::string AppSession::refresh_after_edit() {
    if (timeline_session() == nullptr)
        return std::string();
    timeline_session()->refresh_after_edit(current_model().index);
    return reevaluate_at_the_live_frame();
}

AppOutcome AppSession::delete_model(const ModelAddress &model, const std::string &action) {
    AppOutcome outcome = begin("delete_model", action);
    if (timeline_session() == nullptr) {
        outcome.status = "refused";
        outcome.message =
            "delete_model: there is no session yet (first new project / import a model) - there is no scene a model"
            " could be taken out of; nothing was done";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const std::size_t held = timeline_session()->scene().models.size();
    if (held == 0) {
        outcome.status = "refused";
        outcome.message = "delete_model: this session holds 0 model instance(s) - there is nothing to take out (0 is"
                          " a legal scene, not a missing model); nothing was done and the undo stack did not move";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    std::size_t target = 0;
    if (!the_model_this_call_names(model, "delete_model", &outcome, &target))
        return finish(std::move(outcome));
    timeline_session()->clear_gesture_override();
    //   站在哪一份上是按身份说的：拿走的不是站着的那一份时，站着的仍是同一个实例（它只会因为前面的空位而挪下标）。
    const std::size_t standing = current_model().index;
    //   这几格在拿走之前读：那一下之后这一份就不在场景里了（答案要按名说出去的是它自己那一份）。
    const ModelInstance &going = timeline_session()->scene().models[target];
    const int going_number = going.identity;
    const std::string identity = model_identity_text(going.identity);
    const std::string name = going.name;
    const std::string reference = timeline_session()->model_reference(target);
    const std::size_t bone_keys = going.motion.bone_keyframe_count();
    const std::size_t morph_keys = going.motion.morph_keyframe_count();
    const bool had_graph = timeline_session()->has_ik_graph(target);
    const std::size_t depth_before = timeline_session()->undo_depth();
    ModelRemoveDelta taken;
    std::string problem;
    if (!timeline_session()->remove_the_model(target, &taken, &problem)) {
        outcome.status = "refused";
        outcome.message = "delete_model: model " + std::to_string(target) + " was refused:" + problem +
                          "; nothing was done and the undo stack did not move";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    {
        EditDelta delta;
        delta.kind = EditDeltaKind::ModelRemove;
        delta.model_remove = std::move(taken);
        timeline_session()->undo_stack().record(delta);
    }
    timeline_session()->note_edit_data_may_have_changed();
    //   这一份的号退场了：手里那一批不再有它那一格，它那一池也不再属于谁（号是一份工程自己的，不留着给下一份用）。
    cache().assembly.forget_the_model(going_number);
    const std::size_t remaining = timeline_session()->scene().models.size();
    //   接替的规则只有这一句：拿走的就是站着的那一份时，同下标那一份（原来是后一个）接替它，拿走的是最后一份
    //   就由前一个接；拿走的不是站着的那一份时，站着的还是同一个实例，只因排在它前面的空位往前挪一格。
    std::size_t landed = standing;
    if (remaining == 0)
        landed = 0;
    else if (target < standing)
        landed = standing - 1;
    else if (target == standing)
        landed = std::min(target, remaining - 1);
    //   拿走的就是站着的那一份：选择清空，不去猜接替那一份里同号的骨是谁（号只在模型内有意义）。
    //   拿走的是别的模型：选择不动，只是它属于的那一份可能因前面的空位挪了一格。
    if (remaining == 0 || target == standing)
        gizmo().stand_on_the_model(landed);
    else
        gizmo().the_current_model_moved_to(landed);
    //   一次删除是编辑数据：帧缓存与世界都得作废（否则装配拿到的还是删之前那一份求值结果）。
    timeline_session()->refresh_after_edit(landed);
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = "delete_model: took model " + std::to_string(target) + " (identity " + identity +
                      (reference.empty() ? std::string() : (", reference '" + reference + "'")) +
                      (name.empty() ? std::string() : (", name '" + name + "'")) +
                      ") out of the scene together with its motion (bone keys " + std::to_string(bone_keys) +
                      " / morph keys " + std::to_string(morph_keys) +
                      "), its morph weights and its constraint graph (" + (had_graph ? "one graph" : "none") +
                      "); one gesture, one undo entry (undo stack depth " + std::to_string(depth_before) + " -> " +
                      std::to_string(timeline_session()->undo_depth()) + ") puts it back at index " +
                      std::to_string(target) + " as it was";
    if (remaining == 0) {
        outcome.message +=
            "; it was the last model instance, so the scene now holds 0 model instance(s) and there is NO current"
            " model - an empty scene is still a project (the session stands and the project saves and opens);"
            " the selection was cleared with it";
    } else {
        const ModelInstance &now = timeline_session()->scene().models[landed];
        outcome.message +=
            "; the scene now holds " + std::to_string(remaining) +
            " model instance(s) and the current"
            " model is model " +
            std::to_string(landed) + " (identity " + model_identity_text(now.identity) +
            (timeline_session()->model_reference(landed).empty()
                 ? std::string()
                 : (", reference '" + timeline_session()->model_reference(landed) + "'")) +
            ")" +
            (target != standing
                 ? std::string(" - the current model is still that same instance (it was not the one"
                               " that was taken out) and the selection was left where it was")
                 : std::string(" - the selection was cleared: its bone indices belong to the model that was"
                               " taken out and would land on another model's same-numbered bones") +
                       (target < remaining ? std::string("; it took the index of the one that was taken out")
                                           : std::string("; the last one was taken out, so the previous one is"
                                                         " current")));
    }
    reevaluate_after_edit(&outcome);
    return finish(std::move(outcome));
}

AppOutcome AppSession::undo_or_redo(bool undo_direction, const std::string &action) {
    const char *command = undo_direction ? "undo" : "redo";
    AppOutcome outcome = begin(command, action);
    if (timeline_session() == nullptr) {
        outcome.status = "refused";
        outcome.message = std::string(undo_direction ? "undo" : "redo") +
                          ": there is no session yet (first new project / import a model) - there is no edit to undo";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    //   撤销清空候选姿态：候选说的是"将要写进去的那一份"，编辑数据一被撤回去，它就不再是那一份了。
    timeline_session()->clear_gesture_override();
    const std::size_t standing_before = current_model().index;
    const std::size_t models_before = timeline_session()->scene().models.size();
    const UndoOutcome step =
        undo_direction ? timeline_session()->undo(standing_before) : timeline_session()->redo(standing_before);
    const std::size_t models_after = timeline_session()->scene().models.size();
    outcome.undo_attempted = true;
    outcome.undo_depth_before = step.depth_before;
    outcome.undo_depth_after = step.depth_after;
    outcome.undo_cursor_before = step.cursor_before;
    outcome.undo_cursor_after = step.cursor_after;
    outcome.undo_label = step.label;
    outcome.undo_deltas = step.deltas;
    outcome.undo_problem = step.problem;
    if (!step.ok) {
        outcome.status = "refused";
        outcome.message = std::string(undo_direction ? "undo" : "redo") + " did not happen:" + step.problem;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    //   这一步可能让场景里的模型数变了（撤销一次追加）：当前模型那一格跟着落到这步之后还在的那一份上。
    //   一份模型都不剩时没有可站的那一份，于是也不去站：那一下会把选择（比如场景相机）顺手清掉。
    if (models_after != models_before || (models_after != 0 && standing_before >= models_after))
        gizmo().stand_on_the_model(step.landed_model);
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = std::string(undo_direction ? "undo" : "redo") + " " + quote(step.label) + ":" +
                      std::to_string(step.deltas) + " deltas; depth " + std::to_string(step.depth_before) + " -> " +
                      std::to_string(step.depth_after) + ", cursor " + std::to_string(step.cursor_before) + " -> " +
                      std::to_string(step.cursor_after) + " (one step = one gesture)";
    reevaluate_after_edit(&outcome);
    return finish(std::move(outcome));
}

AppOutcome AppSession::undo(const std::string &action) { return undo_or_redo(true, action); }
AppOutcome AppSession::redo(const std::string &action) { return undo_or_redo(false, action); }

AppOutcome AppSession::select_index(int index, SelectMode mode, const char *command, const std::string &action,
                                    const std::string &extra, const ModelAddress &model) {
    AppOutcome outcome = begin(command, action);
    if (timeline_session() == nullptr || timeline_session()->scene().models.empty()) {
        outcome.status = "refused";
        outcome.message = "selected bone #" + std::to_string(index) +
                          ": this scene holds no model (a selection is a bone index of one model), so there is"
                          " nothing here to select a bone of - add a model first";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const Scene &scene = timeline_session()->scene();
    std::size_t target = 0;
    if (!the_model_this_call_names(model, command, &outcome, &target))
        return finish(std::move(outcome));
    const DeformSkeleton &skeleton = scene.models[target].skeleton();
    const int bones = static_cast<int>(skeleton.bones.size());
    if (index < 0 || index >= bones) {
        outcome.status = "refused";
        outcome.message = "selected bone #" + std::to_string(index) + ": this model has only " + std::to_string(bones) +
                          " bones (legal indices 0.." + std::to_string(bones - 1) +
                          ") - an out of range index must not be silently clamped";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    GizmoOp op;
    op.kind = GizmoOp::Kind::SelectBone;
    op.model = static_cast<int>(target);
    op.bone = index;
    op.select_mode = mode;
    const GizmoOpResult result = gizmo().run_op(op, 0, ViewportSite());
    if (!result.ok) {
        outcome.status = "refused";
        outcome.message = "selected bone #" + std::to_string(index) + ": the operator session refused:" + result.error;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    outcome.ok = true;
    outcome.status = "ok";
    const std::vector<std::string> selected = selected_bone_names();
    outcome.message =
        "selected bone #" + std::to_string(index) + " " + quote(selected_bone_name()) + " of " +
        model_cell(*timeline_session(), target) + " (" + quote(timeline_session()->model_reference(target)) +
        ") with mode " + select_mode_name(mode) + ": the selection holds " + std::to_string(selected.size()) +
        (selected.size() == 1 ? " bone" : " bones") +
        " and its main one (the one the handle is drawn over and the"
        " properties panel shows) is the last one clicked (a viewport pick and a structure view row click land on the"
        " SAME selected_bone and the same verdict)" +
        extra;
    return finish(std::move(outcome));
}

AppOutcome AppSession::select_bone(int index, SelectMode mode, const std::string &action, const ModelAddress &model) {
    return select_index(index, mode, "select_bone", action, std::string(), model);
}

void AppSession::stand_on_the_model(std::size_t model) {
    const bool moved = current_model().index != model;
    if (moved)
        gizmo().stand_on_the_model(model);
    else
        gizmo().clear_selection();
    if (!moved || timeline_session() == nullptr)
        return;
    //   换模型只跟着它自己那一份的派生量走：派生一张约束图会写进工程文件，于是会亮未存盘，而换人不算编辑。
    timeline_session()->follow_the_current_model(model);
}

AppOutcome AppSession::select_model(std::size_t model, const std::string &action) {
    AppOutcome outcome = begin("select_model", action);
    if (timeline_session() == nullptr || timeline_session()->scene().models.empty()) {
        outcome.status = "refused";
        outcome.message = "select model: this scene holds no model, so there is no model row to select";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    if (model >= timeline_session()->scene().models.size()) {
        outcome.status = "refused";
        outcome.message =
            "select model: refusing: model " + std::to_string(model) + " is not in this scene (it holds " +
            std::to_string(timeline_session()->scene().models.size()) + " model instance(s)); nothing was done";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    stand_on_the_model(model);
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message =
        "the MODEL (not a bone) was selected: model " + std::to_string(model) + " (" +
        model_identity_text(timeline_session()->scene().models[model].identity) +
        ") is the current model and the bone"
        " selection is cleared (selected_bone=-1, selected_bones=[]) - the model row of the structure view is the"
        " model itself, and the viewport and the structure view look at that one state; switching is not an edit,"
        " so nothing was written and the undo stack did not move";
    return finish(std::move(outcome));
}

AppOutcome AppSession::pick(float px, float py, ViewportSite site, const std::string &action) {
    AppOutcome outcome = begin("pick", action);
    if (timeline_session() == nullptr) {
        outcome.status = "refused";
        outcome.message =
            "viewport pick (" + number_text(px) + ", " + number_text(py) +
            "): there is no session yet - a pick reads the scene camera's gaze dot and the bone positions of the"
            " evaluated skeleton";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    GizmoOp op;
    op.kind = GizmoOp::Kind::Pick;
    op.px = px;
    op.py = py;
    const GizmoOpResult result = gizmo().run_op(op, 0, site);
    if (!result.ok) {
        outcome.status = "refused";
        outcome.message =
            "viewport pick (" + number_text(px) + ", " + number_text(py) + ") was refused:" + result.error;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const std::string evidence = "; pixel (" + number_text(px) + ", " + number_text(py) + "): candidates " +
                                 std::to_string(result.candidates) + " bones / hit " + std::to_string(result.hits) +
                                 " bones, verdict " +
                                 (result.picked ? (result.source.empty() ? std::string("-") : result.source)
                                                : std::string("(no marker holds this pixel)")) +
                                 ", t=" + number_text(result.t) + ", marker reach " + number_text(result.marker_reach) +
                                 " px, pixel distance " + number_text(result.pixel_distance) + " px";
    if (result.picked_camera) {
        const AppState now = state();
        outcome.ok = true;
        outcome.status = "ok";
        outcome.message =
            "viewport pick (" + number_text(px) + ", " + number_text(py) +
            "): the scene camera's gaze dot holds this pixel (its centre is (" + number_text(result.gaze_centre.x) +
            ", " + number_text(result.gaze_centre.y) + "), it is drawn and picked with a radius of " +
            number_text(result.gaze_radius) + " px, and this pixel is " + number_text(result.pixel_distance) +
            " px from that centre) => the selection is the scene camera (selected_camera=" +
            (now.selected_camera ? "true" : "false") + ", selected_bone=" + std::to_string(now.selected_bone) +
            ", the bone group holds " + std::to_string(now.selected_bones.size()) + " bone(s))";
        return finish(std::move(outcome));
    }
    if (!result.picked) {
        outcome.ok = true;
        outcome.status = "ok";
        outcome.message = "viewport pick (" + number_text(px) + ", " + number_text(py) + "): no bone was hit" +
                          evidence +
                          " => the selection is cleared (that is not a failure: clicking empty space selects nothing;"
                          " the bones whose influenced-vertex bounding boxes pass under this pixel are NOT markers and"
                          " are not picked)";
        return finish(std::move(outcome));
    }
    AppOutcome selected = select_index(result.bone, SelectMode::Replace, "pick", action, evidence);
    selected.pick_hit = true;
    selected.pick_bone = result.bone;
    selected.pick_bone_name = result.bone_name;
    selected.pick_source = result.source;
    selected.pick_t = result.t;
    selected.pick_candidates = result.candidates;
    selected.pick_hits = result.hits;
    return selected;
}

namespace {

//  投影那一句话：答案说的数与窗口账行报的是同一组（轴、留下的角、丢掉的 swing）。没有写下固定轴的骨没有这一句。
std::string the_projection_clause(const FixedAxisProjection &projection) {
    if (!projection.applied)
        return std::string();
    return "; this bone wrote down the fixed axis (" + vec3_text(projection.axis) +
           ") and turns around no other, so the typed rotation was projected onto it: " +
           number_text(projection.kept_degrees) + " deg kept about that axis and " +
           number_text(projection.dropped_degrees) + " deg of swing dropped (the key holds the projected rotation)";
}

} // namespace

AppOutcome AppSession::edit_pose(const std::string &component, double value, const std::string &action) {
    AppOutcome outcome = begin("edit_pose", action);
    outcome.edit_component = component;
    outcome.edit_value = value;
    const std::string what = "change number (" + component + " = " + number_text(value) + ")";
    if (timeline_session() == nullptr || timeline_session()->scene().models.empty()) {
        outcome.status = "refused";
        outcome.message = what +
                          ": this scene holds no model - a pose component is a key of one model's motion, and there"
                          " is no such key to write";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const std::string bone_name = selected_bone_name();
    if (bone_name.empty()) {
        outcome.status = "refused";
        outcome.message =
            what +
            ": NO BONE IS SELECTED YET - on which bone should this number be written?"
            " (click a bone in the viewport, or click a bone row in the structure view; the model row is the MODEL, not a bone)";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    //   候选姿态不是编辑数据：落笔之前先把它交还给编辑数据（与拖动松手同一个形状），写回缝读的是编辑数据。
    timeline_session()->clear_gesture_override();
    GizmoPoseEditRequest request;
    request.frame = timeline_session()->display_frame();
    request.bone_name = bone_name;
    request.component = component;
    request.value = value;
    const GizmoOpResult result = gizmo().edit_pose_component(request, 0);
    fill_edit(&outcome, result);
    if (!result.ok) {
        outcome.status = "refused";
        outcome.message = what + " was refused:" + result.error;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    outcome.ok = true;
    outcome.status = "ok";
    outcome.edit_component = component;
    outcome.edit_value = value;
    outcome.message = what + ": bone #" + std::to_string(result.bone) + " " + quote(bone_name) + " frame " +
                      std::to_string(result.frame) + " written into the motion (through the operator '" +
                      result.edit.operator_name + "' of the write-back seam: status=" + result.edit.status +
                      ", wrote_edit=" + (result.edit.wrote_edit ? "1" : "0") + ", overwrote " +
                      (result.edit_has_rotation ? "rotation" : "translation") + " component; undo stack depth " +
                      std::to_string(timeline_session()->undo_depth()) + " / cursor " +
                      std::to_string(timeline_session()->undo_cursor()) + ")" +
                      the_projection_clause(result.projection);
    return finish(std::move(outcome));
}

AppOutcome AppSession::discard_candidate_pose(const std::string &action) {
    AppOutcome outcome = begin("discard_candidate_pose", action);
    if (timeline_session() == nullptr) {
        outcome.status = "refused";
        outcome.message =
            "discard candidate pose: there is no session yet (first new project / import a model) - there is no"
            " candidate pose to throw away; nothing was done";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const std::size_t bones = candidate_bone_names().size();
    const std::size_t morphs = candidate_morph_names().size();
    const bool camera = timeline_session()->gesture_override().camera_at() != nullptr;
    timeline_session()->clear_gesture_override();
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = bones + morphs == 0 && !camera
                          ? std::string("discard candidate pose: no candidate pose was held, so nothing changed - the"
                                        " frame already shows the pose the keys put there")
                          : ("discard candidate pose: the candidate pose of " + std::to_string(bones) +
                             " bone(s) and " + std::to_string(morphs) + " morph weight(s)" +
                             (camera ? std::string(" and the scene camera's candidate framing") : std::string()) +
                             " was thrown away - nothing was written, the undo"
                             " stack did not move, and the picture is back on what the keys put there");
    return finish(std::move(outcome));
}

AppOutcome AppSession::preview_pose_component(const std::string &component, double value, const std::string &action) {
    AppOutcome outcome = begin("edit_pose", action);
    outcome.edit_component = component;
    outcome.edit_value = value;
    const std::string what = "preview number (" + component + " = " + number_text(value) + ")";
    if (timeline_session() == nullptr || timeline_session()->scene().models.empty()) {
        outcome.status = "refused";
        outcome.message = what +
                          ": this scene holds no model - a candidate pose is a rotation of a bone, and this scene"
                          " has none to preview it on";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const int slot = pose_component_slot(component);
    if (slot < 0) {
        outcome.status = "refused";
        outcome.message = what + ": that is not a pose component (only " + pose_component_names_text(" / ") + ")";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    if (!std::isfinite(value)) {
        outcome.status = "refused";
        outcome.message = what + ": that is not a finite number, and a candidate pose has to be one";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const int bone = selected_bone_index();
    const std::string bone_name = selected_bone_name();
    if (bone < 0 || bone_name.empty()) {
        outcome.status = "refused";
        outcome.message = what +
                          ": NO BONE IS SELECTED YET - on which bone should this number be previewed?"
                          " (click a bone in the viewport, or click a bone row in the structure view; the model row is"
                          " the MODEL, not a bone)";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const bool rotation_component = pose_component_decls()[static_cast<std::size_t>(slot)].rotation;
    const Scene &scene = timeline_session()->scene();
    const std::size_t model = current_model().index;
    if (model >= scene.models.size() || static_cast<std::size_t>(bone) >= scene.models[model].skeleton().bones.size() ||
        !the_gesture_applies_to(scene.models[model].skeleton().bones[static_cast<std::size_t>(bone)],
                                rotation_component)) {
        outcome.status = "refused";
        outcome.message = what + ": bone #" + std::to_string(bone) + " " + quote(bone_name) + " says " +
                          (rotation_component ? "it cannot be rotated" : "it cannot be moved") +
                          " in its own bits, so this number does not apply to it; NOTHING was written and the undo"
                          " stack did not move";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const FrameIndex frame = static_cast<FrameIndex>(timeline_session()->display_frame());
    std::string problem;
    timeline_session()->go_to(frame);
    if (!timeline_session()->last_error().empty()) {
        outcome.status = "refused";
        outcome.message = what + " was refused:" + timeline_session()->last_error();
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const std::vector<ModelEvaluation> &results = timeline_session()->evaluator().poses_before_write_back();
    if (model >= results.size() || static_cast<std::size_t>(bone) >= results[model].bones.size()) {
        outcome.status = "refused";
        outcome.message =
            what + ": frame " + std::to_string(frame) + " has no evaluated pose for bone #" + std::to_string(bone);
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const BonePose &pose = results[model].bones[static_cast<std::size_t>(bone)];
    GestureOverrideBone entry;
    entry.bone = static_cast<BoneIndex>(bone);
    FixedAxisProjection projection;
    const int translation_slots = pose_translation_component_count();
    if (slot < translation_slots) {
        entry.has_translation = true;
        entry.translation = pose.anim_translate;
        (&entry.translation.x)[slot] = static_cast<float>(value);
    } else {
        entry.has_rotation = true;
        entry.rotation = pose.anim_rotate;
        (&entry.rotation.x)[slot - translation_slots] = static_cast<float>(value);
        //  落笔那一条走的是同一处投影：面板这一次预览看见的旋转就是回车写进键里的那一份。
        projection = project_onto_the_fixed_axis(scene.models[model].skeleton().bones[static_cast<std::size_t>(bone)],
                                                 entry.rotation);
        entry.rotation = projection.rotation;
    }
    GestureOverride candidate;
    candidate.model = model;
    candidate.put(entry);
    timeline_session()->set_gesture_override(candidate);
    if (!timeline_session()->beat_the_gesture(frame, &problem)) {
        timeline_session()->clear_gesture_override();
        outcome.status = "refused";
        outcome.message = what + " was refused:" + problem;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = what + ": bone #" + std::to_string(bone) + " " + quote(bone_name) + " frame " +
                      std::to_string(frame) +
                      " is held as the gesture override (evaluation reads it after the motion and before the appends"
                      " and the IK, so the child bones, the appends and the IK follow); no key, no undo entry, no"
                      " replay, nothing in the project file" +
                      the_projection_clause(projection);
    return finish(std::move(outcome));
}

AppOutcome AppSession::hold_morph_weight(const std::string &morph, double weight, MorphPhase phase,
                                         const ModelAddress &model, const std::string &action) {
    AppOutcome outcome = begin("edit_morph", action);
    outcome.edit_component = morph;
    outcome.edit_value = weight;
    const bool lands = phase == MorphPhase::Commit;
    const std::string what = std::string(lands ? "key morph weight (" : "hold morph weight (") + quote(morph) + " = " +
                             number_text(weight) + ")";
    if (timeline_session() == nullptr || timeline_session()->scene().models.empty()) {
        outcome.status = "refused";
        outcome.message = what +
                          ": this scene holds no model - a morph belongs to one model, so there is no weight of it to"
                          " hold";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    if (!std::isfinite(weight) || weight < 0.0 || weight > 1.0) {
        outcome.status = "refused";
        outcome.message = what + ": a morph weight is a number in [0, 1] (the slider's own range), and " +
                          number_text(weight) + " is not one; NOTHING was held and the undo stack did not move";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const Scene &scene = timeline_session()->scene();
    std::size_t target = 0;
    if (!the_model_this_call_names(model, "edit_morph", &outcome, &target))
        return finish(std::move(outcome));
    const ModelInstance &instance = scene.models[target];
    bool found = false;
    for (const Morph &one : instance.morphs()) {
        if (one.name == morph) {
            found = true;
            break;
        }
    }
    if (!found) {
        outcome.status = "refused";
        outcome.message = what + ": " + model_cell(*timeline_session(), target) +
                          " carries no morph"
                          " named " +
                          quote(morph) + " (" + std::to_string(instance.morphs().size()) +
                          " morph(s)) - a weight is keyed by a morph this model wrote down, and creating one is a"
                          " separate operation; NOTHING was held and the undo stack did not move";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const FrameIndex frame = static_cast<FrameIndex>(timeline_session()->display_frame());
    if (lands) {
        //   落笔：候选先交还给编辑数据，再走回车那一条写回缝（motion_set_morph_key）写下这一帧的形态键。
        timeline_session()->clear_gesture_override();
        MorphEditRequest edit;
        edit.model = target;
        edit.frame = static_cast<int>(frame);
        edit.morph = morph;
        edit.weight = static_cast<float>(weight);
        //   这一笔写回是口在那一次调用两头开的那条事务里落的（一次调用一次撤销）。
        const EditOutcome written = apply_morph_edit_request(*timeline_session(), edit, &timeline_session()->carrier());
        if (!written.ok) {
            outcome.status = "refused";
            outcome.message = what + " was refused:" + written.problem + "; nothing was written";
            last_error_ = outcome.message;
            return finish(std::move(outcome));
        }
        const MotionRange range = timeline_session()->refresh_after_edit(target, written.wrote_edit);
        const std::string note = reevaluate_at_the_live_frame();
        outcome.ok = true;
        outcome.status = "ok";
        outcome.edit_attempted = true;
        outcome.edit_ok = written.ok;
        outcome.edit_wrote = written.wrote_edit;
        outcome.edit_bone = morph;
        outcome.edit_frame = edit.frame;
        outcome.edit_operator = written.operator_name;
        outcome.edit_status = written.status;
        outcome.message =
            what + ": frame " + std::to_string(edit.frame) + " of " + model_cell(*timeline_session(), target) +
            " holds one morph key (through the operator '" + written.operator_name +
            "' of the write-back seam: status=" + written.status + ", wrote_edit=" + (written.wrote_edit ? "1" : "0") +
            ") - one key, one undo entry (undo stack depth " + std::to_string(timeline_session()->undo_depth()) +
            " / cursor " + std::to_string(timeline_session()->undo_cursor()) + ", live range " +
            std::to_string(range.timeline_end_before) + " -> " + std::to_string(range.timeline_end_after) + ")" + note;
        return finish(std::move(outcome));
    }
    //   候选姿态只有一份：它已经属于当前模型时把这一格加上去（骨与形态一起握着），否则从空的一份起手。
    GestureOverride candidate = timeline_session()->gesture_override();
    if (!candidate.belongs_to(target))
        candidate = GestureOverride{};
    candidate.model = target;
    GestureOverrideMorph entry;
    entry.name = morph;
    entry.weight = static_cast<float>(weight);
    candidate.put_morph(entry);
    timeline_session()->set_gesture_override(candidate);
    std::string problem;
    if (!timeline_session()->beat_the_gesture(frame, &problem)) {
        timeline_session()->clear_gesture_override();
        outcome.status = "refused";
        outcome.message = what + " was refused:" + problem;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const AppState now = state();
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = what + ": " + model_cell(*timeline_session(), target) + " frame " + std::to_string(frame) +
                      " is held as the gesture override (evaluation reads it after the motion's own sampled weight,"
                      " so the picture is the one these keys make); the candidate pose holds " +
                      std::to_string(now.candidate_morphs) + " morph weight(s) and " +
                      std::to_string(now.candidate_poses) +
                      " bone(s); no key, no undo entry, no replay, nothing in the project file";
    return finish(std::move(outcome));
}

AppOutcome AppSession::keypose(const std::string &bone_name, int frame, const std::string &action) {
    AppOutcome outcome = begin("keypose", action);
    //   场景相机不是任何一份模型的骨：它的键落在场景的镜头轨上，0 份模型的会话里照样写得成。
    const bool the_camera_is_the_target = gizmo().the_camera_is_the_write_target(bone_name);
    if (timeline_session() == nullptr || (timeline_session()->scene().models.empty() && !the_camera_is_the_target)) {
        outcome.status = "refused";
        outcome.message =
            "key pose: this scene holds no model - a key is written into one model's motion, and there is none here";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    if (playing()) {
        outcome.status = "refused";
        outcome.message =
            "key pose: the PLAYBACK is RUNNING - the frame a key would land on is whichever frame the playback has"
            " walked to by then, so it is not the frame you picked (stop the playback first); NOTHING was written and"
            " the undo stack did not move";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    std::string name = bone_name;
    if (name.empty())
        name = selected_bone_name();
    //   选中的是一个非骨控制器时，"写什么"由它回答：它的值住在它自己那一份里，不在任何骨键里。
    if (name.empty())
        name = gizmo().selection().controller;
    //   候选姿态里握着形态权重时，回车写的就是它：形态不用先选一根骨（它的名字就是它的身份）。
    const std::size_t morphs_held = candidate_morph_names().size();
    const bool holds_morphs = morphs_held != 0;
    if (name.empty() && !holds_morphs && !the_camera_is_the_target) {
        outcome.status = "refused";
        outcome.message =
            "key pose: NO BONE IS SELECTED YET - the selection IS the write target, so there is no bone to write the"
            " pose seen on this frame into (click a bone in the viewport, or click a bone row in the structure view;"
            " the model row is the MODEL, not a bone); NOTHING was written and the undo stack did not move";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const int target = frame < 0 ? timeline_session()->display_frame() : frame;
    GizmoOp op;
    op.kind = GizmoOp::Kind::KeyPose;
    op.edit_bone = name;
    op.edit_frame = target;
    const GizmoOpResult result = gizmo().run_op(op, 0, ViewportSite());
    fill_edit(&outcome, result);
    if (the_camera_is_the_target)
        return finish_the_camera_key(outcome, result, target);
    const std::string what = name.empty() ? std::string("the selected group") : ("bone '" + name + "'");
    if (!result.ok) {
        outcome.status = "refused";
        outcome.message = "key pose (" + what + " frame " + std::to_string(target) + ") was refused:" + result.error;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    outcome.ok = true;
    outcome.status = "ok";
    outcome.edit_bone = result.bone_name;
    outcome.edit_frame = target;
    const std::size_t written = result.group.size();
    std::string what_was_written;
    if (written != 0)
        what_was_written = std::to_string(written) + (written == 1 ? " bone key" : " bone keys");
    if (holds_morphs)
        what_was_written += (what_was_written.empty() ? "" : " and ") + std::to_string(morphs_held) +
                            (morphs_held == 1 ? " morph key" : " morph keys");
    outcome.message = "key pose: frame " + std::to_string(target) + " wrote " + what_was_written +
                      " in one transaction (one undo entry" +
                      (written == 0 ? std::string()
                                    : ("; main bone #" + std::to_string(result.bone) + " " + quote(result.bone_name))) +
                      "; through the operator '" + result.edit.operator_name +
                      "' of the write-back seam: wrote_edit=" + (result.edit.wrote_edit ? "1" : "0") +
                      (written == 0 ? std::string()
                                    : ("; the pose sha256 of this frame " + result.pose_before_sha256 + " -> " +
                                       result.pose_after_sha256 +
                                       " (identical => the frame you saw was not changed by this key write)")) +
                      "; undo stack depth " + std::to_string(timeline_session()->undo_depth()) + " / cursor " +
                      std::to_string(timeline_session()->undo_cursor()) + ")";
    return finish(std::move(outcome));
}

AppOutcome AppSession::camera_set_key(int frame, const Vec3 &look_at, const Vec3 &angle, float distance,
                                      float fov_degrees, bool perspective, const std::string &action) {
    AppOutcome outcome = begin("camera_set_key", action);
    if (timeline_session() == nullptr) {
        outcome.status = "refused";
        outcome.message =
            "write a camera key: there is no session yet - the camera track belongs to the scene, and there is none";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    if (playing()) {
        outcome.status = "refused";
        outcome.message =
            "write a camera key: the PLAYBACK is RUNNING - the frame a key would land on is whichever frame the"
            " playback has walked to by then, so it is not the frame you picked (stop the playback first); NOTHING"
            " was written and the undo stack did not move";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    CameraKeyRequest request;
    request.frame = frame;
    request.look_at = look_at;
    request.angle = angle;
    request.distance = distance;
    request.fov_degrees = fov_degrees;
    request.perspective = perspective;
    const EditOutcome written = apply_camera_key_request(*timeline_session(), request);
    const MotionRange range = timeline_session()->refresh_after_edit(0, written.wrote_edit);
    const std::string note = reevaluate_at_the_live_frame();
    outcome.edit_attempted = written.attempted;
    outcome.edit_ok = written.ok;
    outcome.edit_wrote = written.wrote_edit;
    outcome.edit_frame = frame;
    outcome.edit_operator = written.operator_name;
    outcome.edit_status = written.status;
    outcome.edit_problem = written.problem;
    if (!written.ok) {
        outcome.status = "refused";
        outcome.message = "write a camera key at frame " + std::to_string(frame) + " was refused:" + written.problem;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message =
        "write a camera key: frame " + std::to_string(frame) + " of the scene's own track " +
        (written.wrote_edit
             ? "holds one camera key (look-at (" + vec3_text(look_at) + "), angle (" + vec3_text(angle) +
                   "), distance " + number_text(distance) + ", field of view " + number_text(fov_degrees) +
                   " degrees rounded to whole degrees, perspective " + (perspective ? "on" : "off") + ")"
             : std::string("already carried exactly this key (nothing was written)")) +
        " (through the operator '" + written.operator_name + "' of the write-back seam: status=" + written.status +
        ", wrote_edit=" + (written.wrote_edit ? "1" : "0") + ") - one key, one undo entry (undo stack depth " +
        std::to_string(timeline_session()->undo_depth()) + " / cursor " +
        std::to_string(timeline_session()->undo_cursor()) + ", live range " +
        std::to_string(range.timeline_end_before) + " -> " + std::to_string(range.timeline_end_after) + ")" + note;
    return finish(std::move(outcome));
}

AppOutcome AppSession::finish_the_camera_key(AppOutcome outcome, const GizmoOpResult &result, int frame) {
    if (!result.ok) {
        outcome.status = "refused";
        outcome.message =
            "key pose (the scene camera, frame " + std::to_string(frame) + ") was refused:" + result.error;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    outcome.ok = true;
    outcome.status = "ok";
    outcome.edit_bone.clear();
    outcome.edit_bone_index = -1;
    outcome.edit_frame = frame;
    outcome.edit_operator = result.edit.operator_name;
    outcome.edit_status = result.edit.status;
    outcome.message =
        "key pose: frame " + std::to_string(frame) + " wrote one camera key of the scene's own track (look-at (" +
        vec3_text(result.camera.look_at) + "), angle (" + vec3_text(result.camera.angle) + "), distance " +
        number_text(result.camera.distance) + ", field of view " + number_text(result.camera.fov_degrees) +
        " degrees, perspective " + (result.camera.perspective ? "on" : "off") +
        ") in one transaction (one undo entry; through the operator '" + result.edit.operator_name +
        "' of the write-back seam: status=" + result.edit.status +
        ", wrote_edit=" + (result.edit.wrote_edit ? "1" : "0") +
        (result.edit.wrote_edit ? "" : " (this frame already carried exactly this key)") + "; undo stack depth " +
        std::to_string(timeline_session()->undo_depth()) + " / cursor " +
        std::to_string(timeline_session()->undo_cursor()) + ")";
    return finish(std::move(outcome));
}

AppOutcome AppSession::mouse_op(const GizmoOp &op, ViewportSite site, const std::string &action) {
    const char *command = op.kind == GizmoOp::Kind::Grab ? "grab_viewport" : "drag_viewport";
    AppOutcome outcome = begin(command, action);
    if (timeline_session() == nullptr || timeline_session()->scene().models.empty()) {
        outcome.status = "refused";
        outcome.message = std::string("viewport mouse (") + command +
                          "): this scene holds no model - dragging wants the bones a model's skeleton puts in the"
                          " evaluator's hands";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const GizmoOpResult result = gizmo().run_op(op, 0, site);
    fill_edit(&outcome, result);
    if (!result.ok) {
        outcome.status = "refused";
        outcome.message = std::string("viewport mouse (") + command + "): " + result.error;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message =
        std::string("viewport mouse (") + command + "): pixel (" + number_text(op.x0) + ", " + number_text(op.y0) +
        ") -> (" + number_text(op.x1) + ", " + number_text(op.y1) + "), bone #" + std::to_string(result.bone) + " " +
        quote(result.bone_name) + ", handle " + result.axis_name + ", the transform of this drag " +
        result.transform_sha256 + "; write-back seam:" +
        (result.edit.attempted ? ("the operator '" + result.edit.operator_name + "' status=" + result.edit.status +
                                  " wrote_edit=" + (result.edit.wrote_edit ? "1" : "0") +
                                  " the uploaded bytes changed=" + (result.upload_changed ? "1" : "0"))
                               : std::string("did NOT REACH THE WRITE-BACK (this grab produced no edit)"));
    return finish(std::move(outcome));
}

AppOutcome AppSession::note_gizmo_outcome(const GizmoOpResult &result, const std::string &command,
                                          const std::string &action) {
    AppOutcome outcome = begin(command.c_str(), action);
    fill_edit(&outcome, result);
    const std::string where = "pixel (" + number_text(result.px) + ", " + number_text(result.py) + ")";
    if (!result.ok) {
        outcome.status = "refused";
        outcome.message =
            "viewport " + command + " at " + where + " was refused:" +
            (result.error.empty() ? std::string(" the pointer event produced no verdict at all") : result.error);
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    outcome.ok = true;
    outcome.status = "ok";
    if ((result.kind == "move" || result.kind == "release") && result.moved_camera) {
        outcome.product_summary = "this drag " + std::string(result.kind == "move" ? "moves " : "moved ") +
                                  "the scene camera (look-at (" + vec3_text(result.camera.look_at) + "), angle (" +
                                  vec3_text(result.camera.angle) + "))";
    } else if ((result.kind == "move" || result.kind == "release") && result.moved_bones > 0) {
        outcome.product_summary = "this drag " + std::string(result.kind == "move" ? "moves " : "moved ") +
                                  std::to_string(result.moved_bones) + (result.moved_bones == 1 ? " bone" : " bones");
    }
    if (result.kind == "press") {
        outcome.view_nav.attempted = true;
        outcome.view_nav.gesture = "select";
        outcome.view_nav.phase = "press";
        outcome.view_nav.button = "left";
    }
    std::string what;
    std::string at; // 只有"按在哪一个像素"的那两条带着它
    if (result.kind == "move") {
        what = "drag update to pixel (" + number_text(result.px2) + ", " + number_text(result.py2) +
               ") axis=" + (result.axis_name.empty() ? std::string("-") : result.axis_name) +
               " amount=" + number_text(result.amount);
    } else if (result.kind == "cancel") {
        what = "the candidate pose was dropped: nothing was written, and the picture is back on the pose the keys put"
               " there";
    } else if (result.kind == "release" && result.moved_camera) {
        at = " at " + where;
        what = "the drag of the scene camera ended and wrote nothing (the candidate framing - look-at (" +
               vec3_text(result.camera.look_at) + "), angle (" + vec3_text(result.camera.angle) + "), distance " +
               number_text(result.camera.distance) +
               " - is held: Return writes it into one camera"
               " key of this frame, Esc drops it)";
    } else if (result.kind == "release") {
        at = " at " + where;
        const std::vector<std::string> candidates = candidate_bone_names();
        what = "the drag ended and wrote nothing" +
               (candidates.empty() ? std::string(" (there is no candidate pose to write)")
                                   : (" (the candidate pose of " + std::to_string(candidates.size()) +
                                      (candidates.size() == 1 ? " bone" : " bones") +
                                      " is held: Return writes it into a key, Esc drops it)"));
    } else if (result.kind == "grab" && result.moved_camera) {
        at = " at " + where;
        what = "a modal drag was started on the scene camera (the whole framing follows the pointer; Return writes"
               " it into one camera key of this frame, Esc drops it)";
    } else if (result.kind == "grab") {
        at = " at " + where;
        what = "a modal drag was started on bone #" + std::to_string(result.bone) + " " + quote(result.bone_name) +
               " (move the pointer, then Return writes the candidate pose into a key and Esc drops it)";
    } else if (result.edit.attempted) {
        what = "bone #" + std::to_string(result.bone) + " " + quote(result.bone_name) + " handle " +
               (result.axis_name.empty() ? std::string("-") : result.axis_name) + " transform " +
               result.transform_sha256 + "; write-back seam: operator '" + result.edit.operator_name +
               "' status=" + result.edit.status + " wrote_edit=" + (result.edit.wrote_edit ? "1" : "0") + " (pose " +
               result.pose_before_sha256 + " -> " + result.pose_after_sha256 + ")";
    } else if (result.handle_hit.hit) {
        at = " at " + where;
        what = std::string("the left button is NOT navigation (as in Blender: left = select / grab) - ") +
               "grabbed handle " + result.handle_hit.handle_name + " of bone #" + std::to_string(result.bone) + " " +
               quote(result.bone_name) + " (the drag follows the pointer until the release)";
    } else {
        at = " at " + where;
        what = std::string("the left button is NOT navigation (as in Blender: left = select / grab) - ") + "bone #" +
               std::to_string(result.bone) + " " + quote(result.bone_name) +
               (result.picked ? std::string(" picked")
                              : std::string(" (no bone under this pixel: the selection is cleared)"));
    }
    if (!result.skipped.empty()) {
        what += std::string("; this gesture does not apply to ") + std::to_string(result.skipped.size()) +
                " of the selected bones: " + result.skipped_why;
    }
    outcome.message = "viewport " + command + at + ": " + what;
    return finish(std::move(outcome));
}

AppOutcome AppSession::note_refusal(const std::string &command, const std::string &action, const std::string &message) {
    AppOutcome outcome = begin(command.c_str(), action);
    outcome.status = "refused";
    outcome.message = message;
    last_error_ = message;
    return finish(std::move(outcome));
}

void AppSession::fill_edit(AppOutcome *outcome, const GizmoOpResult &result) {
    outcome->edit_attempted = result.edit.attempted;
    outcome->edit_ok = result.edit.ok;
    outcome->edit_wrote = result.edit.wrote_edit;
    outcome->edit_bone = result.bone_name;
    outcome->edit_bone_index = result.bone;
    outcome->edit_frame = result.frame;
    outcome->edit_operator = result.edit.operator_name;
    outcome->edit_status = result.edit.status;
    outcome->edit_problem = result.edit.problem.empty() ? result.error : result.edit.problem;
    outcome->edit_has_translation = result.edit_has_translation;
    outcome->edit_has_rotation = result.edit_has_rotation;
    outcome->edit_pose_before_sha256 = result.pose_before_sha256;
    outcome->edit_pose_after_sha256 = result.pose_after_sha256;
    outcome->edit_upload_changed = result.upload_changed;
    if (outcome->edit_attempted) {
        write_back_.generation += 1;
        write_back_.door_scope = mmdm::OperatorDoor::instance().the_scope_of_this_call();
        write_back_.attempted = outcome->edit_attempted;
        write_back_.wrote = outcome->edit_wrote;
        write_back_.operator_name = outcome->edit_operator;
        write_back_.has_translation = outcome->edit_has_translation;
        write_back_.has_rotation = outcome->edit_has_rotation;
        write_back_.projection = result.projection;
    }
}

namespace {

//  面板那七格的开合读的是这一门手势成不成立：与按 g / r 那条手势、与面板落笔那条拒绝是同一个判定。
void name_the_cells_this_bone_can_hold(AppSession &owner, const Scene &scene, int bone, AppPose *pose) {
    const std::size_t model = owner.current_model().index;
    if (bone < 0 || model >= scene.models.size())
        return;
    const DeformSkeleton &skeleton = scene.models[model].skeleton();
    if (static_cast<std::size_t>(bone) >= skeleton.bones.size())
        return;
    const Bone &one = skeleton.bones[static_cast<std::size_t>(bone)];
    pose->can_translate = the_gesture_applies_to(one, false);
    pose->can_rotate = the_gesture_applies_to(one, true);
}

} // namespace

AppPose AppSession::read_pose() {
    AppPose pose;
    if (timeline_session() == nullptr) {
        pose.problem = "no session yet: File -> New Project / Import PMX . VMD";
        return pose;
    }
    //   差的可以是模型，不是会话：0 份模型的会话照样走到这里。
    if (timeline_session()->scene().models.empty()) {
        pose.problem = "this scene holds no model - a pose is one model's bone at this frame, so there is no bone to"
                       " read here (import a PMX, or open a project that carries one)";
        return pose;
    }
    const int bone = gizmo().selected_bone();
    if (bone < 0) {
        pose.problem =
            "no bone selected (click a bone in the viewport, or a bone row in the structure view; the model row is the MODEL)";
        return pose;
    }
    const int frame = timeline_session()->display_frame();
    std::string error;
    const GizmoPoseFields fields = gizmo().pose_fields(bone, frame, &error);
    pose.frame = frame;
    pose.bone = bone;
    name_the_cells_this_bone_can_hold(*this, timeline_session()->scene(), bone, &pose);
    if (!fields.ok) {
        pose.problem = fields.problem.empty() ? error : fields.problem;
        return pose;
    }
    pose.ok = true;
    pose.bone_name = fields.bone_name;
    pose.tx = fields.tx;
    pose.ty = fields.ty;
    pose.tz = fields.tz;
    pose.rx = fields.rx;
    pose.ry = fields.ry;
    pose.rz = fields.rz;
    pose.rw = fields.rw;
    return pose;
}

AppPose AppSession::selected_pose() { return read_pose(); }

AppPose AppSession::pose_if_computed() {
    //   控件那一侧刷新时走这条：这一帧没算过就报"还没算"，绝不用一次求值把世界推过去。
    AppPose pose;
    if (timeline_session() == nullptr) {
        pose.problem = "no session yet: File -> New Project / Import PMX . VMD";
        return pose;
    }
    //   差的可以是模型，不是会话：0 份模型的会话照样走到这里。
    if (timeline_session()->scene().models.empty()) {
        pose.problem = "this scene holds no model - a pose is one model's bone at this frame, so there is no bone to"
                       " read here (import a PMX, or open a project that carries one)";
        return pose;
    }
    const int bone = gizmo().selected_bone();
    if (bone < 0) {
        pose.problem =
            "no bone selected (click a bone in the viewport, or a bone row in the structure view; the model row is the MODEL)";
        return pose;
    }
    const int frame = timeline_session()->display_frame();
    pose.frame = frame;
    pose.bone = bone;
    name_the_cells_this_bone_can_hold(*this, timeline_session()->scene(), bone, &pose);
    if (gizmo().evaluated_frame() != frame) {
        pose.problem = "this frame has not been computed yet (the picture is assembled for it later; the fields"
                       " show the last computed frame until then)";
        return pose;
    }
    std::string error;
    const GizmoPoseFields fields = gizmo().pose_fields(bone, frame, &error);
    if (!fields.ok) {
        pose.problem = fields.problem.empty() ? error : fields.problem;
        return pose;
    }
    pose.ok = true;
    pose.bone_name = fields.bone_name;
    pose.tx = fields.tx;
    pose.ty = fields.ty;
    pose.tz = fields.tz;
    pose.rx = fields.rx;
    pose.ry = fields.ry;
    pose.rz = fields.rz;
    pose.rw = fields.rw;
    return pose;
}

std::vector<std::pair<std::string, double>> AppPose::components() const {
    std::vector<std::pair<std::string, double>> out;
    const int translation_slots = pose_translation_component_count();
    for (std::size_t slot = 0; slot < pose_component_decls().size(); ++slot) {
        const PoseComponentDecl &component = pose_component_decls()[slot];
        const int index = static_cast<int>(slot) - (component.rotation ? translation_slots : 0);
        const double value = component.rotation ? (&rx)[index] : (&tx)[index];
        out.push_back({component.name, value});
    }
    return out;
}

int AppSession::selected_bone_index() const { return gizmo().selected_bone(); }

std::string AppSession::selected_bone_name() const { return gizmo().selected_bone_name(); }

std::vector<int> AppSession::selected_bone_indices() const {
    std::vector<int> indices;
    for (const BoneIndex bone : gizmo().selected_bones())
        indices.push_back(static_cast<int>(bone));
    return indices;
}

std::vector<int> AppSession::selected_morph_indices() const {
    std::vector<int> indices;
    if (timeline_session() == nullptr)
        return indices;
    const Scene &scene = timeline_session()->scene();
    const CurrentModel standing = current_model();
    if (!standing.present)
        return indices;
    //   名字是形态的身份，行身份里的下标由这一份模型回答：不在这一份模型里的那一条不算选中。
    const ModelInstance &model = scene.models[standing.index];
    for (const std::string &name : gizmo().selection().morphs) {
        for (std::size_t index = 0; index < model.morphs().size(); ++index) {
            if (model.morphs()[index].name != name)
                continue;
            indices.push_back(static_cast<int>(index));
            break;
        }
    }
    return indices;
}

std::vector<std::string> AppSession::selected_morph_names() const {
    return the_morph_names_of(selected_morph_indices());
}

std::vector<std::string> AppSession::the_morph_names_of(const std::vector<int> &indices) const {
    std::vector<std::string> names;
    if (timeline_session() == nullptr || indices.empty())
        return names;
    const Scene &scene = timeline_session()->scene();
    const CurrentModel standing = current_model();
    if (!standing.present)
        return names;
    const ModelInstance &model = scene.models[standing.index];
    for (const int index : indices)
        names.push_back(model.morphs()[static_cast<std::size_t>(index)].name);
    return names;
}

AppMorphWeight AppSession::morph_weight() const {
    AppMorphWeight out;
    if (timeline_session() == nullptr) {
        out.problem = "no session yet: File -> New Project / Import PMX . VMD";
        return out;
    }
    if (timeline_session()->scene().models.empty()) {
        out.problem = "this scene holds no model - a morph weight is one model's morph at this frame, so there is"
                      " no weight to read here (import a PMX, or open a project that carries one)";
        return out;
    }
    out.has_session = true;
    const std::vector<int> selected = selected_morph_indices();
    if (selected.empty()) {
        out.problem = "no morph selected (click a morph row in the structure view)";
        return out;
    }
    out.selected = true;
    out.index = selected.back();
    const Scene &scene = timeline_session()->scene();
    const std::size_t model = current_model().index;
    out.morph = scene.models[model].morphs()[static_cast<std::size_t>(out.index)].name;
    out.frame = timeline_session()->display_frame();
    if (gizmo().evaluated_frame() != out.frame) {
        out.problem = "this frame has not been computed yet (the weight this panel shows is the number the picture"
                      " reads, so it comes from the evaluation of that frame)";
        return out;
    }
    const std::vector<ModelEvaluation> &poses = timeline_session()->evaluator().results();
    if (model >= poses.size() || static_cast<std::size_t>(out.index) >= poses[model].morph_weights.size()) {
        out.problem = "the evaluated pose of frame " + std::to_string(out.frame) + " carries no weight for morph #" +
                      std::to_string(out.index);
        return out;
    }
    out.ok = true;
    out.weight = poses[model].morph_weights[static_cast<std::size_t>(out.index)];
    return out;
}

std::vector<std::string> AppSession::selected_bone_names() const {
    std::vector<std::string> names;
    if (timeline_session() == nullptr)
        return names;
    const Scene &scene = timeline_session()->scene();
    const CurrentModel standing = current_model();
    if (!standing.present)
        return names;
    const DeformSkeleton &skeleton = scene.models[standing.index].skeleton();
    for (const BoneIndex bone : gizmo().selected_bones()) {
        if (static_cast<std::size_t>(bone) < skeleton.bones.size())
            names.push_back(skeleton.bones[static_cast<std::size_t>(bone)].name);
    }
    return names;
}

}
}
