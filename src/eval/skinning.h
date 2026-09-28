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
//   * SDEF **按真实球面形变求值**（票 14 已实现）：saba 的语义，**含读入时那一步变换**
//     （C/R0/R1 -> cr0/cr1，PMXModel.cpp:396-410）+ 运行期
//     `rot = slerp(q0, q1, w1); p' = rot·(p − C) + (M0·cr0)·w0 + (M1·cr1)·w1`（同文件 :1032-1056）。
//     实现细节（含「为什么那一步不能省」与「q0/q1 从蒙皮矩阵的旋转部分取为什么与 saba 同义」）
//     写在 skinning.cpp 里。此前这条是「按 BDEF2 语义」的**已记录偏差**（票 04 的 Comments），
//     偏差量由真值量化过：sdef-skin 样机上最大 7.163e-02（票 14 的 Comment）。
//     权重不足 2 项（畸变输入）时退回单骨语义。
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
