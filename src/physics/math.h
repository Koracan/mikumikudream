// 物理与 h1 反推共用的引擎数学：资产里的欧拉朝向 -> 旋转矩阵。
//
// 约定的**定义只有这一处**：rotMat = Ry * Rx * Rz（先 Z、再 X、再 Y 作用到向量上，抄 saba 的
// 刚体创建）。注意 saba 的关节用的是 btMatrix3x3::setEulerZYX（X 先动），与刚体的顺序不是一回事。
//
// 为什么是共享的 header 而不是各文件一份：建世界（物理步进器）与 h1 的反推（从骨骼世界矩阵反推
// 刚体世界变换）必须用同一个函数。两份抄写一旦漂移，反推出来的刚体位姿会整体偏一个旋转，而且
// 没有任何东西会报错。header 里没有状态、也不引入链接依赖：用到的 Bullet 类型都是头文件里的 inline 类。
#pragma once

#include "core/scene.h"

#include <LinearMath/btMatrix3x3.h>
#include <LinearMath/btQuaternion.h>
#include <LinearMath/btTransform.h>
#include <LinearMath/btVector3.h>

namespace mmdm {

inline btVector3 to_bt(const Vec3& value) { return btVector3(value.x, value.y, value.z); }

// btMatrix3x3 在 2.76 只有 setRotation(btQuaternion)，所以逐轴构造四元数再转矩阵。
inline btMatrix3x3 rotation_matrix_mmd(const Vec3& euler_rad) {
    const btMatrix3x3 rx(btQuaternion(btVector3(1.0f, 0.0f, 0.0f), euler_rad.x));
    const btMatrix3x3 ry(btQuaternion(btVector3(0.0f, 1.0f, 0.0f), euler_rad.y));
    const btMatrix3x3 rz(btQuaternion(btVector3(0.0f, 0.0f, 1.0f), euler_rad.z));
    return ry * rx * rz;
}

inline btTransform mmd_transform(const Vec3& origin, const Vec3& euler_rad) {
    btTransform transform;
    transform.setBasis(rotation_matrix_mmd(euler_rad));
    transform.setOrigin(to_bt(origin));
    return transform;
}

inline btTransform translation_transform(const Vec3& origin) {
    btTransform transform;
    transform.setIdentity();
    transform.setOrigin(to_bt(origin));
    return transform;
}

}  // namespace mmdm
