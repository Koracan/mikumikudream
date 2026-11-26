#include "session/row_model.h"

#include "core/text_builder.h"

#include <map>
#include <string>

namespace mmdm {
namespace values {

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
        if (model.rows[at].identity == anchor.row)
            first_row = static_cast<int>(at);
        if (model.rows[at].identity == target.row)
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
        for (const FrameIndex frame : row.key_frames) {
            if (frame < from_frame || frame > to_frame)
                continue;
            out.push_back(session::SelectedKey{row.identity, frame});
        }
    }
    return out;
}

SelectionRows selection_rows_of(const EditData &edit, const session::Selection &selection, const RowModel &model) {
    SelectionRows out;
    const bool has_model = edit.models() != 0;
    const int which = has_model ? slot_of_model(edit, selection.model_identity) : 0;
    std::optional<RowIdentity> controller_row;
    std::optional<RowIdentity> morph_row;
    if (has_model) {
        selection.bones.for_each([&](const BoneIndex bone) {
            out.members.push_back(RowIdentity{RowKind::Bone, bone, RowGroup::None, which});
        });
        if (!selection.controller.empty()) {
            const Row *found = row_named(model, RowKind::Controller, which, selection.controller);
            if (found != nullptr) {
                controller_row = found->identity;
                out.members.push_back(found->identity);
            }
        }
        selection.morphs.for_each([&](const std::string &name) {
            const Row *found = row_named(model, RowKind::Morph, which, name);
            if (found == nullptr)
                return;
            out.members.push_back(found->identity);
            morph_row = found->identity;
        });
    }
    if (selection.on_scene_camera) {
        const RowIdentity camera_row{RowKind::Camera, 0, RowGroup::None, 0};
        out.members.push_back(camera_row);
        out.main = camera_row;
    } else if (controller_row) {
        out.main = controller_row;
    } else if (has_model && selection.main_bone() >= 0) {
        out.main = RowIdentity{RowKind::Bone, selection.main_bone(), RowGroup::None, which};
    } else if (morph_row) {
        out.main = morph_row;
    } else if (has_model) {
        out.main = RowIdentity{RowKind::Model, which, RowGroup::None, which};
    }
    return out;
}

}
}
