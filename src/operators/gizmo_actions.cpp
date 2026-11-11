#include "session/gizmo_session.h"

#include "core/env.h"
#include "eval/ik_apply.h"
#include "eval/ik_pose.h"
#include "eval/ik_takeover.h"
#include "eval/motion_edit.h"
#include "eval/motion_sampler.h"
#include "eval/pose_components.h"
#include "io/json_writer.h"
#include "operators/edit_actions.h"
#include "operators/registry.h"
#include "report/digest.h"
#include "session/app_session.h"
#include "session/digest_sources.h"
#include "session/edit_seam.h"
#include "session/selection.h"
#include "session/session_borrow.h"
#include "session/the_answer.h"
#include "session/viewport_scene.h"
#include "session/view_write.h"

#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

namespace mmdm {
namespace session {

using namespace mmdm::session::gizmo_session_detail;

namespace {

Vec3 rest_local_translation(const DeformSkeleton &skeleton, BoneIndex index) {
    const Bone &bone = skeleton.bones[static_cast<std::size_t>(index)];
    Vec3 parent_origin{};
    if (bone.parent >= 0 && static_cast<std::size_t>(bone.parent) < skeleton.bones.size()) {
        parent_origin = skeleton.bones[static_cast<std::size_t>(bone.parent)].origin;
    }
    return bone.origin - parent_origin;
}

std::string ik_off_without_graph_text(const DeformSkeleton &skeleton, BoneIndex bone, FrameIndex frame) {
    return "gizmo: refusing to key " + ik_bone_label(skeleton, bone) + " at frame " + std::to_string(frame) +
           ": this motion has that IK SWITCHED OFF at this frame (the judgement is motion_sampler.h's "
           "ik_switch_on -- the only implementation of 'is this IK enabled at this frame'), and a bone only "
           "drives its chain while its IK is enabled: the handle moves on screen and the picture does not "
           "(ticket 19's silent no-op). This session also carries NO constraint graph (no --ik-graph), so "
           "'grab the IK bone = take this frame over' is not available here either. NOTHING was written.";
}

std::string physics_driven_refusal_text(const DeformSkeleton &skeleton, BoneIndex bone, FrameIndex frame) {
    return "gizmo: refusing to key " + ik_bone_label(skeleton, bone) + " at frame " + std::to_string(frame) +
           ": this session's physics world drove that bone's pose on this frame (the write-back in the pose channel"
           " says so), so the key would not reproduce - under physics that bone's pose comes from the world, not"
           " from the key, and the same key would show a different pose the moment the world runs again."
           " The drag itself followed the pointer (the candidate pose is a gesture override, not edit data), and"
           " NOTHING was written: no key, no undo entry.";
}

std::string rotate_handle_refusal_text(const DeformSkeleton &skeleton, BoneIndex bone, FrameIndex frame) {
    return "gizmo: refusing to grab the ROTATE handle of " + ik_bone_label(skeleton, bone) + " at frame " +
           std::to_string(frame) +
           ": MMD's IK is driven by the GOAL POINT's position (the chain follows that "
           "bone's world position), so rotating it moves no link of the chain -- the key would be written and "
           "the picture would not change by one pixel (the silent no-op measured in ticket 19). Move the goal "
           "with the TRANSLATE handle (or key the translation); NOTHING was written.";
}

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

GizmoOpResult GizmoSession::run_op(GizmoGesture &gesture, const GizmoOp &op, int index, ViewportSite site) {
    renew_the_gesture(gesture);
    gesture.site = site;
    GizmoOpResult result = run_op_inner(gesture, op, index);
    fill_stack_fields(result);
    fill_ik_fields(gesture, result);
    return result;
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
        const int identity = timeline().edit().model_at(model)->model_identity();
        //   换模型就是换选择（骨只在一份模型里有名字）；同一个模型上再选一根只是把它并进那一组。
        const Selection standing =
            selection().model_identity == identity ? selection() : the_selection_on_the_model(selection(), identity);
        const Selection landing =
            the_selection_after_a_bone_click(standing, static_cast<BoneIndex>(op.bone), op.select_mode);
        timeline().take_the_view(write_the_selection(timeline().view(), landing));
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

GizmoOpResult GizmoSession::run_keypose_op(GizmoGesture &gesture, const GizmoOp &op, int index) {
    GizmoOpResult result = prepare_result(gesture, "keypose", index);
    result.frame = op.edit_frame;
    std::string error;
    if (!evaluate_at(gesture, op.edit_frame, &error)) {
        result.error = error;
        return result;
    }
    if (the_camera_is_the_write_target(op.edit_bone))
        return key_the_camera(gesture, op);
    if (timeline().models() == 0) {
        result.error = "[FAIL] gizmo: the session has no model instance";
        return result;
    }
    if (selection().bones.empty() && !selection().controller.empty())
        return key_the_controller(gesture, op, result);
    const GizmoModel model = the_model();
    if (model.asset == nullptr) {
        result.error = model_out_of_range_text();
        return result;
    }
    const DeformSkeleton &skeleton = model.asset->skeleton;
    //   候选姿态里形态权重那几格也是这一次回车写的东西：候选姿态交出去说的就是"手上那一份"。
    const GestureOverride candidate = timeline().gesture_override();
    std::vector<GestureOverrideMorph> morph_targets;
    if (candidate.belongs_to(selection().model_identity)) {
        for (const GestureOverrideMorph &entry : candidate.morphs) {
            if (entry.holds())
                morph_targets.push_back(entry);
        }
    }

    //   写的目标是选择：回车写出选中的那一组。一根骨的名字是单骨那条老入口，它已经在这组里时写的仍是
    //   整组（选择就是写的目标）；它不在这组里时，那一下只写这一根（脚本那几条老 op 的形状）。
    std::vector<BoneIndex> targets;
    if (op.edit_bone.empty()) {
        targets = selection().bones;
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
        if (std::find(selection().bones.begin(), selection().bones.end(), named) != selection().bones.end()) {
            targets = selection().bones;
        } else {
            timeline().take_the_view(
                write_the_selection(timeline().view(), the_selection_with_one_bone(selection(), named)));
            targets = selection().bones;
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
    gesture.dragging = false;

    result.bone = static_cast<int>(selection().main_bone());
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
    if (pose != nullptr && gesture.candidate_seed_bone == result.bone && !gesture.candidate_seed_pose_sha256.empty()) {
        result.pose_before_sha256 = gesture.candidate_seed_pose_sha256;
        result.bone_world_before = gesture.candidate_seed_bone_world;
    } else {
        result.pose_before_sha256 = pose_digest_at(op.edit_frame, result.bone, &result.bone_world_before);
    }
    capture_upload_before(gesture, result);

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
            fill_range_after_edit(gesture, result);
            return result;
        }
        PreparedBone one;
        one.bone = bone;
        one.name = skeleton.bones[static_cast<std::size_t>(bone)].name;
        one.key_space = result.group[target].transform;
        one.subject = takeover_subject_of(one.name, op.edit_frame);
        one.commits_a_candidate = candidate.belongs_to(selection().model_identity) && candidate.at(bone) != nullptr;
        result.takeover_considered = result.takeover_considered || one.subject.is_ik_bone;
        if (one.commits_a_candidate && one.subject.is_ik_bone && !one.subject.ik_on_at_frame)
            result.takeover_ik_off = true;
        prepared.push_back(one);
    }
    bool any_candidate = false;
    for (const PreparedBone &one : prepared) {
        const GestureOverrideBone *entry =
            candidate.belongs_to(selection().model_identity) ? candidate.at(one.bone) : nullptr;
        if (entry == nullptr)
            continue;
        any_candidate = true;
        if (one.subject.is_ik_bone && entry->has_rotation) {
            refuse_takeover(result, rotate_handle_refusal_text(skeleton, one.subject.ik_bone,
                                                               static_cast<FrameIndex>(op.edit_frame)));
            fill_range_after_edit(gesture, result);
            return result;
        }
        if (one.subject.is_ik_bone && !one.subject.ik_on_at_frame) {
            refuse_takeover(result, one.subject.ik_off_message);
            fill_range_after_edit(gesture, result);
            return result;
        }
    }

    //   一次回车一条事务：组里每根骨各写一个键，撤销栈上只落一条（口在这一次调用两头开合的就是那条事务）。
    EditOutcome combined;
    bool first = true;
    //   一条事务里骨键与形态键都落下去：一次调用 = 一条撤销项，两个都写进去。
    const auto fold = [&combined, &first](const EditOutcome &outcome) {
        if (first) {
            combined = outcome;
            first = false;
            return;
        }
        combined.ok = combined.ok && outcome.ok;
        combined.wrote_edit = combined.wrote_edit || outcome.wrote_edit;
        combined.changed = combined.changed || outcome.changed;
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
        const EditOutcome outcome = apply_edit_request(the_operator_session(), edit, &timeline().carrier());
        fold(outcome);
        if (outcome.ok && one.commits_a_candidate && one.subject.is_graph_chain) {
            run_takeover_for(result, one.subject, op.edit_frame);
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
        fold(apply_morph_edit_request(the_operator_session(), morph_edit, &timeline().carrier()));
        any_candidate = true;
    }
    result.edit = combined;
    fill_range_after_edit(gesture, result);
    //   候选姿态交出给编辑数据：回车之后它不再存在（这一帧再算一遍读的就是刚写下的那几个键）。
    if (result.edit.ok && any_candidate) {
        timeline().clear_gesture_override();
        forget_the_gesture(gesture);
    }

    result.ok = result.edit.ok && (result.takeover_attempted ? result.takeover.ok : true);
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

GizmoOpResult GizmoSession::key_the_camera(GizmoGesture &gesture, const GizmoOp &op) {
    GizmoOpResult result = prepare_result(gesture, "keypose", -1);
    result.frame = op.edit_frame;
    const CameraParameters framing = timeline().scene_camera_only(static_cast<FrameIndex>(op.edit_frame)).camera;
    CameraKeyRequest request;
    request.frame = op.edit_frame;
    request.look_at = framing.look_at;
    request.angle = framing.angle;
    request.distance = framing.distance;
    request.fov_degrees = framing.fov_degrees;
    request.perspective = framing.perspective;
    forget_the_gesture(gesture);
    result.moved_camera = true;
    result.camera = framing;
    result.edit = apply_camera_key_request(the_operator_session(), request);
    fill_range_after_edit(gesture, result);
    if (result.edit.ok && result.edit.wrote_edit) {
        timeline().clear_gesture_override();
        result.camera_replaced = true;
    }
    result.ok = result.edit.ok;
    if (!result.ok)
        result.error = result.edit.problem.empty() ? std::string("[FAIL] gizmo: the camera key was not written")
                                                   : result.edit.problem;
    note("[INFO] gizmo: keypose the scene camera at frame=" + std::to_string(op.edit_frame) + " look_at=(" +
         vec3_values_to_text(framing.look_at) + ") angle=(" + vec3_values_to_text(framing.angle) +
         ") distance=" + float_text(framing.distance) + " fov=" + float_text(framing.fov_degrees) +
         "; write-back seam: the operator '" + result.edit.operator_name + "' status=" + result.edit.status +
         " wrote_edit=" + (result.edit.wrote_edit ? "1" : "0"));
    for (const std::string &line : split(result.edit.log, '\n')) {
        if (!line.empty())
            note(line);
    }
    return result;
}

GizmoOpResult GizmoSession::key_the_controller(GizmoGesture &gesture, const GizmoOp &op, GizmoOpResult &result) {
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
    if (!gesture.candidate_seed_pose_sha256.empty())
        result.pose_before_sha256 = gesture.candidate_seed_pose_sha256;
    else
        result.pose_before_sha256 = pose_digest_at(op.edit_frame, -1, &result.bone_world_before);
    capture_upload_before(gesture, result);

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
    WritingContext ctx(the_operator_session());
    ctx.read.gesture = &gesture;
    ctx.read.active_model = model_index();
    borrow_session_for_operator("set_controller_value", timeline(), ctx);
    OperatorResult answer;
    std::string problem;
    const CallStatus status =
        OperatorDoor::instance().call("set_controller_value", params, answer, ctx, timeline(), &problem);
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
    forget_the_gesture(gesture);
    if (written_ok)
        timeline().clear_gesture_override();
    fill_range_after_edit(gesture, result);
    result.ok = written_ok;
    if (!result.ok)
        result.error = result.edit.problem;
    note("[INFO] gizmo: keypose controller '" + name + "' frame=" + std::to_string(op.edit_frame) + " value (" +
         vec3_values_to_text(value.translate) + ") wrote=" + (result.edit.wrote_edit ? "1" : "0") +
         " (the controller's own key; not one bone of the chain got a key)");
    return result;
}

GizmoOpResult GizmoSession::edit_pose_component(GizmoGesture &gesture, const GizmoPoseEditRequest &request, int index) {
    renew_the_gesture(gesture);
    GizmoOpResult result = prepare_result(gesture, "panel_edit", index);
    result.frame = request.frame;
    const auto fail = [&](const std::string &why) {
        result.ok = false;
        result.error = why;
        return result;
    };
    const int slot = pose_component_slot(request.component);
    if (slot < 0) {
        return fail("[FAIL] gizmo: the component name '" + request.component + "' is not recognised (only " +
                    pose_component_names_text(" / ") + ")");
    }
    std::string error;
    if (!evaluate_at(gesture, request.frame, &error))
        return fail(error);
    const GizmoModel model = the_model();
    if (model.asset == nullptr)
        return fail(model_out_of_range_text());
    const DeformSkeleton &skeleton = model.asset->skeleton;
    const BoneIndex bone = skeleton.find(request.bone_name);
    if (bone < 0) {
        return fail("[FAIL] gizmo: the bone named by the number change '" + request.bone_name +
                    "' is not in the model (this model has " + std::to_string(skeleton.bones.size()) + " bones)");
    }
    const std::vector<ModelEvaluation> &results = edit_pose_pass(timeline());
    const ModelEvaluation *evaluated = the_model_pose(results);
    if (evaluated == nullptr || static_cast<std::size_t>(bone) >= evaluated->bones.size()) {
        return fail("[FAIL] gizmo: cannot get frame " + std::to_string(request.frame) + "");
    }
    result.bone = static_cast<int>(bone);
    result.bone_name = request.bone_name;
    //   面板的数值格与手势读同一处判定：这一格属于平移还是旋转由组件自己说，成不成立由骨自己说。
    const bool rotation_component = pose_component_decls()[static_cast<std::size_t>(slot)].rotation;
    if (!the_gesture_applies_to(skeleton.bones[static_cast<std::size_t>(bone)], rotation_component)) {
        return fail(
            std::string("[FAIL] gizmo: refusing to write the ") + (rotation_component ? "rotation" : "translation") +
            " component " + request.component + " of bone #" + std::to_string(bone) + " '" + request.bone_name +
            "': this bone's own bits say it cannot be " + (rotation_component ? "rotated" : "moved") +
            ", so the panel's number does not apply to it; NOTHING was written and the undo stack did not move");
    }
    timeline().take_the_view(write_the_selection(timeline().view(), the_selection_with_one_bone(selection(), bone)));

    const BonePose &pose = evaluated->bones[static_cast<std::size_t>(bone)];
    GizmoTransform key_space{key_space_translation(pose), key_space_rotation(pose)};
    const int translation_slots = pose_translation_component_count();
    if (slot < translation_slots) {
        float *value = &key_space.translate.x;
        value[slot] = static_cast<float>(request.value);
    } else {
        float *value = &key_space.rotate.x;
        value[slot - translation_slots] = static_cast<float>(request.value);
    }
    if (rotation_component) {
        //  骨自己写下的那一根轴：写下去的那一份旋转从这里折过去（预览那一条走同一处），于是键里只绕那一根。
        result.projection =
            project_onto_the_fixed_axis(skeleton.bones[static_cast<std::size_t>(bone)], key_space.rotate);
        key_space.rotate = result.projection.rotation;
    }
    result.transform = key_space;
    result.transform_sha256 = gizmo_transform_sha256(key_space);
    result.pose_before_sha256 = pose_digest_at(request.frame, result.bone, &result.bone_world_before);
    capture_upload_before(gesture, result);

    EditRequest edit;
    edit.model = model_index();
    edit.kind = EditKind::Set;
    edit.frame = request.frame;
    edit.bone = result.bone;
    edit.bone_name = request.bone_name;
    edit.transform = key_space;
    edit.has_translation = !rotation_component;
    edit.has_rotation = rotation_component;
    result.edit_transform_given = true;
    result.edit_transform = key_space;
    result.edit_has_translation = edit.has_translation;
    result.edit_has_rotation = edit.has_rotation;

    result.edit = apply_edit_request(the_operator_session(), edit, &timeline().carrier());
    fill_range_after_edit(gesture, result);
    result.ok = result.edit.ok;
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

GizmoSession::TakeoverSubject GizmoSession::takeover_subject_of(const std::string &bone_name, int frame) const {
    TakeoverSubject subject;
    const GizmoModel model = the_model();
    if (model.asset == nullptr)
        return subject;
    const DeformSkeleton &skeleton = model.asset->skeleton;
    const BoneIndex bone = skeleton.find(bone_name);
    if (bone < 0)
        return subject;
    subject.ik_bone = bone;
    subject.is_ik_bone = skeleton.bones[static_cast<std::size_t>(bone)].ik.enabled;
    if (!subject.is_ik_bone)
        return subject;
    MotionSampler sampler(*model.asset, model.value->motion());
    subject.ik_on_at_frame = sampler.ik_switch_at(static_cast<FrameIndex>(frame), bone);
    if (const IkConstraintGraph *graph = timeline().ik_graph_of(model_index())) {
        std::size_t constraint = 0;
        BoneIndex resolved = -1;
        std::string error;
        if (ik_takeover_resolve_subject(*graph, skeleton, bone_name, constraint, resolved, error)) {
            subject.is_graph_chain = true;
            subject.constraint = constraint;
            subject.chain_token = bone_name;
        }
    }
    if (!subject.ik_on_at_frame) {
        subject.ik_off_message =
            subject.is_graph_chain
                ? ik_takeover_ik_off_message(skeleton, *timeline().ik_graph_of(model_index()), subject.constraint, bone,
                                             static_cast<FrameIndex>(frame))
                : ik_off_without_graph_text(skeleton, bone, static_cast<FrameIndex>(frame));
    }
    return subject;
}

void GizmoSession::run_takeover_for(GizmoOpResult &result, const TakeoverSubject &subject, int frame) {
    result.takeover_attempted = true;
    result.takeover_chain = subject.chain_token;
    result.graph_sha_before = timeline().ik_graph_sha256(model_index());
    result.graph_slot_before = timeline().edit_graph_slot();
    IkTakeoverRequest request;
    request.model = model_index();
    request.chain = subject.chain_token;
    request.frame = frame;
    result.takeover = apply_takeover_request(the_operator_session(), request);
    result.graph_sha_after = timeline().ik_graph_sha256(model_index());
    result.graph_slot_after = timeline().edit_graph_slot();
    note("[INFO] gizmo: the takeover half bone '" + result.bone_name + "' chain='" + subject.chain_token +
         "' frame=" + std::to_string(frame) + "; operator '" + result.takeover.operator_name +
         "' found=" + (result.takeover.operator_found ? "1" : "0") + " status=" + result.takeover.status +
         " wrote_edit=" + (result.takeover.wrote_edit ? "1" : "0") + "; graph text sha256 " +
         (result.graph_sha_before.empty() ? std::string("absent") : result.graph_sha_before) + " -> " +
         (result.graph_sha_after.empty() ? std::string("absent") : result.graph_sha_after) + " (driven frames " +
         std::to_string(ik_graph_driven_frames()) + "; the summary cell " + result.graph_slot_before + " -> " +
         result.graph_slot_after + ")");
    for (const std::string &line : split(result.takeover.log, '\n')) {
        if (!line.empty())
            note(line);
    }
    if (!result.takeover.ok) {
        result.ok = false;
        result.error = "[FAIL] gizmo: the controller key half did not happen:" + result.takeover.problem;
        note(result.error);
    }
}

}
}
