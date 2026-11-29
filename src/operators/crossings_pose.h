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
    //   on, and the asset and model the crossings are about.
    TheCandidatePoses(const EditData &edit, const session::View &view, FrameIndex frame, std::size_t model,
                      const ModelAsset &asset, const PoseTableRow *row);

    //   Step one of three: the points this candidate can possibly touch, given the reach, one run per bone in vertex
    //   order. A turn moves the whole subtree under the bone it names, and this layer clamps nothing about how far a
    //   subtree reaches, so the honest set is every point of the model: each bone's run is the mesh's own. The runs are
    //   what the next step skins and what the geometry is asked about, so a point is never read unskinned.
    void prepare(const CrossingsMesh &mesh, const std::vector<CrossingsTurn> &turns, double reach);
    //   The points of one bone prepare named, in vertex order.
    std::span<const std::uint32_t> points_of(std::size_t bone) const;

    //   Step two of three: the pose those turns ask for, and the skin of the points prepare named. False means the pose
    //   this frame answers does not line up with the skeleton of the asset and refusal says so; nothing is posed then.
    bool skin(std::string *refusal);

    const std::vector<Vec3> &positions() const { return positions_; }
    const std::vector<Vec3> &normals() const { return normals_; }

  private:
    //   The frame's own pose, read once per call and kept here: the door below derives another pose into the row it
    //   stands in, so this layer owns its copy from the moment it asks for it.
    bool settle_the_frame(std::string *refusal);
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

    bool settled_ = false;
    std::vector<BonePose> settled_bones_;
    std::vector<float> settled_morph_weights_;
    std::vector<BonePose> composed_bones_;
    ComposedReverse reverse_;
    ComposedWorlds composed_;
};

}
}
