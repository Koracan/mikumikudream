#pragma once

import mmdm.types;
import mmdm.math;
#include "cpu_render/vertex_format.h"

#include <cstddef>
#include <cstdint>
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
};

//   把一个实例的静置网格蒙成世界坐标的位置与法线（uv 不参与蒙皮）。算式与加法顺序是唯一的：
//   CPU 这一条路逐顶点跑，GPU 那条路在顶点着色器里跑同一份算式。
//
//   which / count 非空时只蒙列出来的那几个顶点，而且两个容器原样留着（调用方自己定好长）：一个顶点挨不着别人，
//   所以"蒙一部分"与"蒙全部再挑出来"逐位相同，省下的只是没动的那几万个顶点。
void skin_vertices(const SkinSource &source, std::vector<Vec3> *positions, std::vector<Vec3> *normals,
                   const std::uint32_t *which = nullptr, std::size_t count = 0);

}
}
