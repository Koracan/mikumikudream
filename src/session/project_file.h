#pragma once

#include "core/scene.h"

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {

constexpr const char *kProjectFormatName = "mmdm.project";
constexpr int kProjectFormatVersion = 2;
constexpr const char *kProjectFormat = "mmdm.project/2";

constexpr const char *kProjectIkGraphFormat = "mmdm.project.ikgraph/2";

struct ProjectUnknownMember {
    std::string text;
};

struct ProjectModel {
    std::string reference;
    std::string motion_source;
    InstanceTransform transform;
    Motion motion;
    std::vector<ProjectUnknownMember> unknown;
};

struct ProjectViewport {
    float camera_aspect = 1.6f;
    int frame = 0;
    std::vector<ProjectUnknownMember> unknown;
};

struct ProjectSessionOptions {
    std::string profile = "stable";
    int substeps = 2;
    bool frame_cache = true;
    std::vector<ProjectUnknownMember> unknown;
};

struct ProjectIkGraph {
    bool present = false;
    std::string format;
    std::string source;
    std::string bytes;
    std::vector<ProjectUnknownMember> unknown;
};

struct ProjectDocument {
    std::string format = kProjectFormat;
    std::string project_path;
    std::vector<ProjectModel> models;
    std::vector<SceneObject> objects;
    std::vector<CameraKeyframe> scene_camera_keys;
    int fps = kTimelineFPS;
    int start_frame = 0;
    int end_record = 0;
    int end_live = 0;
    Vec3 gravity{0.0f, -98.0f, 0.0f};
    ProjectViewport viewport;
    ProjectSessionOptions session;
    std::vector<ProjectUnknownMember> transform_unknown;
    std::vector<ProjectUnknownMember> timeline_unknown;
    ProjectIkGraph graph;
    std::vector<ProjectUnknownMember> scene_unknown;
    std::vector<ProjectUnknownMember> unknown;
};

bool project_write(const ProjectDocument &doc, std::string *out, std::string *error);

bool project_read(const std::string &text, ProjectDocument *out, std::string *error);

std::string project_relative_reference(const std::string &from_file, const std::string &target);
std::string project_resolve_reference(const std::string &from_file, const std::string &reference);

std::string project_hex_encode(const std::string &bytes);
bool project_hex_decode(const std::string &text, std::string *bytes, std::string *error);

const char *project_blob_carrier(const std::string &bytes);

}
}
