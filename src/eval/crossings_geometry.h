#pragma once

#include "core/math.h"
#include "core/model_asset.h"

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

//   One triangle of one bone's surface, read through one pose: the side the asset's own normals give it, its first corner,
//   and the products the foot-inside test reads. A pose lays these once and every point of the other side reads them
//   back, so no triangle of the surface is read twice.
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

//   One bone's own surface over one pose, in the order the asset's triangles come in.
struct CrossingsSurface {
    std::vector<CrossingsTriangle> triangles;
};

void place_the_surface(const CrossingsMesh &mesh, std::size_t bone, const std::vector<Vec3> &positions,
                       const std::vector<Vec3> &normals, CrossingsSurface *out);

//   One point of one side that stands behind the surface of the other, and how deep.
struct CrossingPoint {
    std::uint32_t point = 0;
    double depth = 0.0;
};

//   What one posed side pair came to: the points of the moving side that stand behind the surface, in vertex order.
//   A point's depth is the shallowest one the surface holds it at, and a point the surface holds no deeper than the
//   reach adds nothing: a depth past the reach reads as zero there as much as it does in the answer.
std::vector<CrossingPoint> crossings_of_one_side(const CrossingsSurface &surface, const std::vector<Vec3> &positions,
                                                 std::span<const std::uint32_t> points, double reach);

}
