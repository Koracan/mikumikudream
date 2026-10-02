#include "gui/editor_camera.h"

#include <cmath>

namespace mmdm {
namespace gui {

namespace {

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
    // 竖直方向与水平方向**同一套**手感：鼠标往哪拖，镜头就往哪边绕（往下拖 = 看到顶面 ⇒ 相机升高 ⇒
    // pitch 变大）。dy 是控件局部像素（y 向下，与拾取同一套）—— 两行的符号必须同号，一横一竖反号
    // 就是"上下拖动的效果是反的"。
    editor->yaw = before.yaw + dx * kEditorCameraOrbitRadiansPerPixel;
    editor->pitch = before.pitch + dy * kEditorCameraOrbitRadiansPerPixel;
    if (editor->pitch > kEditorCameraPitchLimit) {
        editor->pitch = kEditorCameraPitchLimit;
        step.clamped = true;
        step.clamp = EditorCameraClamp::Pitch;
        step.clamp_text = "俯仰已经到上限（pitch=" + std::to_string(kEditorCameraPitchLimit) +
                          " 弧度 ≈ 85.94°）：再往下拖也不动了 —— 不许翻过去（翻转会让\"上\"变成\"下\"）";
    } else if (editor->pitch < -kEditorCameraPitchLimit) {
        editor->pitch = -kEditorCameraPitchLimit;
        step.clamped = true;
        step.clamp = EditorCameraClamp::Pitch;
        step.clamp_text = "俯仰已经到下限（pitch=-" + std::to_string(kEditorCameraPitchLimit) +
                          " 弧度 ≈ -85.94°）：再往上拖也不动了 —— 不许翻过去";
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


ViewGesture view_navigation_gesture(ViewPointerButton button, bool shift, ViewPointerPhase phase) {
    if (phase == ViewPointerPhase::Wheel) return ViewGesture::Zoom;
    switch (button) {
        case ViewPointerButton::Middle:
            return shift ? ViewGesture::Pan : ViewGesture::Orbit;
        case ViewPointerButton::Left:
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
