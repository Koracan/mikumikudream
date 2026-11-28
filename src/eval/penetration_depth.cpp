#include "eval/penetration_depth.h"

#include "eval/skinning.h"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>

namespace mmdm {

namespace {

constexpr std::size_t kSlotsPerLeaf = 4;
constexpr std::size_t kStackDepth = 128;

//   How far the point is from a box: the lower bound a query prunes with, so a box the point is inside costs nothing.
double box_distance(const Vec3 &lo, const Vec3 &hi, const Vec3 &point) {
    const double x = point.x < lo.x ? static_cast<double>(lo.x) - point.x
                                    : (point.x > hi.x ? static_cast<double>(point.x) - hi.x : 0.0);
    const double y = point.y < lo.y ? static_cast<double>(lo.y) - point.y
                                    : (point.y > hi.y ? static_cast<double>(point.y) - hi.y : 0.0);
    const double z = point.z < lo.z ? static_cast<double>(lo.z) - point.z
                                    : (point.z > hi.z ? static_cast<double>(point.z) - hi.z : 0.0);
    return std::sqrt(x * x + y * y + z * z);
}

//   The point of the triangle nearest to p, whether that is the plane foot or a point of an edge or a corner.
Vec3 closest_point_on_triangle(const Vec3 &a, const Vec3 &b, const Vec3 &c, const Vec3 &p) {
    const Vec3 ab = b - a;
    const Vec3 ac = c - a;
    const Vec3 ap = p - a;
    const double d1 = dot(ab, ap);
    const double d2 = dot(ac, ap);
    if (d1 <= 0.0 && d2 <= 0.0)
        return a;
    const Vec3 bp = p - b;
    const double d3 = dot(ab, bp);
    const double d4 = dot(ac, bp);
    if (d3 >= 0.0 && d4 <= d3)
        return b;
    const double vc = d1 * d4 - d3 * d2;
    if (vc <= 0.0 && d1 >= 0.0 && d3 <= 0.0) {
        const double v = d1 / (d1 - d3);
        return a + ab * static_cast<float>(v);
    }
    const Vec3 cp = p - c;
    const double d5 = dot(ab, cp);
    const double d6 = dot(ac, cp);
    if (d6 >= 0.0 && d5 <= d6)
        return c;
    const double vb = d5 * d2 - d1 * d6;
    if (vb <= 0.0 && d2 >= 0.0 && d6 <= 0.0) {
        const double w = d2 / (d2 - d6);
        return a + ac * static_cast<float>(w);
    }
    const double va = d3 * d6 - d5 * d4;
    if (va <= 0.0 && (d4 - d3) >= 0.0 && (d5 - d6) >= 0.0) {
        const double w = (d4 - d3) / ((d4 - d3) + (d5 - d6));
        return b + (c - b) * static_cast<float>(w);
    }
    const double denominator = va + vb + vc;
    if (denominator == 0.0)
        return a;
    const double v = vb / denominator;
    const double w = vc / denominator;
    return a + ab * static_cast<float>(v) + ac * static_cast<float>(w);
}

PenetrationTier tier_of(bool vertex_soft, bool face_soft) {
    if (vertex_soft)
        return PenetrationTier::SoftToSoft;
    return face_soft ? PenetrationTier::HardToSoft : PenetrationTier::HardToHard;
}

//   The nearest triangle of one part and the side of its face the point stands on, which is the whole of the signed
//   distance: the distance to the nearest point of the surface, positive when the point is behind the face it is nearest.
struct NearestTriangle {
    bool found = false;
    double distance = 0.0;
    bool behind = false;
    std::uint32_t slot = 0;
};

NearestTriangle nearest_triangle_of(const PartMesh &mesh, const std::vector<PartMesh::Node> &boxes,
                                    const std::vector<Vec3> &positions, const Vec3 &point) {
    NearestTriangle best;
    if (mesh.nodes.empty())
        return best;
    double nearest = std::numeric_limits<double>::infinity();
    std::array<std::uint32_t, kStackDepth> stack{};
    std::size_t used = 0;
    stack[used++] = 0;
    while (used > 0) {
        const PartMesh::Node &node = boxes[stack[--used]];
        if (box_distance(node.lo, node.hi, point) >= nearest)
            continue;
        if (node.count == 0) {
            if (used + 2 <= kStackDepth) {
                stack[used++] = node.first;
                stack[used++] = node.second;
            }
            continue;
        }
        for (std::uint32_t at = node.first; at < node.first + node.count; at++) {
            const std::uint32_t slot = mesh.order[at];
            const std::uint32_t a = mesh.triangles[static_cast<std::size_t>(slot) * 3];
            const std::uint32_t b = mesh.triangles[static_cast<std::size_t>(slot) * 3 + 1];
            const std::uint32_t c = mesh.triangles[static_cast<std::size_t>(slot) * 3 + 2];
            const Vec3 corner_a = positions[a];
            const Vec3 corner_b = positions[b];
            const Vec3 corner_c = positions[c];
            //   MMD's front face is clockwise, so the normal a triangle's own winding gives points away from the side
            //   the model is drawn from: the two cross products are this file's one place that convention is written.
            const Vec3 across = cross(corner_c - corner_a, corner_b - corner_a);
            const float across_length = length(across);
            if (!(across_length > 0.0f))
                continue;
            const Vec3 nearest_point = closest_point_on_triangle(corner_a, corner_b, corner_c, point);
            const Vec3 offset = point - nearest_point;
            const double distance = std::sqrt(static_cast<double>(dot(offset, offset)));
            if (distance >= nearest)
                continue;
            nearest = distance;
            best.found = true;
            best.distance = distance;
            best.slot = slot;
            best.behind = dot(point - corner_a, across) < 0.0f;
        }
    }
    return best;
}

//   The boxes of one part's tree over one pose: the split stays the asset's, the bounds are the pose's.
void place_the_boxes(const PartMesh &mesh, const std::vector<Vec3> &positions, std::vector<PartMesh::Node> *boxes) {
    boxes->assign(mesh.nodes.begin(), mesh.nodes.end());
    for (std::size_t at = boxes->size(); at-- > 0;) {
        PartMesh::Node &node = (*boxes)[at];
        if (node.count == 0) {
            const PartMesh::Node &left = (*boxes)[node.first];
            const PartMesh::Node &right = (*boxes)[node.second];
            node.lo =
                Vec3{std::min(left.lo.x, right.lo.x), std::min(left.lo.y, right.lo.y), std::min(left.lo.z, right.lo.z)};
            node.hi =
                Vec3{std::max(left.hi.x, right.hi.x), std::max(left.hi.y, right.hi.y), std::max(left.hi.z, right.hi.z)};
            continue;
        }
        Vec3 lo;
        Vec3 hi;
        bool first_corner = true;
        for (std::uint32_t at_slot = node.first; at_slot < node.first + node.count; at_slot++) {
            const std::uint32_t slot = mesh.order[at_slot];
            for (std::size_t corner = 0; corner < 3; corner++) {
                const Vec3 &position = positions[mesh.triangles[static_cast<std::size_t>(slot) * 3 + corner]];
                if (first_corner) {
                    lo = position;
                    hi = position;
                    first_corner = false;
                    continue;
                }
                lo.x = std::min(lo.x, position.x);
                lo.y = std::min(lo.y, position.y);
                lo.z = std::min(lo.z, position.z);
                hi.x = std::max(hi.x, position.x);
                hi.y = std::max(hi.y, position.y);
                hi.z = std::max(hi.z, position.z);
            }
        }
        node.lo = lo;
        node.hi = hi;
    }
}

//   Every (vertex, part) the given positions press into, in part order and then in vertex order.
std::vector<PenetrationCrossing> crossings_of_positions(const PenetrationFacts &facts,
                                                        const std::vector<Vec3> &positions) {
    std::vector<PenetrationCrossing> out;
    if (positions.size() != facts.parts.vertex_part.size())
        return out;
    std::vector<PartMesh::Node> boxes;
    for (std::uint32_t part = 0; part < facts.meshes.size(); part++) {
        const PartMesh &mesh = facts.meshes[part];
        if (mesh.nodes.empty())
            continue;
        place_the_boxes(mesh, positions, &boxes);
        for (std::uint32_t vertex = 0; vertex < positions.size(); vertex++) {
            if (facts.parts.vertex_part[vertex] == part)
                continue;
            const NearestTriangle nearest = nearest_triangle_of(mesh, boxes, positions, positions[vertex]);
            if (!nearest.found || !nearest.behind || !(nearest.distance > 0.0))
                continue;
            const bool vertex_soft = facts.parts.vertex_is_soft[vertex] != 0;
            const bool face_soft = mesh.soft[nearest.slot] != 0;
            out.push_back(PenetrationCrossing{vertex, facts.parts.vertex_part[vertex], part,
                                              tier_of(vertex_soft, face_soft), nearest.distance});
        }
    }
    return out;
}

//   The slot each leaf position holds, in the order a median split of the boxes leaves them: one arrangement of the
//   triangles, decided on the rest pose so that every later pose is queried by the same tree.
std::uint32_t split_the_slots(PartMesh *mesh, const std::vector<Vec3> &centroids, std::size_t from, std::size_t to) {
    const std::uint32_t self = static_cast<std::uint32_t>(mesh->nodes.size());
    mesh->nodes.push_back(PartMesh::Node{});
    if (to - from <= kSlotsPerLeaf) {
        mesh->nodes[self].first = static_cast<std::uint32_t>(from);
        mesh->nodes[self].count = static_cast<std::uint32_t>(to - from);
        return self;
    }
    Vec3 lo = centroids[mesh->order[from]];
    Vec3 hi = lo;
    for (std::size_t at = from + 1; at < to; at++) {
        const Vec3 &centroid = centroids[mesh->order[at]];
        lo.x = std::min(lo.x, centroid.x);
        lo.y = std::min(lo.y, centroid.y);
        lo.z = std::min(lo.z, centroid.z);
        hi.x = std::max(hi.x, centroid.x);
        hi.y = std::max(hi.y, centroid.y);
        hi.z = std::max(hi.z, centroid.z);
    }
    const Vec3 span = hi - lo;
    const int axis = (span.x >= span.y && span.x >= span.z) ? 0 : (span.y >= span.z ? 1 : 2);
    const std::size_t middle = from + (to - from) / 2;
    const auto middle_on = [&centroids, axis](std::uint32_t one, std::uint32_t other) {
        const Vec3 &a = centroids[one];
        const Vec3 &b = centroids[other];
        return axis == 0 ? a.x < b.x : (axis == 1 ? a.y < b.y : a.z < b.z);
    };
    std::nth_element(mesh->order.begin() + static_cast<std::ptrdiff_t>(from),
                     mesh->order.begin() + static_cast<std::ptrdiff_t>(middle),
                     mesh->order.begin() + static_cast<std::ptrdiff_t>(to), middle_on);
    const std::uint32_t first = split_the_slots(mesh, centroids, from, middle);
    const std::uint32_t second = split_the_slots(mesh, centroids, middle, to);
    mesh->nodes[self].first = first;
    mesh->nodes[self].count = 0;
    mesh->nodes[self].second = second;
    return self;
}

//   One part's triangles, read off the run of indices its material names, and the tree over them.
void build_the_part_meshes(const ModelAsset &asset, PenetrationFacts *out) {
    out->meshes.assign(asset.materials.size(), PartMesh{});
    std::size_t at = 0;
    for (std::size_t material = 0; material < asset.materials.size(); material++) {
        PartMesh &mesh = out->meshes[material];
        const std::size_t end =
            std::min(at + static_cast<std::size_t>(asset.materials[material].vertex_index_count), asset.indices.size());
        for (; at + 3 <= end; at += 3) {
            const std::uint32_t a = asset.indices[at];
            const std::uint32_t b = asset.indices[at + 1];
            const std::uint32_t c = asset.indices[at + 2];
            if (a >= asset.vertices.size() || b >= asset.vertices.size() || c >= asset.vertices.size())
                continue;
            mesh.triangles.push_back(a);
            mesh.triangles.push_back(b);
            mesh.triangles.push_back(c);
            const bool soft = out->parts.vertex_is_soft[a] != 0 || out->parts.vertex_is_soft[b] != 0 ||
                              out->parts.vertex_is_soft[c] != 0;
            mesh.soft.push_back(soft ? 1 : 0);
        }
        at = end;
    }
    for (PartMesh &mesh : out->meshes) {
        const std::size_t slots = mesh.triangles.size() / 3;
        mesh.order.resize(slots);
        for (std::size_t slot = 0; slot < slots; slot++)
            mesh.order[slot] = static_cast<std::uint32_t>(slot);
        mesh.nodes.clear();
        if (slots == 0)
            continue;
        std::vector<Vec3> centroids(slots);
        for (std::size_t slot = 0; slot < slots; slot++) {
            const Vec3 &a = asset.vertices[mesh.triangles[slot * 3]].origin;
            const Vec3 &b = asset.vertices[mesh.triangles[slot * 3 + 1]].origin;
            const Vec3 &c = asset.vertices[mesh.triangles[slot * 3 + 2]].origin;
            centroids[slot] = Vec3{(a.x + b.x + c.x) / 3.0f, (a.y + b.y + c.y) / 3.0f, (a.z + b.z + c.z) / 3.0f};
        }
        mesh.nodes.reserve(slots * 2 / kSlotsPerLeaf + 2);
        split_the_slots(&mesh, centroids, 0, slots);
    }
}

//   The depth the rest pose already has on every pair it crosses: the same judgement run on the asset's own bind pose,
//   which is a function of the asset and of nothing else, so it is computed once with the rest of these facts.
void note_the_rest_depths(const ModelAsset &asset, PenetrationFacts *out) {
    const std::size_t vertices = asset.vertices.size();
    out->rest_start.assign(vertices + 1, 0);
    out->rest.clear();
    if (vertices == 0)
        return;
    //   At the bind pose every bone's world is its bind world, so every skinning matrix is the identity and the two
    //   streams the renderer's one formula reads are the identity rows plus a zero weight for each morph.
    std::vector<Mat4> worlds(asset.skeleton.bones.size() + 1);
    std::vector<float> no_weights(asset.morphs.size(), 0.0f);
    std::vector<Vec3> rest;
    skin_vertices(asset, worlds, no_weights, rest, nullptr);
    const std::vector<PenetrationCrossing> crossings = crossings_of_positions(*out, rest);
    for (const PenetrationCrossing &one : crossings)
        out->rest_start[one.vertex + 1] += 1;
    for (std::size_t vertex = 0; vertex < vertices; vertex++)
        out->rest_start[vertex + 1] += out->rest_start[vertex];
    out->rest.resize(out->rest_start[vertices]);
    std::vector<std::uint32_t> cursor(out->rest_start.begin(), out->rest_start.end() - 1);
    for (const PenetrationCrossing &one : crossings)
        out->rest[cursor[one.vertex]++] = RestDepth{one.triangle_part, one.depth};
}

double rest_depth_on(const PenetrationFacts &facts, std::uint32_t vertex, std::uint32_t part) {
    if (vertex + 1 >= facts.rest_start.size())
        return 0.0;
    for (std::uint32_t at = facts.rest_start[vertex]; at < facts.rest_start[vertex + 1]; at++) {
        if (facts.rest[at].part == part)
            return facts.rest[at].depth;
    }
    return 0.0;
}

const char *const kTierNames[] = {"hard_to_hard", "hard_to_soft", "soft_to_soft"};

}

const char *penetration_tier_name(PenetrationTier tier) {
    const std::size_t at = static_cast<std::size_t>(tier);
    return at < static_cast<std::size_t>(PenetrationTier::kCount) ? kTierNames[at] : kTierNames[0];
}

void derive_penetration_facts(const ModelAsset &asset, PenetrationFacts *out) {
    derive_penetration_parts(asset, &out->parts);
    build_the_part_meshes(asset, out);
    note_the_rest_depths(asset, out);
}

long long bytes_of_penetration_facts(const PenetrationFacts &facts) {
    long long bytes = static_cast<long long>(
        facts.parts.vertex_part.size() * sizeof(std::uint32_t) +
        facts.parts.vertex_is_soft.size() * sizeof(std::uint8_t) +
        facts.parts.vertex_bone.size() * sizeof(std::int32_t) + facts.parts.bone_part.size() * sizeof(std::uint32_t) +
        facts.parts.bone_vertex_start.size() * sizeof(std::uint32_t) +
        facts.parts.bone_vertices.size() * sizeof(std::uint32_t) + facts.rest_start.size() * sizeof(std::uint32_t) +
        facts.rest.size() * sizeof(RestDepth));
    for (const PartMesh &mesh : facts.meshes) {
        bytes += static_cast<long long>(
            mesh.triangles.size() * sizeof(std::uint32_t) + mesh.order.size() * sizeof(std::uint32_t) +
            mesh.nodes.size() * sizeof(PartMesh::Node) + mesh.soft.size() * sizeof(std::uint8_t));
    }
    return bytes;
}

std::vector<PenetrationCrossing> penetration_crossings_of(const PenetrationFacts &facts,
                                                          const std::vector<Vec3> &positions) {
    std::vector<PenetrationCrossing> out;
    for (PenetrationCrossing one : crossings_of_positions(facts, positions)) {
        one.depth -= rest_depth_on(facts, one.vertex, one.triangle_part);
        if (one.depth > 0.0)
            out.push_back(one);
    }
    return out;
}

}
