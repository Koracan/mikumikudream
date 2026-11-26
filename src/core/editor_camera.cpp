#include "core/editor_camera.h"

#include "core/text_builder.h"
#include "core/view_orbit.h"

#include <cmath>

namespace mmdm {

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
    const Quat rotation = view_orientation(editor.yaw, editor.pitch, editor.roll);
    *right = quat_rotate(rotation, Vec3{1.0f, 0.0f, 0.0f});
    *up = quat_rotate(rotation, Vec3{0.0f, 1.0f, 0.0f});
}

}

EditorCamera editor_camera_from(const CameraParameters &camera) {
    EditorCamera editor;
    editor.active = true;
    editor.pivot = camera.look_at;
    view_angles_of(camera.rotation, &editor.yaw, &editor.pitch, &editor.roll);
    editor.distance = camera.distance;
    editor.fov_degrees = camera.fov_degrees;
    editor.perspective = camera.perspective;
    return editor;
}

CameraParameters editor_camera_parameters(const EditorCamera &editor, FrameIndex frame) {
    CameraParameters camera;
    camera.frame = frame;
    camera.look_at = editor.pivot;
    camera.rotation = view_orientation(editor.yaw, editor.pitch, editor.roll);
    camera.distance = editor.distance;
    camera.fov_degrees = editor.fov_degrees;
    camera.perspective = editor.perspective;
    camera.eye = camera_eye(camera.look_at, camera.rotation, camera.distance);
    return camera;
}

EditorCameraStep editor_camera_orbit(EditorCamera *editor, float dx, float dy) {
    EditorCameraStep step;
    step.gesture = "orbit";
    step.dx = dx;
    step.dy = dy;
    if (editor == nullptr) {
        step.ok = false;
        step.problem = "[FAIL] view navigation (orbit): no editor camera to orbit";
        return step;
    }
    const EditorCamera before = *editor;
    const Quat turned = view_orbited(view_orientation(before.yaw, before.pitch, before.roll), dx, dy);
    view_angles_of(turned, &editor->yaw, &editor->pitch, &editor->roll);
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
        step.problem = "[FAIL] view navigation (pan): no editor camera to pan";
        return step;
    }
    if (height <= 0) {
        step.ok = false;
        step.problem =
            TextBuilder()
                .literal("[FAIL] view navigation (pan) refused: the real widget height of the viewport is ")
                .integer(height)
                .literal(" (<= 0) - the pan scale is how long one pixel is in the world"
                         " (2*tan(fov/2)*|distance|/height), without pixels there is no such scale (the same"
                         " discipline as the viewport work: substituting a constant would be a second source).")
                .take();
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
        step.problem = "[FAIL] view navigation (zoom): no editor camera to dolly";
        return step;
    }
    const EditorCamera before = *editor;
    editor->distance = view_distance_dollied(before.distance, steps);
    fill_step(&step, before, *editor);
    return step;
}

ViewGesture view_navigation_gesture(ViewPointerButton button, bool shift, ViewPointerPhase phase) {
    if (phase == ViewPointerPhase::Wheel)
        return ViewGesture::Zoom;
    if (button == ViewPointerButton::Middle)
        return shift ? ViewGesture::Pan : ViewGesture::Orbit;
    if (button == ViewPointerButton::Left)
        return ViewGesture::Select;
    return ViewGesture::None;
}

const char *view_gesture_name(ViewGesture gesture) {
    switch (gesture) {
    case ViewGesture::Select:
        return "select";
    case ViewGesture::Orbit:
        return "orbit";
    case ViewGesture::Pan:
        return "pan";
    case ViewGesture::Zoom:
        return "zoom";
    case ViewGesture::None:
        break;
    }
    return "none";
}

const char *view_pointer_button_name(ViewPointerButton button) {
    return kViewPointerButtonNames[static_cast<std::size_t>(button)];
}

bool view_pointer_button_from(std::string_view text, ViewPointerButton *out) {
    if (out == nullptr)
        return false;
    for (std::size_t at = 0; at < std::size(kViewPointerButtonNames); at++) {
        if (text != kViewPointerButtonNames[at])
            continue;
        *out = static_cast<ViewPointerButton>(at);
        return true;
    }
    return false;
}

const char *view_pointer_phase_name(ViewPointerPhase phase) {
    return kViewPointerPhaseNames[static_cast<std::size_t>(phase)];
}

bool view_pointer_phase_from(std::string_view text, ViewPointerPhase *out) {
    if (out == nullptr)
        return false;
    for (std::size_t at = 0; at < std::size(kViewPointerPhaseNames); at++) {
        if (text != kViewPointerPhaseNames[at])
            continue;
        *out = static_cast<ViewPointerPhase>(at);
        return true;
    }
    return false;
}

bool view_gesture_is_navigation(ViewGesture gesture) {
    return gesture == ViewGesture::Orbit || gesture == ViewGesture::Pan || gesture == ViewGesture::Zoom;
}

namespace {

const EditorCameraGesture kTheGestures[] = {
    EditorCameraGesture::Orbit,
    EditorCameraGesture::Pan,
    EditorCameraGesture::Zoom,
};

} // namespace

EditorCameraGestureNumbers editor_camera_gesture_numbers(EditorCameraGesture gesture) {
    switch (gesture) {
    case EditorCameraGesture::Orbit:
    case EditorCameraGesture::Pan:
        return EditorCameraGestureNumbers{true, true, false};
    case EditorCameraGesture::Zoom:
        return EditorCameraGestureNumbers{false, false, true};
    }
    return EditorCameraGestureNumbers{};
}

const char *editor_camera_gesture_name(EditorCameraGesture gesture) {
    switch (gesture) {
    case EditorCameraGesture::Orbit:
        return view_gesture_name(ViewGesture::Orbit);
    case EditorCameraGesture::Pan:
        return view_gesture_name(ViewGesture::Pan);
    case EditorCameraGesture::Zoom:
        return view_gesture_name(ViewGesture::Zoom);
    }
    return view_gesture_name(ViewGesture::Orbit);
}

bool editor_camera_gesture_from(const std::string &name, EditorCameraGesture *out) {
    for (EditorCameraGesture gesture : kTheGestures) {
        if (name == editor_camera_gesture_name(gesture)) {
            if (out != nullptr)
                *out = gesture;
            return true;
        }
    }
    return false;
}

std::string editor_camera_gesture_names_text(const std::string &separator) {
    TextBuilder text;
    bool first = true;
    for (EditorCameraGesture gesture : kTheGestures) {
        if (!first)
            text.literal(separator);
        first = false;
        text.literal(editor_camera_gesture_name(gesture));
    }
    return text.take();
}

} // namespace mmdm
