#include "fixtures/fixture_specs.h"
#include "fixtures/fixture_specs_builders.h"
#include "fixtures/fixture_specs_makers.h"

#include <cstdint>
#include <string>

namespace mmdm {
namespace fixtures {
namespace {

constexpr float kRedDiffuse[3] = {0.85f, 0.15f, 0.15f};
constexpr float kGreenDiffuse[3] = {0.15f, 0.80f, 0.15f};
constexpr float kBlueDiffuse[3] = {0.15f, 0.15f, 0.85f};

io::PmxVertex quad_corner(float x, float y, float normal_x, float normal_y, float normal_z, float u, float v) {
    io::PmxVertex vertex;
    vertex.position[0] = x;
    vertex.position[1] = y;
    vertex.position[2] = 0.0f;
    vertex.normal[0] = normal_x;
    vertex.normal[1] = normal_y;
    vertex.normal[2] = normal_z;
    vertex.uv[0] = u;
    vertex.uv[1] = v;
    vertex.edge = 1.0f;
    vertex.skinning.type = io::PmxSkinningType::BDef1;
    vertex.skinning.bone_index[0] = 0;
    vertex.skinning.bone_weight[0] = 1.0f;
    return vertex;
}

void add_quad_indices(io::PmxFile &model, std::int32_t a, std::int32_t b, std::int32_t c, std::int32_t d) {
    model.indices.insert(model.indices.end(), {a, b, c, a, c, d});
}

// 三块并排、互不重叠的方块：一块法线朝 +z、四角从 +z 看逆时针，一块法线朝 -z、四角从 +z 看顺时针。
// 两块各自自洽（声明的法线就在它被看见的那一面），它们是同一块方块的两面，正是"哪一面算正面"那一问的两边。
void add_quad_facing_plus_z(io::PmxFile &model, float left, float right, float bottom, float top) {
    const std::int32_t base = static_cast<std::int32_t>(model.vertices.size());
    model.vertices.push_back(quad_corner(left, bottom, 0.0f, 0.0f, 1.0f, 0.0f, 0.0f));
    model.vertices.push_back(quad_corner(right, bottom, 0.0f, 0.0f, 1.0f, 1.0f, 0.0f));
    model.vertices.push_back(quad_corner(right, top, 0.0f, 0.0f, 1.0f, 1.0f, 1.0f));
    model.vertices.push_back(quad_corner(left, top, 0.0f, 0.0f, 1.0f, 0.0f, 1.0f));
    add_quad_indices(model, base, base + 1, base + 2, base + 3);
}

void add_quad_facing_minus_z(io::PmxFile &model, float left, float right, float bottom, float top) {
    const std::int32_t base = static_cast<std::int32_t>(model.vertices.size());
    model.vertices.push_back(quad_corner(left, bottom, 0.0f, 0.0f, -1.0f, 0.0f, 0.0f));
    model.vertices.push_back(quad_corner(left, top, 0.0f, 0.0f, -1.0f, 0.0f, 1.0f));
    model.vertices.push_back(quad_corner(right, top, 0.0f, 0.0f, -1.0f, 1.0f, 1.0f));
    model.vertices.push_back(quad_corner(right, bottom, 0.0f, 0.0f, -1.0f, 1.0f, 0.0f));
    add_quad_indices(model, base, base + 1, base + 2, base + 3);
}

void add_colour_material(io::PmxFile &model, const std::string &name, const float rgb[3], std::uint8_t draw_flag) {
    add_material(model, name, 6);
    io::PmxMaterial &material = model.materials.back();
    material.diffuse[0] = rgb[0];
    material.diffuse[1] = rgb[1];
    material.diffuse[2] = rgb[2];
    material.diffuse[3] = 1.0f;
    material.draw_flag = draw_flag;
}

io::VmdFile still_motion(const io::PmxFile &model) {
    io::VmdFile vmd;
    vmd.version = 2;
    vmd.model_name = model.model_name;
    io::VmdBoneKey key = bone_key("root", 0, 0.0f, 0.0f, 0.0f);
    for (int c = 0; c < 4; ++c)
        key.curve[c] = curve(20, 20, 107, 107);
    vmd.bone_keys.push_back(key);
    return vmd;
}

}

Fixture make_two_facing_quads() {
    Fixture f;
    f.id = "two-facing-quads";
    f.serves = "165";
    io::PmxFile &m = f.pmx;
    m.model_name = "two-facing-quads";
    m.model_name_en = f.id;
    m.setting.bone_index_size = 1;
    m.setting.vertex_index_size = 1;
    m.bones.push_back(make_bone("root", "root", -1, 0.0f, 0.0f, 0.0f));

    add_quad_facing_plus_z(m, -11.0f, -7.0f, 8.0f, 11.0f);
    add_colour_material(m, "facing-plus-z", kRedDiffuse, 0x00);
    add_quad_facing_minus_z(m, -2.0f, 2.0f, 8.0f, 11.0f);
    add_colour_material(m, "facing-minus-z", kGreenDiffuse, 0x00);
    add_quad_facing_minus_z(m, 7.0f, 11.0f, 8.0f, 11.0f);
    add_colour_material(m, "facing-minus-z-unculled", kBlueDiffuse, 0x01);

    add_root_frame(m, false);
    f.vmd = still_motion(m);
    return f;
}

}
}
