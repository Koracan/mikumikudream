#include "session/gizmo_session.h"

#include "session/view_write.h"
#include "core/env.h"

#include "eval/ik_apply.h"
#include "eval/ik_pose.h"
#include "eval/ik_takeover.h"
#include "eval/motion_edit.h"
#include "eval/motion_sampler.h"
#include "eval/pose_components.h"
#include "session/digest_sources.h"
#include "session/viewport_scene.h"
#include "io/json_writer.h"
#include "operators/registry.h"
#include "report/digest.h"

#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <cstring>

#include "session/gizmo_session_internal.h"

namespace mmdm {
namespace session {

using namespace mmdm::session::gizmo_session_detail;

GizmoOpResult GizmoSession::press(GizmoGesture &gesture, float px, float py, ViewportSite site, SelectMode mode) {
    renew_the_gesture(gesture);
    gesture.site = site;
    GizmoOpResult result = prepare_result(gesture, gesture.drag_armed ? "press" : "pick", -1);
    result.px = px;
    result.py = py;
    std::string error;
    if (!ensure_frame(gesture, &error)) {
        result.error = error;
        return result;
    }
    Ray ray;
    if (!pixel_ray(gesture, px, py, &ray, &error)) {
        result.error = error;
        return result;
    }

    result.ray = ray;
    const CameraParameters camera = camera_view(gesture).camera;
    //   相机图形那个圆点先判：它画不画与它点不点得中读的是同一处（视口不是你正看着的那一台相机）。
    const Vec3 scene_look_at =
        timeline().scene_camera_only(static_cast<FrameIndex>(the_frame_of(gesture))).camera.look_at;
    const CameraGazePick gaze =
        pick_the_camera_gaze(camera, scene_look_at, gesture.site.width, gesture.site.height, px, py);
    const bool gizmo_drawn =
        the_camera_gizmo_is_drawn(timeline().editor_camera(), timeline().the_view_is_attached(), the_overlay_is_on());
    result.gaze_centre = gaze.centre;
    result.gaze_radius = gaze.radius;
    result.gaze_inside = gaze.inside && gizmo_drawn;
    if (result.gaze_inside) {
        if (gesture.drag_armed) {
            timeline().take_the_view(
                write_the_selection(timeline().view(), the_selection_after_a_camera_click(selection(), mode)));
            if (!begin_camera_drag(gesture, gesture.drag_spec, ray, &result))
                return result;
            result.ok = true;
            result.picked = true;
            result.picked_camera = true;
            result.pixel_distance = gaze.pixel_distance;
            result.marker_reach = gaze.radius;
            return result;
        }
        timeline().take_the_view(
            write_the_selection(timeline().view(), the_selection_after_a_camera_click(selection(), mode)));
        result.ok = true;
        result.picked = true;
        result.picked_camera = true;
        result.source = "camera-gaze";
        result.pixel_distance = gaze.pixel_distance;
        result.marker_reach = gaze.radius;
        return result;
    }
    if (timeline().models() == 0) {
        //   场景里一份模型都没有：视口里没有可点的标记，于是这一下落在空白处（相机那个圆点已经在上头判过了）。
        if (mode != SelectMode::Add) {
            timeline().take_the_view(
                write_the_selection(timeline().view(), the_selection_without_its_marks(selection())));
        }
        result.ok = true;
        return result;
    }
    const GizmoModel model = the_model();
    const ModelEvaluation *eval = the_model_pose(timeline().evaluator().results());
    if (model.asset == nullptr || eval == nullptr) {
        result.error = model_out_of_range_text();
        return result;
    }
    const PickResult pick = pick_bone(model_index(), *model.asset, model.value->motion(), *eval, camera,
                                      gesture.site.width, gesture.site.height, px, py,
                                      static_cast<FrameIndex>(the_frame_of(gesture)), timeline().gesture_override());
    result.candidates = pick.pickable_count;
    result.hits = pick.hit_count;
    result.pick_detail = pick.candidates;
    result.picked = pick.decision.hit;
    result.bone = pick.decision.bone;
    result.bone_name = pick.decision.name;
    result.controller = pick.decision.controller;
    result.picked_controller = !pick.decision.controller.empty();
    result.source = pick.decision.source;
    result.t = pick.decision.t;
    result.pixel_distance = pick.decision.pixel_distance;
    result.marker_reach = pick.decision.marker_reach;
    if (!pick.error.empty()) {
        result.error = pick.error;
        return result;
    }
    if (pick.decision.hit && !pick.decision.controller.empty()) {
        timeline().take_the_view(write_the_selection(
            timeline().view(), the_selection_after_a_controller_click(selection(), pick.decision.controller, mode)));
    } else if (pick.decision.hit) {
        timeline().take_the_view(write_the_selection(
            timeline().view(), the_selection_after_a_bone_click(selection(), pick.decision.bone, mode)));
    } else if (mode != SelectMode::Add) {
        //   点空白取消选择；Ctrl 那一次按空什么都不改（凑到一半按丢了不该把整组丢掉）。
        timeline().take_the_view(write_the_selection(timeline().view(), the_selection_without_its_marks(selection())));
    }
    result.ok = true;
    if (!gesture.drag_armed)
        return result;

    if (selection().empty()) {
        result.ok = false;
        result.error = "[FAIL] gizmo: pixel (" + float_text(px) + ", " + float_text(py) + ") has no pickable bone (" +
                       std::to_string(pick.pickable_count) + " candidates, " + std::to_string(pick.hit_count) +
                       " hits): a drag must pick the skeleton bone (or a controller) first.";
        return result;
    }

    if (!selection().bones.empty()) {
        if (!begin_drag(gesture, gesture.drag_spec, ray, &result)) {
            result.ok = false;
            return result;
        }
    } else if (!begin_controller_drag(gesture, gesture.drag_spec, ray, &result)) {
        result.ok = false;
        return result;
    }
    result.ok = true;
    return result;
}

bool GizmoSession::the_gesture_may_begin(GizmoOpResult &result) {
    if (!playback_runs_ || !playback_runs_())
        return true;
    result.ok = false;
    result.error =
        "[FAIL] gizmo: the PLAYBACK is RUNNING - a gesture writes the pose of the frame it was started on, and the"
        " playback has walked the frame away from under it, so it cannot start (stop the playback first); nothing was"
        " grabbed and no candidate pose is held";
    return false;
}

bool GizmoSession::begin_drag(GizmoGesture &gesture, const GizmoDragSpec &spec, const Ray &ray, GizmoOpResult *result) {
    if (result == nullptr)
        return false;
    if (!the_gesture_may_begin(*result))
        return false;
    gesture.drags_the_camera = false;
    if (selection().bones.empty()) {
        result->error = "[FAIL] gizmo: no bone is selected at begin_drag (the state machine is out of step)";
        return false;
    }
    if (timeline().models() == 0) {
        result->error = "[FAIL] gizmo: the session has no model instance";
        return false;
    }
    const std::vector<ModelEvaluation> &edit_poses = edit_pose_pass(timeline());
    const GizmoModel model = the_model();
    const ModelEvaluation *evaluated = the_model_pose(edit_poses);
    if (model.asset == nullptr || evaluated == nullptr) {
        result->error = model_out_of_range_text();
        return false;
    }
    const ModelEvaluation &eval = *evaluated;
    const int selected = selection().main_bone();
    const DeformSkeleton &skeleton = model.asset->skeleton;
    const bool the_gesture_rotates = gizmo_handle_is_rotate(spec.handle);
    gesture.drag_spec = spec;
    gesture.drag_bones.clear();
    gesture.drag_main = 0;
    result->skipped.clear();
    const BonePose &pose = eval.bones[static_cast<std::size_t>(selected)];
    const Bone &selected_bone = skeleton.bones[static_cast<std::size_t>(selected)];

    //   这一次手势的轴与它落点的几何先定下来：旋转手势绕哪一根轴由手柄 / 换轴键说，没点名时由选中的那一根骨
    //   自己写下的固定轴说（它没有写下固定轴时还是原来那一根）。"这根骨让不让绕"读的就是这一根，与拖拽同一处。
    gesture.drag_request = GizmoDragRequest{};
    gesture.drag_request.handle = spec.handle;
    gesture.drag_request.space = spec.space;
    gesture.drag_request.constraint = spec.constraint;
    gesture.drag_request.snap = spec.snap;
    gesture.drag_request.pivot = world_translation(pose.world);
    gesture.drag_request.start = GizmoTransform{key_space_translation(pose), key_space_rotation(pose)};
    gesture.drag_request.start_ray = ray;
    gesture.drag_request.view_forward = camera_forward(camera_view(gesture).camera, viewport_aspect(gesture));
    if (spec.space == GizmoSpace::Local) {
        if (selected_bone.parent >= 0 && static_cast<std::size_t>(selected_bone.parent) < eval.bones.size()) {
            gesture.drag_request.basis =
                quat_normalize(quat_from_mat4(eval.bones[static_cast<std::size_t>(selected_bone.parent)].world));
        }
    }
    if (the_gesture_rotates) {
        bool named = false;
        gizmo_rotation_axis(gesture.drag_request, &named);
        const Vec3 fixed_axis = the_fixed_axis_of(selected_bone);
        if (!named && length(fixed_axis) > 0.0f)
            gesture.drag_request.turn_around = gizmo_world_axis(fixed_axis, parent_world_rotation(selected));
    }
    const Vec3 gesture_axis = the_gesture_rotates ? gizmo_rotation_axis(gesture.drag_request) : Vec3{};

    //   一次拖拽对选中的全部骨生效：每根骨在按下那一刻记下它自己的键空间起点与父骨世界旋转
    //   （父骨那一格整条手势不变，与一根骨的拖拽同一个口径）。骨自己说这一门手势对它不成立的那几根
    //   不在这组里：它们的姿态就是它们自己的键，留下不写不会有第二个来源。
    for (BoneIndex bone : selection().bones) {
        if (bone < 0 || static_cast<std::size_t>(bone) >= eval.bones.size() ||
            static_cast<std::size_t>(bone) >= skeleton.bones.size()) {
            continue;
        }
        const Bone &one = skeleton.bones[static_cast<std::size_t>(bone)];
        const Quat parent_world = parent_world_rotation(bone);
        const GestureScope scope =
            the_gesture_scope_of(one, the_gesture_rotates, gizmo_key_axis(gesture_axis, parent_world));
        if (scope != GestureScope::Applies) {
            GizmoSkippedBone skipped;
            skipped.name = one.name;
            skipped.why = scope;
            skipped.own_axis = gizmo_world_axis(the_fixed_axis_of(one), parent_world);
            result->skipped.push_back(std::move(skipped));
            continue;
        }
        GizmoDragBone entry;
        entry.bone = bone;
        const BonePose &bone_pose = eval.bones[static_cast<std::size_t>(bone)];
        entry.key_space = GizmoTransform{key_space_translation(bone_pose), key_space_rotation(bone_pose)};
        entry.parent_world = parent_world;
        if (bone == selected)
            gesture.drag_main = gesture.drag_bones.size();
        gesture.drag_bones.push_back(entry);
    }
    result->skipped_why = gesture_skipped_text(the_gesture_rotates, result->skipped, gesture_axis);
    if (gesture.drag_bones.empty()) {
        result->error =
            !result->skipped.empty()
                ? "[FAIL] " + gesture_scope_refusal_text(the_gesture_rotates, result->skipped_why)
                : "[FAIL] gizmo: not one of the selected bones is in the evaluated pose (the selection and the"
                  " skeleton disagree: the state machine is out of step)";
        return false;
    }
    if (!result->skipped.empty())
        note(gesture_scope_note_text(the_gesture_rotates, result->skipped.size(), result->skipped_why,
                                     gesture.drag_bones.size()));
    gesture.drag_start = gesture.drag_bones[gesture.drag_main].key_space;
    gesture.candidate_seed_bone = selected;
    gesture.candidate_seed_pose_sha256 =
        pose_digest_at(the_frame_of(gesture), selected, &gesture.candidate_seed_bone_world);
    //   键空间那一份换算的另一个输入：按下那一刻父骨的世界旋转（整条手势不变）。
    gesture.drag_parent_world = gesture.drag_bones[gesture.drag_main].parent_world;
    gesture.transform = gesture.drag_start;
    gesture.group.clear();

    //   这一次手势开始之前的那一份画面：一次手势只读一次（它在按下这一刻，不在松手那一拍里）。
    gesture.drags_a_controller = false;
    gesture.drag_controller = GizmoDragController{};
    capture_upload_before(gesture, *result);
    gesture.dragging = true;
    result->pivot = gesture.drag_request.pivot;
    result->basis = gesture.drag_request.basis;
    result->view_forward = gesture.drag_request.view_forward;
    result->start_transform = gesture.drag_start;
    result->snap = gesture.drag_request.snap;
    result->transform = gesture.transform;
    result->transform_sha256 = gizmo_transform_sha256(gesture.transform);
    result->moved_bones = gesture.drag_bones.size();
    result->axis_name =
        length(gesture.drag_request.turn_around) > 0.0f ? "fixed" : gizmo_handle_name(gesture.drag_request.handle);
    note("[INFO] gizmo: drag start bone #" + std::to_string(selected) + " '" + result->bone_name + "' handle=" +
         gizmo_handle_name(gesture.drag_request.handle) + " space=" + gizmo_space_name(gesture.drag_request.space) +
         " constraint=" + gizmo_constraint_name(gesture.drag_request.constraint) + " pivot=(" +
         vec3_values_to_text(gesture.drag_request.pivot) + ") initial transform translate=(" +
         vec3_values_to_text(gesture.drag_start.translate) + ") rotate=(" + float_text(gesture.drag_start.rotate.x) +
         ", " + float_text(gesture.drag_start.rotate.y) + ", " + float_text(gesture.drag_start.rotate.z) + ", " +
         float_text(gesture.drag_start.rotate.w) + ")");
    return true;
}

Quat GizmoSession::parent_world_rotation(int bone) {
    const std::vector<ModelEvaluation> &poses = edit_pose_pass(timeline());
    const GizmoModel model = the_model();
    const ModelEvaluation *evaluated = the_model_pose(poses);
    if (model.asset == nullptr || evaluated == nullptr || bone < 0)
        return Quat{};
    const DeformSkeleton &skeleton = model.asset->skeleton;
    if (static_cast<std::size_t>(bone) >= skeleton.bones.size() ||
        static_cast<std::size_t>(bone) >= evaluated->bones.size())
        return Quat{};
    const BoneIndex parent = skeleton.bones[static_cast<std::size_t>(bone)].parent;
    if (parent >= 0 && static_cast<std::size_t>(parent) < evaluated->bones.size())
        return quat_normalize(quat_from_mat4(evaluated->bones[static_cast<std::size_t>(parent)].world));
    //   根骨的父链就是模型实例变换：实例矩阵只有求值那一处会造，而它已经折进了这一根骨的世界矩阵，
    //   所以用"世界 ÷ 自身局部"把它读回来，不在这里再造第二份实例矩阵。
    const BonePose &pose = evaluated->bones[static_cast<std::size_t>(bone)];
    return quat_normalize(quat_mul(quat_from_mat4(pose.world), quat_conjugate(quat_from_mat4(pose.local))));
}

bool GizmoSession::hit_request(GizmoGesture &gesture, GizmoHandleMode mode, GizmoHitRequest *out, std::string *error) {
    if (gesture.site.width <= 0 || gesture.site.height <= 0) {
        *error = "[FAIL] gizmo: the pixels used for handle hitting are " + std::to_string(gesture.site.width) + "x" +
                 std::to_string(gesture.site.height) +
                 " (both width and height must be > 0) - without pixels there is no screen geometry;"
                 " the only source on the window path is the viewport widget's own width()/height(), handed in"
                 " with each gesture.";
        return false;
    }
    GizmoHitRequest request;
    const CameraViewProjection matrices = camera_view_projection(camera_view(gesture).camera, viewport_aspect(gesture));
    request.view = matrices.view;
    request.projection = matrices.projection;
    request.width = gesture.site.width;
    request.height = gesture.site.height;
    request.mode = mode;
    if (selection().empty()) {
        *error =
            "[FAIL] gizmo hit: no bone is selected yet - the origin of the handle is the world position of that bone,"
            " pick/select a bone first and only then grab a handle (without a bone there is no which-one-was-clicked)";
        return false;
    }
    if (!selection().controller.empty()) {
        //   控制器上的手柄：支点是它这一帧的世界位置，局部空间是它捕获在其中的那根父骨。
        Vec3 pivot;
        if (!controller_position(gesture, selection().controller, &pivot)) {
            *error = "[FAIL] gizmo hit: the selected controller '" + selection().controller +
                     "' has no position on this frame";
            return false;
        }
        request.pivot = pivot;
        if (gesture.grab_spec.space == GizmoSpace::Local)
            request.basis = gesture.drag_controller.parent_world;
        *out = request;
        return true;
    }
    const std::vector<ModelEvaluation> &edit_poses = edit_pose_pass(timeline());
    const GizmoModel model = the_model();
    const ModelEvaluation *evaluated = the_model_pose(edit_poses);
    if (model.asset == nullptr || evaluated == nullptr) {
        *error = model_out_of_range_text();
        return false;
    }
    const int selected = selection().main_bone();
    const DeformSkeleton &skeleton = model.asset->skeleton;
    if (static_cast<std::size_t>(selected) >= evaluated->bones.size() ||
        static_cast<std::size_t>(selected) >= skeleton.bones.size()) {
        *error = "[FAIL] gizmo hit: the selected bone index " + std::to_string(selected) + " is out of range";
        return false;
    }
    request.pivot = world_translation(evaluated->bones[static_cast<std::size_t>(selected)].world);
    if (gesture.grab_spec.space == GizmoSpace::Local) {
        const Bone &bone = skeleton.bones[static_cast<std::size_t>(selected)];
        if (bone.parent >= 0 && static_cast<std::size_t>(bone.parent) < evaluated->bones.size()) {
            request.basis =
                quat_normalize(quat_from_mat4(evaluated->bones[static_cast<std::size_t>(bone.parent)].world));
        }
    }
    *out = request;
    return true;
}

GizmoHandleGeometry GizmoSession::handle_geometry(GizmoGesture &gesture, GizmoHandleMode mode, std::string *error) {
    GizmoHitRequest request;
    std::string why;
    if (!hit_request(gesture, mode, &request, &why)) {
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

GizmoHandleHit GizmoSession::hit_test(GizmoGesture &gesture, float px, float py, GizmoHandleMode mode,
                                      ViewportSite site, std::string *error) {
    renew_the_gesture(gesture);
    gesture.site = site;
    GizmoHitRequest request;
    const auto fail = [error](GizmoHandleHit hit) {
        hit.ok = false;
        if (error != nullptr)
            *error = hit.error;
        return hit;
    };
    std::string why;
    if (!hit_request(gesture, mode, &request, &why)) {
        GizmoHandleHit hit;
        hit.error = why;
        return fail(hit);
    }
    const GizmoHandleHit hit = gizmo_hit_handle(request, px, py);
    if (!hit.ok)
        return fail(hit);
    const int selected = selection().main_bone();
    const GizmoModel model = the_model();
    const std::string bone_name = model.asset != nullptr && selected >= 0 &&
                                          static_cast<std::size_t>(selected) < model.asset->skeleton.bones.size()
                                      ? model.asset->skeleton.bones[static_cast<std::size_t>(selected)].name
                                      : std::string();
    note("[INFO] gizmo hit: mode=" + std::string(gizmo_handle_mode_name(mode)) + " pixels (" + float_text(px) + ", " +
         float_text(py) + ") bone #" + std::to_string(selected) + " '" + bone_name +
         "' pivot=" + vec3_values_to_text(request.pivot) + " -> " +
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
    return hit;
}

GizmoOpResult GizmoSession::press_grab(GizmoGesture &gesture, float px, float py, ViewportSite site) {
    renew_the_gesture(gesture);
    gesture.site = site;
    land_on_the_displayed_frame(gesture);
    GizmoOpResult result = prepare_result(gesture, "press", -1);
    result.px = px;
    result.py = py;
    std::string error;
    if (!ensure_frame(gesture, &error)) {
        result.error = error;
        return result;
    }
    Ray ray;
    if (!pixel_ray(gesture, px, py, &ray, &error)) {
        result.error = error;
        return result;
    }
    result.ray = ray;
    if (!selection().empty()) {
        const GizmoHandleHit hit = hit_test(gesture, px, py, gesture.grab_mode, gesture.site, &error);
        result.handle_hit = hit;
        if (!hit.ok || !hit.error.empty()) {
            result.error = hit.ok ? hit.error : (hit.error.empty() ? error : hit.error);
            return result;
        }
        if (hit.hit) {
            GizmoDragSpec spec = gesture.grab_spec;
            spec.handle = hit.handle;
            if (!selection().controller.empty()) {
                result.controller = selection().controller;
                if (!begin_controller_drag(gesture, spec, ray, &result))
                    return result;
                result.ok = true;
                return result;
            }
            const int selected = selection().main_bone();
            result.bone = selected;
            const GizmoModel model = the_model();
            if (model.asset != nullptr && static_cast<std::size_t>(selected) < model.asset->skeleton.bones.size())
                result.bone_name = model.asset->skeleton.bones[static_cast<std::size_t>(selected)].name;
            if (!begin_drag(gesture, spec, ray, &result))
                return result;
            result.ok = true;
            return result;
        }
    }
    disarm_drag(gesture);
    GizmoOpResult picked = press(gesture, px, py, gesture.site);
    picked.kind = "press";
    picked.handle_hit = result.handle_hit;
    return picked;
}

GizmoOpResult GizmoSession::press_pointer(GizmoGesture &gesture, float px, float py, ViewportSite site,
                                          SelectMode mode) {
    renew_the_gesture(gesture);
    gesture.site = site;
    land_on_the_displayed_frame(gesture);
    if (gesture.drag_armed) // 调用者已经点名了这次拖拽（探针的 drag op、脚本那一路）：照它说的拖
        return press(gesture, px, py, gesture.site, mode);
    if (!selection().empty()) {
        std::string why;
        const GizmoHandleHit hit = hit_test(gesture, px, py, gesture.grab_mode, gesture.site, &why);
        if (hit.ok && hit.hit) {
            GizmoDragSpec spec = gesture.grab_spec;
            spec.handle = hit.handle;
            set_grab_spec(gesture, spec, gesture.grab_mode);
            GizmoOpResult grabbed = press_grab(gesture, px, py, gesture.site);
            disarm_grab(gesture);
            return grabbed;
        }
    }
    disarm_grab(gesture);
    GizmoOpResult picked = press(gesture, px, py, gesture.site, mode);
    picked.kind = "press";
    return picked;
}

GizmoOpResult GizmoSession::begin_modal(GizmoGesture &gesture, GizmoHandleMode mode, const GizmoDragSpec &spec,
                                        float px, float py, ViewportSite site) {
    renew_the_gesture(gesture);
    gesture.site = site;
    land_on_the_displayed_frame(gesture);
    GizmoOpResult result = prepare_result(gesture, "grab", -1);
    result.px = px;
    result.py = py;
    result.handle = gizmo_handle_mode_name(mode);
    std::string error;
    if (!ensure_frame(gesture, &error)) {
        result.error = error;
        return result;
    }
    Ray ray;
    if (!pixel_ray(gesture, px, py, &ray, &error)) {
        result.error = error;
        return result;
    }
    result.ray = ray;
    if (selection().empty()) {
        result.error =
            "[FAIL] gizmo: no bone is selected yet - a grab writes the pose of the bone that is selected (click one"
            " first; the handles are drawn over it)";
        return result;
    }
    if (selection().on_the_scene_camera && selection().bones.empty() && selection().controller.empty()) {
        if (!begin_camera_drag(gesture, spec, ray, &result))
            return result;
        result.ok = true;
        return result;
    }
    if (!selection().controller.empty()) {
        result.controller = selection().controller;
        if (!begin_controller_drag(gesture, spec, ray, &result))
            return result;
        result.ok = true;
        return result;
    }
    result.bone = selection().main_bone();
    const GizmoModel model = the_model();
    if (model.asset != nullptr) {
        if (result.bone >= 0 && static_cast<std::size_t>(result.bone) < model.asset->skeleton.bones.size())
            result.bone_name = model.asset->skeleton.bones[static_cast<std::size_t>(result.bone)].name;
    }
    if (!begin_drag(gesture, spec, ray, &result))
        return result;
    result.ok = true;
    return result;
}

GizmoOpResult GizmoSession::cancel_drag(GizmoGesture &gesture) {
    renew_the_gesture(gesture);
    GizmoOpResult result = prepare_result(gesture, "cancel", -1);
    result.bone = selected_bone();
    result.bone_name = selected_bone_name();
    if (!gesture.dragging && !timeline().has_gesture_override()) {
        result.error =
            "[FAIL] gizmo: no drag is in progress and no candidate pose is held - there is nothing to cancel";
        return result;
    }
    forget_the_gesture(gesture);
    result.controller = selection().controller;
    //   取消丢掉候选姿态（拖拽还在也好、松手之后还握着也好）：画面回到编辑数据的那一份。
    timeline().clear_gesture_override();
    result.ok = true;
    note("[INFO] gizmo: the candidate pose was dropped - nothing was written, the pose is the one the keys put there");
    //   这一拍再装配一次：判据读的就是这一份"丢掉之后"的画面（它该与拖之前那一份逐字节相同）。
    fill_range_after_edit(gesture, result);
    return result;
}

GizmoOpResult GizmoSession::move(GizmoGesture &gesture, float px, float py, ViewportSite site) {
    renew_the_gesture(gesture);
    gesture.site = site;
    GizmoOpResult result = prepare_result(gesture, "move", -1);
    result.px2 = px;
    result.py2 = py;
    if (!gesture.dragging) {
        result.error =
            "[FAIL] gizmo: no drag is in progress - a handle must be pressed before a move (the state machine of GizmoSession)";
        return result;
    }
    const int live = timeline().display_frame();
    if (the_frame_change_took_the_gesture(gesture, live)) {
        //   用户自己点了另一帧：那一条手势到此为止（覆盖已经被会话收走），指针还按着也不该把它落到另一帧上。
        gesture.dragging = false;
        result.ok = false;
        result.error = "[FAIL] gizmo: this drag was cancelled by a frame change (the session stands at frame " +
                       std::to_string(live) + ", the drag stood on frame " + std::to_string(the_frame_of(gesture)) +
                       "): a candidate pose belongs to the frame it was on; NOTHING was written";
        return result;
    }
    //   覆盖还在、而游标被节拍走了一格：拖动跟着那一格走（它就是在这一帧上拖的），这一条手势不丢。
    land_on_the_displayed_frame(gesture);
    Ray ray;
    std::string error;
    if (!pixel_ray(gesture, px, py, &ray, &error)) {
        result.error = error;
        return result;
    }
    const GizmoDragOutcome outcome = gizmo_drag(gesture.drag_request, ray);
    if (!outcome.ok) {
        result.error = outcome.error;
        return result;
    }
    if (gesture.drags_the_camera) {
        the_camera_drag_moved(gesture, outcome, result);
        return result;
    }
    if (gesture.drags_a_controller) {
        the_controller_drag_moved(gesture, outcome, result);
        return result;
    }
    //   世界空间的那一个增量在这里换成键空间的数，每根骨各按自己的父骨换算、只做一次，且都在候选姿态之前：
    //   候选姿态里装的是键空间的数（求值把它按在动画通道上），所以拖动期间画面跟的就是换算之后的姿态。
    gesture.group.clear();
    bool snapped_any = outcome.snapped;
    GizmoTransform main_transform;
    for (std::size_t i = 0; i < gesture.drag_bones.size(); i++) {
        const GizmoKeySpace key_space = key_space_of(outcome, gesture.drag_bones[i]);
        snapped_any = snapped_any || key_space.snapped;
        if (i == gesture.drag_main)
            main_transform = key_space.transform;
        GizmoBoneKey entry;
        entry.bone = static_cast<int>(gesture.drag_bones[i].bone);
        const GizmoModel model = the_model();
        if (model.asset != nullptr && entry.bone >= 0 &&
            static_cast<std::size_t>(entry.bone) < model.asset->skeleton.bones.size())
            entry.bone_name = model.asset->skeleton.bones[static_cast<std::size_t>(entry.bone)].name;
        entry.transform = key_space.transform;
        gesture.group.push_back(entry);
    }
    gesture.transform = main_transform;
    result.ok = true;
    gesture.move_amount = outcome.amount;
    gesture.move_snapped = snapped_any;
    gesture.move_axis_name = outcome.axis_name;
    gesture.move_axis_vector = outcome.axis;
    result.axis_vector = outcome.axis;
    result.transform = gesture.transform;
    result.transform_sha256 = gizmo_transform_sha256(gesture.transform);
    result.axis_name = outcome.axis_name;
    result.amount = outcome.amount;
    result.snapped = gesture.move_snapped;
    result.moved_bones = gesture.group.size();
    result.group = gesture.group;
    result.constraint = gizmo_constraint_name(outcome.used_constraint);
    //   一次移动 = 一个显示帧 = 一拍：候选姿态进求值，再算这一帧。不写键、不落撤销项、不算摘要、不重放。
    if (!hold_the_candidate_pose(gesture, result))
        return result;
    std::string beat_problem;
    if (!timeline().beat_the_gesture(static_cast<FrameIndex>(the_frame_of(gesture)), &beat_problem)) {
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

bool GizmoSession::the_frame_change_took_the_gesture(const GizmoGesture &gesture, int live) const {
    return live >= 0 && live != the_frame_of(gesture) && !timeline().has_gesture_override();
}

bool GizmoSession::hold_the_candidate_pose(GizmoGesture &gesture, GizmoOpResult &result) {
    const bool rotates = gizmo_handle_is_rotate(gesture.drag_spec.handle);
    if (gesture.drags_a_controller)
        return hold_the_controller_candidate(gesture);
    if (selection().bones.empty()) {
        result.ok = false;
        result.error =
            "[FAIL] gizmo: this drag frame has no bone selected - a candidate pose belongs to the selected group";
        return false;
    }
    GestureOverride candidate =
        GestureOverride{}.placed_on(static_cast<FrameIndex>(the_frame_of(gesture)), selection().model_identity);
    for (const GizmoBoneKey &one : gesture.group) {
        GestureOverrideBone entry;
        entry.bone = static_cast<BoneIndex>(one.bone);
        entry.has_translation = !rotates;
        entry.translation = one.transform.translate;
        entry.has_rotation = rotates;
        entry.rotation = one.transform.rotate;
        candidate.put(entry);
    }
    timeline().set_gesture_override(candidate);
    return true;
}

GizmoKeySpace GizmoSession::key_space_of(const GizmoDragOutcome &outcome, const GizmoDragBone &bone) const {
    return gizmo_key_space(bone.key_space, outcome, bone.parent_world);
}

bool GizmoSession::the_pose_is_physics_driven(int bone) const {
    const GizmoModel model = the_model();
    if (model.asset == nullptr || bone < 0)
        return false;
    const PoseSet &poses = timeline().poses();
    if (model_index() >= poses.size())
        return false;
    const PoseChannel &channel = poses.at(model_index());
    if (!channel.aligned(model.asset->skeleton.bones.size()))
        return false;
    return static_cast<std::size_t>(bone) < channel.bones.size() && channel.bones[bone].physics_driven;
}

void GizmoSession::refuse_the_write(GizmoOpResult &result, const std::string &why) {
    result.ok = false;
    result.error = "[FAIL] " + why;
    note("[WARN] gizmo: " + why);
}

GizmoOpResult GizmoSession::release(GizmoGesture &gesture, ViewportSite site) {
    renew_the_gesture(gesture);
    gesture.site = site;
    GizmoOpResult result = prepare_result(gesture, "release", -1);
    if (!gesture.dragging) {
        result.error = "[FAIL] gizmo: no drag is in progress - a press is required before a release";
        return result;
    }
    gesture.dragging = false;
    const int live = timeline().display_frame();
    if (the_frame_change_took_the_gesture(gesture, live)) {
        //   用户自己点了另一帧、而指针还没抬：候选姿态已经在会话那一处被收走，这一次松手什么都不留、也不写。
        result.error = "[FAIL] gizmo: this drag was cancelled by a frame change (the session stands at frame " +
                       std::to_string(live) + ", the drag stood on frame " + std::to_string(the_frame_of(gesture)) +
                       "): a candidate pose belongs to the frame it was on, so this drag leaves none;"
                       " NOTHING was written";
        return result;
    }
    //   松手只结束这一次拖拽：候选姿态留在会话里（求值照旧读它，画面就停在它上面），写键的是回车那一下。
    land_on_the_displayed_frame(gesture);
    result.transform = gesture.transform;
    result.transform_sha256 = gizmo_transform_sha256(gesture.transform);
    result.moved_bones = gesture.group.size();
    result.group = gesture.group;
    result.bone = selected_bone();
    result.bone_name = selected_bone_name();
    result.controller = selection().controller;
    if (!selection().controller.empty())
        result.bone_name = selection().controller;
    result.frame = the_frame_of(gesture);
    result.amount = gesture.move_amount;
    result.snapped = gesture.move_snapped;
    result.axis_name = gesture.move_axis_name;
    result.axis_vector = gesture.move_axis_vector;
    result.constraint = gizmo_constraint_name(gesture.drag_spec.constraint);
    result.ok = true;
    const std::string what = gesture.drags_the_camera ? std::string("the scene camera (look_at=(") +
                                                            vec3_values_to_text(result.camera.look_at) + ") angle=(" +
                                                            vec3_values_to_text(result.camera.angle) + "))"
                                                      : (std::to_string(gesture.group.size()) + " bone(s), main #" +
                                                         std::to_string(result.bone) + " '" + result.bone_name + "'");
    if (gesture.drags_the_camera)
        result.moved_camera = true;
    note("[INFO] gizmo: drag end " + what + " transform_sha256=" + result.transform_sha256 +
         "; nothing was written: the candidate framing is held (Return writes what the drag holds into a key, Esc"
         " drops it)");
    //   松手是这条手势的收尾：这一帧照旧装配一次（拖动帧那几拍留下的是只跑了物理的那一份结果，它不带
    //   蒙皮顶点，而拾取读的就是它）；不写键，所以不重算区间。
    fill_range_after_edit(gesture, result);
    return result;
}

GizmoOpResult GizmoSession::run_op(GizmoGesture &gesture, const GizmoOp &op, int index, ViewportSite site) {
    renew_the_gesture(gesture);
    gesture.site = site;
    GizmoOpResult result = run_op_inner(gesture, op, index);
    fill_stack_fields(result);
    fill_ik_fields(gesture, result);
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

GizmoOpResult GizmoSession::run_op_inner(GizmoGesture &gesture, const GizmoOp &op, int index) {
    if (op.kind == GizmoOp::Kind::Undo || op.kind == GizmoOp::Kind::Redo)
        return run_undo_op(gesture, op, index);
    if (op.kind == GizmoOp::Kind::Pick) {
        disarm_drag(gesture);
        GizmoOpResult result = press(gesture, op.px, op.py, gesture.site);
        result.index = index;
        result.kind = "pick";
        return result;
    }
    if (op.kind == GizmoOp::Kind::SelectBone) {
        GizmoOpResult result = prepare_result(gesture, "select_bone", index);
        const std::size_t model = op.model >= 0 ? static_cast<std::size_t>(op.model) : model_index();
        const ModelAsset *named = timeline().asset_of(model);
        if (named == nullptr) {
            result.error = "[FAIL] gizmo: the model index of select " + std::to_string(model) +
                           " is out of range: the session has " + std::to_string(timeline().models()) +
                           " model instance(s)";
            return result;
        }
        const DeformSkeleton &skeleton = named->skeleton;
        if (static_cast<std::size_t>(op.bone) >= skeleton.bones.size()) {
            result.error = "[FAIL] gizmo: the bone index of select " + std::to_string(op.bone) +
                           " is out of range (model " + std::to_string(model) + " has " +
                           std::to_string(skeleton.bones.size()) + " bones)";
            return result;
        }
        const std::size_t was = model_index();
        const int identity = timeline().edit().model_at(model)->model_identity();
        //   换模型就是换选择（骨只在一份模型里有名字）；同一个模型上再选一根只是把它并进那一组。
        const Selection standing =
            selection().model_identity == identity ? selection() : the_selection_on_the_model(selection(), identity);
        const Selection landing =
            the_selection_after_a_bone_click(standing, static_cast<BoneIndex>(op.bone), op.select_mode);
        timeline().take_the_view(write_the_selection(timeline().view(), landing));
        if (was != model) {
            //   当前模型换了一份：时间轴那几格派生量跟着它重算（动作末尾、真实最大键帧、游标落在新的 live range 里）。
            //   图不在这里装：文档里没有图时，读图的那几处按需从这一份模型派生。
            timeline().follow_the_current_model(model);
        }
        result.ok = true;
        result.bone = selection().main_bone();
        result.bone_name = skeleton.bones[static_cast<std::size_t>(op.bone)].name;
        return result;
    }
    if (op.kind == GizmoOp::Kind::Cancel) {
        GizmoOpResult result = cancel_drag(gesture);
        result.index = index;
        result.kind = "cancel";
        return result;
    }
    if (op.kind == GizmoOp::Kind::Controllers)
        return run_controllers_op(gesture, op, index);
    if (op.kind == GizmoOp::Kind::Scrub)
        return run_scrub_op(gesture, op, index);
    if (op.kind == GizmoOp::Kind::SetKey || op.kind == GizmoOp::Kind::DeleteKey) {
        return run_edit_op(gesture, op, index);
    }
    if (op.kind == GizmoOp::Kind::Hit)
        return run_hit_op(gesture, op, index);
    if (op.kind == GizmoOp::Kind::Grab)
        return run_grab_op(gesture, op, index);
    if (op.kind == GizmoOp::Kind::KeyPose)
        return run_keypose_op(gesture, op, index);
    GizmoDragSpec spec;
    spec.handle = op.handle;
    spec.space = op.space;
    spec.constraint = op.constraint;
    spec.snap = op.snap;
    set_drag_spec(gesture, spec);
    GizmoOpResult result = press(gesture, op.x0, op.y0, gesture.site);
    result.index = index;
    result.kind = "drag";
    if (!result.ok) {
        disarm_drag(gesture);
        return result;
    }
    const GizmoOpResult moved = move(gesture, op.x1, op.y1, gesture.site);
    if (!moved.ok) {
        gesture.dragging = false;
        disarm_drag(gesture);
        GizmoOpResult failed = result;
        failed.ok = false;
        failed.error = moved.error;
        failed.px2 = op.x1;
        failed.py2 = op.y1;
        return failed;
    }
    const GizmoOpResult released = release(gesture, gesture.site);
    disarm_drag(gesture);
    GizmoOpResult combined = combine_drag_results(result, released, index);
    combined.px = op.x0;
    combined.py = op.y0;
    combined.px2 = op.x1;
    combined.py2 = op.y1;
    return combined;
}

GizmoOpResult GizmoSession::run_scrub_op(GizmoGesture &gesture, const GizmoOp &op, int index) {
    GizmoOpResult result = prepare_result(gesture, "scrub", index);
    result.frame = op.edit_frame;
    std::string error;
    if (!evaluate_at(gesture, op.edit_frame, &error)) {
        result.error = error;
        return result;
    }
    const TimelineFrameSample &sample =
        timeline().go_to(static_cast<FrameIndex>(op.edit_frame), timeline().the_start_point_of_the_preview());
    result.pose_after_sha256 = sample.frames.pose_sha256;
    result.max_frame_before = static_cast<int>(timeline().motion_end(model_index()));
    result.timeline_end_before = static_cast<int>(timeline().timeline_end());
    result.max_frame_after = result.max_frame_before;
    result.timeline_end_after = result.timeline_end_before;
    result.ok = true;
    note("[INFO] gizmo: scrubbed to frame " + std::to_string(op.edit_frame) + ", pose_sha256=" +
         result.pose_after_sha256 + " (motion end frame " + std::to_string(timeline().motion_end(model_index())) +
         ", timeline end frame " + std::to_string(timeline().timeline_end()) + ")");
    return result;
}

GizmoOpResult GizmoSession::run_undo_op(GizmoGesture &gesture, const GizmoOp &op, int index) {
    const bool redo = (op.kind == GizmoOp::Kind::Redo);
    GizmoOpResult result = prepare_result(gesture, redo ? "redo" : "undo", index);
    const EditStack &stack = timeline().undo_stack();
    const UndoEntry *entry = redo ? stack.entry_below() : stack.entry_above();
    int target_frame = the_frame_of(gesture);
    UndoSubject subject;
    if (entry != nullptr) {
        subject = undo_subject(*entry);
        if (subject.present)
            target_frame = static_cast<int>(subject.frame);
    }
    result.frame = target_frame;
    std::string error;
    if (!evaluate_at(gesture, target_frame, &error)) {
        note(
            "[INFO] gizmo: " + std::string(redo ? "redo" : "undo") + " cannot be read before undoing: frame " +
            std::to_string(target_frame) + " (" + error +
            ") - the pose copy from before the undo is left empty (that is exactly what this step repairs), it is read after the undo");
    } else {
        const ModelAsset *held = timeline().asset_of(subject.model);
        if (subject.present && !subject.bone.empty() && held != nullptr) {
            const BoneIndex bone = held->skeleton.find(subject.bone);
            result.bone = static_cast<int>(bone);
            result.bone_name = subject.bone;
            if (bone >= 0) {
                result.pose_before_sha256 = pose_digest_at(target_frame, result.bone, &result.bone_world_before);
            }
        }
        capture_upload_before(gesture, result);
    }

    //   撤销清空候选姿态：候选说的是"将要写进去的那一份"，编辑数据一被撤回去，它就不再是那一份了。
    timeline().clear_gesture_override();
    forget_the_gesture(gesture);
    const std::size_t models_before = timeline().models();
    const UndoOutcome outcome = redo ? timeline().redo(model_index()) : timeline().undo(model_index());
    const std::size_t models_after = timeline().models();
    //   这一步可能让场景里的模型数变了（撤销一次追加）：当前模型那一格跟着落到这步之后还在的那一份上。
    if (outcome.ok && (models_after != models_before || model_index() >= models_after))
        stand_on_the_model(outcome.landed_model);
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

    gesture.evaluated_frame = -1;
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
         (timeline().world_starts_over() ? "the world key moved: it is rebuilt from the start frame"
                                         : "the world key kept: only this frame is recomputed") +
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
        if (!gesture.upload_evidence)
            return;
        result.upload_after = upload_evidence(gesture, target_frame, gesture.site.width, gesture.site.height);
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

GizmoOpResult GizmoSession::run_edit_op(GizmoGesture &gesture, const GizmoOp &op, int index) {
    const bool removing = (op.kind == GizmoOp::Kind::DeleteKey);
    GizmoOpResult result = prepare_result(gesture, removing ? "delete_key" : "set_key", index);
    result.frame = op.edit_frame;
    std::string error;
    if (!evaluate_at(gesture, op.edit_frame, &error)) {
        result.error = error;
        return result;
    }
    const GizmoModel model = the_model();
    if (model.asset == nullptr) {
        result.error = model_out_of_range_text();
        return result;
    }
    const DeformSkeleton &skeleton = model.asset->skeleton;
    const BoneIndex bone = skeleton.find(op.edit_bone);
    if (bone < 0) {
        result.error = "[FAIL] gizmo: the bone named by the edit '" + op.edit_bone +
                       "' is not in the model (this model has " + std::to_string(skeleton.bones.size()) + " bones)";
        return result;
    }
    result.bone = static_cast<int>(bone);
    result.bone_name = op.edit_bone;
    timeline().take_the_view(write_the_selection(timeline().view(), the_selection_with_one_bone(selection(), bone)));

    result.pose_before_sha256 = pose_digest_at(op.edit_frame, result.bone, &result.bone_world_before);
    capture_upload_before(gesture, result);

    const TakeoverSubject subject = removing ? TakeoverSubject{} : takeover_subject_of(op.edit_bone, op.edit_frame);
    result.takeover_considered = subject.is_ik_bone;
    result.takeover_ik_off = subject.is_ik_bone && !subject.ik_on_at_frame;
    if (subject.is_ik_bone && !subject.ik_on_at_frame) {
        refuse_takeover(result, subject.ik_off_message);
        fill_range_after_edit(gesture, result);
        return result;
    }

    EditRequest edit;
    edit.model = model_index();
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

    result.edit = apply_edit_request(timeline(), edit, &timeline().carrier());
    if (result.edit.ok && subject.is_graph_chain) {
        run_takeover_for(result, subject, op.edit_frame);
    } else if (result.edit.ok && subject.is_ik_bone) {
        note("[INFO] gizmo: this key write lands on an IK BONE THE MODEL ITSELF CARRIES ('" + op.edit_bone +
             "'), but this session's graph has no such chain => only the key is written (without a graph this"
             " session does not know which chain that key drives)");
    }
    fill_range_after_edit(gesture, result);

    result.ok = result.edit.ok && (result.takeover_attempted ? result.takeover.ok : true);
    if (result.ok) {
        result.error.clear();
    } else if (result.takeover_attempted && !result.takeover.ok) {
        result.error = "[FAIL] gizmo: the controller key half did not happen:" + result.takeover.problem;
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

GizmoPoseFields GizmoSession::pose_fields(GizmoGesture &gesture, int bone, int frame, std::string *error) {
    renew_the_gesture(gesture);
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
    std::string why;
    if (!evaluate_at(gesture, frame, &why))
        return fail(why);
    const GizmoModel model = the_model();
    if (model.asset == nullptr)
        return fail(model_out_of_range_text());
    const DeformSkeleton &skeleton = model.asset->skeleton;
    if (bone < 0 || static_cast<std::size_t>(bone) >= skeleton.bones.size()) {
        return fail("[FAIL] gizmo: the bone index " + std::to_string(bone) + " is out of range (this model has " +
                    std::to_string(skeleton.bones.size()) + " bones)");
    }
    const std::vector<ModelEvaluation> &results = edit_pose_pass(timeline());
    const ModelEvaluation *evaluated = the_model_pose(results);
    if (evaluated == nullptr || static_cast<std::size_t>(bone) >= evaluated->bones.size()) {
        return fail("[FAIL] gizmo: cannot get frame " + std::to_string(frame) + "");
    }
    const BonePose &pose = evaluated->bones[static_cast<std::size_t>(bone)];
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
    if (selection().bones.empty())
        return std::string();
    const GizmoModel model = the_model();
    const int bone = selection().main_bone();
    if (model.asset == nullptr || bone < 0 || static_cast<std::size_t>(bone) >= model.asset->skeleton.bones.size()) {
        return std::string();
    }
    return model.asset->skeleton.bones[static_cast<std::size_t>(bone)].name;
}

void GizmoSession::clear_selection() {
    timeline().take_the_view(write_the_selection(timeline().view(), the_selection_cleared(selection())));
}

void GizmoSession::stand_on_the_model(std::size_t model) {
    const ModelValue *value = timeline().edit().model_at(model);
    if (value == nullptr)
        return;
    timeline().take_the_view(
        write_the_selection(timeline().view(), the_selection_on_the_model(selection(), value->model_identity())));
}

void GizmoSession::select_controller(const std::string &name, SelectMode mode) {
    if (name.empty())
        return;
    timeline().take_the_view(
        write_the_selection(timeline().view(), the_selection_after_a_controller_click(selection(), name, mode)));
}

GizmoOpResult GizmoSession::run_hit_op(GizmoGesture &gesture, const GizmoOp &op, int index) {
    GizmoOpResult result = prepare_result(gesture, "hit", index);
    result.px = op.px;
    result.py = op.py;
    result.handle = gizmo_handle_mode_name(op.mode);
    std::string error;
    if (!ensure_frame(gesture, &error)) {
        result.error = error;
        return result;
    }
    const GizmoHandleHit hit = hit_test(gesture, op.px, op.py, op.mode, gesture.site, &error);
    result.handle_hit = hit;
    if (!hit.ok || !hit.error.empty()) {
        result.error = hit.ok ? hit.error : (hit.error.empty() ? error : hit.error);
        return result;
    }
    result.bone = selected_bone();
    const GizmoModel model = the_model();
    if (result.bone >= 0 && model.asset != nullptr &&
        static_cast<std::size_t>(result.bone) < model.asset->skeleton.bones.size()) {
        result.bone_name = model.asset->skeleton.bones[static_cast<std::size_t>(result.bone)].name;
    }
    result.ok = true;
    return result;
}

GizmoOpResult GizmoSession::run_grab_op(GizmoGesture &gesture, const GizmoOp &op, int index) {
    GizmoDragSpec spec;
    spec.space = op.space;
    spec.constraint = op.constraint;
    spec.snap = op.snap;
    spec.handle = GizmoHandle::TranslateX;
    set_grab_spec(gesture, spec, op.mode);
    GizmoOpResult result = press_grab(gesture, op.x0, op.y0, gesture.site);
    result.index = index;
    result.kind = "grab";
    result.px = op.x0;
    result.py = op.y0;
    const auto fail = [&](const std::string &why) {
        disarm_grab(gesture);
        gesture.dragging = false;
        result.ok = false;
        result.error = why;
        return result;
    };
    if (!result.ok) {
        disarm_grab(gesture);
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
    const GizmoOpResult moved = move(gesture, op.x1, op.y1, gesture.site);
    if (!moved.ok)
        return fail(moved.error);
    const GizmoOpResult released = release(gesture, gesture.site);
    disarm_grab(gesture);
    GizmoOpResult combined = combine_drag_results(result, released, index);
    combined.kind = "grab";
    combined.px = op.x0;
    combined.py = op.y0;
    combined.px2 = op.x1;
    combined.py2 = op.y1;
    return combined;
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
    if (combined.controller.empty()) {
        combined.controller = press.controller;
        combined.picked_controller = press.picked_controller;
    }
    return combined;
}

}
}
