#include "eval/penetration_depth.h"

#include "eval/penetration_cells.h"
#include "eval/skinning.h"

#include <algorithm>
#include <cstddef>
#include <cstdlib>
#include <limits>

namespace mmdm {

namespace {

constexpr std::size_t kSlotsPerLeaf = 4;

PenetrationTier tier_of(bool vertex_soft, bool face_soft) {
    if (vertex_soft)
        return PenetrationTier::SoftToSoft;
    return face_soft ? PenetrationTier::HardToSoft : PenetrationTier::HardToHard;
}

//   Which side of a triangle is its inside: the depth is the distance to the triangle's own plane, and the three
//   declared normals say which of the two sides of that plane the artist draws the surface from. A sum that leans
//   against the plane's normal reverses the side and nothing else - a sum that cancels leaves the triangle with no
//   inside at all, and a triangle with no plane (its two edges parallel) has none either.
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

//   The boxes of one part's tree over one pose, and its triangles read through that pose: the split stays the asset's,
//   the bounds and the sides are the pose's.
void place_the_part(const PartMesh &mesh, const std::vector<Vec3> &positions, const std::vector<Vec3> &normals,
                    PlacedSlot *slots) {
    for (std::size_t at = 0; at < mesh.order.size(); at++) {
        const std::uint32_t slot = mesh.order[at];
        PlacedSlot &one = slots[at];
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
        one.side = the_side_of_a_triangle(one.along_ab, one.along_ac, normals[a], normals[b], normals[c]);
    }
}

}

//   Every (vertex, part) the given pose presses into, in part order and then in vertex order, read through a cut the
//   caller keeps.
std::vector<PenetrationCrossing>
penetration_crossings_with_cells(const PenetrationFacts &facts, const PenetrationIndex &placed, PenetrationCells &cells,
                                 const std::vector<Vec3> &positions, const double radius,
                                 const std::vector<std::uint8_t> *may_move) {
    std::vector<PenetrationCrossing> out;
    if (positions.size() != facts.parts.vertex_part.size())
        return out;
    cells.build(facts, placed, positions, radius, may_move);
    const PenetrationGrid &grid = cells.grid();
    for (std::uint32_t cell = 0; cell < grid.cells; cell++) {
        std::uint32_t parts = 0;
        const std::uint32_t *holding = cells.parts_of(cell, &parts);
        if (parts == 0)
            continue;
        std::uint32_t standing = 0;
        const std::uint32_t *vertices = cells.vertices_of(cell, &standing);
        for (std::uint32_t one = 0; one < parts; one++) {
            const std::uint32_t part = holding[one];
            std::uint32_t count = 0;
            const std::uint32_t *ats = cells.slots_of(cell, part, &count);
            if (count == 0)
                continue;
            const PartMesh &mesh = facts.meshes[part];
            const PlacedSlot *slots = placed.slots_of(part);
            for (std::uint32_t at = 0; at < standing; at++) {
                const std::uint32_t vertex = vertices[at];
                if (facts.parts.vertex_part[vertex] == part)
                    continue;
                const double ceiling = radius + rest_depth_on(facts, vertex, part);
                const ShallowestCrossing crossing =
                    shallowest_crossing_of_cell(mesh, slots, ats, count, positions[vertex], ceiling);
                if (!crossing.found)
                    continue;
                const bool vertex_soft = facts.parts.vertex_is_soft[vertex] != 0;
                const bool face_soft = mesh.soft[crossing.slot] != 0;
                out.push_back(PenetrationCrossing{vertex, facts.parts.vertex_part[vertex], part,
                                                  tier_of(vertex_soft, face_soft), crossing.depth});
            }
        }
    }
    //   The cells are walked in their own order; an answer is in part order and then in vertex order.
    std::sort(out.begin(), out.end(), [](const PenetrationCrossing &one, const PenetrationCrossing &other) {
        return one.triangle_part != other.triangle_part ? one.triangle_part < other.triangle_part
                                                        : one.vertex < other.vertex;
    });
    return out;
}

std::vector<PenetrationCrossing> crossings_of_one_pose(const PenetrationFacts &facts,
                                                       const std::vector<Vec3> &positions,
                                                       const std::vector<Vec3> &normals, PenetrationIndex *index,
                                                       const double radius) {
    std::vector<PenetrationCrossing> out;
    if (positions.size() != facts.parts.vertex_part.size() || normals.size() != positions.size())
        return out;
    PenetrationIndex built_here;
    PenetrationIndex &placed = index != nullptr ? *index : built_here;
    placed.open(facts);
    placed.place_all(facts, positions, normals);
    PenetrationCells cells;
    return penetration_crossings_with_cells(facts, placed, cells, positions, radius);
}

namespace {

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
    //   The baseline is the depth the rest pose itself has, with no radius over it: it is what a radius is added to, so
    //   it has to be read without one or the pair that needs the radius most would be the pair that lost its baseline.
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
    for (PenetrationCrossing one : crossings_of_one_pose(facts, positions, normals, index, kPenetrationSearchRadius)) {
        one.depth -= rest_depth_on(facts, one.vertex, one.triangle_part);
        if (one.depth > kPenetrationDepthFloor)
            out.push_back(one);
    }
    return out;
}

void PenetrationIndex::open(const PenetrationFacts &facts) {
    std::size_t placed = 0;
    for (const PartMesh &mesh : facts.meshes)
        placed += mesh.order.size();
    if (placed_start_.size() == facts.meshes.size() + 1 && slots_.size() == placed)
        return;
    placed_start_.assign(facts.meshes.size() + 1, 0);
    for (std::size_t part = 0; part < facts.meshes.size(); part++)
        placed_start_[part + 1] = placed_start_[part] + facts.meshes[part].order.size();
    slots_.assign(placed, PlacedSlot{});
}

void PenetrationIndex::place(const PenetrationFacts &facts, std::uint32_t part, const std::vector<Vec3> &positions,
                             const std::vector<Vec3> &normals) {
    if (part >= facts.meshes.size() || placed_start_.size() != facts.meshes.size() + 1)
        return;
    place_the_part(facts.meshes[part], positions, normals, slots_.data() + placed_start_[part]);
}

void PenetrationIndex::place_all(const PenetrationFacts &facts, const std::vector<Vec3> &positions,
                                 const std::vector<Vec3> &normals) {
    for (std::uint32_t part = 0; part < facts.meshes.size(); part++)
        place(facts, part, positions, normals);
}

void place_one_slot(const PenetrationFacts &facts, PenetrationIndex *index, std::uint32_t part, std::uint32_t at,
                    const std::vector<Vec3> &positions, const std::vector<Vec3> &normals) {
    if (index == nullptr || part >= facts.meshes.size() || at >= facts.meshes[part].order.size())
        return;
    const PartMesh &mesh = facts.meshes[part];
    PlacedSlot &one = index->slots_to_place(part)[at];
    const std::uint32_t slot = mesh.order[at];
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
    one.side = the_side_of_a_triangle(one.along_ab, one.along_ac, normals[a], normals[b], normals[c]);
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
bool penetration_depth_of_slot(const PlacedSlot &one, const Vec3 &point, double bound, double *depth) {
    const Vec3 to_corner = point - one.corner;
    const double towards_face = static_cast<double>(dot(to_corner, one.side));
    const double found = -towards_face;
    //   The bound is the ceiling itself and it is closed: a triangle exactly at the ceiling is outside it, so a
    //   caller that starts from the smallest double past the ceiling keeps the triangle that lands exactly on it.
    if (!(found > 0.0) || found >= bound)
        return false;
    const Vec3 foot = point - one.side * static_cast<float>(towards_face);
    const Vec3 to_foot = foot - one.corner;
    const float foot_ab = dot(to_foot, one.along_ab);
    const float foot_ac = dot(to_foot, one.along_ac);
    //   A triangle's own normal is the one the asset declares at its three corners: the side a model is drawn from is the
    //   artist's, and a winding that disagrees with it is the winding that is wrong. A triangle whose three normals cancel
    //   carries no side at all, and the depth above came out negative zero for it, so it never reaches this line.
    //
    //   The foot-inside test is exact and pays two divisions, so the four products it is a quotient of are first read in
    //   float against a slack: a foot this far outside is outside however the arithmetic rounds, and only a foot near an
    //   edge is handed to the exact test. The slack is a thousand times the float error of these products, and the exact
    //   test is what decides, so no answer moves.
    const float term_b1 = one.ac_ac * foot_ab;
    const float term_b2 = one.ab_ac * foot_ac;
    const float term_c1 = one.ab_ab * foot_ac;
    const float term_c2 = one.ab_ac * foot_ab;
    const float slack = 1.0e-4f * (std::fabs(term_b1) + std::fabs(term_b2) + std::fabs(term_c1) + std::fabs(term_c2) +
                                   std::fabs(one.area_scale));
    const float along_b_float = term_b1 - term_b2;
    const float along_c_float = term_c1 - term_c2;
    if (along_b_float < -slack || along_c_float < -slack || along_b_float + along_c_float > one.area_scale + slack)
        return false;
    const double along_b =
        (static_cast<double>(one.ac_ac) * foot_ab - static_cast<double>(one.ab_ac) * foot_ac) / one.area;
    const double along_c =
        (static_cast<double>(one.ab_ab) * foot_ac - static_cast<double>(one.ab_ac) * foot_ab) / one.area;
    if (!(along_b >= 0.0 && along_c >= 0.0 && along_b + along_c <= 1.0))
        return false;
    *depth = found;
    return true;
}

ShallowestCrossing shallowest_crossing_of_cell(const PartMesh &mesh, const PlacedSlot *slots, const std::uint32_t *ats,
                                               std::uint32_t count, const Vec3 &point, double ceiling) {
    ShallowestCrossing best;
    if (count == 0)
        return best;
    //   The search starts from the smallest double past the ceiling and tightens on every hit, so the winner is the
    //   shallowest triangle of the run and the first of two equally shallow ones, which is the order the run is in.
    double shallowest = std::nextafter(ceiling, std::numeric_limits<double>::infinity());
    for (std::uint32_t at = 0; at < count; at++) {
        double depth = 0.0;
        if (!penetration_depth_of_slot(slots[ats[at]], point, shallowest, &depth))
            continue;
        shallowest = depth;
        best.found = true;
        best.depth = depth;
        best.slot = mesh.order[ats[at]];
    }
    return best;
}

}
