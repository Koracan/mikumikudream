#pragma once

#include "core/scene.h"
#include "eval/math.h"

#include <cstddef>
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

//   一条蒙皮路径上的暂存：容器归调用方，所以同一份模型连蒙两拍只有第一拍要新建容器。grown 由调用方
//   在开拍时清成 0，之后每一次分配加一。
struct SkinScratch {
    std::vector<std::size_t> vertex_start;
    std::vector<std::size_t> vertex_cursor;
    std::vector<Vec3> vertex_offsets;
    std::vector<Mat4> worlds;
    long long grown = 0;
};

void skin_vertices(const ModelInstance &model, const std::vector<Mat4> &worlds, const std::vector<float> &morph_weights,
                   std::vector<Vec3> &out_positions, std::vector<Vec3> *out_normals, SkinScratch *scratch = nullptr);

// 两次舍入不互为逆运算（single-leg-ik 实测 1.49011612e-08）。

std::vector<Mat4> bind_world_matrices(const std::vector<Vec3> &bind_origins);

}
