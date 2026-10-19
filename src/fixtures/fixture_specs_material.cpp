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

io::PmxVertex quad_corner(float x, float y, float u, float v, std::int32_t bone) {
    io::PmxVertex vertex;
    vertex.position[0] = x;
    vertex.position[1] = y;
    vertex.position[2] = 0.0f;
    vertex.normal[0] = 0.0f;
    vertex.normal[1] = 0.0f;
    vertex.normal[2] = 1.0f;
    vertex.uv[0] = u;
    vertex.uv[1] = v;
    vertex.edge = 1.0f;
    vertex.skinning.type = io::PmxSkinningType::BDef1;
    vertex.skinning.bone_index[0] = bone;
    vertex.skinning.bone_weight[0] = 1.0f;
    return vertex;
}

void add_quad_indices(io::PmxFile& model, std::int32_t a, std::int32_t b, std::int32_t c,
                      std::int32_t d) {
    model.indices.insert(model.indices.end(), {a, b, c, a, c, d});
}

void add_colour_material(io::PmxFile& model, const std::string& name, const float rgb[3],
                         std::int32_t index_count) {
    add_material(model, name, index_count);
    io::PmxMaterial& material = model.materials.back();
    material.diffuse[0] = rgb[0];
    material.diffuse[1] = rgb[1];
    material.diffuse[2] = rgb[2];
    material.diffuse[3] = 1.0f;
}

io::VmdFile still_motion(const io::PmxFile& model) {
    io::VmdFile vmd;
    vmd.version = 2;
    vmd.model_name = model.model_name;
    io::VmdBoneKey key = bone_key(original_bone_name(model, "root"), 0, 0.0f, 0.0f, 0.0f);
    for (int c = 0; c < 4; ++c) key.curve[c] = curve(20, 20, 107, 107);
    vmd.bone_keys.push_back(key);
    return vmd;
}

void add_single_root_bone(io::PmxFile& model) {
    model.setting.bone_index_size = 1;
    model.setting.vertex_index_size = 1;
    model.bones.push_back(make_bone("root", "root", -1, 0.0f, 0.0f, 0.0f));
    model.textures.push_back("tex/fixture.png");
}

}

Fixture make_two_material_faces() {
    Fixture f;
    f.id = "two-material-faces";
    f.serves = "149";
    io::PmxFile& m = f.pmx;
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
    io::PmxFile& m = f.pmx;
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

}
}
