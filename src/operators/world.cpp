#include "operators/world.h"

#include "eval/ik_chains.h"
#include "eval/world_walk.h"
#include "operators/derived_store.h"
#include "physics/physics_bone_set.h"
#include "physics/physics_inputs.h"
#include "physics/physics_stepper_factory.h"
#include "operators/values.h"
#include "session/model_assets.h"
#include "operators/world_key.h"

#include <chrono>
#include <cstddef>
#include <cstdint>
#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace operators {

namespace {

using values::WorldKey;

//   The two rules a view can ask the world for: the export preview walks it from the start frame on every read, the
//   real-time preview carries the world it has and steps it on from there.
bool world_starts_over(const session::View &view) { return view.preview() != session::kPreviewRealTime; }

bool world_is_built(const DerivedStore::WorldSlot &world) {
    return world.stepper != nullptr && world.stepper->readings().has_world;
}

//   Whether the world in hand answers this read: it was built on the key this value asks for, and it was walked by the
//   rule this view asks for. The key says which world this is; it does not say by which path the world came here.
bool world_answers(const DerivedStore::WorldSlot &world, const WorldKey &wanted, bool starts_over) {
    return world_is_built(world) && world.built_on == wanted && (!starts_over || world.walked_from_start_frame);
}

//   The pre-roll the rule in hand runs: the one in effect where this view stands, and none at all for the real-time
//   preview, which carries the world it has instead of walking it from the start frame. The whole value goes over, so the
//   lengths, the start and the curve a world is seeded with are the ones of one value and never a mix of two.
PhysicsPrerollSettings preroll_the_rule_runs(const PhysicsPrerollSettings &in_effect, bool starts_over) {
    if (starts_over)
        return in_effect;
    PhysicsPrerollSettings off = in_effect;
    off.blend_steps = 0;
    off.hold_steps = 0;
    return off;
}

//   The seed the rule in hand asks for, put on the world before it is read or advanced: the pre-roll and the snapshot
//   ring belong to the rule that walks the world, not to the world, so a switch that left them behind would walk the
//   world the way the rule it was built under walks it. A world seeded by the other rule is not the world this value
//   asks for, so its key goes and the next read has to walk it again.
void world_is_seeded_for(const EditData &edit, const session::View &view, bool starts_over) {
    DerivedStore::WorldSlot &world = derived_store().world;
    if (world.stepper == nullptr)
        return;
    world.stepper->set_seed_preroll(preroll_the_rule_runs(preroll_in_effect(edit, view), starts_over));
    world.stepper->set_world_snapshots(starts_over);
    if (starts_over && !world.seeded_from_start_frame)
        world.built_on = WorldKey{};
    world.seeded_from_start_frame = starts_over;
}

//   The table a physics call reads, one row per model: the asset its bodies come from and the motion this frame
//   samples. Built per read and kept by nobody.
std::vector<PhysicsModelSource> models_of(const EditData &edit) {
    return physics_model_sources_of(edit, derived_store().assets);
}

//   The bones this value's world can reach, and the chains the plan names into them. A bone the world cannot reach
//   carries no key that can change what the world computed, so a key on it moves not one byte of it. A binding is read by
//   the number its record names, so the table's numbers go with the table.
PhysicsBoneSet physical_bone_set(const EditData &edit, const std::vector<PhysicsModelSource> &models) {
    std::vector<PhysicsGraphSource> graphs(edit.models());
    std::vector<int> numbers(edit.models());
    for (std::size_t model = 0; model < edit.models(); model++) {
        const ModelValue *held = edit.model_at(model);
        numbers[model] = held == nullptr ? 0 : held->model_identity();
        const ModelAsset *asset = models[model].asset;
        if (asset == nullptr)
            continue;
        const ChainPlanLookup planned = chains_planned_for(*asset);
        if (planned.plan == nullptr)
            continue;
        std::vector<IkConstraint> constraints = planned.plan->derived;
        constraints.insert(constraints.end(), planned.plan->generated.constraints.begin(),
                           planned.plan->generated.constraints.end());
        for (const IkConstraint &constraint : constraints) {
            for (const IkConstraintLink &link : constraint.links) {
                if (!link.bone_name.empty())
                    graphs[model].writes.push_back(link.bone_name);
            }
            if (!constraint.end_name.empty())
                graphs[model].reads.push_back(constraint.end_name);
            if (!constraint.goal_bone_name.empty())
                graphs[model].reads.push_back(constraint.goal_bone_name);
            if (!constraint.pole_controller.empty()) {
                graphs[model].reads.push_back(constraint.pole_controller);
                graphs[model].controllers.push_back(constraint.pole_controller);
            }
            const std::string controller = ik_constraint_controller_name(constraint);
            if (!controller.empty())
                graphs[model].controllers.push_back(controller);
        }
    }
    return physics_bone_set_of(models, graphs, numbers);
}

//   The key a world is addressed by: the digest of its physics inputs (the profile, the frame rate, the substeps, the
//   gravity, the pre-roll, each model's static identity and the frame the run is seeded at, together with whether the
//   edit data's stepper runs) and the evaluation projected on the physical bone set. Both halves are values, so asking
//   whether the world in hand still answers this value is one comparison.
WorldKey world_key_of(const EditData &edit, const session::View &view, const std::vector<PhysicsModelSource> &models) {
    const ProjectSessionOptions &options = edit.project().session();
    const PhysicsProfile &profile = resolved_profile(edit);
    const ResolvedPhysicsInputs inputs =
        resolve_physics_inputs(profile, preroll_in_effect(edit, view), options.substeps, edit.project().gravity());
    std::uint64_t digest = physics_world_digest(inputs, models);
    digest = digest_mix_u64(digest, options.physics ? 1u : 0u);
    digest = digest_mix_u64(digest, static_cast<std::uint64_t>(edit.start_frame()));
    WorldKey key;
    key.inputs = digest;
    key.evaluation = values::evaluation_world_reads(edit, physical_bone_set(edit, models));
    return key;
}

//   The world this read walks, composed out of the rows this value stands for. The machine that derives the pose is the
//   store's own, and the store builds another one when the profile or the substep count moves, so the pose of every frame
//   hands it back here before that frame is settled.
WorldInHand world_in_hand(const EditData &edit, const session::View &view) {
    DerivedStore &store = derived_store();
    WorldInHand in_hand = a_world_in_hand(evaluation_model_sources_of(edit, store.assets), *store.world.stepper,
                                          store.rig.poses, view.candidate());
    in_hand.machine = store.rig.machine.get();
    return in_hand;
}

//   What the store keeps of one settlement: the rows the world's write-back wrote are the world's own answer for that
//   frame, and a frame it wrote none on leaves the world with no settled pose at all. A frame the world advanced no step
//   on wrote nothing back either, and what the frame before it settled stands. The pose the frame hands out is derived
//   again by whoever reads it, so the half runs for that reader and not for this walk.
void the_write_back_is_taken(DerivedStore &store, FrameIndex frame, bool advanced,
                             const std::vector<WorldWrittenRow> &rows) {
    if (!advanced)
        return;
    if (rows.empty()) {
        store.world.let_write_back_go();
        return;
    }
    store.world.hold_write_back(rows, frame);
    store.pose_was_derived_again();
}

//   The fold of the world in hand, when the frame it settled is the one this read is about: a frame another step
//   settled carries other rows, and those are the ones the caller already read.
void write_back_folds_into_pose(const EditData &edit, const session::View &view, FrameIndex frame) {
    const DerivedStore::WorldSlot &world = derived_store().world;
    if (world.settled_frame != frame)
        return;
    write_back_folded_into_the_pose(edit, view, frame, world.written_back);
}

//   The world this value asks for, built at that frame. The stepper is made once and kept; a rebuild is a request the
//   next frame's begin_frame performs, so nothing is built twice and nothing is built that no frame reads.
void world_is_built_again(const EditData &edit, const session::View &view, const WorldKey &wanted,
                          FrameIndex seed_frame, bool starts_over) {
    DerivedStore::WorldSlot &world = derived_store().world;
    const PhysicsProfile &profile = resolved_profile(edit);
    if (world.stepper == nullptr)
        world.stepper = make_bullet_physics_stepper(profile, edit.project().gravity());
    world_is_seeded_for(edit, view, starts_over);
    const PhysicsWorldReadings readings = world.stepper->readings();
    PhysicsWorldRebuildNote note;
    note.previous_frame = readings.world_frame;
    note.previous_inputs_digest = readings.built_inputs_digest;
    note.wanted_inputs_digest = wanted.inputs;
    note.wanted_gravity = edit.project().gravity();
    world.stepper->request_rebuild(seed_frame, note);
    world.built_on = wanted;
    //   A world built again is a new world for a reader of the picture as well, even where the walk lands on the same pose.
    world.moves += 1;
    //   A world that is built again has settled no frame: the rows the last one wrote belong to a walk that is gone.
    world.let_write_back_go();
}

}

bool write_back_folded_into_the_pose(const EditData &edit, const session::View &view, FrameIndex frame,
                                     const std::vector<WorldWrittenRow> &rows) {
    DerivedStore &store = derived_store();
    if (store.rig.machine == nullptr || rows.empty())
        return false;
    for (const WorldWrittenRow &row : rows) {
        if (row.model >= store.rig.poses.size() || row.bone >= store.rig.poses.at(row.model).bones.size())
            return false;
    }
    //   The channel is where the world places its bodies, so what this fold leaves behind is the frame's own pose and
    //   never the settled one: the settled one is the answer, and it is handed out from the evaluation.
    std::vector<BonePoseSample> frame_kept;
    frame_kept.reserve(rows.size());
    for (const WorldWrittenRow &row : rows) {
        PoseChannel &channel = store.rig.poses.at(row.model);
        frame_kept.push_back(channel.bones[row.bone]);
        channel.bones[row.bone] = row.sample;
    }
    //   The state this runs on is the FK pass of this frame (the pose was computed for it a moment ago), so the cheap
    //   half answers; a state that no longer holds asks for the pass over the bones again, which is the expensive half.
    republish_after_write_back(*store.rig.machine, evaluation_model_sources_of(edit, store.assets), store.rig.poses,
                               frame, view.candidate());
    //   That trip derived the frame's pose again, from the motion it sampled: the rows the controller half wrote are not
    //   in the pose it left, so the bit goes and the next reader of the pose runs the half once more.
    store.pose_was_derived_again();
    for (std::size_t at = 0; at < rows.size(); at++)
        store.rig.poses.at(rows[at].model).bones[rows[at].bone] = frame_kept[at];
    return true;
}

namespace {

//   One read of the world, which both doors below are: a caller that asks for one frame is carried there, and a caller
//   that asks for a run of them hears about every frame the read settles on its way.
WorldRead the_read_of_one_frame(const EditData &edit, const session::View &view, FrameIndex frame,
                                const FrameSettlement *settled) {
    DerivedStore &store = derived_store();
    DerivedStore::WorldSlot &world = store.world;
    const std::chrono::steady_clock::time_point started = std::chrono::steady_clock::now();
    struct ReadIsTimed {
        DerivedStore::WorldSlot &world;
        std::chrono::steady_clock::time_point started;
        ~ReadIsTimed() {
            world.elapsed_ms =
                std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - started).count();
        }
    } read_is_timed{world, started};
    world.hit = false;
    world.substeps = 0;

    WorldRead read;
    bind_assets(edit);
    const bool starts_over = world_starts_over(view);
    if (!edit.project().session().physics) {
        //   Edit data whose physics cell is off runs no world: this frame's own pose is the whole of what this read
        //   computes, and there is nothing to build.
        store.pose_at(edit, view, frame);
        return read;
    }
    world_is_seeded_for(edit, view, starts_over);
    const std::vector<PhysicsModelSource> models = models_of(edit);
    const WorldKey wanted = world_key_of(edit, view, models);
    const bool built = world_is_built(world);
    const FrameIndex here = built ? world.stepper->readings().world_frame : -1;
    if (world_answers(world, wanted, starts_over) && here == frame) {
        //   The world stands on this frame and took no substep: the pose is brought to this frame in place, so a reader
        //   of the pose pays one comparison and not one walk. A pose computed again for this frame (another view key,
        //   another edit) is the animation one until the rows the write-back wrote are folded onto it again.
        const bool pose_was_already_here = store.pose_stands_at(edit.identity(), view.frame_key(), frame);
        store.pose_at(edit, view, frame);
        if (!pose_was_already_here)
            write_back_folds_into_pose(edit, view, frame);
        world.hit = true;
        read.hit = true;
        return read;
    }
    if (!built) {
        read.rebuilt = true;
        read.walked_from = starts_over ? edit.start_frame() : frame;
    } else if (starts_over && !world_answers(world, wanted, starts_over)) {
        //   The export rule asks for a world walked from the start frame on the key this value asks for; a world built
        //   on another key, or one the real-time rule walked, is another world.
        read.rebuilt = true;
        read.walked_from = edit.start_frame();
    } else if (!(world.built_on == wanted) && world.built_on.inputs != wanted.inputs) {
        //   The real-time rule does not rerun a history for an edit: the world it has carries on, and only a change of
        //   the inputs half - which answers "which world is this" - throws it away.
        read.rebuilt = true;
        read.walked_from = frame;
    } else if (!starts_over) {
        //   The real-time rule walks the frame the cursor lands on and no frame in between: it carries the world it has
        //   to that frame and steps once there, so a jump of a thousand frames costs what a jump of one costs. Only the
        //   export rule replays a gap, because that rule is the one that has to answer with the same bytes twice.
        read.walked_from = frame;
    } else if (frame > here) {
        read.walked_from = static_cast<FrameIndex>(here + 1);
    } else if (frame == here) {
        read.walked_from = frame;
    } else {
        //   A snapshot is taken at the end of a frame, so the world goes back on the newest one strictly before this
        //   frame and the frames in between are walked again, this one included. Without one the whole history runs
        //   again from the start frame.
        const FrameIndex snapshot = world.stepper->restore_nearest_snapshot(store.rig.poses, frame);
        if (snapshot < 0) {
            read.rebuilt = true;
            read.walked_from = edit.start_frame();
        } else {
            read.restored = snapshot;
            read.walked_from = static_cast<FrameIndex>(snapshot + 1);
        }
    }
    if (read.rebuilt)
        world_is_built_again(edit, view, wanted, read.walked_from, starts_over);
    const bool tail_came_from_a_snapshot = read.restored >= 0;
    if (tail_came_from_a_snapshot)
        world.snapshot_restores += 1;
    //   The frames this read walks, walked by the one walk a bake walks too: the pose of every frame goes into the
    //   channel first (the world places its bodies on it), and every walked frame is settled by that same walk.
    WorldInHand in_hand = world_in_hand(edit, view);
    WorldWalk walk;
    walk.world = &in_hand;
    walk.profile = &resolved_profile(edit);
    walk.substeps = edit.project().session().substeps;
    walk.first = read.walked_from;
    walk.last = frame;
    walk.keep_from = read.walked_from;
    walk.pose_of_frame = [&store, &edit, &view, &in_hand](FrameIndex at) {
        store.pose_at(edit, view, at);
        in_hand.machine = store.rig.machine.get();
    };
    walk.frame_is_walked = [&store, settled](FrameIndex at, bool advanced, const std::vector<WorldWrittenRow> &rows) {
        the_write_back_is_taken(store, at, advanced, rows);
        if (settled != nullptr)
            (*settled)(at, advanced, rows);
    };
    const WorldWalkResult walked = walk_the_world(walk);
    world.substeps += walked.substeps;
    world.moves += walked.substeps;
    read.replayed = tail_came_from_a_snapshot ? static_cast<long long>(frame - read.walked_from) + 1 : 0;
    world.replayed_frames += read.replayed;
    world.built_on = wanted;
    world.walked_from_start_frame = starts_over;
    return read;
}

}

WorldRead world_stands_on_frame(const EditData &edit, const session::View &view, FrameIndex frame) {
    return the_read_of_one_frame(edit, view, frame, nullptr);
}

WorldRead world_walked_over_a_run(const EditData &edit, const session::View &view, FrameIndex first, FrameIndex last,
                                  const FrameSettlement &settled) {
    const WorldRead landed = the_read_of_one_frame(edit, view, first, nullptr);
    //   The frame the world landed on is settled by that read whether it took a step there or not, so its rows are the
    //   ones the world in hand already carries; a frame it took no step on carries none.
    DerivedStore::WorldSlot &world = derived_store().world;
    const bool settled_there = world.settled_frame == first;
    settled(first, settled_there, world.written_back);
    if (last <= first)
        return landed;
    return the_read_of_one_frame(edit, view, last, &settled);
}

WorldBeat world_advances_one_beat(const EditData &edit, const session::View &view) {
    WorldBeat beat;
    if (!edit.project().session().physics || view.preview() != session::kPreviewRealTime)
        return beat;
    DerivedStore &store = derived_store();
    DerivedStore::WorldSlot &world = store.world;
    bind_assets(edit);
    const FrameIndex frame = frame_this_session_stands_on(edit, view);
    const std::vector<PhysicsModelSource> models = models_of(edit);
    const WorldKey wanted = world_key_of(edit, view, models);
    //   A beat advances the world in hand and never one it has yet to build: a world that is not standing on the cursor
    //   is carried there by the read door, and this beat takes no substep of its own.
    if (!world_is_built(world) || world.built_on != wanted || world.stepper->readings().world_frame != frame) {
        world_stands_on_frame(edit, view, frame);
        beat.carried = true;
        return beat;
    }
    world_is_seeded_for(edit, view, world_starts_over(view));
    //   The frame's own pose goes into the channel first: the world places its anchors on the pose the picture shows, so
    //   a bone dragged between two beats is what this beat is anchored to.
    store.pose_at(edit, view, frame);
    const int substeps = edit.project().session().substeps > 0 ? edit.project().session().substeps : 1;
    const double step_seconds = resolved_profile(edit).step_seconds(substeps);
    world.stepper->place_anchors(models, store.rig.poses);
    world.stepper->continue_substeps(models, store.rig.poses, substeps, step_seconds);
    world.substeps += substeps;
    world.moves += substeps;
    beat.advanced = world.stepper->last_frame_advanced();
    //   A beat is the real-time rule carrying the world on: what the export rule walked from the start frame is gone.
    world.walked_from_start_frame = false;
    if (beat.advanced) {
        WorldInHand in_hand = world_in_hand(edit, view);
        std::vector<WorldWrittenRow> rows;
        settle_the_world_frame(in_hand, frame, rows);
        the_write_back_is_taken(store, frame, true, rows);
    }
    return beat;
}

bool reset_world() {
    DerivedStore::WorldSlot &world = derived_store().world;
    if (!world_is_built(world))
        return false;
    //   The payload goes with the key: the bodies, the snapshots and the frame the world stood on are what the stepper
    //   built, and it keeps only the two numbers it counts its whole life with. The pose in hand goes too: the rows the
    //   world wrote back are what a reader still sees there, and a world built again must not be seeded from them.
    world.stepper->reset_world();
    world.let_write_back_go();
    derived_store().the_pose_no_longer_stands();
    world.built_on = WorldKey{};
    world.walked_from_start_frame = false;
    world.seeded_from_start_frame = false;
    world.hit = false;
    world.snapshot_restores = 0;
    world.replayed_frames = 0;
    world.substeps = 0;
    world.elapsed_ms = 0.0;
    return true;
}

WorldAccount world_account() {
    const DerivedStore::WorldSlot &world = derived_store().world;
    WorldAccount account;
    account.snapshot_restores = world.snapshot_restores;
    account.replayed_frames = world.replayed_frames;
    account.hit = world.hit;
    account.substeps = world.substeps;
    account.moves = world.moves;
    account.elapsed_ms = world.elapsed_ms;
    if (world.stepper != nullptr) {
        const PhysicsWorldReadings readings = world.stepper->readings();
        account.world_builds = readings.world_builds;
        account.steps = readings.steps;
        account.has_preroll = readings.has_world;
        account.preroll = world.stepper->settling();
    }
    return account;
}

}
}
