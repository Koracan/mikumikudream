#include "eval/penetration_parts.h"

#include <algorithm>

namespace mmdm {

namespace {

//   Which material owns which vertex: a vertex two materials' triangles share belongs to the one the asset lists first,
//   because a vertex is drawn by the first material that reaches it and not by the last.
void name_the_vertex_parts(const ModelAsset &asset, PenetrationParts *out) {
    const std::size_t vertices = asset.vertices.size();
    out->vertex_part.assign(vertices, kNoPart);
    std::size_t at = 0;
    for (std::size_t material = 0; material < asset.materials.size(); material++) {
        const std::size_t end =
            std::min(at + static_cast<std::size_t>(asset.materials[material].vertex_index_count), asset.indices.size());
        for (; at + 3 <= end; at += 3) {
            for (std::size_t corner = 0; corner < 3; corner++) {
                const std::uint32_t vertex = asset.indices[at + corner];
                if (vertex < vertices && out->vertex_part[vertex] == kNoPart)
                    out->vertex_part[vertex] = static_cast<std::uint32_t>(material);
            }
        }
        at = end;
    }
}

//   Whether the bone carrying most of each vertex is one the solver drives, and which bone that is. Both are read here so
//   that a tier and the reverse index over the bones are one walk over the weights and not two.
void name_the_tiers(const ModelAsset &asset, PenetrationParts *out) {
    const std::size_t vertices = asset.vertices.size();
    const std::size_t bones = asset.skeleton.bones.size();
    out->vertex_is_soft.assign(vertices, 0);
    out->vertex_bone.assign(vertices, -1);
    for (std::size_t at = 0; at < vertices; at++) {
        const Vertex &vertex = asset.vertices[at];
        const int carried = std::min<int>(vertex.num_bone_weights, static_cast<int>(kMaxVertexBoneWeights));
        std::int32_t dominant = -1;
        float heaviest = 0.0f;
        for (int one = 0; one < carried; one++) {
            const VertexBoneWeight &weight = vertex.bone_weights[static_cast<std::size_t>(one)];
            if (weight.bone < 0 || static_cast<std::size_t>(weight.bone) >= bones)
                continue;
            if (dominant >= 0 && weight.weight <= heaviest)
                continue;
            dominant = weight.bone;
            heaviest = weight.weight;
        }
        out->vertex_bone[at] = dominant;
        out->vertex_is_soft[at] =
            dominant >= 0 && bone_is_driven_by_physics(asset, static_cast<BoneIndex>(dominant)) ? 1 : 0;
    }
}

//   Which display frame lists which bone. A frame listing no bone is no bone group, and a bone no frame lists belongs to
//   the one group that holds only such bones, so it can never be read as part of a frame.
void name_the_bone_parts(const ModelAsset &asset, PenetrationParts *out) {
    const std::size_t bones = asset.skeleton.bones.size();
    out->bone_part.assign(bones, kNoPart);
    std::uint32_t groups = 0;
    for (const DisplayFrame &frame : asset.display_frames) {
        bool lists_a_bone = false;
        for (const DisplayFrameItem &item : frame.items) {
            if (item.type == DisplayFrameItemType::Bone && item.bone >= 0 &&
                static_cast<std::size_t>(item.bone) < bones)
                lists_a_bone = true;
        }
        if (!lists_a_bone)
            continue;
        for (const DisplayFrameItem &item : frame.items) {
            if (item.type != DisplayFrameItemType::Bone || item.bone < 0 ||
                static_cast<std::size_t>(item.bone) >= bones)
                continue;
            if (out->bone_part[static_cast<std::size_t>(item.bone)] == kNoPart)
                out->bone_part[static_cast<std::size_t>(item.bone)] = groups;
        }
        groups += 1;
    }
    bool any_unframed = false;
    for (const std::uint32_t part : out->bone_part)
        any_unframed = any_unframed || part == kNoPart;
    if (any_unframed) {
        for (std::uint32_t &part : out->bone_part) {
            if (part == kNoPart)
                part = groups;
        }
        groups += 1;
    }
    out->bone_groups = groups;
}

//   The vertices each bone carries most of, one run per bone.
void index_the_bones(const ModelAsset &asset, PenetrationParts *out) {
    const std::size_t bones = asset.skeleton.bones.size();
    out->bone_vertex_start.assign(bones + 1, 0);
    for (const std::int32_t bone : out->vertex_bone) {
        if (bone >= 0)
            out->bone_vertex_start[static_cast<std::size_t>(bone) + 1] += 1;
    }
    for (std::size_t bone = 0; bone < bones; bone++)
        out->bone_vertex_start[bone + 1] += out->bone_vertex_start[bone];
    out->bone_vertices.assign(out->bone_vertex_start[bones], 0);
    std::vector<std::uint32_t> cursor(out->bone_vertex_start.begin(), out->bone_vertex_start.end() - 1);
    for (std::size_t vertex = 0; vertex < out->vertex_bone.size(); vertex++) {
        const std::int32_t bone = out->vertex_bone[vertex];
        if (bone < 0)
            continue;
        out->bone_vertices[cursor[static_cast<std::size_t>(bone)]++] = static_cast<std::uint32_t>(vertex);
    }
}

}

void derive_penetration_parts(const ModelAsset &asset, PenetrationParts *out) {
    name_the_vertex_parts(asset, out);
    name_the_tiers(asset, out);
    name_the_bone_parts(asset, out);
    index_the_bones(asset, out);
    std::vector<bool> occupied(asset.materials.size(), false);
    for (const std::uint32_t part : out->vertex_part) {
        if (part != kNoPart)
            occupied[part] = true;
    }
    for (const bool one : occupied)
        out->vertex_groups += one ? 1 : 0;
}

}
