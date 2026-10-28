#include "session/gizmo_session.h"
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
namespace gui {

using namespace mmdm::gui::gizmo_session_detail;

GizmoOpResult GizmoSession::press(float px, float py, SelectMode mode) {
    GizmoOpResult result = prepare_result(drag_armed_ ? "press" : "pick", -1);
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
    const ModelInstance *model = the_model();
    const ModelEvaluation *eval = the_model_pose(timeline().evaluator().results());
    if (model == nullptr || eval == nullptr) {
        result.error = model_out_of_range_text();
        return result;
    }
    const CameraParameters camera = camera_view().camera;
    const PickResult pick = pick_bone(model_index(), *model, *eval, camera, request_.width, request_.height, px, py,
                                      static_cast<FrameIndex>(request_.frame), timeline().gesture_override());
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
        selection_.apply_controller(pick.decision.controller, mode);
    } else if (pick.decision.hit) {
        selection_.apply(pick.decision.bone, mode);
    } else if (mode != SelectMode::Add) {
        //   点空白取消选择；Ctrl 那一次按空什么都不改（凑到一半按丢了不该把整组丢掉）。
        selection_.bones.clear();
        selection_.controller.clear();
    }
    result.ok = true;
    if (!drag_armed_)
        return result;

    if (selection_.empty()) {
        result.ok = false;
        result.error = "[FAIL] gizmo: pixel (" + float_text(px) + ", " + float_text(py) + ") has no pickable bone (" +
                       std::to_string(pick.pickable_count) + " candidates, " + std::to_string(pick.hit_count) +
                       " hits): a drag must pick the skeleton bone (or a controller) first.";
        return result;
    }

    if (!selection_.bones.empty()) {
        if (!begin_drag(drag_spec_, ray, &result)) {
            result.ok = false;
            return result;
        }
    } else if (!begin_controller_drag(drag_spec_, ray, &result)) {
        result.ok = false;
        return result;
    }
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
    const ModelInstance *model = the_model();
    const ModelEvaluation *evaluated = the_model_pose(edit_poses);
    if (model == nullptr || evaluated == nullptr) {
        result->error = model_out_of_range_text();
        return false;
    }
    const ModelEvaluation &eval = *evaluated;
    const int selected = selection_.main();
    const DeformSkeleton &skeleton = model->skeleton;
    const bool the_gesture_rotates = gizmo_handle_is_rotate(spec.handle);
    drag_spec_ = spec;
    drag_bones_.clear();
    drag_main_ = 0;
    result->skipped.clear();
    const BonePose &pose = eval.bones[static_cast<std::size_t>(selected)];
    const Bone &selected_bone = skeleton.bones[static_cast<std::size_t>(selected)];

    //   这一次手势的轴与它落点的几何先定下来：旋转手势绕哪一根轴由手柄 / 换轴键说，没点名时由选中的那一根骨
    //   自己写下的固定轴说（它没有写下固定轴时还是原来那一根）。"这根骨让不让绕"读的就是这一根，与拖拽同一处。
    drag_request_ = GizmoDragRequest{};
    drag_request_.handle = spec.handle;
    drag_request_.space = spec.space;
    drag_request_.constraint = spec.constraint;
    drag_request_.snap = spec.snap;
    drag_request_.pivot = world_translation(pose.world);
    drag_request_.start = GizmoTransform{key_space_translation(pose), key_space_rotation(pose)};
    drag_request_.start_ray = ray;
    drag_request_.view_forward = camera_forward(camera_view().camera, viewport_aspect());
    if (spec.space == GizmoSpace::Local) {
        if (selected_bone.parent >= 0 && static_cast<std::size_t>(selected_bone.parent) < eval.bones.size()) {
            drag_request_.basis =
                quat_normalize(quat_from_mat4(eval.bones[static_cast<std::size_t>(selected_bone.parent)].world));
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
    if (the_gesture_rotates) {
        bool named = false;
        gizmo_rotation_axis(drag_request_, &named);
        const Vec3 fixed_axis = the_fixed_axis_of(selected_bone);
        if (!named && length(fixed_axis) > 0.0f)
            drag_request_.turn_around = gizmo_world_axis(fixed_axis, parent_world_rotation(selected));
    }
    const Vec3 gesture_axis = the_gesture_rotates ? gizmo_rotation_axis(drag_request_) : Vec3{};

    //   一次拖拽对选中的全部骨生效：每根骨在按下那一刻记下它自己的键空间起点与父骨世界旋转
    //   （父骨那一格整条手势不变，与一根骨的拖拽同一个口径）。骨自己说这一门手势对它不成立的那几根
    //   不在这组里：它们的姿态就是它们自己的键，留下不写不会有第二个来源。
    for (BoneIndex bone : selection_.bones) {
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
        DragBone entry;
        entry.bone = bone;
        const BonePose &bone_pose = eval.bones[static_cast<std::size_t>(bone)];
        entry.key_space = GizmoTransform{key_space_translation(bone_pose), key_space_rotation(bone_pose)};
        entry.parent_world = parent_world;
        if (bone == selected)
            drag_main_ = drag_bones_.size();
        drag_bones_.push_back(entry);
    }
    result->skipped_why = gesture_skipped_text(the_gesture_rotates, result->skipped, gesture_axis);
    if (drag_bones_.empty()) {
        result->error =
            !result->skipped.empty()
                ? "[FAIL] " + gesture_scope_refusal_text(the_gesture_rotates, result->skipped_why)
                : "[FAIL] gizmo: not one of the selected bones is in the evaluated pose (the selection and the"
                  " skeleton disagree: the state machine is out of step)";
        return false;
    }
    if (!result->skipped.empty())
        note(gesture_scope_note_text(the_gesture_rotates, result->skipped.size(), result->skipped_why,
                                     drag_bones_.size()));
    drag_start_ = drag_bones_[drag_main_].key_space;
    candidate_seed_bone_ = selected;
    candidate_seed_pose_sha256_ = pose_digest_at(request_.frame, selected, &candidate_seed_bone_world_);
    //   键空间那一份换算的另一个输入：按下那一刻父骨的世界旋转（整条手势不变）。
    drag_parent_world_ = drag_bones_[drag_main_].parent_world;
    transform_ = drag_start_;
    gesture_group_.clear();

    //   这一次手势开始之前的那一份画面：一次手势只读一次（它在按下这一刻，不在松手那一拍里）。
    drags_a_controller_ = false;
    drag_controller_ = DragController{};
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
    result->moved_bones = drag_bones_.size();
    result->axis_name = length(drag_request_.turn_around) > 0.0f ? "fixed" : gizmo_handle_name(drag_request_.handle);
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
    const ModelInstance *model = the_model();
    const ModelEvaluation *evaluated = the_model_pose(poses);
    if (model == nullptr || evaluated == nullptr || bone < 0)
        return Quat{};
    const DeformSkeleton &skeleton = model->skeleton;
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
    if (selection_.empty()) {
        *error =
            "[FAIL] gizmo hit: no bone is selected yet - the origin of the handle is the world position of that bone,"
            " pick/select a bone first and only then grab a handle (without a bone there is no which-one-was-clicked)";
        return false;
    }
    if (!selection_.controller.empty()) {
        //   控制器上的手柄：支点是它这一帧的世界位置，局部空间是它捕获在其中的那根父骨。
        Vec3 pivot;
        if (!controller_position(selection_.controller, &pivot)) {
            *error = "[FAIL] gizmo hit: the selected controller '" + selection_.controller +
                     "' has no position on this frame";
            return false;
        }
        request.pivot = pivot;
        if (grab_spec_.space == GizmoSpace::Local)
            request.basis = drag_controller_.parent_world;
        *out = request;
        return true;
    }
    const std::vector<ModelEvaluation> &edit_poses = edit_pose_pass(timeline());
    const ModelInstance *model = the_model();
    const ModelEvaluation *evaluated = the_model_pose(edit_poses);
    if (model == nullptr || evaluated == nullptr) {
        *error = model_out_of_range_text();
        return false;
    }
    const int selected = selection_.main();
    const DeformSkeleton &skeleton = model->skeleton;
    if (static_cast<std::size_t>(selected) >= evaluated->bones.size() ||
        static_cast<std::size_t>(selected) >= skeleton.bones.size()) {
        *error = "[FAIL] gizmo hit: the selected bone index " + std::to_string(selected) + " is out of range";
        return false;
    }
    request.pivot = world_translation(evaluated->bones[static_cast<std::size_t>(selected)].world);
    if (grab_spec_.space == GizmoSpace::Local) {
        const Bone &bone = skeleton.bones[static_cast<std::size_t>(selected)];
        if (bone.parent >= 0 && static_cast<std::size_t>(bone.parent) < evaluated->bones.size()) {
            request.basis =
                quat_normalize(quat_from_mat4(evaluated->bones[static_cast<std::size_t>(bone.parent)].world));
        }
    }
    *out = request;
    return true;
}

//  这一族画不画：选择里至少一根骨能做到它才画。控制器不是骨（它自己不带这两个位，两个手势对它都成立），
//  所以选中控制器时两族都画——与上一批一样点得中。读的是与手势判定同一处的那两个位。
GizmoHandleFamilyReading GizmoSession::the_families_to_draw(bool forced) const {
    GizmoHandleFamilyReading reading;
    const ModelInstance *model = the_model();
    if (model != nullptr) {
        const DeformSkeleton &skeleton = model->skeleton;
        for (const BoneIndex bone : selection_.bones) {
            if (bone < 0 || static_cast<std::size_t>(bone) >= skeleton.bones.size())
                continue;
            const Bone &one = skeleton.bones[static_cast<std::size_t>(bone)];
            reading.selected += 1;
            reading.can_translate += the_bone_can_be_translated(one) ? 1 : 0;
            reading.can_rotate += the_bone_can_be_rotated(one) ? 1 : 0;
        }
    }
    const bool the_controller_carries_no_bit = selection_.bones.empty() && !selection_.controller.empty();
    reading.translate_drawn = forced || the_controller_carries_no_bit || reading.can_translate > 0;
    reading.rotate_drawn = forced || the_controller_carries_no_bit || reading.can_rotate > 0;
    reading.families_drawn = (reading.translate_drawn ? 1 : 0) + (reading.rotate_drawn ? 1 : 0);
    return reading;
}

GizmoHandleDrawing GizmoSession::drawn_handles() {
    std::string injection_note;
    const bool forced = gizmo_draw_all_handles_injection_active(&injection_note);
    if (forced && !handles_injection_noted_) {
        note(injection_note);
        handles_injection_noted_ = true;
    }
    GizmoHandleDrawing out;
    out.reading = the_families_to_draw(forced);
    std::string why;
    if (out.reading.translate_drawn) {
        out.translate = handle_geometry(GizmoHandleMode::Translate, &why);
        out.reading.translate_drawn = out.translate.ok;
    }
    if (out.reading.rotate_drawn) {
        out.rotate = handle_geometry(GizmoHandleMode::Rotate, &why);
        out.reading.rotate_drawn = out.rotate.ok;
    }
    out.reading.families_drawn = (out.reading.translate_drawn ? 1 : 0) + (out.reading.rotate_drawn ? 1 : 0);
    return out;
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
    const int selected = selection_.main();
    const ModelInstance *model = the_model();
    const std::string bone_name =
        model != nullptr && selected >= 0 && static_cast<std::size_t>(selected) < model->skeleton.bones.size()
            ? model->skeleton.bones[static_cast<std::size_t>(selected)].name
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
    if (!selection_.empty()) {
        const GizmoHandleHit hit = hit_test(px, py, grab_mode_, &error);
        result.handle_hit = hit;
        if (!hit.ok || !hit.error.empty()) {
            result.error = hit.ok ? hit.error : (hit.error.empty() ? error : hit.error);
            return result;
        }
        if (hit.hit) {
            GizmoDragSpec spec = grab_spec_;
            spec.handle = hit.handle;
            if (!selection_.controller.empty()) {
                result.controller = selection_.controller;
                if (!begin_controller_drag(spec, ray, &result))
                    return result;
                result.ok = true;
                return result;
            }
            const int selected = selection_.main();
            result.bone = selected;
            const ModelInstance *model = the_model();
            if (model != nullptr && static_cast<std::size_t>(selected) < model->skeleton.bones.size())
                result.bone_name = model->skeleton.bones[static_cast<std::size_t>(selected)].name;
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

GizmoOpResult GizmoSession::press_pointer(float px, float py, SelectMode mode) {
    land_on_the_displayed_frame();
    if (drag_armed_) // 调用者已经点名了这次拖拽（探针的 drag op、脚本那一路）：照它说的拖
        return press(px, py, mode);
    if (!selection_.empty()) {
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
    GizmoOpResult picked = press(px, py, mode);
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
    if (selection_.empty()) {
        result.error =
            "[FAIL] gizmo: no bone is selected yet - a grab writes the pose of the bone that is selected (click one"
            " first; the handles are drawn over it)";
        return result;
    }
    if (!selection_.controller.empty()) {
        result.controller = selection_.controller;
        if (!begin_controller_drag(spec, ray, &result))
            return result;
        result.ok = true;
        return result;
    }
    result.bone = selection_.main();
    if (const ModelInstance *model = the_model()) {
        if (result.bone >= 0 && static_cast<std::size_t>(result.bone) < model->skeleton.bones.size())
            result.bone_name = model->skeleton.bones[static_cast<std::size_t>(result.bone)].name;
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
    if (!dragging_ && !timeline().has_gesture_override()) {
        result.error =
            "[FAIL] gizmo: no drag is in progress and no candidate pose is held - there is nothing to cancel";
        return result;
    }
    dragging_ = false;
    drag_violated_ = false;
    transform_ = drag_start_;
    drag_bones_.clear();
    drags_a_controller_ = false;
    drag_controller_ = DragController{};
    gesture_group_.clear();
    candidate_seed_bone_ = -1;
    candidate_seed_pose_sha256_.clear();
    candidate_seed_bone_world_.clear();
    result.controller = selection_.controller;
    //   取消丢掉候选姿态（拖拽还在也好、松手之后还握着也好）：画面回到编辑数据的那一份。
    timeline().clear_gesture_override();
    result.ok = true;
    note("[INFO] gizmo: the candidate pose was dropped - nothing was written, the pose is the one the keys put there");
    //   这一拍再装配一次：判据读的就是这一份"丢掉之后"的画面（它该与拖之前那一份逐字节相同）。
    fill_range_after_edit(result);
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
    if (drags_a_controller_) {
        the_controller_drag_moved(outcome, result);
        return result;
    }
    //   世界空间的那一个增量在这里换成键空间的数，每根骨各按自己的父骨换算、只做一次，且都在候选姿态之前：
    //   候选姿态里装的是键空间的数（求值把它按在动画通道上），所以拖动期间画面跟的就是换算之后的姿态。
    gesture_group_.clear();
    bool snapped_any = outcome.snapped;
    GizmoTransform main_transform;
    for (std::size_t i = 0; i < drag_bones_.size(); i++) {
        const GizmoKeySpace key_space = key_space_of(outcome, drag_bones_[i]);
        snapped_any = snapped_any || key_space.snapped;
        if (i == drag_main_)
            main_transform = key_space.transform;
        GizmoBoneKey entry;
        entry.bone = static_cast<int>(drag_bones_[i].bone);
        const ModelInstance *model = the_model();
        if (model != nullptr && entry.bone >= 0 && static_cast<std::size_t>(entry.bone) < model->skeleton.bones.size())
            entry.bone_name = model->skeleton.bones[static_cast<std::size_t>(entry.bone)].name;
        entry.transform = key_space.transform;
        gesture_group_.push_back(entry);
    }
    transform_ = main_transform;
    result.ok = true;
    move_amount_ = outcome.amount;
    move_snapped_ = snapped_any;
    move_axis_name_ = outcome.axis_name;
    move_axis_vector_ = outcome.axis;
    result.axis_vector = outcome.axis;
    result.transform = transform_;
    result.transform_sha256 = gizmo_transform_sha256(transform_);
    result.axis_name = outcome.axis_name;
    result.amount = outcome.amount;
    result.snapped = move_snapped_;
    result.moved_bones = gesture_group_.size();
    result.group = gesture_group_;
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
    const bool rotates = gizmo_handle_is_rotate(drag_spec_.handle);
    if (drags_a_controller_)
        return hold_the_controller_candidate();
    if (selection_.bones.empty()) {
        result.ok = false;
        result.error =
            "[FAIL] gizmo: this drag frame has no bone selected - a candidate pose belongs to the selected group";
        return false;
    }
    GestureOverride candidate;
    candidate.model = model_index();
    for (const GizmoBoneKey &one : gesture_group_) {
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

GizmoKeySpace GizmoSession::key_space_of(const GizmoDragOutcome &outcome, const DragBone &bone) const {
    return gizmo_key_space(bone.key_space, outcome, bone.parent_world);
}

bool GizmoSession::the_pose_is_physics_driven(int bone) const {
    const ModelInstance *model = the_model();
    if (model == nullptr || bone < 0)
        return false;
    const PoseChannel &channel = model->pose;
    if (!channel.aligned(model->skeleton.bones.size()))
        return false;
    return static_cast<std::size_t>(bone) < channel.bones.size() && channel.bones[bone].physics_driven;
}

void GizmoSession::refuse_the_write(GizmoOpResult &result, const std::string &why) {
    result.ok = false;
    result.error = "[FAIL] " + why;
    note("[WARN] gizmo: " + why);
}

GizmoOpResult GizmoSession::release() {
    GizmoOpResult result = prepare_result("release", -1);
    if (!dragging_) {
        result.error = "[FAIL] gizmo: no drag is in progress - a press is required before a release";
        return result;
    }
    dragging_ = false;
    const int live = timeline().display_frame();
    if (the_frame_change_took_the_gesture(live)) {
        //   用户自己点了另一帧、而指针还没抬：候选姿态已经在会话那一处被收走，这一次松手什么都不留、也不写。
        result.error = "[FAIL] gizmo: this drag was cancelled by a frame change (the session stands at frame " +
                       std::to_string(live) + ", the drag stood on frame " + std::to_string(request_.frame) +
                       "): a candidate pose belongs to the frame it was on, so this drag leaves none;"
                       " NOTHING was written";
        return result;
    }
    //   松手只结束这一次拖拽：候选姿态留在会话里（求值照旧读它，画面就停在它上面），写键的是回车那一下。
    land_on_the_displayed_frame();
    result.transform = transform_;
    result.transform_sha256 = gizmo_transform_sha256(transform_);
    result.moved_bones = gesture_group_.size();
    result.group = gesture_group_;
    result.bone = selected_bone();
    result.bone_name = selected_bone_name();
    result.controller = selection_.controller;
    if (!selection_.controller.empty())
        result.bone_name = selection_.controller;
    result.frame = request_.frame;
    result.amount = move_amount_;
    result.snapped = move_snapped_;
    result.axis_name = move_axis_name_;
    result.axis_vector = move_axis_vector_;
    result.constraint = gizmo_constraint_name(drag_spec_.constraint);
    result.ok = true;
    note(
        "[INFO] gizmo: drag end " + std::to_string(gesture_group_.size()) + " bone(s), main #" +
        std::to_string(result.bone) + " '" + result.bone_name + "' transform_sha256=" + result.transform_sha256 +
        "; nothing was written: the candidate pose is held (Return writes the selected group into keys, Esc drops it)");
    //   松手是这条手势的收尾：这一帧照旧装配一次（拖动帧那几拍留下的是只跑了物理的那一份结果，它不带
    //   蒙皮顶点，而拾取读的就是它）；不写键，所以不重算区间。
    fill_range_after_edit(result);
    return result;
}

GizmoOpResult GizmoSession::run_op(const GizmoOp &op, int index) {
    GizmoOpResult result = run_op_inner(op, index);
    fill_stack_fields(result);
    fill_ik_fields(result);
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
        const Scene &scene = timeline().scene();
        const std::size_t model = op.model >= 0 ? static_cast<std::size_t>(op.model) : model_index();
        if (model >= scene.models.size()) {
            result.error = "[FAIL] gizmo: the model index of select " + std::to_string(model) +
                           " is out of range: the scene has " + std::to_string(scene.models.size()) +
                           " model instance(s)";
            return result;
        }
        const DeformSkeleton &skeleton = scene.models[model].skeleton;
        if (static_cast<std::size_t>(op.bone) >= skeleton.bones.size()) {
            result.error = "[FAIL] gizmo: the bone index of select " + std::to_string(op.bone) +
                           " is out of range (model " + std::to_string(model) + " has " +
                           std::to_string(skeleton.bones.size()) + " bones)";
            return result;
        }
        const std::size_t was = selection_.model;
        selection_.model = model;
        selection_.apply(static_cast<BoneIndex>(op.bone), op.select_mode);
        if (was != model) {
            //   当前模型换了一份：它自己的图与它自己的动作在这里第一次见面（派生不是一次编辑，只填空的那一格），
            //   时间轴那几格派生量跟着它重算（动作末尾、真实最大键帧、游标落在新的 live range 里）。
            timeline().derive_the_ik_graph_for(model);
            timeline().follow_the_current_model(model);
        }
        result.ok = true;
        result.bone = selection_.main();
        result.bone_name = skeleton.bones[static_cast<std::size_t>(op.bone)].name;
        return result;
    }
    if (op.kind == GizmoOp::Kind::Cancel) {
        GizmoOpResult result = cancel_drag();
        result.index = index;
        result.kind = "cancel";
        return result;
    }
    if (op.kind == GizmoOp::Kind::Controllers)
        return run_controllers_op(op, index);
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
        const Scene &scene = timeline().scene();
        if (subject.present && !subject.bone.empty() && subject.model < scene.models.size()) {
            const BoneIndex bone = scene.models[subject.model].skeleton.find(subject.bone);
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
    const std::size_t models_before = timeline().scene().models.size();
    const UndoOutcome outcome = redo ? timeline().redo(model_index()) : timeline().undo(model_index());
    const std::size_t models_after = timeline().scene().models.size();
    //   这一步可能让场景里的模型数变了（撤销一次追加）：当前模型那一格跟着落到这步之后还在的那一份上。
    if (outcome.ok && (models_after != models_before || selection_.model >= models_after))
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
    const ModelInstance *model = the_model();
    if (model == nullptr) {
        result.error = model_out_of_range_text();
        return result;
    }
    const DeformSkeleton &skeleton = model->skeleton;
    const BoneIndex bone = skeleton.find(op.edit_bone);
    if (bone < 0) {
        result.error = "[FAIL] gizmo: the bone named by the edit '" + op.edit_bone +
                       "' is not in the model (this model has " + std::to_string(skeleton.bones.size()) + " bones)";
        return result;
    }
    result.bone = static_cast<int>(bone);
    result.bone_name = op.edit_bone;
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

    const mmdm::BoneSelection view = selection_view();
    result.edit = apply_edit_request(timeline(), edit, &view, &timeline().carrier());
    if (result.edit.ok && subject.is_graph_chain) {
        run_takeover_for(result, subject, op.edit_frame, view);
    } else if (result.edit.ok && subject.is_ik_bone) {
        note("[INFO] gizmo: this key write lands on an IK BONE THE MODEL ITSELF CARRIES ('" + op.edit_bone +
             "'), but this session's graph has no such chain => only the key is written (without a graph this"
             " session does not know which chain that key drives)");
    }
    fill_range_after_edit(result);

    result.ok = result.edit.ok && !result.edit.bypassed && (result.takeover_attempted ? result.takeover.ok : true);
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

GizmoOpResult GizmoSession::run_keypose_op(const GizmoOp &op, int index) {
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
    if (selection_.bones.empty() && !selection_.controller.empty())
        return key_the_controller(op, result);
    const ModelInstance *model = the_model();
    if (model == nullptr) {
        result.error = model_out_of_range_text();
        return result;
    }
    const DeformSkeleton &skeleton = model->skeleton;
    //   候选姿态里形态权重那几格也是这一次回车写的东西：候选姿态交出去说的就是"手上那一份"。
    const GestureOverride candidate = timeline().gesture_override();
    std::vector<GestureOverrideMorph> morph_targets;
    if (candidate.belongs_to(model_index())) {
        for (const GestureOverrideMorph &entry : candidate.morphs) {
            if (entry.holds())
                morph_targets.push_back(entry);
        }
    }

    //   写的目标是选择：回车写出选中的那一组。一根骨的名字是单骨那条老入口，它已经在这组里时写的仍是
    //   整组（选择就是写的目标）；它不在这组里时，那一下只写这一根（脚本那几条老 op 的形状）。
    std::vector<BoneIndex> targets;
    if (op.edit_bone.empty()) {
        targets = selection_.bones;
        if (targets.empty() && morph_targets.empty()) {
            result.error =
                "[FAIL] gizmo: no bone is selected - the selection IS the write target of the Return, so there is"
                " nothing to write (click a bone in the viewport or a bone row in the structure view first, or hold a"
                " morph weight); NOTHING was written and the undo stack did not move";
            return result;
        }
    } else {
        const BoneIndex named = skeleton.find(op.edit_bone);
        if (named < 0) {
            result.error = "[FAIL] gizmo: the bone named by keypose '" + op.edit_bone +
                           "' is not in the model (this model has " + std::to_string(skeleton.bones.size()) + " bones)";
            return result;
        }
        if (std::find(selection_.bones.begin(), selection_.bones.end(), named) != selection_.bones.end()) {
            targets = selection_.bones;
        } else {
            selection_.bones.assign(1, named);
            targets = selection_.bones;
        }
    }
    const std::vector<ModelEvaluation> &results = edit_pose_pass(timeline());
    const ModelEvaluation *evaluated = the_model_pose(results);
    if (evaluated == nullptr) {
        result.error = model_out_of_range_text();
        return result;
    }
    for (BoneIndex bone : targets) {
        if (bone < 0 || static_cast<std::size_t>(bone) >= evaluated->bones.size() ||
            static_cast<std::size_t>(bone) >= skeleton.bones.size()) {
            result.error = "[FAIL] gizmo: keypose cannot get the evaluated pose of a selected bone (#" +
                           std::to_string(bone) + ") at frame " + std::to_string(op.edit_frame) +
                           ": NOTHING was written";
            return result;
        }
    }
    //   落笔那一下也结束手上那一条拖拽：候选姿态里装的就是它摆到的那一份数。
    dragging_ = false;
    drag_violated_ = false;

    result.bone = static_cast<int>(selection_.main());
    if (!targets.empty())
        result.bone_name = skeleton.bones[static_cast<std::size_t>(result.bone)].name;
    result.group.clear();
    GizmoTransform main_key_space;
    for (BoneIndex bone : targets) {
        const BonePose &target_pose = evaluated->bones[static_cast<std::size_t>(bone)];
        GizmoBoneKey entry;
        entry.bone = static_cast<int>(bone);
        entry.bone_name = skeleton.bones[static_cast<std::size_t>(bone)].name;
        entry.transform.translate = key_space_translation(target_pose);
        entry.transform.rotate = key_space_rotation(target_pose);
        if (entry.bone == result.bone)
            main_key_space = entry.transform;
        result.group.push_back(entry);
    }
    result.transform = main_key_space;
    result.transform_sha256 = gizmo_transform_sha256(main_key_space);
    result.moved_bones = result.group.size();
    result.edit_transform_given = true;
    result.edit_transform = main_key_space;
    result.edit_has_translation = true;
    result.edit_has_rotation = true;

    const BonePose *pose = targets.empty() ? nullptr : &evaluated->bones[static_cast<std::size_t>(result.bone)];
    const Bone *selected_bone = targets.empty() ? nullptr : &skeleton.bones[static_cast<std::size_t>(result.bone)];
    //   before 那一头是候选姿态压上去之前的姿态：按下那一刻读的那一份（没有候选时就是这一帧的编辑数据）。
    if (pose != nullptr && candidate_seed_bone_ == result.bone && !candidate_seed_pose_sha256_.empty()) {
        result.pose_before_sha256 = candidate_seed_pose_sha256_;
        result.bone_world_before = candidate_seed_bone_world_;
    } else {
        result.pose_before_sha256 = pose_digest_at(op.edit_frame, result.bone, &result.bone_world_before);
    }
    capture_upload_before(result);

    //   整条拒绝在写之前：组里夹着一根物理驱动的骨、摆着旋转的 IK 链头、IK 关掉的那一帧，三种情形各自
    //   点名那一根并一条键都不写（绝不半写）。
    struct PreparedBone {
        BoneIndex bone = -1;
        std::string name;
        GizmoTransform key_space;
        TakeoverSubject subject;
        bool commits_a_candidate = false;
    };
    std::vector<PreparedBone> prepared;
    prepared.reserve(targets.size());
    for (std::size_t target = 0; target < targets.size(); target++) {
        const BoneIndex bone = targets[target];
        if (the_pose_is_physics_driven(bone)) {
            refuse_the_write(result,
                             physics_driven_refusal_text(skeleton, bone, static_cast<FrameIndex>(op.edit_frame)));
            fill_range_after_edit(result);
            return result;
        }
        PreparedBone one;
        one.bone = bone;
        one.name = skeleton.bones[static_cast<std::size_t>(bone)].name;
        one.key_space = result.group[target].transform;
        one.subject = takeover_subject_of(one.name, op.edit_frame);
        one.commits_a_candidate = candidate.belongs_to(model_index()) && candidate.at(bone) != nullptr;
        result.takeover_considered = result.takeover_considered || one.subject.is_ik_bone;
        if (one.commits_a_candidate && one.subject.is_ik_bone && !one.subject.ik_on_at_frame)
            result.takeover_ik_off = true;
        prepared.push_back(one);
    }
    bool any_candidate = false;
    for (const PreparedBone &one : prepared) {
        const GestureOverrideBone *entry = candidate.belongs_to(model_index()) ? candidate.at(one.bone) : nullptr;
        if (entry == nullptr)
            continue;
        any_candidate = true;
        if (one.subject.is_ik_bone && entry->has_rotation) {
            refuse_takeover(result, rotate_handle_refusal_text(skeleton, one.subject.ik_bone,
                                                               static_cast<FrameIndex>(op.edit_frame)));
            fill_range_after_edit(result);
            return result;
        }
        if (one.subject.is_ik_bone && !one.subject.ik_on_at_frame) {
            refuse_takeover(result, one.subject.ik_off_message);
            fill_range_after_edit(result);
            return result;
        }
    }

    //   一次回车一条事务：组里每根骨各写一个键，撤销栈上只落一条（EditGesture 就是这一条事务）。
    EditGesture gesture(timeline().undo_stack(), "keypose");
    const mmdm::BoneSelection view = selection_view();
    EditOutcome combined;
    bool first = true;
    //   一条事务里骨键与形态键都落下去：一条手势 = 一条撤销项，两个都写进去。
    const auto fold = [&combined, &first](const EditOutcome &outcome) {
        if (first) {
            combined = outcome;
            first = false;
            return;
        }
        combined.ok = combined.ok && outcome.ok;
        combined.wrote_edit = combined.wrote_edit || outcome.wrote_edit;
        combined.changed = combined.changed || outcome.changed;
        combined.bypassed = combined.bypassed || outcome.bypassed;
        combined.carrier_checked = combined.carrier_checked || outcome.carrier_checked;
        if (combined.problem.empty())
            combined.problem = outcome.problem;
        if (!outcome.log.empty())
            combined.log += (combined.log.empty() ? "" : "\n") + outcome.log;
    };
    for (const PreparedBone &one : prepared) {
        EditRequest edit;
        edit.model = model_index();
        edit.kind = EditKind::Set;
        edit.frame = op.edit_frame;
        edit.bone = static_cast<int>(one.bone);
        edit.bone_name = one.name;
        edit.transform = one.key_space;
        edit.has_translation = true;
        edit.has_rotation = true;
        const EditOutcome outcome = apply_edit_request(timeline(), edit, &view, &timeline().carrier());
        fold(outcome);
        if (outcome.ok && one.commits_a_candidate && one.subject.is_graph_chain) {
            run_takeover_for(result, one.subject, op.edit_frame, view);
        } else if (outcome.ok && one.commits_a_candidate && one.subject.is_ik_bone) {
            note("[INFO] gizmo: this key write lands on an IK BONE THE MODEL ITSELF CARRIES ('" + one.name +
                 "'), but this session's graph has no such chain => only the key is written (without a graph"
                 " this session does not know which chain that key drives)");
        }
    }
    //   形态权重那几格：同一个事务、同一个写回缝的另一条算子（motion_set_morph_key）。
    for (const GestureOverrideMorph &one : morph_targets) {
        MorphEditRequest morph_edit;
        morph_edit.model = model_index();
        morph_edit.frame = op.edit_frame;
        morph_edit.morph = one.name;
        morph_edit.weight = one.weight;
        fold(apply_morph_edit_request(timeline(), morph_edit, &timeline().carrier()));
        any_candidate = true;
    }
    result.edit = combined;
    fill_range_after_edit(result);
    //   候选姿态交出给编辑数据：回车之后它不再存在（这一帧再算一遍读的就是刚写下的那几个键）。
    if (result.edit.ok && any_candidate) {
        timeline().clear_gesture_override();
        candidate_seed_bone_ = -1;
        candidate_seed_pose_sha256_.clear();
        candidate_seed_bone_world_.clear();
    }

    result.ok = result.edit.ok && !result.edit.bypassed && (result.takeover_attempted ? result.takeover.ok : true);
    if (result.ok) {
        result.error.clear();
    } else if (result.takeover_attempted && !result.takeover.ok) {
        result.error = "[FAIL] gizmo: the controller key half did not happen:" + result.takeover.problem;
    } else {
        result.error = result.edit.problem;
    }
    if (pose != nullptr && selected_bone != nullptr) {
        note("[INFO] gizmo: keypose " + std::to_string(result.group.size()) +
             " bone(s) frame=" + std::to_string(op.edit_frame) + ", main #" + std::to_string(result.bone) + " '" +
             result.bone_name + "' seen pose translate=(" + vec3_values_to_text(pose->translate) +
             ") -> key space numbers (" + vec3_values_to_text(main_key_space.translate) + ")" + " (bone origin (" +
             vec3_values_to_text(selected_bone->origin) + "), rest local translation (" +
             vec3_values_to_text(rest_local_translation(skeleton, static_cast<BoneIndex>(result.bone))) +
             "), the key space takes the animated translation; write-back seam:" + " the operator '" +
             result.edit.operator_name + "' status=" + result.edit.status +
             " wrote_edit=" + (result.edit.wrote_edit ? "1" : "0") +
             (any_candidate ? " (this write wrote the candidate values and the candidate is gone)" : ""));
    } else {
        note("[INFO] gizmo: keypose " + std::to_string(morph_targets.size()) +
             " morph weight(s) frame=" + std::to_string(op.edit_frame) +
             ", no bone in this write; write-back seam: the operator '" + result.edit.operator_name +
             "' status=" + result.edit.status + " wrote_edit=" + (result.edit.wrote_edit ? "1" : "0"));
    }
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
    const ModelInstance *model = the_model();
    if (model == nullptr)
        return fail(model_out_of_range_text());
    const DeformSkeleton &skeleton = model->skeleton;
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
    if (timeline_ == nullptr || selection_.bones.empty())
        return std::string();
    const ModelInstance *model = the_model();
    const int bone = selection_.main();
    if (model == nullptr || bone < 0 || static_cast<std::size_t>(bone) >= model->skeleton.bones.size()) {
        return std::string();
    }
    return model->skeleton.bones[static_cast<std::size_t>(bone)].name;
}

void GizmoSession::clear_selection() { selection_ = GizmoSelection{}; }

void GizmoSession::stand_on_the_model(std::size_t model) {
    selection_ = GizmoSelection{};
    selection_.model = model;
}

void GizmoSession::select_controller(const std::string &name, SelectMode mode) {
    if (name.empty())
        return;
    selection_.apply_controller(name, mode);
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
    const ModelInstance *model = the_model();
    if (result.bone >= 0 && model != nullptr && static_cast<std::size_t>(result.bone) < model->skeleton.bones.size()) {
        result.bone_name = model->skeleton.bones[static_cast<std::size_t>(result.bone)].name;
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
