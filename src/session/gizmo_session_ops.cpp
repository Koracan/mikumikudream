#include "session/gizmo_session.h"
#include "core/env.h"

#include "eval/ik_pose.h"
#include "eval/ik_takeover.h"
#include "eval/motion_sampler.h"
#include "eval/pose_components.h"
#include "session/digest_sources.h"
#include "session/viewport_scene.h"
#include "io/json_writer.h"
#include "operators/registry.h"

#include <cmath>
#include <cstdlib>
#include <cstring>

#include "session/gizmo_session_internal.h"

namespace mmdm {
namespace gui {

using namespace mmdm::gui::gizmo_session_detail;

GizmoOpResult GizmoSession::press(float px, float py) {
    GizmoOpResult result = prepare_result(drag_armed_ ? "press" : "pick", -1);
    result.px = px;
    result.py = py;
    std::string error;
    if (!ensure_frame(&error)) {
        result.error = error;
        return result;
    }
    //   切选择清空手势覆盖：候选姿态说的是某根骨上的那一份姿态。
    timeline().clear_gesture_override();
    Ray ray;
    if (!pixel_ray(px, py, &ray, &error)) {
        result.error = error;
        return result;
    }

    result.ray = ray;
    const Scene &scene = timeline().scene();
    const ModelEvaluation &eval = timeline().evaluator().results().front();
    const CameraParameters camera = camera_view().camera;
    const PickResult pick = pick_bone(scene, eval, camera, request_.width, request_.height, px, py, request_.radius);
    result.candidates = pick.pickable_count;
    result.hits = pick.hit_count;
    result.pick_detail = pick.candidates;
    result.picked = pick.decision.hit;
    result.bone = pick.decision.bone;
    result.bone_name = pick.decision.name;
    result.source = pick.decision.source;
    result.t = pick.decision.t;
    if (!pick.error.empty()) {
        result.error = pick.error;
        return result;
    }
    selection_.model = 0;
    selection_.bones.clear();
    if (pick.decision.hit)
        selection_.bones.push_back(pick.decision.bone);
    result.ok = true;
    if (!drag_armed_)
        return result;

    if (selection_.bones.empty()) {
        result.ok = false;
        result.error = "[FAIL] gizmo: pixel (" + float_text(px) + ", " + float_text(py) + ") has no pickable bone (" +
                       std::to_string(pick.pickable_count) + " candidates, " + std::to_string(pick.hit_count) +
                       " hits): a drag must pick the skeleton bone first.";
        return result;
    }

    if (!begin_drag(drag_spec_, ray, &result))
        return result;
    result.ok = true;
    return result;
}

bool GizmoSession::begin_drag(const GizmoDragSpec &spec, const Ray &ray, GizmoOpResult *result) {
    if (result == nullptr)
        return false;
    if (selection_.bones.empty()) {
        result->error = "[FAIL] gizmo: no bone is selected at begin_drag (the state machine is out of step)";
        return false;
    }
    const Scene &scene = timeline().scene();
    if (scene.models.empty()) {
        result->error = "[FAIL] gizmo: the session has no model instance";
        return false;
    }
    const std::vector<ModelEvaluation> &edit_poses = edit_pose_pass(timeline());
    if (edit_poses.empty()) {
        result->error = "[FAIL] gizmo: the evaluator has no result yet (this frame has not been evaluated)";
        return false;
    }
    const std::vector<ModelEvaluation> &eval = edit_poses;
    const int selected = selection_.bones.front();
    const DeformSkeleton &skeleton = scene.models[0].skeleton;
    const BonePose &pose = eval[0].bones[static_cast<std::size_t>(selected)];
    const Bone &selected_bone = skeleton.bones[static_cast<std::size_t>(selected)];
    drag_spec_ = spec;
    drag_start_ = GizmoTransform{key_space_translation(pose), key_space_rotation(pose)};
    //   键空间那一份换算的另一个输入：按下那一刻父骨的世界旋转（整条手势不变）。
    drag_parent_world_ = parent_world_rotation(selected);
    transform_ = drag_start_;

    drag_request_ = GizmoDragRequest{};
    drag_request_.handle = spec.handle;
    drag_request_.space = spec.space;
    drag_request_.constraint = spec.constraint;
    drag_request_.snap = spec.snap;
    drag_request_.pivot = world_translation(pose.world);
    drag_request_.start = drag_start_;
    drag_request_.start_ray = ray;
    drag_request_.view_forward = camera_forward(camera_view().camera, viewport_aspect());
    if (spec.space == GizmoSpace::Local) {
        if (selected_bone.parent >= 0 && static_cast<std::size_t>(selected_bone.parent) < eval[0].bones.size()) {
            drag_request_.basis =
                quat_normalize(quat_from_mat4(eval[0].bones[static_cast<std::size_t>(selected_bone.parent)].world));
        }
    }
    std::string injected_seams;
    if (const char *flip = mmdm::environment("MMDM_GIZMO_FLIP_AXIS")) {
        drag_request_.flip_axis = flip;
        const std::string seam = "$MMDM_GIZMO_FLIP_AXIS=" + std::string(flip);
        injected_seams += seam;
        note(
            "[WARN] gizmo: " + seam +
            " is injected: the axis of that handle is negated (counter-proof: a swapped axis must go red). This is a TEST INJECTION, not a normal path.");
    }
    bool ignore = false;
    env_bool("MMDM_GIZMO_IGNORE_CONSTRAINT", &ignore);
    drag_request_.ignore_constraint = ignore;
    if (ignore) {
        const std::string seam = "$MMDM_GIZMO_IGNORE_CONSTRAINT=1";
        if (!injected_seams.empty())
            injected_seams += " and ";
        injected_seams += seam;
        note(
            "[WARN] gizmo: " + seam +
            " is injected: the constraint mode is ignored (always Axis)"
            " (counter-proof: ignoring the constraint mode must go red). This is a TEST INJECTION, not a normal path.");
    }
    drag_request_.injected_seams = injected_seams;

    //   这一次手势开始之前的那一份画面：一次手势只读一次（它在按下这一刻，不在松手那一拍里）。
    capture_upload_before(*result);
    dragging_ = true;
    drag_violated_ = false;
    result->pivot = drag_request_.pivot;
    result->basis = drag_request_.basis;
    result->view_forward = drag_request_.view_forward;
    result->start_transform = drag_start_;
    result->snap = drag_request_.snap;
    result->transform = transform_;
    result->transform_sha256 = gizmo_transform_sha256(transform_);
    result->axis_name = gizmo_handle_name(drag_request_.handle);
    note("[INFO] gizmo: drag start bone #" + std::to_string(selected) + " '" + result->bone_name +
         "' handle=" + gizmo_handle_name(drag_request_.handle) + " space=" + gizmo_space_name(drag_request_.space) +
         " constraint=" + gizmo_constraint_name(drag_request_.constraint) + " pivot=(" +
         vec3_values_to_text(drag_request_.pivot) + ") initial transform translate=(" +
         vec3_values_to_text(drag_start_.translate) + ") rotate=(" + float_text(drag_start_.rotate.x) + ", " +
         float_text(drag_start_.rotate.y) + ", " + float_text(drag_start_.rotate.z) + ", " +
         float_text(drag_start_.rotate.w) + ")");
    return true;
}

Quat GizmoSession::parent_world_rotation(int bone) {
    const std::vector<ModelEvaluation> &poses = edit_pose_pass(timeline());
    if (poses.empty() || timeline().scene().models.empty() || bone < 0)
        return Quat{};
    const DeformSkeleton &skeleton = timeline().scene().models[0].skeleton;
    if (static_cast<std::size_t>(bone) >= skeleton.bones.size() ||
        static_cast<std::size_t>(bone) >= poses[0].bones.size())
        return Quat{};
    const BoneIndex parent = skeleton.bones[static_cast<std::size_t>(bone)].parent;
    if (parent >= 0 && static_cast<std::size_t>(parent) < poses[0].bones.size())
        return quat_normalize(quat_from_mat4(poses[0].bones[static_cast<std::size_t>(parent)].world));
    //   根骨的父链就是模型实例变换：实例矩阵只有求值那一处会造，而它已经折进了这一根骨的世界矩阵，
    //   所以用"世界 ÷ 自身局部"把它读回来，不在这里再造第二份实例矩阵。
    const BonePose &pose = poses[0].bones[static_cast<std::size_t>(bone)];
    return quat_normalize(quat_mul(quat_from_mat4(pose.world), quat_conjugate(quat_from_mat4(pose.local))));
}

bool GizmoSession::hit_request(GizmoHandleMode mode, GizmoHitRequest *out, std::string *error) {
    if (request_.width <= 0 || request_.height <= 0) {
        *error = "[FAIL] gizmo: the pixels used for handle hitting are " + std::to_string(request_.width) + "x" +
                 std::to_string(request_.height) +
                 " (both width and height must be > 0) - without pixels there is no screen geometry;"
                 " the only source on the window path is the viewport widget's own width()/height().";
        return false;
    }
    if (timeline_ == nullptr) {
        *error = "[FAIL] gizmo hit: this session has not borrowed a timeline session yet (load one first) -"
                 " without an evaluated result there is no handle geometry and nothing to hit";
        return false;
    }
    GizmoHitRequest request;
    const CameraViewProjection matrices = camera_view_projection(camera_view().camera, viewport_aspect());
    request.view = matrices.view;
    request.projection = matrices.projection;
    request.width = request_.width;
    request.height = request_.height;
    request.mode = mode;
    if (selection_.bones.empty()) {
        *error =
            "[FAIL] gizmo hit: no bone is selected yet - the origin of the handle is the world position of that bone,"
            " pick/select a bone first and only then grab a handle (without a bone there is no which-one-was-clicked)";
        return false;
    }
    const std::vector<ModelEvaluation> &edit_poses = edit_pose_pass(timeline());
    if (edit_poses.empty()) {
        *error = "[FAIL] gizmo hit: the evaluator has no result yet (this frame has not been evaluated)";
        return false;
    }
    const Scene &scene = timeline().scene();
    if (scene.models.empty()) {
        *error = "[FAIL] gizmo hit: the session has no model instance";
        return false;
    }
    const int selected = selection_.bones.front();
    const DeformSkeleton &skeleton = scene.models[0].skeleton;
    if (static_cast<std::size_t>(selected) >= edit_poses[0].bones.size() ||
        static_cast<std::size_t>(selected) >= skeleton.bones.size()) {
        *error = "[FAIL] gizmo hit: the selected bone index " + std::to_string(selected) + " is out of range";
        return false;
    }
    request.pivot = world_translation(edit_poses[0].bones[static_cast<std::size_t>(selected)].world);
    if (grab_spec_.space == GizmoSpace::Local) {
        const Bone &bone = skeleton.bones[static_cast<std::size_t>(selected)];
        if (bone.parent >= 0 && static_cast<std::size_t>(bone.parent) < edit_poses[0].bones.size()) {
            request.basis =
                quat_normalize(quat_from_mat4(edit_poses[0].bones[static_cast<std::size_t>(bone.parent)].world));
        }
    }
    *out = request;
    return true;
}

GizmoHandleGeometry GizmoSession::handle_geometry(GizmoHandleMode mode, std::string *error) {
    GizmoHitRequest request;
    std::string why;
    if (!hit_request(mode, &request, &why)) {
        GizmoHandleGeometry failed;
        failed.error = why;
        if (error != nullptr)
            *error = why;
        return failed;
    }
    GizmoHandleGeometry geometry = gizmo_handle_geometry(request);
    if (!geometry.ok && error != nullptr)
        *error = geometry.error;
    return geometry;
}

GizmoHandleHit GizmoSession::hit_test(float px, float py, GizmoHandleMode mode, std::string *error) {
    GizmoHitRequest request;
    const auto fail = [error](GizmoHandleHit hit) {
        hit.ok = false;
        if (error != nullptr)
            *error = hit.error;
        return hit;
    };
    std::string why;
    if (!hit_request(mode, &request, &why)) {
        GizmoHandleHit hit;
        hit.error = why;
        return fail(hit);
    }
    std::string injection_warning;
    if (gizmo_hit_injection_active(&injection_warning))
        note(injection_warning);
    const GizmoHandleHit hit = gizmo_hit_handle(request, px, py);
    if (!hit.ok)
        return fail(hit);
    const int selected = selection_.bones.front();
    const DeformSkeleton &skeleton = timeline().scene().models[0].skeleton;
    note("[INFO] gizmo hit: mode=" + std::string(gizmo_handle_mode_name(mode)) + " pixels (" + float_text(px) + ", " +
         float_text(py) + ") bone #" + std::to_string(selected) + " '" +
         skeleton.bones[static_cast<std::size_t>(selected)].name + "' pivot=" + vec3_values_to_text(request.pivot) +
         " -> " +
         (hit.hit ? ("grabbed " + hit.handle_name + " (distance " + float_text(hit.distance) + " pixels, tolerance " +
                     float_text(hit.tolerance_pixels) + ")")
                  : ("grabbed NO handle at all (the nearest " +
                     (hit.winner_index >= 0 ? (hit.candidates[static_cast<std::size_t>(hit.winner_index)].name +
                                               " is at distance " + float_text(hit.distance) + " pixels > tolerance " +
                                               float_text(hit.tolerance_pixels) + " pixels")
                                            : std::string("- there was no candidate")) +
                     ")")) +
         "; candidates " + std::to_string(hit.candidates.size()) + " bones (" + std::to_string(hit.degenerate_count) +
         " degenerate retirements)");
    if (!hit.violation.empty())
        note(hit.violation);
    return hit;
}

GizmoOpResult GizmoSession::press_grab(float px, float py) {
    land_on_the_displayed_frame();
    GizmoOpResult result = prepare_result("press", -1);
    result.px = px;
    result.py = py;
    std::string error;
    if (!ensure_frame(&error)) {
        result.error = error;
        return result;
    }
    Ray ray;
    if (!pixel_ray(px, py, &ray, &error)) {
        result.error = error;
        return result;
    }
    result.ray = ray;
    if (!selection_.bones.empty()) {
        const GizmoHandleHit hit = hit_test(px, py, grab_mode_, &error);
        result.handle_hit = hit;
        if (!hit.ok || !hit.error.empty()) {
            result.error = hit.ok ? hit.error : (hit.error.empty() ? error : hit.error);
            return result;
        }
        if (hit.hit) {
            GizmoDragSpec spec = grab_spec_;
            spec.handle = hit.handle;
            const int selected = selection_.bones.front();
            result.bone = selected;
            result.bone_name = timeline().scene().models[0].skeleton.bones[static_cast<std::size_t>(selected)].name;
            if (!begin_drag(spec, ray, &result))
                return result;
            result.ok = true;
            return result;
        }
    }
    disarm_drag();
    GizmoOpResult picked = press(px, py);
    picked.kind = "press";
    picked.handle_hit = result.handle_hit;
    return picked;
}

GizmoOpResult GizmoSession::press_pointer(float px, float py) {
    land_on_the_displayed_frame();
    if (drag_armed_) // 调用者已经点名了这次拖拽（探针的 drag op、脚本那一路）：照它说的拖
        return press(px, py);
    if (!selection_.bones.empty()) {
        std::string why;
        const GizmoHandleHit hit = hit_test(px, py, grab_mode_, &why);
        if (hit.ok && hit.hit) {
            GizmoDragSpec spec = grab_spec_;
            spec.handle = hit.handle;
            set_grab_spec(spec, grab_mode_);
            GizmoOpResult grabbed = press_grab(px, py);
            disarm_grab();
            return grabbed;
        }
    }
    disarm_grab();
    GizmoOpResult picked = press(px, py);
    picked.kind = "press";
    return picked;
}

GizmoOpResult GizmoSession::begin_modal(GizmoHandleMode mode, const GizmoDragSpec &spec, float px, float py) {
    land_on_the_displayed_frame();
    GizmoOpResult result = prepare_result("grab", -1);
    result.px = px;
    result.py = py;
    result.handle = gizmo_handle_mode_name(mode);
    std::string error;
    if (!ensure_frame(&error)) {
        result.error = error;
        return result;
    }
    Ray ray;
    if (!pixel_ray(px, py, &ray, &error)) {
        result.error = error;
        return result;
    }
    result.ray = ray;
    if (selection_.bones.empty()) {
        result.error =
            "[FAIL] gizmo: no bone is selected yet - a grab writes the pose of the bone that is selected (click one"
            " first; the handles are drawn over it)";
        return result;
    }
    result.bone = selection_.bones.front();
    if (timeline_ != nullptr && !timeline().scene().models.empty()) {
        const DeformSkeleton &skeleton = timeline().scene().models[0].skeleton;
        if (static_cast<std::size_t>(result.bone) < skeleton.bones.size())
            result.bone_name = skeleton.bones[static_cast<std::size_t>(result.bone)].name;
    }
    if (!begin_drag(spec, ray, &result))
        return result;
    result.ok = true;
    return result;
}

GizmoOpResult GizmoSession::cancel_drag() {
    GizmoOpResult result = prepare_result("cancel", -1);
    result.bone = selected_bone();
    result.bone_name = selected_bone_name();
    if (!dragging_) {
        result.error = "[FAIL] gizmo: no drag is in progress - there is nothing to cancel";
        return result;
    }
    dragging_ = false;
    drag_violated_ = false;
    transform_ = drag_start_;
    //   取消清空手势覆盖：候选姿态从此不存在，画面回到编辑数据的那一份。
    timeline().clear_gesture_override();
    result.ok = true;
    note("[INFO] gizmo: the drag was cancelled - nothing was written, the pose is what it was before the press");
    return result;
}

GizmoOpResult GizmoSession::move(float px, float py) {
    GizmoOpResult result = prepare_result("move", -1);
    result.px2 = px;
    result.py2 = py;
    if (!dragging_) {
        result.error =
            "[FAIL] gizmo: no drag is in progress - a handle must be pressed before a move (the state machine of GizmoSession)";
        return result;
    }
    const int live = timeline().display_frame();
    if (the_frame_change_took_the_gesture(live)) {
        //   用户自己点了另一帧：那一条手势到此为止（覆盖已经被会话收走），指针还按着也不该把它落到另一帧上。
        dragging_ = false;
        result.ok = false;
        result.error = "[FAIL] gizmo: this drag was cancelled by a frame change (the session stands at frame " +
                       std::to_string(live) + ", the drag stood on frame " + std::to_string(request_.frame) +
                       "): a candidate pose belongs to the frame it was on; NOTHING was written";
        return result;
    }
    //   覆盖还在、而游标被节拍走了一格：拖动跟着那一格走（它就是在这一帧上拖的），这一条手势不丢。
    land_on_the_displayed_frame();
    Ray ray;
    std::string error;
    if (!pixel_ray(px, py, &ray, &error)) {
        result.error = error;
        return result;
    }
    const GizmoDragOutcome outcome = gizmo_drag(drag_request_, ray);
    if (!outcome.ok) {
        result.error = outcome.error;
        return result;
    }
    //   世界空间的那一个增量在这里换成键空间的数，只做一次、且在候选姿态之前：候选姿态里装的是键空间
    //   的数（求值把它按在动画通道上），所以拖动期间画面跟的就是换算之后的姿态。
    const GizmoKeySpace key_space = gizmo_key_space(drag_start_, outcome, drag_parent_world_);
    transform_ = key_space.transform;
    result.ok = true;
    move_amount_ = outcome.amount;
    move_snapped_ = outcome.snapped || key_space.snapped;
    move_axis_name_ = outcome.axis_name;
    move_axis_vector_ = outcome.axis;
    result.axis_vector = outcome.axis;
    result.transform = transform_;
    result.transform_sha256 = gizmo_transform_sha256(transform_);
    result.axis_name = outcome.axis_name;
    result.amount = outcome.amount;
    result.snapped = move_snapped_;
    result.constraint = gizmo_constraint_name(outcome.used_constraint);
    if (!outcome.violation.empty()) {
        drag_violated_ = true;
        result.ok = false;
        result.error = outcome.violation;
        return result;
    }
    //   一次移动 = 一个显示帧 = 一拍：候选姿态进求值，再算这一帧。不写键、不落撤销项、不算摘要、不重放。
    if (!hold_the_candidate_pose(result))
        return result;
    std::string beat_problem;
    if (!timeline().beat_the_gesture(static_cast<FrameIndex>(request_.frame), &beat_problem)) {
        result.ok = false;
        result.error = beat_problem;
        return result;
    }
    note("[INFO] gizmo: drag frame pixel(" + float_text(px) + ", " + float_text(py) + ") axis=" + outcome.axis_name +
         " amount=" + float_text(outcome.amount) + (outcome.snapped ? " (snapped)" : "") +
         " -> transform_sha256=" + result.transform_sha256 +
         " (the candidate pose is held as the gesture override and this frame was evaluated with it: no key, no"
         " undo entry, no digest, no replay)");
    return result;
}

bool GizmoSession::the_frame_change_took_the_gesture(int live) const {
    return live >= 0 && live != request_.frame && timeline_ != nullptr && !timeline().has_gesture_override();
}

bool GizmoSession::hold_the_candidate_pose(GizmoOpResult &result) {
    if (selection_.bones.empty()) {
        result.ok = false;
        result.error = "[FAIL] gizmo: this drag frame has no bone selected - a candidate pose belongs to one bone";
        return false;
    }
    GestureOverride candidate;
    candidate.bone = static_cast<BoneIndex>(selection_.bones.front());
    const bool rotates = gizmo_handle_is_rotate(drag_spec_.handle);
    candidate.has_translation = !rotates;
    candidate.translation = transform_.translate;
    candidate.has_rotation = rotates;
    candidate.rotation = transform_.rotate;
    timeline().set_gesture_override(candidate);
    return true;
}

bool GizmoSession::the_pose_is_physics_driven(int bone) const {
    const Scene &scene = timeline().scene();
    if (scene.models.empty() || bone < 0)
        return false;
    const PoseChannel &channel = scene.models[0].pose;
    if (!channel.aligned(scene.models[0].skeleton.bones.size()))
        return false;
    return static_cast<std::size_t>(bone) < channel.bones.size() && channel.bones[bone].physics_driven;
}

void GizmoSession::refuse_the_write(GizmoOpResult &result, const std::string &why) {
    result.ok = false;
    result.error = "[FAIL] " + why;
    note("[WARN] gizmo: " + why);
}

GizmoOpResult GizmoSession::release() {
    EditGesture gesture(timeline().undo_stack(), "drag-release");
    GizmoOpResult result = prepare_result("release", -1);
    if (!dragging_) {
        result.error = "[FAIL] gizmo: no drag is in progress - a press is required before a release";
        return result;
    }
    dragging_ = false;
    const int live = timeline().display_frame();
    if (the_frame_change_took_the_gesture(live)) {
        //   用户自己点了另一帧、而指针还没抬：这一条手势不落在另一帧上（覆盖已经在会话那一处被收走，
        //   画面是编辑数据那一份）。什么都不写。
        result.error = "[FAIL] gizmo: no key is written: this drag was cancelled by a frame change (the session"
                       " stands at frame " +
                       std::to_string(live) + ", the drag stood on frame " + std::to_string(request_.frame) +
                       "): a candidate pose belongs to the frame it was on; NOTHING was written";
        return result;
    }
    //   松手写在站的那一帧上：播放中拖过几拍之后，会话的游标已经不在按下那一帧上了。
    land_on_the_displayed_frame();
    if (selection_.bones.empty()) {
        result.error = "[FAIL] gizmo: no bone is selected at release (the state machine is out of step)";
        return result;
    }
    const int selected = selection_.bones.front();
    const Scene &scene = timeline().scene();
    const DeformSkeleton &skeleton = scene.models[0].skeleton;
    const std::string bone_name = skeleton.bones[static_cast<std::size_t>(selected)].name;

    //   松手 = 落一次笔：覆盖交还给编辑数据，此后它不再存在（重放、整模型摘要与上传证据都只在这一下发生）。
    timeline().clear_gesture_override();
    result.transform = transform_;
    result.transform_sha256 = gizmo_transform_sha256(transform_);
    result.bone = selected;
    result.bone_name = bone_name;
    result.frame = request_.frame;
    result.pose_before_sha256 = pose_digest_at(request_.frame, selected, &result.bone_world_before);

    //   物理驱动的骨允许拖（画面照跟），写键时点名拒绝：物理下的姿态不会复现，写一个键就是写一句没人兑现的话。
    if (the_pose_is_physics_driven(selected)) {
        refuse_the_write(result,
                         physics_driven_refusal_text(skeleton, selected, static_cast<FrameIndex>(request_.frame)));
        fill_range_after_edit(result);
        return result;
    }

    const bool rotates = gizmo_handle_is_rotate(drag_spec_.handle);
    const TakeoverSubject subject = takeover_subject_of(bone_name, request_.frame);
    result.takeover_considered = subject.is_ik_bone;
    result.takeover_ik_off = subject.is_ik_bone && !subject.ik_on_at_frame;
    if (subject.is_ik_bone && rotates) {
        refuse_takeover(result,
                        rotate_handle_refusal_text(skeleton, subject.ik_bone, static_cast<FrameIndex>(request_.frame)));
        fill_range_after_edit(result);
        return result;
    }
    if (subject.is_ik_bone && !subject.ik_on_at_frame) {
        refuse_takeover(result, subject.ik_off_message);
        fill_range_after_edit(result);
        return result;
    }
    EditRequest edit;
    edit.kind = EditKind::Set;
    edit.frame = request_.frame;
    edit.bone = selected;
    edit.bone_name = bone_name;
    edit.transform = transform_;
    edit.has_translation = !rotates;
    edit.has_rotation = rotates;
    result.edit_transform_given = true;
    result.edit_transform = edit.transform;
    result.edit_has_translation = edit.has_translation;
    result.edit_has_rotation = edit.has_rotation;
    const mmdm::BoneSelection view = selection_view();
    result.edit = apply_edit_request(timeline(), edit, &view, &timeline().carrier());
    if (result.edit.ok && subject.is_graph_chain) {
        run_takeover_for(result, subject, request_.frame, view);
    } else if (result.edit.ok && subject.is_ik_bone) {
        note(
            "[INFO] gizmo: this grab is on an IK BONE THE MODEL ITSELF CARRIES ('" + bone_name +
            "'), but this session's graph has no such chain => only the key is written, no takeover marker (without a graph there is no takeover at all;"
            "--ik-graph is the entry point of that graph)");
    }
    fill_range_after_edit(result);
    result.amount = move_amount_;
    result.snapped = move_snapped_;
    result.axis_name = move_axis_name_;
    result.axis_vector = move_axis_vector_;
    result.ok = !drag_violated_ && result.edit.ok && (result.takeover_attempted ? result.takeover.ok : true);
    result.constraint = gizmo_constraint_name(drag_spec_.constraint);
    note("[INFO] gizmo: drag end bone #" + std::to_string(selected) + " '" + bone_name +
         "' transform_sha256=" + result.transform_sha256 + "; write-back seam: operator '" + result.edit.operator_name +
         "' found=" + (result.edit.operator_found ? "1" : "0") + " status=" + result.edit.status +
         " wrote_edit=" + (result.edit.wrote_edit ? "1" : "0") + " (edit data digest " + result.edit.before_sha256 +
         " -> " + result.edit.after_sha256 + ")");
    if (result.edit.bypassed) {
        result.ok = false;
        result.error = result.edit.problem;
    }
    for (const std::string &line : split(result.edit.log, '\n')) {
        if (!line.empty())
            note(line);
    }
    return result;
}

GizmoOpResult GizmoSession::run_op(const GizmoOp &op, int index) {
    GizmoOpResult result = run_op_inner(op, index);
    fill_stack_fields(result);
    return result;
}

void GizmoSession::fill_stack_fields(GizmoOpResult &result) const {
    const EditStack &stack = timeline().undo_stack();
    result.undo_depth = stack.depth();
    result.undo_cursor = stack.cursor();
    result.undo_top = stack.top_serialized();
    result.undo_record_calls = stack.record_calls();
    result.undo_dangling_deltas = stack.dangling_deltas();
}

GizmoOpResult GizmoSession::run_op_inner(const GizmoOp &op, int index) {
    if (op.kind == GizmoOp::Kind::Undo || op.kind == GizmoOp::Kind::Redo)
        return run_undo_op(op, index);
    if (op.kind == GizmoOp::Kind::Pick) {
        disarm_drag();
        GizmoOpResult result = press(op.px, op.py);
        result.index = index;
        result.kind = "pick";
        return result;
    }
    if (op.kind == GizmoOp::Kind::SelectBone) {
        GizmoOpResult result = prepare_result("select_bone", index);
        if (!has_session()) {
            result.error =
                "[FAIL] gizmo: there is no session yet - selecting a bone reads the skeleton of the open model";
            return result;
        }
        const DeformSkeleton &skeleton = timeline().scene().models[0].skeleton;
        if (static_cast<std::size_t>(op.bone) >= skeleton.bones.size()) {
            result.error = "[FAIL] gizmo: the bone index of select " + std::to_string(op.bone) +
                           " is out of range (this model has " + std::to_string(skeleton.bones.size()) + " bones)";
            return result;
        }
        selection_.model = 0;
        selection_.bones.clear();
        selection_.bones.push_back(op.bone);
        //   切选择清空手势覆盖。
        timeline().clear_gesture_override();
        result.ok = true;
        result.bone = op.bone;
        result.bone_name = skeleton.bones[static_cast<std::size_t>(op.bone)].name;
        return result;
    }
    if (op.kind == GizmoOp::Kind::Scrub)
        return run_scrub_op(op, index);
    if (op.kind == GizmoOp::Kind::SetKey || op.kind == GizmoOp::Kind::DeleteKey) {
        return run_edit_op(op, index);
    }
    if (op.kind == GizmoOp::Kind::Hit)
        return run_hit_op(op, index);
    if (op.kind == GizmoOp::Kind::Grab)
        return run_grab_op(op, index);
    if (op.kind == GizmoOp::Kind::KeyPose)
        return run_keypose_op(op, index);
    GizmoDragSpec spec;
    spec.handle = op.handle;
    spec.space = op.space;
    spec.constraint = op.constraint;
    spec.snap = op.snap;
    set_drag_spec(spec);
    GizmoOpResult result = press(op.x0, op.y0);
    result.index = index;
    result.kind = "drag";
    if (!result.ok) {
        disarm_drag();
        return result;
    }
    const GizmoOpResult moved = move(op.x1, op.y1);
    if (!moved.ok) {
        dragging_ = false;
        disarm_drag();
        GizmoOpResult failed = result;
        failed.ok = false;
        failed.error = moved.error;
        failed.px2 = op.x1;
        failed.py2 = op.y1;
        return failed;
    }
    const GizmoOpResult released = release();
    disarm_drag();
    GizmoOpResult combined = combine_drag_results(result, released, index);
    combined.px = op.x0;
    combined.py = op.y0;
    combined.px2 = op.x1;
    combined.py2 = op.y1;
    return combined;
}

GizmoOpResult GizmoSession::run_scrub_op(const GizmoOp &op, int index) {
    GizmoOpResult result = prepare_result("scrub", index);
    result.frame = op.edit_frame;
    std::string error;
    if (!evaluate_at(op.edit_frame, &error)) {
        result.error = error;
        return result;
    }
    const TimelineFrameSample &sample = timeline().go_to(static_cast<FrameIndex>(op.edit_frame));
    result.pose_after_sha256 = sample.frames.pose_sha256;
    result.max_frame_before = static_cast<int>(timeline().motion_end());
    result.timeline_end_before = static_cast<int>(timeline().timeline_end());
    result.max_frame_after = result.max_frame_before;
    result.timeline_end_after = result.timeline_end_before;
    result.ok = true;
    note("[INFO] gizmo: scrubbed to frame " + std::to_string(op.edit_frame) +
         ", pose_sha256=" + result.pose_after_sha256 + " (motion end frame " + std::to_string(timeline().motion_end()) +
         ", timeline end frame " + std::to_string(timeline().timeline_end()) + ")");
    return result;
}

GizmoOpResult GizmoSession::run_undo_op(const GizmoOp &op, int index) {
    const bool redo = (op.kind == GizmoOp::Kind::Redo);
    GizmoOpResult result = prepare_result(redo ? "redo" : "undo", index);
    const EditStack &stack = timeline().undo_stack();
    const UndoEntry *entry = redo ? stack.entry_below() : stack.entry_above();
    int target_frame = request_.frame;
    UndoSubject subject;
    if (entry != nullptr) {
        subject = undo_subject(*entry);
        if (subject.present)
            target_frame = static_cast<int>(subject.frame);
    }
    result.frame = target_frame;
    std::string error;
    if (!evaluate_at(target_frame, &error)) {
        note(
            "[INFO] gizmo: " + std::string(redo ? "redo" : "undo") + " cannot be read before undoing: frame " +
            std::to_string(target_frame) + " (" + error +
            ") - the pose copy from before the undo is left empty (that is exactly what this step repairs), it is read after the undo");
    } else {
        if (subject.present && !subject.bone.empty() && !timeline().scene().models.empty()) {
            const BoneIndex bone = timeline().scene().models[0].skeleton.find(subject.bone);
            result.bone = static_cast<int>(bone);
            result.bone_name = subject.bone;
            if (bone >= 0) {
                result.pose_before_sha256 = pose_digest_at(target_frame, result.bone, &result.bone_world_before);
            }
        }
        capture_upload_before(result);
    }

    const UndoOutcome outcome = redo ? timeline().redo() : timeline().undo();
    result.undo_attempted = outcome.attempted;
    result.undo_ok = outcome.ok;
    result.undo_problem = outcome.problem;
    result.undo_label = outcome.label;
    result.undo_deltas = outcome.deltas;
    result.undo_depth_before = outcome.depth_before;
    result.undo_depth_after = outcome.depth_after;
    result.undo_cursor_before = outcome.cursor_before;
    result.undo_cursor_after = outcome.cursor_after;
    result.undo_top_before = outcome.top_before;
    result.undo_top_after = outcome.top_after;
    result.restore_problem = outcome.restore_problem;
    result.graph_sha_before = outcome.graph_sha256_before;
    result.graph_sha_after = outcome.graph_sha256_after;
    result.graph_slot_before =
        outcome.graph_sha256_before.empty() ? std::string("graph=absent") : ("graph=" + outcome.graph_sha256_before);
    result.graph_slot_after =
        outcome.graph_sha256_after.empty() ? std::string("graph=absent") : ("graph=" + outcome.graph_sha256_after);
    result.graph_restored = outcome.graph_restored;
    result.graph_problem = outcome.graph_problem;
    result.range_recomputed = outcome.ok;
    result.max_frame_before = static_cast<int>(outcome.range.max_frame_before);
    result.max_frame_after = static_cast<int>(outcome.range.max_frame_after);
    result.timeline_end_before = static_cast<int>(outcome.range.timeline_end_before);
    result.timeline_end_after = static_cast<int>(outcome.range.timeline_end_after);
    result.cache_entries_dropped = outcome.range.cache_entries_dropped;
    result.stale_max_frame_before = outcome.range.stale_before;
    result.stale_max_frame_after = outcome.range.stale_after;
    for (const std::string &line : split(outcome.log, '\n')) {
        if (!line.empty())
            note(line);
    }
    if (!outcome.ok) {
        result.ok = false;
        result.error = outcome.problem;
        note(std::string("[FAIL] gizmo: ") + (redo ? "redo" : "undo") + " did not happen:" + outcome.problem);
        return result;
    }

    evaluated_frame_ = -1;
    if (result.bone >= 0) {
        result.pose_after_sha256 = pose_digest_at(target_frame, result.bone, &result.bone_world_after);
    }
    result.pose_changed = (!result.pose_before_sha256.empty() && !result.pose_after_sha256.empty() &&
                           result.pose_before_sha256 != result.pose_after_sha256);
    note(std::string("[INFO] gizmo: ") + (redo ? "redo" : "undo") + " '" + outcome.label + "' (" +
         std::to_string(outcome.deltas) + " deltas): range max_frame " +
         std::to_string(outcome.range.max_frame_before) + " -> " + std::to_string(outcome.range.max_frame_after) +
         ", timeline end frame " + std::to_string(outcome.range.timeline_end_before) + " -> " +
         std::to_string(outcome.range.timeline_end_after) + " (one refresh_after_edit, with " +
         (timeline().world_starts_over() ? "world_frame_=-1" : "the world kept and only this frame recomputed") +
         ");"
         " stack depth " +
         std::to_string(outcome.depth_before) + " -> " + std::to_string(outcome.depth_after) + ", cursor " +
         std::to_string(outcome.cursor_before) + " -> " + std::to_string(outcome.cursor_after) + "; visible " +
         std::to_string(target_frame) + " frames pose " + result.pose_before_sha256 + " -> " +
         result.pose_after_sha256 + " changed=" + (result.pose_changed ? "true" : "false") + "; the graph half " +
         (result.graph_sha_before.empty() ? std::string("absent") : result.graph_sha_before) + " -> " +
         (result.graph_sha_after.empty() ? std::string("absent") : result.graph_sha_after) +
         " (restored through the operator=" + (result.graph_restored ? "true" : "false") +
         (result.graph_problem.empty() ? std::string() : (", named:" + result.graph_problem)) + ")");
    result.ok = true;
    const auto finish_upload = [&]() {
        if (!request_.upload_evidence)
            return;
        result.upload_after = upload_evidence(target_frame, request_.width, request_.height);
        result.upload_changed =
            (result.upload_before.ok && result.upload_after.ok && !result.upload_before.digest.empty() &&
             result.upload_before.digest != result.upload_after.digest);
        if (result.upload_after.attempted && !result.upload_after.ok) {
            note("[FAIL] gizmo: after the undo the bytes-to-upload cannot be assembled:" + result.upload_after.error);
            return;
        }
        note("[INFO] gizmo: the uploaded bytes frame=" + std::to_string(result.upload_after.frame) +
             " sha256=" + result.upload_before.digest + " -> " + result.upload_after.digest +
             " changed=" + (result.upload_changed ? "true" : "false"));
    };
    finish_upload();
    return result;
}

GizmoOpResult GizmoSession::run_edit_op(const GizmoOp &op, int index) {
    const bool removing = (op.kind == GizmoOp::Kind::DeleteKey);
    EditGesture gesture(timeline().undo_stack(), removing ? "delkey" : "setkey");
    GizmoOpResult result = prepare_result(removing ? "delete_key" : "set_key", index);
    result.frame = op.edit_frame;
    std::string error;
    if (!evaluate_at(op.edit_frame, &error)) {
        result.error = error;
        return result;
    }
    const Scene &scene = timeline().scene();
    if (scene.models.empty()) {
        result.error = "[FAIL] gizmo: the session has no model instance";
        return result;
    }
    const DeformSkeleton &skeleton = scene.models[0].skeleton;
    const BoneIndex bone = skeleton.find(op.edit_bone);
    if (bone < 0) {
        result.error = "[FAIL] gizmo: the bone named by the edit '" + op.edit_bone +
                       "' is not in the model (this model has " + std::to_string(skeleton.bones.size()) + " bones)";
        return result;
    }
    result.bone = static_cast<int>(bone);
    result.bone_name = op.edit_bone;
    selection_.model = 0;
    selection_.bones.assign(1, bone);

    result.pose_before_sha256 = pose_digest_at(op.edit_frame, result.bone, &result.bone_world_before);
    capture_upload_before(result);

    const TakeoverSubject subject = removing ? TakeoverSubject{} : takeover_subject_of(op.edit_bone, op.edit_frame);
    result.takeover_considered = subject.is_ik_bone;
    result.takeover_ik_off = subject.is_ik_bone && !subject.ik_on_at_frame;
    if (subject.is_ik_bone && !subject.ik_on_at_frame) {
        refuse_takeover(result, subject.ik_off_message);
        fill_range_after_edit(result);
        return result;
    }

    EditRequest edit;
    edit.kind = removing ? EditKind::Delete : EditKind::Set;
    edit.frame = op.edit_frame;
    edit.bone = result.bone;
    edit.bone_name = op.edit_bone;
    edit.transform = op.edit_transform;
    edit.has_translation = !removing;
    edit.has_rotation = !removing;
    result.edit_transform_given = true;
    result.edit_transform = edit.transform;
    result.edit_has_translation = edit.has_translation;
    result.edit_has_rotation = edit.has_rotation;

    const mmdm::BoneSelection view = selection_view();
    result.edit = apply_edit_request(timeline(), edit, &view, &timeline().carrier());
    if (result.edit.ok && subject.is_graph_chain) {
        run_takeover_for(result, subject, op.edit_frame, view);
    } else if (result.edit.ok && subject.is_ik_bone) {
        note(
            "[INFO] gizmo: this key write lands on an IK BONE THE MODEL ITSELF CARRIES ('" + op.edit_bone +
            "'), but this session's graph has no such chain => only the key is written, no takeover marker (without a graph there is no takeover at all)");
    }
    fill_range_after_edit(result);

    result.ok = result.edit.ok && !result.edit.bypassed && (result.takeover_attempted ? result.takeover.ok : true);
    if (result.ok) {
        result.error.clear();
    } else if (result.takeover_attempted && !result.takeover.ok) {
        result.error = "[FAIL] gizmo: the graph half did not happen (takeover marker):" + result.takeover.problem;
    } else {
        result.error = result.edit.problem;
    }
    note(std::string("[INFO] gizmo: ") + (removing ? "delete key" : "write key") + " bone #" +
         std::to_string(result.bone) + " '" + result.bone_name + "' frame=" + std::to_string(op.edit_frame) +
         "; write-back seam: operator '" + result.edit.operator_name +
         "' found=" + (result.edit.operator_found ? "1" : "0") + " status=" + result.edit.status +
         " wrote_edit=" + (result.edit.wrote_edit ? "1" : "0"));
    for (const std::string &line : split(result.edit.log, '\n')) {
        if (!line.empty())
            note(line);
    }
    return result;
}

GizmoOpResult GizmoSession::run_keypose_op(const GizmoOp &op, int index) {
    EditGesture gesture(timeline().undo_stack(), "keypose");
    GizmoOpResult result = prepare_result("keypose", index);
    result.frame = op.edit_frame;
    std::string error;
    if (!evaluate_at(op.edit_frame, &error)) {
        result.error = error;
        return result;
    }
    const Scene &scene = timeline().scene();
    if (scene.models.empty()) {
        result.error = "[FAIL] gizmo: the session has no model instance";
        return result;
    }
    const DeformSkeleton &skeleton = scene.models[0].skeleton;
    const BoneIndex bone = skeleton.find(op.edit_bone);
    if (bone < 0) {
        result.error = "[FAIL] gizmo: the bone named by keypose '" + op.edit_bone +
                       "' is not in the model (this model has " + std::to_string(skeleton.bones.size()) + " bones)";
        return result;
    }
    const std::vector<ModelEvaluation> &results = edit_pose_pass(timeline());
    if (results.empty() || static_cast<std::size_t>(bone) >= results[0].bones.size()) {
        result.error =
            "[FAIL] gizmo: keypose cannot get the evaluated result of frame " + std::to_string(op.edit_frame) + "";
        return result;
    }
    result.bone = static_cast<int>(bone);
    result.bone_name = op.edit_bone;
    selection_.model = 0;
    selection_.bones.assign(1, bone);

    const BonePose &pose = results[0].bones[static_cast<std::size_t>(bone)];
    const Bone &selected_bone = skeleton.bones[static_cast<std::size_t>(bone)];
    GizmoTransform key_space;
    key_space.translate = key_space_translation(pose);
    key_space.rotate = key_space_rotation(pose);
    result.transform = key_space;
    result.transform_sha256 = gizmo_transform_sha256(key_space);

    result.pose_before_sha256 = pose_digest_at(op.edit_frame, result.bone, &result.bone_world_before);
    capture_upload_before(result);

    EditRequest edit;
    edit.kind = EditKind::Set;
    edit.frame = op.edit_frame;
    edit.bone = result.bone;
    edit.bone_name = op.edit_bone;
    edit.transform = key_space;
    edit.has_translation = true;
    edit.has_rotation = true;
    result.edit_transform_given = true;
    result.edit_transform = key_space;
    result.edit_has_translation = true;
    result.edit_has_rotation = true;

    const mmdm::BoneSelection view = selection_view();
    result.edit = apply_edit_request(timeline(), edit, &view, &timeline().carrier());
    fill_range_after_edit(result);

    result.ok = result.edit.ok && !result.edit.bypassed;
    result.error = result.ok ? std::string() : result.edit.problem;
    note("[INFO] gizmo: keypose bone #" + std::to_string(result.bone) + " '" + result.bone_name +
         "' frame=" + std::to_string(op.edit_frame) + " seen pose translate=(" + vec3_values_to_text(pose.translate) +
         ") -> key space numbers (" + vec3_values_to_text(key_space.translate) + ")" + " (bone origin (" +
         vec3_values_to_text(selected_bone.origin) + "), rest local translation (" +
         vec3_values_to_text(rest_local_translation(skeleton, bone)) +
         "), the key space takes the animated translation; write-back seam:" + " the operator '" +
         result.edit.operator_name + "' status=" + result.edit.status +
         " wrote_edit=" + (result.edit.wrote_edit ? "1" : "0"));
    for (const std::string &line : split(result.edit.log, '\n')) {
        if (!line.empty())
            note(line);
    }
    return result;
}

GizmoPoseFields GizmoSession::pose_fields(int bone, int frame, std::string *error) {
    GizmoPoseFields fields;
    fields.frame = frame;
    fields.bone = bone;
    const auto fail = [&](const std::string &why) {
        fields.ok = false;
        fields.problem = why;
        if (error != nullptr)
            *error = why;
        return fields;
    };
    if (timeline_ == nullptr)
        return fail("[FAIL] gizmo: there is no session yet - the pose is computed by the evaluator");
    std::string why;
    if (!evaluate_at(frame, &why))
        return fail(why);
    const Scene &scene = timeline().scene();
    if (scene.models.empty())
        return fail("[FAIL] gizmo: the session has no model instance");
    const DeformSkeleton &skeleton = scene.models[0].skeleton;
    if (bone < 0 || static_cast<std::size_t>(bone) >= skeleton.bones.size()) {
        return fail("[FAIL] gizmo: the bone index " + std::to_string(bone) + " is out of range (this model has " +
                    std::to_string(skeleton.bones.size()) + " bones)");
    }
    const std::vector<ModelEvaluation> &results = edit_pose_pass(timeline());
    if (results.empty() || static_cast<std::size_t>(bone) >= results[0].bones.size()) {
        return fail("[FAIL] gizmo: cannot get frame " + std::to_string(frame) + "");
    }
    const BonePose &pose = results[0].bones[static_cast<std::size_t>(bone)];
    const Vec3 translate = key_space_translation(pose);
    const Quat rotate = key_space_rotation(pose);
    fields.tx = translate.x;
    fields.ty = translate.y;
    fields.tz = translate.z;
    fields.rx = rotate.x;
    fields.ry = rotate.y;
    fields.rz = rotate.z;
    fields.rw = rotate.w;
    fields.bone_name = skeleton.bones[static_cast<std::size_t>(bone)].name;
    fields.ok = true;
    return fields;
}

std::string GizmoSession::selected_bone_name() const {
    if (timeline_ == nullptr || selection_.bones.empty())
        return std::string();
    const Scene &scene = timeline().scene();
    const int bone = selection_.bones.front();
    if (scene.models.empty() || bone < 0 || static_cast<std::size_t>(bone) >= scene.models[0].skeleton.bones.size()) {
        return std::string();
    }
    return scene.models[0].skeleton.bones[static_cast<std::size_t>(bone)].name;
}

void GizmoSession::clear_selection() {
    selection_ = GizmoSelection{};
    if (timeline_ != nullptr)
        timeline().clear_gesture_override();
}

GizmoOpResult GizmoSession::edit_pose_component(const GizmoPoseEditRequest &request, int index) {
    GizmoOpResult result = prepare_result("panel_edit", index);
    result.frame = request.frame;
    const auto fail = [&](const std::string &why) {
        result.ok = false;
        result.error = why;
        return result;
    };
    if (timeline_ == nullptr)
        return fail("[FAIL] gizmo: there is no session yet - changing a number writes into a motion");
    const int slot = pose_component_slot(request.component);
    if (slot < 0) {
        return fail("[FAIL] gizmo: the component name '" + request.component + "' is not recognised (only " +
                    pose_component_names_text(" / ") + ")");
    }
    EditGesture gesture(timeline().undo_stack(), "panel-edit");
    std::string error;
    if (!evaluate_at(request.frame, &error))
        return fail(error);
    const Scene &scene = timeline().scene();
    if (scene.models.empty())
        return fail("[FAIL] gizmo: the session has no model instance");
    const DeformSkeleton &skeleton = scene.models[0].skeleton;
    const BoneIndex bone = skeleton.find(request.bone_name);
    if (bone < 0) {
        return fail("[FAIL] gizmo: the bone named by the number change '" + request.bone_name +
                    "' is not in the model (this model has " + std::to_string(skeleton.bones.size()) + " bones)");
    }
    const std::vector<ModelEvaluation> &results = edit_pose_pass(timeline());
    if (results.empty() || static_cast<std::size_t>(bone) >= results[0].bones.size()) {
        return fail("[FAIL] gizmo: cannot get frame " + std::to_string(request.frame) + "");
    }
    result.bone = static_cast<int>(bone);
    result.bone_name = request.bone_name;
    selection_.model = 0;
    selection_.bones.assign(1, bone);

    const BonePose &pose = results[0].bones[static_cast<std::size_t>(bone)];
    GizmoTransform key_space{key_space_translation(pose), key_space_rotation(pose)};
    const int translation_slots = pose_translation_component_count();
    if (slot < translation_slots) {
        float *value = &key_space.translate.x;
        value[slot] = static_cast<float>(request.value);
    } else {
        float *value = &key_space.rotate.x;
        value[slot - translation_slots] = static_cast<float>(request.value);
    }
    result.transform = key_space;
    result.transform_sha256 = gizmo_transform_sha256(key_space);
    result.pose_before_sha256 = pose_digest_at(request.frame, result.bone, &result.bone_world_before);
    capture_upload_before(result);

    EditRequest edit;
    edit.kind = EditKind::Set;
    edit.frame = request.frame;
    edit.bone = result.bone;
    edit.bone_name = request.bone_name;
    edit.transform = key_space;
    const bool rotation_component = pose_component_decls()[static_cast<std::size_t>(slot)].rotation;
    edit.has_translation = !rotation_component;
    edit.has_rotation = rotation_component;
    result.edit_transform_given = true;
    result.edit_transform = key_space;
    result.edit_has_translation = edit.has_translation;
    result.edit_has_rotation = edit.has_rotation;

    const mmdm::BoneSelection view = selection_view();
    result.edit = apply_edit_request(timeline(), edit, &view, &timeline().carrier());
    fill_range_after_edit(result);
    result.ok = result.edit.ok && !result.edit.bypassed;
    result.error = result.ok ? std::string() : result.edit.problem;
    note("[INFO] gizmo: panel number change bone #" + std::to_string(result.bone) + " '" + result.bone_name +
         "' frame=" + std::to_string(request.frame) + " component " + request.component + " = " +
         float_text(static_cast<float>(request.value)) + " (the pose seen on this frame translate=(" +
         vec3_values_to_text(key_space.translate) + ") rotate=(" + float_text(key_space.rotate.x) + ", " +
         float_text(key_space.rotate.y) + ", " + float_text(key_space.rotate.z) + ", " +
         float_text(key_space.rotate.w) + ")" + "); write-back seam: operator '" + result.edit.operator_name +
         "' found=" + (result.edit.operator_found ? "1" : "0") + " status=" + result.edit.status +
         " wrote_edit=" + (result.edit.wrote_edit ? "1" : "0"));
    for (const std::string &line : split(result.edit.log, '\n')) {
        if (!line.empty())
            note(line);
    }
    return result;
}

GizmoOpResult GizmoSession::run_hit_op(const GizmoOp &op, int index) {
    GizmoOpResult result = prepare_result("hit", index);
    result.px = op.px;
    result.py = op.py;
    result.handle = gizmo_handle_mode_name(op.mode);
    std::string error;
    if (!ensure_frame(&error)) {
        result.error = error;
        return result;
    }
    const GizmoHandleHit hit = hit_test(op.px, op.py, op.mode, &error);
    result.handle_hit = hit;
    if (!hit.ok || !hit.error.empty()) {
        result.error = hit.ok ? hit.error : (hit.error.empty() ? error : hit.error);
        return result;
    }
    result.bone = selected_bone();
    if (result.bone >= 0) {
        result.bone_name = timeline().scene().models[0].skeleton.bones[static_cast<std::size_t>(result.bone)].name;
    }
    result.ok = true;
    return result;
}

GizmoOpResult GizmoSession::run_grab_op(const GizmoOp &op, int index) {
    GizmoDragSpec spec;
    spec.space = op.space;
    spec.constraint = op.constraint;
    spec.snap = op.snap;
    spec.handle = GizmoHandle::TranslateX;
    set_grab_spec(spec, op.mode);
    GizmoOpResult result = press_grab(op.x0, op.y0);
    result.index = index;
    result.kind = "grab";
    result.px = op.x0;
    result.py = op.y0;
    const auto fail = [&](const std::string &why) {
        disarm_grab();
        dragging_ = false;
        result.ok = false;
        result.error = why;
        return result;
    };
    if (!result.ok) {
        disarm_grab();
        return result;
    }
    if (!result.handle_hit.attempted) {
        return fail("[FAIL] gizmo: grab at pixel (" + float_text(op.x0) + ", " + float_text(op.y0) +
                    ") grabbed no handle and picked no bone (" + std::to_string(result.candidates) + " candidates, " +
                    std::to_string(result.hits) +
                    " bones): grab wants the press then grab-handle chain -"
                    " put the pixel on a bone first (selecting it), or put the pixel on a handle.");
    }
    if (!result.handle_hit.hit) {
        const GizmoHitCandidate *nearest = nullptr;
        if (result.handle_hit.winner_index >= 0) {
            nearest = &result.handle_hit.candidates[static_cast<std::size_t>(result.handle_hit.winner_index)];
        }
        return fail(
            "[FAIL] gizmo: grab at pixel (" + float_text(op.x0) + ", " + float_text(op.y0) +
            ") grabbed no handle at all: the nearest is " +
            (nearest != nullptr ? (nearest->name + " (distance " + float_text(result.handle_hit.distance) +
                                   " pixels > tolerance " + float_text(result.handle_hit.tolerance_pixels) + " pixels)")
                                : std::string("- there was not a single candidate")) +
            ". What grab requires is that the mouse really grabbed that handle (the tolerance and the handle length are both printed in the dump).");
    }
    const GizmoOpResult moved = move(op.x1, op.y1);
    if (!moved.ok)
        return fail(moved.error);
    const GizmoOpResult released = release();
    disarm_grab();
    GizmoOpResult combined = combine_drag_results(result, released, index);
    combined.kind = "grab";
    combined.px = op.x0;
    combined.py = op.y0;
    combined.px2 = op.x1;
    combined.py2 = op.y1;
    return combined;
}

GizmoUploadEvidence upload_evidence_of(const ViewportScene &scene) {
    GizmoUploadEvidence evidence;
    evidence.attempted = true;
    evidence.ok = scene.ok;
    evidence.error = scene.error;
    evidence.frame = scene.frame;
    evidence.instances = scene.instances.size();
    evidence.digest = viewport_scene_digest(scene);
    evidence.vertex_bytes = scene.vertex_bytes;
    evidence.index_bytes = scene.index_bytes;
    evidence.camera_matrix_sha256 = scene.camera_matrix_sha256;
    if (!scene.instances.empty()) {
        const ViewportInstanceData &first = scene.instances.front();
        evidence.instance0_vertex_sha256 = viewport_instance_vertex_sha256(first);
        evidence.instance0_index_sha256 = viewport_instance_index_sha256(first);
        evidence.instance0_vertex_count = first.vertex_count;
        evidence.instance0_index_count = first.indices.size();
        evidence.instance0_transform = instance_transform_text(first.transform);
    }
    return evidence;
}

GizmoOpResult combine_drag_results(const GizmoOpResult &press, const GizmoOpResult &released, int index) {
    GizmoOpResult combined = released;
    combined.index = index;
    combined.kind = "drag";
    combined.picked = press.picked;
    combined.candidates = press.candidates;
    combined.hits = press.hits;
    combined.pick_detail = press.pick_detail;
    combined.ray = press.ray;
    combined.pivot = press.pivot;
    combined.basis = press.basis;
    combined.view_forward = press.view_forward;
    combined.start_transform = press.start_transform;
    combined.snap = press.snap;
    combined.handle_hit = press.handle_hit;
    //   松手那一拍不再读"笔之前"那一份画面：它由按下那一下交过来（一次手势一份，不每拍一份）。
    if (!combined.upload_before.attempted) {
        combined.upload_before = press.upload_before;
        combined.upload_changed =
            (combined.upload_before.ok && combined.upload_after.ok && !combined.upload_before.digest.empty() &&
             combined.upload_before.digest != combined.upload_after.digest);
    }
    if (combined.bone < 0) {
        combined.bone = press.bone;
        combined.bone_name = press.bone_name;
        combined.source = press.source;
        combined.t = press.t;
    }
    return combined;
}

}
}
