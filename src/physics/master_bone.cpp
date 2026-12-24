module;

#include "mmd/names.h"

#include <cstddef>
#include <string>

module mmdm.physics_bullet;

import mmdm.model;
import mmdm.types;

namespace mmdm {

BoneIndex master_bone_of(const Skeleton &skeleton) {
    const BoneIndex named = skeleton.find(mmd::names::kMmdBoneAllParent);
    if (named >= 0)
        return named;
    for (std::size_t index = 0; index < skeleton.bones.size(); index++) {
        if (skeleton.bones[index].parent < 0)
            return static_cast<BoneIndex>(index);
    }
    return -1;
}

std::string master_bone_name_of(const Skeleton &skeleton) {
    const BoneIndex master = master_bone_of(skeleton);
    return master < 0 ? std::string() : skeleton.bones[static_cast<std::size_t>(master)].name;
}

}
