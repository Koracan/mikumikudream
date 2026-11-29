#pragma once

#include "core/math.h"
#include "core/model_asset.h"
#include "eval/penetration_cells.h"
#include "eval/penetration_depth.h"
#include "eval/skinning.h"
#include "eval/trial_pose.h"

#include <cstddef>
#include <cstdint>
#include <vector>

namespace mmdm {

//   One call about a set of candidates. The frame's pose, the skin it already has, the bone matrix stream it skins by
//   and the cut of its parts into cells are taken once; a candidate then turns its own bones, skins the vertices
//   those bones carry most of, lays the handful of triangles it moved over that pose, and judges the pairs of
//   (vertex, part) those triangles can still be the shallowest crossing of.
//
//   Everything a candidate does not reach keeps the frame's answer, and that is the whole of the budget twice over:
//   the reverse index from a bone to the vertices it carries most of says which vertices are whose work, and a
//   triangle whose own corners did not move is at the geometry the frame was judged on - so the pairs its prism
//   reaches are the pairs whose answer cannot have changed, and the frame's crossing there is not recomputed but
//   kept. Keeping it is not an approximation: it is the same triangle, the same vertex and the same arithmetic, so
//   the number that comes out is the number a full walk would have taken.
class TrialOfCandidates {
  public:
    //   Open the call on one frame of one model: the pose it settled on, the two streams its skin already has, the
    //   morph weights that skin reads, and the facts every crossing is read from. candidates is one run of turns per
    //   candidate, already resolved against the skeleton.
    //   hangs is one row per bone, non-zero for a bone whose parent is a bone of another model at this frame.
    //   at_rest says this frame presents the asset's own rest pose: the two streams handed in are then the ones the
    //   baseline was read from, so the frame is judged on them and not on whatever the engine's own rest pose made of
    //   them, which is that same geometry plus the IK solve's residual.
    void open(const ModelAsset &asset, const PenetrationFacts &facts, const std::vector<BonePose> &frame,
              const std::vector<Vec3> &positions, const std::vector<Vec3> &normals,
              const std::vector<float> &morph_weights, const std::vector<std::uint8_t> &hangs,
              const std::vector<std::vector<TrialTurn>> &candidates, bool at_rest);
    //   What one candidate comes to, in part order and then vertex order, which is the order the frame's own crossings
    //   are in. The list belongs to the call and not to the candidate: it answers the candidate last asked for.
    const std::vector<PenetrationCrossing> &ask(std::size_t candidate);
    void brute_crossings_of_this_pose(std::vector<PenetrationCrossing> *out) const;
    //   The bones every candidate of the call can move together, and the vertices those bones carry most of.
    std::size_t bones_reached() const { return reach_.count(); }
    std::size_t vertices_reached() const { return vertices_reached_; }
    //   The bones of that set the call carries instead of turning: a bone a rigid body drives and no candidate of the call
    //   turns. Counted over the whole call, so it answers the same for every candidate of it.
    std::size_t bones_carried() const { return reach_.carried_count(); }

  private:
    void forget_the_last_candidate();
    void name_the_vertex_parts();
    void name_the_vertices_of_this_candidate();
    void name_the_parts_of_this_candidate();
    void name_the_moved_slots();
    void file_the_moved_slots();
    void name_the_affected_pairs();
    bool one_pair(std::uint32_t vertex, std::uint32_t part, PenetrationCrossing *out);
    void judge();

    const ModelAsset *asset_ = nullptr;
    const PenetrationFacts *facts_ = nullptr;
    const std::vector<BonePose> *frame_ = nullptr;
    const std::vector<float> *morph_weights_ = nullptr;
    const std::vector<std::vector<TrialTurn>> *candidates_ = nullptr;
    TrialReach reach_;
    TrialTurnedPose pose_;
    SkinScratch scratch_;
    PenetrationIndex index_;
    PenetrationCells cells_;

    std::vector<PenetrationCrossing> frame_crossings_;
    std::vector<PenetrationCrossing> crossings_;
    std::vector<PenetrationCrossing> fresh_;

    //   The frame's skin, which no candidate writes, and this candidate's, which is the frame's everywhere it did not
    //   reach. The frame's skin is the renderer's own answer for this frame and is read, never made again here.
    std::vector<Vec3> frame_positions_;
    std::vector<Vec3> frame_normals_;
    std::vector<Vec3> positions_;
    std::vector<Vec3> normals_;
    //   The bone matrix stream this candidate skins by: the frame's rows, with the rows of the bones it wrote replaced.
    std::vector<Mat4> bind_worlds_;
    std::vector<Mat4> frame_stream_;
    std::vector<Mat4> stream_;

    //   One row per vertex: whether the call reaches it at all, and which parts it is a corner of. A vertex two
    //   materials' triangles share is a corner of both, and both of those parts move when it does.
    std::vector<std::uint8_t> vertices_the_call_reaches_;
    std::size_t vertices_reached_ = 0;
    std::vector<std::uint32_t> vertex_part_start_;
    std::vector<std::uint32_t> vertex_parts_;
    //   This candidate's: the vertices it moves, in vertex order, the parts whose corners those vertices are, and
    //   which vertices it moved at all (a stamp over every vertex, cleared through the list beside it).
    std::vector<std::uint32_t> vertices_;
    std::vector<std::uint32_t> parts_;
    std::vector<std::uint8_t> vertex_moved_;

    //   The triangles this candidate moved, as part and slot, in the order the part's tree visits them: the ones
    //   whose own three corners are not at the geometry the frame was judged on.
    std::vector<std::uint64_t> moved_slots_;
    //   Their constants at the frame's pose, kept beside them: a triangle a candidate moved has left that geometry, and
    //   the cells it pressed into there are still cells whose pairs the frame's answer was read from.
    std::vector<PlacedSlot> frame_slots_;
    std::vector<std::uint32_t> cells_of_slot_;
    std::vector<std::uint32_t> entry_cell_;
    std::vector<std::uint32_t> cell_counts_;
    //   This candidate's own filing of those triangles, cell by cell: the cells they press into at the pose it asks
    //   for, laid beside the frame's own filing and walked with it, which is how a triangle that moved into a cell
    //   is still found and one that moved out of it is still looked at.
    std::vector<std::uint32_t> overlay_cells_;
    std::vector<std::uint32_t> overlay_start_;
    std::vector<std::uint32_t> overlay_slots_;
    //   The (vertex, part) pairs the moved triangles can have changed, as a stamp and the list it is cleared
    //   through, so a candidate pays for the pairs it reached and not for every pair the model has.
    std::vector<std::uint8_t> affected_;
    std::vector<std::uint64_t> affected_pairs_;
    std::vector<std::vector<std::uint32_t>> affected_vertices_;
};

}
