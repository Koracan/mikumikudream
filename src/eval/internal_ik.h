//     **两条路必须分开、可分别断言**：本模块只读骨架的父子层级，**绝不读 `Bone::ik`**。
//     自查：求解器的**代码**里不许出现模型自带 IK 与求值器的任何符号（tests/test_30_internal_ik.py 的
//     如实记录（残差 / 警告 / outcome），**绝不为了让解算有解而把姿势静默改回盒内**。
//     这也是一条会失败的断言：把「盒外就拒绝」换成「盒外就夹回去」，用例必须红
//   * 返回**残差**（末端到目标的位置误差 + 每节的旋转量），不是只返回姿势；
#pragma once

#include "core/scene.h"
#include "eval/math.h"

#include <string>
#include <vector>

namespace mmdm {

using SkeletonLike = DeformSkeleton;

// 初值与解都用它表示：这样「初值可注入」与「逐位不动」都能在调用方那边直接逐位比对。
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
    BoneIndex bone = -1;        // 参与解算的骨（本节绕**自己的原点**转）
    // 解算全程只认下标，名字唯一的作用是「把这份约束套回另一个模型时当场拒绝」。
    std::string bone_name;
    IkLinkLimit limit;          // 本节自己的限位盒 + 限位开关
};

struct IkConstraint {
    std::string name;                  // 诊断用（日志 / JSON）
    BoneIndex end_bone = -1;           // 末端骨：链的最远端（PMX 的「IK 目标骨」）
    std::string end_name;              // 末端骨的名字（诊断 / 序列化 / 与模型对账；求解器不读，见 IkConstraintLink）
    BoneIndex goal_bone = -1;          // 目标骨：目标点取**它的世界位置**（MMD 的 IK 骨那一套）；
    Vec3 goal_position;                // 显式目标点（世界坐标，MMD 单位）
    // 是因为 PMX 那个顺序是编辑器的产物（single-leg-ik.pmx 里就是「膝、髋」），读的人只能靠猜。
    std::vector<IkConstraintLink> links;
    int iteration_count = 40;          // 迭代数（我们自己的，不必与 PMX 的 loop 一致 —— ADR-0010）

    bool has_goal_bone() const { return goal_bone >= 0; }
};

// kSingularCollinear / kStalled 都是**有信息的结果**（残差就是判定量），rc=0 但必须打印。
enum class IkSolveOutcome {
    kConverged = 0,        // 残差 <= 容差
    kUnreachable,          // |链根→目标| > 链长：目标在可达集之外，残差是几何下界（是无解，不是解错了）
    kSingularCollinear,    // 解停在共线构型上（每节 cross 恰为 0）：一阶信息退化 ⇒ 零位移（**刻意**）
    kStalled,              // 其它「动了但没收敛」（可达却停在残差上）
    kInvalid,              // 参数 / 骨架非法（ok=false）
};
const char* ik_solve_outcome_name(IkSolveOutcome outcome);

struct IkLinkSolution {
    BoneIndex bone = -1;
    float angle_radians = 0.0f;          // 本节相对**初值**的总旋转量（局部旋转之间的测地角）
    Quat final_local;                    // 解算后本节的**总局部旋转**（票 09 要靠它写回 FK）
    bool clamped = false;                // 解算中限位盒真的夹过本节（不是「有盒」）
    float clamp_radians = 0.0f;          // 夹取量（累计的修正旋转角，弧度；clamped=false 时恒为 0）
    bool initial_outside_limit = false;  // 初值就在盒外（如实记录；初值本身绝不参与夹取）
    Vec3 initial_euler;                  // 初值的**总局部旋转**分解出的欧拉角（弧度）
    Vec3 final_euler;                    // 解算后的同一个量（没夹过时二者逐位相同）
};

struct IkSolveWarning {
    std::string code;      // 机器可读的稳定标识
    std::string message;   // 必须写出后果（与 EvalWarning / SceneWarning 同一纪律）
};

struct IkSolveResult {
    bool ok = false;                              // 参数/骨架非法时为 false
    IkSolveOutcome outcome = IkSolveOutcome::kInvalid;
    std::vector<IkBoneTransform> bones;           // 与 initial 同长；解算后的世界姿态
    std::vector<IkLinkSolution> links;            // 与 constraint.links 对齐
    Vec3 goal;                                    // 实际使用的目标点
    Vec3 end_position;                            // 解算后的末端世界位置
    Vec3 root_position;                           // 链根（links[0]）**初值**的世界位置
    float chain_length = 0.0f;                    // 链根→末端沿链的骨段长度之和（两节腿 = 0.67）
    float root_to_goal = 0.0f;                    // 链根到目标点的直线距离
    float residual = 0.0f;                        // **末端到目标的位置误差**（票 07 的验收量）
    bool moved = false;                           // 是否有任何一根骨真的被动过（逐位判定）
    bool zero_displacement = true;                // == !moved：解与初值**逐位相同**
    bool initial_outside_limit = false;           // 调用方注入的初值落在某个启用的盒外（如实记录）
    int iterations_used = 0;                      // 实际跑过的迭代轮数
    std::vector<IkSolveWarning> warnings;

    bool converged() const { return outcome == IkSolveOutcome::kConverged; }
    bool unreachable() const { return outcome == IkSolveOutcome::kUnreachable; }
};

//     - 调用方注入的 initial **逐位不被改写**（盒不许碰输入姿态）；
//       累加到 clamp_radians；解因此**必须**落在盒内；
//       反过来（盒外就拒绝解算）会让「静置姿态的膝 0 度」这种最常见的初值永远拖不动 —— 见 .cpp 顶部的
bool solve_internal_ik(const SkeletonLike& skeleton, const IkConstraint& constraint,
                       const std::vector<IkBoneTransform>& initial, IkSolveResult& result);

}  // namespace mmdm
