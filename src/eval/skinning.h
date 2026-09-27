// 顶点蒙皮（票 04）。
//
// 本票的验收只要求**骨骼世界矩阵**；顶点蒙皮先做成「可被调用、有测试」（票 07 的 ABC 要逐帧蒙皮顶点）。
//
// 语义：
//   * `worlds[i]` 是**蒙皮矩阵**，不是绝对骨骼世界矩阵：MMD/PMX 的蒙皮矩阵是
//     `骨骼世界矩阵 × bind 姿态的逆`（saba/src/Saba/Model/MMD/PMXModel.cpp:289）。bind 逆由调用方
//     （SkeletonEvaluator::skin）乘好；直接传绝对世界矩阵会把每个顶点按它的骨骼静置原点挪走
//     （票 07 t07b2 的真资产实测：hutao.pmx 静置姿态 100% 顶点被挪动、平均 12.76）。
//   * BDEF1 / BDEF2 / BDEF4 按 PMX 的原义（权重是文件里的原值；BDEF2 的第 2 个权重由 1 - w0 得到）。
//   * SDEF **按 BDEF2 语义**（票面允许：「SDEF 至少按 BDEF 语义」）。SDEF 的 C/R0/R1 补正**未实现**，
//     这是个明确的缺口，写在票 04 的 Comments 里；不假装实现了。
//   * 骨骼下标越界 / -1 的权重按单位矩阵处理（畸变输入不能崩）。
//   * 顶点形态（PMX 的 Vertex 形态）作用在**蒙皮之前**的顶点位置上（MMD 的顺序），权重来自求值器。
#pragma once

#include "core/scene.h"
#include "eval/math.h"

#include <vector>

namespace mmdm {

void skin_vertices(const ModelInstance& model, const std::vector<Mat4>& worlds,
                   const std::vector<float>& morph_weights,
                   std::vector<Vec3>& out_positions, std::vector<Vec3>* out_normals);

}  // namespace mmdm
