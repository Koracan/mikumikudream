// 票 32：编辑核心的实现。这里**没有**任何文件 I/O、没有任何字符串参数解析 ——
// 那是两个入口（execute / invoke）的事，见 src/eval/motion_edit_operator.cpp。
#include "eval/motion_edit.h"

#include "eval/math.h"
#include "eval/motion_sampler.h"

#include <algorithm>
#include <cmath>
#include <cstdio>

namespace mmdm {
namespace {

// 骨名清单（拒绝文本用）：小模型全列，大模型列前 16 个并说清还差多少 —— 点名不是「不支持」了事。
std::string bone_name_list(const DeformSkeleton& skeleton, std::size_t cap = 16) {
    std::string text;
    const std::size_t shown = std::min(cap, skeleton.bones.size());
    for (std::size_t i = 0; i < shown; i++) {
        if (i != 0) text += ", ";
        text += "'" + skeleton.bones[i].name + "'";
    }
    if (skeleton.bones.size() > shown) {
        text += ", ... (" + std::to_string(skeleton.bones.size() - shown) + " more)";
    }
    return text;
}

BoneTrack* find_track(Motion& motion, const std::string& name) {
    for (BoneTrack& track : motion.bone_tracks) {
        if (track.bone_name == name) return &track;
    }
    return nullptr;
}

// 该轨在 frame 上的键下标（>= 2 条就是歧义：locate_span 会静默取靠后的那条，motion_sampler.cpp:65-111）。
std::vector<std::size_t> keys_at(const BoneTrack& track, FrameIndex frame) {
    std::vector<std::size_t> out;
    for (std::size_t i = 0; i < track.keyframes.size(); i++) {
        if (track.keyframes[i].frame == frame) out.push_back(i);
    }
    return out;
}

// 新插的键的 4 条曲线：**右邻（帧号 > f 里最小的）优先，其次左邻（帧号 < f 里最大的），都没有就用默认**
// （20,20,107,107 = 线性）。与 collapse_operator.cpp 的 write_link_key 是**同一条规则**：
// eval/motion_sampler.h 的「插值曲线归属」说清了为什么——VMD 的曲线属于区间的**右端点**，
// 所以新键要带的是「从 f 到下一个键」那一段的曲线。
void fill_inserted_curves(BoneKeyframe& key, const BoneTrack& track, FrameIndex frame) {
    const BoneKeyframe* right = nullptr;
    const BoneKeyframe* left = nullptr;
    for (const BoneKeyframe& candidate : track.keyframes) {
        if (candidate.frame > frame && (right == nullptr || candidate.frame < right->frame)) right = &candidate;
    }
    if (right == nullptr) {
        for (const BoneKeyframe& candidate : track.keyframes) {
            if (candidate.frame < frame && (left == nullptr || candidate.frame > left->frame)) left = &candidate;
        }
    }
    const BoneKeyframe* source = right != nullptr ? right : left;
    if (source == nullptr) return;   // 默认曲线（InterpolationCurve 的初值就是线性）
    key.ix = source->ix;
    key.iy = source->iy;
    key.iz = source->iz;
    key.irotation = source->irotation;
}

bool same_vec3(const Vec3& a, const Vec3& b) { return a.x == b.x && a.y == b.y && a.z == b.z; }
bool same_vec4(const Vec4& a, const Vec4& b) { return a.x == b.x && a.y == b.y && a.z == b.z && a.w == b.w; }

}  // namespace

const char* bone_key_edit_operator_name(BoneKeyEditKind kind) {
    return kind == BoneKeyEditKind::Set ? "motion_set_key" : "motion_delete_key";
}

bool rotation_is_degenerate(const Vec4& q) {
    const double norm = std::sqrt(static_cast<double>(q.x) * q.x + static_cast<double>(q.y) * q.y +
                                  static_cast<double>(q.z) * q.z + static_cast<double>(q.w) * q.w);
    return norm < kRotationDegenerateNorm;
}

std::string rotation_norm_warning(const Vec4& q) {
    const double norm = std::sqrt(static_cast<double>(q.x) * q.x + static_cast<double>(q.y) * q.y +
                                  static_cast<double>(q.z) * q.z + static_cast<double>(q.w) * q.w);
    if (std::fabs(norm - 1.0) <= kRotationNormWarningDelta) return {};
    char buffer[256];
    std::snprintf(buffer, sizeof(buffer),
                  "motion_set_key.rotation_not_unit: the rotation was written VERBATIM (this operator never "
                  "normalizes silently) but its norm is %.9g, not 1 (|norm - 1| > %.3g). Consumers that expect a "
                  "unit quaternion (MMD/Blender slerp) may show a different orientation than you expect",
                  norm, kRotationNormWarningDelta);
    return buffer;
}

std::string stale_max_frame_warning(const Motion& motion, const Motion& camera_motion) {
    FrameIndex true_max = 0;
    bool any = false;
    const auto note = [&](FrameIndex frame) {
        if (!any || frame > true_max) {
            true_max = frame;
            any = true;
        }
    };
    for (const BoneTrack& track : motion.bone_tracks) {
        for (const BoneKeyframe& key : track.keyframes) note(key.frame);
    }
    for (const MorphTrack& track : motion.morph_tracks) {
        for (const MorphKeyframe& key : track.keyframes) note(key.frame);
    }
    for (const IkTrack& track : motion.ik_tracks) {
        for (const IkKeyframe& key : track.keyframes) note(key.frame);
    }
    for (const CameraKeyframe& key : camera_motion.camera_keyframes) note(key.frame);
    if (any && true_max >= motion.max_frame) return {};
    char buffer[512];
    std::snprintf(buffer, sizeof(buffer),
                  "motion_edit.stale_max_frame: the motion's keys now end at frame %d but Motion::max_frame is still "
                  "%d. max_frame is DERIVED (VMD has no such field: it is the max over the keyframes), and this "
                  "operator does NOT recompute it -- recomputing it would also change the session's timeline, which "
                  "is a second thing. The session (tickets 16/17/20) must recompute max_frame / the timeline end "
                  "after a deletion; reading the written file back gives the true value",
                  static_cast<int>(true_max), static_cast<int>(motion.max_frame));
    return buffer;
}

EditOutcome apply_bone_key_edit(InteractionContext& ctx, BoneKeyEditKind kind, const BoneKeyEdit& edit) {
    EditOutcome out;
    const std::string op = bone_key_edit_operator_name(kind);
    const auto refuse = [&](const std::string& text) {
        out.ok = false;
        out.refused = true;
        out.changed = false;
        out.message = text;
        return out;
    };

    // ---- 会话 / 模型 / 骨 ----
    if (ctx.scene == nullptr) {
        return refuse(op + ": the interactive context carries no scene (ctx.scene == nullptr), so there is nothing "
                           "to edit -- refusing instead of exiting 0 on an edit that never happened");
    }
    if (edit.model >= ctx.scene->models.size()) {
        return refuse(op + ": model index " + std::to_string(edit.model) + " is out of range: the scene has " +
                      std::to_string(ctx.scene->models.size()) + " model instance(s)");
    }
    ModelInstance& model = ctx.scene->models[edit.model];
    const BoneIndex bone = model.skeleton.find(edit.bone);
    if (bone < 0) {
        return refuse(op + ": bone '" + edit.bone + "' is not in model '" + model.name + "' (" +
                      std::to_string(model.skeleton.bones.size()) + " bones: " + bone_name_list(model.skeleton) +
                      "); refusing instead of writing a key nothing can reach (VMD tracks are matched by name)");
    }

    Motion& motion = model.motion;
    if (edit.frame < 0 || edit.frame > motion.max_frame) {
        return refuse(op + ": frame " + std::to_string(edit.frame) + " is outside [0, " +
                      std::to_string(motion.max_frame) + "] (the motion's max frame): extending a motion's span is a "
                      "separate operation, not this one -- nothing was written");
    }

    BoneTrack* track = find_track(motion, edit.bone);
    std::vector<std::size_t> at;
    if (track != nullptr) at = keys_at(*track, edit.frame);
    if (at.size() >= 2) {
        std::string indices;
        for (std::size_t i = 0; i < at.size(); i++) {
            if (i != 0) indices += ", ";
            const int file_record = track->keyframes[at[i]].file_record;
            indices += file_record >= 0 ? ("record " + std::to_string(file_record)) : "record (inserted)";
        }
        return refuse(op + ": bone '" + edit.bone + "' has " + std::to_string(at.size()) +
                      " records at frame " + std::to_string(edit.frame) + " (" + indices +
                      "). The key at this frame is AMBIGUOUS: the evaluator would silently pick the later one "
                      "(motion_sampler.cpp locate_span), so this operator refuses instead of picking for you -- "
                      "nothing was written");
    }

    // ---- 采样一次（插值的缺省分量用它；必须在改动之前采）----
    MotionSampler sampler(model);
    SampledMotion sampled;
    sampled.resize(model);
    sampler.sample(edit.frame, sampled);
    const SampledBoneMotion& sampled_bone = sampled.bones[static_cast<std::size_t>(bone)];

    if (kind == BoneKeyEditKind::Delete) {
        if (at.empty()) {
            FrameIndex previous = -1, next = -1;
            std::size_t count = 0;
            if (track != nullptr) {
                count = track->keyframes.size();
                for (const BoneKeyframe& key : track->keyframes) {
                    if (key.frame < edit.frame && (previous < 0 || key.frame > previous)) previous = key.frame;
                    if (key.frame > edit.frame && (next < 0 || key.frame < next)) next = key.frame;
                }
            }
            std::string nearest = "the track has no keys at all";
            if (count != 0) {
                nearest = "the nearest frames are " +
                          (previous >= 0 ? std::to_string(previous) : std::string("(none below)")) + " and " +
                          (next >= 0 ? std::to_string(next) : std::string("(none above)"));
            }
            return refuse(op + ": bone '" + edit.bone + "' has no key at frame " + std::to_string(edit.frame) +
                          " (" + std::to_string(count) + " key(s) in this track; " + nearest +
                          "), so there is nothing to delete -- refusing instead of exiting 0 on a deletion that "
                          "never happened");
        }
        out.record.kind = kind;
        out.record.model = edit.model;
        out.record.bone = edit.bone;
        out.record.frame = edit.frame;
        out.record.had_key = true;
        out.record.removed = true;
        out.record.changed = true;
        out.record.before = track->keyframes[at[0]];
        out.record.after = BoneKeyframe{};
        track->keyframes.erase(track->keyframes.begin() + static_cast<std::ptrdiff_t>(at[0]));
        out.ok = true;
        out.changed = true;
    } else {
        if (edit.has_rotation && rotation_is_degenerate(edit.rotation)) {
            char buffer[256];
            std::snprintf(buffer, sizeof(buffer),
                          "%s: --rotation is degenerate (norm %.9g < %.3g): a zero quaternion is not an orientation, "
                          "and this operator never silently normalizes or substitutes one -- nothing was written",
                          op.c_str(), std::sqrt(static_cast<double>(edit.rotation.x) * edit.rotation.x +
                                                static_cast<double>(edit.rotation.y) * edit.rotation.y +
                                                static_cast<double>(edit.rotation.z) * edit.rotation.z +
                                                static_cast<double>(edit.rotation.w) * edit.rotation.w),
                          kRotationDegenerateNorm);
            return refuse(buffer);
        }
        if (!at.empty()) {
            // ---- 替换：只动被点到的分量 ----
            BoneKeyframe& key = track->keyframes[at[0]];
            const BoneKeyframe before = key;
            if (edit.has_translation) key.translation = edit.translation;
            if (edit.has_rotation) key.rotation = edit.rotation;
            const bool changed = (edit.has_translation && !same_vec3(before.translation, key.translation)) ||
                                 (edit.has_rotation && !same_vec4(before.rotation, key.rotation));
            out.record.kind = kind;
            out.record.model = edit.model;
            out.record.bone = edit.bone;
            out.record.frame = edit.frame;
            out.record.had_key = true;
            out.record.replaced = changed;
            out.record.changed = changed;
            out.record.before = before;
            out.record.after = key;
            out.ok = true;
            out.changed = changed;
        } else {
            // ---- 插入：没给的分量取采样值；曲线右邻→左邻→默认；file_record = -1；raw_* 空 ----
            if (track == nullptr) {
                motion.bone_tracks.push_back(BoneTrack{});
                motion.bone_tracks.back().bone_name = edit.bone;
                track = &motion.bone_tracks.back();
            }
            BoneKeyframe key;
            key.frame = edit.frame;
            key.translation = edit.has_translation ? edit.translation : sampled_bone.translate;
            key.rotation = edit.has_rotation ? edit.rotation
                                             : Vec4{sampled_bone.rotate.x, sampled_bone.rotate.y,
                                                    sampled_bone.rotate.z, sampled_bone.rotate.w};
            fill_inserted_curves(key, *track, edit.frame);
            key.file_record = -1;              // 源文件里没有这条记录（core/scene.h:357）
            // raw_name_field / raw_interpolation 保持空 = 由规范编码重建（io/vmd_file.h:58-67）
            out.record.kind = kind;
            out.record.model = edit.model;
            out.record.bone = edit.bone;
            out.record.frame = edit.frame;
            out.record.had_key = false;
            out.record.inserted = true;
            out.record.changed = true;
            out.record.before = BoneKeyframe{};
            out.record.after = key;
            track->keyframes.push_back(key);
            out.ok = true;
            out.changed = true;
        }
    }

    // ---- 钩子：真的改了才**恰好调一次**（外面还要判 journal 是不是 nullptr）----
    if (out.changed && ctx.journal != nullptr) ctx.journal->record(out.record);
    return out;
}

}  // namespace mmdm
