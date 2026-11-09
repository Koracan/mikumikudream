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
    if (the_world() == nullptr)
        return start;
    const FrameIndex world_frame = world_readings().world_frame;
    const FrameIndex snapshot = the_world()->restore_nearest_snapshot(poses_, target);
    if (snapshot < 0) {
        if (world_frame >= 0 && target < world_frame) {
            log_.push_back("[INFO] timeline: scrubbing backwards (the target " + std::to_string(target) +
                           " lies before the frame the world has walked to): no snapshot of this world lies before"
                           " it, so the physics world is REBUILT from the start frame (" +
                           std::to_string(start) + ") and runs continuously to the target frame");
        }
        return start;
    }
    if (restored != nullptr)
        *restored = snapshot;
    log_.push_back("[INFO] timeline: scrubbing backwards (the target " + std::to_string(target) +
                   " lies before the frame the world has walked to): the world was KEPT and put back on its snapshot"
                   " of frame " +
                   std::to_string(snapshot) + ", so only frames " + std::to_string(snapshot + 1) + ".." +
                   std::to_string(target) + " (" + std::to_string(target - snapshot) + ") are replayed");
    return static_cast<FrameIndex>(snapshot + 1);
}

//   自证由那一条答案自己的门承担：这一帧已经有一条答案记着它第一次交出来的字节，而从快照回来重放的这一帧
//   交出来的不是那一份 —— 就只丢那一条。这条判据里没有"整个世界废掉、这一趟重来"这一档：一条坏条目不上升
//   为错误，也不让世界为它重建一次。
bool TimelineSession::note_the_replayed_frame(FrameIndex frame, bool from_a_snapshot, FrameIndex *mismatch) {
    if (!from_a_snapshot || the_world() == nullptr || the_world()->snapshot_readings().interval <= 0)
        return true;
    const FrameCacheEntry *entry = derived_.frames.find(frame);
    if (entry == nullptr || entry->state.pose_sha256.empty())
        return true;
    const std::string watermark = pose_watermark();
    if (entry->state.pose_sha256 == watermark)
        return true;
    const std::string held = entry->state.pose_sha256;
    derived_.frames.forget(frame);
    derived_.records.erase(frame);
    if (mismatch != nullptr && *mismatch < 0)
        *mismatch = frame;
    log_.push_back("[INFO] timeline: frame " + std::to_string(frame) +
                   " came back from a snapshot with other bytes than the answer already held for it (" + held + " -> " +
                   watermark +
                   "): that one answer is dropped and this frame is computed again; the world"
                   " is not rebuilt and this is not an error");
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
