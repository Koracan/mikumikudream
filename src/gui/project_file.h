//     本文件只搬运它的字节，**绝不解析它的内容**（用的时候（会话）才交给唯一解析器；对不上模型就拒绝）。
#pragma once

#include "core/scene.h"

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {

// 版本就在 format 里（"<名字>/<版本>"）。比本程序新 => **拒绝**（不许把未来当今天读）。
constexpr const char *kProjectFormatName = "mmdm.project";
constexpr int kProjectFormatVersion = 1;
constexpr const char *kProjectFormat = "mmdm.project/1";

constexpr const char *kProjectIkGraphFormat = "mmdm.project.ikgraph/1";

struct ProjectUnknownMember {
    std::string text;
};

struct ProjectModel {
    std::string reference;        // 相对工程文件的模型路径（'/' 分隔）
    std::string motion_source;    // 相对工程文件的**源动作**路径（诊断：动作本身在本文件里内嵌）
    InstanceTransform transform;
    Motion motion;                // ★ 编辑后的动作本身 ★（含 file_record / raw_* 那一份字节）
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
    std::string project_path;      // 工程文件自己的路径（引用相对它解析；写盘时填）
    std::vector<ProjectModel> models;
    std::vector<SceneObject> objects;
    std::vector<CameraKeyframe> scene_camera_keys;   // 场景级相机轨（core/scene.h:585）
    int fps = kTimelineFPS;
    int start_frame = 0;
    //   装载之后 scene_.timeline.end 由**键**重算 —— 谁都不许拿这两个数覆盖它。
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

}  // namespace gui
}  // namespace mmdm
