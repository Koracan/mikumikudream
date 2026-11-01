#pragma once

#include "core/scene.h"
#include "eval/camera.h"
#include "eval/math.h"

#include <string>

namespace mmdm {
namespace session {

constexpr float kEditorCameraOrbitRadiansPerPixel = 0.01f;
constexpr float kEditorCameraPitchLimit = 1.5f;
constexpr float kEditorCameraMinDistance = 5.0f;
constexpr float kEditorCameraMaxDistance = 400.0f;
constexpr float kEditorCameraZoomStepRatio = 1.2f;

struct EditorCamera {
    bool active = false;
    Vec3 pivot;
    float yaw = 0.0f;
    float pitch = 0.0f;
    float roll = 0.0f;
    float distance = 45.0f;
    float fov_degrees = 30.0f;
    bool perspective = true;
};

EditorCamera editor_camera_from(const CameraParameters &camera);

CameraParameters editor_camera_parameters(const EditorCamera &editor, FrameIndex frame);

enum class EditorCameraClamp { None, Pitch, DistanceNear, DistanceFar };
const char *editor_camera_clamp_name(EditorCameraClamp clamp);

struct EditorCameraStep {
    std::string gesture;
    bool ok = true;
    std::string problem;
    bool clamped = false;
    EditorCameraClamp clamp = EditorCameraClamp::None;
    std::string clamp_text;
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

enum class ViewPointerButton { Left, Middle, Right, Other };
enum class ViewPointerPhase { Press, Drag, Release, Wheel };
enum class ViewGesture { Select, Orbit, Pan, Zoom, None };

ViewGesture view_navigation_gesture(ViewPointerButton button, bool shift, ViewPointerPhase phase);
const char *view_gesture_name(ViewGesture gesture);

//   move_camera 的 --gesture 闭集就是这四个；三个名字取自 view_gesture_name，只有 align 是新的词。
enum class EditorCameraGesture { Orbit, Pan, Zoom, Align };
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
const char *view_pointer_phase_name(ViewPointerPhase phase);
bool view_gesture_is_navigation(ViewGesture gesture);

struct ViewNavigationEvent {
    ViewPointerPhase phase = ViewPointerPhase::Press;
    ViewPointerButton button = ViewPointerButton::Middle;
    bool shift = false;
    //   拾取那一路读它：Ctrl + 左键是加选（导航不看这一格）。
    bool ctrl = false;
    float x = 0.0f, y = 0.0f;
    int steps = 0;
};

}
}
