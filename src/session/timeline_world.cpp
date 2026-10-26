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
    case WorldRebuildReason::FrameRewound:
        return std::string("frame-rewound");
    case WorldRebuildReason::InputsChanged:
        return std::string("world-inputs-changed");
    case WorldRebuildReason::SameFrameRerun:
        return std::string("same-frame-rerun");
    case WorldRebuildReason::None:
        break;
    }
    return std::string("none");
}

namespace {

WorldRebuildReason weakened_rebuild_judgment() {
    const char *text = mmdm::environment("MMDM_TIMELINE_WEAKEN_REBUILD_JUDGMENT");
    if (text == nullptr)
        return WorldRebuildReason::None;
    const std::string name(text);
    if (name == "frame-rewound")
        return WorldRebuildReason::FrameRewound;
    if (name == "world-inputs-changed")
        return WorldRebuildReason::InputsChanged;
    if (name == "same-frame-rerun")
        return WorldRebuildReason::SameFrameRerun;
    return WorldRebuildReason::None;
}

}

ExportWorldPolicy::ExportWorldPolicy(WorldStartPoint start) : start_(start), weakened_(weakened_rebuild_judgment()) {}

WorldRebuildReason ExportWorldPolicy::rebuild_reason(const PhysicsStepper &stepper, FrameIndex target,
                                                     std::uint64_t wanted_inputs_digest) const {
    const PhysicsWorldReadings readings = stepper.readings();
    if (readings.world_frame < 0)
        return WorldRebuildReason::None;
    WorldRebuildReason reason = WorldRebuildReason::None;
    if (starts_over() && target < readings.world_frame) {
        reason = WorldRebuildReason::FrameRewound;
    } else if (wanted_inputs_digest != readings.built_inputs_digest) {
        reason = WorldRebuildReason::InputsChanged;
    } else if (target == readings.world_frame && readings.steps != readings.steps_at_frame_begin) {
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
}

std::uint64_t TimelineSession::wanted_world_inputs_digest() const {
    if (owned_stepper_ == nullptr)
        return 0;
    return physics_world_digest(resolve_physics_inputs(world_profile_, request_.substeps), scene_);
}

WorldRebuildReason TimelineSession::advance_world_policy(FrameIndex seed_frame) {
    if (owned_stepper_ == nullptr)
        return WorldRebuildReason::None;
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
        resident_edit_version_ = edit_version_;
        resident_gesture_version_ = gesture_version_;
        content_sequence_++;
    }
    world_frame_ = static_cast<int>(frame);
    world_results_stale_ = false;
    frames_.clear();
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
    return owned_stepper_ != nullptr && !scene_.models.empty() && world_frame_ >= 0 && world_frame_ == display_frame_ &&
           !world_results_stale_;
}

TimelineSession::SameFrameConditions TimelineSession::same_frame_conditions(FrameIndex frame) const {
    SameFrameConditions conditions;
    conditions.same_frame = evaluator_ != nullptr && evaluator_->resident_frame() == frame;
    conditions.edit_version_unchanged = resident_edit_version_ == edit_version_;
    conditions.gesture_unchanged = resident_gesture_version_ == gesture_version_;
    conditions.on_the_cursor = world_stands_on_the_cursor();
    return conditions;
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
                evaluator_->republish_after_physics(scene_, frame);
                resident_edit_version_ = edit_version_;
                resident_gesture_version_ = gesture_version_;
            }
            run_the_ik_half(frame);
            content_sequence_++;
            world_results_stale_ = false;
        }
    }
    return advanced;
}

bool TimelineSession::seek_world(FrameIndex target, TimelineFrameSample *sample) {
    const FrameIndex start = static_cast<FrameIndex>(request_.start_frame);
    const FrameIndex phys_before = static_cast<FrameIndex>(world_frame_);
    const bool backwards = world_frame_ != -1 && target < world_frame_;
    const bool starts_over = world_starts_over();
    FrameIndex from = start;
    if (world_frame_ == -1) {
        from = start;
    } else if (target > world_frame_) {
        from = static_cast<FrameIndex>(world_frame_ + 1);
    } else if (target == world_frame_) {
        from = target;
    } else if (starts_over) {
        from = start;
        log_.push_back("[INFO] timeline: scrubbing backwards (the world is at " + std::to_string(world_frame_) +
                       " frames, the target " + std::to_string(target) +
                       "): the physics world is REBUILT from the start frame (" + std::to_string(start) +
                       ") and runs continuously to the target frame");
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
    {
        PhaseTimer timer(Phase::EvaluationReplay);
        for (FrameIndex frame = from; frame <= target; frame++) {
            const WorldRebuildReason rebuilt = advance_world_policy(frame);
            if (rebuilt != WorldRebuildReason::None) {
                rewinds_++;
                log_.push_back("[INFO] timeline: the physics world was rebuilt at frame " + std::to_string(frame) +
                               " (" + world_rebuild_reason_text(rebuilt) + ")");
                if (sample != nullptr)
                    sample->world_rebuild_reason = world_rebuild_reason_text(rebuilt);
            }
            evaluator_->evaluate(scene_, frame);
            run_the_ik_half(frame);
            evaluations_++;
            resident_edit_version_ = edit_version_;
            resident_gesture_version_ = gesture_version_;
        }
    }
    content_sequence_++;
    const bool was_backwards = backwards;
    world_frame_ = target;
    world_results_stale_ = false;
    if (was_backwards && starts_over && owned_stepper_ != nullptr) {
        if (!owned_stepper_->report().world_rewound) {
            note_warning(
                "timeline.rewind_not_reported",
                "scrubbed back to frame " + std::to_string(target) +
                    ", but the physics stepper did NOT report "
                    "world-rewound - the world may keep running with the history of the previous segment (the rebuild-from-the-start-frame"
                    " that the start frame requires did not happen). The retroactive byte acceptance for the same frame is in the frame_mismatch below.");
        } else if (sample != nullptr) {
            sample->rewound = true;
        }
    }
    if (sample != nullptr) {
        sample->phys_world_frame = phys_before;
        sample->world_frame_after = static_cast<FrameIndex>(world_frame_);
        sample->physics_advanced = owned_stepper_ != nullptr && owned_stepper_->last_frame_advanced();
    }
    return true;
}

}
}
