#pragma once

#include "core/math.h"
#include "core/model_asset.h"
#include "eval/crossings_compose.h"
#include "eval/crossings_geometry.h"
#include "eval/skeleton_evaluator.h"
#include "eval/skinning.h"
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

//   One turn a candidate asks for, resolved against this model's skeleton: the bone it turns and the rotation it asks
//   for, already the axis-angle of the three numbers the caller spelled. The rotation is laid onto the bone's own in its
//   parent's space, which is the increment a bone key is written in, so a turn's angle and a key's angle are one number.
struct CrossingsTurn {
    BoneIndex bone = -1;
    Quat rotation;
};

//   The turns of one candidate, and why there are none when one of them cannot be read: a bone this model's skeleton does
//   not carry, or an axis of no length to turn about. A turn of no angle asks for no rotation at all and is not a turn
//   here, so the candidate a group of no turns asks for is the frame as it stands.
struct CrossingsCandidate {
    std::vector<CrossingsTurn> turns;
    std::string refusal;
};

CrossingsCandidate the_turns_of_one_candidate(const ModelAsset &asset, const TurnGroups &candidates, std::size_t group);

//   The pose side of one call about candidates. A candidate costs three steps and this is the first two: the points it
//   can possibly touch, and the skin of those points; the third is the geometry's own door. The containers the skin is
//   read into are kept here, so a call about many candidates builds one mesh and fills one pair of streams.
class TheCandidatePoses {
  public:
    //   Open the call on one frame of one model: the table row of that frame, which is the write-back the frame settled
    //   on, and the asset and model the crossings are about. The weights are read here too, once for the whole call,
    //   because which points a candidate moves is asked per candidate and the answer is the same list every time.
    TheCandidatePoses(const EditData &edit, const session::View &view, FrameIndex frame, std::size_t model,
                      const ModelAsset &asset, const PoseTableRow *row);

    //   Step one of three: the points each bone carries as its own, one run per bone in vertex order, and the turns of
    //   this candidate. The runs are what the geometry is asked about, so a point is never read unskinned.
    void prepare(const CrossingsMesh &mesh, const std::vector<CrossingsTurn> &turns, double reach);
    //   The points of one bone prepare named, in vertex order.
    std::span<const std::uint32_t> points_of(std::size_t bone) const;

    //   Step two of three: the pose those turns ask for, and the skin of the points it moves. The frame's own skin is laid
    //   once per call, and a candidate only skins again the points that hang on a bone its closure moves: a point weighted
    //   to no such bone stands where the frame left it, bit for bit. False means the pose this frame answers does not line
    //   up with the skeleton of the asset and refusal says so; nothing is posed then.
    bool skin(std::string *refusal);

    const std::vector<Vec3> &positions() const { return positions_; }
    const std::vector<Vec3> &normals() const { return normals_; }

  private:
    //   The frame's own pose, read once per call and kept here: the door below derives another pose into the row it
    //   stands in, so this layer owns its copy from the moment it asks for it.
    bool settle_the_frame(std::string *refusal);
    //   Which points any weight of theirs ties to each bone. A point whose largest weight is elsewhere still travels on a
    //   smaller one, so this is read off every weight and not off the geometric ownership the mesh files points by.
    void read_the_weights();
    //   The frame's own skin, laid once per call and kept as the standing answer every candidate starts from.
    bool lay_the_frame_skin(std::string *refusal);
    //   The points this candidate's closure moves, each once, in the order the weight runs give them.
    void collect_the_moved_points();
    //   The pose of one candidate derived through the evaluation door, for the candidates this layer cannot compose.
    bool pose_through_the_door(std::string *refusal);
    std::string the_pose_is_not_this_skeleton(std::size_t bones_answered) const;

    const EditData *edit_ = nullptr;
    const session::View *view_ = nullptr;
    FrameIndex frame_ = 0;
    std::size_t model_ = 0;
    const ModelAsset *asset_ = nullptr;
    const PoseTableRow *row_ = nullptr;

    std::vector<CrossingsTurn> turns_;
    std::vector<ComposedTurn> composed_turns_;
    std::vector<std::uint32_t> point_start_;
    std::vector<std::uint32_t> points_;
    std::vector<Vec3> positions_;
    std::vector<Vec3> normals_;
    std::vector<Mat4> worlds_;
    SkinScratch scratch_;

    //   One row per bone plus one: the points that carry a weight of their own on bone b are [weighted_start_[b],
    //   weighted_start_[b + 1]) of the run below, in vertex order.
    std::vector<std::uint32_t> weighted_start_;
    std::vector<std::uint32_t> weighted_;
    std::vector<Vec3> frame_positions_;
    std::vector<Vec3> frame_normals_;
    std::vector<std::uint32_t> moved_points_;
    std::vector<std::uint32_t> moved_round_of_point_;
    std::uint32_t moved_round_ = 0;

    bool settled_ = false;
    bool frame_skin_laid_ = false;
    bool the_skin_stands_as_the_frame_left_it_ = false;
    std::vector<BonePose> settled_bones_;
    std::vector<float> settled_morph_weights_;
    std::vector<BonePose> composed_bones_;
    ComposedReverse reverse_;
    ComposedWorlds composed_;
};

}
}
