#pragma once

#include "core/scene.h"
#include "eval/camera.h"
#include "session/editor_camera.h"

#include <string>
#include <vector>

namespace mmdm {
namespace session {

CameraParameters viewport_default_camera(FrameIndex frame);

struct SceneCamera {
    CameraParameters camera;
    bool from_track = false;
    std::string source;
};

SceneCamera scene_camera_at(const std::vector<CameraKeyframe> &keys, const std::string &source_label, FrameIndex frame);

SceneCamera view_camera_at(const std::vector<CameraKeyframe> &keys, const std::string &source_label, FrameIndex frame,
                           const EditorCamera &editor);

std::string scene_camera_matrix_sha256(const CameraParameters &camera, float aspect);

}
}
