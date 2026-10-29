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

template <typename Keys> TrackKeyIndex build_key_index(const Keys &keys) {
    TrackKeyIndex index;
    index.table = static_cast<const void *>(keys.data());
    index.ordered.resize(keys.size());
    for (std::size_t i = 0; i < keys.size(); i++) {
        index.ordered[i] = std::make_pair(keys[i].frame, static_cast<std::uint32_t>(i));
    }
    std::sort(index.ordered.begin(), index.ordered.end());
    return index;
}

KeySpan locate_span(const TrackKeyIndex &index, FrameIndex frame) {
    KeySpan span;
    const std::size_t size = index.ordered.size();
    if (size == 0)
        return span;
    std::size_t lo = 0;
    std::size_t hi = size;
    while (lo < hi) {
        const std::size_t mid = lo + (hi - lo) / 2;
        if (index.ordered[mid].first <= frame) {
            lo = mid + 1;
        } else {
            hi = mid;
        }
    }
    span.first = index.ordered.front().second;
    if (lo > 0) {
        span.has_left = true;
        span.left = index.ordered[lo - 1].second;
    }
    if (lo < size) {
        span.has_right = true;
        span.right = index.ordered[lo].second;
    }
    return span;
}

template <typename Keys> KeySpan locate_span_in(const TrackKeyIndex &index, const Keys &keys, FrameIndex frame) {
    if (index.table == static_cast<const void *>(keys.data()) && index.ordered.size() == keys.size()) {
        return locate_span(index, frame);
    }
    return locate_span_by_scan(keys, frame);
}

}

MotionSampler::MotionSampler(const ModelInstance &model) : model_(model) {
    const Motion &motion = model.motion;

    bone_track_bone_.reserve(motion.bone_tracks.size());
    bone_track_index_.reserve(motion.bone_tracks.size());
    for (const BoneTrack &track : motion.bone_tracks) {
        const BoneIndex bone = model.skeleton().find(track.bone_name);
        bone_track_bone_.push_back(bone);
        bone_track_index_.push_back(build_key_index(track.keyframes));
        if (bone < 0) {
            stats_.bone_tracks_unmatched++;
        } else if (!track.keyframes.empty()) {
            stats_.driven_bones++;
        }
    }
    stats_.bone_tracks = motion.bone_tracks.size();

    morph_track_morph_.reserve(motion.morph_tracks.size());
    morph_track_index_.reserve(motion.morph_tracks.size());
    for (const MorphTrack &track : motion.morph_tracks) {
        int index = -1;
        for (std::size_t i = 0; i < model.morphs().size(); i++) {
            if (model.morphs()[i].name == track.morph_name) {
                index = static_cast<int>(i);
                break;
            }
        }
        morph_track_morph_.push_back(index);
        morph_track_index_.push_back(build_key_index(track.keyframes));
        if (index < 0)
            stats_.morph_tracks_unmatched++;
    }
    stats_.morph_tracks = motion.morph_tracks.size();

    ik_track_bone_.reserve(motion.ik_tracks.size());
    ik_track_index_.reserve(motion.ik_tracks.size());
    for (const IkTrack &track : motion.ik_tracks) {
        const BoneIndex bone = model.skeleton().find(track.bone_name);
        ik_track_bone_.push_back(bone);
        ik_track_index_.push_back(build_key_index(track.keyframes));
        if (bone < 0)
            stats_.ik_tracks_unmatched++;
    }
    stats_.ik_tracks = motion.ik_tracks.size();
}

void MotionSampler::sample(FrameIndex frame, SampledMotion &out) const {
    out.resize(model_);
    const Motion &motion = model_.motion;

    for (std::size_t t = 0; t < motion.bone_tracks.size(); t++) {
        const BoneIndex bone = bone_track_bone_[t];
        if (bone < 0)
            continue;
        const std::vector<BoneKeyframe> &keys = motion.bone_tracks[t].keyframes;
        if (keys.empty())
            continue;

        SampledBoneMotion &dst = out.bones[static_cast<std::size_t>(bone)];
        dst.has_keys = true;

        const KeySpan span = locate_span_in(bone_track_index_[t], keys, frame);
        if (!span.has_left) {
            dst.translate = keys[span.first].translation;
            dst.rotate = quat_normalize(Quat{keys[span.first].rotation.x, keys[span.first].rotation.y,
                                             keys[span.first].rotation.z, keys[span.first].rotation.w});
            continue;
        }
        if (!span.has_right) {
            dst.translate = keys[span.left].translation;
            dst.rotate = quat_normalize(Quat{keys[span.left].rotation.x, keys[span.left].rotation.y,
                                             keys[span.left].rotation.z, keys[span.left].rotation.w});
            continue;
        }

        const BoneKeyframe &k0 = keys[span.left];
        const BoneKeyframe &k1 = keys[span.right];
        const float range = static_cast<float>(k1.frame - k0.frame);
        const float time = range > 0.0f ? (static_cast<float>(frame) - static_cast<float>(k0.frame)) / range : 0.0f;
        const float yx = vmd_bezier_eval(k1.ix, time);
        const float yy = vmd_bezier_eval(k1.iy, time);
        const float yz = vmd_bezier_eval(k1.iz, time);
        const float yr = vmd_bezier_eval(k1.irotation, time);
        dst.translate = Vec3{
            k0.translation.x + (k1.translation.x - k0.translation.x) * yx,
            k0.translation.y + (k1.translation.y - k0.translation.y) * yy,
            k0.translation.z + (k1.translation.z - k0.translation.z) * yz,
        };
        const Quat q0 = quat_normalize(Quat{k0.rotation.x, k0.rotation.y, k0.rotation.z, k0.rotation.w});
        const Quat q1 = quat_normalize(Quat{k1.rotation.x, k1.rotation.y, k1.rotation.z, k1.rotation.w});
        dst.rotate = quat_slerp(q0, q1, yr);
    }

    for (std::size_t t = 0; t < motion.morph_tracks.size(); t++) {
        const int morph = morph_track_morph_[t];
        if (morph < 0)
            continue;
        const std::vector<MorphKeyframe> &keys = motion.morph_tracks[t].keyframes;
        if (keys.empty())
            continue;

        const KeySpan span = locate_span_in(morph_track_index_[t], keys, frame);
        float weight = 0.0f;
        if (!span.has_left) {
            weight = keys[span.first].weight;
        } else if (!span.has_right) {
            weight = keys[span.left].weight;
        } else {
            const MorphKeyframe &k0 = keys[span.left];
            const MorphKeyframe &k1 = keys[span.right];
            const float range = static_cast<float>(k1.frame - k0.frame);
            const float time = range > 0.0f ? (static_cast<float>(frame) - static_cast<float>(k0.frame)) / range : 0.0f;
            weight = k0.weight + (k1.weight - k0.weight) * time;
        }
        out.morph_weights[static_cast<std::size_t>(morph)] = weight;
    }

    for (std::size_t t = 0; t < motion.ik_tracks.size(); t++) {
        const BoneIndex bone = ik_track_bone_[t];
        if (bone < 0)
            continue;
        const std::vector<IkKeyframe> &keys = motion.ik_tracks[t].keyframes;
        if (keys.empty())
            continue;

        const KeySpan span = locate_span_in(ik_track_index_[t], keys, frame);
        const bool enabled = span.has_left ? keys[span.left].enabled : keys[span.first].enabled;
        out.ik_enabled[static_cast<std::size_t>(bone)] = enabled ? 1 : 0;
    }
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

const ControllerTrack *find_controller_track(const Motion &motion, const std::string &name) {
    for (const ControllerTrack &track : motion.controller_tracks) {
        if (track.name == name)
            return &track;
    }
    return nullptr;
}

bool sample_controller_track(const Motion &motion, const std::string &name, FrameIndex frame, SampledController *out) {
    *out = SampledController{};
    const ControllerTrack *track = find_controller_track(motion, name);
    if (track == nullptr)
        return false;
    const std::vector<ControllerKeyframe> &keys = track->keyframes;
    if (keys.empty())
        return true;
    out->has_keys = true;
    const KeySpan span = locate_span_by_scan(keys, frame);
    if (!span.has_left || !span.has_right) {
        const ControllerKeyframe &key = keys[span.has_left ? span.left : span.first];
        out->offset = key.position;
        out->rotation = key.rotation;
        return true;
    }
    const ControllerKeyframe &k0 = keys[span.left];
    const ControllerKeyframe &k1 = keys[span.right];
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

ControllerWorld controller_in_world(const ControllerTrack &track, const SampledController &value,
                                    const Mat4 &parent_world) {
    ControllerWorld out;
    out.position = mat4_transform_point(parent_world, track.rest + value.offset);
    const Quat own = quat_normalize(Quat{value.rotation.x, value.rotation.y, value.rotation.z, value.rotation.w});
    out.rotation = quat_normalize(quat_mul(quat_from_mat4(parent_world), own));
    return out;
}

}
