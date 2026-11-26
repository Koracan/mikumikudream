#pragma once

#include "core/gesture_override.h"
#include "core/model_asset.h"
#include "core/persistent_key_map.h"
#include "cpu_render/renderer.h"
#include "core/camera.h"
#include "core/editor_camera.h"

#include <cstddef>
#include <iterator>
#include <string>
#include <string_view>
#include <vector>

namespace mmdm {
namespace values {

CameraParameters viewport_default_camera(FrameIndex frame);

//   Where a frame's framing came from. Two of these were read out of a file and carry its path beside the source; the
//   only judgement anyone makes on the set is whether a gesture's candidate holds the frame.
enum class SceneCameraSource { Track, Project, CameraFile, VmdKeyDefaults, Candidate, EditorCamera, kCount };

inline constexpr const char *kSceneCameraSourceNames[] = {"track",     "project",      "camera", "vmd-key-defaults",
                                                          "candidate", "editor-camera"};
static_assert(std::size(kSceneCameraSourceNames) == static_cast<std::size_t>(SceneCameraSource::kCount));

inline const char *scene_camera_source_name(SceneCameraSource source) {
    return kSceneCameraSourceNames[static_cast<std::size_t>(source)];
}

//   A source a caller hands in as text, read back into the pair it names: the source itself, and the path the two file
//   sources spell beside it.
bool scene_camera_source_from(std::string_view label, SceneCameraSource *source, std::string *path);

struct SceneCamera {
    CameraParameters camera;
    bool from_track = false;
    SceneCameraSource source = SceneCameraSource::VmdKeyDefaults;
    std::string source_path;
};

//   The framing this frame reads off the track, with the curves a candidate camera key gives put in their place: the
//   pose candidate still wins over it, and a channel the candidate does not name stays the key's own.
SceneCamera scene_camera_at(const PersistentKeyMap<CameraKeyframe> &keys, std::string_view source_label,
                            FrameIndex frame, const GestureOverrideCurve *curves = nullptr);

//   Where this frame's framing came from, as an answer spells it: the source's name, and the file's path where the
//   source was read out of one.
std::string scene_camera_source_label(const SceneCamera &camera);

std::string scene_camera_matrix_sha256(const CameraParameters &camera, float aspect);

//   视角附着着的时候那三格鼠标手势写的就是这台相机：它们改的是 MMD 相机自己的参数，不是"看的方式"那一台
//   的（yaw, pitch, roll）。轨道走的是两台相机共用的那一条旋转规则，两台都不夹取。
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

//   相机图形画不画，两个事实各说各的：那个显示开关（叠加层关着就一个像素都不画）与"视口那一台是不是你正
//   看着的那台相机自己"。视口用的是编辑器相机（鼠标一拨它就启用）时你站在外面，才有"它在哪里、朝哪边"可看；
//   视口就是场景相机自己时（视角附着着它是其中一种）你在它里面，画出来的只是贴着画面边的一圈，也没有一个
//   像素可点。
bool camera_gizmo_is_drawn(const EditorCamera &editor, bool view_attached, bool overlay);

//   视锥的那八条线段：眼点到四个角，四个角围成的那一圈。它们是叠加层里过深度的那一半（session/bone_overlay.h）。
std::vector<cpu_render::LineSegment> camera_frustum_lines(const CameraGizmoFacts &gizmo);

}
}
