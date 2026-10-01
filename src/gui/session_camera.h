//   * **不许存两份相机**：会话相机按需算出来（由「场景相机轨 + 当前帧」决定）。
//   ④ 返回的是**一份值**、不是引用、更不是会话里的成员 —— 谁都不许把它存成第二份：存一份就会漂，
//   ① session_camera_at() **不许**被编辑器相机污染 —— 它永远是"那台会话相机"，导出契约那一头
#pragma once

#include "core/scene.h"
#include "eval/camera.h"
#include "gui/editor_camera.h"   // ★ 票 10：编辑器相机（"看的方式"）—— view_camera_at() 的第二个来源

#include <string>
#include <vector>

namespace mmdm {
namespace gui {

CameraParameters viewport_default_camera(FrameIndex frame);

struct SessionCamera {
    CameraParameters camera;    // 语义参数；矩阵 = camera_view_projection(camera, aspect)
    bool from_track = false;    // true = 这一帧来自相机轨；false = 一个相机键都没有 ⇒ 默认相机
    std::string source;         // "motion(<路径>)" / "camera(<路径>)" / "vmd-key-defaults" / "track"
};

SessionCamera session_camera_at(const std::vector<CameraKeyframe> &keys, const std::string &source_label,
                                FrameIndex frame);

//     来源必须说出来，不许让"用错了相机"看起来像绿的）。
SessionCamera view_camera_at(const std::vector<CameraKeyframe> &keys, const std::string &source_label,
                             FrameIndex frame, const EditorCamera &editor);

std::string session_camera_matrix_sha256(const CameraParameters &camera, float aspect);

}  // namespace gui
}  // namespace mmdm
