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
    // 选中的那一根（-1 = 没有选中的骨）：它画得更大、换一个颜色。
    int selected = -1;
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
    std::string refusal;
};

BoneOverlay bone_overlay_of(const BoneOverlayRequest &request);

} // namespace cpu_render
} // namespace mmdm
