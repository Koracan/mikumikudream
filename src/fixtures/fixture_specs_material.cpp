//   材质色那一族样机：**两材质、法线同向**（两块的明暗因子相同 ⇒ 图上两块颜色不同只可能来自
//   材质色），以及**跨材质共享顶点**（同一顶点被两个材质引用：资产缺陷，颜色取先出现的那个材质色，
//   装配报一行带条数的 [WARN]）。两份都摆在 vmd-key-defaults 那台相机（look_at (0,10,0)、distance -45、
//   fov 30）的正中间：两块 4x4 的正方形、法线都是 (0,0,1)，像素判据因此不必自己算摆放。
#include "fixtures/fixture_specs.h"
#include "fixtures/fixture_specs_builders.h"
#include "fixtures/fixture_specs_makers.h"

#include <cstdint>
#include <string>

namespace mmdm {
namespace fixtures {
namespace {

//   两个材质各自的 diffuse.rgb：一个偏红、一个偏蓝，亮度量级相同（sRGB 换算之后仍然分得开）。
constexpr float kRedDiffuse[3] = {0.8f, 0.2f, 0.2f};
constexpr float kBlueDiffuse[3] = {0.2f, 0.2f, 0.8f};

//   一块正方形的一个角：法线一律 (0,0,1)（两块**同向**，明暗因子因此完全相同）。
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

//   四角 a->b->c->d 拼成的两个三角。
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
    material.diffuse[3] = 1.0f;   // 不透明：透明一律按不透明画，这一份没有半透明
}

//   一份只有静止键的模型动作（mmd 的模型动作里不许带相机段 ⇒ 相机走 vmd-key-defaults）。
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

}  // namespace

Fixture make_two_material_faces() {
    Fixture f;
    f.id = "two-material-faces";
    f.purpose = "two materials, normals in the same direction: two 4x4 quads side by side in the "
                "default camera's centre, each with its own material (red-dominant / blue-dominant "
                "diffuse), and no vertex shared between them -- the shading factor of the two blocks "
                "is identical, so two colours in a picture can only come from the material colours";
    f.serves = "149";
    f.notes.push_back("Why it exists: the material colour of the vertex stream is judged twice -- the "
                      "assembly's own reading (each vertex' colour == the diffuse.rgb of the material "
                      "whose index range covers it) and the window's picture (the two materials of ONE "
                      "model really land as two different colours). The second one needs two blocks "
                      "whose lighting is identical, otherwise a brightness difference would explain the "
                      "picture on its own.");
    f.notes.push_back("No vertex is referenced by two materials here on purpose: this is the clean arm "
                      "of the shared-vertex warning (that line must NOT appear on this asset).");
    f.notes.push_back("Geometry sits at y 8..12, z = 0, x -5..-1 / 1..5: the vmd-key-defaults camera "
                      "(look_at (0,10,0), distance -45, fov 30) has it in the middle of the viewport. "
                      "The motion is a single still key on the root bone (a model motion carries no "
                      "camera segment).");
    io::PmxFile& m = f.pmx;
    m.model_name = "two-material-faces";
    m.model_name_en = f.id;
    m.model_comment = "purpose: " + f.purpose;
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
    f.purpose = "two materials that share an edge: the second material's index range references two "
                "vertices the first material already claimed, so those two vertices keep the first "
                "material's colour and the assembly says so out loud with one counted [WARN]";
    f.serves = "149";
    f.notes.push_back("Why it exists: a PMX whose two materials overlap on a vertex is an asset defect, "
                      "and the reading has to be visible instead of a silent pick. Exactly two vertices "
                      "(the shared edge of the two blocks) belong to both materials, so the warning's "
                      "count is 2 -- the criterion reads that number off the asset itself.");
    f.notes.push_back("Same two blocks as two-material-faces (same normals, same lighting, red-dominant "
                      "and blue-dominant diffuse): the only difference between the two fixtures is the "
                      "shared edge.");
    io::PmxFile& m = f.pmx;
    m.model_name = "two-material-shared-vertex";
    m.model_name_en = f.id;
    m.model_comment = "purpose: " + f.purpose;
    add_single_root_bone(m);
    //   第一块：x -5..-1；第二块接着它的右边那条边（顶点 1 / 2 就是那条边的两个端点）。
    m.vertices.push_back(quad_corner(-5.0f, 8.0f, 0.0f, 0.0f, 0));
    m.vertices.push_back(quad_corner(-1.0f, 8.0f, 1.0f, 0.0f, 0));
    m.vertices.push_back(quad_corner(-1.0f, 12.0f, 1.0f, 1.0f, 0));
    m.vertices.push_back(quad_corner(-5.0f, 12.0f, 0.0f, 1.0f, 0));
    add_quad_indices(m, 0, 1, 2, 3);
    add_colour_material(m, "material-red", kRedDiffuse, 6);
    m.vertices.push_back(quad_corner(3.0f, 8.0f, 1.0f, 0.0f, 0));
    m.vertices.push_back(quad_corner(3.0f, 12.0f, 1.0f, 1.0f, 0));
    add_quad_indices(m, 1, 4, 5, 2);   // 顶点 1 与 2 两个材质都引用
    add_colour_material(m, "material-blue", kBlueDiffuse, 6);
    add_root_frame(m, false);
    f.vmd = still_motion(m);
    return f;
}

}  // namespace fixtures
}  // namespace mmdm
