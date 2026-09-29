// 票 40：PMX 自带 IK → 内部约束（票 07 的 IkConstraint）的**唯一一份**派生。
//
// 为什么要有它（票 40 的票面第一条 + 上一轮的实测）：
//   * 一条「MMD 的自带 IK」在 PMX 里是 BoneIk（core/scene.h:65）：IK 骨自己 + 目标骨（PMX 的 effector）
//     + 循环次数 + 一串关节（joint_limits）。工程内的约束是另一套形状（internal_ik.h 的 IkConstraint：
//     链序**根在前**、目标可以用 goal_bone 指一根骨、逐节限位盒）。
//   * 只带一条链的图**不够**：miku 的 左足ＩＫ 与 左つま先ＩＫ 共用链节 左足首（实测：图里只有
//     左足ＩＫ 时 collapse 被票 31 的边界守卫**点名拒绝**）。所以**一次派生把模型里所有 enabled 的
//     自带 IK 都变成约束** —— 「带齐所有相交约束」这件事在这里是**构造上成立**的，而不是又写一份
//     「谁和谁相交」的判定（那一份判定在 collapse 的票 31 守卫里，ADR-0010：一处实现）。
//
// 逐字段的对应（票 40 的票面把这几条写死了，实测的 `miku-all.ikgraph` 10 条链 / 47 链节 / 10698 字节
// 就是用这套对应量出来的）：
//   * links   = PMX 的 joint_limits **反转**：PMX 的关节表是「末端在前」（single-leg-ik.pmx 里是
//               `[左ひざ, 左足]`），而 IkConstraint::links 要求 links[0] 是 links[1] 的祖先
//               （internal_ik.h:75-77 把这条写死了）。
//   * end     = ik.target（PMX 的「IK 目标骨」/ nanoem 的 effector；internal_ik.h:20 的用语）。
//   * goal_bone = **IK 骨自己**（MMD 语义：目标点就是那根骨的世界位置，skeleton_evaluator.cpp:393）。
//   * iterations = ik.iteration_count **原样**（票面原话；ADR-0010 说我们的迭代数不必与 MMD 一致，
//                  但派生是**翻译**，不是重新调参）。
//   * limit   = ik.joint_limits[k].has_angle_limit / lower_limit / upper_limit **原样**（弧度，PMX 原值）
//               —— 限位盒属于链节，盒子跟着链节走。
//
// 名字：`pmx_ik.<IK 骨的下标>.<IK 骨名>`（与上一轮量 10698 字节时用的命名**逐字相同**：第 3 个字段让
// 「图里第 0 条约束是哪根 IK 骨」在日志与 grep 里都能直接认出来）。
#pragma once

#include "core/scene.h"
#include "eval/internal_ik.h"

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {

// 派生出来的每一条链（日志/判据用；不是第二份真值 —— 真值就是 out 里的那些 IkConstraint）。
struct IkDerivedChain {
    std::size_t ik_bone = 0;      // 承载这条自带 IK 的骨（= goal_bone）
    std::size_t target = 0;       // PMX 的目标骨（= end_bone）
    std::size_t links = 0;        // 链节数
    std::size_t limit_boxes = 0;  // 其中有启用限位盒的节数
    int iterations = 0;           // 原样搬过来的 ik.iteration_count
    std::string name;             // 约束名（见文件头）
};

struct IkDeriveReport {
    std::size_t ik_bones = 0;     // 模型里 enabled 的自带 IK 条数
    std::size_t constraints = 0;  // == chains.size()
    std::size_t links = 0;        // 全部链节数
    std::size_t limit_boxes = 0;
    std::vector<IkDerivedChain> chains;
};

// 派生：模型里**每一条 enabled 的自带 IK** → 一条 IkConstraint（下标升序，稳定）。
//
// 失败（返回 false，out 清空、error 点名）：
//   * 目标骨 / 链节骨的下标越界或为 -1；
//   * 一条 enabled 的 IK 一个关节都没有（链长 0：没有任何约束可言）；
//   * iteration_count < 1（`.ikgraph` 的读侧要求 [1, 100000]（ik_constraint_graph.cpp:254-257），
//     写一份自己的读侧都拒绝的图是最坏的一种「成功」）。
// **不**在这里判「链序对不对 / 解不算得动」——那是求解器的事；算子入口拿静置姿态**干解一次**
// （与 fk_to_ik 的 dry probe 同一条纪律）再决定写不写。
bool ik_derive_constraints(const DeformSkeleton& skeleton, std::vector<IkConstraint>& out, IkDeriveReport& report,
                           std::string& error);

}  // namespace mmdm
