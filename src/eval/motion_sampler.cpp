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
    // y 的残差会**超过我们那条 1e-3 容差** —— 票 04 实测：去掉这条短路后，与 saba 的 那两份第三方见证-baked
    // （帧 （帧域按政策移除），样本数按政策移除）逐元素最大偏差从 1e-6 量级涨到 1e-3 量级之上，超容差的样本不再
    // 是 0 个（具体读数按政策移除：它们采自被移除的那份见证）。
    // MMD 在关键帧上给的就是键值（烘焙的语义也要求「按纯 FK 播放得到相同结果」），所以这里保留精确值。
    if (time <= 0.0f) return 0.0f;
    if (time >= 1.0f) return 1.0f;
    return vmd_bezier_eval_y(curve, vmd_bezier_find_x(curve, time));
}

namespace {

// 票 12：轨道里的键**不能**假定按帧号升序。
// 真实文件里同一根骨的键可以乱序（`（已移除的本机第三方见证现场）` 的 `右ひじ` 的键在文件里**不是**按帧号升序的；
// 具体帧号按政策移除）。
// 下面的定位规则等价于「先把轨道按帧号**稳定**排序，再取 <= 目标帧的最后一个键与它的后继」：
//   * 左端点：frame <= 目标帧 里帧号最大的键（同帧号取文件里靠后的那个）；
//   * 右端点：frame 严格大于目标帧 里帧号最小的键（同帧号取文件里靠前的那个）；
//   * 一个 <= 目标帧 的键都没有时，用「帧号最小的键」（不是文件里的第一个）做常数外推；
//   * 没有 > 目标帧 的键时，用左端点做常数外推。
// 轨道本来就升序时（绝大多数文件），这一条与旧的「按文件顺序扫、遇到第一个 frame > 目标帧 就 break」
// **逐位等价**：取到的下标、用的曲线、乘加顺序都不变。
// 现在读侧（nanoem 在 nanoem.c:5322 / 5354 / 5480 对骨/形态/表示枠键都做了 qsort）已经给的是升序，
// 所以这里是纯防御：取样不再依赖读侧是否排序。
struct KeySpan {
    std::size_t left = 0;    // 左端点下标
    std::size_t right = 0;   // 右端点下标
    std::size_t first = 0;   // 帧号最小的键
    bool has_left = false;
    bool has_right = false;
};

template <typename Keys>
KeySpan locate_span(const Keys& keys, FrameIndex frame) {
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

}  // namespace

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

        // 按帧号定位区间（不假定文件顺序升序，见 locate_span）。
        const KeySpan span = locate_span(keys, frame);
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
        // 插值曲线**属于区间的右端点（目标键 k1）**，不是左端点 —— 见 motion_sampler.h
        // 「插值曲线的归属」一节的证据链。区间的归一化时间仍然由 k0/k1 的帧号定义，
        // 只是拿来查表的那条曲线来自 k1。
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

        const KeySpan span = locate_span(keys, frame);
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

        const KeySpan span = locate_span(keys, frame);
        const bool enabled = span.has_left ? keys[span.left].enabled : keys[span.first].enabled;
        out.ik_enabled[static_cast<std::size_t>(bone)] = enabled ? 1 : 0;
    }
}


// ---- 相机键的采样（票 04 追加）----
//
// 与骨骼采样共用同一批语义函数：KeySpan/locate_span（不假定文件升序、区间外常数外推）与
// vmd_bezier_eval（控制点 (x/127, y/127)、y 不反转、落在键上时直接给键值）。曲线归属取**右端点
// （目标键）**，与骨骼一致：证据是 mmd_tools 的相机导入侧（core/vmd/importer.py:712-717 用**当前
// （目标）键** k.interp 设置 prev -> curr 这一段的把手，与骨骼侧 importer.py:546-547 同一写法）。
// 反例登记：saba 的相机控制器用的是**左端点**的曲线（VMDCameraAnimation.cpp: "float ix_x = key0.m_ixBezier..."），
// 与 mmd_tools 相反；本仓没有相机逐帧 oracle，跑不了 MMD 渲染，所以这里跟 mmd_tools（以及本仓骨骼侧
// 已被真实 oracle 钉住的归属）走，并把 saba 的差异记在账上（见 .scratch/gui-motion-editing/issues/04-*.md）。
SampledCamera sample_camera(const std::vector<CameraKeyframe>& keys, FrameIndex frame) {
    SampledCamera out;
    out.camera.frame = frame;
    if (keys.empty()) {
        return out;   // has_keys = false：调用方不许把默认值当"解出来的相机"
    }
    out.has_keys = true;

    const KeySpan span = locate_span(keys, frame);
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

    // 透视开关不插值：区间内保持左端点（mmd_tools importer.py:710 把 persp 设成 CONSTANT）。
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
    // 欧拉角按分量线性插值（不是 slerp）：saba MMDCamera 的 m_rotate = glm::mix(...)、
    // mmd_tools importer.py:705 三个分量共用同一条曲线。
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

// ★ 票 37 的判据「该帧 IK 是否使能」那一半，票 40 导出（声明与理由见 motion_sampler.h）★
bool ik_switch_on(const SampledMotion& sampled, BoneIndex ik_bone) {
    if (ik_bone < 0 || static_cast<std::size_t>(ik_bone) >= sampled.ik_enabled.size()) return false;
    return sampled.ik_enabled[static_cast<std::size_t>(ik_bone)] != 0;
}

}  // namespace mmdm
