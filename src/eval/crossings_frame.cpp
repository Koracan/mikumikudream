#include "eval/crossings_frame.h"

#include <algorithm>

namespace mmdm {

namespace {

//   Whether a call reads this bone at all: no groups reads every bone, and one group's own bones are the only ones a
//   call that named them reads.
bool a_bone_is_read(const std::vector<int> &bone_group, std::size_t bone) {
    if (bone_group.empty())
        return true;
    return bone < bone_group.size() && bone_group[bone] >= 0;
}

}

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
                  int bone_of_points, int bone_of_surface, const Mat4 &into_surface_local, float reach, float min_depth,
                  std::vector<std::uint32_t> *hits, std::vector<CrossingsPartReading> *parts, CrossingsReading *out) {
    const std::size_t pb = static_cast<std::size_t>(bone_of_points);
    const std::size_t tb = static_cast<std::size_t>(bone_of_surface);
    const CrossingsPointTree &tree = geometry.solids[pb].points;
    const CrossingsSolid &surface = geometry.solids[tb];
    if (parts != nullptr)
        parts->clear();
    if (tree.nodes.empty() || surface.triangles.empty())
        return;
    //   A surface's own side is read in the frame the query is asked in, so the way out a hit leaves behind is that side
    //   carried back into the world the caller reads.
    const Mat4 surface_in_world = mat4_mul(candidate.delta[tb], fixture.bone_matrix[tb]);
    const Vec3 rest_lo = settled_tri_lo(fixture, geometry, bone_of_surface, surface.root);
    const Vec3 rest_hi = settled_tri_hi(fixture, geometry, bone_of_surface, surface.root);
    Vec3 surface_lo = rest_lo, surface_hi = rest_hi;
    if (candidate.moved[tb] != 0)
        transform_box(candidate.delta[tb], rest_lo, rest_hi, &surface_lo, &surface_hi);
    const std::vector<Vec3> &settled_lo = fixture.point_settled_lo[pb];
    const std::vector<Vec3> &settled_hi = fixture.point_settled_hi[pb];
    std::vector<std::uint32_t> &collected = fixture.collected;
    std::vector<std::uint32_t> &stack = fixture.descent;
    collected.clear();
    stack.clear();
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
    //   One descent serves a window of kLanesAtOnce points of this side: they are asked together, each taking its own
    //   nearest, and the answers are folded in the order the points were collected.
    std::size_t at = 0;
    while (at < collected.size()) {
        CrossingsPoints window;
        std::uint32_t vertices[kLanesAtOnce] = {};
        while (window.count < kLanesAtOnce && at < collected.size()) {
            const std::uint32_t vertex = collected[at++];
            if (vertex >= fixture.points.size())
                continue;
            const Vec3 point = mat4_transform_point(into_surface_local, fixture.points[vertex]);
            window.x[window.count] = point.x;
            window.y[window.count] = point.y;
            window.z[window.count] = point.z;
            vertices[window.count] = vertex;
            window.count += 1;
        }
        if (window.count == 0)
            break;
        CrossingsHit found_hits[kLanesAtOnce];
        const std::uint8_t found = nearest_crossing_within(surface, window, reach, found_hits);
        for (std::size_t slot = 0; slot < window.count; slot++) {
            if ((found & (1u << slot)) == 0 || !found_hits[slot].inside)
                continue;
            if (found_hits[slot].distance <= min_depth)
                continue;
            out->inside_points += 1;
            out->depth += found_hits[slot].distance;
            out->deepest = std::max(out->deepest, found_hits[slot].distance);
            out->push = out->push +
                        mat4_transform_direction(surface_in_world, found_hits[slot].normal) * found_hits[slot].distance;
            out->at = out->at + mat4_transform_point(candidate.delta[pb], fixture.points[vertices[slot]]);
            if (hits != nullptr)
                hits->push_back(vertices[slot]);
            if (parts != nullptr) {
                const std::uint32_t part =
                    vertices[slot] < geometry.vertex_part.size() ? geometry.vertex_part[vertices[slot]] : 0u;
                CrossingsPartReading *slice = nullptr;
                for (CrossingsPartReading &held : *parts) {
                    if (held.part == part) {
                        slice = &held;
                        break;
                    }
                }
                if (slice == nullptr) {
                    parts->push_back(CrossingsPartReading{part, 0, 0.0f, 0.0f});
                    slice = &parts->back();
                }
                slice->inside_points += 1;
                slice->depth += found_hits[slot].distance;
                slice->deepest = std::max(slice->deepest, found_hits[slot].distance);
            }
        }
    }
}

void read_pair(CrossingsFixture &fixture, const CrossingsGeometry &geometry, const CrossingsDelta &candidate,
               int bone_a, int bone_b, float reach, float min_depth, std::vector<std::uint32_t> *hits,
               std::vector<CrossingsPartReading> *a_parts, std::vector<CrossingsPartReading> *b_parts,
               CrossingsReading *a_to_b, CrossingsReading *b_to_a) {
    const std::size_t a = static_cast<std::size_t>(bone_a);
    const std::size_t b = static_cast<std::size_t>(bone_b);
    const Mat4 settle_into_b = mat4_mul(mat4_inverse_rigid(candidate.delta[b]), candidate.delta[a]);
    const Mat4 settle_into_a = mat4_mul(mat4_inverse_rigid(candidate.delta[a]), candidate.delta[b]);
    const Mat4 into_b_local = mat4_mul(mat4_inverse_rigid(fixture.bone_matrix[b]), settle_into_b);
    const Mat4 into_a_local = mat4_mul(mat4_inverse_rigid(fixture.bone_matrix[a]), settle_into_a);
    read_one_way(fixture, geometry, candidate, bone_a, bone_b, into_b_local, reach, min_depth, hits, a_parts, a_to_b);
    read_one_way(fixture, geometry, candidate, bone_b, bone_a, into_a_local, reach, min_depth, hits, b_parts, b_to_a);
}

void prepare_crossings_frame(const CrossingsGeometry &geometry, const std::vector<Vec3> &points,
                             const std::vector<Mat4> &bone_matrix, const std::vector<int> &bone_group,
                             CrossingsFixture *out) {
    const std::size_t bones = geometry.bones();
    out->bones = bones;
    out->points = points;
    out->bone_matrix = bone_matrix;
    out->still.delta.assign(bones, Mat4{});
    out->still.moved.assign(bones, 0);
    out->still.displacement_of_bone.assign(bones, 0.0f);
    out->still.displacement = 0.0f;
    out->still.changed_bones = 0;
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
        out->has_box[b] = a_bone_is_read(bone_group, b) && (nodes != 0 || !solid.triangles.empty()) ? 1 : 0;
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
        if (out->has_box[b] == 0)
            continue;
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

void build_crossings_pairs(float reach, float min_depth, float shell, const std::vector<int> &bone_group,
                           CrossingsFixture *out) {
    const std::size_t bones = out->bones;
    const float reach_squared = reach * reach;
    const float shell_squared = shell * shell;
    out->near_pairs.clear();
    out->pair_row.assign(bones * bones, -1);
    out->prune.clear();
    for (std::size_t a = 0; a < bones; a++) {
        if (out->has_box[a] == 0)
            continue;
        for (std::size_t b = a + 1; b < bones; b++) {
            if (out->has_box[b] == 0)
                continue;
            if (!bone_group.empty() &&
                (a >= bone_group.size() || b >= bone_group.size() || bone_group[a] == bone_group[b]))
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
            out->pair_row[b * bones + a] = static_cast<std::int32_t>(out->near_pairs.size());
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
    out->reading_min_depth = min_depth;
}

namespace {

//   The slot the settled frame keeps for one unordered pair, or -1 when its boxes stood farther apart than the reach.
std::int32_t the_settled_slot(const CrossingsFixture &fixture, std::uint32_t from, std::uint32_t to) {
    const std::size_t bones = fixture.bones;
    if (from == to || from >= bones || to >= bones)
        return -1;
    const std::size_t high = std::max(from, to), low = std::min(from, to);
    if (high * bones + low >= fixture.pair_row.size())
        return -1;
    const std::int32_t row = fixture.pair_row[high * bones + low];
    if (row < 0 || static_cast<std::size_t>(row) >= fixture.near_pairs.size())
        return -1;
    return row;
}

}

CrossingsReading settled_reading_of(CrossingsFixture &fixture, const CrossingsGeometry &geometry, std::uint32_t from,
                                    std::uint32_t to) {
    const std::int32_t slot = the_settled_slot(fixture, from, to);
    if (slot < 0)
        return CrossingsReading{};
    CrossingsNearPair &pair = fixture.near_pairs[static_cast<std::size_t>(slot)];
    if (!pair.read) {
        pair.read = true;
        read_pair(fixture, geometry, fixture.still, static_cast<int>(pair.a), static_cast<int>(pair.b),
                  fixture.reading_reach, fixture.reading_min_depth, &pair.hits, &pair.parts_a_to_b, &pair.parts_b_to_a,
                  &pair.a_to_b, &pair.b_to_a);
    }
    return from == pair.a ? pair.a_to_b : pair.b_to_a;
}

const std::vector<CrossingsPartReading> &settled_parts_of(CrossingsFixture &fixture, const CrossingsGeometry &geometry,
                                                          std::uint32_t from, std::uint32_t to) {
    static const std::vector<CrossingsPartReading> none;
    const std::int32_t slot = the_settled_slot(fixture, from, to);
    if (slot < 0)
        return none;
    settled_reading_of(fixture, geometry, from, to);
    const CrossingsNearPair &pair = fixture.near_pairs[static_cast<std::size_t>(slot)];
    return from == pair.a ? pair.parts_a_to_b : pair.parts_b_to_a;
}

CrossingsFrameReading read_the_frame(CrossingsFixture &fixture, const CrossingsGeometry &geometry) {
    CrossingsFrameReading out;
    std::vector<std::uint8_t> crossed(fixture.points.size(), 0);
    for (std::size_t at = 0; at < fixture.near_pairs.size(); at++) {
        const CrossingsNearPair &pair = fixture.near_pairs[at];
        const CrossingsReading a_to_b = settled_reading_of(fixture, geometry, pair.a, pair.b);
        const CrossingsReading b_to_a = settled_reading_of(fixture, geometry, pair.b, pair.a);
        out.deepest = std::max(out.deepest, std::max(a_to_b.deepest, b_to_a.deepest));
        for (const std::uint32_t vertex : fixture.near_pairs[at].hits) {
            if (vertex < crossed.size())
                crossed[vertex] = 1;
        }
    }
    for (const std::uint8_t mark : crossed)
        out.hits += mark == 0 ? 0 : 1;
    return out;
}

}
