#pragma once

#include "core/project_value.h"
#include "core/model_asset.h"

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace mmdm {
namespace values {

struct ProjectIkGraph {
    bool present = false;
    std::string source;
    std::string bytes;
    std::vector<ProjectUnknownMember> unknown;
};

struct ProjectModel {
    //   这一份模型的身份（正数，互不相同）：工程、撤销记录、逐模型约束图与读数都按它点名一份模型。
    int identity = 0;
    std::string reference;
    std::string motion_source;
    InstanceTransform transform;
    Motion motion;
    ProjectIkGraph graph;
    std::vector<ProjectUnknownMember> unknown;
};

struct ProjectDocument {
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
