// 只搬语义、不搬坐标系（plan §10「求值顺序」）。
// **四元数**：`(x, y, z, w)`，w 是标量，与 VMD/PMX 文件里的顺序一致（VMD 存的是 x,y,z,w）。
#pragma once

#include "core/scene.h"

#include <cmath>

namespace mmdm {

struct Quat {
    float x = 0.0f, y = 0.0f, z = 0.0f, w = 1.0f;
};

struct Mat4 {
    float m[16] = {1.0f, 0.0f, 0.0f, 0.0f,
                   0.0f, 1.0f, 0.0f, 0.0f,
                   0.0f, 0.0f, 1.0f, 0.0f,
                   0.0f, 0.0f, 0.0f, 1.0f};
};

constexpr float kPi = 3.14159265358979323846f;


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


Quat quat_from_axis_angle(const Vec3& axis, float radians);
Quat quat_mul(const Quat& a, const Quat& b);
Quat quat_conjugate(const Quat& q);
Quat quat_normalize(const Quat& q);
Quat quat_slerp(const Quat& a, const Quat& b, float t);
Vec3 quat_rotate(const Quat& q, const Vec3& v);

// saba 的局部旋转构造顺序被剥掉镜像后就是 r = Rx(x) * Ry(y) * Rz(z)（PMX 的轴限位也按这个意思分解）。
Quat quat_from_euler_xyz(const Vec3& euler);
Vec3 euler_xyz_from_quat(const Quat& q, const Vec3& hint);


Mat4 mat4_identity();
Mat4 mat4_from_quat(const Quat& q);
Mat4 mat4_from_trs(const Vec3& translation, const Quat& rotation);
Mat4 mat4_mul(const Mat4& a, const Mat4& b);
Vec3 mat4_transform_point(const Mat4& m, const Vec3& p);
Vec3 mat4_transform_direction(const Mat4& m, const Vec3& v);
Mat4 mat4_inverse_rigid(const Mat4& m);
Quat quat_from_mat4(const Mat4& m);
Vec3 mat4_rotation_axis(const Mat4& m, const Vec3& axis);  // = 用 3x3 旋转 axis

inline float mat4_at(const Mat4& m, int row, int col) { return m.m[row * 4 + col]; }

}  // namespace mmdm
