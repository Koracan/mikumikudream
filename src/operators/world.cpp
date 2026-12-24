module;
#include "core/editor_camera.h"

#include "core/evaluation_model_sources.h"
#include "physics/physics_driver.h"
#include "physics/physics_stepper_factory.h"
#include <chrono>
#include <cstddef>
#include <cstdint>
#include <memory>
#include <span>
#include <string>
#include <utility>
#include <vector>
#include "core/project_value.h"
#include "core/physics_profile.h"
#include "core/physics_stepper.h"
#include "core/pose_set.h"
#include "core/display_options.h"
#include "core/viewport_site.h"
#include <array>
#include <map>
#include "core/camera.h"
#include <deque>
#include "core/physics_report.h"
#include <functional>
#include "core/physics_snapshot.h"
#include "core/gesture_override.h"

module mmdm.operator_values;

import mmdm.cpu_render;
import mmdm.crossings;
import mmdm.edit;
import mmdm.eval;
import mmdm.gizmo;
import mmdm.math;
import mmdm.merkle;
import mmdm.model;
import mmdm.motion;
import mmdm.operator_base;
import mmdm.persistent;
import mmdm.session;
import mmdm.types;

namespace mmdm {
namespace operators {

namespace {

PhysicsPrerollSettings preroll_without_a_history(const PhysicsPrerollSettings &in_effect) {
    PhysicsPrerollSettings off = in_effect;
    off.blend_steps = 0;
    off.hold_steps = 0;
    return off;
}

WorldInHand realtime_in_hand(const EditData &edit, const session::View &view) {
    DerivedStore &store = derived_store();
    WorldInHand in_hand = a_world_in_hand(evaluation_model_sources_of(edit, store.assets), *store.world.stepper,
                                          store.rig.poses, view.candidate());
    in_hand.machine = store.rig.machine.get();
    return in_hand;
}

struct RealtimeStep {
    bool advanced = false;
    std::shared_ptr<const WorldState> state;
};

RealtimeStep step_realtime_frame(DerivedStore::WorldSlot &slot, const std::vector<PhysicsModelSource> &physics,
                                 PoseSet &poses, FrameIndex frame, FrameStep step,
                                 const std::shared_ptr<const WorldState> &before) {
    RealtimeStep result;
    if (slot.stepper == nullptr)
        return result;
    if (before != nullptr)
        slot.stepper->resume_world(before);
    FrameWalk walk;
    walk.first = frame;
    walk.last = frame;
    walk.keep_from = frame;
    walk.step = step;
    walk.frame_is_walked = [&](FrameIndex, FrameStep) {
        result.advanced = slot.stepper->last_frame_advanced();
        result.state = slot.stepper->world_state();
    };
    walk_frames(*slot.stepper, physics, poses, walk);
    return result;
}

void settle_realtime_frame(const EditData &edit, const session::View &view, FrameIndex frame, bool advanced) {
    if (!advanced)
        return;
    DerivedStore &store = derived_store();
    DerivedStore::WorldSlot &slot = store.world;
    if (slot.stepper == nullptr)
        return;
    WorldInHand in_hand = realtime_in_hand(edit, view);
    std::vector<WorldWrittenRow> rows;
    const bool settled = settle_the_world_frame(in_hand, frame, rows);
    if (!settled)
        return;
    store.rig.write_back_folded = true;
    if (rows.empty()) {
        slot.let_write_back_go();
        return;
    }
    slot.hold_write_back(rows, frame);
    store.pose_was_derived_again();
}

void seed_realtime_world(const EditData &edit, const session::View &view, FrameIndex frame,
                         const Identity &configuration, const std::vector<PhysicsModelSource> &physics,
                         const PhysicsProfile &profile, const Vec3 &gravity, FrameStep step) {
    DerivedStore &store = derived_store();
    DerivedStore::WorldSlot &slot = store.world;
    const PhysicsPrerollSettings preroll = preroll_without_a_history(preroll_in_effect(edit, view));
    const bool reuse_stepper = slot.stepper != nullptr && slot.built_configuration == configuration;
    if (!reuse_stepper) {
        slot.stepper = make_bullet_physics_stepper(profile, gravity);
        slot.stepper->set_substeps(step.substeps);
    }
    slot.stepper->set_seed_preroll(preroll);
    slot.stepper->set_substeps(step.substeps);
    store.the_pose_no_longer_stands();
    store.pose_at(edit, view, frame);
    slot.stepper->build_world(physics, store.rig.poses, frame);
    slot.state = slot.stepper->world_state();
    slot.built = true;
    slot.built_configuration = configuration;
    slot.last_frame = -1;
    slot.builds += 1;
    slot.moves += 1;
    slot.let_write_back_go();
}

WorldRead export_frame_read(const EditData &edit, const session::View &view, FrameIndex frame) {
    DerivedStore &store = derived_store();
    const ExportWorldRead out = export_world_frame(edit, view.candidate(), frame);
    WorldRead read;
    read.hit = out.hit;
    read.walked_from = out.walked_from;
    const bool settled_already =
        store.pose_stands_at(edit.identity(), view.frame_key(), frame) && store.rig.write_back_folded;
    if (!settled_already) {
        store.the_pose_no_longer_stands();
        store.pose_at(edit, view, frame);
        if (out.output != nullptr && !out.output->written_back.empty()) {
            write_back_folded_into_the_pose(edit, view, frame, out.output->written_back);
        } else {
            store.rig.write_back_folded = true;
        }
    }
    store.pose_at(edit, view, frame);
    return read;
}

WorldRead realtime_frame_read(const EditData &edit, const session::View &view, FrameIndex frame) {
    DerivedStore &store = derived_store();
    DerivedStore::WorldSlot &slot = store.world;
    const std::chrono::steady_clock::time_point started = std::chrono::steady_clock::now();
    struct ReadIsTimed {
        DerivedStore::WorldSlot &slot;
        std::chrono::steady_clock::time_point started;
        ~ReadIsTimed() {
            slot.elapsed_ms =
                std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - started).count();
        }
    } timed{slot, started};
    slot.hit = false;
    slot.substeps = 0;
    WorldRead read;
    bind_assets(edit);
    if (!edit.project().session().physics) {
        store.pose_at(edit, view, frame);
        return read;
    }
    const PhysicsProfile &profile = resolved_profile(edit);
    const FrameStep step = step_of_profile(profile, edit.project().session().substeps);
    const std::vector<PhysicsModelSource> physics = physics_model_sources_of(edit, store.assets);
    const Identity configuration = identity_of_world_configuration(edit, preroll_in_effect(edit, view));
    const Identity evaluation = edit.identity();
    const bool built_here = slot.built && slot.stepper != nullptr;
    if (!built_here || slot.built_configuration != configuration) {
        read.walked_from = frame;
        seed_realtime_world(edit, view, frame, configuration, physics, profile, edit.project().gravity(), step);
        const std::shared_ptr<const WorldState> root = slot.state;
        const RealtimeStep stepped = step_realtime_frame(slot, physics, store.rig.poses, frame, step, root);
        slot.state = stepped.state;
        slot.last_frame = frame;
        slot.built_evaluation = evaluation;
        slot.substeps += step.substeps;
        slot.moves += step.substeps;
        settle_realtime_frame(edit, view, frame, stepped.advanced);
        return read;
    }
    if (slot.last_frame == frame && slot.built_evaluation == evaluation) {
        const bool settled_already =
            store.pose_stands_at(edit.identity(), view.frame_key(), frame) && store.rig.write_back_folded;
        store.pose_at(edit, view, frame);
        if (!settled_already && slot.settled_frame == frame && !slot.written_back.empty())
            write_back_folded_into_the_pose(edit, view, frame, slot.written_back);
        slot.hit = true;
        read.hit = true;
        return read;
    }
    read.walked_from = frame;
    store.the_pose_no_longer_stands();
    store.pose_at(edit, view, frame);
    const std::shared_ptr<const WorldState> before = slot.state;
    const RealtimeStep stepped = step_realtime_frame(slot, physics, store.rig.poses, frame, step, before);
    slot.state = stepped.state;
    slot.last_frame = frame;
    slot.built_evaluation = evaluation;
    slot.substeps += step.substeps;
    slot.moves += step.substeps;
    settle_realtime_frame(edit, view, frame, stepped.advanced);
    return read;
}

WorldAccount account_from_history() {
    const ExportWorldSummary summary = export_world_summary();
    WorldAccount account;
    account.world_builds = summary.world_builds;
    account.snapshot_restores = summary.snapshot_restores;
    account.replayed_frames = summary.replayed_frames;
    account.hit = summary.hit;
    account.substeps = summary.substeps;
    account.steps = summary.steps;
    account.moves = summary.moves;
    account.elapsed_ms = summary.elapsed_ms;
    account.has_preroll = summary.has_world;
    account.preroll = summary.preroll;
    return account;
}

WorldAccount account_from_realtime() {
    const DerivedStore::WorldSlot &slot = derived_store().world;
    WorldAccount account;
    account.world_builds = slot.builds;
    account.hit = slot.hit;
    account.substeps = slot.substeps;
    account.moves = slot.moves;
    account.elapsed_ms = slot.elapsed_ms;
    if (slot.stepper != nullptr) {
        const PhysicsWorldReadings readings = slot.stepper->readings();
        account.steps = readings.steps;
        account.has_preroll = readings.has_world;
        if (readings.has_world)
            account.preroll = slot.stepper->settling();
    }
    return account;
}

}

bool write_back_folded_into_the_pose(const EditData &edit, const session::View &view, FrameIndex frame,
                                     std::span<const WorldWrittenRow> rows) {
    DerivedStore &store = derived_store();
    if (store.rig.machine == nullptr || rows.empty())
        return false;
    for (const WorldWrittenRow &row : rows) {
        if (row.model >= store.rig.poses.size() || row.bone >= store.rig.poses.at(row.model).bones.size())
            return false;
    }
    std::vector<BonePoseSample> frame_kept;
    frame_kept.reserve(rows.size());
    for (const WorldWrittenRow &row : rows) {
        PoseChannel &channel = store.rig.poses.at(row.model);
        frame_kept.push_back(channel.bones[row.bone]);
        BonePoseSample applied = row.sample;
        if (!applied.physics_position)
            applied.position = channel.bones[row.bone].position;
        channel.bones[row.bone] = applied;
    }
    republish_after_write_back(*store.rig.machine, evaluation_model_sources_of(edit, store.assets), store.rig.poses,
                               frame, view.candidate());
    store.pose_was_derived_again();
    store.rig.write_back_folded = true;
    for (std::size_t at = 0; at < rows.size(); at++)
        store.rig.poses.at(rows[at].model).bones[rows[at].bone] = frame_kept[at];
    return true;
}

WorldRead world_stands_on_frame(const EditData &edit, const session::View &view, FrameIndex frame) {
    DerivedStore &store = derived_store();
    const bool export_rule = view.preview() != session::kPreviewRealTime;
    store.world_account_export = export_rule;
    if (!edit.project().session().physics) {
        store.pose_at(edit, view, frame);
        return WorldRead{};
    }
    if (export_rule)
        return export_frame_read(edit, view, frame);
    return realtime_frame_read(edit, view, frame);
}

WorldBeat world_advances_one_beat(const EditData &edit, const session::View &view) {
    WorldBeat beat;
    if (!edit.project().session().physics || view.preview() != session::kPreviewRealTime)
        return beat;
    DerivedStore &store = derived_store();
    store.world_account_export = false;
    DerivedStore::WorldSlot &slot = store.world;
    bind_assets(edit);
    const FrameIndex frame = frame_this_session_stands_on(edit, view);
    const PhysicsProfile &profile = resolved_profile(edit);
    const FrameStep step = step_of_profile(profile, edit.project().session().substeps);
    const std::vector<PhysicsModelSource> physics = physics_model_sources_of(edit, store.assets);
    const Identity configuration = identity_of_world_configuration(edit, preroll_in_effect(edit, view));
    const Identity evaluation = edit.identity();
    if (!slot.built || slot.stepper == nullptr || slot.built_configuration != configuration ||
        slot.built_evaluation != evaluation || slot.last_frame != frame) {
        world_stands_on_frame(edit, view, frame);
        beat.carried = true;
        return beat;
    }
    store.pose_at(edit, view, frame);
    const std::shared_ptr<const WorldState> before = slot.state;
    const RealtimeStep stepped = step_realtime_frame(slot, physics, store.rig.poses, frame, step, before);
    slot.state = stepped.state;
    slot.substeps += step.substeps;
    slot.moves += step.substeps;
    beat.advanced = stepped.advanced;
    settle_realtime_frame(edit, view, frame, stepped.advanced);
    return beat;
}

bool reset_world() {
    DerivedStore &store = derived_store();
    DerivedStore::WorldSlot &slot = store.world;
    if (!slot.built || slot.stepper == nullptr)
        return false;
    if (slot.stepper != nullptr)
        slot.stepper->reset_world();
    slot.built = false;
    slot.built_configuration = Identity{};
    slot.built_evaluation = Identity{};
    slot.last_frame = -1;
    slot.state.reset();
    slot.let_write_back_go();
    store.the_pose_no_longer_stands();
    slot.hit = false;
    slot.substeps = 0;
    slot.elapsed_ms = 0.0;
    store.world_account_export = false;
    return true;
}

WorldAccount world_account() {
    return derived_store().world_account_export ? account_from_history() : account_from_realtime();
}

WorldAccount world_account_for_view(const session::View &view) {
    return view.preview() != session::kPreviewRealTime ? account_from_history() : account_from_realtime();
}

}
}
