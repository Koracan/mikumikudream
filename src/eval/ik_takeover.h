// 票 40：ik_takeover 的**唯一核心** —— execute（无头）与 invoke（会话）两条入口都只调这里。
//
// 为什么要抽出来：票 40 给 ik_takeover 加了**交互入口**（GUI 里抓 IK 骨的 translate 手柄 = 让这一帧
// 的目标被接管）。如果 invoke 自己再写一遍「标记哪一帧」，两条入口就会在「升序去重 / already_taken_over /
// 覆盖显式目标」这些细节上慢慢漂开。抽出来的边界是**判定与写入**：读文件、写文件、日志格式留在入口。
//
// ★ 通道的形状（tech lead 的裁决 A，ADR-0011 的补记里逐条写死了）★
//   * **约束图不进 EditRequest**：它由**会话**持有（与 Scene 同级），交互入口只拿一格**借用视图**
//     —— InteractionContext::ik_graph（src/operators/interaction_context.h）。
//   * EditRequest 加的那一格是「**接管哪条链的哪一帧**」：IkTakeoverSubject（哪条链 = 图里哪条约束，
//     也就是哪根 IK 骨）+ FrameIndex（哪一帧）。
//   * ★ **目标点不进这一格** ★：它已经在 **IK 骨自己的键**里（MMD 语义：目标点就是那根骨的世界位置，
//     skeleton_evaluator.cpp:393）。通道里再放一份 = 第二份真值，于是交互入口**拒绝 --goal**，
//     而标记一律是**快照语义**（has_goal = false）：塌陷时目标点从该帧源姿态里那根 goal 骨取
//     （collapse_operator.cpp:791-804）。
#pragma once

#include "core/scene.h"
#include "eval/ik_constraint_graph.h"

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {

// 一帧的标记结果（**只用于日志**：already_taken_over 是「这一帧原本就在脏标记里」）。
struct IkTakeoverFrameState {
    FrameIndex frame = 0;
    bool already_taken_over = false;
};

struct IkTakeoverOutcome {
    bool ok = true;
    bool refused = false;
    std::string message;                        // refused 时非空（点名：谁、期望什么、实际拿到什么）
    std::vector<IkTakeoverFrameState> frames;   // 与请求的帧表同序（升序去重之后的）
    std::size_t newly_taken_over = 0;
    std::size_t taken_over = 0;                 // 标记之后图里的总数
};

// ★ 唯一的标记写点 ★（两条入口、以及将来任何前端，都只从这里改脏标记）。
// 幂等：同一帧再来一次只会把 already_taken_over 置 true（帧表本身是升序去重的）。
IkTakeoverOutcome ik_takeover_mark_frames(IkConstraintGraph& graph, const std::vector<FrameIndex>& frames,
                                          bool has_goal, const Vec3& goal);

// 「接管哪条链」：把 --chain 的 token 解析成图里的一条约束（并确认它挂着**本模型的一根 IK 骨**）。
// token 的三种写法（与既有的骨名解析同一套直觉：先数字、再名字）：
//   * 数字          = 约束下标（graph.constraints 的下标）；
//   * 约束名        = constraint.name（`ik_graph_from_model` 写的是 `pmx_ik.<骨下标>.<骨名>`）；
//   * IK 骨名       = 那条约束的 goal_bone 在**本模型**里的名字（GUI 抓的就是这根骨）。
// 0 个匹配 / 多个匹配都**点名拒绝**（宁可拒绝也不替用户挑一条）。
bool ik_takeover_resolve_subject(const IkConstraintGraph& graph, const DeformSkeleton& skeleton,
                                 const std::string& token, std::size_t& out_constraint, BoneIndex& out_ik_bone,
                                 std::string& error);

// 抓 IK 骨但**这一帧这条 IK 关着**时的点名文本（票 19：这种帧上骨会动、画面一个像素都不变 ⇒
// 不许静默无操作）。判定本身（该帧 IK 是否使能）只有一份实现：motion_sampler.h 的 ik_switch_on。
std::string ik_takeover_ik_off_message(const DeformSkeleton& skeleton, const IkConstraintGraph& graph,
                                       std::size_t constraint, BoneIndex ik_bone, FrameIndex frame);

}  // namespace mmdm
