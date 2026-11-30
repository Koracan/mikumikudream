#pragma once

#include "core/model_asset.h"
#include "eval/crossings_frame.h"
#include "eval/crossings_kernel.h"
#include "eval/motion_sampler.h"
#include "eval/skeleton_evaluator.h"
#include "eval/world_walk.h"
#include "operators/operator.h"
#include "operators/pose_table.h"
#include "session/edit_data.h"
#include "session/view.h"

#include <cstddef>
#include <cstdint>
#include <span>
#include <string>
#include <vector>

namespace mmdm {
namespace operators {

//   One turn a candidate asks for, resolved against this model's skeleton: the bone it names and the rotation a key on it
//   carries. The rotation is the bone's own local rotation, laid as it stands and not as a turn on top of what the frame
//   already reads, so the quaternion a caller is about to write is the quaternion this call answers.
struct CrossingsTurn {
    BoneIndex bone = -1;
    Quat rotation;
};

//   The turns of one candidate, and why there are none when one of them cannot be read: a bone this model's skeleton
//   does not carry, or four numbers that are no quaternion. A turn that asks for the rotation this frame already reads
//   is not a turn here, so a candidate asking for the pose the frame stands on is the frame as it stands.
struct CrossingsCandidate {
    std::vector<CrossingsTurn> turns;
    std::string refusal;
};

//   The relations that turn one bone's numbers into another's, and the three reverse dependencies a turn cannot
//   reproduce: an enabled IK block's link and its target, a bone a frame's physics wrote back, and a bone another model
//   holds. A bone in none of them is a function of its own settled numbers and of the turn above it.
struct CrossingsDependency {
    bool append = false;
    bool ik_link = false;
    bool ik_target = false;
    bool physics = false;
    bool hangs = false;
};

//   The same relations for one frame: a chain this frame's own switch turns off does not drive its links, so neither
//   they nor its target are slow here, and a key written on a link holds.
std::vector<CrossingsDependency> the_dependencies_of(const DeformSkeleton &skeleton,
                                                     std::span<const WorldWrittenRow> written_back, std::size_t model,
                                                     std::span<const int> hanging_of_bone, const SampledIk &switches);

//   One candidate's turns composed onto one frame: the world matrices, the bones the turns reach, and the count of the
//   ones this layer cannot reproduce. A bone is slow when it is an IK link, an IK target, physics-written, held by
//   another model - when it appends, directly or through the hierarchy, a bone of those - and every bone that appends a
//   slow bone is slow too, because its append reads that bone.
struct CrossingsComposition {
    std::vector<Mat4> world;
    std::vector<char> affected;
    std::vector<char> slow;
    std::uint32_t affected_bones = 0;
    std::uint32_t slow_bones = 0;
    std::uint32_t append_bones = 0;
    std::uint32_t ik_bones = 0;
    std::uint32_t physics_bones = 0;
    std::uint32_t plain_bones = 0;
    std::uint32_t append_source_uncomposed = 0;
    bool fast_path = false;
};

//   The frame's settled world matrices with the turned bones' subtrees recomposed locally: no evaluation door, no
//   motion sampling, no IK solve. The append rotation and the append translation are reproduced with the evaluator's own
//   formulas from the settled parent numbers.
void compose_the_turns(const ModelAsset &asset, const CrossingsPose &settled,
                       const std::vector<CrossingsDependency> &deps, const std::vector<CrossingsTurn> &turns,
                       CrossingsComposition *out);

//   The pose side of one call about candidates: the frame's settled pose read once, then one candidate's pose at a
//   time, composed when the composition can reproduce it and taken through the evaluation door when it cannot.
class TheCandidatesOfOneFrame {
  public:
    TheCandidatesOfOneFrame(const EditData &edit, const session::View &view, FrameIndex frame, std::size_t model,
                            const ModelAsset &asset, const PoseTableRow *row);

    //   The frame's own pose, taken from the one settled read this call makes of that frame, and the dependencies read
    //   off this skeleton and this frame's write-back: a property of the call rather than of a candidate.
    bool settle(const std::vector<ModelEvaluation> &settled_poses, std::string *refusal);
    const CrossingsPose &settled() const { return settled_; }

    //   One candidate's pose, in centimetres of world matrix per bone. False means the pose this frame answers does not
    //   line up with the skeleton of the asset and refusal says so; nothing is posed then.
    bool pose_of(const CrossingsGeometry &geometry, const std::vector<CrossingsTurn> &turns, CrossingsPose *out,
                 std::string *refusal);

    //   One candidate's turns, resolved against this skeleton and this frame: a bone the skeleton does not carry or a
    //   quaternion of no length refuses the call, and a turn that reads what the frame already reads is dropped.
    CrossingsCandidate turns_of(const PoseGroups &candidates, std::size_t group) const;

    //   What each bone of this skeleton cannot be keyed for at this frame, in the order the skeleton lists them.
    const std::vector<CrossingsDependency> &dependencies() const { return deps_; }

  private:
    bool pose_through_the_door(const std::vector<CrossingsTurn> &turns, CrossingsPose *out, std::string *refusal);
    std::string the_pose_is_not_this_skeleton(std::size_t bones_answered) const;

    const EditData *edit_ = nullptr;
    const session::View *view_ = nullptr;
    FrameIndex frame_ = 0;
    std::size_t model_ = 0;
    const ModelAsset *asset_ = nullptr;
    const PoseTableRow *row_ = nullptr;

    CrossingsPose settled_;
    std::vector<CrossingsDependency> deps_;
    CrossingsComposition composition_;
};

//   One candidate's rigid motion of every bone against the settled frame, read off the two poses.
void prepare_candidate(const CrossingsFixture &fixture, const CrossingsPose &settled, const CrossingsPose &candidate,
                       CrossingsDelta *out);

//   One bone-pair record of the answer: the two bones and the reading of the direction a to b.
struct CrossingsPairRecord {
    std::uint32_t a = 0;
    std::uint32_t b = 0;
    CrossingsReading reading;
    CrossingsReading before;
};

//   One part pair of one candidate: the part its points stand in, the part its surface stands in, and the two readings
//   summed over every direction that landed in it. Each side is one grouping's fact: the points are vertices, so their
//   part is the material's, and the surface is triangles, so its part is the bone's display frame's.
struct CrossingsPartPair {
    std::uint32_t point = 0;
    std::uint32_t surface = 0;
    CrossingsReading now;
    CrossingsReading before;
};

//   One candidate's answer: the bone pairs it touched, each with the reading it now has and the reading this frame had
//   for it, so both the sums and the signed difference against the frame are this pair or that one, added up.
struct CrossingsCandidateReading {
    std::vector<CrossingsPairRecord> pairs;
    std::vector<CrossingsPartPair> parts;
    std::uint32_t pairs_touched = 0;
    std::uint32_t touched_hits = 0;
    float touched_deepest = 0.0f;
    long long delta_hits = 0;
    float delta_depth = 0.0f;
};

void measure_candidate(CrossingsFixture &fixture, const CrossingsGeometry &geometry, const CrossingsDelta &candidate,
                       float reach, float min_depth, CrossingsCandidateReading *out);

//   This frame's own part pairs, summed direction by direction the way a candidate's are. Asking for them is what walks
//   every pair the frame found within the reach.
std::vector<CrossingsPartPair> the_frames_parts(CrossingsFixture &fixture, const CrossingsGeometry &geometry);

//   What a candidate pose costs the frame it moves, read two ways: how the joints turned - the angle the one that turned
//   most went through, the mean over the bones that turned at all (a caller adds them up by multiplying with the count),
//   how many those were and which turned most - and how far the pose carried the body - the farthest a bone's own
//   position travelled, the mean over the bones that travelled, how many those were and which one went farthest. The two
//   read apart: a leaf bone turned in place moves no position at all, while a chain turned at its root and a chain turned
//   half at the root and half back one joint down carry the body very differently over the same set of angles. A bone
//   that moved by less than the pipeline's own noise neither turned nor travelled, so a candidate of no turns costs
//   nothing and names no bone.
struct CrossingsPoseCost {
    float max_degrees = 0.0f;
    float mean_degrees = 0.0f;
    std::uint32_t turned_bones = 0;
    BoneIndex worst_bone = -1;
    float farthest = 0.0f;
    float mean_travel = 0.0f;
    std::uint32_t travelled_bones = 0;
    BoneIndex farthest_bone = -1;
};

CrossingsPoseCost the_pose_cost_of(const CrossingsPose &settled, const CrossingsPose &candidate);

//   How far one bone's own position travelled between two poses, and whether it travelled at all: the pipeline's own
//   noise is the line, so every pose cost in this layer counts the same bones as moved.
bool a_bone_travelled(const Vec3 &settled, const Vec3 &now, float *travel);

}
}
