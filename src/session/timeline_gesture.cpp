#include "session/timeline.h"

namespace mmdm {
namespace gui {

void TimelineSession::set_gesture_override(const GestureOverride &candidate) {
    gesture_ = candidate;
    gesture_version_++;
    if (evaluator_ != nullptr)
        evaluator_->set_gesture_override(gesture_);
    //   姿态变了而编辑数据没变：装配凭这一格知道要重蒙一次顶点流。
    content_sequence_++;
}

//   游标的唯一落点，也是"这一次换帧对一条手势覆盖做了什么"的唯一判词。放在这里而不是两个调用点各自
//   一份，是因为换帧的入口不止一个（用户那一路的 move_cursor，读与播放那一路的 go_to），而候选姿态的
//   生命周期只有一条：用户点了另一帧，候选姿态就不再是那条手势（它说的是用户站着那一帧上的姿态）；节拍
//   把游标走了一格则不是换手势，播放中拖着的那一条就走在每一拍上，画面每拍跟着它走。
void TimelineSession::stand_on(FrameIndex frame, CursorMove why) {
    const bool moved = display_frame_ != static_cast<int>(frame);
    display_frame_ = frame;
    if (moved && why == CursorMove::TheUserNamedIt)
        drop_the_gesture();
}

void TimelineSession::drop_the_gesture() {
    if (!gesture_.holds())
        return;
    gesture_ = GestureOverride{};
    gesture_version_++;
    if (evaluator_ != nullptr)
        evaluator_->clear_gesture_override();
    content_sequence_++;
}

bool TimelineSession::republish_the_frame(FrameIndex frame) {
    if (evaluator_ == nullptr || scene_.models.empty())
        return false;
    if (world_frame_ != static_cast<int>(frame) || world_results_stale_)
        return false;
    //   只把这一帧再算一遍：不推世界（实时预览的物理由节拍推进）、不重放历史（导出预览的世界本来就不动）。
    evaluator_->republish_after_physics(scene_, frame);
    resident_edit_version_ = edit_version_;
    resident_gesture_version_ = gesture_version_;
    content_sequence_++;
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
    if (evaluator_ == nullptr || scene_.models.empty())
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
    if (!ensure_evaluation_at(frame, problem))
        return false;
    resident_gesture_version_ = gesture_version_;
    return true;
}

}
}
