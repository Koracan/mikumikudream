#include "operators/scene_camera.h"

#include "eval/motion_sampler.h"
#include "core/view_orbit.h"
#include "io/text_builder.h"
#include "report/digest.h"
#include "session/bone_overlay.h"

#include <cmath>

namespace mmdm {
namespace values {

CameraParameters viewport_default_camera(FrameIndex frame) {
    CameraParameters camera;
    camera.frame = frame;
    camera.look_at = Vec3{0.0f, 10.0f, 0.0f};
    camera.distance = -45.0f;
    camera.fov_degrees = 30.0f;
    camera.perspective = true;
    camera.eye = camera_eye(camera.look_at, camera.rotation, camera.distance);
    return camera;
}

bool scene_camera_source_from(std::string_view label, SceneCameraSource *source, std::string *path) {
    if (label.empty())
        return false;
    std::string_view name = label;
    std::string_view path_text;
    if (const std::size_t open = label.find('('); open != std::string_view::npos) {
        if (label.size() < open + 2 || label.back() != ')')
            return false;
        name = label.substr(0, open);
        path_text = label.substr(open + 1, label.size() - open - 2);
    }
    for (std::size_t at = 0; at < static_cast<std::size_t>(SceneCameraSource::kCount); at++) {
        if (name != kSceneCameraSourceNames[at])
            continue;
        *source = static_cast<SceneCameraSource>(at);
        *path = std::string(path_text);
        return true;
    }
    return false;
}

std::string scene_camera_source_label(const SceneCamera &camera) {
    io::TextBuilder out;
    out.literal(scene_camera_source_name(camera.source));
    if (!camera.source_path.empty())
        out.literal("(").literal(camera.source_path).literal(")");
    return out.take();
}

SceneCamera scene_camera_at(const PersistentKeyMap<CameraKeyframe> &keys, std::string_view source_label,
                            FrameIndex frame, const GestureOverrideCurve *curves) {
    SceneCamera out;
    const SampledCamera sampled = sample_camera(keys, frame, curves);
    if (!sampled.has_keys) {
        out.camera = viewport_default_camera(frame);
        out.source = SceneCameraSource::VmdKeyDefaults;
        return out;
    }
    out.camera = sampled.camera;
    out.from_track = true;
    if (!scene_camera_source_from(source_label, &out.source, &out.source_path))
        out.source = SceneCameraSource::Track;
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
    *right = quat_rotate(camera.rotation, Vec3{1.0f, 0.0f, 0.0f});
    *up = quat_rotate(camera.rotation, Vec3{0.0f, 1.0f, 0.0f});
}

void settle_eye(CameraParameters *camera) {
    camera->eye = camera_eye(camera->look_at, camera->rotation, camera->distance);
}

} // namespace

CameraParameters scene_camera_orbit(const CameraParameters &camera, float dx, float dy) {
    CameraParameters next = camera;
    next.rotation = quat_normalize(view_orbited(camera.rotation, dx, dy));
    settle_eye(&next);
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
    settle_eye(&out.camera);
    return out;
}

CameraParameters scene_camera_zoom(const CameraParameters &camera, int steps) {
    CameraParameters next = camera;
    next.distance = view_distance_dollied(camera.distance, steps);
    settle_eye(&next);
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
    const Vec3 signs[4] = {{-1.0f, -1.0f, 0.0f}, {1.0f, -1.0f, 0.0f}, {1.0f, 1.0f, 0.0f}, {-1.0f, 1.0f, 0.0f}};
    for (int at = 0; at < 4; at++) {
        const Vec3 local{signs[at].x * half_width, signs[at].y * half_height, depth};
        out.corners[at] = out.eye + quat_rotate(camera.rotation, local);
    }
    out.drawn = true;
    return out;
}

bool camera_gizmo_is_drawn(const EditorCamera &editor, bool view_attached, bool overlay) {
    return overlay && editor.active && !view_attached;
}

std::vector<cpu_render::LineSegment> camera_frustum_lines(const CameraGizmoFacts &gizmo) {
    std::vector<cpu_render::LineSegment> lines;
    if (!gizmo.drawn)
        return lines;
    const float *colour = gizmo.selected ? values::kCameraSelectedColour : values::kCameraPlainColour;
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
