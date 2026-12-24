module;

#include <string>

export module mmdm.camera;

import mmdm.math;
import mmdm.types;

// nanoem 的 document 相机自相矛盾。

export namespace mmdm {

struct CameraParameters {
    FrameIndex frame = 0;
    Vec3 look_at;
    Quat rotation{0.0f, 0.0f, 0.0f, 1.0f};
    float distance = 0.0f;
    float fov_degrees = 30.0f;
    bool perspective = true;
    Vec3 eye;
};

Vec3 camera_eye(const Vec3 &look_at, const Quat &rotation, float distance);

constexpr float kCameraNearClip = 1.25f;
constexpr float kCameraFarClip = 500.0f;
constexpr float kCameraOrthoHeightPerDistance = 25.0f / 45.0f;

struct CameraViewProjection {
    Mat4 view;
    Mat4 projection;
};

CameraViewProjection camera_view_projection(const CameraParameters &camera, float aspect);

//  世界里的一个点 -> 视口像素（左上角原点）。投影只有这一处；拾取与手柄读的是同一个映射。
bool project_world_to_pixel(const Mat4 &view, const Mat4 &projection, int width, int height, const Vec3 &point,
                            Vec2 *out, std::string *error);

//  这个点所在的那个深度上，一个视口像素在世界里有多长：尺寸按像素给的东西（标记、手柄）都读这一处
//  把它换成世界长度，于是离相机远近不改变它画出来有多大。
bool world_per_pixel_at(const Mat4 &view, const Mat4 &projection, int height, const Vec3 &point, float *out,
                        std::string *error);

}

export namespace mmdm {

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
