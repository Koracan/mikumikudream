//     链序**根在前**、目标可以用 goal_bone 指一根骨、逐节限位盒）。
//     自带 IK 都变成约束** —— 「带齐所有相交约束」这件事在这里是**构造上成立**的，而不是又写一份
//               （internal_ik.h:75-77 把这条写死了）。
//   * goal_bone = **IK 骨自己**（MMD 语义：目标点就是那根骨的世界位置，skeleton_evaluator.cpp:393）。
//               —— 限位盒属于链节，盒子跟着链节走。
#pragma once

#include "core/scene.h"
#include "eval/internal_ik.h"

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {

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

//     写一份自己的读侧都拒绝的图是最坏的一种「成功」）。
bool ik_derive_constraints(const DeformSkeleton& skeleton, std::vector<IkConstraint>& out, IkDeriveReport& report,
                           std::string& error);

}  // namespace mmdm
