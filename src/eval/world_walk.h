#pragma once

import mmdm.types;
#include "core/evaluation_model_sources.h"
#include "core/gesture_override.h"
#include "core/physics_profile.h"
#include "core/physics_stepper.h"
#include "core/pose_set.h"
#include "eval/skeleton_evaluator.h"

#include <cstddef>
#include <functional>
#include <vector>

namespace mmdm {

//   The composition of one world, one row per model index: the asset that model's bones and bodies come from, the motion
//   that drives it, where it stands and the number the edit data carries. It is what the world reads and not editing
//   data, so each edit data composes a different table per world.
using WorldTable = std::vector<EvaluationModelSource>;

//   One bone the world's write-back wrote: the model it stands in, the bone, and the sample the world left there.
struct WorldWrittenRow {
    std::size_t model = 0;
    std::size_t bone = 0;
    BonePoseSample sample;
};

//   One world in hand: its table, the table one physics call reads out of it (derived here once, so a walk of a thousand
//   frames composes its world once), the world itself, the pose channel they exchange and the gesture candidate a
//   derivation reads. The machine is the bones' own: a caller that keeps one sets it here before the first frame, and one
//   that lets a store build another for another profile sets it as that store derives the pose.
struct WorldInHand {
    WorldTable table;
    std::vector<PhysicsModelSource> physics;
    PhysicsStepper &stepper;
    PoseSet &poses;
    SkeletonEvaluator *machine = nullptr;
    GestureOverride candidate;
    long long rigid_bodies = 0;
};

WorldInHand a_world_in_hand(WorldTable table, PhysicsStepper &stepper, PoseSet &poses,
                            const GestureOverride &candidate);

//   What one walk cost and what it was made of: the frames it walked, the substeps it pushed, and the models and rigid
//   bodies its table carried.
struct WorldWalkResult {
    long long frames = 0;
    long long substeps = 0;
    long long models = 0;
    long long rigid_bodies = 0;
};

//   One walk of one world: the two ends of the run, the frames the caller keeps from, the profile and the substep count
//   one frame steps by, and the three moments a caller takes part in. The pose of a frame enters the channel first (the
//   world places its bodies on it), the frame is then settled, and the reader is handed every walked frame with what the
//   settlement found. Only the frames at or after keep_from are kept, and a frame before it is walked for the world it
//   carries and never for its own value.
struct WorldWalk {
    WorldInHand *world = nullptr;
    const PhysicsProfile *profile = nullptr;
    int substeps = 1;
    FrameIndex first = 0;
    FrameIndex last = 0;
    FrameIndex keep_from = 0;
    std::function<void(FrameIndex)> pose_of_frame;
    std::function<void(FrameIndex, bool, const std::vector<WorldWrittenRow> &)> frame_is_walked;
    std::function<void(FrameIndex)> keep_frame;
};

WorldWalkResult walk_the_world(const WorldWalk &walk);

//   The settlement of one walked frame, once the world has stepped it: the world has written its answer back into the
//   channel, the pose of the frame is derived again from that answer - by the cheap pass, and by the whole trip over the
//   models when that pass has no state of theirs to run on - and rows receives the rows that write-back wrote. False: no
//   step was taken, so rows are left as they were and nothing of that frame was settled. True with no rows: the world
//   wrote nothing back, and the frame's pose stays the animation one.
bool settle_the_world_frame(const WorldInHand &world, FrameIndex frame, std::vector<WorldWrittenRow> &rows);

//   The pose of the frame the world's write-back left behind, derived again from it. A caller that folded those rows back
//   onto a pose it derived again for that frame runs this instead of the whole settlement.
void republish_after_write_back(SkeletonEvaluator &machine, const WorldTable &table, PoseSet &poses, FrameIndex frame,
                                const GestureOverride &candidate);

//   The pose a settled frame hands out: the controller half is the last step of every derivation of a pose, so a caller
//   that takes the pose here and a caller whose store takes it later read one answer. Taking it is what runs the half.
const std::vector<ModelEvaluation> &frame_pose_handed_out(const WorldInHand &world, FrameIndex frame);

}
