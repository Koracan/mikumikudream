#include "session/gizmo_session.h"

#include "session/view_write.h"
#include "core/env.h"

#include "eval/camera_edit.h"
#include "eval/ik_apply.h"
#include "eval/ik_pose.h"
#include "eval/ik_takeover.h"
#include "eval/motion_edit.h"
#include "eval/motion_sampler.h"
#include "eval/pose_components.h"
#include "session/app_session.h"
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
        const EditOutcome outcome = apply_edit_request(timeline(), edit, &timeline().carrier());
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
        fold(apply_morph_edit_request(timeline(), morph_edit, &timeline().carrier()));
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
    result.edit = apply_camera_key_request(timeline(), request);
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

}
}
