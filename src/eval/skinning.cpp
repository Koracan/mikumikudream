#include "eval/skinning.h"

#include <cstddef>

namespace mmdm {
namespace {

// 权重里的骨骼下标 → 世界矩阵；越界/负数 → 单位矩阵（畸变输入不崩）。
const Mat4& world_of(const std::vector<Mat4>& worlds, BoneIndex bone) {
    static const Mat4 kIdentity;
    if (bone < 0 || static_cast<std::size_t>(bone) >= worlds.size()) return kIdentity;
    return worlds[static_cast<std::size_t>(bone)];
}

Vec3 blend_point(const Mat4& a, const Mat4& b, float wa, const Vec3& p) {
    const Vec3 pa = mat4_transform_point(a, p);
    const Vec3 pb = mat4_transform_point(b, p);
    return Vec3{pa.x * wa + pb.x * (1.0f - wa), pa.y * wa + pb.y * (1.0f - wa), pa.z * wa + pb.z * (1.0f - wa)};
}

Vec3 blend_direction(const Mat4& a, const Mat4& b, float wa, const Vec3& v) {
    const Vec3 va = mat4_transform_direction(a, v);
    const Vec3 vb = mat4_transform_direction(b, v);
    return Vec3{va.x * wa + vb.x * (1.0f - wa), va.y * wa + vb.y * (1.0f - wa), va.z * wa + vb.z * (1.0f - wa)};
}

}  // namespace

void skin_vertices(const ModelInstance& model, const std::vector<Mat4>& worlds,
                   const std::vector<float>& morph_weights,
                   std::vector<Vec3>& out_positions, std::vector<Vec3>* out_normals) {
    const std::size_t count = model.vertices.size();
    out_positions.assign(count, Vec3{});
    if (out_normals != nullptr) out_normals->assign(count, Vec3{});

    // 只对权重非零的顶点形态建一张「顶点 → 偏移」表，避免顶点数 × 形态数的全量扫描。
    std::vector<std::vector<Vec3>> vertex_offsets(count);
    for (std::size_t m = 0; m < model.morphs.size() && m < morph_weights.size(); m++) {
        const float weight = morph_weights[m];
        if (weight == 0.0f || model.morphs[m].type != MorphType::Vertex) continue;
        for (const MorphVertexOffset& offset : model.morphs[m].vertices) {
            if (offset.vertex >= count) continue;
            vertex_offsets[offset.vertex].push_back(offset.offset * weight);
        }
    }

    for (std::size_t i = 0; i < count; i++) {
        const Vertex& vertex = model.vertices[i];
        Vec3 position = vertex.origin;
        for (const Vec3& offset : vertex_offsets[i]) position = position + offset;

        const VertexBoneWeight* weights = vertex.bone_weights.data();
        const int n = vertex.num_bone_weights;
        switch (vertex.bone_type) {
        case VertexBoneType::Bdef1:
        case VertexBoneType::Sdef: {   // SDEF 先按 BDEF2/BDEF1 语义（缺口见头文件）
            if (n >= 2) {
                const Mat4& m0 = world_of(worlds, weights[0].bone);
                const Mat4& m1 = world_of(worlds, weights[1].bone);
                out_positions[i] = blend_point(m0, m1, weights[0].weight, position);
                if (out_normals != nullptr) {
                    (*out_normals)[i] = normalize(blend_direction(m0, m1, weights[0].weight, vertex.normal));
                }
            } else if (n == 1) {
                const Mat4& m0 = world_of(worlds, weights[0].bone);
                out_positions[i] = mat4_transform_point(m0, position);
                if (out_normals != nullptr) (*out_normals)[i] = normalize(mat4_transform_direction(m0, vertex.normal));
            } else {
                out_positions[i] = position;
                if (out_normals != nullptr) (*out_normals)[i] = vertex.normal;
            }
            break;
        }
        case VertexBoneType::Bdef2: {
            const Mat4& m0 = world_of(worlds, weights[0].bone);
            const Mat4& m1 = n >= 2 ? world_of(worlds, weights[1].bone) : m0;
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
                const Mat4& mk = world_of(worlds, weights[k].bone);
                position_sum = position_sum + mat4_transform_point(mk, position) * weights[k].weight;
                normal_sum = normal_sum + mat4_transform_direction(mk, vertex.normal) * weights[k].weight;
                weight_sum += weights[k].weight;
            }
            if (weight_sum <= 0.0f) {
                out_positions[i] = position;
                if (out_normals != nullptr) (*out_normals)[i] = vertex.normal;
            } else {
                out_positions[i] = position_sum;
                if (out_normals != nullptr) (*out_normals)[i] = normalize(normal_sum);
            }
            break;
        }
        default:
            out_positions[i] = position;
            if (out_normals != nullptr) (*out_normals)[i] = vertex.normal;
            break;
        }
    }
}

}  // namespace mmdm
