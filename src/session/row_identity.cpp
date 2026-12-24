module;

#include <string>
#include "core/project_value.h"
#include <cstddef>
#include <cstdint>
#include <vector>
#include "core/pose_set.h"
#include "io/pmx_reader.h"
#include <memory>
#include "core/evaluation_model_sources.h"
#include "core/physics_model_sources.h"
#include <type_traits>
#include "io/data_sink.h"
#include <string_view>
#include <chrono>
#include "core/display_options.h"
#include "core/gesture_override.h"
#include "core/editor_camera.h"
#include <optional>
#include <unordered_map>
#include <tuple>
#include <utility>

module mmdm.session;

import mmdm.cpu_render;
import mmdm.edit;
import mmdm.gizmo;
import mmdm.merkle;
import mmdm.model;
import mmdm.motion;
import mmdm.persistent;
import mmdm.text;
import mmdm.types;

namespace mmdm {
namespace values {

namespace {

constexpr MorphCategory kCategories[] = {MorphCategory::System, MorphCategory::Eyebrow, MorphCategory::Eye,
                                         MorphCategory::Mouth, MorphCategory::Other};

bool whole_number(const std::string &text, int *out) {
    if (text.empty() || text.size() > 9)
        return false;
    if (text.size() > 1 && text[0] == '0')
        return false;
    int value = 0;
    for (const char c : text) {
        if (c < '0' || c > '9')
            return false;
        value = value * 10 + (c - '0');
    }
    *out = value;
    return true;
}

//   形态类别那一档写在身份里的那一串：拼法只此一处，解析那一头也拿它比对。
void morph_group_into(TextBuilder &out, int category) { out.literal("morph.").integer(category); }

std::string morph_group_tag(MorphCategory category) {
    TextBuilder out;
    morph_group_into(out, static_cast<int>(category));
    return out.take();
}

bool a_morph_group_tag(const std::string &tag, MorphCategory *out) {
    for (const MorphCategory category : kCategories) {
        if (tag == morph_group_tag(category)) {
            *out = category;
            return true;
        }
    }
    return false;
}

}

const char *row_kind_name(RowKind kind) {
    switch (kind) {
    case RowKind::Model:
        return "model";
    case RowKind::Group:
        return "group";
    case RowKind::Bone:
        return "bone";
    case RowKind::Morph:
        return "morph";
    case RowKind::Camera:
        return "camera";
    case RowKind::Controller:
        return "controller";
    }
    return "model";
}

bool row_kind_named(const std::string &name, RowKind *out) {
    for (const RowKind kind :
         {RowKind::Model, RowKind::Group, RowKind::Bone, RowKind::Morph, RowKind::Camera, RowKind::Controller}) {
        if (name == row_kind_name(kind)) {
            *out = kind;
            return true;
        }
    }
    return false;
}

std::string RowIdentity::text() const {
    TextBuilder out;
    if (kind == RowKind::Model)
        return out.literal("model:").integer(model).take();
    if (model != 0)
        out.literal("model:").integer(model).literal("/");
    out.literal(row_kind_name(kind)).literal(":");
    switch (group) {
    case RowGroup::None:
    case RowGroup::DisplayFrame:
        return out.integer(index).take();
    case RowGroup::Ungrouped:
        return out.literal("ungrouped").take();
    case RowGroup::Controllers:
        return out.literal("controller").take();
    case RowGroup::Morph:
        morph_group_into(out, index);
        return out.take();
    }
    return out.integer(index).take();
}

std::size_t RowIdentityHash::operator()(const RowIdentity &identity) const {
    //   FNV-1a 走过那四格：四个整数，一趟乘加，没有分配。
    std::size_t hash = static_cast<std::size_t>(1469598103934665603ull);
    const int cells[] = {static_cast<int>(identity.kind), identity.index, static_cast<int>(identity.group),
                         identity.model};
    for (const int cell : cells) {
        hash ^= static_cast<std::size_t>(static_cast<unsigned int>(cell));
        hash *= static_cast<std::size_t>(1099511628211ull);
    }
    return hash;
}

std::string row_identity_syntax_text() {
    return "a row is addressed as model:0, bone:<index>, group:<display frame index>,"
           " group:ungrouped, group:morph.<category number>, morph:<index>, controller:<index>, camera:0 (the scene's"
           " own camera lane: a top-level row beside the models), and a row of a later model carries that model's"
           " prefix (model:1/bone:3; model:1 is that model's own row); the number after model: is where that model"
           " stands in the scene's order and never its own number (#3), which state.models pairs with that position";
}

bool parse_row_identity(const std::string &text, RowIdentity *out) {
    RowIdentity identity;
    std::string rest = text;
    const std::size_t slash = rest.find('/');
    if (slash != std::string::npos) {
        const std::string head = rest.substr(0, slash);
        const std::size_t owner_colon = head.find(':');
        if (owner_colon == std::string::npos || head.compare(0, owner_colon, "model") != 0)
            return false;
        if (!whole_number(head.substr(owner_colon + 1), &identity.model))
            return false;
        rest = rest.substr(slash + 1);
    }
    const std::size_t colon = rest.find(':');
    if (colon == std::string::npos)
        return false;
    RowKind kind = RowKind::Model;
    if (!row_kind_named(rest.substr(0, colon), &kind))
        return false;
    const std::string tail = rest.substr(colon + 1);
    if (kind == RowKind::Model) {
        //  模型行自己就是 model:<n>：它的号既是"第几个模型"也是它自己那一格，前缀再写一遍是自相矛盾。
        if (slash != std::string::npos || !whole_number(tail, &identity.index))
            return false;
        identity.kind = kind;
        identity.model = identity.index;
        *out = identity;
        return true;
    }
    identity.kind = kind;
    if (kind == RowKind::Group) {
        int index = 0;
        MorphCategory category = MorphCategory::Unknown;
        if (whole_number(tail, &index)) {
            identity.index = index;
            identity.group = RowGroup::DisplayFrame;
        } else if (a_morph_group_tag(tail, &category)) {
            identity.index = static_cast<int>(category);
            identity.group = RowGroup::Morph;
        } else if (tail == "ungrouped") {
            identity.index = 0;
            identity.group = RowGroup::Ungrouped;
        } else if (tail == "controller") {
            identity.index = 0;
            identity.group = RowGroup::Controllers;
        } else {
            return false;
        }
    } else {
        if (!whole_number(tail, &identity.index))
            return false;
    }
    *out = identity;
    return true;
}

}
}
