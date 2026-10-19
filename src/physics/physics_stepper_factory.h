#pragma once

#include "core/physics_stepper.h"
#include "physics/physics_profile.h"

#include <memory>

namespace mmdm {

std::unique_ptr<PhysicsStepper> make_bullet_physics_stepper(const PhysicsProfile& profile);

}
