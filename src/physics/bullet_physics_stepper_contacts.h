#pragma once

#include "core/instance_transform.h"
#include "core/physics_snapshot.h"
#include "physics/math.h"
#include "physics/bullet_physics_stepper_internal.h"

#include <btBulletDynamicsCommon.h>

namespace mmdm {
namespace bullet_stepper_detail {

PhysicsContactPointSnapshot contact_point_snapshot(const btManifoldPoint &point);
btManifoldPoint to_manifold_point(const PhysicsContactPointSnapshot &value);

// The contact lifecycle a snapshot carries: which pairs the broadphase holds and in which order, which manifold
// each pair's algorithm owns, which stage list every proxy sits on, and where the broadphase's two trees think each
// proxy is.
void capture_contact_state(btDispatcher &dispatcher, btBroadphaseInterface &broadphase,
                           const std::vector<std::unique_ptr<BodyBinding>> &bindings, const btCollisionObject *ground,
                           PhysicsWorldSnapshot &out);

// Puts the pairs, the manifolds (order and content), the proxy stage lists and the proxy boxes back.
void restore_contact_state(btDispatcher &dispatcher, btBroadphaseInterface &broadphase,
                           const std::vector<std::unique_ptr<BodyBinding>> &bindings, const btCollisionObject *ground,
                           const PhysicsWorldSnapshot &snapshot);

}
}
