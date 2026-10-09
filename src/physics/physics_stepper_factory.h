// 建一个真的物理步进器：唯一入口。消费方拿到的是基类指针 —— 具体实现与 Bullet 都留在 physics/
// 内部，所以没有任何消费方需要 include 实现头，也不需要 downcast。
#pragma once

#include "core/physics_stepper.h"
#include "physics/physics_profile.h"

#include <memory>

namespace mmdm {

// 世界从哪开始由**调用方**交进来（缺省 = 从起始帧跑，也就是除了点名实时预览那一条会话之外的全
// 部调用点）：步进器不自己判这件事，否则同一条缝就有了第二处判定。
std::unique_ptr<PhysicsStepper> make_bullet_physics_stepper(
    const PhysicsProfile& profile, WorldStartPoint world_start = WorldStartPoint::StartFrame);

}  // namespace mmdm
