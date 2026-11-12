#include "operators_next/gizmo_machine.h"

#include "core/merkle.h"
#include "eval/ik_apply.h"
#include "io/json_writer.h"
#include "operators_next/derived_store.h"
#include "operators_next/gizmo_machine_detail.h"
#include "operators_next/values.h"
#include "core/editor_camera.h"
#include "session/model_assets.h"

#include <cstddef>
#include <string>
#include <utility>

namespace mmdm {
namespace operators {

namespace gizmo_detail {

FrameIndex the_frame_the_gesture_stands_on(const EditData &edit, const session::View &view) {
    if (view.gesture().frame >= 0)
        return static_cast<FrameIndex>(view.gesture().frame);
    const int recorded = edit.project().viewport().frame;
    if (recorded >= 0)
        return static_cast<FrameIndex>(recorded);
    return the_frame_this_session_stands_on(edit, view);
}

session::SceneCamera the_scene_camera_at(const EditData &edit, const session::View &view, FrameIndex frame) {
    if (const GestureOverrideCamera *candidate = view.candidate().camera_at();
        candidate != nullptr && candidate->camera.frame == frame)
        return session::SceneCamera{candidate->camera, false, "candidate"};
    return session::scene_camera_at(edit.camera_keys(), edit.camera_source(), frame);
}

session::SceneCamera the_camera_the_viewport_looks_through(const EditData &edit, const session::View &view,
                                                           FrameIndex frame) {
    if (view.attached() || !view.editor_camera().active)
        return the_scene_camera_at(edit, view, frame);
    session::SceneCamera out;
    out.camera = editor_camera_parameters(view.editor_camera(), frame);
    out.from_track = false;
    out.source = "editor-camera";
    return out;
}

const SkeletonEvaluator &the_machine_at(const EditData &edit, const session::View &view, FrameIndex frame) {
    DerivedStore &derived = the_derived_store();
    derived.the_pose_at(edit, view, frame);
    return *derived.the_rig_machine();
}

const std::vector<ModelEvaluation> &the_pose_before_write_back(const EditData &edit, const session::View &view,
                                                               FrameIndex frame) {
    return the_machine_at(edit, view, frame).poses_before_write_back();
}

std::size_t the_model_the_selection_stands_on(const EditData &edit, const session::View &view) {
    return the_current_model(edit, view).index;
}

const ModelAsset *the_standing_asset(const EditData &edit, const session::View &view) {
    const std::size_t model = the_model_the_selection_stands_on(edit, view);
    return model < edit.models() ? the_asset_of(edit, model) : nullptr;
}

Quat the_parent_world_rotation(const EditData &edit, const session::View &view, FrameIndex frame, BoneIndex bone) {
    const std::size_t model = the_model_the_selection_stands_on(edit, view);
    const ModelAsset *asset = model < edit.models() ? the_asset_of(edit, model) : nullptr;
    const std::vector<ModelEvaluation> &poses = the_pose_before_write_back(edit, view, frame);
    if (asset == nullptr || model >= poses.size() || bone < 0)
        return Quat{};
    const ModelEvaluation &evaluated = poses[model];
    const DeformSkeleton &skeleton = asset->skeleton;
    if (static_cast<std::size_t>(bone) >= skeleton.bones.size() ||
        static_cast<std::size_t>(bone) >= evaluated.bones.size())
        return Quat{};
    const BoneIndex parent = skeleton.bones[static_cast<std::size_t>(bone)].parent;
    if (parent >= 0 && static_cast<std::size_t>(parent) < evaluated.bones.size())
        return quat_normalize(quat_from_mat4(evaluated.bones[static_cast<std::size_t>(parent)].world));
    const BonePose &pose = evaluated.bones[static_cast<std::size_t>(bone)];
    return quat_normalize(quat_mul(quat_from_mat4(pose.world), quat_conjugate(quat_from_mat4(pose.local))));
}

bool the_pixel_ray(const EditData &edit, const session::View &view, FrameIndex frame, float px, float py,
                   session::Ray *out, std::string *error) {
    const ViewportSite &site = view.gesture().site;
    if (!site.known()) {
        if (error != nullptr)
            *error = "[FAIL] gizmo: the pixels used for picking are " + std::to_string(site.width) + "x" +
                     std::to_string(site.height) +
                     " (both width and height must be > 0) - without pixels there is no ray."
                     " the only source on the window path is the VIEWPORT WIDGET'S OWN width()/height(), handed in with"
                     " each gesture";
        return false;
    }
    const float aspect = site.aspect();
    const CameraParameters camera = the_camera_the_viewport_looks_through(edit, view, frame).camera;
    if (!viewport_pixel_ray(camera, aspect, site.width, site.height, px, py, out, error)) {
        if (error != nullptr)
            *error = "[FAIL] gizmo: no ray for pixel (" + json::number(px) + ", " + json::number(py) + "): " + *error;
        return false;
    }
    return true;
}

Vec3 the_world_translation(const Mat4 &matrix) { return Vec3{matrix.m[3], matrix.m[7], matrix.m[11]}; }

std::string the_transform_text(const Mat4 &matrix) {
    std::string out;
    for (int i = 0; i < 16; i++)
        out += (i == 0 ? "" : ",") + json::number(matrix.m[i]);
    return out;
}

session::GizmoHandleFamilyReading the_families_to_draw(const EditData &edit, const session::View &view) {
    session::GizmoHandleFamilyReading reading;
    const std::size_t model = the_model_the_selection_stands_on(edit, view);
    const ModelAsset *asset = model < edit.models() ? the_asset_of(edit, model) : nullptr;
    if (asset != nullptr) {
        const DeformSkeleton &skeleton = asset->skeleton;
        for (const BoneIndex bone : view.selection().bones) {
            if (bone < 0 || static_cast<std::size_t>(bone) >= skeleton.bones.size())
                continue;
            const Bone &one = skeleton.bones[static_cast<std::size_t>(bone)];
            reading.selected += 1;
            reading.can_translate += session::the_bone_can_be_translated(one) ? 1 : 0;
            reading.can_rotate += session::the_bone_can_be_rotated(one) ? 1 : 0;
        }
    }
    const bool the_controller_carries_no_bit = view.selection().bones.empty() && !view.selection().controller.empty();
    reading.translate_drawn = the_controller_carries_no_bit || reading.can_translate > 0;
    reading.rotate_drawn = the_controller_carries_no_bit || reading.can_rotate > 0;
    reading.families_drawn = (reading.translate_drawn ? 1 : 0) + (reading.rotate_drawn ? 1 : 0);
    return reading;
}

bool the_hit_request_of(const EditData &edit, const session::View &view, FrameIndex frame, const ViewportSite &site,
                        session::GizmoHandleMode mode, session::GizmoHitRequest *out, std::string *error) {
    if (!site.known()) {
        if (error != nullptr)
            *error = "[FAIL] gizmo: the pixels used for the handles are " + std::to_string(site.width) + "x" +
                     std::to_string(site.height) +
                     " (both width and height must be > 0) - without a pixel pair there is no screen geometry";
        return false;
    }
    if (view.selection().empty()) {
        if (error != nullptr)
            *error = "[FAIL] gizmo hit: no bone is selected yet - the origin of the handle is the world position of"
                     " that bone, pick/select a bone first and only then read the handles";
        return false;
    }
    const std::size_t model = the_model_the_selection_stands_on(edit, view);
    const ModelAsset *asset = model < edit.models() ? the_asset_of(edit, model) : nullptr;
    const std::vector<ModelEvaluation> &rows = the_pose_before_write_back(edit, view, frame);
    const CameraViewProjection matrices =
        camera_view_projection(the_camera_the_viewport_looks_through(edit, view, frame).camera, site.aspect());
    session::GizmoHitRequest request;
    request.view = matrices.view;
    request.projection = matrices.projection;
    request.width = site.width;
    request.height = site.height;
    request.mode = mode;
    if (!view.selection().controller.empty()) {
        Vec3 pivot;
        const MotionValue *motion = edit.motion_of(model);
        if (asset == nullptr || motion == nullptr || model >= rows.size() ||
            !controller_world_position(model, *asset, *motion, rows[model], frame, view.candidate(),
                                       view.selection().controller, &pivot)) {
            if (error != nullptr)
                *error = "[FAIL] gizmo hit: the selected controller '" + view.selection().controller +
                         "' has no position on this frame";
            return false;
        }
        request.pivot = pivot;
        if (view.gesture().grab_spec.space == session::GizmoSpace::Local)
            request.basis = view.gesture().drag_controller.parent_world;
        *out = request;
        return true;
    }
    if (asset == nullptr || model >= rows.size()) {
        if (error != nullptr)
            *error = "[FAIL] gizmo: the current model index " + std::to_string(model) +
                     " is out of range: the scene has " + std::to_string(edit.models()) + " model instance(s)";
        return false;
    }
    const int selected = view.selection().main_bone();
    const DeformSkeleton &skeleton = asset->skeleton;
    if (selected < 0 || static_cast<std::size_t>(selected) >= rows[model].bones.size() ||
        static_cast<std::size_t>(selected) >= skeleton.bones.size()) {
        if (error != nullptr)
            *error = "[FAIL] gizmo hit: the selected bone index " + std::to_string(selected) + " is out of range";
        return false;
    }
    request.pivot = the_world_translation(rows[model].bones[static_cast<std::size_t>(selected)].world);
    if (view.gesture().grab_spec.space == session::GizmoSpace::Local) {
        const BoneIndex parent = skeleton.bones[static_cast<std::size_t>(selected)].parent;
        if (parent >= 0 && static_cast<std::size_t>(parent) < rows[model].bones.size())
            request.basis = quat_normalize(quat_from_mat4(rows[model].bones[static_cast<std::size_t>(parent)].world));
    }
    *out = request;
    return true;
}

session::GizmoHandleGeometry the_handle_geometry_of(const EditData &edit, const session::View &view, FrameIndex frame,
                                                    const ViewportSite &site, session::GizmoHandleMode mode) {
    session::GizmoHitRequest request;
    std::string why;
    if (!the_hit_request_of(edit, view, frame, site, mode, &request, &why)) {
        session::GizmoHandleGeometry failed;
        failed.error = why;
        return failed;
    }
    return session::gizmo_handle_geometry(request);
}

session::GizmoGesture the_gesture_after_the_drag_let_go(const session::GizmoGesture &gesture) {
    session::GizmoGesture next = gesture;
    next.dragging = false;
    next.drag_armed = false;
    next.transform = session::GizmoTransform{};
    next.drag_start = session::GizmoTransform{};
    next.drag_bones.clear();
    next.drag_main = 0;
    next.drags_a_controller = false;
    next.drags_the_camera = false;
    next.drag_controller = session::GizmoDragController{};
    next.group.clear();
    next.candidate_seed_bone = -1;
    next.candidate_seed_pose_sha256.clear();
    next.candidate_seed_bone_world.clear();
    return next;
}

namespace {

void write_a_transform(CanonicalBytes &out, const session::GizmoTransform &transform) {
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

Identity the_drag_key_of(const session::GizmoGesture &gesture, const session::View &view, float px, float py) {
    CanonicalBytes payload;
    payload.i64(gesture.site.width);
    payload.i64(gesture.site.height);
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
    write_a_transform(payload, gesture.drag_start);
    payload.vec4(Vec4{gesture.drag_parent_world.x, gesture.drag_parent_world.y, gesture.drag_parent_world.z,
                      gesture.drag_parent_world.w});
    payload.size(gesture.drag_bones.size());
    for (const session::GizmoDragBone &bone : gesture.drag_bones) {
        payload.i64(bone.bone);
        write_a_transform(payload, bone.key_space);
        payload.vec4(Vec4{bone.parent_world.x, bone.parent_world.y, bone.parent_world.z, bone.parent_world.w});
    }
    payload.size(gesture.drag_main);
    payload.text(gesture.drag_controller.name);
    write_a_transform(payload, gesture.drag_controller.key_space);
    payload.vec4(Vec4{gesture.drag_controller.parent_world.x, gesture.drag_controller.parent_world.y,
                      gesture.drag_controller.parent_world.z, gesture.drag_controller.parent_world.w});
    payload.vec3(gesture.drag_controller.pivot);
    payload.vec3(gesture.drag_controller.parent_origin);
    payload.flag(gesture.drags_a_controller);
    payload.flag(gesture.drags_the_camera);
    payload.i64(gesture.camera_drag_start.frame);
    payload.vec3(gesture.camera_drag_start.look_at);
    payload.vec3(gesture.camera_drag_start.angle);
    payload.f32(gesture.camera_drag_start.distance);
    payload.f32(gesture.camera_drag_start.fov_degrees);
    payload.flag(gesture.camera_drag_start.perspective);
    payload.vec3(gesture.camera_drag_start.eye);
    payload.i64(view.selection().model_identity);
    payload.size(view.selection().bones.size());
    for (BoneIndex bone : view.selection().bones)
        payload.i64(bone);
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
    payload.vec3(view.candidate().camera.camera.angle);
    payload.f32(view.candidate().camera.camera.distance);
    payload.f32(view.candidate().camera.camera.fov_degrees);
    payload.flag(view.candidate().camera.camera.perspective);
    payload.vec3(view.candidate().camera.camera.eye);
    return merkle_identity("gizmo.drag", nullptr, 0, payload.value());
}

} // namespace gizmo_detail

GizmoMachine &the_gizmo_machine() {
    static GizmoMachine the_machine;
    return the_machine;
}

}
}
