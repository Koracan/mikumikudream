#include "eval/motion_sampler.h"

#include "eval/motion_edit.h"

#include <algorithm>

namespace mmdm {
namespace {

static_assert(kBoneCurveChannelCount <= kCurveCandidateAtMost);
static_assert(kCameraCurveChannelCount <= kCurveCandidateAtMost);

float cubic_y(float y1, float y2, float t) {
    const float it = 1.0f - t;
    return 3.0f * t * it * it * y1 + 3.0f * t * t * it * y2 + t * t * t;
}

float cubic_x(float x1, float x2, float t) {
    const float it = 1.0f - t;
    return 3.0f * t * it * it * x1 + 3.0f * t * t * it * x2 + t * t * t;
}

float quantized(std::uint8_t v) { return static_cast<float>(v) / static_cast<float>(kCurveByteMaximum); }

}

float vmd_bezier_eval_x(const InterpolationCurve &curve, float t) {
    return cubic_x(quantized(curve.x1), quantized(curve.x2), t);
}

float vmd_bezier_eval_y(const InterpolationCurve &curve, float t) {
    return cubic_y(quantized(curve.y1), quantized(curve.y2), t);
}

float vmd_bezier_find_x(const InterpolationCurve &curve, float time) {
    const float target = std::fmax(0.0f, std::fmin(1.0f, time));
    const float e = 0.00001f;
    float start = 0.0f;
    float stop = 1.0f;
    float t = 0.5f;
    float x = vmd_bezier_eval_x(curve, t);
    for (int i = 0; i < 64 && std::fabs(target - x) > e; i++) {
        if (target < x) {
            stop = t;
        } else {
            start = t;
        }
        t = (stop + start) * 0.5f;
        x = vmd_bezier_eval_x(curve, t);
    }
    return t;
}

float vmd_bezier_eval(const InterpolationCurve &curve, float time) {
    if (time <= 0.0f)
        return 0.0f;
    if (time >= 1.0f)
        return 1.0f;
    return vmd_bezier_eval_y(curve, vmd_bezier_find_x(curve, time));
}

namespace {

//   One channel's curve as this frame reads it: the candidate gives the channels it names on the key it names, and
//   every other channel stays the key's own.
InterpolationCurve bone_curve_read(const BoneKeyframe &key, BoneCurveChannel channel,
                                   const GestureOverrideCurve *candidate) {
    const std::size_t slot = static_cast<std::size_t>(channel);
    if (candidate != nullptr && candidate->frame == key.frame && candidate->gives(slot))
        return candidate->curve(slot);
    return bone_curve_of(key, channel);
}

InterpolationCurve camera_curve_read(const CameraKeyframe &key, CameraCurveChannel channel,
                                     const GestureOverrideCurve *candidate) {
    const std::size_t slot = static_cast<std::size_t>(channel);
    if (candidate != nullptr && candidate->frame == key.frame && candidate->gives(slot))
        return candidate->curve(slot);
    return camera_curve_of(key, channel);
}

//   How far along a key pair one frame stands, as the later key's own curve measures it. MMD's linear curve is the
//   identity map, and vmd_bezier_eval's bisection stops within a tolerance of the number it was given rather than on it,
//   so the linear curve answers the frame's own fraction: a key that carries no curve of its own then interpolates as
//   the plain lerp it replaces, and not within 1e-5 of it.
float curve_fraction(const InterpolationCurve &curve, float time) {
    return curve.linear() ? time : vmd_bezier_eval(curve, time);
}

//   The interpolation a bone key pair carries: one bone's value at one frame, read off that bone's own track.
//   Both the one-bone query and the whole-pose sample call this, so the curves and the slerp live in one place.
SampledBoneMotion bone_motion_at(const PersistentKeyMap<BoneKeyframe> &keys, FrameIndex frame,
                                 const GestureOverrideCurve *candidate) {
    SampledBoneMotion out;
    if (keys.empty())
        return out;
    const KeyNeighbourhoodOf<BoneKeyframe> near = keys.neighbourhood_of(frame);
    out.has_keys = true;
    if (near.at_or_before == nullptr) {
        const BoneKeyframe &first = *near.after;
        out.translate = first.translation;
        out.rotate = quat_normalize(Quat{first.rotation.x, first.rotation.y, first.rotation.z, first.rotation.w});
        return out;
    }
    if (near.after == nullptr) {
        out.translate = near.at_or_before->translation;
        out.rotate = quat_normalize(Quat{near.at_or_before->rotation.x, near.at_or_before->rotation.y,
                                         near.at_or_before->rotation.z, near.at_or_before->rotation.w});
        return out;
    }
    const BoneKeyframe &k0 = *near.at_or_before;
    const BoneKeyframe &k1 = *near.after;
    const float range = static_cast<float>(k1.frame - k0.frame);
    const float time = range > 0.0f ? (static_cast<float>(frame) - static_cast<float>(k0.frame)) / range : 0.0f;
    const float yx = vmd_bezier_eval(bone_curve_read(k1, BoneCurveChannel::TranslationX, candidate), time);
    const float yy = vmd_bezier_eval(bone_curve_read(k1, BoneCurveChannel::TranslationY, candidate), time);
    const float yz = vmd_bezier_eval(bone_curve_read(k1, BoneCurveChannel::TranslationZ, candidate), time);
    const float yr = vmd_bezier_eval(bone_curve_read(k1, BoneCurveChannel::Rotation, candidate), time);
    out.translate = Vec3{
        k0.translation.x + (k1.translation.x - k0.translation.x) * yx,
        k0.translation.y + (k1.translation.y - k0.translation.y) * yy,
        k0.translation.z + (k1.translation.z - k0.translation.z) * yz,
    };
    const Quat q0 = quat_normalize(Quat{k0.rotation.x, k0.rotation.y, k0.rotation.z, k0.rotation.w});
    const Quat q1 = quat_normalize(Quat{k1.rotation.x, k1.rotation.y, k1.rotation.z, k1.rotation.w});
    out.rotate = quat_slerp(q0, q1, yr);
    return out;
}

}

MotionSampler::MotionSampler(const ModelAsset &asset, const MotionValue &motion) : asset_(asset), motion_(motion) {
    bone_track_bone_.reserve(motion.bone_tracks().size());
    motion.bone_tracks().for_each(
        [this](const BoneTrackValue &track) { bone_track_bone_.push_back(asset_.skeleton.find(track.bone_name)); });

    morph_track_morph_.reserve(motion.morph_tracks().size());
    motion.morph_tracks().for_each([this](const MorphTrackValue &track) {
        int index = -1;
        for (std::size_t i = 0; i < asset_.morphs.size(); i++) {
            if (asset_.morphs[i].name == track.morph_name) {
                index = static_cast<int>(i);
                break;
            }
        }
        morph_track_morph_.push_back(index);
    });
}

void MotionSampler::sample(FrameIndex frame, SampledMotion &out) const {
    out.resize(asset_);
    const MotionValue &motion = motion_;

    std::size_t bone_at = 0;
    motion.bone_tracks().for_each([&](const BoneTrackValue &track) {
        const BoneIndex bone = bone_track_bone_[bone_at++];
        if (bone < 0)
            return;
        const SampledBoneMotion value = bone_motion_at(track.keyframes, frame, curves_of(track.bone_name));
        if (!value.has_keys)
            return;
        out.bones[static_cast<std::size_t>(bone)] = value;
    });

    std::size_t morph_at = 0;
    motion.morph_tracks().for_each([&](const MorphTrackValue &track) {
        const int morph = morph_track_morph_[morph_at++];
        if (morph < 0)
            return;
        out.morph_weights[static_cast<std::size_t>(morph)] = morph_weight_at(track, frame);
    });

    ik_switches_at(asset_, motion, frame, out.ik);
}

void ik_switches_at(const ModelAsset &asset, const MotionValue &motion, FrameIndex frame, SampledIk &out) {
    out.resize(asset);
    motion.ik_tracks().for_each([&](const IkTrackValue &track) {
        const BoneIndex bone = asset.skeleton.find(track.bone_name);
        if (bone < 0)
            return;
        out.enabled[static_cast<std::size_t>(bone)] = ik_switch_at(track, frame) ? 1 : 0;
    });
}

SampledBoneMotion MotionSampler::bone_at(FrameIndex frame, BoneIndex bone) const {
    if (bone < 0)
        return SampledBoneMotion{};
    for (std::size_t at = 0; at < bone_track_bone_.size(); at++) {
        if (bone_track_bone_[at] != bone)
            continue;
        const BoneTrackValue &track = motion_.bone_tracks().at(at);
        return bone_motion_at(track.keyframes, frame, curves_of(track.bone_name));
    }
    return SampledBoneMotion{};
}

SampledCamera sample_camera(const PersistentKeyMap<CameraKeyframe> &keys, FrameIndex frame,
                            const GestureOverrideCurve *candidate) {
    SampledCamera out;
    out.camera.frame = frame;
    if (keys.empty())
        return out;
    const KeyNeighbourhoodOf<CameraKeyframe> near = keys.neighbourhood_of(frame);
    out.has_keys = true;

    const CameraKeyframe *k0 = near.at_or_before != nullptr ? near.at_or_before : near.after;
    const CameraKeyframe *k1 = near.at_or_before != nullptr ? near.after : nullptr;

    out.camera.perspective = k0->perspective;

    if (k1 == nullptr) {
        out.camera.look_at = k0->look_at;
        out.camera.rotation = quat_normalize(Quat{k0->rotation.x, k0->rotation.y, k0->rotation.z, k0->rotation.w});
        out.camera.distance = k0->distance;
        out.camera.fov_degrees = static_cast<float>(k0->fov);
        out.camera.eye = camera_eye(out.camera.look_at, out.camera.rotation, out.camera.distance);
        return out;
    }

    const float range = static_cast<float>(k1->frame - k0->frame);
    const float time = range > 0.0f ? (static_cast<float>(frame) - static_cast<float>(k0->frame)) / range : 0.0f;
    const float yx = vmd_bezier_eval(camera_curve_read(*k1, CameraCurveChannel::LookAtX, candidate), time);
    const float yy = vmd_bezier_eval(camera_curve_read(*k1, CameraCurveChannel::LookAtY, candidate), time);
    const float yz = vmd_bezier_eval(camera_curve_read(*k1, CameraCurveChannel::LookAtZ, candidate), time);
    const float yr = vmd_bezier_eval(camera_curve_read(*k1, CameraCurveChannel::Rotation, candidate), time);
    const float yd = vmd_bezier_eval(camera_curve_read(*k1, CameraCurveChannel::Distance, candidate), time);
    const float yf = vmd_bezier_eval(camera_curve_read(*k1, CameraCurveChannel::Fov, candidate), time);

    out.camera.look_at = Vec3{
        k0->look_at.x + (k1->look_at.x - k0->look_at.x) * yx,
        k0->look_at.y + (k1->look_at.y - k0->look_at.y) * yy,
        k0->look_at.z + (k1->look_at.z - k0->look_at.z) * yz,
    };
    const Quat q0 = quat_normalize(Quat{k0->rotation.x, k0->rotation.y, k0->rotation.z, k0->rotation.w});
    const Quat q1 = quat_normalize(Quat{k1->rotation.x, k1->rotation.y, k1->rotation.z, k1->rotation.w});
    out.camera.rotation = quat_slerp(q0, q1, yr);
    out.camera.distance = k0->distance + (k1->distance - k0->distance) * yd;
    out.camera.fov_degrees =
        static_cast<float>(k0->fov) + (static_cast<float>(k1->fov) - static_cast<float>(k0->fov)) * yf;
    out.camera.eye = camera_eye(out.camera.look_at, out.camera.rotation, out.camera.distance);
    return out;
}

float morph_weight_at(const MorphTrackValue &track, FrameIndex frame) {
    if (track.keyframes.empty())
        return 0.0f;
    const KeyNeighbourhoodOf<MorphKeyframe> near = track.keyframes.neighbourhood_of(frame);
    if (near.at_or_before == nullptr)
        return near.after->weight;
    if (near.after == nullptr)
        return near.at_or_before->weight;
    const MorphKeyframe &k0 = *near.at_or_before;
    const MorphKeyframe &k1 = *near.after;
    const float range = static_cast<float>(k1.frame - k0.frame);
    const float time = range > 0.0f ? (static_cast<float>(frame) - static_cast<float>(k0.frame)) / range : 0.0f;
    return k0.weight + (k1.weight - k0.weight) * time;
}

bool ik_switch_at(const IkTrackValue &track, FrameIndex frame) {
    if (track.keyframes.empty())
        return true;
    const KeyNeighbourhoodOf<IkKeyframe> near = track.keyframes.neighbourhood_of(frame);
    return near.at_or_before != nullptr ? near.at_or_before->enabled : near.after->enabled;
}

bool ik_switch_on(const SampledIk &switches, BoneIndex ik_bone) {
    if (ik_bone < 0 || static_cast<std::size_t>(ik_bone) >= switches.enabled.size())
        return false;
    return switches.enabled[static_cast<std::size_t>(ik_bone)] != 0;
}

const ControllerTrackValue *find_controller_track(const MotionValue &motion, const std::string &name) {
    return controller_track_named(motion, name);
}

bool sample_controller_track(const MotionValue &motion, const std::string &name, FrameIndex frame,
                             SampledController *out, const GestureOverrideCurve *candidate) {
    *out = SampledController{};
    const ControllerTrackValue *track = find_controller_track(motion, name);
    if (track == nullptr)
        return false;
    if (track->keyframes.empty())
        return true;
    const KeyNeighbourhoodOf<BoneKeyframe> near = track->keyframes.neighbourhood_of(frame);
    out->has_keys = true;
    if (near.at_or_before == nullptr || near.after == nullptr) {
        const BoneKeyframe &key = near.at_or_before != nullptr ? *near.at_or_before : *near.after;
        out->offset = key.translation;
        out->rotation = key.rotation;
        return true;
    }
    const BoneKeyframe &k0 = *near.at_or_before;
    const BoneKeyframe &k1 = *near.after;
    const float range = static_cast<float>(k1.frame - k0.frame);
    const float time = range > 0.0f ? (static_cast<float>(frame) - static_cast<float>(k0.frame)) / range : 0.0f;
    const float yx = curve_fraction(bone_curve_read(k1, BoneCurveChannel::TranslationX, candidate), time);
    const float yy = curve_fraction(bone_curve_read(k1, BoneCurveChannel::TranslationY, candidate), time);
    const float yz = curve_fraction(bone_curve_read(k1, BoneCurveChannel::TranslationZ, candidate), time);
    const float yr = curve_fraction(bone_curve_read(k1, BoneCurveChannel::Rotation, candidate), time);
    out->offset = Vec3{k0.translation.x + (k1.translation.x - k0.translation.x) * yx,
                       k0.translation.y + (k1.translation.y - k0.translation.y) * yy,
                       k0.translation.z + (k1.translation.z - k0.translation.z) * yz};
    const Quat q0 = quat_normalize(Quat{k0.rotation.x, k0.rotation.y, k0.rotation.z, k0.rotation.w});
    const Quat q1 = quat_normalize(Quat{k1.rotation.x, k1.rotation.y, k1.rotation.z, k1.rotation.w});
    const Quat mixed = quat_slerp(q0, q1, yr);
    out->rotation = Vec4{mixed.x, mixed.y, mixed.z, mixed.w};
    return true;
}

ControllerWorld controller_in_world(const Vec3 &rest, const SampledController &value, const Mat4 &parent_world) {
    ControllerWorld out;
    out.position = mat4_transform_point(parent_world, rest + value.offset);
    const Quat own = quat_normalize(Quat{value.rotation.x, value.rotation.y, value.rotation.z, value.rotation.w});
    out.rotation = quat_normalize(quat_mul(quat_from_mat4(parent_world), own));
    return out;
}

}
