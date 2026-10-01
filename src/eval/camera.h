//      改投影约定（例如把 FOV 从垂直改成水平、把正交高度换个系数）**不许**影响 ① 的逐帧值。
//      结构 = interest + R*(0,0,|distance|)：**eye 是 look_at 绕 R 转出来的偏移**，不是独立的 eye 字段；
//      即「距离」在 MMD 里就是 eye 相对 look_at 的 Z 偏移量。注意 nanoem 这份 document 相机自相矛盾
//      （-45 / -51 / -57）。默认相机要看得见脸 ⇒ 眼必须在 -Z 侧 ⇒ 只有 (E)（distance 取原值、负号照传）
// **未证到（记账，不许当已验证）**：MMD 自己的相机欧拉**次序**在本仓没有可跑的判据（跑不了 MMD 渲染）。
#pragma once

#include "core/scene.h"
#include "eval/math.h"

namespace mmdm {

struct CameraParameters {
    FrameIndex frame = 0;         // 时间轴帧号（整数帧，CONTEXT.md 的「时间轴」）
    Vec3 look_at;                 // VMD 的注视点（原值，MMD 坐标与单位）
    Vec3 angle;                   // VMD 的欧拉角（弧度，原值）
    float distance = 0.0f;        // VMD 的距离（原值；真实 MMD 文件里是负数）
    float fov_degrees = 30.0f;    // VMD 的视野角（度）—— **垂直** FOV（证据见 camera.cpp 的投影段）
    bool perspective = true;      // VMD 的透视开关（true = パース有り）
    Vec3 eye;                     // 派生：eye = look_at + R(angle)*(0,0,distance)
};

Vec3 camera_eye(const Vec3& look_at, const Vec3& angle, float distance);

constexpr float kCameraNearClip = 1.25f;
constexpr float kCameraFarClip = 500.0f;
constexpr float kCameraOrthoHeightPerDistance = 25.0f / 45.0f;

struct CameraViewProjection {
    Mat4 view;         // 世界 -> 相机（行主序，平移在 3/7/11，MMD 左手系）
    Mat4 projection;   // 相机 -> 裁剪（左手系、z 从 [near,far] 映到 [0,1]，与 D3D/MMD 的 +Z 朝前一致）
};

CameraViewProjection camera_view_projection(const CameraParameters& camera, float aspect);

}  // namespace mmdm
