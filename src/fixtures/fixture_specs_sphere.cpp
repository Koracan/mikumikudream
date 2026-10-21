#include "fixtures/fixture_specs.h"
#include "fixtures/fixture_specs_builders.h"
#include "fixtures/fixture_specs_makers.h"

#include <cmath>
#include <cstdint>
#include <string>

namespace mmdm {
namespace fixtures {
namespace {

//   绕 y 轴转 45 度：与 z 轴平行的方块在绕行 90 度之后那一台相机里只剩一条线，转过来两面都看得见。
constexpr float kQuarterTurn = 0.78539816339744828f;
constexpr float kHalfSide = 1.5f;

//   球面 uv 由视空间法线定，于是法线要与默认相机那一台、与几何各说各的：这一支在默认相机下的视空间 x 是
//   +0.7071（取到球面图的右半），绕行 90 度之后变成 -0.7071（换到左半）。
constexpr float kAcross[3] = {0.70710678f, 0.0f, 0.70710678f};
//   另一支在默认相机下的视空间 x 是 -0.6：同一张球面图的左半。两块法线差得开，取到的是两个不同的区域。
constexpr float kOpposite[3] = {-0.6f, 0.0f, -0.8f};

//   材质色分别是：一对乘算方块与球面带 alpha 的那块用同一个数，加算那块压暗（加算的基色要留住余量），
//   没有球面的那一对用另一个数。
constexpr float kHalfDiffuse[3] = {0.50f, 0.50f, 0.50f};
constexpr float kAddDiffuse[3] = {0.20f, 0.20f, 0.20f};
constexpr float kPlainDiffuse[3] = {0.60f, 0.50f, 0.40f};

constexpr std::int32_t kSphereMap = 0;
constexpr std::int32_t kSphereAlpha = 1;
constexpr std::int32_t kFlatRamp = 2;

io::PmxVertex block_corner(float centre_x, float centre_y, float local_x, float local_y, float turn,
                           const float normal[3], float u, float v) {
    io::PmxVertex vertex;
    vertex.position[0] = centre_x + local_x * std::cos(turn);
    vertex.position[1] = centre_y + local_y;
    vertex.position[2] = -local_x * std::sin(turn);
    for (int channel = 0; channel < 3; ++channel)
        vertex.normal[channel] = normal[channel];
    vertex.uv[0] = u;
    vertex.uv[1] = v;
    vertex.edge = 1.0f;
    vertex.skinning.type = io::PmxSkinningType::BDef1;
    vertex.skinning.bone_index[0] = 0;
    vertex.skinning.bone_weight[0] = 1.0f;
    return vertex;
}

// 四角按从 -z 看逆时针排（可见的那一面朝相机），法线是另外给的那一支。
void add_block(io::PmxFile &model, float centre_x, float centre_y, float turn, const float normal[3]) {
    const std::int32_t base = static_cast<std::int32_t>(model.vertices.size());
    model.vertices.push_back(block_corner(centre_x, centre_y, -kHalfSide, -kHalfSide, turn, normal, 0.0f, 0.0f));
    model.vertices.push_back(block_corner(centre_x, centre_y, kHalfSide, -kHalfSide, turn, normal, 1.0f, 0.0f));
    model.vertices.push_back(block_corner(centre_x, centre_y, kHalfSide, kHalfSide, turn, normal, 1.0f, 1.0f));
    model.vertices.push_back(block_corner(centre_x, centre_y, -kHalfSide, kHalfSide, turn, normal, 0.0f, 1.0f));
    model.indices.insert(model.indices.end(), {base, base + 2, base + 1, base, base + 3, base + 2});
}

//   环境色、高光与幂都是零，toon 是一张纯白的 ramp：像素就是材质色乘基色，公式里没有第二项。
io::PmxMaterial &add_sphere_material(io::PmxFile &model, const std::string &name, const float rgb[3],
                                     std::int32_t sphere_texture, std::uint8_t sphere_mode) {
    add_material(model, name, 6);
    io::PmxMaterial &material = model.materials.back();
    for (int channel = 0; channel < 3; ++channel) {
        material.diffuse[channel] = rgb[channel];
        material.ambient[channel] = 0.0f;
        material.specular[channel] = 0.0f;
    }
    material.diffuse[3] = 1.0f;
    material.specularity = 0.0f;
    material.sphere_texture_index = sphere_texture;
    material.sphere_mode = sphere_mode;
    material.common_toon = 0;
    material.toon_texture_index = kFlatRamp;
    return material;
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

}

//   六块互不重叠的方块：一块乘算的方块摆在相机的枢轴点上（绕行 90 度之后它不动），一块法线差得开的乘算方块，
//   一块与第一块同法线同几何的加算方块，一块 subtexture，一块与它同法线、同材质色但没有球面的对照，一块
//   乘算、挂的球面图整张 alpha 为零。贴图的字节由读它的人自己造，PMX 里只写相对路径。
Fixture make_sphere_maps() {
    Fixture f;
    f.id = "sphere-maps";
    f.serves = "169";
    io::PmxFile &m = f.pmx;
    m.model_name = f.id;
    m.model_name_en = f.id;
    m.setting.bone_index_size = 1;
    m.setting.vertex_index_size = 1;
    m.bones.push_back(make_bone("root", "root", -1, 0.0f, 0.0f, 0.0f));
    m.textures = {"tex/sphere-maps/sphere-map.tga", "tex/sphere-maps/sphere-alpha.tga",
                  "tex/sphere-maps/ramp-flat.tga"};

    add_block(m, 0.0f, 10.0f, kQuarterTurn, kAcross);
    add_sphere_material(m, "sphere-multiply-a", kHalfDiffuse, kSphereMap, 1);
    add_block(m, -5.0f, 16.0f, 0.0f, kOpposite);
    add_sphere_material(m, "sphere-multiply-b", kHalfDiffuse, kSphereMap, 1);
    add_block(m, 5.0f, 16.0f, kQuarterTurn, kAcross);
    add_sphere_material(m, "sphere-add", kAddDiffuse, kSphereMap, 2);
    add_block(m, -5.0f, 4.0f, 0.0f, kAcross);
    add_sphere_material(m, "sphere-subtexture", kPlainDiffuse, kSphereMap, 3);
    add_block(m, 5.0f, 4.0f, 0.0f, kAcross);
    add_sphere_material(m, "no-sphere", kPlainDiffuse, -1, 0);
    add_block(m, 0.0f, 4.0f, 0.0f, kAcross);
    add_sphere_material(m, "sphere-alpha", kHalfDiffuse, kSphereAlpha, 1);

    add_root_frame(m, false);
    f.vmd = still_motion(m);
    return f;
}

}
}
