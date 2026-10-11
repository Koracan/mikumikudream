#include "gui/digest_sources.h"

#include "gui/app_session.h"

#include <string>

namespace mmdm {
namespace gui {
namespace {

TimelineSession *timeline_of(AppSession *session) {
    return session == nullptr ? nullptr : session->timeline_session();
}

TimelineSession *timeline_of(const AppSession *session) {
    return session == nullptr ? nullptr : const_cast<AppSession *>(session)->timeline_session();
}

}  // namespace

int AppSessionDigests::current_frame() const {
    TimelineSession *session = timeline_of(session_);
    return session == nullptr ? -1 : session->display_frame();
}

int AppSessionDigests::start_frame() const {
    TimelineSession *session = timeline_of(session_);
    return session == nullptr ? 0 : session->meta().start_frame;
}

std::string AppSessionDigests::preview() const {
    return session_ == nullptr ? std::string() : session_->preview_cell();
}

bool AppSessionDigests::edit_data(std::string *hex, std::string *problem) {
    TimelineSession *session = timeline_of(session_);
    if (session == nullptr) {
        *problem = "there is no session yet, so there is no edit data to digest";
        return false;
    }
    //   **当场算一遍**，不走 edit_digest() 那条"版本没变就交回记住的那一份"的捷径：点名要的这一份
    //   就是这一次请求里算出来的那一份（ADR-0038 第 6 条：没被点名时那个值不存在，读数格不许拿
    //   上一次的旧值顶替它），相位账 edit_digest 那一格的 calls 也就读得出这一次点名。
    //   值的定义一个字节都没动：两个入口是同一处拼装（TimelineSession 里那一份唯一的写法）。
    last_value_ = session->edit_digest_now();
    *hex = last_value_;
    return true;
}

bool AppSessionDigests::viewport_batch(std::string *hex, std::string *problem) {
    if (session_ == nullptr) {
        *problem = "there is no session yet, so there is nothing to assemble";
        return false;
    }
    //   装配只有一处实现（AppSession::assemble_viewport -> build_viewport_scene_from_session）：
    //   这里的值与 appearance 那条命令、与窗口收到的那一批字节是同一次装配的同一个值。
    const AppSession::AppViewport assembly = session_->assemble_viewport();
    if (!assembly.ok) {
        *problem = assembly.problem.empty() ? std::string("the batch of bytes the viewport would upload cannot"
                                                          " be assembled")
                                            : assembly.problem;
        return false;
    }
    last_value_ = assembly.scene.fingerprint;
    *hex = last_value_;
    return true;
}

bool AppSessionDigests::one_frame(int frame, std::string *hex, std::string *problem) {
    TimelineSession *session = timeline_of(session_);
    if (session == nullptr) {
        *problem = "there is no session yet, so there are no frame bytes to digest";
        return false;
    }
    if (frame < 0) {
        *problem = "this session has not evaluated any frame yet, so there is no frame digest to read"
                   " (scrub to a frame first: session set_frame)";
        return false;
    }
    const FrameIndex target = static_cast<FrameIndex>(frame);
    //   先确保求值器真的站在这一帧上（与骨骼出口同一条做法）：否则交回来的指纹可能属于别的一帧。
    //   世界已经在那一帧上时这一步什么都不做（缓存命中 / 世界就站在那里），它**不推播放头**。
    std::string why;
    if (!session->ensure_evaluation_at(target, &why)) {
        *problem = why.empty() ? ("the session cannot reach frame " + std::to_string(frame)) : why;
        return false;
    }
    if (session->display_frame() != frame) {
        *problem = "the session currently stands at " +
                   (session->display_frame() < 0
                        ? std::string("(no frame has been evaluated yet)")
                        : ("frame " + std::to_string(session->display_frame()))) +
                   ", but what has to be digested is frame " + std::to_string(frame) +
                   ": ask for the frame the session stands on (scrub there with session set_frame first) -"
                   " handing out the fingerprint of another frame is the hardest kind of false green";
        return false;
    }
    //   会话自己记住的那一帧指纹：时间轴面板那一行与 [PHYSICS] 的 world/bone/pose/vertex 读的是同一份
    //   （frame_state 只读，一次求值都不做）。
    const TimelineFrameState state = session->frame_state(target);
    if (!state.present) {
        *problem = "frame " + std::to_string(frame) + " has no remembered fingerprints in this session, so"
                   " there is nothing to digest for it (it was never evaluated)";
        return false;
    }
    last_value_ = state.frames.fingerprint;
    *hex = last_value_;
    return true;
}

}  // namespace gui
}  // namespace mmdm
