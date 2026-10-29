#include "physics/physics_stepper_impl.h"

#include "core/instance_transform.h"
#include "core/physics_snapshot.h"
#include "operators/registry.h"
#include "physics/math.h"
#include "physics/physics_inputs.h"
#include "physics/physics_text.h"

#include <btBulletDynamicsCommon.h>

#include <chrono>

#include "physics/bullet_physics_stepper_contacts.h"
#include "physics/bullet_physics_stepper_internal.h"

namespace mmdm {

namespace {

constexpr int kSnapshotInterval = 10;
constexpr std::size_t kSnapshotCapacity = 900;
// The switch off keeps the world of before the contact state set: that world's ring is the one it kept then.
constexpr std::size_t kSnapshotCapacityWithoutContacts = 64;

int env_int(const char *name) {
    const char *text = mmdm::environment(name);
    return text != nullptr ? std::atoi(text) : 0;
}

int snapshot_interval_setting() {
    if (!bullet_stepper_detail::contact_lifecycle_on())
        return kSnapshotInterval;
    const int value = env_int("MMDM_PHYSICS_SNAPSHOT_INTERVAL");
    return value > 0 ? value : kSnapshotInterval;
}

std::size_t snapshot_capacity_setting() {
    if (!bullet_stepper_detail::contact_lifecycle_on())
        return kSnapshotCapacityWithoutContacts;
    const int value = env_int("MMDM_PHYSICS_SNAPSHOT_CAPACITY");
    return value > 0 ? static_cast<std::size_t>(value) : kSnapshotCapacity;
}

double milliseconds_since(const std::chrono::steady_clock::time_point &started) {
    const std::chrono::duration<double, std::milli> span = std::chrono::steady_clock::now() - started;
    return span.count();
}

PhysicsSnapshotBytes bytes_of(const PhysicsWorldSnapshot &snapshot) {
    PhysicsSnapshotBytes out;
    out.bodies = static_cast<long long>(snapshot.bodies.size() * sizeof(PhysicsBodySnapshot));
    out.constraints = static_cast<long long>(snapshot.constraints.size() * sizeof(PhysicsConstraintSnapshot));
    long long manifolds = 0;
    for (const PhysicsManifoldSnapshot &entry : snapshot.manifolds) {
        manifolds += static_cast<long long>(sizeof(PhysicsManifoldSnapshot));
        manifolds += static_cast<long long>(entry.points.size() * sizeof(PhysicsContactPointSnapshot));
    }
    out.manifolds = manifolds;
    out.pairs = static_cast<long long>(snapshot.pairs.size() * sizeof(PhysicsPairSnapshot));
    long long proxies = static_cast<long long>(snapshot.proxies.size() * sizeof(PhysicsProxySnapshot));
    for (const std::vector<std::size_t> &list : snapshot.stage_lists)
        proxies += static_cast<long long>(list.size() * sizeof(std::size_t));
    out.proxies = proxies;
    out.trees = static_cast<long long>((snapshot.dynamic_tree.nodes.size() + snapshot.fixed_tree.nodes.size()) *
                                       sizeof(PhysicsTreeNodeSnapshot));
    long long pose = 0;
    for (const std::vector<BonePoseSample> &channel : snapshot.channel)
        pose += static_cast<long long>(channel.size() * sizeof(BonePoseSample));
    for (const std::vector<PhysicsTransformSnapshot> &entry : snapshot.bone_pose)
        pose += static_cast<long long>(entry.size() * sizeof(PhysicsTransformSnapshot));
    for (const std::vector<char> &entry : snapshot.driven_position)
        pose += static_cast<long long>(entry.size());
    for (const std::vector<char> &entry : snapshot.driven_rotation)
        pose += static_cast<long long>(entry.size());
    out.pose = pose;
    return out;
}

bool no_inertia_recompute_red_arm() {
    static const bool set = [] {
        const char *text = mmdm::environment("MMDM_PHYSICS_NO_INERTIA_UPDATE");
        return text != nullptr && std::strcmp(text, "1") == 0;
    }();
    return set;
}

bool nudged_snapshot_red_arm() {
    static const bool set = [] {
        const char *text = mmdm::environment("MMDM_PHYSICS_SNAPSHOT_NUDGE");
        return text != nullptr && std::strcmp(text, "1") == 0;
    }();
    return set;
}

PhysicsTransformSnapshot transform_snapshot(const btTransform &value) {
    PhysicsTransformSnapshot out;
    const btMatrix3x3 &basis = value.getBasis();
    out.basis = {{basis[0].x(), basis[0].y(), basis[0].z(), basis[1].x(), basis[1].y(), basis[1].z(), basis[2].x(),
                  basis[2].y(), basis[2].z()}};
    const btVector3 &origin = value.getOrigin();
    out.position = Vec3{origin.x(), origin.y(), origin.z()};
    return out;
}

btTransform to_transform(const PhysicsTransformSnapshot &value) {
    btTransform out;
    out.setBasis(btMatrix3x3(value.basis[0], value.basis[1], value.basis[2], value.basis[3], value.basis[4],
                             value.basis[5], value.basis[6], value.basis[7], value.basis[8]));
    out.setOrigin(btVector3(value.position.x, value.position.y, value.position.z));
    return out;
}

Vec3 vector_of(const btVector3 &value) { return Vec3{value.x(), value.y(), value.z()}; }

}

void BulletPhysicsStepper::Impl::keep_snapshot(PhysicsWorldSnapshot &&snapshot) {
    if (!built || snapshot_capacity == 0)
        return;
    if (!snapshots.empty() && snapshots.back().frame >= snapshot.frame)
        return;
    if (bullet_stepper_detail::contact_lifecycle_on()) {
        snapshot_bytes_last = bytes_of(snapshot);
        snapshot_capture_ms_total += snapshot_capture_ms_last;
        snapshot_bytes_retained = snapshot_bytes_last.total();
        for (const PhysicsWorldSnapshot &entry : snapshots)
            snapshot_bytes_retained += bytes_of(entry).total();
    }
    snapshot.steps = steps;
    snapshot.steps_at_frame_begin = steps_at_begin_frame;
    snapshots.push_back(std::move(snapshot));
    while (snapshots.size() > snapshot_capacity)
        snapshots.pop_front();
    ++snapshot_captures;
}

FrameIndex BulletPhysicsStepper::Impl::snapshot_before(FrameIndex target) const {
    for (auto it = snapshots.rbegin(); it != snapshots.rend(); ++it) {
        if (it->frame < target)
            return it->frame;
    }
    return -1;
}

void BulletPhysicsStepper::capture_world_snapshot(const Scene &scene, PhysicsWorldSnapshot &out) const {
    out = PhysicsWorldSnapshot{};
    if (impl_ == nullptr || !impl_->built)
        return;
    const std::chrono::steady_clock::time_point started = std::chrono::steady_clock::now();
    out.frame = impl_->has_last_frame ? impl_->last_frame : -1;
    out.channel.resize(scene.models.size());
    for (std::size_t model = 0; model < scene.models.size(); ++model)
        out.channel[model] = scene.models[model].pose.bones;
    out.steps = impl_->steps;
    out.steps_at_frame_begin = impl_->steps_at_begin_frame;

    out.bodies.resize(impl_->bindings.size());
    for (std::size_t index = 0; index < impl_->bindings.size(); ++index) {
        const bullet_stepper_detail::BodyBinding *binding = impl_->bindings[index].get();
        btRigidBody *body = binding->body;
        PhysicsBodySnapshot &entry = out.bodies[index];
        entry.world = transform_snapshot(body->getWorldTransform());
        entry.interpolation = transform_snapshot(body->getInterpolationWorldTransform());
        entry.linear_velocity = vector_of(body->getLinearVelocity());
        entry.angular_velocity = vector_of(body->getAngularVelocity());
        entry.interpolation_linear_velocity = vector_of(body->getInterpolationLinearVelocity());
        entry.interpolation_angular_velocity = vector_of(body->getInterpolationAngularVelocity());
        entry.total_force = vector_of(body->getTotalForce());
        entry.total_torque = vector_of(body->getTotalTorque());
        entry.gravity = vector_of(body->getGravity());
        entry.activation_state = body->getActivationState();
        entry.deactivation_time = static_cast<double>(body->getDeactivationTime());
        entry.friction = body->getFriction();
        entry.restitution = body->getRestitution();
        entry.linear_damping = body->getLinearDamping();
        entry.angular_damping = body->getAngularDamping();
        entry.linear_sleeping_threshold = body->getLinearSleepingThreshold();
        entry.angular_sleeping_threshold = body->getAngularSleepingThreshold();
        entry.ccd_swept_sphere_radius = body->getCcdSweptSphereRadius();
        entry.ccd_motion_threshold = body->getCcdMotionThreshold();
        entry.hit_fraction = static_cast<float>(body->getHitFraction());
        entry.active = body->isActive();
        if (binding->kinematic_state != nullptr) {
            btTransform state;
            binding->kinematic_state->getWorldTransform(state);
            entry.has_motion_state = true;
            entry.motion_state = transform_snapshot(state);
        }
    }

    if (impl_->broadphase != nullptr) {
        const btDbvtBroadphase *phase = static_cast<const btDbvtBroadphase *>(impl_->broadphase.get());
        out.broadphase.stage_current = phase->m_stageCurrent;
        out.broadphase.fixed_updates = phase->m_fupdates;
        out.broadphase.dynamic_updates = phase->m_dupdates;
        out.broadphase.cleanup_updates = phase->m_cupdates;
        out.broadphase.new_pairs = phase->m_newpairs;
        out.broadphase.fixed_left = phase->m_fixedleft;
        out.broadphase.updates_call = phase->m_updates_call;
        out.broadphase.updates_done = phase->m_updates_done;
        out.broadphase.updates_ratio = phase->m_updates_ratio;
        out.broadphase.pid = phase->m_pid;
        out.broadphase.cid = phase->m_cid;
        out.broadphase.gid = phase->m_gid;
        out.broadphase.deferred_collide = phase->m_deferedcollide;
        out.broadphase.need_cleanup = phase->m_needcleanup;
    }

    out.constraints.resize(impl_->constraints.size());
    for (std::size_t index = 0; index < impl_->constraints.size(); ++index) {
        out.constraints[index].applied_impulse = impl_->constraints[index]->internalGetAppliedImpulse();
    }

    // The contact manifolds are the world's own (a kept world keeps them): a rewind that only put the bodies back
    // would warm-start the tail from the impulses of the frame it came from.
    const int manifold_count = impl_->dispatcher->getNumManifolds();
    out.manifolds.resize(static_cast<std::size_t>(manifold_count < 0 ? 0 : manifold_count));
    for (int index = 0; index < manifold_count; ++index) {
        const btPersistentManifold *manifold = impl_->dispatcher->getManifoldByIndexInternal(index);
        PhysicsManifoldSnapshot &entry = out.manifolds[static_cast<std::size_t>(index)];
        entry.body_a = bullet_stepper_detail::binding_index_of(
            impl_->bindings, static_cast<const btCollisionObject *>(manifold->getBody0()));
        entry.body_b = bullet_stepper_detail::binding_index_of(
            impl_->bindings, static_cast<const btCollisionObject *>(manifold->getBody1()));
        entry.index1a = manifold->m_index1a;
        entry.points.resize(static_cast<std::size_t>(manifold->getNumContacts()));
        for (int point = 0; point < manifold->getNumContacts(); ++point) {
            entry.points[static_cast<std::size_t>(point)] =
                bullet_stepper_detail::contact_point_snapshot(manifold->getContactPoint(point));
        }
    }

    bullet_stepper_detail::capture_contact_state(*impl_->dispatcher, *impl_->broadphase, impl_->bindings,
                                                 impl_->ground_body.get(), out);

    out.bone_pose.resize(impl_->bone_pose.size());
    out.driven_position = impl_->driven_position;
    out.driven_rotation = impl_->driven_rotation;
    for (std::size_t model = 0; model < impl_->bone_pose.size(); ++model) {
        out.bone_pose[model].resize(impl_->bone_pose[model].size());
        for (std::size_t bone = 0; bone < impl_->bone_pose[model].size(); ++bone) {
            out.bone_pose[model][bone] = transform_snapshot(impl_->bone_pose[model][bone]);
        }
    }
    impl_->snapshot_capture_ms_last = milliseconds_since(started);
}

bool BulletPhysicsStepper::restore_world_snapshot(Scene &scene, const PhysicsWorldSnapshot &snapshot) {
    if (impl_ == nullptr || !impl_->built)
        return false;
    const std::chrono::steady_clock::time_point started = std::chrono::steady_clock::now();
    for (std::size_t model = 0; model < scene.models.size() && model < snapshot.channel.size(); ++model) {
        if (scene.models[model].pose.bones.size() != snapshot.channel[model].size())
            continue;
        scene.models[model].pose.bones = snapshot.channel[model];
        scene.models[model].pose.frame = snapshot.frame;
    }
    const std::size_t bodies =
        snapshot.bodies.size() < impl_->bindings.size() ? snapshot.bodies.size() : impl_->bindings.size();
    std::size_t nudged = bodies;
    if (nudged_snapshot_red_arm()) {
        float fastest = -1.0f;
        for (std::size_t index = 0; index < bodies; ++index) {
            const Vec3 &velocity = snapshot.bodies[index].linear_velocity;
            const float speed = velocity.x * velocity.x + velocity.y * velocity.y + velocity.z * velocity.z;
            if (speed > fastest) {
                fastest = speed;
                nudged = index;
            }
        }
        impl_->warn_once(
            "snapshot-nudged",
            "$MMDM_PHYSICS_SNAPSHOT_NUDGE=1: the linear velocity x of the fastest rigid body of every snapshot that"
            " is put back is moved by 1e-3. This switch exists only to give 'a snapshot put back is the frame it was"
            " taken on' a red arm; no production entry point sets it.");
    }
    if (no_inertia_recompute_red_arm()) {
        impl_->warn_once(
            "snapshot-no-inertia",
            "$MMDM_PHYSICS_NO_INERTIA_UPDATE=1: the world-space inverse inertia tensor is deliberately NOT rebuilt"
            " after the transforms go back in, so every body keeps the tensor of the pose it was taken from. This"
            " switch exists only to give 'a snapshot put back replays the same tail' a red arm; no production entry"
            " point sets it.");
    }
    for (std::size_t index = 0; index < bodies; ++index) {
        PhysicsBodySnapshot entry = snapshot.bodies[index];
        if (index == nudged)
            entry.linear_velocity.x += 1e-3f;
        btRigidBody *body = impl_->bindings[index]->body;
        body->setWorldTransform(to_transform(entry.world));
        // Bullet holds the world-space inverse inertia tensor as a cache with no setter: the transform above is what
        // it is derived from, so it has to be derived again here.
        if (!no_inertia_recompute_red_arm())
            body->updateInertiaTensor();
        body->setInterpolationWorldTransform(to_transform(entry.interpolation));
        body->setLinearVelocity(to_bt(entry.linear_velocity));
        body->setAngularVelocity(to_bt(entry.angular_velocity));
        body->setInterpolationLinearVelocity(to_bt(entry.interpolation_linear_velocity));
        body->setInterpolationAngularVelocity(to_bt(entry.interpolation_angular_velocity));
        body->clearForces();
        body->applyCentralForce(to_bt(entry.total_force));
        body->applyTorque(to_bt(entry.total_torque));
        body->setGravity(to_bt(entry.gravity));
        body->forceActivationState(entry.activation_state);
        body->setDeactivationTime(static_cast<btScalar>(entry.deactivation_time));
        body->setFriction(entry.friction);
        body->setRestitution(entry.restitution);
        body->setDamping(entry.linear_damping, entry.angular_damping);
        body->setSleepingThresholds(entry.linear_sleeping_threshold, entry.angular_sleeping_threshold);
        body->setCcdSweptSphereRadius(entry.ccd_swept_sphere_radius);
        body->setCcdMotionThreshold(entry.ccd_motion_threshold);
        body->setHitFraction(static_cast<btScalar>(entry.hit_fraction));
        if (impl_->bindings[index]->kinematic_state != nullptr && entry.has_motion_state) {
            impl_->bindings[index]->kinematic_state->set_world(to_transform(entry.motion_state));
        }
    }

    const bool contacts_put_back = bullet_stepper_detail::restore_contact_state(
        *impl_->dispatcher, *impl_->broadphase, impl_->bindings, impl_->ground_body.get(), snapshot);
    for (int index = 0; !contacts_put_back && index < impl_->dispatcher->getNumManifolds(); ++index) {
        btPersistentManifold *manifold = impl_->dispatcher->getManifoldByIndexInternal(index);
        const std::size_t body_a = bullet_stepper_detail::binding_index_of(
            impl_->bindings, static_cast<const btCollisionObject *>(manifold->getBody0()));
        const std::size_t body_b = bullet_stepper_detail::binding_index_of(
            impl_->bindings, static_cast<const btCollisionObject *>(manifold->getBody1()));
        const PhysicsManifoldSnapshot *found = nullptr;
        for (const PhysicsManifoldSnapshot &entry : snapshot.manifolds) {
            if ((entry.body_a == body_a && entry.body_b == body_b) ||
                (entry.body_a == body_b && entry.body_b == body_a)) {
                found = &entry;
                break;
            }
        }
        manifold->clearManifold();
        if (found == nullptr)
            continue;
        for (const PhysicsContactPointSnapshot &point : found->points)
            manifold->addManifoldPoint(bullet_stepper_detail::to_manifold_point(point));
        manifold->m_index1a = found->index1a;
    }

    if (impl_->broadphase != nullptr) {
        btDbvtBroadphase *phase = static_cast<btDbvtBroadphase *>(impl_->broadphase.get());
        phase->m_stageCurrent = snapshot.broadphase.stage_current;
        phase->m_fupdates = snapshot.broadphase.fixed_updates;
        phase->m_dupdates = snapshot.broadphase.dynamic_updates;
        phase->m_cupdates = snapshot.broadphase.cleanup_updates;
        phase->m_newpairs = snapshot.broadphase.new_pairs;
        phase->m_fixedleft = snapshot.broadphase.fixed_left;
        phase->m_updates_call = snapshot.broadphase.updates_call;
        phase->m_updates_done = snapshot.broadphase.updates_done;
        phase->m_updates_ratio = snapshot.broadphase.updates_ratio;
        phase->m_pid = snapshot.broadphase.pid;
        phase->m_cid = snapshot.broadphase.cid;
        phase->m_gid = snapshot.broadphase.gid;
        phase->m_deferedcollide = snapshot.broadphase.deferred_collide;
        phase->m_needcleanup = snapshot.broadphase.need_cleanup;
    }

    const std::size_t constraints = snapshot.constraints.size() < impl_->constraints.size()
                                        ? snapshot.constraints.size()
                                        : impl_->constraints.size();
    for (std::size_t index = 0; index < constraints; ++index)
        impl_->constraints[index]->internalSetAppliedImpulse(snapshot.constraints[index].applied_impulse);

    for (std::size_t model = 0; model < impl_->bone_pose.size(); ++model) {
        if (model >= snapshot.bone_pose.size())
            continue;
        const std::size_t bones = snapshot.bone_pose[model].size() < impl_->bone_pose[model].size()
                                      ? snapshot.bone_pose[model].size()
                                      : impl_->bone_pose[model].size();
        for (std::size_t bone = 0; bone < bones; ++bone)
            impl_->bone_pose[model][bone] = to_transform(snapshot.bone_pose[model][bone]);
        if (model < snapshot.driven_position.size() && snapshot.driven_position[model].size() == bones)
            impl_->driven_position[model] = snapshot.driven_position[model];
        if (model < snapshot.driven_rotation.size() && snapshot.driven_rotation[model].size() == bones)
            impl_->driven_rotation[model] = snapshot.driven_rotation[model];
    }

    impl_->steps = snapshot.steps;
    impl_->steps_at_begin_frame = snapshot.steps_at_frame_begin;
    impl_->last_frame = snapshot.frame;
    impl_->has_last_frame = snapshot.frame >= 0;
    impl_->advanced_this_frame = false;
    report_.steps = impl_->steps;
    // The start-frame boxes belong to the build that was thrown away; they are not part of the state put back.
    impl_->want_start_snapshot = false;
    ++impl_->snapshot_restores;
    impl_->snapshot_restore_ms_last = milliseconds_since(started);
    impl_->snapshot_restore_ms_total += impl_->snapshot_restore_ms_last;
    impl_->last_restored_frame = snapshot.frame;
    if (bullet_stepper_detail::contact_lifecycle_on() && !bullet_stepper_detail::contact_state_skip_list().empty()) {
        impl_->warn_once(
            "snapshot-contact-skip",
            "$MMDM_PHYSICS_SNAPSHOT_SKIP=" + bullet_stepper_detail::contact_state_skip_list() +
                ": one part of the contact lifecycle is deliberately left out of what is put back, so a snapshot"
                " of this world is not the world it was taken from. This switch exists only to give 'the contact"
                " state belongs to the snapshot' a red arm for each of its parts; no production entry point sets"
                " it.");
    }
    return true;
}

bool BulletPhysicsStepper::can_rewind_to(FrameIndex target) const {
    return impl_ != nullptr && impl_->built && impl_->snapshot_before(target) >= 0;
}

FrameIndex BulletPhysicsStepper::restore_nearest_snapshot(Scene &scene, FrameIndex target) {
    if (impl_ == nullptr || !impl_->built)
        return -1;
    for (auto it = impl_->snapshots.rbegin(); it != impl_->snapshots.rend(); ++it) {
        if (it->frame >= target)
            continue;
        const FrameIndex frame = it->frame;
        return restore_world_snapshot(scene, *it) ? frame : -1;
    }
    return -1;
}

PhysicsSnapshotReadings BulletPhysicsStepper::snapshot_readings() const {
    PhysicsSnapshotReadings out;
    if (impl_ == nullptr)
        return out;
    out.interval = impl_->snapshot_interval;
    out.count = static_cast<int>(impl_->snapshots.size());
    if (!impl_->snapshots.empty()) {
        out.oldest_frame = impl_->snapshots.front().frame;
        out.newest_frame = impl_->snapshots.back().frame;
    }
    out.captures = impl_->snapshot_captures;
    out.restores = impl_->snapshot_restores;
    out.last_restored_frame = impl_->last_restored_frame;
    out.measured = bullet_stepper_detail::contact_lifecycle_on();
    if (out.measured) {
        out.bytes_last = impl_->snapshot_bytes_last;
        out.bytes_retained = impl_->snapshot_bytes_retained;
        out.capture_ms_last = impl_->snapshot_capture_ms_last;
        out.capture_ms_total = impl_->snapshot_capture_ms_total;
        out.restore_ms_last = impl_->snapshot_restore_ms_last;
        out.restore_ms_total = impl_->snapshot_restore_ms_total;
    }
    return out;
}

void BulletPhysicsStepper::set_world_snapshots(bool on) {
    if (impl_ == nullptr)
        return;
    impl_->snapshots_on = on;
    impl_->snapshot_interval = on ? snapshot_interval_setting() : 0;
    impl_->snapshot_capacity = on ? snapshot_capacity_setting() : 0;
    if (on && bullet_stepper_detail::contact_lifecycle_on() &&
        (env_int("MMDM_PHYSICS_SNAPSHOT_INTERVAL") > 0 || env_int("MMDM_PHYSICS_SNAPSHOT_CAPACITY") > 0)) {
        impl_->warn_once("snapshot-ring-shape",
                         "$MMDM_PHYSICS_SNAPSHOT_INTERVAL / $MMDM_PHYSICS_SNAPSHOT_CAPACITY: the ring this world"
                         " keeps is not its own shape (every " +
                             std::to_string(impl_->snapshot_interval) + " frames, " +
                             std::to_string(impl_->snapshot_capacity) +
                             " of them). These switches exist only to show what another interval costs on a real"
                             " asset; no production entry point sets them.");
    }
    if (!on)
        impl_->snapshots.clear();
}

}
