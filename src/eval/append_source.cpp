module;

#include <cstddef>

module mmdm.eval;

import mmdm.types;
import mmdm.math;

namespace mmdm {

bool eats_append(const Skeleton &skeleton, std::size_t bone) {
    if (bone >= skeleton.bones.size())
        return false;
    const BoneAppend &append = skeleton.bones[bone].append;
    return (append.translation || append.orientation) && !append.external && append.parent >= 0 &&
           static_cast<std::size_t>(append.parent) < skeleton.bones.size();
}

Vec3 append_translate_from(const AppendSourcePose &parent, const BoneAppend &append) {
    if (!append.translation)
        return Vec3{};
    const Vec3 source = (!append.local && parent.parent_has_append)
                            ? parent.append_translate
                            : parent.anim_translate + (parent.base_translate - parent.initial_translate);
    return source * append.ratio;
}

Quat append_rotate_from(const AppendSourcePose &parent, const BoneAppend &append) {
    if (!append.orientation)
        return Quat{};
    Quat source = (!append.local && parent.parent_has_append) ? parent.append_rotate
                                                              : quat_mul(parent.anim_rotate, parent.base_rotate);
    if (parent.parent_is_ik_link)
        source = quat_mul(parent.ik_rotate, source);
    return quat_slerp(Quat{}, quat_normalize(source), append.ratio);
}

}
