#include "fixtures/fixture_specs.h"
#include "fixtures/fixture_specs_builders.h"
#include "fixtures/fixture_specs_makers.h"

#include <cstdint>
#include <string>

namespace mmdm {
namespace fixtures {
namespace {

// 四角按从 -z 看逆时针排、法线朝 -z：可见的那一面与声明的法线必须是同一面（默认相机站在 -z 那一边）。
io::PmxVertex quad_corner(float x, float y, float z, float u, float v) {
    io::PmxVertex vertex;
    vertex.position[0] = x;
    vertex.position[1] = y;
    vertex.position[2] = z;
    vertex.normal[0] = 0.0f;
    vertex.normal[1] = 0.0f;
    vertex.normal[2] = -1.0f;
    vertex.uv[0] = u;
    vertex.uv[1] = v;
    vertex.edge = 1.0f;
    vertex.skinning.type = io::PmxSkinningType::BDef1;
    vertex.skinning.bone_index[0] = 0;
    vertex.skinning.bone_weight[0] = 1.0f;
    return vertex;
}

void add_quad_indices(io::PmxFile &model, std::int32_t a, std::int32_t b, std::int32_t c, std::int32_t d) {
    model.indices.insert(model.indices.end(), {a, c, b, a, d, c});
}

void add_quad(io::PmxFile &model, float left, float right, float bottom, float top, float z) {
    const std::int32_t base = static_cast<std::int32_t>(model.vertices.size());
    model.vertices.push_back(quad_corner(left, bottom, z, 0.0f, 0.0f));
    model.vertices.push_back(quad_corner(right, bottom, z, 1.0f, 0.0f));
    model.vertices.push_back(quad_corner(right, top, z, 1.0f, 1.0f));
    model.vertices.push_back(quad_corner(left, top, z, 0.0f, 1.0f));
    add_quad_indices(model, base, base + 1, base + 2, base + 3);
}

void add_block_material(io::PmxFile &model, const std::string &name, const float rgb[3], float opacity) {
    add_material(model, name, 6);
    io::PmxMaterial &material = model.materials.back();
    for (int channel = 0; channel < 3; ++channel)
        material.diffuse[channel] = rgb[channel];
    material.diffuse[3] = opacity;
}

io::VmdFile still_motion(const io::PmxFile &model) {
    io::VmdFile vmd;
    vmd.version = 2;
    vmd.model_name = model.model_name;
    io::VmdBoneKey key = bone_key(original_bone_name(model, "root"), 0, 0.0f, 0.0f, 0.0f);
    for (int c = 0; c < 4; ++c)
        key.curve[c] = curve(20, 20, 107, 107);
    vmd.bone_keys.push_back(key);
    return vmd;
}

// 两块同样大小的方块在画面上互相重叠、深度上一前一后：近的那块半透明（不透明度 0.5、红占优），
// 远的那块不透明（绿占优）。两份样机的几何相同，只有材质在资产里的先后不同。
constexpr float kOpaqueDiffuse[3] = {0.20f, 0.80f, 0.50f};
constexpr float kTranslucentDiffuse[3] = {0.85f, 0.20f, 0.35f};
constexpr float kTranslucentOpacity = 0.5f;
constexpr float kOpaqueLeft = -1.0f;
constexpr float kOpaqueRight = 4.0f;
constexpr float kOpaqueZ = 3.0f;
constexpr float kTranslucentLeft = -4.0f;
constexpr float kTranslucentRight = 1.0f;
constexpr float kTranslucentZ = -3.0f;
constexpr float kBottom = 8.0f;
constexpr float kTop = 12.0f;

void add_the_opaque_block(io::PmxFile &model) {
    add_quad(model, kOpaqueLeft, kOpaqueRight, kBottom, kTop, kOpaqueZ);
    add_block_material(model, "opaque-block", kOpaqueDiffuse, 1.0f);
}

void add_the_translucent_block(io::PmxFile &model) {
    add_quad(model, kTranslucentLeft, kTranslucentRight, kBottom, kTop, kTranslucentZ);
    add_block_material(model, "translucent-block", kTranslucentDiffuse, kTranslucentOpacity);
}

Fixture make_blend_pair(const std::string &id, bool opaque_first) {
    Fixture f;
    f.id = id;
    f.serves = "167";
    io::PmxFile &m = f.pmx;
    m.model_name = id;
    m.model_name_en = id;
    m.setting.bone_index_size = 1;
    m.setting.vertex_index_size = 1;
    m.bones.push_back(make_bone("root", "root", -1, 0.0f, 0.0f, 0.0f));
    if (opaque_first) {
        add_the_opaque_block(m);
        add_the_translucent_block(m);
    } else {
        add_the_translucent_block(m);
        add_the_opaque_block(m);
    }
    add_root_frame(m, false);
    f.vmd = still_motion(m);
    return f;
}

}

Fixture make_blend_back_to_front() { return make_blend_pair("blend-back-to-front", true); }

Fixture make_blend_front_to_back() { return make_blend_pair("blend-front-to-back", false); }

}
}
