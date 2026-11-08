#include "session/timeline.h"
#include "core/env.h"

#include "core/physics_stepper.h"
#include "eval/motion_edit.h"
#include "eval/vmd_draft.h"
#include "session/digest_sources.h"
#include "session/phase_ledger.h"
#include "io/json_writer.h"
#include "io/nanoem_support.h"
#include "io/pmx_reader.h"
#include "io/vmd_reader.h"
#include "physics/physics_inputs.h"
#include "core/physics_profile.h"
#include "physics/physics_stepper_factory.h"
#include "report/manifest.h"
#include "report/digest.h"

#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <string>
#include <vector>

#include "session/timeline_internal.h"

namespace mmdm {
namespace session {

bool world_start_point_for(const std::string &preview, WorldStartPoint *out) {
    if (preview == kPreviewExport) {
        if (out != nullptr)
            *out = WorldStartPoint::StartFrame;
        return true;
    }
    if (preview == kPreviewRealTime) {
        if (out != nullptr)
            *out = WorldStartPoint::CurrentState;
        return true;
    }
    return false;
}

std::string world_start_point_text(WorldStartPoint point) {
    return point == WorldStartPoint::CurrentState ? std::string("current-state") : std::string("start-frame");
}

std::string world_rebuild_reason_text(WorldRebuildReason reason) {
    switch (reason) {
    case WorldRebuildReason::NoSnapshot:
        return std::string("no-snapshot");
    case WorldRebuildReason::SnapshotMismatch:
        return std::string("snapshot-mismatch");
    case WorldRebuildReason::InputsChanged:
        return std::string("world-inputs-changed");
    case WorldRebuildReason::SameFrameRerun:
        return std::string("same-frame-rerun");
    case WorldRebuildReason::None:
        break;
    }
    return std::string(kWorldRebuildReasonNone);
}

namespace {

//   The same-frame rerun belongs to the export preview: only a preview that rebuilds the world from the start
//   frame has to discard a frame it already ran, while the real-time preview carries its world forward.
bool the_same_frame_rerun_is_the_export_previews(WorldStartPoint start) { return start == WorldStartPoint::StartFrame; }

}

ExportWorldPolicy::ExportWorldPolicy(WorldStartPoint start) : start_(start) {}

WorldRebuildReason ExportWorldPolicy::rebuild_reason(const PhysicsStepper &stepper, FrameIndex target,
                                                     const WantedWorldInputs &wanted, bool *tail_rejected) const {
    if (tail_rejected != nullptr && *tail_rejected) {
        *tail_rejected = false;
        return WorldRebuildReason::SnapshotMismatch;
    }
    const PhysicsWorldReadings readings = stepper.readings();
    if (readings.world_frame < 0)
        return WorldRebuildReason::None;
    WorldRebuildReason reason = WorldRebuildReason::None;
    if (wanted.digest != readings.built_inputs_digest) {
        reason = WorldRebuildReason::InputsChanged;
    } else if (starts_over() && target < readings.world_frame) {
        reason = stepper.can_rewind_to(target) ? WorldRebuildReason::None : WorldRebuildReason::NoSnapshot;
    } else if (the_same_frame_rerun_is_the_export_previews(start_) && target == readings.world_frame &&
               readings.steps != readings.steps_at_frame_begin) {
        reason = WorldRebuildReason::SameFrameRerun;
    }
    return reason;
}

WorldRebuildReason ExportWorldPolicy::apply(PhysicsStepper &stepper, FrameIndex target, const WantedWorldInputs &wanted,
                                            bool *tail_rejected) {
    const WorldRebuildReason reason = rebuild_reason(stepper, target, wanted, tail_rejected);
    if (reason == WorldRebuildReason::None)
        return reason;
    const PhysicsWorldReadings before = stepper.readings();
    PhysicsWorldRebuildNote note;
    note.previous_frame = before.world_frame;
    note.previous_inputs_digest = before.built_inputs_digest;
    note.wanted_inputs_digest = wanted.digest;
    note.wanted_gravity = wanted.gravity;
    stepper.request_rebuild(target, note);
    return reason;
}

void TimelineSession::apply_world_input_injection(FrameIndex frame) {
    if (inject_world_input_frame_ < 0 || frame != inject_world_input_frame_)
        return;
    if (injected_world_input_)
        return;
    injected_world_input_ = true;
    if (inject_world_input_mode_ == "none")
        return;
    PhysicsWorldInputSwap swap;
    if (inject_world_input_mode_ == "profile-identity") {
        swap.has_profile_identity = true;
        swap.profile_identity = world_profile_.name + "+injected";
        world_profile_.name = swap.profile_identity;
    } else {
        return;
    }
    owned_stepper_->inject_world_inputs(swap);
    log_.push_back("[WARN] timeline: $MMDM_TIMELINE_WORLD_INPUT_FROM_ENV=" + inject_world_input_mode_ +
                   " is set at frame " + std::to_string(frame) +
                   ": the world input of this session comes from the environment, so ONE world input is changed"
                   " on purpose and the export policy must see a different world-input watermark and rebuild the"
                   " world (a simulation of an outside world, not a normal path).");
}

SeedPreroll seed_preroll_for(WorldStartPoint start, const PhysicsProfile &profile) {
    SeedPreroll seed;
    if (start == WorldStartPoint::StartFrame) {
        seed.blend_steps = profile.preroll.blend_steps;
        seed.hold_steps = profile.preroll.hold_steps;
    }
    return seed;
}

void TimelineSession::apply_seed_preroll() {
    if (owned_stepper_ == nullptr)
        return;
    const SeedPreroll seed = seed_preroll_for(world_policy_.start(), world_profile_);
    owned_stepper_->set_seed_preroll(seed.blend_steps, seed.hold_steps);
    apply_world_snapshots();
}

void TimelineSession::apply_world_snapshots() {
    if (owned_stepper_ == nullptr)
        return;
    owned_stepper_->set_world_snapshots(request_.world_snapshots && world_policy_.starts_over());
}

WantedWorldInputs TimelineSession::wanted_world_inputs() const {
    PhysicsProfile seeded = world_profile_;
    const SeedPreroll seed = seed_preroll_for(world_policy_.start(), world_profile_);
    seeded.preroll.blend_steps = seed.blend_steps;
    seeded.preroll.hold_steps = seed.hold_steps;
    const ResolvedPhysicsInputs inputs = resolve_physics_inputs(seeded, request_.substeps, edit_.project().gravity());
    return WantedWorldInputs{physics_world_digest(inputs, physics_model_sources_of(edit_, assets_)), inputs.gravity};
}

PhysicsWorldReadings TimelineSession::world_readings() const {
    return owned_stepper_ != nullptr ? owned_stepper_->readings() : PhysicsWorldReadings{};
}

PhysicsReportBuilds TimelineSession::physics_report_builds() const {
    return owned_stepper_ != nullptr ? owned_stepper_->report_builds() : PhysicsReportBuilds{};
}

PhysicsSnapshotReadings TimelineSession::snapshot_readings() const {
    return owned_stepper_ != nullptr ? owned_stepper_->snapshot_readings() : PhysicsSnapshotReadings{};
}

bool TimelineSession::the_edit_at_hand_reaches_the_world() {
    const PhysicsEditTouch touch = the_edit_being_refreshed_;
    the_edit_being_refreshed_ = PhysicsEditTouch{};
    //   With physics off there is no stepper to ask: the touch still says whether this edit moved the scene's camera
    //   track, which drives no bone, or something a pose is made of.
    if (owned_stepper_ == nullptr)
        return !touch.scene_camera;
    return owned_stepper_->does_this_edit_reach_the_world(physics_model_sources_of(edit_, assets_), poses_, touch,
                                                          static_cast<FrameIndex>(world_frame_));
}

WorldRebuildReason TimelineSession::advance_world_policy(FrameIndex seed_frame) {
    if (owned_stepper_ == nullptr)
        return WorldRebuildReason::None;
    apply_world_input_injection(seed_frame);
    apply_seed_preroll();
    const WorldRebuildReason reason =
        world_policy_.apply(*owned_stepper_, seed_frame, wanted_world_inputs(), &derived_.readings.the_world_tail_was_rejected);
    if (reason != WorldRebuildReason::None)
        derived_.world_rebuild.rebuild_requests++;
    return reason;
}

PreviewSwitchReadings TimelineSession::switch_preview(WorldStartPoint point) {
    PreviewSwitchReadings readings;
    readings.to = world_start_point_text(point);
    readings.from = world_start_point_text(world_policy_.start());
    if (evaluator_ == nullptr) {
        readings.problem = "[FAIL] timeline: this timeline session was never opened - there is no preview to switch";
        return readings;
    }
    const FrameIndex frame = static_cast<FrameIndex>(display_frame_ >= 0 ? display_frame_ : request_.start_frame);
    if (!frame_in_live_range(frame)) {
        readings.problem = out_of_range_text(frame);
        return readings;
    }
    readings.frame = frame;
    readings.has_world = owned_stepper_ != nullptr;
    readings.world_existed_before = world_frame_ >= 0;
    readings.world_frame_before = world_frame_;
    readings.evaluations_before = evaluations_;
    readings.rewinds_before = derived_.world_rebuild.rewinds;
    const long long requests_before = derived_.world_rebuild.rebuild_requests;
    if (owned_stepper_ != nullptr)
        readings.steps_before = owned_stepper_->readings().steps;

    world_policy_ = ExportWorldPolicy(point);
    meta_.world_start = world_start_point_text(point);
    derived_.records.clear();
    replay_watermarks_.clear();

    if (point == WorldStartPoint::StartFrame) {
        derived_.frames.clear();
        world_frame_ = -1;
        world_results_stale_ = false;
        const TimelineFrameSample &sample = go_to(frame);
        if (!last_error_.empty()) {
            readings.problem = last_error_;
            return readings;
        }
        readings.replayed = true;
        readings.replay_from = static_cast<FrameIndex>(request_.start_frame);
        readings.replay_to = frame;
        readings.rebuild_reason = sample.world_rebuild_reason;
    }

    readings.world_frame_after = world_frame_;
    readings.evaluations_after = evaluations_;
    readings.rewinds_after = derived_.world_rebuild.rewinds;
    readings.rebuild_requests = derived_.world_rebuild.rebuild_requests - requests_before;
    readings.rebuilt = readings.rebuild_requests > 0;
    if (owned_stepper_ != nullptr)
        readings.steps_after = owned_stepper_->readings().steps;
    readings.ok = true;
    readings.text =
        std::string(point == WorldStartPoint::StartFrame
                        ? "the world was REBUILT synchronously and ran continuously from the start frame " +
                              std::to_string(request_.start_frame) + " to frame " + std::to_string(frame) +
                              " (the pre-roll is part of that world's seed)"
                        : "the world was KEPT (it carries the state it has: nothing was reseeded, nothing was"
                          " replayed, the world frame did not move)") +
        " | world_rebuilt=" + (readings.rebuilt ? "1" : "0") +
        " rebuild_requests=" + std::to_string(readings.rebuild_requests) +
        " rebuild_reason=" + readings.rebuild_reason + " replayed=" +
        (readings.replayed ? (std::to_string(readings.replay_from) + "->" + std::to_string(readings.replay_to))
                           : std::string("none")) +
        " world_frame=" + std::to_string(readings.world_frame_before) + "->" +
        std::to_string(readings.world_frame_after) + " stepper_steps=" + std::to_string(readings.steps_before) + "->" +
        std::to_string(readings.steps_after) + " evaluations=" + std::to_string(readings.evaluations_before) + "->" +
        std::to_string(readings.evaluations_after) + " rewinds=" + std::to_string(readings.rewinds_before) + "->" +
        std::to_string(readings.rewinds_after) + " has_world=" + (readings.has_world ? "1" : "0") +
        " world_start=" + readings.to;
    log_.push_back("[INFO] timeline: preview switch (world start " + readings.from + " -> " + readings.to +
                   "): " + readings.text);
    return readings;
}

PhysicsResetReadings TimelineSession::reset_physics() {
    PhysicsResetReadings readings;
    if (evaluator_ == nullptr) {
        readings.problem = "[FAIL] timeline: this timeline session was never opened - there is no physics to reset";
        return readings;
    }
    if (owned_stepper_ == nullptr) {
        readings.problem = "this session has no physics world at all (profile 'none' -> an empty stepper):"
                           " there is nothing to reseed. Nothing was done.";
        return readings;
    }
    const FrameIndex frame = static_cast<FrameIndex>(display_frame_ >= 0 ? display_frame_ : request_.start_frame);
    if (!frame_in_live_range(frame)) {
        readings.problem = out_of_range_text(frame);
        return readings;
    }
    readings.frame = frame;
    readings.world_frame_before = world_frame_;
    readings.evaluations_before = evaluations_;
    readings.steps_before = owned_stepper_->readings().steps;

    apply_seed_preroll();

    const PhysicsWorldReadings before = owned_stepper_->readings();
    PhysicsWorldRebuildNote note;
    note.previous_frame = before.world_frame;
    note.previous_inputs_digest = before.built_inputs_digest;
    const WantedWorldInputs wanted = wanted_world_inputs();
    note.wanted_inputs_digest = wanted.digest;
    note.wanted_gravity = wanted.gravity;
    owned_stepper_->request_rebuild(frame, note);
    readings.requests = true;
    derived_.world_rebuild.rebuild_requests++;
    readings.rebuild_requests = 1;

    {
        PhaseTimer timer(Phase::RealTimeWorldAdvance);
        evaluator_->evaluate(evaluation_model_sources_of(edit_, assets_), poses_, frame);
        run_the_ik_half(frame);
        evaluations_++;
        the_resident_state_holds_this_version();
        the_channel_is_behind_the_picture_ = false;
    }
    world_frame_ = static_cast<int>(frame);
    world_results_stale_ = false;
    derived_.records.clear();
    replay_watermarks_.clear();
    readings.world_frame_after = world_frame_;
    readings.evaluations_after = evaluations_;
    readings.requests_total = derived_.world_rebuild.rebuild_requests;
    readings.steps_after = owned_stepper_->readings().steps;
    readings.ok = true;
    readings.text =
        "the world was DISCARDED and reseeded at frame " + std::to_string(frame) +
        " (from that frame's own pose - the frame the session stands on, frame number unchanged)" +
        " and it carried on: this frame's physics was taken on that frame again" +
        " | reseeded_at=" + std::to_string(frame) + " rebuild_requests=" + std::to_string(readings.rebuild_requests) +
        " requests_total=" + std::to_string(readings.requests_total) +
        " world_frame=" + std::to_string(readings.world_frame_before) + "->" +
        std::to_string(readings.world_frame_after) + " stepper_steps=" + std::to_string(readings.steps_before) + "->" +
        std::to_string(readings.steps_after) + " evaluations=" + std::to_string(readings.evaluations_before) + "->" +
        std::to_string(readings.evaluations_after) + " world_start=" + world_start_point_text(world_policy_.start());
    log_.push_back("[INFO] timeline: reset physics: " + readings.text);
    return readings;
}

bool TimelineSession::world_stands_on_the_cursor() const {
    return owned_stepper_ != nullptr && world_frame_ >= 0 && world_frame_ == display_frame_ && !world_results_stale_;
}

TimelineSession::SameFrameConditions TimelineSession::same_frame_conditions(FrameIndex frame) const {
    SameFrameConditions conditions;
    conditions.same_frame = evaluator_ != nullptr && evaluator_->resident_frame() == frame;
    conditions.edit_version_unchanged = resident_edit_identity_ == edit_.identity();
    conditions.gesture_unchanged = resident_gesture_version_ == gesture_version_;
    conditions.on_the_cursor = world_stands_on_the_cursor();
    return conditions;
}

std::vector<char> TimelineSession::the_models_whose_pose_moved(FrameIndex frame) const {
    std::vector<char> moved(edit_.models(), 0);
    if (evaluator_ == nullptr)
        return moved;
    const auto held_identity = [this](std::size_t model) -> Identity {
        return model < resident_model_identities_.size() ? resident_model_identities_[model] : Identity{};
    };
    const auto its_identity = [this](std::size_t model) -> Identity {
        const ModelValue *held = edit_.model_at(model);
        return held == nullptr ? Identity{} : held->identity();
    };
    bool a_model_was_named = false;
    for (std::size_t model = 0; model < moved.size(); model++) {
        if (its_identity(model) != held_identity(model))
            a_model_was_named = true;
    }
    const bool the_edit_named_no_model = edit_.identity() != resident_edit_identity_ && !a_model_was_named;
    const bool the_frame_moved = evaluator_->resident_frame() != frame;
    for (std::size_t model = 0; model < moved.size(); model++) {
        const bool its_own_edit_moved = its_identity(model) != held_identity(model);
        //   Only the document's own graph makes the IK half write into this row: a graph derived from the model on
        //   demand carries no controller constraint, so that row is not written by it.
        if (the_frame_moved || the_edit_named_no_model || its_own_edit_moved || the_document_graph(model) != nullptr)
            moved[model] = 1;
    }
    return moved;
}

bool TimelineSession::continue_the_world_one_beat() {
    if (!world_stands_on_the_cursor()) {
        //   一拍是"在游标上走一拍"：世界不在游标上时先把它带到游标（走移动游标那一条唯一的路），再走这一拍；
        //   否则钟照响、画面不动，而这一格没有判词说得出口。
        go_to(static_cast<FrameIndex>(display_frame_));
        if (!last_error_.empty() || !world_stands_on_the_cursor())
            return false;
    }
    const FrameIndex frame = static_cast<FrameIndex>(world_frame_);
    bool advanced = false;
    {
        PhaseTimer timer(Phase::RealTimeWorldAdvance);
        //   拍与拍之间那几条拖动帧只走到这里：世界这一拍才读通道，于是通道也在这一拍才往前走到画面那一份上。
        if (the_channel_is_behind_the_picture_) {
            evaluator_->publish_the_pose_the_world_reads(evaluation_model_sources_of(edit_, assets_), poses_);
            the_channel_is_behind_the_picture_ = false;
        }
        //   帧号没动、姿态动过的那一拍（拖动、数值输入）：世界按姿态通道里此刻的那一份摆锚，再推这一拍的子步。
        const std::vector<PhysicsModelSource> models = physics_model_sources_of(edit_, assets_);
        owned_stepper_->place_the_anchors(models, poses_);
        owned_stepper_->continue_substeps(models, poses_, meta_.substeps, meta_.step_seconds);
        advanced = owned_stepper_->last_frame_advanced();
        if (advanced) {
            //   The fast path runs the trip after the physics write-back on the state the last
            //   evaluation left; the whole trip re-samples the motion and runs the FK pass again.
            const bool fast =
                same_frame_conditions(frame).all_hold() &&
                evaluator_->republish_the_physics_pass(evaluation_model_sources_of(edit_, assets_), poses_);
            if (!fast) {
                evaluator_->republish_after_physics(evaluation_model_sources_of(edit_, assets_), poses_, frame,
                                                    the_models_whose_pose_moved(frame));
                the_resident_state_holds_this_version();
            }
            run_the_ik_half(frame);
            world_results_stale_ = false;
        }
    }
    return advanced;
}

Identity the_projection_the_world_reads(const EditData &edit) {
    const Identity leaves[4] = {edit.model_slots().identity(), edit.order().identity(), edit.profile_identity(),
                                edit.project().identity()};
    return merkle_identity("session.world-projection", leaves, 4, std::string());
}

bool TimelineSession::world_results_are_stale() const {
    //   世界写过一回的那一帧，只有在它写的是手上这份值的投影时还算答案：投影动了（哪怕只是一根带刚体的骨）
    //   这一问就是"陈旧"，没有人需要在写完时替它标一笔。
    return world_results_stale_ ||
           (world_frame_ >= 0 && world_projection_ != the_projection_the_world_reads(edit_));
}

bool TimelineSession::seek_world(FrameIndex target, TimelineFrameSample *sample) {
    const FrameIndex start = static_cast<FrameIndex>(request_.start_frame);
    const FrameIndex phys_before = static_cast<FrameIndex>(world_frame_);
    const bool starts_over = world_starts_over();
    FrameIndex from = start;
    FrameIndex restored = -1;
    if (world_frame_ == -1) {
        from = start;
    } else if (target > world_frame_) {
        from = static_cast<FrameIndex>(world_frame_ + 1);
    } else if (target == world_frame_) {
        from = target;
    } else if (starts_over) {
        from = put_the_world_back(target, &restored);
    } else {
        from = target;
    }
    //   世界站在这一帧、结果也不陈旧，这一问的答案就还是这一帧的字节 —— 但只有当驻留的那一份求值就是手上
    //   这份值算出来的。键是值的身份：写完马上读，帧号没动而驻留的那一份还是上一份值的样子，于是这里不答，
    //   下面那条重放把这一帧重新算一遍（同一份值重算出来还是同一份字节）。
    if (world_frame_ == target && !world_results_stale_ && resident_edit_identity_ == edit_.identity()) {
        if (sample != nullptr) {
            sample->phys_world_frame = phys_before;
            sample->world_frame_after = static_cast<FrameIndex>(world_frame_);
        }
        return true;
    }
    FrameIndex replayed_from = from;
    //   The models this seek reads do not move while it runs: the table is built once and every frame of the
    //   replay is handed the same read-only view of it.
    const std::vector<EvaluationModelSource> models = evaluation_model_sources_of(edit_, assets_);
    for (int attempt = 0; attempt < 2; attempt++) {
        FrameIndex mismatch = -1;
        {
            PhaseTimer timer(Phase::EvaluationReplay);
            for (FrameIndex frame = replayed_from; frame <= target; frame++) {
                const WorldRebuildReason rebuilt = advance_world_policy(frame);
                if (rebuilt != WorldRebuildReason::None) {
                    derived_.world_rebuild.rewinds++;
                    log_.push_back("[INFO] timeline: the physics world was rebuilt at frame " + std::to_string(frame) +
                                   " (" + world_rebuild_reason_text(rebuilt) + ")");
                    if (sample != nullptr)
                        sample->world_rebuild_reason = world_rebuild_reason_text(rebuilt);
                    derived_.world_rebuild.from_a_snapshot = false;
                }
                evaluator_->evaluate(models, poses_, frame);
                run_the_ik_half(frame);
                evaluations_++;
                the_resident_state_holds_this_version();
                the_channel_is_behind_the_picture_ = false;
                note_the_replayed_frame(frame, &mismatch);
            }
        }
        if (mismatch < 0 || !derived_.world_rebuild.from_a_snapshot || attempt != 0)
            break;
        //   A frame this session had already computed came out of the snapshot path with other bytes: the world
        //   cannot be put back on that snapshot exactly, so it is discarded and this seek is run again from the
        //   start frame - once - rather than handing back a frame that is not the frame it names.
        log_.push_back("[WARN] timeline: the world snapshot could not be put back exactly (frame " +
                       std::to_string(mismatch) +
                       " no longer carries the bytes it had the first time): the physics world is discarded and this"
                       " seek is run again from the start frame (" +
                       std::to_string(start) + "), once");
        if (sample != nullptr)
            sample->world_rebuild_reason = world_rebuild_reason_text(WorldRebuildReason::SnapshotMismatch);
        derived_.readings.the_world_tail_was_rejected = true;
        restored = -1;
        replayed_from = start;
    }
    const long long replayed =
        restored >= 0 && target >= replayed_from ? static_cast<long long>(target - replayed_from) + 1 : 0;
    derived_.world_rebuild.from_a_snapshot = restored >= 0;
    derived_.world_rebuild.replayed_after_snapshot += replayed;
    world_frame_ = target;
    world_results_stale_ = false;
    if (sample != nullptr) {
        sample->phys_world_frame = phys_before;
        sample->world_frame_after = static_cast<FrameIndex>(world_frame_);
        sample->world_restored_frame = restored;
        sample->world_replayed = replayed;
        sample->physics_advanced = owned_stepper_ != nullptr && owned_stepper_->last_frame_advanced();
    }
    return true;
}

}
}
