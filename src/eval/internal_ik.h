// 内部 IK 约束的数据模型与求解器（票 07）：**只活在工程内**的一套 IK。
//
// 为什么有这一套（spec 的 User Story 4 + ADR-0010 的 Consequences）：
//   * 我们的 IK 求解器**不需要与 MMD 一致** —— 消费者只播 FK、从不解算 IK，所以迭代数、逐节限位、
//     膝盖朝向全由我们定；模型自带的 IK 仍按 MMD 语义逐帧**无状态**求解
//     （`src/eval/skeleton_evaluator.cpp:374` 的 `solve_ik_for`、`:329` 的 `solve_link`）。
//     **两条路必须分开、可分别断言**：本模块只读骨架的父子层级，**绝不读 `Bone::ik`**。
//   * 自建的 IK 约束**永不写回 PMX、不进 VMD**：本模块只产出内存里的姿态，不产出任何导出物（ADR-0010）。
//     自查：求解器的**代码**里不许出现模型自带 IK 与求值器的任何符号（tests/test_30_internal_ik.py 的
//     test_the_solver_sources_never_read_bone_ik 按「去掉 // 注释之后的代码」判 —— 上面这些注释里点了
//     那些名字，那是**说明**，不是依赖）。
//   * 限位盒**只在解算里生效**：FK 姿势落在盒外是合法状态（可播放），解算时它**不可达** ——
//     如实记录（残差 / 警告 / outcome），**绝不为了让解算有解而把姿势静默改回盒内**。
//     这也是一条会失败的断言：把「盒外就拒绝」换成「盒外就夹回去」，用例必须红
//     （见 tests/test_30_internal_ik.py 的
//     test_fk_pose_outside_the_box_is_reported_unreachable_and_not_clamped_back）。
//
// 术语（CONTEXT.md 的词，票 07 的原话）：
//   * 形变骨架 / 静置 / 姿态 —— 本模块的输入是一份**姿态**（世界量），完全不碰静置数据；
//   * 末端骨 = PMX 说的「IK 目标骨」（`core/scene.h:66` 的 `BoneIk::target`，nanoem 的 effector）；
//   * 目标骨 = 目标点的载体（MMD 里那根 IK 骨：它的世界位置就是目标）。
//
// 入口形状（票 07 定死）：solve(骨架, 约束, 初值, 结果) ——
//   * **初值由调用方注入**（票 08 把「该帧的源 FK 姿态」喂进来；本票只保证接口支持注入）；
//   * 返回**残差**（末端到目标的位置误差 + 每节的旋转量），不是只返回姿势；
//   * 纯函数：无全局状态、不改入参、同输入两次调用**逐位相同**。
#pragma once

#include "core/scene.h"
#include "eval/math.h"

#include <string>
#include <vector>

namespace mmdm {

// 求解器要认识的最小骨架面：**只有父子层级**（`Bone::parent`）。名字对齐票 07 的 SkeletonLike。
// 用 `DeformSkeleton` 而不是自造一层，是为了让调用方（CLI / 将来的工程数据）直接把读进来的
// 形变骨架递进来；本模块对它只读 `bones[i].parent`（见 .cpp 的 build_hierarchy）。
using SkeletonLike = DeformSkeleton;

// 一根骨在某一帧的**世界**姿态（MMD 坐标与单位；与 `BonePose::world` 的平移/旋转同义）。
// 初值与解都用它表示：这样「初值可注入」与「逐位不动」都能在调用方那边直接逐位比对。
struct IkBoneTransform {
    Vec3 position;
    Quat rotation;
};

// 逐节限位盒 + 限位开关（单位**弧度**，XYZ；与 PMX 的「角度限制」同单位同语义，
// 也与 `core/scene.h:48` 的 IkJointLimit 同一个意思 —— 但那是模型自带的，这里是工程内的）。
// 盒的语义与 MMD 一致：**三轴盒子**；限位开关关掉的节不限位。
struct IkLinkLimit {
    bool enabled = false;
    Vec3 lower;
    Vec3 upper;
};

struct IkConstraintLink {
    BoneIndex bone = -1;        // 参与解算的骨（本节绕**自己的原点**转）
    // 骨名：**诊断与序列化**用（票 08 的约束图文本 + 与模型对账）。求解器**不读**它——
    // 解算全程只认下标，名字唯一的作用是「把这份约束套回另一个模型时当场拒绝」。
    std::string bone_name;
    IkLinkLimit limit;          // 本节自己的限位盒 + 限位开关
};

// 内部 IK 约束（票 07）：目标骨 / 有序链 / 逐节限位盒与开关 / 迭代数。
// **结构按任意链设计**（links 的长度与层级深度都不假定），本票只实现并测试腿链。
struct IkConstraint {
    std::string name;                  // 诊断用（日志 / JSON）
    BoneIndex end_bone = -1;           // 末端骨：链的最远端（PMX 的「IK 目标骨」）
    std::string end_name;              // 末端骨的名字（诊断 / 序列化 / 与模型对账；求解器不读，见 IkConstraintLink）
    BoneIndex goal_bone = -1;          // 目标骨：目标点取**它的世界位置**（MMD 的 IK 骨那一套）；
                                       //   <0 时用 goal_position
    Vec3 goal_position;                // 显式目标点（世界坐标，MMD 单位）
    // **有序链**：链根在前、末端在后（links[0] 必须是 links[1] 的祖先，依此类推；
    // end_bone 必须是 links.back() 的子孙）。顺序写死成「根 → 末端」而不是照抄 PMX 的 links 顺序，
    // 是因为 PMX 那个顺序是编辑器的产物（single-leg-ik.pmx 里就是「膝、髋」），读的人只能靠猜。
    std::vector<IkConstraintLink> links;
    int iteration_count = 40;          // 迭代数（我们自己的，不必与 PMX 的 loop 一致 —— ADR-0010）

    bool has_goal_bone() const { return goal_bone >= 0; }
};

// 解算的结果分类（**可判定的文本**由 ik_solve_outcome_name 给出）。
// 票 07 的 rc 语义（tech lead 裁决 2）：只有 kInvalid 是「跑不了」（rc≠0）；kUnreachable /
// kSingularCollinear / kStalled 都是**有信息的结果**（残差就是判定量），rc=0 但必须打印。
// 「初值落在盒外」**不是**一种 outcome（裁决 1 = 语义 (c)）：它照样解算，只是另外记账
// （IkSolveResult::initial_outside_limit + 逐节标志 + internal_ik.initial_outside_limit 警告）。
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

    // 机器可读的判定（rc 永远是 0，所以脚本要靠这些字段分辨「解出来了」与「没解」）。
    bool converged() const { return outcome == IkSolveOutcome::kConverged; }
    bool unreachable() const { return outcome == IkSolveOutcome::kUnreachable; }
};

// 求解（票 07）。返回 false 只表示「跑不了」（约束/骨架/初值非法，outcome == kInvalid）；
// 目标不可达、共线奇异都返回 true —— 它们是**有信息的结果**，判定量是 residual。
//
// 行为契约：
//   * 初值 initial.size() 必须等于 skeleton.bones.size()，顺序与骨架下标对齐；
//   * 零位移时 bones 与 initial **逐位相同**（不是「算出来又差不多」，是直接复制过来的）：
//     不可达 / 共线奇异 / 初值在盒外这三条用例都靠它写断言；
//   * 限位盒是**解算的约束**（票 07 第 5 条 + tech lead 裁决 1 = 语义 (c)）：
//     - 调用方注入的 initial **逐位不被改写**（盒不许碰输入姿态）；
//     - **迭代里**每节的总局部旋转在每次旋转之后被夹进盒子（与 saba 的
//       glm::clamp(rotXYZ, limitMin, limitMax) 同一个意思），夹过就置 clamped 并把夹取量
//       累加到 clamp_radians；解因此**必须**落在盒内；
//     - 初值本来就在盒外时：照实记账（initial_outside_limit + 逐节标志 + 警告），**照样解**。
//       反过来（盒外就拒绝解算）会让「静置姿态的膝 0 度」这种最常见的初值永远拖不动 —— 见 .cpp 顶部的
//       实测说明。
bool solve_internal_ik(const SkeletonLike& skeleton, const IkConstraint& constraint,
                       const std::vector<IkBoneTransform>& initial, IkSolveResult& result);

}  // namespace mmdm
