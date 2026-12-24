import mmdm.types;
import mmdm.math;
#include "core/bone_hierarchy.h"

#include <cstddef>
#include <vector>

namespace mmdm {
namespace {

bool the_walk_comes_back_to_this_bone(const Skeleton &skeleton, std::size_t bone, BoneIndex parent) {
    const std::size_t count = skeleton.bones.size();
    BoneIndex walk = parent;
    for (std::size_t step = 0; step <= count; step++) {
        if (walk == static_cast<BoneIndex>(bone))
            return true;
        const BoneIndex next = skeleton.bones[static_cast<std::size_t>(walk)].parent;
        if (next < 0 || static_cast<std::size_t>(next) >= count || next == walk)
            return false;
        walk = next;
    }
    return false;
}

}

BoneLink bone_link(const Skeleton &skeleton, BoneIndex bone) {
    BoneLink link;
    const std::size_t count = skeleton.bones.size();
    if (bone < 0 || static_cast<std::size_t>(bone) >= count)
        return link;
    const BoneIndex parent = skeleton.bones[static_cast<std::size_t>(bone)].parent;
    if (parent < 0 || static_cast<std::size_t>(parent) >= count)
        return link;
    if (the_walk_comes_back_to_this_bone(skeleton, static_cast<std::size_t>(bone), parent)) {
        link.closes_a_loop = true;
        return link;
    }
    link.parent = parent;
    return link;
}

Vec3 bone_rest_offset(const Skeleton &skeleton, BoneIndex bone) {
    if (bone < 0 || static_cast<std::size_t>(bone) >= skeleton.bones.size())
        return Vec3{};
    const BoneLink link = bone_link(skeleton, bone);
    const Vec3 parent_origin = link.parent >= 0 ? skeleton.bones[static_cast<std::size_t>(link.parent)].origin : Vec3{};
    return skeleton.bones[static_cast<std::size_t>(bone)].origin - parent_origin;
}

}
