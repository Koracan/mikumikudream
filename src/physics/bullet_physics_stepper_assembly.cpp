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


#include "physics/bullet_physics_stepper_internal.h"

namespace mmdm {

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
        instance_world[model] = bullet_stepper_detail::instance_bt_transform(scene.models[model].transform);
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
    if (bullet_stepper_detail::no_pose_seed_red_arm()) {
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
    if (bullet_stepper_detail::no_ground_red_arm()) {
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

    ground_filter = std::make_unique<bullet_stepper_detail::GroundFilterCallback>();
    ground_filter->ground = ground_body->getBroadphaseHandle();
    world->getPairCache()->setOverlapFilterCallback(ground_filter.get());

    const btVector3& plane_normal = ground_shape->getPlaneNormal();
    report.implicit_ground.present = true;
    report.implicit_ground.normal = bullet_stepper_detail::to_vec3(plane_normal);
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
    entry.mode = bullet_stepper_detail::mode_byte_name(rb.mode);
    entry.mode_byte = bullet_stepper_detail::mode_byte(rb.mode);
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
    entry.initial_position = bullet_stepper_detail::to_vec3(rb_mat.getOrigin());
    entry.initial_rotation = bullet_stepper_detail::to_vec4(rb_mat.getRotation());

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
    bullet_stepper_detail::BoneDrivenMotionState* kinematic_state = nullptr;
    if (kinematic) {
        kinematic_states.push_back(std::make_unique<bullet_stepper_detail::BoneDrivenMotionState>());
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
    entry.initial_linear_velocity = bullet_stepper_detail::to_vec3(body->getLinearVelocity());
    entry.initial_angular_velocity = bullet_stepper_detail::to_vec3(body->getAngularVelocity());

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

    auto binding = std::make_unique<bullet_stepper_detail::BodyBinding>();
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
    const JointType spec_type = byte_available ? bullet_stepper_detail::spec_joint_type(joint.type_byte) : JointType::Unknown;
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
            const float linear_stiffness = bullet_stepper_detail::axis_value(joint.linear_stiffness, axis);
            if (linear_stiffness != 0.0f) {
                spring->enableSpring(axis, true);
                spring->setStiffness(axis, linear_stiffness);
            }
            const float angular_stiffness = bullet_stepper_detail::axis_value(joint.angular_stiffness, axis);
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
        const float swing1 = bullet_stepper_detail::max_of(bullet_stepper_detail::abs_of(joint.angular_lower_limit.x), bullet_stepper_detail::abs_of(joint.angular_upper_limit.x));
        const float swing2 = bullet_stepper_detail::max_of(bullet_stepper_detail::abs_of(joint.angular_lower_limit.y), bullet_stepper_detail::abs_of(joint.angular_upper_limit.y));
        const float twist = bullet_stepper_detail::max_of(bullet_stepper_detail::abs_of(joint.angular_lower_limit.z), bullet_stepper_detail::abs_of(joint.angular_upper_limit.z));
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
}  // namespace mmdm
