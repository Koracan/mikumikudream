// begin_frame → N 次 substep → end_frame 调用。dt 由 resolve_physics_inputs() 交进来（唯一来源），
// **不做任何浮点累加**。
#pragma once

#include "core/physics_stepper.h"
#include "physics/physics_inputs.h"

#include <functional>

namespace mmdm {

struct PhysicsDriverConfig {
    int frames = 90;
    FrameIndex start_frame = 0;
    // N 与 dt 都从这一份世界输入里来：驱动器不再自己算 1/(frame_rate*N)。
    ResolvedPhysicsInputs inputs;
    std::function<void(FrameIndex frame, int substep_count, double step_seconds)> on_frame_end;
};

struct PhysicsDriverResult {
    int frames = 0;
    int substeps = 2;
    long long steps = 0;
    double step_seconds = 0.0;
};

inline PhysicsDriverResult drive_physics(PhysicsStepper& stepper, Scene& scene, const PhysicsDriverConfig& config) {
    PhysicsDriverResult result;
    result.substeps = config.inputs.substeps;
    result.step_seconds = config.inputs.step_seconds;
    // 建世界（含预滚）要用与可见帧同一个固定步长，所以 N 在 begin_frame 之前就说清楚。
    stepper.set_substeps(result.substeps);
    for (int i = 0; i < config.frames; ++i) {
        const FrameIndex frame = config.start_frame + i;
        stepper.begin_frame(scene, frame);
        for (int k = 0; k < result.substeps; ++k) {
            PhysicsStepContext context;
            context.frame = frame;
            context.substep_index = k;
            context.substep_count = result.substeps;
            context.step_seconds = result.step_seconds;
            stepper.substep(scene, context);
        }
        stepper.end_frame(scene, frame);
        result.steps += result.substeps;
        ++result.frames;
        if (config.on_frame_end) config.on_frame_end(frame, result.substeps, result.step_seconds);
    }
    return result;
}

}  // namespace mmdm
