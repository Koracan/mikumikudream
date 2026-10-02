// 起始姿态可行性的**量测**：从刚体的世界位姿直接量关节的两类盒，零容差，盒子的值来自资产字节。
// 两个口径（平移盒 / 角盒）分开报的字段与理由住在 core/physics_report.h 的 JointBoxSnapshot 一带。
//
// 这里**只量、不判**：越界只作为报告出现，既不失败、也不自动延长预滚。
#pragma once

#include "core/physics_report.h"

namespace mmdm {

JointBoxSnapshot joint_box_snapshot(const Scene& scene, const JointBoxBodies& bodies);

// 资产里的欧拉朝向 -> 旋转矩阵（Ry * Rx * Rz：先 Z、再 X、再 Y 作用到向量上，行主序 out[9]）。
void mmd_rotation_matrix(const Vec3& euler_rad, double out[9]);

}  // namespace mmdm
