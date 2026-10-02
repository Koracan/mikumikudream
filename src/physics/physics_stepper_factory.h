// 建一个真的物理步进器：唯一入口。消费方拿到的是基类指针 —— 具体实现与 Bullet 都留在 physics/
// 内部，所以没有任何消费方需要 include 实现头，也不需要 downcast。
#pragma once

#include "core/physics_stepper.h"
#include "physics/physics_profile.h"

#include <memory>

namespace mmdm {

std::unique_ptr<PhysicsStepper> make_bullet_physics_stepper(const PhysicsProfile& profile);

}  // namespace mmdm
