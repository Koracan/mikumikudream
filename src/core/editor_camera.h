#pragma once

#include "core/model_asset.h"
#include "core/camera.h"
#include "core/math.h"

#include <cstddef>
#include <iterator>
#include <string>
#include <string_view>

namespace mmdm {

struct EditorCamera {
    bool active = false;
    Vec3 pivot;
    float yaw = 0.0f;
    float pitch = 0.0f;
    float roll = 0.0f;
    //   MMD 的带符号距离：负 = 眼点站在注视点前方（平常那一侧），正 = 推拉已经越过注视点。
    float distance = -45.0f;
    float fov_degrees = 30.0f;
    bool perspective = true;
};

EditorCamera editor_camera_from(const CameraParameters &camera);

CameraParameters editor_camera_parameters(const EditorCamera &editor, FrameIndex frame);

struct EditorCameraStep {
    std::string gesture;
    bool ok = true;
    std::string problem;
    Vec3 pivot_before, pivot_after;
    float yaw_before = 0.0f, yaw_after = 0.0f;
    float pitch_before = 0.0f, pitch_after = 0.0f;
    float distance_before = 0.0f, distance_after = 0.0f;
    float dx = 0.0f, dy = 0.0f;
    int steps = 0;
    float world_per_pixel = 0.0f;
};

EditorCameraStep editor_camera_orbit(EditorCamera *editor, float dx, float dy);
EditorCameraStep editor_camera_pan(EditorCamera *editor, float dx, float dy, int height);
EditorCameraStep editor_camera_zoom(EditorCamera *editor, int steps);

enum class ViewPointerButton { Left, Middle, Right, kCount };
inline constexpr const char *kViewPointerButtonNames[] = {"left", "middle", "right"};
static_assert(std::size(kViewPointerButtonNames) == static_cast<std::size_t>(ViewPointerButton::kCount));

enum class ViewPointerPhase { Press, Move, Release, Wheel, kCount };
inline constexpr const char *kViewPointerPhaseNames[] = {"press", "move", "release", "wheel"};
static_assert(std::size(kViewPointerPhaseNames) == static_cast<std::size_t>(ViewPointerPhase::kCount));

enum class ViewGesture { Select, Orbit, Pan, Zoom, None };

ViewGesture view_navigation_gesture(ViewPointerButton button, bool shift, ViewPointerPhase phase);
const char *view_gesture_name(ViewGesture gesture);

//   move_view 的 --gesture 闭集就是这三个，名字全部取自 view_gesture_name。
enum class EditorCameraGesture { Orbit, Pan, Zoom };
//   这一条手势要哪几个数值参数：算子的拒绝与界面层的 op 串读的都是这一份。
struct EditorCameraGestureNumbers {
    bool dx = false;
    bool dy = false;
    bool steps = false;
};
EditorCameraGestureNumbers editor_camera_gesture_numbers(EditorCameraGesture gesture);
const char *editor_camera_gesture_name(EditorCameraGesture gesture);
bool editor_camera_gesture_from(const std::string &name, EditorCameraGesture *out);
std::string editor_camera_gesture_names_text(const std::string &separator);
const char *view_pointer_button_name(ViewPointerButton button);
bool view_pointer_button_from(std::string_view text, ViewPointerButton *out);
const char *view_pointer_phase_name(ViewPointerPhase phase);
bool view_pointer_phase_from(std::string_view text, ViewPointerPhase *out);
bool view_gesture_is_navigation(ViewGesture gesture);

struct ViewNavigationEvent {
    ViewPointerPhase phase = ViewPointerPhase::Press;
    ViewPointerButton button = ViewPointerButton::Middle;
    bool shift = false;
    //   拾取那一路读它：Ctrl + 左键是加选（导航不看这一格）。
    bool ctrl = false;
    float x = 0.0f, y = 0.0f;
    int steps = 0;
    //   指针现场随调用进来：上一个像素与"这条拖拽已经按下了没有"由窗口说，会话不留一格。
    float last_x = 0.0f, last_y = 0.0f;
    bool dragged = false;
};

}
