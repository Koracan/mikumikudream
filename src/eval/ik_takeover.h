// 覆盖显式目标」这些细节上慢慢漂开。抽出来的边界是**判定与写入**：读文件、写文件、日志格式留在入口。
//     skeleton_evaluator.cpp:393）。通道里再放一份 = 第二份真值，于是交互入口**拒绝 --goal**，
#pragma once

#include "core/scene.h"
#include "eval/ik_constraint_graph.h"

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {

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

// 幂等：同一帧再来一次只会把 already_taken_over 置 true（帧表本身是升序去重的）。
IkTakeoverOutcome ik_takeover_mark_frames(IkConstraintGraph& graph, const std::vector<FrameIndex>& frames,
                                          bool has_goal, const Vec3& goal);

// 0 个匹配 / 多个匹配都**点名拒绝**（宁可拒绝也不替用户挑一条）。
bool ik_takeover_resolve_subject(const IkConstraintGraph& graph, const DeformSkeleton& skeleton,
                                 const std::string& token, std::size_t& out_constraint, BoneIndex& out_ik_bone,
                                 std::string& error);

std::string ik_takeover_ik_off_message(const DeformSkeleton& skeleton, const IkConstraintGraph& graph,
                                       std::size_t constraint, BoneIndex ik_bone, FrameIndex frame);

}  // namespace mmdm
