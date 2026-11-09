#include "session/timeline.h"

#include "session/view_write.h"
#include "core/env.h"

#include "core/physics_stepper.h"
#include "eval/motion_edit.h"
#include "eval/ik_constraint_graph.h"
#include "physics/physics_inputs.h"
#include "physics/physics_bone_set.h"
#include "physics/physics_stepper_factory.h"
#include "session/digest_sources.h"
#include "session/phase_ledger.h"

#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

#include "session/timeline_internal.h"

namespace mmdm {
namespace session {

WorldStartPoint the_world_start_of(const std::string &preview) {
    WorldStartPoint point = WorldStartPoint::StartFrame;
    world_start_point_for(preview, &point);
    return point;
}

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
    case WorldRebuildReason::InputsChanged:
        return std::string("world-key-changed");
    case WorldRebuildReason::WalkedByTheOtherRule:
        return std::string("walked-by-the-other-rule");
    case WorldRebuildReason::None:
        break;
    }
    return std::string(kWorldRebuildReasonNone);
}

ExportWorldPolicy::ExportWorldPolicy(WorldStartPoint start) : start_(start) {}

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
    if (the_world() != nullptr)
        the_world()->inject_world_inputs(swap);
    log_.push_back("[WARN] timeline: $MMDM_TIMELINE_WORLD_INPUT_FROM_ENV=" + inject_world_input_mode_ +
                   " is set at frame " + std::to_string(frame) +
                   ": the world input of this session comes from the environment, so ONE world input is changed"
                   " on purpose and the world key must see a different input digest and rebuild the world (a"
                   " simulation of an outside world, not a normal path).");
}

SeedPreroll seed_preroll_for(WorldStartPoint start, const PhysicsProfile &profile) {
    SeedPreroll seed;
    if (start == WorldStartPoint::StartFrame) {
        seed.blend_steps = profile.preroll.blend_steps;
        seed.hold_steps = profile.preroll.hold_steps;
    }
    return seed;
}

void TimelineSession::apply_seed_preroll(WorldStartPoint world_start) {
    if (the_world() == nullptr)
        return;
    const SeedPreroll seed = seed_preroll_for(world_start, world_profile_);
    the_world()->set_seed_preroll(seed.blend_steps, seed.hold_steps);
    apply_world_snapshots(world_start);
}

//   快照环只服务导出那一套：实时那一套不保留现场。
void TimelineSession::apply_world_snapshots(WorldStartPoint world_start) {
    if (the_world() == nullptr)
        return;
    the_world()->set_world_snapshots(request_.world_snapshots && world_start == WorldStartPoint::StartFrame);
}

WantedWorldInputs TimelineSession::wanted_world_inputs() const {
    const ResolvedPhysicsInputs inputs =
        resolve_physics_inputs(world_profile_, request_.substeps, edit_.project().gravity());
    std::uint64_t digest = physics_world_digest(inputs, physics_model_sources_of(edit_, assets_));
    //   键说的是"这是哪一个世界"：物理输入与它种下的那一帧。哪一条预览把它带到这里、种的时候垫了几步，
    //   都是这条世界走过的路，不是它是什么。
    digest = digest_mix_u64(digest, static_cast<std::uint64_t>(request_.start_frame));
    return WantedWorldInputs{digest, inputs.gravity};
}

//   物理骨集：读的时候算，按"约束图叶加物理叶"的哈希备忘。写门不付这笔账。
const PhysicsBoneSet &TimelineSession::the_physical_bone_set() const {
    const std::vector<PhysicsModelSource> models = physics_model_sources_of(edit_, assets_);
    std::vector<Identity> graph_leaves(edit_.models());
    std::vector<PhysicsGraphSource> graphs(edit_.models());
    for (std::size_t model = 0; model < edit_.models(); model++) {
        const GraphValue *graph = edit_.graph_of(model);
        const bool present = graph != nullptr && graph->present();
        graph_leaves[model] = present ? graph->identity() : Identity{};
        if (!present)
            continue;
        const IkConstraintGraph *parsed = the_document_graph(model);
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
    const Identity key = the_physics_bone_set_key(models, graph_leaves);
    for (const std::pair<Identity, PhysicsBoneSet> &held : derived_.physical_bone_sets) {
        if (held.first == key)
            return held.second;
    }
    if (derived_.physical_bone_sets.size() >= 4)
        derived_.physical_bone_sets.erase(derived_.physical_bone_sets.begin());
    derived_.physical_bone_sets.emplace_back(key, physics_bone_set_of(models, graphs));
    return derived_.physical_bone_sets.back().second;
}

WorldKey TimelineSession::wanted_world_key() const {
    WorldKey key;
    key.inputs = wanted_world_inputs().digest;
    key.evaluation = the_evaluation_the_world_reads(edit_, the_physical_bone_set());
    return key;
}

bool TimelineSession::the_world_holds_the_wanted_key() const {
    return the_world() != nullptr && derived_.world.built_on == wanted_world_key();
}

bool TimelineSession::the_world_results_are_old() const {
    PhysicsStepper *world = the_world();
    if (world == nullptr || !world->readings().has_world)
        return false;
    return !the_world_holds_the_wanted_key();
}

bool TimelineSession::the_world_in_hand_answers(WorldStartPoint world_start) const {
    if (!the_world_holds_the_wanted_key())
        return false;
    return world_start == WorldStartPoint::CurrentState || derived_.world.walked_from_the_start_frame;
}

PhysicsWorldReadings TimelineSession::world_readings() const {
    return the_world() != nullptr ? the_world()->readings() : PhysicsWorldReadings{};
}

PhysicsReportBuilds TimelineSession::physics_report_builds() const {
    return the_world() != nullptr ? the_world()->report_builds() : PhysicsReportBuilds{};
}

PhysicsSnapshotReadings TimelineSession::snapshot_readings() const {
    return the_world() != nullptr ? the_world()->snapshot_readings() : PhysicsSnapshotReadings{};
}

//   世界的唯一重建点：两把键相不相等，以及这一份世界是不是这一条读数要的那一套。键变了就重建，键没变就不动 ——
//   判词不读任何位置，也不读"谁在什么时候写过一笔"。重建要往哪一帧种下去是它自己的路径，不是它的键。
WorldRebuildReason TimelineSession::advance_world_policy(FrameIndex seed_frame, WorldStartPoint world_start) {
    PhysicsStepper *world = the_world();
    if (world == nullptr)
        return WorldRebuildReason::None;
    apply_world_input_injection(seed_frame);
    apply_seed_preroll(world_start);
    const WorldKey wanted = wanted_world_key();
    const PhysicsWorldReadings readings = world->readings();
    const bool the_rule_holds =
        world_start == WorldStartPoint::CurrentState || derived_.world.walked_from_the_start_frame;
    WorldRebuildReason reason = WorldRebuildReason::None;
    if (readings.world_frame >= 0 && world_start == WorldStartPoint::StartFrame && seed_frame < readings.world_frame &&
        !world->can_rewind_to(seed_frame)) {
        //   导出那一套往回走到一棵够不着的快照之前：这一份世界的历史没有它要的那一格，从种子那一帧重跑。
        reason = WorldRebuildReason::NoSnapshot;
    } else if (derived_.world.built_on != wanted || !the_rule_holds) {
        //   实时那一套不保留现场：世界读的是姿态通道，所以键里求值那一半跟着手上这把换，不为一笔编辑重跑历史。
        //   输入那一半不能这么换 —— 它答的是"这是哪一个世界"（装着哪些模型也在里面）：换掉它就等于让一份建在
        //   还没有模型那一刻的世界接着走，此后没有任何一拍写得回骨头。导出那一套要的那条路没有这一说：它是哪
        //   一套就重建。
        if (world_start == WorldStartPoint::StartFrame || derived_.world.built_on.inputs != wanted.inputs) {
            reason = derived_.world.built_on == wanted ? WorldRebuildReason::WalkedByTheOtherRule
                                                       : WorldRebuildReason::InputsChanged;
        } else {
            derived_.world.built_on = wanted;
        }
    }
    if (reason == WorldRebuildReason::None)
        return reason;
    const WantedWorldInputs inputs = wanted_world_inputs();
    PhysicsWorldRebuildNote note;
    note.previous_frame = readings.world_frame;
    note.previous_inputs_digest = readings.built_inputs_digest;
    note.wanted_inputs_digest = inputs.digest;
    note.wanted_gravity = inputs.gravity;
    world->request_rebuild(seed_frame, note);
    derived_.world.built_on = wanted;
    derived_.world.walked_from_the_start_frame = world_start == WorldStartPoint::StartFrame;
    derived_.world_ledger.rebuilds++;
    return reason;
}

PreviewSwitchReadings TimelineSession::switch_preview(WorldStartPoint point) {
    PreviewSwitchReadings readings;
    readings.to = world_start_point_text(point);
    readings.from = world_start_point_text(the_world_start_of(view_.preview()));
    if (evaluator_ == nullptr) {
        readings.problem = "[FAIL] timeline: this timeline session was never opened - there is no preview to switch";
        return readings;
    }
    const FrameIndex frame = static_cast<FrameIndex>(view_.cursor() >= 0 ? view_.cursor() : request_.start_frame);
    if (!frame_in_live_range(frame)) {
        readings.problem = out_of_range_text(frame);
        return readings;
    }
    readings.frame = frame;
    readings.has_world = the_world() != nullptr;
    readings.world_existed_before = the_world() != nullptr && world_readings().has_world;
    readings.world_frame_before = world_readings().world_frame;
    readings.evaluations_before = evaluations_;
    readings.rewinds_before = derived_.world_ledger.snapshot_restores;
    const long long requests_before = derived_.world_ledger.rebuilds;
    readings.steps_before = world_readings().steps;

    take_the_view(write_the_preview(view_, point == WorldStartPoint::StartFrame ? std::string(kPreviewExport)
                                                                                : std::string(kPreviewRealTime)));
    meta_.world_start = world_start_point_text(point);
    derived_.records.clear();
    //   导出预览不接着实时那一份世界：它从种子那一帧重来，于是这一份世界不再是手边这把键要的那一个，下一次读
    //   自己重建并重放到游标。切回实时预览时键没换，世界因此一步都不动，接着当前状态走。
    if (point == WorldStartPoint::StartFrame)
        derived_.world.built_on = WorldKey{};
    apply_seed_preroll(point);
    derived_.frames.clear();
    const TimelineFrameSample &sample = go_to(frame, point);
    if (!last_error_.empty()) {
        readings.problem = last_error_;
        return readings;
    }
    readings.replayed = sample.world_replayed > 0;
    readings.replay_from = sample.world_restored_frame >= 0 ? sample.world_restored_frame + 1
                                                            : static_cast<FrameIndex>(request_.start_frame);
    readings.replay_to = frame;
    readings.rebuild_reason = sample.world_rebuild_reason;

    readings.world_frame_after = world_readings().world_frame;
    readings.evaluations_after = evaluations_;
    readings.rewinds_after = derived_.world_ledger.snapshot_restores;
    readings.rebuild_requests = derived_.world_ledger.rebuilds - requests_before;
    readings.rebuilt = readings.rebuild_requests > 0;
    readings.steps_after = world_readings().steps;
    readings.ok = true;
    readings.text =
        std::string(point == WorldStartPoint::StartFrame
                        ? "the world starts over from the start frame; it is rebuilt by its key on the next read"
                        : "the world is seeded at the frame the session stands on; it is rebuilt by its key on the"
                          " next read") +
        " | world_rebuilt=" + (readings.rebuilt ? "1" : "0") +
        " rebuild_requests=" + std::to_string(readings.rebuild_requests) +
        " rebuild_reason=" + readings.rebuild_reason + " replayed=" +
        (readings.replayed ? (std::to_string(readings.replay_from) + "->" + std::to_string(readings.replay_to))
                           : std::string("none")) +
        " world_frame=" + std::to_string(readings.world_frame_before) + "->" +
        std::to_string(readings.world_frame_after) + " stepper_steps=" + std::to_string(readings.steps_before) + "->" +
        std::to_string(readings.steps_after) + " evaluations=" + std::to_string(readings.evaluations_before) + "->" +
        std::to_string(readings.evaluations_after) + " has_world=" + (readings.has_world ? "1" : "0") +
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
    PhysicsStepper *world = the_world();
    if (world == nullptr) {
        readings.problem = "this session has no physics world at all (profile 'none' -> an empty stepper):"
                           " there is nothing to reseed. Nothing was done.";
        return readings;
    }
    const FrameIndex frame = static_cast<FrameIndex>(view_.cursor() >= 0 ? view_.cursor() : request_.start_frame);
    if (!frame_in_live_range(frame)) {
        readings.problem = out_of_range_text(frame);
        return readings;
    }
    readings.frame = frame;
    readings.world_frame_before = world_readings().world_frame;
    readings.evaluations_before = evaluations_;
    readings.steps_before = world_readings().steps;

    apply_seed_preroll(the_start_point_of_the_preview());

    const PhysicsWorldReadings before = world->readings();
    PhysicsWorldRebuildNote note;
    note.previous_frame = before.world_frame;
    note.previous_inputs_digest = before.built_inputs_digest;
    const WantedWorldInputs wanted = wanted_world_inputs();
    note.wanted_inputs_digest = wanted.digest;
    note.wanted_gravity = wanted.gravity;
    world->request_rebuild(frame, note);
    readings.requests = true;
    derived_.world.built_on = wanted_world_key();
    //   重量在游标这一帧、按实时那一套垫的预滚：这一份世界此后不是导出那一套走路出来的。
    derived_.world.walked_from_the_start_frame = false;
    derived_.world_ledger.rebuilds++;
    readings.rebuild_requests = 1;

    {
        PhaseTimer timer(Phase::RealTimeWorldAdvance);
        evaluator_->evaluate(evaluation_model_sources_of(edit_, assets_), poses_, frame, view_.gesture());
        run_the_ik_half(frame);
        evaluations_++;
        the_resident_state_holds_this_version();
        the_channel_is_behind_the_picture_ = false;
    }
    derived_.records.clear();
    readings.world_frame_after = world_readings().world_frame;
    readings.evaluations_after = evaluations_;
    readings.requests_total = derived_.world_ledger.rebuilds;
    readings.steps_after = world_readings().steps;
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
        std::to_string(readings.evaluations_after) +
        " world_start=" + world_start_point_text(the_world_start_of(view_.preview()));
    log_.push_back("[INFO] timeline: reset physics: " + readings.text);
    return readings;
}

bool TimelineSession::world_stands_on_the_cursor() const {
    return the_world() != nullptr && world_readings().world_frame >= 0 &&
           world_readings().world_frame == view_.cursor() && the_world_holds_the_wanted_key();
}

TimelineSession::SameFrameConditions TimelineSession::same_frame_conditions(FrameIndex frame) const {
    SameFrameConditions conditions;
    conditions.same_frame = evaluator_ != nullptr && evaluator_->resident_frame() == frame;
    conditions.edit_version_unchanged = resident_edit_identity_ == edit_.identity();
    conditions.gesture_unchanged = resident_frame_key_ == view_.frame_key();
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
        //   否则钟照响、画面不动，而这一格没有判词说得出口。缓存答得起这一帧不等于世界走到了这里：这一拍要
        //   的世界就站在游标上，所以先把键让开一格，让它非重建/重放不可。
        if (the_world() != nullptr && world_readings().world_frame != static_cast<FrameIndex>(view_.cursor()))
            derived_.world.built_on = WorldKey{};
        go_to(static_cast<FrameIndex>(view_.cursor()), the_start_point_of_the_preview());
        if (!last_error_.empty() || !world_stands_on_the_cursor())
            return false;
    }
    const FrameIndex frame = static_cast<FrameIndex>(view_.cursor());
    bool advanced = false;
    {
        PhaseTimer timer(Phase::RealTimeWorldAdvance);
        //   拍与拍之间那几条拖动帧只走到这里：世界这一拍才读通道，于是通道也在这一拍才往前走到画面那一份上。
        if (the_channel_is_behind_the_picture_) {
            evaluator_->publish_the_pose_the_world_reads(evaluation_model_sources_of(edit_, assets_), poses_);
            the_channel_is_behind_the_picture_ = false;
        }
        const std::vector<PhysicsModelSource> models = physics_model_sources_of(edit_, assets_);
        the_world()->place_the_anchors(models, poses_);
        the_world()->continue_substeps(models, poses_, meta_.substeps, meta_.step_seconds);
        derived_.world_ledger.substeps += meta_.substeps > 0 ? meta_.substeps : 1;
        advanced = the_world()->last_frame_advanced();
        //   一拍是这一条实时预览自己把世界往前推了一格：它这一份世界此后还是不是导出那一套走路出来的，由这一格说。
        derived_.world.walked_from_the_start_frame = false;
        if (advanced) {
            const bool fast =
                same_frame_conditions(frame).all_hold() &&
                evaluator_->republish_the_physics_pass(evaluation_model_sources_of(edit_, assets_), poses_);
            if (!fast) {
                evaluator_->republish_after_physics(evaluation_model_sources_of(edit_, assets_), poses_, frame,
                                                    view_.gesture(), the_models_whose_pose_moved(frame));
                the_resident_state_holds_this_version();
            }
            run_the_ik_half(frame);
        }
    }
    return advanced;
}

bool TimelineSession::seek_world(FrameIndex target, WorldStartPoint world_start, TimelineFrameSample *sample) {
    const FrameIndex start = static_cast<FrameIndex>(request_.start_frame);
    PhysicsStepper *world = the_world();
    const FrameIndex world_frame = world_readings().world_frame;
    //   没有世界时，"这一帧的姿态算过了没有"由求值器驻留的那一帧回答：它是这一份会话里唯一算过姿态的地方。
    const FrameIndex here =
        world != nullptr ? world_frame : (evaluator_ != nullptr ? evaluator_->resident_frame() : -1);
    const FrameIndex phys_before = world_frame;
    const bool starts_over = world_start == WorldStartPoint::StartFrame;
    FrameIndex from = start;
    FrameIndex restored = -1;
    if (here < 0) {
        from = start;
    } else if (world != nullptr && starts_over && !the_world_in_hand_answers(world_start)) {
        //   导出那一套：手边这一份世界建的不是手边这把键，或者它这一份路径不是从种子那一帧跑过来的（实时那一套
        //   走出来的世界、或者中间被推过几拍的那一份），都要整段重跑。
        from = start;
    } else if (target > here) {
        from = static_cast<FrameIndex>(here + 1);
    } else if (target == here) {
        from = target;
    } else if (starts_over && world != nullptr) {
        from = put_the_world_back(target, &restored);
    } else {
        from = target;
    }
    //   世界站在这一帧、它建的还是手边这把键、它答得了这一条读数要的那一套、驻留的那一份求值也就是手上这份值
    //   算出来的：这一问的答案就是它写过的那一份，世界一步都不走。
    if (here == target && (world == nullptr || the_world_in_hand_answers(world_start)) &&
        resident_edit_identity_ == edit_.identity() && resident_frame_key_ == view_.frame_key()) {
        derived_.world_ledger.hit = true;
        if (sample != nullptr) {
            sample->phys_world_frame = phys_before;
            sample->world_frame_after = world_readings().world_frame;
        }
        return true;
    }
    //   世界站在这一帧、建的还是手边这把键、答得了这一条读数要的那一套，而驻留的那一份不是手上这份值的样子：
    //   这一帧就地再算一遍（不推世界、不重放）。世界一步都不走。
    if (world != nullptr && world_frame == target && the_world_in_hand_answers(world_start) &&
        republish_the_frame(target)) {
        derived_.world_ledger.hit = true;
        if (sample != nullptr) {
            sample->phys_world_frame = phys_before;
            sample->world_frame_after = world_readings().world_frame;
            sample->frames.pose_sha256 = pose_watermark();
            sample->physics_advanced = world != nullptr && world->last_frame_advanced();
        }
        return true;
    }
    const bool the_tail_came_from_a_snapshot = restored >= 0;
    if (the_tail_came_from_a_snapshot)
        derived_.world_ledger.snapshot_restores++;
    FrameIndex replayed_from = from;
    //   The models this seek reads do not move while it runs: the table is built once and every frame of the
    //   replay is handed the same read-only view of it.
    const std::vector<EvaluationModelSource> models = evaluation_model_sources_of(edit_, assets_);
    FrameIndex mismatch = -1;
    {
        PhaseTimer timer(Phase::EvaluationReplay);
        for (FrameIndex frame = replayed_from; frame <= target; frame++) {
            const WorldRebuildReason rebuilt = advance_world_policy(frame, world_start);
            if (rebuilt != WorldRebuildReason::None) {
                log_.push_back("[INFO] timeline: the physics world was rebuilt at frame " + std::to_string(frame) +
                               " (" + world_rebuild_reason_text(rebuilt) + ")");
                if (sample != nullptr)
                    sample->world_rebuild_reason = world_rebuild_reason_text(rebuilt);
            }
            evaluator_->evaluate(models, poses_, frame, view_.gesture());
            run_the_ik_half(frame);
            evaluations_++;
            //   这一问向世界要了几拍：世界没建起来时要的是零。
            derived_.world_ledger.substeps += world_readings().substeps > 0 ? world_readings().substeps : 0;
            the_resident_state_holds_this_version();
            the_channel_is_behind_the_picture_ = false;
            note_the_replayed_frame(frame, the_tail_came_from_a_snapshot, &mismatch);
        }
    }
    //   这一趟走出来的那一份世界是这一条读数要的那一套走出来的：从种子那一帧（或快照那一格）一帧一帧走到这里。
    derived_.world.walked_from_the_start_frame = starts_over;
    const long long replayed = the_tail_came_from_a_snapshot && target >= replayed_from
                                   ? static_cast<long long>(target - replayed_from) + 1
                                   : 0;
    derived_.world_ledger.replayed_frames += replayed;
    if (sample != nullptr) {
        sample->phys_world_frame = phys_before;
        sample->world_frame_after = world_readings().world_frame;
        sample->world_restored_frame = restored;
        sample->world_replayed = replayed;
        sample->cache_mismatch = mismatch >= 0;
        sample->physics_advanced = world != nullptr && world->last_frame_advanced();
    }
    return true;
}

}
}
