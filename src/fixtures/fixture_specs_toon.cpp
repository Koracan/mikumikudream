#include "fixtures/fixture_specs.h"
#include "fixtures/fixture_specs_builders.h"
#include "fixtures/fixture_specs_makers.h"

#include <cmath>
#include <cstdint>
#include <string>

namespace mmdm {
namespace fixtures {
namespace {

//   这一份样机的几支法线不是手写的数：它们是"默认相机 + 那一盏灯"算出来的半程向量。相机 eye=(0,10,-45)、
//   看向 (0,10,0)，灯 normalize(0.35,0.80,-0.45)——这两组数是产品那一侧已有的同一组数，这里只借它算几何，
//   不再另立一份。
constexpr float kEyeX = 0.0f;
constexpr float kEyeY = 10.0f;
constexpr float kEyeZ = -45.0f;
constexpr float kLightX = 0.35f;
constexpr float kLightY = 0.80f;
constexpr float kLightZ = -0.45f;

// 方块那一族的尺寸：七块互不重叠，每块 3x3，在 702x643 的会话视口里全看得见。
constexpr float kHalfSide = 1.5f;
constexpr float kColumnX[3] = {-5.0f, 0.0f, 5.0f};
constexpr float kRowY[3] = {16.0f, 10.0f, 4.0f};

struct Vec {
    float x = 0.0f;
    float y = 0.0f;
    float z = 0.0f;
};

Vec vec_of(float x, float y, float z) {
    Vec v;
    v.x = x;
    v.y = y;
    v.z = z;
    return v;
}

float dot_of(const Vec &a, const Vec &b) { return a.x * b.x + a.y * b.y + a.z * b.z; }

Vec add_of(const Vec &a, const Vec &b) { return vec_of(a.x + b.x, a.y + b.y, a.z + b.z); }

Vec subtract_of(const Vec &a, const Vec &b) { return vec_of(a.x - b.x, a.y - b.y, a.z - b.z); }

Vec scaled_of(const Vec &v, float scale) { return vec_of(v.x * scale, v.y * scale, v.z * scale); }

Vec normalized_of(const Vec &v) {
    const float length = std::sqrt(dot_of(v, v));
    return length > 0.0f ? scaled_of(v, 1.0f / length) : vec_of(0.0f, 0.0f, 0.0f);
}

Vec the_light() { return normalized_of(vec_of(kLightX, kLightY, kLightZ)); }

Vec the_eye() { return vec_of(kEyeX, kEyeY, kEyeZ); }

// 半程向量：表面指向相机的那一支与灯那一支的中间方向。
Vec half_vector_at(float x, float y, float z) {
    const Vec to_camera = normalized_of(subtract_of(the_eye(), vec_of(x, y, z)));
    return normalized_of(add_of(the_light(), to_camera));
}

// 与上面那一支半程向量"同一个 N·L"、但离它 64 度以上的另一支法线：N·L 相同，于是 toon 采样落在同一个刻度
// 上，两块之间唯一的差别就是高光那一项的幂。
Vec off_the_half_vector_at(float x, float y, float z, const Vec &aligned) {
    const Vec light = the_light();
    const Vec own_half = half_vector_at(x, y, z);
    const float aligned_ndl = dot_of(aligned, light);
    const Vec sideways = normalized_of(subtract_of(own_half, scaled_of(light, dot_of(own_half, light))));
    return subtract_of(scaled_of(light, aligned_ndl),
                       scaled_of(sideways, std::sqrt(std::fmax(0.0f, 1.0f - aligned_ndl * aligned_ndl))));
}

io::PmxVertex quad_corner(float x, float y, float u, float v, const Vec &normal) {
    io::PmxVertex vertex;
    vertex.position[0] = x;
    vertex.position[1] = y;
    vertex.position[2] = 0.0f;
    vertex.normal[0] = normal.x;
    vertex.normal[1] = normal.y;
    vertex.normal[2] = normal.z;
    vertex.uv[0] = u;
    vertex.uv[1] = v;
    vertex.edge = 1.0f;
    vertex.skinning.type = io::PmxSkinningType::BDef1;
    vertex.skinning.bone_index[0] = 0;
    vertex.skinning.bone_weight[0] = 1.0f;
    return vertex;
}

// 四角按从 -z 看逆时针排（可见的那一面朝相机），法线是按需要给的那一支。
void add_block(io::PmxFile &model, float centre_x, float centre_y, const Vec &normal) {
    const std::int32_t base = static_cast<std::int32_t>(model.vertices.size());
    const float left = centre_x - kHalfSide;
    const float right = centre_x + kHalfSide;
    const float bottom = centre_y - kHalfSide;
    const float top = centre_y + kHalfSide;
    model.vertices.push_back(quad_corner(left, bottom, 0.0f, 0.0f, normal));
    model.vertices.push_back(quad_corner(right, bottom, 1.0f, 0.0f, normal));
    model.vertices.push_back(quad_corner(right, top, 1.0f, 1.0f, normal));
    model.vertices.push_back(quad_corner(left, top, 0.0f, 1.0f, normal));
    model.indices.insert(model.indices.end(), {base, base + 2, base + 1, base, base + 3, base + 2});
}

io::PmxMaterial &add_toon_material(io::PmxFile &model, const std::string &name, const float rgb[3],
                                   std::int32_t index_count) {
    add_material(model, name, index_count);
    io::PmxMaterial &material = model.materials.back();
    for (int channel = 0; channel < 3; ++channel) {
        material.diffuse[channel] = rgb[channel];
        material.ambient[channel] = 0.0f;
        material.specular[channel] = 0.0f;
    }
    material.diffuse[3] = 1.0f;
    material.specularity = 0.0f;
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

// 三张 ramp 的材质色是同一个数：两块法线相同的方块之间的差别只能来自它自己那张 ramp。
constexpr float kRampDiffuse[3] = {0.55f, 0.65f, 0.75f};
// 高光那一块的材质色压得低一些，好让高光那一项把它推到接近白而不越界。
constexpr float kSpecularDiffuse[3] = {0.45f, 0.45f, 0.45f};
constexpr float kSpecularColour[3] = {0.55f, 0.55f, 0.55f};
constexpr float kSpecularPower = 32.0f;
constexpr float kCommonToonDiffuse[3] = {0.50f, 0.60f, 0.70f};

}

//   七块互不重叠的方块：一块材质覆盖两块朝向不同的方块（法线一支朝相机、一支偏开 80 度）；两块法线相同而
//   各挂一张 ramp 的方块；一块内建 toon 编号的方块；一对同样的材质、同样的 N·L 但一支法线离半程向量 64 度
//   的高光对照。贴图的字节由读它的人自己造，PMX 里只写相对路径。
Fixture make_toon_ramps() {
    Fixture f;
    f.id = "toon-ramps";
    f.serves = "168";
    io::PmxFile &m = f.pmx;
    m.model_name = f.id;
    m.model_name_en = f.id;
    m.setting.bone_index_size = 1;
    m.setting.vertex_index_size = 1;
    m.bones.push_back(make_bone("root", "root", -1, 0.0f, 0.0f, 0.0f));
    m.textures = {"tex/toon-ramps/ramp-a.tga", "tex/toon-ramps/ramp-b.tga", "tex/toon-ramps/ramp-c.tga"};

    const Vec toward_the_camera = vec_of(0.0f, 0.0f, -1.0f);
    const Vec tilted = normalized_of(vec_of(0.9f, -0.4f, -0.17f));

    // 同一份材质的两块：一支法线朝相机，一支偏开 80 度，两块都取同一张 ramp 的两个刻度。
    add_block(m, kColumnX[1], kRowY[0], toward_the_camera);
    add_block(m, kColumnX[1], kRowY[2], tilted);
    add_toon_material(m, "toon-ramp-c", kRampDiffuse, 12).toon_texture_index = 2;

    // 两块法线相同、各挂一张 ramp：ramp-a 在 0.25 处一步跳上去，ramp-b 一路往下走。
    add_block(m, kColumnX[0], kRowY[0], toward_the_camera);
    add_toon_material(m, "toon-ramp-a", kRampDiffuse, 6).toon_texture_index = 0;
    add_block(m, kColumnX[0], kRowY[1], toward_the_camera);
    add_toon_material(m, "toon-ramp-b", kRampDiffuse, 6).toon_texture_index = 1;

    // 高光那一对：一支法线就是默认相机与那盏灯的半程向量，另一支与它同一个 N·L、离它 64 度。
    const Vec aligned = half_vector_at(kColumnX[1], kRowY[1], 0.0f);
    const Vec off = off_the_half_vector_at(kColumnX[2], kRowY[1], 0.0f, aligned);
    add_block(m, kColumnX[1], kRowY[1], aligned);
    add_block(m, kColumnX[2], kRowY[1], off);
    io::PmxMaterial &specular = add_toon_material(m, "specular-lit", kSpecularDiffuse, 12);
    for (int channel = 0; channel < 3; ++channel)
        specular.specular[channel] = kSpecularColour[channel];
    specular.specularity = kSpecularPower;

    // 内建 toon 编号：那一格是 0..9 的数，盘上没有文件。
    add_block(m, kColumnX[2], kRowY[0], toward_the_camera);
    io::PmxMaterial &common = add_toon_material(m, "common-toon", kCommonToonDiffuse, 6);
    common.common_toon = 1;
    common.toon_texture_index = 5;

    add_root_frame(m, false);
    f.vmd = still_motion(m);
    return f;
}

}
}
