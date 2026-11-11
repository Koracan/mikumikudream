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
#include "report/digest.h"

#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <cstring>

#include "session/gizmo_session_internal.h"

namespace mmdm {
namespace session {

using namespace mmdm::session::gizmo_session_detail;

//  这一层只放"控制器"那一半：它在哪、一次拖拽怎么落到它自己的值上、
//  以及这一帧求值之后那一半（控制器那几条约束解到哪）。骨的拖拽与落笔在 gizmo_session_ops.cpp。

bool GizmoSession::hold_the_controller_candidate(GizmoGesture &gesture) {
    const bool rotates = gizmo_handle_is_rotate(gesture.drag_spec.handle);
    GestureOverride candidate =
        GestureOverride{}.placed_on(static_cast<FrameIndex>(the_frame_of(gesture)), selection().model_identity);
    GestureOverrideController entry;
    entry.name = gesture.drag_controller.name;
    entry.has_position = !rotates;
    entry.position = gesture.controller_value.translate;
    entry.has_rotation = rotates;
    entry.rotation = gesture.controller_value.rotate;
    candidate.put_controller(entry);
    timeline().set_gesture_override(candidate);
    return true;
}

bool GizmoSession::the_controller_drag_moved(GizmoGesture &gesture, const GizmoDragOutcome &outcome,
                                             GizmoOpResult &result) {
    //   一次抓取动的是控制器：世界增量换成它自己那份值（父骨空间的偏移），链上的骨由求解器算出来。
    const GizmoKeySpace key_space =
        gizmo_key_space(gesture.drag_controller.key_space, outcome, gesture.drag_controller.parent_world);
    gesture.controller_value = key_space.transform;
    gesture.transform = key_space.transform;
    result.controller = gesture.drag_controller.name;
    result.moved_bones = 0;
    result.group.clear();
    result.transform = gesture.transform;
    result.transform_sha256 = gizmo_transform_sha256(gesture.transform);
    result.axis_name = outcome.axis_name;
    result.amount = outcome.amount;
    result.snapped = outcome.snapped;
    result.axis_vector = outcome.axis;
    result.constraint = gizmo_constraint_name(outcome.used_constraint);
    gesture.move_amount = outcome.amount;
    gesture.move_snapped = outcome.snapped;
    gesture.move_axis_name = outcome.axis_name;
    gesture.move_axis_vector = outcome.axis;
    if (!hold_the_candidate_pose(gesture, result))
        return false;
    std::string beat_problem;
    if (!timeline().beat_the_gesture(static_cast<FrameIndex>(the_frame_of(gesture)), &beat_problem)) {
        result.ok = false;
        result.error = beat_problem;
        return false;
    }
    result.ok = true;
    note("[INFO] gizmo: controller drag axis=" + outcome.axis_name + " amount=" + float_text(outcome.amount) +
         " -> value translate=(" + vec3_values_to_text(gesture.transform.translate) +
         ") transform_sha256=" + result.transform_sha256 + "; " + ik_apply_text(timeline().ik_half()));
    return true;
}

bool GizmoSession::controller_position(const GizmoGesture &gesture, const std::string &name, Vec3 *out) const {
    const std::vector<ModelEvaluation> &poses = timeline().evaluator().results();
    const GizmoModel model = the_model();
    const ModelEvaluation *evaluated = the_model_pose(poses);
    if (model.asset == nullptr || evaluated == nullptr)
        return false;
    return controller_world_position(model_index(), *model.asset, model.value->motion(), *evaluated,
                                     static_cast<FrameIndex>(the_frame_of(gesture)), timeline().gesture_override(),
                                     name, out);
}

bool GizmoSession::begin_controller_drag(GizmoGesture &gesture, const GizmoDragSpec &spec, const Ray &ray,
                                         GizmoOpResult *result) {
    if (result == nullptr)
        return false;
    if (!the_gesture_may_begin(*result))
        return false;
    gesture.drags_the_camera = false;
    const auto refuse = [result](const std::string &why) {
        result->error = why;
        result->ok = false;
        return false;
    };
    const GizmoModel current = the_model();
    if (current.asset == nullptr)
        return refuse(model_out_of_range_text());
    const std::string name = selection().controller;
    const ControllerReading reading = read_controller_value(*current.asset, current.value->motion(), name,
                                                            static_cast<FrameIndex>(the_frame_of(gesture)));
    if (reading.place.kind != ControllerKind::Controller)
        return refuse("[FAIL] gizmo: the selected controller '" + name +
                      "' is not a non-bone controller of this motion any more (its value would have nowhere to live) -"
                      " nothing was started");
    Vec3 pivot;
    if (!controller_position(gesture, name, &pivot))
        return refuse("[FAIL] gizmo: the controller '" + name + "' has no position on frame " +
                      std::to_string(the_frame_of(gesture)) + " - a drag needs a point to stand on");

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
    const ControllerTrackValue *track = find_controller_track(current.value->motion(), name);
    const BoneIndex parent = (track != nullptr && !track->parent_bone.empty())
                                 ? current.asset->skeleton.find(track->parent_bone)
                                 : static_cast<BoneIndex>(-1);
    const ModelEvaluation *evaluated = the_model_pose(timeline().evaluator().results());
    gesture.drag_controller.parent_world = Quat{};
    gesture.drag_controller.parent_origin = Vec3{};
    if (parent >= 0 && evaluated != nullptr && static_cast<std::size_t>(parent) < evaluated->bones.size()) {
        const Mat4 &world = evaluated->bones[static_cast<std::size_t>(parent)].world;
        gesture.drag_controller.parent_world = quat_normalize(quat_from_mat4(world));
        gesture.drag_controller.parent_origin = Vec3{world.m[3], world.m[7], world.m[11]};
    }
    gesture.drag_start = gesture.drag_controller.key_space;
    gesture.drag_parent_world = gesture.drag_controller.parent_world;
    gesture.transform = gesture.drag_start;
    gesture.controller_value = gesture.drag_start;
    gesture.candidate_seed_bone = -1;
    gesture.candidate_seed_pose_sha256 = pose_digest_at(the_frame_of(gesture), -1, &gesture.candidate_seed_bone_world);
    result->bone = -1;
    result->controller = name;
    result->bone_name = name;

    gesture.drag_request = GizmoDragRequest{};
    gesture.drag_request.handle = spec.handle;
    gesture.drag_request.space = spec.space;
    gesture.drag_request.constraint = spec.constraint;
    gesture.drag_request.snap = spec.snap;
    gesture.drag_request.pivot = pivot;
    gesture.drag_request.start = gesture.drag_start;
    gesture.drag_request.start_ray = ray;
    gesture.drag_request.view_forward = camera_forward(camera_view(gesture).camera, viewport_aspect(gesture));
    if (spec.space == GizmoSpace::Local)
        gesture.drag_request.basis = gesture.drag_controller.parent_world;
    capture_upload_before(gesture, *result);
    gesture.dragging = true;
    result->pivot = pivot;
    result->basis = gesture.drag_request.basis;
    result->view_forward = gesture.drag_request.view_forward;
    result->start_transform = gesture.drag_start;
    result->snap = gesture.drag_request.snap;
    result->transform = gesture.transform;
    result->transform_sha256 = gizmo_transform_sha256(gesture.transform);
    result->moved_bones = 0;
    result->axis_name = gizmo_handle_name(gesture.drag_request.handle);
    note("[INFO] gizmo: controller drag start '" + name + "' handle=" + gizmo_handle_name(gesture.drag_request.handle) +
         " space=" + gizmo_space_name(gesture.drag_request.space) + " pivot=(" + vec3_values_to_text(pivot) +
         ") value translate=(" + vec3_values_to_text(gesture.drag_start.translate) +
         ") (the chain's bones are the solver's;"
         " nothing is written on them)");
    return true;
}

void GizmoSession::fill_ik_fields(const GizmoGesture &gesture, GizmoOpResult &result) const {
    result.selected_controller = selection().controller;
    const IkApplyReadings &half = timeline().ik_half();
    result.ik_ran = half.ran;
    result.ik_controller_sourced = half.controller_sourced;
    result.ik_solved = half.solved;
    result.ik_without_a_value = half.without_a_value;
    result.ik_switched_off = half.switched_off;
    result.ik_residual = half.max_residual;
    result.ik_worst = half.worst;
    result.ik_text = ik_apply_text(half);
    result.ik_chains = half.entries;
    //   这一帧的姿态（求值交出来的每根骨的世界矩阵，蒙皮读的就是它）：IK 解出来的链上骨旋转也在里面。
    const std::vector<ModelEvaluation> &pose = timeline().evaluator().results();
    if (!pose.empty()) {
        Sha256 hash;
        for (const ModelEvaluation &evaluation : pose) {
            for (const BonePose &bone : evaluation.bones)
                hash.update(bone.world.m, sizeof(bone.world.m));
        }
        result.ik_pose_sha256 = hash.hex_digest();
    }
    result.ik_driven_frames = ik_graph_driven_frames();
    result.ik_graph_constraints = ik_graph_constraints();
    const std::vector<ModelEvaluation> &poses = timeline().evaluator().results();
    const int frame = timeline().display_frame() >= 0 ? timeline().display_frame() : the_frame_of(gesture);
    const GizmoModel model = the_model();
    const ModelEvaluation *evaluated = the_model_pose(poses);
    if (model.asset == nullptr || evaluated == nullptr)
        return;
    //   这一帧画出来的控制器标记（与视口画的那一份、与拾取读的那一份是同一个函数）。
    const BoneOverlayFacts facts = bone_overlay_facts_of(
        model_index(), *model.asset, model.value->motion(), *evaluated, static_cast<FrameIndex>(frame),
        timeline().gesture_override(), selection().bones, selection().controller, selection().main_bone());
    result.controller_markers = facts.controllers.size();
}

GizmoOpResult GizmoSession::run_controllers_op(GizmoGesture &gesture, const GizmoOp &op, int index) {
    (void)op;
    GizmoOpResult result = prepare_result(gesture, "controllers", index);
    result.frame = the_frame_of(gesture);
    std::string error;
    if (!ensure_frame(gesture, &error)) {
        result.error = error;
        return result;
    }
    IkControllerBuildReport report;
    std::string problem;
    const bool ok = timeline().build_controllers_from_model(model_index(), false, &report, &problem);
    for (const std::string &line : report.chain_lines)
        note(line);
    for (const std::string &line : report.refused)
        note(line);
    result.ok = ok;
    result.controllers_built = report.controllers.size();
    result.controller_names = report.controllers;
    result.ik_graph_constraints = ik_graph_constraints();
    if (!ok) {
        result.error = problem.empty() ? std::string("[FAIL] gizmo: the controllers could not be built") : problem;
        return result;
    }
    //   图变了这一帧就要重解一次（求值之后那一半读的是图）。
    gesture.evaluated_frame = -1;
    if (!evaluate_at(gesture, the_frame_of(gesture), &error)) {
        result.ok = false;
        result.error = error;
        return result;
    }
    return result;
}

}
}
