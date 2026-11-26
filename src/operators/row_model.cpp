#include "operators/row_model.h"

#include "eval/motion_edit.h"
#include "core/text_builder.h"
#include "operators/answer.h"
#include "operators/derived_store.h"
#include "operators/operator.h"
#include "operators/registry.h"
#include "session/phase_ledger.h"

#include <algorithm>
#include <map>
#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace operators {

namespace {

std::vector<FrameIndex> sorted_frames(std::vector<FrameIndex> frames) {
    std::sort(frames.begin(), frames.end());
    frames.erase(std::unique(frames.begin(), frames.end()), frames.end());
    return frames;
}

//   A group row carries its children's frames, a model row carries its tree's: one frame is on it while any leaf
//   below still holds that frame.
std::vector<FrameIndex> union_frames(const std::vector<values::Row> &rows) {
    std::vector<FrameIndex> out;
    for (const values::Row &row : rows)
        out.insert(out.end(), row.key_frames.begin(), row.key_frames.end());
    return sorted_frames(std::move(out));
}

template <class Key> std::vector<FrameIndex> key_frames_of(const PersistentKeyMap<Key> &keys) {
    std::vector<FrameIndex> out;
    out.reserve(keys.size());
    keys.for_each([&out](const Key &key) { out.push_back(key.frame); });
    return sorted_frames(std::move(out));
}

//   A row's name is its track's name, so two bones of one model that carry one name share one track and one set of
//   frames. Which cell a track is named by is the only thing the three families differ in.
template <class Tracks, class Name>
std::map<std::string, std::vector<FrameIndex>> track_frames(const Tracks &tracks, Name name_of) {
    std::map<std::string, std::vector<FrameIndex>> out;
    tracks.for_each([&out, &name_of](const auto &track) {
        std::vector<FrameIndex> &frames = out[name_of(track)];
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

//   A group row is there to fold what stands under it, so a group that folds fewer than two rows is not a row at all:
//   nothing where it holds nothing, and the one row it holds in its own place where it holds one.
void append_group(std::vector<values::Row> &tree, values::RowModel &counts, values::Row group,
                  std::vector<values::Row> children) {
    if (children.empty())
        return;
    if (children.size() == 1) {
        values::Row only = std::move(children.front());
        only.level = group.level;
        only.parent = group.parent;
        tree.push_back(std::move(only));
        return;
    }
    const values::RowIdentity identity = group.identity;
    group.key_frames = union_frames(children);
    tree.push_back(std::move(group));
    ++counts.groups;
    for (values::Row &child : children) {
        child.parent = identity;
        tree.push_back(std::move(child));
    }
}

bool a_standard_category(MorphCategory category) {
    return category == MorphCategory::System || category == MorphCategory::Eyebrow || category == MorphCategory::Eye ||
           category == MorphCategory::Mouth;
}

//   The camera lane is the scene's own track: a top-level row beside each model's own row, belonging to none of them.
values::Row camera_row(const EditData &edit) {
    values::Row camera;
    camera.identity = values::RowIdentity{values::RowKind::Camera, 0, values::RowGroup::None, 0};
    camera.name = "camera";
    camera.level = 0;
    std::vector<FrameIndex> frames;
    const std::vector<CameraKeyframe> camera_keys = edit.camera_keys().to_a_sequence();
    frames.reserve(camera_keys.size());
    for (const CameraKeyframe &key : camera_keys)
        frames.push_back(key.frame);
    camera.key_frames = sorted_frames(std::move(frames));
    return camera;
}

//   One model's own tree: the model row first, its own rows from level 1, and the counts fall into the answer. A model
//   whose record names no file this run could parse keeps its own row and no children: nothing names its bones.
std::vector<values::Row> a_model_tree(const EditData &edit, int which, const ModelAsset *asset,
                                      values::RowModel &counts) {
    std::vector<values::Row> tree;
    const ModelValue *held = edit.model_at(static_cast<std::size_t>(which));
    if (held == nullptr)
        return tree;
    const values::RowIdentity model_identity{values::RowKind::Model, which, values::RowGroup::None, which};
    const MotionValue &motion = held->motion();

    if (asset != nullptr) {
        const DeformSkeleton &skeleton = asset->skeleton;
        const std::map<std::string, std::vector<FrameIndex>> bone_keys =
            track_frames(motion.bone_tracks(), [](const BoneTrackValue &track) { return track.bone_name; });
        const std::map<std::string, std::vector<FrameIndex>> morph_keys =
            track_frames(motion.morph_tracks(), [](const MorphTrackValue &track) { return track.morph_name; });

        std::vector<bool> in_a_frame(skeleton.bones.size(), false);
        std::vector<bool> already_row(skeleton.bones.size(), false);

        for (std::size_t frame_index = 0; frame_index < asset->display_frames.size(); ++frame_index) {
            const DisplayFrame &frame = asset->display_frames[frame_index];
            values::Row group;
            group.identity = values::RowIdentity{values::RowKind::Group, static_cast<int>(frame_index),
                                                 values::RowGroup::DisplayFrame, which};
            group.name = frame.name;
            group.level = 1;
            group.parent = model_identity;
            group.special = frame.special;
            std::vector<values::Row> children;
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
                values::Row child;
                child.identity = values::RowIdentity{values::RowKind::Bone, item.bone, values::RowGroup::None, which};
                child.name = bone.name;
                child.level = 2;
                child.key_frames = frames_named(bone_keys, bone.name);
                children.push_back(std::move(child));
            }
            append_group(tree, counts, std::move(group), std::move(children));
        }

        std::vector<values::Row> ungrouped;
        for (std::size_t slot = 0; slot < skeleton.bones.size(); ++slot) {
            if (in_a_frame[slot])
                continue;
            const Bone &bone = skeleton.bones[slot];
            values::Row child;
            child.identity =
                values::RowIdentity{values::RowKind::Bone, bone.index >= 0 ? bone.index : static_cast<int>(slot),
                                    values::RowGroup::None, which};
            child.name = bone.name;
            child.level = 2;
            child.key_frames = frames_named(bone_keys, bone.name);
            ungrouped.push_back(std::move(child));
        }
        counts.ungrouped_bones = ungrouped.size();
        if (!ungrouped.empty()) {
            values::Row group;
            group.identity = values::RowIdentity{values::RowKind::Group, 0, values::RowGroup::Ungrouped, which};
            group.name = "ungrouped";
            group.level = 1;
            group.parent = model_identity;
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
            std::vector<values::Row> children;
            for (std::size_t index = 0; index < asset->morphs.size(); ++index) {
                const Morph &morph = asset->morphs[index];
                const bool belongs = category == MorphCategory::Other ? !a_standard_category(morph.category)
                                                                      : morph.category == category;
                if (!belongs)
                    continue;
                values::Row child;
                child.identity =
                    values::RowIdentity{values::RowKind::Morph, static_cast<int>(index), values::RowGroup::None, which};
                child.name = morph.name;
                child.level = 2;
                child.picture = morph_type_changes_picture(morph.type) ? values::MorphPicture::Changes
                                                                       : values::MorphPicture::DoesNotChange;
                child.key_frames = frames_named(morph_keys, morph.name);
                children.push_back(std::move(child));
                ++counts.morph_rows;
            }
            values::Row group;
            group.identity =
                values::RowIdentity{values::RowKind::Group, static_cast<int>(category), values::RowGroup::Morph, which};
            group.level = 1;
            group.parent = model_identity;
            append_group(tree, counts, std::move(group), std::move(children));
        }

        std::map<std::string, std::vector<FrameIndex>> controller_keys;
        motion.controller_tracks().for_each([&controller_keys](const ControllerTrackValue &track) {
            controller_keys[track.name] = key_frames_of(track.keyframes);
        });
        //   The plan is what says which controllers this model carries: every one it names has its row here, whether a
        //   chain's goal or a pole, and a controller's identity is its name; the frames are the ones the motion wrote,
        //   and none until it writes the first one.
        PlannedControllers controllers;
        if (const ChainPlanLookup planned = chains_planned_for(*asset); planned.plan != nullptr)
            planned_controllers(*planned.plan, controllers);
        {
            std::vector<values::Row> children;
            for (std::size_t at = 0; at < controllers.size(); ++at) {
                const std::string &name = controllers[at].name;
                values::Row child;
                child.identity = values::RowIdentity{values::RowKind::Controller, static_cast<int>(at),
                                                     values::RowGroup::None, which};
                child.name = name;
                child.level = 2;
                child.key_frames = frames_named(controller_keys, name);
                children.push_back(std::move(child));
                ++counts.controller_rows;
            }
            if (!children.empty()) {
                values::Row group;
                group.identity = values::RowIdentity{values::RowKind::Group, 0, values::RowGroup::Controllers, which};
                group.name = "controllers";
                group.level = 1;
                group.parent = model_identity;
                append_group(tree, counts, std::move(group), std::move(children));
            }
        }

        for (const values::Row &row : tree) {
            if (row.identity.kind == values::RowKind::Bone)
                ++counts.bone_rows;
        }
    }

    values::Row model_row;
    model_row.identity = model_identity;
    model_row.name = model_label_text(held->model_identity(), asset != nullptr ? asset->name : std::string());
    model_row.level = 0;
    model_row.key_frames = union_frames(tree);
    tree.insert(tree.begin(), std::move(model_row));
    return tree;
}

//   The other half of the key: the identity of every asset these rows were spelled from, in model order. It is the
//   file on disk (path, bytes, when it was written) and not the value that named it, and a model this run could not
//   parse spells none - so a file that appears or is replaced under the same path moves this cell.
std::string asset_cell_of(const EditData &edit) {
    TextBuilder cell;
    for (std::size_t index = 0; index < edit.models(); index++) {
        const ModelAsset *asset = asset_of(edit, index);
        if (index != 0)
            cell.literal("|");
        cell.literal(asset != nullptr ? asset->key.text() : std::string("-"));
    }
    return cell.take();
}

}

const values::RowModel &rows_of(const EditData &edit) {
    DerivedStore &derived = derived_store();
    //   The assets are bound before the key is read: a file that changed under this value is not a change of the
    //   value, and only this step notices it.
    bind_assets(edit);
    const std::string assets = asset_cell_of(edit);
    const Identity version = edit.identity();
    if (!derived.rows_still_answer(version, assets)) {
        values::RowModel rows;
        {
            values::PhaseTimer timer(values::Phase::RowModel);
            rows.has_model = edit.models() != 0;
            values::Row camera = camera_row(edit);
            rows.roots.push_back(camera.identity);
            rows.rows.push_back(std::move(camera));
            ++rows.camera_rows;
            for (std::size_t which = 0; which < edit.models(); ++which) {
                std::vector<values::Row> tree =
                    a_model_tree(edit, static_cast<int>(which), asset_of(edit, which), rows);
                if (tree.empty())
                    continue;
                rows.roots.push_back(tree.front().identity);
                for (values::Row &row : tree)
                    rows.rows.push_back(std::move(row));
            }
            values::index_rows(rows);
        }
        derived.hold_rows(version, assets, std::move(rows));
    }
    return derived.row_model.rows;
}

namespace {

//   The rows this value shows, as the values they are: the roots in the order they stand in, then every row with its
//   identity, its kind, its name, its level, its parent, whether it is a special frame, whether a weight on it changes
//   the picture (said by morph rows alone; null on any other), the frames it holds a key on, and the counts of what the
//   rows stand for.
void write_rows_data(OperatorData &data, const values::RowModel &rows) {
    data.key("has_model").truth(rows.has_model);
    data.key("roots").begin_array();
    for (const values::RowIdentity &root : rows.roots)
        data.text(root.text());
    data.end_array();
    data.key("rows").begin_array();
    for (const values::Row &row : rows.rows) {
        data.begin_object();
        data.key("identity").text(row.identity.text());
        data.key("kind").text(values::row_kind_name(row.identity.kind));
        data.key("name").text(row.name);
        data.key("level").integer(row.level);
        data.key("parent").text(row.parent ? row.parent->text() : std::string());
        data.key("special").truth(row.special);
        data.key("changes_the_picture");
        switch (row.picture) {
        case values::MorphPicture::Changes:
            data.truth(true);
            break;
        case values::MorphPicture::DoesNotChange:
            data.truth(false);
            break;
        case values::MorphPicture::NotAMorph:
            data.null();
            break;
        }
        data.key("key_frames").begin_array();
        for (const FrameIndex frame : row.key_frames)
            data.integer(static_cast<long long>(frame));
        data.end_array();
        data.end_object();
    }
    data.end_array();
    data.key("rows_total").integer(static_cast<long long>(rows.rows.size()));
    data.key("groups").integer(static_cast<long long>(rows.groups));
    data.key("bone_rows").integer(static_cast<long long>(rows.bone_rows));
    data.key("morph_rows").integer(static_cast<long long>(rows.morph_rows));
    data.key("camera_rows").integer(static_cast<long long>(rows.camera_rows));
    data.key("controller_rows").integer(static_cast<long long>(rows.controller_rows));
    data.key("ungrouped_bones").integer(static_cast<long long>(rows.ungrouped_bones));
    data.key("duplicate_bone_items").integer(static_cast<long long>(rows.duplicate_bone_items));
    data.key("morph_items_under_display_frames").integer(static_cast<long long>(rows.morph_items_under_display_frames));
}

//   The rows the declaration is written from: one morph row and one bone row, so the cell a morph row alone says is
//   declared beside the null every other row writes there.
values::RowModel a_declared_row_model() {
    values::RowModel rows;
    rows.has_model = true;
    values::Row morph;
    morph.identity = values::RowIdentity{values::RowKind::Morph, 0, values::RowGroup::None, 0};
    morph.name = "morph";
    morph.level = 2;
    morph.parent = values::RowIdentity{values::RowKind::Model, 0, values::RowGroup::None, 0};
    morph.picture = values::MorphPicture::Changes;
    morph.key_frames.push_back(0);
    values::Row bone;
    bone.identity = values::RowIdentity{values::RowKind::Bone, 0, values::RowGroup::None, 0};
    bone.name = "bone";
    bone.level = 2;
    bone.key_frames.push_back(0);
    rows.roots.push_back(morph.identity);
    rows.rows.push_back(std::move(morph));
    rows.rows.push_back(std::move(bone));
    values::index_rows(rows);
    return rows;
}

Answer rows_this_value_shows(const Params &, OperatorData data, const EditData &edit, const session::View &,
                             const session::EditStack &) {
    write_rows_data(data, rows_of(edit));
    Answer answer;
    return answer;
}

//   The face and the purity are read off the implementation, never written in a declaration: these two lines are what
//   proves it.
static_assert(writes_of_implementation<decltype(&rows_this_value_shows)>.empty());
static_assert(!touches_state_of_implementation<decltype(&rows_this_value_shows)>);

}

void register_rows_family() {
    Operator rows{"row_model", OperatorVisibility::Visible};
    rows.set_implementation(rows_this_value_shows);
    rows.summary =
        "the row model of this session, read now: one row per model / display-frame group / ungrouped group / morph"
        " category / morph / camera / controller (the controllers group holds every controller the plan names - a"
        " chain's goal and its pole - one row each; a controller that is also a bone is only its bone row), each with its"
        " stable identity,"
        " its display name, its level and the frames it holds a key on. A group row stands only where it folds two rows"
        " or more: the one row a group would fold takes that group's place and level. It renders every model of the"
        " session and the"
        " scene's own camera lane: the camera row and one row per model sit at the top level, and a later model's rows"
        " carry its prefix (model:1/bone:3) while the first model's keep the spelling they always had (bone:3). A morph"
        " category group is addressed by its category number (group:morph.2) and carries no name of its own; the window"
        " names it. Rows"
        " are addressed by identity, not by visible position, and each morph row answers, for its own kind, whether a"
        " weight on it changes the picture";
    rows.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_rows_data(data, a_declared_row_model());
    };
    add_operator(rows);
}

}
}
