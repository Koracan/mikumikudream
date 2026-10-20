#include "fixtures/fixture_specs.h"
#include "fixtures/fixture_specs_builders.h"
#include "fixtures/fixture_specs_makers.h"

#include <cstdint>
#include <string>

namespace mmdm {
namespace fixtures {
namespace {

constexpr float kRedDiffuse[3] = {0.8f, 0.2f, 0.2f};
constexpr float kBlueDiffuse[3] = {0.2f, 0.2f, 0.8f};

// 四角按从 -z 看逆时针排、法线朝 -z：可见的那一面与声明的法线必须是同一面（默认相机站在 -z 那一边）。
io::PmxVertex quad_corner(float x, float y, float u, float v, std::int32_t bone) {
    io::PmxVertex vertex;
    vertex.position[0] = x;
    vertex.position[1] = y;
    vertex.position[2] = 0.0f;
    vertex.normal[0] = 0.0f;
    vertex.normal[1] = 0.0f;
    vertex.normal[2] = -1.0f;
    vertex.uv[0] = u;
    vertex.uv[1] = v;
    vertex.edge = 1.0f;
    vertex.skinning.type = io::PmxSkinningType::BDef1;
    vertex.skinning.bone_index[0] = bone;
    vertex.skinning.bone_weight[0] = 1.0f;
    return vertex;
}

void add_quad_indices(io::PmxFile &model, std::int32_t a, std::int32_t b, std::int32_t c, std::int32_t d) {
    model.indices.insert(model.indices.end(), {a, c, b, a, d, c});
}

void add_colour_material(io::PmxFile &model, const std::string &name, const float rgb[3], std::int32_t index_count) {
    add_material(model, name, index_count);
    io::PmxMaterial &material = model.materials.back();
    material.diffuse[0] = rgb[0];
    material.diffuse[1] = rgb[1];
    material.diffuse[2] = rgb[2];
    material.diffuse[3] = 1.0f;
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

void add_single_root_bone(io::PmxFile &model) {
    model.setting.bone_index_size = 1;
    model.setting.vertex_index_size = 1;
    model.bones.push_back(make_bone("root", "root", -1, 0.0f, 0.0f, 0.0f));
    model.textures.push_back("tex/fixture.png");
}

struct MaterialFacts {
    const char *name;
    float diffuse[4];
    float ambient[3];
    float specular[3];
    float specular_power;
    std::uint8_t draw_flag;
    float edge_colour[3];
    float edge_size;
    std::int32_t diffuse_texture;
    std::int32_t sphere_texture;
    std::uint8_t sphere_mode;
    std::uint8_t common_toon;
    std::int32_t toon_texture;
};

constexpr MaterialFacts kMaterialFacts[] = {
    {"diffuse-map",
     {0.90f, 0.40f, 0.20f, 1.0f},
     {0.05f, 0.10f, 0.15f},
     {0.20f, 0.30f, 0.40f},
     8.0f,
     0x00,
     {0.0f, 0.0f, 0.0f},
     0.0f,
     0,
     -1,
     0,
     0,
     -1},
    {"sphere-multiply",
     {0.30f, 0.70f, 0.50f, 1.0f},
     {0.02f, 0.04f, 0.06f},
     {0.05f, 0.10f, 0.15f},
     16.0f,
     0x00,
     {0.0f, 0.0f, 0.0f},
     0.0f,
     -1,
     1,
     1,
     0,
     -1},
    {"sphere-add",
     {0.55f, 0.45f, 0.95f, 1.0f},
     {0.10f, 0.10f, 0.10f},
     {0.30f, 0.30f, 0.30f},
     4.0f,
     0x00,
     {0.0f, 0.0f, 0.0f},
     0.0f,
     -1,
     2,
     2,
     0,
     -1},
    {"sphere-subtexture",
     {0.25f, 0.25f, 0.25f, 1.0f},
     {0.03f, 0.03f, 0.03f},
     {0.50f, 0.50f, 0.50f},
     2.0f,
     0x00,
     {0.0f, 0.0f, 0.0f},
     0.0f,
     -1,
     3,
     3,
     0,
     -1},
    {"shared-toon",
     {0.80f, 0.80f, 0.30f, 1.0f},
     {0.12f, 0.12f, 0.12f},
     {0.10f, 0.10f, 0.10f},
     1.0f,
     0x00,
     {0.0f, 0.0f, 0.0f},
     0.0f,
     -1,
     -1,
     0,
     1,
     7},
    {"material-toon",
     {0.40f, 0.75f, 0.85f, 1.0f},
     {0.07f, 0.09f, 0.11f},
     {0.20f, 0.20f, 0.20f},
     3.0f,
     0x00,
     {0.0f, 0.0f, 0.0f},
     0.0f,
     -1,
     -1,
     0,
     0,
     4},
    {"culling-disabled",
     {0.70f, 0.20f, 0.70f, 1.0f},
     {0.04f, 0.02f, 0.06f},
     {0.40f, 0.10f, 0.40f},
     6.0f,
     0x01,
     {0.0f, 0.0f, 0.0f},
     0.0f,
     -1,
     -1,
     0,
     0,
     -1},
    {"translucent-edge",
     {0.95f, 0.90f, 0.10f, 0.4f},
     {0.01f, 0.01f, 0.01f},
     {0.60f, 0.60f, 0.60f},
     12.0f,
     0x10,
     {0.15f, 0.85f, 0.35f},
     1.75f,
     -1,
     -1,
     0,
     0,
     -1},
};

}

Fixture make_two_material_faces() {
    Fixture f;
    f.id = "two-material-faces";
    f.serves = "149";
    io::PmxFile &m = f.pmx;
    m.model_name = "two-material-faces";
    m.model_name_en = f.id;
    add_single_root_bone(m);
    m.vertices.push_back(quad_corner(-5.0f, 8.0f, 0.0f, 0.0f, 0));
    m.vertices.push_back(quad_corner(-1.0f, 8.0f, 1.0f, 0.0f, 0));
    m.vertices.push_back(quad_corner(-1.0f, 12.0f, 1.0f, 1.0f, 0));
    m.vertices.push_back(quad_corner(-5.0f, 12.0f, 0.0f, 1.0f, 0));
    add_quad_indices(m, 0, 1, 2, 3);
    add_colour_material(m, "material-red", kRedDiffuse, 6);
    m.vertices.push_back(quad_corner(1.0f, 8.0f, 0.0f, 0.0f, 0));
    m.vertices.push_back(quad_corner(5.0f, 8.0f, 1.0f, 0.0f, 0));
    m.vertices.push_back(quad_corner(5.0f, 12.0f, 1.0f, 1.0f, 0));
    m.vertices.push_back(quad_corner(1.0f, 12.0f, 0.0f, 1.0f, 0));
    add_quad_indices(m, 4, 5, 6, 7);
    add_colour_material(m, "material-blue", kBlueDiffuse, 6);
    add_root_frame(m, false);
    f.vmd = still_motion(m);
    return f;
}

Fixture make_two_material_shared_vertex() {
    Fixture f;
    f.id = "two-material-shared-vertex";
    f.serves = "149";
    io::PmxFile &m = f.pmx;
    m.model_name = "two-material-shared-vertex";
    m.model_name_en = f.id;
    add_single_root_bone(m);
    m.vertices.push_back(quad_corner(-5.0f, 8.0f, 0.0f, 0.0f, 0));
    m.vertices.push_back(quad_corner(-1.0f, 8.0f, 1.0f, 0.0f, 0));
    m.vertices.push_back(quad_corner(-1.0f, 12.0f, 1.0f, 1.0f, 0));
    m.vertices.push_back(quad_corner(-5.0f, 12.0f, 0.0f, 1.0f, 0));
    add_quad_indices(m, 0, 1, 2, 3);
    add_colour_material(m, "material-red", kRedDiffuse, 6);
    m.vertices.push_back(quad_corner(3.0f, 8.0f, 1.0f, 0.0f, 0));
    m.vertices.push_back(quad_corner(3.0f, 12.0f, 1.0f, 1.0f, 0));
    add_quad_indices(m, 1, 4, 5, 2);
    add_colour_material(m, "material-blue", kBlueDiffuse, 6);
    add_root_frame(m, false);
    f.vmd = still_motion(m);
    return f;
}

Fixture make_material_facts() {
    Fixture f;
    f.id = "material-facts";
    f.serves = "162";
    io::PmxFile &m = f.pmx;
    m.model_name = "material-facts";
    m.model_name_en = f.id;
    m.setting.bone_index_size = 1;
    m.setting.vertex_index_size = 1;
    m.bones.push_back(make_bone("root", "root", -1, 0.0f, 0.0f, 0.0f));
    m.textures = {"tex/material-facts/diffuse.tga", "tex/material-facts/sphere-multiply.sph",
                  "tex/material-facts/sphere-add.spa", "tex/material-facts/sphere-subtexture.sph",
                  "tex/material-facts/toon.tga"};
    for (const MaterialFacts &facts : kMaterialFacts) {
        const float x = -14.0f + static_cast<float>(m.materials.size()) * 4.0f;
        const std::int32_t base = static_cast<std::int32_t>(m.vertices.size());
        m.vertices.push_back(quad_corner(x, 8.0f, 0.0f, 0.0f, 0));
        m.vertices.push_back(quad_corner(x + 3.0f, 8.0f, 1.0f, 0.0f, 0));
        m.vertices.push_back(quad_corner(x + 3.0f, 12.0f, 1.0f, 1.0f, 0));
        m.vertices.push_back(quad_corner(x, 12.0f, 0.0f, 1.0f, 0));
        add_quad_indices(m, base, base + 1, base + 2, base + 3);
        io::PmxMaterial material;
        material.name = facts.name;
        material.name_en = facts.name;
        material.index_count = 6;
        for (int k = 0; k < 4; k++)
            material.diffuse[k] = facts.diffuse[k];
        for (int k = 0; k < 3; k++)
            material.ambient[k] = facts.ambient[k];
        for (int k = 0; k < 3; k++)
            material.specular[k] = facts.specular[k];
        material.specularity = facts.specular_power;
        material.draw_flag = facts.draw_flag;
        for (int k = 0; k < 3; k++)
            material.edge_color[k] = facts.edge_colour[k];
        material.edge_color[3] = 1.0f;
        material.edge_size = facts.edge_size;
        material.diffuse_texture_index = facts.diffuse_texture;
        material.sphere_texture_index = facts.sphere_texture;
        material.sphere_mode = facts.sphere_mode;
        material.common_toon = facts.common_toon;
        material.toon_texture_index = facts.toon_texture;
        m.materials.push_back(material);
    }
    add_root_frame(m, false);
    f.vmd = still_motion(m);
    return f;
}

}
}
