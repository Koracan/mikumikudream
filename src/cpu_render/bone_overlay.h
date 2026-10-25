#pragma once

#include "cpu_render/display_options.h"
#include "cpu_render/renderer.h"
#include "eval/math.h"

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {
namespace cpu_render {

// 一根骨在叠加层眼里只有这几件事：关节在世界里的位置、它朝哪边画那条骨线、它那个标记在世界里三层各
// 有多大（屏幕上恒定的逻辑像素换成世界长度是装配算的：这一层不认相机），它能不平移、它带不带 IK。
struct BoneOverlayBone {
    Vec3 joint;
    Vec3 direction;
    float marker_radius = 0.0f;
    float stroke = 0.0f;
    float inner_radius = 0.0f;
    float line_length = 0.0f;
    bool movable = true;
    bool ik = false;
};

struct BoneOverlayRequest {
    const BoneOverlayBone *bones = nullptr;
    std::size_t count = 0;
    // 整组选中的骨（这一层里的号）：每一根都换成"选中"那一档颜色；越界的那几个不算。
    const int *selected = nullptr;
    std::size_t selected_count = 0;
    // 相机的右轴与上轴，世界空间：标记画在这两根轴张成的平面里，于是从任何视角看都是同一个形状。
    Vec3 camera_right = vec3(1.0f, 0.0f, 0.0f);
    Vec3 camera_up = vec3(0.0f, 1.0f, 0.0f);
};

// 一条线层的那一份几何，连同它自己要说的几个数：这条线有多少顶点、上限是多少、圆圈与方框各几根、
// 标成选中的几根、中间那块实心 / 骨线 / IK 那条空隙各画了几个。refusal 非空时 segments 是空的。
struct BoneOverlay {
    std::vector<OverlaySegment> segments;
    std::size_t vertices = 0;
    std::size_t budget = 0;
    std::size_t circles = 0;
    std::size_t squares = 0;
    std::size_t selected = 0;
    std::size_t solids = 0;
    std::size_t directions = 0;
    std::size_t ik_fills = 0;
    // 这份读数自己说清它的尺寸与圆的形状：外半径是逻辑像素，弦高是半径的几分之几。
    float marker_pixels = kBoneMarkerRadiusLogicalPixels;
    float stroke_pixels = kBoneMarkerStrokeLogicalPixels;
    float inner_pixels = kBoneMarkerInnerRadiusLogicalPixels;
    float chord_ratio = 0.0f;
    std::string refusal;
};

BoneOverlay bone_overlay_of(const BoneOverlayRequest &request);

} // namespace cpu_render
} // namespace mmdm
