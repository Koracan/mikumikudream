#include "operators/row_model.h"

#include "eval/motion_edit.h"
#include "operators/answer.h"
#include "operators/derived_store.h"
#include "operators/operator.h"
#include "operators/registry.h"
#include "session/phase_ledger.h"

#include <algorithm>
#include <map>
#include <set>
#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace operators {

namespace {

const char *const kUngroupedTag = "ungrouped";
const char *const kControllerGroupTag = "controller";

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

void append_group(std::vector<values::Row> &tree, values::RowModel &counts, values::Row group,
                  std::vector<values::Row> children) {
    const std::string identity = group.identity.text();
    group.key_frames = union_frames(children);
    tree.push_back(std::move(group));
    ++counts.groups;
    for (values::Row &child : children) {
        child.parent = identity;
        tree.push_back(std::move(child));
    }
}

std::string morph_group_tag(MorphCategory category) { return std::string("morph.") + morph_category_name(category); }

bool a_standard_category(MorphCategory category) {
    return category == MorphCategory::System || category == MorphCategory::Eyebrow || category == MorphCategory::Eye ||
           category == MorphCategory::Mouth;
}

//   The camera lane is the scene's own track: a top-level row beside each model's own row, belonging to none of them.
values::Row camera_row(const EditData &edit) {
    values::Row camera;
    camera.identity = values::RowIdentity{values::RowKind::Camera, 0, std::string(), 0};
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
    const values::RowIdentity model_identity{values::RowKind::Model, which, std::string(), which};
    const std::string model_text = model_identity.text();
    const MotionValue &motion = held->motion();

    if (asset != nullptr) {
        const DeformSkeleton &skeleton = asset->skeleton;
        const std::map<std::string, std::vector<FrameIndex>> bone_keys =
            track_frames(motion.bone_tracks(), [](const BoneTrackValue &track) { return track.bone_name; });
        const std::map<std::string, std::vector<FrameIndex>> morph_keys =
            track_frames(motion.morph_tracks(), [](const MorphTrackValue &track) { return track.morph_name; });
        const std::map<std::string, std::vector<FrameIndex>> ik_keys =
            track_frames(motion.ik_tracks(), [](const IkTrackValue &track) { return track.bone_name; });

        std::vector<bool> in_a_frame(skeleton.bones.size(), false);
        std::vector<bool> already_row(skeleton.bones.size(), false);

        for (std::size_t frame_index = 0; frame_index < asset->display_frames.size(); ++frame_index) {
            const DisplayFrame &frame = asset->display_frames[frame_index];
            values::Row group;
            group.identity =
                values::RowIdentity{values::RowKind::Group, static_cast<int>(frame_index), std::string(), which};
            group.name = frame.name;
            group.level = 1;
            group.parent = model_text;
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
                child.identity = values::RowIdentity{values::RowKind::Bone, item.bone, std::string(), which};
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
            child.identity = values::RowIdentity{
                values::RowKind::Bone, bone.index >= 0 ? bone.index : static_cast<int>(slot), std::string(), which};
            child.name = bone.name;
            child.level = 2;
            child.key_frames = frames_named(bone_keys, bone.name);
            ungrouped.push_back(std::move(child));
        }
        counts.ungrouped_bones = ungrouped.size();
        if (!ungrouped.empty()) {
            values::Row group;
            group.identity = values::RowIdentity{values::RowKind::Group, 0, std::string(kUngroupedTag), which};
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
            std::vector<values::Row> children;
            for (std::size_t index = 0; index < asset->morphs.size(); ++index) {
                const Morph &morph = asset->morphs[index];
                const bool belongs = category == MorphCategory::Other ? !a_standard_category(morph.category)
                                                                      : morph.category == category;
                if (!belongs)
                    continue;
                values::Row child;
                child.identity =
                    values::RowIdentity{values::RowKind::Morph, static_cast<int>(index), std::string(), which};
                child.name = morph.name;
                child.level = 2;
                child.picture = morph_type_changes_picture(morph.type) ? values::MorphPicture::Changes
                                                                       : values::MorphPicture::DoesNotChange;
                child.key_frames = frames_named(morph_keys, morph.name);
                children.push_back(std::move(child));
                ++counts.morph_rows;
            }
            values::Row group;
            group.identity = values::RowIdentity{values::RowKind::Group, 0, morph_group_tag(category), which};
            group.name = morph_category_name(category);
            group.level = 1;
            group.parent = model_text;
            append_group(tree, counts, std::move(group), std::move(children));
        }

        std::map<std::string, std::vector<FrameIndex>> controller_keys;
        motion.controller_tracks().for_each([&controller_keys](const ControllerTrackValue &track) {
            controller_keys[track.name] = key_frames_of(track.keyframes);
        });
        //   A chain's goal is already that chain's goal row, so it is not a second row here: this group carries the
        //   controllers no chain owns (the poles, and any track still standing on its own), which have no other row.
        std::set<std::string> goal_controllers;
        {
            const ChainPlanLookup planned = chains_planned_for(*asset);
            if (planned.plan != nullptr) {
                IkChainList chains;
                ik_chains_of(*planned.plan, chains);
                for (const IkChain &chain : chains.chains)
                    goal_controllers.insert(chain.goal);
            }
        }
        {
            //   A controller's identity is its name, and the value lives in its own track. A name that is also a bone
            //   stays one bone row: its value lives in the bone keys, not in a controller track.
            std::vector<values::Row> children;
            for (std::size_t slot = 0; slot < motion.controller_tracks().size(); ++slot) {
                const ControllerTrackValue &track = motion.controller_tracks().at(slot);
                if (locate_controller(skeleton, motion, track.name).kind != ControllerKind::Controller)
                    continue;
                if (goal_controllers.count(track.name) != 0)
                    continue;
                values::Row child;
                child.identity =
                    values::RowIdentity{values::RowKind::Controller, static_cast<int>(slot), std::string(), which};
                child.name = track.name;
                child.level = 2;
                child.key_frames = frames_named(controller_keys, track.name);
                children.push_back(std::move(child));
                ++counts.controller_rows;
            }
            if (!children.empty()) {
                values::Row group;
                group.identity =
                    values::RowIdentity{values::RowKind::Group, 0, std::string(kControllerGroupTag), which};
                group.name = "controllers";
                group.level = 1;
                group.parent = model_text;
                append_group(tree, counts, std::move(group), std::move(children));
            }
        }

        //   Two rows per chain: the goal row carries the frames its own value holds (that bone's keys or that
        //   controller's track), and the switch row carries the frames of the IK track of the bone the chain names.
        {
            const ChainPlanLookup planned = chains_planned_for(*asset);
            if (planned.plan != nullptr) {
                IkChainList chains;
                ik_chains_of(*planned.plan, chains);
                for (std::size_t slot = 0; slot < chains.chains.size(); ++slot) {
                    const IkChain &chain = chains.chains[slot];
                    values::Row goal;
                    goal.identity =
                        values::RowIdentity{values::RowKind::IkGoal, static_cast<int>(slot), std::string(), which};
                    goal.name = chain.name;
                    goal.level = 1;
                    goal.parent = model_text;
                    goal.key_frames = chain.goal_home == IkGoalKind::kBone ? frames_named(bone_keys, chain.goal)
                                                                           : frames_named(controller_keys, chain.goal);
                    tree.push_back(std::move(goal));
                    ++counts.ik_rows;
                    values::Row toggle;
                    toggle.identity =
                        values::RowIdentity{values::RowKind::IkSwitch, static_cast<int>(slot), std::string(), which};
                    toggle.name = chain.switch_bone;
                    toggle.level = 1;
                    toggle.parent = model_text;
                    toggle.key_frames = frames_named(ik_keys, chain.switch_bone);
                    tree.push_back(std::move(toggle));
                    ++counts.ik_rows;
                }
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
    std::string cell;
    for (std::size_t index = 0; index < edit.models(); index++) {
        const ModelAsset *asset = asset_of(edit, index);
        if (index != 0)
            cell += "|";
        cell += asset != nullptr ? asset->key.text() : std::string("-");
    }
    return cell;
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
            rows.roots.push_back(camera.identity.text());
            rows.rows.push_back(std::move(camera));
            ++rows.camera_rows;
            for (std::size_t which = 0; which < edit.models(); ++which) {
                std::vector<values::Row> tree =
                    a_model_tree(edit, static_cast<int>(which), asset_of(edit, which), rows);
                if (tree.empty())
                    continue;
                rows.roots.push_back(tree.front().identity.text());
                for (values::Row &row : tree)
                    rows.rows.push_back(std::move(row));
            }
        }
        derived.hold_rows(version, assets, std::move(rows));
    }
    return derived.row_model.rows;
}

ChainRow chain_row_of(const EditData &edit, const values::RowIdentity &identity) {
    ChainRow out;
    out.model = static_cast<std::size_t>(identity.model);
    bind_assets(edit);
    const ModelAsset *asset = asset_of(edit, out.model);
    if (asset == nullptr) {
        out.problem = "the row names model " + std::to_string(out.model) + ", which names no file this session parsed";
        return out;
    }
    const ChainPlanLookup planned = chains_planned_for(*asset);
    if (planned.plan == nullptr) {
        out.problem = "this model's own IK cannot be read as chains: " + planned.problem;
        return out;
    }
    IkChainList chains;
    ik_chains_of(*planned.plan, chains);
    if (identity.index < 0 || static_cast<std::size_t>(identity.index) >= chains.chains.size()) {
        out.problem = "the row names chain #" + std::to_string(identity.index) + ", and this model carries " +
                      std::to_string(chains.chains.size()) + " chain(s)";
        return out;
    }
    out.ik_chain = chains.chains[static_cast<std::size_t>(identity.index)];
    out.is_switch = identity.kind == values::RowKind::IkSwitch;
    std::size_t same_name = 0;
    for (const IkChain &one : chains.chains) {
        if (one.name == out.ik_chain.name)
            ++same_name;
    }
    out.token = same_name == 1 ? out.ik_chain.name : out.ik_chain.constraint;
    out.ok = true;
    return out;
}

namespace {

//   The rows this value shows, as the values they are: the roots in the order they stand in, then every row with its
//   identity, its kind, its name, its level, its parent, whether it is a special frame, whether a weight on it changes
//   the picture (said by morph rows alone; null on any other), the frames it holds a key on, and the counts of what the
//   rows stand for.
void write_rows_data(OperatorData &data, const values::RowModel &rows) {
    data.key("has_model").truth(rows.has_model);
    data.key("roots").begin_array();
    for (const std::string &root : rows.roots)
        data.text(root);
    data.end_array();
    data.key("rows").begin_array();
    for (const values::Row &row : rows.rows) {
        data.begin_object();
        data.key("identity").text(row.identity.text());
        data.key("kind").text(values::row_kind_name(row.identity.kind));
        data.key("name").text(row.name);
        data.key("level").integer(row.level);
        data.key("parent").text(row.parent);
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
    data.key("ik_rows").integer(static_cast<long long>(rows.ik_rows));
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
    morph.identity = values::RowIdentity{values::RowKind::Morph, 0, std::string(), 0};
    morph.name = "morph";
    morph.level = 2;
    morph.parent = "model:0";
    morph.picture = values::MorphPicture::Changes;
    morph.key_frames.push_back(0);
    values::Row bone;
    bone.identity = values::RowIdentity{values::RowKind::Bone, 0, std::string(), 0};
    bone.name = "bone";
    bone.level = 2;
    bone.key_frames.push_back(0);
    rows.roots.push_back(morph.identity.text());
    rows.rows.push_back(std::move(morph));
    rows.rows.push_back(std::move(bone));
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
        " category / morph / camera / controller (the controllers group holds the controllers that are not bones, one"
        " row each; a controller that is also a bone is only its bone row), and two rows per IK chain - its goal and its"
        " switch - each with its stable identity,"
        " its display name, its level and the frames it holds a key on. It renders every model of the session and the"
        " scene's own camera lane: the camera row and one row per model sit at the top level, and a later model's rows"
        " carry its prefix (model:1/bone:3) while the first model's keep the spelling they always had (bone:3). Rows"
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
