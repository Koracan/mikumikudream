#include "gui/session_camera.h"

#include "eval/motion_sampler.h"
#include "report/sha256.h"

namespace mmdm {
namespace gui {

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

SessionCamera session_camera_at(const std::vector<CameraKeyframe> &keys, const std::string &source_label,
                                FrameIndex frame) {
    SessionCamera out;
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

SessionCamera view_camera_at(const std::vector<CameraKeyframe> &keys, const std::string &source_label,
                             FrameIndex frame, const EditorCamera &editor) {
    if (!editor.active) return session_camera_at(keys, source_label, frame);
    SessionCamera out;
    out.camera = editor_camera_parameters(editor, frame);
    out.from_track = false;          // 它**不是**从相机轨读来的（这一点必须说出来）
    out.source = "editor-camera";    // 点名的来源：导航之后赢的那一台
    return out;
}

std::string session_camera_matrix_sha256(const CameraParameters &camera, float aspect) {
    const CameraViewProjection cvp = camera_view_projection(camera, aspect);
    float block[32];
    for (int i = 0; i < 16; i++) {
        block[i] = cvp.view.m[i];
        block[16 + i] = cvp.projection.m[i];
    }
    Sha256 hash;
    hash.update(block, sizeof(block));
    return hash.hex_digest();
}

}  // namespace gui
}  // namespace mmdm
