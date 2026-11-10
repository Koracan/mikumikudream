#include "eval/motion_sampler.h"

#include <algorithm>

namespace mmdm {
namespace {

float cubic_y(float y1, float y2, float t) {
    const float it = 1.0f - t;
    return 3.0f * t * it * it * y1 + 3.0f * t * t * it * y2 + t * t * t;
}

float cubic_x(float x1, float x2, float t) {
    const float it = 1.0f - t;
    return 3.0f * t * it * it * x1 + 3.0f * t * t * it * x2 + t * t * t;
}

float quantized(std::uint8_t v) { return static_cast<float>(v) / 127.0f; }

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

struct KeySpan {
    std::size_t left = 0;
    std::size_t right = 0;
    std::size_t first = 0;
    bool has_left = false;
    bool has_right = false;
};

//   The interpolation a bone key pair carries: one bone's value at one frame, read off that bone's own track.
//   Both the one-bone query and the whole-pose sample call this, so the curves and the slerp live in one place.
SampledBoneMotion the_bone_motion_at(const PersistentKeyMap<BoneKeyframe> &keys, FrameIndex frame) {
    SampledBoneMotion out;
    const KeyNeighbourhoodOf<BoneKeyframe> near = keys.neighbourhood_of(frame);
    if (near.first == nullptr)
        return out;
    out.has_keys = true;
    if (near.at_or_before == nullptr) {
        out.translate = near.first->translation;
        out.rotate = quat_normalize(
            Quat{near.first->rotation.x, near.first->rotation.y, near.first->rotation.z, near.first->rotation.w});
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
    const float yx = vmd_bezier_eval(k1.ix, time);
    const float yy = vmd_bezier_eval(k1.iy, time);
    const float yz = vmd_bezier_eval(k1.iz, time);
    const float yr = vmd_bezier_eval(k1.irotation, time);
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

//   That IK track's switch at that frame; a track with no key at all says on, which is what a motion that never
//   wrote that switch means.
bool the_ik_switch_at(const IkTrackValue &track, FrameIndex frame) {
    const KeyNeighbourhoodOf<IkKeyframe> near = track.keyframes.neighbourhood_of(frame);
    if (near.first == nullptr)
        return true;
    return near.at_or_before != nullptr ? near.at_or_before->enabled : near.first->enabled;
}

template <typename Keys> KeySpan locate_span_by_scan(const Keys &keys, FrameIndex frame) {
    KeySpan span;
    bool have_first = false;
    FrameIndex first_frame = 0;
    FrameIndex left_frame = 0;
    FrameIndex right_frame = 0;
    for (std::size_t i = 0; i < keys.size(); i++) {
        const FrameIndex f = keys[i].frame;
        if (!have_first || f < first_frame) {
            have_first = true;
            first_frame = f;
            span.first = i;
        }
        if (f <= frame) {
            if (!span.has_left || f >= left_frame) {
                span.has_left = true;
                left_frame = f;
                span.left = i;
            }
        } else if (!span.has_right || f < right_frame) {
            span.has_right = true;
            right_frame = f;
            span.right = i;
        }
    }
    return span;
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

    ik_track_bone_.reserve(motion.ik_tracks().size());
    motion.ik_tracks().for_each(
        [this](const IkTrackValue &track) { ik_track_bone_.push_back(asset_.skeleton.find(track.bone_name)); });
}

void MotionSampler::sample(FrameIndex frame, SampledMotion &out) const {
    out.resize(asset_);
    const MotionValue &motion = motion_;

    std::size_t bone_at = 0;
    motion.bone_tracks().for_each([&](const BoneTrackValue &track) {
        const BoneIndex bone = bone_track_bone_[bone_at++];
        if (bone < 0)
            return;
        const SampledBoneMotion value = the_bone_motion_at(track.keyframes, frame);
        if (!value.has_keys)
            return;
        out.bones[static_cast<std::size_t>(bone)] = value;
    });

    std::size_t morph_at = 0;
    motion.morph_tracks().for_each([&](const MorphTrackValue &track) {
        const int morph = morph_track_morph_[morph_at++];
        if (morph < 0)
            return;
        const KeyNeighbourhoodOf<MorphKeyframe> near = track.keyframes.neighbourhood_of(frame);
        if (near.first == nullptr)
            return;

        float weight = 0.0f;
        if (near.at_or_before == nullptr) {
            weight = near.first->weight;
        } else if (near.after == nullptr) {
            weight = near.at_or_before->weight;
        } else {
            const MorphKeyframe &k0 = *near.at_or_before;
            const MorphKeyframe &k1 = *near.after;
            const float range = static_cast<float>(k1.frame - k0.frame);
            const float time = range > 0.0f ? (static_cast<float>(frame) - static_cast<float>(k0.frame)) / range : 0.0f;
            weight = k0.weight + (k1.weight - k0.weight) * time;
        }
        out.morph_weights[static_cast<std::size_t>(morph)] = weight;
    });

    std::size_t ik_at = 0;
    motion.ik_tracks().for_each([&](const IkTrackValue &track) {
        const BoneIndex bone = ik_track_bone_[ik_at++];
        if (bone < 0)
            return;
        out.ik_enabled[static_cast<std::size_t>(bone)] = the_ik_switch_at(track, frame) ? 1 : 0;
    });
}

SampledBoneMotion MotionSampler::bone_at(FrameIndex frame, BoneIndex bone) const {
    if (bone < 0)
        return SampledBoneMotion{};
    for (std::size_t at = 0; at < bone_track_bone_.size(); at++) {
        if (bone_track_bone_[at] == bone)
            return the_bone_motion_at(motion_.bone_tracks().at(at).keyframes, frame);
    }
    return SampledBoneMotion{};
}

bool MotionSampler::ik_switch_at(FrameIndex frame, BoneIndex bone) const {
    if (bone < 0 || static_cast<std::size_t>(bone) >= asset_.skeleton.bones.size())
        return false;
    for (std::size_t at = 0; at < ik_track_bone_.size(); at++) {
        if (ik_track_bone_[at] == bone)
            return the_ik_switch_at(motion_.ik_tracks().at(at), frame);
    }
    return true;
}

SampledCamera sample_camera(const std::vector<CameraKeyframe> &keys, FrameIndex frame) {
    SampledCamera out;
    out.camera.frame = frame;
    if (keys.empty()) {
        return out;
    }
    out.has_keys = true;

    const KeySpan span = locate_span_by_scan(keys, frame);
    const CameraKeyframe *k0 = nullptr;
    const CameraKeyframe *k1 = nullptr;
    if (!span.has_left) {
        k0 = &keys[span.first];
    } else if (!span.has_right) {
        k0 = &keys[span.left];
    } else {
        k0 = &keys[span.left];
        k1 = &keys[span.right];
    }

    out.camera.perspective = k0->perspective;

    if (k1 == nullptr) {
        out.camera.look_at = k0->look_at;
        out.camera.angle = k0->angle;
        out.camera.distance = k0->distance;
        out.camera.fov_degrees = static_cast<float>(k0->fov);
        out.camera.eye = camera_eye(out.camera.look_at, out.camera.angle, out.camera.distance);
        return out;
    }

    const float range = static_cast<float>(k1->frame - k0->frame);
    const float time = range > 0.0f ? (static_cast<float>(frame) - static_cast<float>(k0->frame)) / range : 0.0f;
    const float yx = vmd_bezier_eval(k1->ix, time);
    const float yy = vmd_bezier_eval(k1->iy, time);
    const float yz = vmd_bezier_eval(k1->iz, time);
    const float yr = vmd_bezier_eval(k1->irotation, time);
    const float yd = vmd_bezier_eval(k1->idistance, time);
    const float yf = vmd_bezier_eval(k1->ifov, time);

    out.camera.look_at = Vec3{
        k0->look_at.x + (k1->look_at.x - k0->look_at.x) * yx,
        k0->look_at.y + (k1->look_at.y - k0->look_at.y) * yy,
        k0->look_at.z + (k1->look_at.z - k0->look_at.z) * yz,
    };
    out.camera.angle = Vec3{
        k0->angle.x + (k1->angle.x - k0->angle.x) * yr,
        k0->angle.y + (k1->angle.y - k0->angle.y) * yr,
        k0->angle.z + (k1->angle.z - k0->angle.z) * yr,
    };
    out.camera.distance = k0->distance + (k1->distance - k0->distance) * yd;
    out.camera.fov_degrees =
        static_cast<float>(k0->fov) + (static_cast<float>(k1->fov) - static_cast<float>(k0->fov)) * yf;
    out.camera.eye = camera_eye(out.camera.look_at, out.camera.angle, out.camera.distance);
    return out;
}

bool ik_switch_on(const SampledMotion &sampled, BoneIndex ik_bone) {
    if (ik_bone < 0 || static_cast<std::size_t>(ik_bone) >= sampled.ik_enabled.size())
        return false;
    return sampled.ik_enabled[static_cast<std::size_t>(ik_bone)] != 0;
}

const ControllerTrackValue *find_controller_track(const MotionValue &motion, const std::string &name) {
    return the_controller_track_named(motion, name);
}

bool sample_controller_track(const MotionValue &motion, const std::string &name, FrameIndex frame,
                             SampledController *out) {
    *out = SampledController{};
    const ControllerTrackValue *track = find_controller_track(motion, name);
    if (track == nullptr)
        return false;
    const KeyNeighbourhoodOf<ControllerKeyframe> near = track->keyframes.neighbourhood_of(frame);
    if (near.first == nullptr)
        return true;
    out->has_keys = true;
    if (near.at_or_before == nullptr || near.after == nullptr) {
        const ControllerKeyframe &key = near.at_or_before != nullptr ? *near.at_or_before : *near.first;
        out->offset = key.position;
        out->rotation = key.rotation;
        return true;
    }
    const ControllerKeyframe &k0 = *near.at_or_before;
    const ControllerKeyframe &k1 = *near.after;
    const float range = static_cast<float>(k1.frame - k0.frame);
    const float time = range > 0.0f ? (static_cast<float>(frame) - static_cast<float>(k0.frame)) / range : 0.0f;
    out->offset = Vec3{k0.position.x + (k1.position.x - k0.position.x) * time,
                       k0.position.y + (k1.position.y - k0.position.y) * time,
                       k0.position.z + (k1.position.z - k0.position.z) * time};
    const Quat q0 = quat_normalize(Quat{k0.rotation.x, k0.rotation.y, k0.rotation.z, k0.rotation.w});
    const Quat q1 = quat_normalize(Quat{k1.rotation.x, k1.rotation.y, k1.rotation.z, k1.rotation.w});
    const Quat mixed = quat_slerp(q0, q1, time);
    out->rotation = Vec4{mixed.x, mixed.y, mixed.z, mixed.w};
    return true;
}

ControllerWorld controller_in_world(const ControllerTrackValue &track, const SampledController &value,
                                    const Mat4 &parent_world) {
    ControllerWorld out;
    out.position = mat4_transform_point(parent_world, track.rest + value.offset);
    const Quat own = quat_normalize(Quat{value.rotation.x, value.rotation.y, value.rotation.z, value.rotation.w});
    out.rotation = quat_normalize(quat_mul(quat_from_mat4(parent_world), own));
    return out;
}

}
