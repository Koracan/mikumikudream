#pragma once

#include "core/math.h"
#include "core/model_asset.h"

#include <array>
#include <cstddef>
#include <cstdint>
#include <span>
#include <vector>

namespace mmdm {

//   Which bone owns which surface of one asset: the vertices whose largest skin weight falls on each bone, and the
//   triangles whose three corners weigh most on it, both laid out bone by bone. It is read off the asset and nothing
//   else, so it is the same for every pose and every candidate; what a pose decides is where those surfaces stand.
struct CrossingsMesh {
    //   One row per bone plus one: the vertices bone b owns are [vertex_start[b], vertex_start[b + 1]).
    std::vector<std::uint32_t> vertex_start;
    std::vector<std::uint32_t> vertices;
    //   The same two runs over the asset's triangles, three vertex indices each: the surface that bone carries.
    std::vector<std::uint32_t> triangle_start;
    std::vector<std::uint32_t> triangles;

    std::size_t bones() const { return vertex_start.empty() ? 0 : vertex_start.size() - 1; }
    std::span<const std::uint32_t> vertices_of(std::size_t bone) const {
        if (bone + 1 >= vertex_start.size())
            return {};
        return std::span<const std::uint32_t>(vertices.data() + vertex_start[bone],
                                              vertex_start[bone + 1] - vertex_start[bone]);
    }
    std::span<const std::uint32_t> triangles_of(std::size_t bone) const {
        if (bone + 1 >= triangle_start.size())
            return {};
        return std::span<const std::uint32_t>(triangles.data() + triangle_start[bone],
                                              triangle_start[bone + 1] - triangle_start[bone]);
    }
};

void build_crossings_mesh(const ModelAsset &asset, CrossingsMesh *out);

//   One node of one bone's triangle tree. A leaf is the node with a count: it holds the run of that bone's triangles at
//   [start, start + count) of the order below. An inner node holds no triangles and names the two slots its children stand
//   in; the slots are in pre-order, so a child always stands behind its parent.
struct CrossingsNode {
    std::uint32_t start = 0;
    std::uint32_t count = 0;
    std::uint32_t left = 0;
    std::uint32_t right = 0;
};

//   One asset's surface as a crossing reads it: the two runs above, and one tree of triangles per bone. All of it is read
//   off the asset and nothing else, so two models of one file share it and no pose or candidate ever builds it again;
//   where those triangles stand is the pose's fact, not this one's.
struct CrossingsGeometry {
    CrossingsMesh mesh;
    //   The triangles of one bone in the order its tree keeps them, one entry per slot of the whole asset's triangle run:
    //   the entry holds the index of that triangle in the asset, and the slots of bone b are [triangle_start[b] / 3,
    //   triangle_start[b + 1] / 3). Only those slots are read.
    std::vector<std::uint32_t> order;
    //   One row per bone plus one: the nodes of bone b are [node_start[b], node_start[b + 1]), its root first.
    std::vector<std::uint32_t> node_start;
    std::vector<CrossingsNode> nodes;

    std::size_t bones() const { return mesh.bones(); }
    //   Whether this bone carries a surface: a bone no triangle is filed under has no tree to walk.
    bool carries(std::size_t bone) const {
        return bone + 1 < node_start.size() && node_start[bone] < node_start[bone + 1];
    }
    std::uint32_t root_of(std::size_t bone) const { return node_start[bone]; }
};

void build_crossings_geometry(const ModelAsset &asset, CrossingsGeometry *out);

//   A box in the frame one pose leaves the surface in, and whether it holds anything at all: a box that holds nothing is
//   beside everything, so a bone with no point or no triangle pairs with nobody.
struct CrossingsBox {
    Vec3 lo;
    Vec3 hi;
    bool holds = false;

    void grow(const Vec3 &point);
    void grow(const CrossingsBox &other);
};

//   The box one run of points stands in over one pose.
CrossingsBox box_of_the_points(const std::vector<Vec3> &positions, std::span<const std::uint32_t> points);

//   Whether a point of one box can stand within the reach of a triangle of the other. This is the sound prune: a triangle
//   that holds a point has its nearest point exactly under that point, so the two stand apart by the depth itself.
bool boxes_are_within(const CrossingsBox &one, const CrossingsBox &other, double reach);

//   One triangle of one bone's surface, read through one pose: the side the asset's own normals give it, its first corner,
//   and the products the foot-inside test reads.
struct CrossingsTriangle {
    Vec3 side;
    Vec3 corner;
    Vec3 along_ab;
    Vec3 along_ac;
    double ab_ab = 0.0;
    double ab_ac = 0.0;
    double ac_ac = 0.0;
    double area = 0.0;
};

//   One point of one side that stands behind the surface of the other, and how deep.
struct CrossingPoint {
    std::uint32_t point = 0;
    double depth = 0.0;
};

//   One pose of one asset, read through the geometry: the box each bone's surface stands in, the box of each tree node
//   a query descends to, and the coarse grid those surface boxes are filed into so a pair is asked only where it can be
//   within the reach. All of it is laid from the posed points the first time something asks, so a bone no query comes near
//   costs nothing, and a node is laid once per pose however many points read it. It is scratch of one call: the geometry
//   it reads belongs to the store and outlives it.
class ThePosedSurface {
  public:
    explicit ThePosedSurface(const CrossingsGeometry &geometry);

    //   Take the pose one candidate left: the two streams of the skin, and every figure below belongs to that pose alone.
    void lay_the_pose(const std::vector<Vec3> &positions, const std::vector<Vec3> &normals);

    //   The box one bone's own surface stands in over this pose, laid now when this pose is the first to ask for it.
    const CrossingsBox &surface_box(std::size_t bone);

    //   The bones whose surface can stand within the reach of that box over this pose, in bone order, each already asked
    //   the box question every bone used to be asked: the same predicate over the same pairs, reached cell by cell instead
    //   of by walking the bones, so a pair too far apart to be within the reach is never tested.
    void bones_within(const CrossingsBox &box, double reach, std::vector<std::uint32_t> *out);

    //   The points of one side that stand behind another bone's surface in this pose, in the order the points come in. A
    //   point's depth is the shallowest one the surface holds it at, and a point the surface holds no deeper than the
    //   reach adds nothing: a depth past the reach reads as zero there as much as it does in the answer.
    std::vector<CrossingPoint> crossings_of_one_side(std::size_t bone, std::span<const std::uint32_t> points,
                                                     double reach);

  private:
    //   The cells one pose's surface boxes are filed into: a coarse grid over the box they all stand in, and one run of
    //   the bones overlapping each cell. A bone is filed in every cell its box touches, so a query grown by the reach
    //   reads every bone that could be within it.
    struct Buckets {
        std::array<double, 3> lo{0.0, 0.0, 0.0};
        std::array<double, 3> cell{1.0, 1.0, 1.0};
        std::array<std::uint32_t, 3> count{1, 1, 1};
        //   One row per cell plus one: the bones in cell c are [cell_start[c], cell_start[c + 1]), in bone order.
        std::vector<std::uint32_t> cell_start;
        std::vector<std::uint32_t> cell_bones;
        //   The pose it was filed for; zero is no pose, since the first one is numbered one.
        std::uint32_t pose = 0;
    };

    void lay_the_node(std::uint32_t node);
    void search_a_node(std::uint32_t node, const Vec3 &point, double *shallowest, bool *held);
    void file_the_boxes();
    std::uint32_t cell_of(double coordinate, int axis) const;
    void cells_of(const Vec3 &lo, const Vec3 &hi, double grow, std::array<std::uint32_t, 3> *low,
                  std::array<std::uint32_t, 3> *high) const;
    //   The slot a triple of cell coordinates stands in, which is also how the runs are laid: x slowest, z fastest.
    std::size_t cell_at(std::uint32_t x, std::uint32_t y, std::uint32_t z) const {
        return (static_cast<std::size_t>(x) * buckets_.count[1] + y) * buckets_.count[2] + z;
    }

    const CrossingsGeometry *geometry_ = nullptr;
    const std::vector<Vec3> *positions_ = nullptr;
    const std::vector<Vec3> *normals_ = nullptr;
    //   The first pose is numbered one, so a figure laid at zero bytes answers no pose and nothing is stale.
    std::uint32_t pose_ = 1;

    std::vector<CrossingsBox> surface_boxes_;
    std::vector<std::uint32_t> surface_box_pose_;
    std::vector<CrossingsBox> node_boxes_;
    std::vector<std::uint32_t> node_box_pose_;
    std::vector<CrossingsTriangle> placed_;
    std::vector<std::uint32_t> placed_pose_;

    Buckets buckets_;
    //   One mark per bone: the round of queries that last read it, so a bone filed in several cells is answered once.
    std::vector<std::uint32_t> bone_marks_;
    std::uint32_t query_round_ = 0;
};

}
