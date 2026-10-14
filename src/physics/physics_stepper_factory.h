// 建一个真的物理步进器：唯一入口。消费方拿到的是基类指针 —— 具体实现与 Bullet 都留在 physics/
// 内部，所以没有任何消费方需要 include 实现头，也不需要 downcast。
#pragma once

#include "core/physics_stepper.h"
#include "physics/physics_profile.h"

#include <memory>

namespace mmdm {

// 世界从哪开始**不**由这里收进来：公共结构不认识任何一方的名字，那条判定住在调用方那一侧
// （导出预览的策略，src/session/timeline_world.cpp）。步进器只管把世界按交给它的那一份 profile 建起来。
std::unique_ptr<PhysicsStepper> make_bullet_physics_stepper(const PhysicsProfile& profile);

}  // namespace mmdm
