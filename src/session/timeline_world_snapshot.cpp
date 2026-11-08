#include "session/timeline.h"

#include "core/physics_stepper.h"

#include <string>

namespace mmdm {
namespace session {

//    A snapshot is taken at the end of a frame, so putting the world back on the one a frame was taken on leaves
//    that frame's own pose channel behind: a rewind always puts the world back on the newest snapshot STRICTLY
//    before the target and replays the frames in between, the target frame included. The tail is therefore at most
//    one snapshot interval long, whatever the frame depth is.
FrameIndex TimelineSession::put_the_world_back(FrameIndex target, FrameIndex *restored) {
    if (restored != nullptr)
        *restored = -1;
    const FrameIndex start = static_cast<FrameIndex>(request_.start_frame);
    if (owned_stepper_ == nullptr)
        return start;
    const FrameIndex snapshot = owned_stepper_->restore_nearest_snapshot(poses_, target);
    if (snapshot < 0) {
        if (world_frame_ != -1 && target < world_frame_)
            log_.push_back("[INFO] timeline: scrubbing backwards (the world is at " + std::to_string(world_frame_) +
                           " frames, the target " + std::to_string(target) +
                           "): no snapshot of this world lies before it, so the physics world is REBUILT from the"
                           " start frame (" +
                           std::to_string(start) + ") and runs continuously to the target frame");
        return start;
    }
    if (restored != nullptr)
        *restored = snapshot;
    derived_.world_rebuild.from_a_snapshot = true;
    log_.push_back("[INFO] timeline: scrubbing backwards (the world is at " + std::to_string(world_frame_) +
                   " frames, the target " + std::to_string(target) +
                   "): the world was KEPT and put back on its snapshot of frame " + std::to_string(snapshot) +
                   ", so only frames " + std::to_string(snapshot + 1) + ".." + std::to_string(target) + " (" +
                   std::to_string(target - snapshot) + ") are replayed");
    return static_cast<FrameIndex>(snapshot + 1);
}

bool TimelineSession::note_the_replayed_frame(FrameIndex frame, FrameIndex *mismatch) {
    if (!world_starts_over() || owned_stepper_ == nullptr || owned_stepper_->snapshot_readings().interval <= 0)
        return true;
    const std::string watermark = pose_watermark();
    const auto seen = replay_watermarks_.find(frame);
    if (seen == replay_watermarks_.end()) {
        replay_watermarks_[frame] = watermark;
        return true;
    }
    if (!derived_.world_rebuild.from_a_snapshot || seen->second == watermark)
        return true;
    if (mismatch != nullptr && *mismatch < 0)
        *mismatch = frame;
    return false;
}

void TimelineSession::name_the_world_account(TimelineFrameSample &sample) const {
    const PhysicsWorldReadings world = world_readings();
    sample.world_inputs_digest = world.built_inputs_digest;
    sample.world_steps = world.steps;
    sample.world_steps_at_frame_begin = world.steps_at_frame_begin;
    sample.world_substeps = world.substeps;
}

}
}
