#include "operators_next/world.h"

#include "eval/ik_constraint_graph.h"
#include "operators_next/derived_store.h"
#include "operators_next/model_graphs.h"
#include "physics/physics_bone_set.h"
#include "physics/physics_inputs.h"
#include "physics/physics_stepper_factory.h"
#include "session/model_assets.h"
#include "session/world_key.h"

#include <chrono>
#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace mmdm {
namespace operators {

namespace {

using session::WorldKey;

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
    key.evaluation = session::the_evaluation_the_world_reads(edit, the_physical_bone_set(edit, models));
    return key;
}

//   One frame of the world. The pose of that frame is in the channel by now, and the world reads that channel to place
//   its bodies and writes back into it; the substep count and the seconds one substep takes are the document's cells.
void the_world_steps_one_frame(const EditData &edit, const std::vector<PhysicsModelSource> &models, FrameIndex frame) {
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
}

//   The world this value asks for, built at that frame. The stepper is made once and kept; a rebuild is a request the
//   next frame's begin_frame performs, so nothing is built twice and nothing is built that no frame reads.
void the_world_is_built_again(const EditData &edit, const WorldKey &wanted, FrameIndex seed_frame, bool starts_over) {
    DerivedStore::WorldSlot &world = the_derived_store().world;
    const PhysicsProfile &profile = the_resolved_profile(edit);
    if (world.stepper == nullptr)
        world.stepper = make_bullet_physics_stepper(profile, edit.project().gravity());
    //   The pre-roll is part of the rule the world is seeded by, and the snapshot ring serves the rule that walks back:
    //   the real-time preview has no history to walk back into.
    world.stepper->set_seed_preroll(starts_over ? profile.preroll.blend_steps : 0,
                                    starts_over ? profile.preroll.hold_steps : 0);
    world.stepper->set_world_snapshots(starts_over);
    const PhysicsWorldReadings readings = world.stepper->readings();
    PhysicsWorldRebuildNote note;
    note.previous_frame = readings.world_frame;
    note.previous_inputs_digest = readings.built_inputs_digest;
    note.wanted_inputs_digest = wanted.inputs;
    note.wanted_gravity = edit.project().gravity();
    world.stepper->request_rebuild(seed_frame, note);
    world.built_on = wanted;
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
    const std::vector<PhysicsModelSource> models = the_models_of(edit);
    const WorldKey wanted = the_world_key_of(edit, models);
    const bool built = the_world_is_built(world);
    const FrameIndex here = built ? world.stepper->readings().world_frame : -1;
    if (the_world_answers(world, wanted, starts_over) && here == frame) {
        //   The world stands on this frame and took no substep: the pose is brought to this frame in place, so a reader
        //   of the pose pays one comparison and not one walk.
        store.the_pose_at(edit, view, frame);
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
        the_world_steps_one_frame(edit, models, at);
    }
    read.replayed = the_tail_came_from_a_snapshot ? static_cast<long long>(frame - read.walked_from) + 1 : 0;
    world.replayed_frames += read.replayed;
    world.built_on = wanted;
    world.walked_from_the_start_frame = starts_over;
    return read;
}

bool reset_the_world() {
    DerivedStore::WorldSlot &world = the_derived_store().world;
    if (!the_world_is_built(world))
        return false;
    //   The payload goes with the key: the bodies, the snapshots and the frame the world stood on are what the stepper
    //   built, and it keeps only the two numbers it counts its whole life with.
    world.stepper->reset_world();
    world.built_on = WorldKey{};
    world.walked_from_the_start_frame = false;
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
