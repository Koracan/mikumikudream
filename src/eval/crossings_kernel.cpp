#include "eval/crossings_kernel.h"

#include "core/bone_hierarchy.h"
#include "eval/skinning.h"

#include <algorithm>
#include <map>
#include <string>

namespace mmdm {

namespace {

constexpr std::uint32_t kLeafAtMost = 8;

//   The part a name stands in, made the first time that name is asked for. Slot 0 is the unframed part and no name ever
//   lands on it, so an asset whose frames or materials carry a name spelled like it still has its own slot.
std::uint32_t part_of_name(std::vector<std::string> *names, std::map<std::string, std::uint32_t> *made,
                           const std::string &name) {
    const auto held = made->find(name);
    if (held != made->end())
        return held->second;
    const std::uint32_t slot = static_cast<std::uint32_t>(names->size());
    names->push_back(name);
    made->emplace(name, slot);
    return slot;
}

//   The two groupings the asset carries, in one name space: the bone side from the display frames, where the first frame
//   that lists a bone names its part, and the vertex side from the materials, which own the index runs in the order the
//   asset lists them. A name that is empty names no part, so what carries it stands in the unframed part.
void build_the_parts(const ModelAsset &asset, CrossingsGeometry *out) {
    out->part_names.clear();
    out->part_names.push_back(kUnframedPart);
    std::map<std::string, std::uint32_t> made;
    out->bone_part.assign(asset.skeleton.bones.size(), 0);
    for (const DisplayFrame &frame : asset.display_frames) {
        for (const DisplayFrameItem &item : frame.items) {
            if (item.type != DisplayFrameItemType::Bone || item.bone < 0 || frame.name.empty() ||
                static_cast<std::size_t>(item.bone) >= out->bone_part.size())
                continue;
            std::uint32_t &held = out->bone_part[static_cast<std::size_t>(item.bone)];
            if (held == 0)
                held = part_of_name(&out->part_names, &made, frame.name);
        }
    }
    out->vertex_part.assign(asset.vertices.size(), 0);
    std::size_t at = 0;
    for (const Material &material : asset.materials) {
        const std::size_t end = std::min(asset.indices.size(), at + material.vertex_index_count);
        std::uint32_t part = 0;
        for (; at < end; at++) {
            const std::uint32_t vertex = asset.indices[at];
            if (vertex >= out->vertex_part.size() || out->vertex_part[vertex] != 0)
                continue;
            if (part == 0 && !material.name.empty())
                part = part_of_name(&out->part_names, &made, material.name);
            out->vertex_part[vertex] = part;
        }
    }
}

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

//   The room behind a face is measured the way the reading measures a point: the nearest piece of the same bone's
//   surface that stands behind it, seen from the face. Three numbers say what counts as one. Nothing closer than the
//   floor is a wall, because a face carries its own back face at the same place and a doubled sheet stands two faces a
//   few millimetres apart. Nothing farther than the cap is a wall either: a part that thick holds whatever the reach
//   allows, so its face is a sheet here and the reach stays the only bound. And the piece has to stand behind the face
//   within the cone its own inward side opens, because a fold running alongside it is the same surface again and not
//   the far side of it.
constexpr float kWallFloor = 0.05f;
constexpr float kWallCap = 8.0f;
constexpr float kWallCone = -0.5f;
//   Both bounds are read with room to spare: they are measured on the surface itself, so a point standing at exactly
//   the distance they name is the one configuration an asset repeats - a doubled sheet, a layer a hair's width over
//   the skin - and a bound that sits on it says a different thing about the same pose than about a pose turned a
//   fraction of a degree. Twice the bound carries the reading past those meetings.
constexpr float kBehindSlack = 2.0f;

//   The longest edge of a triangle: how far past its face a point can stand and still be beside that face at all.
float the_longest_edge(const Vec3 &a, const Vec3 &b, const Vec3 &c) {
    return std::max(length(b - a), std::max(length(c - b), length(a - c)));
}

//   One room per triangle, laid once per asset: a face that finds no wall behind it is a sheet and holds nothing, which
//   is zero.
void lay_the_walls(CrossingsSolid *solid) {
    CrossingsTriangles &lanes = solid->triangles;
    const std::uint32_t count = lanes.count;
    lanes.wall.assign(static_cast<std::size_t>(count) + 8, 0.0f);
    const float cap_squared = kWallCap * kWallCap;
    std::uint32_t stack[64];
    for (std::uint32_t row = 0; row < count; row++) {
        const std::size_t at = static_cast<std::size_t>(row);
        const Vec3 facing = vec3(lanes.n_x[at], lanes.n_y[at], lanes.n_z[at]);
        if (!(length(facing) > 0.0f))
            continue;
        const Vec3 origin = vec3((lanes.a_x[at] + lanes.b_x[at] + lanes.c_x[at]) / 3.0f,
                                 (lanes.a_y[at] + lanes.b_y[at] + lanes.c_y[at]) / 3.0f,
                                 (lanes.a_z[at] + lanes.b_z[at] + lanes.c_z[at]) / 3.0f);
        float best_squared = cap_squared;
        int top = 0;
        stack[top++] = solid->root;
        while (top > 0) {
            const CrossingsNode &node = solid->nodes[stack[--top]];
            if (squared_distance_to_box(node.lo, node.hi, origin) >= best_squared)
                continue;
            if (!node.leaf) {
                const CrossingsNode &left = solid->nodes[node.left];
                const CrossingsNode &right = solid->nodes[node.right];
                const bool left_is_nearer = squared_distance_to_box(left.lo, left.hi, origin) <=
                                            squared_distance_to_box(right.lo, right.hi, origin);
                stack[top++] = left_is_nearer ? node.right : node.left;
                stack[top++] = left_is_nearer ? node.left : node.right;
                continue;
            }
            for (std::uint32_t i = 0; i < node.count; i++) {
                const std::uint32_t other = node.start + i;
                if (other == row)
                    continue;
                const std::size_t at_other = static_cast<std::size_t>(other);
                const Vec3 across = vec3((lanes.a_x[at_other] + lanes.b_x[at_other] + lanes.c_x[at_other]) / 3.0f,
                                         (lanes.a_y[at_other] + lanes.b_y[at_other] + lanes.c_y[at_other]) / 3.0f,
                                         (lanes.a_z[at_other] + lanes.b_z[at_other] + lanes.c_z[at_other]) / 3.0f);
                const Vec3 offset = across - origin;
                const float apart = length(offset);
                if (!(apart > 0.0f) || dot(offset, facing) > kWallCone * apart)
                    continue;
                const float distance =
                    length(origin - nearest_on_triangle(
                                        origin, vec3(lanes.a_x[at_other], lanes.a_y[at_other], lanes.a_z[at_other]),
                                        vec3(lanes.b_x[at_other], lanes.b_y[at_other], lanes.b_z[at_other]),
                                        vec3(lanes.c_x[at_other], lanes.c_y[at_other], lanes.c_z[at_other]))
                                        .point);
                if (!(distance >= kWallFloor) || !(distance * distance < best_squared))
                    continue;
                best_squared = distance * distance;
            }
        }
        if (best_squared < cap_squared)
            lanes.wall[at] = std::sqrt(best_squared);
    }
}

//   One triangle while a bone's surface is being laid: the three corners in the rest coordinates that bone carries, the
//   side the asset's normals declare, and the box that counts towards the tree above it.
struct BuildTriangle {
    Vec3 a, b, c;
    Vec3 normal;
    Vec3 lo, hi;
};

struct BuildOrder {
    std::vector<std::uint32_t> order;
    std::vector<Vec3> centroid;
    std::vector<BuildTriangle> triangles;
};

std::uint32_t build_node(std::vector<CrossingsNode> &nodes, const std::vector<BuildTriangle> &triangles,
                         BuildOrder &build, std::uint32_t start, std::uint32_t count) {
    CrossingsNode node;
    node.leaf = true;
    const BuildTriangle &first = triangles[build.order[start]];
    node.lo = first.lo;
    node.hi = first.hi;
    for (std::uint32_t i = 1; i < count; i++) {
        const BuildTriangle &triangle = triangles[build.order[start + i]];
        node.lo = box_low(node.lo, triangle.lo);
        node.hi = box_high(node.hi, triangle.hi);
    }
    const std::uint32_t slot = static_cast<std::uint32_t>(nodes.size());
    if (count <= kLeafAtMost) {
        node.start = start;
        node.count = count;
        nodes.push_back(node);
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
    nodes.push_back(node);
    const std::uint32_t left = build_node(nodes, triangles, build, start, count / 2);
    const std::uint32_t right = build_node(nodes, triangles, build, middle, count - count / 2);
    nodes[slot].left = left;
    nodes[slot].right = right;
    return slot;
}

//   The tree's order becomes the lane order: eight triangles that share a leaf are eight lanes of the read that leaf
//   makes, and every lane array keeps eight trailing slots so the last leaf's load reads inside its own memory.
void lay_lane_arrays(CrossingsTriangles *lanes, const BuildOrder &build, std::uint32_t count) {
    std::vector<float> *const arrays[12] = {&lanes->a_x, &lanes->a_y, &lanes->a_z, &lanes->b_x,
                                            &lanes->b_y, &lanes->b_z, &lanes->c_x, &lanes->c_y,
                                            &lanes->c_z, &lanes->n_x, &lanes->n_y, &lanes->n_z};
    for (std::vector<float> *array : arrays)
        array->assign(static_cast<std::size_t>(count) + 8, 0.0f);
    lanes->count = count;
    for (std::uint32_t i = 0; i < count; i++) {
        const BuildTriangle &triangle = build.triangles[build.order[i]];
        lanes->a_x[i] = triangle.a.x;
        lanes->a_y[i] = triangle.a.y;
        lanes->a_z[i] = triangle.a.z;
        lanes->b_x[i] = triangle.b.x;
        lanes->b_y[i] = triangle.b.y;
        lanes->b_z[i] = triangle.b.z;
        lanes->c_x[i] = triangle.c.x;
        lanes->c_y[i] = triangle.c.y;
        lanes->c_z[i] = triangle.c.z;
        lanes->n_x[i] = triangle.normal.x;
        lanes->n_y[i] = triangle.normal.y;
        lanes->n_z[i] = triangle.normal.z;
    }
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
    build_the_parts(asset, out);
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
        BuildTriangle triangle;
        triangle.a = asset.vertices[i0].origin;
        triangle.b = asset.vertices[i1].origin;
        triangle.c = asset.vertices[i2].origin;
        triangle.normal =
            the_side_of_a_triangle(triangle.b - triangle.a, triangle.c - triangle.a, asset.vertices[i0].normal,
                                   asset.vertices[i1].normal, asset.vertices[i2].normal);
        triangle.lo = box_low(box_low(triangle.a, triangle.b), triangle.c);
        triangle.hi = box_high(box_high(triangle.a, triangle.b), triangle.c);
        BuildOrder &build = orders[owner];
        build.centroid.push_back(vec3((triangle.a.x + triangle.b.x + triangle.c.x) / 3.0f,
                                      (triangle.a.y + triangle.b.y + triangle.c.y) / 3.0f,
                                      (triangle.a.z + triangle.b.z + triangle.c.z) / 3.0f));
        build.order.push_back(static_cast<std::uint32_t>(build.triangles.size()));
        build.triangles.push_back(triangle);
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
        BuildOrder &build = orders[bone];
        if (build.triangles.empty()) {
            solid.root = 0;
            solid.nodes.assign(1, CrossingsNode{});
            solid.lo = Vec3{};
            solid.hi = Vec3{};
            continue;
        }
        const std::uint32_t count = static_cast<std::uint32_t>(build.triangles.size());
        solid.nodes.clear();
        solid.nodes.reserve(build.triangles.size() * 2);
        solid.root = build_node(solid.nodes, build.triangles, build, 0, count);
        solid.lo = solid.nodes[solid.root].lo;
        solid.hi = solid.nodes[solid.root].hi;
        lay_lane_arrays(&solid.triangles, build, count);
        lay_the_walls(&solid);
        orders[bone] = BuildOrder{};
        out->triangle_count += count;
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
            solid.triangles.bytes() + solid.nodes.size() * sizeof(CrossingsNode) +
            solid.points.nodes.size() * sizeof(CrossingsNode) +
            (solid.points.order.size() + solid.dominant_vertices.size() + solid.touched_vertices.size()) *
                sizeof(std::uint32_t));
    }
    out->bytes +=
        static_cast<long long>(out->solids.size() * sizeof(CrossingsSolid) + out->bind_inverse.size() * sizeof(Mat4) +
                               out->parent.size() * sizeof(int) + out->roots.size() * sizeof(int) +
                               out->children.size() * sizeof(std::vector<int>));
    out->bytes += static_cast<long long>((out->bone_part.size() + out->vertex_part.size()) * sizeof(std::uint32_t));
    for (const std::string &name : out->part_names)
        out->bytes += static_cast<long long>(name.size());

    build_skin_mesh(asset, &out->skin);
    out->bytes += out->skin.bytes();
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

//   The nearest surface within the reach, not the nearest surface: a point's best starts at the reach and only shrinks,
//   so a triangle at or past it is a miss and a subtree past it is not walked at all. What comes out per point is the
//   Euclidean distance to the nearest point of that triangle - the depth - and the side of its plane the point stands on.
std::uint8_t nearest_crossing_within(const CrossingsSolid &solid, const CrossingsPoints &points, float reach,
                                     CrossingsHit *hits) {
    const std::size_t count = points.count;
    const std::uint8_t all =
        static_cast<std::uint8_t>(count >= kLanesAtOnce ? 0xFFu : ((static_cast<std::uint32_t>(1) << count) - 1u));
    for (std::size_t at = 0; at < count; at++) {
        hits[at].distance = 0.0f;
        hits[at].inside = false;
    }
    if (solid.triangles.empty() || count == 0)
        return 0;
    float best[kLanesAtOnce];
    float best_squared[kLanesAtOnce];
    float side[kLanesAtOnce];
    Vec3 normal[kLanesAtOnce];
    std::uint32_t chosen[kLanesAtOnce] = {};
    for (std::size_t at = 0; at < kLanesAtOnce; at++) {
        best[at] = reach;
        best_squared[at] = reach * reach;
        side[at] = 0.0f;
    }
    std::uint8_t found = 0;
    std::uint32_t node_stack[64];
    std::uint8_t mask_stack[64];
    int top = 0;
    node_stack[top] = solid.root;
    mask_stack[top++] = all;
    while (top > 0) {
        --top;
        const CrossingsNode &node = solid.nodes[node_stack[top]];
        std::uint8_t mask = mask_stack[top];
        mask = points_that_can_improve(node.lo.x, node.lo.y, node.lo.z, node.hi.x, node.hi.y, node.hi.z, points,
                                       best_squared, mask);
        if (mask == 0)
            continue;
        if (!node.leaf) {
            node_stack[top] = node.left;
            mask_stack[top++] = mask;
            node_stack[top] = node.right;
            mask_stack[top++] = mask;
            continue;
        }
        CrossingsLeafNearest nearest[kLanesAtOnce] = {};
        read_leaf_lanes(solid.triangles, node.start, node.count, points, mask, nearest);
        for (std::size_t at = 0; at < count; at++) {
            const bool taken = (mask & (1u << at)) != 0 && nearest[at].distance < best[at];
            best[at] = taken ? nearest[at].distance : best[at];
            best_squared[at] = taken ? nearest[at].distance * nearest[at].distance : best_squared[at];
            side[at] = taken ? nearest[at].side : side[at];
            normal[at] = taken ? vec3(nearest[at].nx, nearest[at].ny, nearest[at].nz) : normal[at];
            chosen[at] = taken ? nearest[at].row : chosen[at];
            found |= taken ? static_cast<std::uint8_t>(1u << at) : 0u;
        }
    }
    for (std::size_t at = 0; at < count; at++) {
        if ((found & (1u << at)) == 0)
            continue;
        const CrossingsTriangles &lanes = solid.triangles;
        const std::size_t row = chosen[at];
        const Vec3 a = vec3(lanes.a_x[row], lanes.a_y[row], lanes.a_z[row]);
        const Vec3 b = vec3(lanes.b_x[row], lanes.b_y[row], lanes.b_z[row]);
        const Vec3 c = vec3(lanes.c_x[row], lanes.c_y[row], lanes.c_z[row]);
        const float room = row < lanes.wall.size() ? lanes.wall[row] : 0.0f;
        const bool over_the_face =
            nearest_on_triangle(vec3(points.x[at], points.y[at], points.z[at]), a, b, c).over_the_face;
        const bool beside_the_face = best[at] < kBehindSlack * the_longest_edge(a, b, c);
        //   A face with no room behind it has no inside to stand in: nothing penetrates a sheet. The reach is no
        //   allowance for one - a caller asking for everything reads every surface that has an interior, and no more.
        const float held_to = kBehindSlack * room;
        hits[at].distance = best[at];
        hits[at].inside = side[at] < 0.0f && (over_the_face || beside_the_face) && best[at] < held_to;
        hits[at].normal = normal[at];
    }
    return found;
}

}
