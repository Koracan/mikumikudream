//   * 顶点形态（PMX 的 Vertex 形态）作用在**蒙皮之前**的顶点位置上（MMD 的顺序），权重来自求值器。
#pragma once

#include "core/scene.h"
#include "eval/math.h"

#include <vector>

namespace mmdm {

void skin_vertices(const ModelInstance& model, const std::vector<Mat4>& worlds,
                   const std::vector<float>& morph_weights,
                   std::vector<Vec3>& out_positions, std::vector<Vec3>* out_normals);

// 为什么需要它：仓库里原本有**两条**算 rest/bind 世界矩阵的路，它们在样例上「碰巧」同意：
//      第二步 `parent_t + 局部偏移` 再舍入一次；两次舍入不互为逆运算。
//     舍入边界上，输出整整跳 1 ulp（ulp(0.2) = 1.49011612e-08）。
// 「跑完之后当场读到的 origin」），于是两者剩下的唯一差别只可能是**数据**被改写 —— 那正是
std::vector<Mat4> bind_world_matrices(const std::vector<Vec3>& bind_origins);

}  // namespace mmdm
