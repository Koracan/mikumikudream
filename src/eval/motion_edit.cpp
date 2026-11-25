#include "eval/motion_edit.h"

#include "core/value_doors.h"
#include "eval/vmd_draft.h"

#include "eval/ik_pose.h"
#include "core/math.h"
#include "eval/motion_sampler.h"

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdio>
#include <string>
#include <vector>

namespace mmdm {
namespace {

struct IkLocalOwner {
    BoneIndex ik_bone = -1;
    BoneIndex joint = -1;
    std::vector<BoneIndex> append_path;
};

bool names_it_as_a_joint(const BoneIk &ik, BoneIndex bone) {
    for (const IkJointLimit &limit : ik.joint_limits) {
        if (limit.bone == bone)
            return true;
    }
    return false;
}

//   The IK bones a question about one bone consults, and whether each of them is switched on at the frame that question
//   is about. The walk below is the same walk either way; only where the candidates come from and how a switch is read
//   differ, and that difference is these two policies.
struct EveryIkOfTheModel {
    const DeformSkeleton &skeleton;
    const SampledIk &switches;

    template <class Asked> void for_each_candidate(BoneIndex bone, Asked &&asked) const {
        for (std::size_t i = 0; i < skeleton.bones.size(); i++) {
            const BoneIk &ik = skeleton.bones[i].ik;
            if (!ik.enabled)
                continue;
            if (!ik_switch_on(switches, static_cast<BoneIndex>(i)))
                continue;
            if (!names_it_as_a_joint(ik, bone))
                continue;
            if (asked(static_cast<BoneIndex>(i)))
                return;
        }
    }
};

struct TheIkLinksOfTheModel {
    const DeformSkeleton &skeleton;
    const MotionValue &motion;
    FrameIndex frame;

    template <class Asked> void for_each_candidate(BoneIndex bone, Asked &&asked) const {
        const std::span<const BoneIndex> links = skeleton.ik_links.of(bone);
        if (links.empty())
            return;
        for (const BoneIndex ik : links) {
            if (!on(ik))
                continue;
            if (asked(ik))
                return;
        }
    }
    //   The switch this frame holds for that IK bone: a motion that never wrote the switch means on.
    bool on(BoneIndex ik) const {
        const IkTrackValue *track = ik_track_named(motion, skeleton.bones[static_cast<std::size_t>(ik)].name);
        return track == nullptr || ik_switch_at(*track, frame);
    }
};

template <class Links> IkLocalOwner joint_of_enabled_ik(Links &links, BoneIndex bone) {
    IkLocalOwner out;
    links.for_each_candidate(bone, [&out, bone](BoneIndex ik) {
        out.ik_bone = ik;
        out.joint = bone;
        return true;
    });
    return out;
}

bool has_append_transform(const DeformSkeleton &skeleton, BoneIndex bone) {
    if (bone < 0 || static_cast<std::size_t>(bone) >= skeleton.bones.size())
        return false;
    const BoneAppend &ap = skeleton.bones[static_cast<std::size_t>(bone)].append;
    return (ap.translation || ap.orientation) && !ap.external && ap.parent >= 0 &&
           static_cast<std::size_t>(ap.parent) < skeleton.bones.size();
}

template <class Links>
IkLocalOwner ik_local_owner(const DeformSkeleton &skeleton, Links &links, BoneIndex bone, std::size_t depth) {
    IkLocalOwner own = joint_of_enabled_ik(links, bone);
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
    IkLocalOwner source = joint_of_enabled_ik(links, parent);
    if (source.ik_bone < 0 && !ap.local && has_append_transform(skeleton, parent)) {
        source = ik_local_owner(skeleton, links, parent, depth + 1);
    }
    if (source.ik_bone < 0)
        return own;
    IkLocalOwner out = source;
    out.append_path.insert(out.append_path.begin(), parent);
    return out;
}

}

bool rotation_is_degenerate(const Vec4 &q) {
    const double norm = std::sqrt(static_cast<double>(q.x) * q.x + static_cast<double>(q.y) * q.y +
                                  static_cast<double>(q.z) * q.z + static_cast<double>(q.w) * q.w);
    return norm < kRotationDegenerateNorm;
}

namespace {

bool a_bone_key_at_frame(const MotionValue &motion, const std::string &bone, FrameIndex frame) {
    const BoneTrackValue *track = bone_track_named(motion, bone);
    return track != nullptr && track->keyframes.count_at(frame) != 0;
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

ControllerPlace locate_controller(const DeformSkeleton &skeleton, const PlannedControllers &planned,
                                  const std::string &name) {
    ControllerPlace place;
    const BoneIndex bone = skeleton.find(name);
    if (bone >= 0) {
        place.kind = ControllerKind::Bone;
        place.bone = bone;
        return place;
    }
    if (named_controller(planned, name) != nullptr)
        place.kind = ControllerKind::Controller;
    return place;
}

ControllerReading read_controller_value(const ModelAsset &asset, const MotionValue &motion,
                                        const PlannedControllers &planned, const std::string &name, FrameIndex frame,
                                        const MotionSampler *sampler) {
    ControllerReading out;
    out.place = locate_controller(asset.skeleton, planned, name);
    if (out.place.kind == ControllerKind::Missing)
        return out;

    if (out.place.kind == ControllerKind::Bone) {
        //   骨型的值是那根骨这一帧的采样值：读的是求值器读的同一份（曲线与 slerp 不另写一遍）。
        SampledBoneMotion value;
        if (sampler != nullptr) {
            value = sampler->bone_at(frame, out.place.bone);
        } else {
            MotionSampler own(asset, motion);
            value = own.bone_at(frame, out.place.bone);
        }
        out.has_key = a_bone_key_at_frame(motion, name, frame);
        if (value.has_keys) {
            out.value = value.translate;
            out.rotation = Vec4{value.rotate.x, value.rotate.y, value.rotate.z, value.rotate.w};
        }
        out.shadowed = find_controller_track(motion, name) != nullptr;
        return out;
    }

    //   非骨控制器的住处是计划：捕获骨与捕获位置由骨架说出来，动作里那条轨道只带"写过之后的偏移"。
    //   The curves a draft key gives go to the sample the way they go to a bone's: the caller's sampler is the same
    //   cell both halves ask, and a caller with none reads the motion's own curves.
    const PlannedController &planned_one = *named_controller(planned, name);
    const ControllerTrackValue *track = find_controller_track(motion, name);
    SampledController value;
    sample_controller_track(motion, name, frame, &value, sampler != nullptr ? sampler->curves_of(name) : nullptr);
    out.has_key = track != nullptr && track->keyframes.count_at(frame) != 0;
    out.value = value.offset;
    out.rotation = value.rotation;
    out.parent_bone = planned_one.capture_bone;
    out.rest = planned_one.rest;
    return out;
}

MotionValue motion_with_controller_restore(const MotionValue &old, const ControllerKeyRestore &restore, bool *ok,
                                           std::string &error) {
    if (ok != nullptr)
        *ok = true;
    MotionValue motion = old;
    if (!restore.track_present) {
        motion = motion.without_controller_track(restore.name);
        return motion;
    }
    const ControllerTrackValue *held = controller_track_named(motion, restore.name);
    ControllerTrackValue track = held != nullptr ? *held : ControllerTrackValue{};
    track.name = restore.name;
    if (held == nullptr)
        track.keyframes = PersistentKeyMap<BoneKeyframe>::from_a_sequence(restore.keys, frame_key_order<BoneKeyframe>);
    if (restore.frame >= 0) {
        std::size_t removed = 0;
        track.keyframes = restore.record_present ? track.keyframes.set(restore.record)
                                                 : track.keyframes.erase(restore.frame, &removed);
    }
    motion = motion.with_controller_track(track);
    return motion;
}

namespace {}

IkSwitchReading read_ik_switch(const ModelAsset &asset, const MotionValue &motion, const std::string &bone,
                               FrameIndex frame) {
    IkSwitchReading out;
    out.bone = bone;
    out.frame = frame;
    const BoneIndex index = asset.skeleton.find(bone);
    out.bone_found = index >= 0;
    out.is_ik_bone = index >= 0 && asset.skeleton.bones[static_cast<std::size_t>(index)].ik.enabled;
    if (const IkTrackValue *track = ik_track_named(motion, bone))
        out.has_key = track->keyframes.count_at(frame) != 0;
    if (index >= 0) {
        SampledIk switches;
        ik_switches_at(asset, motion, frame, switches);
        out.enabled = ik_switch_on(switches, index);
    }
    return out;
}

BoneIndex ik_bone_driving(const DeformSkeleton &skeleton, const SampledIk &switches, BoneIndex bone) {
    EveryIkOfTheModel links{skeleton, switches};
    return ik_local_owner(skeleton, links, bone, 0).ik_bone;
}

BoneIndex ik_bone_driving_at(const ModelAsset &asset, const MotionValue &motion, FrameIndex frame, BoneIndex bone) {
    if (!asset.skeleton.ik_links.built()) {
        SampledIk switches;
        ik_switches_at(asset, motion, frame, switches);
        return ik_bone_driving(asset.skeleton, switches, bone);
    }
    TheIkLinksOfTheModel links{asset.skeleton, motion, frame};
    return ik_local_owner(asset.skeleton, links, bone, 0).ik_bone;
}

}
