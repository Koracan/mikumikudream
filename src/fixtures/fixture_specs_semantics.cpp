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

io::PmxFile make_pendulum_model(const std::string& purpose) {
    io::PmxFile m;
    m.model_name = "振子90";
    m.model_comment = "用途：" + purpose;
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
    f.purpose = "移動付与（平移付与）语义：付与親 有**逐帧 VMD 平移**（每帧 +0.3 X）、付与子 完全没有键；"
                "付与率 1.0 / 0.5 各一根，另加一根无付与标记的对照骨；判定「父骨的动画平移是否被传给付与子」";
    f.serves = "C3";
    f.notes.push_back("判什么：付与子1（率 1.0）与 付与子2（率 0.5）的**世界平移**。"
                      "MMD 若把付与親的动画平移传下去，子1 会与付与親同步位移、子2 走一半；"
                      "若只传「骨骼形态带来的变化」（= 我们现在 apply_append 的实现），"
                      "三根无键的骨全程不动 ⇒ 两种口径零位移、可直接分辨。");
    f.notes.push_back("变量隔离：子1/子2 只开 移動付与（0x0200）、**不开** 回転付与（0x0100），"
                      "付与親的旋转全程为单位四元数；因此观测到的位移只能来自平移付与。"
                      "対照 骨与子1 左右对称但没有付与标记，是**样机内部负控**（必须全程不动）。");
    f.notes.push_back("动作是逐帧稠密键（0..30，每帧 +0.3 X）⇒ 插值不参与求值，"
                      "saba 在这份动作上仍是有效 oracle（plan §17 的有效条件）。本样机**不含**刚体/关节。");
    io::PmxFile& m = f.pmx;
    m.model_name = "移動付与";
    m.model_name_en = f.id;
    m.model_comment = "用途：" + f.purpose;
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
    f.notes.push_back(kMorphNote);
    f.vmd = make_dense_translation_motion(m.model_name, original_bone_name(m, "append_parent"), 30, 0.3f,
                                          0.0f, 0.0f);
    return f;
}

Fixture make_append_keys() {
    Fixture f;
    f.id = "append-keys";
    f.purpose = "付与子自带**非单位动画键**：付与親 帧 20 转 30°x 且平移到 +0.5x；回転付与子（率 0.6）"
                "自己的键 = 45°y、移動付与子（率 0.5）自己的键 = 平移 (0,0,0.25) —— 父骨与子骨的键不同；"
                "另加一根与回転付与子逐键相同、但**没有**付与标记的 対照 骨（样机内部负控）";
    f.serves = "19,38,39";
    f.notes.push_back("判什么：**付与子自己的键非单位**，而且它与付与親的键**不同**。旧样机的付与子"
                      "（append-chain / append-translate）都是 0 条键 ⇒「付与子的期望值非单位」这条用例"
                      "在 tracked 样机里一直没有载体，只能靠测试临时自造 VMD（评审看不见、没有 sha 记账）。"
                      "判据见 tests/test_39_append_fixture_shape.py（键值非单位 / 付与率非 0 / 父骨与子骨的"
                      "键不同 / IK 骨数 = 0），反证是「把子骨的键改成单位」与「把付与率改成 0」。");
    f.notes.push_back("变量隔离：回転付与子 **只开** 回転付与（0x0100）、移動付与子 **只开** 移動付与（0x0200）"
                      "—— 两支各自只有一个付与位 ⇒ 观测到的变化只能来自那一支。"
                      "対照 与 回転付与子 **逐键相同**、只有模型里那份付与标记不同，是**样机内部负控**。");
    f.notes.push_back("IK 骨 0 根（本份不牵票 37 的 IK 拒绝路径）；模型动作里 0 个相机键（通道纪律）。"
                      "键在帧 0 / 20 上，**稀疏** —— 本份不是为真实 MMD 采集造的。");
    f.notes.push_back("适用域：本份是为**编辑/求值管线**的结构用例造的，**不**用于任何「跨软件所见即"
                      "所得」的验收（不拿它去和真实 MMD / 外部工具的渲染或姿态做逐帧一致性的判定）。");
    io::PmxFile& m = f.pmx;
    m.model_name = "付与鍵";
    m.model_name_en = f.id;
    m.model_comment = "用途：" + f.purpose;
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
    f.notes.push_back(kMorphNote);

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

// （`ikoff-nocam` 与 `ik-toggle-off` 只差那 3 键相机段，结果就从「照解 IK」翻成「遵守 IK-off」）。
Fixture make_ik_toggle(bool enabled, bool with_camera, const std::string& id) {
    Fixture f = make_single_leg_ik();
    f.id = id;
    f.has_pmx = false;
    f.serves = with_camera ? "16" : "16,24";
    // 「它前面没有别的非空非必需段」—— 与文件名无关。
    f.measures = VmdSegment::kIk;
    f.purpose = std::string("IK 开关轨对照（全程 enabled=") + (enabled ? "1" : "0") +
                (with_camera ? "，带 3 键相机段（历史负例）" : "，**不带相机段**（cams=0）") +
                "）：与另一份的唯一差别是 IK 段，其余键逐字节相同；共用 single-leg-ik.pmx。"
                "本份的待测通道声明在 manifest 的 measures 字段（ik），段清单在 tracks 字段。";
    f.notes.clear();
    const std::string counterpart = std::string("ik-toggle-") + (enabled ? "off" : "on");
    f.notes.push_back("判什么：与 " + counterpart +
                      ".vmd **唯一差别是 IK 段**（" + (with_camera ? "" : "除相机段外") +
                      "其余键逐字节相同，用例逐字节比过前缀与 light/shadow/ik 后缀）。"
                      "脚链的世界矩阵在帧 0..14 / 帧 30（我们写着关）里是否仍在变化，"
                      "就是「MMD 到底理不理这个轨」的直接判据。");
    if (with_camera) {
        f.known_pollution = legacy_camera_violation_with_ik();
        f.notes.push_back("本份**带相机段**（cams=3），字节冻结。plan §21.4 实测：非空相机段让真实 MMD "
                          "读不到它后面的段 ⇒ 本份的 IK 段在 MMD 里**没被读到**，「MMD 照解 IK」因此"
                          "**不能**当作「MMD 忽略 IK 轨」的证据。要判 IK 轨是否有效，必须用 "
                          "ik-toggle-on-nocam.vmd / ik-toggle-off-nocam.vmd（与它除相机段外逐字节相同）。");
    } else {
        // 那 3 键相机段之外必须逐字节相同（用例逐字节比前缀与后缀）。
        f.vmd.camera_keys.clear();
        f.known_pollution.clear();
        f.notes.push_back("本份**不带相机段**（cams=0）：IK 段之前没有任何非必需段 ⇒ MMD 读得到它。"
                          "这是「IK 开关轨在真实 MMD 里到底算不算数」的**干净单变量对照** —— "
                          "与 " + counterpart + ".vmd 的差别**只有**那 3 键相机段（用例逐字节验证）。");
    }
    f.notes.push_back("共用 single-leg-ik.pmx（has_pmx=false，所以本仓库里没有同名 PMX）。"
                      "IK 段 3 帧（0/15/30）全部写成 enabled=" + std::string(enabled ? "1" : "0") +
                      " ⇒ 「全程」而不是原来的 0/1/0。");
    f.notes.push_back(std::string("通道纪律（plan §21.4 第 8 条）：本份 measures=ik；") +
                      (with_camera ? "污染已在 manifest 的 pollution 字段里记账（只有历史负例能这么写，"
                                     "用例把允许写它的文件钉死在清单上）。"
                                   : "它前面没有别的非必需段 —— 生成器与 "
                                     "tests/test_fixture_channel_discipline.py 都会断言这一条。"));
    for (io::VmdIkKey& key : f.vmd.ik_keys)
        for (io::VmdIkEnable& entry : key.ik_enables) entry.enabled = enabled;
    return f;
}

//     而「物理後変形」的骨在**第一遍**里不算自己的局部变换 ⇒ 两遍次序的差别正是作用在这里，
//     最终落在这两根骨与它们下游骨的世界矩阵上（骨头级的真值就能判）。
Fixture make_deform_after_physics() {
    Fixture f;
    f.id = "deform-after-physics";
    f.purpose = "物理後変形（0x1000）的两遍次序：一根开标记、一根不开（否则完全相同）的骨各被一个"
                "模式 2 刚体驱动，各带一根会形变的下游骨与顶点；判「MMD 在第二遍怎么处理这两根骨」";
    f.serves = "C5";
    f.notes.push_back("判什么：物理親あり / 下游あり 与 物理親なし / 下游なし 的**世界矩阵逐帧差**。"
                      "两根父骨除 0x1000 以外逐字段相同、刚体参数相同、动作相同，"
                      "所以差值只能归因于「物理後変形」这个标记。");
    f.notes.push_back("为什么是模式 2（不是模式 1）：模式 2 = 物理演算 + ボーン位置合わせ，"
                      "它每帧都要用**骨骼的姿态**去对齐刚体 —— 「物理後変形」正是在第一遍里"
                      "**不算**这根骨自己的局部变换，所以两遍次序的差别必然从模式 2 的这条对齐路径上漏出来。"
                      "动作给两根父骨逐帧 +0.04 X（0..1.2），对齐效果足够大。");
    f.notes.push_back("写侧不需要任何扩展：0x1000 是 flags 里的一个位，"
                      "src/io/pmx_file.cpp 的 put_bone 无条件写 u16 flags（见票 C5 的记账）。");
    io::PmxFile& m = f.pmx;
    m.model_name = "物理後変形";
    m.model_name_en = f.id;
    m.model_comment = "用途：" + f.purpose;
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
    f.notes.push_back(kMorphNote);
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

//       rw = R0*w0 + R1*w1;  R0' = C + R0 - rw;  R1' = C + R1 - rw;
//       p' = rot_blend(w0,w1) * (p - C) + (M0 * cr0)*w0 + (M1 * cr1)*w1
//   （mmd_tools 的 core/sdef.py 是同一个公式，且它**导出** SDEF 顶点时用的就是 C = 中心、
//       R0 = R1 = 顶点静置位置 (0.35, 1.0, 0) —— 真实模型/ mmd_tools 的取法。
Fixture make_sdef_skin() {
    Fixture f;
    f.id = "sdef-skin";
    f.purpose = "含 SDEF 顶点的两骨手肘：顶点 21 = BDEF2(0.5/0.5)、顶点 22 = SDEF(0.5/0.5)，"
                "两者静置位置/骨/权重完全相同；动作把 肘 从 0° 逐帧转到 120°，"
                "判「MMD 的 SDEF 与 BDEF2 差多少」";
    f.serves = "14";
    f.notes.push_back("判什么：顶点 21（BDEF2 0.5/0.5）与顶点 22（SDEF 0.5/0.5）的**逐帧世界坐标差**。"
                      "两个顶点除蒙皮类型与 C/R0/R1 外逐字段相同（同静置位置 (0.35,1,0)、同骨 (1,2)、"
                      "同权重 0.5/0.5），所以差值就是 SDEF 补正在 MMD 里的实际大小。");
    f.notes.push_back("C/R0/R1 取值：C = 肘 的静置原点 (0.5,1,0)；R0 = R1 = 顶点静置位置 (0.35,1,0)。"
                      "理由见 fixture_specs.cpp 的 make_sdef_skin() 注释（照 saba 的 SDEF 公式与 "
                      "mmd_tools 的导出取法）。");
    f.notes.push_back("为什么能触发差异：SDEF 与 BDEF2 只在「两根骨的相对旋转大」时分开，"
                      "而动作把 肘 逐帧转 0°→120°（每帧 3°，41 个键，插值不参与）。"
                      "顶点离关节只有 0.15~0.35，旋转 90° 时两条公式的差是同一个量级。");
    f.notes.push_back("写侧扩展：为了造这份资产，src/io/pmx_file.cpp 的 put_vertex 新增了 SDEF 分支"
                      "（此前 SDEF/QDEF 一律 fail）。QDEF 仍然拒绝。SDEF 的字节 = 2 个骨索引 + 权重 + "
                      "C/R0/R1 各 f3，读回来由 probe.cpp 的 case 3 与 tools/pmx_strict_parser.py 双向核验。");
    io::PmxFile& m = f.pmx;
    m.model_name = "SDEF肘";
    m.model_name_en = f.id;
    m.model_comment = "用途：" + f.purpose;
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
    f.notes.push_back(kMorphNote);
    f.vmd = make_dense_z_rotation_motion(m.model_name, "肘", 40, 3.0f);
    return f;
}

//     若真值仍只有几度，那就是「这条 P2P 链在 MMD 里没有被推进（休眠/未激活）」的直接证据。
//     「物理没跑」与「关节/锚点/阻尼语义不同」分开。
Fixture make_pendulum_tilt() {
    Fixture f;
    f.id = "pendulum-tilt";
    f.purpose = "单摆（静置支点 + 摆臂初始水平 90°）：1 静态支点刚体 + 1 动态胶囊 + 1 个 P2P 关节；"
                "判「MMD 是否在这条 P2P 链上推进物理」";
    f.serves = "C5";
    f.notes.push_back("判什么：棒 与 先端 的**逐帧世界旋转/位置**。摆臂初始离重力方向正好 90°、"
                      "重力矩最大，所以只要 MMD 真的在推进这条链，前几帧就必须甩起来；"
                      "若真值仍只有几度，就是「这条链在 MMD 里没被推进」的直接证据。");
    f.notes.push_back("与既有 single-joint-pendulum 的两点差别（就是缺口 5 要分离的变量）："
                      "① 支点**静置**（旧样机的动作在平移+旋转支点，把「锚点在动」与「摆没摆起来」混在一起）；"
                      "② 初始角从 45° 改成 90°（水平），让重力矩取到最大。");
    f.notes.push_back("动作只有帧 0 的两个单位键（支点 + 棒）⇒ 全程常量、插值不参与；"
                      "支点全程静置是本样机的前提。");
    io::PmxFile& m = f.pmx;
    m = make_pendulum_model(f.purpose);
    m.model_name_en = f.id;
    io::PmxJoint joint;
    joint.name = "P2Pジョイント";
    joint.name_en = "p2p";
    joint.type = io::PmxJointType::Point2Point;
    joint.rigidbody_a = 0;
    joint.rigidbody_b = 1;
    joint.position[1] = 1.0f;
    m.joints.push_back(joint);
    f.notes.push_back(kMorphNote);
    f.vmd = make_pendulum_motion(m.model_name, original_bone_name(m, "pivot"), original_bone_name(m, "rod"));
    return f;
}

Fixture make_pendulum_free() {
    Fixture f;
    f.id = "pendulum-free";
    f.purpose = "单摆的负控（**去掉 P2P 关节**，只有刚体）：与 pendulum-tilt 除关节数（1 -> 0）外完全相同；"
                "判「MMD 在这个模型上到底有没有推进物理」";
    f.serves = "C5";
    f.notes.push_back("判什么：棒的动态胶囊**没有任何约束**，所以只要 MMD 在推进物理，它必须下落"
                      "（y 显著下降）。这一份把「物理根本没跑」与「关节/锚点/限位/阻尼语义不同」分开："
                      "若 free 会掉而 tilt 不甩 ⇒ 物理在跑，问题在 P2P 语义；若 free 也不掉 ⇒ MMD 在这个模型上没推进物理。");
    f.notes.push_back("与 pendulum-tilt 的唯一差别：joints 为空（1 -> 0）。骨/刚体/顶点/形态/动作逐字段相同。");
    io::PmxFile& m = f.pmx;
    m = make_pendulum_model(f.purpose);
    m.model_name_en = f.id;
    f.notes.push_back(kMorphNote);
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
    f.purpose = "相机动作（**合法的相机段用法**）：只含相机段 —— 骨键/形态键/IK 段全为空，"
                "camera_keys 3 键（帧 0/15/30、非默认距离 -40 与视野角 45、6 条插值曲线不全是默认值）；"
                "模型动作**绝不**再带相机帧（见 VmdKind / vmd_class_problem）";
    f.notes.push_back("为什么单独一份：MMD 里相机动作与模型动作是两个文件 —— 「模型动作加相机帧"
                      "无论如何都不合理」；而且 plan §21.4 的实测证据显示：非空相机段会让 MMD 读不到"
                      "它后面的段。所以相机段只能按约定单独成文件。");
    f.notes.push_back("本份是 measures=camera 的**干净通道**：相机段之前没有任何非空非必需段，"
                      "之后也没有任何段。用例断言：相机动作里不许有骨/形态/IK 段，"
                      "模型动作里不许有相机/光照段；违反就没法生成（除非登记为已知违规）。");
    f.notes.push_back("相机键沿用旧样机那 3 条（distance=-40 非默认、fov=45 非默认、6 条曲线不全是默认值）"
                      "⇒ 读侧可以在**合法文件**上做逐字段断言，不必再去读那些已知违规的模型动作。");
    f.vmd.version = 2;
    f.vmd.model_name = "カメラ";   // 相机动作不与任何模型绑定，这只是 VMD 的模型名字段
    add_camera_track(f.vmd, 30);
    return f;
}

//     [0.95,0.99)（miku 帧 100 的 d/L = 0.960 在这一带）我们 21/21 帧 >0.05、真 MMD 6/21。
//   d/L(f) = 0.60 + 0.005·min(f, 60) + 0.001·max(f-60, 0)      （f = 0..120，共 121 帧）
//   ⇒ **两份之间（以及逐帧之间）唯一被扫的变量就是 d/L**：方向、键密度、留空全都相同。
//     结论从「照解 IK」翻成「遵守 IK-off」）⇒ 相机段会污染**任何**后续判断。
//   * **不带 IK 段**（0 键）：本份要判的是**模型自带 IK 的解算结果**，不是「MMD 理不理 IK 开关轨」。
}  // namespace fixtures
}  // namespace mmdm
