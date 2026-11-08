#pragma once

#include "core/model_asset.h"
#include "eval/internal_ik.h"
#include "eval/math.h"
#include "eval/skeleton_evaluator.h"

#include <string>
#include <vector>

namespace mmdm {

std::vector<IkBoneTransform> ik_world_pose_from_evaluation(const std::vector<BonePose> &bones);

std::vector<IkBoneTransform> ik_rest_world_pose(const DeformSkeleton &skeleton);

BoneIndex ik_resolve_bone(const DeformSkeleton &skeleton, const std::string &token, std::string &error);

std::string ik_bone_label(const DeformSkeleton &skeleton, BoneIndex bone);

float ik_rotation_angle(const Quat &a, const Quat &b);

}
