#pragma once

#include "cpu_render/display_options.h"
#include "eval/math.h"

#include <cmath>
#include <cstddef>

namespace mmdm {
namespace cpu_render {

//   关节标记的轮廓：不可平移的骨是一圈多边形，能平移的骨是四个角，两者都长在相机的右轴与上轴张成的
//   平面里。画与拾取读的只有这一处，于是"画出来的"与"点得到的"不会各自带着一套尺寸。
constexpr int kBoneMarkerCircleVertices = 32;
constexpr int kBoneMarkerSquareVertices = 4;
//   中间那块实心是几条过圆心的直径拼出来的：十二条（每 15 度一条）填满一块七像素宽的圆盘，任何方向量过去
//   都是一片实心。
constexpr int kBoneMarkerDotDiameters = 12;

//   这台机器上的圆是 32 边：每条弦的弦高是半径的 0.48%，24 边时是 0.86%，12 边是 3.4%。再多也看不出来，
//   再少就看得出来。这条断言把"看起来像圆"钉在编译期，读数另报一次实际的那个比值。
static_assert(kBoneMarkerCircleVertices >= 24,
              "a polygon of fewer than 24 sides leaves a chord sagitta over 1% of its radius");

inline float bone_marker_circle_chord_ratio() {
    return 1.0f - std::cos(kPi / static_cast<float>(kBoneMarkerCircleVertices));
}

inline std::size_t bone_marker_outline_segments(bool movable) {
    return movable ? static_cast<std::size_t>(kBoneMarkerSquareVertices)
                   : static_cast<std::size_t>(kBoneMarkerCircleVertices);
}

inline Vec3 bone_marker_point(const Vec3 &joint, const Vec3 &camera_right, const Vec3 &camera_up, float radius,
                              float along_right, float along_up) {
    return joint + camera_right * (radius * along_right) + camera_up * (radius * along_up);
}

inline void bone_marker_square(const Vec3 &joint, float half, const Vec3 &camera_right, const Vec3 &camera_up,
                               Vec3 *out) {
    out[0] = bone_marker_point(joint, camera_right, camera_up, half, 1.0f, 1.0f);
    out[1] = bone_marker_point(joint, camera_right, camera_up, half, -1.0f, 1.0f);
    out[2] = bone_marker_point(joint, camera_right, camera_up, half, -1.0f, -1.0f);
    out[3] = bone_marker_point(joint, camera_right, camera_up, half, 1.0f, -1.0f);
}

//   轮廓的顶点（世界空间），按画线时的顺序：方框是四个角，圆圈是那一圈顶点。
inline void bone_marker_outline(const Vec3 &joint, float radius, bool movable, const Vec3 &camera_right,
                                const Vec3 &camera_up, Vec3 *out) {
    if (movable) {
        bone_marker_square(joint, radius, camera_right, camera_up, out);
        return;
    }
    for (int at = 0; at < kBoneMarkerCircleVertices; at++) {
        const float turn = 2.0f * kPi * static_cast<float>(at) / static_cast<float>(kBoneMarkerCircleVertices);
        out[at] = bone_marker_point(joint, camera_right, camera_up, radius, std::cos(turn), std::sin(turn));
    }
}

//   描边的那一圈：一条线只有一像素宽，描边两像素宽，于是它由外、内两圈轮廓拼出来。
inline std::size_t bone_marker_stroke_segments(bool movable) {
    return bone_marker_outline_segments(movable) * static_cast<std::size_t>(kBoneMarkerStrokeOutlines);
}

//   中间那块实心（圆）：几条过圆心的直径。out 要 2 * kBoneMarkerDotDiameters 个位置。
inline void bone_marker_disc(const Vec3 &joint, float radius, const Vec3 &camera_right, const Vec3 &camera_up,
                             Vec3 *out) {
    for (int at = 0; at < kBoneMarkerDotDiameters; at++) {
        const float turn = kPi * static_cast<float>(at) / static_cast<float>(kBoneMarkerDotDiameters);
        const float along_right = std::cos(turn);
        const float along_up = std::sin(turn);
        out[2 * at] = bone_marker_point(joint, camera_right, camera_up, radius, along_right, along_up);
        out[2 * at + 1] = bone_marker_point(joint, camera_right, camera_up, radius, -along_right, -along_up);
    }
}

//   中间那块实心（方）：几条横线把里面填满，每一条都横跨整个宽度。out 要 2 * kBoneSolidFillRows 个位置。
inline void bone_marker_solid_square(const Vec3 &joint, float half, const Vec3 &camera_right, const Vec3 &camera_up,
                                     Vec3 *out) {
    for (int at = 0; at < kBoneSolidFillRows; at++) {
        const float down = -1.0f + 2.0f * (static_cast<float>(at) + 0.5f) / static_cast<float>(kBoneSolidFillRows);
        out[2 * at] = bone_marker_point(joint, camera_right, camera_up, half, -1.0f, down);
        out[2 * at + 1] = bone_marker_point(joint, camera_right, camera_up, half, 1.0f, down);
    }
}

//   外描边与中间那块实心之间那一圈空隙：四条边各几条线拼满。带 IK 的骨用它填黄，其余的不填，于是那条
//   空隙本身就是"这里没有东西"。out 要 2 * kBoneMarkerGapSegments 个位置。
constexpr int kBoneMarkerGapSegments = 4 * kBoneIkFillRows;

inline void bone_marker_gap_fill(const Vec3 &joint, float outer, float inner, const Vec3 &camera_right,
                                 const Vec3 &camera_up, Vec3 *out) {
    int at = 0;
    const auto put = [&](float along_right, float along_up, float other_right, float other_up) {
        out[2 * at] = bone_marker_point(joint, camera_right, camera_up, outer, along_right, along_up);
        out[2 * at + 1] = bone_marker_point(joint, camera_right, camera_up, outer, other_right, other_up);
        at++;
    };
    for (int row = 0; row < kBoneIkFillRows; row++) {
        const float band =
            inner + (outer - inner) * (static_cast<float>(row) + 0.5f) / static_cast<float>(kBoneIkFillRows);
        const float along = band / outer;
        put(-1.0f, along, 1.0f, along);
        put(-1.0f, -along, 1.0f, -along);
        put(along, -1.0f, along, 1.0f);
        put(-along, -1.0f, -along, 1.0f);
    }
}

} // namespace cpu_render
} // namespace mmdm
