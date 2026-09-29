#include "physics/physics_stepper_impl.h"

#include "core/instance_transform.h"   // 票 05：实例变换的唯一实现（四元数 -> 旋转矩阵只有这一份）
#include "operators/registry.h"   // log_line

#include <btBulletDynamicsCommon.h>

#include <algorithm>
#include <cmath>
#include <cstdarg>
#include <cstdio>
#include <set>
#include <string>

// windows.h（Bullet 的 SIMD/平台头会带进来）把 min/max/fabs 做成了宏，所以本文件不用 std::max/std::fabs。
namespace {
inline double abs_of(double value) { return value < 0.0 ? -value : value; }
inline float abs_of(float value) { return value < 0.0f ? -value : value; }
template <typename T>
inline T max_of(T a, T b) {
    return a > b ? a : b;
}
}  // namespace

namespace mmdm {
namespace {

std::string format_text(const char* format, ...) {
    char buffer[768];
    va_list args;
    va_start(args, format);
    std::vsnprintf(buffer, sizeof(buffer), format, args);
    va_end(args);
    return std::string(buffer);
}

btVector3 to_bt(const Vec3& value) { return btVector3(value.x, value.y, value.z); }

// 姿态通道（core/scene.h）的旋转是四元数 (x, y, z, w)；喂给 Bullet 之前先确认能归一化。
btQuaternion quaternion_from_vec4(const Vec4& value) {
    btQuaternion quaternion(value.x, value.y, value.z, value.w);
    if (quaternion.length2() > 0.0f) {
        quaternion.normalize();
    } else {
        quaternion = btQuaternion(0.0f, 0.0f, 0.0f, 1.0f);
    }
    return quaternion;
}
Vec3 to_vec3(const btVector3& value) { return Vec3{value.x(), value.y(), value.z()}; }
Vec4 to_vec4(const btQuaternion& value) { return Vec4{value.x(), value.y(), value.z(), value.w()}; }

// 刚体/关节的初始旋转：rotMat = Ry * Rx * Rz（plan §10.2，抄 saba 的刚体创建：
// 先 Z、再 X、再 Y 作用到向量上）。注意 saba 的关节用的是 btMatrix3x3::setEulerZYX（X 先动），
// 两者顺序不同；本票按 plan 的 §10.2 只对刚体用了 Ry*Rx*Rz，关节也用同一个函数（见 Comments 的偏离说明）。
btMatrix3x3 rotation_matrix_mmd(const Vec3& euler_rad) {
    // btMatrix3x3 在 2.76 只有 setRotation(btQuaternion)，所以逐轴构造四元数再转矩阵。
    const btMatrix3x3 rx(btQuaternion(btVector3(1.0f, 0.0f, 0.0f), euler_rad.x));
    const btMatrix3x3 ry(btQuaternion(btVector3(0.0f, 1.0f, 0.0f), euler_rad.y));
    const btMatrix3x3 rz(btQuaternion(btVector3(0.0f, 0.0f, 1.0f), euler_rad.z));
    return ry * rx * rz;
}

btTransform mmd_transform(const Vec3& origin, const Vec3& euler_rad) {
    btTransform transform;
    transform.setBasis(rotation_matrix_mmd(euler_rad));
    transform.setOrigin(to_bt(origin));
    return transform;
}

btTransform translation_transform(const Vec3& origin) {
    btTransform transform;
    transform.setIdentity();
    transform.setOrigin(to_bt(origin));
    return transform;
}

// 实例变换（票 05）→ btTransform（scene <- model）。旋转矩阵直接取 core 的 basis（**唯一**一份
// 四元数→矩阵实现）；h1.cpp:67 用同样的行主序顺序拼 btMatrix3x3。
btTransform instance_bt_transform(const InstanceTransform& transform) {
    const InstanceTransformBasis basis = instance_transform_basis(transform);
    btTransform out;
    out.setBasis(btMatrix3x3(basis.rotation[0], basis.rotation[1], basis.rotation[2], basis.rotation[3],
                             basis.rotation[4], basis.rotation[5], basis.rotation[6], basis.rotation[7],
                             basis.rotation[8]));
    out.setOrigin(to_bt(basis.translation));
    return out;
}

// 姿态通道（模型空间）的一根骨 → 场景世界的 btTransform。
btTransform pose_sample_to_world(const InstanceTransform& transform, const BonePoseSample& sample) {
    btTransform local;
    local.setOrigin(to_bt(sample.position));
    local.setRotation(quaternion_from_vec4(sample.rotation));
    return instance_bt_transform(transform) * local;
}

float axis_value(const Vec3& value, int axis) {
    switch (axis) {
    case 0: return value.x;
    case 1: return value.y;
    default: return value.z;
    }
}

const char* mode_byte_name(RigidBodyMode mode) {
    switch (mode) {
    case RigidBodyMode::FollowBone: return "follow-bone";
    case RigidBodyMode::Physics: return "physics";
    case RigidBodyMode::PhysicsAndBone: return "physics-and-bone";
    default: return "unknown";
    }
}

int mode_byte(RigidBodyMode mode) {
    switch (mode) {
    case RigidBodyMode::FollowBone: return 0;
    case RigidBodyMode::Physics: return 1;
    case RigidBodyMode::PhysicsAndBone: return 2;
    default: return -1;
    }
}

// 模式 0（跟随骨骼）的刚体：世界变换由骨骼当前姿态驱动（saba 的 KinematicMotionState 同义）。
class BoneDrivenMotionState : public btMotionState {
public:
    void set_world(const btTransform& transform) { transform_ = transform; }
    void getWorldTransform(btTransform& out) const override { out = transform_; }
    void setWorldTransform(const btTransform&) override {}   // 物理不反向驱动骨骼（模式 0）

private:
    btTransform transform_;
};

struct BodyBinding {
    std::size_t model = 0;
    int rigid_body_index = -1;
    int bone = -1;
    RigidBodyMode mode = RigidBodyMode::Unknown;
    btRigidBody* body = nullptr;
    BoneDrivenMotionState* kinematic_state = nullptr;   // 模式 0
    btTransform offset;                                 // inverse(骨骼建模全局变换) * rbMat
    btTransform inverse_offset;
};

// joint.type_byte（文件里的原始字节）在 PMX 规范里的语义。
JointType spec_joint_type(int type_byte) {
    switch (type_byte) {
    case 0: return JointType::Spring6Dof;
    case 1: return JointType::Dof6;
    case 2: return JointType::P2P;
    case 3: return JointType::ConeTwist;
    case 4: return JointType::Slider;
    case 5: return JointType::Hinge;
    default: return JointType::Unknown;
    }
}

}  // namespace

struct BulletPhysicsStepper::Impl {
    std::unique_ptr<btDefaultCollisionConfiguration> config;
    std::unique_ptr<btCollisionDispatcher> dispatcher;
    std::unique_ptr<btBroadphaseInterface> broadphase;
    std::unique_ptr<btSequentialImpulseConstraintSolver> solver;
    std::unique_ptr<btDiscreteDynamicsWorld> world;

    std::vector<std::unique_ptr<btCollisionShape>> shapes;
    std::vector<std::unique_ptr<BoneDrivenMotionState>> kinematic_states;
    std::vector<std::unique_ptr<btDefaultMotionState>> dynamic_states;
    std::vector<std::unique_ptr<btRigidBody>> bodies;
    std::vector<std::unique_ptr<btTypedConstraint>> constraints;
    std::vector<std::unique_ptr<BodyBinding>> bindings;

    // 每个实例的实例变换（票 05）：scene <- model 与它的逆，build() 时从 ModelInstance::transform 算一次。
    // **本文件里的「世界」一律是共享物理世界的世界**：刚体、关节、bone_pose 都在场景世界里。
    // 姿态通道（core/scene.h）是**模型空间**的，所以只有在「读通道」与「写通道」两处乘/乘逆。
    std::vector<btTransform> instance_world;
    std::vector<btTransform> instance_world_inverse;

    // 骨骼当前姿态（内部缓存，**场景世界**）：有姿态通道（scene.h 的 PoseChannel）时来自通道里的
    // **动画姿态**乘上实例变换；没有通道时退回静置（origin + 单位旋转）乘实例变换。
    // 物理的写回结果也进这里（模式 1/2），所以模式 0 的刚体下一帧拿到的还是场景世界。
    std::vector<std::vector<btTransform>> bone_pose;
    std::vector<std::vector<char>> driven_position;   // 没有姿态通道时：模式 1 宿主的位置由物理写回
    std::vector<std::vector<char>> driven_rotation;   // 没有姿态通道时：模式 1/2 宿主的旋转由物理写回

    bool built = false;
    // 本帧有没有真的推进过物理（ADR-0009：起始帧上没有 -> end_frame 不回写姿态通道）。
    bool advanced_this_frame = false;
    // 上一帧的帧号：求值把时间倒回去（重跑同一段帧）时要重建世界，否则第二次跑会带着第一次的物理状态。
    FrameIndex last_frame = 0;
    bool has_last_frame = false;
    std::vector<std::string> warnings;
    std::set<std::string> warned;

    // 析构顺序是**必须显式管**的：btDiscreteDynamicsWorld 的析构会用它的碰撞对象与约束列表，
    // 如果先析构 bodies/constraints 再析构 world，就是「世界握着已经释放的指针」（实测：
    // 那份第三方模型见证 的 （数量按政策移除） + （数量按政策移除）下，偶发**访问违规**（access violation）—— 典型的 use-after-free）。
    // 成员默认按声明逆序析构，所以这里显式按引用关系倒着拆：世界 → 约束 → 刚体 → 运动状态 → 形状 → 求解器/宽相/分发器。
    // 重建世界（帧回退时）走同一个函数，警告集合（warned）保留：同一批警告不重复。
    void reset_world() {
        world.reset();
        constraints.clear();
        bodies.clear();
        dynamic_states.clear();
        kinematic_states.clear();
        shapes.clear();
        bindings.clear();
        solver.reset();
        broadphase.reset();
        dispatcher.reset();
        config.reset();
        instance_world.clear();
        instance_world_inverse.clear();
        bone_pose.clear();
        driven_position.clear();
        driven_rotation.clear();
        built = false;
    }

    ~Impl() { reset_world(); }

    void warn_once(const std::string& key, const std::string& message) {
        if (warned.insert(key).second) {
            warnings.push_back(log_line(LogLevel::Warn, message));
        }
    }

    void build(Scene& scene, const PhysicsProfile& profile, PhysicsRunReport& report);
    // 把「骨骼当前姿态」从姿态通道刷进内部缓存（**场景世界**）；没有通道时退回静置 origin + 单位旋转。
    // 建世界与每帧开始各刷一次：建世界那一次决定刚体**初值**（ADR-0009：取自起始帧的动画姿态）。
    void refresh_bone_poses(Scene& scene);
    void build_body(Scene& scene, const PhysicsProfile& profile, std::size_t model_index, int rigid_body_index,
                    PhysicsRunReport& report);
    void build_joint(Scene& scene, const PhysicsProfile& profile, std::size_t model_index, int joint_index,
                     PhysicsRunReport& report);
    btRigidBody* find_body(std::size_t model_index, int rigid_body_index) const;

    // 实例变换（场景世界 <- 模型空间）。查不到时退回单位变换：只会发生在 build() 之外的防御路径上。
    const btTransform& instance_of(std::size_t model) const {
        static const btTransform identity = btTransform::getIdentity();
        return model < instance_world.size() ? instance_world[model] : identity;
    }
    const btTransform& instance_inverse_of(std::size_t model) const {
        static const btTransform identity = btTransform::getIdentity();
        return model < instance_world_inverse.size() ? instance_world_inverse[model] : identity;
    }
};

btRigidBody* BulletPhysicsStepper::Impl::find_body(std::size_t model_index, int rigid_body_index) const {
    for (const auto& binding : bindings) {
        if (binding->model == model_index && binding->rigid_body_index == rigid_body_index) {
            return binding->body;
        }
    }
    return nullptr;
}

void BulletPhysicsStepper::Impl::build(Scene& scene, const PhysicsProfile& profile, PhysicsRunReport& report) {
    config = std::make_unique<btDefaultCollisionConfiguration>();
    dispatcher = std::make_unique<btCollisionDispatcher>(config.get());
    broadphase = std::make_unique<btDbvtBroadphase>();
    solver = std::make_unique<btSequentialImpulseConstraintSolver>();
    world = std::make_unique<btDiscreteDynamicsWorld>(dispatcher.get(), broadphase.get(), solver.get(), config.get());

    // 重力：MMD 单位下是 -98（见 core/scene.h 的三条证据）；profile 覆盖它。
    world->setGravity(to_bt(profile.gravity));
    scene.physics.gravity = profile.gravity;

    btContactSolverInfo& info = world->getSolverInfo();
    info.m_numIterations = profile.solver.iterations;
    info.m_splitImpulse = profile.solver.split_impulse ? 1 : 0;
    info.m_splitImpulsePenetrationThreshold = profile.solver.split_impulse_penetration_threshold;
    info.m_erp = profile.erp;
    info.m_erp2 = profile.erp2;
    // 顺序冲量求解器默认**不**随机化（SOLVER_RANDMIZE_ORDER 不在默认 m_solverMode 里）；
    // 「同一输入连跑两次逐位相同」是硬要求，所以这里显式清掉这个开关（也防将来有人打开）。
    info.m_solverMode &= ~SOLVER_RANDMIZE_ORDER;

    bone_pose.assign(scene.models.size(), {});
    driven_position.assign(scene.models.size(), {});
    driven_rotation.assign(scene.models.size(), {});
    instance_world.assign(scene.models.size(), btTransform::getIdentity());
    instance_world_inverse.assign(scene.models.size(), btTransform::getIdentity());
    for (std::size_t model = 0; model < scene.models.size(); ++model) {
        // 实例变换（票 05）：模型空间 -> 场景世界。单位变换下 instance_of() 是精确单位矩阵，
        // 所以「没给 transform」的那些运行与改之前逐位相同（既有样机的数字不动）。
        instance_world[model] = instance_bt_transform(scene.models[model].transform);
        instance_world_inverse[model] = instance_world[model].inverse();
        const std::size_t bone_count = scene.models[model].skeleton.bones.size();
        bone_pose[model].resize(bone_count);
        driven_position[model].assign(bone_count, 0);
        driven_rotation[model].assign(bone_count, 0);
        for (std::size_t bone = 0; bone < bone_count; ++bone) {
            // 内部缓存是**场景世界**的：静置原点（模型空间）乘实例变换。
            bone_pose[model][bone] = instance_world[model] *
                                     translation_transform(scene.models[model].skeleton.bones[bone].origin);
        }
    }

    // ★ 起始帧的骨骼姿态（ADR-0009）★：求值器每帧**先**把该帧的动画姿态发布到姿态通道，物理才
    //   begin_frame -> build。所以这里刷出来的就是**起始帧的动画姿态**，下面的 build_body 用它定刚体初值。
    refresh_bone_poses(scene);

    // 刚体：先把所有实例的刚体装进**同一个世界**（多模型碰撞就此成立）。
    for (std::size_t model = 0; model < scene.models.size(); ++model) {
        for (std::size_t index = 0; index < scene.models[model].rigid_bodies.size(); ++index) {
            build_body(scene, profile, model, static_cast<int>(index), report);
        }
    }
    // 关节：刚体都就位之后再建（关节帧要用刚体的初始世界变换）。
    for (std::size_t model = 0; model < scene.models.size(); ++model) {
        for (std::size_t index = 0; index < scene.models[model].joints.size(); ++index) {
            build_joint(scene, profile, model, static_cast<int>(index), report);
        }
    }

    built = true;
}

void BulletPhysicsStepper::Impl::refresh_bone_poses(Scene& scene) {
    // 1) 刷新内部骨骼姿态：优先用**姿态通道**（求值每帧发布的动画姿态）—— 模式 0（跟随骨骼）的刚体
    //    因此跟随的是**动画骨骼**，而不是静置骨骼（票 11 修复的功能性错误），动态刚体的初值也取自它。
    //    ★ 这里是通道契约的**读侧**（票 30）：通道必须对每一根骨都带"本骨自己的本帧姿态"。求值侧曾经对
    //    deform_after_physics 的骨在第一遍跳过计算，于是通道里那根骨带着**父骨**的世界变换来到这里 ——
    //    模式 0 把刚体摆到父骨处、模式 2 拿父骨的位置去对位置、报告里那根骨的位置也是父骨的。
    //    修法在求值侧（skeleton_evaluator.cpp 的 evaluate_pass），本文件的读写语义一个字都没改。
    //    没有姿态通道时（physics_probe 这类直接驱动物理世界的自检调用方）退回静置 origin + 单位旋转，
    //    并保留物理自己在上一帧写回的结果（那些调用方没有求值器来每帧重新发布姿态）。
    for (std::size_t model = 0; model < scene.models.size() && model < bone_pose.size(); ++model) {
        const DeformSkeleton& skeleton = scene.models[model].skeleton;
        const PoseChannel& channel = scene.models[model].pose;
        const bool posed = channel.aligned(skeleton.bones.size());
        for (std::size_t bone = 0; bone < skeleton.bones.size() && bone < bone_pose[model].size(); ++bone) {
            btTransform& pose = bone_pose[model][bone];
            if (posed) {
                // 姿态通道是**模型空间**的（core/scene.h）：乘上实例变换才是共享物理世界的姿态。
                // ★ 单位实例变换必须**逐位**走回旧路径：旧代码是 setRotation(通道里的四元数)，
                //   而「乘单位变换再 getRotation()」会把四元数从矩阵里重新提取、再按 length2 归一化一次，
                //   两者差最后几位 —— 那会让「单位变换」也改数字（实测：那份第三方模型见证 烘焙产物的第 （数量按政策移除）起不同）。
                if (instance_transform_is_identity(scene.models[model].transform)) {
                    const BonePoseSample& sample = channel.bones[bone];
                    pose.setOrigin(to_bt(sample.position));
                    pose.setRotation(quaternion_from_vec4(sample.rotation));
                } else {
                    pose = pose_sample_to_world(scene.models[model].transform, channel.bones[bone]);
                }
                driven_position[model][bone] = 0;   // 通道是本帧的权威：上一帧的写回不延续
                driven_rotation[model][bone] = 0;
            } else {
                if (!driven_position[model][bone]) {
                    // 没有姿态通道（physics_probe 这类直接驱动世界的自检调用方）：退回静置原点，
                    // 但静置是模型空间的，所以照样要乘实例变换。
                    pose.setOrigin(to_bt(instance_transform_point(scene.models[model].transform,
                                                                  skeleton.bones[bone].origin)));
                }
                if (!driven_rotation[model][bone]) {
                    // 静置旋转在模型空间里恒为单位，在场景世界里就是**实例自己的旋转**；单位实例变换下
                    // 仍然是精确的单位四元数（与旧代码逐位相同 —— 这条路径是 physics_probe 那种
                    // 「没有姿态通道」的调用方走的）。
                    if (instance_transform_is_identity(scene.models[model].transform)) {
                        pose.setRotation(btQuaternion(0.0f, 0.0f, 0.0f, 1.0f));
                    } else {
                        pose.setRotation(instance_of(model).getRotation());
                    }
                }
            }
        }
    }
}

void BulletPhysicsStepper::Impl::build_body(Scene& scene, const PhysicsProfile& profile, std::size_t model_index,
                                            int rigid_body_index, PhysicsRunReport& report) {
    const ModelInstance& model = scene.models[model_index];
    const std::size_t index = static_cast<std::size_t>(rigid_body_index);
    const RigidBody& rb = model.rigid_bodies[index];

    PhysicsBodyReport entry;
    entry.model = model_index;
    entry.model_name = model.name;
    entry.rigid_body_index = rigid_body_index;
    entry.name = rb.name.empty() ? rb.name_en : rb.name;
    entry.mode = mode_byte_name(rb.mode);
    entry.mode_byte = mode_byte(rb.mode);
    entry.shape = rigid_body_shape_name(rb.shape);
    entry.bone = rb.bone;
    entry.collision_group = rb.collision_group;
    entry.collision_mask = rb.collision_mask;
    entry.linear_damping_file = rb.linear_damping;
    entry.angular_damping_file = rb.angular_damping;
    entry.friction_file = rb.friction;
    entry.restitution_file = rb.restitution;

    const std::string label = format_text("model %zu '%s' rigid body %d '%s'", model_index, model.name.c_str(),
                                          rigid_body_index, entry.name.c_str());

    // ---- 形状 ----
    std::unique_ptr<btCollisionShape> shape;
    switch (rb.shape) {
    case RigidBodyShape::Sphere:
        if (!(rb.size.x > 0.0f)) {
            warn_once("shape:" + std::to_string(model_index) + ":" + std::to_string(rigid_body_index),
                      label + ": sphere radius must be > 0, got " + std::to_string(rb.size.x) +
                          " -- the rigid body is skipped. Consequence: it cannot collide or be driven; if other "
                          "bodies/joints referenced it, those joints are skipped too.");
            return;
        }
        shape = std::make_unique<btSphereShape>(rb.size.x);
        break;
    case RigidBodyShape::Box:
        if (!(rb.size.x >= 0.0f && rb.size.y >= 0.0f && rb.size.z >= 0.0f)) {
            warn_once("shape:" + std::to_string(model_index) + ":" + std::to_string(rigid_body_index),
                      label + ": box half extents must not be negative, got (" + std::to_string(rb.size.x) + ", " +
                          std::to_string(rb.size.y) + ", " + std::to_string(rb.size.z) +
                          ") -- the rigid body is skipped (same consequence as an invalid sphere).");
            return;
        }
        if (rb.size.x == 0.0f || rb.size.y == 0.0f || rb.size.z == 0.0f) {
            // 真实资产里存在「零厚度」的方块刚体（那份第三方模型见证 有 （数量按政策移除） sway 骨是这样）。saba 原样交给
            // btBoxShape（退化盒子）；我们也原样建（不悄悄填 epsilon、也不丢掉这个刚体），但要说明后果：
            // 该轴上的转动惯量为 0 → 绕它转不了，碰撞是退化凸体，接触可能不稳。
            warn_once("degenerate-box:" + std::to_string(model_index) + ":" + std::to_string(rigid_body_index),
                      label + ": box half extents (" + std::to_string(rb.size.x) + ", " + std::to_string(rb.size.y) +
                          ", " + std::to_string(rb.size.z) + ") contain a zero: the box is degenerate (zero "
                          "thickness). It is built as-is (like saba) instead of being dropped. Consequence: the "
                          "inertia about that axis is 0 (the body cannot rotate about it) and contacts against a "
                          "zero-thickness convex shape are likely to be unreliable.");
        }
        shape = std::make_unique<btBoxShape>(to_bt(rb.size));
        break;
    case RigidBodyShape::Capsule:
        // 照 saba 直取：btCapsuleShape(radius = size.x, height = size.y)。
        // 注意：core/scene.h 把 size.y 描述成「半高」，而 Bullet 的 height 参数是两半球心之间的距离
        // （总长 = height + 2*radius）。我们不做 ×2 的换算，与 saba 一致（见票 05 的 Comments 的偏离说明）。
        if (!(rb.size.x > 0.0f && rb.size.y >= 0.0f)) {
            warn_once("shape:" + std::to_string(model_index) + ":" + std::to_string(rigid_body_index),
                      label + ": capsule radius must be > 0 and height >= 0, got (" + std::to_string(rb.size.x) +
                          ", " + std::to_string(rb.size.y) +
                          ") -- the rigid body is skipped (same consequence as an invalid sphere).");
            return;
        }
        shape = std::make_unique<btCapsuleShape>(rb.size.x, rb.size.y);
        break;
    default:
        warn_once("shape:" + std::to_string(model_index) + ":" + std::to_string(rigid_body_index),
                  label + ": unknown shape byte (RigidBodyShape::Unknown) -- the rigid body is skipped. Consequence: "
                          "it does not participate in the simulation at all.");
        return;
    }

    // ---- 骨骼**建模**姿态与 offset ----
    // offset = inverse(骨骼全局变换) * rbMat（plan §10.2）。骨骼全局变换用**建模姿态**（Bone::origin + 单位旋转），
    // 只在建世界时算一次；之后 scene 里的 origin 被物理写回覆盖也不影响这个设定。
    // 注意这里的 bone_rest_world 是**静置**（CONTEXT.md 的「静置」）：它只是 offset 的基准，**不是**刚体初值。
    btTransform bone_rest_world;
    if (rb.bone >= 0 && static_cast<std::size_t>(rb.bone) < model.skeleton.bones.size()) {
        bone_rest_world = translation_transform(model.skeleton.bones[static_cast<std::size_t>(rb.bone)].origin);
    } else {
        bone_rest_world = translation_transform(rb.origin);
        warn_once("nobone:" + std::to_string(model_index) + ":" + std::to_string(rigid_body_index),
                  label + ": host bone index " + std::to_string(rb.bone) +
                      " is out of range -- treated as 'no host bone': the rigid body's own origin is used as the bone "
                      "pose, and there is nowhere to write the physics result back. Consequence: mode-1/2 results for "
                      "this body are visible in the physics report but not in the deform skeleton.");
    }
    // ★ 票 05：offset 的两个因子都是**模型空间**的量。实例变换在两边同时出现、互相抵消，所以它
    //   不进 offset —— 单位变换因此与「不乘」逐位相同，纯平移（--model2-offset）也不再改变 offset 的数值。
    const btTransform rb_mat_model = mmd_transform(rb.origin, rb.orientation);
    const btTransform offset = bone_rest_world.inverse() * rb_mat_model;

    // ---- 刚体初值：起始帧的动画姿态所驱动的骨骼位置（ADR-0009）----
    // body_world(起始帧) = bone_pose(起始帧) * offset，与模式 0 每帧的摆位（begin_frame 的 kinematic
    // 摆位）**同一个公式**，所以两者不可能漂移。bone_pose 来自姿态通道 —— 求值器在 begin_frame 之前
    // 已经把**起始帧的动画姿态**发布上去了（build() 的注释）。
    // 没有宿主骨、或没有姿态通道（physics_probe 这类直接驱动物理世界的自检调用方）时退回
    // 「实例变换 ∘ 刚体的建模摆放」：那条路径上不存在「该帧的动画姿态」可取，这也是改之前**所有**
    // 刚体都走的路径（把**静置**位当成物理初值 —— 静置不是任何一帧的姿态）。
    const bool have_host_pose =
        rb.bone >= 0 && static_cast<std::size_t>(rb.bone) < model.skeleton.bones.size() &&
        static_cast<std::size_t>(rb.bone) < bone_pose[model_index].size();
    const btTransform rb_mat = have_host_pose ? bone_pose[model_index][static_cast<std::size_t>(rb.bone)] * offset
                                              : instance_of(model_index) * rb_mat_model;
    entry.initial_position = to_vec3(rb_mat.getOrigin());
    entry.initial_rotation = to_vec4(rb_mat.getRotation());

    // ---- 质量 / 惯量 ----
    btScalar mass = 0.0f;
    if (rb.mode != RigidBodyMode::FollowBone) {
        mass = rb.mass;
    }
    if (rb.mode == RigidBodyMode::FollowBone && rb.mass != 0.0f) {
        // MMD/saba 的语义：模式 0 一律质量 0（运动学），文件里的质量不参与。
    } else if (rb.mode != RigidBodyMode::FollowBone && !(rb.mass > 0.0f)) {
        warn_once("mass:" + std::to_string(model_index) + ":" + std::to_string(rigid_body_index),
                  label + ": mode is " + entry.mode + " but mass is " + std::to_string(rb.mass) +
                      " -- Bullet treats mass 0 as an immovable body (inverseMass = 0). Consequence: gravity and "
                      "contacts will not move it, so it stays where it was put (only mode 0 is meant to be immovable).");
    }
    btVector3 inertia(0.0f, 0.0f, 0.0f);
    if (mass > 0.0f) {
        shape->calculateLocalInertia(mass, inertia);
    }

    // ---- 运动状态 ----
    const bool kinematic = rb.mode == RigidBodyMode::FollowBone || rb.mode == RigidBodyMode::Unknown;
    btMotionState* motion_state = nullptr;
    BoneDrivenMotionState* kinematic_state = nullptr;
    if (kinematic) {
        kinematic_states.push_back(std::make_unique<BoneDrivenMotionState>());
        kinematic_state = kinematic_states.back().get();
        kinematic_state->set_world(rb_mat);
        motion_state = kinematic_state;
    } else {
        dynamic_states.push_back(std::make_unique<btDefaultMotionState>(rb_mat));
        motion_state = dynamic_states.back().get();
    }

    // ---- 刚体 ----
    btRigidBody::btRigidBodyConstructionInfo info(mass, motion_state, shape.get(), inertia);
    info.m_linearDamping = rb.linear_damping;
    info.m_angularDamping = rb.angular_damping;
    info.m_friction = rb.friction;
    info.m_restitution = rb.restitution;
    info.m_linearSleepingThreshold = profile.sleeping.linear_threshold;
    info.m_angularSleepingThreshold = profile.sleeping.angular_threshold_deg * 3.14159265358979323846f / 180.0f;
    info.m_additionalDamping = profile.additional_damping.enabled;
    info.m_additionalDampingFactor = profile.additional_damping.factor;
    info.m_additionalLinearDampingThresholdSqr = profile.additional_damping.linear_threshold_sqr;
    info.m_additionalAngularDampingThresholdSqr = profile.additional_damping.angular_threshold_sqr;

    bodies.push_back(std::make_unique<btRigidBody>(info));
    btRigidBody* body = bodies.back().get();
    shapes.push_back(std::move(shape));

    // ---- 线速度与角速度**显式清零**（ADR-0009 的"零速度"这一半）----
    // 为什么够：btRigidBody 新建时本来就是 0 速度，所以在"世界每次都现建"的当前实现里这一行是**冗余的**；
    // 它在这里是为了让「初态 = 该帧动画姿态 + 零速度」在代码里是一个**写明的事实**而不是引擎的默认值 ——
    // 世界会被重建（帧回退 / 同一起始帧重跑，见 begin_frame 的 world-rewound），而"新建"这个前提一旦被
    // 后来的预滚、世界复用或运动状态拷贝打破，少了这一行就会有速度从前一次运行里悄悄带进来，**且无人报错**。
    // 位置在刚体拿到最终初值之后、加进世界之前；清速度/清力都不改变上面那个初值。
    body->setLinearVelocity(btVector3(0.0f, 0.0f, 0.0f));
    body->setAngularVelocity(btVector3(0.0f, 0.0f, 0.0f));
    body->clearForces();
    entry.initial_linear_velocity = to_vec3(body->getLinearVelocity());
    entry.initial_angular_velocity = to_vec3(body->getAngularVelocity());

    if (kinematic) {
        body->setCollisionFlags(body->getCollisionFlags() | btCollisionObject::CF_KINEMATIC_OBJECT);
    }
    if (profile.sleeping.disable_deactivation) {
        // 默认（stable profile / MMD、saba 的做法）对**每一个**刚体都关掉自动休眠。
        // 注意这里必须包含运动学刚体：btSimulationIslandManager::updateActivationState
        //（btSimulationIslandManager.cpp:194-201）规定「岛里只要有一个 DISABLE_DEACTIVATION 的物体，
        // 整个岛永不休眠」，所以只给动力学刚体关、给支撑它的运动学地面开着，等于岛永远睡不着。
        // 反过来，profile 把 disable_deactivation 设成 false 时，休眠才真的可能发生（见 tests/test_05_profile.py）。
        body->setActivationState(DISABLE_DEACTIVATION);
    }

    // ---- 碰撞组 / 掩码 ----
    int group = rb.collision_group;
    if (group < 0 || group > 15) {
        warn_once("group:" + std::to_string(model_index) + ":" + std::to_string(rigid_body_index),
                  label + ": collision group " + std::to_string(group) +
                      " is outside 0..15 (PMX has 16 groups) -- using group " + std::to_string(group & 15) +
                      ". Consequence: the body may collide with the wrong set of bodies.");
        group &= 15;
    }
    if (rb.collision_mask == 0) {
        warn_once("mask:" + std::to_string(model_index) + ":" + std::to_string(rigid_body_index),
                  label + ": collision mask is 0. With Bullet/saba semantics (mask = the set of groups this body may "
                          "collide with) the body collides with nothing and will pass through everything. Consequence: "
                          "no contacts are generated for it.");
    }
    // 注意：这里用 Bullet 的语义（mask = 可碰撞组的位集），与 saba 的 addRigidBody(body, 1 << group, mask) 一致；
    // PMX 规范的措辞是「非衝突グループフラグ」（置位表示不碰撞），两者相反。见票 05 的 Comments。
    world->addRigidBody(body, 1 << group, rb.collision_mask);

    auto binding = std::make_unique<BodyBinding>();
    binding->model = model_index;
    binding->rigid_body_index = rigid_body_index;
    binding->bone = rb.bone;
    binding->mode = rb.mode;
    binding->body = body;
    binding->kinematic_state = kinematic_state;
    binding->offset = offset;
    binding->inverse_offset = offset.inverse();
    body->setUserPointer(binding.get());
    bindings.push_back(std::move(binding));

    // ---- 阻尼夹取（btRigidBody.cpp:149-153）与极端值 ----
    entry.mass = static_cast<float>(mass);
    entry.linear_damping_effective = body->getLinearDamping();
    entry.angular_damping_effective = body->getAngularDamping();
    entry.friction_effective = body->getFriction();
    entry.restitution_effective = body->getRestitution();

    const bool linear_clamped = entry.linear_damping_effective != entry.linear_damping_file;
    const bool angular_clamped = entry.angular_damping_effective != entry.angular_damping_file;
    entry.damping_clamped = linear_clamped || angular_clamped;
    if (linear_clamped) {
        const std::string consequence =
            entry.linear_damping_effective >= 1.0f
                ? "applyDamping multiplies the linear velocity by pow(1-1, dt) = 0 every step, and it runs right "
                  "after gravity has been integrated for that step (btDiscreteDynamicsWorld::predictUnconstraintMotion "
                  "-> integrateVelocities then applyDamping), so this body's linear velocity is wiped to zero on every "
                  "step: it cannot fall, slide or coast, and it can only move if something else pushes it inside the "
                  "same step (it still collides and can push other bodies)."
                : "pow(1-0, dt) = 1, so there is no damping at all: the requested damping has no effect and the body "
                  "stays undamped (the low-speed rule that compares |v| against the damping value also stops firing "
                  "because the threshold became 0).";
        warn_once("clamp-lin:" + std::to_string(model_index) + ":" + std::to_string(rigid_body_index),
                  format_text("%s: PMX linear damping %g is out of range and Bullet 2.76 clamps it to %g "
                              "(btRigidBody::setDamping, btRigidBody.cpp:149-153). Consequence: %s",
                              label.c_str(), static_cast<double>(entry.linear_damping_file),
                              static_cast<double>(entry.linear_damping_effective), consequence.c_str()));
    }
    if (angular_clamped) {
        const std::string consequence =
            entry.angular_damping_effective >= 1.0f
                ? "applyDamping multiplies the angular velocity by pow(1-1, dt) = 0 every step, so this body's angular "
                  "velocity is forced to zero on every step: it cannot keep spinning -- no rolling, no coasting, it "
                  "can only translate. (Measured caveat, measured on this build: within a single step a contact or "
                  "constraint impulse can still set the angular velocity, so a body can be *rotated* by whatever it "
                  "hits -- a box tilted 30 degrees with its angular damping clamped from 2 to 1 still tips flat on the "
                  "ground -- but the spin is never carried across a step.)"
                : "pow(1-0, dt) = 1, so there is no angular damping at all: the requested value has no effect and the "
                  "body spins undamped.";
        warn_once("clamp-ang:" + std::to_string(model_index) + ":" + std::to_string(rigid_body_index),
                  format_text("%s: PMX angular damping %g is out of range and Bullet 2.76 clamps it to %g "
                              "(btRigidBody::setDamping, btRigidBody.cpp:149-153). Consequence: %s",
                              label.c_str(), static_cast<double>(entry.angular_damping_file),
                              static_cast<double>(entry.angular_damping_effective), consequence.c_str()));
    }

    // 合法但极端的值：原样透传给 Bullet（不改），但在报告里点名 + 说明后果。
    if (entry.friction_effective == 0.0f) {
        entry.extreme.push_back("friction=0 (passed through unchanged: the body slides without any friction, no "
                                "tangential impulse is applied at contacts)");
    }
    if (entry.restitution_effective == 0.0f) {
        entry.extreme.push_back("restitution=0 (passed through unchanged: perfectly inelastic contacts)");
    }
    if (entry.mode != "follow-bone") {
        if (entry.linear_damping_effective >= 0.99f) {
            entry.extreme.push_back(format_text(
                "linear_damping=%g (legal upper range, passed through unchanged: pow(1-d, dt) at dt=1/60 multiplies "
                "the speed by %.4f every step, so the body can hardly move); at exactly 1.0 the step is: gravity is "
                "integrated first and the velocity is then multiplied by 0, so the body cannot fall, slide or coast "
                "by itself at all",
                static_cast<double>(entry.linear_damping_effective),
                std::pow(1.0 - static_cast<double>(entry.linear_damping_effective), 1.0 / 60.0)));
        }
        if (entry.angular_damping_effective >= 0.99f) {
            entry.extreme.push_back(format_text(
                "angular_damping=%g (legal upper range, passed through unchanged: pow(1-d, dt) at dt=1/60 multiplies "
                "the spin by %.4f every step%s)",
                static_cast<double>(entry.angular_damping_effective),
                std::pow(1.0 - static_cast<double>(entry.angular_damping_effective), 1.0 / 60.0),
                entry.angular_damping_effective >= 1.0f
                    ? "; at exactly 1.0 this zeroes the spin every step (measured: the spin is not carried across a "
                      "step, so the body cannot roll or coast; a single-step contact/constraint impulse can still "
                      "rotate it -- a 30 degree tilted box with angular damping clamped to 1 still tips flat)"
                    : ""));
        }
    }

    report.bodies.push_back(std::move(entry));
}

void BulletPhysicsStepper::Impl::build_joint(Scene& scene, const PhysicsProfile& profile, std::size_t model_index,
                                             int joint_index, PhysicsRunReport& report) {
    const ModelInstance& model = scene.models[model_index];
    const Joint& joint = model.joints[static_cast<std::size_t>(joint_index)];

    PhysicsJointReport entry;
    entry.model = model_index;
    entry.joint_index = joint_index;
    entry.name = joint.name.empty() ? joint.name_en : joint.name;
    entry.type_byte = joint.type_byte;
    entry.type = joint_type_name(joint.type);

    const std::string label = format_text("model %zu '%s' joint %d '%s'", model_index, model.name.c_str(), joint_index,
                                          entry.name.c_str());

    if (joint.rigid_body_a < 0 || joint.rigid_body_b < 0 || joint.rigid_body_a == joint.rigid_body_b) {
        entry.note = "invalid rigid body pair";
        warn_once("joint-pair:" + std::to_string(model_index) + ":" + std::to_string(joint_index),
                  label + ": rigid body A/B are " + std::to_string(joint.rigid_body_a) + "/" +
                      std::to_string(joint.rigid_body_b) + " (must be two different valid indices) -- the joint is "
                      "skipped. Consequence: the two bodies are unconstrained and drift apart.");
        report.joints.push_back(std::move(entry));
        return;
    }
    btRigidBody* body_a = find_body(model_index, joint.rigid_body_a);
    btRigidBody* body_b = find_body(model_index, joint.rigid_body_b);
    if (body_a == nullptr || body_b == nullptr) {
        entry.note = "referenced rigid body was skipped (invalid shape)";
        warn_once("joint-body:" + std::to_string(model_index) + ":" + std::to_string(joint_index),
                  label + ": one of the referenced rigid bodies was skipped earlier (invalid shape) -- the joint is "
                      "skipped. Consequence: the pair is unconstrained.");
        report.joints.push_back(std::move(entry));
        return;
    }

    // 关节帧：两个刚体各拿「关节世界变换」在自己局部空间里的表示（PMX/saba 的语义：
    // 两个帧在初始姿态下重合，于是限位是相对**初始相对姿态**的）。
    // 关节帧在**场景世界**（刚体的世界变换就在那个空间里）：关节的建模位置乘实例变换。
    // 关节的 origin/orientation 是**模型空间**的静置数据，本行只读它、不改它。
    const btTransform joint_world = instance_of(model_index) * mmd_transform(joint.origin, joint.orientation);
    const btTransform frame_a = body_a->getWorldTransform().inverse() * joint_world;
    const btTransform frame_b = body_b->getWorldTransform().inverse() * joint_world;

    const bool byte_available = joint.type_byte >= 0 && joint.type_byte <= 5;
    const JointType spec_type = byte_available ? spec_joint_type(joint.type_byte) : JointType::Unknown;
    if (byte_available && spec_type != joint.type) {
        warn_once("joint-type-mismatch:" + std::to_string(model_index) + ":" + std::to_string(joint_index),
                  label + ": the type byte " + std::to_string(joint.type_byte) + " means " + joint_type_name(spec_type) +
                      " per the PMX spec, but the semantic reading (ticket 03) says " + joint_type_name(joint.type) +
                      "; using the PMX spec meaning (the byte is what the file says).");
    }

    const char* mapping = "btGeneric6DofSpringConstraint";
    bool approximate = false;
    std::string note;

    if (!byte_available) {
        approximate = true;
        mapping = "btGeneric6DofSpringConstraint (fallback)";
        note = "the joint type byte is unavailable (the reader normalises PMX type bytes outside 0..5, so a byte of 6 "
               "arrives as -1); falling back to the 6DOF-spring reading with the file's limits";
        warn_once("joint-fallback:" + std::to_string(model_index) + ":" + std::to_string(joint_index),
                  label + ": PMX joint type byte is unavailable (byte " + std::to_string(joint.type_byte) +
                      ", semantic type " + joint_type_name(joint.type) +
                      "). Falling back to a 6DOF spring constraint built from the file's limits. Consequence: if the "
                      "author meant a hinge/slider/cone-twist, its axis freedom is replaced by a plain 6DOF limit set "
                      "(e.g. a hinge with zero limits becomes a fully locked pair). Ticket 02's fixture writer emits 6 "
                      "for Hinge (PMX spec says 5) which is exactly how a byte can get lost here.");
    }

    std::unique_ptr<btTypedConstraint> constraint;
    if (!byte_available || joint.type_byte == 0) {
        auto spring = std::make_unique<btGeneric6DofSpringConstraint>(*body_a, *body_b, frame_a, frame_b, true);
        spring->setLinearLowerLimit(to_bt(joint.linear_lower_limit));
        spring->setLinearUpperLimit(to_bt(joint.linear_upper_limit));
        spring->setAngularLowerLimit(to_bt(joint.angular_lower_limit));
        spring->setAngularUpperLimit(to_bt(joint.angular_upper_limit));
        for (int axis = 0; axis < 3; ++axis) {
            const float linear_stiffness = axis_value(joint.linear_stiffness, axis);
            if (linear_stiffness != 0.0f) {
                spring->enableSpring(axis, true);
                spring->setStiffness(axis, linear_stiffness);
            }
            const float angular_stiffness = axis_value(joint.angular_stiffness, axis);
            if (angular_stiffness != 0.0f) {
                spring->enableSpring(3 + axis, true);
                spring->setStiffness(3 + axis, angular_stiffness);
            }
        }
        constraint = std::move(spring);
        if (!byte_available) {
            // 回退已经发过警告
        } else if (joint.linear_stiffness.x != 0.0f || joint.linear_stiffness.y != 0.0f ||
                   joint.linear_stiffness.z != 0.0f || joint.angular_stiffness.x != 0.0f ||
                   joint.angular_stiffness.y != 0.0f || joint.angular_stiffness.z != 0.0f) {
            note = "6DOF spring: stiffness values are passed through as-is (saba negates the Z linear stiffness "
                   "because of its InvZ conversion; we do not -- see ticket 05 comments)";
        }
    } else if (joint.type_byte == 1) {
        mapping = "btGeneric6DofConstraint";
        approximate = true;
        note = "6DOF without springs: the file's limits are used as-is; MMD's exact interpretation of this type is not "
               "verified against MMD";
        auto dof = std::make_unique<btGeneric6DofConstraint>(*body_a, *body_b, frame_a, frame_b, true);
        dof->setLinearLowerLimit(to_bt(joint.linear_lower_limit));
        dof->setLinearUpperLimit(to_bt(joint.linear_upper_limit));
        dof->setAngularLowerLimit(to_bt(joint.angular_lower_limit));
        dof->setAngularUpperLimit(to_bt(joint.angular_upper_limit));
        constraint = std::move(dof);
        warn_once("joint-approx:" + std::to_string(model_index) + ":" + std::to_string(joint_index),
                  label + ": PMX type 1 (6DOF) is mapped to btGeneric6DofConstraint (approximate). Consequence: the "
                          "limits are applied in the joint's own frame; MMD's conventions for this type are not "
                          "verified in this ticket.");
    } else if (joint.type_byte == 2) {
        mapping = "btPoint2PointConstraint";
        approximate = true;
        note = "point-to-point: the two bodies share the joint origin; a point-to-point constraint has no limits, so "
               "the file's linear/angular limits are ignored";
        auto p2p = std::make_unique<btPoint2PointConstraint>(*body_a, *body_b, frame_a.getOrigin(), frame_b.getOrigin());
        constraint = std::move(p2p);
        warn_once("joint-approx:" + std::to_string(model_index) + ":" + std::to_string(joint_index),
                  label + ": PMX type 2 (P2P) is mapped to btPoint2PointConstraint (approximate). Consequence: both "
                          "bodies keep the joint point coincident, but the file's linear/angular limits are not used "
                          "(P2P has none); the axis conventions of MMD's P2P are not verified in this ticket.");
    } else if (joint.type_byte == 3) {
        mapping = "btConeTwistConstraint";
        approximate = true;
        note = "cone twist: spans taken from max(|lower|, |upper|) of the angular limits as (x = swing1, y = swing2, "
               "z = twist)";
        auto cone = std::make_unique<btConeTwistConstraint>(*body_a, *body_b, frame_a, frame_b);
        const float swing1 = max_of(abs_of(joint.angular_lower_limit.x), abs_of(joint.angular_upper_limit.x));
        const float swing2 = max_of(abs_of(joint.angular_lower_limit.y), abs_of(joint.angular_upper_limit.y));
        const float twist = max_of(abs_of(joint.angular_lower_limit.z), abs_of(joint.angular_upper_limit.z));
        cone->setLimit(swing1, swing2, twist);
        constraint = std::move(cone);
        warn_once("joint-approx:" + std::to_string(model_index) + ":" + std::to_string(joint_index),
                  label + ": PMX type 3 (cone twist) is mapped to btConeTwistConstraint (approximate). Consequence: "
                          "which angle is the swing and which is the twist depends on the author's frame; we take "
                          "(x = swing1, y = swing2, z = twist) and this mapping is not verified against MMD.");
    } else if (joint.type_byte == 4) {
        mapping = "btSliderConstraint";
        approximate = true;
        note = "slider: one linear axis (frame X) and one angular axis (frame X) are used; the Y/Z limits are ignored";
        auto slider = std::make_unique<btSliderConstraint>(*body_a, *body_b, frame_a, frame_b, true);
        slider->setLowerLinLimit(joint.linear_lower_limit.x);
        slider->setUpperLinLimit(joint.linear_upper_limit.x);
        slider->setLowerAngLimit(joint.angular_lower_limit.x);
        slider->setUpperAngLimit(joint.angular_upper_limit.x);
        constraint = std::move(slider);
        warn_once("joint-approx:" + std::to_string(model_index) + ":" + std::to_string(joint_index),
                  label + ": PMX type 4 (slider) is mapped to btSliderConstraint (approximate). Consequence: only the "
                          "frame's X axis can slide/rotate; Y and Z limits in the file are ignored; the axis mapping "
                          "is not verified against MMD.");
    } else {  // joint.type_byte == 5
        mapping = "btHingeConstraint";
        approximate = true;
        note = "hinge: the frame's X axis is the hinge axis; the angular X limits are used as the hinge limits";
        auto hinge = std::make_unique<btHingeConstraint>(*body_a, *body_b, frame_a, frame_b, true);
        hinge->setLimit(joint.angular_lower_limit.x, joint.angular_upper_limit.x);
        constraint = std::move(hinge);
        const bool has_linear_limits = joint.linear_lower_limit.x != 0.0f || joint.linear_lower_limit.y != 0.0f ||
                                       joint.linear_lower_limit.z != 0.0f || joint.linear_upper_limit.x != 0.0f ||
                                       joint.linear_upper_limit.y != 0.0f || joint.linear_upper_limit.z != 0.0f;
        warn_once("joint-approx:" + std::to_string(model_index) + ":" + std::to_string(joint_index),
                  label + ": PMX type 5 (hinge) is mapped to btHingeConstraint (approximate). Consequence: only the "
                          "frame's X axis is a rotation axis and the angular X limits are used as the hinge limits" +
                      std::string(has_linear_limits
                                      ? "; the file's NON-ZERO linear limits are ignored (a hinge has no linear DOF "
                                        "in Bullet), so a body pair that was meant to slide is locked at its rest "
                                        "distance"
                                      : "") +
                      "; the axis mapping is not verified against MMD.");
    }

    if (constraint != nullptr) {
        constraints.push_back(std::move(constraint));
        world->addConstraint(constraints.back().get(),
                             profile.joints.disable_collisions_between_linked_bodies);
    }

    entry.mapping = mapping;
    entry.approximate = approximate;
    entry.note = note;
    report.joints.push_back(std::move(entry));
}

// ---------------------------------------------------------------- 步进器

BulletPhysicsStepper::BulletPhysicsStepper(const PhysicsProfile& profile) : impl_(new Impl()), profile_(profile) {
    substeps_ = profile_.substeps;
    step_seconds_ = profile_.step_seconds(substeps_);
    report_.substeps = substeps_;
    report_.step_seconds = step_seconds_;
}

BulletPhysicsStepper::~BulletPhysicsStepper() = default;

bool BulletPhysicsStepper::world_built() const { return impl_ != nullptr && impl_->built; }

bool BulletPhysicsStepper::last_frame_advanced() const {
    return impl_ != nullptr && impl_->advanced_this_frame;
}

void BulletPhysicsStepper::begin_frame(Scene& scene, FrameIndex frame) {
    if (!impl_->built) {
        report_ = PhysicsRunReport{};
        report_.substeps = substeps_;
        report_.step_seconds = step_seconds_;
        impl_->build(scene, profile_, report_);
    } else if (impl_->has_last_frame && frame <= impl_->last_frame) {
        // 求值把时间倒回去了（典型情形：同一个 Scene 从同一个起始帧重跑一遍，见票 11 的幂等性验收）。
        // 物理世界必须回到初始状态重建：否则第二遍会带着第一遍留下来的物理状态，「同一起始帧连跑两次
        // 逐位相同」不成立。重建的输入只有场景数据与 profile，所以重建本身是确定的。
        const FrameIndex previous = impl_->last_frame;
        impl_->reset_world();
        impl_->has_last_frame = false;
        report_ = PhysicsRunReport{};
        report_.substeps = substeps_;
        report_.step_seconds = step_seconds_;
        steps_ = 0;
        impl_->build(scene, profile_, report_);
        char message[360];
        std::snprintf(message, sizeof(message),
                      "physics world rewound: evaluate restarted at frame %d but the previous frame was %d, so "
                      "the physics world was rebuilt from its initial state (this pass therefore reproduces a first "
                      "pass over the same frames bit-for-bit; discarding the world state is the whole point of the "
                      "rewind)",
                      static_cast<int>(frame), static_cast<int>(previous));
        impl_->warn_once("world-rewound", message);
    }
    impl_->last_frame = frame;
    impl_->has_last_frame = true;
    // 本帧有没有推进过物理由 substep() 置位；起始帧上求值器一个 substep 都不调用，所以这里先清零
    // （ADR-0009：起始帧内不推进物理 -> end_frame 也不回写姿态通道）。
    impl_->advanced_this_frame = false;

    // 1) 刷新内部骨骼姿态（**抽成了 refresh_bone_poses**：建世界时也要刷一次 —— 刚体初值取自
    //    起始帧的动画姿态，见 build() 与 build_body()）。
    impl_->refresh_bone_poses(scene);
    // 2) 模式 0（跟随骨骼）：把运动学刚体摆到「骨骼当前姿态 * offset」。
    for (const auto& binding : impl_->bindings) {
        if (binding->kinematic_state == nullptr) continue;
        if (binding->bone < 0 || static_cast<std::size_t>(binding->bone) >= impl_->bone_pose[binding->model].size()) {
            continue;   // 没有宿主骨（建世界时已警告）：保持刚体自己的初始变换
        }
        // bone_pose 是**场景世界**的骨骼姿态，offset 是模型空间的相对变换 —— 右乘它即得场景世界里的
        // 刚体姿态（实例变换已经在 bone_pose 里，不在 offset 里，见 build_body 的注释）。
        const btTransform bone_world =
            impl_->bone_pose[binding->model][static_cast<std::size_t>(binding->bone)];
        binding->kinematic_state->set_world(bone_world * binding->offset);
    }
}

void BulletPhysicsStepper::substep(Scene& scene, const PhysicsStepContext& context) {
    if (!impl_->built) {
        // 防御：调用方没按接口先调 begin_frame（正常路径不会发生）。
        impl_->warn_once("no-begin-frame",
                         "substep() was called before begin_frame(); the world is built on the fly and mode-0 bodies "
                         "stay at their initial pose for this frame");
        begin_frame(scene, context.frame);
    }

    if (context.substep_count < 1 || context.substep_index < 0 ||
        context.substep_index >= context.substep_count) {
        impl_->warn_once("bad-substep-range",
                         format_text("invalid substep range: index %d of count %d -- the physics step is still taken "
                                     "exactly once with the given step_seconds",
                                     context.substep_index, context.substep_count));
    }
    const double expected = profile_.step_seconds(context.substep_count > 0 ? context.substep_count : 1);
    if (!(abs_of(context.step_seconds - expected) <= 1e-12 * max_of(1.0, abs_of(expected)))) {
        impl_->warn_once("bad-step-seconds",
                         format_text("the evaluator asked for step_seconds=%.17g but the profile says 1/(%g fps * %d) "
                                     "= %.17g; the physics advances exactly step_seconds per substep, so the simulated "
                                     "time per frame is no longer 1/%g s",
                                     context.step_seconds, static_cast<double>(profile_.frame_rate),
                                     context.substep_count, expected, static_cast<double>(profile_.frame_rate)));
    }

    substeps_ = context.substep_count > 0 ? context.substep_count : 1;
    step_seconds_ = context.step_seconds;
    report_.substeps = substeps_;
    report_.step_seconds = step_seconds_;

    // 逐子步**显式**推进，时间恰好等于固定步长：绝不让 Bullet 走 maxSubSteps 那条自我累加的路
    //（saba 的 stepSimulation(time, maxSubSteps, 1/60) 正是本 spec 禁止的写法）。
    const btScalar dt = static_cast<btScalar>(context.step_seconds);
    impl_->world->stepSimulation(dt, 1, dt);
    impl_->advanced_this_frame = true;   // ADR-0009：本帧真的推进过 -> end_frame 要回写姿态通道
    ++steps_;
    report_.steps = steps_;
}

void BulletPhysicsStepper::end_frame(Scene& scene, FrameIndex frame) {
    (void)frame;
    if (!impl_->built) return;

    // ★ 起始帧不推进物理，因此也不回写（ADR-0009）★
    // 回写会把姿态通道里 physics_driven 的条目置位，求值随后把它吃进来 —— 那正是「起始帧的输出是
    // 作者写下的姿态再前进该帧的子步」这条被 ADR-0009 否掉的语义。跳过整段回写之后，起始帧的姿态通道
    // 保持 publish_pose() 发布的 FK 姿态，求值输出因此**逐位**等于该帧的 FK 姿态（与 --physics off 的那
    // 一次逐位相同）。下面的报告刷新照常跑：它读的是 bone_pose/driven_*，不需要回写。
    // advanced = false 时这一帧一个子步都没跑（起始帧）：整个写回循环一次都不进（break 在循环头，
    // 循环体本身是循环不变量）。下面的报告刷新照常跑 —— 它读的是 bone_pose/driven_*，与回写无关。
    const bool advanced = impl_->advanced_this_frame;
    for (const auto& binding : impl_->bindings) {
        if (!advanced) break;
        if (binding->mode != RigidBodyMode::Physics && binding->mode != RigidBodyMode::PhysicsAndBone) {
            continue;   // 模式 0：骨骼驱动刚体，物理不反向写
        }
        // body_world 是场景世界里的刚体，inverse_offset 是模型空间的相对变换（见 build_body）：
        // 右乘它得到**场景世界**里的骨骼姿态。写回内部缓存的就是这一份，报告也用它。
        const btTransform body_world = binding->body->getWorldTransform();
        const btTransform bone_world = body_world * binding->inverse_offset;
        if (binding->bone < 0 || static_cast<std::size_t>(binding->bone) >= impl_->bone_pose[binding->model].size()) {
            continue;   // 没有宿主骨可写（建世界时已经警告过）
        }
        const std::size_t bone = static_cast<std::size_t>(binding->bone);
        btTransform& pose = impl_->bone_pose[binding->model][bone];
        pose.setRotation(bone_world.getRotation());
        impl_->driven_rotation[binding->model][bone] = 1;

        // 写回的目标是**姿态通道**（票 11）：静置数据 Bone::origin 从此不再被物理改写。
        // 姿态通道是**模型空间**的，所以写进去之前乘实例变换的逆（票 05）。
        // ★ 逐位纪律：这份模型空间姿态必须与旧代码（没有实例变换时直接写 pose）**逐位相同**。
        //   旧代码写的是 [bone_world.origin | setRotation(bone_world.getRotation())]，所以这里也走
        //   setOrigin + setRotation(getRotation())：setRotation **会按 length2 再归一化一次**，
        //   直接拿矩阵里的四元数会差最后几位（实测：那份第三方模型见证 的烘焙 VMD 从第 （数量按政策移除）起不同）。
        PoseChannel& channel = scene.models[binding->model].pose;
        const bool posed = channel.aligned(impl_->bone_pose[binding->model].size());
        const btTransform in_model = impl_->instance_inverse_of(binding->model) * bone_world;
        btTransform model_bone;
        model_bone.setOrigin(in_model.getOrigin());
        model_bone.setRotation(in_model.getRotation());
        if (binding->mode == RigidBodyMode::Physics) {
            // 模式 1「物理演算」：刚体（含旋转）整个写回骨骼姿态。
            pose.setOrigin(bone_world.getOrigin());
            impl_->driven_position[binding->model][bone] = 1;
            if (posed) channel.bones[bone].position = to_vec3(model_bone.getOrigin());
        }
        // 模式 2「物理演算 + 骨骼位置合わせ」：旋转取物理，位置保持骨骼自己的（saba 的
        // DynamicAndBoneMergeMotionState 就是 btGlobal[3] = global[3]）：通道里的位置是求值发布的
        // **动画姿态**位置，这里不动它。
        if (posed) {
            channel.bones[bone].rotation = to_vec4(model_bone.getRotation());
            channel.bones[bone].physics_driven = true;
        }
    }

    // 把物理姿态整理成报告（票 04 从这里拿旋转分量）。
    report_.bones.clear();
    for (std::size_t model = 0; model < impl_->bone_pose.size(); ++model) {
        for (std::size_t bone = 0; bone < impl_->bone_pose[model].size(); ++bone) {
            PhysicsBonePose entry;
            entry.model = model;
            entry.bone = static_cast<int>(bone);
            if (model < scene.models.size() && bone < scene.models[model].skeleton.bones.size()) {
                entry.name = scene.models[model].skeleton.bones[bone].name;
            }
            const btTransform& pose = impl_->bone_pose[model][bone];
            entry.position = to_vec3(pose.getOrigin());
            entry.rotation = to_vec4(pose.getRotation());
            entry.physics_driven = impl_->driven_rotation[model][bone] != 0;
            report_.bones.push_back(std::move(entry));
        }
    }
    report_.warnings = impl_->warnings;
}

void BulletPhysicsStepper::current_body_samples(std::vector<PhysicsBodySample>& out) const {
    out.clear();
    if (!impl_ || !impl_->built) return;
    out.reserve(impl_->bindings.size());
    for (const auto& binding : impl_->bindings) {
        PhysicsBodySample sample;
        const btTransform& transform = binding->body->getWorldTransform();
        sample.position = to_vec3(transform.getOrigin());
        sample.rotation = to_vec4(transform.getRotation());
        sample.linear_velocity = to_vec3(binding->body->getLinearVelocity());
        sample.angular_velocity = to_vec3(binding->body->getAngularVelocity());
        sample.body_active = binding->body->isActive();
        out.push_back(sample);
    }
}

PhysicsContactStats BulletPhysicsStepper::contacts() const {
    PhysicsContactStats stats;
    if (!impl_ || !impl_->built) return stats;
    const int count = impl_->dispatcher->getNumManifolds();
    for (int i = 0; i < count; ++i) {
        const btPersistentManifold* manifold = impl_->dispatcher->getManifoldByIndexInternal(i);
        // 2.76 的 btPersistentManifold::getBody0/1 返回 void*，必须显式转换。
        const auto* body_a = btRigidBody::upcast(static_cast<const btCollisionObject*>(manifold->getBody0()));
        const auto* body_b = btRigidBody::upcast(static_cast<const btCollisionObject*>(manifold->getBody1()));
        if (body_a == nullptr || body_b == nullptr) continue;
        const auto* tag_a = static_cast<const BodyBinding*>(body_a->getUserPointer());
        const auto* tag_b = static_cast<const BodyBinding*>(body_b->getUserPointer());
        if (tag_a == nullptr || tag_b == nullptr) continue;
        const bool cross = tag_a->model != tag_b->model;
        if (cross) {
            ++stats.manifolds_cross_model;
        } else {
            ++stats.manifolds_same_model;
        }
        for (int point = 0; point < manifold->getNumContacts(); ++point) {
            if (manifold->getContactPoint(point).getDistance() <= 0.0f) {
                if (cross) ++stats.contact_points_cross_model;
                break;
            }
        }
    }
    return stats;
}

std::unique_ptr<PhysicsStepper> make_bullet_physics_stepper(const PhysicsProfile& profile) {
    return std::unique_ptr<PhysicsStepper>(new BulletPhysicsStepper(profile));
}

}  // namespace mmdm
