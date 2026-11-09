#include "session/timeline.h"

namespace mmdm {
namespace session {

//   求值之后、蒙皮之前：控制器那几条约束由 eval/ik_apply 解出来，链上骨的旋转写进这一帧的姿态。
//   "这一帧那个控制器有没有值"由 read_controller_value(...).has_key 回答（0029：键就是那件事），
//   手势手里握着的那一份候选值也算有值（拖动期间画面跟的就是它）。
void TimelineSession::run_the_ik_half(FrameIndex frame) {
    ik_half_ = IkApplyReadings{};
    if (evaluator_ == nullptr)
        return;
    std::vector<ModelEvaluation> &poses = evaluator_->pose_for_the_ik_half();
    for (std::size_t i = 0; i < poses.size() && i < edit_.models(); i++) {
        //   每一份模型只解它自己那一张图：一份模型的控制器不会去动另一份的骨；这张图是文档自己那一格
        //   （按需从模型派生出来的那一半里没有控制器约束，解不出任何东西）。
        const IkConstraintGraph *graph = the_document_graph(i);
        if (graph == nullptr)
            continue;
        //   这一拍求值器采这份模型用的就是它自己那一份采样器：这一半借它，不再为同一帧建第二份。
        const MotionSampler *sampler = evaluator_->the_sampler_of_the_beat(i);
        const ModelAsset *asset = asset_of(i);
        const MotionValue *motion = edit_.motion_of(i);
        if (asset == nullptr || motion == nullptr)
            continue;
        const IkApplyReadings one = apply_controller_ik(*graph, i, *asset, *motion, frame, gesture_, poses[i], sampler);
        if (!one.ran)
            continue;
        ik_half_totals_.pose_copies += static_cast<long long>(one.pose_copies);
        ik_half_totals_.sampler_builds += static_cast<long long>(one.sampler_builds);
        ik_half_totals_.controller_samples += static_cast<long long>(one.controller_samples);
        ik_half_totals_.hierarchy_builds += static_cast<long long>(one.hierarchy_builds);
        ik_half_totals_.internal_pose_copies += static_cast<long long>(one.internal_pose_copies);
        if (!ik_half_.ran) {
            ik_half_ = one;
            continue;
        }
        ik_half_.constraints += one.constraints;
        ik_half_.controller_sourced += one.controller_sourced;
        ik_half_.without_a_value += one.without_a_value;
        ik_half_.switched_off += one.switched_off;
        ik_half_.solved += one.solved;
        ik_half_.refused += one.refused;
        if (one.max_residual >= ik_half_.max_residual) {
            ik_half_.max_residual = one.max_residual;
            ik_half_.worst = one.worst;
        }
        ik_half_.entries.insert(ik_half_.entries.end(), one.entries.begin(), one.entries.end());
    }
}

void TimelineSession::put_the_gesture(const GestureOverride &candidate) {
    gesture_ = candidate;
    gesture_version_++;
    if (evaluator_ != nullptr)
        evaluator_->set_gesture_override(gesture_);
}

void TimelineSession::set_gesture_override(const GestureOverride &candidate) { put_the_gesture(candidate); }

//   游标的唯一落点，也是"一次换帧对一条手势覆盖做了什么"的唯一判词。放在这里而不是各调用点一个，
//   是因为换帧的入口不止一个（移动帧的算子、播放那一格、读与装配），而候选姿态的生命周期只有一条：
//   游标一动，候选姿态就不再是那个位置的姿态。
void TimelineSession::stand_on(FrameIndex frame) {
    const bool moved = display_frame_ != static_cast<int>(frame);
    display_frame_ = frame;
    if (moved)
        drop_the_gesture();
}

void TimelineSession::drop_the_gesture() {
    if (!gesture_.holds())
        return;
    put_the_gesture(GestureOverride{});
}

bool TimelineSession::republish_the_frame(FrameIndex frame) {
    if (evaluator_ == nullptr)
        return false;
    //   没有世界这一份会话（profile none）上，这一帧的姿态就是求值器手上那一份；有世界时它要站在这一帧上。
    if (the_world() != nullptr &&
        (world_readings().world_frame != static_cast<FrameIndex>(frame) || the_world_results_are_old()))
        return false;
    //   只把这一帧再算一遍：不推世界（实时预览的物理由节拍推进）、不重放历史（导出预览的世界本来就不动）。
    //   候选姿态变过的那一趟（含被丢掉的那一次）只记下"画面换过、通道还没跟上"：通道在下一拍摆锚之前才前进。
    //   世界只在拍上读通道，若每一帧都把它推前，写回那一份"属于哪份姿态"就一帧一帧跟着走，拍与拍之间那几条
    //   拖动帧的增量会被吃掉（只剩最后一条）。版本号要在盖章之前取，盖完这两格就相等了。
    const bool the_candidate_moved = gesture_version_ != resident_gesture_version_;
    evaluator_->republish_after_physics(evaluation_model_sources_of(edit_, assets_), poses_, frame,
                                        the_models_whose_pose_moved(frame));
    run_the_ik_half(frame);
    if (the_candidate_moved)
        the_channel_is_behind_the_picture_ = true;
    the_resident_state_holds_this_version();
    return true;
}

void TimelineSession::clear_gesture_override() {
    if (!gesture_.holds())
        return;
    drop_the_gesture();
    //   取消与切选择之后画面不能停在候选姿态上：这一帧回到编辑数据的那一份。
    republish_the_frame(static_cast<FrameIndex>(display_frame_));
}

bool TimelineSession::beat_the_gesture(FrameIndex frame, std::string *problem) {
    const auto fail = [problem](const std::string &why) {
        if (problem != nullptr)
            *problem = why;
        return false;
    };
    if (evaluator_ == nullptr || edit_.models() == 0)
        return fail(
            "[FAIL] timeline: a drag frame asks to evaluate a session that holds no model (open a model first) - the"
            " candidate pose has nothing to be solved on");
    if (!gesture_.holds())
        return fail(
            "[FAIL] timeline: a drag frame asks to evaluate without a candidate pose held (the state machine that"
            " drives the drag is out of step: it must hold one before it asks for a frame)");
    if (display_frame_ != static_cast<int>(frame))
        return fail("[FAIL] timeline: a drag frame asks for frame " + std::to_string(frame) +
                    " while the session stands at " +
                    (display_frame_ < 0 ? std::string("no frame") : ("frame " + std::to_string(display_frame_))) +
                    " - a candidate pose belongs to the frame the drag runs on");
    if (republish_the_frame(frame))
        return true;
    go_to(frame);
    if (!last_error_.empty())
        return fail(last_error_);
    resident_gesture_version_ = gesture_version_;
    return true;
}

}
}
