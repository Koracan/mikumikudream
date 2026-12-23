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
    const Model *value = nullptr;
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

//   The pointer landed on the frame the session stands on; a gesture nobody landed on stays where the edit data put it.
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
    const HangingWorld hanging =
        HangingWorld::of(gizmo_detail::pose_before_write_back(edit, view, frame), machine, here.index);
    return controller_world_position(here.value->model_identity(), *here.asset, here.value->motion(),
                                     planned_controllers_of(*here.asset), *evaluated, frame, view.candidate(), name,
                                     out, nullptr, &hanging);
}

//   One drag bone's key-space numbers: the world delta each bone reads through its own parent's rotation.
GizmoKeySpace key_space_of(const GizmoDragOutcome &outcome, const GizmoDragBone &bone) {
    return values::gizmo_key_space(bone.key_space, outcome, bone.parent_world);
}

bool parse_numeric_text(const std::string &text, float *out) {
    if (text.empty() || out == nullptr)
        return false;
    bool negative = false;
    std::size_t at = 0;
    if (text[at] == '-') {
        negative = true;
        ++at;
    } else if (text[at] == '+') {
        ++at;
    }
    bool any_digit = false;
    bool fraction = false;
    double value = 0.0;
    double scale = 0.1;
    for (; at < text.size(); ++at) {
        const char one = text[at];
        if (one >= '0' && one <= '9') {
            any_digit = true;
            if (!fraction) {
                value = value * 10.0 + static_cast<double>(one - '0');
            } else {
                value += static_cast<double>(one - '0') * scale;
                scale *= 0.1;
            }
        } else if (one == '.' && !fraction) {
            fraction = true;
            scale = 0.1;
        } else {
            return false;
        }
    }
    if (!any_digit)
        value = 0.0;
    *out = static_cast<float>(negative ? -value : value);
    return true;
}

void edit_numeric_text(std::string &text, const std::string &token) {
    if (token.size() == 1 && token[0] >= '0' && token[0] <= '9') {
        text.push_back(token[0]);
        return;
    }
    if (token == "period" || token == "decimal" || token == ".") {
        if (text.find('.') == std::string::npos)
            text.push_back('.');
        return;
    }
    if (token == "minus") {
        if (!text.empty() && text[0] == '-')
            text.erase(text.begin());
        else
            text.insert(text.begin(), '-');
        return;
    }
    if (token == "plus") {
        if (!text.empty() && (text[0] == '-' || text[0] == '+'))
            text.erase(text.begin());
        return;
    }
    if (token == "backspace" && !text.empty())
        text.pop_back();
}

void fill_screen_drag(const EditData &edit, const View &view, FrameIndex frame, const ViewportSite &site, float px,
                      float py, GizmoDragRequest &request) {
    if (!site.known()) {
        request.has_screen = false;
        return;
    }
    const CameraParameters camera = camera_viewport_looks_through(edit, view, frame).camera;
    const CameraViewProjection projection = camera_view_projection(camera, site.aspect());
    request.has_screen = true;
    request.view = projection.view;
    request.projection = projection.projection;
    request.width = site.width;
    request.height = site.height;
    const Mat4 world = mat4_inverse_rigid(projection.view);
    request.view_forward = normalize(mat4_transform_direction(world, Vec3{0.0f, 0.0f, 1.0f}));
    request.view_right = normalize(mat4_transform_direction(world, Vec3{1.0f, 0.0f, 0.0f}));
    request.view_up = normalize(mat4_transform_direction(world, Vec3{0.0f, 1.0f, 0.0f}));
    request.world_per_pixel = 0.0f;
    (void)world_per_pixel_at(projection.view, projection.projection, site.height, request.pivot,
                             &request.world_per_pixel, nullptr);
    Vec2 pivot_pixel;
    if (project_world_to_pixel(projection.view, projection.projection, site.width, site.height, request.pivot,
                               &pivot_pixel, nullptr))
        request.pivot_pixel = pivot_pixel;
    request.start_pixel = Vec2{px, py};
    request.current_pixel = Vec2{px, py};
    request.previous_pixel = Vec2{px, py};
}

void update_stored_pointer(GizmoGesture &gesture, const ViewportSite &site, float px, float py) {
    gesture.drag_pointer_x = px;
    gesture.drag_pointer_y = py;
    if (site.known()) {
        gesture.drag_width = site.width;
        gesture.drag_height = site.height;
    }
    gesture.drag_pointer_known = true;
}

void sync_feedback(GizmoGesture &gesture, const View &view, const GizmoDragOutcome *outcome, int moved, int skipped,
                   const std::string &unavailable) {
    values::GizmoFeedback feedback;
    feedback.active = gesture.dragging || outcome != nullptr;
    feedback.modal = gesture.modal_dragging;
    feedback.numeric = !gesture.numeric_text.empty();
    feedback.numeric_text = gesture.numeric_text;
    const bool rotates = values::gizmo_handle_is_rotate(gesture.drag_spec.handle);
    feedback.mode = rotates ? "rotate" : "translate";
    feedback.space = gesture.drag_spec.space == values::GizmoSpace::Local ? "local" : "world";
    feedback.constraint = values::gizmo_constraint_name(gesture.drag_spec.constraint);
    feedback.handle = values::gizmo_handle_name(gesture.drag_spec.handle);
    feedback.axis_name = outcome != nullptr ? outcome->axis_name : gesture.move_axis_name;
    if (feedback.axis_name.empty())
        feedback.axis_name = values::gizmo_handle_name(gesture.drag_spec.handle);
    feedback.axis = outcome != nullptr ? outcome->axis : gesture.move_axis_vector;
    feedback.translation = outcome != nullptr ? outcome->world_translate : Vec3{};
    feedback.amount = outcome != nullptr ? outcome->amount : gesture.move_amount;
    feedback.degrees = rotates ? feedback.amount * 180.0f / kPi : 0.0f;
    feedback.snapped = outcome != nullptr ? outcome->snapped : gesture.move_snapped;
    feedback.precision = gesture.drag_request.precision;
    feedback.snap_step = outcome != nullptr ? outcome->snap_step : gesture.drag_request.snap;
    feedback.moved_bones = moved;
    feedback.skipped_bones = skipped;
    feedback.selected_bones = static_cast<int>(view.selection().bones.size()) +
                              (view.selection().controller.empty() ? 0 : 1) +
                              (view.selection().on_scene_camera ? 1 : 0);
    feedback.unavailable = unavailable;
    gesture.feedback = std::move(feedback);
}

bool bone_follows_axis(const GizmoDragBone &bone, const Vec3 &gesture_axis, bool rotates) {
    if (!rotates || length(bone.fixed_axis) <= 0.0f)
        return true;
    const Vec3 key_axis = values::gizmo_key_axis(gesture_axis, bone.parent_world);
    if (length(key_axis) <= 0.0f)
        return true;
    return std::fabs(dot(normalize(key_axis), normalize(bone.fixed_axis))) >= 1.0f - 1.0e-4f;
}

void say_step(GestureStep &result, const GizmoGesture &gesture) {
    result.moved_bones = gesture.drags_camera ? 0 : (gesture.drags_a_controller ? 0 : gesture.group.size());
    result.axis_name = gesture.move_axis_name;
    result.amount = gesture.move_amount;
    result.snapped = gesture.move_snapped;
    result.controller = gesture.drag_controller.name;
    result.moved_camera = gesture.drags_camera;
    result.feedback = gesture.feedback;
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
                       const GizmoDragSpec &spec, const Ray &ray, float px, float py, GestureStep &result) {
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
    fill_screen_drag(edit, view, frame, site, px, py, gesture.drag_request);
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
    gesture.local_basis = Quat{};
    gesture.numeric_text.clear();
    update_stored_pointer(gesture, site, px, py);
    sync_feedback(gesture, view, nullptr, 0, 0, std::string());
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
                           const GizmoDragSpec &spec, const Ray &ray, float px, float py, GestureStep &result) {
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
    const HangingWorld hanging =
        HangingWorld::of(gizmo_detail::pose_before_write_back(edit, view, frame), machine, here.index);
    Mat4 space;
    gesture.drag_controller.parent_world = Quat{};
    gesture.drag_controller.parent_origin = Vec3{};
    if (hanging.world_of_controller(name, &space)) {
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
    fill_screen_drag(edit, view, frame, site, px, py, gesture.drag_request);
    gesture.local_basis = gesture.drag_controller.parent_world;
    if (spec.space == values::GizmoSpace::Local)
        gesture.drag_request.basis = gesture.local_basis;
    gesture.dragging = true;
    gesture.numeric_text.clear();
    update_stored_pointer(gesture, site, px, py);
    sync_feedback(gesture, view, nullptr, 0, 0, std::string());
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
                     const GizmoDragSpec &spec, const Ray &ray, float px, float py, GestureStep &result) {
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
    const Skeleton &skeleton = here.asset->skeleton;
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
    gesture.local_basis = gizmo_detail::local_basis_of(edit, view, frame, static_cast<BoneIndex>(selected));
    if (spec.space == values::GizmoSpace::Local)
        gesture.drag_request.basis = gesture.local_basis;
    fill_screen_drag(edit, view, frame, site, px, py, gesture.drag_request);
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
    std::size_t applicable = 0;
    view.selection().bones.for_each([&](const BoneIndex bone) {
        if (bone < 0 || static_cast<std::size_t>(bone) >= evaluated_bones.bones.size() ||
            static_cast<std::size_t>(bone) >= skeleton.bones.size())
            return;
        const Bone &one = skeleton.bones[static_cast<std::size_t>(bone)];
        const Quat parent_world = gizmo_detail::parent_world_rotation(edit, view, frame, bone);
        const session::GestureScope bits = session::gesture_scope_of(one, rotates, Vec3{});
        if (bits != session::GestureScope::Applies) {
            SkippedBone one_skipped;
            one_skipped.name = one.name;
            one_skipped.why = bits;
            one_skipped.own_axis = values::gizmo_world_axis(session::fixed_axis_of(one), parent_world);
            skipped.push_back(std::move(one_skipped));
            return;
        }
        GizmoDragBone entry;
        entry.bone = bone;
        const BonePose &bone_pose = evaluated_bones.bones[static_cast<std::size_t>(bone)];
        entry.key_space = GizmoTransform{key_space_translate(bone_pose), key_space_rotation(bone_pose)};
        entry.parent_world = parent_world;
        entry.fixed_axis = rotates ? session::fixed_axis_of(one) : Vec3{};
        if (bone == selected)
            gesture.drag_main = gesture.drag_bones.size();
        gesture.drag_bones.push_back(entry);
        if (!bone_follows_axis(entry, gesture_axis, rotates)) {
            SkippedBone one_skipped;
            one_skipped.name = one.name;
            one_skipped.why = session::GestureScope::AnotherAxis;
            one_skipped.own_axis = values::gizmo_world_axis(entry.fixed_axis, parent_world);
            skipped.push_back(std::move(one_skipped));
            return;
        }
        applicable++;
    });
    if (applicable == 0) {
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
    gesture.numeric_text.clear();
    update_stored_pointer(gesture, site, px, py);
    TextBuilder unavailable;
    bool first = true;
    for (const SkippedBone &one : skipped) {
        if (!first)
            unavailable.literal(", ");
        unavailable.literal(one.name);
        first = false;
    }
    gesture.move_axis_name = length(gesture.drag_request.turn_around) > 0.0f
                                 ? "fixed"
                                 : values::gizmo_handle_name(gesture.drag_request.handle);
    gesture.move_amount = 0.0f;
    gesture.move_snapped = false;
    sync_feedback(gesture, view, nullptr, static_cast<int>(applicable), static_cast<int>(skipped.size()),
                  unavailable.take());
    result.moved_bones = applicable;
    result.axis_name = gesture.move_axis_name;
    result.amount = 0.0f;
    result.snapped = false;
    result.feedback = gesture.feedback;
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

bool apply_drag_outcome(const EditData &edit, const View &view, GizmoGesture &gesture, const GizmoDragOutcome &outcome,
                        View &next, GestureStep &result, int *moved_out, int *skipped_out, std::string *unavailable) {
    next = view;
    if (gesture.drags_camera) {
        if (!camera_drag_moved(edit, view, gesture, outcome, next, result))
            return false;
        *moved_out = 0;
        *skipped_out = 0;
        unavailable->clear();
        return true;
    }
    if (gesture.drags_a_controller) {
        if (!controller_drag_moved(edit, view, gesture, outcome, next, result))
            return false;
        *moved_out = 0;
        *skipped_out = 0;
        unavailable->clear();
        return true;
    }
    const bool rotates = values::gizmo_handle_is_rotate(gesture.drag_spec.handle);
    const ModelAsset *asset = gizmo_detail::standing_asset(edit, view);
    gesture.group.clear();
    bool snapped_any = outcome.snapped;
    GizmoTransform main_transform = gesture.drag_start;
    bool main_moved = false;
    const Vec3 axis = outcome.axis;
    int skipped = 0;
    TextBuilder skipped_names;
    bool first_skipped = true;
    for (std::size_t i = 0; i < gesture.drag_bones.size(); ++i) {
        const GizmoDragBone &dragged = gesture.drag_bones[i];
        if (!bone_follows_axis(dragged, axis, rotates)) {
            skipped++;
            if (asset != nullptr && dragged.bone >= 0 &&
                static_cast<std::size_t>(dragged.bone) < asset->skeleton.bones.size()) {
                if (!first_skipped)
                    skipped_names.literal(", ");
                skipped_names.literal(asset->skeleton.bones[static_cast<std::size_t>(dragged.bone)].name);
                first_skipped = false;
            }
            continue;
        }
        const GizmoKeySpace key_space = key_space_of(outcome, dragged);
        snapped_any = snapped_any || key_space.snapped;
        if (i == gesture.drag_main) {
            main_transform = key_space.transform;
            main_moved = true;
        }
        gesture.group.push_back(a_moved_bone(edit, view, dragged, key_space.transform));
    }
    if (gesture.group.empty()) {
        result.ok = false;
        result.problem = TextBuilder()
                             .literal("[FAIL] gizmo: no selected bone can follow this gesture axis")
                             .literal(skipped == 0 ? std::string() : std::string(" (their own fixed axes say no)"))
                             .take();
        *moved_out = 0;
        *skipped_out = skipped;
        *unavailable = skipped_names.take();
        return false;
    }
    if (!main_moved && !gesture.group.empty())
        main_transform = gesture.group.front().transform;
    gesture.transform = main_transform;
    gesture.move_amount = outcome.amount;
    gesture.move_snapped = snapped_any;
    gesture.move_axis_name = outcome.axis_name;
    gesture.move_axis_vector = outcome.axis;
    result.axis_name = outcome.axis_name;
    result.amount = outcome.amount;
    result.snapped = snapped_any;
    result.moved_bones = static_cast<long long>(gesture.group.size());
    if (!hold_candidate_pose(edit, view, gesture, next, result))
        return false;
    result.ok = true;
    *moved_out = static_cast<int>(gesture.group.size());
    *skipped_out = skipped;
    *unavailable = skipped_names.take();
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
            if (!begin_camera_drag(edit, next, gesture, site, gesture.drag_spec, ray, px, py, result)) {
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
    const HangingWorld hanging =
        HangingWorld::of(gizmo_detail::pose_before_write_back(edit, next, frame), machine, here.index);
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
        began = begin_bone_drag(edit, next, gesture, site, gesture.drag_spec, ray, px, py, result);
    else
        began = begin_controller_drag(edit, next, gesture, site, gesture.drag_spec, ray, px, py, result);
    next = session::write_gesture(next, gesture);
    result.view = next;
    result.ok = began;
    if (began)
        say_step(result, gesture);
    return result;
}

bool run_a_drag_step(const EditData &edit, const View &view, GizmoGesture &gesture, const GestureAt *at,
                     bool reinterpret, View &next, GestureStep &result) {
    GestureAt stored;
    const GestureAt *where = at;
    if (where == nullptr && gesture.drag_pointer_known) {
        stored.px = gesture.drag_pointer_x;
        stored.py = gesture.drag_pointer_y;
        stored.site.width = gesture.drag_width;
        stored.site.height = gesture.drag_height;
        where = &stored;
    }
    GizmoDragRequest request = gesture.drag_request;
    const bool numeric = !gesture.numeric_text.empty();
    float numeric_value = 0.0f;
    if (numeric)
        (void)parse_numeric_text(gesture.numeric_text, &numeric_value);
    request.has_numeric = numeric;
    request.numeric_value = numeric_value;
    const bool rotates = values::gizmo_handle_is_rotate(gesture.drag_spec.handle);
    if (where != nullptr)
        request.current_pixel = Vec2{where->px, where->py};
    if (numeric) {
        request.precision = false;
        request.snap = 0.0f;
        request.has_previous = false;
        request.previous_raw_amount = 0.0f;
        request.previous_effective_amount = 0.0f;
        request.previous_raw_translate = Vec3{};
        request.previous_effective_translate = Vec3{};
    } else if (where != nullptr) {
        request.precision = !where->ctrl && where->shift;
        request.snap = where->ctrl ? (where->shift ? (rotates ? 1.0f : 0.01f) : (rotates ? 5.0f : 0.1f)) : 0.0f;
        if (reinterpret) {
            request.has_previous = false;
            request.previous_raw_amount = 0.0f;
            request.previous_effective_amount = 0.0f;
            request.previous_raw_translate = Vec3{};
            request.previous_effective_translate = Vec3{};
            request.previous_ray = request.start_ray;
            request.previous_pixel = request.start_pixel;
        }
    }
    Ray ray;
    if (!numeric) {
        if (where == nullptr) {
            result.ok = false;
            result.problem = "[FAIL] gizmo: this drag stands on no pointer pixel";
            return false;
        }
        const FrameIndex frame = static_cast<FrameIndex>(gesture.frame >= 0 ? gesture.frame : frame_of(edit, view));
        std::string error;
        if (!gizmo_detail::pixel_ray(edit, view, where->site, frame, where->px, where->py, &ray, &error)) {
            result.ok = false;
            result.problem = error;
            return false;
        }
    }
    const GizmoDragOutcome outcome = values::gizmo_drag(request, ray);
    if (!outcome.ok) {
        result.ok = false;
        result.problem = outcome.error;
        return false;
    }
    gesture.drag_request.precision = request.precision;
    gesture.drag_request.snap = request.snap;
    gesture.drag_request.has_numeric = request.has_numeric;
    gesture.drag_request.numeric_value = request.numeric_value;
    gesture.drag_request.current_pixel = request.current_pixel;
    if (where != nullptr) {
        update_stored_pointer(gesture, where->site, where->px, where->py);
        if (!numeric) {
            const Vec2 pixel{where->px, where->py};
            if (outcome.rotates) {
                gesture.drag_request.has_previous = true;
                gesture.drag_request.previous_ray = ray;
                gesture.drag_request.previous_pixel = pixel;
                gesture.drag_request.previous_raw_amount = outcome.raw_amount;
                gesture.drag_request.previous_effective_amount = outcome.effective_amount;
            } else {
                gesture.drag_request.has_previous = true;
                gesture.drag_request.previous_ray = ray;
                gesture.drag_request.previous_pixel = pixel;
                gesture.drag_request.previous_raw_translate = outcome.raw_translate;
                gesture.drag_request.previous_effective_translate = outcome.effective_translate;
            }
        }
    }
    int moved = 0;
    int skipped = 0;
    std::string unavailable;
    if (!apply_drag_outcome(edit, view, gesture, outcome, next, result, &moved, &skipped, &unavailable))
        return false;
    sync_feedback(gesture, view, &outcome, moved, skipped, unavailable);
    say_step(result, gesture);
    return true;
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
            gesture.grab_spec.constraint = hit.constraint;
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
            const bool began = !next.selection().controller.empty()
                                   ? begin_controller_drag(edit, next, gesture, request.at.site, gesture.grab_spec, ray,
                                                           request.at.px, request.at.py, result)
                                   : begin_bone_drag(edit, next, gesture, request.at.site, gesture.grab_spec, ray,
                                                     request.at.px, request.at.py, result);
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
    gesture.numeric_text.clear();
    gesture.feedback = values::GizmoFeedback{};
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
        began =
            begin_camera_drag(edit, starting, gesture, request.site, request.spec, ray, request.px, request.py, result);
    } else if (!view.selection().controller.empty()) {
        began = begin_controller_drag(edit, starting, gesture, request.site, request.spec, ray, request.px, request.py,
                                      result);
    } else {
        began =
            begin_bone_drag(edit, starting, gesture, request.site, request.spec, ray, request.px, request.py, result);
    }
    //   The drag a key began says so: a bare move drives it, and a press of the left or the right button ends it (the
    //   press of a drag that was grabbed by a handle keeps its own meaning).
    gesture.modal_dragging = began;
    gesture.feedback.modal = gesture.modal_dragging;
    View next = session::write_gesture(starting, gesture);
    result.view = next;
    result.ok = began;
    if (began)
        say_step(result, gesture);
    return result;
}

GestureStep GizmoMachine::gesture_reconstrains_modal(const ModalDrag &request, const EditData &edit,
                                                     const session::View &view, const session::EditStack &) const {
    GestureStep result;
    result.view = view;
    GizmoGesture gesture = view.gesture();
    if (!gesture.dragging || !gesture.modal_dragging) {
        result.ok = false;
        result.problem = "[FAIL] gizmo: there is no modal drag whose constraint can be changed";
        return result;
    }
    FrameIndex frame = 0;
    ensure_frame(edit, view, gesture, &frame);
    gesture.drag_spec = request.spec;
    gesture.grab_spec = request.spec;
    gesture.drag_request.handle = request.spec.handle;
    gesture.drag_request.space = request.spec.space;
    gesture.drag_request.constraint = request.spec.constraint;
    gesture.drag_request.snap = request.spec.snap;
    gesture.drag_request.basis = request.spec.space == values::GizmoSpace::Local ? gesture.local_basis : Quat{};
    const bool rotates = values::gizmo_handle_is_rotate(request.spec.handle);
    gesture.drag_request.turn_around = Vec3{};
    if (rotates) {
        bool named = false;
        values::gizmo_rotation_axis(gesture.drag_request, &named);
        const ModelAsset *asset = gizmo_detail::standing_asset(edit, view);
        const int selected = view.selection().main_bone();
        if (!named && asset != nullptr && selected >= 0 &&
            static_cast<std::size_t>(selected) < asset->skeleton.bones.size()) {
            const Vec3 fixed = session::fixed_axis_of(asset->skeleton.bones[static_cast<std::size_t>(selected)]);
            if (length(fixed) > 0.0f)
                gesture.drag_request.turn_around =
                    values::gizmo_world_axis(fixed, gizmo_detail::parent_world_rotation(edit, view, frame, selected));
        }
    }
    gesture.drag_request.has_previous = false;
    gesture.drag_request.previous_raw_amount = 0.0f;
    gesture.drag_request.previous_effective_amount = 0.0f;
    gesture.drag_request.previous_raw_translate = Vec3{};
    gesture.drag_request.previous_effective_translate = Vec3{};
    GestureAt at;
    at.px = request.px;
    at.py = request.py;
    at.site = request.site;
    if (!at.site.known()) {
        at.site.width = gesture.drag_width;
        at.site.height = gesture.drag_height;
    }
    update_stored_pointer(gesture, at.site, at.px, at.py);
    View next = view;
    if (!run_a_drag_step(edit, view, gesture, &at, true, next, result)) {
        result.view = view;
        return result;
    }
    next = session::write_gesture(next, gesture);
    evaluate_at(edit, next, frame);
    result.view = next;
    result.ok = true;
    say_step(result, gesture);
    return result;
}

GestureStep GizmoMachine::gesture_types_a_key(const std::string &token, const EditData &edit, const session::View &view,
                                              const session::EditStack &) const {
    GestureStep result;
    result.view = view;
    GizmoGesture gesture = view.gesture();
    if (!gesture.dragging) {
        result.ok = false;
        result.problem = "[FAIL] gizmo: no drag is in progress - numeric input needs a running gesture";
        return result;
    }
    FrameIndex frame = 0;
    ensure_frame(edit, view, gesture, &frame);
    const bool was_numeric = !gesture.numeric_text.empty();
    edit_numeric_text(gesture.numeric_text, token);
    const bool now_numeric = !gesture.numeric_text.empty();
    if (was_numeric && !now_numeric) {
        gesture.drag_request.has_previous = false;
        gesture.drag_request.previous_raw_amount = 0.0f;
        gesture.drag_request.previous_effective_amount = 0.0f;
        gesture.drag_request.previous_raw_translate = Vec3{};
        gesture.drag_request.previous_effective_translate = Vec3{};
        gesture.drag_request.previous_ray = gesture.drag_request.start_ray;
        gesture.drag_request.previous_pixel = gesture.drag_request.start_pixel;
    }
    View next = view;
    if (!run_a_drag_step(edit, view, gesture, nullptr, false, next, result)) {
        result.view = view;
        return result;
    }
    next = session::write_gesture(next, gesture);
    evaluate_at(edit, next, frame);
    result.view = next;
    result.ok = true;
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
        gesture.numeric_text.clear();
        gesture.feedback = values::GizmoFeedback{};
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
    const bool rotates = values::gizmo_handle_is_rotate(gesture.drag_spec.handle);
    if (!gesture.numeric_text.empty()) {
        gesture.drag_request.precision = false;
        gesture.drag_request.snap = 0.0f;
    } else {
        gesture.drag_request.precision = !request.ctrl && request.shift;
        gesture.drag_request.snap =
            request.ctrl ? (request.shift ? (rotates ? 1.0f : 0.01f) : (rotates ? 5.0f : 0.1f)) : 0.0f;
    }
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
    View next = view;
    if (!run_a_drag_step(edit, view, gesture, &request, false, next, result)) {
        result.view = view;
        return result;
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
    gesture.numeric_text.clear();
    const int live = display_frame(edit, view);
    if (live >= 0 && live != frame_of(edit, view) && !view.candidate().holds()) {
        gesture.feedback = values::GizmoFeedback{};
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
    sync_feedback(gesture, view, nullptr, static_cast<int>(gesture.group.size()), 0, std::string());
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
