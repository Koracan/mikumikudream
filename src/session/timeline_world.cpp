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
#include "physics/physics_profile.h"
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
namespace gui {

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

//   The counter-proof switch: the edit judgment is replaced by the one that answers "it reaches the world" every
//   time, which is how every edit was judged before the closure existed.
bool the_judgment_always_says_it_reaches() {
    const char *text = mmdm::environment("MMDM_TIMELINE_ALWAYS_TOUCHES_THE_WORLD");
    return text != nullptr && std::strcmp(text, "1") == 0;
}

WorldRebuildReason weakened_rebuild_judgment() {
    const char *text = mmdm::environment("MMDM_TIMELINE_WEAKEN_REBUILD_JUDGMENT");
    if (text == nullptr)
        return WorldRebuildReason::None;
    const std::string name(text);
    if (name == "no-snapshot")
        return WorldRebuildReason::NoSnapshot;
    if (name == "world-inputs-changed")
        return WorldRebuildReason::InputsChanged;
    if (name == "same-frame-rerun")
        return WorldRebuildReason::SameFrameRerun;
    return WorldRebuildReason::None;
}

//   The same-frame rerun belongs to the export preview: only a preview that rebuilds the world from the start
//   frame has to discard a frame it already ran, while the real-time preview carries its world forward.
bool the_same_frame_rerun_is_the_export_previews(WorldStartPoint start) {
    const char *text = mmdm::environment("MMDM_TIMELINE_RERUN_THE_SAME_FRAME_EVERYWHERE");
    return (text != nullptr && std::strcmp(text, "1") == 0) || start == WorldStartPoint::StartFrame;
}

void note_the_same_frame_rerun_injection(std::vector<std::string> *log) {
    const char *text = mmdm::environment("MMDM_TIMELINE_RERUN_THE_SAME_FRAME_EVERYWHERE");
    if (text == nullptr || std::strcmp(text, "1") != 0)
        return;
    static bool noted = false;
    if (noted)
        return;
    noted = true;
    log->push_back(
        "[WARN] timeline: $MMDM_TIMELINE_RERUN_THE_SAME_FRAME_EVERYWHERE=1 is injected: the same-frame rerun is"
        " judged in the real-time preview too, so a read of the frame the world stands on discards and reseeds the"
        " world there instead of letting it carry on. This is a TEST INJECTION (counter-proof of 'the same-frame"
        " rerun belongs to the export preview'), not a normal path.");
}

}

ExportWorldPolicy::ExportWorldPolicy(WorldStartPoint start) : start_(start), weakened_(weakened_rebuild_judgment()) {}

WorldRebuildReason ExportWorldPolicy::rebuild_reason(const PhysicsStepper &stepper, FrameIndex target,
                                                     std::uint64_t wanted_inputs_digest) const {
    if (tail_rejected_) {
        tail_rejected_ = false;
        return WorldRebuildReason::SnapshotMismatch;
    }
    const PhysicsWorldReadings readings = stepper.readings();
    if (readings.world_frame < 0)
        return WorldRebuildReason::None;
    WorldRebuildReason reason = WorldRebuildReason::None;
    if (wanted_inputs_digest != readings.built_inputs_digest) {
        reason = WorldRebuildReason::InputsChanged;
    } else if (starts_over() && target < readings.world_frame) {
        reason = stepper.can_rewind_to(target) ? WorldRebuildReason::None : WorldRebuildReason::NoSnapshot;
    } else if (the_same_frame_rerun_is_the_export_previews(start_) && target == readings.world_frame &&
               readings.steps != readings.steps_at_frame_begin) {
        reason = WorldRebuildReason::SameFrameRerun;
    }
    if (reason != WorldRebuildReason::None && reason == weakened_)
        return WorldRebuildReason::None;
    return reason;
}

WorldRebuildReason ExportWorldPolicy::apply(PhysicsStepper &stepper, Scene &scene, FrameIndex target,
                                            std::uint64_t wanted_inputs_digest) {
    const WorldRebuildReason reason = rebuild_reason(stepper, target, wanted_inputs_digest);
    if (reason == WorldRebuildReason::None)
        return reason;
    const PhysicsWorldReadings before = stepper.readings();
    PhysicsWorldRebuildNote note;
    note.previous_frame = before.world_frame;
    note.previous_inputs_digest = before.built_inputs_digest;
    note.wanted_inputs_digest = wanted_inputs_digest;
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
    if (inject_world_input_mode_ == "gravity") {
        swap.has_gravity = true;
        swap.gravity = world_profile_.gravity;
        swap.gravity.y += 20.0f;
        world_profile_.gravity = swap.gravity;
    } else if (inject_world_input_mode_ == "profile-identity") {
        swap.has_profile_identity = true;
        swap.profile_identity = world_profile_.name + "+injected";
        world_profile_.name = swap.profile_identity;
    } else {
        return;
    }
    owned_stepper_->inject_world_inputs(swap);
    log_.push_back("[WARN] timeline: $MMDM_TIMELINE_INJECT_WORLD_INPUT=" + inject_world_input_mode_ +
                   " is injected at frame " + std::to_string(frame) +
                   ": ONE world input of this session is deliberately changed, so the export policy must see a"
                   " different world-input watermark and rebuild the world. This is a TEST INJECTION"
                   " (counter-proof of the world-input rebuild judgment), not a normal path.");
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

std::uint64_t TimelineSession::wanted_world_inputs_digest() const {
    if (owned_stepper_ == nullptr)
        return 0;
    PhysicsProfile seeded = world_profile_;
    const SeedPreroll seed = seed_preroll_for(world_policy_.start(), world_profile_);
    seeded.preroll.blend_steps = seed.blend_steps;
    seeded.preroll.hold_steps = seed.hold_steps;
    return physics_world_digest(resolve_physics_inputs(seeded, request_.substeps), scene_);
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
    if (owned_stepper_ == nullptr)
        return false;
    if (the_judgment_always_says_it_reaches()) {
        if (!the_always_touches_switch_is_named_) {
            the_always_touches_switch_is_named_ = true;
            const std::string line =
                "[WARN] timeline: $MMDM_TIMELINE_ALWAYS_TOUCHES_THE_WORLD=1 is injected: every edit is judged as"
                " reaching the physics world, so every edit discards the world and runs it again from the start"
                " frame, which is how every edit was judged before the closure existed. This is a TEST INJECTION"
                " that gives 'an edit that misses physics keeps the world' its red arm; no production entry point"
                " sets it.";
            log_.push_back(line);
            meta_.log.push_back(line);
        }
        return true;
    }
    return owned_stepper_->does_this_edit_reach_the_world(scene_, touch, static_cast<FrameIndex>(world_frame_));
}

WorldRebuildReason TimelineSession::advance_world_policy(FrameIndex seed_frame) {
    if (owned_stepper_ == nullptr)
        return WorldRebuildReason::None;
    note_the_same_frame_rerun_injection(&log_);
    apply_world_input_injection(seed_frame);
    apply_seed_preroll();
    const WorldRebuildReason reason =
        world_policy_.apply(*owned_stepper_, scene_, seed_frame, wanted_world_inputs_digest());
    if (reason != WorldRebuildReason::None)
        rebuild_requests_++;
    return reason;
}

PreviewSwitchReadings TimelineSession::switch_preview(WorldStartPoint point) {
    PreviewSwitchReadings readings;
    readings.to = world_start_point_text(point);
    readings.from = world_start_point_text(world_policy_.start());
    if (evaluator_ == nullptr) {
        readings.problem = "[FAIL] timeline: there is no session to switch the preview of (open it first)";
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
    readings.rewinds_before = rewinds_;
    const long long requests_before = rebuild_requests_;
    if (owned_stepper_ != nullptr)
        readings.steps_before = owned_stepper_->readings().steps;

    world_policy_ = ExportWorldPolicy(point);
    meta_.world_start = world_start_point_text(point);
    frames_.clear();
    replay_watermarks_.clear();

    if (point == WorldStartPoint::StartFrame) {
        cache_.clear();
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
    readings.rewinds_after = rewinds_;
    readings.rebuild_requests = rebuild_requests_ - requests_before;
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
        readings.problem = "[FAIL] timeline: there is no session to reset the physics of (open it first)";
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
    note.wanted_inputs_digest = wanted_world_inputs_digest();
    owned_stepper_->request_rebuild(frame, note);
    readings.requests = true;
    rebuild_requests_++;
    readings.rebuild_requests = 1;

    {
        PhaseTimer timer(Phase::RealTimeWorldAdvance);
        evaluator_->evaluate(scene_, frame);
        run_the_ik_half(frame);
        evaluations_++;
        the_resident_state_holds_this_edit_version();
    }
    world_frame_ = static_cast<int>(frame);
    world_results_stale_ = false;
    frames_.clear();
    replay_watermarks_.clear();
    readings.world_frame_after = world_frame_;
    readings.evaluations_after = evaluations_;
    readings.requests_total = rebuild_requests_;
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
    conditions.edit_version_unchanged = resident_edit_version_ == edit_version();
    conditions.gesture_unchanged = resident_gesture_version_ == gesture_version_;
    conditions.on_the_cursor = world_stands_on_the_cursor();
    return conditions;
}

std::vector<char> TimelineSession::the_models_whose_pose_moved(FrameIndex frame) const {
    std::vector<char> moved(scene_.models.size(), 0);
    if (evaluator_ == nullptr)
        return moved;
    const auto held_version = [this](std::size_t model) -> long long {
        return model < resident_model_edit_versions_.size() ? resident_model_edit_versions_[model] : -1;
    };
    bool a_model_was_named = false;
    for (std::size_t model = 0; model < moved.size(); model++) {
        if (edit_version_of(model) != held_version(model))
            a_model_was_named = true;
    }
    const bool the_edit_named_no_model = edit_version() != resident_edit_version_ && !a_model_was_named;
    const bool the_frame_moved = evaluator_->resident_frame() != frame;
    for (std::size_t model = 0; model < moved.size(); model++) {
        const bool its_own_edit_moved = edit_version_of(model) != held_version(model);
        if (the_frame_moved || the_edit_named_no_model || its_own_edit_moved || ik_graph_of(model) != nullptr)
            moved[model] = 1;
    }
    return moved;
}

bool TimelineSession::continue_the_world_one_beat() {
    if (!world_stands_on_the_cursor())
        return false;
    const FrameIndex frame = static_cast<FrameIndex>(world_frame_);
    bool advanced = false;
    {
        PhaseTimer timer(Phase::RealTimeWorldAdvance);
        owned_stepper_->continue_substeps(scene_, meta_.substeps, meta_.step_seconds);
        advanced = owned_stepper_->last_frame_advanced();
        if (advanced) {
            //   The fast path runs the trip after the physics write-back on the state the last
            //   evaluation left; the whole trip re-samples the motion and runs the FK pass again.
            const bool fast = same_frame_conditions(frame).all_hold() && evaluator_->republish_the_physics_pass(scene_);
            if (!fast) {
                evaluator_->republish_after_physics(scene_, frame, the_models_whose_pose_moved(frame));
                the_resident_state_holds_this_edit_version();
            }
            run_the_ik_half(frame);
            world_results_stale_ = false;
        }
    }
    return advanced;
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
    if (world_frame_ == target && !world_results_stale_) {
        if (sample != nullptr) {
            sample->phys_world_frame = phys_before;
            sample->world_frame_after = static_cast<FrameIndex>(world_frame_);
        }
        return true;
    }
    FrameIndex replayed_from = from;
    for (int attempt = 0; attempt < 2; attempt++) {
        FrameIndex mismatch = -1;
        {
            PhaseTimer timer(Phase::EvaluationReplay);
            for (FrameIndex frame = replayed_from; frame <= target; frame++) {
                const WorldRebuildReason rebuilt = advance_world_policy(frame);
                if (rebuilt != WorldRebuildReason::None) {
                    rewinds_++;
                    log_.push_back("[INFO] timeline: the physics world was rebuilt at frame " + std::to_string(frame) +
                                   " (" + world_rebuild_reason_text(rebuilt) + ")");
                    if (sample != nullptr)
                        sample->world_rebuild_reason = world_rebuild_reason_text(rebuilt);
                    world_from_a_snapshot_ = false;
                }
                evaluator_->evaluate(scene_, frame);
                run_the_ik_half(frame);
                evaluations_++;
                the_resident_state_holds_this_edit_version();
                note_the_replayed_frame(frame, &mismatch);
            }
        }
        if (mismatch < 0 || !world_from_a_snapshot_ || attempt != 0)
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
        world_policy_.reject_the_tail();
        restored = -1;
        replayed_from = start;
    }
    const long long replayed =
        restored >= 0 && target >= replayed_from ? static_cast<long long>(target - replayed_from) + 1 : 0;
    world_from_a_snapshot_ = restored >= 0;
    replayed_after_snapshot_ += replayed;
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
