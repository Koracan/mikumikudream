#include "session/app_session.h"
#include "session/readings.h"

#include "core/file_ops.h"
#include "eval/pose_components.h"
#include "session/digest_sources.h"
#include "session/file_dialogs.h"
#include "session/phase_ledger.h"
#include "session/selection.h"
#include "session/session_borrow.h"
#include "io/json_writer.h"
#include "io/nanoem_support.h"
#include "session/content_digest.h"
#include "core/progress.h"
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
    const TimelineFrameSample reached =
        timeline_session().go_to(static_cast<FrameIndex>(frame), timeline_session().the_start_point_of_the_preview());
    if (!reached.problem.empty()) {
        outcome.status = "refused";
        outcome.message = "set_frame(" + std::to_string(frame) + ") was refused:" + reached.problem;
        return finish(std::move(outcome), the_state(*this), &the_verdict_);
    }
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = "set_frame(" + std::to_string(frame) + ")";
    return finish(std::move(outcome), the_state(*this), &the_verdict_);
}

AppOutcome AppSession::step_frame(int frames, const std::string &action) {
    AppOutcome outcome = begin("step_frame", action);
    const int start = timeline_session().meta().start_frame;
    const int live_end = static_cast<int>(timeline_session().timeline_end());
    const int end = live_end < start ? start : live_end;
    const int before = timeline_session().display_frame() >= 0 ? timeline_session().display_frame() : start;
    const long long asked = static_cast<long long>(before) + static_cast<long long>(frames);
    long long target = asked;
    if (target < start)
        target = start;
    if (target > end)
        target = end;
    const bool clamped = target != asked;
    const TimelineFrameSample reached =
        timeline_session().go_to(static_cast<FrameIndex>(target), timeline_session().the_start_point_of_the_preview());
    if (!reached.problem.empty()) {
        outcome.status = "refused";
        outcome.message = "step_frame(" + std::to_string(frames) + ") was refused:" + reached.problem;
        return finish(std::move(outcome), the_state(*this), &the_verdict_);
    }
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = "step_frame(" + std::to_string(frames) + "): the step went from frame " + std::to_string(before) +
                      " to frame " + std::to_string(target) +
                      (clamped ? ", asked for frame " + std::to_string(asked) + " and clamped to the " +
                                     (target == start ? std::string("first") : std::string("last")) + " frame"
                               : std::string()) +
                      ")";
    return finish(std::move(outcome), the_state(*this), &the_verdict_);
}

AppOutcome AppSession::build_ik_graph(bool force, const ModelAddress &model, const std::string &action) {
    AppOutcome outcome = begin("build_ik_graph", action);
    std::size_t target = 0;
    if (!the_model_this_call_names(model, "build_ik_graph", &outcome, &target))
        return finish(std::move(outcome), the_state(*this), &the_verdict_);
    IkGraphBuildReport report;
    std::string problem;
    if (!timeline_session().build_ik_graph_from_model(target, force, &report, &problem)) {
        outcome.status = "refused";
        outcome.message = problem;
        return finish(std::move(outcome), the_state(*this), &the_verdict_);
    }
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = "build_ik_graph: the constraint graph of " + model_cell(timeline_session(), target) +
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
    return finish(std::move(outcome), the_state(*this), &the_verdict_);
}

AppOutcome AppSession::build_controllers(bool force, const ModelAddress &model, const std::string &action) {
    AppOutcome outcome = begin("build_controllers", action);
    std::size_t target = 0;
    if (!the_model_this_call_names(model, "build_controllers", &outcome, &target))
        return finish(std::move(outcome), the_state(*this), &the_verdict_);
    IkControllerBuildReport report;
    std::string problem;
    if (!timeline_session().build_controllers_from_model(target, force, &report, &problem)) {
        outcome.status = "refused";
        outcome.message = problem;
        return finish(std::move(outcome), the_state(*this), &the_verdict_);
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
        "build_controllers: for " + model_cell(timeline_session(), target) + ", " + std::to_string(report.generated) +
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
    return finish(std::move(outcome), the_state(*this), &the_verdict_);
}

AppOutcome AppSession::delete_model(const ModelAddress &model, const std::string &action) {
    AppOutcome outcome = begin("delete_model", action);
    const std::size_t held = timeline_session().models();
    if (held == 0) {
        outcome.status = "refused";
        outcome.message = "delete_model: this session holds 0 model instance(s) - there is nothing to take out (0 is"
                          " a legal scene, not a missing model); nothing was done and the undo stack did not move";
        return finish(std::move(outcome), the_state(*this), &the_verdict_);
    }
    std::size_t target = 0;
    if (!the_model_this_call_names(model, "delete_model", &outcome, &target))
        return finish(std::move(outcome), the_state(*this), &the_verdict_);
    timeline_session().clear_gesture_override();
    //   站在哪一份上是按身份说的：拿走的不是站着的那一份时，站着的仍是同一个实例（它只会因为前面的空位而挪下标）。
    const std::size_t standing = the_current_model(timeline_session()).index;
    //   这几格在拿走之前读：那一下之后这一份就不在场景里了（答案要按名说出去的是它自己那一份）。
    const ModelValue &going = *timeline_session().edit().model_at(target);
    const ModelAsset &going_asset = *timeline_session().asset_of(target);
    const int going_number = going.model_identity();
    const std::string identity = model_identity_text(going.model_identity());
    const std::string name = going_asset.name;
    const std::string reference = timeline_session().model_reference(target);
    const std::size_t bone_keys = going.motion().bone_keyframe_count();
    const std::size_t morph_keys = going.motion().morph_keyframe_count();
    const bool had_graph = timeline_session().has_ik_graph(target);
    const std::size_t depth_before = timeline_session().undo_depth();
    ModelRemoveDelta taken;
    std::string problem;
    if (!timeline_session().remove_the_model(target, &taken, &problem)) {
        outcome.status = "refused";
        outcome.message = "delete_model: model " + std::to_string(target) + " was refused:" + problem +
                          "; nothing was done and the undo stack did not move";
        return finish(std::move(outcome), the_state(*this), &the_verdict_);
    }
    //   这一份的号退场了：手里那一批不再有它那一格，它那一池也不再属于谁（号是一份工程自己的，不留着给下一份用）。
    derived_.assembly.forget_the_model(going_number);
    const std::size_t remaining = timeline_session().models();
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
    //   拿走的是别的模型：选择不动 —— 它点名的是那一份实例的号，而号不随位置挪。
    if (remaining == 0 || target == standing)
        gizmo().stand_on_the_model(landed);
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = "delete_model: took model " + std::to_string(target) + " (identity " + identity +
                      (reference.empty() ? std::string() : (", reference '" + reference + "'")) +
                      (name.empty() ? std::string() : (", name '" + name + "'")) +
                      ") out of the scene together with its motion (bone keys " + std::to_string(bone_keys) +
                      " / morph keys " + std::to_string(morph_keys) +
                      "), its morph weights and its constraint graph (" + (had_graph ? "one graph" : "none") +
                      "); one call, one undo entry (undo stack depth " + std::to_string(depth_before) + " -> " +
                      std::to_string(timeline_session().undo_depth()) + ") puts it back at index " +
                      std::to_string(target) + " as it was";
    if (remaining == 0) {
        outcome.message +=
            "; it was the last model instance, so the scene now holds 0 model instance(s) and there is NO current"
            " model - an empty scene is still a project (the session stands and the project saves and opens);"
            " the selection was cleared with it";
    } else {
        const ModelValue *now = timeline_session().edit().model_at(landed);
        outcome.message +=
            "; the scene now holds " + std::to_string(remaining) +
            " model instance(s) and the current"
            " model is model " +
            std::to_string(landed) + " (identity " + model_identity_text(now->model_identity()) +
            (timeline_session().model_reference(landed).empty()
                 ? std::string()
                 : (", reference '" + timeline_session().model_reference(landed) + "'")) +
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
    return finish(std::move(outcome), the_state(*this), &the_verdict_);
}

AppOutcome AppSession::undo_or_redo(GizmoGesture &gesture, bool undo_direction, const std::string &action) {
    const char *command = undo_direction ? "undo" : "redo";
    AppOutcome outcome = begin(command, action);
    //   撤销清空候选姿态：候选说的是"将要写进去的那一份"，编辑数据一被撤回去，它就不再是那一份了。
    timeline_session().clear_gesture_override();
    gizmo().forget_the_gesture(gesture);
    const std::size_t standing_before = the_current_model(timeline_session()).index;
    const std::size_t models_before = timeline_session().models();
    const UndoOutcome step =
        undo_direction ? timeline_session().undo(standing_before) : timeline_session().redo(standing_before);
    const std::size_t models_after = timeline_session().models();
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
        return finish(std::move(outcome), the_state(*this), &the_verdict_);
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
                      std::to_string(step.cursor_after) + " (one step = one scope: a call, or a whole script)";
    return finish(std::move(outcome), the_state(*this), &the_verdict_);
}

AppOutcome AppSession::undo(GizmoGesture &gesture, const std::string &action) {
    return undo_or_redo(gesture, true, action);
}
AppOutcome AppSession::redo(GizmoGesture &gesture, const std::string &action) {
    return undo_or_redo(gesture, false, action);
}

void AppSession::stand_on_the_model(std::size_t model) {
    const bool moved = the_current_model(timeline_session()).index != model;
    if (moved)
        gizmo().stand_on_the_model(model);
    else
        gizmo().clear_selection();
}

AppOutcome AppSession::select_model(std::size_t model, const std::string &action) {
    AppOutcome outcome = begin("select_model", action);
    if (timeline_session().models() == 0) {
        outcome.status = "refused";
        outcome.message = "select model: this scene holds no model, so there is no model row to select";
        return finish(std::move(outcome), the_state(*this), &the_verdict_);
    }
    if (model >= timeline_session().models()) {
        outcome.status = "refused";
        outcome.message = "select model: refusing: model " + std::to_string(model) +
                          " is not in this scene (it holds " + std::to_string(timeline_session().models()) +
                          " model instance(s)); nothing was done";
        return finish(std::move(outcome), the_state(*this), &the_verdict_);
    }
    stand_on_the_model(model);
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message =
        "the MODEL (not a bone) was selected: model " + std::to_string(model) + " (" +
        model_identity_text(timeline_session().edit().model_at(model)->model_identity()) +
        ") is the current model and the bone"
        " selection is cleared (selected_bone=-1, selected_bones=[]) - the model row of the structure view is the"
        " model itself, and the viewport and the structure view look at that one state; switching is not an edit,"
        " so nothing was written and the undo stack did not move";
    return finish(std::move(outcome), the_state(*this), &the_verdict_);
}

AppOutcome AppSession::discard_candidate_pose(GizmoGesture &gesture, const std::string &action) {
    AppOutcome outcome = begin("discard_candidate_pose", action);
    const std::size_t bones = candidate_bone_names().size();
    const std::size_t morphs = candidate_morph_names().size();
    const bool camera = timeline_session().gesture_override().camera_at() != nullptr;
    timeline_session().clear_gesture_override();
    gizmo().forget_the_gesture(gesture);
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
    return finish(std::move(outcome), the_state(*this), &the_verdict_);
}

AppOutcome AppSession::finish_the_camera_key(AppOutcome outcome, const GizmoOpResult &result, int frame) {
    if (!result.ok) {
        outcome.status = "refused";
        outcome.message =
            "key pose (the scene camera, frame " + std::to_string(frame) + ") was refused:" + result.error;
        return finish(std::move(outcome), the_state(*this), &the_verdict_);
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
        std::to_string(timeline_session().undo_depth()) + " / cursor " +
        std::to_string(timeline_session().undo_cursor()) + ")";
    return finish(std::move(outcome), the_state(*this), &the_verdict_);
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
        return finish(std::move(outcome), the_state(*this), &the_verdict_);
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
    return finish(std::move(outcome), the_state(*this), &the_verdict_);
}

AppOutcome AppSession::note_refusal(const std::string &command, const std::string &action, const std::string &message) {
    AppOutcome outcome = begin(command.c_str(), action);
    outcome.status = "refused";
    outcome.message = message;
    return finish(std::move(outcome), the_state(*this), &the_verdict_);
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
    const EditData &edit = timeline_session().edit();
    const CurrentModel standing = the_current_model(timeline_session());
    if (!standing.present)
        return indices;
    //   名字是形态的身份，行身份里的下标由这一份模型回答：不在这一份模型里的那一条不算选中。
    const ModelAsset &model = *timeline_session().asset_of(standing.index);
    for (const std::string &name : gizmo().selection().morphs) {
        for (std::size_t index = 0; index < model.morphs.size(); ++index) {
            if (model.morphs[index].name != name)
                continue;
            indices.push_back(static_cast<int>(index));
            break;
        }
    }
    return indices;
}

std::vector<std::string> AppSession::the_morph_names_of(const std::vector<int> &indices) const {
    std::vector<std::string> names;
    if (indices.empty())
        return names;
    const EditData &edit = timeline_session().edit();
    const CurrentModel standing = the_current_model(timeline_session());
    if (!standing.present)
        return names;
    const ModelAsset &model = *timeline_session().asset_of(standing.index);
    for (const int index : indices)
        names.push_back(model.morphs[static_cast<std::size_t>(index)].name);
    return names;
}

std::vector<std::string> AppSession::selected_bone_names() const {
    std::vector<std::string> names;
    const EditData &edit = timeline_session().edit();
    const CurrentModel standing = the_current_model(timeline_session());
    if (!standing.present)
        return names;
    const DeformSkeleton &skeleton = timeline_session().asset_of(standing.index)->skeleton;
    for (const BoneIndex bone : gizmo().selected_bones()) {
        if (static_cast<std::size_t>(bone) < skeleton.bones.size())
            names.push_back(skeleton.bones[static_cast<std::size_t>(bone)].name);
    }
    return names;
}

}
}
