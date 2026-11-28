#include "eval/skinning.h"

#include "cpu_render/vertex_format.h"

#include <algorithm>
#include <cstddef>

namespace mmdm {

void build_skin_mesh(const ModelAsset &asset, SkinMesh *mesh) {
    const std::size_t count = asset.vertices.size();
    mesh->vertex_count = count;
    mesh->rest.assign(count * cpu_render::kViewportVertexFloats, 0.0f);
    mesh->attributes.assign(count * cpu_render::kSkinAttributeFloats, 0.0f);
    for (std::size_t i = 0; i < count; i++) {
        const Vertex &vertex = asset.vertices[i];
        float *rest = &mesh->rest[i * cpu_render::kViewportVertexFloats];
        rest[0] = vertex.origin.x;
        rest[1] = vertex.origin.y;
        rest[2] = vertex.origin.z;
        rest[3] = vertex.normal.x;
        rest[4] = vertex.normal.y;
        rest[5] = vertex.normal.z;
        rest[6] = vertex.texcoord.x;
        rest[7] = vertex.texcoord.y;
        float *cells = &mesh->attributes[i * cpu_render::kSkinAttributeFloats];
        for (int k = 0; k < cpu_render::kMaxSkinBones; k++) {
            const VertexBoneWeight &weight = vertex.bone_weights[k];
            cells[cpu_render::kSkinAttributeBonesCell + k] = static_cast<float>(weight.bone);
            cells[cpu_render::kSkinAttributeWeightsCell + k] = weight.weight;
        }
        cells[cpu_render::kSkinAttributeKindCell] = static_cast<float>(static_cast<int>(vertex.bone_type));
        cells[cpu_render::kSkinAttributeWeightCountCell] = static_cast<float>(vertex.num_bone_weights);
        cells[cpu_render::kSkinAttributeSdefCenterCell + 0] = vertex.sdef_c.x;
        cells[cpu_render::kSkinAttributeSdefCenterCell + 1] = vertex.sdef_c.y;
        cells[cpu_render::kSkinAttributeSdefCenterCell + 2] = vertex.sdef_c.z;
        cells[cpu_render::kSkinAttributeSdefOffset0Cell + 0] = vertex.sdef_r0.x;
        cells[cpu_render::kSkinAttributeSdefOffset0Cell + 1] = vertex.sdef_r0.y;
        cells[cpu_render::kSkinAttributeSdefOffset0Cell + 2] = vertex.sdef_r0.z;
        cells[cpu_render::kSkinAttributeSdefOffset1Cell + 0] = vertex.sdef_r1.x;
        cells[cpu_render::kSkinAttributeSdefOffset1Cell + 1] = vertex.sdef_r1.y;
        cells[cpu_render::kSkinAttributeSdefOffset1Cell + 2] = vertex.sdef_r1.z;
    }

    //   形态的顶点偏移按顶点聚成一条扁平的流：每个顶点那一段的先后就是形态声明的先后，于是逐顶点加
    //   出来的和与逐顶点一个容器时逐位相同（同一个加法顺序），而容器只有一条。
    std::vector<std::uint32_t> start(count + 1, 0);
    std::size_t total = 0;
    for (std::size_t m = 0; m < asset.morphs.size(); m++) {
        if (asset.morphs[m].type != MorphType::Vertex)
            continue;
        for (const MorphVertexOffset &offset : asset.morphs[m].vertices) {
            if (offset.vertex >= count)
                continue;
            start[offset.vertex + 1] += 1;
            total += 1;
        }
    }
    for (std::size_t i = 0; i < count; i++)
        start[i + 1] += start[i];
    mesh->morph_hits.assign(total * static_cast<std::size_t>(cpu_render::kMorphHitFloats), 0.0f);
    std::vector<std::uint32_t> cursor(start.begin(), start.end() - 1);
    for (std::size_t m = 0; m < asset.morphs.size(); m++) {
        if (asset.morphs[m].type != MorphType::Vertex)
            continue;
        for (const MorphVertexOffset &offset : asset.morphs[m].vertices) {
            if (offset.vertex >= count)
                continue;
            float *hit = &mesh->morph_hits[static_cast<std::size_t>(cursor[offset.vertex]++) *
                                           static_cast<std::size_t>(cpu_render::kMorphHitFloats)];
            hit[0] = static_cast<float>(m);
            hit[1] = offset.offset.x;
            hit[2] = offset.offset.y;
            hit[3] = offset.offset.z;
        }
    }
    for (std::size_t i = 0; i < count; i++) {
        float *cells = &mesh->attributes[i * cpu_render::kSkinAttributeFloats];
        cells[cpu_render::kSkinAttributeMorphStartCell] = static_cast<float>(start[i]);
        cells[cpu_render::kSkinAttributeMorphCountCell] = static_cast<float>(start[i + 1] - start[i]);
    }
}

void skin_vertices(const ModelAsset &asset, const std::vector<Mat4> &worlds, const std::vector<float> &morph_weights,
                   std::vector<Vec3> &out_positions, std::vector<Vec3> *out_normals, SkinScratch *scratch,
                   const std::vector<std::uint32_t> *only) {
    SkinScratch allocated;
    SkinScratch &work = scratch != nullptr ? *scratch : allocated;
    const bool mesh_holds = work.mesh.vertex_count == asset.vertices.size() &&
                            work.mesh_vertices == static_cast<const void *>(asset.vertices.data()) &&
                            work.mesh_count == asset.vertices.size() && work.mesh_morphs == asset.morphs.size();
    if (!mesh_holds) {
        build_skin_mesh(asset, &work.mesh);
        work.mesh_vertices = asset.vertices.data();
        work.mesh_count = asset.vertices.size();
        work.mesh_morphs = asset.morphs.size();
        work.grown++;
    }
    cpu_render::SkinSource source;
    source.rest = work.mesh.rest.empty() ? nullptr : work.mesh.rest.data();
    source.attributes = work.mesh.attributes.empty() ? nullptr : work.mesh.attributes.data();
    source.vertex_count = work.mesh.vertex_count;
    source.morph_hits = work.mesh.morph_hits.empty() ? nullptr : work.mesh.morph_hits.data();
    source.bone_matrices = worlds.empty() ? nullptr : worlds.data();
    source.bone_count = worlds.size();
    source.morph_weights = morph_weights.empty() ? nullptr : morph_weights.data();
    source.morph_weight_count = morph_weights.size();
    const std::uint32_t *which = only == nullptr ? nullptr : only->data();
    const std::size_t count = only == nullptr ? 0 : only->size();
    if (out_normals != nullptr) {
        cpu_render::skin_vertices(source, &out_positions, out_normals, which, count);
    } else {
        grow_to(work.normals_only, work.mesh.vertex_count, &work.grown);
        cpu_render::skin_vertices(source, &out_positions, &work.normals_only, which, count);
    }
}

std::vector<Mat4> bind_world_matrices(const std::vector<Vec3> &bind_origins) {
    std::vector<Mat4> out;
    out.reserve(bind_origins.size());
    for (const Vec3 &origin : bind_origins)
        out.push_back(mat4_from_trs(origin, Quat{}));
    return out;
}

}
