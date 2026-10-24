#pragma once

#include "cpu_render/display_options.h"
#include "cpu_render/renderer.h"
#include "eval/math.h"

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {
namespace cpu_render {

// 一根骨在叠加层眼里只有三件事：关节在世界里的位置、父骨、它自己的 IK 指向哪根骨。
struct BoneOverlayBone {
    Vec3 joint;
    int parent = -1;
    bool has_ik = false;
    int ik_target = -1;
};

struct BoneOverlayRequest {
    const BoneOverlayBone *bones = nullptr;
    std::size_t count = 0;
    // 选中的那一根（-1 = 没有选中的骨）：它画得更大、换一个颜色。
    int selected = -1;
};

// 一条线层的那一份几何，连同它自己要说的两个数：这条线有多少顶点、上限是多少。
// refusal 非空时 segments 是空的 —— 那一层整层没画，为什么写在那一句里。
struct BoneOverlay {
    std::vector<OverlaySegment> segments;
    std::size_t vertices = 0;
    std::size_t budget = 0;
    std::string refusal;
};

BoneOverlay bone_overlay_of(const BoneOverlayRequest &request);

} // namespace cpu_render
} // namespace mmdm
