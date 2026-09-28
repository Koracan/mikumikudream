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
    // 「起始帧」（CONTEXT.md 的「起始帧」；ADR-0009）：**这一帧内不推进物理** —— 它的输出就是这一帧
    // 的姿态（这里没有求值器发布姿态，所以就是刚体被摆好的那个初值），物理从下一帧开始。默认 true，
    // 与求值器（SkeletonEvaluator）在起始帧上跳过 substep 是同一条语义；置 false 只留给"想看老行为"
    // 的反证实验，正常路径不要用。
    bool skip_start_frame = true;
    // 每帧的全部子步跑完、end_frame 之后调用一次（自检收数据用）。
    std::function<void(FrameIndex frame, int substep_count, double step_seconds)> on_frame_end;
};

struct PhysicsDriverResult {
    int frames = 0;
    int substeps = 2;
    long long steps = 0;
    double step_seconds = 0.0;
    // 起始帧上被跳过的子步数（ADR-0009）。调用方用它核对"本帧确实一个子步都没跑"，
    // 而不是从 steps 反推（steps 只回答"一共跑了多少"）。
    long long start_frame_substeps_skipped = 0;
};

inline PhysicsDriverResult drive_physics(PhysicsStepper& stepper, Scene& scene, const PhysicsDriverConfig& config) {
    PhysicsDriverResult result;
    result.substeps = config.substeps;
    result.step_seconds = 1.0 / (config.frame_rate * static_cast<double>(config.substeps));
    for (int i = 0; i < config.frames; ++i) {
        const FrameIndex frame = config.start_frame + i;
        stepper.begin_frame(scene, frame);
        // 起始帧不推进物理（ADR-0009）：begin_frame 照常（世界要在这一帧建起来、模式 0 的刚体要摆好），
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
