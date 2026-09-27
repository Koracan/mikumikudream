// 求值用的小数学库（票 04）。
//
// **坐标系**：一律 MMD 左手系（ADR-0008），与 core/scene.h 里读进来的数值同一套，内部**不做**任何镜像。
// 参考实现 saba 到处用 InvZ 把 z 取反（它内部是右手系），本模块**必须剥掉那些 InvZ**，
// 只搬语义、不搬坐标系（plan §10「求值顺序」）。
//
// **矩阵布局**：行主序 `m[row * 4 + col]`，平移在第 4 列（下标 3 / 7 / 11），与 saba 的 dump
// （`--layout math`）、Blender 的 `matrix_world` 一致；D3D/MMD 的行向量布局是它的转置。
//
// **四元数**：`(x, y, z, w)`，w 是标量，与 VMD/PMX 文件里的顺序一致（VMD 存的是 x,y,z,w）。
#pragma once

#include "core/scene.h"

#include <cmath>

namespace mmdm {

struct Quat {
    float x = 0.0f, y = 0.0f, z = 0.0f, w = 1.0f;
};

// 行主序 4x4；默认单位阵。
struct Mat4 {
    float m[16] = {1.0f, 0.0f, 0.0f, 0.0f,
                   0.0f, 1.0f, 0.0f, 0.0f,
                   0.0f, 0.0f, 1.0f, 0.0f,
                   0.0f, 0.0f, 0.0f, 1.0f};
};

constexpr float kPi = 3.14159265358979323846f;

// ---- Vec3 ----

inline Vec3 vec3(float x, float y, float z) { return Vec3{x, y, z}; }
inline Vec3 operator+(const Vec3& a, const Vec3& b) { return Vec3{a.x + b.x, a.y + b.y, a.z + b.z}; }
inline Vec3 operator-(const Vec3& a, const Vec3& b) { return Vec3{a.x - b.x, a.y - b.y, a.z - b.z}; }
inline Vec3 operator*(const Vec3& a, float s) { return Vec3{a.x * s, a.y * s, a.z * s}; }
inline Vec3 operator-(const Vec3& a) { return Vec3{-a.x, -a.y, -a.z}; }
inline float dot(const Vec3& a, const Vec3& b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
inline Vec3 cross(const Vec3& a, const Vec3& b) {
    return Vec3{a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x};
}
inline float length(const Vec3& v) { return std::sqrt(dot(v, v)); }
inline Vec3 normalize(const Vec3& v) {
    const float len = length(v);
    return len > 0.0f ? v * (1.0f / len) : Vec3{0.0f, 0.0f, 0.0f};
}

// ---- 四元数 ----

Quat quat_from_axis_angle(const Vec3& axis, float radians);
Quat quat_mul(const Quat& a, const Quat& b);
Quat quat_conjugate(const Quat& q);
Quat quat_normalize(const Quat& q);
// 最短弧插值；t=0 → a，t=1 → b。a、b 必须已归一化。
Quat quat_slerp(const Quat& a, const Quat& b, float t);
Vec3 quat_rotate(const Quat& q, const Vec3& v);

// saba 的局部旋转构造顺序被剥掉镜像后就是 r = Rx(x) * Ry(y) * Rz(z)（PMX 的轴限位也按这个意思分解）。
Quat quat_from_euler_xyz(const Vec3& euler);
// hint 用于万向锁时挑「离上一次最近」的那组解（同 saba 的 Decompose 意图）。
Vec3 euler_xyz_from_quat(const Quat& q, const Vec3& hint);

// ---- Mat4 ----

Mat4 mat4_identity();
Mat4 mat4_from_quat(const Quat& q);
// 平移 * 旋转（MMD 的骨骼局部矩阵没有缩放）。
Mat4 mat4_from_trs(const Vec3& translation, const Quat& rotation);
Mat4 mat4_mul(const Mat4& a, const Mat4& b);
Vec3 mat4_transform_point(const Mat4& m, const Vec3& p);
Vec3 mat4_transform_direction(const Mat4& m, const Vec3& v);
// 刚体变换的逆（旋转转置 + 平移回代）；不做一般 4x4 求逆，避免给非刚体矩阵算错东西。
Mat4 mat4_inverse_rigid(const Mat4& m);
// 取左上 3x3 的旋转部分转成四元数。
Quat quat_from_mat4(const Mat4& m);
// 左上 3x3（用于把世界轴变换到局部）。
Vec3 mat4_rotation_axis(const Mat4& m, const Vec3& axis);  // = 用 3x3 旋转 axis

inline float mat4_at(const Mat4& m, int row, int col) { return m.m[row * 4 + col]; }

}  // namespace mmdm
