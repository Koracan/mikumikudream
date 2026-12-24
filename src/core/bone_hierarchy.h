#pragma once

import mmdm.types;
import mmdm.math;
#include "core/model_asset.h"

namespace mmdm {

//   The parent one bone really has: a link that leaves the table or closes a loop is dropped, so that bone stands as a
//   root and the rest of the table stays a tree.
struct BoneLink {
    BoneIndex parent = -1;
    bool closes_a_loop = false;
};

BoneLink bone_link(const Skeleton &skeleton, BoneIndex bone);

//   The offset one bone keeps from its parent at rest, which is zero for a bone that stands as a root.
Vec3 bone_rest_offset(const Skeleton &skeleton, BoneIndex bone);

}
