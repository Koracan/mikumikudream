module;

#include <cstddef>
#include <cstdint>
#include <vector>
#include <span>

export module mmdm.crossings;

import mmdm.types;
import mmdm.math;
import mmdm.model;
import mmdm.eval;

export namespace mmdm {

//   One bone's triangles, one array per corner component in the order the bone's tree keeps them. A leaf reads eight
//   triangles in one register, so every array carries eight trailing slots: the last leaf's load then reads nothing
//   outside the memory these arrays own.
struct CrossingsTriangles {
    std::vector<float> a_x, a_y, a_z;
    std::vector<float> b_x, b_y, b_z;
    std::vector<float> c_x, c_y, c_z;
    std::vector<float> n_x, n_y, n_z;
    //   The room behind each triangle: the distance from its middle along its own inward side to the first triangle of
    //   the same bone that faces back, zero where the face is a sheet with no such wall within the cap.
    std::vector<float> wall;
    std::uint32_t count = 0;

    bool empty() const { return count == 0; }
    std::size_t bytes() const { return 13 * a_x.size() * sizeof(float); }
};

constexpr std::size_t kLanesAtOnce = 8;

//   Where a point meets a triangle: the point of it nearest to that point, and whether that point stands on the face
//   rather than on one of its edges or corners. A face covers the point it is nearest to; an edge or a corner only
//   stands beside it, and being beside a surface says nothing about being behind it.
struct CrossingsNearestOnTriangle {
    Vec3 point;
    bool over_the_face = false;
};
CrossingsNearestOnTriangle nearest_on_triangle(const Vec3 &p, const Vec3 &a, const Vec3 &b, const Vec3 &c);

//   Up to eight points read against one surface in one descent. The components are laid apart so a box is judged
//   against the whole window in one vector, each point against its own best; slots a caller leaves past count are never
//   read and never answered, so a caller fills only what it uses.
struct CrossingsPoints {
    float x[kLanesAtOnce] = {};
    float y[kLanesAtOnce] = {};
    float z[kLanesAtOnce] = {};
    std::size_t count = 0;
};

//   What one point reads off one leaf: the distance to the nearest point of the leaf's nearest triangle, the side that
//   offset stands on, and that triangle's own side - the direction its surface faces, which is the way out of it. A leaf
//   whose lanes all stand farther than the point's own best still answers its nearest, and the caller keeps it only when
//   it beats that best.
struct CrossingsLeafNearest {
    float distance;
    float side;
    float nx;
    float ny;
    float nz;
    //   The row of the triangle that answered, which is the row whose room stands behind this point.
    std::uint32_t row;
};

//   The eight lanes of one leaf against a window of points, and the window's own box test: one pass over the lane
//   arrays and one compare serve every point whose bit stands in mask. The scalar twin is the same arithmetic written
//   one point at a time, for a machine without AVX2.
void read_leaf_lanes(const CrossingsTriangles &triangles, std::uint32_t start, std::uint32_t count,
                     const CrossingsPoints &points, std::uint8_t mask, CrossingsLeafNearest *out);
void read_leaf_lanes_scalar(const CrossingsTriangles &triangles, std::uint32_t start, std::uint32_t count,
                            const CrossingsPoints &points, std::uint8_t mask, CrossingsLeafNearest *out);

//   The points of the window whose own squared distance to this box is still below their own squared best, kept from
//   the mask handed in: a point leaves a subtree only because it can no longer improve itself.
std::uint8_t points_that_can_improve(float lo_x, float lo_y, float lo_z, float hi_x, float hi_y, float hi_z,
                                     const CrossingsPoints &points, const float *best_squared, std::uint8_t mask);
std::uint8_t points_that_can_improve_scalar(float lo_x, float lo_y, float lo_z, float hi_x, float hi_y, float hi_z,
                                            const CrossingsPoints &points, const float *best_squared,
                                            std::uint8_t mask);

bool leaf_lanes_accelerated();

}

export namespace mmdm {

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

export namespace mmdm {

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
//   the points that are left also leave the sum the reading carries: the way out of the surface each of them stands in.
void read_one_way(CrossingsFixture &fixture, const CrossingsGeometry &geometry, const CrossingsDelta &candidate,
                  int bone_of_points, int bone_of_surface, const Mat4 &into_surface_local, float reach, float min_depth,
                  std::vector<std::uint32_t> *hits, CrossingsReading *out);

//   Both directions of one pair: the two matrices that carry one side into the other's frame, then the two readings.
void read_pair(CrossingsFixture &fixture, const CrossingsGeometry &geometry, const CrossingsDelta &candidate,
               int bone_a, int bone_b, float reach, float min_depth, std::vector<std::uint32_t> *hits,
               CrossingsReading *a_to_b, CrossingsReading *b_to_a);

//   This frame's own reading of one direction of one pair, laid the first time a candidate asks for it. A pair the
//   settled frame found farther apart than the reach reads zero in both directions, and nothing is laid for it.
CrossingsReading settled_reading_of(CrossingsFixture &fixture, const CrossingsGeometry &geometry, std::uint32_t from,
                                    std::uint32_t to);

//   This frame's own reading, over every pair it found within the reach. Asking for it is what lays all of them.
CrossingsFrameReading read_the_frame(CrossingsFixture &fixture, const CrossingsGeometry &geometry);

}
