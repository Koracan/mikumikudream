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
//
//   Inside the set there are three kinds of bone and the answer names all three: the bones the candidates turn, the
//   bones a rigid body of this asset drives (they are carried with the turned bone above them, and no candidate may
//   write them), and the bones that follow their own parent. A driven bone the call also turns belongs to the first kind:
//   the caller asked for that turn, so it is laid on rather than carried.
class TrialReach {
  public:
    //   Close the set over the descendants of the bones the call turns, and order it so that a bone always follows its
    //   own parent. turned and driven are one row per bone each: a bone some candidate names, and a bone the world drives.
    void open(const DeformSkeleton &skeleton, const std::vector<std::uint8_t> &turned,
              const std::vector<std::uint8_t> &driven);
    bool holds(std::size_t bone) const { return bone < held_.size() && held_[bone] != 0; }
    bool carried(std::size_t bone) const { return bone < carried_.size() && carried_[bone] != 0; }
    //   The turned bone a bone of the set hangs under: the root of the subtree the walk opened for it, which is where the
    //   increment a carried bone moves by is read.
    std::size_t root_of(std::size_t bone) const { return bone < root_of_.size() ? root_of_[bone] : 0; }
    std::size_t count() const { return count_; }
    std::size_t turned_count() const { return turned_count_; }
    std::size_t carried_count() const { return carried_count_; }
    const std::vector<std::size_t> &parent_first() const { return parent_first_; }

  private:
    std::vector<std::uint8_t> held_;
    std::vector<std::uint8_t> carried_;
    std::vector<std::size_t> root_of_;
    std::vector<std::size_t> parent_first_;
    std::size_t count_ = 0;
    std::size_t turned_count_ = 0;
    std::size_t carried_count_ = 0;
};

//   The pose one candidate turns the frame's pose into: the frame's own world matrices, with the subtrees the candidate's
//   turns reach laid out again from their parents. Only the bones written since the previous candidate are ever written,
//   so an empty candidate costs nothing and leaves the frame's pose standing bit for bit.
//
//   A bone keeps its own local matrix out of the frame's pose unless a turn rewrites it, and a world matrix is its
//   parent's world times that local: that is the whole of the pass, because a bone whose local and parent did not move is
//   at the world the frame already gave it.
//
//   A bone the world drives is the exception: the pose it stands at is the export preview's own answer and not a local a
//   parent multiplies, so it is carried - its frame world moved by the increment of the turned bone above it, which is
//   the same rigid travel the write-back itself applies to a bone whose pose was derived again at one frame.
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
    Mat4 carried_world_of(std::size_t bone) const;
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
    //   One row per bone: whether this candidate's turns name it, kept beside the list of the ones that do so a candidate
    //   costs the bones it turns and not a search of the turns for every bone it lays out.
    std::vector<std::uint8_t> asked_;
    std::vector<std::size_t> asked_list_;
    std::size_t written_ = 0;
};

}
