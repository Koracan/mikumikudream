#include "eval/crossings_frame.h"

#include <algorithm>

namespace mmdm {

Vec3 settled_tri_lo(CrossingsFixture &fixture, const CrossingsGeometry &geometry, int bone, std::uint32_t node) {
    const std::size_t b = static_cast<std::size_t>(bone);
    if (fixture.tri_settled_ready[b][node] == 0) {
        const CrossingsNode &rest = geometry.solids[b].nodes[node];
        transform_box(fixture.bone_matrix[b], rest.lo, rest.hi, &fixture.tri_settled_lo[b][node],
                      &fixture.tri_settled_hi[b][node]);
        fixture.tri_settled_ready[b][node] = 1;
    }
    return fixture.tri_settled_lo[b][node];
}

Vec3 settled_tri_hi(CrossingsFixture &fixture, const CrossingsGeometry &geometry, int bone, std::uint32_t node) {
    (void)settled_tri_lo(fixture, geometry, bone, node);
    return fixture.tri_settled_hi[static_cast<std::size_t>(bone)][node];
}

void forget_the_moved_point_boxes(CrossingsFixture *fixture, const CrossingsDelta &candidate) {
    for (std::size_t b = 0; b < candidate.moved.size() && b < fixture->point_moved_ready.size(); b++) {
        if (candidate.moved[b] == 0)
            continue;
        std::fill(fixture->point_moved_ready[b].begin(), fixture->point_moved_ready[b].end(), 0);
    }
}

void read_one_way(CrossingsFixture &fixture, const CrossingsGeometry &geometry, const CrossingsDelta &candidate,
                  int bone_of_points, int bone_of_surface, const Mat4 &into_surface_local, float reach,
                  std::vector<std::uint32_t> *hits, CrossingsReading *out) {
    const std::size_t pb = static_cast<std::size_t>(bone_of_points);
    const std::size_t tb = static_cast<std::size_t>(bone_of_surface);
    const CrossingsPointTree &tree = geometry.solids[pb].points;
    const CrossingsSolid &surface = geometry.solids[tb];
    if (tree.nodes.empty() || surface.triangles.empty())
        return;
    const Vec3 rest_lo = settled_tri_lo(fixture, geometry, bone_of_surface, surface.root);
    const Vec3 rest_hi = settled_tri_hi(fixture, geometry, bone_of_surface, surface.root);
    Vec3 surface_lo = rest_lo, surface_hi = rest_hi;
    if (candidate.moved[tb] != 0)
        transform_box(candidate.delta[tb], rest_lo, rest_hi, &surface_lo, &surface_hi);
    const std::vector<Vec3> &settled_lo = fixture.point_settled_lo[pb];
    const std::vector<Vec3> &settled_hi = fixture.point_settled_hi[pb];
    std::vector<std::uint32_t> collected;
    std::vector<std::uint32_t> stack;
    stack.reserve(64);
    stack.push_back(tree.root);
    while (!stack.empty()) {
        const std::uint32_t node = stack.back();
        stack.pop_back();
        Vec3 lo, hi;
        if (candidate.moved[pb] != 0) {
            if (fixture.point_moved_ready[pb][node] == 0) {
                transform_box(candidate.delta[pb], settled_lo[node], settled_hi[node],
                              &fixture.point_moved_lo[pb][node], &fixture.point_moved_hi[pb][node]);
                fixture.point_moved_ready[pb][node] = 1;
            }
            lo = fixture.point_moved_lo[pb][node];
            hi = fixture.point_moved_hi[pb][node];
        } else {
            lo = settled_lo[node];
            hi = settled_hi[node];
        }
        if (squared_distance_between_boxes(lo, hi, surface_lo, surface_hi) > reach * reach)
            continue;
        const CrossingsNode &point_node = tree.nodes[node];
        if (point_node.leaf) {
            for (std::uint32_t i = 0; i < point_node.count; i++)
                collected.push_back(tree.order[point_node.start + i]);
            continue;
        }
        stack.push_back(point_node.left);
        stack.push_back(point_node.right);
    }
    for (const std::uint32_t vertex : collected) {
        if (vertex >= fixture.points.size())
            continue;
        const Vec3 point = mat4_transform_point(into_surface_local, fixture.points[vertex]);
        CrossingsHit hit;
        if (!nearest_crossing_within(surface, point, reach, &hit) || !hit.inside)
            continue;
        out->inside_points += 1;
        out->depth += hit.perpendicular;
        out->deepest = std::max(out->deepest, hit.perpendicular);
        if (hits != nullptr)
            hits->push_back(vertex);
    }
}

void read_pair(CrossingsFixture &fixture, const CrossingsGeometry &geometry, const CrossingsDelta &candidate,
               int bone_a, int bone_b, float reach, std::vector<std::uint32_t> *hits, CrossingsReading *a_to_b,
               CrossingsReading *b_to_a) {
    const std::size_t a = static_cast<std::size_t>(bone_a);
    const std::size_t b = static_cast<std::size_t>(bone_b);
    const Mat4 settle_into_b = mat4_mul(mat4_inverse_rigid(candidate.delta[b]), candidate.delta[a]);
    const Mat4 settle_into_a = mat4_mul(mat4_inverse_rigid(candidate.delta[a]), candidate.delta[b]);
    const Mat4 into_b_local = mat4_mul(mat4_inverse_rigid(fixture.bone_matrix[b]), settle_into_b);
    const Mat4 into_a_local = mat4_mul(mat4_inverse_rigid(fixture.bone_matrix[a]), settle_into_a);
    read_one_way(fixture, geometry, candidate, bone_a, bone_b, into_b_local, reach, hits, a_to_b);
    read_one_way(fixture, geometry, candidate, bone_b, bone_a, into_a_local, reach, hits, b_to_a);
}

void prepare_crossings_frame(const CrossingsGeometry &geometry, const std::vector<Vec3> &points,
                             const std::vector<Mat4> &bone_matrix, CrossingsFixture *out) {
    const std::size_t bones = geometry.bones();
    out->bones = bones;
    out->points = points;
    out->bone_matrix = bone_matrix;
    out->box_lo.assign(bones, Vec3{});
    out->box_hi.assign(bones, Vec3{});
    out->has_box.assign(bones, 0);
    out->point_settled_lo.assign(bones, {});
    out->point_settled_hi.assign(bones, {});
    out->point_moved_lo.assign(bones, {});
    out->point_moved_hi.assign(bones, {});
    out->point_moved_ready.assign(bones, {});
    out->tri_settled_lo.assign(bones, {});
    out->tri_settled_hi.assign(bones, {});
    out->tri_settled_ready.assign(bones, {});
    for (std::size_t b = 0; b < bones; b++) {
        const CrossingsSolid &solid = geometry.solids[b];
        const std::size_t nodes = solid.points.nodes.size();
        if (nodes != 0) {
            out->point_settled_lo[b].assign(nodes, Vec3{});
            out->point_settled_hi[b].assign(nodes, Vec3{});
            out->point_moved_lo[b].assign(nodes, Vec3{});
            out->point_moved_hi[b].assign(nodes, Vec3{});
            out->point_moved_ready[b].assign(nodes, 0);
        }
        if (!solid.triangles.empty()) {
            out->tri_settled_lo[b].assign(solid.nodes.size(), Vec3{});
            out->tri_settled_hi[b].assign(solid.nodes.size(), Vec3{});
            out->tri_settled_ready[b].assign(solid.nodes.size(), 0);
        }
        out->has_box[b] = (nodes != 0 || !solid.triangles.empty()) ? 1 : 0;
    }
    for (std::size_t b = 0; b < bones; b++) {
        if (out->has_box[b] == 0)
            continue;
        const CrossingsSolid &solid = geometry.solids[b];
        bool holds = false;
        Vec3 lo{}, hi{};
        if (!solid.triangles.empty()) {
            transform_box(bone_matrix[b], solid.lo, solid.hi, &lo, &hi);
            holds = true;
        }
        for (const std::uint32_t vertex : solid.dominant_vertices) {
            if (vertex >= points.size())
                continue;
            const Vec3 &point = points[vertex];
            if (!holds) {
                lo = point;
                hi = point;
                holds = true;
            } else {
                lo = box_low(lo, point);
                hi = box_high(hi, point);
            }
        }
        if (!holds)
            continue;
        out->box_lo[b] = lo;
        out->box_hi[b] = hi;
    }
    //   A child's slot stands behind its parent's in pre-order, so walking the slots backwards lays every node's box
    //   after the two it is the union of.
    for (std::size_t b = 0; b < bones; b++) {
        const CrossingsPointTree &tree = geometry.solids[b].points;
        std::vector<Vec3> &lo = out->point_settled_lo[b];
        std::vector<Vec3> &hi = out->point_settled_hi[b];
        for (std::size_t at = tree.nodes.size(); at-- > 0;) {
            const CrossingsNode &node = tree.nodes[at];
            if (!node.leaf) {
                lo[at] = box_low(lo[node.left], lo[node.right]);
                hi[at] = box_high(hi[node.left], hi[node.right]);
                continue;
            }
            const std::uint32_t first = tree.order[node.start];
            lo[at] = first < points.size() ? points[first] : Vec3{};
            hi[at] = lo[at];
            for (std::uint32_t i = 1; i < node.count; i++) {
                const std::uint32_t vertex = tree.order[node.start + i];
                if (vertex >= points.size())
                    continue;
                lo[at] = box_low(lo[at], points[vertex]);
                hi[at] = box_high(hi[at], points[vertex]);
            }
        }
    }
}

void build_crossings_pairs(const CrossingsGeometry &geometry, float reach, float shell, CrossingsFixture *out) {
    const std::size_t bones = out->bones;
    const float reach_squared = reach * reach;
    const float shell_squared = shell * shell;
    CrossingsDelta none;
    none.delta.assign(bones, Mat4{});
    none.moved.assign(bones, 0);
    out->near_pairs.clear();
    out->pair_row.assign(bones * bones, -1);
    out->prune.clear();
    out->total = CrossingsReading{};
    std::vector<std::uint32_t> hits;
    for (std::size_t a = 0; a < bones; a++) {
        if (out->has_box[a] == 0)
            continue;
        for (std::size_t b = a + 1; b < bones; b++) {
            if (out->has_box[b] == 0)
                continue;
            const float squared =
                squared_distance_between_boxes(out->box_lo[a], out->box_hi[a], out->box_lo[b], out->box_hi[b]);
            if (squared > shell_squared)
                continue;
            out->prune.push_back(
                CrossingsPruneEntry{static_cast<std::uint32_t>(a), static_cast<std::uint32_t>(b), squared});
            out->prune.push_back(
                CrossingsPruneEntry{static_cast<std::uint32_t>(b), static_cast<std::uint32_t>(a), squared});
            if (squared > reach_squared)
                continue;
            CrossingsNearPair pair;
            pair.a = static_cast<std::uint32_t>(a);
            pair.b = static_cast<std::uint32_t>(b);
            pair.squared_distance = squared;
            hits.clear();
            read_pair(*out, geometry, none, static_cast<int>(a), static_cast<int>(b), reach, &hits, &pair.a_to_b,
                      &pair.b_to_a);
            pair.hits = hits;
            out->pair_row[b * bones + a] = static_cast<std::int32_t>(out->near_pairs.size());
            out->total.depth += pair.a_to_b.depth + pair.b_to_a.depth;
            out->total.inside_points += pair.a_to_b.inside_points + pair.b_to_a.inside_points;
            out->near_pairs.push_back(std::move(pair));
        }
    }
    std::sort(out->prune.begin(), out->prune.end(),
              [](const CrossingsPruneEntry &left, const CrossingsPruneEntry &right) {
                  if (left.owner != right.owner)
                      return left.owner < right.owner;
                  return left.squared_distance < right.squared_distance;
              });
    out->prune_start.assign(bones + 1, 0);
    for (const CrossingsPruneEntry &entry : out->prune)
        out->prune_start[entry.owner + 1] += 1;
    for (std::size_t i = 0; i < bones; i++)
        out->prune_start[i + 1] += out->prune_start[i];
    out->prune_shell = shell;
    out->reading_reach = reach;
}

}
