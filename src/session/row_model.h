#pragma once

#include "core/scene.h"

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {

extern const char *const kRowModelSchema;

//  Controller = 一个非骨控制器自己那一行（骨型控制器不进这一档：它仍然只是一行骨）。
enum class RowKind { Model, Group, Bone, Morph, Camera, Ik, Controller };

const char *row_kind_name(RowKind kind);
bool row_kind_named(const std::string &name, RowKind *out);

//   一组身份的三个格子：哪一类、第几个、以及不属于"第几个"的那一类组的名字（未分组 / 形态的四个类别）。
//   文本拼法只此一处：<kind>:<number> 或 <kind>:<tag>。寻址按这一串，不按可见位置。
struct RowIdentity {
    RowKind kind = RowKind::Model;
    int index = 0;
    std::string tag;

    std::string text() const;
};

std::string row_identity_text(RowKind kind, int index, const std::string &tag = std::string());
bool parse_row_identity(const std::string &text, RowIdentity *out);

struct Row {
    RowIdentity identity;
    std::string name;
    std::string kind_text;
    int level = 0;
    std::string parent;
    bool special = false;
    std::string empty_reason;
    std::vector<FrameIndex> key_frames;
};

struct RowModel {
    bool has_model = false;
    std::string model_name;
    std::vector<Row> rows;
    std::size_t groups = 0;
    std::size_t bone_rows = 0;
    std::size_t morph_rows = 0;
    std::size_t camera_rows = 0;
    std::size_t ik_rows = 0;
    //  控制器那一组的行数（只有非骨控制器；骨型控制器是骨那一行）。
    std::size_t controller_rows = 0;
    std::size_t ungrouped_bones = 0;
    std::size_t duplicate_bone_items = 0;
    std::size_t morph_items_under_display_frames = 0;
    bool morph_evaluation_supported = false;
};

RowModel build_row_model(const Scene &scene);
//   这几行连同从模型行到它们的那条祖先链（模型 -> 组 -> 骨）：下标按行模型里的顺序给出，不重复。
//   "祖先"只读 Row::parent，行身份与行序都不参与。
std::vector<int> row_indices_with_ancestors(const RowModel &model, const std::vector<std::string> &identities);
std::string row_model_json(const RowModel &model);
const Row *find_row(const RowModel &model, const RowIdentity &identity);
const Row *find_row(const RowModel &model, const std::string &identity_text);

}
}
