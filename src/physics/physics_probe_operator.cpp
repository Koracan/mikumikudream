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

namespace mmdm {
namespace {

// 探针 --output 的**格式身份**：读的人不必靠字段猜版本，新旧两种读法也不必靠"有没有某个业务字段"来分辨。
//   * schema = "这是什么"（名字 + 主版本），version = "第几版"；两者必须**一起**出现 ——
//     只给一半等于没有身份（形状判据钉住这一点，见 tests/test_77_physics_invariants.py）。
//   * 旧产物两个都没有 ⇒ "缺 schema/version" 就是"旧格式"这一个确定的读法。
//   * 每一份 probe --output 都带它；探针没有第二种产物格式（--ground-truth 写的是 bake 的交换格式，
//     它的身份就是 bake 那一份 —— 它必须与 bake 逐字节相同，所以自己不带头）。
constexpr const char* kProbeOutputSchema = "mmdm.physics.probe/1";
constexpr int kProbeOutputVersion = 1;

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

// 与 bake_operator.cpp / dump_bones_operator.cpp 的 jmatrix 逐字同构：--ground-truth 是 bake 的交换
// 格式，两边必须用同一个打印器，否则「同一个世界」会变成「同一些数、两种写法」。
std::string jmatrix(const Mat4& m) {
    std::string out = "[";
    for (int i = 0; i < 16; i++) {
        if (i != 0) out += ",";
        out += json::number(m.m[i]);
    }
    out += "]";
    return out;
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

//   * 跑完之后逐位等于**建场景时的快照**：本进程内没有任何东西改写它；
//   * 快照逐位等于**重新读一遍同一个文件**的值：字面上的「等于文件里的值」（只对 PMX 来源的实例）。
struct RestOrigins {
    std::vector<Vec3> bone_origins;
    std::vector<Vec3> body_origins;
    std::vector<Vec3> joint_origins;
};

RestOrigins snapshot_rest_origins(const ModelInstance& model) {
    RestOrigins out;
    for (const Bone& bone : model.skeleton.bones) out.bone_origins.push_back(bone.origin);
    for (const RigidBody& body : model.rigid_bodies) out.body_origins.push_back(body.origin);
    for (const Joint& joint : model.joints) out.joint_origins.push_back(joint.origin);
    return out;
}

bool vec3_bits_equal(const Vec3& a, const Vec3& b) { return a.x == b.x && a.y == b.y && a.z == b.z; }

double vec3_distance(const Vec3& a, const Vec3& b) {
    const double dx = static_cast<double>(a.x) - static_cast<double>(b.x);
    const double dy = static_cast<double>(a.y) - static_cast<double>(b.y);
    const double dz = static_cast<double>(a.z) - static_cast<double>(b.z);
    return std::sqrt(dx * dx + dy * dy + dz * dz);
}

struct RestDiff {
    long long changed = 0;     // 逐位不同的 origin 个数（骨 / 刚体 / 关节合起来）
    double worst = 0.0;        // 最大距离（诊断用）
    std::vector<std::string> examples;
};

void diff_rest_list(const char* kind, std::size_t model_index, const std::vector<Vec3>& current,
                    const std::vector<Vec3>& reference, const std::vector<std::string>& names, RestDiff& out) {
    if (current.size() != reference.size()) {
        ++out.changed;
        out.examples.push_back("model " + std::to_string(model_index) + ": " + std::string(kind) + " count is " +
                               std::to_string(current.size()) + ", the reference has " +
                               std::to_string(reference.size()));
        return;
    }
    for (std::size_t i = 0; i < current.size(); ++i) {
        if (vec3_bits_equal(current[i], reference[i])) continue;
        ++out.changed;
        const double distance = vec3_distance(current[i], reference[i]);
        if (distance > out.worst) out.worst = distance;
        if (out.examples.size() < 6) {
            out.examples.push_back("model " + std::to_string(model_index) + " " + std::string(kind) + " #" +
                                   std::to_string(i) + (i < names.size() ? " '" + names[i] + "'" : std::string()) +
                                   ": origin (" + std::to_string(current[i].x) + ", " + std::to_string(current[i].y) +
                                   ", " + std::to_string(current[i].z) + ") != (" + std::to_string(reference[i].x) +
                                   ", " + std::to_string(reference[i].y) + ", " + std::to_string(reference[i].z) +
                                   ")");
        }
    }
}

RestDiff diff_rest_origins(const RestOrigins& current, const RestOrigins& reference, std::size_t model_index,
                           const ModelInstance& current_model) {
    RestDiff out;
    std::vector<std::string> bone_names, body_names, joint_names;
    for (const Bone& bone : current_model.skeleton.bones) bone_names.push_back(bone.name);
    for (const RigidBody& body : current_model.rigid_bodies) body_names.push_back(body.name.empty() ? body.name_en : body.name);
    for (const Joint& joint : current_model.joints) joint_names.push_back(joint.name.empty() ? joint.name_en : joint.name);
    diff_rest_list("bone", model_index, current.bone_origins, reference.bone_origins, bone_names, out);
    diff_rest_list("rigid body", model_index, current.body_origins, reference.body_origins, body_names, out);
    diff_rest_list("joint", model_index, current.joint_origins, reference.joint_origins, joint_names, out);
    return out;
}

// 刻意注入非法 substep context 的缝。
//
// 三条 substep 警戒（substep() 在 begin_frame() 之前 / 子步序号越界 / step_seconds 与 profile 的固定步长
// 不符）在生产路径上**不可达**：两个调用点都先 begin_frame、substep_index 恒在 [0, count) 内、
// step_seconds 恒由 profile 算出来。它们是**防御线**，不是生产路径会走到的分支 —— 所以给它们判据时
// 只能由这里刻意注入一次非法 context。
//
// 为什么写成装饰器而不是第二个循环：驱动器只有一条（drive_physics），而装饰器能用上基类的全部接口 ——
// 只有 report / steps / last_frame_advanced / contacts / current_body_samples 都在
// PhysicsStepper 上，这个类才写得出来（它不需要 Bullet，也不需要任何具体实现）。
class SubstepInjector final : public PhysicsStepper {
public:
    SubstepInjector(PhysicsStepper& inner, std::string mode, int substeps, double step_seconds)
        : inner_(inner), mode_(std::move(mode)), substeps_(substeps > 0 ? substeps : 1),
          step_seconds_(step_seconds) {}

    void set_substeps(int substeps) override {
        substeps_ = substeps > 0 ? substeps : 1;
        inner_.set_substeps(substeps);
    }

    // 第一次 begin_frame **之前**先交给步进器一个合法 context：那一支警戒（世界还没建就 substep）
    // 只在这里可观测。之后的 begin_frame 会看到帧号没有前进 ⇒ 照常重建世界（那条警告不是本缝要的）。
    void begin_frame(Scene& scene, FrameIndex frame) override {
        if (mode_ == "no-begin-frame" && !injected_) {
            injected_ = true;
            PhysicsStepContext context;
            context.frame = frame;
            context.substep_index = 0;
            context.substep_count = substeps_;
            context.step_seconds = step_seconds_;
            inner_.substep(scene, context);
        }
        inner_.begin_frame(scene, frame);
    }

    void substep(Scene& scene, const PhysicsStepContext& context) override {
        if (!injected_ && mode_ != "none") {
            injected_ = true;   // 只注入一次：第一个可见帧的第一个子步
            PhysicsStepContext illegal = context;
            if (mode_ == "bad-range") {
                illegal.substep_index = illegal.substep_count;        // [0, count) 之外
            } else if (mode_ == "bad-step-seconds") {
                illegal.step_seconds = context.step_seconds * 1.5;    // 与 1/(frame_rate*N) 不符
            } else if (mode_ == "zero-step-seconds") {
                illegal.step_seconds = 0.0;                            // 世界一步都不会走
            } else if (mode_ == "plus-one-ulp") {
                // 边界：比固定步长多最后一位，世界仍然必须恰好走一步（不许把这一步吃掉）。
                illegal.step_seconds = std::nextafter(context.step_seconds,
                                                     std::numeric_limits<double>::infinity());
            }
            inner_.substep(scene, illegal);
            return;
        }
        inner_.substep(scene, context);
    }

    void end_frame(Scene& scene, FrameIndex frame) override { inner_.end_frame(scene, frame); }
    void continue_substeps(Scene& scene, int count, double step_seconds) override {
        inner_.continue_substeps(scene, count, step_seconds);
    }

    // 公共结构其余几口原样转手：装饰器只负责注入，不负责改世界的形状。
    void build_world(Scene& scene, FrameIndex seed_frame) override { inner_.build_world(scene, seed_frame); }
    void request_rebuild(FrameIndex seed_frame, const PhysicsWorldRebuildNote& note) override {
        inner_.request_rebuild(seed_frame, note);
    }
    void reset_world() override { inner_.reset_world(); }
    void preroll(Scene& scene) override { inner_.preroll(scene); }
    PhysicsWorldReadings readings() const override { return inner_.readings(); }

    const PhysicsRunReport& report() const override { return inner_.report(); }
    long long steps() const override { return inner_.steps(); }
    bool last_frame_advanced() const override { return inner_.last_frame_advanced(); }
    PhysicsContactStats contacts() const override { return inner_.contacts(); }
    void current_body_samples(std::vector<PhysicsBodySample>& out) const override {
        inner_.current_body_samples(out);
    }

private:
    PhysicsStepper& inner_;
    std::string mode_;
    int substeps_ = 2;
    double step_seconds_ = 0.0;
    bool injected_ = false;
};

// 刻意在**同一个帧号**上换一处世界输入的缝。
//
// 为什么需要它：换 profile / 换子步 / 换重力 / 换实例摆位在生产入口集合里都不可达
//（换这些 = 重建整个会话），于是"重建看的是**世界输入**、不是帧号"这件事造不出会红的反证。
// 这条缝照 --inject_substep 的先例：只注入一次、只改一处、自己点名，默认路径一个字节不动。
//
// 形状：在第 k 帧先走一次正常的 begin_frame()（世界照常向前），然后在**不改帧号**的前提下换一处
// 输入，再对**同一个帧号**调一次 begin_frame()。结论读步进器报告里的 world_rewound（不读散文）：
//   * mode=none                            —— 两次调用之间一处都没换 ⇒ **不许**重建
//                                              （同帧号 + 同水印 + 世界一步都没走）；
//   * gravity / substeps / profile-identity —— 水印变了 ⇒ **必须**重建。
// 红臂落在 none 那一条上：把 begin_frame 的判据改回"只看帧号"（frame <= last_frame），
// "同一帧再来一次"就会被当成回溯 ⇒ none 那一跑也报 world_rewound，那条判据当场红。
//
// 注入是**持续的**：注入之后每一帧都按新输入算。为什么：步进器里 N 那一半会被每个 substep 的
// context 覆盖回入口的值，只注入一次的话水印每帧都会翻回去，变成"每帧重建"（那不是"换了一次输入"）。
class InputChangeInjector final : public PhysicsStepper {
public:
    InputChangeInjector(PhysicsStepper& inner, std::string mode, FrameIndex inject_frame,
                        const PhysicsProfile& profile, int substeps, const Scene& scene)
        : inner_(inner), mode_(std::move(mode)), inject_frame_(inject_frame), profile_(profile),
          substeps_(substeps > 0 ? substeps : 1) {
        before_digest_ = physics_world_digest(resolve_physics_inputs(profile_, substeps_), scene);
        if (mode_ == "gravity") {
            // 换一处：重力（单位与 profile 相同，MMD 那一档是 -98）。幅度 20 够大到轨迹必然分开。
            swap_.has_gravity = true;
            swap_.gravity = profile_.gravity;
            swap_.gravity.y += 20.0f;
            profile_.gravity = swap_.gravity;
        } else if (mode_ == "substeps") {
            // 换一处：N。+1 正是**绕过入口**的那种值 —— 入口只接受 profile 允许的集合，这里直接改。
            substeps_ += 1;
        } else if (mode_ == "profile-identity") {
            // 换一处：profile 身份（名字那一端）。这个名字入口查不到 —— 又一处"绕过入口"。
            swap_.has_profile_identity = true;
            swap_.profile_identity = profile_.name + "+injected";
            profile_.name = swap_.profile_identity;
        }
        after_digest_ = physics_world_digest(resolve_physics_inputs(profile_, substeps_), scene);
    }

    void set_substeps(int substeps) override {
        // 入口在建世界之前说一次 N。注入之后按**新** N 走（持续注入），所以这里不把它收回来。
        if (mode_ != "substeps") substeps_ = substeps > 0 ? substeps : 1;
        inner_.set_substeps(substeps);
    }

    void begin_frame(Scene& scene, FrameIndex frame) override {
        if (applied_) apply_once();          // 持续：注入之后每一帧都按新输入算（幂等）
        inner_.begin_frame(scene, frame);    // 第一次：入口那条路（此时还没有换输入）
        if (!applied_ && frame >= inject_frame_) {
            applied_ = true;
            apply_once();
            // 判定不住在步进器里（公共结构没有"要不要重建"这一条），所以**缝自己扮演调用方**：
            // 它换了世界输入，于是它显式请求重建 —— 这正是导出预览那条策略在做的事。水印没有变
            // （mode=none）时什么都不请求：同一帧号 + 同一水印 + 世界一步都没走 ⇒ 不重建。
            if (after_digest_ != before_digest_) {
                PhysicsWorldReadings before = inner_.readings();
                PhysicsWorldRebuildNote note;
                note.previous_frame = before.world_frame;
                note.previous_inputs_digest = before.built_inputs_digest;
                note.wanted_inputs_digest = after_digest_;
                inner_.request_rebuild(frame, note);
            }
            inner_.begin_frame(scene, frame);   // 第二次：**同一个帧号** —— 判据在这里生效
            rewound_ = inner_.report().world_rewound;
            observed_ = true;
        }
    }

    void substep(Scene& scene, const PhysicsStepContext& context) override { inner_.substep(scene, context); }

    void end_frame(Scene& scene, FrameIndex frame) override { inner_.end_frame(scene, frame); }
    void continue_substeps(Scene& scene, int count, double step_seconds) override {
        inner_.continue_substeps(scene, count, step_seconds);
    }

    // 公共结构其余几口原样转手：这条缝只注入"换一处输入"与"谁来请求重建"，不改世界的形状。
    void build_world(Scene& scene, FrameIndex seed_frame) override { inner_.build_world(scene, seed_frame); }
    void request_rebuild(FrameIndex seed_frame, const PhysicsWorldRebuildNote& note) override {
        inner_.request_rebuild(seed_frame, note);
    }
    void reset_world() override { inner_.reset_world(); }
    void preroll(Scene& scene) override { inner_.preroll(scene); }
    PhysicsWorldReadings readings() const override { return inner_.readings(); }

    const PhysicsRunReport& report() const override { return inner_.report(); }
    long long steps() const override { return inner_.steps(); }
    bool last_frame_advanced() const override { return inner_.last_frame_advanced(); }
    PhysicsContactStats contacts() const override { return inner_.contacts(); }
    void current_body_samples(std::vector<PhysicsBodySample>& out) const override {
        inner_.current_body_samples(out);
    }

    // 缝自己的读数（探针把它们打成一条**字段**行：读的人不许去匹配散文）。
    bool observed() const { return observed_; }
    bool rewound() const { return rewound_; }
    FrameIndex inject_frame() const { return inject_frame_; }
    std::uint64_t before_digest() const { return before_digest_; }
    std::uint64_t after_digest() const { return after_digest_; }

private:
    void apply_once() {
        if (mode_ == "substeps") {
            inner_.set_substeps(substeps_);
            return;
        }
        if (mode_ != "none") inner_.inject_world_inputs(swap_);
    }

    PhysicsStepper& inner_;
    std::string mode_;
    FrameIndex inject_frame_ = 0;
    PhysicsProfile profile_;              // 这一次世界真的用的那一份（注入改的就是它）
    int substeps_ = 1;                    // 这一次世界真的用的 N（注入之后是新值）
    PhysicsWorldInputSwap swap_;
    std::uint64_t before_digest_ = 0;
    std::uint64_t after_digest_ = 0;
    bool applied_ = false;
    bool observed_ = false;
    bool rewound_ = false;
};

}  // namespace

Operator make_physics_probe_operator() {
    Operator op;
    op.name = "physics_probe";
    op.summary = "self-check: step the physics world frame by frame and write what the bodies and the physics bones did";
    op.params = {
        {"synthetic", false, true,
         "use a built-in scene instead of a PMX file: three-modes | clamp | extremes | chain-clean | pendulum-static | collision-demo", "", ParamType::Text},
        {"model", false, true, "PMX model path (instance 0)", "", ParamType::Text},
        {"motion", false, true,
         "VMD motion for instance 0. With it the probe drives the **pose channel** exactly like bake/GUI do "
         "(SkeletonEvaluator publishes this frame's FK/IK pose, then the same begin_frame -> N x substep -> "
         "end_frame runs), so the pre-roll goes rest -> pose and the world is seeded at this frame's pose. "
         "Without it there is no pose channel and the world is seeded from the modeled rest pose (the synthetic "
         "self-check path). This is what makes 'probe and bake are the same world' judgeable at all", "", ParamType::Text},
        {"model2", false, true, "second PMX model path (instance 1, same physics world)", "", ParamType::Text},
        {"model2_offset", false, true,
         "x,y,z translation of instance 1; shorthand for --instance_transform 1:t=x,y,z. It moves the instance and does not change the model's rest data", "", ParamType::Numbers},
        {"instance_transform", false, true,
         "per-instance transform: <index>:t=x,y,z[;r=x,y,z,w][;s=x,y,z], entries separated by pipe. p_scene = R * p_model + T (rotate about the model's own origin, then translate). There is no scale: any s other than (1,1,1) is refused", "", ParamType::Text},
        {"corrupt_rest", false, true,
         "off (default) = run the checks as they are; on = after the scene is built, deliberately move the first bone, rigid body and joint origin of every instance by +1, so the rest-data-unchanged check has to fail", "", ParamType::Switch},
        {"inject_substep", false, true,
         "deliberately hand ONE illegal substep context to the stepper on the first visible frame: none | "
         "no-begin-frame | bad-range | bad-step-seconds | zero-step-seconds | plus-one-ulp (default none). The first "
         "four give the stepper's defensive warnings a red arm; the last two move the fixed step itself "
         "(zero-step-seconds = the world walks no step at all, plus-one-ulp = the boundary where it must still walk "
         "exactly one). No production entry point reaches any of them", "", ParamType::Text},
        {"inject_input_change", false, true,
         "deliberately change ONE world input between two begin_frame() calls on the SAME frame number: none | "
         "gravity | substeps | profile-identity (default none). none is the positive control (nothing is changed, so "
         "the world must NOT be rebuilt); the other three change exactly one input outside the entry point (which "
         "would refuse the injected substep count and the injected profile identity), so the world MUST be rebuilt "
         "even though the frame number does not go backwards. The conclusion is read from the stepper's "
         "world_rewound flag, never from prose, and --output gains no field. No production entry point reaches this "
         "seam: changing an input means rebuilding the session", "", ParamType::Text},
        {"inject_input_frame", false, true,
         "frame the --inject_input_change seam fires on (default: the second visible frame when the run has one, "
         "else the first). A frame outside [start, start+frames-1] is refused: an injection that cannot be reached "
         "must not look like a clean run", "", ParamType::Integer},
         {"continue_substeps", false, true,
          "after the driven frames, take k MORE substeps on the frame the world is already on (continue on the same "
          "frame: k substeps, no reset, no frame change). 0 = off (default). The readings after it (world frame, "
          "stepper steps, world_rewound) are what the criterion reads: a reset would re-run the pre-roll and report "
          "a rewind, and the world frame would move. No production entry point reaches this seam yet: the resident "
          "loop is the one that will call it", "", ParamType::Integer},
        {"corrupt_nan", false, true,
         "off (default) = run the checks as they are; on = after the scene is built, put a non-finite number into it "
         "(the first rigid body's rest origin of every instance -- the measured side of the joint-box check), so the "
         "joint-box check has to count NaN as out of range instead of reading it as 'inside the box'", "", ParamType::Switch},
        {"profile", false, true, "physics profile name or path (default: stable)", "", ParamType::Text},
        {"substeps", false, true, "substeps per 30fps frame; must be one that the profile allows", "", ParamType::Integer},
        {"frames", false, true, "number of frames to simulate (default 90)", "", ParamType::Integer},
        {"preroll", false, true,
         "override the profile's pre-roll lengths for this run: <blend_steps>,<hold_steps>, both counted in physics "
         "steps and both >= 0 (0,0 = off). The override does not change the profile's name, and the report records "
         "both the effective lengths and that they came from the command line", "", ParamType::Integers},
        {"start", false, true,
         "first frame (default 0): the world is seeded here (at the modeled rest pose when the pre-roll is on, at this frame's pose when it is off), and then this frame advances its substeps like every other visible frame, so it means start simulating here, not clip out a range", "", ParamType::Integer},
        {"sample_every", false, true, "sample the per-frame dump every K frames (default 1)", "", ParamType::Integer},
        {"bones", false, true, "on (default) = the per-frame dump carries the bone poses too; off = it carries the rigid bodies only", "", ParamType::Switch},
        {"instances", false, true,
         "built-in scenes only: keep only the first K instances", "", ParamType::Integer},
        {"output", false, true,
         "write the JSON result (per-frame bodies and bones, plus the reports) here. Every one of these documents "
         "carries the format identity (schema + version) next to \"operator\"", "", ParamType::Text},
        {"ground-truth", false, true,
         "also write the evaluated per-frame bone world matrices of instance 0 as JSONL, in exactly the format "
         "bake --ground-truth / dump_bones --format json write. It is the **same file** a bake of the same model, "
         "motion, profile and frame range writes: that is how 'probe and bake are the same world' is judged (byte "
         "for byte, line for line). It is a bake-format exchange file, so it carries bake's format identity and "
         "not the probe's", "", ParamType::Text},
        {"bones", false, true, "on (default) = the per-frame dump carries the bone poses too; off = it carries the rigid bodies only", "", ParamType::Switch},
    };
    // 声明本身也是"哪些 flag 在这个组合下没有效果"的**唯一**出处，不再有 CLI 前端那份 if/else。
    op.flag_scope_error = physics_probe_flag_scope_error;
    op.execute = [](const Params& params) -> OperatorResult {
        std::vector<std::string> log;
        const auto fail = [&log](const std::string& message) {
            log.push_back(log_line(LogLevel::Fail, message));
            return OperatorResult{false, log};
        };

        const std::string profile_request = param_or(params, "profile", "stable");
        PhysicsProfileLoad loaded = resolve_physics_profile(profile_request);
        for (const auto& line : loaded.log) log.push_back(line);
        if (!loaded.ok()) {
            for (const auto& error : loaded.errors) log.push_back(log_line(LogLevel::Fail, error));
            return {false, log};
        }
        PhysicsProfile profile = loaded.profile;
        std::string preroll_source = "profile";
        if (const std::string* value = param(params, "preroll")) {
            int blend_steps = 0;
            int hold_steps = 0;
            std::string preroll_error;
            if (!parse_preroll_override(*value, blend_steps, hold_steps, preroll_error)) {
                return fail(preroll_error);
            }
            profile.preroll.blend_steps = blend_steps;
            profile.preroll.hold_steps = hold_steps;
            preroll_source = "override";
        }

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

        // 这一次模拟的世界输入（dt 的唯一来源）：N 与 dt 都从这里拿，探针不再自己算 1/(frame_rate*N)。
        const ResolvedPhysicsInputs inputs = resolve_physics_inputs(profile, substeps);

        int frames = 90;
        if (const std::string* value = param(params, "frames")) {
            if (!parse_int(*value, frames) || frames < 0) return fail("--frames must be a non-negative integer, got: " + *value);
        }
        int start = 0;
        if (const std::string* value = param(params, "start")) {
            if (!parse_int(*value, start)) return fail("--start must be an integer, got: " + *value);
        }
        if (start < 0) return fail("--start must not be negative");
        int sample_every = 1;
        if (const std::string* value = param(params, "sample_every")) {
            if (!parse_int(*value, sample_every) || sample_every < 1) {
                return fail("--sample_every must be an integer >= 1, got: " + *value);
            }
        }
        //   --bones 是**开关**：值由那个类型读，走的是家族其余参数**同一个口子**（parse_switch_or_default）——
        //   "这一格没点名"（缺席 / 空串 / 保留字 None）走默认那一支（on）。这条规矩只有 core 那一处实现，
        //   所以这里不再自己写一句拒词：读不出来的文本够不着这里，形状那一关排在分路之前、问的是**同一个
        //   函数**（闸读的就是这个类型），它已经报了闸那一句、rc=2。
        Switch bones_value = Switch::On;
        if (const std::string* value = param(params, "bones")) {
            (void)parse_switch_or_default(*value, Switch::On, &bones_value);
        }
        const bool include_bones = bones_value == Switch::On;
        int keep_instances = 0;   // 0 = 全留（只对合成场景有意义）
        if (const std::string* value = param(params, "instances")) {
            if (!parse_int(*value, keep_instances) || keep_instances < 1) {
                return fail("--instances must be an integer >= 1, got: " + *value);
            }
        }
        //   这两条是**开关**：值由那个类型读；"这一格没点名"走默认值（假），与缺席 / 空串是同一条规矩。
        Switch corrupt_rest_value = Switch::Off;   // 反证开关：刻意改写静置数据，让「静置只读」这条检查变红
        if (const std::string* value = param(params, "corrupt_rest")) {
            if (!parse_switch_or_default(*value, Switch::Off, &corrupt_rest_value)) {
                return fail("--corrupt-rest must be 1/0, got: " + *value);
            }
        }
        const bool corrupt_rest = corrupt_rest_value == Switch::On;
        Switch corrupt_nan_value = Switch::Off;   // 反证开关（同类）：真的把 NaN 喂进这条链的量测那一侧，让非有限值闸门红一次
        if (const std::string* value = param(params, "corrupt_nan")) {
            if (!parse_switch_or_default(*value, Switch::Off, &corrupt_nan_value)) {
                return fail("--corrupt_nan must be 1/0, got: " + *value);
            }
        }
        const bool corrupt_nan = corrupt_nan_value == Switch::On;
        // 反证开关（同类）：给步进器那三条**入口不可达**的防御性警戒一条红臂。它不进 --output 的 JSON
        //（那会动字节墙里的合成场景产物），只改这一次运行的行为，并在 stdout 点名注入了什么、期望哪条警戒。
        const std::string inject_substep = param_or(params, "inject_substep", "none");
        if (inject_substep != "none" && inject_substep != "no-begin-frame" &&
            inject_substep != "bad-range" && inject_substep != "bad-step-seconds" &&
            inject_substep != "zero-step-seconds" && inject_substep != "plus-one-ulp") {
            return fail("--inject_substep '" + inject_substep +
                        "' is not one of: none | no-begin-frame | bad-range | bad-step-seconds | zero-step-seconds | "
                        "plus-one-ulp (a misspelling must not be silently ignored)");
        }
        // 反证开关（同类）：在**同一个帧号**上换一处世界输入，让"重建看的是世界输入、不是帧号"这条
        // 有一半真的会红的判据（另一半是 none：同帧号 + 同输入不许重建）。
        const std::string* inject_input_value = param(params, "inject_input_change");
        const std::string inject_input = param_or(params, "inject_input_change", "none");
        if (inject_input != "none" && inject_input != "gravity" && inject_input != "substeps" &&
            inject_input != "profile-identity") {
            return fail("--inject_input_change '" + inject_input +
                        "' is not one of: none | gravity | substeps | profile-identity (a misspelling must not be "
                        "silently ignored)");
        }
        if (inject_input_value != nullptr && inject_substep != "none") {
            // 两条缝都改"这一次运行意味着什么"，叠起来读不出是哪一条把世界变红的，所以不叠。
            return fail("--inject_substep " + inject_substep +
                        " and --inject_input_change " + inject_input +
                        " were both given: both wrap the stepper and both change what the run means, so there is no "
                        "defensible winner between them (a stack would make the red arm unattributable) -- give one "
                        "of them");
        }
        if (param(params, "inject_input_frame") != nullptr && inject_input_value == nullptr) {
            // 一个开关点了名却没有人用：它必须说出来，不许看起来像一次干净跑。
            return fail("--inject_input_frame needs --inject_input_change: on its own it names the frame of a seam "
                        "that is not there");
        }
        // 「在同一帧上继续走」那一条缝（--continue_substeps k）：可见帧跑完之后再走 k 个子步。
        int continue_substeps = 0;
        if (const std::string* value = param(params, "continue_substeps")) {
            if (!parse_int(*value, continue_substeps) || continue_substeps < 0 || continue_substeps > 1024) {
                return fail("--continue_substeps must be an integer in [0, 1024], got '" + *value + "'");
            }
        }
        int inject_input_frame = -1;   // -1 = 没给（用下面那个默认帧）；给了就必须是个真的帧号
        if (param(params, "inject_input_frame") != nullptr) {
            if (!parse_int(*param(params, "inject_input_frame"), inject_input_frame)) {
                return fail("--inject_input_frame must be an integer, got: " + *param(params, "inject_input_frame"));
            }
            if (inject_input_frame < 0) {
                return fail("--inject_input_frame must not be negative, got: " + *param(params, "inject_input_frame") +
                            " (the default is used only when the flag is not given at all: a negative frame must "
                            "not silently become the default)");
            }
        }

        Scene scene;
        std::vector<InstanceInfo> instances;
        std::vector<std::string> rest_source_paths;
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
            for (const auto& source : sources) rest_source_paths.push_back(source.path);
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
                if (param(params, "instance_transform") != nullptr) {
                    return fail("--model2_offset and --instance_transform were both given: both set instance 1's "
                                "transform and there is no defensible winner between them, so this is refused "
                                "instead of silently picking one (--model2_offset is exactly the shorthand "
                                "--instance_transform \"1:t=<x>,<y>,<z>\")");
                }
                scene.models[1].transform.translation = offset;
            }
            if (scene.models.empty()) return fail("no model loaded");
        }

        if (const std::string* spec = param(params, "instance_transform")) {
            std::vector<InstanceTransform> transforms;
            for (const ModelInstance& model : scene.models) transforms.push_back(model.transform);
            const std::string problem = instance_transform_parse(*spec, scene.models.size(), transforms);
            if (!problem.empty()) return fail(problem);
            for (std::size_t i = 0; i < scene.models.size(); ++i) scene.models[i].transform = transforms[i];
        }
        // 姿态通道（判据 A 的那一半）：给了动作，探针就与 bake/GUI 走**同一条**世界循环 —— 求值器在
        // begin_frame 之前把本帧的 FK/IK 姿态发布到 scene.models[0].pose，世界种子（预滚的目标姿态）就是
        // 从这里抓的，于是预滚也是 rest → pose。没有动作 = 没有通道 = 世界从建模静置态种下去。
        std::string motion_path;
        if (const std::string* value = param(params, "motion")) motion_path = *value;
        if (!motion_path.empty()) {
            if (scene.models.empty()) {
                return fail("--motion needs a model: there is no instance 0 to sample the motion onto");
            }
            Motion camera_motion;
            MotionLoadStats motion_stats;
            std::string motion_error;
            if (!load_motion_file(motion_path, scene.models[0], camera_motion, motion_error, &motion_stats)) {
                return fail("cannot read motion '" + motion_path + "': " + motion_error);
            }
            for (const SceneWarning& warning : scene.models[0].warnings) {
                if (warning.code.compare(0, 4, "vmd.") == 0) {
                    log.push_back(log_line(LogLevel::Warn, "motion '" + motion_path + "' (reader): " + warning.message));
                }
            }
            log.push_back(log_line(LogLevel::Info,
                                   "motion '" + motion_path + "': sampled onto instance 0 (bone keys " +
                                       std::to_string(scene.models[0].motion.bone_keyframe_count()) +
                                       ", morph keys " + std::to_string(scene.models[0].motion.morph_keyframe_count()) +
                                       "), max frame " +
                                       std::to_string(static_cast<long long>(scene.models[0].motion.max_frame)) +
                                       "; the pose channel is now published every frame, so the pre-roll target is "
                                       "this frame's pose (rest -> pose, the same seed as bake)"));
        }
        // 时间轴与 bake 同一套：求值器不读它，但场景要给出与 bake 一致的说法（帧号就是整数帧）。
        scene.timeline.start = static_cast<FrameIndex>(start);
        scene.timeline.end = static_cast<FrameIndex>(static_cast<long long>(start) + static_cast<long long>(frames) - 1);
        scene.timeline.fps = kTimelineFPS;
        for (std::size_t i = 0; i < scene.models.size(); ++i) {
            log.push_back(log_line(LogLevel::Info, "instance " + std::to_string(i) + " '" + scene.models[i].name +
                                                       "' transform: " +
                                                       instance_transform_text(scene.models[i].transform)));
        }

        std::vector<RestOrigins> rest_before;
        for (const ModelInstance& model : scene.models) rest_before.push_back(snapshot_rest_origins(model));
        if (corrupt_rest) {
            // 「静置只读」那条检查必须因此变红 —— 顺带证明它抓得住旧 translate_instance() 那一类改写。
            for (ModelInstance& model : scene.models) {
                if (!model.skeleton.bones.empty()) model.skeleton.bones[0].origin.x += 1.0f;
                if (!model.rigid_bodies.empty()) model.rigid_bodies[0].origin.x += 1.0f;
                if (!model.joints.empty()) model.joints[0].origin.x += 1.0f;
            }
            log.push_back(log_line(LogLevel::Warn,
                                   "--corrupt-rest 1: the rest origins (first bone/rigid body/joint of every "
                                   "instance) were deliberately bumped by +1 outside the production path, so the "
                                   "'rest data unchanged' check MUST fail below (this is the counter-proof that the "
                                   "check is not vacuous)"));
        }
        if (corrupt_nan) {
            // 把 NaN 真的喂进这条链的量测那一侧：刚体的世界位姿是 feasibility 的输入，而它的静置原点
            // 在建模时就被用掉。盒子的那一端（关节限位）与回写那一端都**不动** —— 只喂一处，红臂才
            // 说得清是「哪一样」把它变红的。
            const float nan = std::numeric_limits<float>::quiet_NaN();
            for (ModelInstance& instance : scene.models) {
                // 量测那一侧（刚体的世界位姿是 feasibility 的输入）：一个 NaN 必须被计成越界。
                if (!instance.rigid_bodies.empty()) instance.rigid_bodies[0].origin.x = nan;
            }
            log.push_back(log_line(
                LogLevel::Warn,
                "--corrupt_nan 1: a NaN was put into the first rigid body's rest origin of every instance (the "
                "measured side of the joint-box check), so the check has to count it as OUT OF RANGE instead of "
                "reading it as 'inside the box'. This is a deliberate injection outside the production path"));
        }

        std::string header;
        header = format_text(
                      "profile=%s origin=%s named_profile=%s substeps N=%d dt=1/(%g*%d) frames=%d start=%d "
                      "steps_expected=%d (frames x N: every visible frame advances N substeps) "
                      "gravity=(%g, %g, %g)",
                      profile.name.c_str(), profile.origin_name(), profile.is_named_file() ? "yes" : "no",
                      inputs.substeps, inputs.frame_rate, inputs.substeps, frames, start,
                      frames * inputs.substeps,
                      static_cast<double>(profile.gravity.x), static_cast<double>(profile.gravity.y),
                      static_cast<double>(profile.gravity.z));
        log.push_back(log_line(LogLevel::Info, header));
        header = format_text(
                      "solver: iterations=%d split_impulse=%d split_impulse_penetration_threshold=%g erp=%g erp2=%g",
                      profile.solver.iterations, profile.solver.split_impulse ? 1 : 0,
                      static_cast<double>(profile.solver.split_impulse_penetration_threshold),
                      static_cast<double>(profile.erp), static_cast<double>(profile.erp2));
        log.push_back(log_line(LogLevel::Info, header));
        header = format_text(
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
        // 预滚两段与其余参数并列读出：它们与子步/重力一样是**这一次模拟的有效输入**，不给出来就没法解释结果。
        header = format_text(
                      "preroll: blend_steps=%d hold_steps=%d (both counted in physics steps; 0 + 0 switches the "
                      "pre-roll off) | source=%s",
                      profile.preroll.blend_steps, profile.preroll.hold_steps, preroll_source.c_str());
        log.push_back(log_line(LogLevel::Info, header));

        // 唯一入口拿到的是基类指针：探针与消费方用同一份接口（报告 / 步数 / 接触 / 刚体采样）。
        std::unique_ptr<PhysicsStepper> stepper_owned = make_bullet_physics_stepper(profile);
        PhysicsStepper& stepper = *stepper_owned;
        std::unique_ptr<SubstepInjector> injector;
        PhysicsStepper* driven = &stepper;
        if (inject_substep != "none") {
            const char* expectation =
                inject_substep == "no-begin-frame"
                    ? "substep() before the first begin_frame() -> the 'substep() was called before begin_frame()' "
                      "warning"
                    : (inject_substep == "bad-range"
                           ? "substep_index == substep_count on the first substep -> the 'invalid substep range' "
                             "warning"
                           : "step_seconds 1.5x the profile's fixed step on the first substep -> the 'the evaluator "
                             "asked for step_seconds' warning");
            injector = std::make_unique<SubstepInjector>(stepper, inject_substep, inputs.substeps,
                                                         inputs.step_seconds);
            driven = injector.get();
            log.push_back(log_line(LogLevel::Warn,
                                   "--inject_substep " + inject_substep +
                                       ": one deliberately illegal substep context is handed to the stepper on the "
                                       "first visible frame, expect " + expectation +
                                       ". This seam exists only to give the stepper's defensive warnings a red arm: "
                                       "no production entry point reaches them, and --output gains no field."));
        }
        // 第二条缝：在**同一个帧号**上换一处世界输入。它必须建在场景建好之后 ——
        // 水印里那一半是"参与实例的身份"，场景没建完就没有身份可言。
        std::unique_ptr<InputChangeInjector> input_injector;
        if (inject_input_value != nullptr) {
            if (frames < 1) {
                return fail("--inject_input_change needs at least one visible frame (--frames >= 1): the seam fires "
                            "on a frame that is actually driven");
            }
            const long long first_frame = start;
            const long long last_frame = static_cast<long long>(start) + frames - 1;
            // 默认落在**第二个**可见帧上（有第二个的话）：那时世界已经真的跑过一帧，所以
            // "帧号没有倒回去、世界却被重建"这件事一眼可辨；只有一个可见帧时落在第一个上。
            const long long default_frame = frames > 1 ? first_frame + 1 : first_frame;
            const long long seam_frame = inject_input_frame >= 0 ? inject_input_frame : default_frame;
            if (seam_frame < first_frame || seam_frame > last_frame) {
                return fail(format_text("--inject_input_frame %lld is outside the driven range [%lld, %lld]: an "
                                        "injection that cannot be reached must not look like a clean run (write the "
                                        "wrong frame and this seam would silently do nothing)",
                                        seam_frame, first_frame, last_frame));
            }
            input_injector = std::make_unique<InputChangeInjector>(
                stepper, inject_input, static_cast<FrameIndex>(seam_frame), profile, inputs.substeps, scene);
            driven = input_injector.get();
            log.push_back(log_line(
                LogLevel::Warn,
                "--inject_input_change " + inject_input + ": at frame " + std::to_string(seam_frame) +
                    " begin_frame() is called a second time on the SAME frame number, " +
                    (inject_input == "none"
                         ? std::string("with the world inputs left alone (that is the positive control: the world "
                                       "must NOT be rebuilt)")
                         : ("after deliberately swapping ONE world input (" + inject_input +
                            ") outside the entry point, so the world MUST be rebuilt even though the frame number "
                            "does not go backwards")) +
                    ". This is a deliberate injection and is NOT on any production path (changing an input means "
                    "rebuilding the session), it exists only to give the 'the world is rebuilt because its inputs "
                    "changed, not because the frame number went backwards' rule a red arm, and --output gains no "
                    "field."));
        }
        std::vector<FrameSample> samples;
        PhysicsContactStats contacts_peak;   // 全程出现过的最大接触数（跨实例碰撞的硬证据）
        long long frames_with_cross_contacts = 0;
        // 唯一那条世界循环里的**姿态通道**那一半：求值器就是 bake / GUI 用的那一个。探针总是把它交给
        // 驱动器（physics_driver.h 的 drive_frame），于是「世界怎么被种下去」在 bake 与 probe 上是同一段
        // 代码：没有动作时它发布的也是静置姿态，有动作时是本帧的姿态 —— 预滚在两边都是 rest -> pose。
        SkeletonEvaluator evaluator(driven, inputs.substeps, profile.name, inputs.step_seconds);
        evaluator.set_start_frame(static_cast<FrameIndex>(start));
        // --ground-truth：逐帧骨世界矩阵，与 bake --ground-truth 是**同一个交换格式**（拿它逐字节对比，
        // 「probe 与 bake 是同一个世界」就不是靠散文论证的）。只写实例 0，与 bake 一样。
        const std::string* ground_truth_param = param(params, "ground-truth");
        const std::string ground_truth_path = ground_truth_param == nullptr ? std::string() : *ground_truth_param;
        std::vector<std::vector<Mat4>> ground_truth_worlds;
        if (!ground_truth_path.empty()) {
            if (scene.models.empty() || frames < 1) {
                return fail("--ground-truth needs at least one instance and at least one frame (--frames >= 1)");
            }
            ground_truth_worlds.resize(static_cast<std::size_t>(frames));
        }
        PhysicsDriverConfig config;
        config.frames = frames;
        config.start_frame = start;
        config.inputs = inputs;
        config.drive_frame = [&evaluator](Scene& target, FrameIndex frame) { evaluator.evaluate(target, frame); };
        config.on_frame_end = [&](FrameIndex frame, int, double) {
            const long long index = static_cast<long long>(frame) - static_cast<long long>(start);
            if (!ground_truth_worlds.empty() && index >= 0 &&
                index < static_cast<long long>(ground_truth_worlds.size()) && !evaluator.results().empty()) {
                const std::vector<BonePose>& bones = evaluator.results().front().bones;
                std::vector<Mat4>& row = ground_truth_worlds[static_cast<std::size_t>(index)];
                row.resize(bones.size());
                for (std::size_t b = 0; b < bones.size(); ++b) row[b] = bones[b].world;
            }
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
        PhysicsWorldReadings continue_readings;
        long long continue_delta = -1;
        const PhysicsDriverResult run = drive_physics(*driven, scene, config);
        // 每一个可见帧都推进 N 个子步：跑过的步数必须正好等于 frames*N，没有"跳过"这一栏。
        if (run.steps != static_cast<long long>(frames) * substeps) {
            return fail("internal invariant broken: steps=" + std::to_string(run.steps) + " but frames*N=" +
                        std::to_string(static_cast<long long>(frames) * substeps));
        }
        if (input_injector && !input_injector->observed()) {
            return fail("internal invariant broken: the --inject_input_change seam never fired although its frame "
                        "was inside the driven range");
        }
        // 缝自己的读数：结论读的是步进器报告里的**标志**（world_rewound），不是那句散文。
        // 两个水印也在这里：同输入那一跑必须前后相同（否则"同帧同输入不重建"是空转），
        // 换了输入那一跑必须前后不同（否则缝没接上水印）。
        if (input_injector) {
            log.push_back(log_line(
                LogLevel::Info,
                format_text("input-change seam: mode=%s frame=%d world_digest_before=0x%016llx "
                            "world_digest_after=0x%016llx world_rewound=%d",
                            inject_input.c_str(), static_cast<int>(input_injector->inject_frame()),
                            static_cast<unsigned long long>(input_injector->before_digest()),
                            static_cast<unsigned long long>(input_injector->after_digest()),
                            input_injector->rewound() ? 1 : 0)));
        }
        // 「在同一帧上继续走」那一条缝：可见帧跑完之后，在**世界已经在的那一帧**上再走 k 个子步。
        // 结论读三个数：世界帧号一格不动、步数恰好 +k、world_rewound 仍为假（重置会重跑预滚并报回溯）。
        if (continue_substeps > 0) {
            const PhysicsWorldReadings before_continue = stepper.readings();
            driven->continue_substeps(scene, continue_substeps, inputs.step_seconds);
            const PhysicsWorldReadings after_continue = stepper.readings();
            log.push_back(log_line(
                LogLevel::Info,
                format_text("continue-substeps seam: k=%d world_frame=%d (unchanged) steps %lld -> %lld "
                            "(delta %lld) world_rewound=%d",
                            continue_substeps, static_cast<int>(after_continue.world_frame),
                            before_continue.steps, after_continue.steps,
                            after_continue.steps - before_continue.steps,
                            stepper.report().world_rewound ? 1 : 0)));
            continue_readings = after_continue;
            continue_delta = after_continue.steps - before_continue.steps;
        }
        const PhysicsRunReport& report = stepper.report();
        const PhysicsContactStats contacts = stepper.contacts();
        // 预滚是世界种子的一部分，所以它的物理步与可见帧的物理步分开记账：frames x N 仍然是
        // 可见帧那一栏（没有"跳过"这种事），预滚那几笔单独列出来。
        if (const long long preroll_steps = report.settling.steps; preroll_steps > 0) {
            header = format_text(
                          "pre-roll: %lld physics step(s) (blend %d + hold %d) ran before the first visible frame; "
                          "the stepper took %lld step(s) in total, of which %lld are the visible frames x N",
                          preroll_steps, report.settling.blend_steps, report.settling.hold_steps, stepper.steps(),
                          run.steps);
            log.push_back(log_line(LogLevel::Info, header));
            header = format_text(
                          "settling (at the end of the hold, reported and never judged): dynamic bodies=%d "
                          "max |linear velocity|=%.9g max |angular velocity|=%.9g max per-step displacement=%.9g",
                          report.settling.dynamic_bodies, static_cast<double>(report.settling.max_linear_velocity),
                          static_cast<double>(report.settling.max_angular_velocity),
                          static_cast<double>(report.settling.max_step_displacement));
            log.push_back(log_line(LogLevel::Info, header));
        }
        const auto family_text = [](const char* label, const JointBoxFamily& family, bool angular) {
            std::string text;
            if (angular) {
                text = format_text( "%s %d/%d out of range (worst %s %.3f deg)", label,
                              family.violating, family.judged, family.worst_joint.c_str(),
                              family.worst_excess * 180.0 / 3.14159265358979323846);
            } else {
                text = format_text( "%s %d/%d out of range (worst %s %.6f units)", label,
                              family.violating, family.judged, family.worst_joint.c_str(), family.worst_excess);
            }
            return text;
        };
        if (report.has_preroll_end) {
            header = format_text(
                          "start pose feasibility (zero tolerance, the boxes come from the asset), pre-roll end frame "
                          "%lld: %s | %s",
                          report.preroll_end.frame,
                          family_text("translation", report.preroll_end.boxes.translation, false).c_str(),
                          family_text("angular", report.preroll_end.boxes.angular, true).c_str());
            log.push_back(log_line(LogLevel::Info, header));
        }
        if (report.has_start_frame) {
            header = format_text(
                          "start pose feasibility (zero tolerance), visible start frame %lld: %s | %s",
                          report.start_frame.frame,
                          family_text("translation", report.start_frame.boxes.translation, false).c_str(),
                          family_text("angular", report.start_frame.boxes.angular, true).c_str());
            log.push_back(log_line(LogLevel::Info, header));
        }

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

        RestDiff rest_snapshot_diff;
        RestDiff rest_file_diff;
        std::vector<std::string> rest_file_labels;
        for (std::size_t i = 0; i < scene.models.size(); ++i) {
            const ModelInstance& model = scene.models[i];
            const RestOrigins current = snapshot_rest_origins(model);
            const RestDiff against_snapshot = diff_rest_origins(current, rest_before[i], i, model);
            rest_snapshot_diff.changed += against_snapshot.changed;
            rest_snapshot_diff.worst = std::max(rest_snapshot_diff.worst, against_snapshot.worst);
            for (const std::string& example : against_snapshot.examples) {
                if (rest_snapshot_diff.examples.size() < 6) rest_snapshot_diff.examples.push_back(example);
            }
            if (i >= rest_source_paths.size() || rest_source_paths[i].empty()) continue;   // 合成场景：没有文件
            ModelInstance reference;
            std::string error;
            if (!load_model_file(rest_source_paths[i], reference, error, nullptr)) {
                return fail("rest check: cannot re-read '" + rest_source_paths[i] +
                            "' to compare the rest data against the file: " + error);
            }
            const RestDiff against_file = diff_rest_origins(current, snapshot_rest_origins(reference), i, model);
            rest_file_diff.changed += against_file.changed;
            rest_file_diff.worst = std::max(rest_file_diff.worst, against_file.worst);
            rest_file_labels.push_back("instance " + std::to_string(i) + "=" + file_name_only(rest_source_paths[i]));
            for (const std::string& example : against_file.examples) {
                if (rest_file_diff.examples.size() < 6) rest_file_diff.examples.push_back(example);
            }
        }
        std::string rest_files_text;
        for (std::size_t i = 0; i < rest_file_labels.size(); ++i) {
            if (i != 0) rest_files_text += ", ";
            rest_files_text += rest_file_labels[i];
        }
        if (rest_files_text.empty()) rest_files_text = "synthetic (no file to re-read)";
        std::string rest_line;
        rest_line = format_text(
                      "rest data unchanged (Bone::origin / RigidBody::origin / Joint::origin are read-only): "
                      "instances=%zu changed_vs_snapshot=%lld max|d|=%.9g changed_vs_re_read_file=%lld max|d|=%.9g "
                      "files=[%s]%s",
                      scene.models.size(), rest_snapshot_diff.changed, rest_snapshot_diff.worst,
                      rest_file_diff.changed, rest_file_diff.worst, rest_files_text.c_str(),
                      corrupt_rest ? "; deliberately corrupted: this MUST fail" : "");
        std::string rest_text = rest_line;
        for (const std::string& example : rest_snapshot_diff.examples) rest_text += " | " + example;
        log.push_back((rest_snapshot_diff.changed == 0 && rest_file_diff.changed == 0)
                          ? log_line(LogLevel::Ok, rest_text)
                          : log_line(LogLevel::Fail, rest_text));

        std::vector<std::string> extreme_values;
        for (const auto& body : report.bodies) {
            for (const auto& item : body.extreme) {
                extreme_values.push_back("model " + std::to_string(body.model) + " '" + body.model_name +
                                         "' rigid body " + std::to_string(body.rigid_body_index) + " '" + body.name +
                                         "': " + item);
            }
        }
        // 世界的组成里有一件东西**不在任何 PMX 里**：那个隐式地面。它默认不出现在任何一行里，而"刚体
        // 停在半空中 / 没掉下去"正是它在回答的问题 —— 所以它必须被点名（不是当作一个看不见的演员）。
        const ImplicitGroundReport& ground = report.implicit_ground;
        if (ground.present) {
            header = format_text(
                          "world composition: 1 implicit ground (in no PMX, in no scene, in no profile): static "
                          "plane normal=(%g, %g, %g) offset=%g (Bullet's convention is normal.x = offset, so a "
                          "normal of +Y with offset 0 is the y=0 plane), mass=0, friction=%g, restitution=%g, its "
                          "own broadphase group/mask=%d/%d, %s",
                          static_cast<double>(ground.normal.x), static_cast<double>(ground.normal.y),
                          static_cast<double>(ground.normal.z), static_cast<double>(ground.offset),
                          static_cast<double>(ground.friction), static_cast<double>(ground.restitution),
                          ground.collision_group, ground.collision_mask,
                          ground.filter_exempt
                              ? "registered as not participating in the PMX group/mask filter (no mask can "
                                "exclude it: it collides with every rigid body)"
                              : "NOT registered as filter-exempt (a PMX group/mask can exclude it, and a body "
                                "whose mask excludes it falls straight through)");
        } else {
            header = "world composition: 0 implicit ground (in no PMX, in no scene, in no profile): this world has "
                     "no ground body at all, so a rigid body that leaves its joint box keeps falling through y=0";
        }
        log.push_back(log_line(ground.present ? LogLevel::Info : LogLevel::Warn, header));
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
        header = format_text(
                      "contacts (at the end of the run): same_model_manifolds=%d cross_model_manifolds=%d "
                      "cross_model_points=%d | peak over the run: cross_model_manifolds=%d cross_model_points=%d, "
                      "frames with cross-model contacts=%lld",
                      contacts.manifolds_same_model, contacts.manifolds_cross_model,
                      contacts.contact_points_cross_model, contacts_peak.manifolds_cross_model,
                      contacts_peak.contact_points_cross_model, frames_with_cross_contacts);
        log.push_back(log_line(LogLevel::Info, header));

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
                header = format_text(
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

        if (!ground_truth_path.empty()) {
            if (ground_truth_worlds.empty()) {
                return fail("internal error: --ground-truth was requested but no world matrices were captured");
            }
            const std::vector<Bone>& truth_bones = scene.models[0].skeleton.bones;
            std::string text;
            text.reserve(ground_truth_worlds.size() * truth_bones.size() * 160);
            for (std::size_t at = 0; at < ground_truth_worlds.size(); ++at) {
                const long long frame = static_cast<long long>(start) + static_cast<long long>(at);
                for (std::size_t i = 0; i < truth_bones.size() && i < ground_truth_worlds[at].size(); ++i) {
                    text += "{\"frame\":";
                    text += jint(frame);
                    text += ",\"bone\":";
                    text += jstr(truth_bones[i].name);
                    text += ",\"idx\":";
                    text += jint(static_cast<long long>(i));
                    text += ",\"m\":";
                    text += jmatrix(ground_truth_worlds[at][i]);
                    text += "}\n";
                }
            }
            std::error_code code;
            const std::filesystem::path path(ground_truth_path);
            if (!path.parent_path().empty()) std::filesystem::create_directories(path.parent_path(), code);
            std::ofstream file(path, std::ios::binary | std::ios::trunc);
            if (!file) return fail("cannot write --ground-truth " + ground_truth_path);
            file << text;
            file.close();
            if (!file) return fail("failed while writing --ground-truth " + ground_truth_path);
            log.push_back(log_line(LogLevel::Info,
                                   "wrote the ground truth to " + ground_truth_path + " (" +
                                       std::to_string(text.size()) +
                                       " bytes; the layout bake --ground-truth / dump_bones --format json write, "
                                       "instance 0 only, frames " + std::to_string(start) + ".." +
                                       std::to_string(static_cast<long long>(start) + frames - 1) + ")"));
        }

        if (const std::string* output = param(params, "output")) {
            std::string json = "{";
            json += "\"operator\":\"physics_probe\"";
            // 格式身份紧跟在 operator 后面：每一个 probe --output 都有它，两个字段一起出现（只给一半等于
            // 没有身份）。旧产物两个都没有，所以「缺 schema/version」= 旧格式这一个确定的读法。
            json += ",\"schema\":" + jstr(kProbeOutputSchema);
            json += ",\"version\":" + jint(kProbeOutputVersion);
            json += ",\"profile\":{\"name\":" + jstr(profile.name) + ",\"schema\":" + jstr(profile.schema) +
                    ",\"version\":" + jstr(profile.version) + ",\"origin\":" + jstr(profile.origin_name()) +
                    ",\"named_file\":" + jbool(profile.is_named_file()) +
                    ",\"frame_rate\":" + jnum(profile.frame_rate) +
                    ",\"substeps_default\":" + jint(profile.substeps);
            JsonList allowed;
            for (int value : profile.allowed_substeps) allowed.add(jint(value));
            json += ",\"substeps_allowed\":" + allowed.str();
            json += ",\"gravity\":" + jvec3(profile.gravity) +
                    // 预滚与其余参数并列：机读的那一份也要看得到它，否则读这份结果的人解释不了这一次模拟。
                    ",\"preroll\":{\"blend_steps\":" + jint(profile.preroll.blend_steps) +
                    ",\"hold_steps\":" + jint(profile.preroll.hold_steps) + "}" +
                    // 覆写不改变 profile 名，所以"这个值是从哪来的"必须单独记：同一份 profile 可以被
                    // 覆写成另一对长度（包括 0 + 0 那对表示关闭的值），只看两个数字就分不清
                    // "profile 说的" 与 "这一次实际跑的"。
                    ",\"preroll_source\":" + jstr(preroll_source);
            json += ",\"notes\":" + jstr(profile.notes) + "}";
            // dt_text 里的两个数也是**这一次真的用上的**那一对（以前 30 是写死的字面量：换一份
            // frame_rate 的 profile，机读的这一份就会说另一个时间 —— 同一份结果两个 dt）。
            const std::string dt_text =
                "1/(" + jnum(inputs.frame_rate) + "*" + std::to_string(inputs.substeps) + ")";
            json += ",\"run\":{\"start_frame\":" + jint(start) + ",\"frames\":" + jint(frames) +
                    ",\"substeps\":" + jint(inputs.substeps) + ",\"steps\":" + jint(run.steps) +
                    ",\"preroll_steps\":" + jint(report.settling.steps) +
                    ",\"stepper_steps\":" + jint(stepper.steps()) +
                    // 「在同一帧上继续走」那一条缝的读数（没给 --continue_substeps 时 k=0，三个数都是缺省）。
                    ",\"continue_substeps\":" + jint(continue_substeps) +
                    ",\"continue_world_frame\":" + jint(continue_readings.world_frame) +
                    ",\"continue_steps_delta\":" + jint(continue_delta) +
                    ",\"step_seconds\":" + jnum(run.step_seconds) + ",\"dt_text\":" + jstr(dt_text) + "}";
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
                const InstanceTransform transform = i < scene.models.size() ? scene.models[i].transform
                                                                            : InstanceTransform{};
                instance_list.add("{\"index\":" + jint(static_cast<long long>(i)) + ",\"name\":" +
                                  jstr(instances[i].name) + ",\"source\":" + jstr(instances[i].source) +
                                  ",\"rigid_body_count\":" + jint(static_cast<long long>(instances[i].rigid_body_count)) +
                                  ",\"joint_count\":" + jint(static_cast<long long>(instances[i].joint_count)) +
                                  ",\"transform\":{\"translation\":" + jvec3(transform.translation) +
                                  ",\"rotation\":" + jvec4(transform.rotation) + "}}");
            }
            json += ",\"instances\":" + instance_list.str();
            // 世界的组成：那个隐式地面（它不在 instances / rigid_bodies 任何一处，因为它在任何 PMX 里都不存在）。
            json += ",\"implicit_ground\":{\"present\":" + jbool(ground.present) +
                    ",\"normal\":" + jvec3(ground.normal) + ",\"offset\":" + jnum(ground.offset) +
                    ",\"friction\":" + jnum(ground.friction) + ",\"restitution\":" + jnum(ground.restitution) +
                    ",\"filter_exempt\":" + jbool(ground.filter_exempt) +
                    ",\"collision_group\":" + jint(ground.collision_group) +
                    ",\"collision_mask\":" + jint(ground.collision_mask) + "}";
            json += ",\"rest\":{\"snapshot_changed\":" + jint(rest_snapshot_diff.changed) +
                    ",\"snapshot_max_abs_diff\":" + jnum(rest_snapshot_diff.worst) + ",\"file_changed\":" +
                    jint(rest_file_diff.changed) + ",\"file_max_abs_diff\":" + jnum(rest_file_diff.worst) +
                    ",\"files\":" + jstr_list(rest_file_labels) + ",\"corrupt_rest\":" +
                    jbool(corrupt_rest) + ",\"snapshot_examples\":" + jstr_list(rest_snapshot_diff.examples) +
                    ",\"file_examples\":" + jstr_list(rest_file_diff.examples) + "}";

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
                              ",\"initial_rotation\":" + jvec4(body.initial_rotation) +
                              ",\"initial_linear_velocity\":" + jvec3(body.initial_linear_velocity) +
                              ",\"initial_angular_velocity\":" + jvec3(body.initial_angular_velocity) +
                              ",\"extreme\":" + extreme.str() + "}");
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

        const bool rest_ok = rest_snapshot_diff.changed == 0 && rest_file_diff.changed == 0;
        const std::string summary_text =
            "physics_probe: profile=" + profile.name + " frames=" + std::to_string(run.frames) + " substeps=" +
            std::to_string(run.substeps) + " steps=" + std::to_string(run.steps) + " bodies=" +
            std::to_string(report.bodies.size()) + " joints=" + std::to_string(report.joints.size()) +
            " warnings=" + std::to_string(report.warnings.size()) + " rest_changed=" +
            std::to_string(rest_snapshot_diff.changed + rest_file_diff.changed);
        log.push_back(rest_ok ? log_line(LogLevel::Ok, summary_text)
                              : log_line(LogLevel::Fail, summary_text + " -- at least one check FAILED (see the "
                                                          "[FAIL] lines above)"));
        return {rest_ok, log};
    };
    return op;
}

}  // namespace mmdm

namespace {
const bool k_physics_probe_registered = mmdm::add_operator(mmdm::make_physics_probe_operator());
}  // namespace