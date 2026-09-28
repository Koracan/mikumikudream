#include "eval/camera.h"

#include <cmath>

namespace mmdm {

// (E)：eye = look_at + R(angle) * (0, 0, distance)。
// 用骨骼那套 quat_from_euler_xyz（= Rx*Ry*Rz，math.cpp:55-60），语义与证据见 camera.h 的文件头。
Vec3 camera_eye(const Vec3& look_at, const Vec3& angle, float distance) {
    const Quat rotation = quat_from_euler_xyz(angle);
    return look_at + quat_rotate(rotation, Vec3{0.0f, 0.0f, distance});
}

// 左手系透视（z 朝前 = 相机看向 +Z，与 MMD 一致）：z∈[near,far] -> [0,1]（D3D 约定，Qt RHI 按此构造投影）。
//   x' = (f/aspect) * x ;  y' = f * y ;  z' = far/(far-near) * z - near*far/(far-near) ;  w' = z
// f = 1/tan(fov/2)：**垂直** FOV —— mmd_tools core/camera.py::convertToMMDCamera 显式设
// cameraObj.data.sensor_fit = 'VERTICAL'（"镜头角/视野角"按垂直方向量），所以 x 方向才除 aspect。
static Mat4 perspective_matrix(float fov_degrees, float aspect) {
    // fov 越界（<=0 或 >=180）会让 tan 爆掉/没有意义：夹到 (0.1°, 179°) 之间，宁可给一个能用的矩阵。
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

// 平行投影（MMD 的「パースなし」）：垂直视野高度 = kCameraOrthoHeightPerDistance * |distance|，
// 水平 = 垂直 * aspect；z∈[near,far] -> [0,1]。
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

// ②。**只读 camera**：不写回任何字段，也不碰语义层（改了这里的投影约定，CameraParameters 的逐帧值
// 必须逐位不变 —— tests/test_04c_camera.py 的 test_projection_convention_does_not_leak_into_semantics 钉这一条）。
CameraViewProjection camera_view_projection(const CameraParameters& camera, float aspect) {
    CameraViewProjection out;
    // 世界矩阵 W = T(eye) * R(angle)：eye 与 R 都来自语义层（eye 是采样器按 (E) 算好的）。
    const Mat4 world = mat4_from_trs(camera.eye, quat_from_euler_xyz(camera.angle));
    out.view = mat4_inverse_rigid(world);   // 刚体逆：旋转转置 + 平移回代，不做一般 4x4 求逆
    out.projection = camera.perspective ? perspective_matrix(camera.fov_degrees, aspect)
                                        : orthographic_matrix(camera.distance, aspect);
    return out;
}

}  // namespace mmdm
