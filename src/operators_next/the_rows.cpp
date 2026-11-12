#include "operators_next/the_rows.h"

#include "core/log_line.h"
#include "eval/motion_edit.h"
#include "operators_next/derived_store.h"
#include "operators_next/operator.h"
#include "operators_next/registry.h"
#include "operators_next/the_answer.h"
#include "operators_next/the_reading_text.h"
#include "session/phase_ledger.h"

#include <algorithm>
#include <map>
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
std::vector<FrameIndex> union_frames(const std::vector<session::Row> &rows) {
    std::vector<FrameIndex> out;
    for (const session::Row &row : rows)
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

void append_group(std::vector<session::Row> &tree, session::RowModel &counts, session::Row group,
                  std::vector<session::Row> children) {
    const std::string identity = group.identity.text();
    group.key_frames = union_frames(children);
    tree.push_back(std::move(group));
    ++counts.groups;
    for (session::Row &child : children) {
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
session::Row the_camera_row(const EditData &edit) {
    session::Row camera;
    camera.identity = session::RowIdentity{session::RowKind::Camera, 0, std::string(), 0};
    camera.name = "camera";
    camera.kind_text = "camera";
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
std::vector<session::Row> a_model_tree(const EditData &edit, int which, const ModelAsset *asset,
                                       session::RowModel &counts) {
    std::vector<session::Row> tree;
    const ModelValue *held = edit.model_at(static_cast<std::size_t>(which));
    if (held == nullptr)
        return tree;
    const session::RowIdentity model_identity{session::RowKind::Model, which, std::string(), which};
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
            session::Row group;
            group.identity =
                session::RowIdentity{session::RowKind::Group, static_cast<int>(frame_index), std::string(), which};
            group.name = frame.name;
            group.kind_text = "display frame";
            group.level = 1;
            group.parent = model_text;
            group.special = frame.special;
            std::vector<session::Row> children;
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
                session::Row child;
                child.identity = session::RowIdentity{session::RowKind::Bone, item.bone, std::string(), which};
                child.name = bone.name;
                child.kind_text = "bone";
                child.level = 2;
                child.key_frames = frames_named(bone_keys, bone.name);
                children.push_back(std::move(child));
            }
            append_group(tree, counts, std::move(group), std::move(children));
        }

        std::vector<session::Row> ungrouped;
        for (std::size_t slot = 0; slot < skeleton.bones.size(); ++slot) {
            if (in_a_frame[slot])
                continue;
            const Bone &bone = skeleton.bones[slot];
            session::Row child;
            child.identity = session::RowIdentity{
                session::RowKind::Bone, bone.index >= 0 ? bone.index : static_cast<int>(slot), std::string(), which};
            child.name = bone.name;
            child.kind_text = "bone";
            child.level = 2;
            child.key_frames = frames_named(bone_keys, bone.name);
            ungrouped.push_back(std::move(child));
        }
        counts.ungrouped_bones = ungrouped.size();
        if (!ungrouped.empty()) {
            session::Row group;
            group.identity = session::RowIdentity{session::RowKind::Group, 0, std::string(kUngroupedTag), which};
            group.name = "ungrouped";
            group.kind_text = "ungrouped bones";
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
            std::vector<session::Row> children;
            for (std::size_t index = 0; index < asset->morphs.size(); ++index) {
                const Morph &morph = asset->morphs[index];
                const bool belongs = category == MorphCategory::Other ? !a_standard_category(morph.category)
                                                                      : morph.category == category;
                if (!belongs)
                    continue;
                session::Row child;
                child.identity =
                    session::RowIdentity{session::RowKind::Morph, static_cast<int>(index), std::string(), which};
                child.name = morph.name;
                child.kind_text = "morph";
                child.level = 2;
                child.picture = morph_type_changes_the_picture(morph.type) ? session::MorphPicture::Changes
                                                                           : session::MorphPicture::DoesNotChange;
                child.key_frames = frames_named(morph_keys, morph.name);
                children.push_back(std::move(child));
                ++counts.morph_rows;
            }
            session::Row group;
            group.identity = session::RowIdentity{session::RowKind::Group, 0, morph_group_tag(category), which};
            group.name = morph_category_name(category);
            group.kind_text = "morph category";
            group.level = 1;
            group.parent = model_text;
            append_group(tree, counts, std::move(group), std::move(children));
        }

        {
            //   A controller's identity is its name, and the value lives in its own track. A name that is also a bone
            //   stays one bone row: its value lives in the bone keys, not in a controller track.
            std::map<std::string, std::vector<FrameIndex>> controller_keys;
            motion.controller_tracks().for_each([&controller_keys](const ControllerTrackValue &track) {
                controller_keys[track.name] = key_frames_of(track.keyframes);
            });
            std::vector<session::Row> children;
            for (std::size_t slot = 0; slot < motion.controller_tracks().size(); ++slot) {
                const ControllerTrackValue &track = motion.controller_tracks().at(slot);
                if (locate_controller(skeleton, motion, track.name).kind != ControllerKind::Controller)
                    continue;
                session::Row child;
                child.identity =
                    session::RowIdentity{session::RowKind::Controller, static_cast<int>(slot), std::string(), which};
                child.name = track.name;
                child.kind_text = "controller";
                child.level = 2;
                child.key_frames = frames_named(controller_keys, track.name);
                children.push_back(std::move(child));
                ++counts.controller_rows;
            }
            if (!children.empty()) {
                session::Row group;
                group.identity =
                    session::RowIdentity{session::RowKind::Group, 0, std::string(kControllerGroupTag), which};
                group.name = "controllers";
                group.kind_text = "controllers";
                group.level = 1;
                group.parent = model_text;
                append_group(tree, counts, std::move(group), std::move(children));
            }
        }

        for (std::size_t slot = 0; slot < skeleton.bones.size(); ++slot) {
            const Bone &bone = skeleton.bones[slot];
            if (!bone.ik.enabled)
                continue;
            session::Row row;
            row.identity = session::RowIdentity{
                session::RowKind::Ik, bone.index >= 0 ? bone.index : static_cast<int>(slot), std::string(), which};
            row.name = bone.name;
            row.kind_text = "ik";
            row.level = 1;
            row.parent = model_text;
            row.key_frames = frames_named(ik_keys, bone.name);
            tree.push_back(std::move(row));
            ++counts.ik_rows;
        }

        for (const session::Row &row : tree) {
            if (row.identity.kind == session::RowKind::Bone)
                ++counts.bone_rows;
        }
    }

    session::Row model_row;
    model_row.identity = model_identity;
    model_row.name = model_label_text(held->model_identity(), asset != nullptr ? asset->name : std::string());
    model_row.kind_text = "model";
    model_row.level = 0;
    model_row.key_frames = union_frames(tree);
    tree.insert(tree.begin(), std::move(model_row));
    return tree;
}

//   The other half of the key: the identity of every asset these rows were spelled from, in model order. It is the
//   file on disk (path, bytes, when it was written) and not the value that named it, and a model this run could not
//   parse spells none - so a file that appears or is replaced under the same path moves this cell.
std::string the_asset_cell_of(const EditData &edit) {
    std::string cell;
    for (std::size_t index = 0; index < edit.models(); index++) {
        const ModelAsset *asset = the_asset_of(edit, index);
        if (index != 0)
            cell += "|";
        cell += asset != nullptr ? asset->key.text() : std::string("-");
    }
    return cell;
}

}

const session::RowModel &the_rows_of(const EditData &edit) {
    DerivedStore &derived = the_derived_store();
    //   The assets are bound before the key is read: a file that changed under this value is not a change of the
    //   value, and only this step notices it.
    bind_the_assets(edit);
    const std::string assets = the_asset_cell_of(edit);
    const Identity version = edit.identity();
    if (!derived.the_rows_still_answer(version, assets)) {
        session::RowModel rows;
        {
            session::PhaseTimer timer(session::Phase::RowModel);
            rows.has_model = edit.models() != 0;
            session::Row camera = the_camera_row(edit);
            rows.roots.push_back(camera.identity.text());
            rows.rows.push_back(std::move(camera));
            ++rows.camera_rows;
            for (std::size_t which = 0; which < edit.models(); ++which) {
                std::vector<session::Row> tree =
                    a_model_tree(edit, static_cast<int>(which), the_asset_of(edit, which), rows);
                if (tree.empty())
                    continue;
                rows.roots.push_back(tree.front().identity.text());
                for (session::Row &row : tree)
                    rows.rows.push_back(std::move(row));
            }
        }
        derived.hold_the_rows(version, assets, std::move(rows));
    }
    return derived.row_model.rows;
}

namespace {

AnswerNothing the_rows_this_value_shows(const Params &, const EditData &edit, const session::View &,
                                        const session::EditStack &) {
    const session::RowModel &rows = the_rows_of(edit);
    AnswerNothing answer;
    answer.reading.shape = AnswerShape::RowModel;
    answer.reading.text = the_rows_text(rows);
    answer.log.assign(
        1,
        log_line(LogLevel::Ok, "row_model: " + std::to_string(rows.rows.size()) + " row(s) over " +
                                   std::to_string(rows.roots.size()) + " root row(s) (" + std::to_string(rows.groups) +
                                   " group(s), " + std::to_string(rows.bone_rows) + " bone(s), " +
                                   std::to_string(rows.morph_rows) + " morph(s), " + std::to_string(rows.camera_rows) +
                                   " camera row, " + std::to_string(rows.ik_rows) + " ik row(s), " +
                                   std::to_string(rows.controller_rows) +
                                   " controller row(s)); every morph row says whether a weight on it changes the"
                                   " picture; this is a reading: it wrote nothing"));
    return answer;
}

//   The face and the purity are read off the implementation, never written in a declaration: these two lines are what
//   proves it.
static_assert(writes_of_the_implementation<decltype(&the_rows_this_value_shows)>.empty());
static_assert(!touches_the_state_of_the_implementation<decltype(&the_rows_this_value_shows)>);

}

void register_the_rows_family() {
    Operator rows{"row_model", OperatorVisibility::Visible};
    rows.set_the_implementation(the_rows_this_value_shows);
    rows.summary =
        "the row model of this session, read now: one row per model / display-frame group / ungrouped group / morph"
        " category / morph / camera / ik bone / controller (the controllers group holds the controllers that are not"
        " bones, one row each; a controller that is also a bone is only its bone row), each with its stable identity,"
        " its display name, its level and the frames it holds a key on. It renders every model of the session and the"
        " scene's own camera lane: the camera row and one row per model sit at the top level, and a later model's rows"
        " carry its prefix (model:1/bone:3) while the first model's keep the spelling they always had (bone:3). Rows"
        " are addressed by identity, not by visible position, and each morph row answers, for its own kind, whether a"
        " weight on it changes the picture";
    add_operator(rows);
}

}
}
