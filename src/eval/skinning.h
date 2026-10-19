#pragma once

#include "core/scene.h"
#include "eval/math.h"

#include <vector>

namespace mmdm {

void skin_vertices(const ModelInstance& model, const std::vector<Mat4>& worlds,
                   const std::vector<float>& morph_weights,
                   std::vector<Vec3>& out_positions, std::vector<Vec3>* out_normals);

// 两次舍入不互为逆运算（single-leg-ik 实测 1.49011612e-08）。

std::vector<Mat4> bind_world_matrices(const std::vector<Vec3>& bind_origins);

}
