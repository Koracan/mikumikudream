module;

#include "core/bone_hierarchy.h"
#include "core/env.h"
#include <algorithm>
#include <cmath>
#include <cstring>
#include <memory>
#include <optional>
#include <utility>
#include <cstdint>
#include <string>
#include <cstddef>
#include <vector>
#include "core/evaluation_model_sources.h"
#include "core/gesture_override.h"
#include <iterator>
#include <string_view>
#include <atomic>
#include <condition_variable>
#include <functional>
#include <mutex>
#include <thread>
#include "core/curve_eval.h"
#include "core/camera.h"
#include "core/physics_stepper.h"
#include "core/pose_set.h"

module mmdm.eval;

import mmdm.types;
import mmdm.math;
import mmdm.text;
import mmdm.cpu_render;
import mmdm.motion;

namespace mmdm {
namespace {

//  求解器读的初值与它交回来的姿态都是"每根骨一个世界变换"：与求值器交出来的那份姿态同形。
std::vector<IkBoneTransform> world_pose_of(const ModelEvaluation &evaluation) {
    std::vector<IkBoneTransform> pose;
    pose.reserve(evaluation.bones.size());
    for (const BonePose &bone : evaluation.bones)
        pose.push_back(
            IkBoneTransform{Vec3{bone.world.m[3], bone.world.m[7], bone.world.m[11]}, quat_from_mat4(bone.world)});
    return pose;
}

Mat4 world_of(const IkBoneTransform &transform) { return mat4_from_trs(transform.position, transform.rotation); }

//  控制器捕获在哪个父骨的空间里：父骨这一帧的世界变换。捕获骨空 = 世界单位阵。
Mat4 parent_world_of(const ModelAsset &asset, const std::vector<BonePose> &bones, const std::string &capture_bone) {
    if (capture_bone.empty())
        return mat4_identity();
    const BoneIndex parent = asset.skeleton.find(capture_bone);
    if (parent < 0 || static_cast<std::size_t>(parent) >= bones.size())
        return mat4_identity();
    return bones[static_cast<std::size_t>(parent)].world;
}

//  手势候选里这个控制器的那一格：只在这一帧真的握着候选值时才算数。归属按模型在编辑数据里那个号判，不按它占的槽。
const GestureOverrideController *held_candidate(const GestureOverride &candidate, int model_identity,
                                                const std::string &name) {
    const GestureOverrideController *entry = candidate.controller_at(name);
    return (entry != nullptr && entry->holds() && candidate.belongs_to(model_identity)) ? entry : nullptr;
}

//  这一帧这一份模型读过的控制器值：一个名字只采一次样，写进这一帧的多条约束（目标与极向量）共用那一份。
class TheFrameControllers {
  public:
    TheFrameControllers(const ModelAsset &asset, const MotionValue &motion, const PlannedControllers &planned,
                        FrameIndex frame, const MotionSampler &sampler)
        : asset_(asset), motion_(motion), planned_(planned), frame_(frame), sampler_(sampler) {}

    //  一个控制器的读数与它这一帧有没有值：两条约束问同一个名字时只读一次，答案也一样。
    struct Reading {
        ControllerReading reading;
        bool has_a_value = false;
    };

    Reading of(const std::string &name) {
        for (const Row &row : rows_) {
            if (row.name == name)
                return row.reading;
        }
        Reading reading;
        reading.reading = read_controller_value(asset_, motion_, planned_, name, frame_, &sampler_);
        reading.has_a_value =
            reading.reading.place.kind != ControllerKind::Missing &&
            an_ik_goal_carries_a_value(motion_, name, reading.reading.place.kind == ControllerKind::Bone);
        rows_.push_back(Row{name, reading});
        return reading;
    }

    std::size_t samples() const { return rows_.size(); }

  private:
    struct Row {
        std::string name;
        Reading reading;
    };

    const ModelAsset &asset_;
    const MotionValue &motion_;
    const PlannedControllers &planned_;
    FrameIndex frame_;
    const MotionSampler &sampler_;
    std::vector<Row> rows_;
};

//  一份已经采到的读数落在世界哪一点：骨型是那根骨的头，非骨控制器按它的捕获骨把捕获位置与偏移搬过去。
//  同一次落地也交出它的转：骨型控制器的值是那根骨的键，没有转这一档。
bool world_position_of_reading(int model_identity, const ModelAsset &asset, const std::vector<BonePose> &bones,
                               const ControllerReading &reading, const GestureOverride &candidate,
                               const std::string &name, const HangingWorld *hanging, Vec3 *out, IkTurn *out_turn) {
    if (reading.place.kind == ControllerKind::Missing)
        return false;
    if (reading.place.kind == ControllerKind::Bone) {
        const BoneIndex bone = reading.place.bone;
        if (bone < 0 || static_cast<std::size_t>(bone) >= bones.size())
            return false;
        if (out != nullptr) {
            const Mat4 &world = bones[static_cast<std::size_t>(bone)].world;
            *out = Vec3{world.m[3], world.m[7], world.m[11]};
        }
        return true;
    }
    SampledController value;
    value.offset = reading.value;
    value.rotation = reading.rotation;
    if (const GestureOverrideController *held = held_candidate(candidate, model_identity, name)) {
        if (held->has_position)
            value.offset = held->position;
        if (held->has_rotation)
            value.rotation = Vec4{held->rotation.x, held->rotation.y, held->rotation.z, held->rotation.w};
    }
    //   A controller that hangs on a bone of another model stands in that bone's space instead of its capture bone's, and
    //   its own capture offset is not part of that: zero offset stands on the bone it hangs on.
    Mat4 parent_world;
    Vec3 rest = reading.rest;
    if (hanging != nullptr && hanging->world_of_controller(name, &parent_world)) {
        rest = Vec3{};
    } else {
        parent_world = parent_world_of(asset, bones, reading.parent_bone);
    }
    const ControllerWorld world = controller_in_world(rest, value, parent_world);
    if (out != nullptr)
        *out = world.position;
    if (out_turn != nullptr) {
        *out_turn = ik_turn_of_value(Quat{value.rotation.x, value.rotation.y, value.rotation.z, value.rotation.w},
                                     parent_world);
    }
    return true;
}

}

void fold_ik_readings(const IkApplyReadings &one, IkApplyReadings *into) {
    if (!into->ran) {
        *into = one;
        return;
    }
    into->constraints += one.constraints;
    into->controller_sourced += one.controller_sourced;
    into->without_a_value += one.without_a_value;
    into->switched_off += one.switched_off;
    into->solved += one.solved;
    into->refused += one.refused;
    into->pose_copies += one.pose_copies;
    into->sampler_builds += one.sampler_builds;
    into->controller_samples += one.controller_samples;
    into->hierarchy_builds += one.hierarchy_builds;
    into->internal_pose_copies += one.internal_pose_copies;
    if (one.max_residual >= into->max_residual) {
        into->max_residual = one.max_residual;
        into->worst = one.worst;
    }
    into->entries.insert(into->entries.end(), one.entries.begin(), one.entries.end());
}

long long bytes_of_ik_readings(const IkApplyReadings &readings) {
    long long bytes = static_cast<long long>(sizeof(readings) + readings.worst.size());
    for (const IkApplyEntry &entry : readings.entries) {
        bytes += static_cast<long long>(sizeof(entry) + entry.constraint.size() + entry.controller.size() +
                                        entry.outcome.size() + entry.problem.size());
        for (const std::string &bone : entry.bones)
            bytes += static_cast<long long>(bone.size());
    }
    return bytes;
}

bool controller_world_position(int model_identity, const ModelAsset &asset, const MotionValue &motion,
                               const PlannedControllers &planned, const std::vector<BonePose> &bones, FrameIndex frame,
                               const GestureOverride &candidate, const std::string &name, Vec3 *out, IkTurn *out_turn,
                               const HangingWorld *hanging) {
    if (name.empty())
        return false;
    const ControllerReading reading = read_controller_value(asset, motion, planned, name, frame);
    return world_position_of_reading(model_identity, asset, bones, reading, candidate, name, hanging, out, out_turn);
}

HangingWorld HangingWorld::of(const std::vector<ModelEvaluation> &published, const SkeletonEvaluator &machine,
                              std::size_t model) {
    return HangingWorld{&published, &machine.bindings(), model};
}

//   The world of the bone one controller hangs on, read off the pose the caller passed: a controller of a model this
//   pose carries no row for, and a target bone that row does not carry, both answer "it hangs on nothing here".
bool HangingWorld::world_of_controller(const std::string &node, Mat4 *out) const {
    if (plan == nullptr || published == nullptr)
        return false;
    const BindingController *hanging_one = plan->hanging_controller(model, node);
    if (hanging_one == nullptr || hanging_one->target_model >= published->size() || hanging_one->target_bone < 0)
        return false;
    const std::vector<BonePose> &worlds = (*published)[hanging_one->target_model].bones;
    const std::size_t bone = static_cast<std::size_t>(hanging_one->target_bone);
    if (bone >= worlds.size())
        return false;
    *out = worlds[bone].world;
    return true;
}

//   The same reading one bone at a time: the plan's own cells say which bones of this model hang, and the pose table
//   says where the bone each of them hangs on stands.
bool HangingWorld::world_of_bone(BoneIndex bone, Mat4 *out) const {
    if (plan == nullptr || published == nullptr || bone < 0)
        return false;
    const std::vector<int> &cells = plan->hanging_of_bone(model);
    if (static_cast<std::size_t>(bone) >= cells.size())
        return false;
    const int at = cells[static_cast<std::size_t>(bone)];
    if (at < 0)
        return false;
    const std::vector<BindingBone> &hanging_bones = plan->hanging_bones(model);
    if (static_cast<std::size_t>(at) >= hanging_bones.size())
        return false;
    const BindingBone &hanging_one = hanging_bones[static_cast<std::size_t>(at)];
    if (hanging_one.target_model >= published->size() || hanging_one.target_bone < 0)
        return false;
    const std::vector<BonePose> &worlds = (*published)[hanging_one.target_model].bones;
    const std::size_t target = static_cast<std::size_t>(hanging_one.target_bone);
    if (target >= worlds.size())
        return false;
    *out = worlds[target].world;
    return true;
}

bool ik_value_landing_at(const ModelAsset &asset, const ModelEvaluation &evaluation, const IkValuePlace &place,
                         const Vec3 &world, Vec3 *out, std::string &error, const HangingWorld *hanging) {
    const Skeleton &skeleton = asset.skeleton;
    const auto world_of = [&evaluation](BoneIndex bone) {
        return bone >= 0 && static_cast<std::size_t>(bone) < evaluation.bones.size()
                   ? evaluation.bones[static_cast<std::size_t>(bone)].world
                   : Mat4{};
    };
    if (place.in_a_bone) {
        const BoneIndex bone = skeleton.find(place.name);
        if (bone < 0 || static_cast<std::size_t>(bone) >= skeleton.bones.size() ||
            static_cast<std::size_t>(bone) >= evaluation.bones.size()) {
            refuse(&error, TextBuilder()
                               .literal("the bone '")
                               .literal(place.name)
                               .literal("' this chain's goal lives on is not in this model's skeleton"));
            return false;
        }
        const BonePose &pose = evaluation.bones[static_cast<std::size_t>(bone)];
        const Bone &one = skeleton.bones[static_cast<std::size_t>(bone)];
        //   The space this cell lives in is the world above the bone, and the rest term it takes out is the one that
        //   world carries: a bone that hangs on another model's bone is measured from that bone, so the offset it keeps
        //   from its own parent - zero offset stands on the bone it hangs on - is not part of the cell.
        Mat4 above;
        Vec3 base = pose.base_translate;
        if (hanging != nullptr && hanging->world_of_bone(bone, &above)) {
            base = pose.base_translate - bone_rest_offset(skeleton, bone);
        } else {
            above = world_of(one.parent);
        }
        const Vec3 in_that_world = mat4_transform_point(mat4_inverse_rigid(above), world);
        *out = in_that_world - (base + pose.append_translate);
        return true;
    }
    //   The space the value stands in is the one the read side answers with: a controller that hangs stands on the bone
    //   it hangs on and its own capture offset is not part of that, exactly as world_position_of_reading reads it.
    Mat4 parent_world;
    Vec3 rest = place.rest;
    if (hanging != nullptr && hanging->world_of_controller(place.name, &parent_world)) {
        rest = Vec3{};
    } else {
        parent_world = place.capture_bone.empty() ? Mat4{} : world_of(skeleton.find(place.capture_bone));
    }
    *out = mat4_transform_point(mat4_inverse_rigid(parent_world), world) - rest;
    return true;
}

bool ik_value_world_of(const ModelAsset &asset, const ModelEvaluation &evaluation, const IkValuePlace &place,
                       const Vec3 &value, Vec3 *out, std::string &error, const HangingWorld *hanging) {
    const Skeleton &skeleton = asset.skeleton;
    const auto world_of = [&evaluation](BoneIndex bone) {
        return bone >= 0 && static_cast<std::size_t>(bone) < evaluation.bones.size()
                   ? evaluation.bones[static_cast<std::size_t>(bone)].world
                   : Mat4{};
    };
    if (place.in_a_bone) {
        const BoneIndex bone = skeleton.find(place.name);
        if (bone < 0 || static_cast<std::size_t>(bone) >= skeleton.bones.size() ||
            static_cast<std::size_t>(bone) >= evaluation.bones.size()) {
            refuse(&error, TextBuilder()
                               .literal("the bone '")
                               .literal(place.name)
                               .literal("' this chain's goal lives on is not in this model's skeleton"));
            return false;
        }
        const BonePose &pose = evaluation.bones[static_cast<std::size_t>(bone)];
        const Bone &one = skeleton.bones[static_cast<std::size_t>(bone)];
        Mat4 above;
        Vec3 base = pose.base_translate;
        if (hanging != nullptr && hanging->world_of_bone(bone, &above)) {
            base = pose.base_translate - bone_rest_offset(skeleton, bone);
        } else {
            above = world_of(one.parent);
        }
        *out = mat4_transform_point(above, value + base + pose.append_translate);
        return true;
    }
    Mat4 parent_world;
    Vec3 rest = place.rest;
    if (hanging != nullptr && hanging->world_of_controller(place.name, &parent_world)) {
        rest = Vec3{};
    } else {
        parent_world = place.capture_bone.empty() ? Mat4{} : world_of(skeleton.find(place.capture_bone));
    }
    *out = mat4_transform_point(parent_world, value + rest);
    return true;
}

IkApplyReadings apply_controller_ik(const std::vector<IkConstraint> &constraints, int model_identity,
                                    const ModelAsset &asset, const MotionValue &motion,
                                    const PlannedControllers &planned, FrameIndex frame,
                                    const GestureOverride &candidate, ModelEvaluation &evaluation,
                                    const MotionSampler *sampler, const HangingWorld *hanging) {
    IkApplyReadings out;
    const Skeleton &skeleton = asset.skeleton;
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

    TheFrameControllers controllers(asset, motion, planned, frame, *reader);
    for (const IkConstraint &base : constraints) {
        if (base.source != IkConstraintSource::kController)
            continue;
        IkApplyEntry entry;
        entry.constraint = base.name;
        entry.controller = base.goal_controller;
        entry.model = evaluation.model_index;

        IkPole pole;
        if (base.has_pole()) {
            Vec3 position;
            if (world_position_of_reading(model_identity, asset, evaluation.bones,
                                          controllers.of(base.pole_controller).reading, candidate, base.pole_controller,
                                          hanging, &position, nullptr)) {
                pole.has = true;
                pole.position = position;
            }
        }

        const TheFrameControllers::Reading goal_reading = controllers.of(base.goal_controller);
        const bool held = held_candidate(candidate, model_identity, base.goal_controller) != nullptr;
        Vec3 goal;
        IkTurn turn;
        if (!world_position_of_reading(model_identity, asset, evaluation.bones, goal_reading.reading, candidate,
                                       base.goal_controller, hanging, &goal, &turn) ||
            (!goal_reading.has_a_value && !held)) {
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
            TextBuilder why;
            why.literal("the constraint '").literal(base.name).literal("' cannot be solved on this frame");
            for (const IkSolveWarning &warning : solved.warnings)
                why.literal("; ").literal(warning.code).literal(": ").literal(warning.message);
            entry.problem = why.take();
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
    //   The links the solver turned carry that turn in the cells a key writes, as the model's own IK does on its own
    //   links: the bones under them follow their parent and keep the local values they had, so their keys do not move.
    for (const BoneIndex bone : chain_links) {
        const std::size_t index = static_cast<std::size_t>(bone);
        if (index >= evaluation.bones.size())
            continue;
        BonePose &slot = evaluation.bones[index];
        slot.translate = Vec3{slot.local.m[3], slot.local.m[7], slot.local.m[11]};
        slot.rotate = quat_from_mat4(slot.local);
    }
    return out;
}

}
