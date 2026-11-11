#include "session/app_session.h"

#include "session/readings.h"
#include "session/the_answer.h"

#include "operators/edit_actions.h"
#include "session/edit_seam.h"
#include "session/gizmo.h"
#include "session/model_address.h"
#include "session/row_model.h"
#include "session/selection.h"
#include "session/timeline.h"
#include "io/json_writer.h"

#include <cmath>
#include <cstdio>
#include <string>
#include <utility>

namespace mmdm {
namespace session {

AppOutcome AppSession::collapse_controllers(const ModelAddress &model, const std::string &action) {
    AppOutcome outcome = begin("collapse_controllers", action);
    std::size_t target = 0;
    if (!the_model_this_call_names(model, "collapse_controllers", &outcome, &target))
        return finish(std::move(outcome), the_state(*this), &the_verdict_);
    ControllerFoldReport report;
    std::string problem;
    if (!timeline_session().collapse_controllers_into_plain_fk(target, &report, &problem)) {
        outcome.status = "refused";
        outcome.message = problem;
        return finish(std::move(outcome), the_state(*this), &the_verdict_);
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
    outcome.message = std::string(buffer) + " | " + model_cell(timeline_session(), target);
    if (report.folded_frames == 0 && report.controller_keys == 0) {
        outcome.ok = true;
        outcome.status = "ok";
        outcome.message = std::string(buffer) + " (nothing was changed and no undo entry was made) | " +
                          model_cell(timeline_session(), target);
        return finish(std::move(outcome), the_state(*this), &the_verdict_);
    }
    outcome.ok = true;
    outcome.status = "ok";
    outcome.edit_attempted = true;
    outcome.edit_ok = true;
    outcome.edit_wrote = true;
    outcome.edit_operator = "collapse_controllers";
    outcome.edit_status = "ok";
    outcome.message = std::string(buffer) + " | " + model_cell(timeline_session(), target) + " | undo stack depth " +
                      std::to_string(timeline_session().undo_depth()) + " / cursor " +
                      std::to_string(timeline_session().undo_cursor());
    return finish(std::move(outcome), the_state(*this), &the_verdict_);
}

AppOutcome AppSession::select_index(GizmoGesture &gesture, int index, SelectMode mode, const char *command,
                                    const std::string &action, const std::string &extra, const ModelAddress &model) {
    AppOutcome outcome = begin(command, action);
    if (timeline_session().models() == 0) {
        outcome.status = "refused";
        outcome.message = "selected bone #" + std::to_string(index) +
                          ": this scene holds no model (a selection is a bone index of one model), so there is"
                          " nothing here to select a bone of - add a model first";
        return finish(std::move(outcome), the_state(*this), &the_verdict_);
    }
    const EditData &edit = timeline_session().edit();
    std::size_t target = 0;
    if (!the_model_this_call_names(model, command, &outcome, &target))
        return finish(std::move(outcome), the_state(*this), &the_verdict_);
    const DeformSkeleton &skeleton = timeline_session().asset_of(target)->skeleton;
    const int bones = static_cast<int>(skeleton.bones.size());
    if (index < 0 || index >= bones) {
        outcome.status = "refused";
        outcome.message = "selected bone #" + std::to_string(index) + ": this model has only " + std::to_string(bones) +
                          " bones (legal indices 0.." + std::to_string(bones - 1) +
                          ") - an out of range index must not be silently clamped";
        return finish(std::move(outcome), the_state(*this), &the_verdict_);
    }
    GizmoOp op;
    op.kind = GizmoOp::Kind::SelectBone;
    op.model = static_cast<int>(target);
    op.bone = index;
    op.select_mode = mode;
    const GizmoOpResult result = gizmo().run_op(gesture, op, 0, ViewportSite());
    if (!result.ok) {
        outcome.status = "refused";
        outcome.message = "selected bone #" + std::to_string(index) + ": the operator session refused:" + result.error;
        return finish(std::move(outcome), the_state(*this), &the_verdict_);
    }
    outcome.ok = true;
    outcome.status = "ok";
    const std::vector<std::string> selected = selected_bone_names();
    outcome.message =
        "selected bone #" + std::to_string(index) + " " + quote(selected_bone_name()) + " of " +
        model_cell(timeline_session(), target) + " (" + quote(timeline_session().model_reference(target)) +
        ") with mode " + select_mode_name(mode) + ": the selection holds " + std::to_string(selected.size()) +
        (selected.size() == 1 ? " bone" : " bones") +
        " and its main one (the one the handle is drawn over and the"
        " properties panel shows) is the last one clicked (a viewport pick and a structure view row click land on the"
        " SAME selected_bone and the same verdict)" +
        extra;
    return finish(std::move(outcome), the_state(*this), &the_verdict_);
}

AppOutcome AppSession::select_bone(GizmoGesture &gesture, int index, SelectMode mode, const std::string &action,
                                   const ModelAddress &model) {
    return select_index(gesture, index, mode, "select_bone", action, std::string(), model);
}

AppOutcome AppSession::pick(GizmoGesture &gesture, float px, float py, ViewportSite site, const std::string &action) {
    AppOutcome outcome = begin("pick", action);
    GizmoOp op;
    op.kind = GizmoOp::Kind::Pick;
    op.px = px;
    op.py = py;
    const GizmoOpResult result = gizmo().run_op(gesture, op, 0, site);
    if (!result.ok) {
        outcome.status = "refused";
        outcome.message =
            "viewport pick (" + number_text(px) + ", " + number_text(py) + ") was refused:" + result.error;
        return finish(std::move(outcome), the_state(*this), &the_verdict_);
    }
    const std::string evidence = "; pixel (" + number_text(px) + ", " + number_text(py) + "): candidates " +
                                 std::to_string(result.candidates) + " bones / hit " + std::to_string(result.hits) +
                                 " bones, verdict " +
                                 (result.picked ? (result.source.empty() ? std::string("-") : result.source)
                                                : std::string("(no marker holds this pixel)")) +
                                 ", t=" + number_text(result.t) + ", marker reach " + number_text(result.marker_reach) +
                                 " px, pixel distance " + number_text(result.pixel_distance) + " px";
    if (result.picked_camera) {
        const AppState now = the_state(*this);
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
        return finish(std::move(outcome), the_state(*this), &the_verdict_);
    }
    if (!result.picked) {
        outcome.ok = true;
        outcome.status = "ok";
        outcome.message = "viewport pick (" + number_text(px) + ", " + number_text(py) + "): no bone was hit" +
                          evidence +
                          " => the selection is cleared (that is not a failure: clicking empty space selects nothing;"
                          " the bones whose influenced-vertex bounding boxes pass under this pixel are NOT markers and"
                          " are not picked)";
        return finish(std::move(outcome), the_state(*this), &the_verdict_);
    }
    AppOutcome selected = select_index(gesture, result.bone, SelectMode::Replace, "pick", action, evidence);
    selected.pick_hit = true;
    selected.pick_bone = result.bone;
    selected.pick_bone_name = result.bone_name;
    selected.pick_source = result.source;
    selected.pick_t = result.t;
    selected.pick_candidates = result.candidates;
    selected.pick_hits = result.hits;
    return selected;
}

AppOutcome AppSession::hold_morph_weight(const std::string &morph, double weight, MorphPhase phase,
                                         const ModelAddress &model, const std::string &action) {
    AppOutcome outcome = begin("edit_morph", action);
    outcome.edit_component = morph;
    outcome.edit_value = weight;
    const bool lands = phase == MorphPhase::Commit;
    const std::string what = std::string(lands ? "key morph weight (" : "hold morph weight (") + quote(morph) + " = " +
                             number_text(weight) + ")";
    if (timeline_session().models() == 0) {
        outcome.status = "refused";
        outcome.message = what +
                          ": this scene holds no model - a morph belongs to one model, so there is no weight of it to"
                          " hold";
        return finish(std::move(outcome), the_state(*this), &the_verdict_);
    }
    if (!std::isfinite(weight) || weight < 0.0 || weight > 1.0) {
        outcome.status = "refused";
        outcome.message = what + ": a morph weight is a number in [0, 1] (the slider's own range), and " +
                          number_text(weight) + " is not one; NOTHING was held and the undo stack did not move";
        return finish(std::move(outcome), the_state(*this), &the_verdict_);
    }
    const EditData &edit = timeline_session().edit();
    std::size_t target = 0;
    if (!the_model_this_call_names(model, "edit_morph", &outcome, &target))
        return finish(std::move(outcome), the_state(*this), &the_verdict_);
    const ModelAsset *instance = timeline_session().asset_of(target);
    bool found = false;
    for (const Morph &one : instance->morphs) {
        if (one.name == morph) {
            found = true;
            break;
        }
    }
    if (!found) {
        outcome.status = "refused";
        outcome.message = what + ": " + model_cell(timeline_session(), target) +
                          " carries no morph"
                          " named " +
                          quote(morph) + " (" + std::to_string(instance->morphs.size()) +
                          " morph(s)) - a weight is keyed by a morph this model wrote down, and creating one is a"
                          " separate operation; NOTHING was held and the undo stack did not move";
        return finish(std::move(outcome), the_state(*this), &the_verdict_);
    }
    const FrameIndex frame = static_cast<FrameIndex>(timeline_session().display_frame());
    if (lands) {
        //   落笔：候选先交还给编辑数据，再走回车那一条写回缝（motion_set_morph_key）写下这一帧的形态键。
        timeline_session().clear_gesture_override();
        MorphEditRequest edit;
        edit.model = target;
        edit.frame = static_cast<int>(frame);
        edit.morph = morph;
        edit.weight = static_cast<float>(weight);
        const FrameIndex live_before = timeline_session().timeline_end();
        //   这一笔写回是口在那一次调用两头开的那条事务里落的（一次调用一次撤销）。
        const EditOutcome written = apply_morph_edit_request(timeline_session(), edit, &timeline_session().carrier());
        if (!written.ok) {
            outcome.status = "refused";
            outcome.message = what + " was refused:" + written.problem + "; nothing was written";
            return finish(std::move(outcome), the_state(*this), &the_verdict_);
        }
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
            what + ": frame " + std::to_string(edit.frame) + " of " + model_cell(timeline_session(), target) +
            " holds one morph key (through the operator '" + written.operator_name +
            "' of the write-back seam: status=" + written.status + ", wrote_edit=" + (written.wrote_edit ? "1" : "0") +
            ") - one key, one undo entry (undo stack depth " + std::to_string(timeline_session().undo_depth()) +
            " / cursor " + std::to_string(timeline_session().undo_cursor()) + ", live range " +
            std::to_string(live_before) + " -> " + std::to_string(timeline_session().timeline_end()) + ")";
        return finish(std::move(outcome), the_state(*this), &the_verdict_);
    }
    //   候选姿态只有一份：它已经属于当前模型时把这一格加上去（骨与形态一起握着），否则从空的一份起手。
    const ModelValue *landing = timeline_session().edit().model_at(target);
    const int identity = landing == nullptr ? 0 : landing->model_identity();
    GestureOverride candidate = timeline_session().gesture_override();
    if (!candidate.belongs_to(identity))
        candidate = GestureOverride{};
    candidate = candidate.placed_on(static_cast<FrameIndex>(frame), identity);
    GestureOverrideMorph entry;
    entry.name = morph;
    entry.weight = static_cast<float>(weight);
    candidate.put_morph(entry);
    timeline_session().set_gesture_override(candidate);
    std::string problem;
    if (!timeline_session().beat_the_gesture(frame, &problem)) {
        timeline_session().clear_gesture_override();
        outcome.status = "refused";
        outcome.message = what + " was refused:" + problem;
        return finish(std::move(outcome), the_state(*this), &the_verdict_);
    }
    const AppState now = the_state(*this);
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = what + ": " + model_cell(timeline_session(), target) + " frame " + std::to_string(frame) +
                      " is held as the gesture override (evaluation reads it after the motion's own sampled weight,"
                      " so the picture is the one these keys make); the candidate pose holds " +
                      std::to_string(now.candidate_morphs) + " morph weight(s) and " +
                      std::to_string(now.candidate_poses) +
                      " bone(s); no key, no undo entry, no replay, nothing in the project file";
    return finish(std::move(outcome), the_state(*this), &the_verdict_);
}

AppOutcome AppSession::keypose(GizmoGesture &gesture, const std::string &bone_name, int frame,
                               const std::string &action) {
    AppOutcome outcome = begin("keypose", action);
    //   场景相机不是任何一份模型的骨：它的键落在场景的镜头轨上，0 份模型的会话里照样写得成。
    const bool the_camera_is_the_target = gizmo().the_camera_is_the_write_target(bone_name);
    if ((timeline_session().models() == 0 && !the_camera_is_the_target)) {
        outcome.status = "refused";
        outcome.message =
            "key pose: this scene holds no model - a key is written into one model's motion, and there is none here";
        return finish(std::move(outcome), the_state(*this), &the_verdict_);
    }
    if (playing()) {
        outcome.status = "refused";
        outcome.message =
            "key pose: the PLAYBACK is RUNNING - the frame a key would land on is whichever frame the playback has"
            " walked to by then, so it is not the frame you picked (stop the playback first); NOTHING was written and"
            " the undo stack did not move";
        return finish(std::move(outcome), the_state(*this), &the_verdict_);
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
        return finish(std::move(outcome), the_state(*this), &the_verdict_);
    }
    const int target = frame < 0 ? timeline_session().display_frame() : frame;
    GizmoOp op;
    op.kind = GizmoOp::Kind::KeyPose;
    op.edit_bone = name;
    op.edit_frame = target;
    const GizmoOpResult result = gizmo().run_op(gesture, op, 0, ViewportSite());
    fill_edit(&outcome, result);
    if (the_camera_is_the_target)
        return finish_the_camera_key(outcome, result, target);
    const std::string what = name.empty() ? std::string("the selected group") : ("bone '" + name + "'");
    if (!result.ok) {
        outcome.status = "refused";
        outcome.message = "key pose (" + what + " frame " + std::to_string(target) + ") was refused:" + result.error;
        return finish(std::move(outcome), the_state(*this), &the_verdict_);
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
                      "; undo stack depth " + std::to_string(timeline_session().undo_depth()) + " / cursor " +
                      std::to_string(timeline_session().undo_cursor()) + ")";
    return finish(std::move(outcome), the_state(*this), &the_verdict_);
}

AppOutcome AppSession::mouse_op(GizmoGesture &gesture, const GizmoOp &op, ViewportSite site,
                                const std::string &action) {
    const char *command = op.kind == GizmoOp::Kind::Grab ? "grab_viewport" : "drag_viewport";
    AppOutcome outcome = begin(command, action);
    if (timeline_session().models() == 0) {
        outcome.status = "refused";
        outcome.message = std::string("viewport mouse (") + command +
                          "): this scene holds no model - dragging wants the bones a model's skeleton puts in the"
                          " evaluator's hands";
        return finish(std::move(outcome), the_state(*this), &the_verdict_);
    }
    const GizmoOpResult result = gizmo().run_op(gesture, op, 0, site);
    fill_edit(&outcome, result);
    if (!result.ok) {
        outcome.status = "refused";
        outcome.message = std::string("viewport mouse (") + command + "): " + result.error;
        return finish(std::move(outcome), the_state(*this), &the_verdict_);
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
    return finish(std::move(outcome), the_state(*this), &the_verdict_);
}

AppOutcome AppSession::select_row(GizmoGesture &gesture, const std::string &row, SelectMode mode,
                                  const std::string &action) {
    RowIdentity identity;
    if (!parse_row_identity(row, &identity)) {
        return note_refusal("select_row", action,
                            "select_row: refusing: '" + row + "' is not a row identity (" + row_identity_syntax_text() +
                                "); nothing was done");
    }
    const std::string asked = identity.text();
    const RowModel &model = the_row_model(*this);
    const Row *found = find_row(model, identity);
    if (found == nullptr) {
        return note_refusal("select_row", action,
                            "select_row: refusing: there is no row '" + asked +
                                "' in this session's row model (it has " + std::to_string(model.rows.size()) +
                                " row(s): the camera lane's row, one root row per model, one row per display-frame"
                                " group, one ungrouped group, the morph categories, one row per ik bone, plus the"
                                " bones and morphs under those groups); nothing was done");
    }
    const RowKind kind = found->identity.kind;
    const CurrentModel standing = the_current_model(timeline_session());
    const bool a_model_object =
        kind == RowKind::Bone || kind == RowKind::Ik || kind == RowKind::Morph || kind == RowKind::Controller;
    const int row_model = found->identity.model;
    if (a_model_object && standing.present && row_model != static_cast<int>(standing.index)) {
        if (mode != SelectMode::Replace) {
            return note_refusal("select_row", action,
                                "select_row: refusing: the row '" + asked + "' belongs to model " +
                                    std::to_string(row_model) + " and the selection stands on model " +
                                    std::to_string(standing.index) +
                                    ": Ctrl (add) and Shift (extend) across models are refused because the"
                                    " selection is one model's; neither the selection nor the current model moved;"
                                    " nothing was done");
        }
        //   普通点击落在别的模型的一行上：先把当前模型换成那一份，再选中这一行。
        stand_on_the_model(static_cast<std::size_t>(row_model));
    }
    switch (kind) {
    case RowKind::Model:
        return select_model(static_cast<std::size_t>(row_model), action);
    case RowKind::Bone:
    case RowKind::Ik:
        return select_bone(gesture, found->identity.index, mode, action);
    case RowKind::Group:
        return note_refusal("select_row", action,
                            "select_row: the row '" + asked +
                                "' is a group: a group row only expands or collapses in the structure view and"
                                " the selection is unchanged; nothing was done");
    case RowKind::Morph: {
        gizmo().select_morph(found->name, mode);
        const AppState now = the_state(*this);
        AppOutcome outcome = begin("select_row", action);
        outcome.ok = true;
        outcome.status = "ok";
        outcome.message =
            "select_row: the row '" + asked + "' is the morph '" + found->name + "' of this model (mode " +
            select_mode_name(mode) + "): the selection holds " + std::to_string(now.selected_morphs.size()) +
            " morph(s), and its main one (the one the properties panel shows the weight of) is '" + now.selected_morph +
            "'. A morph is not a bone: the bone group and the model are not selected, and the weight this morph has on"
            " this frame is the number that panel shows; nothing was written";
        return finish(std::move(outcome), the_state(*this), &the_verdict_);
    }
    case RowKind::Controller: {
        //   非骨控制器那一行：名字即身份，选中的是它自己（它不在骨架里，所以没有骨下标可给）。
        gizmo().select_controller(found->name, mode);
        AppOutcome outcome = begin("select_row", action);
        outcome.ok = true;
        outcome.status = "ok";
        outcome.message = "select_row: the row '" + asked + "' is the controller '" + found->name +
                          "' (a name, not a bone): it is the selection and the chain it drives is solved by the"
                          " evaluator, so the picture shows where that controller puts the chain; nothing was written";
        return finish(std::move(outcome), the_state(*this), &the_verdict_);
    }
    case RowKind::Camera: {
        //   镜头那一行选中的是场景相机自己：它不在骨架里、也没有骨下标，所以骨、控制器与形态那三组都清空。
        gizmo().select_camera(mode);
        const AppState now = the_state(*this);
        AppOutcome outcome = begin("select_row", action);
        outcome.ok = true;
        outcome.status = "ok";
        outcome.message =
            "select_row: the row '" + asked + "' is the scene camera (mode " + select_mode_name(mode) +
            "): the selection is the camera (selected_camera=" + (now.selected_camera ? "true" : "false") +
            ", selected_bone=" + std::to_string(now.selected_bone) + ", selected_bones=[" +
            std::to_string(now.selected_bones.size()) +
            " bone(s)]) - the camera is one per"
            " scene, it is not a bone of any model and not a member of the model pool, so the bone group, the"
            " controller and the morph group are all empty while it is the selection; nothing was written";
        return finish(std::move(outcome), the_state(*this), &the_verdict_);
    }
    }
}

}
}
