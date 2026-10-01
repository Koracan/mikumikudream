#include "eval/camera.h"

#include <cmath>

namespace mmdm {

Vec3 camera_eye(const Vec3& look_at, const Vec3& angle, float distance) {
    const Quat rotation = quat_from_euler_xyz(angle);
    return look_at + quat_rotate(rotation, Vec3{0.0f, 0.0f, distance});
}

static Mat4 perspective_matrix(float fov_degrees, float aspect) {
    float fov = fov_degrees;
    if (!(fov > 0.1f)) fov = 0.1f;
    if (fov > 179.0f) fov = 179.0f;
    if (!(aspect > 0.0f)) aspect = 1.0f;

    const float f = 1.0f / std::tan(fov * kPi / 360.0f);   // 半角，度 -> 弧度
    const float near_z = kCameraNearClip;
    const float far_z = kCameraFarClip;

    Mat4 m;                       // 默认单位阵
    m.m[0] = f / aspect;
    m.m[5] = f;
    m.m[10] = far_z / (far_z - near_z);
    m.m[11] = -(near_z * far_z) / (far_z - near_z);
    m.m[14] = 1.0f;               // w' = z（左手系）
    m.m[15] = 0.0f;
    return m;
}

static Mat4 orthographic_matrix(float distance, float aspect) {
    if (!(aspect > 0.0f)) aspect = 1.0f;
    float height = kCameraOrthoHeightPerDistance * std::fabs(distance);
    // |distance| = 0（或极小）时正交视野退化成一条线：夹到一个极小但非零的高度，避免除零出 inf/nan。
    if (!(height > 1e-6f)) height = 1e-6f;
    const float width = height * aspect;
    const float near_z = kCameraNearClip;
    const float far_z = kCameraFarClip;

    Mat4 m;                       // 默认单位阵
    m.m[0] = 2.0f / width;
    m.m[5] = 2.0f / height;
    m.m[10] = 1.0f / (far_z - near_z);
    m.m[11] = -near_z / (far_z - near_z);
    m.m[14] = 0.0f;               // 平行投影 w' = 1
    m.m[15] = 1.0f;
    return m;
}

CameraViewProjection camera_view_projection(const CameraParameters& camera, float aspect) {
    CameraViewProjection out;
    const Mat4 world = mat4_from_trs(camera.eye, quat_from_euler_xyz(camera.angle));
    out.view = mat4_inverse_rigid(world);   // 刚体逆：旋转转置 + 平移回代，不做一般 4x4 求逆
    out.projection = camera.perspective ? perspective_matrix(camera.fov_degrees, aspect)
                                        : orthographic_matrix(camera.distance, aspect);
    return out;
}

}  // namespace mmdm
