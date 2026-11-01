#pragma once

#include "core/scene.h"
#include "eval/camera.h"
#include "session/editor_camera.h"

#include <string>
#include <vector>

namespace mmdm {
namespace session {

CameraParameters viewport_default_camera(FrameIndex frame);

struct SessionCamera {
    CameraParameters camera;
    bool from_track = false;
    std::string source;
};

SessionCamera session_camera_at(const std::vector<CameraKeyframe> &keys, const std::string &source_label,
                                FrameIndex frame);

SessionCamera view_camera_at(const std::vector<CameraKeyframe> &keys, const std::string &source_label, FrameIndex frame,
                             const EditorCamera &editor);

std::string session_camera_matrix_sha256(const CameraParameters &camera, float aspect);

}
}
