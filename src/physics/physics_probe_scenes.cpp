// 输出里**不放绝对路径**（只放模型名），这样同一份输入在不同 checkout 里跑出的 JSON 可以逐字节比对。
#include "physics/physics_driver.h"
#include "physics/physics_inputs.h"
#include "physics/physics_stepper_factory.h"
#include "physics/physics_text.h"

#include "core/flag_scope.h"
#include "core/instance_transform.h"
#include "core/switch.h"
#include "eval/skeleton_evaluator.h"
#include "io/json_writer.h"
#include "io/pmx_reader.h"
#include "io/vmd_reader.h"
#include "operators/registry.h"

#include <algorithm>
#include <cmath>
#include <filesystem>
#include <fstream>
#include <memory>
#include <string>
#include <vector>

#include "physics/physics_probe_internal.h"

namespace mmdm {

namespace {

BoneIndex add_bone(ModelInstance& model, const std::string& name, BoneIndex parent, const Vec3& origin) {
    Bone bone;
    bone.name = name;
    bone.name_en = name;
    bone.index = static_cast<BoneIndex>(model.skeleton.bones.size());
    bone.parent = parent;
    bone.origin = origin;
    model.skeleton.bones.push_back(bone);
    return bone.index;
}

RigidBody make_body(const std::string& name, BoneIndex bone, int group, unsigned mask, RigidBodyShape shape,
                    const Vec3& size, const Vec3& origin, const Vec3& orientation, float mass, float linear_damping,
                    float angular_damping, float friction, float restitution, RigidBodyMode mode) {
    RigidBody body;
    body.name = name;
    body.name_en = name;
    body.bone = bone;
    body.collision_group = group;
    body.collision_mask = static_cast<std::uint16_t>(mask);
    body.shape = shape;
    body.size = size;
    body.origin = origin;
    body.orientation = orientation;
    body.mass = mass;
    body.linear_damping = linear_damping;
    body.angular_damping = angular_damping;
    body.friction = friction;
    body.restitution = restitution;
    body.mode = mode;
    return body;
}

constexpr float kTilt30Deg = 0.5235987755982988f;

}  // namespace

void build_three_modes_scene(Scene& scene) {
    ModelInstance model;
    model.name = "three-modes";
    model.name_en = "three-modes";
    model.format = "synthetic";
    const BoneIndex root = add_bone(model, "root", -1, Vec3{0.0f, 0.0f, 0.0f});
    const BoneIndex ground_bone = add_bone(model, "ground", root, Vec3{0.0f, 0.0f, 0.0f});
    const BoneIndex mode0_bone = add_bone(model, "bone_mode0", root, Vec3{0.0f, 1.0f, 0.0f});
    const BoneIndex mode1_bone = add_bone(model, "bone_mode1", root, Vec3{0.8f, 1.0f, 0.0f});
    const BoneIndex mode2_bone = add_bone(model, "bone_mode2", root, Vec3{-0.8f, 1.0f, 0.0f});
    (void)ground_bone;
    model.rigid_bodies.push_back(make_body("ground", 1, 0, 0xFFFF, RigidBodyShape::Box,
                                           Vec3{5.0f, 0.1f, 5.0f}, Vec3{0.0f, -0.1f, 0.0f}, Vec3{0.0f, 0.0f, 0.0f}, 0.0f,
                                           0.0f, 0.0f, 0.5f, 0.0f, RigidBodyMode::FollowBone));
    model.rigid_bodies.push_back(make_body("mode0_box", mode0_bone, 1, 0xFFFF, RigidBodyShape::Box,
                                           Vec3{0.2f, 0.2f, 0.2f}, Vec3{0.0f, 1.0f, 0.0f}, Vec3{kTilt30Deg, 0.0f, 0.0f}, 0.0f,
                                           0.0f, 0.0f, 0.5f, 0.0f, RigidBodyMode::FollowBone));
    model.rigid_bodies.push_back(make_body("mode1_box", mode1_bone, 1, 0xFFFF, RigidBodyShape::Box,
                                           Vec3{0.2f, 0.2f, 0.2f}, Vec3{0.8f, 1.0f, 0.0f}, Vec3{kTilt30Deg, 0.0f, 0.0f}, 1.0f,
                                           0.05f, 0.05f, 0.5f, 0.0f, RigidBodyMode::Physics));
    model.rigid_bodies.push_back(make_body("mode2_box", mode2_bone, 1, 0xFFFF, RigidBodyShape::Box,
                                           Vec3{0.2f, 0.2f, 0.2f}, Vec3{-0.8f, 1.0f, 0.0f}, Vec3{kTilt30Deg, 0.0f, 0.0f},
                                           1.0f, 0.05f, 0.05f, 0.5f, 0.0f, RigidBodyMode::PhysicsAndBone));
    scene.models.push_back(std::move(model));
}

void build_clamp_scene(Scene& scene) {
    ModelInstance model;
    model.name = "damping-clamp";
    model.name_en = "damping-clamp";
    model.format = "synthetic";
    const BoneIndex root = add_bone(model, "root", -1, Vec3{0.0f, 0.0f, 0.0f});
    const BoneIndex ground_bone = add_bone(model, "ground", root, Vec3{0.0f, 0.0f, 0.0f});
    const BoneIndex tilted_frozen = add_bone(model, "tilt_clamped", root, Vec3{0.0f, 1.0f, 0.0f});
    const BoneIndex frozen_move = add_bone(model, "clamp_linear", root, Vec3{0.9f, 1.0f, 0.0f});
    const BoneIndex negative = add_bone(model, "clamp_negative", root, Vec3{-0.9f, 1.0f, 0.0f});
    const BoneIndex tilted_control = add_bone(model, "tilt_control", root, Vec3{1.9f, 1.0f, 0.0f});
    (void)ground_bone;
    model.rigid_bodies.push_back(make_body("ground", 1, 0, 0xFFFF, RigidBodyShape::Box,
                                           Vec3{5.0f, 0.1f, 5.0f}, Vec3{0.0f, -0.1f, 0.0f}, Vec3{0.0f, 0.0f, 0.0f}, 0.0f,
                                           0.0f, 0.0f, 0.5f, 0.0f, RigidBodyMode::FollowBone));
    model.rigid_bodies.push_back(make_body("tilt_clamped", tilted_frozen, 1, 0xFFFF, RigidBodyShape::Box,
                                           Vec3{0.2f, 0.2f, 0.2f}, Vec3{0.0f, 1.0f, 0.0f}, Vec3{kTilt30Deg, 0.0f, 0.0f}, 1.0f,
                                           0.05f, 2.0f, 0.5f, 0.0f, RigidBodyMode::Physics));
    model.rigid_bodies.push_back(make_body("clamp_linear", frozen_move, 1, 0xFFFF, RigidBodyShape::Sphere,
                                           Vec3{0.2f, 0.0f, 0.0f}, Vec3{0.9f, 1.0f, 0.0f}, Vec3{0.0f, 0.0f, 0.0f}, 1.0f,
                                           1.5f, 0.05f, 1.0f, 0.0f, RigidBodyMode::Physics));
    model.rigid_bodies.push_back(make_body("clamp_negative", negative, 1, 0xFFFF, RigidBodyShape::Sphere,
                                           Vec3{0.2f, 0.0f, 0.0f}, Vec3{-0.9f, 1.0f, 0.0f}, Vec3{0.0f, 0.0f, 0.0f}, 1.0f,
                                           -0.5f, -1.0f, 0.0f, 0.0f, RigidBodyMode::Physics));
    model.rigid_bodies.push_back(make_body("tilt_control", tilted_control, 1, 0xFFFF, RigidBodyShape::Box,
                                           Vec3{0.2f, 0.2f, 0.2f}, Vec3{1.9f, 1.0f, 0.0f}, Vec3{kTilt30Deg, 0.0f, 0.0f}, 1.0f,
                                           0.05f, 0.05f, 0.5f, 0.0f, RigidBodyMode::Physics));
    scene.models.push_back(std::move(model));
}

void build_extremes_scene(Scene& scene) {
    ModelInstance model;
    model.name = "extreme-values";
    model.name_en = "extreme-values";
    model.format = "synthetic";
    const BoneIndex root = add_bone(model, "root", -1, Vec3{0.0f, 0.0f, 0.0f});
    const BoneIndex ground_bone = add_bone(model, "ground", root, Vec3{0.0f, 0.0f, 0.0f});
    const BoneIndex no_friction = add_bone(model, "zero_friction_restitution", root, Vec3{0.0f, 1.0f, 0.0f});
    const BoneIndex high_damping = add_bone(model, "high_damping", root, Vec3{0.9f, 1.0f, 0.0f});
    const BoneIndex zero_mass = add_bone(model, "zero_mass_dynamic", root, Vec3{-0.9f, 1.0f, 0.0f});
    (void)ground_bone;
    model.rigid_bodies.push_back(make_body("ground", 1, 0, 0xFFFF, RigidBodyShape::Box,
                                           Vec3{5.0f, 0.1f, 5.0f}, Vec3{0.0f, -0.1f, 0.0f}, Vec3{0.0f, 0.0f, 0.0f}, 0.0f,
                                           0.0f, 0.0f, 0.5f, 0.0f, RigidBodyMode::FollowBone));
    model.rigid_bodies.push_back(make_body("zero_friction_restitution", no_friction, 1, 0xFFFF, RigidBodyShape::Sphere,
                                           Vec3{0.2f, 0.0f, 0.0f}, Vec3{0.0f, 1.0f, 0.0f}, Vec3{0.0f, 0.0f, 0.0f}, 1.0f,
                                           0.05f, 0.05f, 0.0f, 0.0f, RigidBodyMode::Physics));
    model.rigid_bodies.push_back(make_body("high_damping", high_damping, 1, 0xFFFF, RigidBodyShape::Sphere,
                                           Vec3{0.2f, 0.0f, 0.0f}, Vec3{0.9f, 1.0f, 0.0f}, Vec3{0.0f, 0.0f, 0.0f}, 1.0f,
                                           0.9999f, 0.99f, 0.5f, 0.0f, RigidBodyMode::Physics));
    model.rigid_bodies.push_back(make_body("zero_mass_dynamic", zero_mass, 1, 0xFFFF, RigidBodyShape::Sphere,
                                           Vec3{0.2f, 0.0f, 0.0f}, Vec3{-0.9f, 1.0f, 0.0f}, Vec3{0.0f, 0.0f, 0.0f}, 0.0f,
                                           0.05f, 0.05f, 0.5f, 0.0f, RigidBodyMode::Physics));
    scene.models.push_back(std::move(model));
}


// 静态可支撑的量级）。存在理由：chain-hang.pmx 的弹簧刚度 100 放在 X 轴、质量 0.5、重力 -98，
void build_chain_clean_scene(Scene& scene) {
    ModelInstance model;
    model.name = "chain-clean";
    model.name_en = "chain-clean";
    model.format = "synthetic";
    const BoneIndex root = add_bone(model, "root", -1, Vec3{0.0f, 0.0f, 0.0f});
    const BoneIndex anchor_bone = add_bone(model, "anchor", root, Vec3{0.0f, 2.0f, 0.0f});
    model.rigid_bodies.push_back(make_body("anchor", anchor_bone, 0, 0xFFFF, RigidBodyShape::Sphere,
                                           Vec3{0.05f, 0.0f, 0.0f}, Vec3{0.0f, 2.0f, 0.0f}, Vec3{0.0f, 0.0f, 0.0f}, 0.0f,
                                           0.0f, 0.0f, 0.0f, 0.0f, RigidBodyMode::FollowBone));
    for (int i = 0; i < 5; ++i) {
        const std::string name = "link" + std::to_string(i);
        const BoneIndex link_bone = add_bone(model, name, i == 0 ? anchor_bone : static_cast<BoneIndex>(1 + i),
                                            Vec3{0.0f, 1.8f - 0.3f * static_cast<float>(i), 0.0f});
        model.rigid_bodies.push_back(make_body(name, link_bone, 1, 0x0002, RigidBodyShape::Capsule,
                                               Vec3{0.03f, 0.15f, 0.0f}, Vec3{0.0f, 1.85f - 0.3f * static_cast<float>(i), 0.0f},
                                               Vec3{0.0f, 0.0f, 0.0f}, 0.1f, 0.05f, 0.05f, 0.2f, 0.0f,
                                               RigidBodyMode::Physics));
    }
    Joint anchor_joint;
    anchor_joint.name = "anchor_joint";
    anchor_joint.rigid_body_a = 0;
    anchor_joint.rigid_body_b = 1;
    anchor_joint.origin = Vec3{0.0f, 2.0f, 0.0f};
    anchor_joint.type = JointType::Spring6Dof;
    anchor_joint.type_byte = 0;
    model.joints.push_back(anchor_joint);
    for (int i = 0; i < 4; ++i) {
        Joint spring;
        spring.name = "spring" + std::to_string(i);
        spring.rigid_body_a = 1 + i;
        spring.rigid_body_b = 2 + i;
        spring.origin = Vec3{0.0f, 1.7f - 0.3f * static_cast<float>(i), 0.0f};
        spring.type = JointType::Spring6Dof;
        spring.type_byte = 0;
        spring.linear_stiffness = Vec3{0.0f, 20000.0f, 0.0f};
        spring.linear_lower_limit = Vec3{-0.05f, -0.05f, -0.05f};
        spring.linear_upper_limit = Vec3{0.05f, 0.05f, 0.05f};
        spring.angular_lower_limit = Vec3{-0.3f, -0.3f, -0.3f};
        spring.angular_upper_limit = Vec3{0.3f, 0.3f, 0.3f};
        spring.angular_stiffness = Vec3{100.0f, 100.0f, 100.0f};
        model.joints.push_back(spring);
    }
    scene.models.push_back(std::move(model));
}

// 存在理由：样机 single-joint-pendulum.pmx 的两个刚体都是动态的、也没有初速，所以它是「自由落体的刚体对」，
void build_pendulum_static_scene(Scene& scene) {
    ModelInstance model;
    model.name = "pendulum-static";
    model.name_en = "pendulum-static";
    model.format = "synthetic";
    const BoneIndex root = add_bone(model, "root", -1, Vec3{0.0f, 0.0f, 0.0f});
    const BoneIndex pivot_bone = add_bone(model, "pivot", root, Vec3{0.0f, 2.0f, 0.0f});
    const BoneIndex bob_bone = add_bone(model, "bob", root, Vec3{0.5f, 2.0f, 0.0f});
    model.rigid_bodies.push_back(make_body("pivot", pivot_bone, 1, 0x0002, RigidBodyShape::Sphere,
                                           Vec3{0.05f, 0.0f, 0.0f}, Vec3{0.0f, 2.0f, 0.0f}, Vec3{0.0f, 0.0f, 0.0f}, 0.0f,
                                           0.0f, 0.0f, 0.0f, 0.0f, RigidBodyMode::FollowBone));
    model.rigid_bodies.push_back(make_body("bob", bob_bone, 0, 0x0001, RigidBodyShape::Box,
                                           Vec3{0.1f, 0.1f, 0.1f}, Vec3{0.5f, 2.0f, 0.0f}, Vec3{0.0f, 0.0f, 0.0f}, 1.0f,
                                           0.02f, 0.02f, 0.5f, 0.0f, RigidBodyMode::Physics));
    Joint joint;
    joint.name = "pin";
    joint.rigid_body_a = 0;
    joint.rigid_body_b = 1;
    joint.origin = Vec3{0.0f, 2.0f, 0.0f};
    joint.type = JointType::P2P;
    joint.type_byte = 2;
    model.joints.push_back(joint);
    scene.models.push_back(std::move(model));
}


// 重叠（0.25 < 2*0.2），掩码让它们只与彼此碰撞（group 1 & mask 0x0002）。配合 --instances 1 就是「只有一半
// 模型」的对照：对照里球自由落体、x 不变；两个实例时球互相推开、x 明显分开。
void build_collision_demo_scene(Scene& scene) {
    for (int which = 0; which < 2; ++which) {
        ModelInstance model;
        model.name = std::string("collision-demo-") + (which == 0 ? "a" : "b");
        model.name_en = model.name;
        model.format = "synthetic";
        const BoneIndex root = add_bone(model, "root", -1, Vec3{0.0f, 0.0f, 0.0f});
        const float x = which == 0 ? 0.0f : 0.25f;
        const BoneIndex ball_bone = add_bone(model, "ball", root, Vec3{x, 1.0f, 0.0f});
        model.rigid_bodies.push_back(make_body("ball", ball_bone, 1, 0x0002, RigidBodyShape::Sphere,
                                               Vec3{0.2f, 0.0f, 0.0f}, Vec3{x, 1.0f, 0.0f}, Vec3{0.0f, 0.0f, 0.0f}, 1.0f,
                                               0.02f, 0.02f, 0.5f, 0.0f, RigidBodyMode::Physics));
        scene.models.push_back(std::move(model));
    }
}

}  // namespace mmdm
