// ★ 票 10：编辑器相机的实现（设计理由全在 gui/editor_camera.h 的文件头）。
//
// 本文件只有三件事：**换算**（MMD 语义 <-> 轨道量）、**三个手势**、**鼠标真值表**。
// 没有矩阵（那是 eval/camera.cpp 的 camera_view_projection）、没有射线（selection.h）、
// 没有投影（gizmo.cpp 的 project_world_to_pixel）—— 三条下游都只认 CameraParameters。
#include "gui/editor_camera.h"

#include <cmath>

namespace mmdm {
namespace gui {

namespace {

// 把一步的前后值收进账里（**唯一**一处：三个手势用同一个形状，于是探针的 [NAV] 行只有一个 schema）。
void fill_step(EditorCameraStep *step, const EditorCamera &before, const EditorCamera &after) {
    step->pivot_before = before.pivot;
    step->pivot_after = after.pivot;
    step->yaw_before = before.yaw;
    step->yaw_after = after.yaw;
    step->pitch_before = before.pitch;
    step->pitch_after = after.pitch;
    step->distance_before = before.distance;
    step->distance_after = after.distance;
}

// 相机自己的两个横向单位轴（世界）：right = R*(1,0,0)、up = R*(0,1,0)，R = Rx*Ry*Rz 那套欧拉
// （**唯一**一份欧拉约定在 eval/camera.h 的 (E) 式；这里只借 quat_from_euler_xyz —— 不另写三角）。
void camera_basis(const EditorCamera &editor, Vec3 *right, Vec3 *up) {
    const Quat rotation = quat_from_euler_xyz(Vec3{editor.pitch, editor.yaw, 0.0f});
    *right = quat_rotate(rotation, Vec3{1.0f, 0.0f, 0.0f});
    *up = quat_rotate(rotation, Vec3{0.0f, 1.0f, 0.0f});
}

}  // namespace

EditorCamera editor_camera_from(const CameraParameters &camera) {
    EditorCamera editor;
    editor.active = true;
    editor.pivot = camera.look_at;
    editor.yaw = camera.angle.y;
    editor.pitch = camera.angle.x;
    // MMD 的 distance 是**负数**（eye = look_at + R*(0,0,distance)）⇒ 到 pivot 的距离取反。
    editor.distance = -camera.distance;
    editor.fov_degrees = camera.fov_degrees;
    editor.perspective = camera.perspective;
    return editor;
}

CameraParameters editor_camera_parameters(const EditorCamera &editor, FrameIndex frame) {
    CameraParameters camera;
    camera.frame = frame;
    camera.look_at = editor.pivot;
    camera.angle = Vec3{editor.pitch, editor.yaw, 0.0f};
    camera.distance = -editor.distance;
    camera.fov_degrees = editor.fov_degrees;
    camera.perspective = editor.perspective;
    camera.eye = camera_eye(camera.look_at, camera.angle, camera.distance);   // (E) 的唯一实现
    return camera;
}

const char *editor_camera_clamp_name(EditorCameraClamp clamp) {
    switch (clamp) {
        case EditorCameraClamp::Pitch: return "pitch";
        case EditorCameraClamp::DistanceNear: return "distance-near";
        case EditorCameraClamp::DistanceFar: return "distance-far";
        case EditorCameraClamp::None: break;
    }
    return "none";
}

EditorCameraStep editor_camera_orbit(EditorCamera *editor, float dx, float dy) {
    EditorCameraStep step;
    step.gesture = "orbit";
    step.dx = dx;
    step.dy = dy;
    if (editor == nullptr) {
        step.ok = false;
        step.problem = "[FAIL] 视图导航（orbit）：没有编辑器相机可以转";
        return step;
    }
    const EditorCamera before = *editor;
    editor->yaw = before.yaw + dx * kEditorCameraOrbitRadiansPerPixel;
    editor->pitch = before.pitch - dy * kEditorCameraOrbitRadiansPerPixel;
    // 到界：**夹取 + 点名**。夹取是行为（不许翻过去），点名是同一件事的字据（不许静默）。
    if (editor->pitch > kEditorCameraPitchLimit) {
        editor->pitch = kEditorCameraPitchLimit;
        step.clamped = true;
        step.clamp = EditorCameraClamp::Pitch;
        step.clamp_text = "俯仰已经到上限（pitch=" + std::to_string(kEditorCameraPitchLimit) +
                          " 弧度 ≈ 85.94°）：再往上拖也不动了 —— 不许翻过去（翻转会让\"上\"变成\"下\"）";
    } else if (editor->pitch < -kEditorCameraPitchLimit) {
        editor->pitch = -kEditorCameraPitchLimit;
        step.clamped = true;
        step.clamp = EditorCameraClamp::Pitch;
        step.clamp_text = "俯仰已经到下限（pitch=-" + std::to_string(kEditorCameraPitchLimit) +
                          " 弧度 ≈ -85.94°）：再往下拖也不动了 —— 不许翻过去";
    }
    fill_step(&step, before, *editor);
    return step;
}

EditorCameraStep editor_camera_pan(EditorCamera *editor, float dx, float dy, int height) {
    EditorCameraStep step;
    step.gesture = "pan";
    step.dx = dx;
    step.dy = dy;
    if (editor == nullptr) {
        step.ok = false;
        step.problem = "[FAIL] 视图导航（pan）：没有编辑器相机可以平移";
        return step;
    }
    if (height <= 0) {
        // 零尺寸视口：**点名拒绝**（没有像素就没有"一个像素在世界里有多长"）。
        step.ok = false;
        step.problem = "[FAIL] 视图导航（pan）被拒绝：视口的真控件高度是 " + std::to_string(height) +
                       "（<= 0）—— 平移的比例是\"一个像素在世界里有多长\"（2*tan(fov/2)*|distance|/height），"
                       "没有像素就没有这个比例（与票 04/07 同一条纪律：拿一个常数顶上就是第二个来源）。";
        return step;
    }
    const EditorCamera before = *editor;
    const float magnitude = std::fabs(before.distance);
    const float world_per_pixel =
        before.perspective
            ? (2.0f * std::tan(before.fov_degrees * kPi / 360.0f) * magnitude / static_cast<float>(height))
            : (kCameraOrthoHeightPerDistance * magnitude / static_cast<float>(height));
    step.world_per_pixel = world_per_pixel;
    Vec3 right;
    Vec3 up;
    camera_basis(before, &right, &up);
    // 拖右 => 画面往右走（相机往左走）：pivot += right * (-dx*s)；拖下 => 画面往下走（相机往上走）：
    // pivot += up * (dy*s)。判据就是"投影出来的像素位移 == (dx, dy)"（与拾取的反解独立）。
    editor->pivot = before.pivot + right * (-dx * world_per_pixel) + up * (dy * world_per_pixel);
    fill_step(&step, before, *editor);
    return step;
}

EditorCameraStep editor_camera_zoom(EditorCamera *editor, int steps) {
    EditorCameraStep step;
    step.gesture = "zoom";
    step.steps = steps;
    if (editor == nullptr) {
        step.ok = false;
        step.problem = "[FAIL] 视图导航（zoom）：没有编辑器相机可以推拉";
        return step;
    }
    const EditorCamera before = *editor;
    // steps > 0 = 滚轮往上 = 推近（distance 变小）。比例 = kEditorCameraZoomStepRatio^steps。
    const float ratio = std::pow(kEditorCameraZoomStepRatio, static_cast<float>(steps));
    float next = before.distance / ratio;
    if (next < kEditorCameraMinDistance) {
        next = kEditorCameraMinDistance;
        step.clamped = true;
        step.clamp = EditorCameraClamp::DistanceNear;
        step.clamp_text = "已经推到最近（distance=" + std::to_string(kEditorCameraMinDistance) +
                          " MMD 单位）：再往上滚也不近了 —— 下限 > 0，所以不会穿过 pivot、也不会翻转";
    } else if (next > kEditorCameraMaxDistance) {
        next = kEditorCameraMaxDistance;
        step.clamped = true;
        step.clamp = EditorCameraClamp::DistanceFar;
        step.clamp_text = "已经拉到最远（distance=" + std::to_string(kEditorCameraMaxDistance) +
                          " MMD 单位，仍 < 远裁剪面 " + std::to_string(kCameraFarClip) +
                          "）：再往下滚也不远了";
    }
    editor->distance = next;
    fill_step(&step, before, *editor);
    return step;
}

// ============================ 鼠标真值表（唯一一份）============================

ViewGesture view_navigation_gesture(ViewPointerButton button, bool shift, ViewPointerPhase phase) {
    if (phase == ViewPointerPhase::Wheel) return ViewGesture::Zoom;
    switch (button) {
        case ViewPointerButton::Middle:
            // 中键的三个阶段都是**同一个**手势：press 开始、drag 继续、release 收尾
            //（收尾也由导航吃掉 —— 中键松开不该掉进拾取那条路；"这一次拖拽结束了"这句话由
            // phase=release 说出来，不加第二个手势名）。
            return shift ? ViewGesture::Pan : ViewGesture::Orbit;
        case ViewPointerButton::Left:
            // ★ 票 10 的第 2 条：左键**不是**导航 ★ —— 它照旧走拾取 / 操作器那三条老入口。
            return ViewGesture::Select;
        case ViewPointerButton::Right:
        case ViewPointerButton::Other:
            return ViewGesture::None;
    }
    return ViewGesture::None;
}

const char *view_gesture_name(ViewGesture gesture) {
    switch (gesture) {
        case ViewGesture::Select: return "select";
        case ViewGesture::Orbit: return "orbit";
        case ViewGesture::Pan: return "pan";
        case ViewGesture::Zoom: return "zoom";
        case ViewGesture::None: break;
    }
    return "none";
}

const char *view_pointer_button_name(ViewPointerButton button) {
    switch (button) {
        case ViewPointerButton::Left: return "left";
        case ViewPointerButton::Middle: return "middle";
        case ViewPointerButton::Right: return "right";
        case ViewPointerButton::Other: break;
    }
    return "other";
}

const char *view_pointer_phase_name(ViewPointerPhase phase) {
    switch (phase) {
        case ViewPointerPhase::Press: return "press";
        case ViewPointerPhase::Drag: return "drag";
        case ViewPointerPhase::Release: return "release";
        case ViewPointerPhase::Wheel: break;
    }
    return "wheel";
}

bool view_gesture_is_navigation(ViewGesture gesture) {
    return gesture == ViewGesture::Orbit || gesture == ViewGesture::Pan || gesture == ViewGesture::Zoom;
}

}  // namespace gui
}  // namespace mmdm
