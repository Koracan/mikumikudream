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

}  // namespace

float vmd_bezier_eval_x(const InterpolationCurve& curve, float t) {
    return cubic_x(quantized(curve.x1), quantized(curve.x2), t);
}

float vmd_bezier_eval_y(const InterpolationCurve& curve, float t) {
    return cubic_y(quantized(curve.y1), quantized(curve.y2), t);
}

float vmd_bezier_find_x(const InterpolationCurve& curve, float time) {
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
    // 为什么值得短路：saba 即使落在关键帧上也会走 FindBezierX 的二分，曲线退化（x1 = x2 = 0）时
    if (time <= 0.0f) return 0.0f;
    if (time >= 1.0f) return 1.0f;
    return vmd_bezier_eval_y(curve, vmd_bezier_find_x(curve, time));
}

namespace {

// **逐位等价**：取到的下标、用的曲线、乘加顺序都不变。
struct KeySpan {
    std::size_t left = 0;    // 左端点下标
    std::size_t right = 0;   // 右端点下标
    std::size_t first = 0;   // 帧号最小的键
    bool has_left = false;
    bool has_right = false;
};

// 全扫一遍那一段（相机轨与索引护栏用它）。三条取值规则是**参考实现**，别改：
// 同帧时左端用「>= 取靠后」、右端与首键用「< 取靠前」——键索引必须复现这三条。
template <typename Keys>
KeySpan locate_span_by_scan(const Keys& keys, FrameIndex frame) {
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

template <typename Keys>
TrackKeyIndex build_key_index(const Keys& keys) {
    TrackKeyIndex index;
    index.table = static_cast<const void*>(keys.data());
    index.ordered.resize(keys.size());
    for (std::size_t i = 0; i < keys.size(); i++) {
        index.ordered[i] = std::make_pair(keys[i].frame, static_cast<std::uint32_t>(i));
    }
    // pair 的次序 = 先帧号、后下标 ⇒ 帧号相同的键按键下标定序（全扫那段「同帧取靠后 / 靠前」的取舍
    // 因此落在唯一的位置上），排序结果与算法无关。
    std::sort(index.ordered.begin(), index.ordered.end());
    return index;
}

// 索引版：只有一处二分（第一个「帧号 > 目标」的位置），三条取值规则由它的两侧给出。
KeySpan locate_span(const TrackKeyIndex& index, FrameIndex frame) {
    KeySpan span;
    const std::size_t size = index.ordered.size();
    if (size == 0) return span;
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

// 取区间：索引认得出这份键表就用索引，认不出（调用方在采样器活着的时候换了键表）就退回全扫。
// 这条护栏是**安全**用的、不是承重的：索引里的下标属于建表那一刻那份键表，键表换短了还拿旧下标读
// 就是越界；退回全扫则值永远与改前逐位相同（只是那一帧慢）。代价是每条轨每帧两次比较。
template <typename Keys>
KeySpan locate_span_in(const TrackKeyIndex& index, const Keys& keys, FrameIndex frame) {
    if (index.table == static_cast<const void*>(keys.data()) && index.ordered.size() == keys.size()) {
        return locate_span(index, frame);
    }
    return locate_span_by_scan(keys, frame);
}

}  // namespace

MotionSampler::MotionSampler(const ModelInstance& model) : model_(model) {
    const Motion& motion = model.motion;

    bone_track_bone_.reserve(motion.bone_tracks.size());
    bone_track_index_.reserve(motion.bone_tracks.size());
    for (const BoneTrack& track : motion.bone_tracks) {
        const BoneIndex bone = model.skeleton.find(track.bone_name);
        bone_track_bone_.push_back(bone);
        // 键索引与它描述的那份键表一起建：构造采样器是**唯一**该付这笔排序代价的地方
        // （在那之前，每次采样都把这条轨的键全扫一遍；见 motion_sampler.h 的 TrackKeyIndex）。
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
    for (const MorphTrack& track : motion.morph_tracks) {
        int index = -1;
        for (std::size_t i = 0; i < model.morphs.size(); i++) {
            if (model.morphs[i].name == track.morph_name) {
                index = static_cast<int>(i);
                break;
            }
        }
        morph_track_morph_.push_back(index);
        morph_track_index_.push_back(build_key_index(track.keyframes));
        if (index < 0) stats_.morph_tracks_unmatched++;
    }
    stats_.morph_tracks = motion.morph_tracks.size();

    ik_track_bone_.reserve(motion.ik_tracks.size());
    ik_track_index_.reserve(motion.ik_tracks.size());
    for (const IkTrack& track : motion.ik_tracks) {
        const BoneIndex bone = model.skeleton.find(track.bone_name);
        ik_track_bone_.push_back(bone);
        ik_track_index_.push_back(build_key_index(track.keyframes));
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

        const KeySpan span = locate_span_in(bone_track_index_[t], keys, frame);
        if (!span.has_left) {   // 目标帧早于全部键：常数外推
            dst.translate = keys[span.first].translation;
            dst.rotate = quat_normalize(Quat{keys[span.first].rotation.x, keys[span.first].rotation.y,
                                             keys[span.first].rotation.z, keys[span.first].rotation.w});
            continue;
        }
        if (!span.has_right) {   // 目标帧在最后一个键之后：常数外推
            dst.translate = keys[span.left].translation;
            dst.rotate = quat_normalize(Quat{keys[span.left].rotation.x, keys[span.left].rotation.y,
                                             keys[span.left].rotation.z, keys[span.left].rotation.w});
            continue;
        }

        const BoneKeyframe& k0 = keys[span.left];
        const BoneKeyframe& k1 = keys[span.right];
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
        if (morph < 0) continue;
        const std::vector<MorphKeyframe>& keys = motion.morph_tracks[t].keyframes;
        if (keys.empty()) continue;

        const KeySpan span = locate_span_in(morph_track_index_[t], keys, frame);
        float weight = 0.0f;
        if (!span.has_left) {
            weight = keys[span.first].weight;
        } else if (!span.has_right) {
            weight = keys[span.left].weight;
        } else {
            const MorphKeyframe& k0 = keys[span.left];
            const MorphKeyframe& k1 = keys[span.right];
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

        const KeySpan span = locate_span_in(ik_track_index_[t], keys, frame);
        const bool enabled = span.has_left ? keys[span.left].enabled : keys[span.first].enabled;
        out.ik_enabled[static_cast<std::size_t>(bone)] = enabled ? 1 : 0;
    }
}


SampledCamera sample_camera(const std::vector<CameraKeyframe>& keys, FrameIndex frame) {
    SampledCamera out;
    out.camera.frame = frame;
    if (keys.empty()) {
        return out;   // has_keys = false：调用方不许把默认值当"解出来的相机"
    }
    out.has_keys = true;

    // 相机轨留在全扫上：这是一个**自由函数**，每次采样都从调用方手里拿到键表，没有能挂索引的常驻宿主，
    // 现场建一张索引要把它排序（比扫一遍还贵）；相机的键通常只有几百条，不在这条路的开销里。
    const KeySpan span = locate_span_by_scan(keys, frame);
    const CameraKeyframe* k0 = nullptr;   // 左端点（或唯一的那个端点）
    const CameraKeyframe* k1 = nullptr;   // 右端点（目标键；它的曲线描述这一段）
    if (!span.has_left) {
        k0 = &keys[span.first];           // 目标帧早于全部键：常数外推（帧号最小的键）
    } else if (!span.has_right) {
        k0 = &keys[span.left];            // 目标帧在最后一个键之后：常数外推（左端点）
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
    const float yr = vmd_bezier_eval(k1->irotation, time);   // 相机只有一个旋转通道，三个分量共用它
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
    out.camera.fov_degrees = static_cast<float>(k0->fov) + (static_cast<float>(k1->fov) - static_cast<float>(k0->fov)) * yf;
    out.camera.eye = camera_eye(out.camera.look_at, out.camera.angle, out.camera.distance);
    return out;
}

bool ik_switch_on(const SampledMotion& sampled, BoneIndex ik_bone) {
    if (ik_bone < 0 || static_cast<std::size_t>(ik_bone) >= sampled.ik_enabled.size()) return false;
    return sampled.ik_enabled[static_cast<std::size_t>(ik_bone)] != 0;
}

}  // namespace mmdm
