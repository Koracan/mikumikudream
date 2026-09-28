// physics_probe 算子（票 05，**自检用**，不是 plan §5 的公开算子名）。
//
// 为什么存在：票 04 的求值器（src/eval）还没并进本树，而票 05 的物理必须有可断言、可复现的驱动与输出。
// 这个算子用 physics_driver.h 的最小驱动逐帧跑物理（begin_frame → N×substep → end_frame），
// 把逐帧的刚体/骨骼姿态、越界参数的夹取警告、合法但极端的取值清单 dump 成 JSON，
// 供 tests/test_05_*.py 只经 CLI 断言（plan §7 的唯一缝）。
//
//   mmdm physics_probe --model assets/fixtures/chain-hang.pmx --frames 120 --output build/test-tmp/chain.json
//   mmdm physics_probe --synthetic three-modes --output ...
//   mmdm physics_probe --model a.pmx --model2 b.pmx --model2-offset -0.85,0,0   # 两份实例，一个世界
//
// 它依赖票 03 的读取路径（io/pmx_reader.h）把 PMX 读成场景模型；这不是运行时功能面，只是自检的输入方式。
// 输出里**不放绝对路径**（只放模型名），这样同一份输入在不同 checkout 里跑出的 JSON 可以逐字节比对。
#include "physics/physics_driver.h"
#include "physics/physics_stepper_impl.h"

#include "io/json_writer.h"
#include "io/pmx_reader.h"
#include "operators/registry.h"

#include <algorithm>
#include <cmath>
#include <filesystem>
#include <fstream>
#include <string>
#include <vector>

namespace mmdm {
namespace {

// ---- 参数 ----

const std::string* param(const Params& params, const char* key) {
    const auto it = params.find(key);
    return it == params.end() ? nullptr : &it->second;
}

std::string param_or(const Params& params, const char* key, const std::string& fallback) {
    const std::string* value = param(params, key);
    return value == nullptr ? fallback : *value;
}

bool parse_int(const std::string& text, int& out) {
    if (text.empty()) return false;
    char* end = nullptr;
    const long value = std::strtol(text.c_str(), &end, 10);
    if (end == nullptr || *end != '\0') return false;
    out = static_cast<int>(value);
    return true;
}

bool parse_bool(const std::string& text, bool& out) {
    if (text == "1" || text == "true" || text == "yes" || text == "on") {
        out = true;
        return true;
    }
    if (text == "0" || text == "false" || text == "no" || text == "off") {
        out = false;
        return true;
    }
    return false;
}

bool parse_vec3(const std::string& text, Vec3& out) {
    float values[3] = {0.0f, 0.0f, 0.0f};
    std::size_t begin = 0;
    for (int i = 0; i < 3; ++i) {
        const std::size_t comma = text.find(',', begin);
        const std::string token = i == 2 ? text.substr(begin) : text.substr(begin, comma - begin);
        if (i != 2 && comma == std::string::npos) return false;
        try {
            values[i] = std::stof(token);
        } catch (...) {
            return false;
        }
        begin = comma + 1;
    }
    out = Vec3{values[0], values[1], values[2]};
    return true;
}

// ---- JSON 片段 ----

std::string jbool(bool value) { return value ? "true" : "false"; }
std::string jint(long long value) { return json::integer(value); }
std::string jnum(double value) { return json::number(value); }
std::string jstr(const std::string& value) { return json::quote(value); }

std::string jvec3(const Vec3& v) {
    return "[" + jnum(v.x) + "," + jnum(v.y) + "," + jnum(v.z) + "]";
}
std::string jvec4(const Vec4& v) {
    return "[" + jnum(v.x) + "," + jnum(v.y) + "," + jnum(v.z) + "," + jnum(v.w) + "]";
}

class JsonList {
public:
    void add(const std::string& item) {
        if (!first_) body_ += ",";
        first_ = false;
        body_ += item;
    }
    std::string str() const { return "[" + body_ + "]"; }

private:
    std::string body_;
    bool first_ = true;
};

std::string jstr_list(const std::vector<std::string>& values) {
    JsonList list;
    for (const auto& value : values) list.add(jstr(value));
    return list.str();
}

// ---- 合成场景（不自检用不到：都是票 05 自己的极端情形，配合真样机一起验）----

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

// three-modes：三个同形状的方块（模式 0/1/2）+ 一个静态地面，检验三种模式的行为区分与写回语义。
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

// clamp：越界阻尼（> 1 与 < 0）+ 一个正常阻尼的对照组（角阻尼 1.0 会让它永远不滚）。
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
    // 角阻尼 2.0 → 夹到 1.0 → 角速度每步清零：倾斜的方块**永远转不平**（对照组会倒平）。
    model.rigid_bodies.push_back(make_body("tilt_clamped", tilted_frozen, 1, 0xFFFF, RigidBodyShape::Box,
                                           Vec3{0.2f, 0.2f, 0.2f}, Vec3{0.0f, 1.0f, 0.0f}, Vec3{kTilt30Deg, 0.0f, 0.0f}, 1.0f,
                                           0.05f, 2.0f, 0.5f, 0.0f, RigidBodyMode::Physics));
    // 线阻尼 1.5 → 夹到 1.0 → 线速度每步清零：它停在半空中不动。
    model.rigid_bodies.push_back(make_body("clamp_linear", frozen_move, 1, 0xFFFF, RigidBodyShape::Sphere,
                                           Vec3{0.2f, 0.0f, 0.0f}, Vec3{0.9f, 1.0f, 0.0f}, Vec3{0.0f, 0.0f, 0.0f}, 1.0f,
                                           1.5f, 0.05f, 1.0f, 0.0f, RigidBodyMode::Physics));
    // 负阻尼 → 夹到 0 → 完全无阻尼（角、线都没有）。
    model.rigid_bodies.push_back(make_body("clamp_negative", negative, 1, 0xFFFF, RigidBodyShape::Sphere,
                                           Vec3{0.2f, 0.0f, 0.0f}, Vec3{-0.9f, 1.0f, 0.0f}, Vec3{0.0f, 0.0f, 0.0f}, 1.0f,
                                           -0.5f, -1.0f, 0.0f, 0.0f, RigidBodyMode::Physics));
    model.rigid_bodies.push_back(make_body("tilt_control", tilted_control, 1, 0xFFFF, RigidBodyShape::Box,
                                           Vec3{0.2f, 0.2f, 0.2f}, Vec3{1.9f, 1.0f, 0.0f}, Vec3{kTilt30Deg, 0.0f, 0.0f}, 1.0f,
                                           0.05f, 0.05f, 0.5f, 0.0f, RigidBodyMode::Physics));
    scene.models.push_back(std::move(model));
}

// extremes：合法但极端的取值（friction=0 / restitution=0 / 阻尼 0.99..0.9999 / 动态刚体质量 0）。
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


// chain-clean：**物理上良态**的链式下垂（与样机 chain-hang 同构，但把弹簧放在竖直轴 Y 上、把质量与刚度调成
// 静态可支撑的量级）。存在理由：chain-hang.pmx 的弹簧刚度 100 放在 X 轴、质量 0.5、重力 -98，
// 竖直方向完全由 ±0.01 的平移限位承担，是「物理上不可静态支撑」的参数组合（实测见票 05 的 Comments）。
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
        // 竖直方向的弹簧（Y = 轴 1）；刚度 20000 足以静态支撑 4 节 0.1kg（4*0.1*98 = 39.2 N）。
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

// pendulum-static：**真的会摆**的单摆——静态支点刚体 + 一个偏离支点的动态刚体，P2P 关节挂在支点上。
// 存在理由：样机 single-joint-pendulum.pmx 的两个刚体都是动态的、也没有初速，所以它是「自由落体的刚体对」，
// 相对转动恒为 0，没有摆动可衰减（实测见票 05 的 Comments）。小角度周期 T = 2*pi*sqrt(m*g*d/I) ≈ 13.7 帧。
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


// collision-demo：**跨实例碰撞**的自检场景——同一个模型的**两个实例**装进同一个世界，两个球在初始姿态就互相
// 重叠（0.25 < 2*0.2），掩码让它们只与彼此碰撞（group 1 & mask 0x0002）。配合 --instances 1 就是「只有一半
// 模型」的对照：对照里球自由落体、x 不变；两个实例时球互相推开、x 明显分开。
// 为什么要合成：样机 collision-pair.pmx 的两块方块都被关节锁死在各自锚点上、而且相距 1.0（见票 05 的 Comments），
// 出厂位置永远碰不到。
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

// ---- 每帧采样 ----

struct FrameSample {
    FrameIndex frame = 0;
    std::vector<PhysicsBodySample> bodies;
    std::vector<PhysicsBonePose> bones;
};

struct InstanceInfo {
    std::string name;
    std::string source;          // 逻辑来源（文件名或 "synthetic:<name>"）：不放绝对路径，保证不同 checkout 可比
    std::size_t rigid_body_count = 0;
    std::size_t joint_count = 0;
};

std::string file_name_only(const std::string& path) {
    std::error_code code;
    const std::filesystem::path name = std::filesystem::path(path).filename();
    return name.empty() ? path : name.string();
}

void translate_instance(ModelInstance& instance, const Vec3& offset) {
    for (auto& bone : instance.skeleton.bones) {
        bone.origin = Vec3{bone.origin.x + offset.x, bone.origin.y + offset.y, bone.origin.z + offset.z};
    }
    for (auto& body : instance.rigid_bodies) {
        body.origin = Vec3{body.origin.x + offset.x, body.origin.y + offset.y, body.origin.z + offset.z};
    }
    for (auto& joint : instance.joints) {
        joint.origin = Vec3{joint.origin.x + offset.x, joint.origin.y + offset.y, joint.origin.z + offset.z};
    }
}

}  // namespace

Operator make_physics_probe_operator() {
    Operator op;
    op.name = "physics_probe";
    op.summary = "self-check: fixed-step physics probe (per-frame bodies/bones + clamp warnings + extreme values)";
    op.params = {
        {"synthetic", false, true,
         "self-check scene instead of a PMX file: three-modes | clamp | extremes | chain-clean | pendulum-static | "
         "collision-demo"},
        {"model", false, true, "PMX model path (instance 0)"},
        {"model2", false, true, "second PMX model path (instance 1, same physics world)"},
        {"model2_offset", false, true,
         "x,y,z translation applied to instance 1 before stepping (self-check knob: collision-pair.pmx and "
         "collision-pair.b.pmx sit 1.0 apart and both blocks are joint-locked, so they cannot touch as shipped)"},
        {"profile", false, true, "physics profile name or path (default: stable)"},
        {"substeps", false, true, "substeps per 30fps frame N; must be one of the profile's allowed values"},
        {"frames", false, true, "number of frames to simulate (default 90)"},
        {"start", false, true, "first frame index (default 0)"},
        {"sample_every", false, true, "sample the per-frame dump every K frames (default 1)"},
        {"bones", false, true, "include per-frame bone poses in the dump (1/0, default 1)"},
        {"instances", false, true,
         "synthetic scenes only: keep only the first K instances (K=1 is the 'half the model' control for "
         "collision-demo)"},
        {"output", false, true, "write the JSON result (per-frame bodies/bones + reports) to this path"},
    };
    op.execute = [](const Params& params) -> OperatorResult {
        std::vector<std::string> log;
        const auto fail = [&log](const std::string& message) {
            log.push_back(log_line(LogLevel::Fail, message));
            return OperatorResult{false, log};
        };

        // ---- profile ----
        const std::string profile_request = param_or(params, "profile", "stable");
        PhysicsProfileLoad loaded = resolve_physics_profile(profile_request);
        for (const auto& line : loaded.log) log.push_back(line);
        if (!loaded.ok()) {
            for (const auto& error : loaded.errors) log.push_back(log_line(LogLevel::Fail, error));
            return {false, log};
        }
        const PhysicsProfile& profile = loaded.profile;

        // ---- 子步数（必须落在 profile 允许的集合里）----
        int substeps = profile.substeps;
        if (const std::string* value = param(params, "substeps")) {
            if (!parse_int(*value, substeps)) {
                return fail("--substeps must be an integer, got: " + *value);
            }
            if (!profile.allows_substeps(substeps)) {
                return fail("--substeps " + std::to_string(substeps) + " is not allowed by the profile '" + profile.name +
                            "' (allowed " + profile.allowed_substeps_text() +
                            "): the substep count is the physical discretisation, so a value outside the profile would "
                            "make the result incomparable with anything recorded; edit the profile instead");
            }
        }

        int frames = 90;
        if (const std::string* value = param(params, "frames")) {
            if (!parse_int(*value, frames) || frames < 0) return fail("--frames must be a non-negative integer, got: " + *value);
        }
        int start = 0;
        if (const std::string* value = param(params, "start")) {
            if (!parse_int(*value, start)) return fail("--start must be an integer, got: " + *value);
        }
        int sample_every = 1;
        if (const std::string* value = param(params, "sample_every")) {
            if (!parse_int(*value, sample_every) || sample_every < 1) {
                return fail("--sample_every must be an integer >= 1, got: " + *value);
            }
        }
        bool include_bones = true;
        if (const std::string* value = param(params, "bones")) {
            if (!parse_bool(*value, include_bones)) return fail("--bones must be 1/0, got: " + *value);
        }
        int keep_instances = 0;   // 0 = 全留（只对合成场景有意义）
        if (const std::string* value = param(params, "instances")) {
            if (!parse_int(*value, keep_instances) || keep_instances < 1) {
                return fail("--instances must be an integer >= 1, got: " + *value);
            }
        }

        // ---- 场景 ----
        Scene scene;
        std::vector<InstanceInfo> instances;
        const std::string synthetic = param_or(params, "synthetic", "");
        if (!synthetic.empty()) {
            if (synthetic == "three-modes") {
                build_three_modes_scene(scene);
            } else if (synthetic == "clamp") {
                build_clamp_scene(scene);
            } else if (synthetic == "extremes") {
                build_extremes_scene(scene);
            } else if (synthetic == "chain-clean") {
                build_chain_clean_scene(scene);
            } else if (synthetic == "pendulum-static") {
                build_pendulum_static_scene(scene);
            } else if (synthetic == "collision-demo") {
                build_collision_demo_scene(scene);
            } else {
                return fail("unknown --synthetic scene '" + synthetic +
                            "' (three-modes | clamp | extremes | chain-clean | pendulum-static | collision-demo)");
            }
            if (keep_instances > 0 && static_cast<std::size_t>(keep_instances) < scene.models.size()) {
                // 「只有一半模型」的对照：保留前 K 个实例，其余从世界里去掉。
                scene.models.resize(static_cast<std::size_t>(keep_instances));
                log.push_back(log_line(LogLevel::Info, "--instances " + std::to_string(keep_instances) +
                                                           ": the synthetic scene keeps only the first " +
                                                           std::to_string(keep_instances) + " instance(s)"));
            }
            for (std::size_t i = 0; i < scene.models.size(); ++i) {
                instances.push_back(InstanceInfo{scene.models[i].name, "synthetic:" + synthetic,
                                                 scene.models[i].rigid_bodies.size(), scene.models[i].joints.size()});
            }
        } else {
            const std::string* model_path = param(params, "model");
            if (model_path == nullptr) return fail("physics_probe needs --model <pmx> or --synthetic <scene>");
            struct Source {
                std::string path;
            };
            std::vector<Source> sources{{*model_path}};
            if (const std::string* second = param(params, "model2")) sources.push_back(Source{*second});
            for (const auto& source : sources) {
                ModelInstance instance;
                std::string error;
                LoadStats stats;
                if (!load_model_file(source.path, instance, error, &stats)) {
                    return fail("cannot read model '" + source.path + "': " + error);
                }
                for (const auto& warning : instance.warnings) {
                    log.push_back(log_line(LogLevel::Warn, "model '" + instance.name + "' (reader): " + warning.message));
                }
                instances.push_back(InstanceInfo{instance.name, file_name_only(source.path),
                                                 instance.rigid_bodies.size(), instance.joints.size()});
                scene.models.push_back(std::move(instance));
            }
            if (const std::string* offset_text = param(params, "model2_offset")) {
                Vec3 offset;
                if (!parse_vec3(*offset_text, offset)) {
                    return fail("--model2_offset must be x,y,z, got: " + *offset_text);
                }
                if (scene.models.size() < 2) {
                    return fail("--model2_offset needs --model2");
                }
                translate_instance(scene.models[1], offset);
                log.push_back(log_line(LogLevel::Info,
                                       "instance 1 translated by (" + std::to_string(offset.x) + ", " +
                                           std::to_string(offset.y) + ", " + std::to_string(offset.z) +
                                           "): self-check knob to make two instances' rigid bodies touch"));
            }
            if (scene.models.empty()) return fail("no model loaded");
        }

        // ---- 跑物理 ----
        char header[512];
        std::snprintf(header, sizeof(header),
                      "profile=%s origin=%s named_profile=%s substeps N=%d dt=1/(%g*%d) frames=%d start=%d "
                      "steps_expected=%d gravity=(%g, %g, %g)",
                      profile.name.c_str(), profile.origin_name(), profile.is_named_file() ? "yes" : "no", substeps,
                      static_cast<double>(profile.frame_rate), substeps, frames, start, frames * substeps,
                      static_cast<double>(profile.gravity.x), static_cast<double>(profile.gravity.y),
                      static_cast<double>(profile.gravity.z));
        log.push_back(log_line(LogLevel::Info, header));
        std::snprintf(header, sizeof(header),
                      "solver: iterations=%d split_impulse=%d split_impulse_penetration_threshold=%g erp=%g erp2=%g",
                      profile.solver.iterations, profile.solver.split_impulse ? 1 : 0,
                      static_cast<double>(profile.solver.split_impulse_penetration_threshold),
                      static_cast<double>(profile.erp), static_cast<double>(profile.erp2));
        log.push_back(log_line(LogLevel::Info, header));
        std::snprintf(header, sizeof(header),
                      "sleeping: linear_threshold=%g angular_threshold_deg=%g disable_deactivation=%d | "
                      "additional_damping: enabled=%d factor=%g linear_threshold_sqr=%g angular_threshold_sqr=%g | "
                      "joints: disable_collisions_between_linked_bodies=%d",
                      static_cast<double>(profile.sleeping.linear_threshold),
                      static_cast<double>(profile.sleeping.angular_threshold_deg),
                      profile.sleeping.disable_deactivation ? 1 : 0, profile.additional_damping.enabled ? 1 : 0,
                      static_cast<double>(profile.additional_damping.factor),
                      static_cast<double>(profile.additional_damping.linear_threshold_sqr),
                      static_cast<double>(profile.additional_damping.angular_threshold_sqr),
                      profile.joints.disable_collisions_between_linked_bodies ? 1 : 0);
        log.push_back(log_line(LogLevel::Info, header));

        BulletPhysicsStepper stepper(profile);
        std::vector<FrameSample> samples;
        PhysicsContactStats contacts_peak;   // 全程出现过的最大接触数（跨实例碰撞的硬证据）
        long long frames_with_cross_contacts = 0;
        PhysicsDriverConfig config;
        config.frames = frames;
        config.start_frame = start;
        config.substeps = substeps;
        config.frame_rate = static_cast<double>(profile.frame_rate);
        config.on_frame_end = [&](FrameIndex frame, int, double) {
            const long long index = static_cast<long long>(frame) - static_cast<long long>(start);
            if (frames > 0 && index % sample_every != 0 && index != frames - 1) return;
            const PhysicsContactStats frame_contacts = stepper.contacts();
            contacts_peak.manifolds_same_model =
                std::max(contacts_peak.manifolds_same_model, frame_contacts.manifolds_same_model);
            contacts_peak.manifolds_cross_model =
                std::max(contacts_peak.manifolds_cross_model, frame_contacts.manifolds_cross_model);
            contacts_peak.contact_points_cross_model =
                std::max(contacts_peak.contact_points_cross_model, frame_contacts.contact_points_cross_model);
            if (frame_contacts.manifolds_cross_model > 0) ++frames_with_cross_contacts;
            FrameSample sample;
            sample.frame = frame;
            stepper.current_body_samples(sample.bodies);
            if (include_bones) sample.bones = stepper.report().bones;
            samples.push_back(std::move(sample));
        };
        const PhysicsDriverResult run = drive_physics(stepper, scene, config);
        if (run.steps != static_cast<long long>(frames) * substeps) {
            return fail("internal invariant broken: steps=" + std::to_string(run.steps) + " but frames*N=" +
                        std::to_string(static_cast<long long>(frames) * substeps));
        }
        const PhysicsRunReport& report = stepper.report();
        const PhysicsContactStats contacts = stepper.contacts();

        // 数值健全性：物理一旦发散（NaN/inf），必须在这里说出来而不是悄悄写进产物。
        std::string non_finite;
        for (const auto& sample : samples) {
            for (const auto& body : sample.bodies) {
                if (!std::isfinite(body.position.x) || !std::isfinite(body.position.y) ||
                    !std::isfinite(body.position.z)) {
                    non_finite = "body position";
                }
            }
        }
        if (!non_finite.empty()) {
            return fail("physics produced non-finite " + non_finite + " values: the run diverged (NaN/inf)");
        }

        // ---- 报告 ----
        std::vector<std::string> extreme_values;
        for (const auto& body : report.bodies) {
            for (const auto& item : body.extreme) {
                extreme_values.push_back("model " + std::to_string(body.model) + " '" + body.model_name +
                                         "' rigid body " + std::to_string(body.rigid_body_index) + " '" + body.name +
                                         "': " + item);
            }
        }
        log.push_back(log_line(LogLevel::Info,
                               "instances=" + std::to_string(scene.models.size()) + " bodies=" +
                                   std::to_string(report.bodies.size()) + " joints=" +
                                   std::to_string(report.joints.size()) + " frames=" + std::to_string(run.frames) +
                                   " substeps=" + std::to_string(run.substeps) + " steps=" +
                                   std::to_string(run.steps)));
        if (!extreme_values.empty()) {
            log.push_back(log_line(LogLevel::Info, "legal-but-extreme rigid body values (passed through unchanged): " +
                                                       std::to_string(extreme_values.size()) + " item(s)"));
            constexpr std::size_t kMaxPrintedExtreme = 40;
            for (std::size_t i = 0; i < extreme_values.size() && i < kMaxPrintedExtreme; ++i) {
                log.push_back(log_line(LogLevel::Info, "  extreme: " + extreme_values[i]));
            }
            if (extreme_values.size() > kMaxPrintedExtreme) {
                log.push_back(log_line(LogLevel::Info,
                                       "  extreme: ... " + std::to_string(extreme_values.size() - kMaxPrintedExtreme) +
                                           " more (all of them are in --output JSON)"));
            }
        }
        for (const auto& warning : report.warnings) log.push_back(warning);
        std::snprintf(header, sizeof(header),
                      "contacts (at the end of the run): same_model_manifolds=%d cross_model_manifolds=%d "
                      "cross_model_points=%d | peak over the run: cross_model_manifolds=%d cross_model_points=%d, "
                      "frames with cross-model contacts=%lld",
                      contacts.manifolds_same_model, contacts.manifolds_cross_model,
                      contacts.contact_points_cross_model, contacts_peak.manifolds_cross_model,
                      contacts_peak.contact_points_cross_model, frames_with_cross_contacts);
        log.push_back(log_line(LogLevel::Info, header));

        // 每个刚体一行：初始位置 → 最终位置 + 速度（链式下垂/单刚体下落/三模式这些断言的原料）
        if (!samples.empty()) {
            const FrameSample& first = samples.front();
            const FrameSample& last = samples.back();
            for (std::size_t i = 0; i < report.bodies.size(); ++i) {
                const PhysicsBodyReport& body = report.bodies[i];
                const Vec3 final_position = i < last.bodies.size() ? last.bodies[i].position : body.initial_position;
                const double speed = i < last.bodies.size()
                                         ? std::sqrt(static_cast<double>(last.bodies[i].linear_velocity.x) *
                                                         last.bodies[i].linear_velocity.x +
                                                     static_cast<double>(last.bodies[i].linear_velocity.y) *
                                                         last.bodies[i].linear_velocity.y +
                                                     static_cast<double>(last.bodies[i].linear_velocity.z) *
                                                         last.bodies[i].linear_velocity.z)
                                         : 0.0;
                std::snprintf(header, sizeof(header),
                              "body model=%zu '%s' #%d '%s' mode=%s p0=(%.6f, %.6f, %.6f) p1=(%.6f, %.6f, %.6f) |v1|=%.6f",
                              body.model, body.model_name.c_str(), body.rigid_body_index, body.name.c_str(),
                              body.mode.c_str(), static_cast<double>(body.initial_position.x),
                              static_cast<double>(body.initial_position.y),
                              static_cast<double>(body.initial_position.z), static_cast<double>(final_position.x),
                              static_cast<double>(final_position.y), static_cast<double>(final_position.z), speed);
                log.push_back(log_line(LogLevel::Info, header));
                (void)first;
            }
        }

        // ---- JSON 产物 ----
        if (const std::string* output = param(params, "output")) {
            std::string json = "{";
            json += "\"operator\":\"physics_probe\"";
            json += ",\"profile\":{\"name\":" + jstr(profile.name) + ",\"schema\":" + jstr(profile.schema) +
                    ",\"version\":" + jstr(profile.version) + ",\"origin\":" + jstr(profile.origin_name()) +
                    ",\"named_file\":" + jbool(profile.is_named_file()) +
                    ",\"frame_rate\":" + jnum(profile.frame_rate) +
                    ",\"substeps_default\":" + jint(profile.substeps);
            JsonList allowed;
            for (int value : profile.allowed_substeps) allowed.add(jint(value));
            json += ",\"substeps_allowed\":" + allowed.str();
            json += ",\"gravity\":" + jvec3(profile.gravity) + ",\"notes\":" + jstr(profile.notes) + "}";
            json += ",\"run\":{\"start_frame\":" + jint(start) + ",\"frames\":" + jint(frames) +
                    ",\"substeps\":" + jint(substeps) + ",\"steps\":" + jint(run.steps) +
                    ",\"step_seconds\":" + jnum(run.step_seconds) + ",\"dt_text\":\"1/(30*" +
                    std::to_string(substeps) + ")\"}";
            json += ",\"solver\":{\"iterations\":" + jint(profile.solver.iterations) +
                    ",\"split_impulse\":" + jbool(profile.solver.split_impulse) +
                    ",\"split_impulse_penetration_threshold\":" +
                    jnum(profile.solver.split_impulse_penetration_threshold) + ",\"erp\":" + jnum(profile.erp) +
                    ",\"erp2\":" + jnum(profile.erp2) + ",\"sleeping\":{\"linear_threshold\":" +
                    jnum(profile.sleeping.linear_threshold) + ",\"angular_threshold_deg\":" +
                    jnum(profile.sleeping.angular_threshold_deg) + ",\"disable_deactivation\":" +
                    jbool(profile.sleeping.disable_deactivation) + "},\"additional_damping\":{\"enabled\":" +
                    jbool(profile.additional_damping.enabled) + ",\"factor\":" +
                    jnum(profile.additional_damping.factor) + ",\"linear_threshold_sqr\":" +
                    jnum(profile.additional_damping.linear_threshold_sqr) + ",\"angular_threshold_sqr\":" +
                    jnum(profile.additional_damping.angular_threshold_sqr) + "},\"joints\":{\""
                    "disable_collisions_between_linked_bodies\":" +
                    jbool(profile.joints.disable_collisions_between_linked_bodies) + "}}";

            JsonList instance_list;
            for (std::size_t i = 0; i < instances.size(); ++i) {
                instance_list.add("{\"index\":" + jint(static_cast<long long>(i)) + ",\"name\":" +
                                  jstr(instances[i].name) + ",\"source\":" + jstr(instances[i].source) +
                                  ",\"rigid_body_count\":" + jint(static_cast<long long>(instances[i].rigid_body_count)) +
                                  ",\"joint_count\":" + jint(static_cast<long long>(instances[i].joint_count)) + "}");
            }
            json += ",\"instances\":" + instance_list.str();

            JsonList body_list;
            for (const auto& body : report.bodies) {
                JsonList extreme;
                for (const auto& item : body.extreme) extreme.add(jstr(item));
                body_list.add("{\"model\":" + jint(static_cast<long long>(body.model)) + ",\"model_name\":" +
                              jstr(body.model_name) + ",\"index\":" + jint(body.rigid_body_index) + ",\"name\":" +
                              jstr(body.name) + ",\"mode\":" + jstr(body.mode) + ",\"mode_byte\":" +
                              jint(body.mode_byte) + ",\"shape\":" + jstr(body.shape) + ",\"bone\":" +
                              jint(body.bone) + ",\"mass\":" + jnum(body.mass) + ",\"collision_group\":" +
                              jint(body.collision_group) + ",\"collision_mask\":" +
                              jint(static_cast<long long>(body.collision_mask)) + ",\"linear_damping_file\":" +
                              jnum(body.linear_damping_file) + ",\"linear_damping_effective\":" +
                              jnum(body.linear_damping_effective) + ",\"angular_damping_file\":" +
                              jnum(body.angular_damping_file) + ",\"angular_damping_effective\":" +
                              jnum(body.angular_damping_effective) + ",\"friction_file\":" +
                              jnum(body.friction_file) + ",\"friction_effective\":" +
                              jnum(body.friction_effective) + ",\"restitution_file\":" +
                              jnum(body.restitution_file) + ",\"restitution_effective\":" +
                              jnum(body.restitution_effective) + ",\"damping_clamped\":" +
                              jbool(body.damping_clamped) + ",\"initial_position\":" + jvec3(body.initial_position) +
                              ",\"initial_rotation\":" + jvec4(body.initial_rotation) + ",\"extreme\":" +
                              extreme.str() + "}");
            }
            json += ",\"rigid_bodies\":" + body_list.str();

            JsonList joint_list;
            for (const auto& joint : report.joints) {
                joint_list.add("{\"model\":" + jint(static_cast<long long>(joint.model)) + ",\"index\":" +
                               jint(joint.joint_index) + ",\"name\":" + jstr(joint.name) + ",\"type_byte\":" +
                               jint(joint.type_byte) + ",\"type\":" + jstr(joint.type) + ",\"mapping\":" +
                               jstr(joint.mapping) + ",\"approximate\":" + jbool(joint.approximate) +
                               ",\"note\":" + jstr(joint.note) + "}");
            }
            json += ",\"joints\":" + joint_list.str();
            json += ",\"extreme_values\":" + jstr_list(extreme_values);
            json += ",\"warnings\":" + jstr_list(report.warnings);
            json += ",\"contacts\":{\"same_model_manifolds\":" + jint(contacts.manifolds_same_model) +
                    ",\"cross_model_manifolds\":" + jint(contacts.manifolds_cross_model) +
                    ",\"cross_model_points\":" + jint(contacts.contact_points_cross_model) +
                    ",\"peak_cross_model_manifolds\":" + jint(contacts_peak.manifolds_cross_model) +
                    ",\"peak_cross_model_points\":" + jint(contacts_peak.contact_points_cross_model) +
                    ",\"frames_with_cross_model_contacts\":" + jint(frames_with_cross_contacts) + "}";

            JsonList frame_list;
            for (const auto& sample : samples) {
                JsonList bodies;
                for (const auto& body : sample.bodies) {
                    bodies.add("[" + jnum(body.position.x) + "," + jnum(body.position.y) + "," +
                               jnum(body.position.z) + "," + jnum(body.rotation.x) + "," + jnum(body.rotation.y) +
                               "," + jnum(body.rotation.z) + "," + jnum(body.rotation.w) + "," +
                               jnum(body.linear_velocity.x) + "," + jnum(body.linear_velocity.y) + "," +
                               jnum(body.linear_velocity.z) + "," + jnum(body.angular_velocity.x) + "," +
                               jnum(body.angular_velocity.y) + "," + jnum(body.angular_velocity.z) + "," +
                               jbool(body.body_active) + "]");
                }
                JsonList bones;
                for (const auto& bone : sample.bones) {
                    bones.add("[" + jnum(bone.position.x) + "," + jnum(bone.position.y) + "," +
                              jnum(bone.position.z) + "," + jnum(bone.rotation.x) + "," + jnum(bone.rotation.y) +
                              "," + jnum(bone.rotation.z) + "," + jnum(bone.rotation.w) + "," +
                              jbool(bone.physics_driven) + "]");
                }
                JsonList finite;
                (void)finite;
                frame_list.add("{\"frame\":" + jint(sample.frame) + ",\"bodies\":" + bodies.str() +
                               ",\"bones\":" + bones.str() + "}");
            }
            json += ",\"frames\":" + frame_list.str();
            json += "}";

            std::error_code code;
            const std::filesystem::path path(*output);
            if (!path.parent_path().empty()) {
                std::filesystem::create_directories(path.parent_path(), code);
            }
            std::ofstream file(path, std::ios::binary | std::ios::trunc);
            if (!file) return fail("cannot write --output " + *output);
            file << json;
            file.close();
            if (!file) return fail("failed while writing --output " + *output);
            log.push_back(log_line(LogLevel::Info, "wrote " + *output + " (" + std::to_string(json.size()) + " bytes)"));
        }

        log.push_back(log_line(LogLevel::Ok,
                               "physics_probe: profile=" + profile.name + " frames=" + std::to_string(run.frames) +
                                   " substeps=" + std::to_string(run.substeps) + " steps=" +
                                   std::to_string(run.steps) + " bodies=" + std::to_string(report.bodies.size()) +
                                   " joints=" + std::to_string(report.joints.size()) + " warnings=" +
                                   std::to_string(report.warnings.size())));
        return {true, log};
    };
    return op;
}

}  // namespace mmdm

namespace {
const bool k_physics_probe_registered = mmdm::add_operator(mmdm::make_physics_probe_operator());
}  // namespace
