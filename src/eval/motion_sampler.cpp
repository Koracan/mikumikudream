#include "eval/motion_sampler.h"

#include <algorithm>

namespace mmdm {
namespace {

// 贝塞尔曲线上的 y 分量（控制点 (0,0) (x1,y1) (x2,y2) (1,1)）。
float cubic_y(float y1, float y2, float t) {
    const float it = 1.0f - t;
    return 3.0f * t * it * it * y1 + 3.0f * t * t * it * y2 + t * t * t;
}

float cubic_x(float x1, float x2, float t) {
    const float it = 1.0f - t;
    return 3.0f * t * it * it * x1 + 3.0f * t * t * it * x2 + t * t * t;
}

float quantized(std::uint8_t v) { return static_cast<float>(v) / 127.0f; }

}  // namespace

float vmd_bezier_eval_x(const InterpolationCurve& curve, float t) {
    return cubic_x(quantized(curve.x1), quantized(curve.x2), t);
}

float vmd_bezier_eval_y(const InterpolationCurve& curve, float t) {
    return cubic_y(quantized(curve.y1), quantized(curve.y2), t);
}

float vmd_bezier_find_x(const InterpolationCurve& curve, float time) {
    // saba 的 VMDBezier::FindBezierX：e = 1e-5 的二分（VMDAnimation.cpp:77-99）。
    // 这里加上迭代上限，避免退化曲线（x1=x2=control 造成 |time - x| 永远大于 e）把求值挂死。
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

float vmd_bezier_eval(const InterpolationCurve& curve, float time) {
    // 落在键上时直接给键值（time 恰好是 0）。
    // 为什么值得短路：saba 即使落在关键帧上也会走 FindBezierX 的二分，曲线退化（x1 = x2 = 0）时
    // y 的残差可达 ~2e-3 —— 票 04 实测：去掉这条短路后，与 saba 的 hutao+tok-baked（帧 0..20，
    // 5250 个样本）逐元素最大偏差从 3.8e-6 涨到 2.07e-3，超 1e-3 容差的样本 33/5250。
    // MMD 在关键帧上给的就是键值（烘焙的语义也要求「按纯 FK 播放得到相同结果」），所以这里保留精确值。
    if (time <= 0.0f) return 0.0f;
    if (time >= 1.0f) return 1.0f;
    return vmd_bezier_eval_y(curve, vmd_bezier_find_x(curve, time));
}

MotionSampler::MotionSampler(const ModelInstance& model) : model_(model) {
    const Motion& motion = model.motion;

    bone_track_bone_.reserve(motion.bone_tracks.size());
    for (const BoneTrack& track : motion.bone_tracks) {
        const BoneIndex bone = model.skeleton.find(track.bone_name);
        bone_track_bone_.push_back(bone);
        if (bone < 0) {
            stats_.bone_tracks_unmatched++;
        } else if (!track.keyframes.empty()) {
            stats_.driven_bones++;
        }
    }
    stats_.bone_tracks = motion.bone_tracks.size();

    morph_track_morph_.reserve(motion.morph_tracks.size());
    for (const MorphTrack& track : motion.morph_tracks) {
        int index = -1;
        for (std::size_t i = 0; i < model.morphs.size(); i++) {
            if (model.morphs[i].name == track.morph_name) {
                index = static_cast<int>(i);
                break;
            }
        }
        morph_track_morph_.push_back(index);
        if (index < 0) stats_.morph_tracks_unmatched++;
    }
    stats_.morph_tracks = motion.morph_tracks.size();

    ik_track_bone_.reserve(motion.ik_tracks.size());
    for (const IkTrack& track : motion.ik_tracks) {
        const BoneIndex bone = model.skeleton.find(track.bone_name);
        ik_track_bone_.push_back(bone);
        if (bone < 0) stats_.ik_tracks_unmatched++;
    }
    stats_.ik_tracks = motion.ik_tracks.size();
}

void MotionSampler::sample(FrameIndex frame, SampledMotion& out) const {
    out.resize(model_);
    const Motion& motion = model_.motion;

    for (std::size_t t = 0; t < motion.bone_tracks.size(); t++) {
        const BoneIndex bone = bone_track_bone_[t];
        if (bone < 0) continue;
        const std::vector<BoneKeyframe>& keys = motion.bone_tracks[t].keyframes;
        if (keys.empty()) continue;

        SampledBoneMotion& dst = out.bones[static_cast<std::size_t>(bone)];
        dst.has_keys = true;

        // 最后一个 frame <= 目标帧 的键；早于第一个键时用第一个键。
        std::size_t last_le = keys.size();   // 哨兵：没有 <= 目标帧的键
        for (std::size_t i = 0; i < keys.size(); i++) {
            if (keys[i].frame <= frame) {
                last_le = i;
            } else {
                break;
            }
        }
        if (last_le == keys.size()) {   // 目标帧早于第一个键：常数外推
            dst.translate = keys.front().translation;
            dst.rotate = quat_normalize(Quat{keys.front().rotation.x, keys.front().rotation.y,
                                             keys.front().rotation.z, keys.front().rotation.w});
            continue;
        }
        if (last_le + 1 >= keys.size()) {   // 目标帧在最后一个键之后：常数外推
            dst.translate = keys[last_le].translation;
            dst.rotate = quat_normalize(Quat{keys[last_le].rotation.x, keys[last_le].rotation.y,
                                             keys[last_le].rotation.z, keys[last_le].rotation.w});
            continue;
        }

        const BoneKeyframe& k0 = keys[last_le];
        const BoneKeyframe& k1 = keys[last_le + 1];
        const float range = static_cast<float>(k1.frame - k0.frame);
        const float time = range > 0.0f ? (static_cast<float>(frame) - static_cast<float>(k0.frame)) / range : 0.0f;
        const float yx = vmd_bezier_eval(k0.ix, time);
        const float yy = vmd_bezier_eval(k0.iy, time);
        const float yz = vmd_bezier_eval(k0.iz, time);
        const float yr = vmd_bezier_eval(k0.irotation, time);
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
        if (morph < 0) continue;
        const std::vector<MorphKeyframe>& keys = motion.morph_tracks[t].keyframes;
        if (keys.empty()) continue;

        std::size_t last_le = keys.size();
        for (std::size_t i = 0; i < keys.size(); i++) {
            if (keys[i].frame <= frame) {
                last_le = i;
            } else {
                break;
            }
        }
        float weight = 0.0f;
        if (last_le == keys.size()) {
            weight = keys.front().weight;
        } else if (last_le + 1 >= keys.size()) {
            weight = keys[last_le].weight;
        } else {
            const MorphKeyframe& k0 = keys[last_le];
            const MorphKeyframe& k1 = keys[last_le + 1];
            const float range = static_cast<float>(k1.frame - k0.frame);
            const float time = range > 0.0f ? (static_cast<float>(frame) - static_cast<float>(k0.frame)) / range : 0.0f;
            weight = k0.weight + (k1.weight - k0.weight) * time;   // 形态键是线性插值
        }
        out.morph_weights[static_cast<std::size_t>(morph)] = weight;
    }

    for (std::size_t t = 0; t < motion.ik_tracks.size(); t++) {
        const BoneIndex bone = ik_track_bone_[t];
        if (bone < 0) continue;
        const std::vector<IkKeyframe>& keys = motion.ik_tracks[t].keyframes;
        if (keys.empty()) continue;

        std::size_t last_le = keys.size();
        for (std::size_t i = 0; i < keys.size(); i++) {
            if (keys[i].frame <= frame) {
                last_le = i;
            } else {
                break;
            }
        }
        const bool enabled = (last_le == keys.size()) ? keys.front().enabled : keys[last_le].enabled;
        out.ik_enabled[static_cast<std::size_t>(bone)] = enabled ? 1 : 0;
    }
}

}  // namespace mmdm
