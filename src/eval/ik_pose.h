#pragma once

import mmdm.text;
import mmdm.types;
import mmdm.math;
#include "core/model_asset.h"
#include "eval/internal_ik.h"
#include "eval/skeleton_evaluator.h"

#include <string>
#include <vector>

namespace mmdm {

std::vector<IkBoneTransform> ik_rest_world_pose(const Skeleton &skeleton);

TextBuilder &ik_bone_label(TextBuilder &line, const Skeleton &skeleton, BoneIndex bone);

}
