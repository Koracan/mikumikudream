#pragma once

#include "session/edit_data.h"
#include "session/view.h"
#include "core/model_asset.h"
#include "session/asset_cache.h"

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {

class OperatorAnswer;

namespace values {

class AppSession;

//  Controller = 一个非骨控制器自己那一行（骨型控制器不进这一档：它仍然只是一行骨）。IkGoal / IkSwitch =
//  一条链的两行：目标（它的值住在骨键或控制器轨道里）与开关（它的值住在那一根骨的 ik 轨里）。
enum class RowKind { Model, Group, Bone, Morph, Camera, IkGoal, IkSwitch, Controller };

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
    int level = 0;
    std::string parent;
    bool special = false;
    MorphPicture picture = MorphPicture::NotAMorph;
    std::vector<FrameIndex> key_frames;
};

//  哪一类行：身份说不出的那一格都收在这里（组行按它带的那一个标签分成四类，特殊枠单独一类），
//  读者照它查自己的那本目录，不再各自拼一份英文。
enum class RowClass {
    Model,
    DisplayFrame,
    SpecialFrame,
    Ungrouped,
    MorphCategory,
    Controllers,
    Bone,
    Morph,
    Camera,
    Ik,
    Controller
};

RowClass row_class_of(const Row &row);
//   The rows that fold the keys beneath them: a model row and a display group stand for every key under them, so a
//   diamond on one says "this frame has keys" and never names a key of its own.
bool row_is_aggregate(const Row &row);

struct RowModel {
    bool has_model = false;
    //  顶级行（level 0、parent 为空）的身份，按行序：镜头那一行在最前，随后每一份模型一行。
    std::vector<std::string> roots;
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

//  这一份会话的全部行：镜头那一行在最前（level 0、parent 为空），随后每一份模型一棵树（模型行 level 0、
//  parent 为空，它自己的行从 level 1 起，与只有一份模型时同一套）。0 份模型时只剩镜头那一行。
RowModel build_row_model(const EditData &edit, const ParsedAssetCache &assets);
//   这几行连同从模型行到它们的那条祖先链（模型 -> 组 -> 骨）：下标按行模型里的顺序给出，不重复。
//   "祖先"只读 Row::parent，行身份与行序都不参与；读的就是那一串行，所以读者给行序或给整份行模型都行。
std::vector<int> row_indices_with_ancestors(const std::vector<Row> &rows, const std::vector<std::string> &identities);
std::vector<int> row_indices_with_ancestors(const RowModel &model, const std::vector<std::string> &identities);
std::string row_model_json(const RowModel &model);
//  行模型那条读数的答案：那个类型与它序列化出来的那一份文本。读的是会话手里那一格缓存，不另拼一份。
OperatorAnswer row_model_answer(const AppSession &session);
const Row *find_row(const RowModel &model, const RowIdentity &identity);
const Row *find_row(const RowModel &model, const std::string &identity_text);
//  这一行在这一帧有没有一条键：行模型自己记的那一串帧号里认，不去读动作。
bool row_holds_a_key(const Row &row, int frame);

//   The keys two cells enclose: the rows between them in this model's order and the frames between their frames, one
//   entry per key that exists there. A row that folds the keys beneath it (a model row, a group row) is not a key of
//   its own and is left out. An anchor this model no longer carries makes the block the target cell alone.
std::vector<session::SelectedKey> keys_between(const RowModel &model, const session::SelectedKey &anchor,
                                               const session::SelectedKey &target);

//  一份选择站在哪几行：整组选中的行身份，以及当家的那一行。
struct SelectionRows {
    std::vector<std::string> members;
    std::string main;
};

//  选择里的四档各换成它自己那一行：骨、控制器与形态带模型维度（选择说的是模型的身份，行身份写的是它在池里的
//  位置），相机是 camera:0（一份场景一台，不带模型维度）。当家的那一行按"场景相机 > 控制器 > 骨 > 最后一个形态 >
//  模型行"取；它可能不在上面那一组里（什么都没选时它说的是当前模型那一行），读者按"只有成员才上底色"画。
//  两块面板的标记与控件当前行都只读这一处答案。
SelectionRows selection_rows_of(const EditData &edit, const session::Selection &selection, const RowModel &model);

}
}
