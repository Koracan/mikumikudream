import mmdm.types;
import mmdm.math;
#include "cpu_render/skinning.h"
#include "cpu_render/vertex_format.h"

#include <cstddef>

namespace mmdm {
namespace cpu_render {
namespace {

const Mat4 &identity() {
    static const Mat4 kIdentity;
    return kIdentity;
}

//   没有骨的那一档就是流最后那一行（它按构造是单位矩阵）：越界与负数都落到它上面，于是这一侧没有
//   第二处"没有骨"的判断。流本身不在时才是那一个静态的单位矩阵。
const Mat4 &row_of(const SkinSource &source, int bone) {
    if (source.bone_matrices == nullptr)
        return identity();
    if (bone < 0 || static_cast<std::size_t>(bone) >= source.bone_count)
        return source.bone_matrices[source.bone_count];
    return source.bone_matrices[bone];
}

float weight_of(const SkinSource &source, std::size_t morph) {
    return morph < source.morph_weight_count ? source.morph_weights[morph] : 0.0f;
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

void sdef_load_transform(const float *cells, Vec3 &center, Vec3 &cr0, Vec3 &cr1) {
    const float w0 = cells[kSkinAttributeWeightsCell];
    const float w1 = 1.0f - w0;
    const float *c = cells + kSkinAttributeSdefCenterCell;
    const float *o0 = cells + kSkinAttributeSdefOffset0Cell;
    const float *o1 = cells + kSkinAttributeSdefOffset1Cell;
    const Vec3 centre{c[0], c[1], c[2]};
    const Vec3 r0_source{o0[0], o0[1], o0[2]};
    const Vec3 r1_source{o1[0], o1[1], o1[2]};
    const Vec3 rw = r0_source * w0 + r1_source * w1;
    const Vec3 r0 = centre + r0_source - rw;
    const Vec3 r1 = centre + r1_source - rw;
    center = centre;
    cr0 = (centre + r0) * 0.5f;
    cr1 = (centre + r1) * 0.5f;
}

Quat sdef_rotation(const Mat4 &m0, const Mat4 &m1, float w0) {
    return quat_slerp(quat_from_mat4(m0), quat_from_mat4(m1), 1.0f - w0);
}

Vec3 sdef_point(const float *cells, const Vec3 &position, const Mat4 &m0, const Mat4 &m1, float w0) {
    const float w1 = 1.0f - w0;
    Vec3 center, cr0, cr1;
    sdef_load_transform(cells, center, cr0, cr1);
    const Quat rot = sdef_rotation(m0, m1, w0);
    return quat_rotate(rot, position - center) + mat4_transform_point(m0, cr0) * w0 +
           mat4_transform_point(m1, cr1) * w1;
}

}

void skin_vertices(const SkinSource &source, std::vector<Vec3> *positions, std::vector<Vec3> *normals,
                   const std::uint32_t *which, std::size_t count) {
    const bool every_vertex = which == nullptr;
    if (every_vertex) {
        count = source.vertex_count;
        positions->assign(count, Vec3{});
        normals->assign(count, Vec3{});
    } else if (positions->size() < source.vertex_count || normals->size() < source.vertex_count) {
        return;
    }
    if (source.rest == nullptr || source.attributes == nullptr || count == 0)
        return;
    Vec3 *out_positions = positions->data();
    Vec3 *out_normals = normals->data();
    for (std::size_t step = 0; step < count; step++) {
        const std::size_t i = every_vertex ? step : which[step];
        if (i >= source.vertex_count)
            continue;
        const float *rest = source.rest + i * kViewportVertexFloats;
        const float *cells = source.attributes + i * kSkinAttributeFloats;
        //   形态先叠在位置上（法线不吃形态）：偏移按顶点聚成的那一段，先后就是资产声明它们的先后。
        Vec3 position{rest[0], rest[1], rest[2]};
        if (source.morph_hits != nullptr) {
            const std::size_t from = static_cast<std::size_t>(cells[kSkinAttributeMorphStartCell]);
            const std::size_t hits = static_cast<std::size_t>(cells[kSkinAttributeMorphCountCell]);
            for (std::size_t k = 0; k < hits; k++) {
                const float *hit = source.morph_hits + (from + k) * kMorphHitFloats;
                const float weight = weight_of(source, static_cast<std::size_t>(hit[0]));
                //   权重是 0 的那一段不参与：与"这一份形态一个顶点也没动"是同一件事，少一次加法就少一次舍入。
                if (weight == 0.0f)
                    continue;
                position = position + Vec3{hit[1] * weight, hit[2] * weight, hit[3] * weight};
            }
        }
        const Vec3 rest_normal{rest[3], rest[4], rest[5]};
        const int kind = static_cast<int>(cells[kSkinAttributeKindCell]);
        const int weights = static_cast<int>(cells[kSkinAttributeWeightCountCell]);
        const float *bone_weights = cells + kSkinAttributeWeightsCell;
        switch (kind) {
        case 3: { // sdef
            if (weights >= 2) {
                const Mat4 &m0 = row_of(source, static_cast<int>(cells[kSkinAttributeBonesCell]));
                const Mat4 &m1 = row_of(source, static_cast<int>(cells[kSkinAttributeBonesCell + 1]));
                const float w0 = bone_weights[0];
                out_positions[i] = sdef_point(cells, position, m0, m1, w0);
                out_normals[i] = normalize(quat_rotate(sdef_rotation(m0, m1, w0), rest_normal));
                break;
            }
            [[fallthrough]];
        }
        case 0: { // bdef1
            if (weights >= 2) {
                const Mat4 &m0 = row_of(source, static_cast<int>(cells[kSkinAttributeBonesCell]));
                const Mat4 &m1 = row_of(source, static_cast<int>(cells[kSkinAttributeBonesCell + 1]));
                out_positions[i] = blend_point(m0, m1, bone_weights[0], position);
                out_normals[i] = normalize(blend_direction(m0, m1, bone_weights[0], rest_normal));
            } else if (weights == 1) {
                const Mat4 &m0 = row_of(source, static_cast<int>(cells[kSkinAttributeBonesCell]));
                out_positions[i] = mat4_transform_point(m0, position);
                out_normals[i] = normalize(mat4_transform_direction(m0, rest_normal));
            } else {
                out_positions[i] = position;
                out_normals[i] = rest_normal;
            }
            break;
        }
        case 1: { // bdef2
            const Mat4 &m0 = row_of(source, static_cast<int>(cells[kSkinAttributeBonesCell]));
            const Mat4 &m1 = weights >= 2 ? row_of(source, static_cast<int>(cells[kSkinAttributeBonesCell + 1])) : m0;
            out_positions[i] = blend_point(m0, m1, bone_weights[0], position);
            out_normals[i] = normalize(blend_direction(m0, m1, bone_weights[0], rest_normal));
            break;
        }
        case 2: { // bdef4
            Vec3 position_sum{};
            Vec3 normal_sum{};
            float weight_sum = 0.0f;
            for (int k = 0; k < weights && k < 4; k++) {
                const Mat4 &mk = row_of(source, static_cast<int>(cells[kSkinAttributeBonesCell + k]));
                position_sum = position_sum + mat4_transform_point(mk, position) * bone_weights[k];
                normal_sum = normal_sum + mat4_transform_direction(mk, rest_normal) * bone_weights[k];
                weight_sum += bone_weights[k];
            }
            if (weight_sum <= 0.0f) {
                out_positions[i] = position;
                out_normals[i] = rest_normal;
            } else {
                out_positions[i] = position_sum;
                out_normals[i] = normalize(normal_sum);
            }
            break;
        }
        default: {
            out_positions[i] = position;
            out_normals[i] = rest_normal;
            break;
        }
        }
    }
}

}
}
