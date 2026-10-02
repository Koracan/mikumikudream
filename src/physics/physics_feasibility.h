// 起始姿态可行性：**从刚体的世界位姿直接量**关节的两类盒，零容差，盒子来自资产字节。
//
// 为什么从刚体量而不是从骨反推：产物只把模式 1 刚体的位置写回骨、模式 2 只写旋转
//（见 bullet_physics_stepper.cpp 的 end_frame），所以「两体的相对平移」在含模式 2 的关节上
// 在产物里根本没有定义（拿真实刚体位姿比，重建误差可达 3.2 单位）。世界里的刚体位姿是引擎
// 真正执行约束的那份状态，所以快照从它量。
//
// 两类**分开报**（口径不同，合成一个数会让一类被另一类遮住）：
//   * 平移盒：两体都跟随骨（模式 0/1）的关节 —— 相对平移落在 A 的关节系里的 lo..hi 内；
//   * 角盒：含「物理演算＋骨位置对齐」（模式 2）的关节 —— 相对旋转的 XYZ 欧拉角落在 lo..hi 内。
// 角口径对第一类会给出大量假阳性（见 tests/test_73_mode2_angular_guard.py 的文件头），
// 平移口径对第二类没有定义，所以两者判的不是同一批关节。
//
// 这里**只量、不判**：越界只作为报告出现，既不失败、也不自动延长预滚。
#pragma once

#include "core/scene.h"

#include <string>
#include <vector>

namespace mmdm {

// 刚体在这一刻的世界位姿。present = false 表示这颗刚体没有建起来（形状非法被跳过）。
struct JointBoxBody {
    bool present = false;
    Vec3 position;
    Vec4 rotation;
};

// [model][rigid_body_index]
using JointBoxBodies = std::vector<std::vector<JointBoxBody>>;

struct JointBoxFamily {
    int judged = 0;              // 真的量到的关节数
    int violating = 0;           // 越界的关节数（零容差：excess > 0 就算）
    double worst_excess = 0.0;   // 最大越界量（平移：MMD 单位；角：弧度）
    std::string worst_joint;
    int worst_axis = -1;         // 0/1/2 = x/y/z，-1 = 没有越界
};

struct JointBoxSnapshot {
    JointBoxFamily translation;
    JointBoxFamily angular;
};

JointBoxSnapshot joint_box_snapshot(const Scene& scene, const JointBoxBodies& bodies);

// 资产里的欧拉朝向 -> 旋转矩阵（Ry * Rx * Rz：先 Z、再 X、再 Y 作用到向量上，行主序 out[9]）。
void mmd_rotation_matrix(const Vec3& euler_rad, double out[9]);

}  // namespace mmdm
