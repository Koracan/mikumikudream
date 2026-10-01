// 票 34：会话相机的实现（设计理由全在 gui/session_camera.h 的文件头）。
//
// 一句纪律：本文件**没有**插值、**没有**区间定位、**没有**投影约定 —— 那三样分别在
// eval/motion_sampler.cpp（sample_camera）、eval/camera.cpp（camera_view_projection）。
// 这里只有两件事：**选**（有轨道用轨道、没有用默认值）、**说**（source 字符串）。
#include "gui/session_camera.h"

#include "eval/motion_sampler.h"
#include "report/sha256.h"

namespace mmdm {
namespace gui {

// VMD 相机**键**的默认值（数值出处与"为什么必须说出来"写在 session_camera.h）。
// 票 16：视口的相机与拾取的相机取的是**同一个**函数 —— 默认值只有这一份。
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
    // ★ 唯一那份相机采样实现 ★（票 04）：本文件一行插值/外推/欧拉都不写。
    const SampledCamera sampled = sample_camera(keys, frame);
    if (sampled.has_keys) {
        out.camera = sampled.camera;
        out.from_track = true;
        out.source = source_label.empty() ? std::string("track") : source_label;
        return out;
    }
    // 一个相机键都没有：**默认值**（并且 source 明说这件事 —— 不是"读到了默认相机"）。
    out.camera = viewport_default_camera(frame);
    out.from_track = false;
    out.source = "vmd-key-defaults";
    return out;
}

// ★ 票 10：**谁在赢** —— 会话相机（上面那一条，一行不多）或编辑器相机（"看的方式"）。
// 两台的成果都是 CameraParameters，所以下游（矩阵 / 射线 / 投影 / 指纹）分不出它们 —— 这正是
// "一台相机"想达到的形状：不是两处对齐，而是**只有一处**在选。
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
