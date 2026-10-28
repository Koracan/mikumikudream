#include "eval/vmd_draft.h"

#include <algorithm>

namespace mmdm {

std::size_t first_difference(const std::vector<std::uint8_t> &a, const std::vector<std::uint8_t> &b) {
    const std::size_t common = std::min(a.size(), b.size());
    for (std::size_t i = 0; i < common; i++) {
        if (a[i] != b[i])
            return i;
    }
    return common;
}

std::int64_t draft_order_for_insert(const std::vector<DraftBoneKey> &keys, FrameIndex frame) {
    std::int64_t previous = -1;
    FrameIndex previous_frame = 0;
    std::int64_t next = -1;
    FrameIndex next_frame = 0;
    for (const DraftBoneKey &entry : keys) {
        const FrameIndex at = static_cast<FrameIndex>(entry.key.frame);
        if (at < frame && (previous < 0 || at > previous_frame)) {
            previous = entry.order;
            previous_frame = at;
        } else if (at > frame && (next < 0 || at < next_frame)) {
            next = entry.order;
            next_frame = at;
        }
    }
    if (previous >= 0)
        return previous;
    if (next >= 0)
        return next - 1;
    return kAppendedOrder;
}

io::VmdFile VmdDraft::to_vmd_file() const {
    io::VmdFile file;
    file.version = 2;
    file.model_name = model_name;
    file.raw_model_name_field = raw_model_name_field;
    std::vector<const DraftBoneKey *> flat;
    flat.reserve(bone_groups.size() * 4);
    for (const BoneKeyGroup &group : bone_groups) {
        for (const DraftBoneKey &key : group.keys)
            flat.push_back(&key);
    }
    std::stable_sort(flat.begin(), flat.end(),
                     [](const DraftBoneKey *a, const DraftBoneKey *b) { return a->order < b->order; });
    file.bone_keys.reserve(flat.size());
    for (const DraftBoneKey *entry : flat)
        file.bone_keys.push_back(entry->key);
    std::vector<const DraftMorphKey *> morphs;
    morphs.reserve(morph_keys.size());
    for (const DraftMorphKey &key : morph_keys)
        morphs.push_back(&key);
    std::stable_sort(morphs.begin(), morphs.end(),
                     [](const DraftMorphKey *a, const DraftMorphKey *b) { return a->file_record < b->file_record; });
    file.morph_keys.reserve(morphs.size());
    for (const DraftMorphKey *entry : morphs)
        file.morph_keys.push_back(entry->key);
    file.camera_keys = camera_keys;
    for (const auto &entry : ik_frames) {
        io::VmdIkKey frame;
        frame.frame = static_cast<std::uint32_t>(entry.first);
        frame.visible = true;
        for (const std::pair<std::string, bool> &state : entry.second) {
            io::VmdIkEnable enable;
            enable.bone_name = state.first;
            enable.enabled = state.second;
            frame.ik_enables.push_back(enable);
        }
        file.ik_keys.push_back(frame);
    }
    return file;
}

io::VmdBezier to_vmd_curve(const InterpolationCurve &curve) {
    io::VmdBezier out;
    out.x1 = curve.x1;
    out.y1 = curve.y1;
    out.x2 = curve.x2;
    out.y2 = curve.y2;
    return out;
}

KeyCurves curves_of_key(const io::VmdBoneKey &key) {
    KeyCurves out{};
    for (std::size_t channel = 0; channel < kCurveChannelCount; channel++) {
        out[channel] =
            KeyCurveBytes{key.curve[channel].x1, key.curve[channel].y1, key.curve[channel].x2, key.curve[channel].y2};
    }
    return out;
}

void set_curves(io::VmdBoneKey &key, const KeyCurves &curves) {
    for (std::size_t channel = 0; channel < kCurveChannelCount; channel++) {
        key.curve[channel] =
            io::VmdBezier{curves[channel][0], curves[channel][1], curves[channel][2], curves[channel][3]};
    }
}

KeyCurves curves_of_key(const BoneKeyframe &key) {
    const InterpolationCurve *channels[kCurveChannelCount] = {&key.ix, &key.iy, &key.iz, &key.irotation};
    KeyCurves out{};
    for (std::size_t channel = 0; channel < kCurveChannelCount; channel++) {
        const InterpolationCurve &curve = *channels[channel];
        out[channel] = KeyCurveBytes{curve.x1, curve.y1, curve.x2, curve.y2};
    }
    return out;
}

io::VmdCameraKey to_vmd_camera_key(const CameraKeyframe &keyframe) {
    io::VmdCameraKey key;
    key.frame = static_cast<std::uint32_t>(keyframe.frame);
    key.distance = keyframe.distance;
    key.position[0] = keyframe.look_at.x;
    key.position[1] = keyframe.look_at.y;
    key.position[2] = keyframe.look_at.z;
    key.rotation[0] = keyframe.angle.x;
    key.rotation[1] = keyframe.angle.y;
    key.rotation[2] = keyframe.angle.z;
    key.curve[0] = to_vmd_curve(keyframe.ix);
    key.curve[1] = to_vmd_curve(keyframe.iy);
    key.curve[2] = to_vmd_curve(keyframe.iz);
    key.curve[3] = to_vmd_curve(keyframe.irotation);
    key.curve[4] = to_vmd_curve(keyframe.idistance);
    key.curve[5] = to_vmd_curve(keyframe.ifov);
    key.fov_degrees = keyframe.fov;
    key.projection = keyframe.perspective ? 0 : 1;
    return key;
}

void set_curves(BoneKeyframe &key, const KeyCurves &curves) {
    InterpolationCurve *channels[kCurveChannelCount] = {&key.ix, &key.iy, &key.iz, &key.irotation};
    for (std::size_t channel = 0; channel < kCurveChannelCount; channel++) {
        channels[channel]->x1 = curves[channel][0];
        channels[channel]->y1 = curves[channel][1];
        channels[channel]->x2 = curves[channel][2];
        channels[channel]->y2 = curves[channel][3];
    }
}

namespace {

DraftBoneKey make_draft_bone_key(const std::string &bone_name, const BoneKeyframe &keyframe) {
    DraftBoneKey entry;
    io::VmdBoneKey &key = entry.key;
    key.bone_name = bone_name;
    key.frame = static_cast<std::uint32_t>(keyframe.frame);
    key.position[0] = keyframe.translation.x;
    key.position[1] = keyframe.translation.y;
    key.position[2] = keyframe.translation.z;
    key.rotation[0] = keyframe.rotation.x;
    key.rotation[1] = keyframe.rotation.y;
    key.rotation[2] = keyframe.rotation.z;
    key.rotation[3] = keyframe.rotation.w;
    key.curve[0] = to_vmd_curve(keyframe.ix);
    key.curve[1] = to_vmd_curve(keyframe.iy);
    key.curve[2] = to_vmd_curve(keyframe.iz);
    key.curve[3] = to_vmd_curve(keyframe.irotation);
    key.raw_name_field = keyframe.raw_name_field;
    key.raw_interpolation = keyframe.raw_interpolation;
    entry.file_record = keyframe.file_record;
    return entry;
}

}

VmdDraft draft_from_motion(const ModelInstance &model, const Motion &camera_motion, UnkeyedPlacement unkeyed) {
    VmdDraft draft;
    draft.model_name = model.motion.target_model_name.empty() ? model.name : model.motion.target_model_name;
    draft.raw_model_name_field = model.motion.raw_model_name_field;
    std::int64_t grouped_order = kGroupedOrderBase;
    for (const BoneTrack &track : model.motion.bone_tracks) {
        BoneKeyGroup group;
        group.name = track.bone_name;
        group.keys.reserve(track.keyframes.size());
        if (unkeyed == UnkeyedPlacement::Grouped) {
            for (const BoneKeyframe &keyframe : track.keyframes) {
                DraftBoneKey entry = make_draft_bone_key(track.bone_name, keyframe);
                entry.order =
                    keyframe.file_record >= 0 ? static_cast<std::int64_t>(keyframe.file_record) : grouped_order++;
                group.keys.push_back(std::move(entry));
            }
        } else {
            for (const BoneKeyframe &keyframe : track.keyframes) {
                if (keyframe.file_record < 0)
                    continue;
                DraftBoneKey entry = make_draft_bone_key(track.bone_name, keyframe);
                entry.order = static_cast<std::int64_t>(keyframe.file_record);
                group.keys.push_back(std::move(entry));
            }
            std::vector<const BoneKeyframe *> unkeyed;
            for (const BoneKeyframe &keyframe : track.keyframes) {
                if (keyframe.file_record < 0)
                    unkeyed.push_back(&keyframe);
            }
            std::stable_sort(unkeyed.begin(), unkeyed.end(),
                             [](const BoneKeyframe *a, const BoneKeyframe *b) { return a->frame < b->frame; });
            for (const BoneKeyframe *keyframe : unkeyed) {
                DraftBoneKey entry = make_draft_bone_key(track.bone_name, *keyframe);
                entry.order = draft_order_for_insert(group.keys, keyframe->frame);
                group.keys.push_back(std::move(entry));
            }
        }
        draft.bone_groups.push_back(std::move(group));
    }
    for (const MorphTrack &track : model.motion.morph_tracks) {
        for (const MorphKeyframe &keyframe : track.keyframes) {
            DraftMorphKey entry;
            entry.key.morph_name = track.morph_name;
            entry.key.frame = static_cast<std::uint32_t>(keyframe.frame);
            entry.key.weight = keyframe.weight;
            entry.key.raw_name_field = keyframe.raw_name_field;
            entry.file_record = keyframe.file_record;
            draft.morph_keys.push_back(std::move(entry));
        }
    }
    for (const CameraKeyframe &keyframe : camera_motion.camera_keyframes)
        draft.camera_keys.push_back(to_vmd_camera_key(keyframe));
    for (const IkTrack &track : model.motion.ik_tracks) {
        for (const IkKeyframe &keyframe : track.keyframes) {
            draft.ik_frames[keyframe.frame].push_back(std::make_pair(track.bone_name, keyframe.enabled));
        }
    }
    return draft;
}

MotionReproduction reproduce_motion(const VmdDraft &draft, const std::vector<std::uint8_t> &source_bytes) {
    MotionReproduction out;
    std::string write_error;
    if (!io::write_vmd_bytes(draft.to_vmd_file(), out.bytes, &write_error, &out.warnings)) {
        out.error = write_error;
        return out;
    }
    out.ok = true;
    out.matches_source = (out.bytes == source_bytes);
    out.first_difference = first_difference(out.bytes, source_bytes);
    return out;
}

MotionReproduction reproduce_motion(const ModelInstance &model, const Motion &camera_motion,
                                    const std::vector<std::uint8_t> &source_bytes, UnkeyedPlacement unkeyed) {
    return reproduce_motion(draft_from_motion(model, camera_motion, unkeyed), source_bytes);
}

}
