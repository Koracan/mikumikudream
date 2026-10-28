#pragma once

#include "core/scene.h"

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {

extern const char *const kRowModelSchema;

//  Controller = 一个非骨控制器自己那一行（骨型控制器不进这一档：它仍然只是一行骨）。
//   Project = 工程自己那一行：0 份模型的场景里结构视图只剩它（有会话、没有模型，工程仍在）。
enum class RowKind { Model, Group, Bone, Morph, Camera, Ik, Controller, Project };

const char *row_kind_name(RowKind kind);
bool row_kind_named(const std::string &name, RowKind *out);

//   一组身份的四个格子：哪一类、第几个、不属于"第几个"的那一类组的名字（未分组 / 形态的四个类别），
//   以及它属于哪一个模型。文本拼法只此一处：第一号模型是 <kind>:<number> 或 <kind>:<tag>（模型行就是
//   model:0），之后的模型带自己的前缀 model:<n>/<kind>:...（它的模型行是 model:<n>）。
//   寻址按这一串，不按可见位置。
struct RowIdentity {
    RowKind kind = RowKind::Model;
    int index = 0;
    std::string tag;
    //  模型行的身份是 model:<model>，它的 index 不被读；其余行的 index 是模型内的号。
    int model = 0;

    std::string text() const;
};

std::string row_identity_text(RowKind kind, int index, const std::string &tag = std::string(), int model = 0);
//  一条行身份怎么拼：那些拒绝里点名的那一串，只写这一处。
std::string row_identity_syntax_text();
bool parse_row_identity(const std::string &text, RowIdentity *out);

//  形态行的那一格：这一种形态被权重驱动之后会不会改变画面。不是形态行的那一行没有这一格（读数里是 null）。
enum class MorphPicture { NotAMorph, Changes, DoesNotChange };

struct Row {
    RowIdentity identity;
    std::string name;
    std::string kind_text;
    int level = 0;
    std::string parent;
    bool special = false;
    MorphPicture picture = MorphPicture::NotAMorph;
    std::vector<FrameIndex> key_frames;
};

struct RowModel {
    bool has_model = false;
    //   这份行模型是不是"只有工程那一行"的那一份（0 份模型的场景）。
    bool project_only = false;
    //  这一份行模型渲染的是第几号模型（行身份里的那个号）。
    int model = 0;
    std::string model_name;
    //  它那一份实例的身份（#3 这种形式）：模型行显示的是身份加名字，与它是两件事。
    std::string model_identity;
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
};

//  只渲染第 model 号模型的那些行：号不在现场时是一份空行模型（has_model=false），读者自己点名拒绝。
//  场景里有 0 份模型时它是工程那一行（0 份模型的场景仍然是一份工程）；project_name 是那一行显示的名字。
RowModel build_row_model(const Scene &scene, int model, const std::string &project_name = std::string());
//   这几行连同从模型行到它们的那条祖先链（模型 -> 组 -> 骨）：下标按行模型里的顺序给出，不重复。
//   "祖先"只读 Row::parent，行身份与行序都不参与；读的就是那一串行，所以读者给行序或给整份行模型都行。
std::vector<int> row_indices_with_ancestors(const std::vector<Row> &rows, const std::vector<std::string> &identities);
std::vector<int> row_indices_with_ancestors(const RowModel &model, const std::vector<std::string> &identities);
std::string row_model_json(const RowModel &model);
const Row *find_row(const RowModel &model, const RowIdentity &identity);
const Row *find_row(const RowModel &model, const std::string &identity_text);

}
}
