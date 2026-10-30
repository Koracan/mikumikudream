#include "session/row_model.h"

#include "core/env.h"
#include "eval/motion_edit.h"
#include "io/json_writer.h"
#include "session/phase_ledger.h"

#include <algorithm>
#include <cstdio>
#include <cstring>
#include <map>
#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace gui {

const char *const kRowModelSchema = "mmdm_gui.row_model/4";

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

std::vector<FrameIndex> key_frames_of(const std::vector<BoneKeyframe> &keys) {
    std::vector<FrameIndex> out;
    out.reserve(keys.size());
    for (const BoneKeyframe &key : keys)
        out.push_back(key.frame);
    return sorted_frames(std::move(out));
}

std::vector<FrameIndex> key_frames_of(const std::vector<MorphKeyframe> &keys) {
    std::vector<FrameIndex> out;
    out.reserve(keys.size());
    for (const MorphKeyframe &key : keys)
        out.push_back(key.frame);
    return sorted_frames(std::move(out));
}

std::vector<FrameIndex> key_frames_of(const std::vector<IkKeyframe> &keys) {
    std::vector<FrameIndex> out;
    out.reserve(keys.size());
    for (const IkKeyframe &key : keys)
        out.push_back(key.frame);
    return sorted_frames(std::move(out));
}

std::map<std::string, std::vector<FrameIndex>> bone_track_frames(const Motion &motion) {
    std::map<std::string, std::vector<FrameIndex>> out;
    for (const BoneTrack &track : motion.bone_tracks) {
        std::vector<FrameIndex> &frames = out[track.bone_name];
        const std::vector<FrameIndex> keys = key_frames_of(track.keyframes);
        frames.insert(frames.end(), keys.begin(), keys.end());
    }
    for (auto &entry : out)
        entry.second = sorted_frames(std::move(entry.second));
    return out;
}

std::map<std::string, std::vector<FrameIndex>> morph_track_frames(const Motion &motion) {
    std::map<std::string, std::vector<FrameIndex>> out;
    for (const MorphTrack &track : motion.morph_tracks) {
        std::vector<FrameIndex> &frames = out[track.morph_name];
        const std::vector<FrameIndex> keys = key_frames_of(track.keyframes);
        frames.insert(frames.end(), keys.begin(), keys.end());
    }
    for (auto &entry : out)
        entry.second = sorted_frames(std::move(entry.second));
    return out;
}

std::map<std::string, std::vector<FrameIndex>> ik_track_frames(const Motion &motion) {
    std::map<std::string, std::vector<FrameIndex>> out;
    for (const IkTrack &track : motion.ik_tracks) {
        std::vector<FrameIndex> &frames = out[track.bone_name];
        const std::vector<FrameIndex> keys = key_frames_of(track.keyframes);
        frames.insert(frames.end(), keys.begin(), keys.end());
    }
    for (auto &entry : out)
        entry.second = sorted_frames(std::move(entry.second));
    return out;
}

std::vector<FrameIndex> frames_named(const std::map<std::string, std::vector<FrameIndex>> &tracks,
                                     const std::string &name) {
    const auto found = tracks.find(name);
    return found == tracks.end() ? std::vector<FrameIndex>() : found->second;
}

void append_group(RowModel &model, Row group, std::vector<Row> children) {
    const std::string identity = group.identity.text();
    group.key_frames = union_frames(children);
    model.rows.push_back(std::move(group));
    ++model.groups;
    for (Row &child : children) {
        child.parent = identity;
        model.rows.push_back(std::move(child));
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

//  反证缝：把逐形态的那一格钉回"整层不改变画面"（这一批之前那句过期断言）。默认不在，注入时自己报一行。
bool the_picture_cell(bool changes) {
    const char *text = mmdm::environment("MMDM_ROW_MODEL_MORPH_PICTURE_ALL_FALSE");
    if (text == nullptr || std::strcmp(text, "1") != 0)
        return changes;
    static bool warned = false;
    if (!warned) {
        warned = true;
        std::fprintf(stderr, "[WARN] $MMDM_ROW_MODEL_MORPH_PICTURE_ALL_FALSE=1 is injected: every morph row says its"
                             " weight does not change the picture, whatever kind it is (counter-proof: a per morph"
                             " answer must go red). This is a TEST INJECTION, not a normal path.\n");
        std::fflush(stderr);
    }
    return false;
}

//  反证缝：把"只渲染当前模型"钉回"永远渲染第 0 号模型"。默认不在，注入时自己报一行。
int the_model_this_row_model_renders(int asked) {
    const char *text = mmdm::environment("MMDM_ROW_MODEL_STAY_ON_MODEL_0");
    if (text == nullptr || std::strcmp(text, "1") != 0)
        return asked;
    static bool warned = false;
    if (!warned) {
        warned = true;
        std::fprintf(stderr, "[WARN] $MMDM_ROW_MODEL_STAY_ON_MODEL_0=1 is injected: this row model renders model 0"
                             " whatever model the selection stands on (counter-proof: a row model that follows the"
                             " current model must go red). This is a TEST INJECTION, not a normal path.\n");
        std::fflush(stderr);
    }
    return 0;
}

//  反证缝：把"0 份模型的表与带模型时同形"钉回"0 份模型的表只剩工程那一行"。默认不在，注入时自己报一行。
bool the_empty_scene_keeps_only_the_project_row() {
    const char *text = mmdm::environment("MMDM_ROW_MODEL_ZERO_MODEL_IS_A_PROJECT_ONLY");
    if (text == nullptr || std::strcmp(text, "1") != 0)
        return false;
    static bool warned = false;
    if (!warned) {
        warned = true;
        std::fprintf(stderr, "[WARN] $MMDM_ROW_MODEL_ZERO_MODEL_IS_A_PROJECT_ONLY=1 is injected: a scene with 0 model"
                             " instances gets the project row alone (counter-proof: a row model that keeps the"
                             " camera row must go red). This is a TEST INJECTION, not a normal path.\n");
        std::fflush(stderr);
    }
    return true;
}

//  镜头那一行是场景的轨：带模型时它挂在模型行下，0 份模型时挂在工程行下，两种表里都是同一行。
Row the_camera_row(const Scene &scene, int model, const std::string &parent) {
    Row camera;
    camera.identity = RowIdentity{RowKind::Camera, 0, std::string(), model};
    camera.name = "camera";
    camera.kind_text = "camera";
    camera.level = 1;
    camera.parent = parent;
    std::vector<FrameIndex> frames;
    frames.reserve(scene.camera_keyframes.size());
    for (const CameraKeyframe &key : scene.camera_keyframes)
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
    case RowKind::Ik:
        return "ik";
    case RowKind::Controller:
        return "controller";
    case RowKind::Project:
        return "project";
    }
    return "model";
}

bool row_kind_named(const std::string &name, RowKind *out) {
    for (const RowKind kind : {RowKind::Model, RowKind::Group, RowKind::Bone, RowKind::Morph, RowKind::Camera,
                               RowKind::Ik, RowKind::Controller, RowKind::Project}) {
        if (name == row_kind_name(kind)) {
            *out = kind;
            return true;
        }
    }
    return false;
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
    return "a row is addressed as model:0, bone:<index>, ik:<index>, group:<display frame index>,"
           " group:ungrouped, group:morph.<category>, morph:<index>, controller:<index>, camera:0 (the scene's own"
           " camera lane) or project:0 (the root row of a scene that holds no model), and a row of a later model"
           " carries that model's prefix (model:1/bone:3; model:1 is that model's own row)";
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

RowModel build_row_model(const Scene &scene, int asked, const std::string &project_name) {
    //  拼一份行模型只在这一处：相位账里那一格量的就是它，读者因此数得出"这一版一共拼了几份"。
    PhaseTimer timer(Phase::RowModel);
    RowModel model;
    if (scene.models.empty()) {
        //   0 份模型的表与带模型时同形：工程那一行是根，镜头那一行（场景的轨）挂在它下面。
        Row project;
        project.identity = RowIdentity{RowKind::Project, 0, std::string(), 0};
        project.name = project_name;
        project.kind_text = "project";
        project.level = 0;
        if (the_empty_scene_keeps_only_the_project_row()) {
            model.rows.push_back(std::move(project));
            return model;
        }
        Row camera = the_camera_row(scene, 0, project.identity.text());
        project.key_frames = camera.key_frames;
        model.rows.push_back(std::move(project));
        model.rows.push_back(std::move(camera));
        ++model.camera_rows;
        return model;
    }
    const int which = the_model_this_row_model_renders(asked);
    if (which < 0 || static_cast<std::size_t>(which) >= scene.models.size())
        return model;
    const ModelInstance &instance = scene.models[static_cast<std::size_t>(which)];
    const DeformSkeleton &skeleton = instance.skeleton();
    const Motion &motion = instance.motion;
    model.has_model = true;
    model.model = which;
    model.model_name = instance.name;
    model.model_identity = model_identity_text(instance.identity);

    const std::map<std::string, std::vector<FrameIndex>> bone_keys = bone_track_frames(motion);
    const std::map<std::string, std::vector<FrameIndex>> morph_keys = morph_track_frames(motion);
    const std::map<std::string, std::vector<FrameIndex>> ik_keys = ik_track_frames(motion);

    const RowIdentity model_identity = RowIdentity{RowKind::Model, which, std::string(), which};
    const std::string model_text = model_identity.text();

    std::vector<bool> in_a_frame(skeleton.bones.size(), false);
    std::vector<bool> already_row(skeleton.bones.size(), false);

    for (std::size_t frame_index = 0; frame_index < instance.display_frames().size(); ++frame_index) {
        const DisplayFrame &frame = instance.display_frames()[frame_index];
        Row group;
        group.identity = RowIdentity{RowKind::Group, static_cast<int>(frame_index), std::string(), which};
        group.name = frame.name;
        group.kind_text = "display frame";
        group.level = 1;
        group.parent = model_text;
        group.special = frame.special;
        std::vector<Row> children;
        for (const DisplayFrameItem &item : frame.items) {
            if (item.type == DisplayFrameItemType::Morph) {
                ++model.morph_items_under_display_frames;
                continue;
            }
            if (item.type != DisplayFrameItemType::Bone || item.bone < 0 ||
                static_cast<std::size_t>(item.bone) >= skeleton.bones.size())
                continue;
            const std::size_t slot = static_cast<std::size_t>(item.bone);
            in_a_frame[slot] = true;
            if (already_row[slot]) {
                ++model.duplicate_bone_items;
                continue;
            }
            already_row[slot] = true;
            const Bone &bone = skeleton.bones[slot];
            Row child;
            child.identity = RowIdentity{RowKind::Bone, item.bone, std::string(), which};
            child.name = bone.name;
            child.kind_text = "bone";
            child.level = 2;
            child.key_frames = frames_named(bone_keys, bone.name);
            children.push_back(std::move(child));
        }
        append_group(model, std::move(group), std::move(children));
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
        child.kind_text = "bone";
        child.level = 2;
        child.key_frames = frames_named(bone_keys, bone.name);
        ungrouped.push_back(std::move(child));
    }
    model.ungrouped_bones = ungrouped.size();
    if (!ungrouped.empty()) {
        Row group;
        group.identity = RowIdentity{RowKind::Group, 0, std::string(kUngroupedTag), which};
        group.name = "ungrouped";
        group.kind_text = "ungrouped bones";
        group.level = 1;
        group.parent = model_text;
        append_group(model, std::move(group), std::move(ungrouped));
    }

    std::vector<MorphCategory> categories = {MorphCategory::System, MorphCategory::Eyebrow, MorphCategory::Eye,
                                             MorphCategory::Mouth};
    for (const Morph &morph : instance.morphs()) {
        if (!a_standard_category(morph.category) &&
            std::find(categories.begin(), categories.end(), MorphCategory::Other) == categories.end())
            categories.push_back(MorphCategory::Other);
    }
    for (const MorphCategory category : categories) {
        std::vector<Row> children;
        for (std::size_t index = 0; index < instance.morphs().size(); ++index) {
            const Morph &morph = instance.morphs()[index];
            const bool belongs =
                category == MorphCategory::Other ? !a_standard_category(morph.category) : morph.category == category;
            if (!belongs)
                continue;
            Row child;
            child.identity = RowIdentity{RowKind::Morph, static_cast<int>(index), std::string(), which};
            child.name = morph.name;
            child.kind_text = "morph";
            child.level = 2;
            child.picture = the_picture_cell(morph_type_changes_the_picture(morph.type)) ? MorphPicture::Changes
                                                                                         : MorphPicture::DoesNotChange;
            child.key_frames = frames_named(morph_keys, morph.name);
            children.push_back(std::move(child));
            ++model.morph_rows;
        }
        Row group;
        group.identity = RowIdentity{RowKind::Group, 0, morph_group_tag(category), which};
        group.name = morph_category_name(category);
        group.kind_text = "morph category";
        group.level = 1;
        group.parent = model_text;
        append_group(model, std::move(group), std::move(children));
    }

    model.rows.push_back(the_camera_row(scene, which, model_text));
    ++model.camera_rows;

    {
        //   控制器的身份是它的名字（0029），值住在它自己那一份里；名字同时是一根骨的那几条不进这一组，
        //   它们仍然只是骨那一行（值住在骨键里，不在控制器自己那份）。
        std::map<std::string, std::vector<FrameIndex>> controller_keys;
        for (const ControllerTrack &track : motion.controller_tracks) {
            std::vector<FrameIndex> frames;
            frames.reserve(track.keyframes.size());
            for (const ControllerKeyframe &key : track.keyframes)
                frames.push_back(key.frame);
            controller_keys[track.name] = sorted_frames(std::move(frames));
        }
        std::vector<Row> children;
        for (std::size_t slot = 0; slot < motion.controller_tracks.size(); ++slot) {
            const ControllerTrack &track = motion.controller_tracks[slot];
            if (locate_controller(skeleton, motion, track.name).kind != ControllerKind::Controller)
                continue;
            Row child;
            child.identity = RowIdentity{RowKind::Controller, static_cast<int>(slot), std::string(), which};
            child.name = track.name;
            child.kind_text = "controller";
            child.level = 2;
            child.key_frames = frames_named(controller_keys, track.name);
            children.push_back(std::move(child));
            ++model.controller_rows;
        }
        if (!children.empty()) {
            Row group;
            group.identity = RowIdentity{RowKind::Group, 0, std::string(kControllerGroupTag), which};
            group.name = "controllers";
            group.kind_text = "controllers";
            group.level = 1;
            group.parent = model_text;
            append_group(model, std::move(group), std::move(children));
        }
    }

    for (std::size_t slot = 0; slot < skeleton.bones.size(); ++slot) {
        const Bone &bone = skeleton.bones[slot];
        if (!bone.ik.enabled)
            continue;
        Row row;
        row.identity =
            RowIdentity{RowKind::Ik, bone.index >= 0 ? bone.index : static_cast<int>(slot), std::string(), which};
        row.name = bone.name;
        row.kind_text = "ik";
        row.level = 1;
        row.parent = model_text;
        row.key_frames = frames_named(ik_keys, bone.name);
        model.rows.push_back(std::move(row));
        ++model.ik_rows;
    }

    model.bone_rows = 0;
    for (const Row &row : model.rows) {
        if (row.identity.kind == RowKind::Bone)
            ++model.bone_rows;
    }

    Row model_row;
    model_row.identity = model_identity;
    //   模型行显示的是身份加名字：与窗口那一侧同一个拼法，不是第二套。
    model_row.name = model_label_text(instance.identity, instance.name);
    model_row.kind_text = "model";
    model_row.level = 0;
    model_row.key_frames = union_frames(model.rows);
    model.rows.insert(model.rows.begin(), std::move(model_row));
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

std::string row_json(const Row &row) {
    return std::string("{") + json::quote("identity") + ":" + json::quote(row.identity.text()) + "," +
           json::quote("kind") + ":" + json::quote(row_kind_name(row.identity.kind)) + "," + json::quote("name") + ":" +
           json::quote(row.name) + "," + json::quote("kind_text") + ":" + json::quote(row.kind_text) + "," +
           json::quote("level") + ":" + json::integer(row.level) + "," + json::quote("parent") + ":" +
           json::quote(row.parent) + "," + json::quote("special") + ":" + (row.special ? "true" : "false") + "," +
           json::quote("changes_the_picture") + ":" + picture_json(row.picture) + "," + json::quote("key_frames") +
           ":" + frames_json(row.key_frames) + "}";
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
        std::string("{") + json::quote("schema") + ":" + json::quote(kRowModelSchema) + "," + json::quote("has_model") +
        ":" + (model.has_model ? "true" : "false") + "," + json::quote("model") + ":" + json::integer(model.model) +
        "," + json::quote("model_name") + ":" + json::quote(model.model_name) + "," + json::quote("model_identity") +
        ":" + json::quote(model.model_identity) + "," + json::quote("rows") + ":" + rows + "," +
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
