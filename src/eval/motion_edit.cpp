#include "eval/motion_edit.h"

#include "eval/vmd_draft.h"

#include "eval/ik_pose.h"
#include "eval/math.h"
#include "eval/motion_sampler.h"

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdio>
#include <string>
#include <vector>

namespace mmdm {
namespace {

//   写回缝只拒两类帧（负帧、超过荒唐值上界），判定只在这里；四条写回路径读同一处常量与同一段文字。
constexpr FrameIndex kTheAbsurdFrameBound = 1000000;
std::string refused_frame_text(const std::string &op, FrameIndex frame) {
    if (frame < 0)
        return op + ": frame " + std::to_string(frame) +
               " is negative: the timeline has no position below zero -- nothing was written";
    if (frame > kTheAbsurdFrameBound)
        return op + ": frame " + std::to_string(frame) + " is beyond the ABSURD frame bound (" +
               std::to_string(kTheAbsurdFrameBound) +
               "), which no real motion reaches: the model is broken, this"
               " number is nonsense -- the motion's end is a consequence of its keys, not the thing that refused this"
               " frame; nothing was written";
    return {};
}

std::string bone_name_list(const DeformSkeleton &skeleton, std::size_t cap = 16) {
    std::string text;
    const std::size_t shown = std::min(cap, skeleton.bones.size());
    for (std::size_t i = 0; i < shown; i++) {
        if (i != 0)
            text += ", ";
        text += "'" + skeleton.bones[i].name + "'";
    }
    if (skeleton.bones.size() > shown) {
        text += ", ... (" + std::to_string(skeleton.bones.size() - shown) + " more)";
    }
    return text;
}

BoneTrack *find_track(Motion &motion, const std::string &name) {
    for (BoneTrack &track : motion.bone_tracks) {
        if (track.bone_name == name)
            return &track;
    }
    return nullptr;
}

std::vector<std::size_t> keys_at(const BoneTrack &track, FrameIndex frame) {
    std::vector<std::size_t> out;
    for (std::size_t i = 0; i < track.keyframes.size(); i++) {
        if (track.keyframes[i].frame == frame)
            out.push_back(i);
    }
    return out;
}

void fill_inserted_curves(BoneKeyframe &key, const BoneTrack &track, FrameIndex frame) {
    set_curves(key, inserted_key_curves(
                        track.keyframes.size(), frame, [&](std::size_t i) { return track.keyframes[i].frame; },
                        [&](std::size_t i) { return curves_of_key(track.keyframes[i]); }));
}

bool same_vec3(const Vec3 &a, const Vec3 &b) { return a.x == b.x && a.y == b.y && a.z == b.z; }
bool same_vec4(const Vec4 &a, const Vec4 &b) { return a.x == b.x && a.y == b.y && a.z == b.z && a.w == b.w; }

bool same_curve(const InterpolationCurve &a, const InterpolationCurve &b) {
    return a.x1 == b.x1 && a.y1 == b.y1 && a.x2 == b.x2 && a.y2 == b.y2;
}

bool same_keyframe(const BoneKeyframe &a, const BoneKeyframe &b) {
    return a.frame == b.frame && same_vec3(a.translation, b.translation) && same_vec4(a.rotation, b.rotation) &&
           same_curve(a.ix, b.ix) && same_curve(a.iy, b.iy) && same_curve(a.iz, b.iz) &&
           same_curve(a.irotation, b.irotation) && a.physics_simulation_enabled == b.physics_simulation_enabled &&
           a.file_record == b.file_record && a.raw_name_field == b.raw_name_field &&
           a.raw_interpolation == b.raw_interpolation;
}

struct IkLocalOwner {
    BoneIndex ik_bone = -1;
    BoneIndex joint = -1;
    std::vector<BoneIndex> append_path;
};

IkLocalOwner joint_of_enabled_ik(const DeformSkeleton &skeleton, const SampledMotion &sampled, BoneIndex bone) {
    IkLocalOwner out;
    if (bone < 0 || static_cast<std::size_t>(bone) >= skeleton.bones.size())
        return out;
    for (std::size_t i = 0; i < skeleton.bones.size(); i++) {
        const BoneIk &ik = skeleton.bones[i].ik;
        if (!ik.enabled)
            continue;
        if (!ik_switch_on(sampled, static_cast<BoneIndex>(i)))
            continue;
        for (const IkJointLimit &limit : ik.joint_limits) {
            if (limit.bone != bone)
                continue;
            out.ik_bone = static_cast<BoneIndex>(i);
            out.joint = bone;
            return out;
        }
    }
    return out;
}

bool has_append_transform(const DeformSkeleton &skeleton, BoneIndex bone) {
    if (bone < 0 || static_cast<std::size_t>(bone) >= skeleton.bones.size())
        return false;
    const BoneAppend &ap = skeleton.bones[static_cast<std::size_t>(bone)].append;
    return (ap.translation || ap.orientation) && !ap.external && ap.parent >= 0 &&
           static_cast<std::size_t>(ap.parent) < skeleton.bones.size();
}

IkLocalOwner ik_local_owner(const DeformSkeleton &skeleton, const SampledMotion &sampled, BoneIndex bone,
                            std::size_t depth) {
    IkLocalOwner own = joint_of_enabled_ik(skeleton, sampled, bone);
    if (own.ik_bone >= 0)
        return own;
    if (depth >= skeleton.bones.size())
        return own;
    const BoneAppend &ap = skeleton.bones[static_cast<std::size_t>(bone)].append;
    if (!ap.orientation)
        return own;
    if (ap.ratio == 0.0f)
        return own;
    if (ap.external)
        return own;
    if (!has_append_transform(skeleton, bone))
        return own;
    const BoneIndex parent = ap.parent;
    IkLocalOwner source = joint_of_enabled_ik(skeleton, sampled, parent);
    if (source.ik_bone < 0 && !ap.local && has_append_transform(skeleton, parent)) {
        source = ik_local_owner(skeleton, sampled, parent, depth + 1);
    }
    if (source.ik_bone < 0)
        return own;
    IkLocalOwner out = source;
    out.append_path.insert(out.append_path.begin(), parent);
    return out;
}

std::string ik_joint_list(const DeformSkeleton &skeleton, const BoneIk &ik, std::size_t cap = 16) {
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

std::string ik_append_path_text(const DeformSkeleton &skeleton, const IkLocalOwner &owner) {
    std::string text;
    for (std::size_t i = 0; i < owner.append_path.size(); i++) {
        text += (i == 0 ? "" : " -> ") + ik_bone_label(skeleton, owner.append_path[i]);
        if (owner.append_path[i] == owner.joint)
            text += " (the link that IK rotates)";
    }
    return text;
}

std::string ik_solved_refusal_text(const DeformSkeleton &skeleton, const std::string &op, BoneKeyEditKind kind,
                                   const std::string &bone, BoneIndex bone_index, FrameIndex frame,
                                   const IkLocalOwner &owner) {
    const BoneIk &ik = skeleton.bones[static_cast<std::size_t>(owner.ik_bone)].ik;
    const std::string ik_label = ik_bone_label(skeleton, owner.ik_bone);
    std::string text = op + ": refusing to " + (kind == BoneKeyEditKind::Delete ? "delete" : "write") + " a key on " +
                       ik_bone_label(skeleton, bone_index) + " at frame " + std::to_string(frame) +
                       ": its LOCAL ROTATION at THIS frame is produced by the model's own IK " + ik_label;
    text += " (target " + ik_bone_label(skeleton, ik.target) + ", joints: " + ik_joint_list(skeleton, ik) +
            "), which THIS motion has SWITCHED ON at frame " + std::to_string(frame);
    if (owner.append_path.empty()) {
        text += " -- the bone is one of that IK's links.";
    } else {
        text += " -- and " + bone +
                " is not the link itself: it takes that IK's rotation in through append "
                "(the PMX append term), via " +
                ik_append_path_text(skeleton, owner) + ".";
    }
    text += " WHY a key cannot carry it: the evaluator builds local = ik_rotate * (anim * base) * append "
            "(skeleton_evaluator.cpp:261-265) and ik_rotate is SOLVED from the IK goal on every frame this IK is "
            "on (skeleton_evaluator.cpp:432-434), so the rotation you see at (" +
            bone + ", " + std::to_string(frame) +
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
            "segment into PURE FK and key the links THEN: build_ik_graph + ik_takeover --frames <range> + "
            "collapse_controllers (in a script: mmdm python) switch the model's own IK OFF over the folded range"
            " and write "
            "the folded ANIM rotation into DENSE link keys, so a consumer that only plays FK reproduces the pose "
            "(ticket 19 measured this fixture's collapsed fold at <= 2.3e-07).";
    if (kind == BoneKeyEditKind::Set) {
        text +=
            " --translation alone IS accepted here: MMD's IK only produces a LOCAL ROTATION on the link (its "
            "goal is the IK bone's world POSITION), so the translation you give is carried by the key; a "
            "ROTATION key is meaningful only on a frame where this IK is switched OFF (this motion's display-frame IK "
            "track decides which frames those are -- with no record for it the default is ON on every frame).";
    }
    text += " Nothing was written.";
    return text;
}

struct IkKeyVerdict {
    bool refuse = false;
    std::string message;
    std::string note;
};

std::string ik_translation_only_note(const DeformSkeleton &skeleton, const std::string &op, const std::string &bone,
                                     BoneIndex bone_index, FrameIndex frame, const IkLocalOwner &owner, bool inserted) {
    const BoneIk &ik = skeleton.bones[static_cast<std::size_t>(owner.ik_bone)].ik;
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
           "'s OWN translate handle, or fold this segment into pure FK (build_ik_graph + ik_takeover +"
           " collapse_controllers)";
}

IkKeyVerdict judge_ik_solved_key(const DeformSkeleton &skeleton, const SampledMotion &sampled, BoneKeyEditKind kind,
                                 const BoneKeyEdit &edit, bool will_insert) {
    IkKeyVerdict verdict;
    const BoneIndex bone = skeleton.find(edit.bone);
    if (bone < 0)
        return verdict;
    const IkLocalOwner owner = ik_local_owner(skeleton, sampled, bone, 0);
    if (owner.ik_bone < 0)
        return verdict;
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

}

const char *bone_key_edit_operator_name(BoneKeyEditKind kind) {
    return kind == BoneKeyEditKind::Set ? "motion_set_key" : "motion_delete_key";
}

bool rotation_is_degenerate(const Vec4 &q) {
    const double norm = std::sqrt(static_cast<double>(q.x) * q.x + static_cast<double>(q.y) * q.y +
                                  static_cast<double>(q.z) * q.z + static_cast<double>(q.w) * q.w);
    return norm < kRotationDegenerateNorm;
}

std::string rotation_norm_warning(const Vec4 &q) {
    const double norm = std::sqrt(static_cast<double>(q.x) * q.x + static_cast<double>(q.y) * q.y +
                                  static_cast<double>(q.z) * q.z + static_cast<double>(q.w) * q.w);
    if (std::fabs(norm - 1.0) <= kRotationNormWarningDelta)
        return {};
    const char *const format =
        "motion_set_key.rotation_not_unit: the rotation was written VERBATIM (this operator never "
        "normalizes silently) but its norm is %.9g, not 1 (|norm - 1| > %.3g). Consumers that expect a "
        "unit quaternion (MMD/Blender slerp) may show a different orientation than you expect";
    const int needed = std::snprintf(nullptr, 0, format, norm, kRotationNormWarningDelta);
    if (needed < 0)
        return "motion_set_key.rotation_not_unit: the rotation was written VERBATIM (this operator never "
               "normalizes silently) but its norm is not 1";
    std::string warning(static_cast<std::size_t>(needed) + 1, '\0');
    std::snprintf(warning.data(), warning.size(), format, norm, kRotationNormWarningDelta);
    warning.resize(static_cast<std::size_t>(needed));
    return warning;
}

std::string stale_max_frame_warning(const Motion &motion, const Motion &camera_motion) {
    FrameIndex true_max = 0;
    bool any = false;
    const auto note = [&](FrameIndex frame) {
        if (!any || frame > true_max) {
            true_max = frame;
            any = true;
        }
    };
    for (const BoneTrack &track : motion.bone_tracks) {
        for (const BoneKeyframe &key : track.keyframes)
            note(key.frame);
    }
    for (const MorphTrack &track : motion.morph_tracks) {
        for (const MorphKeyframe &key : track.keyframes)
            note(key.frame);
    }
    for (const IkTrack &track : motion.ik_tracks) {
        for (const IkKeyframe &key : track.keyframes)
            note(key.frame);
    }
    //   控制器键也是这份动作的键（末尾是它全部键的最大帧），漏掉一类就会把"末尾落后于自己的键"说成正常。
    for (const ControllerTrack &track : motion.controller_tracks)
        for (const ControllerKeyframe &key : track.keyframes)
            note(key.frame);
    for (const CameraKeyframe &key : camera_motion.camera_keyframes)
        note(key.frame);
    if (true_max >= motion.max_frame)
        return {};
    char buffer[512];
    std::snprintf(buffer, sizeof(buffer),
                  "motion_edit.stale_max_frame: the motion's keys now end at frame %d but Motion::max_frame is still "
                  "%d. max_frame is DERIVED (VMD has no such field: it is the max over the keyframes), and this "
                  "operator does NOT recompute it -- recomputing it would also change the session's timeline, which "
                  "is a second thing. The session (tickets 16/17/20) must recompute max_frame / the timeline end "
                  "after an edit that moves the end (a key past it, or a deletion at it); reading the written file"
                  " back gives the true value",
                  static_cast<int>(true_max), static_cast<int>(motion.max_frame));
    return buffer;
}

EditOutcome apply_bone_key_edit(InteractionContext &ctx, BoneKeyEditKind kind, const BoneKeyEdit &edit) {
    EditOutcome out;
    const std::string op = bone_key_edit_operator_name(kind);
    const auto refuse = [&](const std::string &text) {
        out.ok = false;
        out.refused = true;
        out.changed = false;
        out.message = text;
        return out;
    };

    if (ctx.scene == nullptr) {
        return refuse(op + ": the interactive context carries no scene (ctx.scene == nullptr), so there is nothing "
                           "to edit -- refusing instead of exiting 0 on an edit that never happened");
    }
    if (edit.model >= ctx.scene->models.size()) {
        return refuse(op + ": model index " + std::to_string(edit.model) + " is out of range: the scene has " +
                      std::to_string(ctx.scene->models.size()) + " model instance(s)");
    }
    ModelInstance &model = ctx.scene->models[edit.model];
    const BoneIndex bone = model.skeleton().find(edit.bone);
    if (bone < 0) {
        return refuse(op + ": bone '" + edit.bone + "' is not in model '" + model.name + "' (" +
                      std::to_string(model.skeleton().bones.size()) + " bones: " + bone_name_list(model.skeleton()) +
                      "); refusing instead of writing a key nothing can reach (VMD tracks are matched by name)");
    }

    Motion &motion = model.motion;
    if (const std::string outside = refused_frame_text(op, edit.frame); !outside.empty())
        return refuse(outside);

    BoneTrack *track = find_track(motion, edit.bone);
    std::vector<std::size_t> at;
    if (track != nullptr)
        at = keys_at(*track, edit.frame);
    if (at.size() >= 2) {
        std::string indices;
        for (std::size_t i = 0; i < at.size(); i++) {
            if (i != 0)
                indices += ", ";
            const int file_record = track->keyframes[at[i]].file_record;
            indices += file_record >= 0 ? ("record " + std::to_string(file_record)) : "record (inserted)";
        }
        return refuse(op + ": bone '" + edit.bone + "' has " + std::to_string(at.size()) + " records at frame " +
                      std::to_string(edit.frame) + " (" + indices +
                      "). The key at this frame is AMBIGUOUS: the evaluator would silently pick the later one "
                      "(motion_sampler.cpp locate_span), so this operator refuses instead of picking for you -- "
                      "nothing was written");
    }

    MotionSampler sampler(model);
    SampledMotion sampled;
    sampled.resize(model);
    sampler.sample(edit.frame, sampled);
    const SampledBoneMotion &sampled_bone = sampled.bones[static_cast<std::size_t>(bone)];

    const IkKeyVerdict verdict = judge_ik_solved_key(model.skeleton(), sampled, kind, edit, at.empty());
    if (verdict.refuse)
        return refuse(verdict.message);
    out.note = verdict.note;

    if (kind == BoneKeyEditKind::Delete) {
        if (at.empty()) {
            FrameIndex previous = -1, next = -1;
            std::size_t count = 0;
            if (track != nullptr) {
                count = track->keyframes.size();
                for (const BoneKeyframe &key : track->keyframes) {
                    if (key.frame < edit.frame && (previous < 0 || key.frame > previous))
                        previous = key.frame;
                    if (key.frame > edit.frame && (next < 0 || key.frame < next))
                        next = key.frame;
                }
            }
            std::string nearest = "the track has no keys at all";
            if (count != 0) {
                nearest = "the nearest frames are " +
                          (previous >= 0 ? std::to_string(previous) : std::string("(none below)")) + " and " +
                          (next >= 0 ? std::to_string(next) : std::string("(none above)"));
            }
            return refuse(op + ": bone '" + edit.bone + "' has no key at frame " + std::to_string(edit.frame) + " (" +
                          std::to_string(count) + " key(s) in this track; " + nearest +
                          "), so there is nothing to delete -- refusing instead of exiting 0 on a deletion that "
                          "never happened");
        }
        out.delta.kind = EditDeltaKind::BoneKey;
        out.delta.bone.model = edit.model;
        out.delta.bone.bone = edit.bone;
        out.delta.bone.frame = edit.frame;
        out.delta.bone.track_created = false;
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
                          op.c_str(),
                          std::sqrt(static_cast<double>(edit.rotation.x) * edit.rotation.x +
                                    static_cast<double>(edit.rotation.y) * edit.rotation.y +
                                    static_cast<double>(edit.rotation.z) * edit.rotation.z +
                                    static_cast<double>(edit.rotation.w) * edit.rotation.w),
                          kRotationDegenerateNorm);
            return refuse(buffer);
        }
        if (!at.empty()) {
            BoneKeyframe &key = track->keyframes[at[0]];
            const BoneKeyframe before = key;
            if (edit.has_translation)
                key.translation = edit.translation;
            if (edit.has_rotation)
                key.rotation = edit.rotation;
            const bool changed = (edit.has_translation && !same_vec3(before.translation, key.translation)) ||
                                 (edit.has_rotation && !same_vec4(before.rotation, key.rotation));
            out.delta.kind = EditDeltaKind::BoneKey;
            out.delta.bone.model = edit.model;
            out.delta.bone.bone = edit.bone;
            out.delta.bone.frame = edit.frame;
            out.delta.bone.track_created = false;
            out.delta.bone.had_key = true;
            out.delta.bone.has_key = true;
            out.delta.bone.before = before;
            out.delta.bone.after = key;
            out.ok = true;
            out.changed = changed;
        } else {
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
                                             : Vec4{sampled_bone.rotate.x, sampled_bone.rotate.y, sampled_bone.rotate.z,
                                                    sampled_bone.rotate.w};
            fill_inserted_curves(key, *track, edit.frame);
            key.file_record = -1;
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

    if (out.changed && ctx.journal != nullptr)
        ctx.journal->record(out.delta);
    return out;
}

EditOutcome apply_bone_key_restore(InteractionContext &ctx, const BoneKeyRestore &restore) {
    EditOutcome out;
    const std::string op = kMotionRestoreRecordOperatorName;
    const auto refuse = [&](const std::string &text) {
        out.ok = false;
        out.refused = true;
        out.changed = false;
        out.message = text;
        return out;
    };

    if (ctx.scene == nullptr) {
        return refuse(op + ": the interactive context carries no scene (ctx.scene == nullptr), so there is "
                           "nothing to restore -- refusing instead of exiting 0 on a restore that never "
                           "happened");
    }
    if (restore.model >= ctx.scene->models.size()) {
        return refuse(op + ": model index " + std::to_string(restore.model) + " is out of range: the scene has " +
                      std::to_string(ctx.scene->models.size()) + " model instance(s)");
    }
    ModelInstance &model = ctx.scene->models[restore.model];
    const BoneIndex bone = model.skeleton().find(restore.bone);
    if (bone < 0) {
        return refuse(op + ": bone '" + restore.bone + "' is not in model '" + model.name + "' (" +
                      std::to_string(model.skeleton().bones.size()) + " bones: " + bone_name_list(model.skeleton()) +
                      "); refusing instead of restoring a record nothing can reach (VMD tracks are matched "
                      "by name)");
    }
    if (restore.record_present && restore.record.frame != restore.frame) {
        return refuse(op + ": the payload contradicts itself: record_present=true but the record's own frame is " +
                      std::to_string(restore.record.frame) + " while this restore targets frame " +
                      std::to_string(restore.frame) +
                      ". The record would land on a different frame than the "
                      "one the payload names -- refusing instead of guessing which of the two is meant");
    }

    Motion &motion = model.motion;
    BoneTrack *track = find_track(motion, restore.bone);
    std::vector<std::size_t> at;
    if (track != nullptr)
        at = keys_at(*track, restore.frame);
    if (at.size() >= 2) {
        std::string indices;
        for (std::size_t i = 0; i < at.size(); i++) {
            if (i != 0)
                indices += ", ";
            const int file_record = track->keyframes[at[i]].file_record;
            indices += file_record >= 0 ? ("record " + std::to_string(file_record)) : "record (inserted)";
        }
        return refuse(op + ": bone '" + restore.bone + "' has " + std::to_string(at.size()) + " records at frame " +
                      std::to_string(restore.frame) + " (" + indices +
                      "). The slot to restore into is AMBIGUOUS (the evaluator would silently pick the later "
                      "one, motion_sampler.cpp locate_span), so this operator refuses instead of picking for "
                      "you -- nothing was written");
    }

    if (restore.record_present) {
        out.delta.kind = EditDeltaKind::BoneKey;
        out.delta.bone.model = restore.model;
        out.delta.bone.bone = restore.bone;
        out.delta.bone.frame = restore.frame;
        out.delta.bone.track_created = false;
        if (at.size() == 1) {
            BoneKeyframe &slot = track->keyframes[at[0]];
            const BoneKeyframe before = slot;
            slot = restore.record;
            out.delta.bone.had_key = true;
            out.delta.bone.has_key = true;
            out.delta.bone.before = before;
            out.delta.bone.after = slot;
            out.changed = !same_keyframe(before, slot);
        } else {
            if (track == nullptr) {
                motion.bone_tracks.push_back(BoneTrack{});
                motion.bone_tracks.back().bone_name = restore.bone;
                track = &motion.bone_tracks.back();
                out.delta.bone.track_created = true;
            }
            std::size_t position = track->keyframes.size();
            if (restore.record.file_record >= 0) {
                position = 0;
                while (position < track->keyframes.size()) {
                    const int record = track->keyframes[position].file_record;
                    if (record >= 0 && record > restore.record.file_record)
                        break;
                    position++;
                }
            }
            track->keyframes.insert(track->keyframes.begin() + static_cast<std::ptrdiff_t>(position), restore.record);
            out.delta.bone.had_key = false;
            out.delta.bone.has_key = true;
            out.delta.bone.before = BoneKeyframe{};
            out.delta.bone.after = restore.record;
            out.changed = true;
        }
        out.ok = true;
        out.note = op + ".restored: bone '" + restore.bone + "' frame " + std::to_string(restore.frame) +
                   " record_present=" +
                   (out.delta.bone.had_key ? "true (overwrote the key that was there)" : "true (put the record back)") +
                   " file_record=" + std::to_string(restore.record.file_record) +
                   " drop_track_if_empty=" + (restore.drop_track_if_empty ? "true" : "false");
    } else {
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

    if (out.changed && ctx.journal != nullptr)
        ctx.journal->record(out.delta);
    return out;
}

namespace {

MorphTrack *find_morph_track(Motion &motion, const std::string &name) {
    for (MorphTrack &track : motion.morph_tracks) {
        if (track.morph_name == name)
            return &track;
    }
    return nullptr;
}

bool the_model_carries_morph(const ModelInstance &model, const std::string &name) {
    for (const Morph &morph : model.morphs()) {
        if (morph.name == name)
            return true;
    }
    return false;
}

std::vector<std::size_t> morph_keys_at(const MorphTrack &track, FrameIndex frame) {
    std::vector<std::size_t> out;
    for (std::size_t i = 0; i < track.keyframes.size(); i++) {
        if (track.keyframes[i].frame == frame)
            out.push_back(i);
    }
    return out;
}

bool same_morph_key(const MorphKeyframe &a, const MorphKeyframe &b) {
    return a.frame == b.frame && a.weight == b.weight && a.raw_name_field == b.raw_name_field;
}

std::string morph_name_list(const ModelInstance &model, std::size_t cap = 16) {
    std::string text;
    const std::size_t shown = std::min(cap, model.morphs().size());
    for (std::size_t i = 0; i < shown; i++) {
        if (i != 0)
            text += ", ";
        text += "'" + model.morphs()[i].name + "'";
    }
    if (model.morphs().size() > shown)
        text += ", ... (" + std::to_string(model.morphs().size() - shown) + " more)";
    return text;
}

}

EditOutcome apply_morph_key_edit(InteractionContext &ctx, const MorphKeyEdit &edit) {
    EditOutcome out;
    const std::string op = kMorphSetKeyOperatorName;
    const auto refuse = [&](const std::string &text) {
        out.ok = false;
        out.refused = true;
        out.changed = false;
        out.message = text;
        return out;
    };

    if (ctx.scene == nullptr) {
        return refuse(op + ": the interactive context carries no scene (ctx.scene == nullptr), so there is nothing to"
                           " edit -- refusing instead of exiting 0 on an edit that never happened");
    }
    if (edit.model >= ctx.scene->models.size()) {
        return refuse(op + ": model index " + std::to_string(edit.model) + " is out of range: the scene has " +
                      std::to_string(ctx.scene->models.size()) + " model instance(s)");
    }
    ModelInstance &model = ctx.scene->models[edit.model];
    if (!the_model_carries_morph(model, edit.morph)) {
        return refuse(op + ": morph '" + edit.morph + "' is not in model '" + model.name + "' (" +
                      std::to_string(model.morphs().size()) + " morph(s): " + morph_name_list(model) +
                      "); refusing instead of writing a key nothing can reach (VMD tracks are matched by name, and"
                      " creating a morph is a separate operation)");
    }
    Motion &motion = model.motion;
    if (const std::string outside = refused_frame_text(op, edit.frame); !outside.empty())
        return refuse(outside);
    if (!std::isfinite(edit.weight)) {
        return refuse(op + ": the weight is not a finite number, and a morph key has to carry one -- nothing was"
                           " written");
    }

    MorphTrack *track = find_morph_track(motion, edit.morph);
    std::vector<std::size_t> at;
    if (track != nullptr)
        at = morph_keys_at(*track, edit.frame);
    if (at.size() >= 2) {
        std::string indices;
        for (std::size_t i = 0; i < at.size(); i++) {
            if (i != 0)
                indices += ", ";
            const int file_record = track->keyframes[at[i]].file_record;
            indices += file_record >= 0 ? ("record " + std::to_string(file_record)) : "record (inserted)";
        }
        return refuse(op + ": morph '" + edit.morph + "' has " + std::to_string(at.size()) + " records at frame " +
                      std::to_string(edit.frame) + " (" + indices +
                      "). The key at this frame is AMBIGUOUS (the sampler would silently pick the later one), so this"
                      " operator refuses instead of picking for you -- nothing was written");
    }

    if (!at.empty()) {
        MorphKeyframe &key = track->keyframes[at[0]];
        const MorphKeyframe before = key;
        key.weight = edit.weight;
        out.delta.kind = EditDeltaKind::MorphKey;
        out.delta.morph.model = edit.model;
        out.delta.morph.morph = edit.morph;
        out.delta.morph.frame = edit.frame;
        out.delta.morph.track_created = false;
        out.delta.morph.had_key = true;
        out.delta.morph.has_key = true;
        out.delta.morph.before = before;
        out.delta.morph.after = key;
        out.ok = true;
        out.changed = !same_morph_key(before, key);
    } else {
        const bool track_created = (track == nullptr);
        if (track == nullptr) {
            motion.morph_tracks.push_back(MorphTrack{});
            motion.morph_tracks.back().morph_name = edit.morph;
            track = &motion.morph_tracks.back();
        }
        MorphKeyframe key;
        key.frame = edit.frame;
        key.weight = edit.weight;
        key.file_record = -1;
        out.delta.kind = EditDeltaKind::MorphKey;
        out.delta.morph.model = edit.model;
        out.delta.morph.morph = edit.morph;
        out.delta.morph.frame = edit.frame;
        out.delta.morph.track_created = track_created;
        out.delta.morph.had_key = false;
        out.delta.morph.has_key = true;
        out.delta.morph.before = MorphKeyframe{};
        out.delta.morph.after = key;
        track->keyframes.push_back(key);
        out.ok = true;
        out.changed = true;
    }

    if (out.changed && ctx.journal != nullptr)
        ctx.journal->record(out.delta);
    return out;
}

EditOutcome apply_morph_key_restore(InteractionContext &ctx, const MorphKeyRestore &restore) {
    EditOutcome out;
    const std::string op = kMorphRestoreRecordOperatorName;
    const auto refuse = [&](const std::string &text) {
        out.ok = false;
        out.refused = true;
        out.changed = false;
        out.message = text;
        return out;
    };

    if (ctx.scene == nullptr) {
        return refuse(op + ": the interactive context carries no scene (ctx.scene == nullptr), so there is nothing to"
                           " restore -- refusing instead of exiting 0 on a restore that never happened");
    }
    if (restore.model >= ctx.scene->models.size()) {
        return refuse(op + ": model index " + std::to_string(restore.model) + " is out of range: the scene has " +
                      std::to_string(ctx.scene->models.size()) + " model instance(s)");
    }
    ModelInstance &model = ctx.scene->models[restore.model];
    if (!the_model_carries_morph(model, restore.morph)) {
        return refuse(op + ": morph '" + restore.morph + "' is not in model '" + model.name + "' (" +
                      morph_name_list(model) + "); refusing instead of restoring a record nothing can reach");
    }
    if (restore.record_present && restore.record.frame != restore.frame) {
        return refuse(op + ": the payload contradicts itself: record_present=true but the record's own frame is " +
                      std::to_string(restore.record.frame) + " while this restore targets frame " +
                      std::to_string(restore.frame) +
                      ". The record would land on a different frame than the one the payload names -- refusing"
                      " instead of guessing which of the two is meant");
    }

    Motion &motion = model.motion;
    MorphTrack *track = find_morph_track(motion, restore.morph);
    std::vector<std::size_t> at;
    if (track != nullptr)
        at = morph_keys_at(*track, restore.frame);
    if (at.size() >= 2) {
        return refuse(op + ": morph '" + restore.morph + "' has " + std::to_string(at.size()) + " records at frame " +
                      std::to_string(restore.frame) +
                      ". The slot to restore into is AMBIGUOUS (the sampler would silently pick the later one), so"
                      " this operator refuses instead of picking for you -- nothing was written");
    }

    if (restore.record_present) {
        out.delta.kind = EditDeltaKind::MorphKey;
        out.delta.morph.model = restore.model;
        out.delta.morph.morph = restore.morph;
        out.delta.morph.frame = restore.frame;
        out.delta.morph.track_created = false;
        if (at.size() == 1) {
            MorphKeyframe &slot = track->keyframes[at[0]];
            const MorphKeyframe before = slot;
            slot = restore.record;
            out.delta.morph.had_key = true;
            out.delta.morph.has_key = true;
            out.delta.morph.before = before;
            out.delta.morph.after = slot;
            out.changed = !same_morph_key(before, slot);
        } else {
            if (track == nullptr) {
                motion.morph_tracks.push_back(MorphTrack{});
                motion.morph_tracks.back().morph_name = restore.morph;
                track = &motion.morph_tracks.back();
                out.delta.morph.track_created = true;
            }
            std::size_t position = track->keyframes.size();
            for (std::size_t i = 0; i < track->keyframes.size(); i++) {
                if (track->keyframes[i].frame > restore.record.frame) {
                    position = i;
                    break;
                }
            }
            out.delta.morph.had_key = false;
            out.delta.morph.has_key = true;
            out.delta.morph.before = MorphKeyframe{};
            out.delta.morph.after = restore.record;
            track->keyframes.insert(track->keyframes.begin() + static_cast<std::ptrdiff_t>(position), restore.record);
            out.changed = true;
        }
        out.ok = true;
    } else {
        if (at.empty()) {
            return refuse(op + ": morph '" + restore.morph + "' has no key at frame " + std::to_string(restore.frame) +
                          " (the track has " + std::to_string(track == nullptr ? 0 : track->keyframes.size()) +
                          " key(s)), so there is nothing to remove -- refusing instead of exiting 0 on a restore"
                          " that never happened");
        }
        out.delta.kind = EditDeltaKind::MorphKey;
        out.delta.morph.model = restore.model;
        out.delta.morph.morph = restore.morph;
        out.delta.morph.frame = restore.frame;
        out.delta.morph.track_created = false;
        out.delta.morph.had_key = true;
        out.delta.morph.has_key = false;
        out.delta.morph.before = track->keyframes[at[0]];
        out.delta.morph.after = MorphKeyframe{};
        track->keyframes.erase(track->keyframes.begin() + static_cast<std::ptrdiff_t>(at[0]));
        bool dropped = false;
        if (restore.drop_track_if_empty && track->keyframes.empty()) {
            for (std::size_t i = 0; i < motion.morph_tracks.size(); i++) {
                if (motion.morph_tracks[i].morph_name == restore.morph) {
                    motion.morph_tracks.erase(motion.morph_tracks.begin() + static_cast<std::ptrdiff_t>(i));
                    dropped = true;
                    break;
                }
            }
        }
        out.ok = true;
        out.changed = true;
        out.note = op + ".restored: morph '" + restore.morph + "' frame " + std::to_string(restore.frame) +
                   " record_present=false (the key was removed)" +
                   (dropped ? " and the track it had created was dropped (it would have been left empty)"
                            : " (the track stays: it existed before that edit)");
    }

    if (out.changed && ctx.journal != nullptr)
        ctx.journal->record(out.delta);
    return out;
}

namespace {

bool a_bone_key_at_frame(const Motion &motion, const std::string &bone, FrameIndex frame) {
    for (const BoneTrack &track : motion.bone_tracks) {
        if (track.bone_name != bone)
            continue;
        for (const BoneKeyframe &key : track.keyframes) {
            if (key.frame == frame)
                return true;
        }
    }
    return false;
}

std::vector<std::size_t> controller_keys_at(const ControllerTrack &track, FrameIndex frame) {
    std::vector<std::size_t> out;
    for (std::size_t i = 0; i < track.keyframes.size(); i++) {
        if (track.keyframes[i].frame == frame)
            out.push_back(i);
    }
    return out;
}

bool drop_controller_track(Motion &motion, const std::string &name) {
    for (std::size_t i = 0; i < motion.controller_tracks.size(); i++) {
        if (motion.controller_tracks[i].name != name)
            continue;
        motion.controller_tracks.erase(motion.controller_tracks.begin() + static_cast<std::ptrdiff_t>(i));
        return true;
    }
    return false;
}

std::string controller_name_list(const Motion &motion, std::size_t cap = 16) {
    if (motion.controller_tracks.empty())
        return "(none)";
    std::string text;
    const std::size_t shown = std::min(cap, motion.controller_tracks.size());
    for (std::size_t i = 0; i < shown; i++) {
        if (i != 0)
            text += ", ";
        text += "'" + motion.controller_tracks[i].name + "'";
    }
    if (motion.controller_tracks.size() > shown)
        text += ", ... (" + std::to_string(motion.controller_tracks.size() - shown) + " more)";
    return text;
}

}

const char *controller_kind_name(ControllerKind kind) {
    switch (kind) {
    case ControllerKind::Bone:
        return "bone";
    case ControllerKind::Controller:
        return "controller";
    case ControllerKind::Missing:
        break;
    }
    return "missing";
}

ControllerPlace locate_controller(const DeformSkeleton &skeleton, const Motion &motion, const std::string &name) {
    ControllerPlace place;
    const BoneIndex bone = skeleton.find(name);
    if (bone >= 0) {
        place.kind = ControllerKind::Bone;
        place.bone = bone;
        return place;
    }
    for (std::size_t i = 0; i < motion.controller_tracks.size(); i++) {
        if (motion.controller_tracks[i].name == name) {
            place.kind = ControllerKind::Controller;
            place.track = static_cast<int>(i);
            return place;
        }
    }
    return place;
}

ControllerReading read_controller_value(const ModelInstance &model, const std::string &name, FrameIndex frame,
                                        const MotionSampler *sampler) {
    const Motion &motion = model.motion;
    ControllerReading out;
    out.place = locate_controller(model.skeleton(), motion, name);
    if (out.place.kind == ControllerKind::Missing)
        return out;

    if (out.place.kind == ControllerKind::Bone) {
        //   骨型的值是那根骨这一帧的采样值：读的是求值器读的同一份（曲线与 slerp 不另写一遍）。
        SampledMotion sampled;
        if (sampler != nullptr) {
            sampler->sample(frame, sampled);
        } else {
            MotionSampler own(model);
            own.sample(frame, sampled);
        }
        const BoneIndex bone = out.place.bone;
        out.has_key = a_bone_key_at_frame(motion, name, frame);
        if (bone >= 0 && static_cast<std::size_t>(bone) < sampled.bones.size()) {
            const SampledBoneMotion &value = sampled.bones[static_cast<std::size_t>(bone)];
            if (value.has_keys) {
                out.value = value.translate;
                out.rotation = Vec4{value.rotate.x, value.rotate.y, value.rotate.z, value.rotate.w};
            }
        }
        out.shadowed = find_controller_track(motion, name) != nullptr;
        return out;
    }

    const ControllerTrack &track = motion.controller_tracks[static_cast<std::size_t>(out.place.track)];
    SampledController value;
    sample_controller_track(motion, name, frame, &value);
    out.has_key = !controller_keys_at(track, frame).empty();
    out.value = value.offset;
    out.rotation = value.rotation;
    out.parent_bone = track.parent_bone;
    out.rest = track.rest;
    return out;
}

ControllerEditOutcome set_controller_value(InteractionContext &ctx, const std::string &name, FrameIndex frame,
                                           bool has_position, const Vec3 &position, bool has_rotation,
                                           const Vec4 &rotation) {
    ControllerEditOutcome out;
    const std::string op = "set_controller_value";
    const auto refuse = [&](const std::string &text) {
        out.ok = false;
        out.refused = true;
        out.changed = false;
        out.message = text;
        return out;
    };

    if (ctx.scene == nullptr) {
        return refuse(op + ": the interactive context carries no scene (ctx.scene == nullptr), so there is nothing"
                           " to edit -- refusing instead of exiting 0 on an edit that never happened");
    }
    if (ctx.active_model >= ctx.scene->models.size()) {
        return refuse(op + ": model index " + std::to_string(ctx.active_model) + " is out of range: the scene has " +
                      std::to_string(ctx.scene->models.size()) + " model instance(s)");
    }
    ModelInstance &model = ctx.scene->models[ctx.active_model];
    Motion &motion = model.motion;
    out.place = locate_controller(model.skeleton(), motion, name);
    if (out.place.kind == ControllerKind::Missing) {
        return refuse(op + ": '" + name + "' is not a bone of model '" + model.name + "' (" +
                      std::to_string(model.skeleton().bones.size()) + " bones: " + bone_name_list(model.skeleton()) +
                      ") and the motion holds no controller track under that name (" +
                      std::to_string(motion.controller_tracks.size()) +
                      " controller track(s): " + controller_name_list(motion) +
                      "). A write never creates a controller track -- an empty shell nobody named is exactly what"
                      " this refuses; nothing was written");
    }
    if (!has_position && !has_rotation) {
        return refuse(op +
                      ": refusing to run because the position and the rotation were both omitted (or given with"
                      " an empty value): the call would rewrite the value at (" +
                      name + ", " + std::to_string(frame) +
                      ") with no new value at all, and a green exit code would then be read as an edit that never"
                      " happened; nothing was written");
    }
    if (const std::string outside = refused_frame_text(op, frame); !outside.empty())
        return refuse(outside);

    if (out.place.kind == ControllerKind::Bone) {
        BoneKeyEdit edit;
        edit.model = ctx.active_model;
        edit.bone = name;
        edit.frame = frame;
        edit.has_translation = has_position;
        edit.translation = position;
        edit.has_rotation = has_rotation;
        edit.rotation = rotation;
        const EditOutcome bone = apply_bone_key_edit(ctx, BoneKeyEditKind::Set, edit);
        out.had_key = bone.delta.bone.had_key;
        out.has_key = bone.delta.bone.has_key;
        if (!bone.ok) {
            out.refused = true;
            out.message = op + " (the name '" + name + "' is a bone, so its value is that bone's key):" + bone.message;
            return out;
        }
        out.changed = bone.changed;
        ControllerTrack shadow_before;
        if (const ControllerTrack *shadow = find_controller_track(motion, name))
            shadow_before = *shadow;
        out.shadowed_dropped = drop_controller_track(motion, name);
        if (out.shadowed_dropped && ctx.journal != nullptr) {
            EditDelta delta;
            delta.kind = EditDeltaKind::ControllerKeys;
            delta.controller.model = ctx.active_model;
            delta.controller.name = name;
            delta.controller.had_track = true;
            delta.controller.has_track = false;
            delta.controller.parent_bone_before = shadow_before.parent_bone;
            delta.controller.rest_before = shadow_before.rest;
            delta.controller.keys_before = shadow_before.keyframes;
            ctx.journal->record(delta);
        }
        out.ok = true;
        out.note = op + ": '" + name + "' is a bone of this model, so its value lives in that bone's key -- frame " +
                   std::to_string(frame) + " had_key=" + (out.had_key ? "true" : "false") +
                   " has_key=" + (out.has_key ? "true" : "false") + " changed=" + (out.changed ? "true" : "false") +
                   (out.shadowed_dropped ? "; the controller track that also carried that name was DROPPED (one bone"
                                           " has one source: the bone key)"
                                         : "");
        return out;
    }

    if (has_rotation && rotation_is_degenerate(rotation)) {
        return refuse(op + ": the rotation is degenerate (norm below 1e-6): a zero quaternion is not an orientation,"
                           " and this operator never silently normalizes or substitutes one -- nothing was written");
    }

    ControllerTrack &track = motion.controller_tracks[static_cast<std::size_t>(out.place.track)];
    SampledController sampled;
    sample_controller_track(motion, name, frame, &sampled);
    const std::vector<std::size_t> at = controller_keys_at(track, frame);
    if (at.size() >= 2) {
        return refuse(op + ": the controller '" + name + "' has " + std::to_string(at.size()) + " keys at frame " +
                      std::to_string(frame) +
                      ". The value at this frame is AMBIGUOUS (the reader would silently pick one of them), so this"
                      " operator refuses instead of picking for you -- nothing was written");
    }
    out.had_key = !at.empty();
    ControllerKeyframe before_key;
    if (out.had_key) {
        ControllerKeyframe &slot = track.keyframes[at[0]];
        const ControllerKeyframe before = slot;
        before_key = before;
        if (has_position)
            slot.position = position;
        if (has_rotation)
            slot.rotation = rotation;
        out.changed = (has_position && !same_vec3(before.position, slot.position)) ||
                      (has_rotation && !same_vec4(before.rotation, slot.rotation));
    } else {
        ControllerKeyframe key;
        key.frame = frame;
        key.position = has_position ? position : sampled.offset;
        key.rotation = has_rotation ? rotation : sampled.rotation;
        track.keyframes.push_back(key);
        out.changed = true;
    }
    out.has_key = true;
    out.ok = true;
    out.note = op + ": '" + name + "' is not a bone, so its value lives in its own track (parent bone '" +
               (track.parent_bone.empty() ? std::string("(the world)") : track.parent_bone) + "') -- frame " +
               std::to_string(frame) + " had_key=" + (out.had_key ? "true" : "false") +
               " has_key=true changed=" + (out.changed ? "true" : "false") + "; the motion now holds " +
               std::to_string(motion.controller_keyframe_count()) + " controller key(s)";
    if (out.changed && ctx.journal != nullptr) {
        EditDelta delta;
        delta.kind = EditDeltaKind::ControllerKeys;
        delta.controller.model = ctx.active_model;
        delta.controller.name = name;
        delta.controller.had_track = true;
        delta.controller.has_track = true;
        delta.controller.parent_bone_before = track.parent_bone;
        delta.controller.parent_bone_after = track.parent_bone;
        delta.controller.rest_before = track.rest;
        delta.controller.rest_after = track.rest;
        delta.controller.frame = frame;
        delta.controller.had_key = out.had_key;
        delta.controller.has_key = true;
        if (out.had_key)
            delta.controller.before = before_key;
        for (const ControllerKeyframe &key : track.keyframes) {
            if (key.frame == frame) {
                delta.controller.after = key;
                break;
            }
        }
        ctx.journal->record(delta);
    }
    return out;
}

namespace {

std::string one_line_text_problem(const std::string &name) {
    if (name.empty())
        return "the name is empty";
    if (name.find('\n') != std::string::npos || name.find('\r') != std::string::npos)
        return "the name carries a line break";
    if (name.find('=') != std::string::npos)
        return "the name carries '=' (the constraint graph and the project file read names as key=value lines)";
    return {};
}

}

ControllerTrackCreate add_controller_track(Motion &motion, const std::string &name, const std::string &parent_bone,
                                           const Vec3 &rest) {
    ControllerTrackCreate out;
    const auto refuse = [&](const std::string &text) {
        out.ok = false;
        out.refused = true;
        out.created = false;
        out.message = "add_controller_track: " + text;
        return out;
    };
    const std::string problem = one_line_text_problem(name);
    if (!problem.empty())
        return refuse("refusing to create a controller named '" + name + "': " + problem +
                      " -- a name that cannot be written out is not a name this session can carry");
    if (!one_line_text_problem(parent_bone).empty() && !parent_bone.empty())
        return refuse("refusing to create the controller '" + name + "': the parent bone name '" + parent_bone +
                      "' is not one line, so the captured position would have no space to live in");
    if (find_controller_track(motion, name) != nullptr)
        return refuse("refusing to create the controller '" + name +
                      "': the motion already holds a controller track under that name. Creation is the generator's"
                      " path only, and it never rewrites a track somebody already holds");
    ControllerTrack track;
    track.name = name;
    track.parent_bone = parent_bone;
    track.rest = rest;
    motion.controller_tracks.push_back(track);
    out.ok = true;
    out.created = true;
    out.track = track;
    out.message = "add_controller_track: created the controller '" + name + "' (parent bone '" +
                  (parent_bone.empty() ? std::string("(the world)") : parent_bone) + "', captured position " +
                  std::to_string(static_cast<double>(rest.x)) + "," + std::to_string(static_cast<double>(rest.y)) +
                  "," + std::to_string(static_cast<double>(rest.z)) + "'); it carries no key yet";
    return out;
}

bool apply_controller_key_restore(Scene &scene, const ControllerKeyRestore &restore, std::string &error) {
    if (restore.model >= scene.models.size()) {
        error = "the controller restore names model " + std::to_string(restore.model) + " but the scene holds " +
                std::to_string(scene.models.size()) + " model instance(s)";
        return false;
    }
    Motion &motion = scene.models[restore.model].motion;
    std::size_t where = motion.controller_tracks.size();
    for (std::size_t i = 0; i < motion.controller_tracks.size(); i++) {
        if (motion.controller_tracks[i].name == restore.name) {
            where = i;
            break;
        }
    }
    if (!restore.track_present) {
        if (where < motion.controller_tracks.size())
            motion.controller_tracks.erase(motion.controller_tracks.begin() + static_cast<std::ptrdiff_t>(where));
        return true;
    }
    if (where == motion.controller_tracks.size()) {
        ControllerTrack track;
        track.name = restore.name;
        track.keyframes = restore.keys;
        motion.controller_tracks.push_back(track);
        where = motion.controller_tracks.size() - 1;
    }
    ControllerTrack &track = motion.controller_tracks[where];
    track.parent_bone = restore.parent_bone;
    track.rest = restore.rest;
    if (restore.frame < 0)
        return true;
    for (std::size_t i = 0; i < track.keyframes.size(); i++) {
        if (track.keyframes[i].frame != restore.frame)
            continue;
        if (restore.record_present) {
            track.keyframes[i] = restore.record;
        } else {
            track.keyframes.erase(track.keyframes.begin() + static_cast<std::ptrdiff_t>(i));
        }
        return true;
    }
    if (restore.record_present)
        track.keyframes.push_back(restore.record);
    return true;
}

namespace {

const IkTrack *find_ik_track(const Motion &motion, const std::string &bone) {
    for (const IkTrack &track : motion.ik_tracks) {
        if (track.bone_name == bone)
            return &track;
    }
    return nullptr;
}

IkTrack *find_ik_track(Motion &motion, const std::string &bone) {
    for (IkTrack &track : motion.ik_tracks) {
        if (track.bone_name == bone)
            return &track;
    }
    return nullptr;
}

std::vector<std::size_t> ik_keys_at(const IkTrack &track, FrameIndex frame) {
    std::vector<std::size_t> out;
    for (std::size_t i = 0; i < track.keyframes.size(); i++) {
        if (track.keyframes[i].frame == frame)
            out.push_back(i);
    }
    return out;
}

// 帧有序插进去：工程文件按这个顺序写盘，顺序变了「折两次 = 折一次」的字节就不等了。
void insert_ik_key_in_frame_order(IkTrack &track, const IkKeyframe &key) {
    std::size_t at = track.keyframes.size();
    for (std::size_t i = 0; i < track.keyframes.size(); i++) {
        if (track.keyframes[i].frame > key.frame) {
            at = i;
            break;
        }
    }
    track.keyframes.insert(track.keyframes.begin() + static_cast<std::ptrdiff_t>(at), key);
}

}

IkSwitchReading read_ik_switch(const ModelInstance &model, const std::string &bone, FrameIndex frame) {
    IkSwitchReading out;
    out.bone = bone;
    out.frame = frame;
    const BoneIndex index = model.skeleton().find(bone);
    out.bone_found = index >= 0;
    out.is_ik_bone = index >= 0 && model.skeleton().bones[static_cast<std::size_t>(index)].ik.enabled;
    if (const IkTrack *track = find_ik_track(model.motion, bone)) {
        for (const IkKeyframe &key : track->keyframes) {
            if (key.frame == frame) {
                out.has_key = true;
                break;
            }
        }
    }
    if (index >= 0) {
        MotionSampler sampler(model);
        SampledMotion sampled;
        sampler.sample(frame, sampled);
        out.enabled = ik_switch_on(sampled, index);
    }
    return out;
}

BoneIndex ik_bone_driving(const DeformSkeleton &skeleton, const SampledMotion &sampled, BoneIndex bone) {
    return ik_local_owner(skeleton, sampled, bone, 0).ik_bone;
}

IkSwitchConcession ik_switch_concession(FrameIndex frame, bool on_at_frame, bool on_at_restore) {
    IkSwitchConcession out;
    if (!on_at_frame)
        return out;
    out.writes = true;
    out.off_frame = frame;
    out.restore_frame = frame + 1;
    out.restore_enabled = on_at_restore;
    return out;
}

IkSwitchEditOutcome set_ik_switch(InteractionContext &ctx, const std::string &bone, FrameIndex frame, bool enabled) {
    IkSwitchEditOutcome out;
    const std::string op = "set_ik_switch";
    const auto refuse = [&](const std::string &text) {
        out.ok = false;
        out.refused = true;
        out.changed = false;
        out.message = text;
        return out;
    };
    out.frame = frame;

    if (ctx.scene == nullptr) {
        return refuse(op + ": the interactive context carries no scene (ctx.scene == nullptr), so there is nothing to"
                           " write -- refusing instead of exiting 0 on an edit that never happened");
    }
    if (ctx.active_model >= ctx.scene->models.size()) {
        return refuse(op + ": model index " + std::to_string(ctx.active_model) + " is out of range: the scene has " +
                      std::to_string(ctx.scene->models.size()) + " model instance(s)");
    }
    ModelInstance &model = ctx.scene->models[ctx.active_model];
    const BoneIndex index = model.skeleton().find(bone);
    if (index < 0) {
        return refuse(op + ": bone '" + bone + "' is not in model '" + model.name + "' (" +
                      std::to_string(model.skeleton().bones.size()) + " bones: " + bone_name_list(model.skeleton()) +
                      "); refusing instead of writing a switch nothing can reach (VMD tracks are matched by name)");
    }
    if (!model.skeleton().bones[static_cast<std::size_t>(index)].ik.enabled) {
        return refuse(op + ": '" + bone +
                      "' carries no IK in this model, so a switch record for it would say nothing"
                      " -- this writer writes the model's own IK switches only; nothing was written");
    }
    Motion &motion = model.motion;
    if (const std::string outside = refused_frame_text(op, frame); !outside.empty())
        return refuse(outside);

    IkTrack *track = find_ik_track(motion, bone);
    std::vector<std::size_t> at;
    if (track != nullptr)
        at = ik_keys_at(*track, frame);
    if (at.size() >= 2) {
        return refuse(op + ": '" + bone + "' has " + std::to_string(at.size()) + " switch records at frame " +
                      std::to_string(frame) +
                      ". The state at this frame is AMBIGUOUS (the sampler silently picks the later one), so this"
                      " operator refuses instead of picking for you -- nothing was written");
    }

    if (!at.empty()) {
        IkKeyframe &key = track->keyframes[at[0]];
        const IkKeyframe before = key;
        key.enabled = enabled;
        out.had_key = true;
        out.has_key = true;
        out.changed = before.enabled != enabled;
        out.ok = true;
        out.delta.kind = EditDeltaKind::IkSwitch;
        out.delta.ik_switch.model = ctx.active_model;
        out.delta.ik_switch.bone = bone;
        out.delta.ik_switch.frame = frame;
        out.delta.ik_switch.track_created = false;
        out.delta.ik_switch.had_key = true;
        out.delta.ik_switch.has_key = true;
        out.delta.ik_switch.before = before;
        out.delta.ik_switch.after = key;
    } else {
        const bool track_created = track == nullptr;
        if (track == nullptr) {
            motion.ik_tracks.push_back(IkTrack{});
            motion.ik_tracks.back().bone_name = bone;
            track = &motion.ik_tracks.back();
        }
        IkKeyframe key;
        key.frame = frame;
        key.enabled = enabled;
        insert_ik_key_in_frame_order(*track, key);
        out.had_key = false;
        out.has_key = true;
        out.changed = true;
        out.track_created = track_created;
        out.ok = true;
        out.delta.kind = EditDeltaKind::IkSwitch;
        out.delta.ik_switch.model = ctx.active_model;
        out.delta.ik_switch.bone = bone;
        out.delta.ik_switch.frame = frame;
        out.delta.ik_switch.track_created = track_created;
        out.delta.ik_switch.had_key = false;
        out.delta.ik_switch.has_key = true;
        out.delta.ik_switch.before = IkKeyframe{};
        out.delta.ik_switch.after = key;
    }
    out.note = op + ": '" + bone + "' frame " + std::to_string(frame) + " is now " + (enabled ? "ON" : "OFF") +
               " (had_key=" + (out.had_key ? "true" : "false") + " changed=" + (out.changed ? "true" : "false") + ", " +
               std::to_string(motion.ik_tracks.size()) + " IK switch track(s) in this motion)";
    if (out.changed && ctx.journal != nullptr)
        ctx.journal->record(out.delta);
    return out;
}

bool apply_ik_switch_restore(Scene &scene, const IkSwitchRestore &restore, std::string &error) {
    if (restore.model >= scene.models.size()) {
        error = "the IK switch restore names model " + std::to_string(restore.model) + " but the scene holds " +
                std::to_string(scene.models.size()) + " model instance(s)";
        return false;
    }
    if (restore.record_present && restore.record.frame != restore.frame) {
        error = "the IK switch restore contradicts itself: record_present=true but the record's own frame is " +
                std::to_string(restore.record.frame) + " while this restore targets frame " +
                std::to_string(restore.frame) + " -- refusing instead of guessing which of the two is meant";
        return false;
    }
    Motion &motion = scene.models[restore.model].motion;
    if (restore.record_present) {
        IkTrack *track = find_ik_track(motion, restore.bone);
        if (track == nullptr) {
            motion.ik_tracks.push_back(IkTrack{});
            motion.ik_tracks.back().bone_name = restore.bone;
            track = &motion.ik_tracks.back();
        }
        for (IkKeyframe &key : track->keyframes) {
            if (key.frame == restore.frame) {
                key = restore.record;
                return true;
            }
        }
        insert_ik_key_in_frame_order(*track, restore.record);
        return true;
    }
    IkTrack *track = find_ik_track(motion, restore.bone);
    if (track == nullptr)
        return true;
    for (std::size_t i = 0; i < track->keyframes.size(); i++) {
        if (track->keyframes[i].frame != restore.frame)
            continue;
        track->keyframes.erase(track->keyframes.begin() + static_cast<std::ptrdiff_t>(i));
        break;
    }
    if (!restore.drop_track_if_empty || !track->keyframes.empty())
        return true;
    for (std::size_t i = 0; i < motion.ik_tracks.size(); i++) {
        if (&motion.ik_tracks[i] != track)
            continue;
        motion.ik_tracks.erase(motion.ik_tracks.begin() + static_cast<std::ptrdiff_t>(i));
        break;
    }
    return true;
}

}
