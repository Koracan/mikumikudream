import mmdm.physics;
import mmdm.types;
#include "physics/physics_stepper_impl.h"

#include "physics/math.h"

#include <btBulletDynamicsCommon.h>

#include <cstddef>

#include "physics/bullet_physics_stepper_internal.h"

namespace mmdm {

namespace bullet_stepper_detail {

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

}

void BulletPhysicsStepper::Impl::apply_body_state(bullet_stepper_detail::BodyBinding &binding,
                                                  const PhysicsBodySnapshot &state) {
    btRigidBody *body = binding.body;
    body->setWorldTransform(bullet_stepper_detail::to_transform(state.world));
    body->updateInertiaTensor();
    body->setInterpolationWorldTransform(bullet_stepper_detail::to_transform(state.interpolation));
    body->setLinearVelocity(to_bt(state.linear_velocity));
    body->setAngularVelocity(to_bt(state.angular_velocity));
    body->clearForces();
    body->forceActivationState(state.activation_state);
    body->setDeactivationTime(static_cast<btScalar>(state.deactivation_time));
    if (binding.kinematic_state != nullptr) {
        binding.kinematic_state->set_world(bullet_stepper_detail::to_transform(state.world));
    } else if (btMotionState *motion_state = body->getMotionState()) {
        motion_state->setWorldTransform(bullet_stepper_detail::to_transform(state.world));
    }
}

void BulletPhysicsStepper::Impl::capture_body_states(std::vector<PhysicsBodySnapshot> &out) const {
    out.resize(bindings.size());
    for (std::size_t index = 0; index < bindings.size(); ++index) {
        const btRigidBody *body = bindings[index]->body;
        PhysicsBodySnapshot &entry = out[index];
        entry.world = bullet_stepper_detail::transform_snapshot(body->getWorldTransform());
        entry.interpolation = bullet_stepper_detail::transform_snapshot(body->getInterpolationWorldTransform());
        entry.linear_velocity = bullet_stepper_detail::to_vec3(body->getLinearVelocity());
        entry.angular_velocity = bullet_stepper_detail::to_vec3(body->getAngularVelocity());
        entry.activation_state = body->getActivationState();
        entry.deactivation_time = static_cast<float>(body->getDeactivationTime());
    }
}

std::shared_ptr<const WorldState> BulletPhysicsStepper::Impl::capture_state(const PhysicsSettlingReport &settling,
                                                                            FrameIndex frame, long long steps_value,
                                                                            long long steps_at_begin) const {
    std::vector<PhysicsBodySnapshot> bodies;
    capture_body_states(bodies);
    return std::make_shared<WorldState>(std::move(bodies), frame, seed_frame, steps_value, steps_at_begin, settling,
                                        preroll_end_recorded, preroll_end_boxes, start_frame_recorded,
                                        start_frame_boxes);
}

void BulletPhysicsStepper::Impl::restore_metadata(const WorldState &state) {
    seed_frame = state.seed_frame();
    preroll_end_recorded = state.preroll_end_recorded();
    preroll_end_boxes = state.preroll_end_boxes();
    start_frame_recorded = state.start_frame_recorded();
    start_frame_boxes = state.start_frame_boxes();
}

}
