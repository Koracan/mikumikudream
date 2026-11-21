#include "session/row_model.h"

#include "core/env.h"
#include "eval/ik_chains.h"
#include "eval/motion_edit.h"
#include "io/json_writer.h"
#include "session/asset_cache.h"
#include "session/model_assets.h"
#include "session/phase_ledger.h"

#include <algorithm>
#include <cstdio>
#include <cstring>
#include <map>
#include <set>
#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace values {

namespace {

const char *const kUngroupedTag = "ungrouped";
//  控制器那一组的组标签（不是"第几个组"：它像形态的四个类别一样按名字寻址）。
const char *const kControllerGroupTag = "controller";

std::vector<FrameIndex> sorted_frames(std::vector<FrameIndex> frames) {
    std::sort(frames.begin(), frames.end());
    frames.erase(std::unique(frames.begin(), frames.end()), frames.end());
    return frames;
}

std::vector<FrameIndex> union_frames(const std::vector<Row> &rows) {
    std::vector<FrameIndex> out;
    for (const Row &row : rows)
        out.insert(out.end(), row.key_frames.begin(), row.key_frames.end());
    return sorted_frames(std::move(out));
}

template <class Key> std::vector<FrameIndex> key_frames_of(const PersistentKeyMap<Key> &keys) {
    std::vector<FrameIndex> out;
    out.reserve(keys.size());
    keys.for_each([&out](const Key &key) { out.push_back(key.frame); });
    return sorted_frames(std::move(out));
}

std::map<std::string, std::vector<FrameIndex>> bone_track_frames(const MotionValue &motion) {
    std::map<std::string, std::vector<FrameIndex>> out;
    motion.bone_tracks().for_each([&out](const BoneTrackValue &track) {
        std::vector<FrameIndex> &frames = out[track.bone_name];
        const std::vector<FrameIndex> keys = key_frames_of(track.keyframes);
        frames.insert(frames.end(), keys.begin(), keys.end());
    });
    for (auto &entry : out)
        entry.second = sorted_frames(std::move(entry.second));
    return out;
}

std::map<std::string, std::vector<FrameIndex>> morph_track_frames(const MotionValue &motion) {
    std::map<std::string, std::vector<FrameIndex>> out;
    motion.morph_tracks().for_each([&out](const MorphTrackValue &track) {
        std::vector<FrameIndex> &frames = out[track.morph_name];
        const std::vector<FrameIndex> keys = key_frames_of(track.keyframes);
        frames.insert(frames.end(), keys.begin(), keys.end());
    });
    for (auto &entry : out)
        entry.second = sorted_frames(std::move(entry.second));
    return out;
}

std::map<std::string, std::vector<FrameIndex>> ik_track_frames(const MotionValue &motion) {
    std::map<std::string, std::vector<FrameIndex>> out;
    motion.ik_tracks().for_each([&out](const IkTrackValue &track) {
        std::vector<FrameIndex> &frames = out[track.bone_name];
        const std::vector<FrameIndex> keys = key_frames_of(track.keyframes);
        frames.insert(frames.end(), keys.begin(), keys.end());
    });
    for (auto &entry : out)
        entry.second = sorted_frames(std::move(entry.second));
    return out;
}

std::vector<FrameIndex> frames_named(const std::map<std::string, std::vector<FrameIndex>> &tracks,
                                     const std::string &name) {
    const auto found = tracks.find(name);
    return found == tracks.end() ? std::vector<FrameIndex>() : found->second;
}

void append_group(std::vector<Row> &tree, RowModel &counts, Row group, std::vector<Row> children) {
    const std::string identity = group.identity.text();
    group.key_frames = union_frames(children);
    tree.push_back(std::move(group));
    ++counts.groups;
    for (Row &child : children) {
        child.parent = identity;
        tree.push_back(std::move(child));
    }
}

std::string morph_group_tag(MorphCategory category) { return std::string("morph.") + morph_category_name(category); }

bool a_standard_category(MorphCategory category) {
    return category == MorphCategory::System || category == MorphCategory::Eyebrow || category == MorphCategory::Eye ||
           category == MorphCategory::Mouth;
}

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

//  镜头那一行是场景自己的轨：它是顶级行，与每一份模型的模型行平级，不属于池里的任何一份。
Row camera_row(const EditData &edit) {
    Row camera;
    camera.identity = RowIdentity{RowKind::Camera, 0, std::string(), 0};
    camera.name = "camera";
    camera.level = 0;
    std::vector<FrameIndex> frames;
    frames.reserve(edit.camera_keys().size());
    const std::vector<CameraKeyframe> camera_keys = edit.camera_keys().to_a_sequence();
    for (const CameraKeyframe &key : camera_keys)
        frames.push_back(key.frame);
    camera.key_frames = sorted_frames(std::move(frames));
    return camera;
}

bool known_group_tag(const std::string &tag) {
    if (tag == kUngroupedTag || tag == kControllerGroupTag)
        return true;
    for (const MorphCategory category : {MorphCategory::System, MorphCategory::Eyebrow, MorphCategory::Eye,
                                         MorphCategory::Mouth, MorphCategory::Other}) {
        if (tag == morph_group_tag(category))
            return true;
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
    case RowKind::IkGoal:
        return "ik_goal";
    case RowKind::IkSwitch:
        return "ik_switch";
    case RowKind::Controller:
        return "controller";
    }
    return "model";
}

bool row_kind_named(const std::string &name, RowKind *out) {
    for (const RowKind kind : {RowKind::Model, RowKind::Group, RowKind::Bone, RowKind::Morph, RowKind::Camera,
                               RowKind::IkGoal, RowKind::IkSwitch, RowKind::Controller}) {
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
        if (row.identity.tag.rfind("morph.", 0) == 0)
            return RowClass::MorphCategory;
        return RowClass::DisplayFrame;
    case RowKind::Bone:
        return RowClass::Bone;
    case RowKind::Morph:
        return RowClass::Morph;
    case RowKind::Camera:
        return RowClass::Camera;
    case RowKind::IkGoal:
    case RowKind::IkSwitch:
        return RowClass::Ik;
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
    return "a row is addressed as model:0, bone:<index>, ik_goal:<chain>, ik_switch:<chain>, group:<display frame"
           " index>,"
           " group:ungrouped, group:morph.<category>, morph:<index>, controller:<index>, camera:0 (the scene's own"
           " camera lane: a top-level row beside the models), and a row of a later model carries that model's"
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
        if (whole_number(tail, &index)) {
            identity.index = index;
            identity.tag.clear();
        } else if (known_group_tag(tail)) {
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

namespace {

//  一份模型自己那一棵树：模型行在最前，它自己的行从 level 1 起；那几格计数落进 counts。
std::vector<Row> a_model_tree(const EditData &edit, const ParsedAssetCache &assets, int which, RowModel &counts) {
    std::vector<Row> tree;
    const ModelValue *held = edit.model_at(static_cast<std::size_t>(which));
    if (held == nullptr)
        return tree;
    const ModelAsset *asset = asset_of_model(edit, assets, static_cast<std::size_t>(which));
    const DeformSkeleton &skeleton = asset->skeleton;
    const MotionValue &motion = held->motion();

    const std::map<std::string, std::vector<FrameIndex>> bone_keys = bone_track_frames(motion);
    const std::map<std::string, std::vector<FrameIndex>> morph_keys = morph_track_frames(motion);
    const std::map<std::string, std::vector<FrameIndex>> ik_keys = ik_track_frames(motion);

    const RowIdentity model_identity = RowIdentity{RowKind::Model, which, std::string(), which};
    const std::string model_text = model_identity.text();

    std::vector<bool> in_a_frame(skeleton.bones.size(), false);
    std::vector<bool> already_row(skeleton.bones.size(), false);

    for (std::size_t frame_index = 0; frame_index < asset->display_frames.size(); ++frame_index) {
        const DisplayFrame &frame = asset->display_frames[frame_index];
        Row group;
        group.identity = RowIdentity{RowKind::Group, static_cast<int>(frame_index), std::string(), which};
        group.name = frame.name;
        group.level = 1;
        group.parent = model_text;
        group.special = frame.special;
        std::vector<Row> children;
        for (const DisplayFrameItem &item : frame.items) {
            if (item.type == DisplayFrameItemType::Morph) {
                ++counts.morph_items_under_display_frames;
                continue;
            }
            if (item.type != DisplayFrameItemType::Bone || item.bone < 0 ||
                static_cast<std::size_t>(item.bone) >= skeleton.bones.size())
                continue;
            const std::size_t slot = static_cast<std::size_t>(item.bone);
            in_a_frame[slot] = true;
            if (already_row[slot]) {
                ++counts.duplicate_bone_items;
                continue;
            }
            already_row[slot] = true;
            const Bone &bone = skeleton.bones[slot];
            Row child;
            child.identity = RowIdentity{RowKind::Bone, item.bone, std::string(), which};
            child.name = bone.name;
            child.level = 2;
            child.key_frames = frames_named(bone_keys, bone.name);
            children.push_back(std::move(child));
        }
        append_group(tree, counts, std::move(group), std::move(children));
    }

    std::vector<Row> ungrouped;
    for (std::size_t slot = 0; slot < skeleton.bones.size(); ++slot) {
        if (in_a_frame[slot])
            continue;
        const Bone &bone = skeleton.bones[slot];
        Row child;
        child.identity =
            RowIdentity{RowKind::Bone, bone.index >= 0 ? bone.index : static_cast<int>(slot), std::string(), which};
        child.name = bone.name;
        child.level = 2;
        child.key_frames = frames_named(bone_keys, bone.name);
        ungrouped.push_back(std::move(child));
    }
    counts.ungrouped_bones = ungrouped.size();
    if (!ungrouped.empty()) {
        Row group;
        group.identity = RowIdentity{RowKind::Group, 0, std::string(kUngroupedTag), which};
        group.name = "ungrouped";
        group.level = 1;
        group.parent = model_text;
        append_group(tree, counts, std::move(group), std::move(ungrouped));
    }

    std::vector<MorphCategory> categories = {MorphCategory::System, MorphCategory::Eyebrow, MorphCategory::Eye,
                                             MorphCategory::Mouth};
    for (const Morph &morph : asset->morphs) {
        if (!a_standard_category(morph.category) &&
            std::find(categories.begin(), categories.end(), MorphCategory::Other) == categories.end())
            categories.push_back(MorphCategory::Other);
    }
    for (const MorphCategory category : categories) {
        std::vector<Row> children;
        for (std::size_t index = 0; index < asset->morphs.size(); ++index) {
            const Morph &morph = asset->morphs[index];
            const bool belongs =
                category == MorphCategory::Other ? !a_standard_category(morph.category) : morph.category == category;
            if (!belongs)
                continue;
            Row child;
            child.identity = RowIdentity{RowKind::Morph, static_cast<int>(index), std::string(), which};
            child.name = morph.name;
            child.level = 2;
            child.picture =
                morph_type_changes_picture(morph.type) ? MorphPicture::Changes : MorphPicture::DoesNotChange;
            child.key_frames = frames_named(morph_keys, morph.name);
            children.push_back(std::move(child));
            ++counts.morph_rows;
        }
        Row group;
        group.identity = RowIdentity{RowKind::Group, 0, morph_group_tag(category), which};
        group.name = morph_category_name(category);
        group.level = 1;
        group.parent = model_text;
        append_group(tree, counts, std::move(group), std::move(children));
    }

    std::map<std::string, std::vector<FrameIndex>> controller_keys;
    motion.controller_tracks().for_each([&controller_keys](const ControllerTrackValue &track) {
        controller_keys[track.name] = key_frames_of(track.keyframes);
    });
    //   一条链的目标已经由那条链的目标行说了，这里不再出第二行：这一组只留没有链认领的那些（极向量与
    //   任何仍然独立的控制器轨），它们在别处没有行可点。
    std::set<std::string> goal_controllers;
    {
        IkChainPlan planned;
        std::string problem;
        if (ik_plan_chains(skeleton, planned, problem)) {
            IkChainList chains;
            ik_chains_of(planned, chains);
            for (const IkChain &chain : chains.chains)
                goal_controllers.insert(chain.goal);
        }
    }
    {
        //   控制器的身份是它的名字（0029），值住在它自己那一份里；名字同时是一根骨的那几条不进这一组，
        //   它们仍然只是骨那一行（值住在骨键里，不在控制器自己那份）。
        std::vector<Row> children;
        for (std::size_t slot = 0; slot < motion.controller_tracks().size(); ++slot) {
            const ControllerTrackValue &track = motion.controller_tracks().at(slot);
            if (locate_controller(skeleton, motion, track.name).kind != ControllerKind::Controller)
                continue;
            if (goal_controllers.count(track.name) != 0)
                continue;
            Row child;
            child.identity = RowIdentity{RowKind::Controller, static_cast<int>(slot), std::string(), which};
            child.name = track.name;
            child.level = 2;
            child.key_frames = frames_named(controller_keys, track.name);
            children.push_back(std::move(child));
            ++counts.controller_rows;
        }
        if (!children.empty()) {
            Row group;
            group.identity = RowIdentity{RowKind::Group, 0, std::string(kControllerGroupTag), which};
            group.name = "controllers";
            group.level = 1;
            group.parent = model_text;
            append_group(tree, counts, std::move(group), std::move(children));
        }
    }

    //   每条链两行：目标那一行带它的值那一份的帧（骨键或控制器轨道），开关那一行带它那根骨的 ik 轨的帧。
    {
        IkChainPlan plan;
        std::string problem;
        if (ik_plan_chains(skeleton, plan, problem)) {
            IkChainList chains;
            ik_chains_of(plan, chains);
            for (std::size_t slot = 0; slot < chains.chains.size(); ++slot) {
                const IkChain &chain = chains.chains[slot];
                Row goal;
                goal.identity = RowIdentity{RowKind::IkGoal, static_cast<int>(slot), std::string(), which};
                goal.name = chain.name;
                goal.level = 1;
                goal.parent = model_text;
                goal.key_frames = chain.goal_home == IkGoalKind::kBone ? frames_named(bone_keys, chain.goal)
                                                                       : frames_named(controller_keys, chain.goal);
                tree.push_back(std::move(goal));
                ++counts.ik_rows;
                Row toggle;
                toggle.identity = RowIdentity{RowKind::IkSwitch, static_cast<int>(slot), std::string(), which};
                toggle.name = chain.switch_bone;
                toggle.level = 1;
                toggle.parent = model_text;
                toggle.key_frames = frames_named(ik_keys, chain.switch_bone);
                tree.push_back(std::move(toggle));
                ++counts.ik_rows;
            }
        }
    }

    for (const Row &row : tree) {
        if (row.identity.kind == RowKind::Bone)
            ++counts.bone_rows;
    }

    Row model_row;
    model_row.identity = model_identity;
    //   模型行显示的是身份加名字：与窗口那一侧同一个拼法，不是第二套。
    model_row.name = model_label_text(held->model_identity(), asset->name);
    model_row.level = 0;
    model_row.key_frames = union_frames(tree);
    tree.insert(tree.begin(), std::move(model_row));
    return tree;
}

}

RowModel build_row_model(const EditData &edit, const ParsedAssetCache &assets) {
    //  拼一份行模型只在这一处：相位账里那一格量的就是它，读者因此数得出"这一版一共拼了几份"。
    PhaseTimer timer(Phase::RowModel);
    RowModel model;
    model.has_model = edit.models() != 0;
    //  镜头那一行是场景自己的轨：它站在顶级，与每一份模型的模型行平级。
    Row camera = camera_row(edit);
    model.roots.push_back(camera.identity.text());
    model.rows.push_back(std::move(camera));
    ++model.camera_rows;
    for (std::size_t which = 0; which < edit.models(); ++which) {
        std::vector<Row> tree = a_model_tree(edit, assets, static_cast<int>(which), model);
        model.roots.push_back(tree.front().identity.text());
        for (Row &row : tree)
            model.rows.push_back(std::move(row));
    }
    return model;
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
        json::quote("ik_rows") + ":" + json::integer(static_cast<long long>(model.ik_rows)) + "," +
        json::quote("controller_rows") + ":" + json::integer(static_cast<long long>(model.controller_rows)) + "," +
        json::quote("ungrouped_bones") + ":" + json::integer(static_cast<long long>(model.ungrouped_bones)) + "," +
        json::quote("duplicate_bone_items") + ":" + json::integer(static_cast<long long>(model.duplicate_bone_items)) +
        "," + json::quote("morph_items_under_display_frames") + ":" +
        json::integer(static_cast<long long>(model.morph_items_under_display_frames)) + "}";
    return out;
}

}
}
