#include "eval/penetration_depth.h"

#include "eval/skinning.h"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <limits>

namespace mmdm {

namespace {

constexpr std::size_t kSlotsPerLeaf = 4;
constexpr std::size_t kStackDepth = 128;

//   How far the point is from a box, squared: the lower bound a query prunes with, so a box the point is inside costs
//   nothing. The comparison it is used in is against the square of the depth already found, because the order of two
//   non-negative numbers survives squaring and the square root does not have to be taken per node visited.
double box_distance_squared(const Vec3 &lo, const Vec3 &hi, const Vec3 &point) {
    const double x = point.x < lo.x ? static_cast<double>(lo.x) - point.x
                                    : (point.x > hi.x ? static_cast<double>(point.x) - hi.x : 0.0);
    const double y = point.y < lo.y ? static_cast<double>(lo.y) - point.y
                                    : (point.y > hi.y ? static_cast<double>(point.y) - hi.y : 0.0);
    const double z = point.z < lo.z ? static_cast<double>(lo.z) - point.z
                                    : (point.z > hi.z ? static_cast<double>(point.z) - hi.z : 0.0);
    return x * x + y * y + z * z;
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

CrossingOfPart shallowest_crossing_of(const PartMesh &mesh, const PartMesh::Node *boxes, const PlacedSlot *slots,
                                      const std::vector<Vec3> &positions, const Vec3 &point, const double ceiling) {
    CrossingOfPart best;
    if (mesh.nodes.empty())
        return best;
    //   The shallowest crossing, searched for only as far out as this pair reaches: a depth at or past the ceiling is no
    //   crossing here, so the smallest double past the ceiling is the bound the search starts from and every node is
    //   tested against it before its triangles are.
    double shallowest = std::nextafter(ceiling, std::numeric_limits<double>::infinity());
    double shallowest_squared = shallowest * shallowest;
    std::array<std::uint32_t, kStackDepth> stack{};
    std::size_t used = 0;
    stack[used++] = 0;
    while (used > 0) {
        const PartMesh::Node &node = boxes[stack[--used]];
        if (box_distance_squared(node.lo, node.hi, point) > shallowest_squared)
            continue;
        if (node.count == 0) {
            if (used + 2 <= kStackDepth) {
                stack[used++] = node.first;
                stack[used++] = node.second;
            }
            continue;
        }
        for (std::uint32_t at = node.first; at < node.first + node.count; at++) {
            const PlacedSlot &one = slots[at];
            const Vec3 to_corner = point - one.corner;
            const double towards_face = static_cast<double>(dot(to_corner, one.side));
            const double depth = -towards_face;
            if (!(depth > 0.0) || depth >= shallowest)
                continue;
            const Vec3 foot = point - one.side * static_cast<float>(towards_face);
            const Vec3 to_foot = foot - one.corner;
            const float foot_ab = dot(to_foot, one.along_ab);
            const float foot_ac = dot(to_foot, one.along_ac);
            //   A triangle's own normal is the one the asset declares at its three corners: the side a model is drawn
            //   from is the artist's, and a winding that disagrees with it is the winding that is wrong. A triangle whose
            //   three normals cancel carries no side at all, and the depth above came out negative zero for it, so it
            //   never reaches this line.
            //
            //   The foot-inside test is exact and pays two divisions, so the four products it is a quotient of are first
            //   read in float against a slack: a foot this far outside is outside however the arithmetic rounds, and only
            //   a foot near an edge is handed to the exact test. The slack is a thousand times the float error of these
            //   products, and the exact test is what decides, so no answer moves.
            const float term_b1 = one.ac_ac * foot_ab;
            const float term_b2 = one.ab_ac * foot_ac;
            const float term_c1 = one.ab_ab * foot_ac;
            const float term_c2 = one.ab_ac * foot_ab;
            const float slack = 1.0e-4f * (std::fabs(term_b1) + std::fabs(term_b2) + std::fabs(term_c1) +
                                           std::fabs(term_c2) + std::fabs(one.area_scale));
            const float along_b_float = term_b1 - term_b2;
            const float along_c_float = term_c1 - term_c2;
            if (along_b_float < -slack || along_c_float < -slack ||
                along_b_float + along_c_float > one.area_scale + slack)
                continue;
            const double along_b =
                (static_cast<double>(one.ac_ac) * foot_ab - static_cast<double>(one.ab_ac) * foot_ac) / one.area;
            const double along_c =
                (static_cast<double>(one.ab_ab) * foot_ac - static_cast<double>(one.ab_ac) * foot_ab) / one.area;
            if (!(along_b >= 0.0 && along_c >= 0.0 && along_b + along_c <= 1.0))
                continue;
            shallowest = depth;
            shallowest_squared = depth * depth;
            best.found = true;
            best.depth = depth;
            best.slot = mesh.order[at];
        }
    }
    return best;
}

//   The boxes of one part's tree over one pose, and its triangles read through that pose: the split stays the asset's,
//   the bounds and the sides are the pose's.
void place_the_part(const PartMesh &mesh, const std::vector<Vec3> &positions, const std::vector<Vec3> &normals,
                    PartMesh::Node *boxes, PlacedSlot *slots) {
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
            PlacedSlot &one = slots[at_slot];
            const std::uint32_t a = mesh.triangles[static_cast<std::size_t>(slot) * 3];
            const std::uint32_t b = mesh.triangles[static_cast<std::size_t>(slot) * 3 + 1];
            const std::uint32_t c = mesh.triangles[static_cast<std::size_t>(slot) * 3 + 2];
            one.corner = positions[a];
            one.along_ab = positions[b] - positions[a];
            one.along_ac = positions[c] - positions[a];
            one.ab_ab = dot(one.along_ab, one.along_ab);
            one.ab_ac = dot(one.along_ab, one.along_ac);
            one.ac_ac = dot(one.along_ac, one.along_ac);
            one.area = static_cast<double>(one.ab_ab) * static_cast<double>(one.ac_ac) -
                       static_cast<double>(one.ab_ac) * static_cast<double>(one.ab_ac);
            one.area_scale = static_cast<float>(one.area);
            const Vec3 facing = normals[a] + normals[b] + normals[c];
            const float facing_length = length(facing);
            one.side = facing_length > 0.0f ? facing * (1.0f / facing_length) : Vec3{0.0f, 0.0f, 0.0f};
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
double rest_depth_on(const PenetrationFacts &facts, std::uint32_t vertex, std::uint32_t part);

std::vector<PenetrationCrossing> crossings_of_one_pose(const PenetrationFacts &facts,
                                                       const std::vector<Vec3> &positions,
                                                       const std::vector<Vec3> &normals, PenetrationIndex *index,
                                                       const double radius) {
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
        boxes.place(facts, part, positions, normals);
        for (std::uint32_t vertex = 0; vertex < positions.size(); vertex++) {
            if (facts.parts.vertex_part[vertex] == part)
                continue;
            const double ceiling = radius + rest_depth_on(facts, vertex, part);
            const CrossingOfPart crossing = shallowest_crossing_of(mesh, boxes.rows_of(part), boxes.slots_of(part),
                                                                   positions, positions[vertex], ceiling);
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
    //   The baseline is the depth the rest pose itself has, with no radius over it: it is what a radius is added to, so it
    //   has to be read without one or the pair that needs the radius most would be the pair that lost its baseline.
    const std::vector<PenetrationCrossing> crossings =
        crossings_of_one_pose(*out, rest, rest_normals, nullptr, std::numeric_limits<double>::infinity());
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

//   How far a crossing reaches, in model units: a pose is asked only about the surface within this distance of a vertex,
//   measured against the depth the triangle itself is at and before the rest pose's own depth on that pair is taken off.
//   A crossing further out is not counted - it costs neither a depth nor a vertex - so the search for one never has to
//   look further than this, and a part outside it costs one box test instead of its whole tree. A constant of this
//   judgement and not a knob: no caller supplies it and no answer states it.
constexpr double kSearchRadius = 2.0;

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
    for (PenetrationCrossing one : crossings_of_one_pose(facts, positions, normals, index, kSearchRadius)) {
        one.depth -= rest_depth_on(facts, one.vertex, one.triangle_part);
        if (one.depth > 0.0)
            out.push_back(one);
    }
    return out;
}

void PenetrationIndex::open(const PenetrationFacts &facts) {
    std::size_t rows = 0;
    std::size_t placed = 0;
    for (const PartMesh &mesh : facts.meshes) {
        rows += mesh.nodes.size();
        placed += mesh.order.size();
    }
    if (start_.size() == facts.meshes.size() + 1 && nodes_.size() == rows && slots_.size() == placed)
        return;
    start_.assign(facts.meshes.size() + 1, 0);
    placed_start_.assign(facts.meshes.size() + 1, 0);
    for (std::size_t part = 0; part < facts.meshes.size(); part++) {
        start_[part + 1] = start_[part] + facts.meshes[part].nodes.size();
        placed_start_[part + 1] = placed_start_[part] + facts.meshes[part].order.size();
    }
    nodes_.assign(rows, PartMesh::Node{});
    slots_.assign(placed, PlacedSlot{});
}

void PenetrationIndex::place(const PenetrationFacts &facts, std::uint32_t part, const std::vector<Vec3> &positions,
                             const std::vector<Vec3> &normals) {
    if (part >= facts.meshes.size() || start_.size() != facts.meshes.size() + 1)
        return;
    place_the_part(facts.meshes[part], positions, normals, nodes_.data() + start_[part],
                   slots_.data() + placed_start_[part]);
}

void PenetrationIndex::place_all(const PenetrationFacts &facts, const std::vector<Vec3> &positions,
                                 const std::vector<Vec3> &normals) {
    for (std::uint32_t part = 0; part < facts.meshes.size(); part++)
        place(facts, part, positions, normals);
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
    const double ceiling = kSearchRadius + rest_depth_on(facts, vertex, part);
    const CrossingOfPart crossing =
        shallowest_crossing_of(mesh, index.rows_of(part), index.slots_of(part), positions, positions[vertex], ceiling);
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
