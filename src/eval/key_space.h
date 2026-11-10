// 键空间值是消费者反解出的局部量；IK 不进这条式子（消费者自己解），要折进键的调用方先拿不含 IK 的 local。

#pragma once

#include "core/math.h"

namespace mmdm {

Quat key_space_rotation(const Quat &local, const Quat &append, const Quat &base);

Vec3 key_space_translate(const Vec3 &local, const Vec3 &base_translate, const Vec3 &append_translate);

}
