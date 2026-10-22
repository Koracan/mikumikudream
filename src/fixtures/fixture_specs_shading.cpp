#include "fixtures/fixture_specs.h"
#include "fixtures/fixture_specs_builders.h"
#include "fixtures/fixture_specs_makers.h"

#include <cstdint>
#include <string>

namespace mmdm {
namespace fixtures {
namespace {

//   两块互不重叠的 3x3 方块，各自的材质带着判据要的那两个数：一块声明了 0.5 的环境色（PMX 里几乎每个材质
//   都写这个数），一块没有 toon 槽、法线又与灯正好相反（N·L 是 -1，ramp 落在最暗的那一端）。
constexpr float kHalfSide = 1.5f;
constexpr float kColumnX[2] = {-5.0f, 0.0f};
constexpr float kBlockY = 16.0f;
//   那一盏灯的方向（与产品那一侧同一组数）：法线取它的反向时点积是 -1，ramp 的取样坐标落在 v = 1 那一端。
constexpr float kLightX = 0.35f;
constexpr float kLightY = 0.80f;
constexpr float kLightZ = -0.45f;

io::PmxVertex corner(float x, float y, float u, float v, float nx, float ny, float nz) {
    io::PmxVertex vertex;
    vertex.position[0] = x;
    vertex.position[1] = y;
    vertex.position[2] = 0.0f;
    vertex.normal[0] = nx;
    vertex.normal[1] = ny;
    vertex.normal[2] = nz;
    vertex.uv[0] = u;
    vertex.uv[1] = v;
    vertex.edge = 1.0f;
    vertex.skinning.type = io::PmxSkinningType::BDef1;
    vertex.skinning.bone_index[0] = 0;
    vertex.skinning.bone_weight[0] = 1.0f;
    return vertex;
}

// 四角按从 -z 看逆时针排（可见的那一面朝相机），法线是给的那一支。
void add_block(io::PmxFile &model, float centre_x, float nx, float ny, float nz) {
    const std::int32_t base = static_cast<std::int32_t>(model.vertices.size());
    const float left = centre_x - kHalfSide;
    const float right = centre_x + kHalfSide;
    const float bottom = kBlockY - kHalfSide;
    const float top = kBlockY + kHalfSide;
    model.vertices.push_back(corner(left, bottom, 0.0f, 0.0f, nx, ny, nz));
    model.vertices.push_back(corner(right, bottom, 1.0f, 0.0f, nx, ny, nz));
    model.vertices.push_back(corner(right, top, 1.0f, 1.0f, nx, ny, nz));
    model.vertices.push_back(corner(left, top, 0.0f, 1.0f, nx, ny, nz));
    model.indices.insert(model.indices.end(), {base, base + 2, base + 1, base, base + 3, base + 2});
}

//   两块材质的漫反射色都是白的、高光都是零：像素上剩下的差别只能来自环境色那一项与 ramp 那一项。
io::PmxMaterial &add_flat_material(io::PmxFile &model, const std::string &name, int index_count) {
    add_material(model, name, index_count);
    io::PmxMaterial &material = model.materials.back();
    for (int channel = 0; channel < 3; ++channel) {
        material.diffuse[channel] = 1.0f;
        material.ambient[channel] = 0.0f;
        material.specular[channel] = 0.0f;
    }
    material.diffuse[3] = 1.0f;
    material.specularity = 0.0f;
    material.diffuse_texture_index = 0;
    material.toon_texture_index = -1;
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

//   两块方块：一块的材质声明环境色 0.5 并挂一张全白的 ramp（于是 ramp 那一项恒为 1，像素上只剩环境色这一项
//   加不加上来），一块没有 toon 槽、法线与灯相反（于是 ramp 取的是最暗的那一端，像素就是材质色乘那一端）。
//   贴图的字节由读它的人自己造，PMX 里只写相对路径。
Fixture make_shading_facts() {
    Fixture f;
    f.id = "shading-facts";
    f.serves = "171";
    io::PmxFile &m = f.pmx;
    m.model_name = f.id;
    m.model_name_en = f.id;
    m.setting.bone_index_size = 1;
    m.setting.vertex_index_size = 1;
    m.bones.push_back(make_bone("root", "root", -1, 0.0f, 0.0f, 0.0f));
    m.textures = {"tex/shading-facts/grey.tga", "tex/shading-facts/flat.tga"};

    add_block(m, kColumnX[0], 0.0f, 0.0f, -1.0f);
    io::PmxMaterial &declared = add_flat_material(m, "ambient-half", 6);
    for (int channel = 0; channel < 3; ++channel)
        declared.ambient[channel] = 0.5f;
    declared.toon_texture_index = 1;

    add_block(m, kColumnX[1], -kLightX, -kLightY, -kLightZ);
    add_flat_material(m, "no-toon-edge", 6);

    add_root_frame(m, false);
    f.vmd = still_motion(m);
    return f;
}

}
}
