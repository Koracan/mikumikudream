#include "session/scene_camera.h"

#include "eval/motion_sampler.h"
#include "report/digest.h"
#include "session/bone_overlay.h"

#include <cmath>

namespace mmdm {
namespace session {

CameraParameters viewport_default_camera(FrameIndex frame) {
    CameraParameters camera;
    camera.frame = frame;
    camera.look_at = Vec3{0.0f, 10.0f, 0.0f};
    camera.angle = Vec3{0.0f, 0.0f, 0.0f};
    camera.distance = -45.0f;
    camera.fov_degrees = 30.0f;
    camera.perspective = true;
    camera.eye = camera_eye(camera.look_at, camera.angle, camera.distance);
    return camera;
}

SceneCamera scene_camera_at(const std::vector<CameraKeyframe> &keys, const std::string &source_label,
                            FrameIndex frame) {
    SceneCamera out;
    const SampledCamera sampled = sample_camera(keys, frame);
    if (sampled.has_keys) {
        out.camera = sampled.camera;
        out.from_track = true;
        out.source = source_label.empty() ? std::string("track") : source_label;
        return out;
    }
    out.camera = viewport_default_camera(frame);
    out.from_track = false;
    out.source = "vmd-key-defaults";
    return out;
}

std::string scene_camera_matrix_sha256(const CameraParameters &camera, float aspect) {
    const CameraViewProjection cvp = camera_view_projection(camera, aspect);
    float block[32];
    for (int i = 0; i < 16; i++) {
        block[i] = cvp.view.m[i];
        block[16 + i] = cvp.projection.m[i];
    }
    return sha256_of_floats(block, 32);
}

namespace {

void scene_camera_basis(const CameraParameters &camera, Vec3 *right, Vec3 *up) {
    const Quat rotation = quat_from_euler_xyz(camera.angle);
    *right = quat_rotate(rotation, Vec3{1.0f, 0.0f, 0.0f});
    *up = quat_rotate(rotation, Vec3{0.0f, 1.0f, 0.0f});
}

void settle_the_eye(CameraParameters *camera) {
    camera->eye = camera_eye(camera->look_at, camera->angle, camera->distance);
}

} // namespace

CameraParameters scene_camera_orbit(const CameraParameters &camera, float dx, float dy) {
    CameraParameters next = camera;
    next.angle.y = camera.angle.y + dx * kEditorCameraOrbitRadiansPerPixel;
    next.angle.x = camera.angle.x + dy * kEditorCameraOrbitRadiansPerPixel;
    settle_the_eye(&next);
    return next;
}

SceneCameraPan scene_camera_pan(const CameraParameters &camera, float dx, float dy, int height) {
    SceneCameraPan out;
    out.camera = camera;
    if (height <= 0)
        return out;
    const float magnitude = std::fabs(camera.distance);
    out.world_per_pixel =
        camera.perspective
            ? (2.0f * std::tan(camera.fov_degrees * kPi / 360.0f) * magnitude / static_cast<float>(height))
            : (kCameraOrthoHeightPerDistance * magnitude / static_cast<float>(height));
    Vec3 right;
    Vec3 up;
    scene_camera_basis(camera, &right, &up);
    out.camera.look_at = camera.look_at + right * (-dx * out.world_per_pixel) + up * (dy * out.world_per_pixel);
    settle_the_eye(&out.camera);
    return out;
}

CameraParameters scene_camera_zoom(const CameraParameters &camera, int steps) {
    CameraParameters next = camera;
    const float ratio = std::pow(kEditorCameraZoomStepRatio, static_cast<float>(steps));
    const float magnitude = std::fabs(camera.distance) / ratio;
    next.distance = camera.distance < 0.0f ? -magnitude : magnitude;
    settle_the_eye(&next);
    return next;
}

CameraGizmoFacts camera_gizmo_of(const CameraParameters &camera, float aspect, bool selected) {
    CameraGizmoFacts out;
    out.selected = selected;
    out.eye = camera.eye;
    out.look_at = camera.look_at;
    if (!(aspect > 0.0f))
        aspect = 1.0f;
    const float reach = std::fabs(camera.distance);
    const float depth = reach < kCameraGizmoDisplayDepth ? reach : kCameraGizmoDisplayDepth;
    if (!(depth > 1e-4f) || !(camera.fov_degrees > 0.1f))
        return out;
    float half_height = 0.0f;
    if (camera.perspective) {
        half_height = depth * std::tan(camera.fov_degrees * kPi / 360.0f);
    } else {
        half_height = 0.5f * kCameraOrthoHeightPerDistance * depth;
    }
    const float half_width = half_height * aspect;
    const Quat rotation = quat_from_euler_xyz(camera.angle);
    const Vec3 signs[4] = {{-1.0f, -1.0f, 0.0f}, {1.0f, -1.0f, 0.0f}, {1.0f, 1.0f, 0.0f}, {-1.0f, 1.0f, 0.0f}};
    for (int at = 0; at < 4; at++) {
        const Vec3 local{signs[at].x * half_width, signs[at].y * half_height, depth};
        out.corners[at] = out.eye + quat_rotate(rotation, local);
    }
    out.drawn = true;
    return out;
}

bool the_camera_gizmo_is_drawn(const EditorCamera &editor, bool view_attached, bool overlay) {
    return overlay && editor.active && !view_attached;
}

std::vector<cpu_render::LineSegment> camera_frustum_lines(const CameraGizmoFacts &gizmo) {
    std::vector<cpu_render::LineSegment> lines;
    if (!gizmo.drawn)
        return lines;
    const float *colour = gizmo.selected ? kCameraSelectedColour : kCameraPlainColour;
    const auto add = [&lines, colour](const Vec3 &from, const Vec3 &to) {
        cpu_render::LineSegment line;
        line.from = from;
        line.to = to;
        line.colour[0] = colour[0];
        line.colour[1] = colour[1];
        line.colour[2] = colour[2];
        lines.push_back(line);
    };
    for (int at = 0; at < 4; at++) {
        add(gizmo.eye, gizmo.corners[at]);
        add(gizmo.corners[at], gizmo.corners[(at + 1) % 4]);
    }
    return lines;
}

}
}
