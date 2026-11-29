#include "eval/crossings_geometry.h"

#include <algorithm>
#include <cmath>
#include <limits>

namespace mmdm {

namespace {

//   One leaf holds at most this many triangles: the median split only pays while a leaf stays a handful of them.
constexpr std::uint32_t kTrianglesPerLeaf = 8;

//   The bone a vertex belongs to: the one its largest weight names. A weight that names no bone of this skeleton carries
//   nothing, and a vertex that carries none belongs to no bone at all (-1), so no surface is judged against it.
BoneIndex the_bone_a_vertex_belongs_to(const DeformSkeleton &skeleton, const Vertex &vertex) {
    const std::size_t bones = skeleton.bones.size();
    BoneIndex owner = -1;
    float largest = 0.0f;
    for (int at = 0; at < vertex.num_bone_weights && at < kMaxVertexBoneWeights; at++) {
        const VertexBoneWeight &weight = vertex.bone_weights[at];
        if (weight.bone < 0 || static_cast<std::size_t>(weight.bone) >= bones || !(weight.weight > 0.0f))
            continue;
        if (owner >= 0 && !(weight.weight > largest))
            continue;
        largest = weight.weight;
        owner = weight.bone;
    }
    return owner;
}

//   The side of one triangle that is its inside: the plane is the triangle's own, and the three declared normals say
//   which of its two sides the artist draws the surface from. A sum that leans against the plane's normal reverses the
//   side and nothing else; a sum that cancels leaves the triangle with no inside, and so does a triangle with no plane.
Vec3 the_side_of_a_triangle(const Vec3 &along_ab, const Vec3 &along_ac, const Vec3 &normal_a, const Vec3 &normal_b,
                            const Vec3 &normal_c) {
    const Vec3 facing = normal_a + normal_b + normal_c;
    if (!(length(facing) > 0.0f))
        return Vec3{0.0f, 0.0f, 0.0f};
    const Vec3 flat = cross(along_ab, along_ac);
    const float flat_length = length(flat);
    if (!(flat_length > 0.0f))
        return Vec3{0.0f, 0.0f, 0.0f};
    const Vec3 side = flat * (1.0f / flat_length);
    if (dot(facing, side) < 0.0f)
        return Vec3{-side.x, -side.y, -side.z};
    return side;
}

//   How deep one point stands behind one triangle, or false when it does not: the point has to be on the triangle's inside
//   and its foot on the triangle's plane has to land inside the triangle. A point beside that patch is not inside it, and
//   a point standing deeper than the reach is past the bound like every other point out there.
bool depth_of_one_triangle(const CrossingsTriangle &one, const Vec3 &point, double reach, double *depth) {
    const Vec3 to_corner = point - one.corner;
    const double towards_face = static_cast<double>(dot(to_corner, one.side));
    const double found = -towards_face;
    if (!(found > 0.0) || found > reach || !(one.area > 0.0))
        return false;
    const Vec3 foot = point - one.side * static_cast<float>(towards_face);
    const Vec3 to_foot = foot - one.corner;
    const double foot_ab = static_cast<double>(dot(to_foot, one.along_ab));
    const double foot_ac = static_cast<double>(dot(to_foot, one.along_ac));
    const double along_b = (one.ac_ac * foot_ab - one.ab_ac * foot_ac) / one.area;
    const double along_c = (one.ab_ab * foot_ac - one.ab_ac * foot_ab) / one.area;
    if (!(along_b >= 0.0 && along_c >= 0.0 && along_b + along_c <= 1.0))
        return false;
    *depth = found;
    return true;
}

//   One triangle's worth of a placed surface: the corners and the normals the asset declares there, read through the pose
//   the two streams carry.
void place_one_triangle(std::uint32_t a, std::uint32_t b, std::uint32_t c, const std::vector<Vec3> &positions,
                        const std::vector<Vec3> &normals, CrossingsTriangle *out) {
    out->corner = positions[a];
    out->along_ab = positions[b] - positions[a];
    out->along_ac = positions[c] - positions[a];
    out->ab_ab = static_cast<double>(dot(out->along_ab, out->along_ab));
    out->ab_ac = static_cast<double>(dot(out->along_ab, out->along_ac));
    out->ac_ac = static_cast<double>(dot(out->along_ac, out->along_ac));
    out->area = out->ab_ab * out->ac_ac - out->ab_ac * out->ab_ac;
    out->side = the_side_of_a_triangle(out->along_ab, out->along_ac, normals[a], normals[b], normals[c]);
}

double gap_of(double lo_a, double hi_a, double lo_b, double hi_b) {
    if (lo_a > hi_b)
        return lo_a - hi_b;
    if (lo_b > hi_a)
        return lo_b - hi_a;
    return 0.0;
}

double distance_between_boxes(const CrossingsBox &one, const CrossingsBox &other) {
    const double x = gap_of(one.lo.x, one.hi.x, other.lo.x, other.hi.x);
    const double y = gap_of(one.lo.y, one.hi.y, other.lo.y, other.hi.y);
    const double z = gap_of(one.lo.z, one.hi.z, other.lo.z, other.hi.z);
    return std::sqrt(x * x + y * y + z * z);
}

//   How far a point stands outside a box: zero when it is inside one, the length of the three gaps otherwise.
double distance_to_the_box(const CrossingsBox &box, const Vec3 &point) {
    if (!box.holds)
        return std::numeric_limits<double>::infinity();
    const double x = gap_of(box.lo.x, box.hi.x, point.x, point.x);
    const double y = gap_of(box.lo.y, box.hi.y, point.y, point.y);
    const double z = gap_of(box.lo.z, box.hi.z, point.z, point.z);
    return std::sqrt(x * x + y * y + z * z);
}

float coordinate_of(const Vec3 &point, int axis) {
    if (axis == 0)
        return point.x;
    return axis == 1 ? point.y : point.z;
}

//   The axis a box is longest on, or zero for a box of no extent at all: a set that collapsed on every axis splits
//   however it is cut, and the median keeps the tree balanced either way.
int longest_axis(const CrossingsBox &box) {
    const Vec3 extent = box.hi - box.lo;
    if (extent.y > extent.x && extent.y >= extent.z)
        return 1;
    return extent.z > extent.x ? 2 : 0;
}

//   What the split of one bone's triangles reads of one of them in the frame the asset rests in: the box its three corners
//   stand in and the point their average lands on.
struct RestTriangle {
    Vec3 lo;
    Vec3 hi;
    Vec3 centre;
};

RestTriangle read_a_rest_triangle(const ModelAsset &asset, std::uint32_t triangle) {
    const Vec3 &a = asset.vertices[asset.indices[triangle * 3]].origin;
    const Vec3 &b = asset.vertices[asset.indices[triangle * 3 + 1]].origin;
    const Vec3 &c = asset.vertices[asset.indices[triangle * 3 + 2]].origin;
    RestTriangle out;
    out.lo =
        Vec3{std::min(a.x, std::min(b.x, c.x)), std::min(a.y, std::min(b.y, c.y)), std::min(a.z, std::min(b.z, c.z))};
    out.hi =
        Vec3{std::max(a.x, std::max(b.x, c.x)), std::max(a.y, std::max(b.y, c.y)), std::max(a.z, std::max(b.z, c.z))};
    out.centre = (a + b + c) * (1.0f / 3.0f);
    return out;
}

//   One bone's tree, built in the frame the asset rests in: the median of the longest axis of the triangles' own centres,
//   a leaf at eight of them, and the slots in pre-order.
struct TheTreeBuild {
    const std::vector<RestTriangle> &rest;
    CrossingsGeometry *out;

    std::uint32_t build(std::uint32_t begin, std::uint32_t end) {
        const std::uint32_t slot = static_cast<std::uint32_t>(out->nodes.size());
        out->nodes.push_back(CrossingsNode{});
        CrossingsNode node;
        if (end - begin <= kTrianglesPerLeaf) {
            node.start = begin;
            node.count = end - begin;
        } else {
            CrossingsBox centres;
            for (std::uint32_t at = begin; at < end; at++)
                centres.grow(rest[out->order[at]].centre);
            const int axis = longest_axis(centres);
            const std::uint32_t middle = begin + (end - begin) / 2;
            std::nth_element(out->order.begin() + begin, out->order.begin() + middle, out->order.begin() + end,
                             [this, axis](std::uint32_t left, std::uint32_t right) {
                                 return coordinate_of(rest[left].centre, axis) <
                                        coordinate_of(rest[right].centre, axis);
                             });
            node.left = build(begin, middle);
            node.right = build(middle, end);
        }
        out->nodes[slot] = node;
        return slot;
    }
};

}

void CrossingsBox::grow(const Vec3 &point) {
    if (!holds) {
        lo = point;
        hi = point;
        holds = true;
        return;
    }
    lo.x = std::min(lo.x, point.x);
    lo.y = std::min(lo.y, point.y);
    lo.z = std::min(lo.z, point.z);
    hi.x = std::max(hi.x, point.x);
    hi.y = std::max(hi.y, point.y);
    hi.z = std::max(hi.z, point.z);
}

void CrossingsBox::grow(const CrossingsBox &other) {
    if (!other.holds)
        return;
    grow(other.lo);
    grow(other.hi);
}

CrossingsBox box_of_the_points(const std::vector<Vec3> &positions, std::span<const std::uint32_t> points) {
    CrossingsBox box;
    for (const std::uint32_t point : points) {
        if (point < positions.size())
            box.grow(positions[point]);
    }
    return box;
}

bool boxes_are_within(const CrossingsBox &one, const CrossingsBox &other, double reach) {
    if (!one.holds || !other.holds)
        return false;
    return distance_between_boxes(one, other) <= reach;
}

void build_crossings_mesh(const ModelAsset &asset, CrossingsMesh *out) {
    const std::size_t bones = asset.skeleton.bones.size();
    const std::size_t vertices = asset.vertices.size();
    const std::size_t triangles = asset.indices.size() / 3;
    std::vector<BoneIndex> vertex_owner(vertices, -1);
    for (std::size_t vertex = 0; vertex < vertices; vertex++)
        vertex_owner[vertex] = the_bone_a_vertex_belongs_to(asset.skeleton, asset.vertices[vertex]);
    //   A triangle belongs where its three corners' weights add up to most: the same rule as a vertex's own, lifted to the
    //   patch that spans them, so a triangle across a seam goes to the bone it mostly follows. A triangle whose corners
    //   name no bone the skeleton carries belongs to none and is nobody's surface.
    std::vector<std::size_t> triangle_owner(triangles, bones);
    std::vector<double> tally(bones, 0.0);
    std::vector<std::size_t> touched;
    for (std::size_t triangle = 0; triangle < triangles; triangle++) {
        touched.clear();
        bool inside = true;
        for (std::size_t corner = 0; corner < 3; corner++) {
            const std::uint32_t index = asset.indices[triangle * 3 + corner];
            if (index >= vertices) {
                inside = false;
                break;
            }
            const Vertex &vertex = asset.vertices[index];
            for (int at = 0; at < vertex.num_bone_weights && at < kMaxVertexBoneWeights; at++) {
                const VertexBoneWeight &weight = vertex.bone_weights[at];
                if (weight.bone < 0 || static_cast<std::size_t>(weight.bone) >= bones || !(weight.weight > 0.0f))
                    continue;
                const std::size_t bone = static_cast<std::size_t>(weight.bone);
                if (tally[bone] == 0.0)
                    touched.push_back(bone);
                tally[bone] += static_cast<double>(weight.weight);
            }
        }
        if (inside && !touched.empty()) {
            std::size_t owner = touched[0];
            for (const std::size_t bone : touched) {
                if (tally[bone] > tally[owner])
                    owner = bone;
            }
            triangle_owner[triangle] = owner;
        }
        for (const std::size_t bone : touched)
            tally[bone] = 0.0;
    }
    out->vertex_start.assign(bones + 1, 0);
    out->triangle_start.assign(bones + 1, 0);
    for (std::size_t vertex = 0; vertex < vertices; vertex++) {
        if (vertex_owner[vertex] >= 0)
            out->vertex_start[static_cast<std::size_t>(vertex_owner[vertex]) + 1] += 1;
    }
    for (std::size_t triangle = 0; triangle < triangles; triangle++) {
        if (triangle_owner[triangle] < bones)
            out->triangle_start[triangle_owner[triangle] + 1] += 3;
    }
    for (std::size_t bone = 0; bone < bones; bone++) {
        out->vertex_start[bone + 1] += out->vertex_start[bone];
        out->triangle_start[bone + 1] += out->triangle_start[bone];
    }
    out->vertices.assign(out->vertex_start[bones], 0);
    out->triangles.assign(out->triangle_start[bones], 0);
    std::vector<std::uint32_t> vertex_cursor(out->vertex_start.begin(), out->vertex_start.begin() + bones);
    std::vector<std::uint32_t> triangle_cursor(out->triangle_start.begin(), out->triangle_start.begin() + bones);
    for (std::size_t vertex = 0; vertex < vertices; vertex++) {
        if (vertex_owner[vertex] < 0)
            continue;
        out->vertices[vertex_cursor[static_cast<std::size_t>(vertex_owner[vertex])]++] =
            static_cast<std::uint32_t>(vertex);
    }
    for (std::size_t triangle = 0; triangle < triangles; triangle++) {
        if (triangle_owner[triangle] >= bones)
            continue;
        std::uint32_t &at = triangle_cursor[triangle_owner[triangle]];
        for (std::size_t corner = 0; corner < 3; corner++)
            out->triangles[at++] = asset.indices[triangle * 3 + corner];
    }
}

void build_crossings_geometry(const ModelAsset &asset, CrossingsGeometry *out) {
    build_crossings_mesh(asset, &out->mesh);
    const std::size_t bones = out->mesh.bones();
    const std::size_t triangles = asset.indices.size() / 3;
    out->order.assign(triangles, 0);
    out->node_start.assign(bones + 1, 0);
    out->nodes.clear();
    std::vector<RestTriangle> rest(triangles);
    TheTreeBuild tree{rest, out};
    for (std::size_t bone = 0; bone < bones; bone++) {
        const std::uint32_t base = out->mesh.triangle_start[bone] / 3;
        const std::uint32_t count = (out->mesh.triangle_start[bone + 1] - out->mesh.triangle_start[bone]) / 3;
        out->node_start[bone] = static_cast<std::uint32_t>(out->nodes.size());
        for (std::uint32_t at = 0; at < count; at++) {
            out->order[base + at] = base + at;
            rest[base + at] = read_a_rest_triangle(asset, base + at);
        }
        if (count > 0)
            tree.build(base, base + count);
    }
    out->node_start[bones] = static_cast<std::uint32_t>(out->nodes.size());
}

ThePosedSurface::ThePosedSurface(const CrossingsGeometry &geometry)
    : geometry_(&geometry), surface_boxes_(geometry.bones()), surface_box_pose_(geometry.bones(), 0),
      node_boxes_(geometry.nodes.size()), node_box_pose_(geometry.nodes.size(), 0), placed_(geometry.order.size()),
      placed_pose_(geometry.order.size(), 0), bone_marks_(geometry.bones(), 0) {}

void ThePosedSurface::lay_the_pose(const std::vector<Vec3> &positions, const std::vector<Vec3> &normals) {
    positions_ = &positions;
    normals_ = &normals;
    pose_ += 1;
}

//   The cell one coordinate falls in, held inside the grid: a coordinate below it or past it reads as the first or the
//   last cell, and one that is not a number reads as the first, since no box holding it can be within reach of anything.
std::uint32_t ThePosedSurface::cell_of(double coordinate, int axis) const {
    const std::size_t which = static_cast<std::size_t>(axis);
    const double offset = (coordinate - buckets_.lo[which]) / buckets_.cell[which];
    if (!(offset >= 0.0))
        return 0;
    const std::uint32_t last = buckets_.count[which] - 1;
    if (offset >= static_cast<double>(last))
        return last;
    return static_cast<std::uint32_t>(offset);
}

void ThePosedSurface::cells_of(const Vec3 &lo, const Vec3 &hi, double grow, std::array<std::uint32_t, 3> *low,
                               std::array<std::uint32_t, 3> *high) const {
    const double corners[3][2] = {{static_cast<double>(lo.x), static_cast<double>(hi.x)},
                                  {static_cast<double>(lo.y), static_cast<double>(hi.y)},
                                  {static_cast<double>(lo.z), static_cast<double>(hi.z)}};
    for (int axis = 0; axis < 3; axis++) {
        (*low)[static_cast<std::size_t>(axis)] = cell_of(corners[axis][0] - grow, axis);
        (*high)[static_cast<std::size_t>(axis)] = cell_of(corners[axis][1] + grow, axis);
    }
}

//   The grid one pose's surface boxes are filed into: as many cells along one axis as the cube root of the bones carrying
//   a surface, so a cell holds about one bone and the boxes that straddle cells stay few. A cell is never the reason a
//   pair survives, only the reason a pair is asked: the box question each pair used to be asked still decides.
void ThePosedSurface::file_the_boxes() {
    if (buckets_.pose == pose_)
        return;
    buckets_.pose = pose_;
    const std::size_t bones = geometry_->bones();
    CrossingsBox all;
    std::size_t carried = 0;
    for (std::size_t bone = 0; bone < bones; bone++) {
        const CrossingsBox &box = surface_box(bone);
        all.grow(box);
        carried += box.holds ? 1 : 0;
    }
    std::uint32_t per_axis = 1;
    if (carried > 1) {
        per_axis = static_cast<std::uint32_t>(std::cbrt(static_cast<double>(carried)));
        per_axis = std::max<std::uint32_t>(per_axis, 1);
    }
    const double corner[3][2] = {{static_cast<double>(all.lo.x), static_cast<double>(all.hi.x)},
                                 {static_cast<double>(all.lo.y), static_cast<double>(all.hi.y)},
                                 {static_cast<double>(all.lo.z), static_cast<double>(all.hi.z)}};
    for (std::size_t axis = 0; axis < 3; axis++) {
        const double extent = corner[axis][1] - corner[axis][0];
        buckets_.count[axis] = per_axis;
        buckets_.lo[axis] = corner[axis][0];
        buckets_.cell[axis] = extent > 0.0 ? extent / static_cast<double>(per_axis) : 1.0;
    }
    const std::size_t cells = static_cast<std::size_t>(buckets_.count[0]) * buckets_.count[1] * buckets_.count[2];
    buckets_.cell_start.assign(cells + 1, 0);
    std::array<std::uint32_t, 3> low{};
    std::array<std::uint32_t, 3> high{};
    for (std::size_t bone = 0; bone < bones; bone++) {
        const CrossingsBox &box = surface_box(bone);
        if (!box.holds)
            continue;
        cells_of(box.lo, box.hi, 0.0, &low, &high);
        for (std::uint32_t x = low[0]; x <= high[0]; x++)
            for (std::uint32_t y = low[1]; y <= high[1]; y++)
                for (std::uint32_t z = low[2]; z <= high[2]; z++)
                    buckets_.cell_start[cell_at(x, y, z) + 1] += 1;
    }
    for (std::size_t cell = 0; cell < cells; cell++)
        buckets_.cell_start[cell + 1] += buckets_.cell_start[cell];
    buckets_.cell_bones.assign(buckets_.cell_start[cells], 0);
    std::vector<std::uint32_t> cursor(buckets_.cell_start.begin(), buckets_.cell_start.begin() + cells);
    for (std::size_t bone = 0; bone < bones; bone++) {
        const CrossingsBox &box = surface_box(bone);
        if (!box.holds)
            continue;
        cells_of(box.lo, box.hi, 0.0, &low, &high);
        for (std::uint32_t x = low[0]; x <= high[0]; x++)
            for (std::uint32_t y = low[1]; y <= high[1]; y++)
                for (std::uint32_t z = low[2]; z <= high[2]; z++)
                    buckets_.cell_bones[cursor[cell_at(x, y, z)]++] = static_cast<std::uint32_t>(bone);
    }
}

void ThePosedSurface::bones_within(const CrossingsBox &box, double reach, std::vector<std::uint32_t> *out) {
    out->clear();
    if (!box.holds)
        return;
    file_the_boxes();
    query_round_ += 1;
    std::array<std::uint32_t, 3> low{};
    std::array<std::uint32_t, 3> high{};
    cells_of(box.lo, box.hi, reach, &low, &high);
    for (std::uint32_t x = low[0]; x <= high[0]; x++) {
        for (std::uint32_t y = low[1]; y <= high[1]; y++) {
            for (std::uint32_t z = low[2]; z <= high[2]; z++) {
                const std::size_t cell = cell_at(x, y, z);
                for (std::uint32_t at = buckets_.cell_start[cell]; at < buckets_.cell_start[cell + 1]; at++) {
                    const std::uint32_t bone = buckets_.cell_bones[at];
                    if (bone_marks_[bone] == query_round_)
                        continue;
                    bone_marks_[bone] = query_round_;
                    if (boxes_are_within(box, surface_boxes_[bone], reach))
                        out->push_back(bone);
                }
            }
        }
    }
    std::sort(out->begin(), out->end());
}

const CrossingsBox &ThePosedSurface::surface_box(std::size_t bone) {
    if (surface_box_pose_[bone] != pose_) {
        surface_boxes_[bone] = CrossingsBox{};
        if (geometry_->carries(bone)) {
            lay_the_node(geometry_->root_of(bone));
            surface_boxes_[bone] = node_boxes_[geometry_->root_of(bone)];
        }
        surface_box_pose_[bone] = pose_;
    }
    return surface_boxes_[bone];
}

void ThePosedSurface::lay_the_node(std::uint32_t node) {
    if (node_box_pose_[node] == pose_)
        return;
    const CrossingsNode &held = geometry_->nodes[node];
    CrossingsBox box;
    if (held.count == 0) {
        lay_the_node(held.left);
        lay_the_node(held.right);
        box.grow(node_boxes_[held.left]);
        box.grow(node_boxes_[held.right]);
    } else {
        const std::vector<std::uint32_t> &corners = geometry_->mesh.triangles;
        for (std::uint32_t slot = held.start; slot < held.start + held.count; slot++) {
            const std::uint32_t triangle = geometry_->order[slot];
            box.grow((*positions_)[corners[triangle * 3]]);
            box.grow((*positions_)[corners[triangle * 3 + 1]]);
            box.grow((*positions_)[corners[triangle * 3 + 2]]);
        }
    }
    node_boxes_[node] = box;
    node_box_pose_[node] = pose_;
}

void ThePosedSurface::search_a_node(std::uint32_t node, const Vec3 &point, double *shallowest, bool *held) {
    lay_the_node(node);
    if (distance_to_the_box(node_boxes_[node], point) > *shallowest)
        return;
    const CrossingsNode &at = geometry_->nodes[node];
    if (at.count == 0) {
        search_a_node(at.left, point, shallowest, held);
        search_a_node(at.right, point, shallowest, held);
        return;
    }
    const std::vector<std::uint32_t> &corners = geometry_->mesh.triangles;
    for (std::uint32_t slot = at.start; slot < at.start + at.count; slot++) {
        const std::uint32_t triangle = geometry_->order[slot];
        if (placed_pose_[triangle] != pose_) {
            place_one_triangle(corners[triangle * 3], corners[triangle * 3 + 1], corners[triangle * 3 + 2], *positions_,
                               *normals_, &placed_[triangle]);
            placed_pose_[triangle] = pose_;
        }
        double depth = 0.0;
        if (!depth_of_one_triangle(placed_[triangle], point, *shallowest, &depth))
            continue;
        *shallowest = depth;
        *held = true;
    }
}

std::vector<CrossingPoint> ThePosedSurface::crossings_of_one_side(std::size_t bone,
                                                                  std::span<const std::uint32_t> points, double reach) {
    std::vector<CrossingPoint> out;
    if (!geometry_->carries(bone))
        return out;
    const std::uint32_t root = geometry_->root_of(bone);
    for (const std::uint32_t point : points) {
        if (point >= positions_->size())
            continue;
        //   The shallowest triangle that holds the point, not the deepest one: the number a crossing is read as is how far
        //   in the point stands, and a deep hollow's far wall is not that.
        double shallowest = reach;
        bool held = false;
        search_a_node(root, (*positions_)[point], &shallowest, &held);
        if (held)
            out.push_back(CrossingPoint{point, shallowest});
    }
    return out;
}

}
