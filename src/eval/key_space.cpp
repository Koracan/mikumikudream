module;

module mmdm.eval;

import mmdm.types;
import mmdm.math;

namespace mmdm {

Quat key_space_rotation(const Quat &local, const Quat &append, const Quat &base) {
    return quat_normalize(quat_mul(local, quat_mul(quat_conjugate(append), quat_conjugate(base))));
}

Vec3 key_space_translate(const Vec3 &local, const Vec3 &base_translate, const Vec3 &append_translate) {
    return local - base_translate - append_translate;
}

Vec3 key_space_translate(const BonePose &pose) { return pose.anim_translate; }

Quat key_space_rotation(const BonePose &pose) { return pose.anim_rotate; }

}
