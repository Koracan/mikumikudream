#pragma once

#include "eval/crossings_kernel.h"
#include "eval/skeleton_evaluator.h"

#include <cstdint>
#include <span>
#include <vector>

namespace mmdm {

//   One frame of one model as a call reads it: the settled pose's numbers, the per-bone transforms that skin it, and the
//   skin itself. Every candidate of the call is a rigid move of this frame.
struct CrossingsPose {
    std::vector<Mat4> bone_matrix;
    std::vector<Mat4> world;
    std::vector<Quat> anim_rotate;
    std::vector<BonePose> bones;
    std::vector<float> morph_weights;
};

//   One candidate's rigid motion of every bone against the settled frame, the bones it actually moves, and how far
//   each of their boxes can have travelled: the widest of those is the candidate's displacement, the per-bone number is
//   what one row of the prune table is judged by.
struct CrossingsDelta {
    std::vector<Mat4> delta;
    std::vector<char> moved;
    std::vector<float> displacement_of_bone;
    float displacement = 0.0f;
    std::uint32_t changed_bones = 0;
};

//   One bone pair whose boxes stand within the reach of the settled frame, with the squared distance the two boxes
//   stand apart at and the readings of both directions. The readings are laid the first time something asks for them, so
//   a call whose candidates never ask about this frame never pays for its pairs.
struct CrossingsNearPair {
    std::uint32_t a = 0;
    std::uint32_t b = 0;
    float squared_distance = 0.0f;
    CrossingsReading a_to_b;
    CrossingsReading b_to_a;
    //   The same two readings split by the part each point stands in, laid with them.
    std::vector<CrossingsPartReading> parts_a_to_b;
    std::vector<CrossingsPartReading> parts_b_to_a;
    std::vector<std::uint32_t> hits;
    bool read = false;
};

//   One row of the prune table: the owner, the partner that stands within the table's shell of it, and the squared
//   distance their boxes stood apart at.
struct CrossingsPruneEntry {
    std::uint32_t owner = 0;
    std::uint32_t partner = 0;
    float squared_distance = 0.0f;
};

//   One call's per-frame scratch: this frame's skin laid out bone by bone, the boxes it stands in, the trees' boxes over
//   it, and the pair table of the settled configuration. The geometry it is laid over is the store's and outlives the
//   call; nothing here does.
struct CrossingsFixture {
    std::size_t bones = 0;
    std::vector<Vec3> points;
    std::vector<Mat4> bone_matrix;
    std::vector<Vec3> box_lo;
    std::vector<Vec3> box_hi;
    std::vector<char> has_box;
    std::vector<std::vector<Vec3>> point_settled_lo;
    std::vector<std::vector<Vec3>> point_settled_hi;
    std::vector<std::vector<Vec3>> point_moved_lo;
    std::vector<std::vector<Vec3>> point_moved_hi;
    std::vector<std::vector<char>> point_moved_ready;
    std::vector<std::vector<Vec3>> tri_settled_lo;
    std::vector<std::vector<Vec3>> tri_settled_hi;
    std::vector<std::vector<char>> tri_settled_ready;
    std::vector<CrossingsNearPair> near_pairs;
    //   One row per unordered pair, holding the near pair that stands for it or -1: the pair table of the settled
    //   configuration, read by the pairs a candidate moves.
    std::vector<std::int32_t> pair_row;
    //   One row per direction of every pair the frame found within the table's shell, sorted by owner and, inside one
    //   owner, by distance, so a candidate's walk can stop at the first row its own move cannot reach.
    std::vector<CrossingsPruneEntry> prune;
    std::vector<std::uint32_t> prune_start;
    float prune_shell = 0.0f;
    //   The reach the readings above were read at; the shell is the wider radius the table's rows were recorded at.
    float reading_reach = 0.0f;
    //   The floor the readings above were read at: a point standing shallower than this against the surface it is read
    //   against does not count, so the band a crossing has to stand in is (min_depth, reach).
    float reading_min_depth = 0.0f;
    //   The move of the settled pose onto itself: the delta a pair is read with when it is this frame's own reading that
    //   is being laid.
    CrossingsDelta still;
    //   One direction's scratch, kept across the pairs of a call: the points a descent collected and the stack it walked
    //   with. Nothing outside one direction reads either.
    std::vector<std::uint32_t> collected;
    std::vector<std::uint32_t> descent;
};

//   This frame's own reading, summed over every pair it found within the reach, with the vertices that stand inside
//   some other bone's surface counted once each: the one shape that needs the de-duplicated count and the one that walks
//   the whole pair table.
struct CrossingsFrameReading {
    std::uint32_t hits = 0;
    float deepest = 0.0f;
};

//   The frame in two steps, because the table's shell is read off the candidates' own moves: the boxes of this frame
//   first, then, once the candidates are posed, the pair table of this frame's neighbourhood.
//   bone_group stands one entry per bone and is the group the call reads that bone in, or -1 for a bone it does not read;
//   an empty list reads every bone. A bone outside every group has no boxes laid here and stands in no pair, one of a
//   group only against one of another.
void prepare_crossings_frame(const CrossingsGeometry &geometry, const std::vector<Vec3> &points,
                             const std::vector<Mat4> &bone_matrix, const std::vector<int> &bone_group,
                             CrossingsFixture *out);
void build_crossings_pairs(float reach, float min_depth, float shell, const std::vector<int> &bone_group,
                           CrossingsFixture *out);

//   The box one tree node stands in over the settled frame, laid the first time something asks for it so a node no
//   query comes near costs nothing.
Vec3 settled_tri_lo(CrossingsFixture &fixture, const CrossingsGeometry &geometry, int bone, std::uint32_t node);
Vec3 settled_tri_hi(CrossingsFixture &fixture, const CrossingsGeometry &geometry, int bone, std::uint32_t node);

//   The bones whose point boxes this candidate moved get their laid boxes dropped, so the descent lays them from the
//   candidate's own motion the first time it asks.
void forget_the_moved_point_boxes(CrossingsFixture *fixture, const CrossingsDelta &candidate);

//   One direction of a pair: the point bone's dominant vertices against the triangle bone's surface. The pair pays for its
//   near set, not for both point sets. A point whose nearest surface is at or below the min depth is not a crossing, and
//   the part table files the rest under the part each of those points stands in. The points that are left also leave the
//   two sums the reading carries: the way out of the surface each of them stands in, and where each of them stands.
void read_one_way(CrossingsFixture &fixture, const CrossingsGeometry &geometry, const CrossingsDelta &candidate,
                  int bone_of_points, int bone_of_surface, const Mat4 &into_surface_local, float reach, float min_depth,
                  std::vector<std::uint32_t> *hits, std::vector<CrossingsPartReading> *parts, CrossingsReading *out);

//   Both directions of one pair: the two matrices that carry one side into the other's frame, then the two readings.
void read_pair(CrossingsFixture &fixture, const CrossingsGeometry &geometry, const CrossingsDelta &candidate,
               int bone_a, int bone_b, float reach, float min_depth, std::vector<std::uint32_t> *hits,
               std::vector<CrossingsPartReading> *a_parts, std::vector<CrossingsPartReading> *b_parts,
               CrossingsReading *a_to_b, CrossingsReading *b_to_a);

//   This frame's own reading of one direction of one pair, laid the first time a candidate asks for it. A pair the
//   settled frame found farther apart than the reach reads zero in both directions, and nothing is laid for it.
CrossingsReading settled_reading_of(CrossingsFixture &fixture, const CrossingsGeometry &geometry, std::uint32_t from,
                                    std::uint32_t to);

//   The same reading of one direction split by the part its points stand in, laid by the same call that lays the whole
//   one. An empty table means every point of that direction reads nothing there.
const std::vector<CrossingsPartReading> &settled_parts_of(CrossingsFixture &fixture, const CrossingsGeometry &geometry,
                                                          std::uint32_t from, std::uint32_t to);

//   This frame's own reading, over every pair it found within the reach. Asking for it is what lays all of them.
CrossingsFrameReading read_the_frame(CrossingsFixture &fixture, const CrossingsGeometry &geometry);

}
