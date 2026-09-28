// 求值（票 04）与物理（票 05）之间的**唯一接口**。
//
// 由 tech lead 冻结（2026-09-28）：两票并行开发，谁都不改这个文件；要改就先说一声。
//
// 纪律（见 plan §10.1 与 ADR-0001）：时间由求值器按「整数帧 + 子步」显式给出，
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

    // 每帧开始调用一次：把静态/跟随骨骼的刚体摆到当前骨骼姿态（模式 0 的驱动）。
    virtual void begin_frame(Scene& scene, FrameIndex frame) = 0;

    // 每个子步调用一次；实现只能推进 context.step_seconds 这一个固定步长。
    virtual void substep(Scene& scene, const PhysicsStepContext& context) = 0;

    // 一帧的子步全部跑完后调用一次：物理结果回写形变骨架（物理骨骼）。
    virtual void end_frame(Scene& scene, FrameIndex frame) = 0;
};

// 空实现：票 04 在票 05 落地前用它，且**必须**发一条说明后果的警告
//（例如「本版不推进物理：物理驱动的骨骼停在动画姿态，物理后变形骨骼不做二次变形」）。
class NullPhysicsStepper final : public PhysicsStepper {
public:
    void begin_frame(Scene&, FrameIndex) override {}
    void substep(Scene&, const PhysicsStepContext&) override {}
    void end_frame(Scene&, FrameIndex) override {}
};

}  // namespace mmdm
