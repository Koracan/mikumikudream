#pragma once

#include "core/model_asset.h"

#include <cstddef>
#include <cstdint>
#include <limits>
#include <vector>

namespace mmdm {

//   The part a vertex no material's triangle reaches carries: no surface of the asset holds it, so no surface is judged
//   against it and it enters no group.
inline constexpr std::uint32_t kNoPart = std::numeric_limits<std::uint32_t>::max();

//   The two labels a penetration is read by, both of them derived from the asset's own two groupings and neither of them
//   declared by a caller or spelled into the asset: a part on the vertex side is the material a surface belongs to, a
//   part on the bone side is the display frame a bone is listed in, and a tier is whether the bone carrying most of a
//   vertex is one the solver drives.
struct PenetrationParts {
    //   One row per vertex: the material whose triangles own it, whether it is soft, and the bone its largest weight
    //   falls on (-1 when it carries none).
    std::vector<std::uint32_t> vertex_part;
    std::vector<std::uint8_t> vertex_is_soft;
    std::vector<std::int32_t> vertex_bone;
    //   One row per bone: the group it is listed in. The groups are the display frames listing at least one bone, in
    //   asset order, and the bones no frame lists follow them as a group of their own when there are any.
    std::vector<std::uint32_t> bone_part;
    //   The vertices whose largest weight falls on each bone, laid out bone by bone: the run bone b carries is
    //   bone_vertices[bone_vertex_start[b]] up to bone_vertices[bone_vertex_start[b + 1]].
    std::vector<std::uint32_t> bone_vertex_start;
    std::vector<std::uint32_t> bone_vertices;
    std::size_t vertex_groups = 0;
    std::size_t bone_groups = 0;
};

void derive_penetration_parts(const ModelAsset &asset, PenetrationParts *out);

}
