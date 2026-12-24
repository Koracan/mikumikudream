module;

#include "physics/physics_driver.h"
#include <utility>
#include <cstdint>
#include <string>
#include <cstddef>
#include <vector>
#include "core/evaluation_model_sources.h"
#include <memory>
#include <iterator>
#include <string_view>
#include <atomic>
#include <condition_variable>
#include <functional>
#include <mutex>
#include <thread>
#include "core/curve_eval.h"
#include "core/camera.h"
#include "core/gesture_override.h"
#include "core/physics_stepper.h"
#include "core/pose_set.h"
#include "core/physics_profile.h"

module mmdm.eval;

import mmdm.types;
import mmdm.cpu_render;
import mmdm.motion;

namespace mmdm {

namespace {

//   The rows the world's write-back wrote into the channel: one per bone a rigid body drives, collected into the one
//   vector a walk keeps for its whole run. That write-back is what says a frame settled: a world that advanced no step
//   leaves every row of the channel at the animation pose.
bool the_write_back_is_in_the_channel(const PoseSet &poses, std::vector<WorldWrittenRow> &rows) {
    rows.clear();
    bool any = false;
    for (std::size_t model = 0; model < poses.size(); model++) {
        const PoseChannel &channel = poses.at(model);
        for (std::size_t bone = 0; bone < channel.bones.size(); bone++) {
            if (!channel.bones[bone].physics_driven)
                continue;
            any = true;
            rows.push_back(WorldWrittenRow{model, bone, channel.bones[bone]});
        }
    }
    return any;
}

}

WorldInHand a_world_in_hand(WorldTable table, PhysicsStepper &stepper, PoseSet &poses,
                            const GestureOverride &candidate) {
    long long rigid_bodies = 0;
    std::vector<PhysicsModelSource> physics(table.size());
    for (std::size_t model = 0; model < table.size(); model++) {
        const ModelAsset *asset = table[model].asset;
        rigid_bodies += asset == nullptr ? 0 : static_cast<long long>(asset->rigid_bodies.size());
        physics[model].asset = asset;
        physics[model].motion = table[model].motion;
    }
    WorldInHand world{std::move(table), std::move(physics), stepper, poses, nullptr, candidate, rigid_bodies};
    return world;
}

void republish_after_write_back(SkeletonEvaluator &machine, const WorldTable &table, PoseSet &poses, FrameIndex frame,
                                const GestureOverride &candidate) {
    if (machine.republish_physics_pass(table, poses, frame))
        return;
    const std::vector<char> every_model = {};
    machine.republish_after_physics(table, poses, frame, candidate, every_model);
}

bool settle_the_world_frame(const WorldInHand &world, FrameIndex frame, std::vector<WorldWrittenRow> &rows) {
    if (!world.stepper.last_frame_advanced() || world.machine == nullptr)
        return false;
    if (!the_write_back_is_in_the_channel(world.poses, rows))
        return true;
    republish_after_write_back(*world.machine, world.table, world.poses, frame, world.candidate);
    return true;
}

const std::vector<ModelEvaluation> &frame_pose_handed_out(const WorldInHand &world, FrameIndex frame) {
    world.machine->solve_controller_half(world.table, world.poses, frame, world.candidate);
    return world.machine->results();
}

WorldWalkResult walk_the_world(const WorldWalk &walk) {
    WorldInHand &world = *walk.world;
    FrameWalk frames;
    frames.first = walk.first;
    frames.last = walk.last;
    frames.keep_from = walk.keep_from;
    frames.step = step_of_profile(*walk.profile, walk.substeps);
    frames.pose_of_frame = walk.pose_of_frame;
    std::vector<WorldWrittenRow> rows;
    frames.frame_is_walked = [&walk, &world, &rows](FrameIndex frame, FrameStep) {
        const bool advanced = settle_the_world_frame(world, frame, rows);
        if (walk.frame_is_walked)
            walk.frame_is_walked(frame, advanced, rows);
    };
    frames.keep_frame = walk.keep_frame;
    const FrameWalkResult walked = walk_frames(world.stepper, world.physics, world.poses, frames);
    WorldWalkResult result;
    result.frames = walked.frames;
    result.substeps = walked.steps;
    result.models = static_cast<long long>(world.table.size());
    result.rigid_bodies = world.rigid_bodies;
    return result;
}

}
