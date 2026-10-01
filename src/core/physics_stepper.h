// 物理侧**不得**自己累加时间 —— 绝不让 Bullet 走 maxSubSteps 那条路，
// 每个子步只推进 context.step_seconds 这一个固定步长。这是「同输入逐位相同」的前提。
#pragma once

#include "core/scene.h"

namespace mmdm {

struct PhysicsStepContext {
    FrameIndex frame = 0;       // 时间轴帧号（整数帧）
    int substep_index = 0;      // 本帧内的子步序号，[0, substep_count)
    int substep_count = 0;      // 每帧子步数 N（来自物理 profile）
    double step_seconds = 0.0;  // 恰好等于 1/(30*N)：本子步要显式推进的时间
};

class PhysicsStepper {
public:
    virtual ~PhysicsStepper() = default;

    virtual void begin_frame(Scene& scene, FrameIndex frame) = 0;

    virtual void substep(Scene& scene, const PhysicsStepContext& context) = 0;

    virtual void end_frame(Scene& scene, FrameIndex frame) = 0;
};

// 空实现：**必须**发一条说明后果的警告
//（例如「本版不推进物理：物理驱动的骨骼停在动画姿态，物理后变形骨骼不做二次变形」）。
class NullPhysicsStepper final : public PhysicsStepper {
public:
    void begin_frame(Scene&, FrameIndex) override {}
    void substep(Scene&, const PhysicsStepContext&) override {}
    void end_frame(Scene&, FrameIndex) override {}
};

}  // namespace mmdm
