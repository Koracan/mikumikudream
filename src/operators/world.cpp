#include "operators/world.h"

#include "eval/ik_constraint_graph.h"
#include "operators/derived_store.h"
#include "operators/model_graphs.h"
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
#include <vector>

namespace mmdm {
namespace operators {

namespace {

using values::WorldKey;

//   The two rules a view can ask the world for: the export preview walks it from the start frame on every read, the
//   real-time preview carries the world it has and steps it on from there.
bool the_world_starts_over(const session::View &view) { return view.preview() != session::kPreviewRealTime; }

bool the_world_is_built(const DerivedStore::WorldSlot &world) {
    return world.stepper != nullptr && world.stepper->readings().has_world;
}

//   Whether the world in hand answers this read: it was built on the key this value asks for, and it was walked by the
//   rule this view asks for. The key says which world this is; it does not say by which path the world came here.
bool the_world_answers(const DerivedStore::WorldSlot &world, const WorldKey &wanted, bool starts_over) {
    return the_world_is_built(world) && world.built_on == wanted && (!starts_over || world.walked_from_the_start_frame);
}

//   The seed the rule in hand asks for, put on the world before it is read or advanced: the pre-roll and the snapshot
//   ring belong to the rule that walks the world, not to the world, so a switch that left them behind would walk the
//   world the way the rule it was built under walks it. A world seeded by the other rule is not the world this value
//   asks for, so its key goes and the next read has to walk it again.
void the_world_is_seeded_for(const EditData &edit, bool starts_over) {
    DerivedStore::WorldSlot &world = the_derived_store().world;
    if (world.stepper == nullptr)
        return;
    const PhysicsProfile &profile = the_resolved_profile(edit);
    world.stepper->set_seed_preroll(starts_over ? profile.preroll.blend_steps : 0,
                                    starts_over ? profile.preroll.hold_steps : 0);
    world.stepper->set_world_snapshots(starts_over);
    if (starts_over && !world.seeded_from_the_start_frame)
        world.built_on = WorldKey{};
    world.seeded_from_the_start_frame = starts_over;
}

//   The table a physics call reads, one row per model: the asset its bodies come from, the motion this frame samples
//   and the transform the world places it by. Built per read and kept by nobody.
std::vector<PhysicsModelSource> the_models_of(const EditData &edit) {
    return physics_model_sources_of(edit, the_derived_store().assets);
}

//   The bones this value's world can reach, and the chains the document's own graphs name into them. A bone the world
//   cannot reach carries no key that can change what the world computed, so a key on it moves not one byte of it.
PhysicsBoneSet the_physical_bone_set(const EditData &edit, const std::vector<PhysicsModelSource> &models) {
    std::vector<PhysicsGraphSource> graphs(edit.models());
    for (std::size_t model = 0; model < edit.models(); model++) {
        const IkConstraintGraph *parsed = the_carried_graph(edit, model);
        if (parsed == nullptr)
            continue;
        for (const IkConstraint &constraint : parsed->constraints) {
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
    return physics_bone_set_of(models, graphs);
}

//   The key a world is addressed by: the digest of its physics inputs (the profile, the frame rate, the substeps, the
//   gravity, the pre-roll, each model's static identity and the frame the run is seeded at, together with whether the
//   document's stepper runs) and the evaluation projected on the physical bone set. Both halves are values, so asking
//   whether the world in hand still answers this value is one comparison.
WorldKey the_world_key_of(const EditData &edit, const std::vector<PhysicsModelSource> &models) {
    const ProjectSessionOptions &options = edit.project().session();
    const PhysicsProfile &profile = the_resolved_profile(edit);
    const ResolvedPhysicsInputs inputs = resolve_physics_inputs(profile, options.substeps, edit.project().gravity());
    std::uint64_t digest = physics_world_digest(inputs, models);
    digest = digest_mix_u64(digest, options.physics ? 1u : 0u);
    digest = digest_mix_u64(digest, static_cast<std::uint64_t>(edit.start_frame()));
    WorldKey key;
    key.inputs = digest;
    key.evaluation = values::the_evaluation_the_world_reads(edit, the_physical_bone_set(edit, models));
    return key;
}

//   The pose a frame's write-back wrote, folded into the pose this store hands out for that frame: the rows the world
//   wrote go into the channel for the trip that runs after a write-back, and the frame's own rows come back afterwards.
//   The channel is where the world places its bodies, so what a fold leaves behind is the frame's own pose and never
//   the settled one - the settled one is the answer, and it is handed out from the evaluation, not from the channel.
void the_write_back_folds_into_the_pose(const EditData &edit, const session::View &view, FrameIndex frame) {
    DerivedStore &store = the_derived_store();
    DerivedStore::WorldSlot &world = store.world;
    const std::vector<DerivedStore::WrittenBackBone> &rows = world.written_back;
    if (store.rig.machine == nullptr || world.settled_frame != frame || rows.empty())
        return;
    for (const DerivedStore::WrittenBackBone &row : rows) {
        if (row.model >= store.rig.poses.size() || row.bone >= store.rig.poses.at(row.model).bones.size())
            return;
    }
    std::vector<BonePoseSample> the_frame_kept;
    the_frame_kept.reserve(rows.size());
    for (const DerivedStore::WrittenBackBone &row : rows) {
        PoseChannel &channel = store.rig.poses.at(row.model);
        the_frame_kept.push_back(channel.bones[row.bone]);
        channel.bones[row.bone] = row.sample;
    }
    const std::vector<EvaluationModelSource> models = evaluation_model_sources_of(edit, store.assets);
    //   The state this runs on is the FK pass of this frame (the pose was computed for it a moment ago), so the cheap
    //   half answers; a state that no longer holds asks for the pass over the bones again, which is the expensive half.
    if (!store.rig.machine->republish_the_physics_pass(models, store.rig.poses)) {
        const std::vector<char> every_model = {};
        store.rig.machine->republish_after_physics(models, store.rig.poses, frame, view.candidate(), every_model);
    }
    //   That trip derived the frame's pose again, from the motion it sampled: the rows the controller half wrote are not
    //   in the pose it left, so the bit goes and the next reader of the pose runs the half once more.
    store.the_pose_was_derived_again();
    for (std::size_t at = 0; at < rows.size(); at++)
        store.rig.poses.at(rows[at].model).bones[rows[at].bone] = the_frame_kept[at];
}

//   One frame of the world. The pose of that frame is in the channel by now, and the world reads that channel to place
//   its bodies and writes back into it; the substep count and the seconds one substep takes are the document's cells.
//   The rows that write-back wrote are the world's answer for this frame, and the pose this store hands out for it is
//   folded onto them - but only when the world's own account says this frame was settled: a world that advanced no step
//   wrote nothing back, and that frame's pose stays the animation one.
void the_world_steps_one_frame(const EditData &edit, const session::View &view,
                               const std::vector<PhysicsModelSource> &models, FrameIndex frame) {
    DerivedStore &store = the_derived_store();
    DerivedStore::WorldSlot &world = store.world;
    const ProjectSessionOptions &options = edit.project().session();
    const int substeps = options.substeps > 0 ? options.substeps : 1;
    const double step_seconds = the_resolved_profile(edit).step_seconds(substeps);
    world.stepper->begin_frame(models, store.rig.poses, frame);
    for (int substep = 0; substep < substeps; substep++) {
        PhysicsStepContext context;
        context.frame = frame;
        context.substep_index = substep;
        context.substep_count = substeps;
        context.step_seconds = step_seconds;
        world.stepper->substep(models, store.rig.poses, context);
    }
    world.stepper->end_frame(models, store.rig.poses, frame);
    world.substeps += substeps;
    world.moves += substeps;
    if (world.stepper->last_frame_advanced() && world.hold_the_write_back(store.rig.poses, frame))
        the_write_back_folds_into_the_pose(edit, view, frame);
}

//   The world this value asks for, built at that frame. The stepper is made once and kept; a rebuild is a request the
//   next frame's begin_frame performs, so nothing is built twice and nothing is built that no frame reads.
void the_world_is_built_again(const EditData &edit, const WorldKey &wanted, FrameIndex seed_frame, bool starts_over) {
    DerivedStore::WorldSlot &world = the_derived_store().world;
    const PhysicsProfile &profile = the_resolved_profile(edit);
    if (world.stepper == nullptr)
        world.stepper = make_bullet_physics_stepper(profile, edit.project().gravity());
    the_world_is_seeded_for(edit, starts_over);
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
    world.let_the_write_back_go();
}

}

WorldRead the_world_stands_on_the_frame(const EditData &edit, const session::View &view, FrameIndex frame) {
    DerivedStore &store = the_derived_store();
    DerivedStore::WorldSlot &world = store.world;
    const std::chrono::steady_clock::time_point started = std::chrono::steady_clock::now();
    struct ReadIsTimed {
        DerivedStore::WorldSlot &world;
        std::chrono::steady_clock::time_point started;
        ~ReadIsTimed() {
            world.elapsed_ms =
                std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - started).count();
        }
    } the_read_is_timed{world, started};
    world.hit = false;
    world.substeps = 0;

    WorldRead read;
    bind_the_assets(edit);
    const bool starts_over = the_world_starts_over(view);
    if (!edit.project().session().physics) {
        //   A document whose physics cell is off runs no world: this frame's own pose is the whole of what this read
        //   computes, and there is nothing to build.
        store.the_pose_at(edit, view, frame);
        return read;
    }
    the_world_is_seeded_for(edit, starts_over);
    const std::vector<PhysicsModelSource> models = the_models_of(edit);
    const WorldKey wanted = the_world_key_of(edit, models);
    const bool built = the_world_is_built(world);
    const FrameIndex here = built ? world.stepper->readings().world_frame : -1;
    if (the_world_answers(world, wanted, starts_over) && here == frame) {
        //   The world stands on this frame and took no substep: the pose is brought to this frame in place, so a reader
        //   of the pose pays one comparison and not one walk. A pose computed again for this frame (another view key,
        //   another edit) is the animation one until the rows the write-back wrote are folded onto it again.
        const bool the_pose_was_already_here = store.the_pose_stands_at(edit.identity(), view.frame_key(), frame);
        store.the_pose_at(edit, view, frame);
        if (!the_pose_was_already_here)
            the_write_back_folds_into_the_pose(edit, view, frame);
        world.hit = true;
        read.hit = true;
        return read;
    }
    if (!built) {
        read.rebuilt = true;
        read.walked_from = starts_over ? edit.start_frame() : frame;
    } else if (starts_over && !the_world_answers(world, wanted, starts_over)) {
        //   The export rule asks for a world walked from the start frame on the key this value asks for; a world built
        //   on another key, or one the real-time rule walked, is another world.
        read.rebuilt = true;
        read.walked_from = edit.start_frame();
    } else if (!(world.built_on == wanted) && world.built_on.inputs != wanted.inputs) {
        //   The real-time rule does not rerun a history for an edit: the world it has carries on, and only a change of
        //   the inputs half - which answers "which world is this" - throws it away.
        read.rebuilt = true;
        read.walked_from = frame;
    } else if (frame > here) {
        read.walked_from = static_cast<FrameIndex>(here + 1);
    } else if (frame == here) {
        read.walked_from = frame;
    } else if (starts_over) {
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
    } else {
        read.walked_from = frame;
    }
    if (read.rebuilt)
        the_world_is_built_again(edit, wanted, read.walked_from, starts_over);
    const bool the_tail_came_from_a_snapshot = read.restored >= 0;
    if (the_tail_came_from_a_snapshot)
        world.snapshot_restores += 1;
    for (FrameIndex at = read.walked_from; at <= frame; at++) {
        store.the_pose_at(edit, view, at);
        the_world_steps_one_frame(edit, view, models, at);
    }
    read.replayed = the_tail_came_from_a_snapshot ? static_cast<long long>(frame - read.walked_from) + 1 : 0;
    world.replayed_frames += read.replayed;
    world.built_on = wanted;
    world.walked_from_the_start_frame = starts_over;
    return read;
}

WorldBeat the_world_advances_one_beat(const EditData &edit, const session::View &view) {
    WorldBeat beat;
    if (!edit.project().session().physics || view.preview() != session::kPreviewRealTime)
        return beat;
    DerivedStore &store = the_derived_store();
    DerivedStore::WorldSlot &world = store.world;
    bind_the_assets(edit);
    const FrameIndex frame = the_frame_this_session_stands_on(edit, view);
    const std::vector<PhysicsModelSource> models = the_models_of(edit);
    const WorldKey wanted = the_world_key_of(edit, models);
    //   A beat advances the world in hand and never one it has yet to build: a world that is not standing on the cursor
    //   is carried there by the read door, and this beat takes no substep of its own.
    if (!the_world_is_built(world) || world.built_on != wanted || world.stepper->readings().world_frame != frame) {
        the_world_stands_on_the_frame(edit, view, frame);
        beat.carried = true;
        return beat;
    }
    the_world_is_seeded_for(edit, the_world_starts_over(view));
    //   The frame's own pose goes into the channel first: the world places its anchors on the pose the picture shows, so
    //   a bone dragged between two beats is what this beat is anchored to.
    store.the_pose_at(edit, view, frame);
    const int substeps = edit.project().session().substeps > 0 ? edit.project().session().substeps : 1;
    const double step_seconds = the_resolved_profile(edit).step_seconds(substeps);
    world.stepper->place_the_anchors(models, store.rig.poses);
    world.stepper->continue_substeps(models, store.rig.poses, substeps, step_seconds);
    world.substeps += substeps;
    world.moves += substeps;
    beat.advanced = world.stepper->last_frame_advanced();
    //   A beat is the real-time rule carrying the world on: what the export rule walked from the start frame is gone.
    world.walked_from_the_start_frame = false;
    if (beat.advanced && world.hold_the_write_back(store.rig.poses, frame))
        the_write_back_folds_into_the_pose(edit, view, frame);
    return beat;
}

bool reset_the_world() {
    DerivedStore::WorldSlot &world = the_derived_store().world;
    if (!the_world_is_built(world))
        return false;
    //   The payload goes with the key: the bodies, the snapshots and the frame the world stood on are what the stepper
    //   built, and it keeps only the two numbers it counts its whole life with.
    world.stepper->reset_world();
    world.let_the_write_back_go();
    world.built_on = WorldKey{};
    world.walked_from_the_start_frame = false;
    world.seeded_from_the_start_frame = false;
    world.hit = false;
    world.snapshot_restores = 0;
    world.replayed_frames = 0;
    world.substeps = 0;
    world.elapsed_ms = 0.0;
    return true;
}

WorldAccount the_world_account() {
    const DerivedStore::WorldSlot &world = the_derived_store().world;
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
    }
    return account;
}

}
}
