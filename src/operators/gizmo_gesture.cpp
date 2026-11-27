#include "operators/gizmo_machine.h"

#include "core/log_line.h"
#include "core/math.h"
#include "core/sha256.h"
#include "eval/ik_apply.h"
#include "core/text_builder.h"
#include "eval/key_space.h"
#include "eval/motion_edit.h"
#include "eval/motion_sampler.h"
#include "operators/derived_store.h"
#include "operators/gizmo_machine_detail.h"
#include "operators/values.h"
#include "operators/world.h"
#include "session/gizmo.h"
#include "session/gizmo_gesture.h"
#include "session/model_assets.h"
#include "session/selection.h"
#include "session/view_write.h"

#include <cstddef>
#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace operators {

namespace {

using session::GizmoBoneKey;
using session::GizmoDragBone;
using session::GizmoDragController;
using values::GizmoDragOutcome;
using values::GizmoDragRequest;
using session::GizmoDragSpec;
using session::GizmoGesture;
using values::GizmoHandleMode;
using values::GizmoKeySpace;
using values::GizmoTransform;
using session::Ray;
using session::Selection;
using session::View;

struct ModelHere {
    std::size_t index = 0;
    const ModelValue *value = nullptr;
    const ModelAsset *asset = nullptr;
};

//   One selected bone this gesture does not apply to, and which rule said so.
struct SkippedBone {
    std::string name;
    session::GestureScope why = session::GestureScope::Applies;
    Vec3 own_axis;
};

std::size_t model_index(const EditData &edit, const View &view) {
    return gizmo_detail::model_selection_stands_on(edit, view);
}

ModelHere model(const EditData &edit, const View &view) {
    ModelHere out;
    out.index = model_index(edit, view);
    out.value = edit.model_at(out.index);
    out.asset = out.index < edit.models() ? asset_of(edit, out.index) : nullptr;
    return out;
}

const ModelEvaluation *model_pose(const std::vector<ModelEvaluation> &poses, std::size_t model) {
    return model < poses.size() ? &poses[model] : nullptr;
}

void write_model_out_of_range(TextBuilder &out, const EditData &edit, const View &view) {
    const std::size_t index = model_index(edit, view);
    if (index >= edit.models()) {
        out.literal("[FAIL] gizmo: this session stands on no model (nothing is selected, and a gesture works on the"
                    " model the selection stands on): the scene has ")
            .integer(static_cast<long long>(edit.models()))
            .literal(" model instance(s) - name one of them first");
        return;
    }
    out.literal("[FAIL] gizmo: the current model index ")
        .integer(static_cast<long long>(index))
        .literal(" is out of range: the scene has ")
        .integer(static_cast<long long>(edit.models()))
        .literal(" model instance(s)");
}

FrameIndex frame_of(const EditData &edit, const View &view) {
    return gizmo_detail::frame_gesture_stands_on(edit, view);
}

//   The pointer landed on the frame the session stands on; a gesture nobody landed on stays where the document put it.
void land_on_displayed_frame(const EditData &edit, const View &view, GizmoGesture &gesture) {
    const int displayed = display_frame(edit, view);
    if (displayed >= 0)
        gesture.frame = displayed;
}

bool ensure_frame(const EditData &edit, const View &view, GizmoGesture &gesture, FrameIndex *frame) {
    if (gesture.frame < 0)
        gesture.frame = static_cast<int>(frame_of(edit, view));
    *frame = static_cast<FrameIndex>(gesture.frame);
    return true;
}

//   The pose this frame shows, through the store: the world is a cache and the gesture's candidate enters the frame
//   key, so a step that lands no new candidate costs one comparison.
void evaluate_at(const EditData &edit, const View &view, FrameIndex frame) { world_stands_on_frame(edit, view, frame); }

std::string pose_digest_at(const EditData &edit, const View &view, FrameIndex frame, int bone,
                           std::string *bone_world) {
    const std::vector<ModelEvaluation> &rows = gizmo_detail::pose_before_write_back(edit, view, frame);
    Sha256 hash;
    for (const ModelEvaluation &row : rows) {
        for (const BonePose &pose : row.bones)
            hash.update(pose.world.m, sizeof(pose.world.m));
    }
    if (bone_world != nullptr) {
        Mat4 world = Mat4{};
        const std::size_t model = model_index(edit, view);
        if (model < rows.size() && bone >= 0 && static_cast<std::size_t>(bone) < rows[model].bones.size())
            world = rows[model].bones[static_cast<std::size_t>(bone)].world;
        *bone_world = gizmo_detail::transform_text(world);
    }
    return hash.hex_digest();
}

Vec3 camera_forward(const CameraParameters &camera, float aspect) {
    const CameraViewProjection projection = camera_view_projection(camera, aspect);
    const Mat4 world = mat4_inverse_rigid(projection.view);
    return normalize(mat4_transform_direction(world, Vec3{0.0f, 0.0f, 1.0f}));
}

bool gesture_may_begin(const View &view, GestureStep &result) {
    if (!view.playing())
        return true;
    result.ok = false;
    result.problem =
        "[FAIL] gizmo: the PLAYBACK is RUNNING - a gesture writes the pose of the frame it was started on, and the"
        " playback has walked the frame away from under it, so it cannot start (stop the playback first); nothing was"
        " grabbed and no candidate pose is held";
    return false;
}

CameraParameters framing_now(const EditData &edit, const View &view, FrameIndex frame) {
    return scene_camera_at(edit, view, frame).camera;
}

//   Where one controller of the model the selection stands on stands this frame: the bindings of this frame are part of
//   the answer, because a controller that hangs on another model's bone stands there and not where its capture bone
//   would put it. The marker, the handle and the drag all read this one point.
bool controller_position_at(const EditData &edit, const View &view, FrameIndex frame, const std::string &name,
                            Vec3 *out) {
    const ModelHere here = model(edit, view);
    const SkeletonEvaluator &machine = gizmo_detail::machine_at(edit, view, frame);
    const ModelEvaluation *evaluated = model_pose(machine.results(), here.index);
    if (here.asset == nullptr || here.value == nullptr || evaluated == nullptr)
        return false;
    const HangingControllerWorld hanging =
        HangingControllerWorld::of(gizmo_detail::pose_before_write_back(edit, view, frame), machine, here.index);
    return controller_world_position(here.value->model_identity(), *here.asset, here.value->motion(),
                                     planned_controllers_of(*here.asset), *evaluated, frame, view.candidate(), name,
                                     out, nullptr, &hanging);
}

//   One drag bone's key-space numbers: the world delta each bone reads through its own parent's rotation.
GizmoKeySpace key_space_of(const GizmoDragOutcome &outcome, const GizmoDragBone &bone) {
    return values::gizmo_key_space(bone.key_space, outcome, bone.parent_world);
}

void say_step(GestureStep &result, const GizmoGesture &gesture) {
    result.moved_bones = gesture.drags_camera ? 0 : (gesture.drags_a_controller ? 0 : gesture.group.size());
    result.axis_name = gesture.move_axis_name;
    result.amount = gesture.move_amount;
    result.snapped = gesture.move_snapped;
    result.controller = gesture.drag_controller.name;
    result.moved_camera = gesture.drags_camera;
}

//   One bone key-space number from a drag outcome, with the bone's name for the answer.
GizmoBoneKey a_moved_bone(const EditData &edit, const View &view, const GizmoDragBone &dragged,
                          const GizmoTransform &transform) {
    GizmoBoneKey entry;
    entry.bone = dragged.bone;
    entry.transform = transform;
    const ModelAsset *asset = gizmo_detail::standing_asset(edit, view);
    if (asset != nullptr && entry.bone >= 0 && static_cast<std::size_t>(entry.bone) < asset->skeleton.bones.size())
        entry.bone_name = asset->skeleton.bones[static_cast<std::size_t>(entry.bone)].name;
    return entry;
}

bool begin_camera_drag(const EditData &edit, const View &view, GizmoGesture &gesture, const ViewportSite &site,
                       const GizmoDragSpec &spec, const Ray &ray, GestureStep &result) {
    if (!gesture_may_begin(view, result))
        return false;
    const FrameIndex frame = static_cast<FrameIndex>(gesture.frame >= 0 ? gesture.frame : frame_of(edit, view));
    gesture.camera_drag_start = framing_now(edit, view, frame);
    gesture.drags_camera = true;
    gesture.drag_spec = spec;
    gesture.drag_request = GizmoDragRequest{};
    gesture.drag_request.handle = spec.handle;
    gesture.drag_request.space = spec.space;
    gesture.drag_request.constraint = spec.constraint;
    gesture.drag_request.snap = spec.snap;
    gesture.drag_request.pivot = gesture.camera_drag_start.look_at;
    gesture.drag_request.basis = Quat{};
    gesture.drag_request.start_ray = ray;
    gesture.drag_request.view_forward =
        camera_forward(camera_viewport_looks_through(edit, view, frame).camera, site.aspect());
    gesture.transform = GizmoTransform{gesture.camera_drag_start.look_at, gesture.camera_drag_start.rotation};
    gesture.drag_start = gesture.transform;
    gesture.group.clear();
    gesture.drag_bones.clear();
    gesture.drags_a_controller = false;
    gesture.drag_controller = GizmoDragController{};
    gesture.candidate_seed_bone = -1;
    gesture.candidate_seed_pose_sha256.clear();
    gesture.candidate_seed_bone_world.clear();
    gesture.dragging = true;
    result.moved_camera = true;
    result.moved_bones = 0;
    result.axis_name = values::gizmo_handle_name(spec.handle);
    result.amount = 0.0f;
    result.snapped = false;
    return true;
}

//   The pose a drag writes into: the candidate this model already holds, placed on this frame, so the channel a drag
//   of the other kind left there is still held when this one moves its own. Another model's candidate is dropped:
//   its bone numbers are another skeleton's.
GestureOverride candidate_a_drag_holds(const View &view, const GizmoGesture &gesture) {
    const int identity = view.selection().model_identity;
    const GestureOverride held = view.candidate().belongs_to(identity) ? view.candidate() : GestureOverride{};
    return held.placed_on(static_cast<FrameIndex>(gesture.frame), identity);
}

//   The candidate a drag started on: the one it holds now with its own channel put back to the number the drag began
//   with. The other channel was never the drag's to change, so a key that replaces the drag leaves it where it stands.
GestureOverride candidate_a_drag_started_from(const View &view, const GizmoGesture &gesture) {
    GestureOverride candidate = candidate_a_drag_holds(view, gesture);
    if (gesture.drags_camera) {
        GestureOverrideCamera entry;
        entry.held = true;
        entry.camera = gesture.camera_drag_start;
        candidate.put_camera(entry);
        return candidate;
    }
    const bool rotates = values::gizmo_handle_is_rotate(gesture.drag_spec.handle);
    if (gesture.drags_a_controller) {
        GestureOverrideController entry;
        if (const GestureOverrideController *held = candidate.controller_at(gesture.drag_controller.name))
            entry = *held;
        entry.name = gesture.drag_controller.name;
        if (rotates) {
            entry.has_rotation = true;
            entry.rotation = gesture.drag_controller.key_space.rotate;
        } else {
            entry.has_position = true;
            entry.position = gesture.drag_controller.key_space.translate;
        }
        candidate.put_controller(entry);
        return candidate;
    }
    for (const GizmoDragBone &one : gesture.drag_bones) {
        GestureOverrideBone entry;
        if (const GestureOverrideBone *held = candidate.at(one.bone))
            entry = *held;
        entry.bone = one.bone;
        if (rotates) {
            entry.has_rotation = true;
            entry.rotation = one.key_space.rotate;
        } else {
            entry.has_translation = true;
            entry.translation = one.key_space.translate;
        }
        candidate.put(entry);
    }
    return candidate;
}

bool hold_controller_candidate(const EditData &edit, const View &view, GizmoGesture &gesture, View &next,
                               GestureStep &result) {
    const bool rotates = values::gizmo_handle_is_rotate(gesture.drag_spec.handle);
    GestureOverride candidate = candidate_a_drag_holds(view, gesture);
    GestureOverrideController entry;
    if (const GestureOverrideController *held = candidate.controller_at(gesture.drag_controller.name); held != nullptr)
        entry = *held;
    entry.name = gesture.drag_controller.name;
    if (rotates) {
        entry.has_rotation = true;
        entry.rotation = gesture.controller_value.rotate;
    } else {
        entry.has_position = true;
        entry.position = gesture.controller_value.translate;
    }
    candidate.put_controller(entry);
    next = session::write_candidate(next, candidate);
    (void)edit;
    (void)result;
    return true;
}

bool begin_controller_drag(const EditData &edit, const View &view, GizmoGesture &gesture, const ViewportSite &site,
                           const GizmoDragSpec &spec, const Ray &ray, GestureStep &result) {
    if (!gesture_may_begin(view, result))
        return false;
    gesture.drags_camera = false;
    const ModelHere here = model(edit, view);
    if (here.asset == nullptr || here.value == nullptr) {
        result.ok = false;
        TextBuilder why;
        write_model_out_of_range(why, edit, view);
        result.problem = why.take();
        return false;
    }
    const FrameIndex frame = static_cast<FrameIndex>(gesture.frame >= 0 ? gesture.frame : frame_of(edit, view));
    const std::string name = view.selection().controller;
    const PlannedControllers planned = planned_controllers_of(*here.asset);
    const ControllerReading reading = read_controller_value(*here.asset, here.value->motion(), planned, name, frame);
    if (reading.place.kind != ControllerKind::Controller) {
        result.ok = false;
        result.problem = TextBuilder()
                             .literal("[FAIL] gizmo: the selected controller '")
                             .literal(name)
                             .literal("' is not a non-bone controller of this motion any more (its value would have"
                                      " nowhere to live) - nothing was started")
                             .take();
        return false;
    }
    Vec3 pivot;
    if (!controller_position_at(edit, view, frame, name, &pivot)) {
        result.ok = false;
        result.problem = TextBuilder()
                             .literal("[FAIL] gizmo: the controller '")
                             .literal(name)
                             .literal("' has no position on frame ")
                             .integer(static_cast<int>(frame))
                             .literal(" - a drag needs a point to stand on")
                             .take();
        return false;
    }
    gesture.drag_spec = spec;
    gesture.drag_bones.clear();
    gesture.drag_main = 0;
    gesture.group.clear();
    gesture.drags_a_controller = true;
    gesture.drag_controller = GizmoDragController{};
    gesture.drag_controller.name = name;
    gesture.drag_controller.key_space = GizmoTransform{
        reading.value, Quat{reading.rotation.x, reading.rotation.y, reading.rotation.z, reading.rotation.w}};
    gesture.drag_controller.pivot = pivot;
    //   The space the value is written in: the bone the controller hangs on this frame when it hangs on one, its own
    //   capture bone otherwise. A world delta becomes a key delta by that one rotation, so the drag's two ends read the
    //   same space the candidate is read back in.
    const SkeletonEvaluator &machine = gizmo_detail::machine_at(edit, view, frame);
    const HangingControllerWorld hanging =
        HangingControllerWorld::of(gizmo_detail::pose_before_write_back(edit, view, frame), machine, here.index);
    Mat4 space;
    gesture.drag_controller.parent_world = Quat{};
    gesture.drag_controller.parent_origin = Vec3{};
    if (hanging.world_of(name, &space)) {
        gesture.drag_controller.parent_world = quat_normalize(quat_from_mat4(space));
        gesture.drag_controller.parent_origin = Vec3{space.m[3], space.m[7], space.m[11]};
    } else {
        const BoneIndex parent =
            reading.parent_bone.empty() ? static_cast<BoneIndex>(-1) : here.asset->skeleton.find(reading.parent_bone);
        const ModelEvaluation *evaluated = model_pose(machine.results(), here.index);
        if (parent >= 0 && evaluated != nullptr && static_cast<std::size_t>(parent) < evaluated->bones.size()) {
            const Mat4 &world = evaluated->bones[static_cast<std::size_t>(parent)].world;
            gesture.drag_controller.parent_world = quat_normalize(quat_from_mat4(world));
            gesture.drag_controller.parent_origin = Vec3{world.m[3], world.m[7], world.m[11]};
        }
    }
    gesture.drag_start = gesture.drag_controller.key_space;
    gesture.drag_parent_world = gesture.drag_controller.parent_world;
    gesture.transform = gesture.drag_start;
    gesture.controller_value = gesture.drag_start;
    gesture.candidate_seed_bone = -1;
    gesture.candidate_seed_pose_sha256 = pose_digest_at(edit, view, frame, -1, &gesture.candidate_seed_bone_world);
    gesture.drag_request = GizmoDragRequest{};
    gesture.drag_request.handle = spec.handle;
    gesture.drag_request.space = spec.space;
    gesture.drag_request.constraint = spec.constraint;
    gesture.drag_request.snap = spec.snap;
    gesture.drag_request.pivot = pivot;
    gesture.drag_request.start = gesture.drag_start;
    gesture.drag_request.start_ray = ray;
    gesture.drag_request.view_forward =
        camera_forward(camera_viewport_looks_through(edit, view, frame).camera, site.aspect());
    if (spec.space == values::GizmoSpace::Local)
        gesture.drag_request.basis = gesture.drag_controller.parent_world;
    gesture.dragging = true;
    result.moved_bones = 0;
    result.controller = name;
    result.axis_name = values::gizmo_handle_name(spec.handle);
    return true;
}

//   The names of the selected bones this gesture does not apply to, and why: the bits a bone carries, or the one fixed
//   axis a bone writes down for itself.
void write_skipped(TextBuilder &out, bool rotates, const std::vector<SkippedBone> &skipped) {
    std::size_t by_axis = 0;
    for (const SkippedBone &one : skipped)
        by_axis += one.why == session::GestureScope::AnotherAxis ? 1 : 0;
    const std::size_t by_bits = skipped.size() - by_axis;
    const auto write_names = [&out, &skipped](bool the_axis_ones) {
        bool first = true;
        for (const SkippedBone &one : skipped) {
            if ((one.why == session::GestureScope::AnotherAxis) != the_axis_ones)
                continue;
            out.literal(first ? "'" : ", '").literal(one.name).literal("'");
            first = false;
        }
    };
    if (by_bits != 0) {
        write_names(false);
        out.literal(" (their own bits do not say '").literal(rotates ? "can be rotated" : "can be moved").literal("')");
    }
    if (by_axis != 0) {
        if (by_bits != 0)
            out.literal(", and ");
        write_names(true);
        out.literal(" (they only turn around their own fixed axis)");
    }
}

bool begin_bone_drag(const EditData &edit, const View &view, GizmoGesture &gesture, const ViewportSite &site,
                     const GizmoDragSpec &spec, const Ray &ray, GestureStep &result) {
    if (!gesture_may_begin(view, result))
        return false;
    gesture.drags_camera = false;
    if (view.selection().bones.empty()) {
        result.ok = false;
        result.problem = "[FAIL] gizmo: no bone is selected at begin_drag (the state machine is out of step)";
        return false;
    }
    if (edit.models() == 0) {
        result.ok = false;
        result.problem = "[FAIL] gizmo: the session has no model instance";
        return false;
    }
    const FrameIndex frame = static_cast<FrameIndex>(gesture.frame >= 0 ? gesture.frame : frame_of(edit, view));
    const std::vector<ModelEvaluation> &edit_poses = gizmo_detail::pose_before_write_back(edit, view, frame);
    const ModelHere here = model(edit, view);
    const ModelEvaluation *evaluated = model_pose(edit_poses, here.index);
    if (here.asset == nullptr || evaluated == nullptr) {
        result.ok = false;
        TextBuilder why;
        write_model_out_of_range(why, edit, view);
        result.problem = why.take();
        return false;
    }
    const ModelEvaluation &evaluated_bones = *evaluated;
    const int selected = view.selection().main_bone();
    const DeformSkeleton &skeleton = here.asset->skeleton;
    if (selected < 0 || static_cast<std::size_t>(selected) >= evaluated_bones.bones.size() ||
        static_cast<std::size_t>(selected) >= skeleton.bones.size()) {
        result.ok = false;
        result.problem = TextBuilder()
                             .literal("[FAIL] gizmo: the selected bone index ")
                             .integer(selected)
                             .literal(" is out of range")
                             .take();
        return false;
    }
    const bool rotates = values::gizmo_handle_is_rotate(spec.handle);
    gesture.drag_spec = spec;
    gesture.drag_bones.clear();
    gesture.drag_main = 0;
    const BonePose &pose = evaluated_bones.bones[static_cast<std::size_t>(selected)];
    const Bone &selected_bone = skeleton.bones[static_cast<std::size_t>(selected)];
    gesture.drag_request = GizmoDragRequest{};
    gesture.drag_request.handle = spec.handle;
    gesture.drag_request.space = spec.space;
    gesture.drag_request.constraint = spec.constraint;
    gesture.drag_request.snap = spec.snap;
    gesture.drag_request.pivot = gizmo_detail::world_translation(pose.world);
    gesture.drag_request.start = GizmoTransform{key_space_translate(pose), key_space_rotation(pose)};
    gesture.drag_request.start_ray = ray;
    gesture.drag_request.view_forward =
        camera_forward(camera_viewport_looks_through(edit, view, frame).camera, site.aspect());
    if (spec.space == values::GizmoSpace::Local) {
        if (selected_bone.parent >= 0 &&
            static_cast<std::size_t>(selected_bone.parent) < evaluated_bones.bones.size()) {
            gesture.drag_request.basis = quat_normalize(
                quat_from_mat4(evaluated_bones.bones[static_cast<std::size_t>(selected_bone.parent)].world));
        }
    }
    if (rotates) {
        bool named = false;
        values::gizmo_rotation_axis(gesture.drag_request, &named);
        const Vec3 fixed_axis = session::fixed_axis_of(selected_bone);
        if (!named && length(fixed_axis) > 0.0f) {
            gesture.drag_request.turn_around =
                values::gizmo_world_axis(fixed_axis, gizmo_detail::parent_world_rotation(edit, view, frame, selected));
        }
    }
    const Vec3 gesture_axis = rotates ? values::gizmo_rotation_axis(gesture.drag_request) : Vec3{};
    std::vector<SkippedBone> skipped;
    view.selection().bones.for_each([&](const BoneIndex bone) {
        if (bone < 0 || static_cast<std::size_t>(bone) >= evaluated_bones.bones.size() ||
            static_cast<std::size_t>(bone) >= skeleton.bones.size())
            return;
        const Bone &one = skeleton.bones[static_cast<std::size_t>(bone)];
        const Quat parent_world = gizmo_detail::parent_world_rotation(edit, view, frame, bone);
        const session::GestureScope scope =
            session::gesture_scope_of(one, rotates, values::gizmo_key_axis(gesture_axis, parent_world));
        if (scope != session::GestureScope::Applies) {
            SkippedBone one_skipped;
            one_skipped.name = one.name;
            one_skipped.why = scope;
            one_skipped.own_axis = values::gizmo_world_axis(session::fixed_axis_of(one), parent_world);
            skipped.push_back(std::move(one_skipped));
            return;
        }
        GizmoDragBone entry;
        entry.bone = bone;
        const BonePose &bone_pose = evaluated_bones.bones[static_cast<std::size_t>(bone)];
        entry.key_space = GizmoTransform{key_space_translate(bone_pose), key_space_rotation(bone_pose)};
        entry.parent_world = parent_world;
        if (bone == selected)
            gesture.drag_main = gesture.drag_bones.size();
        gesture.drag_bones.push_back(entry);
    });
    if (gesture.drag_bones.empty()) {
        result.ok = false;
        if (!skipped.empty()) {
            TextBuilder why;
            why.literal("[FAIL] gizmo: refusing to start a ")
                .literal(rotates ? "rotate" : "translate")
                .literal(" gesture: ");
            write_skipped(why, rotates, skipped);
            why.literal(" - this gesture would move nothing; NOTHING was written and the undo stack did not move.");
            result.problem = why.take();
        } else {
            result.problem = "[FAIL] gizmo: not one of the selected bones is in the evaluated pose (the selection and"
                             " the skeleton disagree: the state machine is out of step)";
        }
        return false;
    }
    gesture.drag_start = gesture.drag_bones[gesture.drag_main].key_space;
    gesture.candidate_seed_bone = selected;
    gesture.candidate_seed_pose_sha256 =
        pose_digest_at(edit, view, frame, selected, &gesture.candidate_seed_bone_world);
    gesture.drag_parent_world = gesture.drag_bones[gesture.drag_main].parent_world;
    gesture.transform = gesture.drag_start;
    gesture.group.clear();
    gesture.drags_a_controller = false;
    gesture.drag_controller = GizmoDragController{};
    gesture.dragging = true;
    result.moved_bones = gesture.drag_bones.size();
    result.axis_name = length(gesture.drag_request.turn_around) > 0.0f
                           ? "fixed"
                           : values::gizmo_handle_name(gesture.drag_request.handle);
    result.amount = 0.0f;
    result.snapped = false;
    return true;
}

bool hold_candidate_pose(const EditData &edit, const View &view, GizmoGesture &gesture, View &next,
                         GestureStep &result) {
    if (gesture.drags_a_controller)
        return hold_controller_candidate(edit, view, gesture, next, result);
    const bool rotates = values::gizmo_handle_is_rotate(gesture.drag_spec.handle);
    if (view.selection().bones.empty()) {
        result.ok = false;
        result.problem = "[FAIL] gizmo: this drag frame has no bone selected - a candidate pose belongs to the"
                         " selected group";
        return false;
    }
    GestureOverride candidate = candidate_a_drag_holds(view, gesture);
    for (const GizmoBoneKey &one : gesture.group) {
        GestureOverrideBone entry;
        if (const GestureOverrideBone *held = candidate.at(one.bone); held != nullptr)
            entry = *held;
        entry.bone = static_cast<BoneIndex>(one.bone);
        if (rotates) {
            entry.has_rotation = true;
            entry.rotation = one.transform.rotate;
        } else {
            entry.has_translation = true;
            entry.translation = one.transform.translate;
        }
        candidate.put(entry);
    }
    next = session::write_candidate(next, candidate);
    return true;
}

bool controller_drag_moved(const EditData &edit, const View &view, GizmoGesture &gesture,
                           const GizmoDragOutcome &outcome, View &next, GestureStep &result) {
    const GizmoKeySpace key_space =
        values::gizmo_key_space(gesture.drag_controller.key_space, outcome, gesture.drag_controller.parent_world);
    gesture.controller_value = key_space.transform;
    gesture.transform = key_space.transform;
    result.controller = gesture.drag_controller.name;
    result.moved_bones = 0;
    gesture.group.clear();
    gesture.move_amount = outcome.amount;
    gesture.move_snapped = outcome.snapped;
    gesture.move_axis_name = outcome.axis_name;
    gesture.move_axis_vector = outcome.axis;
    result.amount = outcome.amount;
    result.snapped = outcome.snapped;
    result.axis_name = outcome.axis_name;
    if (!hold_candidate_pose(edit, view, gesture, next, result))
        return false;
    result.ok = true;
    return true;
}

bool camera_drag_moved(const EditData &edit, const View &view, GizmoGesture &gesture, const GizmoDragOutcome &outcome,
                       View &next, GestureStep &result) {
    CameraParameters camera = gesture.camera_drag_start;
    if (outcome.rotates) {
        camera.rotation = quat_normalize(quat_mul(quat_from_axis_angle(outcome.axis, outcome.amount), camera.rotation));
    } else {
        camera.look_at = camera.look_at + outcome.world_translate;
    }
    camera.frame = static_cast<FrameIndex>(gesture.frame);
    camera.eye = camera_eye(camera.look_at, camera.rotation, camera.distance);
    gesture.transform = GizmoTransform{camera.look_at, camera.rotation};
    GestureOverrideCamera entry;
    entry.held = true;
    entry.camera = camera;
    GestureOverride candidate =
        view.candidate().placed_on(static_cast<FrameIndex>(gesture.frame), view.selection().model_identity);
    candidate.put_camera(entry);
    next = session::write_candidate(next, candidate);
    gesture.move_amount = outcome.amount;
    gesture.move_snapped = outcome.snapped;
    gesture.move_axis_name = outcome.axis_name;
    gesture.move_axis_vector = outcome.axis;
    result.moved_camera = true;
    result.moved_bones = 0;
    result.amount = outcome.amount;
    result.snapped = outcome.snapped;
    result.axis_name = outcome.axis_name;
    result.ok = true;
    (void)edit;
    return true;
}

//   The pointer went down and the pick is done: the drag, the controller drag or the camera drag begins.
GestureStep press(const EditData &edit, const View &view, GizmoGesture gesture, const ViewportSite &site, float px,
                  float py, bool armed, values::SelectMode mode) {
    GestureStep result;
    result.view = view;
    View next = session::write_gesture(view, gesture);
    const FrameIndex frame = static_cast<FrameIndex>(gesture.frame >= 0 ? gesture.frame : frame_of(edit, view));
    gesture.frame = static_cast<int>(frame);
    evaluate_at(edit, next, frame);
    Ray ray;
    std::string error;
    if (!gizmo_detail::pixel_ray(edit, next, site, frame, px, py, &ray, &error)) {
        result.ok = false;
        result.problem = error;
        return result;
    }
    const CameraParameters looking = camera_viewport_looks_through(edit, next, frame).camera;
    const Vec3 scene_look_at = scene_camera_at(edit, next, frame).camera.look_at;
    const session::CameraGazePick gaze =
        session::pick_camera_gaze(looking, scene_look_at, site.width, site.height, px, py);
    const bool gizmo_drawn = values::camera_gizmo_is_drawn(view.editor_camera(), view.attached(), view.overlay());
    if (gaze.inside && gizmo_drawn) {
        next = session::write_selection(next, session::selection_after_a_camera_click(next.selection(), mode));
        if (armed) {
            if (!begin_camera_drag(edit, next, gesture, site, gesture.drag_spec, ray, result)) {
                next = session::write_gesture(next, gesture);
                result.view = next;
                return result;
            }
        }
        next = session::write_gesture(next, gesture);
        result.view = next;
        result.ok = true;
        say_step(result, gesture);
        return result;
    }
    if (edit.models() == 0) {
        if (mode != values::SelectMode::Add) {
            //   A scene with no model has no pickable marker, so the click lands on nothing.
            next = session::write_selection(next, session::selection_without_its_marks(next.selection()));
        }
        next = session::write_gesture(next, gesture);
        result.view = next;
        result.ok = true;
        return result;
    }
    const ModelHere here = model(edit, next);
    const ModelEvaluation *evaluated = model_pose(gizmo_detail::pose_before_write_back(edit, next, frame), here.index);
    if (here.asset == nullptr || here.value == nullptr || evaluated == nullptr) {
        result.ok = false;
        TextBuilder why;
        write_model_out_of_range(why, edit, next);
        result.problem = why.take();
        return result;
    }
    const SkeletonEvaluator &machine = gizmo_detail::machine_at(edit, next, frame);
    const HangingControllerWorld hanging =
        HangingControllerWorld::of(gizmo_detail::pose_before_write_back(edit, next, frame), machine, here.index);
    const session::PickResult pick =
        session::pick_bone(here.index, *here.asset, here.value->motion(), planned_controllers_of(*here.asset),
                           *evaluated, looking, site.width, site.height, px, py, frame, view.candidate(), &hanging);
    if (!pick.error.empty()) {
        result.ok = false;
        result.problem = pick.error;
        return result;
    }
    if (pick.decision.hit && !pick.decision.controller.empty()) {
        next = session::write_selection(
            next, session::selection_after_a_controller_click(next.selection(), pick.decision.controller, mode));
    } else if (pick.decision.hit) {
        next = session::write_selection(
            next, session::selection_after_a_bone_click(next.selection(), pick.decision.bone, mode));
    } else if (mode != values::SelectMode::Add) {
        next = session::write_selection(next, session::selection_without_its_marks(next.selection()));
    }
    if (!armed) {
        next = session::write_gesture(next, gesture);
        result.view = next;
        result.ok = true;
        return result;
    }
    if (next.selection().empty()) {
        result.ok = false;
        result.problem = TextBuilder()
                             .literal("[FAIL] gizmo: pixel (")
                             .number(px)
                             .literal(", ")
                             .number(py)
                             .literal(") has no pickable bone (")
                             .integer(static_cast<long long>(pick.pickable_count))
                             .literal(" candidates, ")
                             .integer(static_cast<long long>(pick.hit_count))
                             .literal(" hits): a drag must pick the skeleton bone (or a controller) first.")
                             .take();
        return result;
    }
    bool began = false;
    if (!next.selection().bones.empty())
        began = begin_bone_drag(edit, next, gesture, site, gesture.drag_spec, ray, result);
    else
        began = begin_controller_drag(edit, next, gesture, site, gesture.drag_spec, ray, result);
    next = session::write_gesture(next, gesture);
    result.view = next;
    result.ok = began;
    if (began)
        say_step(result, gesture);
    return result;
}

} // namespace

GestureStep GizmoMachine::gesture_begins(const GestureBegin &request, const EditData &edit, const View &view,
                                         const session::EditStack &) const {
    GestureStep result;
    result.view = view;
    GizmoGesture gesture = view.gesture();
    gesture.drag_armed = request.drag_armed;
    gesture.drag_spec = request.drag_spec;
    gesture.grab_armed = request.grab_armed;
    gesture.grab_spec = request.grab_spec;
    gesture.grab_mode = request.grab_mode;
    land_on_displayed_frame(edit, view, gesture);
    FrameIndex frame = 0;
    ensure_frame(edit, view, gesture, &frame);
    View starting = session::write_gesture(view, gesture);
    if (gesture.drag_armed)
        return press(edit, starting, gesture, request.at.site, request.at.px, request.at.py, true, request.at.mode);
    if (!starting.selection().empty() && gesture.grab_armed) {
        const values::GizmoHandleHit hit = handle_under_pointer(request.at, edit, starting);
        if (hit.ok && hit.hit) {
            gesture.grab_spec = request.grab_spec;
            gesture.grab_spec.handle = hit.handle;
            View next = starting;
            std::string error;
            Ray ray;
            if (!gizmo_detail::pixel_ray(edit, next, request.at.site, frame, request.at.px, request.at.py, &ray,
                                         &error)) {
                next = session::write_gesture(next, gesture);
                result.view = next;
                result.ok = false;
                result.problem = error;
                return result;
            }
            const bool began =
                !next.selection().controller.empty()
                    ? begin_controller_drag(edit, next, gesture, request.at.site, gesture.grab_spec, ray, result)
                    : begin_bone_drag(edit, next, gesture, request.at.site, gesture.grab_spec, ray, result);
            next = session::write_gesture(next, gesture);
            result.view = next;
            result.ok = began;
            if (began)
                say_step(result, gesture);
            return result;
        }
    }
    return press(edit, starting, gesture, request.at.site, request.at.px, request.at.py, false, request.at.mode);
}

GestureStep GizmoMachine::gesture_begins_a_modal_drag(const ModalDrag &request, const EditData &edit, const View &view,
                                                      const session::EditStack &) const {
    GestureStep result;
    result.view = view;
    GizmoGesture gesture = view.gesture();
    //   A key that replaces a running drag begins on the state that drag started from: the candidate goes back to the
    //   numbers the drag began with, so neither the key under it nor the drag's unfinished move is what the new drag
    //   stands on, and the state the last left press left is still held.
    const bool replaces_a_drag = gesture.dragging;
    const GestureOverride started_on =
        replaces_a_drag ? candidate_a_drag_started_from(view, gesture) : GestureOverride{};
    //   A modal drag starts from nothing: the flag it leaves standing is what every later press reads as "this one
    //   drags too", so a begin that fails hands back a gesture whose drag is over.
    gesture.dragging = false;
    gesture.modal_dragging = false;
    land_on_displayed_frame(edit, view, gesture);
    FrameIndex frame = 0;
    ensure_frame(edit, view, gesture, &frame);
    View starting = session::write_gesture(view, gesture);
    if (replaces_a_drag)
        starting = session::write_candidate(starting, started_on.placed_on(frame, view.selection().model_identity));
    evaluate_at(edit, starting, frame);
    Ray ray;
    std::string error;
    if (!gizmo_detail::pixel_ray(edit, starting, request.site, frame, request.px, request.py, &ray, &error)) {
        result.ok = false;
        result.problem = error;
        result.view = starting;
        return result;
    }
    if (view.selection().empty()) {
        result.ok = false;
        result.problem = "[FAIL] gizmo: no bone is selected yet - a grab writes the pose of the bone that is"
                         " selected (click one first; the handles are drawn over it)";
        result.view = starting;
        return result;
    }
    bool began = false;
    if (view.selection().on_scene_camera && view.selection().bones.empty() && view.selection().controller.empty()) {
        began = begin_camera_drag(edit, starting, gesture, request.site, request.spec, ray, result);
    } else if (!view.selection().controller.empty()) {
        began = begin_controller_drag(edit, starting, gesture, request.site, request.spec, ray, result);
    } else {
        began = begin_bone_drag(edit, starting, gesture, request.site, request.spec, ray, result);
    }
    //   The drag a key began says so: a bare move drives it, and a press of the left or the right button ends it (the
    //   press of a drag that was grabbed by a handle keeps its own meaning).
    gesture.modal_dragging = began;
    View next = session::write_gesture(starting, gesture);
    result.view = next;
    result.ok = began;
    if (began)
        say_step(result, gesture);
    return result;
}

GestureStep GizmoMachine::gesture_moves(const GestureAt &request, const EditData &edit, const View &view,
                                        const session::EditStack &) const {
    GestureStep result;
    result.view = view;
    GizmoGesture gesture = view.gesture();
    if (!gesture.dragging) {
        result.ok = false;
        result.problem = "[FAIL] gizmo: no drag is in progress - a handle must be pressed before a move (the"
                         " state machine of the gizmo)";
        return result;
    }
    const int live = display_frame(edit, view);
    if (live >= 0 && live != frame_of(edit, view) && !view.candidate().holds()) {
        gesture.dragging = false;
        result.view = session::write_gesture(view, gesture);
        result.ok = false;
        result.problem = TextBuilder()
                             .literal("[FAIL] gizmo: this drag was cancelled by a frame change (the session stands at"
                                      " frame ")
                             .integer(live)
                             .literal(", the drag stood on frame ")
                             .integer(static_cast<int>(frame_of(edit, view)))
                             .literal("): a candidate pose belongs to the frame it was on; NOTHING was written")
                             .take();
        return result;
    }
    land_on_displayed_frame(edit, view, gesture);
    FrameIndex frame = 0;
    ensure_frame(edit, view, gesture, &frame);
    const Identity drag_key = gizmo_detail::drag_key_of(gesture, view, request.site, request.px, request.py);
    const Identity edit_version = edit.identity();
    DerivedStore &store = derived_store();
    if (store.gesture_step_answers(edit_version, drag_key, frame)) {
        const GizmoGesture *held = store.held_gesture_step();
        if (held != nullptr) {
            gesture = *held;
            store.note_gesture_step_hit();
            View next = session::write_gesture(view, gesture);
            evaluate_at(edit, next, frame);
            result.view = next;
            result.store_hit = true;
            result.ok = true;
            say_step(result, gesture);
            return result;
        }
    }
    Ray ray;
    std::string error;
    if (!gizmo_detail::pixel_ray(edit, view, request.site, frame, request.px, request.py, &ray, &error)) {
        result.ok = false;
        result.problem = error;
        return result;
    }
    const GizmoDragOutcome outcome = values::gizmo_drag(gesture.drag_request, ray);
    if (!outcome.ok) {
        result.ok = false;
        result.problem = outcome.error;
        return result;
    }
    View next = view;
    if (gesture.drags_camera) {
        if (!camera_drag_moved(edit, view, gesture, outcome, next, result))
            return result;
    } else if (gesture.drags_a_controller) {
        if (!controller_drag_moved(edit, view, gesture, outcome, next, result))
            return result;
    } else {
        gesture.group.clear();
        bool snapped_any = outcome.snapped;
        GizmoTransform main_transform;
        for (std::size_t i = 0; i < gesture.drag_bones.size(); i++) {
            const GizmoKeySpace key_space = key_space_of(outcome, gesture.drag_bones[i]);
            snapped_any = snapped_any || key_space.snapped;
            if (i == gesture.drag_main)
                main_transform = key_space.transform;
            gesture.group.push_back(a_moved_bone(edit, view, gesture.drag_bones[i], key_space.transform));
        }
        gesture.transform = main_transform;
        gesture.move_amount = outcome.amount;
        gesture.move_snapped = snapped_any;
        gesture.move_axis_name = outcome.axis_name;
        gesture.move_axis_vector = outcome.axis;
        result.axis_name = outcome.axis_name;
        result.amount = outcome.amount;
        result.snapped = snapped_any;
        result.moved_bones = gesture.group.size();
        if (!hold_candidate_pose(edit, view, gesture, next, result))
            return result;
        result.ok = true;
    }
    next = session::write_gesture(next, gesture);
    evaluate_at(edit, next, frame);
    result.view = next;
    result.ok = true;
    store.hold_gesture_step(edit_version, drag_key, frame, gesture);
    say_step(result, gesture);
    return result;
}

GestureStep GizmoMachine::gesture_ends(const GestureAt &request, const EditData &edit, const View &view,
                                       const session::EditStack &) const {
    GestureStep result;
    result.view = view;
    GizmoGesture gesture = view.gesture();
    if (!gesture.dragging) {
        result.ok = false;
        result.problem = "[FAIL] gizmo: no drag is in progress - a press is required before a release";
        return result;
    }
    gesture.dragging = false;
    gesture.modal_dragging = false;
    const int live = display_frame(edit, view);
    if (live >= 0 && live != frame_of(edit, view) && !view.candidate().holds()) {
        result.view = session::write_gesture(view, gesture);
        result.ok = false;
        result.problem = TextBuilder()
                             .literal("[FAIL] gizmo: this drag was cancelled by a frame change (the session stands at"
                                      " frame ")
                             .integer(live)
                             .literal(", the drag stood on frame ")
                             .integer(static_cast<int>(frame_of(edit, view)))
                             .literal("): a candidate pose belongs to the frame it was on, so this drag leaves none;"
                                      " NOTHING was written")
                             .take();
        return result;
    }
    land_on_displayed_frame(edit, view, gesture);
    FrameIndex frame = 0;
    ensure_frame(edit, view, gesture, &frame);
    View next = session::write_gesture(view, gesture);
    evaluate_at(edit, next, frame);
    result.view = next;
    result.ok = true;
    say_step(result, gesture);
    result.moved_bones = gesture.group.size();
    result.axis_name = gesture.move_axis_name;
    result.amount = gesture.move_amount;
    result.snapped = gesture.move_snapped;
    result.controller = view.selection().controller;
    result.moved_camera = gesture.drags_camera;
    return result;
}

GestureStep GizmoMachine::gesture_is_cancelled(const EditData &edit, const View &view,
                                               const session::EditStack &) const {
    GestureStep result;
    result.view = view;
    if (!view.gesture().dragging && !view.candidate().holds()) {
        result.ok = false;
        result.problem = "[FAIL] gizmo: no drag is in progress and no candidate pose is held - there is"
                         " nothing to cancel";
        return result;
    }
    View next = session::write_gesture(view, gizmo_detail::gesture_after_drag_let_go(view.gesture()));
    next = session::write_candidate(next, GestureOverride{});
    const FrameIndex frame = frame_of(edit, next);
    evaluate_at(edit, next, frame);
    result.view = next;
    result.ok = true;
    result.controller = view.selection().controller;
    return result;
}

values::GizmoHandleHit GizmoMachine::handle_under_pointer(const GestureAt &request, const EditData &edit,
                                                          const View &view) const {
    values::GizmoHitRequest hit_request;
    std::string why;
    const FrameIndex frame = frame_of(edit, view);
    if (!gizmo_detail::hit_request_of(edit, view, frame, request.site, view.gesture().grab_mode, &hit_request, &why)) {
        values::GizmoHandleHit failed;
        failed.error = why;
        return failed;
    }
    return values::gizmo_hit_handle(hit_request, request.px, request.py);
}

}
}
