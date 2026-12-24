#pragma once

import mmdm.types;
import mmdm.physics;

#include <memory>

namespace mmdm {

std::unique_ptr<PhysicsStepper> make_bullet_physics_stepper(const PhysicsProfile &profile, Vec3 gravity);

}
