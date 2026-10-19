#pragma once

#include "core/scene.h"
#include "eval/internal_ik.h"

#include <string>
#include <vector>

namespace mmdm {

struct IkTakeoverFrame {
    FrameIndex frame = 0;
    bool has_goal = false;
    Vec3 goal;
};

struct IkConstraintGraph {
    std::string model_name;
    std::size_t model_bone_count = 0;
    std::vector<IkConstraint> constraints;
    std::vector<IkTakeoverFrame> takeover;

    bool covered(FrameIndex frame) const;
    const IkTakeoverFrame* takeover_of(FrameIndex frame) const;
    void mark(FrameIndex frame, bool has_goal, const Vec3& goal);
};

void ik_constraint_graph_capture_model(IkConstraintGraph& graph, const ModelInstance& model);

std::string ik_constraint_graph_to_text(const IkConstraintGraph& graph);

// 拼写错误的 takeover.0.frame 静默忽略会让验收变假绿：宁可点名拒绝。

bool ik_constraint_graph_from_text(const std::string& text, IkConstraintGraph& graph, std::string& error);

bool ik_constraint_graph_matches_model(const IkConstraintGraph& graph, const ModelInstance& model,
                                       std::string& error);

// 限位盒属于链节：点名不在链上的骨一律失败，否则那个盒子永不生效。

bool ik_parse_limits(const DeformSkeleton& skeleton, const std::string& spec, IkConstraint& constraint,
                     std::string& error);

std::vector<BoneIndex> ik_constraint_affected_bones(const DeformSkeleton& skeleton,
                                                    const std::vector<IkConstraint>& constraints);

}
