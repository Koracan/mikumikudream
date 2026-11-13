#include "session/gizmo_session.h"

#include "session_next/view_write.h"
#include "core/env.h"

#include "core/camera.h"
#include "core/math.h"

#include <cmath>
#include <string>

#include "session/gizmo_session_internal.h"

namespace mmdm {
namespace session {

using namespace mmdm::session::gizmo_session_detail;

bool GizmoSession::the_camera_is_the_write_target(const std::string &named_bone) const {
    if (!named_bone.empty() || !selection().bones.empty() || !selection().controller.empty() ||
        !selection().morphs.empty())
        return false;
    return selection().on_the_scene_camera || timeline().the_view_is_attached();
}

CameraParameters GizmoSession::the_framing_now() const {
    return timeline().scene_camera_only(static_cast<FrameIndex>(the_frame_of())).camera;
}

bool GizmoSession::begin_camera_drag(const GizmoDragSpec &spec, const Ray &ray, GizmoOpResult *result) {
    if (result == nullptr)
        return false;
    if (!the_gesture_may_begin(*result))
        return false;
    the_gesture_moves([&](GizmoGesture &gesture) {
        gesture.camera_drag_start = the_framing_now();
        gesture.drags_the_camera = true;
        gesture.drag_spec = spec;
        gesture.drag_request = values::GizmoDragRequest{};
        gesture.drag_request.handle = spec.handle;
        gesture.drag_request.space = spec.space;
        gesture.drag_request.constraint = spec.constraint;
        gesture.drag_request.snap = spec.snap;
        gesture.drag_request.pivot = gesture.camera_drag_start.look_at;
        gesture.drag_request.basis = Quat{};
        gesture.drag_request.start_ray = ray;
        gesture.drag_request.view_forward = camera_forward(camera_view().camera, viewport_aspect());
        gesture.transform = values::GizmoTransform{gesture.camera_drag_start.look_at,
                                                   quat_from_euler_xyz(gesture.camera_drag_start.angle)};
        gesture.drag_start = gesture.transform;
        gesture.group.clear();
        gesture.drag_bones.clear();
        gesture.drags_a_controller = false;
        gesture.drag_controller = GizmoDragController{};
        gesture.candidate_seed_bone = -1;
        gesture.candidate_seed_pose_sha256.clear();
        gesture.candidate_seed_bone_world.clear();
    });
    capture_upload_before(*result);
    the_gesture_moves([&](GizmoGesture &gesture) { gesture.dragging = true; });
    result->moved_camera = true;
    result->camera = the_gesture().camera_drag_start;
    result->pivot = the_gesture().drag_request.pivot;
    result->basis = the_gesture().drag_request.basis;
    result->view_forward = the_gesture().drag_request.view_forward;
    result->start_transform = the_gesture().drag_start;
    result->snap = spec.snap;
    result->transform = the_gesture().transform;
    result->transform_sha256 = values::gizmo_transform_sha256(the_gesture().transform);
    result->moved_bones = 0;
    result->axis_name = values::gizmo_handle_name(spec.handle);
    return true;
}

bool GizmoSession::the_camera_drag_moved(const values::GizmoDragOutcome &outcome, GizmoOpResult &result) {
    CameraParameters next = the_gesture().camera_drag_start;
    if (outcome.rotates) {
        const Quat turned = quat_mul(quat_from_axis_angle(outcome.axis, outcome.amount),
                                     quat_from_euler_xyz(the_gesture().camera_drag_start.angle));
        next.angle = euler_xyz_from_quat(quat_normalize(turned), the_gesture().camera_drag_start.angle);
    } else {
        next.look_at = the_gesture().camera_drag_start.look_at + outcome.world_translate;
    }
    next.frame = static_cast<FrameIndex>(the_frame_of());
    next.eye = camera_eye(next.look_at, next.angle, next.distance);
    the_gesture_moves([&](GizmoGesture &gesture) {
        gesture.transform = values::GizmoTransform{next.look_at, quat_from_euler_xyz(next.angle)};
    });
    GestureOverrideCamera entry;
    entry.held = true;
    entry.camera = next;
    GestureOverride candidate =
        timeline().gesture_override().placed_on(static_cast<FrameIndex>(the_frame_of()), selection().model_identity);
    candidate.put_camera(entry);
    timeline().set_gesture_override(candidate);
    result.moved_camera = true;
    result.camera = next;
    result.moved_bones = 0;
    result.group.clear();
    result.transform = the_gesture().transform;
    result.transform_sha256 = values::gizmo_transform_sha256(the_gesture().transform);
    result.axis_name = outcome.axis_name;
    result.amount = outcome.amount;
    result.snapped = outcome.snapped;
    result.axis_vector = outcome.axis;
    result.constraint = values::gizmo_constraint_name(outcome.used_constraint);
    the_gesture_moves([&](GizmoGesture &gesture) {
        gesture.move_amount = outcome.amount;
        gesture.move_snapped = outcome.snapped;
        gesture.move_axis_name = outcome.axis_name;
        gesture.move_axis_vector = outcome.axis;
    });
    result.ok = true;
    return true;
}

}
}
