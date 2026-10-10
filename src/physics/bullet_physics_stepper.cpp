#include "physics/physics_stepper_impl.h"

#include "core/instance_transform.h"
#include "operators/registry.h"   // log_line
#include "physics/math.h"
#include "physics/physics_feasibility.h"
#include "physics/physics_inputs.h"
#include "physics/physics_stepper_factory.h"
#include "physics/physics_text.h"

#include <btBulletDynamicsCommon.h>

#include <algorithm>
#include <cmath>
#include <cstdarg>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <set>
#include <string>

// windows.h（Bullet 的 SIMD/平台头会带进来）把 min/max/fabs 做成了宏，所以本文件不用 std::max/std::fabs。
namespace {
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
}  // namespace

namespace mmdm {
namespace {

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

btTransform instance_bt_transform(const InstanceTransform& transform) {
    const InstanceTransformBasis basis = instance_transform_basis(transform);
    btTransform out;
    out.setBasis(btMatrix3x3(basis.rotation[0], basis.rotation[1], basis.rotation[2], basis.rotation[3],
                             basis.rotation[4], basis.rotation[5], basis.rotation[6], basis.rotation[7],
                             basis.rotation[8]));
    out.setOrigin(to_bt(basis.translation));
    return out;
}

btTransform pose_sample_to_world(const InstanceTransform& transform, const BonePoseSample& sample) {
    btTransform local;
    local.setOrigin(to_bt(sample.position));
    local.setRotation(quaternion_from_vec4(sample.rotation));
    return instance_bt_transform(transform) * local;
}

// 姿态通道里那根骨（模型空间）-> 世界空间。单位实例变换必须**逐位**走旧路径：
// 「乘单位变换再 getRotation()」会把四元数从矩阵里重新提取、再按 length2 归一化一次。
btTransform channel_bone_world(const ModelInstance& model, std::size_t bone) {
    const BonePoseSample& sample = model.pose.bones[bone];
    if (instance_transform_is_identity(model.transform)) {
        btTransform pose;
        pose.setOrigin(to_bt(sample.position));
        pose.setRotation(quaternion_from_vec4(sample.rotation));
        return pose;
    }
    return pose_sample_to_world(model.transform, sample);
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
bool no_ground_red_arm() {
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
bool no_pose_seed_red_arm() {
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
bool no_writeback_gate_red_arm() {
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

    // 隐式地面（每个世界一个，见 build_ground）：形状/运动状态/刚体，外加把它登记成"不参与过滤"的
    // 那个回调 —— 回调住在 pair cache 里（存的是裸指针），所以它的生命期必须不短于世界。
    std::unique_ptr<btStaticPlaneShape> ground_shape;
    std::unique_ptr<btDefaultMotionState> ground_state;
    std::unique_ptr<btRigidBody> ground_body;
    std::unique_ptr<GroundFilterCallback> ground_filter;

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

std::uint64_t BulletPhysicsStepper::Impl::current_world_digest(const Scene& scene,
                                                                  const PhysicsProfile& profile) const {
    // N 用**当前**这一个（水印判的是"现在要建的这个世界"与"当初建的那个世界"是不是同一个）。
    // dt 由 resolve_physics_inputs() 从 profile+N 算出来，不读 step_seconds_ —— 后者会被每个
    // substep 的 context 覆盖（那是"谁请求了哪一步"的账，不是世界输入）。
    return physics_world_digest(resolve_physics_inputs(profile, substeps), scene);
}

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

    // 世界的重力取**交给这个步进器的那一份 profile**（调用方已经把有效重力放进去：工程文件里那一格
    // 优先，没有工程时才由 profile 提供默认值）。
    // 这里**不**写 scene.physics.gravity：那一格是**工程状态**（用户输入），求值不许把它改成"最后一次
    // profile 的重力" —— 那会让工程文件里那一格既不可信也不可编辑。
    world->setGravity(to_bt(profile.gravity));

    btContactSolverInfo& info = world->getSolverInfo();
    info.m_numIterations = profile.solver.iterations;
    info.m_splitImpulse = profile.solver.split_impulse ? 1 : 0;
    info.m_splitImpulsePenetrationThreshold = profile.solver.split_impulse_penetration_threshold;
    info.m_erp = profile.erp;
    info.m_erp2 = profile.erp2;
    // 顺序冲量求解器默认**不**随机化（SOLVER_RANDMIZE_ORDER 不在默认 m_solverMode 里）；
    // 「同一输入连跑两次逐位相同」是硬要求，所以这里显式清掉这个开关（也防将来有人打开）。
    info.m_solverMode &= ~SOLVER_RANDMIZE_ORDER;

    // 隐式地面（世界的一部分，不是任何资产的一部分）建在**所有模型刚体之前**：参考实现也是这个顺序
    //（MMDPhysics::Create 先 addRigidBody(地面)，模型的刚体随后才加），broadphase 里的 proxy 顺序
    // 因此与参考实现一致。
    build_ground(report);

    bone_pose.assign(scene.models.size(), {});
    driven_position.assign(scene.models.size(), {});
    driven_rotation.assign(scene.models.size(), {});
    instance_world.assign(scene.models.size(), btTransform::getIdentity());
    instance_world_inverse.assign(scene.models.size(), btTransform::getIdentity());
    for (std::size_t model = 0; model < scene.models.size(); ++model) {
        instance_world[model] = instance_bt_transform(scene.models[model].transform);
        instance_world_inverse[model] = instance_world[model].inverse();
        const std::size_t bone_count = scene.models[model].skeleton.bones.size();
        bone_pose[model].resize(bone_count);
        driven_position[model].assign(bone_count, 0);
        driven_rotation[model].assign(bone_count, 0);
        for (std::size_t bone = 0; bone < bone_count; ++bone) {
            bone_pose[model][bone] = instance_world[model] *
                                     translation_transform(scene.models[model].skeleton.bones[bone].origin);
        }
    }

    // 预滚开着时，世界**从建模静置态**种下去：bone_pose 刻意留在静置态上（不 refresh），
    // 刚体与关节因此建在静置位形上 —— 关节的参考位形就在那里。目标姿态（建世界那一刻的
    // 姿态）先抓下来，缓动按它插值。预滚关闭时走的是原来那条路（通道姿态直接建世界），逐位不变。
    rest_pose = bone_pose;
    if (no_pose_seed_red_arm()) {
        warn_once("no-pose-seed",
                  "$MMDM_PHYSICS_NO_POSE_SEED=1: this world deliberately does NOT read the pose channel, so the "
                  "pre-roll target is the modeled rest pose and the host bones come from the rest pose + the "
                  "previous write-back (the old second loop). Consequence: the same model/motion/profile now seed "
                  "a DIFFERENT world than a bake does. This switch exists only to give 'probe and bake are the same "
                  "world' a red arm whose two sides are both complete data sets; no production entry point sets it.");
    }
    const bool preroll_on = profile.preroll.blend_steps > 0 || profile.preroll.hold_steps > 0;
    if (preroll_on) {
        capture_blend_target(scene);
    } else {
        refresh_bone_poses(scene);
    }

    for (std::size_t model = 0; model < scene.models.size(); ++model) {
        for (std::size_t index = 0; index < scene.models[model].rigid_bodies.size(); ++index) {
            build_body(scene, profile, model, static_cast<int>(index), report);
        }
    }
    for (std::size_t model = 0; model < scene.models.size(); ++model) {
        for (std::size_t index = 0; index < scene.models[model].joints.size(); ++index) {
            build_joint(scene, profile, model, static_cast<int>(index), report);
        }
    }

    built = true;
    preroll(scene, profile, report);
    want_start_snapshot = true;
}

// 预滚（世界种子的一部分）：profile 说开着才跑混合段 + 保持段，关掉（两段都是 0）时世界就是种子
// 那一刻本身。它是建世界的一步，也是公共结构单独交出的一口 —— 谁要"把世界重新种一遍"都走同一条路。
void BulletPhysicsStepper::Impl::preroll(Scene& scene, const PhysicsProfile& profile,
                                         PhysicsRunReport& report) {
    const bool preroll_on = profile.preroll.blend_steps > 0 || profile.preroll.hold_steps > 0;
    if (preroll_on) {
        run_preroll(scene, profile, report);
        return;
    }
    // 预滚关闭 = 长度 0 + 0：世界就是种子那一刻（刚体摆在建世界那一刻的姿态、速度为零），
    // 所以"预滚结束帧"的快照就是种子本身，而收敛残差是"没跑过"，不是"量到 0"。
    report.settling.blend_steps = 0;
    report.settling.hold_steps = 0;
    report.settling.steps = 0;
    for (const auto& binding : bindings) {
        if (binding->mode != RigidBodyMode::Physics && binding->mode != RigidBodyMode::PhysicsAndBone) {
            continue;
        }
        ++report.settling.dynamic_bodies;
    }
    report.preroll_end.frame = static_cast<long long>(seed_frame);
    report.preroll_end.boxes = current_box_snapshot(scene);
    report.has_preroll_end = true;
}

// 公共结构那一口：预滚是建世界的一步，也可以单独要一次（世界已经建起来、只想重新种一遍）。
void BulletPhysicsStepper::preroll(Scene& scene) { impl_->preroll(scene, seeded_profile(), report_); }

// 隐式地面：**每个物理世界恰好一个**静态平面 body（法线 +Y、constant 0 ⇒ 就是 y = 0 平面），
// 恒等变换、mass 0、localInertia 0 —— 它不来自任何 PMX、任何场景、任何 profile。
//
// 出处（这里是选它、以及选那两组系数的**理由**，逐行对应的参考实现都在本机 vendor 里）：
//   * 形状：.dsh/vendor/saba/src/Saba/Model/MMD/MMDPhysics.cpp:84
//     btStaticPlaneShape(btVector3(0, 1, 0), 0.0f)；:86-87 恒等变换；:89 btDefaultMotionState；
//     :91 btRigidBodyConstructionInfo(0, ...)（mass 0）+ btVector3(0,0,0)（localInertia）；
//     :94 world->addRigidBody(地面)。
//   * 过滤器豁免：同文件 :96-98（MMDFilterCallback 的 m_nonFilterProxy）—— 理由见上面 GroundFilterCallback。
//   * friction = 0.5、restitution = 0：参考实现那一行只给了 mass/motionState/shape/inertia 四项，其余走
//     btRigidBodyConstructionInfo 的构造默认值，而第三方的默认值就在本机源码里：
//     third_party/bullet-2.76/src/BulletDynamics/Dynamics/btRigidBody.h:149 m_friction(btScalar(0.5))、
//     :150 m_restitution(btScalar(0.))。所以这里也**不写**这两个字段，让报告里的数就是从 Bullet 里
//     读回来的那一份（report.implicit_ground 用的是 body->getFriction()/getRestitution()）。
//
// 为什么是"一个世界一个"：一个 BulletPhysicsStepper::Impl 只有一个 btDiscreteDynamicsWorld，而场景里的
// **全部**实例（scene.models）都建在这一个 world 里（build_body 的 addRigidBody 用的是同一个 world）。
// 所以地面属于世界、不属于实例：本函数在 build() 里被调用一次；世界被重建（帧回退 / 重跑，见
// begin_frame 的 world-rewound）时它随整个世界一起从头再来，不会叠层。
void BulletPhysicsStepper::Impl::build_ground(PhysicsRunReport& report) {
    // 反证开关那一跑：整个世界一个地面都不建（开关自己点名，见下面那条 WARN）。它只让世界真的少一个
    // body —— 判据于是必须红，这正是"地面那段代码去掉 ⇒ 刚体掉不下去"那条红臂的可复现版本。
    if (no_ground_red_arm()) {
        warn_once("no-ground",
                  "$MMDM_PHYSICS_NO_GROUND=1: the implicit ground body (the static plane y=0) was deliberately "
                  "NOT added to this world. Consequence: nothing stops a rigid body that leaves its joint box -- "
                  "it keeps falling through y=0. This switch exists only to give the 'a falling body stops at "
                  "y=0' criterion a red arm; no production entry point sets it.");
        return;
    }

    ground_shape = std::make_unique<btStaticPlaneShape>(btVector3(0.0f, 1.0f, 0.0f), 0.0f);
    ground_state = std::make_unique<btDefaultMotionState>(btTransform::getIdentity());
    btRigidBody::btRigidBodyConstructionInfo ground_info(0.0f, ground_state.get(), ground_shape.get(),
                                                         btVector3(0.0f, 0.0f, 0.0f));
    ground_body = std::make_unique<btRigidBody>(ground_info);
    // 单参数那个 addRigidBody：静态体的默认 group/mask（Bullet 的 StaticFilter / AllFilter^StaticFilter）。
    // 这里**不**挑组号 —— "不被任何掩码排除"是下面那个回调负责的，两件事分别有各自的出处。
    world->addRigidBody(ground_body.get());

    ground_filter = std::make_unique<GroundFilterCallback>();
    ground_filter->ground = ground_body->getBroadphaseHandle();
    world->getPairCache()->setOverlapFilterCallback(ground_filter.get());

    const btVector3& plane_normal = ground_shape->getPlaneNormal();
    report.implicit_ground.present = true;
    report.implicit_ground.normal = to_vec3(plane_normal);
    // Bullet 的平面常数约定：normal·x = constant（btConvexPlaneCollisionAlgorithm.cpp:76 就是
    // distance = normal·dot(x) - planeConstant），constant 0 + 法线 +Y ⇒ 平面就是 y = 0。
    report.implicit_ground.offset = ground_shape->getPlaneConstant();
    report.implicit_ground.friction = ground_body->getFriction();
    report.implicit_ground.restitution = ground_body->getRestitution();
    report.implicit_ground.filter_exempt = ground_filter->ground != nullptr;
    if (ground_body->getBroadphaseHandle() != nullptr) {
        report.implicit_ground.collision_group = ground_body->getBroadphaseHandle()->m_collisionFilterGroup;
        report.implicit_ground.collision_mask = ground_body->getBroadphaseHandle()->m_collisionFilterMask;
    }
}

void BulletPhysicsStepper::Impl::place_kinematic_bodies() {
    for (const auto& binding : bindings) {
        if (binding->kinematic_state == nullptr) continue;
        if (binding->bone < 0 || static_cast<std::size_t>(binding->bone) >= bone_pose[binding->model].size()) {
            continue;   // 没有宿主骨（建世界时已警告）：保持刚体自己的初始变换
        }
        const btTransform bone_world = bone_pose[binding->model][static_cast<std::size_t>(binding->bone)];
        binding->kinematic_state->set_world(bone_world * binding->offset);
    }
}

void BulletPhysicsStepper::Impl::capture_blend_target(Scene& scene) {
    blend_target = rest_pose;
    for (std::size_t model = 0; model < scene.models.size() && model < rest_pose.size(); ++model) {
        const ModelInstance& instance = scene.models[model];
        const PoseChannel& channel = instance.pose;
        // 没有姿态通道（physics_probe 这类直接驱动物理世界的调用方）：目标就是静置态，
        // 于是缓动是恒等、预滚只剩下保持段 —— 那正是"世界从静置态起跑"的字面意思。
        // 反证开关让它"看起来也没有通道"，见 no_pose_seed_red_arm()。
        if (no_pose_seed_red_arm() || !channel.aligned(instance.skeleton.bones.size())) continue;
        for (std::size_t bone = 0; bone < rest_pose[model].size() && bone < channel.bones.size(); ++bone) {
            blend_target[model][bone] = channel_bone_world(instance, bone);
        }
    }
}

void BulletPhysicsStepper::Impl::apply_blend_pose(double progress) {
    const btScalar t = static_cast<btScalar>(progress);
    for (std::size_t model = 0; model < bone_pose.size(); ++model) {
        for (std::size_t bone = 0; bone < bone_pose[model].size(); ++bone) {
            const btTransform& from = rest_pose[model][bone];
            const btTransform& to = blend_target[model][bone];
            btTransform pose;
            pose.setOrigin(from.getOrigin().lerp(to.getOrigin(), t));
            pose.setRotation(from.getRotation().slerp(to.getRotation(), t));
            bone_pose[model][bone] = pose;
        }
    }
}

void BulletPhysicsStepper::Impl::run_preroll(Scene& scene, const PhysicsProfile& profile,
                                             PhysicsRunReport& report) {
    const int blend_steps = profile.preroll.blend_steps;
    const int hold_steps = profile.preroll.hold_steps;
    const double dt = profile.step_seconds(substeps > 0 ? substeps : 1);

    std::vector<const BodyBinding*> dynamic;
    for (const auto& binding : bindings) {
        if (binding->mode == RigidBodyMode::Physics || binding->mode == RigidBodyMode::PhysicsAndBone) {
            dynamic.push_back(binding.get());
        }
    }
    std::vector<btVector3> previous(dynamic.size());
    for (std::size_t i = 0; i < dynamic.size(); ++i) {
        previous[i] = dynamic[i]->body->getWorldTransform().getOrigin();
    }

    PhysicsSettlingReport settling;
    settling.blend_steps = blend_steps;
    settling.hold_steps = hold_steps;
    settling.dynamic_bodies = static_cast<int>(dynamic.size());
    const auto step_once = [&]() {
        // 与可见帧同一个固定步长、同一句"显式推进一次"：绝不让 Bullet 走 maxSubSteps 的累加路。
        world->stepSimulation(static_cast<btScalar>(dt), 1, static_cast<btScalar>(dt));
        ++steps;
        report.steps = steps;
        double moved = 0.0;
        for (std::size_t i = 0; i < dynamic.size(); ++i) {
            const btVector3 now = dynamic[i]->body->getWorldTransform().getOrigin();
            moved = max_of(moved, static_cast<double>((now - previous[i]).length()));
            previous[i] = now;
        }
        settling.max_step_displacement =
            max_of(settling.max_step_displacement, static_cast<float>(moved));
    };

    // 混合段：两端速度为零的缓动（s(0) = 0、s(1) = 1、s'(0) = s'(1) = 0），形状固定、不可传参。
    for (int step = 1; step <= blend_steps; ++step) {
        const double t = static_cast<double>(step) / static_cast<double>(blend_steps);
        apply_blend_pose(t * t * (3.0 - 2.0 * t));
        place_kinematic_bodies();
        step_once();
    }
    // 保持段：控制骨完全不动，固定长度、不自动延长。
    for (int step = 0; step < hold_steps; ++step) {
        apply_blend_pose(1.0);
        place_kinematic_bodies();
        step_once();
    }
    apply_blend_pose(1.0);
    place_kinematic_bodies();

    for (const BodyBinding* binding : dynamic) {
        settling.max_linear_velocity =
            max_of(settling.max_linear_velocity, static_cast<float>(binding->body->getLinearVelocity().length()));
        settling.max_angular_velocity = max_of(
            settling.max_angular_velocity, static_cast<float>(binding->body->getAngularVelocity().length()));
    }
    settling.steps = static_cast<long long>(blend_steps) + static_cast<long long>(hold_steps);
    report.settling = settling;
    report.preroll_end.frame = static_cast<long long>(seed_frame);
    report.preroll_end.boxes = current_box_snapshot(scene);
    report.has_preroll_end = true;
}

JointBoxSnapshot BulletPhysicsStepper::Impl::current_box_snapshot(Scene& scene) {
    box_bodies.assign(scene.models.size(), {});
    for (std::size_t model = 0; model < scene.models.size(); ++model) {
        box_bodies[model].assign(scene.models[model].rigid_bodies.size(), JointBoxBody{});
    }
    for (const auto& binding : bindings) {
        if (binding->model >= box_bodies.size()) continue;
        if (binding->rigid_body_index < 0 ||
            static_cast<std::size_t>(binding->rigid_body_index) >= box_bodies[binding->model].size()) {
            continue;
        }
        const btTransform& world = binding->body->getWorldTransform();
        JointBoxBody& entry = box_bodies[binding->model][static_cast<std::size_t>(binding->rigid_body_index)];
        entry.present = true;
        entry.position = to_vec3(world.getOrigin());
        entry.rotation = to_vec4(world.getRotation());
    }
    return joint_box_snapshot(scene, box_bodies);
}

void BulletPhysicsStepper::Impl::refresh_bone_poses(Scene& scene) {
    //    通道里这一帧每根骨的世界变换都是**本帧**的 FK 值（求值器第一遍算全部骨，第二遍才只重算
    //    deform_after_physics 的骨）—— 物理从这里拿宿主骨的本帧姿态，不沿用上一帧写回的姿态。
    for (std::size_t model = 0; model < scene.models.size() && model < bone_pose.size(); ++model) {
        const DeformSkeleton& skeleton = scene.models[model].skeleton;
        const PoseChannel& channel = scene.models[model].pose;
        const bool posed = !no_pose_seed_red_arm() && channel.aligned(skeleton.bones.size());
        for (std::size_t bone = 0; bone < skeleton.bones.size() && bone < bone_pose[model].size(); ++bone) {
            btTransform& pose = bone_pose[model][bone];
            if (posed) {
                // 单位实例变换必须**逐位**走回旧路径：旧代码是 setRotation(通道里的四元数)，
                //   而「乘单位变换再 getRotation()」会把四元数从矩阵里重新提取、再按 length2 归一化一次，
                pose = channel_bone_world(scene.models[model], bone);
                driven_position[model][bone] = 0;   // 通道是本帧的权威：上一帧的写回不延续
                driven_rotation[model][bone] = 0;
            } else {
                if (!driven_position[model][bone]) {
                    pose.setOrigin(to_bt(instance_transform_point(scene.models[model].transform,
                                                                  skeleton.bones[bone].origin)));
                }
                if (!driven_rotation[model][bone]) {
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
        if (!(rb.size.x > 0.0f && rb.size.y >= 0.0f)) {
            warn_once("shape:" + std::to_string(model_index) + ":" + std::to_string(rigid_body_index),
                      label + ": capsule radius must be > 0 and height >= 0, got (" + std::to_string(rb.size.x) +
                          ", " + std::to_string(rb.size.y) +
                          ") -- the rigid body is skipped (same consequence as an invalid sphere).");
            return;
        }
        shape = std::make_unique<btCapsuleShape>(rb.size.x, rb.size.y);
        break;
    case RigidBodyShape::Unknown:
        // 从文件走不到这里：形状字节不是 sphere/box/capsule 时读侧拒绝整份资产（不产出场景），
        // 所以判据该看的是那条拒绝。这里是一条**具名**兜底而不是 catch-all：枚举里有 Unknown，
        // 放它漏过去就会拿空 shape 指针去算转动惯量。
        warn_once("shape:" + std::to_string(model_index) + ":" + std::to_string(rigid_body_index),
                  label + ": unknown shape byte (RigidBodyShape::Unknown) -- the rigid body is skipped. Consequence: "
                          "it does not participate in the simulation at all.");
        return;
    }

    // offset = inverse(骨骼全局变换) * rbMat。骨骼全局变换用**建模姿态**（Bone::origin + 单位旋转），
    // 注意这里的 bone_rest_world 是**静置**：它只是 offset 的基准，**不是**刚体初值。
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
    //   不进 offset —— 单位变换因此与「不乘」逐位相同，纯平移（--model2-offset）也不再改变 offset 的数值。
    const btTransform rb_mat_model = mmd_transform(rb.origin, rb.orientation);
    const btTransform offset = bone_rest_world.inverse() * rb_mat_model;

    // body_world(起始帧) = bone_pose(起始帧) * offset，与模式 0 每帧的摆位（begin_frame 的 kinematic
    // 没有宿主骨、或没有姿态通道（physics_probe 这类直接驱动物理世界的自检调用方）时退回
    const bool have_host_pose =
        rb.bone >= 0 && static_cast<std::size_t>(rb.bone) < model.skeleton.bones.size() &&
        static_cast<std::size_t>(rb.bone) < bone_pose[model_index].size();
    const btTransform rb_mat = have_host_pose ? bone_pose[model_index][static_cast<std::size_t>(rb.bone)] * offset
                                              : instance_of(model_index) * rb_mat_model;
    entry.initial_position = to_vec3(rb_mat.getOrigin());
    entry.initial_rotation = to_vec4(rb_mat.getRotation());

    // 模式 0（跟着骨走）的刚体一律按 0 质量建：它的位姿由动画给，质量对它是没有意义的字段，
    // 所以文件里 mode 0 带一个非零质量不是错误 —— 报告里的 mass 记的是**交给 Bullet 的**那个值。
    btScalar mass = 0.0f;
    if (rb.mode != RigidBodyMode::FollowBone) {
        mass = rb.mass;
    }
    if (rb.mode != RigidBodyMode::FollowBone && !(rb.mass > 0.0f)) {
        warn_once("mass:" + std::to_string(model_index) + ":" + std::to_string(rigid_body_index),
                  label + ": mode is " + entry.mode + " but mass is " + std::to_string(rb.mass) +
                      " -- Bullet treats mass 0 as an immovable body (inverseMass = 0). Consequence: gravity and "
                      "contacts will not move it, so it stays where it was put (only mode 0 is meant to be immovable).");
    }
    btVector3 inertia(0.0f, 0.0f, 0.0f);
    if (mass > 0.0f) {
        shape->calculateLocalInertia(mass, inertia);
    }

    // 只有模式 0（follow bone）是运动学，模式 1/2 由物理算。模式字节不在 0..2 里时读侧拒绝整份资产，
    // 所以这里没有"未知模式"这一支：给它留一个分支就是让代码假装那个状态走得到。
    const bool kinematic = rb.mode == RigidBodyMode::FollowBone;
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

    // 它在这里是为了让「初态 = 该帧动画姿态 + 零速度」在代码里是一个**写明的事实**而不是引擎的默认值 ——
    // 世界会被重建（帧回退 / 同一起始帧重跑，见 begin_frame 的 world-rewound），而"新建"这个前提一旦被
    // 后来的预滚、世界复用或运动状态拷贝打破，少了这一行就会有速度从前一次运行里悄悄带进来，**且无人报错**。
    body->setLinearVelocity(btVector3(0.0f, 0.0f, 0.0f));
    body->setAngularVelocity(btVector3(0.0f, 0.0f, 0.0f));
    body->clearForces();
    entry.initial_linear_velocity = to_vec3(body->getLinearVelocity());
    entry.initial_angular_velocity = to_vec3(body->getAngularVelocity());

    if (kinematic) {
        body->setCollisionFlags(body->getCollisionFlags() | btCollisionObject::CF_KINEMATIC_OBJECT);
    }
    if (profile.sleeping.disable_deactivation) {
        // 注意这里必须包含运动学刚体：btSimulationIslandManager::updateActivationState
        //（btSimulationIslandManager.cpp:194-201）规定「岛里只要有一个 DISABLE_DEACTIVATION 的物体，
        // 整个岛永不休眠」，所以只给动力学刚体关、给支撑它的运动学地面开着，等于岛永远睡不着。
        body->setActivationState(DISABLE_DEACTIVATION);
    }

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

    entry.mass = static_cast<float>(mass);
    entry.linear_damping_effective = body->getLinearDamping();
    entry.angular_damping_effective = body->getAngularDamping();
    entry.friction_effective = body->getFriction();
    entry.restitution_effective = body->getRestitution();

    // 非有限值的具名兜底（报告那一端）：这四个系数是「资产里的值直接交给 Bullet」的那一批，
    // 而本报告对它们只有两条判定 —— 被夹了吗（不等于文件里的值）、合法但极端吗（等于 0）—— 两条
    // 都是**比较**，而 NaN 与任何数的比较都是假：于是非有限值既不点名、也没有一句说法，还顺带让
    // 「被 Bullet 夹了」这种**错**的说法冒出来（NaN 不等于 NaN 为真）。先判有限性，再谈夹取与极端。
    const bool linear_damping_finite = std::isfinite(entry.linear_damping_effective);
    const bool angular_damping_finite = std::isfinite(entry.angular_damping_effective);
    const bool friction_finite = std::isfinite(entry.friction_effective);
    const bool restitution_finite = std::isfinite(entry.restitution_effective);
    const auto name_if_not_finite = [&](const char* field, float value, bool is_finite) {
        if (is_finite) return;
        warn_once("non-finite:" + std::to_string(model_index) + ":" + std::to_string(rigid_body_index) + ":" + field,
                  format_text("%s: the PMX %s is NOT finite (%g) -- it is handed to Bullet as-is, and neither of "
                              "this report's two rules can name it (both are comparisons, and every comparison "
                              "against a non-finite value is false), so this warning is the only thing that says it "
                              "out loud",
                              label.c_str(), field, static_cast<double>(value)));
    };
    name_if_not_finite("friction", entry.friction_file, friction_finite);
    name_if_not_finite("restitution", entry.restitution_file, restitution_finite);
    name_if_not_finite("linear_damping", entry.linear_damping_file, linear_damping_finite);
    name_if_not_finite("angular_damping", entry.angular_damping_file, angular_damping_finite);
    // 夹取判定只对**有限**值有意义：非有限的"有效值"不是被夹出来的（Bullet 的夹取也是比较），
    // 说成"夹到 NaN"是错的。
    const bool linear_clamped = linear_damping_finite && entry.linear_damping_effective != entry.linear_damping_file;
    const bool angular_clamped =
        angular_damping_finite && entry.angular_damping_effective != entry.angular_damping_file;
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

    // 关节的两个 frame 是**资产**的属性，不是「建世界那一刻刚体在哪」的函数：
    //
    //     frame_a = inverse(A 的静置变换) * J        frame_b = inverse(B 的静置变换) * J
    //
    //   MMD/saba 就是这样定义的：saba 在 CreateJoint 里写
    //   frameA = rbA.transform.worldToLocalMatrix * mat，用的正是刚体的**建库（静置）姿态**。
    //
    //   为什么必须这样：这两帧在**刚体各自的局部空间**里的位置决定了限位行（线性行的力臂与
    //   ltd 耦合项）的长度 —— 一个 frame 的平移量就是「关节 origin 到该刚体原点」的距离。若改用
    //   「建世界那一刻刚体的世界变换」反推（旧写法），那个距离会跟着起始帧的姿态跑：把姿态通道
    //   发布进 bone_pose 之后再建世界时，它量的是关节 origin 到**那一刻刚体位置**的距离。
    //   实测的就是这个距离（|frame 的平移|，MMD 单位）。recipe（可在命令行重跑）：取真资产
    //   + lamb-long 第 0 帧、预滚关成 0 + 0（世界才会建在起始帧的姿态上），把 --physics off 的
    //   第 0 帧骨世界矩阵当 bone_pose，按 A_build = bone_pose[宿主骨] * (T(该骨静置原点)^-1 *
    //   A_静置) 算出刚体位置，再量它到关节 origin 的距离：
    //     * 资产静置：69 个关节上 0.135~3.631，其中 しっぽ 那 13 节是 0.247~0.744；
    //     * 世界建在 lamb-long 第 0 帧的姿态上（那一帧把整模平移出 +10.8 z）：2.276~15.553，
    //       しっぽ 那 13 节是 2.276~6.491（最坏 しっぽ１ 6.491）。
    //   零宽限位盒的等式约束在 10 次迭代下
    //   数值上解不动：13 节链逐关节漏、重力荷载沿链累积，尾巴被拉到 y=-220。
    //   「旧写法要不要重查字节」这个问题必须分三类回答，三类都实测过：
    //     * **没有姿态通道**（physics_probe 这类）：bone_pose 就是 T(静置骨原点)，两套 frame
    //       **逐位相同**（T(o)*T(-o) 是精确单位阵，实例变换在比值里精确约掉：
    //       (I*A)^-1 * (I*J) = A^-1 * J）⇒ 产物逐字节不变；
    //     * **有姿态通道、起始姿态 = 静置**：通道里那份姿态本身带浮点噪声（FK 沿层级累加出来的
    //       世界位置与 Bone::origin 差最后一次舍入），两套 frame 差 **0.000959 单位**：206 根骨里
    //       47 根不同、最大骨位差 **0.0698 单位且 120 帧内不增长** ⇒ 产物 sha256 会变，但只有
    //       浮点级后果，**不是**语义差异（同一起始下关节限位残差两边都是 0.310）；
    //     * **起始姿态 ≠ 静置**：两套 frame 差好几个单位（真资产 + lamb-long 上 0.135~3.631 对 2.276~15.553，见上），这才是崩坏。
    //   所以只对**没有姿态通道**那条路径可以承诺逐位不变；有姿态通道的产物要重取。
    //   关节的 origin/orientation 是**资产**数据，本行只读它、不改它。
    const RigidBody& body_a_asset = model.rigid_bodies[static_cast<std::size_t>(joint.rigid_body_a)];
    const RigidBody& body_b_asset = model.rigid_bodies[static_cast<std::size_t>(joint.rigid_body_b)];
    const btTransform joint_rest = mmd_transform(joint.origin, joint.orientation);
    const btTransform frame_a = mmd_transform(body_a_asset.origin, body_a_asset.orientation).inverse() * joint_rest;
    const btTransform frame_b = mmd_transform(body_b_asset.origin, body_b_asset.orientation).inverse() * joint_rest;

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


BulletPhysicsStepper::BulletPhysicsStepper(const PhysicsProfile& profile) : impl_(new Impl()), profile_(profile) {
    impl_->substeps = profile_.substeps;
    step_seconds_ = profile_.step_seconds(impl_->substeps);
    report_.substeps = impl_->substeps;
    report_.step_seconds = step_seconds_;
    // 缺省 = profile 自己那两段：没人调 set_seed_preroll() 时这一份世界与改动之前**逐位相同**。
    seed_preroll_blend_ = profile_.preroll.blend_steps;
    seed_preroll_hold_ = profile_.preroll.hold_steps;
}

BulletPhysicsStepper::~BulletPhysicsStepper() = default;

int BulletPhysicsStepper::substeps() const { return impl_->substeps; }

long long BulletPhysicsStepper::steps() const { return impl_->steps; }

void BulletPhysicsStepper::set_substeps(int substeps) {
    impl_->substeps = substeps > 0 ? substeps : 1;
    step_seconds_ = profile_.step_seconds(impl_->substeps);
    report_.substeps = impl_->substeps;
    report_.step_seconds = step_seconds_;
}

// 这一次建世界带的预滚两段（种子的暂态）。负数一律按 0（"不带"）：长度不是一个可以欠着的账。
void BulletPhysicsStepper::set_seed_preroll(int blend_steps, int hold_steps) {
    seed_preroll_blend_ = blend_steps > 0 ? blend_steps : 0;
    seed_preroll_hold_ = hold_steps > 0 ? hold_steps : 0;
}

// 建世界用的那一份 profile：只有预滚两段换掉。**水印仍然按 profile_ 自己那两段算**（build_world /
// perform_rebuild 里 current_world_digest 用的是 profile_）—— 为什么种子的暂态不进世界输入水印，
// 见 physics/physics_inputs.h 里 physics_inputs_digest_of 的那一段。
PhysicsProfile BulletPhysicsStepper::seeded_profile() const {
    PhysicsProfile seeded = profile_;
    seeded.preroll.blend_steps = seed_preroll_blend_;
    seeded.preroll.hold_steps = seed_preroll_hold_;
    return seeded;
}

void BulletPhysicsStepper::inject_world_inputs(const PhysicsWorldInputSwap& swap) {
    // 注入缝：把"这一次世界真的用的输入"换成另一份。它改的是 profile_ 这一份**副本** ——
    // 建世界的重力与水印里的 profile 身份都从它出发，所以 readings() 交出去的水印就与建库时记下的
    // 那一份不同 ⇒ 调用方那条策略会看到"世界输入换了"并请求重建（判定在它那一侧，不在这里）。
    // 不碰 substeps / step_seconds_：N 那一半走的是生产 API（set_substeps），水印跟着它走。
    if (swap.has_gravity) profile_.gravity = swap.gravity;
    if (swap.has_profile_identity) profile_.name = swap.profile_identity;
}

bool BulletPhysicsStepper::last_frame_advanced() const {
    return impl_ != nullptr && impl_->advanced_this_frame;
}

void BulletPhysicsStepper::build_world(Scene& scene, FrameIndex seed_frame) {
    // 建世界：从 seed_frame 的姿态种下、跑完预滚、速度为零（见 Impl::build 与 preroll）。
    // 水印在 build 之后算：build 只读场景的身份那几格，不会把它算的那一份改掉。
    report_ = PhysicsRunReport{};
    report_.substeps = impl_->substeps;
    report_.step_seconds = step_seconds_;
    impl_->seed_frame = seed_frame;
    // 建世界用的是**有效**那一份（预滚两段 = set_seed_preroll 交下来的那两段）；水印仍然按 profile_
    // 自己那两段算 —— 那两段是 profile 这一份**输入**的属性，不是这一次建法的属性（见 physics_inputs.h）。
    impl_->build(scene, seeded_profile(), report_);
    impl_->built_digest = impl_->current_world_digest(scene, profile_);
}

// 重建真正执行的那一下（把此刻这个世界整个丢掉，按这一次要的世界输入从头再来）。
// 重建的输入只有场景数据与 profile，所以重建本身是确定的；重建之后世界就是"第一次跑"的
// 那个世界（逐位相同的重跑靠这一条）。
void BulletPhysicsStepper::perform_rebuild(Scene& scene, FrameIndex seed_frame,
                                          const PhysicsWorldRebuildNote& note) {
    impl_->reset_world();
    impl_->has_last_frame = false;
    report_ = PhysicsRunReport{};
    report_.substeps = impl_->substeps;
    report_.step_seconds = step_seconds_;
    impl_->steps = 0;
    impl_->seed_frame = seed_frame;
    impl_->build(scene, seeded_profile(), report_);
    impl_->built_digest = impl_->current_world_digest(scene, profile_);
    // 跨层的结论只有这一处来源：GUI 与 eval_probe 读这个标志，**不再**去匹配下面那句散文
    //（重建发生在哪一帧、之前停在哪一帧、是时间倒回去还是输入换了，仍然只在那句散文里）。
    // 「有没有一个旧世界被丢掉」= 这一格的答案：还没有过世界时（第一次建）不是回溯，也没有"输入换了"
    // 这回事 —— 那是**一条显式请求把世界建起来**（重置物理在没有世界的会话上就是这一种）。
    report_.world_rewound = note.previous_frame >= 0;
    if (note.previous_frame < 0) {
        impl_->warn_once(
            "world-first-build",
            format_text("physics world built at frame %d on an explicit request: there was no world before this one,"
                        " so nothing was discarded and no rewind happened (this is a first build, not a rebuild)",
                        static_cast<int>(seed_frame)));
    } else if (seed_frame < note.previous_frame) {
        impl_->warn_once(
            "world-rewound",
            format_text("physics world rewound: evaluate restarted at frame %d but the previous frame was %d, so "
                        "the physics world was rebuilt from its initial state (this pass therefore reproduces a first "
                        "pass over the same frames bit-for-bit; discarding the world state is the whole point of the "
                        "rewind)",
                        static_cast<int>(seed_frame), static_cast<int>(note.previous_frame)));
    } else {
        // 时间**没有**倒回去，是世界输入换了（或同一帧、世界已经走过）。为什么值得单独一句话：
        // 这两件事的修法完全不同 —— 倒回去要重放，输入换了要拿新输入重新种世界。
        impl_->warn_once(
            "world-inputs-changed",
            format_text("physics world rebuilt at frame %d: the world inputs it was built with are not the ones "
                        "asked for now (world inputs 0x%016llx -> 0x%016llx; the frame number did not go "
                        "backwards, it was %d), so the world was discarded and rebuilt from its initial state "
                        "under the new inputs -- this pass therefore reproduces a first pass under them "
                        "bit-for-bit",
                        static_cast<int>(seed_frame),
                        static_cast<unsigned long long>(note.previous_inputs_digest),
                        static_cast<unsigned long long>(note.wanted_inputs_digest),
                        static_cast<int>(note.previous_frame)));
    }
}

void BulletPhysicsStepper::request_rebuild(FrameIndex seed_frame, const PhysicsWorldRebuildNote& note) {
    // 调用方（策略）**显式请求**重建：步进器不自己判"要不要"，它只执行被告知的那个决定。
    //
    // 为什么是"下一次 begin_frame 时执行"而不是立刻执行：世界的种子是**求值器为那一帧发布的姿态**
    // （预滚的目标就从那里取）。立刻重建读到的还是上一帧留在通道里的姿态，于是同一个请求会种出
    // 另一个世界 —— 而那正是逐位重放要消灭的东西。所以请求先记下，等姿态发布完再执行。
    rebuild_pending_ = true;
    rebuild_seed_frame_ = seed_frame;
    rebuild_note_ = note;
}

void BulletPhysicsStepper::reset_world() { impl_->reset_world(); }

void BulletPhysicsStepper::begin_frame(Scene& scene, FrameIndex frame) {
    // 两个"把世界摆好"的分支，都不是「要不要重建」那三条判定：
    //   * 调用方请求了重建（策略判完三条判定之后调的 request_rebuild）⇒ 在这里执行 —— 姿态已经
    //     发布了，种子取的是这一帧的那一份；
    //   * 世界还不存在 ⇒ 建它。这是没有选择的一步：一步都走不了的世界，除了建起来没有第二条路。
    // 谁要是把三条判定搬回这里，同一条缝就有两处答案。
    if (rebuild_pending_) {
        rebuild_pending_ = false;
        perform_rebuild(scene, rebuild_seed_frame_, rebuild_note_);
    } else if (!impl_->built) {
        build_world(scene, frame);
    }
    impl_->last_frame = frame;
    impl_->has_last_frame = true;
    impl_->advanced_this_frame = false;
    impl_->steps_at_begin_frame = impl_->steps;

    impl_->refresh_bone_poses(scene);
    impl_->place_kinematic_bodies();
}

// 反证开关（**只有反证会设它**）：$MMDM_PHYSICS_CONTINUE_RESETS=1 时，「在同一帧上续走」那一条
// 口**先把世界扔掉重建**。为什么要它：这条口的全部意义就是"不重置"，而"不重置"这件事在它自己
// 工作正常时是静默的 —— 没有一条会红的反证，判据就看不出这一口有没有退化成"重置 + 重放"。
// 只认 "1"：别的取值（包括未设置）一律按没设处理。
bool continue_resets_red_arm() {
    static const bool set = [] {
        const char* text = std::getenv("MMDM_PHYSICS_CONTINUE_RESETS");
        return text != nullptr && std::strcmp(text, "1") == 0;
    }();
    return set;
}

void BulletPhysicsStepper::continue_substeps(Scene& scene, int count, double step_seconds) {
    // 「在同一帧上继续走」：世界已经站在它那一帧上，再走 count 个子步并发布。不重置、不换帧、
    // 不改世界帧号那一格 —— 它是"再要一次同一帧"这件事的另一半答案（导出那条路对同一帧重跑
    // 的答案是重建，这一条路的答案是接着走）。
    if (count <= 0) return;   // 一个子步都不走：没有新东西可发布
    if (continue_resets_red_arm()) {
        // 反证专用：把这一口退化成"重置 + 重放"（先把世界扔掉重建，再照常走那 k 个子步），
        // 于是"续走不重置"那条判据当场红。
        const FrameIndex seed = impl_->has_last_frame ? impl_->last_frame : 0;
        PhysicsWorldRebuildNote note;
        note.previous_frame = seed;
        perform_rebuild(scene, seed, note);
    }
    if (!impl_->built) {
        impl_->warn_once("continue-without-world",
                         "continue_substeps() was called before the world was built: there is nothing to continue "
                         "on, so no substep is taken (build_world() first)");
        return;
    }
    const FrameIndex frame = impl_->has_last_frame ? impl_->last_frame : 0;
    for (int index = 0; index < count; ++index) {
        PhysicsStepContext context;
        context.frame = frame;
        context.substep_index = index;
        context.substep_count = count;
        context.step_seconds = step_seconds;
        substep(scene, context);
    }
    end_frame(scene, frame);
}

PhysicsWorldReadings BulletPhysicsStepper::readings() const {
    PhysicsWorldReadings out;
    if (impl_ == nullptr) return out;
    out.has_world = impl_->built;
    out.world_frame = impl_->has_last_frame ? impl_->last_frame : -1;
    out.steps = impl_->steps;
    out.steps_at_frame_begin = impl_->steps_at_begin_frame;
    out.built_inputs_digest = impl_->built_digest;
    return out;
}

void BulletPhysicsStepper::substep(Scene& scene, const PhysicsStepContext& context) {
    if (!impl_->built) {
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

    impl_->substeps = context.substep_count > 0 ? context.substep_count : 1;
    step_seconds_ = context.step_seconds;
    report_.substeps = impl_->substeps;
    report_.step_seconds = step_seconds_;

    // 逐子步**显式**推进，时间恰好等于固定步长：绝不让 Bullet 走 maxSubSteps 那条自我累加的路
    //（saba 的 stepSimulation(time, maxSubSteps, 1/60) 正是本 spec 禁止的写法）。
    //
    // 「推进了多少」由**世界**说：stepSimulation 返回它积分的固定步数，maxSubSteps=1 把它夹到 1。
    // 步长 <= 0 时它会走 0/0 的分支（返回一个未定义的值），所以那一支根本不调用它。
    // 为什么不是 ++steps：请求一步与走了一步是两件事，dt==0 时世界一步都没走，而姿态通道照样
    // 被回写就等于把"没动"当成"动过"——账本要按世界说的记，回写也要跟着它。
    const btScalar dt = static_cast<btScalar>(context.step_seconds);
    int performed = 0;
    if (dt > static_cast<btScalar>(0)) {
        const int reported = impl_->world->stepSimulation(dt, 1, dt);
        performed = reported > 0 ? (reported > 1 ? 1 : reported) : 0;
    }
    impl_->advanced_this_frame = performed > 0;   // 只有世界真的走了，end_frame 才回写姿态通道
    impl_->steps += performed;
    report_.steps = impl_->steps;
}

void BulletPhysicsStepper::end_frame(Scene& scene, FrameIndex frame) {
    if (!impl_->built) return;

    // 本帧走过 substep 才回写姿态通道（advanced 为假时保留 publish_pose() 发布的 FK 姿态）。
    const bool advanced = impl_->advanced_this_frame;
    for (const auto& binding : impl_->bindings) {
        if (!advanced) break;
        if (binding->mode != RigidBodyMode::Physics && binding->mode != RigidBodyMode::PhysicsAndBone) {
            continue;   // 模式 0：骨骼驱动刚体，物理不反向写
        }
        const btTransform body_world = binding->body->getWorldTransform();
        const btTransform bone_world = body_world * binding->inverse_offset;
        if (binding->bone < 0 || static_cast<std::size_t>(binding->bone) >= impl_->bone_pose[binding->model].size()) {
            continue;   // 没有宿主骨可写（建世界时已经警告过）
        }
        const std::size_t bone = static_cast<std::size_t>(binding->bone);
        // 非有限闸门（写回那一端）：回写之前先判"要写进去的那个变换"是不是有限的。
        //
        // 为什么闸门必须在这一处：这段循环是**唯一**一条「刚体 → bone_pose / 姿态通道」的路，
        // 而非有限的刚体变换只能从这里进通道（通道是下一次求值的输入，也是报告与产物的来源）。
        //
        // 闸门做两件事，缺一不可：
        //   ① **点名**：哪一颗刚体、哪一根骨、哪一帧、两侧变换里哪一侧不是有限值（报告/审计正文）；
        //   ② **不写**：姿态通道与 bone_pose 都保留求值器本帧发布的那个有限 FK 姿态，驱动位
        //      （driven_rotation / physics_driven）因此留 0 —— 读通道的人看得见"这一帧这颗刚体
        //      没有写回"，而不是看见一个被别处洗干净的 0。
        //
        // 判的是 bone_world（= 真正写进通道的那一个变换）而不是只判 body_world：写回值是
        // body_world * inverse_offset，**刚体自己的旋转非有限时，乘法会把非有限值带进 bone_world
        // 的位置**（"位置有限、旋转非有限"的刚体也会在这里被抓住）。两个都判，是为了让判词能说清
        // 是哪一侧不干净。
        if (!no_writeback_gate_red_arm() && (!finite_of(body_world) || !finite_of(bone_world))) {
            const ModelInstance& host = scene.models[binding->model];
            const std::string body_name =
                static_cast<std::size_t>(binding->rigid_body_index) < host.rigid_bodies.size()
                    ? host.rigid_bodies[static_cast<std::size_t>(binding->rigid_body_index)].name
                    : std::string("(out of range)");
            const std::string bone_name =
                bone < host.skeleton.bones.size() ? host.skeleton.bones[bone].name : std::string("(out of range)");
            impl_->warn_once(
                "non-finite-writeback:" + std::to_string(binding->model) + ":" +
                    std::to_string(binding->rigid_body_index),
                format_text("non-finite write-back refused at frame %d: model %zu '%s' rigid body %d '%s' (mode %s) "
                            "would have written a non-finite value into bone %zu '%s' of the pose channel -- the "
                            "rigid body's world transform is %s, and the write-back value (body * inverse offset) is "
                            "%s (both halves -- origin and rotation -- are checked). The write-back for this body is "
                            "SKIPPED for this frame: the pose channel and bone_pose keep the finite FK pose the "
                            "evaluator published, and physics_driven stays 0 for that bone, so the non-finite input "
                            "is named here and is NOT passed into the channel",
                            static_cast<int>(frame), binding->model, host.name.c_str(), binding->rigid_body_index,
                            body_name.c_str(), mode_byte_name(binding->mode), bone, bone_name.c_str(),
                            finite_of(body_world) ? "finite" : "NOT finite",
                            finite_of(bone_world) ? "finite" : "NOT finite"));
            continue;
        }
        btTransform& pose = impl_->bone_pose[binding->model][bone];
        pose.setRotation(bone_world.getRotation());
        impl_->driven_rotation[binding->model][bone] = 1;

        //   setOrigin + setRotation(getRotation())：setRotation **会按 length2 再归一化一次**，
        PoseChannel& channel = scene.models[binding->model].pose;
        const bool posed = channel.aligned(impl_->bone_pose[binding->model].size());
        const btTransform in_model = impl_->instance_inverse_of(binding->model) * bone_world;
        btTransform model_bone;
        model_bone.setOrigin(in_model.getOrigin());
        model_bone.setRotation(in_model.getRotation());
        if (binding->mode == RigidBodyMode::Physics) {
            pose.setOrigin(bone_world.getOrigin());
            impl_->driven_position[binding->model][bone] = 1;
            if (posed) channel.bones[bone].position = to_vec3(model_bone.getOrigin());
        }
        // DynamicAndBoneMergeMotionState 就是 btGlobal[3] = global[3]）：通道里的位置是求值发布的
        if (posed) {
            channel.bones[bone].rotation = to_vec4(model_bone.getRotation());
            channel.bones[bone].physics_driven = true;
            // 模式 1 的位置**也**由刚体决定（整根骨的世界姿态是刚体给的）；模式 2 不是：
            //   它的位置来自「物理旋转后的父链」（父骨世界 × 自己的局部平移），所以这一位带着 false
            //   往下走，求值器据此只取旋转、把位置留在骨骼层级上（saba 的 btGlobal[3] = global[3]）。
            channel.bones[bone].physics_position = binding->mode == RigidBodyMode::Physics;
        }
    }
    // 「可见起始帧」的快照：种子帧自己的 N 个子步走完之后的那一瞬间。之后不再覆盖
    //（可见帧号一个都不动，两个快照只在种子那一帧上取）。
    if (impl_->want_start_snapshot) {
        impl_->want_start_snapshot = false;
        report_.start_frame.frame = static_cast<long long>(impl_->seed_frame);
        report_.start_frame.boxes = impl_->current_box_snapshot(scene);
        report_.has_start_frame = true;
    }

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
