#pragma once

#include "core/math.h"
#include "core/model_asset.h"
#include "eval/penetration_parts.h"

#include <cstdint>
#include <vector>

namespace mmdm {

//   One part's own triangles and the tree of boxes over them: the whole of the geometry index this layer keeps, one per
//   part, built once per asset version. The tree's split is decided on the rest pose, which is the asset's, and its boxes
//   are placed over whichever pose is being judged, so one index serves every candidate of every frame.
struct PartMesh {
    struct Node {
        Vec3 lo, hi;
        //   A leaf names the run of slots it covers by first and count; a node whose count is zero names two children.
        std::uint32_t first = 0;
        std::uint32_t count = 0;
        std::uint32_t second = 0;
    };
    //   The triangles, three vertex indices each, in the slots a leaf run names.
    std::vector<std::uint32_t> triangles;
    //   The slot each leaf position holds, so the tree is a permutation of the slots and never a second copy of them.
    std::vector<std::uint32_t> order;
    std::vector<Node> nodes;
    //   One row per slot: whether any one of that triangle's three corners is soft.
    std::vector<std::uint8_t> soft;
};

//   The depth the rest pose already has on one part pair: the part, and how deep the vertex already is there.
struct RestDepth {
    std::uint32_t part = 0;
    double depth = 0.0;
};

//   What one asset answers about penetration, computed once per asset version: the two labels, the geometry index over
//   each part's own triangles, and the depth the rest pose already has on every pair it crosses.
struct PenetrationFacts {
    PenetrationParts parts;
    std::vector<PartMesh> meshes;
    //   The run vertex v carries is rest[rest_start[v]] up to rest[rest_start[v + 1]].
    std::vector<std::uint32_t> rest_start;
    std::vector<RestDepth> rest;
};

void derive_penetration_facts(const ModelAsset &asset, PenetrationFacts *out);

//   The bytes these facts hold, counted the way every cell of the derived store counts itself.
long long bytes_of_penetration_facts(const PenetrationFacts &facts);

enum class PenetrationTier { HardToHard = 0, HardToSoft = 1, SoftToSoft = 2, kCount };

const char *penetration_tier_name(PenetrationTier tier);

//   One crossing of a posed model: the vertex, the two parts its two ends stand in, the tier those ends add up to, and
//   what is left of the depth once the rest pose's own depth on the same pair is taken off.
struct PenetrationCrossing {
    std::uint32_t vertex = 0;
    std::uint32_t vertex_part = 0;
    std::uint32_t triangle_part = 0;
    PenetrationTier tier = PenetrationTier::HardToHard;
    double depth = 0.0;
};

//   Every crossing one posed model has with itself, in part order and then in vertex order: for each vertex and each part
//   that is not its own, the signed distance to that part's nearest triangle, positive when the vertex stands behind the
//   face, less the depth the rest pose already had on that same pair and cut at zero. A pair that does not stay strictly
//   above zero is no crossing. Positions that do not line up with the asset answer no crossing at all.
std::vector<PenetrationCrossing> penetration_crossings_of(const PenetrationFacts &facts,
                                                          const std::vector<Vec3> &positions);

}
