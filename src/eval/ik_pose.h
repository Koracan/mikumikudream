#pragma once

#include "core/model_asset.h"
#include "eval/internal_ik.h"
#include "core/math.h"
#include "eval/skeleton_evaluator.h"

#include <string>
#include <vector>

namespace mmdm {

std::vector<IkBoneTransform> ik_rest_world_pose(const DeformSkeleton &skeleton);

BoneIndex ik_resolve_bone(const DeformSkeleton &skeleton, const std::string &token, std::string &error);

TextBuilder &ik_bone_label(TextBuilder &line, const DeformSkeleton &skeleton, BoneIndex bone);

}
