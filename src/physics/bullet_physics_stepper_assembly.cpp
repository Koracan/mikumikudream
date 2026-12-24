import mmdm.pose;
import mmdm.physics;
import mmdm.text;
#include "physics/physics_stepper_impl.h"

#include "core/sorted_lookup.h"
#include "physics/math.h"
#include "physics/physics_feasibility.h"
#include "physics/physics_inputs.h"
#include "physics/physics_stepper_factory.h"
#include "physics/physics_warning.h"

#include <btBulletDynamicsCommon.h>
#include <BulletCollision/NarrowPhaseCollision/btVoronoiSimplexSolver.h>

#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <cstring>
#include <set>
#include <stdexcept>
#include <string>
#include <string_view>

#include "physics/bullet_physics_stepper_internal.h"

namespace mmdm {

btRigidBody *BulletPhysicsStepper::Impl::find_body(std::size_t model_index, int rigid_body_index) const {
    for (const auto &binding : bindings) {
        if (binding->model == model_index && binding->rigid_body_index == rigid_body_index) {
            return binding->body;
        }
    }
    return nullptr;
}

namespace {

// The stock constructor leaves the simplex buffers and cached result unset; degenerate GJK paths can read them.
void initialize_simplex_solver(btVoronoiSimplexSolver &simplex) {
    simplex.reset();
    for (int i = 0; i < VORONOI_SIMPLEX_MAX_VERTS; ++i) {
        simplex.m_simplexVectorW[i].setValue(0.0f, 0.0f, 0.0f);
        simplex.m_simplexPointsP[i].setValue(0.0f, 0.0f, 0.0f);
        simplex.m_simplexPointsQ[i].setValue(0.0f, 0.0f, 0.0f);
    }
    simplex.m_cachedP1.setValue(0.0f, 0.0f, 0.0f);
    simplex.m_cachedP2.setValue(0.0f, 0.0f, 0.0f);
    simplex.m_cachedV.setValue(0.0f, 0.0f, 0.0f);
    simplex.m_cachedBC.m_closestPointOnSimplex.setValue(0.0f, 0.0f, 0.0f);
    simplex.m_cachedBC.m_usedVertices.unused1 = false;
    simplex.m_cachedBC.m_usedVertices.unused2 = false;
    simplex.m_cachedBC.m_usedVertices.unused3 = false;
    simplex.m_cachedBC.m_usedVertices.unused4 = false;
}

constexpr const char *kLinearDampingWiped =
    "applyDamping multiplies the linear velocity by pow(1-1, dt) = 0 every step, and it runs right after gravity has "
    "been integrated for that step (btDiscreteDynamicsWorld::predictUnconstraintMotion -> integrateVelocities then "
    "applyDamping), so this body's linear velocity is wiped to zero on every step: it cannot fall, slide or coast, and "
    "it can only move if something else pushes it inside the same step (it still collides and can push other bodies).";
constexpr const char *kLinearDampingRemoved =
    "pow(1-0, dt) = 1, so there is no damping at all: the requested damping has no effect and the body stays undamped "
    "(the low-speed rule that compares |v| against the damping value also stops firing because the threshold became 0).";
constexpr const char *kAngularDampingWiped =
    "applyDamping multiplies the angular velocity by pow(1-1, dt) = 0 every step, so this body's angular velocity is "
    "forced to zero on every step: it cannot keep spinning -- no rolling, no coasting, it can only translate. "
    "(Measured caveat, measured on this build: within a single step a contact or constraint impulse can still set the "
    "angular velocity, so a body can be *rotated* by whatever it hits -- a box tilted 30 degrees with its angular "
    "damping clamped from 2 to 1 still tips flat on the ground -- but the spin is never carried across a step.)";
constexpr const char *kAngularDampingRemoved =
    "pow(1-0, dt) = 1, so there is no angular damping at all: the requested value has no effect and the body spins "
    "undamped.";

void write_body_label(TextBuilder &out, std::size_t model_index, const ModelAsset &model, int rigid_body_index) {
    const RigidBody &rb = model.rigid_bodies[static_cast<std::size_t>(rigid_body_index)];
    out.literal("model ")
        .integer(static_cast<long long>(model_index))
        .literal(" '")
        .literal(model.name)
        .literal("' rigid body ")
        .integer(rigid_body_index)
        .literal(" '")
        .literal(rb.name.empty() ? std::string_view(rb.name_en) : std::string_view(rb.name))
        .literal("'");
}

void write_joint_label(TextBuilder &out, std::size_t model_index, const ModelAsset &model, int joint_index) {
    const Joint &joint = model.joints[static_cast<std::size_t>(joint_index)];
    out.literal("model ")
        .integer(static_cast<long long>(model_index))
        .literal(" '")
        .literal(model.name)
        .literal("' joint ")
        .integer(joint_index)
        .literal(" '")
        .literal(joint.name.empty() ? std::string_view(joint.name_en) : std::string_view(joint.name))
        .literal("'");
}

}

void BulletPhysicsStepper::Impl::create_world(const PhysicsProfile &profile, const Vec3 &gravity,
                                              PhysicsRunReport &report) {
    if (!pool_storage)
        pool_storage = std::make_unique<btDefaultCollisionConfiguration>();
    btDefaultCollisionConstructionInfo construction;
    construction.m_persistentManifoldPool = pool_storage->getPersistentManifoldPool();
    construction.m_collisionAlgorithmPool = pool_storage->getCollisionAlgorithmPool();
    config = std::make_unique<btDefaultCollisionConfiguration>(construction);
    initialize_simplex_solver(*config->getSimplexSolver());
    dispatcher = std::make_unique<btCollisionDispatcher>(config.get());
    broadphase = std::make_unique<btDbvtBroadphase>();
    solver = std::make_unique<btSequentialImpulseConstraintSolver>();
    world = std::make_unique<btDiscreteDynamicsWorld>(dispatcher.get(), broadphase.get(), solver.get(), config.get());
    world->setGravity(to_bt(gravity));
    btContactSolverInfo &info = world->getSolverInfo();
    info.m_numIterations = profile.solver.iterations;
    info.m_splitImpulse = profile.solver.split_impulse ? 1 : 0;
    info.m_splitImpulsePenetrationThreshold = profile.solver.split_impulse_penetration_threshold;
    info.m_erp = profile.erp;
    info.m_erp2 = profile.erp2;
    info.m_solverMode &= ~SOLVER_RANDMIZE_ORDER;
    build_ground(report);
}

void BulletPhysicsStepper::Impl::init_bone_storage(const std::vector<PhysicsModelSource> &models) {
    bone_pose.assign(models.size(), {});
    driven_position.assign(models.size(), {});
    driven_rotation.assign(models.size(), {});
    for (std::size_t model = 0; model < models.size(); ++model) {
        const std::size_t bone_count = models[model].asset->skeleton.bones.size();
        bone_pose[model].resize(bone_count);
        driven_position[model].assign(bone_count, 0);
        driven_rotation[model].assign(bone_count, 0);
        for (std::size_t bone = 0; bone < bone_count; ++bone)
            bone_pose[model][bone] = translation_transform(models[model].asset->skeleton.bones[bone].origin);
    }
    rest_pose = bone_pose;
}

void BulletPhysicsStepper::Impl::build(const std::vector<PhysicsModelSource> &models, const PoseSet &poses,
                                       const PhysicsProfile &profile, const Vec3 &gravity, PhysicsRunReport &report) {
    reset_scratch();
    current_state.reset();
    initial_rows.clear();
    preroll_end_recorded = false;
    preroll_end_boxes = JointBoxSnapshot{};
    start_frame_recorded = false;
    start_frame_boxes = JointBoxSnapshot{};
    steps = 0;
    has_last_frame = false;
    advanced_this_frame = false;
    steps_at_begin_frame = 0;
    body_rows_dirty = true;
    joint_rows_dirty = true;
    create_world(profile, gravity, report);
    init_bone_storage(models);

    //   The pose every bone rests at, moved by the start this world was given: a standing start moves the whole rest
    //   pose by that model's own reference frame, a start-frame start publishes the channel's poses, and a rest start
    //   keeps the pose it already has. What a write-back then reads as "what pose should this bone be" is this copy and
    //   never the asset again.
    const bool preroll_on = profile.preroll.is_on();
    if (preroll_on) {
        seed_by_preroll_start(models, poses, profile.preroll.seed);
        rest_pose = bone_pose;
        capture_blend_target(models, poses);
    } else {
        // Seeded whole: what this world drives is not known until its bodies are built.
        seed_bone_poses(models, poses);
    }

    for (std::size_t model = 0; model < models.size(); ++model) {
        for (std::size_t index = 0; index < models[model].asset->rigid_bodies.size(); ++index) {
            build_body(models, profile, model, static_cast<int>(index));
        }
    }
    initial_rows.reserve(bindings.size());
    for (const std::unique_ptr<bullet_stepper_detail::BodyBinding> &binding : bindings)
        initial_rows.push_back(binding->row);
    for (std::size_t model = 0; model < models.size(); ++model) {
        for (std::size_t index = 0; index < models[model].asset->joints.size(); ++index) {
            build_joint(models, profile, model, static_cast<int>(index));
        }
    }

    build_host_index();

    built = true;
    ++world_builds;
    preroll(models, profile, report);
    built_digest = current_world_digest(models, profile, gravity);
    current_state = capture_state(report.settling, -1, steps, steps);
}

void BulletPhysicsStepper::Impl::build_frame(const std::vector<PhysicsModelSource> &models, const PoseSet &poses,
                                             const PhysicsProfile &profile, const Vec3 &gravity, const WorldState &base,
                                             PhysicsRunReport &report) {
    reset_scratch();
    body_rows_dirty = true;
    joint_rows_dirty = true;
    create_world(profile, gravity, report);
    init_bone_storage(models);
    for (std::size_t model = 0; model < models.size(); ++model) {
        for (std::size_t index = 0; index < models[model].asset->rigid_bodies.size(); ++index)
            build_body(models, profile, model, static_cast<int>(index));
    }
    if (base.bodies().size() != bindings.size())
        throw std::logic_error("physics continuation state does not match the model table's rigid body bindings");
    for (std::size_t index = 0; index < bindings.size(); ++index)
        apply_body_state(*bindings[index], base.bodies()[index]);
    if (initial_rows.size() != bindings.size()) {
        initial_rows.resize(bindings.size());
        for (std::size_t index = 0; index < bindings.size(); ++index) {
            bullet_stepper_detail::BodyRowSeed row = bindings[index]->row;
            if (index < base.bodies().size()) {
                const PhysicsBodySnapshot &entry = base.bodies()[index];
                const btTransform world = bullet_stepper_detail::to_transform(entry.world);
                row.position = bullet_stepper_detail::to_vec3(world.getOrigin());
                row.rotation = bullet_stepper_detail::to_vec4(world.getRotation());
                row.linear_velocity = entry.linear_velocity;
                row.angular_velocity = entry.angular_velocity;
            }
            initial_rows[index] = row;
        }
    }
    for (std::size_t index = 0; index < bindings.size(); ++index)
        bindings[index]->row = initial_rows[index];
    for (std::size_t model = 0; model < models.size(); ++model) {
        for (std::size_t index = 0; index < models[model].asset->joints.size(); ++index)
            build_joint(models, profile, model, static_cast<int>(index));
    }
    build_host_index();
    built = true;
    ++world_builds;
    steps = base.steps();
    steps_at_begin_frame = base.steps_at_frame_begin();
    advanced_this_frame = false;
    report.settling = base.settling();
    report.steps = steps;
    report.warnings = warnings;
    restore_metadata(base);
    built_digest = current_world_digest(models, profile, gravity);
}

// 静态刚体不写 friction/restitution，让 Bullet 用默认 0.5/0（报告里的数必须从 Bullet 读）。

void BulletPhysicsStepper::Impl::build_ground(PhysicsRunReport &report) {
    ground_shape = std::make_unique<btStaticPlaneShape>(btVector3(0.0f, 1.0f, 0.0f), 0.0f);
    ground_state = std::make_unique<btDefaultMotionState>(btTransform::getIdentity());
    btRigidBody::btRigidBodyConstructionInfo ground_info(0.0f, ground_state.get(), ground_shape.get(),
                                                         btVector3(0.0f, 0.0f, 0.0f));
    ground_body = std::make_unique<btRigidBody>(ground_info);
    world->addRigidBody(ground_body.get());

    ground_filter = std::make_unique<bullet_stepper_detail::GroundFilterCallback>();
    ground_filter->ground = ground_body->getBroadphaseHandle();
    world->getPairCache()->setOverlapFilterCallback(ground_filter.get());

    const btVector3 &plane_normal = ground_shape->getPlaneNormal();
    report.implicit_ground.present = true;
    report.implicit_ground.normal = bullet_stepper_detail::to_vec3(plane_normal);
    report.implicit_ground.offset = ground_shape->getPlaneConstant();
    report.implicit_ground.friction = ground_body->getFriction();
    report.implicit_ground.restitution = ground_body->getRestitution();
    report.implicit_ground.filter_exempt = ground_filter->ground != nullptr;
    if (ground_body->getBroadphaseHandle() != nullptr) {
        report.implicit_ground.collision_group = ground_body->getBroadphaseHandle()->m_collisionFilterGroup;
        report.implicit_ground.collision_mask = ground_body->getBroadphaseHandle()->m_collisionFilterMask;
    }
}

void BulletPhysicsStepper::Impl::build_host_index() {
    host_bones.assign(bone_pose.size(), {});
    model_holds_bodies.assign(bone_pose.size(), 0);
    kinematic_bindings.clear();
    writeback_bindings.clear();
    for (const std::unique_ptr<bullet_stepper_detail::BodyBinding> &binding : bindings) {
        if (binding->kinematic_state != nullptr)
            kinematic_bindings.push_back(binding.get());
        if (binding->mode == RigidBodyMode::Physics || binding->mode == RigidBodyMode::PhysicsAndBone)
            writeback_bindings.push_back(binding.get());
        if (binding->model >= host_bones.size())
            continue;
        model_holds_bodies[binding->model] = 1;
        if (binding->bone >= 0 && static_cast<std::size_t>(binding->bone) < bone_pose[binding->model].size())
            host_bones[binding->model].push_back(static_cast<BoneIndex>(binding->bone));
    }
    for (std::vector<BoneIndex> &bones : host_bones) {
        std::sort(bones.begin(), bones.end());
        bones.erase(std::unique(bones.begin(), bones.end()), bones.end());
    }
    bones_touched = 0;
    models_skipped = 0;
    for (std::size_t model = 0; model < host_bones.size(); ++model) {
        if (!model_holds_bodies[model]) {
            ++models_skipped;
            continue;
        }
        bones_touched += static_cast<long long>(host_bones[model].size());
    }
}

bool BulletPhysicsStepper::Impl::channel_poses_model(const std::vector<PhysicsModelSource> &models,
                                                     const PoseSet &poses, std::size_t model) const {
    if (model >= models.size() || model >= bone_pose.size() || model >= poses.size())
        return false;
    return poses.at(model).aligned(models[model].asset->skeleton.bones.size());
}

bool BulletPhysicsStepper::Impl::is_a_host_bone(std::size_t model, std::size_t bone) const {
    if (model >= host_bones.size())
        return false;
    const std::vector<BoneIndex> &bones = host_bones[model];
    return sorted_contains(bones.data(), bones.size(), static_cast<BoneIndex>(bone));
}

void BulletPhysicsStepper::Impl::build_body(const std::vector<PhysicsModelSource> &models,
                                            const PhysicsProfile &profile, std::size_t model_index,
                                            int rigid_body_index) {
    const ModelAsset &model = *models[model_index].asset;
    const std::size_t index = static_cast<std::size_t>(rigid_body_index);
    const RigidBody &rb = model.rigid_bodies[index];

    std::unique_ptr<btCollisionShape> shape;
    switch (rb.shape) {
    case RigidBodyShape::Sphere:
        if (!(rb.size.x > 0.0f)) {
            warn_once(WarningKey::body(WarningKind::BodyShapeSkipped, model_index, rigid_body_index),
                      [&](TextBuilder &out) {
                          write_body_label(out, model_index, model, rigid_body_index);
                          out.literal(": sphere radius must be > 0, got ")
                              .number(rb.size.x)
                              .literal(" -- the rigid body is skipped. Consequence: it cannot collide or be driven; "
                                       "if other bodies/joints referenced it, those joints are skipped too.");
                      });
            return;
        }
        shape = std::make_unique<btSphereShape>(rb.size.x);
        break;
    case RigidBodyShape::Box:
        if (!(rb.size.x >= 0.0f && rb.size.y >= 0.0f && rb.size.z >= 0.0f)) {
            warn_once(WarningKey::body(WarningKind::BodyShapeSkipped, model_index, rigid_body_index),
                      [&](TextBuilder &out) {
                          write_body_label(out, model_index, model, rigid_body_index);
                          out.literal(": box half extents must not be negative, got (")
                              .number(rb.size.x)
                              .literal(", ")
                              .number(rb.size.y)
                              .literal(", ")
                              .number(rb.size.z)
                              .literal(") -- the rigid body is skipped (same consequence as an invalid sphere).");
                      });
            return;
        }
        if (rb.size.x == 0.0f || rb.size.y == 0.0f || rb.size.z == 0.0f) {
            warn_once(WarningKey::body(WarningKind::BoxDegenerate, model_index, rigid_body_index),
                      [&](TextBuilder &out) {
                          write_body_label(out, model_index, model, rigid_body_index);
                          out.literal(": box half extents (")
                              .number(rb.size.x)
                              .literal(", ")
                              .number(rb.size.y)
                              .literal(", ")
                              .number(rb.size.z)
                              .literal(") contain a zero: the box is degenerate (zero thickness). It is built as-is "
                                       "(like saba) instead of being dropped. Consequence: the inertia about that "
                                       "axis is 0 (the body cannot rotate about it) and contacts against a "
                                       "zero-thickness convex shape are likely to be unreliable.");
                      });
        }
        shape = std::make_unique<btBoxShape>(to_bt(rb.size));
        break;
    case RigidBodyShape::Capsule:
        if (!(rb.size.x > 0.0f && rb.size.y >= 0.0f)) {
            warn_once(WarningKey::body(WarningKind::BodyShapeSkipped, model_index, rigid_body_index),
                      [&](TextBuilder &out) {
                          write_body_label(out, model_index, model, rigid_body_index);
                          out.literal(": capsule radius must be > 0 and height >= 0, got (")
                              .number(rb.size.x)
                              .literal(", ")
                              .number(rb.size.y)
                              .literal(") -- the rigid body is skipped (same consequence as an invalid sphere).");
                      });
            return;
        }
        shape = std::make_unique<btCapsuleShape>(rb.size.x, rb.size.y);
        break;
    case RigidBodyShape::Unknown:
        warn_once(WarningKey::body(WarningKind::BodyShapeSkipped, model_index, rigid_body_index),
                  [&](TextBuilder &out) {
                      write_body_label(out, model_index, model, rigid_body_index);
                      out.literal(": unknown shape byte (RigidBodyShape::Unknown) -- the rigid body is skipped. "
                                  "Consequence: it does not participate in the simulation at all.");
                  });
        return;
    }

    btTransform bone_rest_world;
    if (rb.bone >= 0 && static_cast<std::size_t>(rb.bone) < model.skeleton.bones.size()) {
        bone_rest_world = translation_transform(model.skeleton.bones[static_cast<std::size_t>(rb.bone)].origin);
    } else {
        bone_rest_world = translation_transform(rb.origin);
        warn_once(WarningKey::body(WarningKind::HostBoneMissing, model_index, rigid_body_index), [&](TextBuilder &out) {
            write_body_label(out, model_index, model, rigid_body_index);
            out.literal(": host bone index ")
                .integer(rb.bone)
                .literal(" is out of range -- treated as 'no host bone': the rigid body's own origin is "
                         "used as the bone pose, and there is nowhere to write the physics result back. "
                         "Consequence: mode-1/2 results for this body are visible in the physics report "
                         "but not in the deform skeleton.");
        });
    }
    const btTransform rb_mat_model = mmd_transform(rb.origin, rb.orientation);
    const btTransform offset = bone_rest_world.inverse() * rb_mat_model;

    const bool have_host_pose = rb.bone >= 0 && static_cast<std::size_t>(rb.bone) < model.skeleton.bones.size() &&
                                static_cast<std::size_t>(rb.bone) < bone_pose[model_index].size();
    const btTransform rb_mat =
        have_host_pose ? bone_pose[model_index][static_cast<std::size_t>(rb.bone)] * offset : rb_mat_model;
    bullet_stepper_detail::BodyRowSeed row;
    row.position = bullet_stepper_detail::to_vec3(rb_mat.getOrigin());
    row.rotation = bullet_stepper_detail::to_vec4(rb_mat.getRotation());

    btScalar mass = 0.0f;
    if (rb.mode != RigidBodyMode::FollowBone) {
        mass = rb.mass;
    }
    if (rb.mode != RigidBodyMode::FollowBone && !(rb.mass > 0.0f)) {
        warn_once(WarningKey::body(WarningKind::MassNotPositive, model_index, rigid_body_index), [&](TextBuilder &out) {
            write_body_label(out, model_index, model, rigid_body_index);
            out.literal(": mode is ")
                .literal(bullet_stepper_detail::mode_byte_name(rb.mode))
                .literal(" but mass is ")
                .number(rb.mass)
                .literal(" -- Bullet treats mass 0 as an immovable body (inverseMass = 0). Consequence: "
                         "gravity and contacts will not move it, so it stays where it was put (only mode "
                         "0 is meant to be immovable).");
        });
    }
    btVector3 inertia(0.0f, 0.0f, 0.0f);
    if (mass > 0.0f) {
        shape->calculateLocalInertia(mass, inertia);
    }

    const bool kinematic = rb.mode == RigidBodyMode::FollowBone;
    btMotionState *motion_state = nullptr;
    bullet_stepper_detail::BoneDrivenMotionState *kinematic_state = nullptr;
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
    btRigidBody *body = bodies.back().get();
    shapes.push_back(std::move(shape));

    body->setLinearVelocity(btVector3(0.0f, 0.0f, 0.0f));
    body->setAngularVelocity(btVector3(0.0f, 0.0f, 0.0f));
    body->clearForces();
    row.linear_velocity = bullet_stepper_detail::to_vec3(body->getLinearVelocity());
    row.angular_velocity = bullet_stepper_detail::to_vec3(body->getAngularVelocity());

    if (kinematic) {
        body->setCollisionFlags(body->getCollisionFlags() | btCollisionObject::CF_KINEMATIC_OBJECT);
    }
    if (profile.sleeping.disable_deactivation) {
        body->setActivationState(DISABLE_DEACTIVATION);
    }

    int group = rb.collision_group;
    if (group < 0 || group > 15) {
        warn_once(WarningKey::body(WarningKind::CollisionGroupOutOfRange, model_index, rigid_body_index),
                  [&](TextBuilder &out) {
                      write_body_label(out, model_index, model, rigid_body_index);
                      out.literal(": collision group ")
                          .integer(group)
                          .literal(" is outside 0..15 (PMX has 16 groups) -- using group ")
                          .integer(group & 15)
                          .literal(". Consequence: the body may collide with the wrong set of bodies.");
                  });
        group &= 15;
    }
    if (rb.collision_mask == 0) {
        warn_once(WarningKey::body(WarningKind::CollisionMaskEmpty, model_index, rigid_body_index),
                  [&](TextBuilder &out) {
                      write_body_label(out, model_index, model, rigid_body_index);
                      out.literal(": collision mask is 0. With Bullet/saba semantics (mask = the set of groups this "
                                  "body may collide with) the body collides with nothing and will pass through "
                                  "everything. Consequence: no contacts are generated for it.");
                  });
    }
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
    row.mass = static_cast<float>(mass);
    binding->row = row;
    bindings.push_back(std::move(binding));

    const float linear_damping_effective = body->getLinearDamping();
    const float angular_damping_effective = body->getAngularDamping();
    const float friction_effective = body->getFriction();
    const float restitution_effective = body->getRestitution();

    const bool linear_damping_finite = std::isfinite(linear_damping_effective);
    const bool angular_damping_finite = std::isfinite(angular_damping_effective);
    const bool friction_finite = std::isfinite(friction_effective);
    const bool restitution_finite = std::isfinite(restitution_effective);
    const auto warn_if_not_finite = [&](WarningKind kind, const char *field, float value, bool is_finite) {
        if (is_finite)
            return;
        warn_once(WarningKey::body(kind, model_index, rigid_body_index), [&](TextBuilder &out) {
            write_body_label(out, model_index, model, rigid_body_index);
            out.literal(": the PMX ")
                .literal(field)
                .literal(" is NOT finite (")
                .literal(std::isnan(value) ? "nan" : (value > 0.0f ? "inf" : "-inf"))
                .literal(") -- it is handed to Bullet as-is, and neither of this report's two rules can name it "
                         "(both are comparisons, and every comparison against a non-finite value is false), so this "
                         "warning is the only thing that says it out loud");
        });
    };
    warn_if_not_finite(WarningKind::FrictionNotFinite, "friction", rb.friction, friction_finite);
    warn_if_not_finite(WarningKind::RestitutionNotFinite, "restitution", rb.restitution, restitution_finite);
    warn_if_not_finite(WarningKind::LinearDampingNotFinite, "linear_damping", rb.linear_damping, linear_damping_finite);
    warn_if_not_finite(WarningKind::AngularDampingNotFinite, "angular_damping", rb.angular_damping,
                       angular_damping_finite);
    const bool linear_clamped = linear_damping_finite && linear_damping_effective != rb.linear_damping;
    const bool angular_clamped = angular_damping_finite && angular_damping_effective != rb.angular_damping;
    if (linear_clamped) {
        warn_once(WarningKey::body(WarningKind::LinearDampingClamped, model_index, rigid_body_index),
                  [&](TextBuilder &out) {
                      write_body_label(out, model_index, model, rigid_body_index);
                      out.literal(": PMX linear damping ")
                          .number(rb.linear_damping)
                          .literal(" is out of range and Bullet 2.76 clamps it to ")
                          .number(linear_damping_effective)
                          .literal(" (btRigidBody::setDamping, btRigidBody.cpp:149-153). Consequence: ")
                          .literal(linear_damping_effective >= 1.0f ? kLinearDampingWiped : kLinearDampingRemoved);
                  });
    }
    if (angular_clamped) {
        warn_once(WarningKey::body(WarningKind::AngularDampingClamped, model_index, rigid_body_index),
                  [&](TextBuilder &out) {
                      write_body_label(out, model_index, model, rigid_body_index);
                      out.literal(": PMX angular damping ")
                          .number(rb.angular_damping)
                          .literal(" is out of range and Bullet 2.76 clamps it to ")
                          .number(angular_damping_effective)
                          .literal(" (btRigidBody::setDamping, btRigidBody.cpp:149-153). Consequence: ")
                          .literal(angular_damping_effective >= 1.0f ? kAngularDampingWiped : kAngularDampingRemoved);
                  });
    }
}

void BulletPhysicsStepper::Impl::build_joint(const std::vector<PhysicsModelSource> &models,
                                             const PhysicsProfile &profile, std::size_t model_index, int joint_index) {
    const ModelAsset &model = *models[model_index].asset;
    const Joint &joint = model.joints[static_cast<std::size_t>(joint_index)];
    const bullet_stepper_detail::JointRowShape row = bullet_stepper_detail::row_of_a_joint(joint);

    if (joint.rigid_body_a < 0 || joint.rigid_body_b < 0 || joint.rigid_body_a == joint.rigid_body_b) {
        warn_once(WarningKey::joint(WarningKind::JointPairInvalid, model_index, joint_index), [&](TextBuilder &out) {
            write_joint_label(out, model_index, model, joint_index);
            out.literal(": rigid body A/B are ")
                .integer(joint.rigid_body_a)
                .literal("/")
                .integer(joint.rigid_body_b)
                .literal(" (must be two different valid indices) -- the joint is skipped. Consequence: the "
                         "two bodies are unconstrained and drift apart.");
        });
        return;
    }
    btRigidBody *body_a = find_body(model_index, joint.rigid_body_a);
    btRigidBody *body_b = find_body(model_index, joint.rigid_body_b);
    if (body_a == nullptr || body_b == nullptr) {
        warn_once(WarningKey::joint(WarningKind::JointBodySkipped, model_index, joint_index), [&](TextBuilder &out) {
            write_joint_label(out, model_index, model, joint_index);
            out.literal(": one of the referenced rigid bodies was skipped earlier (invalid shape) -- the "
                        "joint is skipped. Consequence: the pair is unconstrained.");
        });
        return;
    }

    const RigidBody &body_a_asset = model.rigid_bodies[static_cast<std::size_t>(joint.rigid_body_a)];
    const RigidBody &body_b_asset = model.rigid_bodies[static_cast<std::size_t>(joint.rigid_body_b)];
    const btTransform joint_rest = mmd_transform(joint.origin, joint.orientation);
    const btTransform frame_a = mmd_transform(body_a_asset.origin, body_a_asset.orientation).inverse() * joint_rest;
    const btTransform frame_b = mmd_transform(body_b_asset.origin, body_b_asset.orientation).inverse() * joint_rest;

    const bool byte_available = joint.type_byte >= 0 && joint.type_byte <= 5;
    const JointType spec_type =
        byte_available ? bullet_stepper_detail::spec_joint_type(joint.type_byte) : JointType::Unknown;
    if (byte_available && spec_type != joint.type) {
        warn_once(WarningKey::joint(WarningKind::JointTypeMismatch, model_index, joint_index), [&](TextBuilder &out) {
            write_joint_label(out, model_index, model, joint_index);
            out.literal(": the type byte ")
                .integer(joint.type_byte)
                .literal(" means ")
                .literal(joint_type_name(spec_type))
                .literal(" per the PMX spec, but the semantic reading (ticket 03) says ")
                .literal(joint_type_name(joint.type))
                .literal("; using the PMX spec meaning (the byte is what the file says).");
        });
    }

    if (!byte_available) {
        warn_once(WarningKey::joint(WarningKind::JointTypeFallback, model_index, joint_index), [&](TextBuilder &out) {
            write_joint_label(out, model_index, model, joint_index);
            out.literal(": PMX joint type byte is unavailable (byte ")
                .integer(joint.type_byte)
                .literal(", semantic type ")
                .literal(joint_type_name(joint.type))
                .literal("). Falling back to a 6DOF spring constraint built from the file's limits. "
                         "Consequence: if the author meant a hinge/slider/cone-twist, its axis freedom is "
                         "replaced by a plain 6DOF limit set (e.g. a hinge with zero limits becomes a fully "
                         "locked pair). Ticket 02's fixture writer emits 6 for Hinge (PMX spec says 5) "
                         "which is exactly how a byte can get lost here.");
        });
    }

    std::unique_ptr<btTypedConstraint> constraint;
    switch (row.kind) {
    case bullet_stepper_detail::JointMapping::Spring: {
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
        break;
    }
    case bullet_stepper_detail::JointMapping::Dof6: {
        auto dof = std::make_unique<btGeneric6DofConstraint>(*body_a, *body_b, frame_a, frame_b, true);
        dof->setLinearLowerLimit(to_bt(joint.linear_lower_limit));
        dof->setLinearUpperLimit(to_bt(joint.linear_upper_limit));
        dof->setAngularLowerLimit(to_bt(joint.angular_lower_limit));
        dof->setAngularUpperLimit(to_bt(joint.angular_upper_limit));
        constraint = std::move(dof);
        warn_once(WarningKey::joint(WarningKind::JointMappingApproximate, model_index, joint_index),
                  [&](TextBuilder &out) {
                      write_joint_label(out, model_index, model, joint_index);
                      out.literal(": PMX type 1 (6DOF) is mapped to btGeneric6DofConstraint (approximate). "
                                  "Consequence: the limits are applied in the joint's own frame; MMD's conventions "
                                  "for this type are not verified in this ticket.");
                  });
        break;
    }
    case bullet_stepper_detail::JointMapping::PointToPoint: {
        auto p2p =
            std::make_unique<btPoint2PointConstraint>(*body_a, *body_b, frame_a.getOrigin(), frame_b.getOrigin());
        constraint = std::move(p2p);
        warn_once(WarningKey::joint(WarningKind::JointMappingApproximate, model_index, joint_index),
                  [&](TextBuilder &out) {
                      write_joint_label(out, model_index, model, joint_index);
                      out.literal(": PMX type 2 (P2P) is mapped to btPoint2PointConstraint (approximate). "
                                  "Consequence: both bodies keep the joint point coincident, but the file's "
                                  "linear/angular limits are not used (P2P has none); the axis conventions of MMD's "
                                  "P2P are not verified in this ticket.");
                  });
        break;
    }
    case bullet_stepper_detail::JointMapping::ConeTwist: {
        auto cone = std::make_unique<btConeTwistConstraint>(*body_a, *body_b, frame_a, frame_b);
        const float swing1 = bullet_stepper_detail::max_of(bullet_stepper_detail::abs_of(joint.angular_lower_limit.x),
                                                           bullet_stepper_detail::abs_of(joint.angular_upper_limit.x));
        const float swing2 = bullet_stepper_detail::max_of(bullet_stepper_detail::abs_of(joint.angular_lower_limit.y),
                                                           bullet_stepper_detail::abs_of(joint.angular_upper_limit.y));
        const float twist = bullet_stepper_detail::max_of(bullet_stepper_detail::abs_of(joint.angular_lower_limit.z),
                                                          bullet_stepper_detail::abs_of(joint.angular_upper_limit.z));
        cone->setLimit(swing1, swing2, twist);
        constraint = std::move(cone);
        warn_once(WarningKey::joint(WarningKind::JointMappingApproximate, model_index, joint_index),
                  [&](TextBuilder &out) {
                      write_joint_label(out, model_index, model, joint_index);
                      out.literal(": PMX type 3 (cone twist) is mapped to btConeTwistConstraint (approximate). "
                                  "Consequence: which angle is the swing and which is the twist depends on the "
                                  "author's frame; we take (x = swing1, y = swing2, z = twist) and this mapping is "
                                  "not verified against MMD.");
                  });
        break;
    }
    case bullet_stepper_detail::JointMapping::Slider: {
        auto slider = std::make_unique<btSliderConstraint>(*body_a, *body_b, frame_a, frame_b, true);
        slider->setLowerLinLimit(joint.linear_lower_limit.x);
        slider->setUpperLinLimit(joint.linear_upper_limit.x);
        slider->setLowerAngLimit(joint.angular_lower_limit.x);
        slider->setUpperAngLimit(joint.angular_upper_limit.x);
        constraint = std::move(slider);
        warn_once(WarningKey::joint(WarningKind::JointMappingApproximate, model_index, joint_index),
                  [&](TextBuilder &out) {
                      write_joint_label(out, model_index, model, joint_index);
                      out.literal(": PMX type 4 (slider) is mapped to btSliderConstraint (approximate). "
                                  "Consequence: only the frame's X axis can slide/rotate; Y and Z limits in the file "
                                  "are ignored; the axis mapping is not verified against MMD.");
                  });
        break;
    }
    case bullet_stepper_detail::JointMapping::Hinge: {
        auto hinge = std::make_unique<btHingeConstraint>(*body_a, *body_b, frame_a, frame_b, true);
        hinge->setLimit(joint.angular_lower_limit.x, joint.angular_upper_limit.x);
        constraint = std::move(hinge);
        const bool has_linear_limits = joint.linear_lower_limit.x != 0.0f || joint.linear_lower_limit.y != 0.0f ||
                                       joint.linear_lower_limit.z != 0.0f || joint.linear_upper_limit.x != 0.0f ||
                                       joint.linear_upper_limit.y != 0.0f || joint.linear_upper_limit.z != 0.0f;
        warn_once(WarningKey::joint(WarningKind::JointMappingApproximate, model_index, joint_index),
                  [&](TextBuilder &out) {
                      write_joint_label(out, model_index, model, joint_index);
                      out.literal(": PMX type 5 (hinge) is mapped to btHingeConstraint (approximate). Consequence: "
                                  "only the frame's X axis is a rotation axis and the angular X limits are used as "
                                  "the hinge limits")
                          .literal(has_linear_limits ? "; the file's NON-ZERO linear limits are ignored (a hinge has "
                                                       "no linear DOF in Bullet), so a body pair that was meant to "
                                                       "slide is locked at its rest distance"
                                                     : "")
                          .literal("; the axis mapping is not verified against MMD.");
                  });
        break;
    }
    }

    if (constraint != nullptr) {
        constraints.push_back(std::move(constraint));
        world->addConstraint(constraints.back().get(), profile.joints.disable_collisions_between_linked_bodies);
    }
}
}
