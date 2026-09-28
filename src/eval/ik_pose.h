// 姿态 ↔ 解算输入（票 08）：本票三个算子共用的几件事。
//
// 为什么单独一份（而不是各写一遍）：
//   * `solve_internal_ik` 的初值是**调用方注入的**（票 07 的接口契约），而「该帧的源 FK 姿态」
//     有两个来源：**求值出来的姿态**（崩溃/正常路径）与**静置姿态**（--initial cleared 的自检路径）。
//     两种翻译各只有一处实现，比对与自检才有意义。
//   * 骨名解析（下标 → 原名 → 英文名）与骨标签、四元数角差这三件小事在三个算子里都要用。
//
// ★ 空间：全部是**模型空间**（core/scene.h 的 BonePose 注释）。求值出来的 `BonePose::world` 含
//   实例变换，而这三个算子自己**加载**模型（ModelInstance::transform 恒为单位变换），所以
//   「模型空间的世界姿态」与「world 矩阵」在本票的调用路径上逐位相同。
//   这里刻意用 world（而不是自己沿 local 累乘）：累乘会引入一次多余的浮点往返，
//   而「初值 = 该帧的源 FK 姿态」这条决定的所有证据都建立在「初值就是求值器交出来的那份」上。
#pragma once

#include "core/scene.h"
#include "eval/internal_ik.h"
#include "eval/math.h"
#include "eval/skeleton_evaluator.h"

#include <string>
#include <vector>

namespace mmdm {

// 求值结果（一帧的逐骨 BonePose）→ 解算输入（世界姿态）。
std::vector<IkBoneTransform> ik_world_pose_from_evaluation(const std::vector<BonePose>& bones);

// 静置姿态（**静置**是 CONTEXT.md 的词：资产自带的建模状态，只读）→ 解算输入。
// 位置沿（净化过的）父链累加，旋转全为单位四元数 —— 与 internal_ik 算子 --initial rest 同一套构造。
std::vector<IkBoneTransform> ik_rest_world_pose(const DeformSkeleton& skeleton);

// 骨名解析：先按**下标**（纯数字），再按原名（UTF-8，与 VMD 的轨名同一套名字），最后按英文名。
// 与 internal_ik 算子的 --chain/--end 解析同一套规则（英文名回退只影响我们自己的 CLI 参数，
// 不影响 VMD 的骨名匹配：那条纪律在 motion_sampler.h:31）。
BoneIndex ik_resolve_bone(const DeformSkeleton& skeleton, const std::string& token, std::string& error);

// 日志用的骨标签：'左足' (index 1)。
std::string ik_bone_label(const DeformSkeleton& skeleton, BoneIndex bone);

// 两个四元数之间的旋转角（弧度）。**不用** 2*acos(|dot|)：dot 在 1 附近时 float32 的 1e-7 噪声会被
// acos 放大成 ~1e-3 弧度的假误差（bake 的 quat_angle_between 有同一处说明）。先按符号对齐再反解。
float ik_rotation_angle(const Quat& a, const Quat& b);

}  // namespace mmdm
