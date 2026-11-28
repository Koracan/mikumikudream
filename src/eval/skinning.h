#pragma once

#include "core/model_asset.h"
#include "cpu_render/skinning.h"
#include "core/math.h"

#include <cstddef>
#include <cstdint>
#include <vector>

namespace mmdm {

//   把一条容器长到 size 那么大：容量不够的那一次才真的分配，记一笔到 grown 上。
template <typename T> void grow_to(std::vector<T> &buffer, std::size_t size, long long *grown) {
    if (buffer.capacity() < size) {
        buffer.reserve(size);
        (*grown)++;
    }
    if (buffer.size() < size)
        buffer.resize(size);
}

//   一份资产的静置网格（那一半不变的东西）：每顶点八格的位置 / 法线 / uv、每顶点一条蒙皮属性，以及形态的
//   顶点偏移表。它只由资产的顶点与形态决定，所以按资产造一次、按资产共享；每拍变的那一半不在这里。
struct SkinMesh {
    std::vector<float> rest;
    std::vector<float> attributes;
    std::vector<float> morph_hits;
    std::size_t vertex_count = 0;
    std::size_t morph_hit_count() const {
        return morph_hits.size() / static_cast<std::size_t>(cpu_render::kMorphHitFloats);
    }
};

//   把一份资产的顶点与形态读成那一条静置网格（位置 / 法线 / uv、蒙皮属性、形态偏移表）。
void build_skin_mesh(const ModelAsset &asset, SkinMesh *mesh);

//   一条蒙皮路径上的暂存：容器归调用方，所以同一份模型连蒙两拍只有第一拍要新建容器。grown 由调用方
//   在开拍时清成 0，之后每一次分配加一。
struct SkinScratch {
    std::vector<Mat4> worlds;
    std::vector<Vec3> normals_only;
    SkinMesh mesh;
    const void *mesh_vertices = nullptr;
    std::size_t mesh_count = 0;
    std::size_t mesh_morphs = 0;
    long long grown = 0;
};

//   worlds 是这一拍的骨矩阵流（每骨一行 world × inverse(bind world)）；蒙皮读的就是它。
//   only 给出时只写它列出来的那几个顶点（空表就不写一个；两个容器原样留着，长度是调用方的事）：一个顶点挨不着
//   别人，于是这与"整份蒙一遍"逐位相同，省下的只是没动的那几万个顶点。
void skin_vertices(const ModelAsset &asset, const std::vector<Mat4> &worlds, const std::vector<float> &morph_weights,
                   std::vector<Vec3> &out_positions, std::vector<Vec3> *out_normals, SkinScratch *scratch = nullptr,
                   const std::vector<std::uint32_t> *only = nullptr);

// 两次舍入不互为逆运算（single-leg-ik 实测 1.49011612e-08）。

std::vector<Mat4> bind_world_matrices(const std::vector<Vec3> &bind_origins);

}
