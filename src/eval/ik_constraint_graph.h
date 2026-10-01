//     FK 值都不改写**；只有用户真正动过某帧的目标，那一帧才被**接管**（标脏）。
//   话里的粒度就是帧；段/链的粒度会让「其余帧逐位不变」变成一句无法直接断言的话。
#pragma once

#include "core/scene.h"
#include "eval/internal_ik.h"

#include <string>
#include <vector>

namespace mmdm {

//   * has_goal == true：用户动过这一帧的目标（ik_takeover --goal）。
struct IkTakeoverFrame {
    FrameIndex frame = 0;
    bool has_goal = false;
    Vec3 goal;   // 显式目标（模型空间的世界坐标，MMD 单位）
};

struct IkConstraintGraph {
    std::string model_name;                  // 建档时的模型名（回读时对账）
    std::size_t model_bone_count = 0;        // 建档时的骨数（回读时对账）
    std::vector<IkConstraint> constraints;   // 约束图的条目（票 07 的内部 IK 约束）
    std::vector<IkTakeoverFrame> takeover;   // 逐帧脏标记（**升序、去重**；转换之后为空）

    bool covered(FrameIndex frame) const;
    const IkTakeoverFrame* takeover_of(FrameIndex frame) const;
    void mark(FrameIndex frame, bool has_goal, const Vec3& goal);
};

void ik_constraint_graph_capture_model(IkConstraintGraph& graph, const ModelInstance& model);

std::string ik_constraint_graph_to_text(const IkConstraintGraph& graph);

// 静默忽略一个 typo 的 takeover.0.frame= 会让验收变成假绿，所以这里宁可拒绝。
bool ik_constraint_graph_from_text(const std::string& text, IkConstraintGraph& graph, std::string& error);

// 对不上就拒绝 —— 把 A 的约束图套到 B 上会静默改坏 B 的动作，那是本项目最不能接受的一类事故。
bool ik_constraint_graph_matches_model(const IkConstraintGraph& graph, const ModelInstance& model,
                                       std::string& error);

// 三处各解析一遍必然漂）。限位盒属于链节 —— 点名不在链上的骨一律失败（否则那个盒子永不生效）。
bool ik_parse_limits(const DeformSkeleton& skeleton, const std::string& spec, IkConstraint& constraint,
                     std::string& error);

// 塌陷写回、模型自带 IK 的冲突判定、自检的对账范围都用它，只有一份实现。
std::vector<BoneIndex> ik_constraint_affected_bones(const DeformSkeleton& skeleton,
                                                    const std::vector<IkConstraint>& constraints);

}  // namespace mmdm
