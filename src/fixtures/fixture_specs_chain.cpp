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

// 一条「关节把两体的相对平移锁死」的多节链：4 节，每节的 6DOF 弹簧关节平移限位盒是
// lo == hi == 0（零宽 ⇒ 两体被钉在一起），角限位 ±15 度 / ±3 度、角刚度 100（与真资产的尾巴同形状）。
// 动作只有两个键（首末同值），把整条链的**起始姿态**绕 X 转 180 度，即「起始姿态 != 静置」。
// 这条样机是关节限位判据的正控：同一份关节、同一份 profile 下，起点姿态 = 静置时整条链稳定
// （最坏越界 0.215 MMD 单位 = profile 的软约束余量），起点转 180 度后第 120 帧最坏越界 47.95、
// 全程峰值 62.03 单位 —— 两体真的离开了各自的限位盒。
io::VmdFile pinned_start_motion(const std::string& model_name, const std::string& bone,
                                std::uint32_t last_frame, float angle_deg) {
    io::VmdFile vmd;
    vmd.version = 2;
    vmd.model_name = model_name;
    const float half = angle_deg * 3.14159265358979323846f / 360.0f;
    io::VmdBoneKey key = bone_key(bone, 0, 0.0f, 0.0f, 0.0f);
    for (int c = 0; c < 4; ++c) key.curve[c] = curve(20, 20, 107, 107);
    key.rotation[0] = std::sin(half);
    key.rotation[3] = std::cos(half);
    vmd.bone_keys.push_back(key);
    io::VmdBoneKey last = key;
    last.frame = last_frame;
    vmd.bone_keys.push_back(last);
    return vmd;
}

Fixture make_chain_pinned() {
    Fixture f;
    f.id = "chain-pinned";
    f.serves = "72";
    //   这条链的两体间距只由关节的平移限位盒决定（lo == hi == 0 ⇒ 钉死），所以「两体在关节坐标系里
    //   相对**起始帧姿态**的平移」就是约束的越界量（零点不是静置）。动作只有首末两个键且同值
    //   （姿态保持不动）⇒ 触发的是起始姿态本身。
    io::PmxFile& m = f.pmx;
    m.model_name = "ピン留め鎖";
    m.model_name_en = f.id;
    m.setting.bone_index_size = 1;
    m.bones.push_back(make_bone("全ての親", "root", -1, 0.0f, 0.0f, 0.0f));
    m.bones.push_back(make_bone("アンカー", "anchor", 0, 0.0f, 3.0f, 0.0f));
    for (int i = 0; i < 4; ++i) {
        const std::string index = std::to_string(i);
        m.bones.push_back(make_bone("ピン" + index, "pin" + index, i == 0 ? 1 : 1 + i, 0.0f,
                                    2.5f - 0.5f * float(i), 0.5f + 0.5f * float(i)));
    }
    make_tube(m, 2, 4, 0.2f);
    m.textures.push_back("tex/fixture.png");
    add_material(m, "材質0", static_cast<std::int32_t>(m.indices.size()));
    add_test_vertex_morph(m);
    add_root_frame(m, true);
    io::PmxRigidBody anchor;
    anchor.name = "アンカー";
    anchor.name_en = "anchor";
    anchor.bone_index = 1;
    anchor.group = 3;
    anchor.mask = 65526;
    anchor.shape = io::PmxShape::Capsule;
    anchor.size[0] = 0.4f;
    anchor.size[1] = 0.45f;
    anchor.size[2] = 2.0f;
    anchor.position[1] = 3.0f;
    anchor.mass = 0.0f;
    anchor.mode = io::PmxPhysicsMode::Static;   // 随骨（模式 0）：整条链的载荷都从它传下去
    m.rigid_bodies.push_back(anchor);
    for (int i = 0; i < 4; ++i) {
        io::PmxRigidBody pin;
        pin.name = "ピン" + std::to_string(i);
        pin.name_en = "pin" + std::to_string(i);
        pin.bone_index = 2 + i;
        pin.group = 2;
        pin.mask = 65531;
        pin.shape = io::PmxShape::Box;
        pin.size[0] = 0.2f;
        pin.size[1] = 0.35f;
        pin.size[2] = 0.15f;
        pin.position[1] = 2.75f - 0.5f * float(i);
        pin.position[2] = 0.25f + 0.5f * float(i);
        pin.rotation[0] = -0.7853981f;   // 盒子的朝向与链的方向一致（45 度）
        pin.mass = 0.8f;
        pin.move_damping = 0.5f;
        pin.rotation_damping = 0.3f;
        pin.friction = 0.0f;
        pin.restitution = 0.0f;
        pin.mode = io::PmxPhysicsMode::Dynamic;
        m.rigid_bodies.push_back(pin);
    }
    for (int i = 0; i < 4; ++i) {
        io::PmxJoint joint;
        joint.name = "ジョイント" + std::to_string(i);
        joint.name_en = "joint" + std::to_string(i);
        joint.type = io::PmxJointType::Generic6DofSpring;
        joint.rigidbody_a = i;          // 0 = アンカー
        joint.rigidbody_b = i + 1;
        joint.position[1] = 2.5f - 0.5f * float(i);
        joint.position[2] = 0.5f + 0.5f * float(i);
        joint.rotation[0] = -0.7853981f;
        for (int axis = 0; axis < 3; ++axis) {
            joint.translation_limit_min[axis] = 0.0f;   // 零宽：平移被钉死
            joint.translation_limit_max[axis] = 0.0f;
            joint.rotation_limit_min[axis] = axis == 1 ? -0.052359879f : -0.261799395f;
            joint.rotation_limit_max[axis] = axis == 1 ? 0.052359879f : 0.261799395f;
            joint.spring_translation[axis] = 0.0f;
            joint.spring_rotation[axis] = 100.0f;
        }
        m.joints.push_back(joint);
    }
    f.vmd = pinned_start_motion(m.model_name, original_bone_name(m, "root"), 120, 180.0f);
    return f;
}

// 判据（tests/test_76_physics_hang.py）用的两条臂：一条「mode 2 的链挂在会弯的父骨下」，一条只差**刚体模式字节**的控制臂
// （同形状、同关节、同动作，链刚体从模式 2 换成模式 1 = 纯物理）。
//
// 形状：root -> 親（动作把它**静态**绕 X 转 90 度）-> リンク0..4（每节 0.4，支点到底端 2.0 单位）。
// 刚体：親 上一颗随骨刚体（模式 0、质量 0、半径 0.05 的球）+ 5 节链刚体（胶囊，正好填满自己那一节）；
// 相邻两体之间是球关节（P2P：只把球心钉在一起，**没有角限位**），所以物理上这是一条自由链，
// 平衡位形就是整条链垂直向下（没有限位可以当借口）。
//
// 为什么这样造：mode 2 的语义是「旋转由物理给、位置由物理旋转后的父链给」。修前本实现把它写成
// 「位置留在本帧 FK」⇒ 链上每一根骨的**世界位置**与物理关那一跑逐位相同（差恰好 0.000）。这条样机
// 把「父骨会弯」这个条件做出来：90 度的弯让 FK 形状整条链朝 -Z（与正下方夹角恰好 90.0 度），而物理
// 能把它转到 -Y（0 度）。于是「位置动不动」与「方向垂不垂」两件事实都有确定的下界与阈值（见
// tests/test_76_physics_hang.py）。控制臂把模式字节换成 1：位置也由物理写回 ⇒ 同一条判据在它上面绿。
Fixture make_chain_hang_under_bend(const std::string& id, io::PmxPhysicsMode link_mode) {
    Fixture f;
    f.id = id;
    f.serves = "76";
    //   链刚体的模式字节是本对样机的**唯一**自变量（两份 PMX 只差那 5 个字节、值 1<->2），判据因此能把
    //   「mode 2 的位置被钉住」从「物理没跑」里分出来。FK 那一跑（--physics off）的方向是可算的：
    //   父骨绕 X 转 90 度 ⇒ 链上每节「自己 - 父骨」都指向 -Z，与正下方夹角恰好 90.0 度。
    io::PmxFile& m = f.pmx;
    m.model_name = "垂れ鎖";
    m.model_name_en = "chain-hang-under-bend";   // 两份故意同名：这样两份 PMX 的字节差**只有**那 5 个模式字节
    m.setting.bone_index_size = 1;
    m.bones.push_back(make_bone("全ての親", "root", -1, 0.0f, 0.0f, 0.0f));
    m.bones.push_back(make_bone("親", "parent", 0, 0.0f, 3.0f, 0.0f));
    for (int i = 0; i < 5; ++i) {
        const std::string index = std::to_string(i);
        m.bones.push_back(make_bone("リンク" + index, "link" + index, i == 0 ? 1 : 1 + i, 0.0f,
                                    3.0f - 0.4f * float(i + 1), 0.0f));
    }
    make_tube(m, 2, 5, 0.2f);
    m.textures.push_back("tex/fixture.png");
    add_material(m, "材質0", static_cast<std::int32_t>(m.indices.size()));
    add_test_vertex_morph(m);
    add_root_frame(m, true);
    io::PmxRigidBody anchor;
    anchor.name = "アンカー";
    anchor.name_en = "anchor";
    anchor.bone_index = 1;
    anchor.group = 0;
    anchor.mask = 0xffff;
    anchor.shape = io::PmxShape::Sphere;
    anchor.size[0] = 0.05f;
    anchor.position[1] = 3.0f;
    anchor.mass = 0.0f;
    anchor.mode = io::PmxPhysicsMode::Static;   // 随骨（模式 0）：父骨怎么弯它就怎么跟
    m.rigid_bodies.push_back(anchor);
    for (int i = 0; i < 5; ++i) {
        io::PmxRigidBody link;
        link.name = "リンク" + std::to_string(i);
        link.name_en = "link" + std::to_string(i);
        link.bone_index = 2 + i;
        link.group = 1;
        link.mask = 0xfffd;   // 不与自己这一组相撞（同一组 = 链上的其它节）
        link.shape = io::PmxShape::Capsule;
        link.size[0] = 0.03f;
        link.size[1] = 0.2f;   // 半长 0.1：胶囊落在自己那一节里
        link.position[1] = 3.0f - 0.4f * float(i + 1);
        link.mass = 0.1f;   // 与 chain-hang / chain-pinned 同量级
        link.move_damping = 0.5f;
        link.rotation_damping = 0.5f;
        link.friction = 0.2f;
        link.restitution = 0.0f;
        link.mode = link_mode;
        m.rigid_bodies.push_back(link);
    }
    for (int i = 0; i < 5; ++i) {
        io::PmxJoint ball;
        ball.name = "ボール" + std::to_string(i);
        ball.name_en = "ball" + std::to_string(i);
        ball.type = io::PmxJointType::Point2Point;   // 字节 2：球关节 —— 没有角限位，链自由地垂
        ball.rigidbody_a = i;                        // 0 = アンカー
        ball.rigidbody_b = i + 1;
        // 第一节的球心落在**支点上**（父骨的原点）—— 那是父骨自己旋转时唯一不动的点，于是「父骨 -> 第一根骨」
        // 的方向就是链的方向（球心若偏出支点，量出来的方向会被那段偏移污染）。其余四节在相邻两体中心的中点。
        ball.position[1] = i == 0 ? 3.0f : 2.8f - 0.4f * float(i);
        for (int axis = 0; axis < 3; ++axis) {
            ball.translation_limit_min[axis] = 0.0f;   // P2P 不吃限位盒，全写 0 以免生成器报「非零但被忽略」
            ball.translation_limit_max[axis] = 0.0f;
            ball.rotation_limit_min[axis] = 0.0f;
            ball.rotation_limit_max[axis] = 0.0f;
        }
        m.joints.push_back(ball);
    }
    f.vmd = pinned_start_motion(m.model_name, original_bone_name(m, "parent"), 120, 90.0f);
    return f;
}

//      「付与源自己也被物理写回」这个形状：一根 mode-2 刚体宿主骨，它**同时**是两根付与子的付与親
//      （移动付与 1.0 与 回転付与 0.6），而两根付与子自己的动作里**一个键都没有** —— 于是付与量是它们
//      身上唯一的输入。
//
//      为什么是这个形状：真值那一趟算付与读的是**动画通道**（求值器的 state.anim_*），消费者算付与读的是
//      **它手里的键**；这两者只有在付与源自己也被写回时才不等。宿主骨的刚体是模式 2（物理演算 + ボーン
//      位置合わせ）：**旋转**由物理写回、位置留在骨链上，所以「动画说 3 度每帧、产物里的键是刚体给的那个
//      朝向」这件事只可能从付与量上现形。
//
//      球关节 + 静置锚体让物理真的把宿主骨的朝向**转起来**（初始水平、垂下来），而不是原地不动：
//      静止的物理姿态与「物理没跑」分不开。
//
//      为什么付与子一个键都没有：只要付与子自己带键，消费者合成它时那一项就有第二个来源，这条判据也就
//      不再只判付与源。
Fixture make_append_physics_host() {
    Fixture f;
    f.id = "append-physics-host";
    f.serves = "bake fidelity";
    //   形状：一根 mode-2 刚体宿主骨**同时**是两根付与子的付与親（移动付与 1.0 与 回転付与 0.6），而两根
    //   付与子自己的动作里**一个键都没有** ⇒ 付与量是它们身上唯一的输入。宿主骨的朝向由物理写回，所以
    //   「动画通道读到的」与「产物键里的」是两个数 —— 付与量算错只有这样才能现形。
    //   球关节（P2P）接一颗随根骨的静置锚体：宿主骨真的摆起来（初始水平、垂下来），而不是原地不动。
    //   第二根宿主骨（mode 1）带同样的两根付与子：模式 2 只写回**旋转**（位置留在骨链上），付与的平移那
    //   一支只有 mode-1 刚体才写回 —— 少了这一臂，付与源的平移那一半就没有载体。
    //   每根骨名都在 15 字节以内：VMD 的骨名字段就 15 字节宽，更长的名字根本无法被动作引用。
    io::PmxFile& m = f.pmx;
    m.model_name = "AppendPhysicsHost";
    m.model_name_en = f.id;
    m.setting.bone_index_size = 1;
    m.setting.rigidbody_index_size = 1;
    m.bones.push_back(make_bone("root", "root", -1, 0.0f, 0.0f, 0.0f));
    m.bones.push_back(make_bone("host", "host", 0, 0.0f, 3.0f, 0.0f));
    io::PmxBone move_child = make_bone("move_child", "move_child", 1, 0.8f, 3.0f, 0.0f);
    move_child.flags |= io::pmx_bone_flag::kAppendMove;
    move_child.append_parent_index = 1;
    move_child.append_weight = 1.0f;
    m.bones.push_back(move_child);
    io::PmxBone rotate_child = make_bone("rotate_child", "rotate_child", 1, -0.8f, 3.0f, 0.0f);
    rotate_child.flags |= io::pmx_bone_flag::kAppendRotate;
    rotate_child.append_parent_index = 1;
    rotate_child.append_weight = 0.6f;
    m.bones.push_back(rotate_child);
    // 第二根宿主骨：模式 1（物理演算）把**位置与旋转都**写回，所以「移动付与」那一支的源也真的会变。
    // 模式 2 写回的只有旋转（位置留在骨链上），只靠它就判不到付与的平移那一支。
    m.bones.push_back(make_bone("mode1_host", "mode1_host", 0, -2.0f, 3.0f, 0.0f));
    io::PmxBone mode1_move = make_bone("mode1_move", "mode1_move", 4, -1.2f, 3.0f, 0.0f);
    mode1_move.flags |= io::pmx_bone_flag::kAppendMove;
    mode1_move.append_parent_index = 4;
    mode1_move.append_weight = 1.0f;
    m.bones.push_back(mode1_move);
    io::PmxBone mode1_rotate = make_bone("mode1_rotate", "mode1_rotate", 4, -2.8f, 3.0f, 0.0f);
    mode1_rotate.flags |= io::pmx_bone_flag::kAppendRotate;
    mode1_rotate.append_parent_index = 4;
    mode1_rotate.append_weight = 0.6f;
    m.bones.push_back(mode1_rotate);
    make_tube(m, 1, 6, 0.2f);
    m.textures.push_back("tex/fixture.png");
    add_material(m, "material0", static_cast<std::int32_t>(m.indices.size()));
    add_test_vertex_morph(m);
    add_root_frame(m, true);
    // 静置锚体（模式 0 = 跟着骨走）：球心落在宿主骨的原点上，与宿主骨那根摆的球关节一起把它钉在支点上。
    io::PmxRigidBody anchor;
    anchor.name = "anchor";
    anchor.name_en = "anchor";
    anchor.bone_index = 0;
    anchor.group = 0;
    anchor.mask = 0xffff;
    anchor.shape = io::PmxShape::Sphere;
    anchor.size[0] = 0.05f;
    anchor.position[1] = 3.0f;
    anchor.mass = 0.0f;
    anchor.mode = io::PmxPhysicsMode::Static;
    m.rigid_bodies.push_back(anchor);
    io::PmxRigidBody swing;
    swing.name = "host_body";
    swing.name_en = "host_body";
    swing.bone_index = 1;
    swing.group = 1;
    swing.mask = 0xffff;
    swing.shape = io::PmxShape::Capsule;
    swing.size[0] = 0.05f;
    swing.size[1] = 0.5f;
    swing.position[0] = 0.5f;
    swing.position[1] = 3.0f;
    swing.rotation[2] = -1.5707963f;   // 胶囊轴转到 +X：摆臂水平
    swing.mass = 1.0f;
    swing.move_damping = 0.01f;
    swing.rotation_damping = 0.02f;
    swing.mode = io::PmxPhysicsMode::DynamicWithBonePosition;
    m.rigid_bodies.push_back(swing);
    io::PmxRigidBody faller;
    faller.name = "mode1_body";
    faller.name_en = "mode1_body";
    faller.bone_index = 4;
    faller.group = 2;
    faller.mask = 0xfffb;
    faller.shape = io::PmxShape::Sphere;
    faller.size[0] = 0.2f;
    faller.position[0] = -2.0f;
    faller.position[1] = 3.0f;
    faller.rotation[0] = 1.0471976f;   // 60 度：写回的旋转与动画给的朝向是两个数
    faller.mass = 1.0f;
    faller.move_damping = 0.5f;
    faller.rotation_damping = 0.5f;
    faller.friction = 0.5f;
    faller.mode = io::PmxPhysicsMode::Dynamic;
    m.rigid_bodies.push_back(faller);
    io::PmxJoint ball;
    ball.name = "pivot";
    ball.name_en = "pivot";
    ball.type = io::PmxJointType::Point2Point;
    ball.rigidbody_a = 0;
    ball.rigidbody_b = 1;
    ball.position[1] = 3.0f;
    for (int axis = 0; axis < 3; ++axis) {
        ball.translation_limit_min[axis] = 0.0f;   // P2P 不吃限位盒，全写 0 以免生成器报「非零但被忽略」
        ball.translation_limit_max[axis] = 0.0f;
        ball.rotation_limit_min[axis] = 0.0f;
        ball.rotation_limit_max[axis] = 0.0f;
    }
    m.joints.push_back(ball);
    f.vmd = make_host_motion(m.model_name, original_bone_name(m, "host"), 30, 0.05f, 3.0f);
    io::VmdFile plain = make_host_motion(m.model_name, original_bone_name(m, "mode1_host"), 30, 0.05f, 3.0f);
    f.vmd.bone_keys.insert(f.vmd.bone_keys.end(), plain.bone_keys.begin(), plain.bone_keys.end());
    return f;
}
}  // namespace fixtures
}  // namespace mmdm
