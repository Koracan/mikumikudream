// 逐帧驱动物理的**最小**驱动（票 05 的自检算子用它，票 04 的求值器落地后会用同一套调用顺序）。
//
// 为什么单独写：本票不能改 src/eval（票 04 的目录），也不等它并进树。这里刻意只做一件事：
// 把「整数帧号 + 子步号」翻译成 PhysicsStepContext，并按冻结接口的顺序
// begin_frame → N 次 substep → end_frame 调用。时间由 1/(frame_rate*N) 算出来，**不做任何浮点累加**。
#pragma once

#include "core/physics_stepper.h"

#include <functional>

namespace mmdm {

struct PhysicsDriverConfig {
    int frames = 90;
    FrameIndex start_frame = 0;
    int substeps = 2;
    double frame_rate = 30.0;
    // 每帧的全部子步跑完、end_frame 之后调用一次（自检收数据用）。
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
    result.substeps = config.substeps;
    result.step_seconds = 1.0 / (config.frame_rate * static_cast<double>(config.substeps));
    for (int i = 0; i < config.frames; ++i) {
        const FrameIndex frame = config.start_frame + i;
        stepper.begin_frame(scene, frame);
        for (int k = 0; k < config.substeps; ++k) {
            PhysicsStepContext context;
            context.frame = frame;
            context.substep_index = k;
            context.substep_count = config.substeps;
            context.step_seconds = result.step_seconds;
            stepper.substep(scene, context);
        }
        stepper.end_frame(scene, frame);
        result.steps += config.substeps;
        ++result.frames;
        if (config.on_frame_end) config.on_frame_end(frame, config.substeps, result.step_seconds);
    }
    return result;
}

}  // namespace mmdm
