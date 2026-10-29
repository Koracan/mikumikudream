#include "eval/skinning.h"

#include <algorithm>
#include <cstddef>

namespace mmdm {
namespace {

const Mat4 &world_of(const std::vector<Mat4> &worlds, BoneIndex bone) {
    static const Mat4 kIdentity;
    if (bone < 0 || static_cast<std::size_t>(bone) >= worlds.size())
        return kIdentity;
    return worlds[static_cast<std::size_t>(bone)];
}

Vec3 blend_point(const Mat4 &a, const Mat4 &b, float wa, const Vec3 &p) {
    const Vec3 pa = mat4_transform_point(a, p);
    const Vec3 pb = mat4_transform_point(b, p);
    return Vec3{pa.x * wa + pb.x * (1.0f - wa), pa.y * wa + pb.y * (1.0f - wa), pa.z * wa + pb.z * (1.0f - wa)};
}

Vec3 blend_direction(const Mat4 &a, const Mat4 &b, float wa, const Vec3 &v) {
    const Vec3 va = mat4_transform_direction(a, v);
    const Vec3 vb = mat4_transform_direction(b, v);
    return Vec3{va.x * wa + vb.x * (1.0f - wa), va.y * wa + vb.y * (1.0f - wa), va.z * wa + vb.z * (1.0f - wa)};
}

void sdef_load_transform(const Vertex &vertex, Vec3 &center, Vec3 &cr0, Vec3 &cr1) {
    const float w0 = vertex.bone_weights[0].weight;
    const float w1 = 1.0f - w0;
    const Vec3 c = vertex.sdef_c;
    const Vec3 rw = vertex.sdef_r0 * w0 + vertex.sdef_r1 * w1;
    const Vec3 r0 = c + vertex.sdef_r0 - rw;
    const Vec3 r1 = c + vertex.sdef_r1 - rw;
    center = c;
    cr0 = (c + r0) * 0.5f;
    cr1 = (c + r1) * 0.5f;
}

Quat sdef_rotation(const Mat4 &m0, const Mat4 &m1, float w0) {
    return quat_slerp(quat_from_mat4(m0), quat_from_mat4(m1), 1.0f - w0);
}

Vec3 sdef_point(const Vertex &vertex, const Vec3 &position, const Mat4 &m0, const Mat4 &m1, float w0) {
    const float w1 = 1.0f - w0;
    Vec3 center, cr0, cr1;
    sdef_load_transform(vertex, center, cr0, cr1);
    const Quat rot = sdef_rotation(m0, m1, w0);
    return quat_rotate(rot, position - center) + mat4_transform_point(m0, cr0) * w0 +
           mat4_transform_point(m1, cr1) * w1;
}

}

std::vector<Mat4> bind_world_matrices(const std::vector<Vec3> &bind_origins) {
    std::vector<Mat4> out;
    out.reserve(bind_origins.size());
    for (const Vec3 &origin : bind_origins)
        out.push_back(mat4_from_trs(origin, Quat{}));
    return out;
}

void skin_vertices(const ModelInstance &model, const std::vector<Mat4> &worlds, const std::vector<float> &morph_weights,
                   std::vector<Vec3> &out_positions, std::vector<Vec3> *out_normals, SkinScratch *scratch) {
    const std::size_t count = model.vertices().size();
    out_positions.assign(count, Vec3{});
    if (out_normals != nullptr)
        out_normals->assign(count, Vec3{});

    SkinScratch allocated;
    SkinScratch &work = scratch != nullptr ? *scratch : allocated;
    grow_to(work.vertex_start, count + 1, &work.grown);
    grow_to(work.vertex_cursor, count, &work.grown);
    //   形态的顶点偏移按顶点聚成一条扁平的流：每个顶点那一段的先后就是形态声明的先后，于是逐顶点加
    //   出来的和与逐顶点一个容器时逐位相同（同一个加法顺序），而容器只有一条。
    std::fill(work.vertex_start.begin(), work.vertex_start.begin() + static_cast<std::ptrdiff_t>(count) + 1,
              static_cast<std::size_t>(0));
    std::size_t total = 0;
    for (std::size_t m = 0; m < model.morphs().size() && m < morph_weights.size(); m++) {
        const float weight = morph_weights[m];
        if (weight == 0.0f || model.morphs()[m].type != MorphType::Vertex)
            continue;
        for (const MorphVertexOffset &offset : model.morphs()[m].vertices) {
            if (offset.vertex >= count)
                continue;
            work.vertex_start[offset.vertex + 1] += 1;
            total += 1;
        }
    }
    for (std::size_t i = 0; i < count; i++) {
        work.vertex_start[i + 1] += work.vertex_start[i];
        work.vertex_cursor[i] = work.vertex_start[i];
    }
    grow_to(work.vertex_offsets, total, &work.grown);
    for (std::size_t m = 0; m < model.morphs().size() && m < morph_weights.size(); m++) {
        const float weight = morph_weights[m];
        if (weight == 0.0f || model.morphs()[m].type != MorphType::Vertex)
            continue;
        for (const MorphVertexOffset &offset : model.morphs()[m].vertices) {
            if (offset.vertex >= count)
                continue;
            work.vertex_offsets[work.vertex_cursor[offset.vertex]++] = offset.offset * weight;
        }
    }

    for (std::size_t i = 0; i < count; i++) {
        const Vertex &vertex = model.vertices()[i];
        Vec3 position = vertex.origin;
        for (std::size_t k = work.vertex_start[i]; k < work.vertex_start[i + 1]; k++)
            position = position + work.vertex_offsets[k];

        const VertexBoneWeight *weights = vertex.bone_weights.data();
        const int n = vertex.num_bone_weights;
        switch (vertex.bone_type) {
        case VertexBoneType::Sdef: {
            if (n >= 2) {
                const Mat4 &m0 = world_of(worlds, weights[0].bone);
                const Mat4 &m1 = world_of(worlds, weights[1].bone);
                const float w0 = weights[0].weight;
                out_positions[i] = sdef_point(vertex, position, m0, m1, w0);
                if (out_normals != nullptr) {
                    (*out_normals)[i] = normalize(quat_rotate(sdef_rotation(m0, m1, w0), vertex.normal));
                }
                break;
            }
            [[fallthrough]];
        }
        case VertexBoneType::Bdef1: {
            if (n >= 2) {
                const Mat4 &m0 = world_of(worlds, weights[0].bone);
                const Mat4 &m1 = world_of(worlds, weights[1].bone);
                out_positions[i] = blend_point(m0, m1, weights[0].weight, position);
                if (out_normals != nullptr) {
                    (*out_normals)[i] = normalize(blend_direction(m0, m1, weights[0].weight, vertex.normal));
                }
            } else if (n == 1) {
                const Mat4 &m0 = world_of(worlds, weights[0].bone);
                out_positions[i] = mat4_transform_point(m0, position);
                if (out_normals != nullptr)
                    (*out_normals)[i] = normalize(mat4_transform_direction(m0, vertex.normal));
            } else {
                out_positions[i] = position;
                if (out_normals != nullptr)
                    (*out_normals)[i] = vertex.normal;
            }
            break;
        }
        case VertexBoneType::Bdef2: {
            const Mat4 &m0 = world_of(worlds, weights[0].bone);
            const Mat4 &m1 = n >= 2 ? world_of(worlds, weights[1].bone) : m0;
            out_positions[i] = blend_point(m0, m1, weights[0].weight, position);
            if (out_normals != nullptr) {
                (*out_normals)[i] = normalize(blend_direction(m0, m1, weights[0].weight, vertex.normal));
            }
            break;
        }
        case VertexBoneType::Bdef4: {
            Vec3 position_sum{};
            Vec3 normal_sum{};
            float weight_sum = 0.0f;
            for (int k = 0; k < n && k < kMaxVertexBoneWeights; k++) {
                const Mat4 &mk = world_of(worlds, weights[k].bone);
                position_sum = position_sum + mat4_transform_point(mk, position) * weights[k].weight;
                normal_sum = normal_sum + mat4_transform_direction(mk, vertex.normal) * weights[k].weight;
                weight_sum += weights[k].weight;
            }
            if (weight_sum <= 0.0f) {
                out_positions[i] = position;
                if (out_normals != nullptr)
                    (*out_normals)[i] = vertex.normal;
            } else {
                out_positions[i] = position_sum;
                if (out_normals != nullptr)
                    (*out_normals)[i] = normalize(normal_sum);
            }
            break;
        }
        default:
            out_positions[i] = position;
            if (out_normals != nullptr)
                (*out_normals)[i] = vertex.normal;
            break;
        }
    }
}

}
