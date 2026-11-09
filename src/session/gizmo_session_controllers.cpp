#include "session/gizmo_session.h"

#include "session/view_write.h"
#include "core/env.h"
#include "session/session_borrow.h"

#include "eval/ik_apply.h"
#include "eval/ik_pose.h"
#include "eval/ik_takeover.h"
#include "session/app_session.h"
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

//  这一层只放"控制器"那一半：它在哪、一次拖拽怎么落到它自己的值上、回车怎么把它写成键、
//  以及这一帧求值之后那一半（控制器那几条约束解到哪）。骨的拖拽与落笔在 gizmo_session_ops.cpp。

namespace {

//  那一条算子的参数是三个 / 四个用逗号分开的数（x,y,z 与 x,y,z,w），与脚本里写下来的是同一份字。
std::string vec3_plain_text(const Vec3 &value) {
    return float_text(value.x) + "," + float_text(value.y) + "," + float_text(value.z);
}

std::string quat_plain_text(const Vec4 &value) {
    return float_text(value.x) + "," + float_text(value.y) + "," + float_text(value.z) + "," + float_text(value.w);
}

std::string joined_answer_log(const std::vector<std::string> &lines) {
    std::string out;
    for (const std::string &line : lines) {
        if (!out.empty())
            out += "\n";
        out += line;
    }
    return out;
}

}

bool GizmoSession::hold_the_controller_candidate() {
    const bool rotates = gizmo_handle_is_rotate(drag_spec_.handle);
    GestureOverride candidate =
        GestureOverride{}.placed_on(static_cast<FrameIndex>(request_.frame), selection().model_identity);
    GestureOverrideController entry;
    entry.name = drag_controller_.name;
    entry.has_position = !rotates;
    entry.position = gesture_controller_value_.translate;
    entry.has_rotation = rotates;
    entry.rotation = gesture_controller_value_.rotate;
    candidate.put_controller(entry);
    timeline().set_gesture_override(candidate);
    return true;
}

bool GizmoSession::the_controller_drag_moved(const GizmoDragOutcome &outcome, GizmoOpResult &result) {
    //   一次抓取动的是控制器：世界增量换成它自己那份值（父骨空间的偏移），链上的骨由求解器算出来。
    const GizmoKeySpace key_space = gizmo_key_space(drag_controller_.key_space, outcome, drag_controller_.parent_world);
    gesture_controller_value_ = key_space.transform;
    transform_ = key_space.transform;
    result.controller = drag_controller_.name;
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
    if (!hold_the_candidate_pose(result))
        return false;
    std::string beat_problem;
    if (!timeline().beat_the_gesture(static_cast<FrameIndex>(request_.frame), &beat_problem)) {
        result.ok = false;
        result.error = beat_problem;
        return false;
    }
    result.ok = true;
    note("[INFO] gizmo: controller drag axis=" + outcome.axis_name + " amount=" + float_text(outcome.amount) +
         " -> value translate=(" + vec3_values_to_text(transform_.translate) +
         ") transform_sha256=" + result.transform_sha256 + "; " + ik_apply_text(timeline().ik_half()));
    return true;
}

bool GizmoSession::controller_position(const std::string &name, Vec3 *out) const {
    const std::vector<ModelEvaluation> &poses = timeline().evaluator().results();
    const GizmoModel model = the_model();
    const ModelEvaluation *evaluated = the_model_pose(poses);
    if (model.asset == nullptr || evaluated == nullptr)
        return false;
    return controller_world_position(model_index(), *model.asset, model.value->motion(), *evaluated,
                                     static_cast<FrameIndex>(request_.frame), timeline().gesture_override(), name, out);
}

bool GizmoSession::begin_controller_drag(const GizmoDragSpec &spec, const Ray &ray, GizmoOpResult *result) {
    if (result == nullptr)
        return false;
    if (!the_gesture_may_begin(*result))
        return false;
    drags_the_camera_ = false;
    const auto refuse = [result](const std::string &why) {
        result->error = why;
        result->ok = false;
        return false;
    };
    const GizmoModel current = the_model();
    if (current.asset == nullptr)
        return refuse(model_out_of_range_text());
    const std::string name = selection().controller;
    const ControllerReading reading =
        read_controller_value(*current.asset, current.value->motion(), name, static_cast<FrameIndex>(request_.frame));
    if (reading.place.kind != ControllerKind::Controller)
        return refuse("[FAIL] gizmo: the selected controller '" + name +
                      "' is not a non-bone controller of this motion any more (its value would have nowhere to live) -"
                      " nothing was started");
    Vec3 pivot;
    if (!controller_position(name, &pivot))
        return refuse("[FAIL] gizmo: the controller '" + name + "' has no position on frame " +
                      std::to_string(request_.frame) + " - a drag needs a point to stand on");

    drag_spec_ = spec;
    drag_bones_.clear();
    drag_main_ = 0;
    gesture_group_.clear();
    drags_a_controller_ = true;
    drag_controller_ = DragController{};
    drag_controller_.name = name;
    drag_controller_.key_space = GizmoTransform{
        reading.value, Quat{reading.rotation.x, reading.rotation.y, reading.rotation.z, reading.rotation.w}};
    drag_controller_.pivot = pivot;
    const ControllerTrackValue *track = find_controller_track(current.value->motion(), name);
    const BoneIndex parent = (track != nullptr && !track->parent_bone.empty())
                                 ? current.asset->skeleton.find(track->parent_bone)
                                 : static_cast<BoneIndex>(-1);
    const ModelEvaluation *evaluated = the_model_pose(timeline().evaluator().results());
    drag_controller_.parent_world = Quat{};
    drag_controller_.parent_origin = Vec3{};
    if (parent >= 0 && evaluated != nullptr && static_cast<std::size_t>(parent) < evaluated->bones.size()) {
        const Mat4 &world = evaluated->bones[static_cast<std::size_t>(parent)].world;
        drag_controller_.parent_world = quat_normalize(quat_from_mat4(world));
        drag_controller_.parent_origin = Vec3{world.m[3], world.m[7], world.m[11]};
    }
    drag_start_ = drag_controller_.key_space;
    drag_parent_world_ = drag_controller_.parent_world;
    transform_ = drag_start_;
    gesture_controller_value_ = drag_start_;
    candidate_seed_bone_ = -1;
    candidate_seed_pose_sha256_ = pose_digest_at(request_.frame, -1, &candidate_seed_bone_world_);
    result->bone = -1;
    result->controller = name;
    result->bone_name = name;

    drag_request_ = GizmoDragRequest{};
    drag_request_.handle = spec.handle;
    drag_request_.space = spec.space;
    drag_request_.constraint = spec.constraint;
    drag_request_.snap = spec.snap;
    drag_request_.pivot = pivot;
    drag_request_.start = drag_start_;
    drag_request_.start_ray = ray;
    drag_request_.view_forward = camera_forward(camera_view().camera, viewport_aspect());
    if (spec.space == GizmoSpace::Local)
        drag_request_.basis = drag_controller_.parent_world;
    capture_upload_before(*result);
    dragging_ = true;
    result->pivot = pivot;
    result->basis = drag_request_.basis;
    result->view_forward = drag_request_.view_forward;
    result->start_transform = drag_start_;
    result->snap = drag_request_.snap;
    result->transform = transform_;
    result->transform_sha256 = gizmo_transform_sha256(transform_);
    result->moved_bones = 0;
    result->axis_name = gizmo_handle_name(drag_request_.handle);
    note("[INFO] gizmo: controller drag start '" + name + "' handle=" + gizmo_handle_name(drag_request_.handle) +
         " space=" + gizmo_space_name(drag_request_.space) + " pivot=(" + vec3_values_to_text(pivot) +
         ") value translate=(" + vec3_values_to_text(drag_start_.translate) +
         ") (the chain's bones are the solver's;"
         " nothing is written on them)");
    return true;
}

void GizmoSession::fill_ik_fields(GizmoOpResult &result) const {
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
    const int frame = timeline().display_frame() >= 0 ? timeline().display_frame() : request_.frame;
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

GizmoOpResult GizmoSession::key_the_controller(const GizmoOp &op, GizmoOpResult &result) {
    const std::string name = selection().controller;
    const FrameIndex frame = static_cast<FrameIndex>(op.edit_frame);
    const GizmoModel current = the_model();
    if (current.asset == nullptr) {
        result.ok = false;
        result.error = model_out_of_range_text();
        return result;
    }
    const ControllerReading reading = read_controller_value(*current.asset, current.value->motion(), name, frame);
    if (reading.place.kind != ControllerKind::Controller) {
        result.ok = false;
        result.error = "[FAIL] gizmo: the selected controller '" + name +
                       "' is not a non-bone controller of this motion any more - nothing was written";
        return result;
    }
    GizmoTransform value{reading.value,
                         Quat{reading.rotation.x, reading.rotation.y, reading.rotation.z, reading.rotation.w}};
    bool has_translation = true;
    bool has_rotation = true;
    const GestureOverride &candidate = timeline().gesture_override();
    const GestureOverrideController *held =
        candidate.belongs_to(selection().model_identity) ? candidate.controller_at(name) : nullptr;
    if (held != nullptr && held->holds()) {
        if (held->has_position)
            value.translate = held->position;
        if (held->has_rotation)
            value.rotate = held->rotation;
        has_rotation = held->has_rotation;
        has_translation = held->has_position;
    }
    result.controller = name;
    result.bone = -1;
    result.bone_name = name;
    result.transform = value;
    result.transform_sha256 = gizmo_transform_sha256(value);
    result.moved_bones = 0;
    result.edit_transform_given = true;
    result.edit_transform = value;
    result.edit_has_translation = has_translation;
    result.edit_has_rotation = has_rotation;
    if (!candidate_seed_pose_sha256_.empty())
        result.pose_before_sha256 = candidate_seed_pose_sha256_;
    else
        result.pose_before_sha256 = pose_digest_at(op.edit_frame, -1, &result.bone_world_before);
    capture_upload_before(result);

    const Quat rotation = has_rotation
                              ? value.rotate
                              : Quat{reading.rotation.x, reading.rotation.y, reading.rotation.z, reading.rotation.w};
    //  这一笔写走的是那条算子自己的口：参数、判词与答案里那几格都从它来，于是账本对得上、监听者看得到。
    Params params;
    params["name"] = name;
    params["frame"] = std::to_string(op.edit_frame);
    if (has_translation)
        params["position"] = vec3_plain_text(value.translate);
    if (has_rotation)
        params["rotation"] = quat_plain_text(Vec4{rotation.x, rotation.y, rotation.z, rotation.w});
    const Identity edit_before = timeline().edit_identity();
    InteractionContext ctx(the_operator_session());
    ctx.active_model = model_index();
    borrow_session_for_operator("set_controller_value", timeline(), ctx);
    OperatorResult answer;
    std::string problem;
    const CallStatus status = OperatorDoor::instance().call("set_controller_value", params, answer, ctx, &problem);
    result.edit.attempted = true;
    result.edit.operator_found = Registry::instance().find("set_controller_value") != nullptr;
    result.edit.operator_name = "set_controller_value";
    result.edit.status = status == CallStatus::Ran && answer.ok ? "ok" : "refused";
    result.edit.ok = status == CallStatus::Ran && answer.ok;
    result.edit.problem = result.edit.ok ? std::string() : (problem.empty() ? one_line_verdict(answer.log) : problem);
    result.edit.log = joined_answer_log(answer.log);
    result.edit.wrote_edit = result.edit.ok && timeline().edit_identity() != edit_before;
    result.edit.changed = result.edit.wrote_edit;
    const bool written_ok = result.edit.ok;
    dragging_ = false;
    if (written_ok) {
        timeline().clear_gesture_override();
        candidate_seed_bone_ = -1;
        candidate_seed_pose_sha256_.clear();
        candidate_seed_bone_world_.clear();
    }
    fill_range_after_edit(result);
    result.ok = written_ok;
    if (!result.ok)
        result.error = result.edit.problem;
    note("[INFO] gizmo: keypose controller '" + name + "' frame=" + std::to_string(op.edit_frame) + " value (" +
         vec3_values_to_text(value.translate) + ") wrote=" + (result.edit.wrote_edit ? "1" : "0") +
         " (the controller's own key; not one bone of the chain got a key)");
    return result;
}

GizmoOpResult GizmoSession::run_controllers_op(const GizmoOp &op, int index) {
    (void)op;
    GizmoOpResult result = prepare_result("controllers", index);
    result.frame = request_.frame;
    std::string error;
    if (!ensure_frame(&error)) {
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
    timeline().refresh_after_edit(model_index());
    evaluated_frame_ = -1;
    if (!evaluate_at(request_.frame, &error)) {
        result.ok = false;
        result.error = error;
        return result;
    }
    return result;
}

}
}
