#pragma once

#include "eval/math.h"

namespace mmdm {
namespace session {

constexpr float kViewOrbitRadiansPerPixel = 0.01f;
//   轮子一格走的固定长度（MMD 单位）。距离带符号，所以它穿过注视点：越过之后眼点站在注视点前方，画面看着另一侧。
constexpr float kViewDollyStepPerNotch = 5.0f;
//   |distance| 只有一个下界，它是一条数学护栏，不是观感边界：距离为 0 时推拉的每像素尺度变成 0，眼点也正好
//   坐在枢轴上。落进这条带子里的那一步落到行进的那一侧，于是推拉跨过枢轴，不停在枢轴上，也不弹回来。
constexpr float kViewDistanceGuard = 1e-3f;

Quat view_orientation(float yaw, float pitch, float roll);
void view_angles_of(const Quat &orientation, float *yaw, float *pitch, float *roll);
Quat view_orbited(const Quat &orientation, float dx, float dy);
float view_distance_dollied(float distance, int steps);

}
}
