#include "session/timeline.h"

#include "session/view_write.h"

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
        const IkApplyReadings one =
            apply_controller_ik(*graph, i, *asset, *motion, frame, view_.gesture(), poses[i], sampler);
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

//   The candidate's only write point: the new value is built from the old view and lands in one place.
void TimelineSession::set_gesture_override(const GestureOverride &candidate) {
    take_the_view(write_the_gesture(view_, candidate));
}

//   游标的唯一落点，也是"一次换帧对一条手势覆盖做了什么"的唯一判词。放在这里而不是各调用点一个，
//   是因为换帧的入口不止一个（移动帧的算子、播放那一格、读与装配），而候选姿态的生命周期只有一条：
//   游标一动，候选姿态就不再是那个位置的姿态。
void TimelineSession::stand_on(FrameIndex frame) {
    if (display_frame() == frame)
        return;
    take_the_view(write_the_gesture(write_the_cursor(view_, frame), GestureOverride{}));
}

bool TimelineSession::republish_the_frame(FrameIndex frame) {
    if (evaluator_ == nullptr)
        return false;
    //   没有世界这一份会话（profile none）上，这一帧的姿态就是求值器手上那一份；有世界时它要站在这一帧上
    //   （重算读的是它写回的那一份姿态）。这一句读的是"世界站在游标上"那一条读数，不是它自己报的帧号。
    if (the_world() != nullptr && (!world_stands_on_the_cursor() || static_cast<FrameIndex>(display_frame()) != frame))
        return false;
    //   只把这一帧再算一遍：不推世界（实时预览的物理由节拍推进）、不重放历史（导出预览的世界本来就不动）。
    //   候选姿态变过的那一趟（含被丢掉的那一次）只记下"画面换过、通道还没跟上"：通道在下一拍摆锚之前才前进。
    //   世界只在拍上读通道，若每一帧都把它推前，写回那一份"属于哪份姿态"就一帧一帧跟着走，拍与拍之间那几条
    //   拖动帧的增量会被吃掉（只剩最后一条）。版本号要在盖章之前取，盖完这两格就相等了。
    const bool the_candidate_moved = resident_frame_key_ != view_.frame_key();
    evaluator_->republish_after_physics(evaluation_model_sources_of(edit_, assets_), poses_, frame, view_.gesture(),
                                        the_models_whose_pose_moved(frame));
    run_the_ik_half(frame);
    if (the_candidate_moved)
        the_channel_is_behind_the_picture_ = true;
    the_resident_state_holds_this_version();
    //   把这一帧重新发布一遍与走到这一帧是同一件事：那一格记事本也在这里写。
    note_the_frame_as_reached(frame, frame_identity_cells(frame), pose_watermark(),
                              the_world() != nullptr && the_world()->last_frame_advanced());
    return true;
}

void TimelineSession::clear_gesture_override() {
    if (!view_.gesture().holds())
        return;
    take_the_view(write_the_gesture(view_, GestureOverride{}));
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
    if (!view_.gesture().holds())
        return fail(
            "[FAIL] timeline: a drag frame asks to evaluate without a candidate pose held (the state machine that"
            " drives the drag is out of step: it must hold one before it asks for a frame)");
    if (display_frame() != frame)
        return fail("[FAIL] timeline: a drag frame asks for frame " + std::to_string(frame) +
                    " while the session stands at " +
                    (display_frame() < 0 ? std::string("no frame") : ("frame " + std::to_string(display_frame()))) +
                    " - a candidate pose belongs to the frame the drag runs on");
    if (republish_the_frame(frame))
        return true;
    go_to(frame, the_start_point_of_the_preview());
    if (!last_error_.empty())
        return fail(last_error_);
    resident_frame_key_ = view_.frame_key();
    return true;
}

}
}
