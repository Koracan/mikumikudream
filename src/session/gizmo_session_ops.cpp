#include "session/gizmo_session.h"

#include "session_next/view_write.h"
#include "core/env.h"

#include "eval/ik_apply.h"
#include "eval/ik_pose.h"
#include "eval/ik_takeover.h"
#include "eval/motion_edit.h"
#include "eval/motion_sampler.h"
#include "eval/pose_components.h"
#include "session/digest_sources.h"
#include "operators_next/viewport_scene.h"
#include "io/json_writer.h"
#include "report/digest.h"

#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <cstring>

#include "session/gizmo_session_internal.h"

namespace mmdm {
namespace session {

using namespace mmdm::session::gizmo_session_detail;

GizmoOpResult GizmoSession::press(float px, float py, ViewportSite site, values::SelectMode mode) {
    the_gesture_moves([&](GizmoGesture &gesture) { gesture.site = site; });
    GizmoOpResult result = prepare_result(the_gesture().drag_armed ? "press" : "pick", -1);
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
    const CameraParameters camera = camera_view().camera;
    //   相机图形那个圆点先判：它画不画与它点不点得中读的是同一处（视口不是你正看着的那一台相机）。
    const Vec3 scene_look_at = timeline().scene_camera_only(static_cast<FrameIndex>(the_frame_of())).camera.look_at;
    const CameraGazePick gaze =
        pick_the_camera_gaze(camera, scene_look_at, the_gesture().site.width, the_gesture().site.height, px, py);
    const bool gizmo_drawn =
        the_camera_gizmo_is_drawn(timeline().editor_camera(), timeline().the_view_is_attached(), the_overlay_is_on());
    result.gaze_centre = gaze.centre;
    result.gaze_radius = gaze.radius;
    result.gaze_inside = gaze.inside && gizmo_drawn;
    if (result.gaze_inside) {
        if (the_gesture().drag_armed) {
            timeline().take_the_view(
                write_the_selection(timeline().view(), the_selection_after_a_camera_click(selection(), mode)));
            if (!begin_camera_drag(the_gesture().drag_spec, ray, &result))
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
        if (mode != values::SelectMode::Add) {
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
                                      the_gesture().site.width, the_gesture().site.height, px, py,
                                      static_cast<FrameIndex>(the_frame_of()), timeline().gesture_override());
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
    } else if (mode != values::SelectMode::Add) {
        //   点空白取消选择；Ctrl 那一次按空什么都不改（凑到一半按丢了不该把整组丢掉）。
        timeline().take_the_view(write_the_selection(timeline().view(), the_selection_without_its_marks(selection())));
    }
    result.ok = true;
    if (!the_gesture().drag_armed)
        return result;

    if (selection().empty()) {
        result.ok = false;
        result.error = "[FAIL] gizmo: pixel (" + float_text(px) + ", " + float_text(py) + ") has no pickable bone (" +
                       std::to_string(pick.pickable_count) + " candidates, " + std::to_string(pick.hit_count) +
                       " hits): a drag must pick the skeleton bone (or a controller) first.";
        return result;
    }

    if (!selection().bones.empty()) {
        if (!begin_drag(the_gesture().drag_spec, ray, &result)) {
            result.ok = false;
            return result;
        }
    } else if (!begin_controller_drag(the_gesture().drag_spec, ray, &result)) {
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

bool GizmoSession::begin_drag(const GizmoDragSpec &spec, const Ray &ray, GizmoOpResult *result) {
    if (result == nullptr)
        return false;
    if (!the_gesture_may_begin(*result))
        return false;
    the_gesture_moves([&](GizmoGesture &gesture) { gesture.drags_the_camera = false; });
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
    const bool the_gesture_rotates = values::gizmo_handle_is_rotate(spec.handle);
    the_gesture_moves([&](GizmoGesture &gesture) {
        gesture.drag_spec = spec;
        gesture.drag_bones.clear();
        gesture.drag_main = 0;
    });
    result->skipped.clear();
    const BonePose &pose = eval.bones[static_cast<std::size_t>(selected)];
    const Bone &selected_bone = skeleton.bones[static_cast<std::size_t>(selected)];

    //   这一次手势的轴与它落点的几何先定下来：旋转手势绕哪一根轴由手柄 / 换轴键说，没点名时由选中的那一根骨
    //   自己写下的固定轴说（它没有写下固定轴时还是原来那一根）。"这根骨让不让绕"读的就是这一根，与拖拽同一处。
    the_gesture_moves([&](GizmoGesture &gesture) {
        gesture.drag_request = values::GizmoDragRequest{};
        gesture.drag_request.handle = spec.handle;
        gesture.drag_request.space = spec.space;
        gesture.drag_request.constraint = spec.constraint;
        gesture.drag_request.snap = spec.snap;
        gesture.drag_request.pivot = world_translation(pose.world);
        gesture.drag_request.start = values::GizmoTransform{key_space_translation(pose), key_space_rotation(pose)};
        gesture.drag_request.start_ray = ray;
        gesture.drag_request.view_forward = camera_forward(camera_view().camera, viewport_aspect());
    });
    if (spec.space == values::GizmoSpace::Local) {
        if (selected_bone.parent >= 0 && static_cast<std::size_t>(selected_bone.parent) < eval.bones.size()) {
            the_gesture_moves([&](GizmoGesture &gesture) {
                gesture.drag_request.basis =
                    quat_normalize(quat_from_mat4(eval.bones[static_cast<std::size_t>(selected_bone.parent)].world));
            });
        }
    }
    if (the_gesture_rotates) {
        bool named = false;
        values::gizmo_rotation_axis(the_gesture().drag_request, &named);
        const Vec3 fixed_axis = the_fixed_axis_of(selected_bone);
        if (!named && length(fixed_axis) > 0.0f)
            the_gesture_moves([&](GizmoGesture &gesture) {
                gesture.drag_request.turn_around =
                    values::gizmo_world_axis(fixed_axis, parent_world_rotation(selected));
            });
    }
    const Vec3 gesture_axis = the_gesture_rotates ? values::gizmo_rotation_axis(the_gesture().drag_request) : Vec3{};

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
            the_gesture_scope_of(one, the_gesture_rotates, values::gizmo_key_axis(gesture_axis, parent_world));
        if (scope != GestureScope::Applies) {
            GizmoSkippedBone skipped;
            skipped.name = one.name;
            skipped.why = scope;
            skipped.own_axis = values::gizmo_world_axis(the_fixed_axis_of(one), parent_world);
            result->skipped.push_back(std::move(skipped));
            continue;
        }
        GizmoDragBone entry;
        entry.bone = bone;
        const BonePose &bone_pose = eval.bones[static_cast<std::size_t>(bone)];
        entry.key_space = values::GizmoTransform{key_space_translation(bone_pose), key_space_rotation(bone_pose)};
        entry.parent_world = parent_world;
        if (bone == selected) {
            the_gesture_moves([&](GizmoGesture &gesture) { gesture.drag_main = gesture.drag_bones.size(); });
        }
        the_gesture_moves([&](GizmoGesture &gesture) { gesture.drag_bones.push_back(entry); });
    }
    result->skipped_why = gesture_skipped_text(the_gesture_rotates, result->skipped, gesture_axis);
    if (the_gesture().drag_bones.empty()) {
        result->error =
            !result->skipped.empty()
                ? "[FAIL] " + gesture_scope_refusal_text(the_gesture_rotates, result->skipped_why)
                : "[FAIL] gizmo: not one of the selected bones is in the evaluated pose (the selection and the"
                  " skeleton disagree: the state machine is out of step)";
        return false;
    }
    the_gesture_moves([&](GizmoGesture &gesture) {
        gesture.drag_start = gesture.drag_bones[gesture.drag_main].key_space;
        gesture.candidate_seed_bone = selected;
        gesture.candidate_seed_pose_sha256 =
            pose_digest_at(the_frame_of(), selected, &gesture.candidate_seed_bone_world);
    });
    //   键空间那一份换算的另一个输入：按下那一刻父骨的世界旋转（整条手势不变）。
    the_gesture_moves([&](GizmoGesture &gesture) {
        gesture.drag_parent_world = gesture.drag_bones[gesture.drag_main].parent_world;
        gesture.transform = gesture.drag_start;
        gesture.group.clear();
    });

    //   这一次手势开始之前的那一份画面：一次手势只读一次（它在按下这一刻，不在松手那一拍里）。
    the_gesture_moves([&](GizmoGesture &gesture) {
        gesture.drags_a_controller = false;
        gesture.drag_controller = GizmoDragController{};
    });
    capture_upload_before(*result);
    the_gesture_moves([&](GizmoGesture &gesture) { gesture.dragging = true; });
    result->pivot = the_gesture().drag_request.pivot;
    result->basis = the_gesture().drag_request.basis;
    result->view_forward = the_gesture().drag_request.view_forward;
    result->start_transform = the_gesture().drag_start;
    result->snap = the_gesture().drag_request.snap;
    result->transform = the_gesture().transform;
    result->transform_sha256 = values::gizmo_transform_sha256(the_gesture().transform);
    result->moved_bones = the_gesture().drag_bones.size();
    result->axis_name = length(the_gesture().drag_request.turn_around) > 0.0f
                            ? "fixed"
                            : values::gizmo_handle_name(the_gesture().drag_request.handle);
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

bool GizmoSession::hit_request(values::GizmoHandleMode mode, values::GizmoHitRequest *out, std::string *error) {
    if (the_gesture().site.width <= 0 || the_gesture().site.height <= 0) {
        *error = "[FAIL] gizmo: the pixels used for handle hitting are " + std::to_string(the_gesture().site.width) +
                 "x" + std::to_string(the_gesture().site.height) +
                 " (both width and height must be > 0) - without pixels there is no screen geometry;"
                 " the only source on the window path is the viewport widget's own width()/height(), handed in"
                 " with each the_gesture().";
        return false;
    }
    values::GizmoHitRequest request;
    const CameraViewProjection matrices = camera_view_projection(camera_view().camera, viewport_aspect());
    request.view = matrices.view;
    request.projection = matrices.projection;
    request.width = the_gesture().site.width;
    request.height = the_gesture().site.height;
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
        if (!controller_position(selection().controller, &pivot)) {
            *error = "[FAIL] gizmo hit: the selected controller '" + selection().controller +
                     "' has no position on this frame";
            return false;
        }
        request.pivot = pivot;
        if (the_gesture().grab_spec.space == values::GizmoSpace::Local)
            request.basis = the_gesture().drag_controller.parent_world;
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
    if (the_gesture().grab_spec.space == values::GizmoSpace::Local) {
        const Bone &bone = skeleton.bones[static_cast<std::size_t>(selected)];
        if (bone.parent >= 0 && static_cast<std::size_t>(bone.parent) < evaluated->bones.size()) {
            request.basis =
                quat_normalize(quat_from_mat4(evaluated->bones[static_cast<std::size_t>(bone.parent)].world));
        }
    }
    *out = request;
    return true;
}

values::GizmoHandleGeometry GizmoSession::handle_geometry(values::GizmoHandleMode mode, std::string *error) {
    values::GizmoHitRequest request;
    std::string why;
    if (!hit_request(mode, &request, &why)) {
        values::GizmoHandleGeometry failed;
        failed.error = why;
        if (error != nullptr)
            *error = why;
        return failed;
    }
    values::GizmoHandleGeometry geometry = values::gizmo_handle_geometry(request);
    if (!geometry.ok && error != nullptr)
        *error = geometry.error;
    return geometry;
}

values::GizmoHandleHit GizmoSession::hit_test(float px, float py, values::GizmoHandleMode mode, ViewportSite site,
                                              std::string *error) {
    the_gesture_moves([&](GizmoGesture &gesture) { gesture.site = site; });
    values::GizmoHitRequest request;
    const auto fail = [error](values::GizmoHandleHit hit) {
        hit.ok = false;
        if (error != nullptr)
            *error = hit.error;
        return hit;
    };
    std::string why;
    if (!hit_request(mode, &request, &why)) {
        values::GizmoHandleHit hit;
        hit.error = why;
        return fail(hit);
    }
    const values::GizmoHandleHit hit = values::gizmo_hit_handle(request, px, py);
    if (!hit.ok)
        return fail(hit);
    const int selected = selection().main_bone();
    const GizmoModel model = the_model();
    const std::string bone_name = model.asset != nullptr && selected >= 0 &&
                                          static_cast<std::size_t>(selected) < model.asset->skeleton.bones.size()
                                      ? model.asset->skeleton.bones[static_cast<std::size_t>(selected)].name
                                      : std::string();
    return hit;
}

GizmoOpResult GizmoSession::press_grab(float px, float py, ViewportSite site) {
    the_gesture_moves([&](GizmoGesture &gesture) { gesture.site = site; });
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
    if (!selection().empty()) {
        const values::GizmoHandleHit hit = hit_test(px, py, the_gesture().grab_mode, the_gesture().site, &error);
        result.handle_hit = hit;
        if (!hit.ok || !hit.error.empty()) {
            result.error = hit.ok ? hit.error : (hit.error.empty() ? error : hit.error);
            return result;
        }
        if (hit.hit) {
            GizmoDragSpec spec = the_gesture().grab_spec;
            spec.handle = hit.handle;
            if (!selection().controller.empty()) {
                result.controller = selection().controller;
                if (!begin_controller_drag(spec, ray, &result))
                    return result;
                result.ok = true;
                return result;
            }
            const int selected = selection().main_bone();
            result.bone = selected;
            const GizmoModel model = the_model();
            if (model.asset != nullptr && static_cast<std::size_t>(selected) < model.asset->skeleton.bones.size())
                result.bone_name = model.asset->skeleton.bones[static_cast<std::size_t>(selected)].name;
            if (!begin_drag(spec, ray, &result))
                return result;
            result.ok = true;
            return result;
        }
    }
    disarm_drag();
    GizmoOpResult picked = press(px, py, the_gesture().site);
    picked.kind = "press";
    picked.handle_hit = result.handle_hit;
    return picked;
}

GizmoOpResult GizmoSession::press_pointer(float px, float py, ViewportSite site, values::SelectMode mode) {
    the_gesture_moves([&](GizmoGesture &gesture) { gesture.site = site; });
    land_on_the_displayed_frame();
    if (the_gesture().drag_armed) // 调用者已经点名了这次拖拽（探针的 drag op、脚本那一路）：照它说的拖
        return press(px, py, the_gesture().site, mode);
    if (!selection().empty()) {
        std::string why;
        const values::GizmoHandleHit hit = hit_test(px, py, the_gesture().grab_mode, the_gesture().site, &why);
        if (hit.ok && hit.hit) {
            GizmoDragSpec spec = the_gesture().grab_spec;
            spec.handle = hit.handle;
            set_grab_spec(spec, the_gesture().grab_mode);
            GizmoOpResult grabbed = press_grab(px, py, the_gesture().site);
            disarm_grab();
            return grabbed;
        }
    }
    disarm_grab();
    GizmoOpResult picked = press(px, py, the_gesture().site, mode);
    picked.kind = "press";
    return picked;
}

GizmoOpResult GizmoSession::begin_modal(values::GizmoHandleMode mode, const GizmoDragSpec &spec, float px, float py,
                                        ViewportSite site) {
    the_gesture_moves([&](GizmoGesture &gesture) { gesture.site = site; });
    land_on_the_displayed_frame();
    GizmoOpResult result = prepare_result("grab", -1);
    result.px = px;
    result.py = py;
    result.handle = values::gizmo_handle_mode_name(mode);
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
    if (selection().empty()) {
        result.error =
            "[FAIL] gizmo: no bone is selected yet - a grab writes the pose of the bone that is selected (click one"
            " first; the handles are drawn over it)";
        return result;
    }
    if (selection().on_the_scene_camera && selection().bones.empty() && selection().controller.empty()) {
        if (!begin_camera_drag(spec, ray, &result))
            return result;
        result.ok = true;
        return result;
    }
    if (!selection().controller.empty()) {
        result.controller = selection().controller;
        if (!begin_controller_drag(spec, ray, &result))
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
    if (!begin_drag(spec, ray, &result))
        return result;
    result.ok = true;
    return result;
}

GizmoOpResult GizmoSession::cancel_drag() {
    GizmoOpResult result = prepare_result("cancel", -1);
    result.bone = selected_bone();
    result.bone_name = selected_bone_name();
    if (!the_gesture().dragging && !timeline().has_gesture_override()) {
        result.error =
            "[FAIL] gizmo: no drag is in progress and no candidate pose is held - there is nothing to cancel";
        return result;
    }
    forget_the_gesture();
    result.controller = selection().controller;
    //   取消丢掉候选姿态（拖拽还在也好、松手之后还握着也好）：画面回到编辑数据的那一份。
    timeline().clear_gesture_override();
    result.ok = true;
    //   这一拍再装配一次：判据读的就是这一份"丢掉之后"的画面（它该与拖之前那一份逐字节相同）。
    fill_range_after_edit(result);
    return result;
}

GizmoOpResult GizmoSession::move(float px, float py, ViewportSite site) {
    the_gesture_moves([&](GizmoGesture &gesture) { gesture.site = site; });
    GizmoOpResult result = prepare_result("move", -1);
    result.px2 = px;
    result.py2 = py;
    if (!the_gesture().dragging) {
        result.error =
            "[FAIL] gizmo: no drag is in progress - a handle must be pressed before a move (the state machine of GizmoSession)";
        return result;
    }
    const int live = timeline().display_frame();
    if (the_frame_change_took_the_gesture(live)) {
        //   用户自己点了另一帧：那一条手势到此为止（覆盖已经被会话收走），指针还按着也不该把它落到另一帧上。
        the_gesture_moves([&](GizmoGesture &gesture) { gesture.dragging = false; });
        result.ok = false;
        result.error = "[FAIL] gizmo: this drag was cancelled by a frame change (the session stands at frame " +
                       std::to_string(live) + ", the drag stood on frame " + std::to_string(the_frame_of()) +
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
    const values::GizmoDragOutcome outcome = values::gizmo_drag(the_gesture().drag_request, ray);
    if (!outcome.ok) {
        result.error = outcome.error;
        return result;
    }
    if (the_gesture().drags_the_camera) {
        the_camera_drag_moved(outcome, result);
        return result;
    }
    if (the_gesture().drags_a_controller) {
        the_controller_drag_moved(outcome, result);
        return result;
    }
    //   世界空间的那一个增量在这里换成键空间的数，每根骨各按自己的父骨换算、只做一次，且都在候选姿态之前：
    //   候选姿态里装的是键空间的数（求值把它按在动画通道上），所以拖动期间画面跟的就是换算之后的姿态。
    the_gesture_moves([&](GizmoGesture &gesture) { gesture.group.clear(); });
    bool snapped_any = outcome.snapped;
    values::GizmoTransform main_transform;
    for (std::size_t i = 0; i < the_gesture().drag_bones.size(); i++) {
        const values::GizmoKeySpace key_space = key_space_of(outcome, the_gesture().drag_bones[i]);
        snapped_any = snapped_any || key_space.snapped;
        if (i == the_gesture().drag_main)
            main_transform = key_space.transform;
        GizmoBoneKey entry;
        entry.bone = static_cast<int>(the_gesture().drag_bones[i].bone);
        const GizmoModel model = the_model();
        if (model.asset != nullptr && entry.bone >= 0 &&
            static_cast<std::size_t>(entry.bone) < model.asset->skeleton.bones.size())
            entry.bone_name = model.asset->skeleton.bones[static_cast<std::size_t>(entry.bone)].name;
        entry.transform = key_space.transform;
        the_gesture_moves([&](GizmoGesture &gesture) { gesture.group.push_back(entry); });
    }
    the_gesture_moves([&](GizmoGesture &gesture) { gesture.transform = main_transform; });
    result.ok = true;
    the_gesture_moves([&](GizmoGesture &gesture) {
        gesture.move_amount = outcome.amount;
        gesture.move_snapped = snapped_any;
        gesture.move_axis_name = outcome.axis_name;
        gesture.move_axis_vector = outcome.axis;
    });
    result.axis_vector = outcome.axis;
    result.transform = the_gesture().transform;
    result.transform_sha256 = values::gizmo_transform_sha256(the_gesture().transform);
    result.axis_name = outcome.axis_name;
    result.amount = outcome.amount;
    result.snapped = the_gesture().move_snapped;
    result.moved_bones = the_gesture().group.size();
    result.group = the_gesture().group;
    result.constraint = values::gizmo_constraint_name(outcome.used_constraint);
    //   一次移动 = 一个显示帧 = 一拍：候选姿态进求值，再算这一帧。不写键、不落撤销项、不算摘要、不重放。
    if (!hold_the_candidate_pose(result))
        return result;
    std::string beat_problem;
    if (!timeline().beat_the_gesture(static_cast<FrameIndex>(the_frame_of()), &beat_problem)) {
        result.ok = false;
        result.error = beat_problem;
        return result;
    }
    return result;
}

bool GizmoSession::the_frame_change_took_the_gesture(int live) const {
    return live >= 0 && live != the_frame_of() && !timeline().has_gesture_override();
}

bool GizmoSession::hold_the_candidate_pose(GizmoOpResult &result) {
    const bool rotates = values::gizmo_handle_is_rotate(the_gesture().drag_spec.handle);
    if (the_gesture().drags_a_controller)
        return hold_the_controller_candidate();
    if (selection().bones.empty()) {
        result.ok = false;
        result.error =
            "[FAIL] gizmo: this drag frame has no bone selected - a candidate pose belongs to the selected group";
        return false;
    }
    GestureOverride candidate =
        GestureOverride{}.placed_on(static_cast<FrameIndex>(the_frame_of()), selection().model_identity);
    for (const GizmoBoneKey &one : the_gesture().group) {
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

values::GizmoKeySpace GizmoSession::key_space_of(const values::GizmoDragOutcome &outcome,
                                                 const GizmoDragBone &bone) const {
    return values::gizmo_key_space(bone.key_space, outcome, bone.parent_world);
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
}

GizmoOpResult GizmoSession::release(ViewportSite site) {
    the_gesture_moves([&](GizmoGesture &gesture) { gesture.site = site; });
    GizmoOpResult result = prepare_result("release", -1);
    if (!the_gesture().dragging) {
        result.error = "[FAIL] gizmo: no drag is in progress - a press is required before a release";
        return result;
    }
    the_gesture_moves([&](GizmoGesture &gesture) { gesture.dragging = false; });
    const int live = timeline().display_frame();
    if (the_frame_change_took_the_gesture(live)) {
        //   用户自己点了另一帧、而指针还没抬：候选姿态已经在会话那一处被收走，这一次松手什么都不留、也不写。
        result.error = "[FAIL] gizmo: this drag was cancelled by a frame change (the session stands at frame " +
                       std::to_string(live) + ", the drag stood on frame " + std::to_string(the_frame_of()) +
                       "): a candidate pose belongs to the frame it was on, so this drag leaves none;"
                       " NOTHING was written";
        return result;
    }
    //   松手只结束这一次拖拽：候选姿态留在会话里（求值照旧读它，画面就停在它上面），写键的是回车那一下。
    land_on_the_displayed_frame();
    result.transform = the_gesture().transform;
    result.transform_sha256 = values::gizmo_transform_sha256(the_gesture().transform);
    result.moved_bones = the_gesture().group.size();
    result.group = the_gesture().group;
    result.bone = selected_bone();
    result.bone_name = selected_bone_name();
    result.controller = selection().controller;
    if (!selection().controller.empty())
        result.bone_name = selection().controller;
    result.frame = the_frame_of();
    result.amount = the_gesture().move_amount;
    result.snapped = the_gesture().move_snapped;
    result.axis_name = the_gesture().move_axis_name;
    result.axis_vector = the_gesture().move_axis_vector;
    result.constraint = values::gizmo_constraint_name(the_gesture().drag_spec.constraint);
    result.ok = true;
    const std::string what = the_gesture().drags_the_camera
                                 ? std::string("the scene camera (look_at=(") +
                                       vec3_values_to_text(result.camera.look_at) + ") angle=(" +
                                       vec3_values_to_text(result.camera.angle) + "))"
                                 : (std::to_string(the_gesture().group.size()) + " bone(s), main #" +
                                    std::to_string(result.bone) + " '" + result.bone_name + "'");
    if (the_gesture().drags_the_camera)
        result.moved_camera = true;
    //   松手是这条手势的收尾：这一帧照旧装配一次（拖动帧那几拍留下的是只跑了物理的那一份结果，它不带
    //   蒙皮顶点，而拾取读的就是它）；不写键，所以不重算区间。
    fill_range_after_edit(result);
    return result;
}

void GizmoSession::fill_stack_fields(GizmoOpResult &result) const {
    const EditStack &stack = timeline().undo_stack();
    result.undo_depth = stack.depth();
    result.undo_cursor = stack.cursor();
    result.undo_top = stack.top_serialized();
}

GizmoOpResult GizmoSession::run_scrub_op(const GizmoOp &op, int index) {
    GizmoOpResult result = prepare_result("scrub", index);
    result.frame = op.edit_frame;
    std::string error;
    if (!evaluate_at(op.edit_frame, &error)) {
        result.error = error;
        return result;
    }
    const TimelineFrameSample &sample =
        timeline().go_to(static_cast<FrameIndex>(op.edit_frame), timeline().the_start_point_of_the_preview());
    result.pose_after_sha256 = sample.frames.pose_sha256;
    result.timeline_end = static_cast<int>(timeline().timeline_end());
    result.ok = true;
    return result;
}

GizmoOpResult GizmoSession::run_undo_op(const GizmoOp &op, int index) {
    const bool redo = (op.kind == GizmoOp::Kind::Redo);
    GizmoOpResult result = prepare_result(redo ? "redo" : "undo", index);
    const EditStack &stack = timeline().undo_stack();
    const UndoEntry *entry = redo ? stack.entry_below() : stack.entry_above();
    int target_frame = the_frame_of();
    UndoSubject subject;
    if (entry != nullptr) {
        subject = undo_subject(*entry);
        if (subject.present)
            target_frame = static_cast<int>(subject.frame);
    }
    result.frame = target_frame;
    std::string error;
    if (evaluate_at(target_frame, &error)) {
        const ModelAsset *held = timeline().asset_of(subject.model);
        if (subject.present && !subject.bone.empty() && held != nullptr) {
            const BoneIndex bone = held->skeleton.find(subject.bone);
            result.bone = static_cast<int>(bone);
            result.bone_name = subject.bone;
            if (bone >= 0) {
                result.pose_before_sha256 = pose_digest_at(target_frame, result.bone, &result.bone_world_before);
            }
        }
        capture_upload_before(result);
    }

    //   撤销清空候选姿态：候选说的是"将要写进去的那一份"，编辑数据一被撤回去，它就不再是那一份了。
    timeline().clear_gesture_override();
    forget_the_gesture();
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
    result.timeline_end = static_cast<int>(timeline().timeline_end());
    if (!outcome.ok) {
        result.ok = false;
        result.error = outcome.problem;
        return result;
    }

    the_gesture_moves([&](GizmoGesture &gesture) { gesture.evaluated_frame = -1; });
    if (result.bone >= 0) {
        result.pose_after_sha256 = pose_digest_at(target_frame, result.bone, &result.bone_world_after);
    }
    result.pose_changed = (!result.pose_before_sha256.empty() && !result.pose_after_sha256.empty() &&
                           result.pose_before_sha256 != result.pose_after_sha256);
    result.ok = true;
    const auto finish_upload = [&]() {
        if (!the_gesture().upload_evidence)
            return;
        result.upload_after = upload_evidence(target_frame, the_gesture().site.width, the_gesture().site.height);
        result.upload_changed =
            (result.upload_before.ok && result.upload_after.ok && !result.upload_before.digest.empty() &&
             result.upload_before.digest != result.upload_after.digest);
        if (result.upload_after.attempted && !result.upload_after.ok) {
            return;
        }
    };
    finish_upload();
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
    std::string why;
    if (!evaluate_at(frame, &why))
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

void GizmoSession::select_controller(const std::string &name, values::SelectMode mode) {
    if (name.empty())
        return;
    timeline().take_the_view(
        write_the_selection(timeline().view(), the_selection_after_a_controller_click(selection(), name, mode)));
}

GizmoOpResult GizmoSession::run_hit_op(const GizmoOp &op, int index) {
    GizmoOpResult result = prepare_result("hit", index);
    result.px = op.px;
    result.py = op.py;
    result.handle = values::gizmo_handle_mode_name(op.mode);
    std::string error;
    if (!ensure_frame(&error)) {
        result.error = error;
        return result;
    }
    const values::GizmoHandleHit hit = hit_test(op.px, op.py, op.mode, the_gesture().site, &error);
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

GizmoOpResult GizmoSession::run_grab_op(const GizmoOp &op, int index) {
    GizmoDragSpec spec;
    spec.space = op.space;
    spec.constraint = op.constraint;
    spec.snap = op.snap;
    spec.handle = values::GizmoHandle::TranslateX;
    set_grab_spec(spec, op.mode);
    GizmoOpResult result = press_grab(op.x0, op.y0, the_gesture().site);
    result.index = index;
    result.kind = "grab";
    result.px = op.x0;
    result.py = op.y0;
    const auto fail = [&](const std::string &why) {
        disarm_grab();
        the_gesture_moves([&](GizmoGesture &gesture) { gesture.dragging = false; });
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
        const values::GizmoHitCandidate *nearest = nullptr;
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
    const GizmoOpResult moved = move(op.x1, op.y1, the_gesture().site);
    if (!moved.ok)
        return fail(moved.error);
    const GizmoOpResult released = release(the_gesture().site);
    disarm_grab();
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
