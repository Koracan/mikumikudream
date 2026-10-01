// ★★ 票 10（.scratch/gui-wiring）：**编辑器相机** —— "看的方式" ★★
//
// 用户报的是"预览窗口一点都动不了"：会话相机（动作里的相机轨 / 默认相机，票 34）只能**读**，
// 没有任何人能用鼠标改它。本文件加上第二台——不，加上**另一条来源**：编辑器相机。
//
// 四条纪律（本文件是它们的唯一落点）：
//
//   ① **下标与 Blender 一致**（票面）：中键拖 = 轨道旋转（orbit）、Shift + 中键 = 平移（pan）、
//      滚轮 = 推拉（zoom）、**左键仍然是选中 / 操作器**（不是导航）。这张真值表**只有一份**，
//      就是下面的 view_navigation_gesture()；控件（gui/viewport.cpp）与命令面（gui/app_session.cpp）
//      都问它 —— 谁都不许再写一份"哪个键是什么手势"。
//
//   ② **它只是"看的方式"**：不是编辑数据 ⇒ 不进撤销栈、不进工程文件、不跨会话 —— 唯一落点 = 本文件的
//      EditorCamera 与 gui/timeline.h 的 editor_camera()；本文件一个字都不碰 Scene / Motion。
//
//   ③ **它产出的是一台 MMD 语义相机**（eval/camera.h 的 CameraParameters）——**同一个类型**，
//      于是下游（矩阵 camera_view_projection / 像素->射线 viewport_pixel_ray / 投影
//      project_world_to_pixel / 指纹 session_camera_matrix_sha256）根本不认识"编辑器相机"这三个字：
//      "装配用的与拾取用的是同一台"在**结构上**成立（票 10 的头号判据），而不是靠两处对齐。
//
//   ④ **到界要开口**：pitch 与 distance 都有界，到界时**夹取 + 点名**（EditorCameraStep::clamped /
//      clamp / clamp_text）—— 不许静默夹取（票面第 5 条的失败路径）。这不是"两套语义"：
//      夹取是行为，点名的文本是**同一件事**的字据。
//
// ---- 与 MMD 语义的换算（唯一一处；(E) 式在 eval/camera.h 的文件头）----
//
//     look_at  = pivot                     （轨道中心 = 会话相机的注视点）
//     angle    = (pitch, yaw, 0)           （Rx*Ry*Rz 那一套：pitch = angle.x，yaw = angle.y）
//     distance = -distance                 （MMD 的 distance 是**负数**：eye = look_at + R*(0,0,distance)）
//     eye      = camera_eye(...)           （(E) 的唯一实现；这里不另算一遍）
//
//   于是"第一下不跳变"是结构性的：第一次导航之前的种子就是会话相机（editor_camera_from()），
//   而"对齐会话相机"（align）就是把种子**重新播种**成会话相机此刻那一帧的值 + 交出控制权（active=false）。
//
// ---- 为什么 pivot/yaw/pitch/distance 而不是直接存矩阵 ----
//
//   因为"轨道"这三个量就是鼠标那三件事的**坐标**（orbit 改两个角、zoom 改距离、pan 改 pivot）；
//   存矩阵要把鼠标位移反解成矩阵元素，那是白写的数学。矩阵仍然只有一个来源（camera_view_projection）。
#pragma once

#include "core/scene.h"    // Vec3
#include "eval/camera.h"   // CameraParameters / camera_eye / kCameraOrthoHeightPerDistance
#include "eval/math.h"     // quat_from_euler_xyz / quat_rotate

#include <string>

namespace mmdm {
namespace gui {

// ============================ 常量（**声明**在这里：文档 / 探针的 [NAV] 行 / 判据都读它）============================

// 轨道：一个像素 = 多少弧度（Blender 的手感量级；**声明**出来，不藏在实现里）。
constexpr float kEditorCameraOrbitRadiansPerPixel = 0.01f;
// 俯仰的上下限（弧度）：到界就停住并**点名** —— 不许翻过去（翻转会让"上"变成"下"，用户会迷路）。
constexpr float kEditorCameraPitchLimit = 1.5f;   // ≈ 85.94°
// 推拉的上下限（MMD 单位，**正数**：它是"到 pivot 的距离"）。下限 > 0 ⇒ 不翻转、不穿过 pivot；
// 上限 < kCameraFarClip(500) ⇒ 不会推到远裁剪面后面去。
constexpr float kEditorCameraMinDistance = 5.0f;
constexpr float kEditorCameraMaxDistance = 400.0f;
// 滚轮一格的距离比例（1.2 = 每格 ±20%；与 Blender 的 wheel 步长同一量级）。
constexpr float kEditorCameraZoomStepRatio = 1.2f;

// ============================ 状态（"看的方式"）============================

// 编辑器相机的状态。**active=false = 会话相机在赢**（默认；没导航过就是它）。
// 它不是编辑数据：没有序列化、没有摘要、没有撤销——谁要把它写进工程文件就是缺陷（票面第 3 条）。
struct EditorCamera {
    bool active = false;
    Vec3 pivot;                    // 轨道中心（世界；对齐会话相机时 = 会话相机的 look_at）
    float yaw = 0.0f;              // 偏航（弧度）-> CameraParameters::angle.y
    float pitch = 0.0f;            // 俯仰（弧度）-> CameraParameters::angle.x
    float distance = 45.0f;        // 到 pivot 的距离（**正数**，MMD 单位）-> distance = -它
    float fov_degrees = 30.0f;     // 视野角（跟随会话相机播种；导航不改它）
    bool perspective = true;       // 透视开关（同上）
};

// 从一台 MMD 语义相机**播种**（第一次导航不跳变；"对齐会话相机"也是它）。
// 播种**不夹取**：它逐字等于那台相机（distance = -camera.distance，哪怕为 0 / 为负 —— 那是
// "会话相机就是这样"，不是编辑器相机该改的事）。夹取只发生在下面三个手势里。
EditorCamera editor_camera_from(const CameraParameters &camera);

// 编辑器相机 -> 一台 MMD 语义相机（**同一个类型**：下游分不出这两台，见文件头第 ③ 条）。
CameraParameters editor_camera_parameters(const EditorCamera &editor, FrameIndex frame);

// ============================ 三个手势（唯一实现）============================

// 到界的那一种（clamped=true 时非空；名字进日志与判据）。
enum class EditorCameraClamp { None, Pitch, DistanceNear, DistanceFar };
const char *editor_camera_clamp_name(EditorCameraClamp clamp);

// 一步的账（每一格都是**实测**的前后值；探针原样打在 [NAV] 行上）。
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

// 轨道旋转：yaw += dx*k，pitch -= dy*k（拖右 = 画面跟着往右转、拖上 = 眼位抬高往下看），
// pitch 夹在 ±kEditorCameraPitchLimit（到界 => clamped + 点名）。
EditorCameraStep editor_camera_orbit(EditorCamera *editor, float dx, float dy);
// 平移：pivot 沿相机自己的 right / up 走，比例 = 一个像素在世界里有多长（**与像素空间同一条换算**）：
//     透视： s = 2*tan(fov/2)*|distance| / height
//     正交： s = kCameraOrthoHeightPerDistance*|distance| / height
// 方向（与 Blender 一致，也写在文档里）：拖右 dx>0 => 画面往右走（相机往左走）；
// 拖下 dy>0 => 画面往下走（相机往上走）。判据就是"Kabsch 不参与"的那一条：投影出来的像素位移 == (dx, dy)。
// height <= 0（零尺寸视口）=> ok=false + 点名（没有像素就没有"一个像素有多长"）。
EditorCameraStep editor_camera_pan(EditorCamera *editor, float dx, float dy, int height);
// 推拉：distance /= kEditorCameraZoomStepRatio^steps（steps>0 = 滚轮往上 = **推近**），
// 夹在 [kEditorCameraMinDistance, kEditorCameraMaxDistance]（到界 => clamped + 点名）。
EditorCameraStep editor_camera_zoom(EditorCamera *editor, int steps);

// ============================ 鼠标事件的**唯一解释处** ============================
//
// 真值表（与 Blender 一致；票面第 2 条）：
//
//     中键拖          -> Orbit
//     Shift + 中键拖  -> Pan
//     滚轮            -> Zoom
//     左键            -> Select（**不是导航**：照旧走拾取 / 操作器那三条老入口，票 16 的路不动）
//     右键 / 别的     -> None（今天没有上下文菜单；如实说"谁也不吃"，不假装是导航）
//
// 为什么"哪个键"这件事要有名字：反证 B 打的就是它（把中键接到左键那条路上 ⇒ 导航判据红）。
enum class ViewPointerButton { Left, Middle, Right, Other };
enum class ViewPointerPhase { Press, Drag, Release, Wheel };
enum class ViewGesture { Select, Orbit, Pan, Zoom, None };

ViewGesture view_navigation_gesture(ViewPointerButton button, bool shift, ViewPointerPhase phase);
const char *view_gesture_name(ViewGesture gesture);
const char *view_pointer_button_name(ViewPointerButton button);
const char *view_pointer_phase_name(ViewPointerPhase phase);
// 这个手势吃不吃这一次鼠标事件（Orbit / Pan / Zoom = 吃；Select / None = 不吃）。
bool view_gesture_is_navigation(ViewGesture gesture);

// 一次鼠标事件的**共同形状**（控件把它交出去；它不认识 Qt）。
struct ViewNavigationEvent {
    ViewPointerPhase phase = ViewPointerPhase::Press;
    ViewPointerButton button = ViewPointerButton::Middle;
    bool shift = false;
    float x = 0.0f, y = 0.0f;      // 控件局部像素（左上角原点、y 向下；与拾取同一套）
    int steps = 0;                 // Wheel：滚了几格（正 = 上滚 = 推近）
};

}  // namespace gui
}  // namespace mmdm
