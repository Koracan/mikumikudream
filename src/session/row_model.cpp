#include "session/row_model.h"

#include "io/json_writer.h"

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

bool a_morph_group_tag(const std::string &tag, MorphCategory *out) {
    for (const MorphCategory category : kCategories) {
        if (tag == morph_group_tag(category)) {
            *out = category;
            return true;
        }
    }
    return false;
}

bool known_group_tag(const std::string &tag) {
    MorphCategory category = MorphCategory::Unknown;
    return tag == kUngroupedTag || tag == kControllerGroupTag || a_morph_group_tag(tag, &category);
}

}

std::string morph_group_tag(MorphCategory category) {
    return std::string("morph.") + std::to_string(static_cast<int>(category));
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
        if (row.identity.tag == kUngroupedTag)
            return RowClass::Ungrouped;
        if (row.identity.tag == kControllerGroupTag)
            return RowClass::Controllers;
        {
            MorphCategory category = MorphCategory::Unknown;
            if (a_morph_group_tag(row.identity.tag, &category))
                return RowClass::MorphCategory;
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

std::string row_identity_text(RowKind kind, int index, const std::string &tag, int model) {
    if (kind == RowKind::Model)
        return std::string("model:") + std::to_string(model);
    const std::string head = std::string(row_kind_name(kind)) + ":";
    const std::string own = tag.empty() ? head + std::to_string(index) : head + tag;
    if (model == 0)
        return own;
    return std::string("model:") + std::to_string(model) + "/" + own;
}

std::string RowIdentity::text() const { return row_identity_text(kind, index, tag, model); }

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
            identity.tag.clear();
        } else if (a_morph_group_tag(tail, &category)) {
            identity.index = static_cast<int>(category);
            identity.tag = tail;
        } else if (tail == kUngroupedTag || tail == kControllerGroupTag) {
            identity.index = 0;
            identity.tag = tail;
        } else {
            return false;
        }
    } else {
        if (!whole_number(tail, &identity.index))
            return false;
        identity.tag.clear();
    }
    *out = identity;
    return true;
}

std::vector<int> row_indices_with_ancestors(const std::vector<Row> &rows, const std::vector<std::string> &identities) {
    std::map<std::string, int> index_of;
    for (std::size_t index = 0; index < rows.size(); ++index) {
        const std::string text = rows[index].identity.text();
        index_of.emplace(text, static_cast<int>(index));
    }
    std::vector<bool> wanted(rows.size(), false);
    for (const std::string &identity : identities) {
        std::string cursor = identity;
        while (!cursor.empty()) {
            const auto found = index_of.find(cursor);
            if (found == index_of.end() || wanted[static_cast<std::size_t>(found->second)])
                break;
            wanted[static_cast<std::size_t>(found->second)] = true;
            cursor = rows[static_cast<std::size_t>(found->second)].parent;
        }
    }
    std::vector<int> out;
    for (std::size_t index = 0; index < wanted.size(); ++index) {
        if (wanted[index])
            out.push_back(static_cast<int>(index));
    }
    return out;
}

std::vector<int> row_indices_with_ancestors(const RowModel &model, const std::vector<std::string> &identities) {
    return row_indices_with_ancestors(model.rows, identities);
}

const Row *find_row(const RowModel &model, const RowIdentity &identity) {
    for (const Row &row : model.rows) {
        if (row.identity.text() == identity.text())
            return &row;
    }
    return nullptr;
}

const Row *find_row(const RowModel &model, const std::string &identity_text) {
    RowIdentity identity;
    if (!parse_row_identity(identity_text, &identity))
        return nullptr;
    return find_row(model, identity);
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
            out.members.push_back(row_identity_text(RowKind::Bone, bone, std::string(), which));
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
        const std::string camera_row = row_identity_text(RowKind::Camera, 0, std::string(), 0);
        out.members.push_back(camera_row);
        out.main = camera_row;
    } else if (!controller_row.empty()) {
        out.main = controller_row;
    } else if (has_model && selection.main_bone() >= 0) {
        out.main = row_identity_text(RowKind::Bone, selection.main_bone(), std::string(), which);
    } else if (!morph_row.empty()) {
        out.main = morph_row;
    } else if (has_model) {
        out.main = row_identity_text(RowKind::Model, which, std::string(), which);
    }
    return out;
}

namespace {

std::string frames_json(const std::vector<FrameIndex> &frames) {
    std::string out = "[";
    for (std::size_t index = 0; index < frames.size(); ++index) {
        if (index != 0)
            out += ",";
        out += json::integer(frames[index]);
    }
    out += "]";
    return out;
}

//  形态行的那一格：会 / 不会 / 这一行不是形态行（null）。
std::string picture_json(MorphPicture picture) {
    switch (picture) {
    case MorphPicture::Changes:
        return "true";
    case MorphPicture::DoesNotChange:
        return "false";
    case MorphPicture::NotAMorph:
        break;
    }
    return "null";
}

std::string strings_json(const std::vector<std::string> &values) {
    std::string out = "[";
    for (std::size_t index = 0; index < values.size(); ++index) {
        if (index != 0)
            out += ",";
        out += json::quote(values[index]);
    }
    out += "]";
    return out;
}

std::string row_json(const Row &row) {
    return std::string("{") + json::quote("identity") + ":" + json::quote(row.identity.text()) + "," +
           json::quote("kind") + ":" + json::quote(row_kind_name(row.identity.kind)) + "," + json::quote("name") + ":" +
           json::quote(row.name) + "," + json::quote("level") + ":" + json::integer(row.level) + "," +
           json::quote("parent") + ":" + json::quote(row.parent) + "," + json::quote("special") + ":" +
           (row.special ? "true" : "false") + "," + json::quote("changes_the_picture") + ":" +
           picture_json(row.picture) + "," + json::quote("key_frames") + ":" + frames_json(row.key_frames) + "}";
}

}

std::string row_model_json(const RowModel &model) {
    std::string rows = "[";
    for (std::size_t index = 0; index < model.rows.size(); ++index) {
        if (index != 0)
            rows += ",";
        rows += row_json(model.rows[index]);
    }
    rows += "]";
    std::string out =
        std::string("{") + json::quote("has_model") + ":" + (model.has_model ? "true" : "false") + "," +
        json::quote("roots") + ":" + strings_json(model.roots) + "," + json::quote("rows") + ":" + rows + "," +
        json::quote("rows_total") + ":" + json::integer(static_cast<long long>(model.rows.size())) + "," +
        json::quote("groups") + ":" + json::integer(static_cast<long long>(model.groups)) + "," +
        json::quote("bone_rows") + ":" + json::integer(static_cast<long long>(model.bone_rows)) + "," +
        json::quote("morph_rows") + ":" + json::integer(static_cast<long long>(model.morph_rows)) + "," +
        json::quote("camera_rows") + ":" + json::integer(static_cast<long long>(model.camera_rows)) + "," +
        json::quote("controller_rows") + ":" + json::integer(static_cast<long long>(model.controller_rows)) + "," +
        json::quote("ungrouped_bones") + ":" + json::integer(static_cast<long long>(model.ungrouped_bones)) + "," +
        json::quote("duplicate_bone_items") + ":" + json::integer(static_cast<long long>(model.duplicate_bone_items)) +
        "," + json::quote("morph_items_under_display_frames") + ":" +
        json::integer(static_cast<long long>(model.morph_items_under_display_frames)) + "}";
    return out;
}

}
}
