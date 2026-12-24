// nanoem 的 document 相机自相矛盾。

#pragma once

import mmdm.types;
import mmdm.math;
import mmdm.model;

#include <string>

namespace mmdm {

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
