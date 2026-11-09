#include "session/gizmo_session.h"

#include "session/view_write.h"
#include "core/env.h"

#include "eval/camera.h"
#include "eval/math.h"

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
    return timeline().scene_camera_only(static_cast<FrameIndex>(request_.frame)).camera;
}

bool GizmoSession::begin_camera_drag(const GizmoDragSpec &spec, const Ray &ray, GizmoOpResult *result) {
    if (result == nullptr)
        return false;
    if (!the_gesture_may_begin(*result))
        return false;
    camera_drag_start_ = the_framing_now();
    drags_the_camera_ = true;
    drag_spec_ = spec;
    drag_request_ = GizmoDragRequest{};
    drag_request_.handle = spec.handle;
    drag_request_.space = spec.space;
    drag_request_.constraint = spec.constraint;
    drag_request_.snap = spec.snap;
    drag_request_.pivot = camera_drag_start_.look_at;
    drag_request_.basis = Quat{};
    drag_request_.start_ray = ray;
    drag_request_.view_forward = camera_forward(camera_view().camera, viewport_aspect());
    transform_ = GizmoTransform{camera_drag_start_.look_at, quat_from_euler_xyz(camera_drag_start_.angle)};
    drag_start_ = transform_;
    gesture_group_.clear();
    drag_bones_.clear();
    drags_a_controller_ = false;
    drag_controller_ = DragController{};
    candidate_seed_bone_ = -1;
    candidate_seed_pose_sha256_.clear();
    candidate_seed_bone_world_.clear();
    capture_upload_before(*result);
    dragging_ = true;
    result->moved_camera = true;
    result->camera = camera_drag_start_;
    result->pivot = drag_request_.pivot;
    result->basis = drag_request_.basis;
    result->view_forward = drag_request_.view_forward;
    result->start_transform = drag_start_;
    result->snap = spec.snap;
    result->transform = transform_;
    result->transform_sha256 = gizmo_transform_sha256(transform_);
    result->moved_bones = 0;
    result->axis_name = gizmo_handle_name(spec.handle);
    note("[INFO] gizmo: camera drag start frame=" + std::to_string(request_.frame) +
         " handle=" + gizmo_handle_name(spec.handle) + " space=" + gizmo_space_name(spec.space) +
         " constraint=" + gizmo_constraint_name(spec.constraint) + " pivot=(" +
         vec3_values_to_text(camera_drag_start_.look_at) + ") distance=" + float_text(camera_drag_start_.distance));
    return true;
}

bool GizmoSession::the_camera_drag_moved(const GizmoDragOutcome &outcome, GizmoOpResult &result) {
    CameraParameters next = camera_drag_start_;
    if (outcome.rotates) {
        const Quat turned =
            quat_mul(quat_from_axis_angle(outcome.axis, outcome.amount), quat_from_euler_xyz(camera_drag_start_.angle));
        next.angle = euler_xyz_from_quat(quat_normalize(turned), camera_drag_start_.angle);
    } else {
        next.look_at = camera_drag_start_.look_at + outcome.world_translate;
    }
    next.frame = static_cast<FrameIndex>(request_.frame);
    next.eye = camera_eye(next.look_at, next.angle, next.distance);
    transform_ = GizmoTransform{next.look_at, quat_from_euler_xyz(next.angle)};
    GestureOverrideCamera entry;
    entry.held = true;
    entry.camera = next;
    GestureOverride candidate =
        timeline().gesture_override().placed_on(static_cast<FrameIndex>(request_.frame), selection().model_identity);
    candidate.put_camera(entry);
    timeline().set_gesture_override(candidate);
    result.moved_camera = true;
    result.camera = next;
    result.moved_bones = 0;
    result.group.clear();
    result.transform = transform_;
    result.transform_sha256 = gizmo_transform_sha256(transform_);
    result.axis_name = outcome.axis_name;
    result.amount = outcome.amount;
    result.snapped = outcome.snapped;
    result.axis_vector = outcome.axis;
    result.constraint = gizmo_constraint_name(outcome.used_constraint);
    move_amount_ = outcome.amount;
    move_snapped_ = outcome.snapped;
    move_axis_name_ = outcome.axis_name;
    move_axis_vector_ = outcome.axis;
    result.ok = true;
    note("[INFO] gizmo: camera drag frame=" + std::to_string(request_.frame) + " axis=" + outcome.axis_name +
         " amount=" + float_text(outcome.amount) + (outcome.snapped ? " (snapped)" : "") + " -> look_at=(" +
         vec3_values_to_text(next.look_at) + ") angle=(" + vec3_values_to_text(next.angle) +
         ") distance=" + float_text(next.distance) +
         " (the candidate framing is held as the gesture override:"
         " no key, no undo entry)");
    return true;
}

}
}
