#include "session/row_model.h"

#include "core/text_builder.h"

#include <map>
#include <string>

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

RowClass row_class_of(const Row &row) {
    switch (row.identity.kind) {
    case RowKind::Model:
        return RowClass::Model;
    case RowKind::Group:
        if (row.special)
            return RowClass::SpecialFrame;
        switch (row.identity.group) {
        case RowGroup::Ungrouped:
            return RowClass::Ungrouped;
        case RowGroup::Controllers:
            return RowClass::Controllers;
        case RowGroup::Morph:
            return RowClass::MorphCategory;
        case RowGroup::None:
        case RowGroup::DisplayFrame:
            break;
        }
        return RowClass::DisplayFrame;
    case RowKind::Bone:
        return RowClass::Bone;
    case RowKind::Morph:
        return RowClass::Morph;
    case RowKind::Camera:
        return RowClass::Camera;
    case RowKind::Controller:
        return RowClass::Controller;
    }
    return RowClass::Model;
}

bool row_is_aggregate(const Row &row) {
    return row.identity.kind == RowKind::Model || row.identity.kind == RowKind::Group;
}

std::string row_identity_text(RowKind kind, int index, RowGroup group, int model) {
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

std::string RowIdentity::text() const { return row_identity_text(kind, index, group, model); }

std::string row_identity_syntax_text() {
    return "a row is addressed as model:0, bone:<index>, group:<display frame index>,"
           " group:ungrouped, group:morph.<category number>, morph:<index>, controller:<index>, camera:0 (the scene's"
           " own camera lane: a top-level row beside the models), and a row of a later model carries that model's"
           " prefix (model:1/bone:3; model:1 is that model's own row)";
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

void index_rows(RowModel &model) {
    model.at_row.clear();
    model.at_row.reserve(model.rows.size());
    for (std::size_t index = 0; index < model.rows.size(); ++index)
        model.at_row.emplace(model.rows[index].identity, static_cast<int>(index));
}

int row_index_of(const RowModel &model, const RowIdentity &identity) {
    const auto found = model.at_row.find(identity);
    return found == model.at_row.end() ? -1 : found->second;
}

const Row *find_row(const RowModel &model, const RowIdentity &identity) {
    const int at = row_index_of(model, identity);
    return at < 0 ? nullptr : &model.rows[static_cast<std::size_t>(at)];
}

std::vector<int> row_indices_with_ancestors(const RowModel &model, const std::vector<RowIdentity> &identities) {
    std::vector<bool> wanted(model.rows.size(), false);
    for (const RowIdentity &identity : identities) {
        const Row *at = find_row(model, identity);
        while (at != nullptr) {
            const int index = row_index_of(model, at->identity);
            if (index < 0 || wanted[static_cast<std::size_t>(index)])
                break;
            wanted[static_cast<std::size_t>(index)] = true;
            if (!at->parent)
                break;
            at = find_row(model, *at->parent);
        }
    }
    std::vector<int> out;
    for (std::size_t index = 0; index < wanted.size(); ++index) {
        if (wanted[index])
            out.push_back(static_cast<int>(index));
    }
    return out;
}

bool row_holds_a_key(const Row &row, int frame) {
    return std::find(row.key_frames.begin(), row.key_frames.end(), static_cast<FrameIndex>(frame)) !=
           row.key_frames.end();
}

namespace {

//  选择站在哪一份模型上：那一格是模型自己的身份，行身份写的是它在池里的位置，两者只有第一份重合。
int slot_of_model(const EditData &edit, int model_identity) {
    for (std::size_t which = 0; which < edit.models(); ++which) {
        const ModelValue *model = edit.model_at(which);
        if (model != nullptr && model->model_identity() == model_identity)
            return static_cast<int>(which);
    }
    return 0;
}

//  这一份模型里属于这一组名字的那几行（控制器与形态的身份是名字，行身份是号）：按选择里的名字逐个找它自己那一行。
const Row *row_named(const RowModel &model, RowKind kind, int slot, const std::string &name) {
    for (const Row &row : model.rows) {
        if (row.identity.kind == kind && row.identity.model == slot && row.name == name)
            return &row;
    }
    return nullptr;
}

}

std::vector<session::SelectedKey> keys_between(const RowModel &model, const session::SelectedKey &anchor,
                                               const session::SelectedKey &target) {
    std::vector<session::SelectedKey> out;
    int first_row = -1;
    int last_row = -1;
    for (std::size_t at = 0; at < model.rows.size(); ++at) {
        const std::string identity = model.rows[at].identity.text();
        if (identity == anchor.row)
            first_row = static_cast<int>(at);
        if (identity == target.row)
            last_row = static_cast<int>(at);
    }
    if (last_row < 0)
        return out;
    if (first_row < 0)
        return {target};
    const int from_row = first_row < last_row ? first_row : last_row;
    const int to_row = first_row < last_row ? last_row : first_row;
    const FrameIndex from_frame = anchor.frame < target.frame ? anchor.frame : target.frame;
    const FrameIndex to_frame = anchor.frame < target.frame ? target.frame : anchor.frame;
    for (int at = from_row; at <= to_row; ++at) {
        const Row &row = model.rows[static_cast<std::size_t>(at)];
        if (row.identity.kind == RowKind::Model || row.identity.kind == RowKind::Group)
            continue;
        const std::string identity = row.identity.text();
        for (const FrameIndex frame : row.key_frames) {
            if (frame < from_frame || frame > to_frame)
                continue;
            out.push_back(session::SelectedKey{identity, frame});
        }
    }
    return out;
}

SelectionRows selection_rows_of(const EditData &edit, const session::Selection &selection, const RowModel &model) {
    SelectionRows out;
    const bool has_model = edit.models() != 0;
    const int which = has_model ? slot_of_model(edit, selection.model_identity) : 0;
    std::string controller_row;
    std::string morph_row;
    if (has_model) {
        selection.bones.for_each([&](const BoneIndex bone) {
            out.members.push_back(row_identity_text(RowKind::Bone, bone, RowGroup::None, which));
        });
        if (!selection.controller.empty()) {
            const Row *found = row_named(model, RowKind::Controller, which, selection.controller);
            if (found != nullptr) {
                controller_row = found->identity.text();
                out.members.push_back(controller_row);
            }
        }
        selection.morphs.for_each([&](const std::string &name) {
            const Row *found = row_named(model, RowKind::Morph, which, name);
            if (found == nullptr)
                return;
            out.members.push_back(found->identity.text());
            morph_row = found->identity.text();
        });
    }
    if (selection.on_scene_camera) {
        const std::string camera_row = row_identity_text(RowKind::Camera, 0, RowGroup::None, 0);
        out.members.push_back(camera_row);
        out.main = camera_row;
    } else if (!controller_row.empty()) {
        out.main = controller_row;
    } else if (has_model && selection.main_bone() >= 0) {
        out.main = row_identity_text(RowKind::Bone, selection.main_bone(), RowGroup::None, which);
    } else if (!morph_row.empty()) {
        out.main = morph_row;
    } else if (has_model) {
        out.main = row_identity_text(RowKind::Model, which, RowGroup::None, which);
    }
    return out;
}

}
}
