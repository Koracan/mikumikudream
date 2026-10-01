//     两种翻译各只有一处实现，比对与自检才有意义。
//   实例变换，而这三个算子自己**加载**模型（ModelInstance::transform 恒为单位变换），所以
//   而「初值 = 该帧的源 FK 姿态」这条决定的所有证据都建立在「初值就是求值器交出来的那份」上。
#pragma once

#include "core/scene.h"
#include "eval/internal_ik.h"
#include "eval/math.h"
#include "eval/skeleton_evaluator.h"

#include <string>
#include <vector>

namespace mmdm {

std::vector<IkBoneTransform> ik_world_pose_from_evaluation(const std::vector<BonePose>& bones);

std::vector<IkBoneTransform> ik_rest_world_pose(const DeformSkeleton& skeleton);

BoneIndex ik_resolve_bone(const DeformSkeleton& skeleton, const std::string& token, std::string& error);

std::string ik_bone_label(const DeformSkeleton& skeleton, BoneIndex bone);

// acos 放大成 ~1e-3 弧度的假误差（bake 的 quat_angle_between 有同一处说明）。先按符号对齐再反解。
float ik_rotation_angle(const Quat& a, const Quat& b);

}  // namespace mmdm
