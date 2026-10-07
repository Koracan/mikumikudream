// 付与量那条代数**只有这一份实现**。
//
// 求值器（真值那一趟）与写键的人（烘焙）算的是同一个量，但**源**不是同一份：
//   * 真值那一趟：源是求值器手里的**动画通道**（刚采样的 anim_*）；
//   * 消费者那一侧：源是产物里的**键**（同一个量写出去之后长什么样）。
// 只要付与親自己也被写回（物理写回的骨、或任何写了密键的骨），这两者就是两个数 —— 所以两边必须调
// 同一个符号，源由调用方按「我手里现在这一份」填进来。谁再抄一份算式，就会在某个形状上漂开。
//
// 字段名与求值器的 BoneState 对齐：填进去的就是付与親**此刻**那一组量。
#pragma once

#include "core/scene.h"
#include "eval/math.h"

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
    bool parent_has_append = false;    // 付与親自己也在吃付与：链式地传它自己的付与量
    bool parent_is_ik_link = false;    // 付与親是某条 IK 链的链节：源的旋转上再预乘它解出来的那一份
};

// 付与量算不算：与求值器同一条判据（外部親不跨模型求值，所以不算）。
bool eats_append(const DeformSkeleton& skeleton, std::size_t bone);

// 平移：付与親自己吃付与时取它的付与平移，否则取它的**局部平移相对静止值的变化量**
//（动画平移必须计入：真值那一趟对付与親带 +0.3/帧 动画平移的读数就是这条式子挣来的）。
Vec3 append_translate_from(const AppendSourcePose& parent, const BoneAppend& append);

// 旋转：源的旋转 = 动画旋转 * 基础旋转（付与親自己吃付与时，源就是它自己的付与旋转，按短弧走）。
Quat append_rotate_from(const AppendSourcePose& parent, const BoneAppend& append);

}  // namespace mmdm
