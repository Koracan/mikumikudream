module;

#include <cmath>

module mmdm.camera;

import mmdm.math;
import mmdm.types;

namespace mmdm {

//   竖拖右乘、横拖左乘：横拖绕世界上方向，竖拖绕相机自己的右轴（相机空间里的 x 轴）。两台相机读的都是这一条，
//   越过顶上之后也照同一个方向继续转。共享的欧拉合成是 Rx·Ry·Rz，表达不了这件事。
Quat view_orbited(const Quat &orientation, float dx, float dy) {
    const Quat about_up = quat_from_axis_angle(Vec3{0.0f, 1.0f, 0.0f}, dx * kViewOrbitRadiansPerPixel);
    const Quat about_right = quat_from_axis_angle(Vec3{1.0f, 0.0f, 0.0f}, dy * kViewOrbitRadiansPerPixel);
    return quat_mul(quat_mul(about_up, orientation), about_right);
}

//   编辑器相机存的那三个角合出朝向：Ry(yaw)·Rx(pitch)·Rz(roll)。
Quat view_orientation(float yaw, float pitch, float roll) {
    const Quat about_up = quat_from_axis_angle(Vec3{0.0f, 1.0f, 0.0f}, yaw);
    const Quat about_right = quat_from_axis_angle(Vec3{1.0f, 0.0f, 0.0f}, pitch);
    const Quat about_forward = quat_from_axis_angle(Vec3{0.0f, 0.0f, 1.0f}, roll);
    return quat_mul(quat_mul(about_up, about_right), about_forward);
}

//   上面那条合成的逆：把一份朝向拆回 (yaw, pitch, roll)，好让一台相机原样接住另一台的取景（第一下轨道不许跳）。
//   矩阵元素的下标是 m[row][col]。
void view_angles_of(const Quat &orientation, float *yaw, float *pitch, float *roll) {
    const Mat4 m = mat4_from_quat(orientation);
    const float sp = std::fmax(-1.0f, std::fmin(1.0f, -mat4_at(m, 1, 2)));
    *pitch = std::asin(sp);
    if (std::fabs(sp) < 0.999999f) {
        *yaw = std::atan2(mat4_at(m, 0, 2), mat4_at(m, 2, 2));
        *roll = std::atan2(mat4_at(m, 1, 0), mat4_at(m, 1, 1));
        return;
    }
    //   正上/正下：yaw 与 roll 退化成同一个自由度，把 roll 定在 0 上由 yaw 一条说清。
    *yaw = std::atan2(-mat4_at(m, 2, 0), mat4_at(m, 2, 1) * (sp < 0.0f ? -1.0f : 1.0f));
    *roll = 0.0f;
}

float view_distance_dollied(float distance, int steps) {
    if (steps == 0)
        return distance;
    const float next = distance + static_cast<float>(steps) * kViewDollyStepPerNotch;
    if (std::fabs(next) >= kViewDistanceGuard)
        return next;
    return steps > 0 ? kViewDistanceGuard : -kViewDistanceGuard;
}

}
