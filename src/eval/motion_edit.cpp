#include "eval/motion_edit.h"
#include "core/edit_data_write.h"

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

template <class IkOn> IkLocalOwner joint_of_enabled_ik(const DeformSkeleton &skeleton, IkOn &ik_on, BoneIndex bone) {
    IkLocalOwner out;
    if (bone < 0 || static_cast<std::size_t>(bone) >= skeleton.bones.size())
        return out;
    for (std::size_t i = 0; i < skeleton.bones.size(); i++) {
        const BoneIk &ik = skeleton.bones[i].ik;
        if (!ik.enabled)
            continue;
        if (!ik_on(static_cast<BoneIndex>(i)))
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

template <class IkOn>
IkLocalOwner ik_local_owner(const DeformSkeleton &skeleton, IkOn &ik_on, BoneIndex bone, std::size_t depth) {
    IkLocalOwner own = joint_of_enabled_ik(skeleton, ik_on, bone);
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
    IkLocalOwner source = joint_of_enabled_ik(skeleton, ik_on, parent);
    if (source.ik_bone < 0 && !ap.local && has_append_transform(skeleton, parent)) {
        source = ik_local_owner(skeleton, ik_on, parent, depth + 1);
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

namespace {

bool a_bone_key_at_frame(const MotionValue &motion, const std::string &bone, FrameIndex frame) {
    const BoneTrackValue *track = the_bone_track_named(motion, bone);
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

ControllerPlace locate_controller(const DeformSkeleton &skeleton, const MotionValue &motion, const std::string &name) {
    ControllerPlace place;
    const BoneIndex bone = skeleton.find(name);
    if (bone >= 0) {
        place.kind = ControllerKind::Bone;
        place.bone = bone;
        return place;
    }
    const PersistentVector<ControllerTrackValue> &tracks = motion.controller_tracks();
    for (std::size_t i = 0; i < tracks.size(); i++) {
        if (tracks.at(i).name == name) {
            place.kind = ControllerKind::Controller;
            place.track = static_cast<int>(i);
            return place;
        }
    }
    return place;
}

ControllerReading read_controller_value(const ModelAsset &asset, const MotionValue &motion, const std::string &name,
                                        FrameIndex frame, const MotionSampler *sampler) {
    ControllerReading out;
    out.place = locate_controller(asset.skeleton, motion, name);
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

    const ControllerTrackValue &track = motion.controller_tracks().at(static_cast<std::size_t>(out.place.track));
    SampledController value;
    sample_controller_track(motion, name, frame, &value);
    out.has_key = track.keyframes.count_at(frame) != 0;
    out.value = value.offset;
    out.rotation = value.rotation;
    out.parent_bone = track.parent_bone;
    out.rest = track.rest;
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

ControllerTrackCreate add_controller_track(const MotionValue &motion, const std::string &name,
                                           const std::string &parent_bone, const Vec3 &rest) {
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
    ControllerTrackValue track;
    track.name = name;
    track.parent_bone = parent_bone;
    track.rest = rest;
    out.motion = the_motion_with_that_controller_track(motion, track);
    out.ok = true;
    out.created = true;
    out.message = "add_controller_track: created the controller '" + name + "' (parent bone '" +
                  (parent_bone.empty() ? std::string("(the world)") : parent_bone) + "', captured position " +
                  std::to_string(static_cast<double>(rest.x)) + "," + std::to_string(static_cast<double>(rest.y)) +
                  "," + std::to_string(static_cast<double>(rest.z)) + "'); it carries no key yet";
    return out;
}

MotionValue the_motion_with_the_controller_restore(const MotionValue &old, const ControllerKeyRestore &restore,
                                                   bool *ok, std::string &error) {
    if (ok != nullptr)
        *ok = true;
    MotionValue motion = old;
    if (!restore.track_present) {
        motion = the_motion_without_the_controller_track_named(motion, restore.name);
        return motion;
    }
    const ControllerTrackValue *held = the_controller_track_named(motion, restore.name);
    ControllerTrackValue track = held != nullptr ? *held : ControllerTrackValue{};
    track.name = restore.name;
    track.parent_bone = restore.parent_bone;
    track.rest = restore.rest;
    if (held == nullptr)
        track.keyframes = PersistentKeyMap<ControllerKeyframe>::from_a_sequence(
            restore.keys, the_frame_key_order<ControllerKeyframe>);
    if (restore.frame >= 0) {
        std::size_t removed = 0;
        track.keyframes = restore.record_present ? track.keyframes.set(restore.frame, restore.record)
                                                 : track.keyframes.erase(restore.frame, &removed);
    }
    motion = the_motion_with_that_controller_track(motion, track);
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
    if (const IkTrackValue *track = the_ik_track_named(motion, bone))
        out.has_key = track->keyframes.count_at(frame) != 0;
    if (index >= 0) {
        MotionSampler sampler(asset, motion);
        out.enabled = sampler.ik_switch_at(frame, index);
    }
    return out;
}

BoneIndex ik_bone_driving(const DeformSkeleton &skeleton, const SampledMotion &sampled, BoneIndex bone) {
    const auto ik_on = [&sampled](BoneIndex index) { return ik_switch_on(sampled, index); };
    return ik_local_owner(skeleton, ik_on, bone, 0).ik_bone;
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

MotionValue the_motion_with_the_ik_switch_restore(const MotionValue &old, const IkSwitchRestore &restore, bool *ok,
                                                  std::string &error) {
    if (ok != nullptr)
        *ok = true;
    if (restore.record_present && restore.record.frame != restore.frame) {
        if (ok != nullptr)
            *ok = false;
        error = "the IK switch restore contradicts itself: record_present=true but the record's own frame is " +
                std::to_string(restore.record.frame) + " while this restore targets frame " +
                std::to_string(restore.frame) + " -- refusing instead of guessing which of the two is meant";
        return old;
    }
    MotionValue motion = old;
    const IkTrackValue *track = the_ik_track_named(motion, restore.bone);
    if (track == nullptr && !restore.record_present)
        return motion;
    std::size_t removed = 0;
    motion = the_motion_with_an_ik_key(motion, restore.bone, restore.frame, restore.record, restore.record_present,
                                       &removed);
    if (restore.record_present || !restore.drop_track_if_empty)
        return motion;
    track = the_ik_track_named(motion, restore.bone);
    if (track != nullptr && track->keyframes.empty())
        motion = the_motion_without_the_ik_track_named(motion, restore.bone);
    return motion;
}

}
