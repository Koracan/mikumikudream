#pragma once

import mmdm.types;
import mmdm.math;
#include "core/model_asset.h"
#include "eval/crossings_lanes.h"
#include "eval/skinning.h"

#include <cstddef>
#include <cstdint>
#include <vector>

namespace mmdm {

//   One slot of a tree over one bone's triangles or points: a leaf holds the run [start, start + count) of that bone's
//   order, an inner node holds nothing and names the two slots its children stand in. Slots are in pre-order, so a child
//   always stands behind its parent.
struct CrossingsNode {
    Vec3 lo, hi;
    std::uint32_t start = 0;
    std::uint32_t count = 0;
    std::uint32_t left = 0;
    std::uint32_t right = 0;
    bool leaf = true;
};

//   The tree over one bone's dominant vertices. Its splits are read off the rest positions once per asset: a split only
//   decides the order the points are visited in, never which points a query sees.
struct CrossingsPointTree {
    std::vector<CrossingsNode> nodes;
    std::vector<std::uint32_t> order;
    std::uint32_t root = 0;
};

//   One bone's surface: its triangles in the rest coordinates that bone carries - the skin places a vertex at world times
//   inverse(bind) times rest, so this bone's own matrix carries them into the posed world - that tree, and the vertices it
//   owns, the ones whose largest skin weight is this bone's, each filed under exactly one bone, beside the ones it
//   touches.
struct CrossingsSolid {
    CrossingsTriangles triangles;
    std::vector<CrossingsNode> nodes;
    std::uint32_t root = 0;
    Vec3 lo, hi;
    std::vector<std::uint32_t> dominant_vertices;
    std::vector<std::uint32_t> touched_vertices;
    CrossingsPointTree points;
};

//   One asset as a crossing reads it: the per-bone surfaces above, the tree they hang in, the inverse bind each bone's
//   world is carried by, and the still mesh every frame's skin is laid from. All of it is read off the asset and nothing
//   else, so two models of one file share it, and no pose and no candidate and no skinned point is part of it.
struct CrossingsGeometry {
    std::vector<CrossingsSolid> solids;
    std::vector<Mat4> bind_inverse;
    std::vector<int> parent;
    std::vector<std::vector<int>> children;
    std::vector<int> roots;
    SkinMesh skin;
    std::size_t triangle_count = 0;
    std::size_t node_count = 0;
    long long bytes = 0;

    std::size_t bones() const { return solids.size(); }
};

void build_crossings_geometry(const ModelAsset &asset, CrossingsGeometry *out);

//   What one point reads at its nearest triangle within the reach: the Euclidean distance to that triangle's nearest
//   point - which is the depth - which side of its plane the point stands on, and the side that surface itself faces -
//   the way out. The normal is in the frame the query was asked in.
//   Standing behind the surface is not standing inside it: a face holds a point that stands over its own face at any
//   depth, and one that stands beside it no farther past than its own extent, and either of them only as deep as the
//   room behind that face - twice over, so that a pose turned a fraction of a degree does not answer another reading.
struct CrossingsHit {
    float distance = 0.0f;
    bool inside = false;
    Vec3 normal;
};

//   The nearest surface within the reach for every point of a window, in one descent: the points are read against the
//   surface together, each carrying its own best, and a point leaves a subtree only because its own bound has reached
//   that best. One answer per slot below the window's count; the returned mask marks the points that found a surface.
std::uint8_t nearest_crossing_within(const CrossingsSolid &solid, const CrossingsPoints &points, float reach,
                                     CrossingsHit *hits);

//   One direction of one bone pair: one bone's points against the other bone's surface, in the frame the move left them.
struct CrossingsReading {
    float deepest = 0.0f;
    std::uint32_t inside_points = 0;
    //   The sum the points inside this surface leave behind, in model units and laid in the world: each point's own way
    //   out - its nearest triangle's side times the distance. A reader that wants the mean divides by inside_points;
    //   nothing here is meaningful without that division.
    Vec3 push;
};

Vec3 box_low(const Vec3 &a, const Vec3 &b);
Vec3 box_high(const Vec3 &a, const Vec3 &b);
//   The two box distances, squared: every caller only compares them against a squared reach or a squared best, and a
//   square root decides nothing a comparison does not.
float squared_distance_to_box(const Vec3 &lo, const Vec3 &hi, const Vec3 &point);
float squared_distance_between_boxes(const Vec3 &a_lo, const Vec3 &a_hi, const Vec3 &b_lo, const Vec3 &b_hi);
void transform_box(const Mat4 &matrix, const Vec3 &lo, const Vec3 &hi, Vec3 *out_lo, Vec3 *out_hi);

}
