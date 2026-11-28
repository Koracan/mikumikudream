#include "eval/trial_pose.h"

namespace mmdm {

namespace {

//   Every bone below one bone, the bone itself included, in the order a parent comes before its children.
void walk_the_subtree(std::size_t bone, const std::vector<std::vector<std::size_t>> &children,
                      std::vector<std::size_t> *out) {
    out->push_back(bone);
    for (const std::size_t child : children[bone])
        walk_the_subtree(child, children, out);
}

//   One row per bone, the bones it is the parent of. A skeleton is asked this again only when it is a different one.
std::vector<std::vector<std::size_t>> children_of(const DeformSkeleton &skeleton) {
    std::vector<std::vector<std::size_t>> children(skeleton.bones.size());
    for (std::size_t bone = 0; bone < skeleton.bones.size(); bone++) {
        const BoneIndex parent = skeleton.bones[bone].parent;
        if (parent >= 0 && static_cast<std::size_t>(parent) < skeleton.bones.size())
            children[static_cast<std::size_t>(parent)].push_back(bone);
    }
    return children;
}

}

void TrialReach::open(const DeformSkeleton &skeleton, const std::vector<std::uint8_t> &turned,
                      const std::vector<std::uint8_t> &driven) {
    held_.assign(skeleton.bones.size(), 0);
    carried_.assign(skeleton.bones.size(), 0);
    root_of_.assign(skeleton.bones.size(), 0);
    parent_first_.clear();
    count_ = 0;
    turned_count_ = 0;
    carried_count_ = 0;
    for (std::size_t bone = 0; bone < skeleton.bones.size(); bone++)
        turned_count_ += bone < turned.size() && turned[bone] != 0 ? 1 : 0;
    const std::vector<std::vector<std::size_t>> children = children_of(skeleton);
    std::vector<std::size_t> subtree;
    for (std::size_t bone = 0; bone < skeleton.bones.size(); bone++) {
        //   A bone an earlier turn already reached is inside that turn's subtree, and that subtree is in already: only a
        //   turned bone the walk has not covered opens one, so every bone of the set is laid out once.
        if (bone >= turned.size() || turned[bone] == 0 || held_[bone] != 0)
            continue;
        subtree.clear();
        walk_the_subtree(bone, children, &subtree);
        for (const std::size_t one : subtree) {
            if (held_[one] != 0)
                continue;
            held_[one] = 1;
            root_of_[one] = bone;
            //   A driven bone below a turned bone is carried, unless a candidate turns it too: then the caller's own turn
            //   is the answer for it and carrying it as well would apply that rotation twice.
            if (one < driven.size() && driven[one] != 0 && (one >= turned.size() || turned[one] == 0)) {
                carried_[one] = 1;
                carried_count_ += 1;
            }
            parent_first_.push_back(one);
            count_ += 1;
        }
    }
}

void TrialTurnedPose::open(const std::vector<BonePose> &frame, const DeformSkeleton &skeleton, const TrialReach &reach,
                           const std::vector<std::uint8_t> &hangs) {
    frame_ = &frame;
    skeleton_ = &skeleton;
    reach_ = &reach;
    hangs_ = hangs;
    children_ = children_of(skeleton);
    worlds_.resize(frame.size());
    locals_.resize(frame.size());
    rotations_.resize(frame.size());
    reached_.assign(frame.size(), 0);
    reached_list_.clear();
    asked_.assign(frame.size(), 0);
    asked_list_.clear();
    for (std::size_t bone = 0; bone < frame.size(); bone++) {
        worlds_[bone] = frame[bone].world;
        locals_[bone] = frame[bone].local;
        rotations_[bone] = frame[bone].rotate;
    }
    written_ = 0;
}

void TrialTurnedPose::forget_the_last_candidate() {
    for (const std::size_t bone : reached_list_) {
        worlds_[bone] = (*frame_)[bone].world;
        locals_[bone] = (*frame_)[bone].local;
        rotations_[bone] = (*frame_)[bone].rotate;
        reached_[bone] = 0;
    }
    for (const std::size_t bone : asked_list_)
        asked_[bone] = 0;
    reached_list_.clear();
    asked_list_.clear();
    written_ = 0;
}

void TrialTurnedPose::reach_the_subtree_of(std::size_t bone) {
    std::vector<std::size_t> subtree;
    walk_the_subtree(bone, children_, &subtree);
    for (const std::size_t one : subtree) {
        if (reached_[one] != 0)
            continue;
        reached_[one] = 1;
        reached_list_.push_back(one);
    }
}

//   The world the frame's pose lays this bone's local on: its parent's, or the identity for a bone that stands on its own.
//   A bone hangs on a bone of another model when that other bone is its parent, and no candidate of a call moves another
//   model: the world it was laid on is the one this frame already gave it, so the frame's own world and local together
//   say what it is, and turning such a bone needs no second answer from the model it hangs on.
Mat4 TrialTurnedPose::parent_world_of(std::size_t bone) const {
    const BoneIndex parent = skeleton_->bones[bone].parent;
    if (parent >= 0 && static_cast<std::size_t>(parent) < worlds_.size())
        return worlds_[static_cast<std::size_t>(parent)];
    if (bone < hangs_.size() && hangs_[bone] != 0)
        return mat4_mul((*frame_)[bone].world, mat4_inverse_rigid((*frame_)[bone].local));
    return Mat4{};
}

void TrialTurnedPose::turn(std::size_t bone, const Quat &delta) {
    rotations_[bone] = quat_normalize(quat_mul(delta, rotations_[bone]));
    locals_[bone] = mat4_from_trs((*frame_)[bone].translate, rotations_[bone]);
    if (asked_[bone] == 0) {
        asked_[bone] = 1;
        asked_list_.push_back(bone);
    }
}

//   The world a carried bone stands at: the world the frame's own pose gave it, moved by the rigid increment of the
//   turned bone it hangs under. That increment is read off this frame and off nothing else, because the pose the physics
//   wrote is the only answer there is for where the body was - the asset says where the body hangs, not where it stands.
Mat4 TrialTurnedPose::carried_world_of(std::size_t bone) const {
    const std::size_t root = reach_->root_of(bone);
    const Mat4 carry = mat4_mul(worlds_[root], mat4_inverse_rigid((*frame_)[root].world));
    return mat4_mul(carry, (*frame_)[bone].world);
}

void TrialTurnedPose::apply(const std::vector<TrialTurn> &turns) {
    forget_the_last_candidate();
    for (const TrialTurn &asked : turns) {
        if (asked.bone >= worlds_.size())
            continue;
        turn(asked.bone, asked.delta);
        reach_the_subtree_of(asked.bone);
    }
    for (const std::size_t bone : reach_->parent_first()) {
        if (reached_[bone] == 0)
            continue;
        worlds_[bone] = reach_->carried(bone) && asked_[bone] == 0 ? carried_world_of(bone)
                                                                   : mat4_mul(parent_world_of(bone), locals_[bone]);
        written_ += 1;
    }
}

}
