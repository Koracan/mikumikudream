#pragma once

#include "core/model_asset.h"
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

// 目标有三种落点：一根骨、一个控制器（按名字寻址，骨型控制器与骨同名）、一个显式的世界坐标点。
enum class IkGoalKind { kBone = 0, kController, kPoint };

// 每一条约束自报来源：从模型派生，或由控制器生成。
enum class IkConstraintSource { kModel = 0, kController };

const char *ik_goal_kind_name(IkGoalKind kind);
bool ik_goal_kind_from_name(const std::string &name, IkGoalKind &out);
const char *ik_constraint_source_name(IkConstraintSource source);
bool ik_constraint_source_from_name(const std::string &name, IkConstraintSource &out);

// 极向量是解算的一档输入，只给位置：名字到位置的解析属于调用方（约束里只有名字）。
// 没有极向量时，平面由初值里中间那一节的去向决定。
struct IkPole {
    bool has = false;
    Vec3 position;
};

// 转也是解算的一档输入：一个世界空间的增量，绕末端骨的头点把它的子树刚体转。头点不动，所以末端位置与残差
// 不受它影响；has 为假（恒等）时一根骨都不碰，逐字节相同的姿态靠的就是这一档。
struct IkTurn {
    bool has = false;
    Quat rotation;
};

struct IkConstraint {
    std::string name;
    BoneIndex end_bone = -1;
    std::string end_name;
    IkGoalKind goal_kind = IkGoalKind::kBone;
    // kBone 时是那根骨的下标；kController / kPoint 时是 -1。
    BoneIndex goal_bone = -1;
    std::string goal_bone_name;
    // kController 时是控制器自己的名字（骨型控制器与骨同名）；其他时候为空。
    std::string goal_controller;
    // kPoint 时是那个世界坐标点；其他时候是零（写出去，读回来时会被校验为空语义）。
    Vec3 goal_position;
    // 极向量是一个控制器（按名字引用），不是约束自己的语义；空 = 没有。
    std::string pole_controller;
    IkConstraintSource source = IkConstraintSource::kModel;
    std::vector<IkConstraintLink> links;
    int iteration_count = 40;

    bool has_goal_bone() const { return goal_kind == IkGoalKind::kBone && goal_bone >= 0; }
    bool has_pole() const { return !pole_controller.empty(); }
};

enum class IkSolveOutcome {
    kConverged = 0,
    kUnreachable,
    kSingularCollinear, // 共线（每节 cross 恰为 0）是刻意的零位移：一阶信息退化，盒语义不随初值漂移。

    kStalled,
    kInvalid,
};
const char *ik_solve_outcome_name(IkSolveOutcome outcome);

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
    std::vector<IkLinkSolution> links;
    Vec3 goal;
    //  作者写的目标与夹后的目标是两格：夹只发生在解算里，轨道里那一格没有被改。
    Vec3 requested_goal;
    Vec3 end_position;
    Vec3 root_position;
    float chain_length = 0.0f;
    float root_to_goal = 0.0f;
    float residual = 0.0f;
    //  末端到作者目标的距离：夹过的解算里它不为零，这一格就是「还差多远」。
    float requested_distance = 0.0f;
    bool moved = false;
    bool zero_displacement = true;
    bool initial_outside_limit = false;
    // 两节链走闭式解（没有盒子时）；迭代解这里是 false。
    bool analytic = false;
    int iterations_used = 0;
    std::vector<IkSolveWarning> warnings;

    bool converged() const { return outcome == IkSolveOutcome::kConverged; }
    bool unreachable() const { return outcome == IkSolveOutcome::kUnreachable; }
};

// 初值绝不参与夹取；盒外只记 warning 与标志：夹回去会让静置膝角 0 度的模型永远拖不动。

//   The draft is the pose the solve runs on and writes back into: one world transform per bone, in skeleton index
//   order. A refused constraint leaves it untouched (every check runs before the first rotation).
bool solve_internal_ik(const SkeletonLike &skeleton, const IkConstraint &constraint,
                       std::vector<IkBoneTransform> &draft, const IkPole &pole, const IkTurn &turn,
                       IkSolveResult &result);

// 控制器那一格值要的那个转：值活在父骨空间里，世界空间的增量就是它按父骨当前朝向换一次基。
// 恒等（含浮点噪声量级的偏差）要的是"不驱动"，于是它落在 has 为假上。
IkTurn ik_turn_of_value(const Quat &value, const Mat4 &parent_world);

//   What the solver has paid for in this process: the skeleton hierarchies it built and the whole poses it copied.
//   A caller reports the difference it caused around its own frame.
struct IkSolveAccount {
    long long hierarchy_builds = 0;
    long long pose_copies = 0;
};
IkSolveAccount internal_ik_account();

}
