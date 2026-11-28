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

PenetrationTier tier_of(bool vertex_soft, bool face_soft) {
    if (vertex_soft)
        return PenetrationTier::SoftToSoft;
    return face_soft ? PenetrationTier::HardToSoft : PenetrationTier::HardToHard;
}

//   The shallowest crossing one point has into one part: the smallest positive distance to a triangle whose own side the
//   point stands behind and whose inside the point's foot falls in.
struct CrossingOfPart {
    bool found = false;
    double depth = 0.0;
    std::uint32_t slot = 0;
};

//   Whether the foot of p on the triangle's plane falls inside the triangle: a foot on an edge or a corner is inside it,
//   because an edge two triangles share must not become a hole in the surface.
bool a_foot_falls_inside(const Vec3 &a, const Vec3 &b, const Vec3 &c, const Vec3 &foot) {
    const Vec3 along_ab = b - a;
    const Vec3 along_ac = c - a;
    const Vec3 to_foot = foot - a;
    const double ab_ab = dot(along_ab, along_ab);
    const double ab_ac = dot(along_ab, along_ac);
    const double ac_ac = dot(along_ac, along_ac);
    const double foot_ab = dot(to_foot, along_ab);
    const double foot_ac = dot(to_foot, along_ac);
    const double area = ab_ab * ac_ac - ab_ac * ab_ac;
    if (!(area != 0.0))
        return false;
    const double along_b = (ac_ac * foot_ab - ab_ac * foot_ac) / area;
    const double along_c = (ab_ab * foot_ac - ab_ac * foot_ab) / area;
    return along_b >= 0.0 && along_c >= 0.0 && along_b + along_c <= 1.0;
}

CrossingOfPart shallowest_crossing_of(const PartMesh &mesh, const PartMesh::Node *boxes,
                                      const std::vector<Vec3> &positions, const std::vector<Vec3> &normals,
                                      const Vec3 &point) {
    CrossingOfPart best;
    if (mesh.nodes.empty())
        return best;
    double shallowest = std::numeric_limits<double>::infinity();
    std::array<std::uint32_t, kStackDepth> stack{};
    std::size_t used = 0;
    stack[used++] = 0;
    while (used > 0) {
        const PartMesh::Node &node = boxes[stack[--used]];
        if (box_distance(node.lo, node.hi, point) >= shallowest)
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
            //   A triangle's own normal is the one the asset declares at its three corners: the side a model is drawn
            //   from is the artist's, and a winding that disagrees with it is the winding that is wrong.
            const Vec3 facing = normals[a] + normals[b] + normals[c];
            const float facing_length = length(facing);
            if (!(facing_length > 0.0f))
                continue;
            const Vec3 side = facing * (1.0f / facing_length);
            const double towards_face = dot(point - positions[a], side);
            const double depth = -towards_face;
            if (!(depth > 0.0) || depth >= shallowest)
                continue;
            const Vec3 foot = point - side * static_cast<float>(towards_face);
            if (!a_foot_falls_inside(positions[a], positions[b], positions[c], foot))
                continue;
            shallowest = depth;
            best.found = true;
            best.depth = depth;
            best.slot = slot;
        }
    }
    return best;
}

//   The boxes of one part's tree over one pose: the split stays the asset's, the bounds are the pose's.
void place_the_boxes(const PartMesh &mesh, const std::vector<Vec3> &positions, PartMesh::Node *boxes) {
    if (mesh.nodes.empty())
        return;
    std::copy(mesh.nodes.begin(), mesh.nodes.end(), boxes);
    for (std::size_t at = mesh.nodes.size(); at-- > 0;) {
        PartMesh::Node &node = boxes[at];
        if (node.count == 0) {
            const PartMesh::Node &left = boxes[node.first];
            const PartMesh::Node &right = boxes[node.second];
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

//   Every (vertex, part) the given pose presses into, in part order and then in vertex order.
std::vector<PenetrationCrossing> crossings_of_one_pose(const PenetrationFacts &facts,
                                                       const std::vector<Vec3> &positions,
                                                       const std::vector<Vec3> &normals, PenetrationIndex *index) {
    std::vector<PenetrationCrossing> out;
    if (positions.size() != facts.parts.vertex_part.size() || normals.size() != positions.size())
        return out;
    PenetrationIndex built_here;
    PenetrationIndex &boxes = index != nullptr ? *index : built_here;
    boxes.open(facts);
    for (std::uint32_t part = 0; part < facts.meshes.size(); part++) {
        const PartMesh &mesh = facts.meshes[part];
        if (mesh.nodes.empty())
            continue;
        boxes.place(facts, part, positions);
        for (std::uint32_t vertex = 0; vertex < positions.size(); vertex++) {
            if (facts.parts.vertex_part[vertex] == part)
                continue;
            const CrossingOfPart crossing =
                shallowest_crossing_of(mesh, boxes.rows_of(part), positions, normals, positions[vertex]);
            if (!crossing.found)
                continue;
            const bool vertex_soft = facts.parts.vertex_is_soft[vertex] != 0;
            const bool face_soft = mesh.soft[crossing.slot] != 0;
            out.push_back(PenetrationCrossing{vertex, facts.parts.vertex_part[vertex], part,
                                              tier_of(vertex_soft, face_soft), crossing.depth});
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
    //   streams the renderer's one formula reads are the identity rows plus a zero weight for each morph. That pose turns
    //   no normal, so the vectors this judgement sides a triangle by there are the asset's own declared ones, and they
    //   are what the rest pose is judged on from the other end as well.
    std::vector<Mat4> worlds(asset.skeleton.bones.size() + 1);
    std::vector<float> no_weights(asset.morphs.size(), 0.0f);
    std::vector<Vec3> rest;
    skin_vertices(asset, worlds, no_weights, rest, nullptr);
    std::vector<Vec3> rest_normals;
    for (const Vertex &vertex : asset.vertices)
        rest_normals.push_back(vertex.normal);
    const std::vector<PenetrationCrossing> crossings = crossings_of_one_pose(*out, rest, rest_normals, nullptr);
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
                                                          const std::vector<Vec3> &positions,
                                                          const std::vector<Vec3> &normals, PenetrationIndex *index) {
    std::vector<PenetrationCrossing> out;
    for (PenetrationCrossing one : crossings_of_one_pose(facts, positions, normals, index)) {
        one.depth -= rest_depth_on(facts, one.vertex, one.triangle_part);
        if (one.depth > 0.0)
            out.push_back(one);
    }
    return out;
}

void PenetrationIndex::open(const PenetrationFacts &facts) {
    std::size_t rows = 0;
    for (const PartMesh &mesh : facts.meshes)
        rows += mesh.nodes.size();
    if (start_.size() == facts.meshes.size() + 1 && nodes_.size() == rows)
        return;
    start_.assign(facts.meshes.size() + 1, 0);
    for (std::size_t part = 0; part < facts.meshes.size(); part++)
        start_[part + 1] = start_[part] + facts.meshes[part].nodes.size();
    nodes_.assign(rows, PartMesh::Node{});
}

void PenetrationIndex::place(const PenetrationFacts &facts, std::uint32_t part, const std::vector<Vec3> &positions) {
    if (part >= facts.meshes.size() || start_.size() != facts.meshes.size() + 1)
        return;
    place_the_boxes(facts.meshes[part], positions, nodes_.data() + start_[part]);
}

void PenetrationIndex::place_all(const PenetrationFacts &facts, const std::vector<Vec3> &positions) {
    for (std::uint32_t part = 0; part < facts.meshes.size(); part++)
        place(facts, part, positions);
}

bool penetration_crossing_between(const PenetrationFacts &facts, const PenetrationIndex &index, std::uint32_t vertex,
                                  std::uint32_t part, const std::vector<Vec3> &positions,
                                  const std::vector<Vec3> &normals, PenetrationCrossing *out) {
    if (vertex >= positions.size() || normals.size() != positions.size() || part >= facts.meshes.size())
        return false;
    //   A vertex no material's triangle reaches carries no part, so it is a vertex of every part pair there is; only the
    //   part a vertex is filed under is left out, which is the one pair no part pair covers.
    if (facts.parts.vertex_part[vertex] == part)
        return false;
    const PartMesh &mesh = facts.meshes[part];
    if (mesh.nodes.empty())
        return false;
    const CrossingOfPart crossing =
        shallowest_crossing_of(mesh, index.rows_of(part), positions, normals, positions[vertex]);
    if (!crossing.found)
        return false;
    const double depth = crossing.depth - rest_depth_on(facts, vertex, part);
    if (!(depth > 0.0))
        return false;
    if (out != nullptr) {
        const bool vertex_soft = facts.parts.vertex_is_soft[vertex] != 0;
        const bool face_soft = mesh.soft[crossing.slot] != 0;
        *out =
            PenetrationCrossing{vertex, facts.parts.vertex_part[vertex], part, tier_of(vertex_soft, face_soft), depth};
    }
    return true;
}

}
