//   因为"轨道"这三个量就是鼠标那三件事的**坐标**（orbit 改两个角、zoom 改距离、pan 改 pivot）；
#pragma once

#include "core/scene.h"    // Vec3
#include "eval/camera.h"   // CameraParameters / camera_eye / kCameraOrthoHeightPerDistance
#include "eval/math.h"     // quat_from_euler_xyz / quat_rotate

#include <string>

namespace mmdm {
namespace gui {


constexpr float kEditorCameraOrbitRadiansPerPixel = 0.01f;
// 俯仰的上下限（弧度）：到界就停住并**点名** —— 不许翻过去（翻转会让"上"变成"下"，用户会迷路）。
constexpr float kEditorCameraPitchLimit = 1.5f;   // ≈ 85.94°
constexpr float kEditorCameraMinDistance = 5.0f;
constexpr float kEditorCameraMaxDistance = 400.0f;
constexpr float kEditorCameraZoomStepRatio = 1.2f;


struct EditorCamera {
    bool active = false;
    Vec3 pivot;                    // 轨道中心（世界；对齐会话相机时 = 会话相机的 look_at）
    float yaw = 0.0f;              // 偏航（弧度）-> CameraParameters::angle.y
    float pitch = 0.0f;            // 俯仰（弧度）-> CameraParameters::angle.x
    float distance = 45.0f;        // 到 pivot 的距离（**正数**，MMD 单位）-> distance = -它
    float fov_degrees = 30.0f;     // 视野角（跟随会话相机播种；导航不改它）
    bool perspective = true;       // 透视开关（同上）
};

EditorCamera editor_camera_from(const CameraParameters &camera);

CameraParameters editor_camera_parameters(const EditorCamera &editor, FrameIndex frame);


enum class EditorCameraClamp { None, Pitch, DistanceNear, DistanceFar };
const char *editor_camera_clamp_name(EditorCameraClamp clamp);

struct EditorCameraStep {
    std::string gesture;               // "orbit" / "pan" / "zoom"
    bool ok = true;
    std::string problem;               // 非空 = 这一步算不出来（点名；例如 pan 没有像素）
    bool clamped = false;              // 到界了（夹取 + 点名；**不许**静默夹取）
    EditorCameraClamp clamp = EditorCameraClamp::None;
    std::string clamp_text;            // 到界的人话（非空 = 真的到界了）
    Vec3 pivot_before, pivot_after;
    float yaw_before = 0.0f, yaw_after = 0.0f;
    float pitch_before = 0.0f, pitch_after = 0.0f;
    float distance_before = 0.0f, distance_after = 0.0f;
    float dx = 0.0f, dy = 0.0f;        // 喂进来的像素位移（zoom 时是 0）
    int steps = 0;                     // 喂进来的滚轮格数（orbit/pan 时是 0）
    float world_per_pixel = 0.0f;      // pan 的比例（诊断：位移的世界单位可以核对）
};

EditorCameraStep editor_camera_orbit(EditorCamera *editor, float dx, float dy);
EditorCameraStep editor_camera_pan(EditorCamera *editor, float dx, float dy, int height);
EditorCameraStep editor_camera_zoom(EditorCamera *editor, int steps);

// 为什么"哪个键"这件事要有名字：反证 B 打的就是它（把中键接到左键那条路上 ⇒ 导航判据红）。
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
    float x = 0.0f, y = 0.0f;      // 控件局部像素（左上角原点、y 向下；与拾取同一套）
    int steps = 0;                 // Wheel：滚了几格（正 = 上滚 = 推近）
};

}  // namespace gui
}  // namespace mmdm
