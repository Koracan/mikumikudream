#pragma once

import mmdm.types;
import mmdm.math;
import mmdm.model;

#include <cstddef>

namespace mmdm {

struct AppendSourcePose {
    Vec3 anim_translate;
    Quat anim_rotate;
    Vec3 base_translate;
    Quat base_rotate;
    Vec3 initial_translate;
    Vec3 append_translate;
    Quat append_rotate;
    Quat ik_rotate;
    bool parent_has_append = false;
    bool parent_is_ik_link = false;
};

bool eats_append(const Skeleton &skeleton, std::size_t bone);

Vec3 append_translate_from(const AppendSourcePose &parent, const BoneAppend &append);

Quat append_rotate_from(const AppendSourcePose &parent, const BoneAppend &append);

}
