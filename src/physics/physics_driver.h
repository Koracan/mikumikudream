#pragma once

#include "core/physics_stepper.h"
#include "physics/physics_inputs.h"

#include <functional>
#include <vector>

namespace mmdm {

struct PhysicsDriverConfig {
    int frames = 90;
    FrameIndex start_frame = 0;
    ResolvedPhysicsInputs inputs;
    std::function<void(FrameIndex frame)> drive_frame;
    std::function<void(FrameIndex frame, int substep_count, double step_seconds)> on_frame_end;
};

struct PhysicsDriverResult {
    int frames = 0;
    int substeps = 2;
    long long steps = 0;
    double step_seconds = 0.0;
};

inline PhysicsDriverResult drive_physics(PhysicsStepper &stepper, const std::vector<PhysicsModelSource> &models,
                                         PoseSet &poses, const PhysicsDriverConfig &config) {
    PhysicsDriverResult result;
    result.substeps = config.inputs.substeps;
    result.step_seconds = config.inputs.step_seconds;
    stepper.set_substeps(result.substeps);
    for (int i = 0; i < config.frames; ++i) {
        const FrameIndex frame = config.start_frame + i;
        if (config.drive_frame) {
            config.drive_frame(frame);
        } else {
            stepper.begin_frame(models, poses, frame);
            for (int k = 0; k < result.substeps; ++k) {
                PhysicsStepContext context;
                context.frame = frame;
                context.substep_index = k;
                context.substep_count = result.substeps;
                context.step_seconds = result.step_seconds;
                stepper.substep(models, poses, context);
            }
            stepper.end_frame(models, poses, frame);
        }
        result.steps += result.substeps;
        ++result.frames;
        if (config.on_frame_end)
            config.on_frame_end(frame, result.substeps, result.step_seconds);
    }
    return result;
}

}
