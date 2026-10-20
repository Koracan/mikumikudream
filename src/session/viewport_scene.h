#pragma once

#include "core/instance_transform.h"
#include "core/scene.h"
#include "cpu_render/material_segment.h"
#include "cpu_render/vertex_format.h"
#include "eval/camera.h"
#include "eval/math.h"
#include "session/session_camera.h"

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {

constexpr const char *kDefaultInstancesSpec = "1:t=12,0,0";

struct ViewportInstanceData {
    std::size_t index = 0;
    std::string name;
    InstanceTransform transform;
    Mat4 model_matrix;
    std::vector<float> vertices;
    std::vector<std::uint32_t> indices;
    std::size_t vertex_count = 0;
    std::size_t triangle_count = 0;
    std::size_t shared_material_vertices = 0;
    std::string vertex_bytes_sha256;
    std::string index_bytes_sha256;
    std::string model_path;
    std::vector<std::string> textures;
    std::vector<cpu_render::MaterialSegment> materials;
};

struct ViewportBatchIdentity {
    int frame = 0;
    int start_frame = 0;
    std::string preview;
    long long sequence = 0;
    long long edit_version = 0;
    std::size_t instances = 0;
    std::size_t vertices = 0;
    std::size_t indices = 0;
    std::string text() const;
};

struct ViewportScene {
    bool ok = false;
    std::string error;
    int start_frame = 0;
    int frame = 0;
    float aspect = 1.6f;
    CameraParameters camera;
    std::string camera_source;
    bool camera_from_track = false;
    CameraViewProjection matrices;
    std::string camera_matrix_sha256;
    std::vector<ViewportInstanceData> instances;
    std::string identity;
    std::size_t vertex_bytes = 0;
    std::size_t index_bytes = 0;
    std::vector<std::string> log;
};

struct ViewportSceneRequest {
    std::string model_path;
    std::string motion_path;
    std::string camera_path;
    int start_frame = 0;
    int frame = 0;
    int width = 1280;
    int height = 800;
    std::string instances_spec;
    int print_vertices = 8;
    std::string corrupt_vertex;
};

ViewportScene build_viewport_scene(const ViewportSceneRequest &request);

struct SessionSceneRequest {
    int frame = 0;
    int width = 1280;
    int height = 800;
};

class TimelineSession;
ViewportScene build_viewport_scene_from_session(const SessionSceneRequest &request, TimelineSession &session);

std::string viewport_scene_json(const ViewportScene &scene, const ViewportSceneRequest &request);

std::string viewport_scene_digest(const ViewportScene &scene);

std::string viewport_instance_vertex_sha256(const ViewportInstanceData &data);
std::string viewport_instance_index_sha256(const ViewportInstanceData &data);

}
}
