#pragma once

#include "core/math.h"
#include "core/model_asset.h"
#include "eval/skeleton_evaluator.h"

#include <cstddef>
#include <cstdint>
#include <vector>

namespace mmdm {

//   One turn a candidate asks for, resolved against a skeleton: the bone it names and the rotation it asks for, already
//   the axis-angle of the two numbers the caller spelled. The rotation is laid onto the bone's own by a multiplication on
//   the left, which is the parent-space increment a bone key is written in - so a turn's angle and a key's angle are the
//   same number and no reader has to convert between them.
struct TrialTurn {
    std::size_t bone = 0;
    Quat delta;
};

//   The bones one call reaches: every bone a turn of any of its candidates names, and every bone below each of them.
//   A bone outside this set is at the value the export preview simulated and no candidate of the call writes it, which is
//   what lets one skin and one geometry index serve the whole call.
class TrialReach {
  public:
    //   Close the set over the descendants of the bones the call turns, and order it so that a bone always follows its
    //   own parent. The turned cell is one row per bone, non-zero for a bone some candidate names.
    void open(const DeformSkeleton &skeleton, const std::vector<std::uint8_t> &turned);
    bool holds(std::size_t bone) const { return bone < held_.size() && held_[bone] != 0; }
    std::size_t count() const { return count_; }
    const std::vector<std::size_t> &parent_first() const { return parent_first_; }

  private:
    std::vector<std::uint8_t> held_;
    std::vector<std::size_t> parent_first_;
    std::size_t count_ = 0;
};

//   The pose one candidate turns the frame's pose into: the frame's own world matrices, with the subtrees the candidate's
//   turns reach laid out again from their parents. Only the bones written since the previous candidate are ever written,
//   so an empty candidate costs nothing and leaves the frame's pose standing bit for bit.
//
//   A bone keeps its own local matrix out of the frame's pose unless a turn rewrites it, and a world matrix is its
//   parent's world times that local: that is the whole of the pass, because a bone whose local and parent did not move is
//   at the world the frame already gave it.
class TrialTurnedPose {
  public:
    //   hangs is one row per bone, non-zero for a bone whose parent is a bone of another model at this frame.
    void open(const std::vector<BonePose> &frame, const DeformSkeleton &skeleton, const TrialReach &reach,
              const std::vector<std::uint8_t> &hangs);
    //   Turn this candidate's bones and lay out every subtree they reach. The previous candidate's writes are undone here,
    //   so what this leaves is the frame's pose with this candidate's turns on it and nothing of any earlier one.
    void apply(const std::vector<TrialTurn> &turns);
    const std::vector<Mat4> &worlds() const { return worlds_; }
    //   The bones this candidate reached: the ones its turns named and the ones below each of them.
    const std::vector<std::size_t> &reached_bones() const { return reached_list_; }
    std::size_t bones_written() const { return written_; }

  private:
    Mat4 parent_world_of(std::size_t bone) const;
    void forget_the_last_candidate();
    void reach_the_subtree_of(std::size_t bone);
    void turn(std::size_t bone, const Quat &delta);

    const std::vector<BonePose> *frame_ = nullptr;
    const DeformSkeleton *skeleton_ = nullptr;
    const TrialReach *reach_ = nullptr;
    std::vector<std::vector<std::size_t>> children_;
    std::vector<std::uint8_t> hangs_;
    //   One row per bone: this candidate's world, its local, and the rotation its turns have come to so far.
    std::vector<Mat4> worlds_;
    std::vector<Mat4> locals_;
    std::vector<Quat> rotations_;
    std::vector<std::uint8_t> reached_;
    std::vector<std::size_t> reached_list_;
    std::size_t written_ = 0;
};

}
