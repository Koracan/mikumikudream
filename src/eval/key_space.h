// 键空间值是消费者反解出的局部量；IK 不进这条式子（消费者自己解），要折进键的调用方先拿不含 IK 的 local。

#pragma once

import mmdm.types;
import mmdm.math;
#include "eval/skeleton_evaluator.h"

namespace mmdm {

//  一个局部量 -> 它代表的那一格键。调用方手里那一份 local 没经过求值器（烘焙的每一帧）时走这一对。
Quat key_space_rotation(const Quat &local, const Quat &append, const Quat &base);

Vec3 key_space_translate(const Vec3 &local, const Vec3 &base_translate, const Vec3 &append_translate);

//  一条姿态 -> 它代表的那一格键：求值器把作者写的那个数留在姿态自己的那一格上（挂着外部父的节点也一样，那一格
//  是它在父骨空间里的偏移），所以这一对读那一格而不重算。重算要走减法，而减法拿不回同一个浮点数，写下去的键就
//  会和作者写的那个数差一截；空间换了就换那一格所在的空间，不靠第三个减项。
Vec3 key_space_translate(const BonePose &pose);
Quat key_space_rotation(const BonePose &pose);

}
