#pragma once

#include "cpu_render/vertex_format.h"
#include "eval/math.h"

#include <cstddef>
#include <vector>

namespace mmdm {
namespace cpu_render {

//   蒙皮要读的全部东西，一半每拍不变、一半每拍都变：
//   - 不变的那一半是静置顶点流（位置 / 法线 / uv）与每顶点的那条蒙皮属性（骨下标、权重、种类、SDEF 三格、
//     形态偏移表里的那一段），以及形态的顶点偏移表本身。它们按资产说，一帧里不许再变。
//   - 每拍变的那一半是骨矩阵流（每骨一行，最后一行是单位矩阵，替"没有骨"那一档）与每个形态一格的权重。
//   两个渲染器各持一份同样的来源：CPU 这一侧逐顶点算，GPU 那一侧把同样两半交给顶点着色器。
struct SkinSource {
    const float *rest = nullptr;
    const float *attributes = nullptr;
    std::size_t vertex_count = 0;
    //   形态的顶点偏移表：每一段 kMorphHitFloats 格（形态号、偏移 xyz）。
    const float *morph_hits = nullptr;
    const Mat4 *bone_matrices = nullptr;
    std::size_t bone_count = 0;
    const float *morph_weights = nullptr;
    std::size_t morph_weight_count = 0;

    //   这一份来源里有没有"这一拍的骨矩阵流"：没有就没有可蒙的东西。
    bool has_a_pose() const { return rest != nullptr && attributes != nullptr && bone_matrices != nullptr; }
};

//   把一个实例的静置网格蒙成世界坐标的位置与法线（uv 不参与蒙皮）。算式与加法顺序是唯一的：
//   CPU 这一条路逐顶点跑，GPU 那条路在顶点着色器里跑同一份算式。
void skin_the_vertices(const SkinSource &source, std::vector<Vec3> *positions, std::vector<Vec3> *normals);

}
}
