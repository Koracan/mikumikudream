// 「合成好的局部姿态 → 键里该写的数」这条换算**只有这一份实现**。
//
// 消费者（MMD、mmd_tools、以及本仓重放那几趟）把一条键合成回一根骨的**局部**量，用的是
//     local     = ik_rotate * (anim_rotate * base_rotate) * append_rotate
//     translate = base_translate + anim_translate + append_translate
// 于是「写什么数，消费者才能合成回我看到的那个局部量」有唯一一个答案，就是本文件这两个函数：
//     key.rot = local ⊗ conj(append_rotate) ⊗ conj(base_rotate)
//     key.pos = local − base_translate − append_translate
// IK 那一项**不进**这条式子：它由消费者自己解（MMD 在每个开着 IK 的帧上重解一遍），所以任何想
// 「把 IK 折进键」的调用方必须自己先拿到不含 IK 的那一份 local，再交给这里。
//
// base 与 append 之所以是**参数**而不是这里自己算的：拿到它们的路不止一条 —— 折叠算子那条路上
// 形态 base 没有单独暴露出来，只能从求值结果里反算；烘焙那一侧用的是求值器交出来的真字段。
// 两处调同一个符号，算术才不会各走各的。
//
// 旋转那一支的乘法顺序与归一化点是被判据钉住的一部分：折叠算子的产物字节由
// tests/test_11_cli_closure.py 的 sha256 盯着，动一个字就会红。
#pragma once

#include "eval/math.h"

namespace mmdm {

// 写成键之后，消费者按 local = key * base * append 合成回来（先 base 后 append：求值器
// recompute_local 就是这个顺序，IK 那一份由它自己解）。返回值与
//     quat_normalize(quat_mul(local, quat_mul(quat_conjugate(append), quat_conjugate(base))))
// 逐位相等 —— 乘法顺序与归一化点都不许动。
Quat key_space_rotation(const Quat& local, const Quat& append, const Quat& base);

// 键里存的是**动画平移**那一份：静止偏移/形态与付与量由消费者在播放时再加一次。
Vec3 key_space_translate(const Vec3& local, const Vec3& base_translate, const Vec3& append_translate);

}  // namespace mmdm
