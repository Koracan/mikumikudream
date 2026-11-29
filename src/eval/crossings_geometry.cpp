#include "eval/crossings_geometry.h"

namespace mmdm {

namespace {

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

void place_the_surface(const CrossingsMesh &mesh, std::size_t bone, const std::vector<Vec3> &positions,
                       const std::vector<Vec3> &normals, CrossingsSurface *out) {
    const std::span<const std::uint32_t> run = mesh.triangles_of(bone);
    const std::size_t count = run.size() / 3;
    out->triangles.clear();
    out->triangles.reserve(count);
    //   A triangle of this surface whose corners are not points of the pose in hand is a mesh of another asset: the whole
    //   surface is unreadable then, and a prefix of it would be an answer about a surface nobody asked about.
    for (std::size_t at = 0; at < count; at++) {
        const std::uint32_t a = run[at * 3];
        const std::uint32_t b = run[at * 3 + 1];
        const std::uint32_t c = run[at * 3 + 2];
        if (a >= positions.size() || b >= positions.size() || c >= positions.size() || a >= normals.size() ||
            b >= normals.size() || c >= normals.size()) {
            out->triangles.clear();
            return;
        }
        CrossingsTriangle placed;
        place_one_triangle(a, b, c, positions, normals, &placed);
        out->triangles.push_back(placed);
    }
}

std::vector<CrossingPoint> crossings_of_one_side(const CrossingsSurface &surface, const std::vector<Vec3> &positions,
                                                 std::span<const std::uint32_t> points, double reach) {
    std::vector<CrossingPoint> out;
    for (const std::uint32_t point : points) {
        if (point >= positions.size())
            continue;
        const Vec3 &at = positions[point];
        //   The shallowest triangle that holds the point, not the deepest one: the number a crossing is read as is how far
        //   in the point stands, and a deep hollow's far wall is not that.
        double shallowest = reach;
        bool held = false;
        for (const CrossingsTriangle &one : surface.triangles) {
            double depth = 0.0;
            if (!depth_of_one_triangle(one, at, shallowest, &depth))
                continue;
            shallowest = depth;
            held = true;
        }
        if (held)
            out.push_back(CrossingPoint{point, shallowest});
    }
    return out;
}

}
