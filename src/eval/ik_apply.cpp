#include "eval/ik_apply.h"

#include "eval/internal_ik.h"
#include "eval/motion_edit.h"
#include "eval/motion_sampler.h"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <memory>

namespace mmdm {
namespace {

std::string number_text(float value) {
    char buffer[40];
    std::snprintf(buffer, sizeof(buffer), "%.9g", static_cast<double>(value));
    return std::string(buffer);
}

//  求解器读的初值与它交回来的姿态都是"每根骨一个世界变换"：与 collapse 那条折叠读的是同一份。
std::vector<IkBoneTransform> world_pose_of(const ModelEvaluation &evaluation) {
    std::vector<IkBoneTransform> pose;
    pose.reserve(evaluation.bones.size());
    for (const BonePose &bone : evaluation.bones)
        pose.push_back(
            IkBoneTransform{Vec3{bone.world.m[3], bone.world.m[7], bone.world.m[11]}, quat_from_mat4(bone.world)});
    return pose;
}

Mat4 world_of(const IkBoneTransform &transform) { return mat4_from_trs(transform.position, transform.rotation); }

//  控制器捕获在哪个父骨的空间里：父骨这一帧的世界变换。父骨空 = 世界单位阵。
Mat4 parent_world_of_controller(const ModelInstance &model, const ModelEvaluation &evaluation,
                                const std::string &name) {
    const ControllerTrack *track = find_controller_track(model.motion, name);
    if (track == nullptr || track->parent_bone.empty())
        return mat4_identity();
    const BoneIndex parent = model.skeleton().find(track->parent_bone);
    if (parent < 0 || static_cast<std::size_t>(parent) >= evaluation.bones.size())
        return mat4_identity();
    return evaluation.bones[static_cast<std::size_t>(parent)].world;
}

//  手势候选里这个控制器的那一格：只在这一帧真的握着候选值时才算数。
const GestureOverrideController *held_candidate(const GestureOverride &candidate, std::size_t model_index,
                                                const std::string &name) {
    const GestureOverrideController *entry = candidate.controller_at(name);
    return (entry != nullptr && entry->holds() && candidate.belongs_to(model_index)) ? entry : nullptr;
}

}

std::string ik_apply_text(const IkApplyReadings &readings) {
    if (!readings.ran)
        return "this frame ran no controller solve (the session holds no constraint graph)";
    std::string out = "the controller half of this frame: " + std::to_string(readings.constraints) +
                      " constraint(s), " + std::to_string(readings.controller_sourced) + " of them from controllers, " +
                      std::to_string(readings.solved) + " solved, " + std::to_string(readings.without_a_value) +
                      " without a value on this frame, " + std::to_string(readings.switched_off) +
                      " switched off by the motion's own IK record, " + std::to_string(readings.refused) +
                      " refused; max residual " + number_text(readings.max_residual) + " m" +
                      (readings.worst.empty() ? std::string() : (" (constraint '" + readings.worst + "')"));
    return out;
}

bool controller_world_position(std::size_t model_index, const ModelInstance &model, const ModelEvaluation &evaluation,
                               FrameIndex frame, const GestureOverride &candidate, const std::string &name, Vec3 *out) {
    if (name.empty())
        return false;
    const ControllerReading reading = read_controller_value(model, name, frame);
    if (reading.place.kind == ControllerKind::Missing)
        return false;
    if (reading.place.kind == ControllerKind::Bone) {
        const BoneIndex bone = reading.place.bone;
        if (bone < 0 || static_cast<std::size_t>(bone) >= evaluation.bones.size())
            return false;
        if (out != nullptr) {
            const Mat4 &world = evaluation.bones[static_cast<std::size_t>(bone)].world;
            *out = Vec3{world.m[3], world.m[7], world.m[11]};
        }
        return true;
    }
    const ControllerTrack *track = find_controller_track(model.motion, name);
    if (track == nullptr)
        return false;
    SampledController value;
    sample_controller_track(model.motion, name, frame, &value);
    if (const GestureOverrideController *held = held_candidate(candidate, model_index, name)) {
        if (held->has_position)
            value.offset = held->position;
        if (held->has_rotation)
            value.rotation = Vec4{held->rotation.x, held->rotation.y, held->rotation.z, held->rotation.w};
    }
    const ControllerWorld world =
        controller_in_world(*track, value, parent_world_of_controller(model, evaluation, name));
    if (out != nullptr)
        *out = world.position;
    return true;
}

IkApplyReadings apply_controller_ik(const IkConstraintGraph &graph, std::size_t model_index, const ModelInstance &model,
                                    FrameIndex frame, const GestureOverride &candidate, ModelEvaluation &evaluation) {
    IkApplyReadings out;
    const DeformSkeleton &skeleton = model.skeleton();
    if (evaluation.bones.size() != skeleton.bones.size())
        return out;
    out.ran = true;
    out.constraints = graph.constraints.size();
    const long long samplers_before = controller_value_samplers();
    const IkSolveAccount solver_before = internal_ik_account();

    std::vector<IkBoneTransform> pose = world_pose_of(evaluation);
    out.pose_copies++;
    std::vector<BoneIndex> written;
    const auto remember = [&written](BoneIndex bone) {
        if (std::find(written.begin(), written.end(), bone) == written.end())
            written.push_back(bone);
    };

    //   动作自带的 IK 开关（ik_switch_on 是唯一判定）只在这条链的末端本来就是一根 IK 骨时才需要那一份采样：
    //   合成的链末端是手首，不受它管，于是默认路径不为它付一次整份动作的采样。
    bool a_switch_can_be_off = false;
    for (const IkConstraint &constraint : graph.constraints) {
        if (constraint.source != IkConstraintSource::kController)
            continue;
        if (constraint.end_bone < 0 || static_cast<std::size_t>(constraint.end_bone) >= skeleton.bones.size())
            continue;
        if (skeleton.bones[static_cast<std::size_t>(constraint.end_bone)].ik.enabled)
            a_switch_can_be_off = true;
    }
    SampledMotion sampled;
    std::unique_ptr<MotionSampler> sampler;
    if (a_switch_can_be_off) {
        sampler = std::make_unique<MotionSampler>(model);
        sampler->sample(frame, sampled);
        out.sampler_builds++;
    }

    for (const IkConstraint &base : graph.constraints) {
        if (base.source != IkConstraintSource::kController)
            continue;
        ++out.controller_sourced;
        IkApplyEntry entry;
        entry.constraint = base.name;
        entry.controller = base.goal_controller;

        IkPole pole;
        if (base.has_pole()) {
            Vec3 position;
            if (controller_world_position(model_index, model, evaluation, frame, candidate, base.pole_controller,
                                          &position)) {
                pole.has = true;
                pole.position = position;
            }
        }

        const bool has_a_key = read_controller_value(model, base.goal_controller, frame).has_key;
        const bool held = held_candidate(candidate, model_index, base.goal_controller) != nullptr;
        Vec3 goal;
        if (!controller_world_position(model_index, model, evaluation, frame, candidate, base.goal_controller, &goal) ||
            (!has_a_key && !held)) {
            entry.has_value = false;
            ++out.without_a_value;
            out.entries.push_back(std::move(entry));
            continue;
        }
        entry.has_value = true;

        if (a_switch_can_be_off && !ik_switch_on(sampled, base.end_bone)) {
            entry.switched_off = true;
            ++out.switched_off;
            out.entries.push_back(std::move(entry));
            continue;
        }

        IkConstraint constraint = base;
        constraint.goal_bone = -1;
        constraint.goal_bone_name.clear();
        constraint.goal_position = goal;
        IkSolveResult solved;
        if (!solve_internal_ik(skeleton, constraint, pose, pole, solved)) {
            entry.problem = "the constraint '" + base.name + "' cannot be solved on this frame";
            for (const IkSolveWarning &warning : solved.warnings)
                entry.problem += "; " + warning.code + ": " + warning.message;
            ++out.refused;
            out.entries.push_back(std::move(entry));
            continue;
        }
        pose = solved.bones;
        entry.applied = true;
        entry.outcome = ik_solve_outcome_name(solved.outcome);
        entry.residual = solved.residual;
        entry.end = solved.end_position;
        entry.goal = solved.goal;
        for (const IkConstraintLink &link : base.links) {
            if (link.bone < 0 || static_cast<std::size_t>(link.bone) >= skeleton.bones.size())
                continue;
            remember(link.bone);
            entry.bones.push_back(skeleton.bones[static_cast<std::size_t>(link.bone)].name);
        }
        ++out.solved;
        if (entry.residual >= out.max_residual) {
            out.max_residual = entry.residual;
            out.worst = base.name;
        }
        out.entries.push_back(std::move(entry));
    }

    out.sampler_builds += static_cast<std::size_t>(controller_value_samplers() - samplers_before);
    {
        const IkSolveAccount solver_after = internal_ik_account();
        out.hierarchy_builds +=
            static_cast<std::size_t>(solver_after.hierarchy_builds - solver_before.hierarchy_builds);
        out.internal_pose_copies += static_cast<std::size_t>(solver_after.pose_copies - solver_before.pose_copies);
    }

    for (const BoneIndex bone : written) {
        const std::size_t index = static_cast<std::size_t>(bone);
        BonePose &slot = evaluation.bones[index];
        const Mat4 world = world_of(pose[index]);
        slot.world = world;
        const BoneIndex parent = skeleton.bones[index].parent;
        const Mat4 parent_world = parent >= 0 && static_cast<std::size_t>(parent) < pose.size()
                                      ? world_of(pose[static_cast<std::size_t>(parent)])
                                      : mat4_identity();
        slot.local = mat4_mul(mat4_inverse_rigid(parent_world), world);
    }
    return out;
}

}
