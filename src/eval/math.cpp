#include "eval/math.h"

namespace mmdm {

Quat quat_from_axis_angle(const Vec3& axis, float radians) {
    const Vec3 n = normalize(axis);
    const float half = radians * 0.5f;
    const float s = std::sin(half);
    return Quat{n.x * s, n.y * s, n.z * s, std::cos(half)};
}

Quat quat_mul(const Quat& a, const Quat& b) {
    return Quat{
        a.w * b.x + a.x * b.w + a.y * b.z - a.z * b.y,
        a.w * b.y - a.x * b.z + a.y * b.w + a.z * b.x,
        a.w * b.z + a.x * b.y - a.y * b.x + a.z * b.w,
        a.w * b.w - a.x * b.x - a.y * b.y - a.z * b.z,
    };
}

Quat quat_conjugate(const Quat& q) { return Quat{-q.x, -q.y, -q.z, q.w}; }

Quat quat_normalize(const Quat& q) {
    const float n = std::sqrt(q.x * q.x + q.y * q.y + q.z * q.z + q.w * q.w);
    if (n <= 0.0f) return Quat{};
    const float inv = 1.0f / n;
    return Quat{q.x * inv, q.y * inv, q.z * inv, q.w * inv};
}

Quat quat_slerp(const Quat& a, const Quat& b, float t) {
    float bx = b.x, by = b.y, bz = b.z, bw = b.w;
    float cos_theta = a.x * bx + a.y * by + a.z * bz + a.w * bw;
    if (cos_theta < 0.0f) {   // 走短弧
        cos_theta = -cos_theta;
        bx = -bx; by = -by; bz = -bz; bw = -bw;
    }
    if (cos_theta > 0.9995f) {   // 太近就线性插值再归一化，避免除零
        return quat_normalize(Quat{a.x + (bx - a.x) * t, a.y + (by - a.y) * t, a.z + (bz - a.z) * t,
                                   a.w + (bw - a.w) * t});
    }
    const float theta = std::acos(cos_theta);
    const float sin_theta = std::sin(theta);
    const float wa = std::sin((1.0f - t) * theta) / sin_theta;
    const float wb = std::sin(t * theta) / sin_theta;
    return Quat{a.x * wa + bx * wb, a.y * wa + by * wb, a.z * wa + bz * wb, a.w * wa + bw * wb};
}

Vec3 quat_rotate(const Quat& q, const Vec3& v) {
    // v' = v + 2 * cross(q.xyz, cross(q.xyz, v) + q.w * v)
    const Vec3 u{q.x, q.y, q.z};
    const Vec3 t = cross(u, v) + v * q.w;
    return v + cross(u, t) * 2.0f;
}

Quat quat_from_euler_xyz(const Vec3& euler) {
    const Quat rx = quat_from_axis_angle(Vec3{1.0f, 0.0f, 0.0f}, euler.x);
    const Quat ry = quat_from_axis_angle(Vec3{0.0f, 1.0f, 0.0f}, euler.y);
    const Quat rz = quat_from_axis_angle(Vec3{0.0f, 0.0f, 1.0f}, euler.z);
    return quat_mul(quat_mul(rx, ry), rz);
}

Vec3 euler_xyz_from_quat(const Quat& q, const Vec3& hint) {
    // R = Rx(x) * Ry(y) * Rz(z) 的矩阵元素（推导见票 04 的注释）：
    //   R[0][2] = sin(y)；R[1][2] = -sin(x)cos(y)；R[2][2] = cos(x)cos(y)
    //   R[0][1] = -cos(y)sin(z)；R[0][0] = cos(y)cos(z)
    const Mat4 m = mat4_from_quat(q);
    const float r02 = mat4_at(m, 0, 2);
    Vec3 r;
    const float sy = std::fmax(-1.0f, std::fmin(1.0f, r02));
    if (std::fabs(r02) > 0.999999f) {
        // 万向锁：y = ±90° 时 R 只依赖 (x ± z)。这里强制 z = 0，于是等价解只差 2π 的整数倍，
        // 挑离上一次（hint）最近的那一个（同 saba 的 Decompose 想干的事）。
        r.y = (r02 > 0.0f ? 1.0f : -1.0f) * (kPi * 0.5f);
        r.z = 0.0f;
        r.x = std::atan2(mat4_at(m, 2, 1), mat4_at(m, 1, 1));
        while (r.x - hint.x > kPi) r.x -= 2.0f * kPi;
        while (hint.x - r.x > kPi) r.x += 2.0f * kPi;
    } else {
        r.y = std::asin(sy);
        r.x = std::atan2(-mat4_at(m, 1, 2), mat4_at(m, 2, 2));
        r.z = std::atan2(-mat4_at(m, 0, 1), mat4_at(m, 0, 0));
    }
    return r;
}

Mat4 mat4_identity() { return Mat4{}; }

Mat4 mat4_from_quat(const Quat& q) {
    const float x = q.x, y = q.y, z = q.z, w = q.w;
    const float xx = x * x, yy = y * y, zz = z * z;
    const float xy = x * y, xz = x * z, yz = y * z;
    const float wx = w * x, wy = w * y, wz = w * z;
    Mat4 r;
    r.m[0] = 1.0f - 2.0f * (yy + zz);  r.m[1] = 2.0f * (xy - wz);       r.m[2] = 2.0f * (xz + wy);
    r.m[4] = 2.0f * (xy + wz);         r.m[5] = 1.0f - 2.0f * (xx + zz); r.m[6] = 2.0f * (yz - wx);
    r.m[8] = 2.0f * (xz - wy);         r.m[9] = 2.0f * (yz + wx);        r.m[10] = 1.0f - 2.0f * (xx + yy);
    return r;
}

Mat4 mat4_from_trs(const Vec3& translation, const Quat& rotation) {
    Mat4 r = mat4_from_quat(rotation);
    r.m[3] = translation.x;
    r.m[7] = translation.y;
    r.m[11] = translation.z;
    return r;
}

Mat4 mat4_mul(const Mat4& a, const Mat4& b) {
    Mat4 r;
    for (int row = 0; row < 4; row++) {
        for (int col = 0; col < 4; col++) {
            float sum = 0.0f;
            for (int k = 0; k < 4; k++) sum += mat4_at(a, row, k) * mat4_at(b, k, col);
            r.m[row * 4 + col] = sum;
        }
    }
    return r;
}

Vec3 mat4_transform_point(const Mat4& m, const Vec3& p) {
    return Vec3{
        mat4_at(m, 0, 0) * p.x + mat4_at(m, 0, 1) * p.y + mat4_at(m, 0, 2) * p.z + mat4_at(m, 0, 3),
        mat4_at(m, 1, 0) * p.x + mat4_at(m, 1, 1) * p.y + mat4_at(m, 1, 2) * p.z + mat4_at(m, 1, 3),
        mat4_at(m, 2, 0) * p.x + mat4_at(m, 2, 1) * p.y + mat4_at(m, 2, 2) * p.z + mat4_at(m, 2, 3),
    };
}

Vec3 mat4_transform_direction(const Mat4& m, const Vec3& v) {
    return Vec3{
        mat4_at(m, 0, 0) * v.x + mat4_at(m, 0, 1) * v.y + mat4_at(m, 0, 2) * v.z,
        mat4_at(m, 1, 0) * v.x + mat4_at(m, 1, 1) * v.y + mat4_at(m, 1, 2) * v.z,
        mat4_at(m, 2, 0) * v.x + mat4_at(m, 2, 1) * v.y + mat4_at(m, 2, 2) * v.z,
    };
}

Mat4 mat4_inverse_rigid(const Mat4& m) {
    Mat4 r;
    for (int row = 0; row < 3; row++) {
        for (int col = 0; col < 3; col++) r.m[row * 4 + col] = mat4_at(m, col, row);   // 旋转部分转置
    }
    const Vec3 t{mat4_at(m, 0, 3), mat4_at(m, 1, 3), mat4_at(m, 2, 3)};
    const Vec3 rt = mat4_transform_direction(r, t);
    r.m[3] = -rt.x;
    r.m[7] = -rt.y;
    r.m[11] = -rt.z;
    return r;
}

Quat quat_from_mat4(const Mat4& m) {
    const float trace = mat4_at(m, 0, 0) + mat4_at(m, 1, 1) + mat4_at(m, 2, 2);
    Quat q;
    if (trace > 0.0f) {
        const float s = std::sqrt(trace + 1.0f) * 2.0f;
        q.w = 0.25f * s;
        q.x = (mat4_at(m, 2, 1) - mat4_at(m, 1, 2)) / s;
        q.y = (mat4_at(m, 0, 2) - mat4_at(m, 2, 0)) / s;
        q.z = (mat4_at(m, 1, 0) - mat4_at(m, 0, 1)) / s;
    } else if (mat4_at(m, 0, 0) > mat4_at(m, 1, 1) && mat4_at(m, 0, 0) > mat4_at(m, 2, 2)) {
        const float s = std::sqrt(1.0f + mat4_at(m, 0, 0) - mat4_at(m, 1, 1) - mat4_at(m, 2, 2)) * 2.0f;
        q.w = (mat4_at(m, 2, 1) - mat4_at(m, 1, 2)) / s;
        q.x = 0.25f * s;
        q.y = (mat4_at(m, 0, 1) + mat4_at(m, 1, 0)) / s;
        q.z = (mat4_at(m, 0, 2) + mat4_at(m, 2, 0)) / s;
    } else if (mat4_at(m, 1, 1) > mat4_at(m, 2, 2)) {
        const float s = std::sqrt(1.0f + mat4_at(m, 1, 1) - mat4_at(m, 0, 0) - mat4_at(m, 2, 2)) * 2.0f;
        q.w = (mat4_at(m, 0, 2) - mat4_at(m, 2, 0)) / s;
        q.x = (mat4_at(m, 0, 1) + mat4_at(m, 1, 0)) / s;
        q.y = 0.25f * s;
        q.z = (mat4_at(m, 1, 2) + mat4_at(m, 2, 1)) / s;
    } else {
        const float s = std::sqrt(1.0f + mat4_at(m, 2, 2) - mat4_at(m, 0, 0) - mat4_at(m, 1, 1)) * 2.0f;
        q.w = (mat4_at(m, 1, 0) - mat4_at(m, 0, 1)) / s;
        q.x = (mat4_at(m, 0, 2) + mat4_at(m, 2, 0)) / s;
        q.y = (mat4_at(m, 1, 2) + mat4_at(m, 2, 1)) / s;
        q.z = 0.25f * s;
    }
    return quat_normalize(q);
}

Vec3 mat4_rotation_axis(const Mat4& m, const Vec3& axis) { return mat4_transform_direction(m, axis); }

}  // namespace mmdm
