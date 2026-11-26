#pragma once

#include "core/model_asset.h"
#include "session/edit_data.h"
#include "session/row_identity.h"
#include "session/view.h"

#include <cstddef>
#include <optional>
#include <string>
#include <unordered_map>
#include <vector>

namespace mmdm {

namespace values {

//  形态行的那一格：这一种形态被权重驱动之后会不会改变画面。不是形态行的那一行没有这一格（读数里是 null）。
enum class MorphPicture { NotAMorph, Changes, DoesNotChange };

struct Row {
    RowIdentity identity;
    std::string name;
    int level = 0;
    //  父行就是上面那条行；顶级行没有父（level 0）。父子按身份说，不按可见位置。
    std::optional<RowIdentity> parent;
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
    Controller
};

RowClass row_class_of(const Row &row);
//   The rows that fold the keys beneath them: a model row and a display group stand for every key under them, so a
//   diamond on one says "this frame has keys" and never names a key of its own.
bool row_is_aggregate(const Row &row);

struct RowModel {
    bool has_model = false;
    //  顶级行（level 0、没有父）的身份，按行序：镜头那一行在最前，随后每一份模型一行。
    std::vector<RowIdentity> roots;
    std::vector<Row> rows;
    //  结构 -> 行：这一份行模型里那一条站在哪一格。行建好时填一次（index_rows），此后只读。
    std::unordered_map<RowIdentity, int, RowIdentityHash> at_row;
    std::size_t groups = 0;
    std::size_t bone_rows = 0;
    std::size_t morph_rows = 0;
    std::size_t camera_rows = 0;
    //  控制器那一组的行数（只有非骨控制器；骨型控制器是骨那一行）。
    std::size_t controller_rows = 0;
    std::size_t ungrouped_bones = 0;
    std::size_t duplicate_bone_items = 0;
    std::size_t morph_items_under_display_frames = 0;
};

//   行建好之后填一次那张"结构 -> 行"的表：填表与查表各只一处。
void index_rows(RowModel &model);

//   这几行连同从模型行到它们的那条祖先链（模型 -> 组 -> 骨）：下标按行模型里的顺序给出，不重复。
//   "祖先"只读 Row::parent，行身份与行序都不参与；每一次上溯都是按结构查表，不建文本映射。
std::vector<int> row_indices_with_ancestors(const RowModel &model, const std::vector<RowIdentity> &identities);
//   这一条行站在第几格（-1 = 这份行模型里没有它）：按结构查那张表。
int row_index_of(const RowModel &model, const RowIdentity &identity);
const Row *find_row(const RowModel &model, const RowIdentity &identity);
//  这一行在这一帧有没有一条键：行模型自己记的那一串帧号里认，不去读动作。
bool row_holds_a_key(const Row &row, int frame);

//   The keys two cells enclose: the rows between them in this model's order and the frames between their frames, one
//   entry per key that exists there. A row that folds the keys beneath it (a model row, a group row) is not a key of
//   its own and is left out. An anchor this model no longer carries makes the block the target cell alone.
std::vector<session::SelectedKey> keys_between(const RowModel &model, const session::SelectedKey &anchor,
                                               const session::SelectedKey &target);

//  一份选择站在哪几行：整组选中的行身份，以及当家的那一行（没有就是空）。
struct SelectionRows {
    std::vector<RowIdentity> members;
    std::optional<RowIdentity> main;
};

//  选择里的四档各换成它自己那一行：骨、控制器与形态带模型维度（选择说的是模型的身份，行身份写的是它在池里的
//  位置），相机是 camera:0（一份场景一台，不带模型维度）。当家的那一行按"场景相机 > 控制器 > 骨 > 最后一个形态 >
//  模型行"取；它可能不在上面那一组里（什么都没选时它说的是当前模型那一行），读者按"只有成员才上底色"画。
//  两块面板的标记与控件当前行都只读这一处答案。
SelectionRows selection_rows_of(const EditData &edit, const session::Selection &selection, const RowModel &model);

}
}
