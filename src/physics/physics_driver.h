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
    // 的姿态（这里没有求值器发布姿态，所以就是刚体被摆好的那个初值），物理从下一帧开始。默认 true，
    // 与求值器（SkeletonEvaluator）在起始帧上跳过 substep 是同一条语义；置 false 只留给"想看老行为"
    // 的反证实验，正常路径不要用。
    bool skip_start_frame = true;
    std::function<void(FrameIndex frame, int substep_count, double step_seconds)> on_frame_end;
};

struct PhysicsDriverResult {
    int frames = 0;
    int substeps = 2;
    long long steps = 0;
    double step_seconds = 0.0;
    long long start_frame_substeps_skipped = 0;
};

inline PhysicsDriverResult drive_physics(PhysicsStepper& stepper, Scene& scene, const PhysicsDriverConfig& config) {
    PhysicsDriverResult result;
    result.substeps = config.substeps;
    result.step_seconds = 1.0 / (config.frame_rate * static_cast<double>(config.substeps));
    for (int i = 0; i < config.frames; ++i) {
        const FrameIndex frame = config.start_frame + i;
        stepper.begin_frame(scene, frame);
        // 但 substep 一次都不调用 —— 于是这一帧的产物就是初值本身（零速度）。
        const bool skip = config.skip_start_frame && frame == config.start_frame;
        for (int k = 0; !skip && k < config.substeps; ++k) {
            PhysicsStepContext context;
            context.frame = frame;
            context.substep_index = k;
            context.substep_count = config.substeps;
            context.step_seconds = result.step_seconds;
            stepper.substep(scene, context);
        }
        stepper.end_frame(scene, frame);
        if (skip && config.substeps > 0) result.start_frame_substeps_skipped += config.substeps;
        result.steps += skip ? 0 : config.substeps;
        ++result.frames;
        if (config.on_frame_end) config.on_frame_end(frame, config.substeps, result.step_seconds);
    }
    return result;
}

}  // namespace mmdm
