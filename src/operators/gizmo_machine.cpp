module;
#include "core/project_value.h"
#include "core/evaluation_model_sources.h"
#include "core/display_options.h"
#include "core/pose_set.h"
#include "core/gesture_override.h"
#include <cmath>

#include "core/editor_camera.h"
#include <cstddef>
#include <string>
#include <utility>
#include "core/viewport_site.h"
#include <vector>
#include <memory>

module mmdm.operators;

import mmdm.edit;
import mmdm.eval;
import mmdm.gizmo;
import mmdm.math;
import mmdm.merkle;
import mmdm.model;
import mmdm.operator_base;
import mmdm.operator_values;
import mmdm.session;
import mmdm.text;
import mmdm.types;

namespace mmdm {
namespace operators {

namespace gizmo_detail {

FrameIndex frame_gesture_stands_on(const EditData &edit, const session::View &view) {
    if (view.gesture().frame >= 0)
        return static_cast<FrameIndex>(view.gesture().frame);
    const int recorded = edit.project().viewport().frame;
    if (recorded >= 0)
        return static_cast<FrameIndex>(recorded);
    return frame_this_session_stands_on(edit, view);
}

const SkeletonEvaluator &machine_at(const EditData &edit, const session::View &view, FrameIndex frame) {
    DerivedStore &derived = derived_store();
    derived.pose_at(edit, view, frame);
    return *derived.rig_machine();
}

const std::vector<ModelEvaluation> &pose_before_write_back(const EditData &edit, const session::View &view,
                                                           FrameIndex frame) {
    return machine_at(edit, view, frame).poses_before_write_back();
}

std::size_t model_selection_stands_on(const EditData &edit, const session::View &view) {
    return current_model(edit, view).index;
}

const ModelAsset *standing_asset(const EditData &edit, const session::View &view) {
    const std::size_t model = model_selection_stands_on(edit, view);
    return model < edit.models() ? asset_of(edit, model) : nullptr;
}

Quat parent_world_rotation(const EditData &edit, const session::View &view, FrameIndex frame, BoneIndex bone) {
    const std::size_t model = model_selection_stands_on(edit, view);
    const ModelAsset *asset = model < edit.models() ? asset_of(edit, model) : nullptr;
    const std::vector<ModelEvaluation> &poses = pose_before_write_back(edit, view, frame);
    if (asset == nullptr || model >= poses.size() || bone < 0)
        return Quat{};
    const ModelEvaluation &evaluated = poses[model];
    const Skeleton &skeleton = asset->skeleton;
    if (static_cast<std::size_t>(bone) >= skeleton.bones.size() ||
        static_cast<std::size_t>(bone) >= evaluated.bones.size())
        return Quat{};
    //   A bone that hangs on a bone of another model is measured from that bone, so the world above it is the one it
    //   hangs on - the same cell the world write reads, and the one the key it stands for is written in.
    const HangingWorld hanging = HangingWorld::of(poses, machine_at(edit, view, frame), model);
    Mat4 above;
    if (hanging.world_of_bone(bone, &above))
        return quat_normalize(quat_from_mat4(above));
    const BoneIndex parent = skeleton.bones[static_cast<std::size_t>(bone)].parent;
    if (parent >= 0 && static_cast<std::size_t>(parent) < evaluated.bones.size())
        return quat_normalize(quat_from_mat4(evaluated.bones[static_cast<std::size_t>(parent)].world));
    const BonePose &pose = evaluated.bones[static_cast<std::size_t>(bone)];
    return quat_normalize(quat_mul(quat_from_mat4(pose.world), quat_conjugate(quat_from_mat4(pose.local))));
}

Quat bone_local_basis(const Bone &bone, const Quat &bone_world_rotation) {
    Vec3 x{1.0f, 0.0f, 0.0f};
    Vec3 z{0.0f, 0.0f, 1.0f};
    if (bone.has_local_axes) {
        const Vec3 given_x = normalize(bone.local_x_axis);
        if (length(given_x) > 0.5f)
            x = given_x;
        const Vec3 z_perp = bone.local_z_axis - x * dot(x, bone.local_z_axis);
        if (length(z_perp) > 1.0e-4f) {
            z = normalize(z_perp);
        } else {
            Vec3 hint{0.0f, 1.0f, 0.0f};
            if (std::fabs(dot(x, hint)) > 0.9f)
                hint = Vec3{0.0f, 0.0f, 1.0f};
            z = normalize(cross(hint, x));
        }
    }
    const Vec3 y = normalize(cross(z, x));
    Mat4 rest = mat4_identity();
    rest.m[0] = x.x;
    rest.m[4] = x.y;
    rest.m[8] = x.z;
    rest.m[1] = y.x;
    rest.m[5] = y.y;
    rest.m[9] = y.z;
    rest.m[2] = z.x;
    rest.m[6] = z.y;
    rest.m[10] = z.z;
    return quat_normalize(quat_mul(quat_normalize(bone_world_rotation), quat_normalize(quat_from_mat4(rest))));
}

Quat local_basis_of(const EditData &edit, const session::View &view, FrameIndex frame, BoneIndex bone) {
    const std::size_t model = model_selection_stands_on(edit, view);
    const ModelAsset *asset = model < edit.models() ? asset_of(edit, model) : nullptr;
    const std::vector<ModelEvaluation> &poses = pose_before_write_back(edit, view, frame);
    if (asset == nullptr || model >= poses.size() || bone < 0 ||
        static_cast<std::size_t>(bone) >= asset->skeleton.bones.size() ||
        static_cast<std::size_t>(bone) >= poses[model].bones.size())
        return Quat{};
    const Bone &one = asset->skeleton.bones[static_cast<std::size_t>(bone)];
    const Quat world = quat_normalize(quat_from_mat4(poses[model].bones[static_cast<std::size_t>(bone)].world));
    return bone_local_basis(one, world);
}

bool pixel_ray(const EditData &edit, const session::View &view, const ViewportSite &site, FrameIndex frame, float px,
               float py, session::Ray *out, std::string *error) {
    if (!site.known())
        return refuse(error, TextBuilder()
                                 .literal("gizmo: the pixels used for picking are ")
                                 .integer(site.width)
                                 .literal("x")
                                 .integer(site.height)
                                 .literal(" (both width and height must be > 0) - without pixels there is no ray;"
                                          " the pair comes from the viewport widget that asked"));
    const float aspect = site.aspect();
    const CameraParameters camera = camera_viewport_looks_through(edit, view, frame).camera;
    if (!viewport_pixel_ray(camera, aspect, site.width, site.height, px, py, out, error))
        return refuse(error, TextBuilder()
                                 .literal("gizmo: no ray for pixel (")
                                 .number(px)
                                 .literal(", ")
                                 .number(py)
                                 .literal("): ")
                                 .literal(error != nullptr ? *error : std::string()));
    return true;
}

Vec3 world_translation(const Mat4 &matrix) { return Vec3{matrix.m[3], matrix.m[7], matrix.m[11]}; }

std::string transform_text(const Mat4 &matrix) {
    TextBuilder out;
    for (std::size_t at = 0; at < 16; at++) {
        if (at != 0)
            out.literal(",");
        out.number(matrix.m[at]);
    }
    return out.take();
}

values::GizmoHandleFamilyReading families_to_draw(const EditData &edit, const session::View &view) {
    values::GizmoHandleFamilyReading reading;
    const std::size_t model = model_selection_stands_on(edit, view);
    const ModelAsset *asset = model < edit.models() ? asset_of(edit, model) : nullptr;
    if (asset != nullptr) {
        const Skeleton &skeleton = asset->skeleton;
        view.selection().bones.for_each([&](const BoneIndex bone) {
            if (bone < 0 || static_cast<std::size_t>(bone) >= skeleton.bones.size())
                return;
            const Bone &one = skeleton.bones[static_cast<std::size_t>(bone)];
            reading.selected += 1;
            reading.can_translate += session::bone_can_be_translated(one) ? 1 : 0;
            reading.can_rotate += session::bone_can_be_rotated(one) ? 1 : 0;
        });
    }
    const bool controller_carries_no_bit = view.selection().bones.empty() && !view.selection().controller.empty();
    reading.translate_drawn = controller_carries_no_bit || reading.can_translate > 0;
    reading.rotate_drawn = controller_carries_no_bit || reading.can_rotate > 0;
    reading.families_drawn = (reading.translate_drawn ? 1 : 0) + (reading.rotate_drawn ? 1 : 0);
    return reading;
}

bool hit_request_of(const EditData &edit, const session::View &view, FrameIndex frame, const ViewportSite &site,
                    values::GizmoHitRequest *out, std::string *error) {
    if (!site.known())
        return refuse(error, TextBuilder()
                                 .literal("gizmo: the pixels used for the handles are ")
                                 .integer(site.width)
                                 .literal("x")
                                 .integer(site.height)
                                 .literal(" (both width and height must be > 0) - without a pixel pair there is no"
                                          " screen geometry"));
    if (view.selection().empty())
        return refuse(error,
                      TextBuilder().literal("gizmo hit: no bone is selected yet - the origin of the handle is"
                                            " the world position of that bone, pick/select a bone first and only then"
                                            " read the handles"));
    const std::size_t model = model_selection_stands_on(edit, view);
    const ModelAsset *asset = model < edit.models() ? asset_of(edit, model) : nullptr;
    const std::vector<ModelEvaluation> &rows = pose_before_write_back(edit, view, frame);
    const CameraViewProjection matrices =
        camera_view_projection(camera_viewport_looks_through(edit, view, frame).camera, site.aspect());
    values::GizmoHitRequest request;
    request.view = matrices.view;
    request.projection = matrices.projection;
    request.width = site.width;
    request.height = site.height;
    if (!view.selection().controller.empty()) {
        Vec3 pivot;
        const Model *held = edit.model_at(model);
        const MotionValue *motion = edit.motion_of(model);
        const HangingWorld hanging = HangingWorld::of(rows, machine_at(edit, view, frame), model);
        if (asset == nullptr || held == nullptr || motion == nullptr || model >= rows.size() ||
            !controller_world_position(held->model_identity(), *asset, *motion, planned_controllers_of(*asset),
                                       rows[model], frame, view.candidate(), view.selection().controller, &pivot,
                                       nullptr, &hanging)) {
            return refuse(error, TextBuilder()
                                     .literal("gizmo hit: the selected controller '")
                                     .literal(view.selection().controller)
                                     .literal("' has no position on this frame"));
        }
        request.pivot = pivot;
        if (view.gesture().grab_spec.space == values::GizmoSpace::Local)
            request.basis = view.gesture().drag_controller.parent_world;
        *out = request;
        return true;
    }
    if (asset == nullptr || model >= rows.size())
        return refuse(error, TextBuilder()
                                 .literal("gizmo: the current model index ")
                                 .integer(static_cast<long long>(model))
                                 .literal(" is out of range: the scene has ")
                                 .integer(static_cast<long long>(edit.models()))
                                 .literal(" model instance(s)"));
    const int selected = view.selection().main_bone();
    const Skeleton &skeleton = asset->skeleton;
    if (selected < 0 || static_cast<std::size_t>(selected) >= rows[model].bones.size() ||
        static_cast<std::size_t>(selected) >= skeleton.bones.size())
        return refuse(
            error,
            TextBuilder().literal("gizmo hit: the selected bone index ").integer(selected).literal(" is out of range"));
    const Vec3 fixed = session::fixed_axis_of(skeleton.bones[static_cast<std::size_t>(selected)]);
    if (length(fixed) > 0.0f)
        request.fixed_axis = values::gizmo_world_axis(fixed, parent_world_rotation(edit, view, frame, selected));
    request.pivot = world_translation(rows[model].bones[static_cast<std::size_t>(selected)].world);
    if (view.gesture().grab_spec.space == values::GizmoSpace::Local)
        request.basis = local_basis_of(edit, view, frame, static_cast<BoneIndex>(selected));
    *out = request;
    return true;
}

session::GizmoGesture gesture_after_drag_let_go(const session::GizmoGesture &gesture) {
    session::GizmoGesture next = gesture;
    next.dragging = false;
    next.modal_dragging = false;
    next.drag_armed = false;
    next.transform = values::GizmoTransform{};
    next.drag_start = values::GizmoTransform{};
    next.drag_bones.clear();
    next.drag_main = 0;
    next.drags_a_controller = false;
    next.drags_camera = false;
    next.drag_controller = session::GizmoDragController{};
    next.group.clear();
    next.local_basis = Quat{};
    next.numeric_text.clear();
    next.feedback = values::GizmoFeedback{};
    next.drag_request.has_previous = false;
    next.drag_request.previous_raw_amount = 0.0f;
    next.drag_request.previous_effective_amount = 0.0f;
    next.drag_request.previous_raw_translate = Vec3{};
    next.drag_request.previous_effective_translate = Vec3{};
    next.drag_request.precision = false;
    next.drag_request.has_numeric = false;
    next.drag_request.numeric_value = 0.0f;
    next.candidate_seed_bone = -1;
    next.candidate_seed_pose_sha256.clear();
    next.candidate_seed_bone_world.clear();
    next.candidate_before_drag = GestureOverride{};
    next.candidate_saved = false;
    return next;
}

namespace {

void write_a_transform(CanonicalBytes &out, const values::GizmoTransform &transform) {
    out.vec3(transform.translate);
    out.vec4(Vec4{transform.rotate.x, transform.rotate.y, transform.rotate.z, transform.rotate.w});
}

void write_a_drag_spec(CanonicalBytes &out, const session::GizmoDragSpec &spec) {
    out.i64(static_cast<long long>(spec.handle));
    out.i64(static_cast<long long>(spec.space));
    out.i64(static_cast<long long>(spec.constraint));
    out.f32(spec.snap);
}

} // namespace

Identity drag_key_of(const session::GizmoGesture &gesture, const session::View &view, const ViewportSite &site,
                     float px, float py) {
    CanonicalBytes payload;
    payload.i64(site.width);
    payload.i64(site.height);
    payload.i64(gesture.frame);
    payload.f32(px);
    payload.f32(py);
    write_a_drag_spec(payload, gesture.drag_spec);
    payload.i64(static_cast<long long>(gesture.drag_request.handle));
    payload.i64(static_cast<long long>(gesture.drag_request.space));
    payload.i64(static_cast<long long>(gesture.drag_request.constraint));
    payload.vec3(gesture.drag_request.pivot);
    payload.vec4(Vec4{gesture.drag_request.basis.x, gesture.drag_request.basis.y, gesture.drag_request.basis.z,
                      gesture.drag_request.basis.w});
    payload.vec3(gesture.drag_request.view_forward);
    write_a_transform(payload, gesture.drag_request.start);
    payload.vec3(gesture.drag_request.start_ray.origin);
    payload.vec3(gesture.drag_request.start_ray.direction);
    payload.f32(gesture.drag_request.snap);
    payload.vec3(gesture.drag_request.turn_around);
    payload.flag(gesture.drag_request.has_screen);
    payload.i64(gesture.drag_request.width);
    payload.i64(gesture.drag_request.height);
    payload.f32(gesture.drag_request.start_pixel.x);
    payload.f32(gesture.drag_request.start_pixel.y);
    payload.f32(gesture.drag_request.current_pixel.x);
    payload.f32(gesture.drag_request.current_pixel.y);
    payload.f32(gesture.drag_request.previous_pixel.x);
    payload.f32(gesture.drag_request.previous_pixel.y);
    payload.f32(gesture.drag_request.pivot_pixel.x);
    payload.f32(gesture.drag_request.pivot_pixel.y);
    payload.vec3(gesture.drag_request.view_right);
    payload.vec3(gesture.drag_request.view_up);
    payload.f32(gesture.drag_request.world_per_pixel);
    payload.flag(gesture.drag_request.has_previous);
    payload.vec3(gesture.drag_request.previous_ray.origin);
    payload.vec3(gesture.drag_request.previous_ray.direction);
    payload.f32(gesture.drag_request.previous_raw_amount);
    payload.f32(gesture.drag_request.previous_effective_amount);
    payload.vec3(gesture.drag_request.previous_raw_translate);
    payload.vec3(gesture.drag_request.previous_effective_translate);
    payload.flag(gesture.drag_request.precision);
    payload.flag(gesture.drag_request.has_numeric);
    payload.f32(gesture.drag_request.numeric_value);
    write_a_transform(payload, gesture.drag_start);
    payload.vec4(Vec4{gesture.drag_parent_world.x, gesture.drag_parent_world.y, gesture.drag_parent_world.z,
                      gesture.drag_parent_world.w});
    payload.size(gesture.drag_bones.size());
    for (const session::GizmoDragBone &bone : gesture.drag_bones) {
        payload.i64(bone.bone);
        write_a_transform(payload, bone.key_space);
        payload.vec4(Vec4{bone.parent_world.x, bone.parent_world.y, bone.parent_world.z, bone.parent_world.w});
        payload.vec3(bone.fixed_axis);
    }
    payload.size(gesture.drag_main);
    payload.text(gesture.drag_controller.name);
    write_a_transform(payload, gesture.drag_controller.key_space);
    payload.vec4(Vec4{gesture.drag_controller.parent_world.x, gesture.drag_controller.parent_world.y,
                      gesture.drag_controller.parent_world.z, gesture.drag_controller.parent_world.w});
    payload.vec3(gesture.drag_controller.pivot);
    payload.vec3(gesture.drag_controller.parent_origin);
    payload.flag(gesture.drags_a_controller);
    payload.flag(gesture.drags_camera);
    payload.i64(gesture.camera_drag_start.frame);
    payload.vec3(gesture.camera_drag_start.look_at);
    payload.vec4(Vec4{gesture.camera_drag_start.rotation.x, gesture.camera_drag_start.rotation.y,
                      gesture.camera_drag_start.rotation.z, gesture.camera_drag_start.rotation.w});
    payload.f32(gesture.camera_drag_start.distance);
    payload.f32(gesture.camera_drag_start.fov_degrees);
    payload.flag(gesture.camera_drag_start.perspective);
    payload.vec3(gesture.camera_drag_start.eye);
    payload.i64(view.selection().model_identity);
    payload.identity(view.selection().bones.identity());
    payload.text(view.selection().controller);
    payload.flag(view.attached());
    payload.flag(view.editor_camera().active);
    payload.vec3(view.editor_camera().pivot);
    payload.f32(view.editor_camera().yaw);
    payload.f32(view.editor_camera().pitch);
    payload.f32(view.editor_camera().roll);
    payload.f32(view.editor_camera().distance);
    payload.f32(view.editor_camera().fov_degrees);
    payload.flag(view.editor_camera().perspective);
    payload.flag(view.candidate().camera.held);
    payload.i64(view.candidate().camera.camera.frame);
    payload.vec3(view.candidate().camera.camera.look_at);
    payload.vec4(Vec4{view.candidate().camera.camera.rotation.x, view.candidate().camera.camera.rotation.y,
                      view.candidate().camera.camera.rotation.z, view.candidate().camera.camera.rotation.w});
    payload.f32(view.candidate().camera.camera.distance);
    payload.f32(view.candidate().camera.camera.fov_degrees);
    payload.flag(view.candidate().camera.camera.perspective);
    payload.vec3(view.candidate().camera.camera.eye);
    payload.vec4(Vec4{gesture.local_basis.x, gesture.local_basis.y, gesture.local_basis.z, gesture.local_basis.w});
    payload.f32(gesture.drag_pointer_x);
    payload.f32(gesture.drag_pointer_y);
    payload.i64(gesture.drag_width);
    payload.i64(gesture.drag_height);
    payload.flag(gesture.drag_pointer_known);
    payload.text(gesture.numeric_text);
    session::write_candidate_bytes(payload, gesture.candidate_before_drag);
    payload.flag(gesture.candidate_saved);
    return merkle_identity("gizmo.drag", nullptr, 0, payload.value());
}

} // namespace gizmo_detail

GizmoMachine &gizmo_machine() {
    static GizmoMachine machine;
    return machine;
}

}
}
