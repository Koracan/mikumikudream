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

// ---- SDEF（真实球面形变，票 14）----
//
// 参考实现：saba vendor/saba/src/Saba/Model/MMD/PMXModel.cpp:1032-1056（运行期）
//           + :396-410（读入变换）；mmd_tools core/sdef.py 是同一个公式。
//
// ★ **读入变换是公式的一部分，不是可选优化** ★
// PMX 里存的 C/R0/R1 **不能**直接喂进运行期公式：saba 在读入时先做一步变换
//     rw  = R0*w0 + R1*w1
//     R0' = C + R0 - rw          R1' = C + R1 - rw
//     cr0 = (C + R0')/2          cr1 = (C + R1')/2
// 并把 cr0/cr1（以及 C）存进顶点信息。跳过这一步，在 sdef-skin 样机上实测差 **0.15**
// —— 比按 BDEF2 处理（差 7.2e-02）**还糟**（票 14 的 Comment，真值对账）。
// saba 把这一步放在**读入**；我们按 ADR-0008 让 src/io 只搬运（PMX 原值原样进场景模型，
// 不做任何坐标/语义转换），所以在**求值期**现算：每个 SDEF 顶点每帧 3 次乘加，代价可忽略
// （那份第三方模型见证 实测 （数字按政策移除） 个顶点里 0 个 SDEF；sdef-skin 只有 1 个）。
void sdef_load_transform(const Vertex& vertex, Vec3& center, Vec3& cr0, Vec3& cr1) {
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

// 运行期：
//     rot = slerp(q0, q1, w1)                       （两根骨**绝对世界旋转**的最短弧插值）
//     p'  = rot·(p − C) + (M0·cr0)·w0 + (M1·cr1)·w1
//
// **q0/q1 的出处**：saba 取骨骼的**绝对**世界矩阵（quat_cast(nodes[i]->GetGlobalTransform())），
// 不是蒙皮矩阵。我们手上只有蒙皮矩阵（worlds[i] = 世界矩阵 × bind 逆，见 skinning.h 的说明），
// 而本工程的 bind 姿态**旋转恒为单位**（PMX 没有静置旋转；skeleton_evaluator.cpp 的
// bind_world = mat4_from_trs(bind_origin, Quat{})），所以「蒙皮矩阵的左上 3x3」与 saba 的
// 「绝对世界旋转」逐位同义（乘单位旋转不产生任何浮点误差：mat4_mul 里加的全是精确的 0/自身）。
//
// **坐标系**：一律 MMD 左手系（ADR-0008），saba 的 * glm::vec3(1,1,-1) 镜像**不搬**。
// 公式只含线性组合与旋转，镜像不改变它的形状（先镜像再算 == 算完再镜像），而顶点位置与骨矩阵
// 在两侧都是同一套 MMD 数值。
Quat sdef_rotation(const Mat4& m0, const Mat4& m1, float w0) {
    return quat_slerp(quat_from_mat4(m0), quat_from_mat4(m1), 1.0f - w0);
}

Vec3 sdef_point(const Vertex& vertex, const Vec3& position, const Mat4& m0, const Mat4& m1, float w0) {
    const float w1 = 1.0f - w0;
    Vec3 center, cr0, cr1;
    sdef_load_transform(vertex, center, cr0, cr1);
    const Quat rot = sdef_rotation(m0, m1, w0);
    return quat_rotate(rot, position - center) + mat4_transform_point(m0, cr0) * w0 +
           mat4_transform_point(m1, cr1) * w1;
}

}  // namespace

// bind（静置）姿态的骨骼世界矩阵 —— 唯一实现（票 21）。为什么只有这一条、以及「沿骨链累加」那条
// 在 float32 里为什么与它不等（single-leg-ik 实测 1.49011612e-08），见 skinning.h 的说明。
// 公式就是「T(绝对 origin)」：Bone::origin 是 PMX 的模型空间**绝对**坐标，静置旋转恒为单位
// （PMX 没有静置旋转），所以 bind 世界矩阵只有平移分量。
std::vector<Mat4> bind_world_matrices(const std::vector<Vec3>& bind_origins) {
    std::vector<Mat4> out;
    out.reserve(bind_origins.size());
    for (const Vec3& origin : bind_origins) out.push_back(mat4_from_trs(origin, Quat{}));
    return out;
}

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
        case VertexBoneType::Sdef: {
            if (n >= 2) {
                const Mat4& m0 = world_of(worlds, weights[0].bone);
                const Mat4& m1 = world_of(worlds, weights[1].bone);
                const float w0 = weights[0].weight;
                out_positions[i] = sdef_point(vertex, position, m0, m1, w0);
                if (out_normals != nullptr) {
                    // saba 的 SDEF 法线只吃旋转混合（PMXModel.cpp:1053）；旋转保持长度，归一化是幂等的。
                    (*out_normals)[i] = normalize(quat_rotate(sdef_rotation(m0, m1, w0), vertex.normal));
                }
                break;
            }
            // 权重不足 2 项 = 畸变输入：退回下面的单骨/静置语义（不崩）。
            [[fallthrough]];
        }
        case VertexBoneType::Bdef1: {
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
