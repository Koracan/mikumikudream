#pragma once

#include "cpu_render/display_options.h"
#include "cpu_render/renderer.h"
#include "eval/math.h"

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {
namespace cpu_render {

// 一根骨在叠加层眼里只有三件事：关节在世界里的位置、它能不能平移、它自己的 IK 指向哪根骨。
struct BoneOverlayBone {
    Vec3 joint;
    bool movable = true;
    bool has_ik = false;
    int ik_target = -1;
};

struct BoneOverlayRequest {
    const BoneOverlayBone *bones = nullptr;
    std::size_t count = 0;
    // 整组选中的骨（这一层里的号）：每一根都换到"选中"那一档颜色；越界的那几个不算。
    const int *selected = nullptr;
    std::size_t selected_count = 0;
    // 主选中那一根（这一层里的号，-1 = 没有）：它还在同一档颜色上画得更大，于是整组里认得出是哪一根。
    int main_selected = -1;
    // 相机的右轴与上轴，世界空间：标记画在这两根轴张成的平面里，于是从任何视角看都是同一个形状。
    Vec3 camera_right = vec3(1.0f, 0.0f, 0.0f);
    Vec3 camera_up = vec3(0.0f, 1.0f, 0.0f);
};

// 一条线层的那一份几何，连同它自己要说的几个数：这条线有多少顶点、上限是多少、圆圈与方框各几根。
// refusal 非空时 segments 是空的 —— 那一层整层没画，为什么写在那一句里。
struct BoneOverlay {
    std::vector<OverlaySegment> segments;
    std::size_t vertices = 0;
    std::size_t budget = 0;
    std::size_t circles = 0;
    std::size_t squares = 0;
    // 标成"选中"那一档的骨有几根，其中主选中是哪一根（-1 = 没有）：两者之和与 drawn 自洽。
    std::size_t selected = 0;
    int main_selected = -1;
    std::string refusal;
};

BoneOverlay bone_overlay_of(const BoneOverlayRequest &request);

} // namespace cpu_render
} // namespace mmdm
