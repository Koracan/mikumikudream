#include "operators/registry.h"

#include "core/sha256.h"
#include "fixtures/probe.h"
#include "io/pmx_file.h"
#include "io/text_encoding.h"
#include "io/vmd_file.h"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <string>
#include <vector>

#include "fixtures/fixture_specs.h"

#include "fixtures/fixture_specs_builders.h"
#include "fixtures/fixture_specs_texts.h"

namespace mmdm {
namespace fixtures {

void make_tube(io::PmxFile& model, int first_bone, int bone_count, float height) {
    const int segments = 12;
    for (int ring = 0; ring < 2; ++ring) {
        for (int i = 0; i < segments; ++i) {
            const double angle = 6.283185307179586 * double(i) / double(segments);
            const float x = float(0.2 * std::cos(angle));
            const float z = float(0.2 * std::sin(angle));
            io::PmxVertex v;
            v.position[0] = x;
            v.position[1] = ring == 0 ? height : 0.0f;
            v.position[2] = z;
            v.normal[0] = x * 5.0f;
            v.normal[2] = z * 5.0f;
            v.uv[0] = float(i) / float(segments);
            v.uv[1] = float(ring);
            for (int k = 0; k < model.setting.additional_uv; ++k)
                v.additional_uv.insert(v.additional_uv.end(), {0.1f * float(k + 1), 0.2f, 0.3f, 0.4f});
            const std::size_t n = model.vertices.size();
            const int bones = bone_count > 0 ? bone_count : 1;
            const int b0 = first_bone + int(n % std::size_t(bones));
            if (n % 3 == 0) {
                v.skinning.type = io::PmxSkinningType::BDef1;
                v.skinning.bone_index[0] = b0;
                v.skinning.bone_weight[0] = 1.0f;
            } else if (n % 3 == 1) {
                v.skinning.type = io::PmxSkinningType::BDef2;
                v.skinning.bone_index[0] = b0;
                v.skinning.bone_index[1] = first_bone + (b0 - first_bone + 1) % bones;
                v.skinning.bone_weight[0] = 0.75f;
                v.skinning.bone_weight[1] = 0.25f;
            } else {
                v.skinning.type = io::PmxSkinningType::BDef4;
                for (int k = 0; k < 4; ++k) {
                    v.skinning.bone_index[k] = first_bone + (b0 - first_bone + k) % bones;
                    v.skinning.bone_weight[k] = 0.4f - 0.1f * float(k);
                }
            }
            v.edge = 1.0f;
            model.vertices.push_back(v);
        }
    }
    for (int i = 0; i < segments; ++i) {
        const std::int32_t a = i;
        const std::int32_t b = (i + 1) % segments;
        model.indices.insert(model.indices.end(), {a, b, a + segments});
        model.indices.insert(model.indices.end(), {b, b + segments, a + segments});
    }
}

io::PmxBone make_bone(const std::string& name, const std::string& name_en, std::int32_t parent,
                      float x, float y, float z) {
    io::PmxBone bone;
    bone.name = name;
    bone.name_en = name_en;
    bone.parent_index = parent;
    bone.position[0] = x; bone.position[1] = y; bone.position[2] = z;
    bone.tail_offset[1] = 0.2f;
    bone.flags = io::pmx_bone_flag::kRotatable | io::pmx_bone_flag::kMovable | io::pmx_bone_flag::kVisible |
                 io::pmx_bone_flag::kControllable;
    return bone;
}

void add_material(io::PmxFile& model, const std::string& name, std::int32_t index_count) {
    io::PmxMaterial m;
    m.name = name;
    m.index_count = index_count;
    m.edge_size = 0.5f;
    model.materials.push_back(m);
}

void add_root_frame(io::PmxFile& model, bool with_exp) {
    io::PmxFrame root;
    root.name = "Root";
    root.special_flag = 1;
    io::PmxFrameElement e;
    e.target = 0;
    e.index = 0;
    root.elements.push_back(e);
    model.frames.push_back(root);
    if (with_exp) {
        io::PmxFrame exp;
        exp.name = "表情";
        exp.special_flag = 1;
        for (std::size_t i = 0; i < model.morphs.size(); ++i) {
            io::PmxFrameElement me;
            me.target = 1;
            me.index = static_cast<std::int32_t>(i);
            exp.elements.push_back(me);
        }
        model.frames.push_back(exp);
    }
}

io::PmxMorphVertexOffset vtx_offset(std::int32_t index, float x, float y, float z) {
    io::PmxMorphVertexOffset o;
    o.vertex_index = index;
    o.offset[0] = x; o.offset[1] = y; o.offset[2] = z;
    return o;
}

constexpr float kFixtureMorphOffset = 0.05f;

//   每份样机都必须有 >= 1 个顶点形态 + 一个 表情 表示枠（元素数 == 形态数）：真实 MMD 9.32 对
//   「0 形态 + 只有 Root 一个表示枠」的模型会在模型信息对话框之后挂住几秒然后退出（实测；
//   mmd_tools 独立导出的同形状文件一样崩）。这是模型**内容完整性**的问题，不是编码问题。
void add_test_vertex_morph(io::PmxFile& model) {
    io::PmxMorph morph;
    morph.name = kFixtureMorphName;
    morph.name_en = "test-push";
    morph.category = io::PmxMorphCategory::Other;
    morph.type = io::PmxMorphType::Vertex;
    morph.vertex_offsets.push_back(vtx_offset(0, 0.0f, kFixtureMorphOffset, 0.0f));
    morph.vertex_offsets.push_back(vtx_offset(5, 0.0f, -kFixtureMorphOffset, 0.0f));
    model.morphs.push_back(morph);
}

io::VmdBezier curve(std::uint8_t x1, std::uint8_t y1, std::uint8_t x2, std::uint8_t y2) {
    io::VmdBezier c;
    c.x1 = x1; c.y1 = y1; c.x2 = x2; c.y2 = y2;
    return c;
}

io::VmdBoneKey bone_key(const std::string& name, std::uint32_t frame, float x, float y, float z) {
    io::VmdBoneKey key;
    key.bone_name = name;
    key.frame = frame;
    key.position[0] = x; key.position[1] = y; key.position[2] = z;
    return key;
}

std::string original_bone_name(const io::PmxFile& model, const std::string& name_en) {
    for (const io::PmxBone& bone : model.bones) {
        if (bone.name_en == name_en) return bone.name;
    }
    return name_en;  // 兜底：找不到就把英语名原样用（测试会抓出来）
}

std::string legacy_camera_violation_with_ik() {
    return std::string(kLegacyCameraViolation) + ", and the IK segment sits after it, so real MMD never reads it";
}

void add_camera_track(io::VmdFile& vmd, std::uint32_t last_frame) {
    io::VmdCameraKey first;
    first.frame = 0;
    first.distance = -25.0f;
    first.position[0] = 0.0f;
    first.position[1] = 8.0f;
    first.position[2] = 0.0f;
    first.rotation[0] = 0.1f;
    first.rotation[1] = 0.0f;
    first.rotation[2] = 0.0f;
    first.fov_degrees = 30;
    for (int c = 0; c < 6; ++c) first.curve[c] = curve(20, 20, 107, 107);
    first.curve[io::kVmdCameraDistance] = curve(12, 44, 88, 100);
    vmd.camera_keys.push_back(first);

    const std::uint32_t mid = last_frame >= 2 ? last_frame / 2 : last_frame;
    io::VmdCameraKey middle;
    middle.frame = mid;
    middle.distance = -40.0f;  // 非默认距离
    middle.position[0] = 5.5f;
    middle.position[1] = 3.0f;
    middle.position[2] = -12.0f;
    middle.rotation[0] = 0.25f;
    middle.rotation[1] = 0.75f;
    middle.rotation[2] = -0.05f;
    middle.fov_degrees = 45;  // 非默认视野角
    middle.curve[0] = curve(8, 12, 96, 100);
    middle.curve[1] = curve(30, 5, 118, 90);
    middle.curve[2] = curve(20, 20, 107, 107);
    middle.curve[3] = curve(64, 8, 95, 96);
    middle.curve[4] = curve(12, 44, 88, 100);
    middle.curve[5] = curve(100, 2, 8, 120);
    vmd.camera_keys.push_back(middle);

    io::VmdCameraKey last;
    last.frame = last_frame;
    last.distance = -18.5f;
    last.position[0] = -4.0f;
    last.position[1] = 1.5f;
    last.position[2] = 6.0f;
    last.rotation[0] = -0.15f;
    last.rotation[1] = -0.35f;
    last.rotation[2] = 0.05f;
    last.fov_degrees = 22;
    last.curve[0] = curve(20, 20, 107, 107);
    last.curve[1] = curve(20, 20, 107, 107);
    last.curve[2] = curve(40, 60, 60, 40);
    last.curve[3] = curve(20, 20, 107, 107);
    last.curve[4] = curve(126, 1, 1, 126);
    last.curve[5] = curve(20, 20, 107, 107);
    vmd.camera_keys.push_back(last);
}


io::VmdFile make_host_motion(const std::string& model_name, const std::string& bone,
                             std::uint32_t last_frame, float step_x, float degrees_per_frame) {
    io::VmdFile vmd;
    vmd.version = 2;
    vmd.model_name = model_name;
    for (std::uint32_t frame = 0; frame <= last_frame; ++frame) {
        const float half = 3.14159265358979323846f / 180.0f * degrees_per_frame * float(frame) * 0.5f;
        io::VmdBoneKey key = bone_key(bone, frame, step_x * float(frame), 0.0f, 0.0f);
        key.rotation[2] = std::sin(half);
        key.rotation[3] = std::cos(half);
        for (int c = 0; c < 4; ++c) key.curve[c] = curve(20, 20, 107, 107);
        vmd.bone_keys.push_back(key);
    }
    return vmd;
}

//      摆臂**正好水平**（离重力方向 90°），刚体胶囊也绕 Z 转 -90° 与摆臂同向。
//      若真值仍只有几度，那就是「这条链在 MMD 里没有被推进」的直接证据。
}  // namespace fixtures
}  // namespace mmdm
