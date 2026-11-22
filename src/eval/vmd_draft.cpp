#include "eval/vmd_draft.h"

#include "io/vmd_camera.h"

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

io::VmdFile VmdDraft::to_vmd_file() const {
    io::VmdFile file;
    file.version = 2;
    file.model_name = model_name;
    file.bone_keys = bone_keys;
    file.morph_keys = morph_keys;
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

std::vector<io::VmdCameraKey> camera_keys_as_vmd(const std::vector<CameraKeyframe> &camera_keys) {
    std::vector<io::VmdCameraKey> out;
    out.reserve(camera_keys.size());
    Vec3 euler_hint;
    for (const CameraKeyframe &keyframe : camera_keys) {
        io::VmdCameraKey key = to_vmd_camera_key(keyframe, euler_hint);
        euler_hint = Vec3{key.rotation[0], key.rotation[1], key.rotation[2]};
        out.push_back(key);
    }
    return out;
}

io::VmdCameraKey to_vmd_camera_key(const CameraKeyframe &keyframe, const Vec3 &hint) {
    io::VmdCameraKey key;
    key.frame = static_cast<std::uint32_t>(keyframe.frame);
    key.distance = keyframe.distance;
    key.position[0] = keyframe.look_at.x;
    key.position[1] = keyframe.look_at.y;
    key.position[2] = keyframe.look_at.z;
    const Vec3 euler = io::vmd_camera_euler(keyframe.rotation, hint);
    key.rotation[0] = euler.x;
    key.rotation[1] = euler.y;
    key.rotation[2] = euler.z;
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

io::VmdBoneKey make_draft_bone_key(const std::string &bone_name, const BoneKeyframe &keyframe) {
    io::VmdBoneKey key;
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
    key.raw_name_field.assign(keyframe.raw_name_field.view().begin(), keyframe.raw_name_field.view().end());
    key.raw_interpolation.assign(keyframe.raw_interpolation.view().begin(), keyframe.raw_interpolation.view().end());
    return key;
}

}

VmdDraft draft_from_motion(const MotionValue &motion, const std::string &model_name,
                           const std::vector<CameraKeyframe> &camera_keys) {
    VmdDraft draft;
    draft.model_name = model_name;
    motion.bone_tracks().for_each([&draft](const BoneTrackValue &track) {
        track.keyframes.for_each([&draft, &track](const BoneKeyframe &keyframe) {
            draft.bone_keys.push_back(make_draft_bone_key(track.bone_name, keyframe));
        });
    });
    motion.morph_tracks().for_each([&draft](const MorphTrackValue &track) {
        track.keyframes.for_each([&draft, &track](const MorphKeyframe &keyframe) {
            io::VmdMorphKey key;
            key.morph_name = track.morph_name;
            key.frame = static_cast<std::uint32_t>(keyframe.frame);
            key.weight = keyframe.weight;
            key.raw_name_field = keyframe.raw_name_field;
            draft.morph_keys.push_back(std::move(key));
        });
    });
    draft.camera_keys = camera_keys_as_vmd(camera_keys);
    motion.ik_tracks().for_each([&draft](const IkTrackValue &track) {
        track.keyframes.for_each([&draft, &track](const IkKeyframe &keyframe) {
            draft.ik_frames[keyframe.frame].push_back(std::make_pair(track.bone_name, keyframe.enabled));
        });
    });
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

MotionReproduction reproduce_motion(const MotionValue &motion, const std::string &model_name,
                                    const std::vector<CameraKeyframe> &camera_keys,
                                    const std::vector<std::uint8_t> &source_bytes) {
    return reproduce_motion(draft_from_motion(motion, model_name, camera_keys), source_bytes);
}

}
