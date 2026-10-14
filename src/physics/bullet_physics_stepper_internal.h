// 步进器的**内部**（只给 src/physics 下那三份实现看：本体 / 装配 / 预滚）：
// BulletPhysicsStepper::Impl 的全部状态、那几条反证开关，以及三份共用的助手。
// 消费方不读它 —— 它们只认 core/physics_stepper.h 与 physics_stepper_factory.h。
#pragma once

#include "core/physics_stepper.h"
#include "operators/registry.h"
#include "physics/physics_inputs.h"
#include "physics/physics_profile.h"
#include "physics/physics_stepper_impl.h"

#include <btBulletDynamicsCommon.h>

#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <memory>
#include <set>
#include <string>
#include <vector>

namespace mmdm {

namespace bullet_stepper_detail {

// windows.h（Bullet 的 SIMD/平台头会带进来）把 min/max/fabs 做成了宏，所以本文件不用 std::max/std::fabs。
inline double abs_of(double value) { return value < 0.0 ? -value : value; }
inline float abs_of(float value) { return value < 0.0f ? -value : value; }
template <typename T>
inline T max_of(T a, T b) {
    // NaN 不许被后面的操作数顶掉 ：三目（a > b ? a : b）在 a 是 NaN 时会返回 **b**，于是一个已经
    // 出现的非有限值会被**下一个有限值**悄悄擦掉。settling 那三笔账正是这么累加的（对每一颗动态
    // 刚体逐个 max_of）：一颗刚体的位移/速度是 NaN、后面跟着一颗有限的，读数就变成一个有限的数 ——
    // 非有限值于是不可见。NaN 留下来，读数才看得见它。
    if (std::isnan(a)) return a;
    return a > b ? a : b;
}

// 「非有限闸门」用的判据：一次问清"这个数是不是有限的"。NaN 与任何数的比较都是假，而这里要的是
// 「NaN 与 inf 都算非有限」——所以判据是 std::isfinite，而不是"跟某个界比大小"：后者读的人还得
// 自己在脑子里过一遍 NaN 的比较表，还会漏掉其中一类。
inline bool finite_of(float value) { return std::isfinite(value); }
inline bool finite_of(double value) { return std::isfinite(value); }
inline bool finite_of(const btVector3& value) {
    return finite_of(value.x()) && finite_of(value.y()) && finite_of(value.z());
}
inline bool finite_of(const btQuaternion& value) {
    return finite_of(value.x()) && finite_of(value.y()) && finite_of(value.z()) && finite_of(value.w());
}
inline bool finite_of(const btTransform& value) {
    return finite_of(value.getOrigin()) && finite_of(value.getRotation());
}

inline btQuaternion quaternion_from_vec4(const Vec4& value) {
    btQuaternion quaternion(value.x, value.y, value.z, value.w);
    if (quaternion.length2() > 0.0f) {
        quaternion.normalize();
    } else {
        quaternion = btQuaternion(0.0f, 0.0f, 0.0f, 1.0f);
    }
    return quaternion;
}
inline Vec3 to_vec3(const btVector3& value) { return Vec3{value.x(), value.y(), value.z()}; }
inline Vec4 to_vec4(const btQuaternion& value) { return Vec4{value.x(), value.y(), value.z(), value.w()}; }

inline btTransform instance_bt_transform(const InstanceTransform& transform) {
    const InstanceTransformBasis basis = instance_transform_basis(transform);
    btTransform out;
    out.setBasis(btMatrix3x3(basis.rotation[0], basis.rotation[1], basis.rotation[2], basis.rotation[3],
                             basis.rotation[4], basis.rotation[5], basis.rotation[6], basis.rotation[7],
                             basis.rotation[8]));
    out.setOrigin(to_bt(basis.translation));
    return out;
}

inline btTransform pose_sample_to_world(const InstanceTransform& transform, const BonePoseSample& sample) {
    btTransform local;
    local.setOrigin(to_bt(sample.position));
    local.setRotation(quaternion_from_vec4(sample.rotation));
    return instance_bt_transform(transform) * local;
}

// 姿态通道里那根骨（模型空间）-> 世界空间。单位实例变换必须**逐位**走旧路径：
// 「乘单位变换再 getRotation()」会把四元数从矩阵里重新提取、再按 length2 归一化一次。
inline btTransform channel_bone_world(const ModelInstance& model, std::size_t bone) {
    const BonePoseSample& sample = model.pose.bones[bone];
    if (instance_transform_is_identity(model.transform)) {
        btTransform pose;
        pose.setOrigin(to_bt(sample.position));
        pose.setRotation(quaternion_from_vec4(sample.rotation));
        return pose;
    }
    return pose_sample_to_world(model.transform, sample);
}

inline float axis_value(const Vec3& value, int axis) {
    switch (axis) {
    case 0: return value.x;
    case 1: return value.y;
    default: return value.z;
    }
}

inline const char* mode_byte_name(RigidBodyMode mode) {
    switch (mode) {
    case RigidBodyMode::FollowBone: return "follow-bone";
    case RigidBodyMode::Physics: return "physics";
    case RigidBodyMode::PhysicsAndBone: return "physics-and-bone";
    default: return "unknown";
    }
}

inline int mode_byte(RigidBodyMode mode) {
    switch (mode) {
    case RigidBodyMode::FollowBone: return 0;
    case RigidBodyMode::Physics: return 1;
    case RigidBodyMode::PhysicsAndBone: return 2;
    default: return -1;
    }
}

class BoneDrivenMotionState : public btMotionState {
public:
    void set_world(const btTransform& transform) { transform_ = transform; }
    void getWorldTransform(btTransform& out) const override { out = transform_; }
    void setWorldTransform(const btTransform&) override {}   // 物理不反向驱动骨骼（模式 0）

private:
    btTransform transform_;
};

// 隐式地面的碰撞过滤豁免（照参考实现的做法：vendored saba 的 MMDFilterCallback，
// .dsh/vendor/saba/src/Saba/Model/MMD/MMDPhysics.cpp:35-54）。
//
// 为什么不能只靠"给它挑一个组号"：我们的刚体走 PMX 的 group/mask（build_body 的
// world->addRigidBody(body, 1 << group, mask)），而掩码是"这个刚体可以和哪些组碰"——资产里的掩码
// 五花八门（真资产 Miku 里就有 0xfffe / 0xfff0 / 0xfffc / 0xfff6 这些**不含 bit 0** 的掩码，合成场景
// collision-demo 的两个球是 0x0002）。挑任何一个组号，都必然有一类掩码把地面排除掉，而"地面在半空中
// 接不住"于是变成一条看不见的洞（读的人只看到刚体一直往下掉，看不到"是谁被排除了"）。
//
// 参考实现的做法不是挑组号，而是把地面登记成"不参与过滤"：命中它的对直接返回 true，其余照旧走
// Bullet 自己的双向组/掩码判定。于是地面与**每一个**刚体都会生成 broadphase 对，任何掩码都排除不了它。
struct GroundFilterCallback : public btOverlapFilterCallback {
    btBroadphaseProxy* ground = nullptr;   // 这一个 proxy 不允许被任何掩码排除

    bool needBroadphaseCollision(btBroadphaseProxy* proxy0, btBroadphaseProxy* proxy1) const override {
        if (proxy0 == ground || proxy1 == ground) return true;
        const bool collides = (proxy0->m_collisionFilterGroup & proxy1->m_collisionFilterMask) != 0;
        return collides && (proxy1->m_collisionFilterGroup & proxy0->m_collisionFilterMask) != 0;
    }
};

// 反证开关（**只有反证会设它**）：$MMDM_PHYSICS_NO_GROUND=1 时整个世界一个地面都不建。
//
// 为什么是环境变量而不是命令行 flag：地面住在**世界**里 —— 不是场景的资产、也不是 profile 的字段。
// 给它开一个 flag 就要动工厂与步进器的接口（make_bullet_physics_stepper / BulletPhysicsStepper），
// 而那一层不属于本段。开关只做一件事：让世界真的少一个 body，并在报告里**自己点名**
//（见 build_ground 里那条 WARN 与 report.implicit_ground），这样"少了一个 body"不会被读成"物理变了"。
// 只认 "1"：别的取值（包括未设置）一律按没设处理 —— 不认识的取值不许悄悄改变世界的组成。
inline bool no_ground_red_arm() {
    const char* text = std::getenv("MMDM_PHYSICS_NO_GROUND");
    return text != nullptr && std::strcmp(text, "1") == 0;
}

// 反证开关（**只有反证会设它**）：$MMDM_PHYSICS_NO_POSE_SEED=1 时，步进器**假装**没有姿态通道 ——
// 预滚的目标退回静置态（capture_blend_target 的旧行为），每帧的宿主姿态也退回「建模静置态 + 上一帧
// 写回」（refresh_bone_poses 的旧行为）。它只改「世界从哪一份姿态种下去」，一处别的世界输入都不动。
//
// 为什么必须是开关、而不是在探针那边「把求值器关掉」：判据「probe 与 bake 的逐帧刚体位姿逐位相同」
// 的红臂要红在**世界**上（同形状的两份数据、数字不同），不能红在**仪器**上（探针没有数据可写）。
// 这个开关让求值器照常发布姿态通道、--output/--ground-truth 照常写出完整的一批帧，只有步进器不读
// 那个通道 —— 于是"第二条循环"（没有姿态通道的世界）是可复现的一跑。
inline bool no_pose_seed_red_arm() {
    const char* text = std::getenv("MMDM_PHYSICS_NO_POSE_SEED");
    return text != nullptr && std::strcmp(text, "1") == 0;
}

// 反证开关（**只有反证会设它**）：$MMDM_PHYSICS_NO_WRITEBACK_GATE=1 时 end_frame 里那道非有限闸门
// 不生效 —— 刚体的非有限世界变换照旧被写回姿态通道（= 闸门加进来之前的行为）。
//
// 为什么必须是开关、而不是"扫源码里有没有那个 if"：这条判据要判的是**写回那一端的结果**
//（姿态通道里留下的是不是有限值、那颗刚体的那根骨还带不带 physics_driven），形状判据判不了它。
// 开关让同一条命令在**同一个二进制**上只差一道门：去掉门就红、装上门就绿。
// 只认 "1"：别的取值（包括未设置）一律按没设处理 —— 不认识的取值不许悄悄改变写回行为。
inline bool no_writeback_gate_red_arm() {
    static const bool set = [] {
        const char* text = std::getenv("MMDM_PHYSICS_NO_WRITEBACK_GATE");
        return text != nullptr && std::strcmp(text, "1") == 0;
    }();
    return set;
}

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

inline JointType spec_joint_type(int type_byte) {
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

}  // namespace bullet_stepper_detail

struct BulletPhysicsStepper::Impl {
    std::unique_ptr<btDefaultCollisionConfiguration> config;
    std::unique_ptr<btCollisionDispatcher> dispatcher;
    std::unique_ptr<btBroadphaseInterface> broadphase;
    std::unique_ptr<btSequentialImpulseConstraintSolver> solver;
    std::unique_ptr<btDiscreteDynamicsWorld> world;

    std::vector<std::unique_ptr<btCollisionShape>> shapes;
    std::vector<std::unique_ptr<bullet_stepper_detail::BoneDrivenMotionState>> kinematic_states;
    std::vector<std::unique_ptr<btDefaultMotionState>> dynamic_states;
    std::vector<std::unique_ptr<btRigidBody>> bodies;
    std::vector<std::unique_ptr<btTypedConstraint>> constraints;
    std::vector<std::unique_ptr<bullet_stepper_detail::BodyBinding>> bindings;

    // 隐式地面（每个世界一个，见 build_ground）：形状/运动状态/刚体，外加把它登记成"不参与过滤"的
    // 那个回调 —— 回调住在 pair cache 里（存的是裸指针），所以它的生命期必须不短于世界。
    std::unique_ptr<btStaticPlaneShape> ground_shape;
    std::unique_ptr<btDefaultMotionState> ground_state;
    std::unique_ptr<btRigidBody> ground_body;
    std::unique_ptr<bullet_stepper_detail::GroundFilterCallback> ground_filter;

    // 姿态通道（core/scene.h）是**模型空间**的，所以只有在「读通道」与「写通道」两处乘/乘逆。
    std::vector<btTransform> instance_world;
    std::vector<btTransform> instance_world_inverse;

    std::vector<std::vector<btTransform>> bone_pose;
    std::vector<std::vector<char>> driven_position;   // 没有姿态通道时：模式 1 宿主的位置由物理写回
    std::vector<std::vector<char>> driven_rotation;   // 没有姿态通道时：模式 1/2 宿主的旋转由物理写回

    // 预滚（世界种子的一部分）：世界从**建模静置态**起跑，缓动到建世界那一刻的姿态
    //（两端速度为零），再保持一段等动态侧收敛。合成姿态是 (静置态, 目标姿态, 两段长度) 的
    // 确定纯函数，所以每次重建世界都从头重放、回溯逐位相同；没有残余速度能从前一次运行带进来
    //（刚体是新建的，build_body 显式清零速度与力）。
    std::vector<std::vector<btTransform>> rest_pose;      // 建模静置态（世界空间）
    std::vector<std::vector<btTransform>> blend_target;   // 目标 = 建世界那一刻的姿态（世界空间）
    std::vector<std::vector<JointBoxBody>> box_bodies;    // 复用：刚体位姿 -> 关节盒快照
    FrameIndex seed_frame = 0;                            // 世界是在哪一帧上被种下的
    bool want_start_snapshot = false;                     // 下一个 end_frame 要取"可见起始帧"的快照

    // 子步数与"这一次跑了多少物理步"住在 Impl 里：预滚（在建世界时跑）与可见帧都往同一个
    // 计数器上加，所以"跑了多少步"只有一个出处，不会有两份会同意的数。
    int substeps = 2;
    long long steps = 0;

    bool built = false;
    bool advanced_this_frame = false;
    // 上一次 begin_frame 之后世界走了几步。"同一帧号再来一次、而世界已经走过"是**必须**重建的
    // 一种情形（世界带着历史，重跑不可能逐位相同）—— 这条判定住在导出预览那条策略里，它读的
    // 就是这一格（见 core/physics_stepper.h 的 PhysicsWorldReadings）。
    long long steps_at_begin_frame = 0;
    // 建这个世界用的那一份**世界输入水印**（profile 身份 + 帧率 + N + dt + 重力 ⊕ 参与实例的身份）。
    // 它取代了"帧号是唯一的失效判据"：帧号只是这件事的一半（时间倒回去了没有），
    // 另一半是"要的世界输入还是不是当初建库的那一份"。策略拿它和"这一次要的那一份"比。
    std::uint64_t built_digest = 0;
    // 世界帧号那一格：世界此刻站在这一个帧号上（has_last_frame 为假 = 世界还没站到任何一帧上）。
    FrameIndex last_frame = 0;
    bool has_last_frame = false;
    std::vector<std::string> warnings;
    std::set<std::string> warned;

    // 析构顺序是**必须显式管**的：btDiscreteDynamicsWorld 的析构会用它的碰撞对象与约束列表，
    // 如果先析构 bodies/constraints 再析构 world，就是「世界握着已经释放的指针」（实测：
    // 成员默认按声明逆序析构，所以这里显式按引用关系倒着拆：世界 → 约束 → 刚体 → 运动状态 → 形状 → 求解器/宽相/分发器。
    void reset_world() {
        world.reset();
        // 世界先走，然后是它握着的那几样：地面 body / 它的运动状态 / 形状 / 过滤器回调（pair cache 里
        // 存着后者的裸指针）。世界本身不再观测它们之后，它们才可以被拆。
        ground_body.reset();
        ground_state.reset();
        ground_shape.reset();
        ground_filter.reset();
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
        rest_pose.clear();
        blend_target.clear();
        box_bodies.clear();
        built = false;
    }

    ~Impl() { reset_world(); }

    void warn_once(const std::string& key, const std::string& message) {
        if (warned.insert(key).second) {
            warnings.push_back(log_line(LogLevel::Warn, message));
        }
    }

    void build(Scene& scene, const PhysicsProfile& profile, PhysicsRunReport& report);
    void build_ground(PhysicsRunReport& report);
    void refresh_bone_poses(Scene& scene);
    void place_kinematic_bodies();
    void capture_blend_target(Scene& scene);
    void apply_blend_pose(double progress);
    void run_preroll(Scene& scene, const PhysicsProfile& profile, PhysicsRunReport& report);
    // 预滚那一程（世界种子的一部分）。它从 build() 里被叫一次，也是公共结构单独交出的一口。
    void preroll(Scene& scene, const PhysicsProfile& profile, PhysicsRunReport& report);
    JointBoxSnapshot current_box_snapshot(Scene& scene);
    void build_body(Scene& scene, const PhysicsProfile& profile, std::size_t model_index, int rigid_body_index,
                    PhysicsRunReport& report);
    void build_joint(Scene& scene, const PhysicsProfile& profile, std::size_t model_index, int joint_index,
                     PhysicsRunReport& report);
    btRigidBody* find_body(std::size_t model_index, int rigid_body_index) const;

    // 这一次**要**的那个世界（水印）：由当前的 profile/N 与场景的参与实例身份算出来。
    // 为什么住在这里：只有步进器同时握着这三样（profile 的那一份副本、当前的 N、场景）。
    // 调用方那一侧的策略也拿它和 built_digest 比（它自己的那一份要从同一个函数算，否则两边
    // 的水印不是同一把尺子）。
    std::uint64_t current_world_digest(const Scene& scene, const PhysicsProfile& profile) const;

    const btTransform& instance_of(std::size_t model) const {
        static const btTransform identity = btTransform::getIdentity();
        return model < instance_world.size() ? instance_world[model] : identity;
    }
    const btTransform& instance_inverse_of(std::size_t model) const {
        static const btTransform identity = btTransform::getIdentity();
        return model < instance_world_inverse.size() ? instance_world_inverse[model] : identity;
    }
};

}  // namespace mmdm
