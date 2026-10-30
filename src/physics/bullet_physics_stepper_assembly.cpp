#include "physics/physics_stepper_impl.h"

#include "core/instance_transform.h"
#include "operators/registry.h"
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

btRigidBody *BulletPhysicsStepper::Impl::find_body(std::size_t model_index, int rigid_body_index) const {
    for (const auto &binding : bindings) {
        if (binding->model == model_index && binding->rigid_body_index == rigid_body_index) {
            return binding->body;
        }
    }
    return nullptr;
}

void BulletPhysicsStepper::Impl::build(Scene &scene, const PhysicsProfile &profile, PhysicsRunReport &report) {
    snapshots.clear();
    built_on = &scene;
    config = std::make_unique<btDefaultCollisionConfiguration>();
    dispatcher = std::make_unique<btCollisionDispatcher>(config.get());
    broadphase = std::make_unique<btDbvtBroadphase>();
    solver = std::make_unique<btSequentialImpulseConstraintSolver>();
    world = std::make_unique<btDiscreteDynamicsWorld>(dispatcher.get(), broadphase.get(), solver.get(), config.get());

    world->setGravity(to_bt(profile.gravity));

    btContactSolverInfo &info = world->getSolverInfo();
    info.m_numIterations = profile.solver.iterations;
    info.m_splitImpulse = profile.solver.split_impulse ? 1 : 0;
    info.m_splitImpulsePenetrationThreshold = profile.solver.split_impulse_penetration_threshold;
    info.m_erp = profile.erp;
    info.m_erp2 = profile.erp2;
    info.m_solverMode &= ~SOLVER_RANDMIZE_ORDER;

    build_ground(report);

    bone_pose.assign(scene.models.size(), {});
    driven_position.assign(scene.models.size(), {});
    driven_rotation.assign(scene.models.size(), {});
    instance_world.assign(scene.models.size(), btTransform::getIdentity());
    instance_world_inverse.assign(scene.models.size(), btTransform::getIdentity());
    for (std::size_t model = 0; model < scene.models.size(); ++model) {
        instance_world[model] = bullet_stepper_detail::instance_bt_transform(scene.models[model].transform);
        instance_world_inverse[model] = instance_world[model].inverse();
        const std::size_t bone_count = scene.models[model].skeleton().bones.size();
        bone_pose[model].resize(bone_count);
        driven_position[model].assign(bone_count, 0);
        driven_rotation[model].assign(bone_count, 0);
        for (std::size_t bone = 0; bone < bone_count; ++bone) {
            bone_pose[model][bone] =
                instance_world[model] * translation_transform(scene.models[model].skeleton().bones[bone].origin);
        }
    }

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
        // Seeded whole: what this world drives is not known until its bodies are built.
        seed_bone_poses(scene);
    }

    for (std::size_t model = 0; model < scene.models.size(); ++model) {
        for (std::size_t index = 0; index < scene.models[model].rigid_bodies().size(); ++index) {
            build_body(scene, profile, model, static_cast<int>(index), report);
        }
    }
    for (std::size_t model = 0; model < scene.models.size(); ++model) {
        for (std::size_t index = 0; index < scene.models[model].joints().size(); ++index) {
            build_joint(scene, profile, model, static_cast<int>(index), report);
        }
    }

    build_the_host_index();
    if (bullet_stepper_detail::all_bones_red_arm()) {
        warn_once("all-bones",
                  "$MMDM_PHYSICS_ALL_BONES=1: the index this world drives is deliberately every bone of every model"
                  " instead of the bones that carry a rigid body, so the bones its refresh writes and the bones its"
                  " pre-roll interpolates are every bone, and the two cells this world reports (the bones it touched"
                  " and the models it skipped) are the ones it reported before that index existed. This is a TEST"
                  " INJECTION that gives 'physics touches only its host bones' and 'the pre-roll walks the host bones'"
                  " their red arms; no production entry point sets it.");
    }
    if (bullet_stepper_detail::eager_box_snapshot_red_arm()) {
        warn_once("eager-box-snapshot",
                  "$MMDM_PHYSICS_EAGER_BOX_SNAPSHOT=1: the joint box snapshot is built at every point this world "
                  "reaches -- the end of the pre-roll and the end of the first visible frame -- instead of only when "
                  "the named reading or a bake asks for it. This is a TEST INJECTION that gives 'the box snapshot is "
                  "built when somebody asks' a red arm whose two arms read the same bytes; no production entry point "
                  "sets it.");
    }
    if (bullet_stepper_detail::stuck_bone_access_red_arm()) {
        warn_once("stuck-bone-access",
                  "$MMDM_PHYSICS_STUCK_BONE_ACCESS=1: the bone rows this world touches are frozen at 0 and every "
                  "other reading stays the one it would have been. This is a TEST INJECTION that gives 'the bones "
                  "this frame touched are counted' a red arm; no production entry point sets it.");
    }

    built = true;
    preroll(scene, profile, report);
    want_start_snapshot = true;
}

// 静态刚体不写 friction/restitution，让 Bullet 用默认 0.5/0（报告里的数必须从 Bullet 读）。

void BulletPhysicsStepper::Impl::build_ground(PhysicsRunReport &report) {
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

void BulletPhysicsStepper::Impl::build_the_host_index() {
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
    const bool every_bone = bullet_stepper_detail::all_bones_red_arm();
    bones_touched = 0;
    models_skipped = 0;
    for (std::size_t model = 0; model < host_bones.size(); ++model) {
        if (every_bone) {
            bones_touched += static_cast<long long>(bone_pose[model].size());
            continue;
        }
        if (!model_holds_bodies[model]) {
            ++models_skipped;
            continue;
        }
        bones_touched += static_cast<long long>(host_bones[model].size());
    }
}

bool BulletPhysicsStepper::Impl::the_channel_poses_the_model(const Scene &scene, std::size_t model) const {
    if (bullet_stepper_detail::no_pose_seed_red_arm())
        return false;
    if (model >= scene.models.size() || model >= bone_pose.size())
        return false;
    return scene.models[model].pose.aligned(scene.models[model].skeleton().bones.size());
}

bool BulletPhysicsStepper::Impl::is_a_host_bone(std::size_t model, std::size_t bone) const {
    if (model >= host_bones.size())
        return false;
    const std::vector<BoneIndex> &bones = host_bones[model];
    return std::binary_search(bones.begin(), bones.end(), static_cast<BoneIndex>(bone));
}

namespace {

//   The bones one morph can move: the bone offsets it carries itself and the bones of the morphs its groups pull in
//   (a group is a reference to another morph, so the walk keeps the ones it has already read).
void the_bones_a_morph_moves(const ModelInstance &model, int morph, std::vector<BoneIndex> *out, std::set<int> *seen) {
    if (morph < 0 || !seen->insert(morph).second || static_cast<std::size_t>(morph) >= model.morphs().size())
        return;
    const Morph &one = model.morphs()[static_cast<std::size_t>(morph)];
    for (const MorphBoneOffset &offset : one.bones) {
        if (offset.bone >= 0)
            out->push_back(offset.bone);
    }
    for (const MorphGroupOffset &group : one.groups)
        the_bones_a_morph_moves(model, group.morph, out, seen);
}

//   The frame of the key this bone already had strictly before this one (-1: this key is its first, so the bone's
//   whole past is sampled from it).
FrameIndex the_key_before(const ModelInstance &model, const std::string &bone, FrameIndex frame) {
    FrameIndex before = -1;
    for (const BoneTrack &track : model.motion.bone_tracks) {
        if (track.bone_name != bone)
            continue;
        for (const BoneKeyframe &key : track.keyframes) {
            if (key.frame < frame && key.frame > before)
                before = key.frame;
        }
        break;
    }
    return before;
}

}

bool BulletPhysicsStepper::Impl::the_edit_reaches_the_world(const Scene &scene, const PhysicsEditTouch &touch,
                                                            FrameIndex world_frame) const {
    //   说不出自己点了什么的那一次编辑（装一份动作、换 profile、增删一份模型）按碰得到算。
    if (touch.bone.empty() && touch.morph.empty())
        return true;
    if (touch.model >= host_bones.size() || touch.model >= scene.models.size() || !model_holds_bodies[touch.model])
        return false;
    const ModelInstance &model = scene.models[touch.model];
    const DeformSkeleton &skeleton = model.skeleton();
    std::vector<BoneIndex> named;
    if (!touch.bone.empty()) {
        const BoneIndex bone = skeleton.find(touch.bone);
        if (bone < 0)
            return false;
        named.push_back(bone);
    } else if (!touch.morph.empty()) {
        int wanted = -1;
        for (std::size_t index = 0; index < model.morphs().size() && wanted < 0; ++index) {
            if (model.morphs()[index].name == touch.morph)
                wanted = static_cast<int>(index);
        }
        if (wanted < 0)
            return false;
        std::set<int> seen;
        the_bones_a_morph_moves(model, wanted, &named, &seen);
        if (named.empty())
            return false;
    } else {
        return true;
    }

    //   A bone this edit moves reaches the world when it IS one of the bones a body is attached to, or sits above
    //   one: a driven bone inherits its ancestors' transforms, never its descendants'.
    bool drives_a_host_bone = false;
    const std::vector<BoneIndex> &hosts = host_bones[touch.model];
    for (std::size_t index = 0; index < named.size() && !drives_a_host_bone; ++index) {
        for (std::size_t host = 0; host < hosts.size() && !drives_a_host_bone; ++host) {
            for (BoneIndex walk = hosts[host]; walk >= 0;) {
                if (walk == named[index]) {
                    drives_a_host_bone = true;
                    break;
                }
                const Bone *at = skeleton.at(walk);
                walk = at != nullptr ? at->parent : -1;
            }
        }
    }
    if (!drives_a_host_bone)
        return false;
    //   A key that lies after the frame the world has walked is still to come; it reaches the world only when the
    //   sampler can still move a frame the world has used, which needs this bone to have had a key before it.
    if (!touch.bone.empty() && touch.key_frame >= 0 && world_frame >= 0 && touch.key_frame > world_frame) {
        for (BoneIndex bone : named) {
            const Bone *at = skeleton.at(bone);
            if (at == nullptr)
                continue;
            const FrameIndex before = the_key_before(model, at->name, touch.key_frame);
            if (before >= 0 && before < world_frame)
                return true;
        }
        return false;
    }
    return true;
}

void BulletPhysicsStepper::Impl::build_body(Scene &scene, const PhysicsProfile &profile, std::size_t model_index,
                                            int rigid_body_index, PhysicsRunReport &report) {
    const ModelInstance &model = scene.models[model_index];
    const std::size_t index = static_cast<std::size_t>(rigid_body_index);
    const RigidBody &rb = model.rigid_bodies()[index];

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
            warn_once("degenerate-box:" + std::to_string(model_index) + ":" + std::to_string(rigid_body_index),
                      label + ": box half extents (" + std::to_string(rb.size.x) + ", " + std::to_string(rb.size.y) +
                          ", " + std::to_string(rb.size.z) +
                          ") contain a zero: the box is degenerate (zero "
                          "thickness). It is built as-is (like saba) instead of being dropped. Consequence: the "
                          "inertia about that axis is 0 (the body cannot rotate about it) and contacts against a "
                          "zero-thickness convex shape are likely to be unreliable.");
        }
        shape = std::make_unique<btBoxShape>(to_bt(rb.size));
        break;
    case RigidBodyShape::Capsule:
        if (!(rb.size.x > 0.0f && rb.size.y >= 0.0f)) {
            warn_once("shape:" + std::to_string(model_index) + ":" + std::to_string(rigid_body_index),
                      label + ": capsule radius must be > 0 and height >= 0, got (" + std::to_string(rb.size.x) + ", " +
                          std::to_string(rb.size.y) +
                          ") -- the rigid body is skipped (same consequence as an invalid sphere).");
            return;
        }
        shape = std::make_unique<btCapsuleShape>(rb.size.x, rb.size.y);
        break;
    case RigidBodyShape::Unknown:
        warn_once("shape:" + std::to_string(model_index) + ":" + std::to_string(rigid_body_index),
                  label + ": unknown shape byte (RigidBodyShape::Unknown) -- the rigid body is skipped. Consequence: "
                          "it does not participate in the simulation at all.");
        return;
    }

    btTransform bone_rest_world;
    if (rb.bone >= 0 && static_cast<std::size_t>(rb.bone) < model.skeleton().bones.size()) {
        bone_rest_world = translation_transform(model.skeleton().bones[static_cast<std::size_t>(rb.bone)].origin);
    } else {
        bone_rest_world = translation_transform(rb.origin);
        warn_once("nobone:" + std::to_string(model_index) + ":" + std::to_string(rigid_body_index),
                  label + ": host bone index " + std::to_string(rb.bone) +
                      " is out of range -- treated as 'no host bone': the rigid body's own origin is used as the bone "
                      "pose, and there is nowhere to write the physics result back. Consequence: mode-1/2 results for "
                      "this body are visible in the physics report but not in the deform skeleton.");
    }
    const btTransform rb_mat_model = mmd_transform(rb.origin, rb.orientation);
    const btTransform offset = bone_rest_world.inverse() * rb_mat_model;

    const bool have_host_pose = rb.bone >= 0 && static_cast<std::size_t>(rb.bone) < model.skeleton().bones.size() &&
                                static_cast<std::size_t>(rb.bone) < bone_pose[model_index].size();
    const btTransform rb_mat = have_host_pose ? bone_pose[model_index][static_cast<std::size_t>(rb.bone)] * offset
                                              : instance_of(model_index) * rb_mat_model;
    entry.initial_position = bullet_stepper_detail::to_vec3(rb_mat.getOrigin());
    entry.initial_rotation = bullet_stepper_detail::to_vec4(rb_mat.getRotation());

    btScalar mass = 0.0f;
    if (rb.mode != RigidBodyMode::FollowBone) {
        mass = rb.mass;
    }
    if (rb.mode != RigidBodyMode::FollowBone && !(rb.mass > 0.0f)) {
        warn_once(
            "mass:" + std::to_string(model_index) + ":" + std::to_string(rigid_body_index),
            label + ": mode is " + entry.mode + " but mass is " + std::to_string(rb.mass) +
                " -- Bullet treats mass 0 as an immovable body (inverseMass = 0). Consequence: gravity and "
                "contacts will not move it, so it stays where it was put (only mode 0 is meant to be immovable).");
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
    entry.initial_linear_velocity = bullet_stepper_detail::to_vec3(body->getLinearVelocity());
    entry.initial_angular_velocity = bullet_stepper_detail::to_vec3(body->getAngularVelocity());

    if (kinematic) {
        body->setCollisionFlags(body->getCollisionFlags() | btCollisionObject::CF_KINEMATIC_OBJECT);
    }
    if (profile.sleeping.disable_deactivation) {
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

    const bool linear_damping_finite = std::isfinite(entry.linear_damping_effective);
    const bool angular_damping_finite = std::isfinite(entry.angular_damping_effective);
    const bool friction_finite = std::isfinite(entry.friction_effective);
    const bool restitution_finite = std::isfinite(entry.restitution_effective);
    const auto name_if_not_finite = [&](const char *field, float value, bool is_finite) {
        if (is_finite)
            return;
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
    ++body_report_builds;
}

void BulletPhysicsStepper::Impl::build_joint(Scene &scene, const PhysicsProfile &profile, std::size_t model_index,
                                             int joint_index, PhysicsRunReport &report) {
    const ModelInstance &model = scene.models[model_index];
    const Joint &joint = model.joints()[static_cast<std::size_t>(joint_index)];

    ++joint_report_builds;
    PhysicsJointReport entry;
    entry.model = model_index;
    entry.joint_index = joint_index;
    entry.name = joint.name.empty() ? joint.name_en : joint.name;
    entry.type_byte = joint.type_byte;
    entry.type = joint_type_name(joint.type);

    const std::string label =
        format_text("model %zu '%s' joint %d '%s'", model_index, model.name.c_str(), joint_index, entry.name.c_str());

    if (joint.rigid_body_a < 0 || joint.rigid_body_b < 0 || joint.rigid_body_a == joint.rigid_body_b) {
        entry.note = "invalid rigid body pair";
        warn_once("joint-pair:" + std::to_string(model_index) + ":" + std::to_string(joint_index),
                  label + ": rigid body A/B are " + std::to_string(joint.rigid_body_a) + "/" +
                      std::to_string(joint.rigid_body_b) +
                      " (must be two different valid indices) -- the joint is "
                      "skipped. Consequence: the two bodies are unconstrained and drift apart.");
        report.joints.push_back(std::move(entry));
        return;
    }
    btRigidBody *body_a = find_body(model_index, joint.rigid_body_a);
    btRigidBody *body_b = find_body(model_index, joint.rigid_body_b);
    if (body_a == nullptr || body_b == nullptr) {
        entry.note = "referenced rigid body was skipped (invalid shape)";
        warn_once("joint-body:" + std::to_string(model_index) + ":" + std::to_string(joint_index),
                  label + ": one of the referenced rigid bodies was skipped earlier (invalid shape) -- the joint is "
                          "skipped. Consequence: the pair is unconstrained.");
        report.joints.push_back(std::move(entry));
        return;
    }

    const RigidBody &body_a_asset = model.rigid_bodies()[static_cast<std::size_t>(joint.rigid_body_a)];
    const RigidBody &body_b_asset = model.rigid_bodies()[static_cast<std::size_t>(joint.rigid_body_b)];
    const btTransform joint_rest = mmd_transform(joint.origin, joint.orientation);
    const btTransform frame_a = mmd_transform(body_a_asset.origin, body_a_asset.orientation).inverse() * joint_rest;
    const btTransform frame_b = mmd_transform(body_b_asset.origin, body_b_asset.orientation).inverse() * joint_rest;

    const bool byte_available = joint.type_byte >= 0 && joint.type_byte <= 5;
    const JointType spec_type =
        byte_available ? bullet_stepper_detail::spec_joint_type(joint.type_byte) : JointType::Unknown;
    if (byte_available && spec_type != joint.type) {
        warn_once("joint-type-mismatch:" + std::to_string(model_index) + ":" + std::to_string(joint_index),
                  label + ": the type byte " + std::to_string(joint.type_byte) + " means " +
                      joint_type_name(spec_type) + " per the PMX spec, but the semantic reading (ticket 03) says " +
                      joint_type_name(joint.type) + "; using the PMX spec meaning (the byte is what the file says).");
    }

    const char *mapping = "btGeneric6DofSpringConstraint";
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
        auto p2p =
            std::make_unique<btPoint2PointConstraint>(*body_a, *body_b, frame_a.getOrigin(), frame_b.getOrigin());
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
        const float swing1 = bullet_stepper_detail::max_of(bullet_stepper_detail::abs_of(joint.angular_lower_limit.x),
                                                           bullet_stepper_detail::abs_of(joint.angular_upper_limit.x));
        const float swing2 = bullet_stepper_detail::max_of(bullet_stepper_detail::abs_of(joint.angular_lower_limit.y),
                                                           bullet_stepper_detail::abs_of(joint.angular_upper_limit.y));
        const float twist = bullet_stepper_detail::max_of(bullet_stepper_detail::abs_of(joint.angular_lower_limit.z),
                                                          bullet_stepper_detail::abs_of(joint.angular_upper_limit.z));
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
    } else {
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
                  label +
                      ": PMX type 5 (hinge) is mapped to btHingeConstraint (approximate). Consequence: only the "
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
        world->addConstraint(constraints.back().get(), profile.joints.disable_collisions_between_linked_bodies);
    }

    entry.mapping = mapping;
    entry.approximate = approximate;
    entry.note = note;
    report.joints.push_back(std::move(entry));
}
}
