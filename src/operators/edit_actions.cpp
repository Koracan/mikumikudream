#include "operators/edit_actions.h"

#include "core/log_line.h"
#include "eval/camera_components.h"
#include "eval/motion_edit.h"
#include "eval/pose_components.h"
#include "io/json_writer.h"
#include "operators/camera_edit.h"
#include "operators/camera_key_edit.h"
#include "operators/interaction_context.h"
#include "operators/registry.h"
#include "report/digest.h"
#include "session/edit_seam.h"
#include "session/gizmo.h"
#include "session/readings.h"
#include "session/row_model.h"
#include "session/selection.h"
#include "session/session_borrow.h"
#include "session/the_answer.h"
#include "session/timeline.h"
#include "session/view_write.h"

#include <cmath>
#include <string>
#include <utility>

namespace mmdm {
namespace session {

namespace {

//  这一帧的取景加上这一格的新数：preview 与 commit 读同一个起点 —— 镜头轨给出的那一份，之上盖着已经握着的候选。
bool the_framing_with(const TimelineSession &session, int frame, const std::string &component, double value,
                      CameraParameters *framing, std::string *problem) {
    *framing = session.scene_camera_only(static_cast<FrameIndex>(frame)).camera;
    framing->frame = static_cast<FrameIndex>(frame);
    return set_camera_component(framing, camera_component_slot(component), value, problem);
}

std::string the_framing_text(const CameraParameters &framing) {
    return "look-at (" + vec3_text(framing.look_at) + "), angle (" + vec3_text(framing.angle) + ") radians, distance " +
           number_text(framing.distance) + ", field of view " + number_text(framing.fov_degrees) +
           " degrees, perspective " + (framing.perspective ? "on" : "off");
}

std::string param_vec3_text(const Vec3 &value) {
    return json::number(value.x) + "," + json::number(value.y) + "," + json::number(value.z);
}

std::string param_quat_text(const Quat &value) {
    return json::number(value.x) + "," + json::number(value.y) + "," + json::number(value.z) + "," +
           json::number(value.w);
}

//  投影那一句话：答案说的数与窗口账行报的是同一组（轴、留下的角、丢掉的 swing）。没有写下固定轴的骨没有这一句。
std::string the_projection_clause(const FixedAxisProjection &projection) {
    if (!projection.applied)
        return std::string();
    return "; this bone wrote down the fixed axis (" + vec3_text(projection.axis) +
           ") and turns around no other, so the typed rotation was projected onto it: " +
           number_text(projection.kept_degrees) + " deg kept about that axis and " +
           number_text(projection.dropped_degrees) + " deg of swing dropped (the key holds the projected rotation)";
}

const char *edit_operator_name(EditKind kind) {
    return kind == EditKind::Set ? kEditOperatorSetName : kEditOperatorDeleteName;
}

}

EditOutcome apply_edit_request(AppSession &session, const EditRequest &request, const CarrierVerdict *carrier) {
    TimelineSession &timeline = session.timeline_session();
    EditOutcome outcome;
    outcome.attempted = true;
    outcome.carrier_checked = carrier != nullptr && carrier->checked;
    outcome.carrier_not_reproducible = carrier != nullptr && carrier->not_reproducible();
    if (carrier != nullptr && carrier->checked) {
        outcome.carrier_problem = outcome.carrier_not_reproducible ? carrier_not_reproducible_text(*carrier)
                                                                   : carrier_identical_text(*carrier);
        outcome.log =
            log_line(outcome.carrier_not_reproducible ? LogLevel::Warn : LogLevel::Info, outcome.carrier_problem);
    }
    outcome.operator_name = edit_operator_name(request.kind);

    Params params;
    params["bone"] = request.bone_name;
    params["frame"] = std::to_string(request.frame);
    if (request.kind == EditKind::Set) {
        if (request.has_translation)
            params["translation"] = param_vec3_text(request.transform.translate);
        if (request.has_rotation)
            params["rotation"] = param_quat_text(request.transform.rotate);
    }

    const Identity edit_before = timeline.edit_identity();
    WritingContext ctx(session);
    ctx.read.active_model = request.model;
    borrow_session_for_operator(outcome.operator_name, timeline, ctx);

    outcome.operator_found = (Registry::instance().find(outcome.operator_name) != nullptr);

    OperatorResult result;
    std::string problem;
    const CallStatus status =
        OperatorDoor::instance().call(outcome.operator_name, params, result, ctx, timeline, &problem);
    outcome.status = call_status_text(status, result.ok);
    outcome.problem = !problem.empty() ? problem : first_fail_text(result.log);
    outcome.log = joined_log_text(result.log);
    outcome.ok = (status == CallStatus::Ran && result.ok);
    const bool ran_operator = (status == CallStatus::Ran && result.ok);
    outcome.wrote_edit = ran_operator && timeline.edit_identity() != edit_before;
    outcome.changed = outcome.wrote_edit;

    return outcome;
}

EditOutcome apply_camera_delete_request(AppSession &session, int frame) {
    TimelineSession &timeline = session.timeline_session();
    EditOutcome outcome;
    outcome.attempted = true;
    outcome.operator_name = kCameraKeyDeleteOperatorName;

    Params params;
    params["frame"] = std::to_string(frame);

    const Identity edit_before = timeline.edit_identity();
    WritingContext ctx(session);
    borrow_session_for_operator(outcome.operator_name, timeline, ctx);

    outcome.operator_found = (Registry::instance().find(outcome.operator_name) != nullptr);
    OperatorResult result;
    std::string problem;
    const CallStatus status =
        OperatorDoor::instance().call(outcome.operator_name, params, result, ctx, timeline, &problem);
    outcome.status = call_status_text(status, result.ok);
    outcome.problem = !problem.empty() ? problem : first_fail_text(result.log);
    outcome.log = joined_log_text(result.log);
    outcome.ok = (status == CallStatus::Ran && result.ok);
    outcome.wrote_edit = outcome.ok && timeline.edit_identity() != edit_before;
    outcome.changed = outcome.wrote_edit;
    return outcome;
}

EditOutcome apply_morph_restore_request(AppSession &session, const MorphKeyRestore &restore,
                                        const CarrierVerdict *carrier, bool an_edit) {
    TimelineSession &timeline = session.timeline_session();
    EditOutcome outcome;
    outcome.attempted = true;
    outcome.operator_name = kMorphRestoreRecordOperatorName;
    outcome.carrier_checked = carrier != nullptr && carrier->checked;
    outcome.carrier_not_reproducible = carrier != nullptr && carrier->not_reproducible();
    if (carrier != nullptr && carrier->checked) {
        outcome.carrier_problem = outcome.carrier_not_reproducible ? carrier_not_reproducible_text(*carrier)
                                                                   : carrier_identical_text(*carrier);
        outcome.log =
            log_line(outcome.carrier_not_reproducible ? LogLevel::Warn : LogLevel::Info, outcome.carrier_problem);
    }

    Params params;
    params["morph"] = restore.morph;
    params["frame"] = std::to_string(restore.frame);

    const Identity edit_before = timeline.edit_identity();
    WritingContext ctx(session);
    ctx.read.active_model = restore.model;
    borrow_session_for_operator(outcome.operator_name, timeline, ctx);
    //   A restore that is not an edit runs while its own entry is the one being undone: the door still lands the
    //   value, and the session must not record it as a new step.
    ctx.read.morph_restore = &restore;

    outcome.operator_found = (Registry::instance().find(outcome.operator_name) != nullptr);
    OperatorResult result;
    std::string problem;
    const CallStatus status =
        OperatorDoor::instance().call(outcome.operator_name, params, result, ctx, timeline, &problem);
    outcome.status = call_status_text(status, result.ok);
    outcome.problem = !problem.empty() ? problem : first_fail_text(result.log);
    outcome.log = joined_log_text(result.log);
    outcome.ok = (status == CallStatus::Ran && result.ok);
    outcome.wrote_edit = outcome.ok && timeline.edit_identity() != edit_before;
    outcome.changed = outcome.wrote_edit;
    return outcome;
}

EditOutcome apply_camera_key_request(AppSession &session, const CameraKeyRequest &request) {
    TimelineSession &timeline = session.timeline_session();
    EditOutcome outcome;
    outcome.attempted = true;
    outcome.operator_name = kCameraSetKeyOperatorName;
    Params params;
    params["frame"] = std::to_string(request.frame);
    params["look_at"] = param_vec3_text(request.look_at);
    params["angle"] = param_vec3_text(request.angle);
    params["distance"] = json::number(request.distance);
    params["fov"] = json::number(request.fov_degrees);
    params["perspective"] = request.perspective ? "on" : "off";

    const Identity edit_before = timeline.edit_identity();
    WritingContext ctx(session);
    borrow_session_for_operator(outcome.operator_name, timeline, ctx);

    outcome.operator_found = (Registry::instance().find(outcome.operator_name) != nullptr);
    OperatorResult result;
    std::string problem;
    const CallStatus status =
        OperatorDoor::instance().call(outcome.operator_name, params, result, ctx, timeline, &problem);
    outcome.status = call_status_text(status, result.ok);
    outcome.problem = !problem.empty() ? problem : first_fail_text(result.log);
    outcome.log = joined_log_text(result.log);
    outcome.ok = (status == CallStatus::Ran && result.ok);
    outcome.wrote_edit = outcome.ok && timeline.edit_identity() != edit_before;
    outcome.changed = outcome.wrote_edit;
    return outcome;
}

EditOutcome apply_morph_edit_request(AppSession &session, const MorphEditRequest &request,
                                     const CarrierVerdict *carrier) {
    TimelineSession &timeline = session.timeline_session();
    EditOutcome outcome;
    outcome.attempted = true;
    outcome.operator_name = kMorphSetKeyOperatorName;
    outcome.carrier_checked = carrier != nullptr && carrier->checked;
    outcome.carrier_not_reproducible = carrier != nullptr && carrier->not_reproducible();
    if (carrier != nullptr && carrier->checked) {
        outcome.carrier_problem = outcome.carrier_not_reproducible ? carrier_not_reproducible_text(*carrier)
                                                                   : carrier_identical_text(*carrier);
        outcome.log =
            log_line(outcome.carrier_not_reproducible ? LogLevel::Warn : LogLevel::Info, outcome.carrier_problem);
    }

    Params params;
    params["morph"] = request.morph;
    params["frame"] = std::to_string(request.frame);
    params["weight"] = json::number(request.weight);

    const Identity edit_before = timeline.edit_identity();
    WritingContext ctx(session);
    ctx.read.active_model = request.model;
    borrow_session_for_operator(outcome.operator_name, timeline, ctx);

    outcome.operator_found = (Registry::instance().find(outcome.operator_name) != nullptr);
    OperatorResult result;
    std::string problem;
    const CallStatus status =
        OperatorDoor::instance().call(outcome.operator_name, params, result, ctx, timeline, &problem);
    outcome.status = call_status_text(status, result.ok);
    outcome.problem = !problem.empty() ? problem : first_fail_text(result.log);
    outcome.log = joined_log_text(result.log);
    outcome.ok = (status == CallStatus::Ran && result.ok);
    outcome.wrote_edit = outcome.ok && timeline.edit_identity() != edit_before;
    outcome.changed = outcome.wrote_edit;
    return outcome;
}

EditOutcome apply_takeover_request(AppSession &session, const IkTakeoverRequest &request) {
    TimelineSession &timeline = session.timeline_session();
    EditOutcome outcome;
    outcome.attempted = true;
    outcome.operator_name = kTakeoverOperatorName;
    const Identity edit_before = timeline.edit_identity();
    WritingContext ctx(session);
    ctx.read.active_model = request.model;
    borrow_session_for_operator(outcome.operator_name, timeline, ctx);

    outcome.operator_found = (Registry::instance().find(outcome.operator_name) != nullptr);
    Params params;
    params["chain"] = request.chain;
    params["frame"] = std::to_string(request.frame);
    OperatorResult result;
    std::string problem;
    const CallStatus status =
        OperatorDoor::instance().call(outcome.operator_name, params, result, ctx, timeline, &problem);
    outcome.status = call_status_text(status, result.ok);
    outcome.problem = !problem.empty() ? problem : first_fail_text(result.log);
    outcome.log += joined_log_text(result.log);
    outcome.ok = (status == CallStatus::Ran && result.ok);
    outcome.wrote_edit = outcome.ok && timeline.edit_identity() != edit_before;
    outcome.changed = outcome.wrote_edit;
    if (outcome.ok) {
        const std::string text = timeline.ik_graph_text(ctx.read.active_model);
        outcome.product_bytes = text.size();
        outcome.product_sha256 = sha256_of_text(text);
    }
    return outcome;
}

AppOutcome delete_key(AppSession &session, AppVerdict *verdict, const std::string &action) {
    if (!session.selected_key().present) {
        return session.note_refusal(
            "delete_key", action,
            "delete_key: refusing: NO KEY IS SELECTED - a key is selected by clicking its diamond in"
            " the time view, and only that key would be deleted (never a whole bone); nothing was"
            " done");
    }
    RowIdentity identity;
    if (!parse_row_identity(session.selected_key().row, &identity)) {
        return session.note_refusal("delete_key", action,
                                    "delete_key: refusing: the selected key names the row '" +
                                        session.selected_key().row +
                                        "', which is not a row identity any more; nothing was done");
    }
    const std::string asked = identity.text();
    const RowModel &model = the_row_model(session);
    const Row *found = find_row(model, identity);
    if (found == nullptr || !row_holds_a_key(*found, session.selected_key().frame)) {
        return session.note_refusal(
            "delete_key", action,
            "delete_key: refusing: the selected key (row '" + asked + "', frame " +
                std::to_string(session.selected_key().frame) +
                ") is not in this session any more (the motion changed under it); nothing was done");
    }
    const bool a_morph = identity.kind == RowKind::Morph;
    const bool a_camera = identity.kind == RowKind::Camera;
    if (identity.kind != RowKind::Bone && !a_morph && !a_camera) {
        return session.note_refusal(
            "delete_key", action,
            "delete_key: refusing: the selected key is on the row '" + asked +
                "', and this layer has three key writers: motion_delete_key deletes a BONE key,"
                " motion_restore_morph_record removes a MORPH key and motion_delete_camera_key"
                " deletes a CAMERA key. IK and controller keys have no writer here, so nothing was"
                " done rather than deleting something else");
    }
    const int frame = session.selected_key().frame;
    const FrameIndex live_before = session.timeline_session().timeline_end();
    EditOutcome edit;
    if (a_morph) {
        //   形态键的删除走的是"把这一条记录拿掉"那一处实现（撤销一次形态写入走的是同一处的另一支）：
        //   一条键一条撤销项，撤销一次把那条记录原样放回去。
        MorphKeyRestore restore;
        restore.model = the_current_model(session.timeline_session()).index;
        restore.morph = found->name;
        restore.frame = static_cast<FrameIndex>(frame);
        restore.record_present = false;
        //   删掉一条键之后它那条轨道空了就一起拿掉：动作回到写下这条键之前的那一份，不留一条空轨道。
        restore.drop_track_if_empty = true;
        edit = apply_morph_restore_request(session, restore, &session.timeline_session().carrier(), true);
    } else if (a_camera) {
        edit = apply_camera_delete_request(session, frame);
    } else {
        EditRequest request;
        request.model = the_current_model(session.timeline_session()).index;
        request.kind = EditKind::Delete;
        request.frame = frame;
        request.bone = identity.index;
        request.bone_name = found->name;
        //   一条删键就是一条撤销项：那一条事务是口在这一次调用两头开的，撤销一次回到原样。
        edit = apply_edit_request(session, request, &session.timeline_session().carrier());
    }
    if (!edit.ok) {
        return session.note_refusal("delete_key", action,
                                    "delete_key: refusing: the write-back seam did not delete the key (row '" + asked +
                                        "', frame " + std::to_string(frame) + "): " + edit.problem +
                                        "; nothing was written");
    }
    Selection selection = session.timeline_session().view().selection();
    selection.key = SelectedKey{};
    session.timeline_session().take_the_view(write_the_selection(session.timeline_session().view(), selection));
    AppOutcome outcome = begin("delete_key", action);
    outcome.ok = true;
    outcome.status = "ok";
    outcome.edit_attempted = true;
    outcome.edit_ok = edit.ok;
    outcome.edit_wrote = edit.wrote_edit;
    outcome.edit_bone = (a_morph || a_camera) ? std::string() : found->name;
    outcome.edit_bone_index = (a_morph || a_camera) ? -1 : identity.index;
    outcome.edit_component = a_morph ? found->name : (a_camera ? asked : std::string());
    outcome.edit_frame = frame;
    outcome.edit_operator = edit.operator_name;
    outcome.edit_status = edit.status;
    outcome.message = "delete_key: the selected key (row '" + asked + "', frame " + std::to_string(frame) +
                      ") was deleted through the operator '" + edit.operator_name +
                      "' of the write-back seam: one key, one undo entry (undo stack depth " +
                      std::to_string(session.timeline_session().undo_depth()) + " / cursor " +
                      std::to_string(session.timeline_session().undo_cursor()) + ", live range " +
                      std::to_string(live_before) + " -> " + std::to_string(session.timeline_session().timeline_end()) +
                      ")";
    return finish(std::move(outcome), the_state(session), verdict);
}

AppOutcome preview_camera_component(AppSession &session, AppVerdict *verdict, const std::string &component,
                                    double value, const std::string &action) {
    AppOutcome outcome = begin("edit_camera", action);
    outcome.edit_component = component;
    outcome.edit_value = value;
    const std::string what = "hold a camera number (" + component + " = " + number_text(value) + ")";
    const int displayed = session.timeline_session().display_frame();
    const int frame = displayed >= 0 ? displayed : session.timeline_session().meta().start_frame;
    CameraParameters framing;
    std::string problem;
    if (!the_framing_with(session.timeline_session(), frame, component, value, &framing, &problem)) {
        outcome.status = "refused";
        outcome.message = what + " was refused: " + problem +
                          "; NOTHING was held, the undo stack did not move and the picture is the framing this"
                          " frame already has";
        return finish(std::move(outcome), the_state(session), verdict);
    }
    GestureOverrideCamera entry;
    entry.held = true;
    entry.camera = framing;
    GestureOverride candidate = session.timeline_session().gesture_override().placed_on(
        static_cast<FrameIndex>(frame), session.timeline_session().view().selection().model_identity);
    candidate.put_camera(entry);
    session.timeline_session().set_gesture_override(candidate);
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = what + ": frame " + std::to_string(frame) + " is held as the gesture override (" +
                      the_framing_text(framing) +
                      "), and the assembly, the pick and the camera gizmo read that one framing; no key, no undo"
                      " entry, no replay, nothing in the project file";
    return finish(std::move(outcome), the_state(session), verdict);
}

AppOutcome edit_camera(AppSession &session, AppVerdict *verdict, const std::string &component, double value,
                       const std::string &action) {
    AppOutcome outcome = begin("edit_camera", action);
    outcome.edit_component = component;
    outcome.edit_value = value;
    const std::string what = "write a camera number (" + component + " = " + number_text(value) + ")";
    if (session.playing()) {
        outcome.status = "refused";
        outcome.message = what +
                          ": the PLAYBACK is RUNNING - the frame a key would land on is whichever frame the playback"
                          " has walked to by then, so it is not the frame this number was typed on (stop the playback"
                          " first); NOTHING was written and the undo stack did not move";
        return finish(std::move(outcome), the_state(session), verdict);
    }
    const int displayed = session.timeline_session().display_frame();
    const int frame = displayed >= 0 ? displayed : session.timeline_session().meta().start_frame;
    CameraParameters framing;
    std::string problem;
    if (!the_framing_with(session.timeline_session(), frame, component, value, &framing, &problem)) {
        outcome.status = "refused";
        outcome.message = what + " was refused: " + problem + "; NOTHING was written and the undo stack did not move";
        return finish(std::move(outcome), the_state(session), verdict);
    }
    //  候选不是编辑数据：这一帧的取景已经读出来了，把它交还给编辑数据再走写回缝。
    session.timeline_session().clear_gesture_override();
    CameraKeyRequest request;
    request.frame = frame;
    request.look_at = framing.look_at;
    request.angle = framing.angle;
    request.distance = framing.distance;
    request.fov_degrees = framing.fov_degrees;
    request.perspective = framing.perspective;
    const FrameIndex live_before = session.timeline_session().timeline_end();
    const EditOutcome written = apply_camera_key_request(session, request);
    outcome.edit_attempted = written.attempted;
    outcome.edit_ok = written.ok;
    outcome.edit_wrote = written.wrote_edit;
    outcome.edit_frame = frame;
    outcome.edit_operator = written.operator_name;
    outcome.edit_status = written.status;
    outcome.edit_problem = written.problem;
    if (!written.ok) {
        outcome.status = "refused";
        outcome.message = what + " was refused:" + written.problem;
        return finish(std::move(outcome), the_state(session), verdict);
    }
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message =
        what + ": frame " + std::to_string(frame) + " of the scene's own track " +
        (written.wrote_edit ? "holds one camera key (" + the_framing_text(framing) + ")"
                            : std::string("already carried exactly this key (nothing was written)")) +
        " (through the operator '" + written.operator_name + "' of the write-back seam: status=" + written.status +
        ", wrote_edit=" + (written.wrote_edit ? "1" : "0") + ") - " +
        (written.wrote_edit ? std::string("one key, one undo entry") : std::string("no undo entry")) +
        " (undo stack depth " + std::to_string(session.timeline_session().undo_depth()) + " / cursor " +
        std::to_string(session.timeline_session().undo_cursor()) + ", live range " + std::to_string(live_before) +
        " -> " + std::to_string(session.timeline_session().timeline_end()) + ")";
    return finish(std::move(outcome), the_state(session), verdict);
}

AppOutcome camera_set_key(AppSession &session, AppVerdict *verdict, int frame, const Vec3 &look_at, const Vec3 &angle,
                          float distance, float fov_degrees, bool perspective, const std::string &action) {
    AppOutcome outcome = begin("camera_set_key", action);
    if (session.playing()) {
        outcome.status = "refused";
        outcome.message =
            "write a camera key: the PLAYBACK is RUNNING - the frame a key would land on is whichever frame the"
            " playback has walked to by then, so it is not the frame you picked (stop the playback first); NOTHING"
            " was written and the undo stack did not move";
        return finish(std::move(outcome), the_state(session), verdict);
    }
    CameraKeyRequest request;
    request.frame = frame;
    request.look_at = look_at;
    request.angle = angle;
    request.distance = distance;
    request.fov_degrees = fov_degrees;
    request.perspective = perspective;
    const FrameIndex live_before = session.timeline_session().timeline_end();
    const EditOutcome written = apply_camera_key_request(session, request);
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
        return finish(std::move(outcome), the_state(session), verdict);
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
        std::to_string(session.timeline_session().undo_depth()) + " / cursor " +
        std::to_string(session.timeline_session().undo_cursor()) + ", live range " + std::to_string(live_before) +
        " -> " + std::to_string(session.timeline_session().timeline_end()) + ")";
    return finish(std::move(outcome), the_state(session), verdict);
}

AppOutcome edit_pose(AppSession &session, AppVerdict *verdict, GizmoGesture &gesture, const std::string &component,
                     double value, const std::string &action) {
    AppOutcome outcome = begin("edit_pose", action);
    outcome.edit_component = component;
    outcome.edit_value = value;
    const std::string what = "change number (" + component + " = " + number_text(value) + ")";
    if (session.timeline_session().models() == 0) {
        outcome.status = "refused";
        outcome.message = what +
                          ": this scene holds no model - a pose component is a key of one model's motion, and there"
                          " is no such key to write";
        return finish(std::move(outcome), the_state(session), verdict);
    }
    const std::string bone_name = session.gizmo().selected_bone_name();
    if (bone_name.empty()) {
        outcome.status = "refused";
        outcome.message =
            what +
            ": NO BONE IS SELECTED YET - on which bone should this number be written?"
            " (click a bone in the viewport, or click a bone row in the structure view; the model row is the MODEL, not a bone)";
        return finish(std::move(outcome), the_state(session), verdict);
    }
    //   候选姿态不是编辑数据：落笔之前先把它交还给编辑数据（与拖动松手同一个形状），写回缝读的是编辑数据。
    session.timeline_session().clear_gesture_override();
    GizmoPoseEditRequest request;
    request.frame = session.timeline_session().display_frame();
    request.bone_name = bone_name;
    request.component = component;
    request.value = value;
    const GizmoOpResult result = session.gizmo().edit_pose_component(gesture, request, 0);
    fill_edit(&outcome, result);
    if (!result.ok) {
        outcome.status = "refused";
        outcome.message = what + " was refused:" + result.error;
        return finish(std::move(outcome), the_state(session), verdict);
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
                      std::to_string(session.timeline_session().undo_depth()) + " / cursor " +
                      std::to_string(session.timeline_session().undo_cursor()) + ")" +
                      the_projection_clause(result.projection);
    return finish(std::move(outcome), the_state(session), verdict);
}

AppOutcome preview_pose_component(AppSession &session, AppVerdict *verdict, const std::string &component, double value,
                                  const std::string &action) {
    AppOutcome outcome = begin("edit_pose", action);
    outcome.edit_component = component;
    outcome.edit_value = value;
    const std::string what = "preview number (" + component + " = " + number_text(value) + ")";
    if (session.timeline_session().models() == 0) {
        outcome.status = "refused";
        outcome.message = what +
                          ": this scene holds no model - a candidate pose is a rotation of a bone, and this scene"
                          " has none to preview it on";
        return finish(std::move(outcome), the_state(session), verdict);
    }
    const int slot = pose_component_slot(component);
    if (slot < 0) {
        outcome.status = "refused";
        outcome.message = what + ": that is not a pose component (only " + pose_component_names_text(" / ") + ")";
        return finish(std::move(outcome), the_state(session), verdict);
    }
    if (!std::isfinite(value)) {
        outcome.status = "refused";
        outcome.message = what + ": that is not a finite number, and a candidate pose has to be one";
        return finish(std::move(outcome), the_state(session), verdict);
    }
    const int bone = session.gizmo().selected_bone();
    const std::string bone_name = session.gizmo().selected_bone_name();
    if (bone < 0 || bone_name.empty()) {
        outcome.status = "refused";
        outcome.message = what +
                          ": NO BONE IS SELECTED YET - on which bone should this number be previewed?"
                          " (click a bone in the viewport, or click a bone row in the structure view; the model row is"
                          " the MODEL, not a bone)";
        return finish(std::move(outcome), the_state(session), verdict);
    }
    const bool rotation_component = pose_component_decls()[static_cast<std::size_t>(slot)].rotation;
    const EditData &edit = session.timeline_session().edit();
    const std::size_t model = the_current_model(session.timeline_session()).index;
    const DeformSkeleton *the_skeleton =
        model < edit.models() ? &session.timeline_session().asset_of(model)->skeleton : nullptr;
    if (the_skeleton == nullptr || static_cast<std::size_t>(bone) >= the_skeleton->bones.size() ||
        !the_gesture_applies_to(the_skeleton->bones[static_cast<std::size_t>(bone)], rotation_component)) {
        outcome.status = "refused";
        outcome.message = what + ": bone #" + std::to_string(bone) + " " + quote(bone_name) + " says " +
                          (rotation_component ? "it cannot be rotated" : "it cannot be moved") +
                          " in its own bits, so this number does not apply to it; NOTHING was written and the undo"
                          " stack did not move";
        return finish(std::move(outcome), the_state(session), verdict);
    }
    const FrameIndex frame = static_cast<FrameIndex>(session.timeline_session().display_frame());
    std::string problem;
    session.timeline_session().go_to(frame, session.timeline_session().the_start_point_of_the_preview());
    if (!session.timeline_session().last_error().empty()) {
        outcome.status = "refused";
        outcome.message = what + " was refused:" + session.timeline_session().last_error();
        return finish(std::move(outcome), the_state(session), verdict);
    }
    const std::vector<ModelEvaluation> &results = session.timeline_session().evaluator().poses_before_write_back();
    if (model >= results.size() || static_cast<std::size_t>(bone) >= results[model].bones.size()) {
        outcome.status = "refused";
        outcome.message =
            what + ": frame " + std::to_string(frame) + " has no evaluated pose for bone #" + std::to_string(bone);
        return finish(std::move(outcome), the_state(session), verdict);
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
        projection = project_onto_the_fixed_axis(the_skeleton->bones[static_cast<std::size_t>(bone)], entry.rotation);
        entry.rotation = projection.rotation;
    }
    const ModelValue *landing = session.timeline_session().edit().model_at(model);
    GestureOverride candidate = GestureOverride{}.placed_on(frame, landing == nullptr ? 0 : landing->model_identity());
    candidate.put(entry);
    session.timeline_session().set_gesture_override(candidate);
    if (!session.timeline_session().beat_the_gesture(frame, &problem)) {
        session.timeline_session().clear_gesture_override();
        outcome.status = "refused";
        outcome.message = what + " was refused:" + problem;
        return finish(std::move(outcome), the_state(session), verdict);
    }
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = what + ": bone #" + std::to_string(bone) + " " + quote(bone_name) + " frame " +
                      std::to_string(frame) +
                      " is held as the gesture override (evaluation reads it after the motion and before the appends"
                      " and the IK, so the child bones, the appends and the IK follow); no key, no undo entry, no"
                      " replay, nothing in the project file" +
                      the_projection_clause(projection);
    return finish(std::move(outcome), the_state(session), verdict);
}

}
}
