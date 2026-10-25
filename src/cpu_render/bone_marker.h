#pragma once

#include "cpu_render/display_options.h"
#include "eval/math.h"

#include <cmath>
#include <cstddef>

namespace mmdm {
namespace cpu_render {

//   关节标记的轮廓：不可平移的骨是一圈十二边形，能平移的骨是四个角，两者都长在相机的右轴与上轴张成的
//   平面里。画与拾取读的只有这一处，于是"画出来的"与"点得到的"不会各自带着一套半径与位置。
constexpr int kBoneMarkerCircleVertices = 12;
constexpr int kBoneMarkerSquareVertices = 4;

inline std::size_t bone_marker_vertex_count(bool movable) {
    return movable ? static_cast<std::size_t>(kBoneMarkerSquareVertices)
                   : static_cast<std::size_t>(kBoneMarkerCircleVertices);
}

//   标记的档：普通 / 在选中的那一组里 / 主选中。半径只在这里说一次，画那一份与拾取那一份读的都是它。
enum class BoneMarkerTier { Normal, Selected, Main };

inline float bone_marker_radius(BoneMarkerTier tier) {
    switch (tier) {
    case BoneMarkerTier::Main:
        return kBoneMainRadius;
    case BoneMarkerTier::Selected:
        return kBoneSelectedRadius;
    case BoneMarkerTier::Normal:
        break;
    }
    return kBoneJointRadius;
}

inline Vec3 bone_marker_point(const Vec3 &joint, const Vec3 &camera_right, const Vec3 &camera_up, float radius,
                              float along_right, float along_up) {
    return joint + camera_right * (radius * along_right) + camera_up * (radius * along_up);
}

//   轮廓的顶点（世界空间），按画线时的顺序：方框是四个角，圆圈是那一圈顶点。
inline void bone_marker_outline(const Vec3 &joint, float radius, bool movable, const Vec3 &camera_right,
                                const Vec3 &camera_up, Vec3 *out) {
    if (movable) {
        out[0] = bone_marker_point(joint, camera_right, camera_up, radius, 1.0f, 1.0f);
        out[1] = bone_marker_point(joint, camera_right, camera_up, radius, -1.0f, 1.0f);
        out[2] = bone_marker_point(joint, camera_right, camera_up, radius, -1.0f, -1.0f);
        out[3] = bone_marker_point(joint, camera_right, camera_up, radius, 1.0f, -1.0f);
        return;
    }
    for (int at = 0; at < kBoneMarkerCircleVertices; at++) {
        const float turn = 2.0f * kPi * static_cast<float>(at) / static_cast<float>(kBoneMarkerCircleVertices);
        out[at] = bone_marker_point(joint, camera_right, camera_up, radius, std::cos(turn), std::sin(turn));
    }
}

//   IK 目标那一个叉的对角线端点：同一个关节、同一份半径，叉整个落在关节标记里面。
constexpr float kBoneTargetDiagonal = 0.70710678f;

} // namespace cpu_render
} // namespace mmdm
