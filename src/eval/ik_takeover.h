#pragma once

#include "core/model_asset.h"
#include "eval/ik_constraint_graph.h"

#include <cstddef>
#include <string>

namespace mmdm {

//   一次抓取动的是控制器：这条链的控制器是那个名字，它的值住在那个名字的骨键里。
bool ik_takeover_resolve_subject(const IkConstraintGraph &graph, const DeformSkeleton &skeleton,
                                 const std::string &token, std::size_t &out_constraint, BoneIndex &out_ik_bone,
                                 std::string &error);

std::string ik_takeover_ik_off_message(const DeformSkeleton &skeleton, const IkConstraintGraph &graph,
                                       std::size_t constraint, BoneIndex ik_bone, FrameIndex frame);

}
