#pragma once

#include "core/model_asset.h"
#include "eval/internal_ik.h"

#include <string>
#include <vector>

namespace mmdm {

//   「这一帧由 IK 驱动」就是「这一帧有没有那个控制器的键」，账住在动作里，图里没有它。
struct IkConstraintGraph {
    std::string model_name;
    std::size_t model_bone_count = 0;
    std::vector<IkConstraint> constraints;

    std::size_t count_with_source(IkConstraintSource source) const;
};

// 驱动这条链的控制器：骨目标与骨型控制器同名，kPoint 没有控制器（空串）。
std::string ik_constraint_controller_name(const IkConstraint &constraint);

// 这一份动作里由这张图的控制器驱动的帧：驱动 = 那一帧有没有那个控制器的键（升序、去重）。
std::vector<FrameIndex> ik_constraint_graph_driven_frame_list(const IkConstraintGraph &graph,
                                                              const MotionValue &motion);

std::size_t ik_constraint_graph_driven_frames(const IkConstraintGraph &graph, const MotionValue &motion);

void ik_constraint_graph_capture_model(IkConstraintGraph &graph, const DeformSkeleton &skeleton,
                                       const std::string &model_name);

std::string ik_constraint_graph_to_text(const IkConstraintGraph &graph);

// 拼错的键静默忽略会让验收变假绿：宁可点名拒绝。

bool ik_constraint_graph_from_text(const std::string &text, IkConstraintGraph &graph, std::string &error);

bool ik_constraint_graph_matches_model(const IkConstraintGraph &graph, const DeformSkeleton &skeleton,
                                       const std::string &model_name, const MotionValue &motion, std::string &error);

// 限位盒属于链节：点名不在链上的骨一律失败，否则那个盒子永不生效。

bool ik_parse_limits(const DeformSkeleton &skeleton, const std::string &spec, IkConstraint &constraint,
                     std::string &error);

std::vector<BoneIndex> ik_constraint_affected_bones(const DeformSkeleton &skeleton,
                                                    const std::vector<IkConstraint> &constraints);

}
