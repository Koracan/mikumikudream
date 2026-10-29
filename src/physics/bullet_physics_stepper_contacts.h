#pragma once

#include "core/instance_transform.h"
#include "core/physics_snapshot.h"
#include "physics/math.h"
#include "physics/bullet_physics_stepper_internal.h"

#include <btBulletDynamicsCommon.h>

namespace mmdm {
namespace bullet_stepper_detail {

// The contact lifecycle is on unless $MMDM_PHYSICS_SNAPSHOT_LIFECYCLE=0: which pairs the broadphase holds and in
// which order, which manifold each pair's algorithm owns, which stage list every proxy sits on, and where the
// broadphase's two trees think each proxy is.
bool contact_lifecycle_on();
bool snapshot_category_skipped(const char *name);
std::string contact_state_skip_list();

PhysicsContactPointSnapshot contact_point_snapshot(const btManifoldPoint &point);
btManifoldPoint to_manifold_point(const PhysicsContactPointSnapshot &value);

void capture_contact_state(btDispatcher &dispatcher, btBroadphaseInterface &broadphase,
                           const std::vector<std::unique_ptr<BodyBinding>> &bindings, const btCollisionObject *ground,
                           PhysicsWorldSnapshot &out);

// Puts the pairs, the manifolds (order and content), the proxy stage lists and the proxy boxes back. Returns false
// when this world carries no contact state (the switch is off), so the caller keeps its own manifold write-back.
bool restore_contact_state(btDispatcher &dispatcher, btBroadphaseInterface &broadphase,
                           const std::vector<std::unique_ptr<BodyBinding>> &bindings, const btCollisionObject *ground,
                           const PhysicsWorldSnapshot &snapshot);

}
}
