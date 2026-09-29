// 顶点蒙皮（票 04）。
//
// 本票的验收只要求**骨骼世界矩阵**；顶点蒙皮先做成「可被调用、有测试」（票 07 的 ABC 要逐帧蒙皮顶点）。
//
// 语义：
//   * `worlds[i]` 是**蒙皮矩阵**，不是绝对骨骼世界矩阵：MMD/PMX 的蒙皮矩阵是
//     `骨骼世界矩阵 × bind 姿态的逆`（saba/src/Saba/Model/MMD/PMXModel.cpp:289）。bind 逆由调用方
//     （SkeletonEvaluator::skin）乘好；直接传绝对世界矩阵会把每个顶点按它的骨骼静置原点挪走
//     （票 07 t07b2 的真资产实测：那份第三方模型见证 静置姿态 （数字按政策移除）% 顶点被挪动、平均 12.76）。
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

// bind（静置）姿态的骨骼世界矩阵 —— **本仓库里的唯一实现**（票 21）。
//
// 为什么需要它：仓库里原本有**两条**算 rest/bind 世界矩阵的路，它们在样例上「碰巧」同意：
//   ① `SkeletonEvaluator::skin()` 的 bind 快照：`bind_world[i] = T(Bone::origin_i)` ——
//      PMX 的 `Bone::origin` 就是**模型空间的绝对**坐标，读它不做任何算术；
//   ② `eval_probe` 的 `rest_world_matrices()`：`mat4_mul(parent_world, T(origin_i - origin_parent))`
//      —— 沿骨链**累加**局部偏移。两条在实数上恒等，在 float32 里不恒等：
//      第一步 `origin_i - origin_parent` 就**舍入**（Sterbenz 只在两者量级相近时精确），
//      第二步 `parent_t + 局部偏移` 再舍入一次；两次舍入不互为逆运算。
//
// 票 21 的实测（`assets/fixtures/single-leg-ik.pmx`，float32 逐位模拟这两个表达式；两份 origin
// 都直接来自 PMX 文件，不是被测二进制的输出）：
//   * 骨链 全ての親(0) → 左足(1) → ひざ(2) → 左足首(3)；
//   * `左足首.origin.y = 0.0799999982f`；局部偏移 = fl(0.08f - 0.42f) = -0.339999974f（**已舍入**），
//     fl(0.419999987f + (-0.339999974f)) = 0.0800000131f ⇒ 与绝对 origin 差 **1.49011612e-08**；
//   * 蒙皮顶点层面这就是自检里那条 `max|delta|=1.49011612e-08 worst_vertex=1`：
//     vertex 1 = BDEF2(ひざ 0.75 / 左足首 0.25)，bind 平移差乘 0.25 后落到它自己 y=0.2 的 float32
//     舍入边界上，输出整整跳 1 ulp（ulp(0.2) = 1.49011612e-08）。
// 收敛之后 `skin()` 与 `eval_probe` 都调用**这一个**函数（数据各给各的：前者给 bind 快照，后者给
// 「跑完之后当场读到的 origin」），于是两者剩下的唯一差别只可能是**数据**被改写 —— 那正是
// `eval_probe` 那条自检要钉的东西（`--corrupt_rest` 反证仍然把它打红）。
//
// ★ 不要再在任何地方加「沿骨链累加」的第二条实现 ★：票 14 的硬要求是视口几何只来自求值器自己的
// CPU 蒙皮（**仓库里只能有一套蒙皮实现**），而 bind 世界矩阵是蒙皮矩阵的输入
// （`skin()` = `BonePose::world × inverse(bind_world)`）。多一条路径 = 多一套「静置姿态」的定义。
std::vector<Mat4> bind_world_matrices(const std::vector<Vec3>& bind_origins);

}  // namespace mmdm
