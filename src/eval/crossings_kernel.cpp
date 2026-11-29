#include "eval/crossings_kernel.h"

#include "core/bone_hierarchy.h"
#include "eval/skinning.h"

#include <algorithm>
#include <cmath>

namespace mmdm {

namespace {

constexpr std::uint32_t kLeafAtMost = 8;

std::uint32_t longest_axis(const Vec3 &lo, const Vec3 &hi) {
    const float dx = hi.x - lo.x, dy = hi.y - lo.y, dz = hi.z - lo.z;
    if (dx >= dy && dx >= dz)
        return 0;
    return dy >= dz ? 1 : 2;
}

//   The side of one triangle that is its inside: the plane is the triangle's own, and the three normals the asset
//   declares there say which of its two sides the surface is drawn from. A sum that leans against the plane's normal
//   reverses the side and nothing else; a sum that cancels leaves the triangle with no inside, and so does a triangle
//   with no plane.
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

Vec3 closest_on_triangle(const Vec3 &p, const Vec3 &a, const Vec3 &b, const Vec3 &c) {
    const Vec3 ab = b - a, ac = c - a, ap = p - a;
    const float d1 = dot(ab, ap), d2 = dot(ac, ap);
    if (d1 <= 0.0f && d2 <= 0.0f)
        return a;
    const Vec3 bp = p - b;
    const float d3 = dot(ab, bp), d4 = dot(ac, bp);
    if (d3 >= 0.0f && d4 <= d3)
        return b;
    const float vc = d1 * d4 - d3 * d2;
    if (vc <= 0.0f && d1 >= 0.0f && d3 <= 0.0f)
        return a + ab * (d1 / (d1 - d3));
    const Vec3 cp = p - c;
    const float d5 = dot(ab, cp), d6 = dot(ac, cp);
    if (d6 >= 0.0f && d5 <= d6)
        return c;
    const float vb = d5 * d2 - d1 * d6;
    if (vb <= 0.0f && d2 >= 0.0f && d6 <= 0.0f)
        return a + ac * (d2 / (d2 - d6));
    const float va = d3 * d6 - d5 * d4;
    if (va <= 0.0f && (d4 - d3) >= 0.0f && (d5 - d6) >= 0.0f) {
        const float w = (d4 - d3) / ((d4 - d3) + (d5 - d6));
        return b + (c - b) * w;
    }
    const float denominator = 1.0f / (va + vb + vc);
    const float v = vb * denominator, w = vc * denominator;
    return a + ab * v + ac * w;
}

struct BuildOrder {
    std::vector<std::uint32_t> order;
    std::vector<Vec3> centroid;
};

std::uint32_t build_node(CrossingsSolid &solid, BuildOrder &build, std::uint32_t start, std::uint32_t count) {
    CrossingsNode node;
    node.leaf = true;
    const CrossingsTriangle &first = solid.triangles[build.order[start]];
    node.lo = first.lo;
    node.hi = first.hi;
    for (std::uint32_t i = 1; i < count; i++) {
        const CrossingsTriangle &triangle = solid.triangles[build.order[start + i]];
        node.lo = box_low(node.lo, triangle.lo);
        node.hi = box_high(node.hi, triangle.hi);
    }
    const std::uint32_t slot = static_cast<std::uint32_t>(solid.nodes.size());
    if (count <= kLeafAtMost) {
        node.start = start;
        node.count = count;
        solid.nodes.push_back(node);
        return slot;
    }
    Vec3 lo = build.centroid[build.order[start]], hi = lo;
    for (std::uint32_t i = 1; i < count; i++) {
        const Vec3 &centroid = build.centroid[build.order[start + i]];
        lo = box_low(lo, centroid);
        hi = box_high(hi, centroid);
    }
    const std::uint32_t axis = longest_axis(lo, hi);
    const std::uint32_t middle = start + count / 2;
    auto key_of = [&build, axis](std::uint32_t index) {
        const Vec3 &centroid = build.centroid[index];
        return axis == 0 ? centroid.x : (axis == 1 ? centroid.y : centroid.z);
    };
    std::nth_element(build.order.begin() + start, build.order.begin() + middle, build.order.begin() + start + count,
                     [&key_of](std::uint32_t left, std::uint32_t right) { return key_of(left) < key_of(right); });
    node.leaf = false;
    solid.nodes.push_back(node);
    const std::uint32_t left = build_node(solid, build, start, count / 2);
    const std::uint32_t right = build_node(solid, build, middle, count - count / 2);
    solid.nodes[slot].left = left;
    solid.nodes[slot].right = right;
    return slot;
}

std::uint32_t build_point_node(CrossingsPointTree &tree, const std::vector<Vec3> &rest, std::uint32_t start,
                               std::uint32_t count) {
    CrossingsNode node;
    node.leaf = true;
    node.lo = rest[tree.order[start]];
    node.hi = node.lo;
    for (std::uint32_t i = 1; i < count; i++) {
        const Vec3 &point = rest[tree.order[start + i]];
        node.lo = box_low(node.lo, point);
        node.hi = box_high(node.hi, point);
    }
    const std::uint32_t slot = static_cast<std::uint32_t>(tree.nodes.size());
    if (count <= kLeafAtMost) {
        node.start = start;
        node.count = count;
        tree.nodes.push_back(node);
        return slot;
    }
    const std::uint32_t axis = longest_axis(node.lo, node.hi);
    const std::uint32_t middle = start + count / 2;
    auto key_of = [&rest, &tree, axis](std::uint32_t index) {
        const Vec3 &point = rest[index];
        return axis == 0 ? point.x : (axis == 1 ? point.y : point.z);
    };
    std::nth_element(tree.order.begin() + start, tree.order.begin() + middle, tree.order.begin() + start + count,
                     [&key_of](std::uint32_t left, std::uint32_t right) { return key_of(left) < key_of(right); });
    node.leaf = false;
    tree.nodes.push_back(node);
    const std::uint32_t left = build_point_node(tree, rest, start, count / 2);
    const std::uint32_t right = build_point_node(tree, rest, middle, count - count / 2);
    tree.nodes[slot].left = left;
    tree.nodes[slot].right = right;
    return slot;
}

}

Vec3 box_low(const Vec3 &a, const Vec3 &b) { return vec3(std::min(a.x, b.x), std::min(a.y, b.y), std::min(a.z, b.z)); }

Vec3 box_high(const Vec3 &a, const Vec3 &b) { return vec3(std::max(a.x, b.x), std::max(a.y, b.y), std::max(a.z, b.z)); }

void build_crossings_geometry(const ModelAsset &asset, CrossingsGeometry *out) {
    const std::size_t bone_count = asset.skeleton.bones.size();
    out->solids.assign(bone_count, CrossingsSolid{});
    out->parent.assign(bone_count, -1);
    out->children.assign(bone_count, {});
    out->roots.clear();
    for (std::size_t b = 0; b < bone_count; b++) {
        const BoneLink link = bone_link(asset.skeleton, static_cast<BoneIndex>(b));
        if (link.parent >= 0 && static_cast<std::size_t>(link.parent) < bone_count) {
            out->parent[b] = static_cast<int>(link.parent);
            out->children[static_cast<std::size_t>(link.parent)].push_back(static_cast<int>(b));
        } else {
            out->roots.push_back(static_cast<int>(b));
        }
    }

    for (std::size_t v = 0; v < asset.vertices.size(); v++) {
        const Vertex &vertex = asset.vertices[v];
        int best = -1;
        float best_weight = 0.0f;
        for (int k = 0; k < vertex.num_bone_weights && k < kMaxVertexBoneWeights; k++) {
            const VertexBoneWeight &weight = vertex.bone_weights[k];
            if (weight.bone < 0 || static_cast<std::size_t>(weight.bone) >= bone_count || weight.weight <= 0.0f)
                continue;
            out->solids[static_cast<std::size_t>(weight.bone)].touched_vertices.push_back(
                static_cast<std::uint32_t>(v));
            if (weight.weight > best_weight) {
                best_weight = weight.weight;
                best = weight.bone;
            }
        }
        if (best >= 0)
            out->solids[static_cast<std::size_t>(best)].dominant_vertices.push_back(static_cast<std::uint32_t>(v));
    }

    std::vector<BuildOrder> orders(bone_count);
    std::vector<float> tally(bone_count, 0.0f);
    std::vector<std::size_t> touched;
    for (std::size_t t = 0; t + 2 < asset.indices.size(); t += 3) {
        const std::uint32_t i0 = asset.indices[t], i1 = asset.indices[t + 1], i2 = asset.indices[t + 2];
        if (i0 >= asset.vertices.size() || i1 >= asset.vertices.size() || i2 >= asset.vertices.size())
            continue;
        const std::uint32_t corners[3] = {i0, i1, i2};
        touched.clear();
        for (int c = 0; c < 3; c++) {
            const Vertex &vertex = asset.vertices[corners[c]];
            for (int k = 0; k < vertex.num_bone_weights && k < kMaxVertexBoneWeights; k++) {
                const VertexBoneWeight &weight = vertex.bone_weights[k];
                if (weight.bone < 0 || static_cast<std::size_t>(weight.bone) >= bone_count || weight.weight <= 0.0f)
                    continue;
                const std::size_t bone = static_cast<std::size_t>(weight.bone);
                if (tally[bone] == 0.0f)
                    touched.push_back(bone);
                tally[bone] += weight.weight;
            }
        }
        std::size_t owner = bone_count;
        float owner_weight = 0.0f;
        for (const std::size_t bone : touched) {
            if (tally[bone] > owner_weight) {
                owner_weight = tally[bone];
                owner = bone;
            }
        }
        for (const std::size_t bone : touched)
            tally[bone] = 0.0f;
        if (owner >= bone_count)
            continue;
        CrossingsTriangle triangle;
        triangle.a = asset.vertices[i0].origin;
        triangle.b = asset.vertices[i1].origin;
        triangle.c = asset.vertices[i2].origin;
        triangle.normal =
            the_side_of_a_triangle(triangle.b - triangle.a, triangle.c - triangle.a, asset.vertices[i0].normal,
                                   asset.vertices[i1].normal, asset.vertices[i2].normal);
        triangle.lo = box_low(box_low(triangle.a, triangle.b), triangle.c);
        triangle.hi = box_high(box_high(triangle.a, triangle.b), triangle.c);
        CrossingsSolid &solid = out->solids[owner];
        BuildOrder &build = orders[owner];
        build.centroid.push_back(vec3((triangle.a.x + triangle.b.x + triangle.c.x) / 3.0f,
                                      (triangle.a.y + triangle.b.y + triangle.c.y) / 3.0f,
                                      (triangle.a.z + triangle.b.z + triangle.c.z) / 3.0f));
        build.order.push_back(static_cast<std::uint32_t>(solid.triangles.size()));
        solid.triangles.push_back(triangle);
    }

    std::vector<Vec3> rest;
    rest.reserve(asset.vertices.size());
    for (const Vertex &vertex : asset.vertices)
        rest.push_back(vertex.origin);

    for (std::size_t bone = 0; bone < bone_count; bone++) {
        CrossingsSolid &solid = out->solids[bone];
        solid.points.order = solid.dominant_vertices;
        if (!solid.points.order.empty()) {
            solid.points.nodes.reserve(solid.points.order.size() * 2);
            solid.points.root =
                build_point_node(solid.points, rest, 0, static_cast<std::uint32_t>(solid.points.order.size()));
        }
        if (solid.triangles.empty()) {
            solid.root = 0;
            solid.nodes.assign(1, CrossingsNode{});
            solid.lo = Vec3{};
            solid.hi = Vec3{};
            continue;
        }
        solid.nodes.clear();
        solid.nodes.reserve(solid.triangles.size() * 2);
        solid.root = build_node(solid, orders[bone], 0, static_cast<std::uint32_t>(solid.triangles.size()));
        solid.lo = solid.nodes[solid.root].lo;
        solid.hi = solid.nodes[solid.root].hi;
        std::vector<CrossingsTriangle> permuted(solid.triangles.size());
        for (std::size_t i = 0; i < permuted.size(); i++)
            permuted[i] = solid.triangles[orders[bone].order[i]];
        solid.triangles = std::move(permuted);
        orders[bone] = BuildOrder{};
        out->triangle_count += solid.triangles.size();
    }

    std::vector<Vec3> origins;
    origins.reserve(bone_count);
    for (const Bone &bone : asset.skeleton.bones)
        origins.push_back(bone.origin);
    const std::vector<Mat4> bind_world = bind_world_matrices(origins);
    out->bind_inverse.assign(bone_count, Mat4{});
    for (std::size_t b = 0; b < bone_count && b < bind_world.size(); b++)
        out->bind_inverse[b] = mat4_inverse_rigid(bind_world[b]);

    std::size_t point_nodes = 0;
    for (const CrossingsSolid &solid : out->solids) {
        out->node_count += solid.nodes.size();
        point_nodes += solid.points.nodes.size();
        out->bytes += static_cast<long long>(
            solid.triangles.size() * sizeof(CrossingsTriangle) + solid.nodes.size() * sizeof(CrossingsNode) +
            solid.points.nodes.size() * sizeof(CrossingsNode) +
            (solid.points.order.size() + solid.dominant_vertices.size() + solid.touched_vertices.size()) *
                sizeof(std::uint32_t));
    }
    out->bytes +=
        static_cast<long long>(out->solids.size() * sizeof(CrossingsSolid) + out->bind_inverse.size() * sizeof(Mat4) +
                               out->parent.size() * sizeof(int) + out->roots.size() * sizeof(int) +
                               out->children.size() * sizeof(std::vector<int>));
}

float squared_distance_to_box(const Vec3 &lo, const Vec3 &hi, const Vec3 &point) {
    const float dx = std::max(std::max(lo.x - point.x, point.x - hi.x), 0.0f);
    const float dy = std::max(std::max(lo.y - point.y, point.y - hi.y), 0.0f);
    const float dz = std::max(std::max(lo.z - point.z, point.z - hi.z), 0.0f);
    return dx * dx + dy * dy + dz * dz;
}

float squared_distance_between_boxes(const Vec3 &a_lo, const Vec3 &a_hi, const Vec3 &b_lo, const Vec3 &b_hi) {
    const float dx = std::max(std::max(b_lo.x - a_hi.x, a_lo.x - b_hi.x), 0.0f);
    const float dy = std::max(std::max(b_lo.y - a_hi.y, a_lo.y - b_hi.y), 0.0f);
    const float dz = std::max(std::max(b_lo.z - a_hi.z, a_lo.z - b_hi.z), 0.0f);
    return dx * dx + dy * dy + dz * dz;
}

void transform_box(const Mat4 &matrix, const Vec3 &lo, const Vec3 &hi, Vec3 *out_lo, Vec3 *out_hi) {
    const Vec3 corners[8] = {vec3(lo.x, lo.y, lo.z), vec3(hi.x, lo.y, lo.z), vec3(lo.x, hi.y, lo.z),
                             vec3(hi.x, hi.y, lo.z), vec3(lo.x, lo.y, hi.z), vec3(hi.x, lo.y, hi.z),
                             vec3(lo.x, hi.y, hi.z), vec3(hi.x, hi.y, hi.z)};
    Vec3 low = mat4_transform_point(matrix, corners[0]);
    Vec3 high = low;
    for (int i = 1; i < 8; i++) {
        const Vec3 point = mat4_transform_point(matrix, corners[i]);
        low = box_low(low, point);
        high = box_high(high, point);
    }
    *out_lo = low;
    *out_hi = high;
}

//   The nearest surface within the reach, not the nearest surface: best starts at the reach and only shrinks, so a
//   triangle at or past it is a miss, and a leaf past it is not walked at all. What comes out is the Euclidean distance
//   to the nearest point of that triangle, and the side of its plane the point stands on decides inside from outside.
bool nearest_crossing_within(const CrossingsSolid &solid, const Vec3 &point, float reach, CrossingsHit *hit) {
    if (solid.triangles.empty())
        return false;
    float best = reach;
    float best_squared = reach * reach;
    bool found = false;
    std::uint32_t stack[64];
    int top = 0;
    stack[top++] = solid.root;
    while (top > 0) {
        const CrossingsNode &node = solid.nodes[stack[--top]];
        if (squared_distance_to_box(node.lo, node.hi, point) >= best_squared)
            continue;
        if (node.leaf) {
            for (std::uint32_t i = 0; i < node.count; i++) {
                const CrossingsTriangle &triangle = solid.triangles[i + node.start];
                //   The distance to a triangle's plane is never more than the distance to the triangle, so a triangle
                //   whose plane already stands at or past the best cannot be the nearest one and need not be walked.
                if (std::fabs(dot(point - triangle.a, triangle.normal)) >= best)
                    continue;
                const Vec3 closest = closest_on_triangle(point, triangle.a, triangle.b, triangle.c);
                const Vec3 offset = point - closest;
                const float distance = length(offset);
                if (distance < best) {
                    best = distance;
                    best_squared = distance * distance;
                    const float signed_distance = dot(offset, triangle.normal);
                    found = true;
                    hit->distance = best;
                    hit->inside = signed_distance < 0.0f;
                }
            }
        } else {
            stack[top++] = node.left;
            stack[top++] = node.right;
        }
    }
    return found;
}

}
