#pragma once

import mmdm.types;
#include "core/pose_set.h"
#include "core/physics_stepper.h"
#include "physics/physics_inputs.h"

#include <functional>
#include <vector>

namespace mmdm {

//   How far one frame of the world steps and how long each step is. Both are read off the profile here and nowhere
//   else, so the export preview and the bake cannot walk a frame by two rules.
struct FrameStep {
    int substeps = 1;
    double step_seconds = 0.0;
};

inline int substeps_in_hand(int substeps) { return substeps > 0 ? substeps : 1; }

inline FrameStep step_of_profile(const PhysicsProfile &profile, int substeps) {
    FrameStep step;
    step.substeps = substeps_in_hand(substeps);
    step.step_seconds = profile.step_seconds(step.substeps);
    return step;
}

//   One walk of the world: the frames it runs and the slice of them the caller keeps, plus the two moments a caller
//   takes part in - the pose the world is about to place its bodies on, and the frame it has just left. Every walked
//   frame is counted and handed to the second; only the frames at or after keep_from are kept, and a frame before it is
//   walked for the world it carries and never for its own value. That slice is the whole of what a write window is.
struct FrameWalk {
    FrameIndex first = 0;
    FrameIndex last = 0;
    FrameIndex keep_from = 0;
    FrameStep step;
    std::function<void(FrameIndex)> pose_of_frame;
    std::function<void(FrameIndex, FrameStep)> frame_is_walked;
    std::function<void(FrameIndex)> keep_frame;
};

struct FrameWalkResult {
    long long frames = 0;
    long long steps = 0;
};

inline FrameWalkResult walk_frames(PhysicsStepper &stepper, const std::vector<PhysicsModelSource> &models,
                                   PoseSet &poses, const FrameWalk &walk) {
    FrameWalkResult result;
    stepper.set_substeps(walk.step.substeps);
    for (long long index = walk.first; index <= static_cast<long long>(walk.last); ++index) {
        const FrameIndex frame = static_cast<FrameIndex>(index);
        if (walk.pose_of_frame)
            walk.pose_of_frame(frame);
        stepper.begin_frame(models, poses, frame);
        for (int substep = 0; substep < walk.step.substeps; ++substep) {
            PhysicsStepContext context;
            context.frame = frame;
            context.substep_index = substep;
            context.substep_count = walk.step.substeps;
            context.step_seconds = walk.step.step_seconds;
            stepper.substep(models, poses, context);
        }
        stepper.end_frame(models, poses, frame);
        ++result.frames;
        result.steps += walk.step.substeps;
        if (walk.frame_is_walked)
            walk.frame_is_walked(frame, walk.step);
        if (frame >= walk.keep_from && walk.keep_frame)
            walk.keep_frame(frame);
    }
    return result;
}

}
