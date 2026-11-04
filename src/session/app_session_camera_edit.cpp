#include "session/app_session.h"

#include "eval/camera_components.h"
#include "session/edit_seam.h"
#include "session/session_decls.h"

#include <string>
#include <utility>

#include "session/app_session_internal.h"

namespace mmdm {
namespace session {

using namespace mmdm::session::app_session_detail;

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

}

AppOutcome AppSession::preview_camera_component(const std::string &component, double value, const std::string &action) {
    AppOutcome outcome = begin("edit_camera", action);
    outcome.edit_component = component;
    outcome.edit_value = value;
    const std::string what = "hold a camera number (" + component + " = " + number_text(value) + ")";
    if (timeline_session() == nullptr) {
        outcome.status = "refused";
        outcome.message = what +
                          ": there is no session yet - the camera track belongs to the scene, and there is none to"
                          " preview this number on";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const int displayed = timeline_session()->display_frame();
    const int frame = displayed >= 0 ? displayed : timeline_session()->meta().start_frame;
    CameraParameters framing;
    std::string problem;
    if (!the_framing_with(*timeline_session(), frame, component, value, &framing, &problem)) {
        outcome.status = "refused";
        outcome.message = what + " was refused: " + problem +
                          "; NOTHING was held, the undo stack did not move and the picture is the framing this"
                          " frame already has";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    GestureOverrideCamera entry;
    entry.held = true;
    entry.camera = framing;
    GestureOverride candidate = timeline_session()->gesture_override();
    candidate.put_camera(entry);
    timeline_session()->set_gesture_override(candidate);
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = what + ": frame " + std::to_string(frame) + " is held as the gesture override (" +
                      the_framing_text(framing) +
                      "), and the assembly, the pick and the camera gizmo read that one framing; no key, no undo"
                      " entry, no replay, nothing in the project file";
    return finish(std::move(outcome));
}

AppOutcome AppSession::edit_camera(const std::string &component, double value, const std::string &action) {
    AppOutcome outcome = begin("edit_camera", action);
    outcome.edit_component = component;
    outcome.edit_value = value;
    const std::string what = "write a camera number (" + component + " = " + number_text(value) + ")";
    if (timeline_session() == nullptr) {
        outcome.status = "refused";
        outcome.message = what +
                          ": there is no session yet - the camera track belongs to the scene, and there is none to"
                          " write this number into";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    if (playing()) {
        outcome.status = "refused";
        outcome.message = what +
                          ": the PLAYBACK is RUNNING - the frame a key would land on is whichever frame the playback"
                          " has walked to by then, so it is not the frame this number was typed on (stop the playback"
                          " first); NOTHING was written and the undo stack did not move";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const int displayed = timeline_session()->display_frame();
    const int frame = displayed >= 0 ? displayed : timeline_session()->meta().start_frame;
    CameraParameters framing;
    std::string problem;
    if (!the_framing_with(*timeline_session(), frame, component, value, &framing, &problem)) {
        outcome.status = "refused";
        outcome.message = what + " was refused: " + problem + "; NOTHING was written and the undo stack did not move";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    //  候选不是编辑数据：这一帧的取景已经读出来了，把它交还给编辑数据再走写回缝。
    timeline_session()->clear_gesture_override();
    CameraKeyRequest request;
    request.frame = frame;
    request.look_at = framing.look_at;
    request.angle = framing.angle;
    request.distance = framing.distance;
    request.fov_degrees = framing.fov_degrees;
    request.perspective = framing.perspective;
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
        outcome.message = what + " was refused:" + written.problem;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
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
        " (undo stack depth " + std::to_string(timeline_session()->undo_depth()) + " / cursor " +
        std::to_string(timeline_session()->undo_cursor()) + ", live range " +
        std::to_string(range.timeline_end_before) + " -> " + std::to_string(range.timeline_end_after) + ")" + note;
    return finish(std::move(outcome));
}

}
}
