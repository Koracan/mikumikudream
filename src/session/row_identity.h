#pragma once

#include "core/model_asset.h"

#include <cstddef>
#include <string>
#include <type_traits>

namespace mmdm {
namespace values {

//  Controller = 一个非骨控制器自己那一行（骨型控制器不进这一档：它仍然只是一行骨）。
enum class RowKind { Model, Group, Bone, Morph, Camera, Controller };

const char *row_kind_name(RowKind kind);
bool row_kind_named(const std::string &name, RowKind *out);

//   组行的那一档，闭集：一个显示枠、没有显示枠列出的那几根骨、控制器、以及形态的一个类别。非组行的这一格是
//   None。形态类别只写在号那一格里，这一档只说"它按类别寻址"，不再另存一遍类别。
enum class RowGroup { None, DisplayFrame, Ungrouped, Controllers, Morph };

//   一组身份的四个格子：哪一类、第几个、组的那一档、以及它属于哪一个模型。没有字符串，可平凡拷贝：它能便宜地
//   进选择集、载荷与持久化值。文本拼法只此一处：第一号模型是 <kind>:<number>（模型行就是 model:0），之后的模型
//   带自己的前缀 model:<n>/<kind>:...（它的模型行是 model:<n>）。寻址按这一串，不按可见位置。
struct RowIdentity {
    RowKind kind = RowKind::Model;
    int index = 0;
    RowGroup group = RowGroup::None;
    //  模型行的身份是 model:<model>，它的 index 不被读；其余行的 index 是模型内的号（组行按它那档读：形态类别
    //  组读出的号就是类别）。
    int model = 0;

    bool operator==(const RowIdentity &) const = default;
    std::string text() const;
};
static_assert(std::is_trivially_copyable_v<RowIdentity>, "a row identity is a value of four numbers");

//   身份那四格合成一个哈希：查一条行只哈希四个整数，不经过文本。
struct RowIdentityHash {
    std::size_t operator()(const RowIdentity &identity) const;
};

std::string row_identity_text(RowKind kind, int index, RowGroup group = RowGroup::None, int model = 0);

//  一条行身份怎么拼：那些拒绝里点名的那一串，只写这一处。
std::string row_identity_syntax_text();
bool parse_row_identity(const std::string &text, RowIdentity *out);

}
}
