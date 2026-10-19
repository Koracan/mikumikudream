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

#include "fixtures/fixture_specs.h"
#include "fixtures/fixture_specs_builders.h"
#include "fixtures/fixture_specs_makers.h"
#include "fixtures/fixture_specs_texts.h"

namespace mmdm {
namespace fixtures {

namespace {

// 「付与 / 物理 / 蒙皮语义」本身，采到的真值才有判决力。
io::VmdFile make_dense_translation_motion(const std::string& model_name, const std::string& bone,
                                          std::uint32_t last_frame, float sx, float sy, float sz) {
    io::VmdFile vmd;
    vmd.version = 2;
    vmd.model_name = model_name;
    for (std::uint32_t frame = 0; frame <= last_frame; ++frame) {
        io::VmdBoneKey key = bone_key(bone, frame, sx * float(frame), sy * float(frame), sz * float(frame));
        for (int c = 0; c < 4; ++c) key.curve[c] = curve(20, 20, 107, 107);
        vmd.bone_keys.push_back(key);
    }
    return vmd;
}

io::VmdFile make_dense_z_rotation_motion(const std::string& model_name, const std::string& bone,
                                         std::uint32_t last_frame, float degrees_per_frame) {
    io::VmdFile vmd;
    vmd.version = 2;
    vmd.model_name = model_name;
    for (std::uint32_t frame = 0; frame <= last_frame; ++frame) {
        const float half = 3.14159265358979323846f / 180.0f * degrees_per_frame * float(frame) * 0.5f;
        io::VmdBoneKey key = bone_key(bone, frame, 0.0f, 0.0f, 0.0f);
        key.rotation[2] = std::sin(half);
        key.rotation[3] = std::cos(half);
        for (int c = 0; c < 4; ++c) key.curve[c] = curve(20, 20, 107, 107);
        vmd.bone_keys.push_back(key);
    }
    return vmd;
}

// 「付与源自己也被写回」这条判据的源动作：宿主骨逐帧既平移又旋转（平移给付与，旋转与刚体写回的那个
// 朝向形成对照 —— 后者才是付与源在产物里的键）。
}  // namespace

namespace {

io::PmxFile make_pendulum_model() {
    io::PmxFile m;
    m.model_name = "振子90";
    m.setting.bone_index_size = 1;
    m.setting.rigidbody_index_size = 1;
    m.bones.push_back(make_bone("全ての親", "root", -1, 0.0f, 0.0f, 0.0f));
    m.bones.push_back(make_bone("支点", "pivot", 0, 0.0f, 1.0f, 0.0f));
    m.bones.push_back(make_bone("棒", "rod", 1, 0.5f, 1.0f, 0.0f));
    m.bones.push_back(make_bone("先端", "tip", 2, 1.0f, 1.0f, 0.0f));
    make_tube(m, 2, 2, 0.2f);
    m.textures.push_back("tex/fixture.png");
    add_material(m, "材質0", static_cast<std::int32_t>(m.indices.size()));
    add_test_vertex_morph(m);   // 先建形态，再建表示枠（表情枠的元素按 model.morphs 逐个登记）
    add_root_frame(m, true);
    io::PmxRigidBody pivot;
    pivot.name = "支点";
    pivot.name_en = "pivot";
    pivot.bone_index = 1;
    pivot.group = 0;
    pivot.mask = 0xffff;
    pivot.shape = io::PmxShape::Sphere;
    pivot.size[0] = 0.05f;
    pivot.position[1] = 1.0f;
    pivot.mass = 0.0f;
    pivot.mode = io::PmxPhysicsMode::Static;
    m.rigid_bodies.push_back(pivot);
    io::PmxRigidBody rod;
    rod.name = "棒";
    rod.name_en = "rod";
    rod.bone_index = 2;
    rod.group = 1;
    rod.mask = 0x0003;
    rod.shape = io::PmxShape::Capsule;
    rod.size[0] = 0.05f;
    rod.size[1] = 0.25f;
    rod.position[0] = 0.5f;          // 与棒骨同点：摆臂水平（离重力方向正好 90°）
    rod.position[1] = 1.0f;
    rod.rotation[2] = -1.5707963f;   // 胶囊轴转到 +X，与摆臂同向
    rod.mass = 1.0f;
    rod.move_damping = 0.01f;
    rod.rotation_damping = 0.02f;
    rod.mode = io::PmxPhysicsMode::Dynamic;
    m.rigid_bodies.push_back(rod);
    return m;
}

io::VmdFile make_pendulum_motion(const std::string& model_name, const std::string& pivot,
                                 const std::string& rod) {
    io::VmdFile vmd;
    vmd.version = 2;
    vmd.model_name = model_name;
    io::VmdBoneKey hold = bone_key(rod, 0, 0.0f, 0.0f, 0.0f);
    for (int c = 0; c < 4; ++c) hold.curve[c] = curve(20, 20, 107, 107);
    vmd.bone_keys.push_back(hold);
    io::VmdBoneKey still = bone_key(pivot, 0, 0.0f, 0.0f, 0.0f);
    for (int c = 0; c < 4; ++c) still.curve[c] = curve(20, 20, 107, 107);
    vmd.bone_keys.push_back(still);
    return vmd;
}

}  // namespace


//   * 若 MMD 把付与親的**动画平移**传下去 ⇒ 子1 与付与親同步平移（子2 走一半）；
//   * 若只传「骨骼形态带来的变化」（= 我们现在的实现：付与平移的源取
// 变量隔离：子1 / 子2 **只开** kAppendMove（0x0200），**不开** kAppendRotate（0x0100），
// 而付与親的旋转全程是单位四元数 —— 所以任何位移都只能来自平移付与。
Fixture make_append_translate() {
    Fixture f;
    f.id = "append-translate";
    f.serves = "C3";
    //   变量隔离：子1/子2 只开 移動付与（0x0200）、**不开** 回転付与（0x0100），付与親的旋转全程为单位
    //   四元数 ⇒ 观测到的位移只能来自平移付与。対照 骨与子1 左右对称但没有付与标记，是**样机内部负控**
    //   （必须全程不动）。动作是逐帧稠密键（0..30，每帧 +0.3 X）⇒ 插值不参与求值。本样机不含刚体/关节。
    io::PmxFile& m = f.pmx;
    m.model_name = "移動付与";
    m.model_name_en = f.id;
    m.setting.bone_index_size = 1;
    m.bones.push_back(make_bone("全ての親", "root", -1, 0.0f, 0.0f, 0.0f));
    m.bones.push_back(make_bone("付与親", "append_parent", 0, 0.0f, 1.0f, 0.0f));
    io::PmxBone child_full = make_bone("移動付与子1", "append_child_1", 0, 1.0f, 1.0f, 0.0f);
    child_full.flags |= io::pmx_bone_flag::kAppendMove;   // 只开 移動付与
    child_full.append_parent_index = 1;
    child_full.append_weight = 1.0f;
    m.bones.push_back(child_full);
    io::PmxBone child_half = make_bone("移動付与子2", "append_child_05", 0, 2.0f, 1.0f, 0.0f);
    child_half.flags |= io::pmx_bone_flag::kAppendMove;
    child_half.append_parent_index = 1;
    child_half.append_weight = 0.5f;
    m.bones.push_back(child_half);
    m.bones.push_back(make_bone("対照", "control", 0, 1.0f, 0.5f, 0.0f));  // 无付与标记
    make_tube(m, 1, 4, 0.2f);   // 顶点蒙在 1..4 上：付与子上的顶点也会跟着走
    m.textures.push_back("tex/fixture.png");
    add_material(m, "材質0", static_cast<std::int32_t>(m.indices.size()));
    add_test_vertex_morph(m);
    add_root_frame(m, true);
    f.vmd = make_dense_translation_motion(m.model_name, original_bone_name(m, "append_parent"), 30, 0.3f,
                                          0.0f, 0.0f);
    return f;
}

Fixture make_append_keys() {
    Fixture f;
    f.id = "append-keys";
    f.serves = "19,38,39";
    //   变量隔离：回転付与子 **只开** 回転付与（0x0100）、移動付与子 **只开** 移動付与（0x0200）—— 两支
    //   各自只有一个付与位 ⇒ 观测到的变化只能来自那一支。対照 与 回転付与子 **逐键相同**、只有模型里那份
    //   付与标记不同，是**样机内部负控**。IK 骨 0 根；模型动作里 0 个相机键；键只落在帧 0 / 20 上
    //   （稀疏）—— 本份是为**编辑/求值管线**的结构用例造的，不用于跨软件的所见即所得验收。
    io::PmxFile& m = f.pmx;
    m.model_name = "付与鍵";
    m.model_name_en = f.id;
    m.bones.push_back(make_bone("全ての親", "root", -1, 0.0f, 0.0f, 0.0f));
    m.bones.push_back(make_bone("付与親", "append_parent", 0, 0.0f, 1.0f, 0.0f));
    io::PmxBone rotate_child = make_bone("回転付与子", "append_rotate_child", 1, 0.0f, 2.0f, 0.0f);
    rotate_child.flags |= io::pmx_bone_flag::kAppendRotate;   // 只开 回転付与
    rotate_child.append_parent_index = 1;                     // 付与親
    rotate_child.append_weight = 0.6f;                        // 付与率 != 0（也 != 1）
    m.bones.push_back(rotate_child);
    io::PmxBone move_child = make_bone("移動付与子", "append_move_child", 1, 0.6f, 1.6f, 0.0f);
    move_child.flags |= io::pmx_bone_flag::kAppendMove;       // 只开 移動付与
    move_child.append_parent_index = 1;
    move_child.append_weight = 0.5f;
    m.bones.push_back(move_child);
    m.bones.push_back(make_bone("対照", "control", 1, -0.6f, 1.6f, 0.0f));
    make_tube(m, 1, 4, 0.2f);   // 顶点蒙在 1..4 上：付与子上的顶点也会跟着动
    m.textures.push_back("tex/fixture.png");
    add_material(m, "材質0", static_cast<std::int32_t>(m.indices.size()));
    add_test_vertex_morph(m);
    add_root_frame(m, true);

    // 期望值从**规范**来：VMD 的旋转就是一个单位四元数，把 30° 绕 X / 45° 绕 Y 按
    // q = (sin(θ/2)·轴, cos(θ/2)) 写出来 —— 不抄任何实现里的数。
    const float rot30x = 0.25881905f;   // sin(15°)
    const float cos30x = 0.96592583f;   // cos(15°)
    const float rot45y = 0.38268343f;   // sin(22.5°)
    const float cos45y = 0.92387953f;   // cos(22.5°)
    const std::uint32_t last = 20;

    io::VmdFile vmd;
    vmd.version = 2;
    vmd.model_name = m.model_name;
    vmd.bone_keys.push_back(bone_key(original_bone_name(m, "append_parent"), 0, 0.0f, 0.0f, 0.0f));
    io::VmdBoneKey parent_end = bone_key(original_bone_name(m, "append_parent"), last, 0.5f, 0.0f, 0.0f);
    parent_end.rotation[0] = rot30x;
    parent_end.rotation[3] = cos30x;
    vmd.bone_keys.push_back(parent_end);
    vmd.bone_keys.push_back(bone_key(original_bone_name(m, "append_rotate_child"), 0, 0.0f, 0.0f, 0.0f));
    io::VmdBoneKey rotate_end = bone_key(original_bone_name(m, "append_rotate_child"), last, 0.0f, 0.0f, 0.0f);
    rotate_end.rotation[1] = rot45y;
    rotate_end.rotation[3] = cos45y;
    vmd.bone_keys.push_back(rotate_end);
    vmd.bone_keys.push_back(bone_key(original_bone_name(m, "append_move_child"), 0, 0.0f, 0.0f, 0.0f));
    vmd.bone_keys.push_back(bone_key(original_bone_name(m, "append_move_child"), last, 0.0f, 0.0f, 0.25f));
    vmd.bone_keys.push_back(bone_key(original_bone_name(m, "control"), 0, 0.0f, 0.0f, 0.0f));
    io::VmdBoneKey control_end = bone_key(original_bone_name(m, "control"), last, 0.0f, 0.0f, 0.0f);
    control_end.rotation[1] = rot45y;
    control_end.rotation[3] = cos45y;
    vmd.bone_keys.push_back(control_end);
    f.vmd = vmd;
    return f;
}

//   两份只差那 3 键相机段：少了它，MMD 就从「照解 IK」翻成「遵守 IK-off」—— 这正是这份对照要说的事。
Fixture make_ik_toggle(bool enabled, bool with_camera, const std::string& id) {
    Fixture f = make_single_leg_ik();
    f.id = id;
    f.has_pmx = false;
    f.serves = with_camera ? "16" : "16,24";
    // 「它前面没有别的非空非必需段」—— 与文件名无关。
    f.measures = VmdSegment::kIk;
    //   IK 段 3 帧（0/15/30）全部写成 enabled=<参数> ⇒「全程」，不是原来的 0/1/0。两份之间**唯一**的
    //   差别是 IK 段（不带相机段时）或多出的那 3 键相机段（带相机段时），其余键逐字节相同。
    //   带相机段的那份是历史负例：非空相机段让真实 MMD 读不到它后面的段 ⇒ 它的 IK 段在 MMD 里**没被
    //   读到**，要判 IK 轨是否有效必须用 ik-toggle-*-nocam.vmd。
    if (with_camera) {
        f.known_pollution = legacy_camera_violation_with_ik();
    } else {
        // 那 3 键相机段之外必须逐字节相同（用例逐字节比前缀与后缀）。
        f.vmd.camera_keys.clear();
        f.known_pollution.clear();
    }
    for (io::VmdIkKey& key : f.vmd.ik_keys)
        for (io::VmdIkEnable& entry : key.ik_enables) entry.enabled = enabled;
    return f;
}

Fixture make_deform_after_physics() {
    Fixture f;
    f.id = "deform-after-physics";
    f.serves = "C5";
    //   两根父骨除 0x1000 以外逐字段相同、刚体参数相同、动作相同 ⇒ 世界矩阵的逐帧差只能归因于
    //   「物理後変形」这个标记。刚体必须是模式 2（物理演算 + ボーン位置合わせ）：它每帧都要用**骨骼的
    //   姿态**去对齐刚体，而「物理後変形」正是在第一遍里**不算**这根骨自己的局部变换 ⇒ 两遍次序的
    //   差别必然从这条对齐路径上漏出来。写侧不需要任何扩展：0x1000 只是 flags 里的一个位。
    io::PmxFile& m = f.pmx;
    m.model_name = "物理後変形";
    m.model_name_en = f.id;
    m.setting.bone_index_size = 1;
    m.setting.rigidbody_index_size = 1;
    m.bones.push_back(make_bone("全ての親", "root", -1, 0.0f, 0.0f, 0.0f));
    io::PmxBone flagged = make_bone("物理親あり", "physics_parent_flagged", 0, 0.0f, 1.0f, -0.4f);
    flagged.flags |= io::pmx_bone_flag::kDeformAfterPhysics;
    m.bones.push_back(flagged);
    m.bones.push_back(make_bone("下游あり", "downstream_flagged", 1, 0.0f, 0.7f, -0.4f));
    m.bones.push_back(make_bone("物理親なし", "physics_parent_plain", 0, 0.0f, 1.0f, 0.4f));
    m.bones.push_back(make_bone("下游なし", "downstream_plain", 3, 0.0f, 0.7f, 0.4f));
    make_tube(m, 1, 4, 0.2f);
    m.textures.push_back("tex/fixture.png");
    add_material(m, "材質0", static_cast<std::int32_t>(m.indices.size()));
    add_test_vertex_morph(m);
    add_root_frame(m, true);
    io::PmxRigidBody ground;
    ground.name = "地面";
    ground.name_en = "ground";
    ground.bone_index = 0;
    ground.group = 0;
    ground.mask = 0xffff;
    ground.shape = io::PmxShape::Box;
    ground.size[0] = 10.0f;
    ground.size[1] = 0.1f;
    ground.size[2] = 10.0f;
    ground.position[1] = -0.1f;
    ground.mass = 0.0f;
    ground.friction = 0.9f;
    ground.mode = io::PmxPhysicsMode::Static;
    m.rigid_bodies.push_back(ground);
    for (int which = 0; which < 2; ++which) {
        io::PmxRigidBody body;
        body.name = which == 0 ? "剛体あり" : "剛体なし";
        body.name_en = which == 0 ? "body_flagged" : "body_plain";
        body.bone_index = which == 0 ? 1 : 3;
        body.group = which == 0 ? 1 : 2;
        body.mask = which == 0 ? 0x0001 : 0x0002;
        body.shape = io::PmxShape::Sphere;
        body.size[0] = 0.15f;
        body.position[1] = 1.0f;
        body.position[2] = which == 0 ? -0.4f : 0.4f;
        body.mass = 1.0f;
        body.move_damping = 0.02f;
        body.rotation_damping = 0.05f;
        body.restitution = 0.3f;
        body.friction = 0.5f;
        body.mode = io::PmxPhysicsMode::DynamicWithBonePosition;
        m.rigid_bodies.push_back(body);
    }
    io::VmdFile vmd = make_dense_translation_motion(m.model_name, "物理親あり", 30, 0.04f, 0.0f, 0.0f);
    io::VmdFile second = make_dense_translation_motion(m.model_name, "物理親なし", 30, 0.04f, 0.0f, 0.0f);
    vmd.bone_keys.insert(vmd.bone_keys.end(), second.bone_keys.begin(), second.bone_keys.end());
    io::VmdFile down_a = make_dense_z_rotation_motion(m.model_name, "下游あり", 30, 2.0f);
    io::VmdFile down_b = make_dense_z_rotation_motion(m.model_name, "下游なし", 30, 2.0f);
    vmd.bone_keys.insert(vmd.bone_keys.end(), down_a.bone_keys.begin(), down_a.bone_keys.end());
    vmd.bone_keys.insert(vmd.bone_keys.end(), down_b.bone_keys.begin(), down_b.bone_keys.end());
    f.vmd = vmd;
    return f;
}

//   SDEF 的补正公式（mmd_tools 的 core/sdef.py 是同一个）：
//       rw = R0*w0 + R1*w1;  R0' = C + R0 - rw;  R1' = C + R1 - rw;
//       p' = rot_blend(w0,w1) * (p - C) + (M0 * cr0)*w0 + (M1 * cr1)*w1
//   mmd_tools **导出** SDEF 顶点时用的就是 C = 关节中心、R0 = R1 = 顶点静置位置 —— 本份照这个取法。
Fixture make_sdef_skin() {
    Fixture f;
    f.id = "sdef-skin";
    f.serves = "14";
    //   顶点 21（BDEF2 0.5/0.5）与顶点 22（SDEF 0.5/0.5）除蒙皮类型与 C/R0/R1 外逐字段相同（同静置
    //   位置 (0.35,1,0)、同骨 (1,2)、同权重 0.5/0.5）⇒ 它们的逐帧世界坐标差就是 SDEF 补正在 MMD 里的
    //   实际大小。C = 肘 的静置原点 (0.5,1,0)；R0 = R1 = 顶点静置位置（照 saba 的公式与 mmd_tools 的
    //   导出取法）。SDEF 与 BDEF2 只在两根骨的相对旋转大时分开，而动作把 肘 逐帧转 0°→120°
    //   （每帧 3°，41 个键，插值不参与）。SDEF 的字节 = 2 个骨索引 + 权重 + C/R0/R1 各 f3。
    io::PmxFile& m = f.pmx;
    m.model_name = "SDEF肘";
    m.model_name_en = f.id;
    m.setting.bone_index_size = 1;
    m.bones.push_back(make_bone("全ての親", "root", -1, 0.0f, 0.0f, 0.0f));
    m.bones.push_back(make_bone("腕元", "upper_arm", 0, 0.0f, 1.0f, 0.0f));
    m.bones.push_back(make_bone("肘", "elbow", 1, 0.5f, 1.0f, 0.0f));
    make_tube(m, 1, 2, 0.2f);
    m.textures.push_back("tex/fixture.png");
    add_material(m, "材質0", static_cast<std::int32_t>(m.indices.size()));
    const float shared_position[3] = {0.35f, 1.0f, 0.0f};
    for (int which = 0; which < 2; ++which) {
        io::PmxVertex& v = m.vertices[21 + std::size_t(which)];
        v.position[0] = shared_position[0];
        v.position[1] = shared_position[1];
        v.position[2] = shared_position[2];
        v.normal[0] = 1.0f;
        v.normal[1] = 0.0f;
        v.normal[2] = 0.0f;
        v.skinning.type = which == 0 ? io::PmxSkinningType::BDef2 : io::PmxSkinningType::SDef;
        v.skinning.bone_index[0] = 1;
        v.skinning.bone_index[1] = 2;
        v.skinning.bone_weight[0] = 0.5f;
        v.skinning.bone_weight[1] = 0.5f;
        if (which == 1) {
            v.skinning.sdef_c[0] = 0.5f;   v.skinning.sdef_c[1] = 1.0f;   v.skinning.sdef_c[2] = 0.0f;
            v.skinning.sdef_r0[0] = 0.35f; v.skinning.sdef_r0[1] = 1.0f;  v.skinning.sdef_r0[2] = 0.0f;
            v.skinning.sdef_r1[0] = 0.35f; v.skinning.sdef_r1[1] = 1.0f;  v.skinning.sdef_r1[2] = 0.0f;
        }
    }
    add_test_vertex_morph(m);
    add_root_frame(m, true);
    f.vmd = make_dense_z_rotation_motion(m.model_name, "肘", 40, 3.0f);
    return f;
}

//     若真值仍只有几度，那就是「这条 P2P 链在 MMD 里没有被推进（休眠/未激活）」的直接证据。
//     「物理没跑」与「关节/锚点/阻尼语义不同」分开。
Fixture make_pendulum_tilt() {
    Fixture f;
    f.id = "pendulum-tilt";
    f.serves = "C5";
    //   与 single-joint-pendulum 的两点差别：① 支点**静置**（旧样机的动作在平移+旋转支点，把
    //   「锚点在动」与「摆没摆起来」混在一起）；② 初始角从 45° 改成 90°（水平），重力矩取到最大。
    //   动作只有帧 0 的两个单位键（支点 + 棒）⇒ 全程常量、插值不参与。
    io::PmxFile& m = f.pmx;
    m = make_pendulum_model();
    m.model_name_en = f.id;
    io::PmxJoint joint;
    joint.name = "P2Pジョイント";
    joint.name_en = "p2p";
    joint.type = io::PmxJointType::Point2Point;
    joint.rigidbody_a = 0;
    joint.rigidbody_b = 1;
    joint.position[1] = 1.0f;
    m.joints.push_back(joint);
    f.vmd = make_pendulum_motion(m.model_name, original_bone_name(m, "pivot"), original_bone_name(m, "rod"));
    return f;
}

// 单摆的负控：与 pendulum-tilt 的**唯一**差别是 joints 为空（1 -> 0）。棒的动态胶囊于是没有任何约束，
// 只要 MMD 在推进物理它就必须下落 ⇒ 这一份把「物理根本没跑」与「关节/锚点/限位/阻尼语义不同」分开。
Fixture make_pendulum_free() {
    Fixture f;
    f.id = "pendulum-free";
    f.serves = "C5";
    io::PmxFile& m = f.pmx;
    m = make_pendulum_model();
    m.model_name_en = f.id;
    f.vmd = make_pendulum_motion(m.model_name, original_bone_name(m, "pivot"), original_bone_name(m, "rod"));
    return f;
}

// 骨/形态/IK 段。所以「相机段」的测试覆盖必须来自这一份**只含相机段**的文件
Fixture make_camera_motion() {
    Fixture f;
    f.id = "camera-only";
    f.has_pmx = false;
    f.serves = "03,24";
    f.vmd_kind = VmdKind::kCameraMotion;
    f.measures = VmdSegment::kCamera;
    //   **合法的相机段用法**：只含相机段 —— 骨键 / 形态键 / IK 段全为空，camera_keys 3 键（帧 0/15/30、
    //   非默认距离 -40 与视野角 45、6 条插值曲线不全是默认值）。相机动作与模型动作在 MMD 里是两个文件，
    //   所以相机段只能单独成一份；这也是 measures=camera 的**干净通道**（之前之后都没有别的段）。
    f.vmd.version = 2;
    f.vmd.model_name = "カメラ";   // 相机动作不与任何模型绑定，这只是 VMD 的模型名字段
    add_camera_track(f.vmd, 30);
    return f;
}

//   d/L(f) = 0.60 + 0.005·min(f, 60) + 0.001·max(f-60, 0)（f = 0..120，共 121 帧）
//   ⇒ 两份之间（以及逐帧之间）唯一被扫的变量就是 d/L：方向、键密度、留空全都相同。
}  // namespace fixtures
}  // namespace mmdm
