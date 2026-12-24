#pragma once

import mmdm.types;
#include "core/model_asset.h"

#include <string>

namespace mmdm {

//   The bone that carries a model's whole stance: the one the standard skeleton names, the root when the skeleton has
//   no such name (the bone without a parent and with the lowest index), and none at all for a skeleton without bones.
BoneIndex master_bone_of(const Skeleton &skeleton);

//   The name of that bone, or the empty string for a skeleton that has none.
std::string master_bone_name_of(const Skeleton &skeleton);

}
