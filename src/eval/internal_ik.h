#pragma once

#include "core/scene.h"
#include "eval/math.h"

#include <string>
#include <vector>

namespace mmdm {

using SkeletonLike = DeformSkeleton;

struct IkBoneTransform {
    Vec3 position;
    Quat rotation;
};

struct IkLinkLimit {
    bool enabled = false;
    Vec3 lower;
    Vec3 upper;
};

struct IkConstraintLink {
    BoneIndex bone = -1;
    std::string bone_name;
    IkLinkLimit limit;
};

struct IkConstraint {
    std::string name;
    BoneIndex end_bone = -1;
    std::string end_name;
    BoneIndex goal_bone = -1;
    Vec3 goal_position;
    std::vector<IkConstraintLink> links;
    int iteration_count = 40;

    bool has_goal_bone() const { return goal_bone >= 0; }
};

enum class IkSolveOutcome {
    kConverged = 0,
    kUnreachable,
    kSingularCollinear,      // 共线（每节 cross 恰为 0）是刻意的零位移：一阶信息退化，盒语义不随初值漂移。

    kStalled,
    kInvalid,
};
const char* ik_solve_outcome_name(IkSolveOutcome outcome);

struct IkLinkSolution {
    BoneIndex bone = -1;
    float angle_radians = 0.0f;
    Quat final_local;
    bool clamped = false;
    float clamp_radians = 0.0f;
    bool initial_outside_limit = false;
    Vec3 initial_euler;
    Vec3 final_euler;
};

struct IkSolveWarning {
    std::string code;
    std::string message;
};

struct IkSolveResult {
    bool ok = false;
    IkSolveOutcome outcome = IkSolveOutcome::kInvalid;
    std::vector<IkBoneTransform> bones;
    std::vector<IkLinkSolution> links;
    Vec3 goal;
    Vec3 end_position;
    Vec3 root_position;
    float chain_length = 0.0f;
    float root_to_goal = 0.0f;
    float residual = 0.0f;
    bool moved = false;
    bool zero_displacement = true;
    bool initial_outside_limit = false;
    int iterations_used = 0;
    std::vector<IkSolveWarning> warnings;

    bool converged() const { return outcome == IkSolveOutcome::kConverged; }
    bool unreachable() const { return outcome == IkSolveOutcome::kUnreachable; }
};

// 初值绝不参与夹取；盒外只记 warning 与标志：夹回去会让静置膝角 0 度的模型永远拖不动。

bool solve_internal_ik(const SkeletonLike& skeleton, const IkConstraint& constraint,
                       const std::vector<IkBoneTransform>& initial, IkSolveResult& result);

}
