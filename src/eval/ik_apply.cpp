#include "eval/ik_apply.h"

#include "core/env.h"
#include "eval/ik_chains.h"
#include "eval/internal_ik.h"
#include "eval/motion_edit.h"
#include "eval/motion_sampler.h"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <memory>
#include <utility>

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
Mat4 parent_world_of_controller(const ModelAsset &asset, const MotionValue &motion, const ModelEvaluation &evaluation,
                                const std::string &name) {
    const ControllerTrackValue *track = find_controller_track(motion, name);
    if (track == nullptr || track->parent_bone.empty())
        return mat4_identity();
    const BoneIndex parent = asset.skeleton.find(track->parent_bone);
    if (parent < 0 || static_cast<std::size_t>(parent) >= evaluation.bones.size())
        return mat4_identity();
    return evaluation.bones[static_cast<std::size_t>(parent)].world;
}

//  手势候选里这个控制器的那一格：只在这一帧真的握着候选值时才算数。归属按模型在文档里那个号判，不按它占的槽。
const GestureOverrideController *held_candidate(const GestureOverride &candidate, int model_identity,
                                                const std::string &name) {
    const GestureOverrideController *entry = candidate.controller_at(name);
    return (entry != nullptr && entry->holds() && candidate.belongs_to(model_identity)) ? entry : nullptr;
}

//  这一帧这一份模型读过的控制器值：一个名字只采一次样，写进这一帧的多条约束（目标与极向量）共用那一份。
class TheFrameControllers {
  public:
    TheFrameControllers(const ModelAsset &asset, const MotionValue &motion, FrameIndex frame,
                        const MotionSampler &sampler)
        : asset_(asset), motion_(motion), frame_(frame), sampler_(sampler) {}

    ControllerReading of(const std::string &name) {
        for (const Row &row : rows_) {
            if (row.name == name)
                return row.reading;
        }
        rows_.push_back(Row{name, read_controller_value(asset_, motion_, name, frame_, &sampler_)});
        return rows_.back().reading;
    }

    std::size_t samples() const { return rows_.size(); }

  private:
    struct Row {
        std::string name;
        ControllerReading reading;
    };

    const ModelAsset &asset_;
    const MotionValue &motion_;
    FrameIndex frame_;
    const MotionSampler &sampler_;
    std::vector<Row> rows_;
};

//  一份已经采到的读数落在世界哪一点：骨型是那根骨的头，非骨控制器按 parent_bone 的空间把值搬过去。
//  同一次落地也交出它的转：骨型控制器的值是那根骨的键，没有转这一档。
bool world_position_of_reading(int model_identity, const ModelAsset &asset, const MotionValue &motion,
                               const ModelEvaluation &evaluation, const ControllerReading &reading,
                               const GestureOverride &candidate, const std::string &name, Vec3 *out, IkTurn *out_turn) {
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
    const ControllerTrackValue *track = find_controller_track(motion, name);
    if (track == nullptr)
        return false;
    SampledController value;
    value.offset = reading.value;
    value.rotation = reading.rotation;
    if (const GestureOverrideController *held = held_candidate(candidate, model_identity, name)) {
        if (held->has_position)
            value.offset = held->position;
        if (held->has_rotation)
            value.rotation = Vec4{held->rotation.x, held->rotation.y, held->rotation.z, held->rotation.w};
    }
    const Mat4 parent_world = parent_world_of_controller(asset, motion, evaluation, name);
    const ControllerWorld world = controller_in_world(*track, value, parent_world);
    if (out != nullptr)
        *out = world.position;
    if (out_turn != nullptr) {
        *out_turn = ik_turn_of_value(Quat{value.rotation.x, value.rotation.y, value.rotation.z, value.rotation.w},
                                     parent_world);
    }
    return true;
}

}

std::string ik_apply_text(const IkApplyReadings &readings) {
    if (!readings.ran)
        return "this frame ran no controller solve (the session holds no chain to solve)";
    const IkApplyEntry *furthest = nullptr;
    for (const IkApplyEntry &entry : readings.entries) {
        if (entry.applied && (furthest == nullptr || entry.requested_distance > furthest->requested_distance))
            furthest = &entry;
    }
    std::string out = "the controller half of this frame: " + std::to_string(readings.constraints) +
                      " constraint(s), " + std::to_string(readings.controller_sourced) + " of them from controllers, " +
                      std::to_string(readings.solved) + " solved, " + std::to_string(readings.without_a_value) +
                      " without a value on this frame, " + std::to_string(readings.switched_off) +
                      " switched off by the motion's own IK record, " + std::to_string(readings.refused) +
                      " refused; max residual " + number_text(readings.max_residual) + " m" +
                      (readings.worst.empty() ? std::string() : (" (constraint '" + readings.worst + "')"));
    if (furthest != nullptr) {
        char requested[160];
        std::snprintf(requested, sizeof(requested), "%.9g,%.9g,%.9g", static_cast<double>(furthest->requested_goal.x),
                      static_cast<double>(furthest->requested_goal.y), static_cast<double>(furthest->requested_goal.z));
        out += "; the end stands " + number_text(furthest->requested_distance) +
               " MMD units from the requested goal (" + requested + ")";
    }
    return out;
}

bool controller_world_position(int model_identity, const ModelAsset &asset, const MotionValue &motion,
                               const ModelEvaluation &evaluation, FrameIndex frame, const GestureOverride &candidate,
                               const std::string &name, Vec3 *out) {
    if (name.empty())
        return false;
    const ControllerReading reading = read_controller_value(asset, motion, name, frame);
    return world_position_of_reading(model_identity, asset, motion, evaluation, reading, candidate, name, out, nullptr);
}

bool ik_value_world(int model_identity, const ModelAsset &asset, const MotionValue &motion,
                    const ModelEvaluation &evaluation, FrameIndex frame, const GestureOverride &candidate,
                    const IkValuePlace &place, Vec3 *out) {
    if (place.in_a_bone)
        return controller_world_position(model_identity, asset, motion, evaluation, frame, candidate, place.name, out);
    //   轨道在：照控制器自己的值读；轨道还不在：它以后会长在捕获位置，这就是这一帧显示的点。
    if (read_controller_value(asset, motion, place.name, frame).place.kind != ControllerKind::Missing)
        return controller_world_position(model_identity, asset, motion, evaluation, frame, candidate, place.name, out);
    *out = mat4_transform_point(parent_world_of_controller(asset, motion, evaluation, place.capture_bone), place.rest);
    return true;
}

bool ik_value_landing_at(const ModelAsset &asset, const MotionValue &motion, const ModelEvaluation &evaluation,
                         const IkValuePlace &place, const Vec3 &world, Vec3 *out, std::string &error) {
    const DeformSkeleton &skeleton = asset.skeleton;
    const auto world_of = [&evaluation](BoneIndex bone) {
        return bone >= 0 && static_cast<std::size_t>(bone) < evaluation.bones.size()
                   ? evaluation.bones[static_cast<std::size_t>(bone)].world
                   : Mat4{};
    };
    if (place.in_a_bone) {
        const BoneIndex bone = skeleton.find(place.name);
        if (bone < 0 || static_cast<std::size_t>(bone) >= skeleton.bones.size() ||
            static_cast<std::size_t>(bone) >= evaluation.bones.size()) {
            error = "the bone '" + place.name + "' this chain's goal lives on is not in this model's skeleton";
            return false;
        }
        const BonePose &pose = evaluation.bones[static_cast<std::size_t>(bone)];
        const BoneIndex parent = skeleton.bones[static_cast<std::size_t>(bone)].parent;
        const Vec3 in_parent = mat4_transform_point(mat4_inverse_rigid(world_of(parent)), world);
        *out = in_parent - (pose.base_translate + pose.append_translate);
        return true;
    }
    const ControllerTrackValue *track = find_controller_track(motion, place.name);
    const std::string &parent_bone = track != nullptr ? track->parent_bone : place.capture_bone;
    const Vec3 rest = track != nullptr ? track->rest : place.rest;
    const Mat4 parent_world = parent_bone.empty() ? Mat4{} : world_of(skeleton.find(parent_bone));
    *out = mat4_transform_point(mat4_inverse_rigid(parent_world), world) - rest;
    return true;
}

IkApplyReadings apply_controller_ik(const std::vector<IkConstraint> &constraints, int model_identity,
                                    const ModelAsset &asset, const MotionValue &motion, FrameIndex frame,
                                    const GestureOverride &candidate, ModelEvaluation &evaluation,
                                    const MotionSampler *sampler) {
    IkApplyReadings out;
    const DeformSkeleton &skeleton = asset.skeleton;
    if (evaluation.bones.size() != skeleton.bones.size())
        return out;
    out.ran = true;
    out.constraints = constraints.size();
    for (const IkConstraint &constraint : constraints) {
        if (constraint.source == IkConstraintSource::kController)
            ++out.controller_sourced;
    }
    //  一张只带 model 约束的图在这一半上一分钱都不该付：上面那两个数就是全部答案，姿态不复制、控制器不读。
    std::vector<IkBoneTransform> pose;
    if (out.controller_sourced != 0) {
        pose = world_pose_of(evaluation);
        out.pose_copies++;
    }
    if (out.controller_sourced == 0)
        return out;
    //   借求值器这一拍自己那一份采样器；借不到（这一帧没有求值器采过这份模型）就为这一帧建一份，读数会说出来。
    std::unique_ptr<MotionSampler> own_sampler;
    const MotionSampler *reader = sampler;
    if (reader == nullptr) {
        own_sampler = std::make_unique<MotionSampler>(asset, motion);
        reader = own_sampler.get();
        out.sampler_builds++;
    }
    const IkSolveAccount solver_before = internal_ik_account();

    std::vector<BoneIndex> chain_links;
    const auto remember = [&chain_links](BoneIndex bone) {
        if (std::find(chain_links.begin(), chain_links.end(), bone) == chain_links.end())
            chain_links.push_back(bone);
    };

    //   这条链这一帧的开关只有一个来源：动作里的 IK 轨（ik_switches_at 是唯一读法），一条没有键的轨就算开。链的
    //   开关骨由约束自己说（派生链是 IK 骨，合成的链是末端骨），所以这里读的是这条链的开关；一根末端骨没有 PMX IK
    //   不意味着它的链永远算开。
    SampledIk switches;
    ik_switches_at(asset, motion, frame, switches);

    TheFrameControllers controllers(asset, motion, frame, *reader);
    for (const IkConstraint &base : constraints) {
        if (base.source != IkConstraintSource::kController)
            continue;
        IkApplyEntry entry;
        entry.constraint = base.name;
        entry.controller = base.goal_controller;

        IkPole pole;
        if (base.has_pole()) {
            Vec3 position;
            if (world_position_of_reading(model_identity, asset, motion, evaluation,
                                          controllers.of(base.pole_controller), candidate, base.pole_controller,
                                          &position, nullptr)) {
                pole.has = true;
                pole.position = position;
            }
        }

        const ControllerReading goal_reading = controllers.of(base.goal_controller);
        const bool held = held_candidate(candidate, model_identity, base.goal_controller) != nullptr;
        Vec3 goal;
        IkTurn turn;
        if (!world_position_of_reading(model_identity, asset, motion, evaluation, goal_reading, candidate,
                                       base.goal_controller, &goal, &turn) ||
            (!goal_reading.has_key && !held)) {
            entry.has_value = false;
            ++out.without_a_value;
            out.entries.push_back(std::move(entry));
            continue;
        }
        entry.has_value = true;

        const BoneIndex switch_bone = skeleton.find(ik_switch_bone_name(base));
        if (switch_bone >= 0 && !ik_switch_on(switches, switch_bone)) {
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
        if (!solve_internal_ik(skeleton, constraint, pose, pole, turn, solved)) {
            entry.problem = "the constraint '" + base.name + "' cannot be solved on this frame";
            for (const IkSolveWarning &warning : solved.warnings)
                entry.problem += "; " + warning.code + ": " + warning.message;
            ++out.refused;
            out.entries.push_back(std::move(entry));
            continue;
        }
        entry.applied = true;
        entry.outcome = ik_solve_outcome_name(solved.outcome);
        entry.residual = solved.residual;
        entry.end = solved.end_position;
        entry.goal = solved.goal;
        entry.requested_goal = solved.requested_goal;
        entry.requested_distance = solved.requested_distance;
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

    out.controller_samples = controllers.samples();
    {
        const IkSolveAccount solver_after = internal_ik_account();
        out.hierarchy_builds +=
            static_cast<std::size_t>(solver_after.hierarchy_builds - solver_before.hierarchy_builds);
        out.internal_pose_copies += static_cast<std::size_t>(solver_after.pose_copies - solver_before.pose_copies);
    }

    const std::size_t bone_count = skeleton.bones.size();
    const auto under_a_link = [&skeleton, &chain_links, bone_count](BoneIndex bone) {
        BoneIndex walk = bone;
        for (std::size_t step = 0; walk >= 0 && static_cast<std::size_t>(walk) < bone_count && step <= bone_count;
             step++) {
            if (std::find(chain_links.begin(), chain_links.end(), walk) != chain_links.end())
                return true;
            walk = skeleton.bones[static_cast<std::size_t>(walk)].parent;
        }
        return false;
    };
    std::vector<BoneIndex> written;
    for (std::size_t bone = 0; bone < bone_count; bone++) {
        if (under_a_link(static_cast<BoneIndex>(bone)))
            written.push_back(static_cast<BoneIndex>(bone));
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
