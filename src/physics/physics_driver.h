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
    // 「这一帧谁来推进」。给了它，驱动器就不自己碰步进器：由它先发布这一帧的**姿态通道**（世界种子
    // —— 预滚的目标姿态 —— 就是从这里取的），再走完同一条 begin_frame → N×substep → end_frame。
    // SkeletonEvaluator::evaluate 就是这一条，所以 bake / GUI / physics_probe 是**同一个世界**：
    // 预滚在三条路上都是 rest → pose，而不是「没有通道 ⇒ 目标是静置态」。
    //
    // 没有它 = 没有姿态通道（世界从建模静置态种下去）。今天**没有生产调用方**走这一支：它是判据
    // 「probe 与 bake 的逐帧姿态逐位相同」的反证臂 —— 把探针换回第二条循环就落在这里。
    std::function<void(Scene& scene, FrameIndex frame)> drive_frame;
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
        if (config.drive_frame) {
            // 这一帧由**求值器**推进：它在 begin_frame 之前把本帧的 FK/IK 姿态发布到通道上，
            // 于是建世界那一刻抓到的目标姿态就是这一帧的姿态（同一个种子，与 bake 逐位相同）。
            config.drive_frame(scene, frame);
        } else {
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
        }
        result.steps += result.substeps;
        ++result.frames;
        if (config.on_frame_end) config.on_frame_end(frame, result.substeps, result.step_seconds);
    }
    return result;
}

}  // namespace mmdm
