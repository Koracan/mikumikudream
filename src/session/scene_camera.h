#pragma once

#include "core/scene.h"
#include "cpu_render/renderer.h"
#include "eval/camera.h"
#include "session/editor_camera.h"

#include <string>
#include <vector>

namespace mmdm {
namespace session {

CameraParameters viewport_default_camera(FrameIndex frame);

struct SceneCamera {
    CameraParameters camera;
    bool from_track = false;
    std::string source;
};

SceneCamera scene_camera_at(const std::vector<CameraKeyframe> &keys, const std::string &source_label, FrameIndex frame);

std::string scene_camera_matrix_sha256(const CameraParameters &camera, float aspect);

//   视角附着着的时候那三格鼠标手势写的就是这台相机：它们改的是 MMD 相机自己的参数，不是"看的方式"那一台
//   的（yaw, pitch, roll）。因此没有夹取，也不会在俯仰越过四分之一圈时掉到另一条欧拉分支上。
//   平移改注视点，推拉改距离，轨道只改角度（眼绕自己的注视点转）；视场角与透视不给手势。
struct SceneCameraPan {
    CameraParameters camera;
    float world_per_pixel = 0.0f;
};
CameraParameters scene_camera_orbit(const CameraParameters &camera, float dx, float dy);
SceneCameraPan scene_camera_pan(const CameraParameters &camera, float dx, float dy, int height);
CameraParameters scene_camera_zoom(const CameraParameters &camera, int steps);

//   相机图形：眼点处张开的那一只视锥，往前只画一小截（显示用的固定长度，不是一直伸到注视点），
//   张角就是这台相机自己的视场角，于是它说的是"它在哪、朝哪边"；注视点那个圆点在注视点那一处，不在这里，
//   它是一种屏幕常数大小的图形。
constexpr float kCameraGizmoDisplayDepth = 4.5f;

struct CameraGizmoFacts {
    bool drawn = false;
    bool selected = false;
    Vec3 eye;
    Vec3 look_at;
    Vec3 corners[4];
};

CameraGizmoFacts camera_gizmo_of(const CameraParameters &camera, float aspect, bool selected);

//   相机图形画不画：它只在你看得见它的时候画，而看得见它的前提是视口那一台不是你正看着的那一台自己。
//   视口用的是编辑器相机（鼠标一拨它就启用）时你站在外面，才有"它在哪里、朝哪边"可看；视口就是场景相机
//   自己时（视角附着着它是其中一种）你在它里面，画出来的只是贴着画面边的一圈，也没有一个像素可点。
bool the_camera_gizmo_is_drawn(const EditorCamera &editor, bool view_attached);

//   世界线那一族的身份：网格与坐标轴只读显示声明那两个开关，相机图形读它自己那一份（眼点、注视点、
//   四个角与它的两档颜色）。哪一半变了，那一条线就要重画；没变就留着上一拍那一份。
std::size_t world_line_identity_of(const cpu_render::DisplayOptions &display, const CameraGizmoFacts &gizmo);

//   视锥的那八条线段：眼点到四个角，四个角围成的那一圈。画它的两处（窗口与离屏）读同一份几何。
std::vector<cpu_render::LineSegment> camera_frustum_lines(const CameraGizmoFacts &gizmo);

}
}
