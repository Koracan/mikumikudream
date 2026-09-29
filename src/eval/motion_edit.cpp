// 票 32：编辑核心的实现。这里**没有**任何文件 I/O、没有任何字符串参数解析 ——
// 那是两个入口（execute / invoke）的事，见 src/eval/motion_edit_operator.cpp。
#include "eval/motion_edit.h"

#include "eval/vmd_draft.h"   // 票 35：新插入键的曲线规则（inserted_key_curves）只有那一份实现

#include "eval/ik_pose.h"     // 票 37：骨标签（ik_bone_label）只有那一份实现，collapse 也用它
#include "eval/math.h"
#include "eval/motion_sampler.h"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <string>
#include <vector>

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

// 新插的键的 4 条曲线：★ 票 35：这条规则的**唯一**实现 ★ —— eval/vmd_draft.h 的 inserted_key_curves
// （右邻优先 → 左邻 → MMD 默认）。为什么右邻优先：eval/motion_sampler.h 的「插值曲线归属」——
// VMD 的曲线属于区间的**右端点**，所以新键要带的是「从 f 到下一个键」那一段的曲线。
// 这个函数现在只是**转发**（与 collapse_operator.cpp 的 write_link_key 走同一个函数）：要改规则去那里改，
// 两个调用点的用例会一起跟着红。
void fill_inserted_curves(BoneKeyframe& key, const BoneTrack& track, FrameIndex frame) {
    set_curves(key, inserted_key_curves(
                        track.keyframes.size(), frame,
                        [&](std::size_t i) { return track.keyframes[i].frame; },
                        [&](std::size_t i) { return curves_of_key(track.keyframes[i]); }));
}

bool same_vec3(const Vec3& a, const Vec3& b) { return a.x == b.x && a.y == b.y && a.z == b.z; }
bool same_vec4(const Vec4& a, const Vec4& b) { return a.x == b.x && a.y == b.y && a.z == b.z && a.w == b.w; }

bool same_curve(const InterpolationCurve& a, const InterpolationCurve& b) {
    return a.x1 == b.x1 && a.y1 == b.y1 && a.x2 == b.x2 && a.y2 == b.y2;
}

// ★ 票 17：两条键**逐字段**相同吗 ★ —— 恢复的幂等判定用它（字节一样 ⇒ changed=false、不调 journal）。
// 覆盖**全部**字段（含 file_record 与两个原字节向量）：少比一个字段就会把"没改"读成"改了"，
// 而"改了"会带来一次多余的 journal 记录与一次多余的 refresh_after_edit。
bool same_keyframe(const BoneKeyframe& a, const BoneKeyframe& b) {
    return a.frame == b.frame && same_vec3(a.translation, b.translation) && same_vec4(a.rotation, b.rotation) &&
           same_curve(a.ix, b.ix) && same_curve(a.iy, b.iy) && same_curve(a.iz, b.iz) &&
           same_curve(a.irotation, b.irotation) && a.physics_simulation_enabled == b.physics_simulation_enabled &&
           a.file_record == b.file_record && a.raw_name_field == b.raw_name_field &&
           a.raw_interpolation == b.raw_interpolation;
}

// ---- ★ 票 37：结构性地判「这根骨在**这一帧**的局部旋转里有没有模型自带 IK 的贡献」★ -------------
//
// 为什么必须是结构性的（票 19 的裁决，tech lead 的票面补充）：求值器的局部变换是
//   * skeleton_evaluator.cpp:261-265：local = ik_rotate * (anim * base) * append，而链节的 ik_rotate 是
//     **逐帧解出来的**（:432-434；该 IK 在这一帧关着 ⇒ 早退，ik_rotate 留单位四元数 ⇒ 一个骨都没转）；
//   * skeleton_evaluator.cpp:295-312（apply_append）：付与量 = slerp(单位, source, 率)，而 :310
//     「if (is_ik_link[pi]) source = ps.ik_rotate * source」把**付与親的 ik_rotate** 混进付与量；
//     非 local 且付与親自己也在吃付与时，source 取付与親的付与量（IK 贡献沿付与链继续传）。
// ⇒ 「谁是链节 / 谁在吃谁的付与 / 这条 IK 这一帧开着吗」全是**模型与动作的数据**，判定里**没有任何浮点比较**。
// **不是**判 pose.rotate != pose.anim_rotate：那条对付与/骨形態骨同样成立，而那些骨的键是承载得住的
// （消费者自己会重算 append，见 skeleton_evaluator.h:50）—— 拿它当拒绝条件会过拒，并把票 19 的修复变成不可达。
//
// 数据源只有**既有实现**（不新写一份「谁被 IK 转到」，ADR-0010）：
//   * PMX 的 IK 定义 —— core/scene.h:65 的 BoneIk（ik.enabled / joint_limits[*].bone）；
//   * 付与 —— core/scene.h:55 的 BoneAppend；
//   * 这一帧那条 IK 开着吗 —— motion_sampler.h:60 的 SampledMotion::ik_enabled（没有表示枠记录的骨默认 1）。
struct IkLocalOwner {
    BoneIndex ik_bone = -1;              // 贡献 ik_rotate 的那条模型自带 IK（-1 = 这一帧没有 IK 贡献）
    BoneIndex joint = -1;                // 那条 IK 的链节（付与链的尽头）
    std::vector<BoneIndex> append_path;  // 付与链：骨自己的付与親 → … → 链节（骨自己就是链节时为空）
};

// ★ 票 40：`ik_switch_on` 的**定义**搬到了 motion_sampler.cpp（声明在 motion_sampler.h）★
// 原先它在这里的匿名 namespace 里；票 40 的交互入口（ik_takeover 的 invoke）也要问同一个问题，
// 继续留在这里就只能在那一边抄第二份 —— 而那正是 ADR-0010 禁止的「第二份实现」。
// 本文件照旧调它，调用点一个字都没改（下面 joint_of_enabled_ik 里那两处）。

// 骨**自己**是不是「该帧使能的某条模型自带 IK」的链节。
// = skeleton_evaluator.cpp:186-200 的 is_ik_link（**那一份定义**），但按帧筛选：关着的 IK 一个骨都没转（:434）。
IkLocalOwner joint_of_enabled_ik(const DeformSkeleton& skeleton, const SampledMotion& sampled, BoneIndex bone) {
    IkLocalOwner out;
    if (bone < 0 || static_cast<std::size_t>(bone) >= skeleton.bones.size()) return out;
    for (std::size_t i = 0; i < skeleton.bones.size(); i++) {
        const BoneIk& ik = skeleton.bones[i].ik;
        if (!ik.enabled) continue;
        if (!ik_switch_on(sampled, static_cast<BoneIndex>(i))) continue;
        for (const IkJointLimit& limit : ik.joint_limits) {
            if (limit.bone != bone) continue;
            out.ik_bone = static_cast<BoneIndex>(i);
            out.joint = bone;
            return out;
        }
    }
    return out;
}

// 求值器的 has_append（skeleton_evaluator.cpp:283-287）：付与親的量能不能被读。
bool has_append_transform(const DeformSkeleton& skeleton, BoneIndex bone) {
    if (bone < 0 || static_cast<std::size_t>(bone) >= skeleton.bones.size()) return false;
    const BoneAppend& ap = skeleton.bones[static_cast<std::size_t>(bone)].append;
    return (ap.translation || ap.orientation) && !ap.external && ap.parent >= 0 &&
           static_cast<std::size_t>(ap.parent) < skeleton.bones.size();
}

// 骨（含自己的付与链）的局部旋转里有没有该帧使能的模型自带 IK 的贡献。
IkLocalOwner ik_local_owner(const DeformSkeleton& skeleton, const SampledMotion& sampled, BoneIndex bone,
                            std::size_t depth) {
    IkLocalOwner own = joint_of_enabled_ik(skeleton, sampled, bone);
    if (own.ik_bone >= 0) return own;   // 自己就是链节
    // 付与链的深度以骨数为界（付与链成环是畸变输入；这里只需要回答「有没有」，不需要求值顺序）。
    if (depth >= skeleton.bones.size()) return own;
    const BoneAppend& ap = skeleton.bones[static_cast<std::size_t>(bone)].append;
    if (!ap.orientation) return own;    // 只有**旋转**付与会把 ik_rotate 带进局部旋转
    if (ap.ratio == 0.0f) return own;   // 率 0 ⇒ 付与量恒为单位（apply_append 的 slerp(单位, source, 0)）
    if (ap.external) return own;        // 外部親：求值器不算（skeleton_evaluator.cpp:178-182）
    if (!has_append_transform(skeleton, bone)) return own;
    const BoneIndex parent = ap.parent;
    // :310 —— 付与親自己是链节时，它的 ik_rotate **无条件**乘进 source（与付与率无关的那一条）。
    IkLocalOwner source = joint_of_enabled_ik(skeleton, sampled, parent);
    if (source.ik_bone < 0 && !ap.local && has_append_transform(skeleton, parent)) {
        // :305-306 —— 非 local 且付与親自己吃付与 ⇒ source = 付与親的付与量（IK 贡献沿着传）。
        source = ik_local_owner(skeleton, sampled, parent, depth + 1);
    }
    if (source.ik_bone < 0) return own;
    IkLocalOwner out = source;
    out.append_path.insert(out.append_path.begin(), parent);
    return out;
}

std::string ik_joint_list(const DeformSkeleton& skeleton, const BoneIk& ik, std::size_t cap = 16) {
    std::string text;
    for (std::size_t i = 0; i < ik.joint_limits.size(); i++) {
        if (i == cap) {
            text += ",... (+" + std::to_string(ik.joint_limits.size() - cap) + " more)";
            break;
        }
        text += (i == 0 ? "" : ", ") + ik_bone_label(skeleton, ik.joint_limits[i].bone);
    }
    return text.empty() ? std::string("(none)") : text;
}

std::string ik_append_path_text(const DeformSkeleton& skeleton, const IkLocalOwner& owner) {
    std::string text;
    for (std::size_t i = 0; i < owner.append_path.size(); i++) {
        text += (i == 0 ? "" : " -> ") + ik_bone_label(skeleton, owner.append_path[i]);
        if (owner.append_path[i] == owner.joint) text += " (the link that IK rotates)";
    }
    return text;
}

// 拒绝文本：**谁**（骨 + 下标 + 帧）、**哪条 IK**（名字 + 它的链节清单）、**为什么键写不下它**、
// **怎么办**（两条可操作的路）。少任何一条，用户只看见「被拒」而不知道该抓哪个手柄（票 37 的票面）。
std::string ik_solved_refusal_text(const DeformSkeleton& skeleton, const std::string& op, BoneKeyEditKind kind,
                                   const std::string& bone, BoneIndex bone_index, FrameIndex frame,
                                   const IkLocalOwner& owner) {
    const BoneIk& ik = skeleton.bones[static_cast<std::size_t>(owner.ik_bone)].ik;
    const std::string ik_label = ik_bone_label(skeleton, owner.ik_bone);
    std::string text = op + ": refusing to " + (kind == BoneKeyEditKind::Delete ? "delete" : "write") +
                       " a key on " + ik_bone_label(skeleton, bone_index) + " at frame " + std::to_string(frame) +
                       ": its LOCAL ROTATION at THIS frame is produced by the model's own IK " + ik_label;
    text += " (target " + ik_bone_label(skeleton, ik.target) + ", joints: " + ik_joint_list(skeleton, ik) +
            "), which THIS motion has SWITCHED ON at frame " + std::to_string(frame);
    if (owner.append_path.empty()) {
        text += " -- the bone is one of that IK's links.";
    } else {
        text += " -- and " + bone + " is not the link itself: it takes that IK's rotation in through append "
                "(付与), via " + ik_append_path_text(skeleton, owner) + ".";
    }
    text += " WHY a key cannot carry it: the evaluator builds local = ik_rotate * (anim * base) * append "
            "(skeleton_evaluator.cpp:261-265) and ik_rotate is SOLVED from the IK goal on every frame this IK is "
            "on (skeleton_evaluator.cpp:432-434), so the rotation you see at (" + bone + ", " +
            std::to_string(frame) +
            ") is decided by the file's IK section, not by any key you can put there -- a consumer RE-SOLVES it "
            "with ITS OWN solver. Ticket 19 measured exactly this on this fixture: a sparse link key with the IK "
            "left on moved 31/31 frames, worst 0.791981596 MMD units.";
    if (kind == BoneKeyEditKind::Delete) {
        text += " WHY a deletion is refused too: a bone record carries BOTH the translation and the rotation, so "
                "there is no component to split off -- removing it takes away data whose visible effect is decided "
                "by the re-solve anyway, so the pose you get back is not the pose you were looking at either.";
    }
    text += " WHAT TO DO: (1) grab the IK bone's OWN translate handle and key " + ik_label +
            " instead -- the IK goal IS the world position of that bone (skeleton_evaluator.cpp:393), so that key "
            "carries the pose and every consumer re-solves it natively (native MMD semantics); (2) or fold this "
            "segment into PURE FK and key the links THEN: fk_to_ik --chain <root>,... --end <target> + ik_takeover "
            "--frames <range> + collapse (or bake) switch the model's own IK OFF over the folded range and write "
            "the folded ANIM rotation into DENSE link keys, so a consumer that only plays FK reproduces the pose "
            "(ticket 19 measured this fixture's collapsed fold at <= 2.3e-07).";
    if (kind == BoneKeyEditKind::Set) {
        text += " --translation alone IS accepted here: MMD's IK only produces a LOCAL ROTATION on the link (its "
                "goal is the IK bone's world POSITION), so the translation you give is carried by the key; a "
                "ROTATION key is meaningful only on a frame where this IK is switched OFF (this motion's 表示枠 IK "
                "track decides which frames those are -- with no record for it the default is ON on every frame).";
    }
    text += " Nothing was written.";
    return text;
}

// 票 37 的裁决：拒绝 / 允许（+ 那条要说明的事实）。**只给平移** = 允许（见头文件的说明）。
struct IkKeyVerdict {
    bool refuse = false;
    std::string message;
    std::string note;
};

std::string ik_translation_only_note(const DeformSkeleton& skeleton, const std::string& op, const std::string& bone,
                                     BoneIndex bone_index, FrameIndex frame, const IkLocalOwner& owner,
                                     bool inserted) {
    const BoneIk& ik = skeleton.bones[static_cast<std::size_t>(owner.ik_bone)].ik;
    return op + ".ik_link_translation_only: " + ik_bone_label(skeleton, bone_index) + " at frame " +
           std::to_string(frame) + " belongs to the model's own IK " + ik_bone_label(skeleton, owner.ik_bone) +
           " (target " + ik_bone_label(skeleton, ik.target) + ", joints: " + ik_joint_list(skeleton, ik) +
           "), which is SWITCHED ON at this frame, so a ROTATION key here could not carry the pose you see -- but "
           "--translation alone IS carried: MMD's IK only produces a LOCAL ROTATION on the link (the goal is the IK "
           "bone's world POSITION, skeleton_evaluator.cpp:393). The record's rotation stays the motion's own sampled "
           "rotation" +
           std::string(inserted ? " (taken from the sample, because this insert gave no --rotation)"
                                : " (a replace leaves the untouched component alone)") +
           ". If you meant to change the ROTATION instead: key " + ik_bone_label(skeleton, owner.ik_bone) +
           "'s OWN translate handle, or fold this segment into pure FK (fk_to_ik + ik_takeover + collapse/bake)";
}

IkKeyVerdict judge_ik_solved_key(const DeformSkeleton& skeleton, const SampledMotion& sampled, BoneKeyEditKind kind,
                                 const BoneKeyEdit& edit, bool will_insert) {
    IkKeyVerdict verdict;
    const BoneIndex bone = skeleton.find(edit.bone);
    if (bone < 0) return verdict;   // 未知骨：核心更早就点名拒绝了，这里不重复判
    const IkLocalOwner owner = ik_local_owner(skeleton, sampled, bone, 0);
    if (owner.ik_bone < 0) return verdict;   // 这一帧没有模型自带 IK 的贡献 ⇒ 允许
    if (kind == BoneKeyEditKind::Set && !edit.has_rotation) {
        verdict.note = ik_translation_only_note(skeleton, bone_key_edit_operator_name(kind), edit.bone, bone,
                                                edit.frame, owner, will_insert);
        return verdict;
    }
    verdict.refuse = true;
    verdict.message =
        ik_solved_refusal_text(skeleton, bone_key_edit_operator_name(kind), kind, edit.bone, bone, edit.frame, owner);
    return verdict;
}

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
    // ★ 票 17 的小修（实测踩到的假红）★：`any == false`（动作里**一条键都没有**）也是"一致"的一种 ——
    // 那时真实末帧按 0 算，而 max_frame 也是 0，两者相等 ⇒ **不许**报陈旧。
    // 触发形态：撤销掉"动作里最后一条键"（例如在只有一条键的动作上 undo 一次 grab 写的键）之后，
    // 这条自检会拿一句自相矛盾的话（"the motion's keys now end at frame 0 but Motion::max_frame is
    // still 0"）把一次**正当**的撤销报成会话违规（gizmo dump 的 violation 非空）。
    // 旧代码的 `any &&` 是那条假红的来源；去掉它之后：无键 ⇒ 0 >= 0 ⇒ 闭嘴，而"有键但 max_frame 偏大"
    // 照样点名（票 33 的判据一个字都没放宽）。
    if (true_max >= motion.max_frame) return {};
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

    // ---- ★ 票 37：模型自带 IK 解出来的链节骨 ⇒ 点名拒绝 ★ --------------------------------
    // 判定是**结构性**的（见文件顶部的说明），数据源全是既有实现；**只给平移** = 允许 + 一条说明。
    // 位置：在所有「看数据就能判」的拒绝（未知骨 / 越界帧 / 同帧歧义）之后、任何改动之前 ——
    // 拒绝一定「什么都没做」：一个字节都不改、一次 journal 都不调（下面的 refuse 就是这条）。
    const IkKeyVerdict verdict = judge_ik_solved_key(model.skeleton, sampled, kind, edit, at.empty());
    if (verdict.refuse) return refuse(verdict.message);
    out.note = verdict.note;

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
        out.delta.kind = EditDeltaKind::BoneKey;
        out.delta.bone.model = edit.model;
        out.delta.bone.bone = edit.bone;
        out.delta.bone.frame = edit.frame;
        out.delta.bone.track_created = false;   // 删键不建轨
        out.delta.bone.had_key = true;
        out.delta.bone.has_key = false;
        out.delta.bone.before = track->keyframes[at[0]];
        out.delta.bone.after = BoneKeyframe{};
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
            out.delta.kind = EditDeltaKind::BoneKey;
            out.delta.bone.model = edit.model;
            out.delta.bone.bone = edit.bone;
            out.delta.bone.frame = edit.frame;
            out.delta.bone.track_created = false;   // 替换不建轨（轨本来就在）
            out.delta.bone.had_key = true;
            out.delta.bone.has_key = true;
            out.delta.bone.before = before;
            out.delta.bone.after = key;
            out.ok = true;
            out.changed = changed;
        } else {
            // ---- 插入：没给的分量取采样值；曲线右邻→左邻→默认；file_record = -1；raw_* 空 ----
            // ★ 票 17（E2）：这一位要如实报出去 —— 撤销"插键"必须知道"这条轨是这次编辑建出来的"，
            // 否则它只会删键、把空轨留在 bone_tracks 里，会话编辑状态摘要就回不来。
            const bool track_created = (track == nullptr);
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
            out.delta.kind = EditDeltaKind::BoneKey;
            out.delta.bone.model = edit.model;
            out.delta.bone.bone = edit.bone;
            out.delta.bone.frame = edit.frame;
            out.delta.bone.track_created = track_created;
            out.delta.bone.had_key = false;
            out.delta.bone.has_key = true;
            out.delta.bone.before = BoneKeyframe{};
            out.delta.bone.after = key;
            track->keyframes.push_back(key);
            out.ok = true;
            out.changed = true;
        }
    }

    // ---- 钩子：真的改了才**恰好调一次**（外面还要判 journal 是不是 nullptr）----
    if (out.changed && ctx.journal != nullptr) ctx.journal->record(out.delta);
    return out;
}

// ---- ★ 票 17：恢复核心（ADR-0012 —— 撤销 = 把编辑数据按记录原样恢复）★ --------------------------
//
// 它**不**复算逆变换：写的就是载荷里那些字节。为什么（票 17 设计轮的实测原文在
// build/t17exp/SUMMARY.md 的 E1/E2）：逆算子给不出**槽位**（センター@10：源里扁平 366 ->
// 走 motion_set_key 恢复后 3，首差 byte 395；操作中心@0：0 -> 2027）与**容器**（撤销一次"插键"
// 只删键的话，建出来的空轨留在 bone_tracks 里 ⇒ 会话编辑状态摘要回不来）。
EditOutcome apply_bone_key_restore(InteractionContext& ctx, const BoneKeyRestore& restore) {
    EditOutcome out;
    const std::string op = kMotionRestoreRecordOperatorName;
    const auto refuse = [&](const std::string& text) {
        out.ok = false;
        out.refused = true;
        out.changed = false;
        out.message = text;
        return out;
    };

    // ---- 会话 / 模型 / 骨（与编辑核心同一批"看数据就能判"的检查）----
    if (ctx.scene == nullptr) {
        return refuse(op + ": the interactive context carries no scene (ctx.scene == nullptr), so there is "
                           "nothing to restore -- refusing instead of exiting 0 on a restore that never "
                           "happened");
    }
    if (restore.model >= ctx.scene->models.size()) {
        return refuse(op + ": model index " + std::to_string(restore.model) + " is out of range: the scene has " +
                      std::to_string(ctx.scene->models.size()) + " model instance(s)");
    }
    ModelInstance& model = ctx.scene->models[restore.model];
    const BoneIndex bone = model.skeleton.find(restore.bone);
    if (bone < 0) {
        return refuse(op + ": bone '" + restore.bone + "' is not in model '" + model.name + "' (" +
                      std::to_string(model.skeleton.bones.size()) + " bones: " + bone_name_list(model.skeleton) +
                      "); refusing instead of restoring a record nothing can reach (VMD tracks are matched "
                      "by name)");
    }
    // 载荷自相矛盾：说要写回记录，可记录自己的帧号不是这一次的目标帧。
    if (restore.record_present && restore.record.frame != restore.frame) {
        return refuse(op + ": the payload contradicts itself: record_present=true but the record's own frame is " +
                      std::to_string(restore.record.frame) + " while this restore targets frame " +
                      std::to_string(restore.frame) + ". The record would land on a different frame than the "
                      "one the payload names -- refusing instead of guessing which of the two is meant");
    }

    Motion& motion = model.motion;
    BoneTrack* track = find_track(motion, restore.bone);
    std::vector<std::size_t> at;
    if (track != nullptr) at = keys_at(*track, restore.frame);
    if (at.size() >= 2) {
        std::string indices;
        for (std::size_t i = 0; i < at.size(); i++) {
            if (i != 0) indices += ", ";
            const int file_record = track->keyframes[at[i]].file_record;
            indices += file_record >= 0 ? ("record " + std::to_string(file_record)) : "record (inserted)";
        }
        return refuse(op + ": bone '" + restore.bone + "' has " + std::to_string(at.size()) +
                      " records at frame " + std::to_string(restore.frame) + " (" + indices +
                      "). The slot to restore into is AMBIGUOUS (the evaluator would silently pick the later "
                      "one, motion_sampler.cpp locate_span), so this operator refuses instead of picking for "
                      "you -- nothing was written");
    }

    // ★ 这里**故意没有** frame <= max_frame 那条界 ★（ADR-0012 的 Consequences）：
    // 撤销"删掉末帧的键"时 max_frame 已经被上一次 refresh_after_edit() 重算**变小**了，恢复必须能把
    // 范围长回去；范围由恢复**之后**的同一条 refresh_after_edit() 重算（那是宿主的事，核心不碰）。

    if (restore.record_present) {
        out.delta.kind = EditDeltaKind::BoneKey;
        out.delta.bone.model = restore.model;
        out.delta.bone.bone = restore.bone;
        out.delta.bone.frame = restore.frame;
        out.delta.bone.track_created = false;
        if (at.size() == 1) {
            // ---- 覆盖：**原地**（替换不改槽位 ⇒ 撤销一次替换就是把同一个下标上的记录放回去）----
            BoneKeyframe& slot = track->keyframes[at[0]];
            const BoneKeyframe before = slot;
            slot = restore.record;
            out.delta.bone.had_key = true;
            out.delta.bone.has_key = true;
            out.delta.bone.before = before;
            out.delta.bone.after = slot;
            out.changed = !same_keyframe(before, slot);
        } else {
            // ---- 插回：源槽位（file_record >= 0）按 file_record 还回去；否则追加（与 motion_set_key
            //      的插入同形：那条路也是 push_back）----
            if (track == nullptr) {
                motion.bone_tracks.push_back(BoneTrack{});
                motion.bone_tracks.back().bone_name = restore.bone;
                track = &motion.bone_tracks.back();
                out.delta.bone.track_created = true;
            }
            std::size_t position = track->keyframes.size();
            if (restore.record.file_record >= 0) {
                // 装载时轨内就是**文件顺序**（读侧按扁平记录逐个 push_back），所以"第一个 file_record
                // 更大的源记录之前"正是它当初的下标 —— E1 的修法（槽位由记录自己带着）。
                position = 0;
                while (position < track->keyframes.size()) {
                    const int record = track->keyframes[position].file_record;
                    if (record >= 0 && record > restore.record.file_record) break;
                    position++;
                }
            }
            track->keyframes.insert(track->keyframes.begin() + static_cast<std::ptrdiff_t>(position),
                                    restore.record);
            out.delta.bone.had_key = false;
            out.delta.bone.has_key = true;
            out.delta.bone.before = BoneKeyframe{};
            out.delta.bone.after = restore.record;
            out.changed = true;
        }
        out.ok = true;
        out.note = op + ".restored: bone '" + restore.bone + "' frame " + std::to_string(restore.frame) +
                   " record_present=" + (out.delta.bone.had_key ? "true (overwrote the key that was there)"
                                                                : "true (put the record back)") +
                   " file_record=" + std::to_string(restore.record.file_record) +
                   " drop_track_if_empty=" + (restore.drop_track_if_empty ? "true" : "false");
    } else {
        // ---- 该处**不许有**记录：撤销一次插入 ⇒ 删掉它（该处没有键 = 响亮拒绝，不静默成功）----
        if (at.empty()) {
            return refuse(op + ": bone '" + restore.bone + "' has no key at frame " + std::to_string(restore.frame) +
                          ", but the payload says record_present=false (the session must have had a key there "
                          "for this restore to mean anything). The session and the recorded delta disagree -- "
                          "refusing instead of exiting 0 on a restore that did nothing");
        }
        out.delta.kind = EditDeltaKind::BoneKey;
        out.delta.bone.model = restore.model;
        out.delta.bone.bone = restore.bone;
        out.delta.bone.frame = restore.frame;
        out.delta.bone.track_created = false;
        out.delta.bone.had_key = true;
        out.delta.bone.has_key = false;
        out.delta.bone.before = track->keyframes[at[0]];
        out.delta.bone.after = BoneKeyframe{};
        track->keyframes.erase(track->keyframes.begin() + static_cast<std::ptrdiff_t>(at[0]));
        bool dropped = false;
        if (restore.drop_track_if_empty && track->keyframes.empty()) {
            // ★ E2 的修法 ★：这条轨是当初那次编辑**建出来**的 ⇒ 撤销要把它整个去掉，否则空轨留在
            // bone_tracks 里，会话编辑状态摘要（覆盖 bone_tracks.size() 与骨名）回不到编辑前。
            for (std::size_t i = 0; i < motion.bone_tracks.size(); i++) {
                if (&motion.bone_tracks[i] == track) {
                    motion.bone_tracks.erase(motion.bone_tracks.begin() + static_cast<std::ptrdiff_t>(i));
                    dropped = true;
                    break;
                }
            }
        }
        out.ok = true;
        out.changed = true;
        out.note = op + ".restored: bone '" + restore.bone + "' frame " + std::to_string(restore.frame) +
                   " record_present=false (the key was removed)" +
                   (dropped ? " and the track it had created was dropped (it would have been left empty)"
                            : " (the track stays: it existed before that edit)");
    }

    // 钩子：真的改了才**恰好调一次**（与编辑核心同一份契约）。★ 撤销/重做那条路**不**接 journal ★
    // —— 栈动的是游标（gui/undo.h 的 EditStack），不是压一个新条目；那条路传 ctx.journal=nullptr。
    if (out.changed && ctx.journal != nullptr) ctx.journal->record(out.delta);
    return out;
}

}  // namespace mmdm
