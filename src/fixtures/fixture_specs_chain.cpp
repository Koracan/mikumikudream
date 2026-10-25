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
#include "mmd/names.h"

namespace mmdm {
namespace fixtures {

io::VmdFile pinned_start_motion(const std::string &model_name, const std::string &bone, std::uint32_t last_frame,
                                float angle_deg) {
    io::VmdFile vmd;
    vmd.version = 2;
    vmd.model_name = model_name;
    const float half = angle_deg * 3.14159265358979323846f / 360.0f;
    io::VmdBoneKey key = bone_key(bone, 0, 0.0f, 0.0f, 0.0f);
    for (int c = 0; c < 4; ++c)
        key.curve[c] = curve(20, 20, 107, 107);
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
    io::PmxFile &m = f.pmx;
    m.model_name = mmd::names::kSampleModelPinnedChain;
    m.model_name_en = f.id;
    m.setting.bone_index_size = 1;
    m.bones.push_back(make_bone(mmd::names::kMmdBoneAllParent, "root", -1, 0.0f, 0.0f, 0.0f));
    m.bones.push_back(make_bone(mmd::names::kSampleBoneAnchor, "anchor", 0, 0.0f, 3.0f, 0.0f));
    for (int i = 0; i < 4; ++i) {
        const std::string index = std::to_string(i);
        m.bones.push_back(make_bone(mmd::names::kSamplePinPrefix + index, "pin" + index, i == 0 ? 1 : 1 + i, 0.0f,
                                    2.5f - 0.5f * float(i), 0.5f + 0.5f * float(i)));
    }
    make_tube(m, 2, 4, 0.2f);
    m.textures.push_back("tex/fixture.png");
    add_material(m, mmd::names::kSampleMaterialZero, static_cast<std::int32_t>(m.indices.size()));
    add_test_vertex_morph(m);
    add_root_frame(m, true);
    io::PmxRigidBody anchor;
    anchor.name = mmd::names::kSampleBoneAnchor;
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
    anchor.mode = io::PmxPhysicsMode::Static;
    m.rigid_bodies.push_back(anchor);
    for (int i = 0; i < 4; ++i) {
        io::PmxRigidBody pin;
        pin.name = mmd::names::kSamplePinPrefix + std::to_string(i);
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
        pin.rotation[0] = -0.7853981f;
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
        joint.name = mmd::names::kSampleJointPrefix + std::to_string(i);
        joint.name_en = "joint" + std::to_string(i);
        joint.type = io::PmxJointType::Generic6DofSpring;
        joint.rigidbody_a = i;
        joint.rigidbody_b = i + 1;
        joint.position[1] = 2.5f - 0.5f * float(i);
        joint.position[2] = 0.5f + 0.5f * float(i);
        joint.rotation[0] = -0.7853981f;
        for (int axis = 0; axis < 3; ++axis) {
            joint.translation_limit_min[axis] = 0.0f;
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

Fixture make_chain_hang_under_bend(const std::string &id, io::PmxPhysicsMode link_mode) {
    Fixture f;
    f.id = id;
    f.serves = "76";
    io::PmxFile &m = f.pmx;
    m.model_name = mmd::names::kSampleModelHangingChain;
    m.model_name_en = "chain-hang-under-bend";
    m.setting.bone_index_size = 1;
    m.bones.push_back(make_bone(mmd::names::kMmdBoneAllParent, "root", -1, 0.0f, 0.0f, 0.0f));
    m.bones.push_back(make_bone(mmd::names::kSampleBoneParent, "parent", 0, 0.0f, 3.0f, 0.0f));
    for (int i = 0; i < 5; ++i) {
        const std::string index = std::to_string(i);
        m.bones.push_back(make_bone(mmd::names::kSampleLinkPrefix + index, "link" + index, i == 0 ? 1 : 1 + i, 0.0f,
                                    3.0f - 0.4f * float(i + 1), 0.0f));
    }
    make_tube(m, 2, 5, 0.2f);
    m.textures.push_back("tex/fixture.png");
    add_material(m, mmd::names::kSampleMaterialZero, static_cast<std::int32_t>(m.indices.size()));
    add_test_vertex_morph(m);
    add_root_frame(m, true);
    io::PmxRigidBody anchor;
    anchor.name = mmd::names::kSampleBoneAnchor;
    anchor.name_en = "anchor";
    anchor.bone_index = 1;
    anchor.group = 0;
    anchor.mask = 0xffff;
    anchor.shape = io::PmxShape::Sphere;
    anchor.size[0] = 0.05f;
    anchor.position[1] = 3.0f;
    anchor.mass = 0.0f;
    anchor.mode = io::PmxPhysicsMode::Static;
    m.rigid_bodies.push_back(anchor);
    for (int i = 0; i < 5; ++i) {
        io::PmxRigidBody link;
        link.name = mmd::names::kSampleLinkPrefix + std::to_string(i);
        link.name_en = "link" + std::to_string(i);
        link.bone_index = 2 + i;
        link.group = 1;
        link.mask = 0xfffd;
        link.shape = io::PmxShape::Capsule;
        link.size[0] = 0.03f;
        link.size[1] = 0.2f;
        link.position[1] = 3.0f - 0.4f * float(i + 1);
        link.mass = 0.1f;
        link.move_damping = 0.5f;
        link.rotation_damping = 0.5f;
        link.friction = 0.2f;
        link.restitution = 0.0f;
        link.mode = link_mode;
        m.rigid_bodies.push_back(link);
    }
    for (int i = 0; i < 5; ++i) {
        io::PmxJoint ball;
        ball.name = mmd::names::kSampleBallPrefix + std::to_string(i);
        ball.name_en = "ball" + std::to_string(i);
        ball.type = io::PmxJointType::Point2Point;
        ball.rigidbody_a = i;
        ball.rigidbody_b = i + 1;
        ball.position[1] = i == 0 ? 3.0f : 2.8f - 0.4f * float(i);
        for (int axis = 0; axis < 3; ++axis) {
            ball.translation_limit_min[axis] = 0.0f;
            ball.translation_limit_max[axis] = 0.0f;
            ball.rotation_limit_min[axis] = 0.0f;
            ball.rotation_limit_max[axis] = 0.0f;
        }
        m.joints.push_back(ball);
    }
    f.vmd = pinned_start_motion(m.model_name, original_bone_name(m, "parent"), 120, 90.0f);
    return f;
}

Fixture make_append_physics_host() {
    Fixture f;
    f.id = "append-physics-host";
    f.serves = "bake fidelity";
    io::PmxFile &m = f.pmx;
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
    swing.rotation[2] = -1.5707963f;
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
    faller.rotation[0] = 1.0471976f;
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
        ball.translation_limit_min[axis] = 0.0f;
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
}
}
