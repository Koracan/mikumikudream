#pragma once

import mmdm.types;
#include "core/physics_stepper.h"
#include "core/physics_profile.h"

#include <memory>

namespace mmdm {

std::unique_ptr<PhysicsStepper> make_bullet_physics_stepper(const PhysicsProfile &profile, Vec3 gravity);

}
