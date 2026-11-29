#pragma once

#include "core/math.h"
#include "core/model_asset.h"
#include "eval/penetration_parts.h"

#include <cstdint>
#include <vector>

namespace mmdm {

//   One part's own triangles and the tree of boxes over them: the whole of the geometry index this layer keeps, one per
//   part, built once per asset version. The tree's split is decided on the rest pose, which is the asset's, and its boxes
//   are placed over whichever pose is being judged, so one index serves every candidate of every frame.
struct PartMesh {
    struct Node {
        Vec3 lo, hi;
        //   A leaf names the run of slots it covers by first and count; a node whose count is zero names two children.
        std::uint32_t first = 0;
        std::uint32_t count = 0;
        std::uint32_t second = 0;
    };
    //   The triangles, three vertex indices each, in the slots a leaf run names.
    std::vector<std::uint32_t> triangles;
    //   The slot each leaf position holds, so the tree is a permutation of the slots and never a second copy of them.
    std::vector<std::uint32_t> order;
    std::vector<Node> nodes;
    //   One row per slot: whether any one of that triangle's three corners is soft.
    std::vector<std::uint8_t> soft;
};

//   One triangle read through one pose, laid out in the order the tree visits it and carrying everything a query needs
//   that the pose alone decides: the side the asset's own normals give it, its first corner, and the two edges and three
//   products a foot-inside test is written in. They are what a placement pass costs once and every query of that pose
//   reads back, which is where the per-triangle work of a query goes.
struct PlacedSlot {
    Vec3 side;
    Vec3 corner;
    Vec3 along_ab;
    Vec3 along_ac;
    float ab_ab = 0.0f;
    float ab_ac = 0.0f;
    float ac_ac = 0.0f;
    //   The area the foot-inside test divides by, and the same number as a float for the cheap test that rules a foot
    //   out before the exact one is reached.
    double area = 0.0;
    float area_scale = 0.0f;
};

//   The depth the rest pose already has on one part pair: the part, and how deep the vertex already is there.
struct RestDepth {
    std::uint32_t part = 0;
    double depth = 0.0;
};

//   What one asset answers about penetration, computed once per asset version: the two labels, the geometry index over
//   each part's own triangles, and the depth the rest pose already has on every pair it crosses.
struct PenetrationFacts {
    PenetrationParts parts;
    std::vector<PartMesh> meshes;
    //   The run vertex v carries is rest[rest_start[v]] up to rest[rest_start[v + 1]].
    std::vector<std::uint32_t> rest_start;
    std::vector<RestDepth> rest;
};

void derive_penetration_facts(const ModelAsset &asset, PenetrationFacts *out);

//   The bytes these facts hold, counted the way every cell of the derived store counts itself.
long long bytes_of_penetration_facts(const PenetrationFacts &facts);

//   How far a crossing reaches, in model units: a pose is asked only about the surface within this distance of a
//   vertex, measured against the depth the triangle itself is at and before the rest pose's own depth on that pair
//   is taken off. A crossing further out is not counted - it costs neither a depth nor a vertex - so the search for
//   one never has to look further than this. A constant of this judgement and not a knob: no caller supplies it and
//   no answer states it.
inline constexpr double kPenetrationSearchRadius = 2.0;

//   How deep a crossing has to stay once the rest pose's own depth is taken off, in model units: below this the answer
//   is not a crossing at all. The floor is there so that the count is a number and not a coin: a pair whose corrected
//   depth is within the last bits of zero reads as a crossing or not depending on which of two equally shallow
//   triangles an implementation happened to reach first, and a count that flips on that is no measurement of the pose.
//   It sits six orders of magnitude below anything a model shows, and it is a constant of this judgement like the
//   radius: no caller supplies it and no answer states it.
inline constexpr double kPenetrationDepthFloor = 1.0e-6;

enum class PenetrationTier { HardToHard = 0, HardToSoft = 1, SoftToSoft = 2, kCount };

const char *penetration_tier_name(PenetrationTier tier);

//   One crossing of a posed model: the vertex, the two parts its two ends stand in, the tier those ends add up to, and
//   what is left of the depth once the rest pose's own depth on the same pair is taken off.
struct PenetrationCrossing {
    std::uint32_t vertex = 0;
    std::uint32_t vertex_part = 0;
    std::uint32_t triangle_part = 0;
    PenetrationTier tier = PenetrationTier::HardToHard;
    double depth = 0.0;
};

//   Every crossing one posed model has with itself, in part order and then in vertex order: for each vertex and each part
//   that is not its own, the shallowest depth the vertex has into that part, less the depth the rest pose already had on
//   that same pair and cut at zero. A pair that does not stay strictly above zero is no crossing.
//
//   One vertex's depth into one part is the SMALLEST positive plane distance over that part's triangles, not the nearest
//   triangle's distance and not the deepest one. A triangle holds a crossing only when both halves agree: the vertex
//   stands behind the side the triangle's own normals face, and the vertex's foot on that triangle's plane falls inside
//   it. A foot outside is a vertex beside that patch and not inside it, which is the ordinary case on a real model where
//   one part's triangles cover one patch and no more. A distance of zero is no depth either: the vertex sits on that
//   triangle. Taking the shallowest and not the deepest is what makes the number mean how far the vertex is inside the
//   surface: a deep hollow would otherwise report its far wall.
//
//   Both streams are per vertex and are the asset's own: the positions of the pose and the normals that side a triangle.
//   Streams that do not line up with the asset answer no crossing at all.
//
//   A caller that judges many poses of one asset hands its own index in and gets it back placed over this pose: the
//   placement of one part is what a set of poses shares, and the cells are cut again for each pose.
std::vector<PenetrationCrossing> penetration_crossings_of(const PenetrationFacts &facts,
                                                          const std::vector<Vec3> &positions,
                                                          const std::vector<Vec3> &normals,
                                                          class PenetrationIndex *index = nullptr);

//   The same crossings, read through a cut of the pose the caller already holds: a caller that judges more than one
//   pose of the frame - every candidate of a call - cuts the frame once and reads its crossings through that cut.
std::vector<PenetrationCrossing> penetration_crossings_with_cells(const PenetrationFacts &facts,
                                                                  const PenetrationIndex &placed,
                                                                  class PenetrationCells &cells,
                                                                  const std::vector<Vec3> &positions, double radius,
                                                                  const std::vector<std::uint8_t> *may_move = nullptr);

//   The geometry index of one pose: every part's own tree placed over the positions being judged, one run of rows per
//   part in part order, and beside each tree the triangles of that part read through the same pose. The split of each
//   tree is the asset's and the bounds are the pose's, so one index serves every pose of that asset and a pose that moved
//   one part's corners costs the placement of that part alone.
class PenetrationIndex {
  public:
    //   Lay the index out for this asset's parts. It is a no-op when the index already has that shape, so a caller that
    //   keeps one index over many poses pays for the rows once.
    void open(const PenetrationFacts &facts);
    void place(const PenetrationFacts &facts, std::uint32_t part, const std::vector<Vec3> &positions,
               const std::vector<Vec3> &normals);
    void place_all(const PenetrationFacts &facts, const std::vector<Vec3> &positions, const std::vector<Vec3> &normals);
    const PlacedSlot *slots_of(std::uint32_t part) const { return slots_.data() + placed_start_[part]; }
    PlacedSlot *slots_to_place(std::uint32_t part) { return slots_.data() + placed_start_[part]; }

  private:
    std::vector<std::size_t> placed_start_;
    std::vector<PlacedSlot> slots_;
};

//   One triangle's judgement of one point: the point stands behind the side the triangle is drawn from, its foot on
//   the triangle's plane falls inside it, and the depth that comes out is positive and under the bound. A true answer
//   writes the depth and the caller reads the slot's own soft flag to tier it.
bool penetration_depth_of_slot(const PlacedSlot &one, const Vec3 &point, double bound, double *depth);

//   The shallowest depth one cell's run of a part's slots holds a point at, and which slot it was. The run is in the
//   order the part's tree visited its slots, so two equally shallow triangles are told apart the way the tree told
//   them apart: the first of them wins. Nothing here is approximated - a slot the run does not hold cannot hold the
//   point either, which is what the prism a run is filed by says.
struct ShallowestCrossing {
    bool found = false;
    double depth = 0.0;
    std::uint32_t slot = 0;
};

ShallowestCrossing shallowest_crossing_of_cell(const PartMesh &mesh, const PlacedSlot *slots, const std::uint32_t *ats,
                                               std::uint32_t count, const Vec3 &point, double ceiling);

//   The depth the rest pose already has on this pair: the part, and how deep the vertex already is there. Zero for a
//   pair the rest pose does not cross, which is what a search over this pair is then bounded by.
double rest_depth_on(const PenetrationFacts &facts, std::uint32_t vertex, std::uint32_t part);

//   Lay one slot of one part over this pose: the constants a query of that slot reads. A caller that moved a handful
//   of a part's corners pays for those slots and not for the part.
void place_one_slot(const PenetrationFacts &facts, PenetrationIndex *index, std::uint32_t part, std::uint32_t at,
                    const std::vector<Vec3> &positions, const std::vector<Vec3> &normals);

}
