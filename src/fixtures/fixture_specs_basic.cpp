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

io::VmdFile make_basic_motion(const std::string& model_name, const std::string& bone, std::uint32_t last_frame,
                              bool legacy_camera_violation = false) {
    io::VmdFile vmd;
    vmd.version = 2;
    vmd.model_name = model_name;
    io::VmdBoneKey k0 = bone_key(bone, 0, 0.0f, 0.0f, 0.0f);
    k0.curve[io::kVmdChannelX] = curve(20, 20, 107, 107);
    k0.curve[io::kVmdChannelY] = curve(64, 8, 95, 96);  // 自定义缓入缓出
    k0.curve[io::kVmdChannelZ] = curve(20, 20, 107, 107);
    k0.curve[io::kVmdChannelRotation] = curve(20, 20, 107, 107);
    vmd.bone_keys.push_back(k0);
    io::VmdBoneKey k1 = bone_key(bone, last_frame, 0.0f, -1.0f, 0.5f);
    for (int c = 0; c < 4; ++c) k1.curve[c] = curve(std::uint8_t(30 + 5 * c), std::uint8_t(12 + 3 * c), 100, 100);
    k1.rotation[0] = 0.25881905f;
    k1.rotation[3] = 0.96592583f;
    vmd.bone_keys.push_back(k1);
    if (legacy_camera_violation) add_camera_track(vmd, last_frame);
    io::VmdIkKey ik;
    ik.frame = 0;
    ik.visible = true;
    io::VmdIkEnable enable;
    enable.bone_name = bone;
    enable.enabled = true;
    ik.ik_enables.push_back(enable);
    vmd.ik_keys.push_back(ik);
    io::VmdIkKey ik2 = ik;
    ik2.frame = last_frame;
    ik2.ik_enables[0].enabled = false;
    vmd.ik_keys.push_back(ik2);
    return vmd;
}

io::VmdFile make_translation_motion(const std::string& model_name, const std::string& bone,
                                    std::uint32_t last_frame, float x, float y, float z,
                                    bool legacy_camera_violation = false) {
    io::VmdFile vmd;
    vmd.version = 2;
    vmd.model_name = model_name;
    io::VmdBoneKey k0 = bone_key(bone, 0, 0.0f, 0.0f, 0.0f);  // 旋转保持单位四元数
    for (int c = 0; c < 4; ++c) k0.curve[c] = curve(20, 20, 107, 107);
    vmd.bone_keys.push_back(k0);
    io::VmdBoneKey k1 = bone_key(bone, last_frame, x, y, z);
    for (int c = 0; c < 4; ++c) k1.curve[c] = curve(20, 20, 107, 107);
    vmd.bone_keys.push_back(k1);
    if (legacy_camera_violation) add_camera_track(vmd, last_frame);
    io::VmdIkKey ik;
    ik.frame = 0;
    ik.visible = true;
    io::VmdIkEnable enable;
    enable.bone_name = bone;
    enable.enabled = true;
    ik.ik_enables.push_back(enable);
    vmd.ik_keys.push_back(ik);
    io::VmdIkKey ik2 = ik;
    ik2.frame = last_frame;
    ik2.ik_enables[0].enabled = false;
    vmd.ik_keys.push_back(ik2);
    return vmd;
}

}  // namespace


Fixture make_single_body_drop() {
    Fixture f;
    f.id = "single-body-drop";
    f.purpose = "单刚体下落：地面刚体（模式 0，随根骨刚性平移、在**骨架参照系**内静止）+ 1 动态刚体（模式 1）"
                "+ 物理骨骼，检验重力/落地/阻尼与固定步长推进；动作是整机竖直纯平移（向上 0.7 单位/秒，无旋转）";
    f.serves = "05,06";
    f.notes.push_back("口径先说清：地面**不是**“在世界系里静止”，而是“与根骨刚性绑定、在**骨架参照系**内静止” —— "
                      "H1 的「会停」判据本身就是相对根骨的，两者不是一回事；"
                      "这也是“世界里绝对静止的地面”与 H1 的那对断言不可能共存的原因。"
                      "这条静止是**构造**上的：地面骨是 全ての親 的直接子骨且局部原点为 (0,0,0)，"
                      "所以 ground_bone_world ≡ root_world 是恒等式（不是物理的巧合）；动作只有平移分量"
                      "（旋转是单位四元数），所以地面刚体的世界变换 = root_world * 常量，平台永不倾斜。"
                      "H1 的判据是**相对根骨**的：任何在世界里静止的刚体，其相对速度恰好等于根骨速度，"
                      "所以「地面在世界上绝对静止」与 H1 的"
                      "「相对末段速度 < 0.5 且绝对末段峰值 > 0.5」不可能同时成立 —— 整机必须一起平移。"
                      "实测（bake 0..30 + report）：末段相对速度 0.000723、绝对末段峰值 0.701074、最大位移 0.7、"
                      "最大穿透 0.0252、最长连续穿透 0 帧。");
    io::PmxFile& m = f.pmx;
    m.model_name = "単体落下";
    m.model_name_en = f.id;
    m.model_comment = "用途：" + f.purpose;
    m.setting.bone_index_size = 1;
    m.bones.push_back(make_bone("全ての親", "root", -1, 0.0f, 0.0f, 0.0f));
    m.bones.push_back(make_bone("地面", "ground", 0, 0.0f, 0.0f, 0.0f));
    m.bones.push_back(make_bone("落下物", "faller", 0, 0.0f, 1.0f, 0.0f));
    make_tube(m, 2, 1, 0.2f);
    m.textures.push_back("tex/fixture.png");
    add_material(m, "材質0", static_cast<std::int32_t>(m.indices.size()));
    add_test_vertex_morph(m);
    add_root_frame(m, true);
    f.notes.push_back(kMorphNote);
    io::PmxRigidBody ground;
    ground.name = "地面";
    ground.name_en = "ground";
    ground.bone_index = 1;
    ground.group = 0;
    ground.mask = 0xffff;
    ground.shape = io::PmxShape::Box;
    ground.size[0] = 10.0f; ground.size[1] = 0.1f; ground.size[2] = 10.0f;
    ground.position[1] = -0.1f;
    ground.mass = 0.0f;
    ground.friction = 0.9f;
    ground.restitution = 0.0f;
    ground.mode = io::PmxPhysicsMode::Static;
    m.rigid_bodies.push_back(ground);
    io::PmxRigidBody faller;
    faller.name = "落下物";
    faller.name_en = "faller";
    faller.bone_index = 2;  // 物理骨骼
    faller.group = 1;
    faller.mask = 0x0001;
    faller.shape = io::PmxShape::Sphere;
    faller.size[0] = 0.2f;
    faller.position[1] = 1.0f;
    faller.mass = 1.0f;
    faller.move_damping = 0.02f;
    faller.rotation_damping = 0.05f;
    faller.restitution = 0.3f;
    faller.friction = 0.5f;
    faller.mode = io::PmxPhysicsMode::Dynamic;
    m.rigid_bodies.push_back(faller);
    f.known_pollution = kLegacyCameraViolation;
    f.vmd = make_translation_motion(m.model_name, original_bone_name(m, "root"), 30, 0.0f, 0.7f, 0.0f,
                                   true);  // 历史相机轨（字节冻结）
    return f;
}

Fixture make_single_joint_pendulum() {
    Fixture f;
    f.id = "single-joint-pendulum";
    f.purpose = "单关节摆动：1 静态支点刚体（模式 0）+ 1 动态刚体（模式 1）+ 1 个 P2P 关节，"
                "检验关节约束与摆动周期（末端骨 先端 没有刚体，随宿主骨 棒 刚性跟随）";
    f.serves = "05,06";
    f.notes.push_back("票 02 返工：修前这份样机**没有静态支点**，两个动态刚体只用 P2P 互相钉住，"
                      "于是整条“摆”自由落体（150 帧后整体落到 y = -1207.9），摆不起来。"
                      "现在 支点 是一颗模式 0 的静态球刚体（质量 0，跟骨骼），"
                      "P2P 把 棒 的支点钉在它上面：单摆从 45 度静止释放，摆长 0.424264、"
                      "解析周期 2*pi*sqrt(I/(m*g*d)) ≈ 12.7 帧。");
    io::PmxFile& m = f.pmx;
    m.model_name = "単関節振り子";
    m.model_name_en = f.id;
    m.model_comment = "用途：" + f.purpose;
    m.setting.vertex_index_size = 2;  // 故意用 2 字节：覆盖索引宽度
    m.bones.push_back(make_bone("全ての親", "root", -1, 0.0f, 0.0f, 0.0f));
    m.bones.push_back(make_bone("支点", "pivot", 0, 0.0f, 1.0f, 0.0f));
    m.bones.push_back(make_bone("棒", "rod", 1, 0.3f, 0.7f, 0.0f));
    m.bones.push_back(make_bone("先端", "tip", 2, 0.6f, 0.4f, 0.0f));
    make_tube(m, 2, 2, 0.2f);
    m.textures.push_back("tex/fixture.png");
    add_material(m, "材質0", static_cast<std::int32_t>(m.indices.size()));
    add_test_vertex_morph(m);
    add_root_frame(m, true);
    f.notes.push_back(kMorphNote);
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
    rod.size[1] = 0.2f;
    rod.position[0] = 0.3f;
    rod.position[1] = 0.7f;
    rod.rotation[2] = -0.7853981f;   // 摆线从支点指向 -45 度：从 45 度静止释放
    rod.mass = 1.0f;
    rod.move_damping = 0.01f;
    rod.rotation_damping = 0.02f;
    rod.mode = io::PmxPhysicsMode::Dynamic;
    m.rigid_bodies.push_back(rod);
    io::PmxJoint joint;
    joint.name = "P2Pジョイント";
    joint.name_en = "p2p";
    joint.type = io::PmxJointType::Point2Point;
    joint.rigidbody_a = 0;
    joint.rigidbody_b = 1;
    joint.position[1] = 1.0f;   // 关节在支点骨上（修前写在 (0.3, 1.0, 0)，离支点 0.3）
    m.joints.push_back(joint);
    f.known_pollution = kLegacyCameraViolation;
    f.vmd = make_basic_motion(m.model_name, original_bone_name(m, "pivot"), 40, true);
    return f;
}

Fixture make_chain_hang() {
    Fixture f;
    f.id = "chain-hang";
    f.purpose = "链式下垂：1 静态锚 + 5 刚体用关节串起来（Hinge + 4 个 6DOF 弹簧），"
                "4 个弹簧的刚度给在竖直（受载）方向上，检验多关节链的下垂与收敛";
    f.serves = "05,06";
    f.notes.push_back("票 02 返工：修前 4 个 6DOF 弹簧的刚度 100 给在 **X 轴**上、旋转刚度 10 给在 X 上，"
                      "而载荷在竖直方向 ⇒ 竖直方向只剩 ±0.01 的平移限位硬撑，是物理上不可静态支撑的参数组合："
                      "实测粘滑极限环（末 60 帧平均速度 0.11、峰值 2.15 单位/帧，240 帧也不静止）。"
                      "现在刚度给在 Y 轴（20000，与合成的 chain-clean 同量级），平移限位放宽到 ±0.1，"
                      "角度方向刚度 100 让摆动衰减。");
    io::PmxFile& m = f.pmx;
    m.model_name = "鎖";
    m.model_name_en = f.id;
    m.model_comment = "用途：" + f.purpose;
    m.setting.bone_index_size = 2;  // 故意用 2 字节
    m.bones.push_back(make_bone("全ての親", "root", -1, 0.0f, 0.0f, 0.0f));
    m.bones.push_back(make_bone("アンカー", "anchor", 0, 0.0f, 2.0f, 0.0f));
    for (int i = 0; i < 5; ++i) {
        const std::string index = std::to_string(i);
        m.bones.push_back(make_bone("リンク" + index, "link" + index, i == 0 ? 1 : 1 + i, 0.0f,
                                    1.8f - 0.3f * float(i), 0.0f));
    }
    make_tube(m, 2, 5, 0.2f);
    m.textures.push_back("tex/fixture.png");
    add_material(m, "材質0", static_cast<std::int32_t>(m.indices.size()));
    add_test_vertex_morph(m);
    add_root_frame(m, true);
    f.notes.push_back(kMorphNote);
    io::PmxRigidBody anchor;
    anchor.name = "アンカー";
    anchor.name_en = "anchor";
    anchor.bone_index = 1;
    anchor.group = 0;
    anchor.mask = 0xffff;
    anchor.shape = io::PmxShape::Sphere;
    anchor.size[0] = 0.05f;
    anchor.position[1] = 2.0f;
    anchor.mass = 0.0f;
    anchor.mode = io::PmxPhysicsMode::Static;
    m.rigid_bodies.push_back(anchor);
    for (int i = 0; i < 5; ++i) {
        io::PmxRigidBody link;
        link.name = "リンク" + std::to_string(i);
        link.name_en = "link" + std::to_string(i);
        link.bone_index = 2 + i;
        link.group = 1;
        link.mask = 0x0003;
        link.shape = io::PmxShape::Capsule;
        link.size[0] = 0.03f;
        link.size[1] = 0.15f;
        link.position[1] = 1.85f - 0.3f * float(i);
        link.mass = 0.1f;   // 与合成的 chain-clean 同量级：弹簧要能静态撑住这个载荷
        link.move_damping = 0.05f;
        link.rotation_damping = 0.05f;
        link.friction = 0.2f;
        link.restitution = 0.1f;
        link.mode = io::PmxPhysicsMode::Dynamic;
        m.rigid_bodies.push_back(link);
    }
    io::PmxJoint hinge;
    hinge.name = "ヒンジ";
    hinge.type = io::PmxJointType::Hinge;
    hinge.rigidbody_a = 0;
    hinge.rigidbody_b = 1;
    hinge.position[1] = 2.0f;
    m.joints.push_back(hinge);
    for (int i = 0; i < 4; ++i) {
        io::PmxJoint spring;
        spring.name = "スプリング" + std::to_string(i);
        spring.type = io::PmxJointType::Generic6DofSpring;
        spring.rigidbody_a = 1 + i;
        spring.rigidbody_b = 2 + i;
        spring.position[1] = 1.7f - 0.3f * float(i);
        for (int axis = 0; axis < 3; ++axis) {
            spring.translation_limit_min[axis] = -0.05f;
            spring.translation_limit_max[axis] = 0.05f;
            spring.rotation_limit_min[axis] = -0.3f;
            spring.rotation_limit_max[axis] = 0.3f;
        }
        spring.spring_translation[0] = 0.0f;
        spring.spring_translation[1] = 20000.0f;   // 与合成的 chain-clean 同量级（静态可支撑）
        spring.spring_translation[2] = 0.0f;
        spring.spring_rotation[0] = 100.0f;
        spring.spring_rotation[1] = 100.0f;
        spring.spring_rotation[2] = 100.0f;
        m.joints.push_back(spring);
    }
    f.known_pollution = kLegacyCameraViolation;
    f.vmd = make_basic_motion(m.model_name, original_bone_name(m, "anchor"), 60, true);  // 历史相机轨
    return f;
}

Fixture make_single_leg_ik() {
    Fixture f;
    f.id = "single-leg-ik";
    f.purpose = "单条腿 IK：髋/膝/足链 + IK 目标骨（左足ＩＫ）+ 膝的角度限制，IK 必须真的能收敛";
    f.serves = "04,06";
    io::PmxFile& m = f.pmx;
    m.model_name = "左脚ＩＫ";
    m.model_name_en = f.id;
    m.model_comment = "用途：" + f.purpose;
    m.setting.bone_index_size = 1;
    m.bones.push_back(make_bone("全ての親", "root", -1, 0.0f, 0.0f, 0.0f));
    m.bones.push_back(make_bone("左足", "hip", 0, 0.5f, 0.75f, 0.0f));
    m.bones.push_back(make_bone("左ひざ", "knee", 1, 0.5f, 0.42f, 0.0f));
    m.bones.push_back(make_bone("左足首", "ankle", 2, 0.5f, 0.08f, 0.0f));
    m.bones.push_back(make_bone("左つま先", "toe", 3, 0.5f, 0.02f, 0.15f));
    io::PmxBone ik = make_bone("左足ＩＫ", "leg_ik", 0, 0.5f, 0.75f, 0.0f);  // IK 骨与髋同位置
    ik.flags |= io::pmx_bone_flag::kIk;
    ik.ik_target_bone_index = 3;  // 目标 = 左足首
    ik.ik_loop = 40;
    ik.ik_angle_limit = 2.0f;  // 弧度
    io::PmxIkLink knee_link;
    knee_link.bone_index = 2;
    knee_link.angle_limit = true;
    knee_link.limit_min[0] = -3.1415927f;  // 规范：先最小
    knee_link.limit_min[1] = 0.0f;
    knee_link.limit_min[2] = 0.0f;
    knee_link.limit_max[0] = -0.0087f;
    knee_link.limit_max[1] = 0.0f;
    knee_link.limit_max[2] = 0.0f;
    ik.ik_links.push_back(knee_link);
    io::PmxIkLink hip_link;
    hip_link.bone_index = 1;
    hip_link.angle_limit = false;
    ik.ik_links.push_back(hip_link);
    m.bones.push_back(ik);
    make_tube(m, 1, 4, 0.2f);
    m.textures.push_back("tex/fixture.png");
    add_material(m, "材質0", static_cast<std::int32_t>(m.indices.size()));
    add_test_vertex_morph(m);
    add_root_frame(m, true);
    f.notes.push_back(kMorphNote);
    f.measures = VmdSegment::kIk;
    f.known_pollution = legacy_camera_violation_with_ik() +
                        "（票 19 的第一次 IK 对账就栽在这份上）";
    f.notes.push_back("污染记账（plan §21.4 实测）：本份的相机段（3 键）非空，而 IK 段在它**之后** ⇒ "
                      "真实 MMD 读不到本份的 IK 段（只去掉相机段就翻成「遵守 IK-off」）。"
                      "要判 IK 轨是否有效请用 ik-toggle-*-nocam.vmd（与它除相机段外逐字节相同）。");
    io::VmdFile vmd = make_basic_motion(m.model_name, original_bone_name(m, "leg_ik"), 30, true);  // 历史相机轨
    vmd.bone_keys[1].position[0] = 0.1f;
    vmd.bone_keys[1].position[1] = -0.3f;
    vmd.bone_keys[1].position[2] = 0.25f;
    std::vector<io::VmdIkKey> ik_keys;
    io::VmdIkKey off_at_zero = vmd.ik_keys[0];
    off_at_zero.frame = 0;
    off_at_zero.ik_enables[0].enabled = false;  // 帧 0：IK 关
    ik_keys.push_back(off_at_zero);
    io::VmdIkKey on_mid = off_at_zero;
    on_mid.frame = 15;
    on_mid.ik_enables[0].enabled = true;        // 帧 15：IK 开
    ik_keys.push_back(on_mid);
    io::VmdIkKey off_at_end = vmd.ik_keys[1];
    off_at_end.frame = 30;
    off_at_end.ik_enables[0].enabled = false;   // 帧 30：IK 关
    ik_keys.push_back(off_at_end);
    vmd.ik_keys = ik_keys;
    f.vmd = vmd;
    return f;
}

Fixture make_append_chain() {
    Fixture f;
    f.id = "append-chain";
    f.purpose = "付与/付与親链：4 根骨骼、旋转付与 + 位置付与、付与率不为 1（0.6 / 0.35），检验传播语义";
    f.serves = "04,06";
    io::PmxFile& m = f.pmx;
    m.model_name = "付与チェーン";
    m.model_name_en = f.id;
    m.model_comment = "用途：" + f.purpose;
    m.bones.push_back(make_bone("全ての親", "root", -1, 0.0f, 0.0f, 0.0f));
    m.bones.push_back(make_bone("親", "parent", 0, 0.0f, 0.5f, 0.0f));
    io::PmxBone rotate_child = make_bone("回転付与子", "rotate_child", 1, 0.0f, 1.0f, 0.0f);
    rotate_child.flags |= io::pmx_bone_flag::kAppendRotate;
    rotate_child.append_parent_index = 1;  // 付与親
    rotate_child.append_weight = 0.6f;     // 付与率 != 1
    m.bones.push_back(rotate_child);
    io::PmxBone move_child = make_bone("移動付与子", "move_child", 2, 0.0f, 1.5f, 0.0f);
    move_child.flags |= io::pmx_bone_flag::kAppendMove | io::pmx_bone_flag::kAppendRotate;
    move_child.append_parent_index = 2;
    move_child.append_weight = 0.35f;
    m.bones.push_back(move_child);
    const std::string long_name = "abcd日本語ですテスト";  // 4 + 6 + 4 + 6 = 20 字节
    m.bones.push_back(make_bone(long_name, "long_name", 3, 0.0f, 2.0f, 0.0f));
    {
        const std::size_t long_bytes = io::utf8_to_ansi(long_name).size();
        const std::size_t kept = io::cp932_prefix_bytes(io::utf8_to_ansi(long_name), 15);
        f.notes.push_back("骨骼原名 \"" + long_name + "\" 是 " + std::to_string(long_bytes) +
                          " 字节 CP932，超过 VMD 骨名字段的 15 字节上限：VMD 里只可能出现它的前 " +
                          std::to_string(kept) +
                          " 字节（字符边界截断，放不下的双字节字符整个丢掉），因此这根骨**无法被任何 VMD 引用**"
                          "（VMD 表达能力的真实限制，不是缺陷）。付与链的动作由原名 \"" +
                          original_bone_name(m, "parent") + "\" 承载。");
    }
    make_tube(m, 1, 4, 0.2f);  // 第 1..4 根骨骼可用（0 是 root）
    m.textures.push_back("tex/fixture.png");
    add_material(m, "材質0", static_cast<std::int32_t>(m.indices.size()));
    add_test_vertex_morph(m);
    add_root_frame(m, true);
    f.notes.push_back(kMorphNote);
    f.known_pollution = kLegacyCameraViolation;
    io::VmdFile vmd = make_basic_motion(m.model_name, original_bone_name(m, "parent"), 20, true);  // 历史相机轨
    io::VmdBoneKey long_key = bone_key(long_name, 10, 0.0f, 0.2f, 0.0f);
    long_key.curve[io::kVmdChannelY] = curve(50, 30, 90, 70);
    vmd.bone_keys.push_back(long_key);
    f.vmd = vmd;
    return f;
}

Fixture make_collision_pair() {
    Fixture f;
    f.id = "collision-pair";
    f.purpose = "多模型碰撞对：两份 PMX + 一份动作；两个实例的方块在**出厂位置**就重叠（中心距 0.20、半宽 0.15），"
                "所以装进同一个物理世界就会立刻撞上";
    f.serves = "05,06";
    f.notes.push_back("票 02 返工：修前 B 的方块在 x = 1.0（与 A 相距 1.0）而两块都被关节锁住，"
                      "出厂位置碰不到；票 05 必须把 B 整体平移 -0.85 才撞得上。现在 B 的方块在 x = 0.20，"
                      "与 A 的方块重叠 0.10；B 的锥形关节帧也落在自己的方块中心上（修前缺 position，"
                      "关节世界位置是 (0,0,0)，方块会绕着模型原点摆下去）。");
    for (int which = 0; which < 2; ++which) {
        io::PmxFile& m = which == 0 ? f.pmx : f.pmx_second;
        const std::string suffix = which == 0 ? "a" : "b";
        m.model_name = which == 0 ? "衝突対A" : "衝突対B";
        m.model_name_en = f.id + "." + suffix;
        m.model_comment = "用途：" + f.purpose + "（这是 " + suffix + " 份）";
        m.setting.vertex_index_size = which == 0 ? 4 : 1;  // a 故意用 4 字节索引
        m.setting.rigidbody_index_size = which == 0 ? 2 : 1;
        m.bones.push_back(make_bone("全ての親", "root", -1, 0.0f, 0.0f, 0.0f));
        m.bones.push_back(make_bone("アンカー", "anchor", 0, 0.0f, 1.0f, 0.0f));
        m.bones.push_back(make_bone("ブロック", "block", 0, 0.0f, 0.3f, 0.0f));
        make_tube(m, 1, 2, 0.2f);
        m.textures.push_back("tex/fixture.png");
        add_material(m, "材質0", static_cast<std::int32_t>(m.indices.size()));
        m.morphs.push_back(io::PmxMorph{});
        m.morphs.back().name = "にっこり";
        m.morphs.back().category = io::PmxMorphCategory::Mouth;
        m.morphs.back().type = io::PmxMorphType::Vertex;
        m.morphs.back().vertex_offsets.push_back(vtx_offset(0, 0.0f, 0.05f, 0.0f));
        m.morphs.back().vertex_offsets.push_back(vtx_offset(5, 0.0f, -0.05f, 0.0f));
        add_root_frame(m, true);
        io::PmxRigidBody anchor;
        anchor.name = "アンカー";
        anchor.bone_index = 1;
        anchor.group = 0;
        anchor.mask = 0xffff;
        anchor.shape = io::PmxShape::Sphere;
        anchor.size[0] = 0.05f;
        anchor.position[1] = 1.0f;
        anchor.mass = 0.0f;
        anchor.mode = io::PmxPhysicsMode::Static;
        m.rigid_bodies.push_back(anchor);
        io::PmxRigidBody block;
        block.name = "ブロック";
        block.bone_index = 2;
        block.group = 1;
        block.mask = 0xffff;  // 两份模型都取 0xffff：能互相撞
        block.shape = io::PmxShape::Box;
        block.size[0] = 0.15f;
        block.size[1] = 0.15f;
        block.size[2] = 0.15f;
        block.position[0] = which == 0 ? 0.0f : 0.20f;
        block.position[1] = 0.3f;
        block.mass = 1.0f;
        block.move_damping = 0.02f;
        block.rotation_damping = 0.02f;
        block.restitution = 0.2f;
        block.friction = 0.4f;
        block.mode = which == 0 ? io::PmxPhysicsMode::DynamicWithBonePosition : io::PmxPhysicsMode::Dynamic;
        m.rigid_bodies.push_back(block);
        if (which == 0) {
            io::PmxJoint slider;
            slider.name = "スライダー";
            slider.type = io::PmxJointType::Slider;
            slider.rigidbody_a = 0;
            slider.rigidbody_b = 1;
            slider.translation_limit_min[0] = -0.5f;
            slider.translation_limit_max[0] = 0.5f;
            m.joints.push_back(slider);
            io::PmxJoint generic;
            generic.name = "6DOF";
            generic.type = io::PmxJointType::Generic6Dof;
            generic.rigidbody_a = 0;
            generic.rigidbody_b = 1;
            generic.rotation_limit_min[0] = -0.2f;
            generic.rotation_limit_max[0] = 0.2f;
            m.joints.push_back(generic);
        } else {
            io::PmxJoint cone;
            cone.name = "コーンツイスト";
            cone.type = io::PmxJointType::ConeTwist;
            cone.rigidbody_a = 0;
            cone.rigidbody_b = 1;
            cone.position[0] = 0.20f;
            cone.position[1] = 0.3f;
            cone.rotation_limit_max[0] = 0.3f;
            m.joints.push_back(cone);
        }
    }
    f.has_second_pmx = true;
    f.known_pollution = kLegacyCameraViolation;
    f.vmd = make_basic_motion(f.pmx.model_name, original_bone_name(f.pmx, "root"), 30, true);  // 历史相机轨
    io::VmdMorphKey morph_key;
    morph_key.morph_name = "にっこり";
    morph_key.frame = 15;
    morph_key.weight = 0.5f;
    f.vmd.morph_keys.push_back(morph_key);
    return f;
}

Fixture make_pmx21_soft_body() {
    Fixture f;
    f.id = "pmx21-soft-body";
    f.purpose = "合法的 PMX 2.1：软体段 + Flip/Impulse 形态 + 2 个追加 UV；票 03 读到软体必须发明确警告";
    f.serves = "03,06";
    io::PmxFile& m = f.pmx;
    m.version = 2.1f;
    m.model_name = "軟体21";
    m.model_name_en = f.id;
    m.model_comment = "用途：" + f.purpose;
    m.setting.encoding = io::PmxEncoding::Utf8;  // 覆盖 UTF-8 编码分支
    m.setting.additional_uv = 2;
    m.setting.vertex_index_size = 2;
    m.setting.bone_index_size = 2;
    m.setting.morph_index_size = 2;
    m.setting.rigidbody_index_size = 2;
    m.bones.push_back(make_bone("全ての親", "root", -1, 0.0f, 0.0f, 0.0f));
    m.bones.push_back(make_bone("アンカー", "anchor", 0, 0.0f, 1.0f, 0.0f));
    m.bones.push_back(make_bone("布", "cloth", 0, 0.0f, 0.6f, 0.0f));
    make_tube(m, 1, 2, 0.3f);
    m.textures.push_back("tex/fixture.png");
    add_material(m, "材質0", static_cast<std::int32_t>(m.indices.size()));
    io::PmxRigidBody anchor;
    anchor.name = "アンカー";
    anchor.bone_index = 1;
    anchor.shape = io::PmxShape::Sphere;
    anchor.size[0] = 0.05f;
    anchor.position[1] = 1.0f;
    anchor.mass = 0.0f;
    anchor.mode = io::PmxPhysicsMode::Static;
    m.rigid_bodies.push_back(anchor);
    io::PmxMorph flip;
    flip.name = "フリップ";
    flip.category = io::PmxMorphCategory::Other;
    flip.type = io::PmxMorphType::Flip;
    flip.flip_offsets.push_back(io::PmxMorphFlipOffset{0, 0.5f});  // 2.1 的 Flip
    m.morphs.push_back(flip);
    io::PmxMorph impulse;
    impulse.name = "インパルス";
    impulse.category = io::PmxMorphCategory::Other;
    impulse.type = io::PmxMorphType::Impulse;
    io::PmxMorphImpulseOffset offset;
    offset.rigidbody_index = 0;
    offset.local = false;
    offset.velocity[0] = 1.0f;
    offset.velocity[1] = 2.0f;
    offset.torque[1] = 0.5f;
    impulse.impulse_offsets.push_back(offset);  // 2.1 的 Impulse
    m.morphs.push_back(impulse);
    add_root_frame(m, true);  // Root + 表情（2 个元素 == 2 个形态）
    f.notes.push_back("票 02c：表情 表示枠的元素数补成 == 形态数（フリップ / インパルス 2 个）。"
                      "真实 MMD 9.32 对「0 形态 + 只有 Root 一个表示枠」的模型会在模型信息对话框"
                      "之后挂住几秒然后退出；2.1 本身仍然被 MMD 按版本拒绝（这份样机就是那个负例）。");
    io::PmxSoftBody soft;
    soft.name = "軟体";
    soft.name_en = "soft";
    soft.shape = 0;
    soft.material_index = 0;
    soft.group = 1;
    soft.mask = 0xffff;
    soft.flags = io::pmx_soft_body_flag::kBLnk | io::pmx_soft_body_flag::kCluster |
                 io::pmx_soft_body_flag::kLink;
    soft.blink_distance = 1;
    soft.cluster_count = 3;
    soft.total_mass = 1.0f;
    soft.collision_margin = 0.01f;
    soft.aero_model = 0;
    soft.vcf = 1.0f;
    soft.dp = 0.5f;
    soft.dg = 0.5f;
    soft.lf = 0.0f;
    soft.pr = 0.0f;
    soft.vc = 1.0f;
    soft.df = 0.2f;
    soft.mt = 0.0f;
    soft.chr = 1.0f;
    soft.khr = 0.5f;
    soft.shr = 0.3f;
    soft.ahr = 0.5f;
    soft.srhr_cl = 0.5f;
    soft.skhr_cl = 1.0f;
    soft.sshr_cl = 0.5f;
    soft.sr_splt_cl = 0.5f;
    soft.sk_splt_cl = 0.5f;
    soft.ss_splt_cl = 0.5f;
    soft.v_it = 0;
    soft.p_it = 1;
    soft.d_it = 0;
    soft.c_it = 0;
    soft.lst = 1.0f;
    soft.ast = 1.0f;
    soft.vst = 1.0f;
    soft.anchors.push_back(io::PmxSoftBodyAnchor{0, 0, true});
    soft.anchors.push_back(io::PmxSoftBodyAnchor{0, 5, false});
    soft.pinned_vertices.push_back(0);
    soft.pinned_vertices.push_back(1);
    m.soft_bodies.push_back(soft);
    f.known_pollution = kLegacyCameraViolation;
    io::VmdFile vmd = make_basic_motion(m.model_name, original_bone_name(m, "cloth"), 30, true);  // 历史相机轨
    io::VmdMorphKey morph_key;
    morph_key.morph_name = "フリップ";
    morph_key.frame = 10;
    morph_key.weight = 1.0f;
    vmd.morph_keys.push_back(morph_key);
    f.vmd = vmd;
    return f;
}

// pmx21-soft-body 的字节，所以新条目绝不能插到它们前面（否则畸变样本的 observed 字符串会变，
//   * 每一份都带 >= 1 个形态 + 一个 表情 表示枠（真实 MMD 9.32 的硬要求）；
//     而旧样机给「被动画的骨」顺手写的 IK 轨是惰性的（属于将来要清理的）；
}  // namespace fixtures
}  // namespace mmdm
