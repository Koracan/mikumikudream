#include "session/digest_sources.h"

#include "session/app_session.h"
#include "session/session_borrow.h"
#include "session/timeline.h"
#include "session/content_digest.h"

#include <string>
#include <vector>

namespace mmdm {
namespace session {
namespace {}

int AppSessionDigests::current_frame() const {
    return session_ == nullptr ? -1 : session_->timeline_session().display_frame();
}

int AppSessionDigests::start_frame() const {
    return session_ == nullptr ? 0 : session_->timeline_session().meta().start_frame;
}

std::string AppSessionDigests::preview() const {
    return session_ == nullptr ? std::string() : session_->preview_cell();
}

bool AppSessionDigests::edit_data(std::string *hex, std::string *problem) {
    if (session_ == nullptr) {
        *problem = "this digest source is bound to no session, so there is no edit data to digest";
        return false;
    }
    last_value_ = session_->timeline_session().edit_digest_now();
    *hex = last_value_;
    return true;
}

bool AppSessionDigests::viewport_batch(std::string *hex, std::string *problem) {
    if (session_ == nullptr) {
        *problem = "this digest source is bound to no session, so there is nothing to assemble";
        return false;
    }
    //   这一份摘要问的是"控件下一步会收到哪一批字节"，那一条装配走的与会话此刻预览是同一套。
    const AppViewport &view = session_->assemble_the_view(
        site_, session_->timeline_session().the_start_point_of_the_preview(), TheWidgetGetsIt::No);
    if (!view.ok) {
        *problem = view.problem.empty() ? std::string("the batch of bytes the viewport would upload cannot"
                                                      " be assembled")
                                        : view.problem;
        return false;
    }
    last_value_ = viewport_scene_digest(view.scene);
    *hex = last_value_;
    return true;
}

bool AppSessionDigests::one_frame(int frame, std::string *hex, std::string *problem) {
    if (session_ == nullptr) {
        *problem = "this digest source is bound to no session, so there are no frame bytes to digest";
        return false;
    }
    TimelineSession *session = &session_->timeline_session();
    if (frame < 0) {
        *problem = "this session has not evaluated any frame yet, so there is no frame digest to read"
                   " (scrub to a frame first: session set_frame)";
        return false;
    }
    const FrameIndex target = static_cast<FrameIndex>(frame);
    const TimelineFrameSample reached = session->go_to(target, session->the_start_point_of_the_preview());
    if (!reached.problem.empty()) {
        *problem = reached.problem;
        return false;
    }
    if (session->display_frame() != frame) {
        *problem = "the session currently stands at " +
                   (session->display_frame() < 0 ? std::string("(no frame has been evaluated yet)")
                                                 : ("frame " + std::to_string(session->display_frame()))) +
                   ", but what has to be digested is frame " + std::to_string(frame) +
                   ": ask for the frame the session stands on (scrub there with session set_frame first) -"
                   " handing out the digest of another frame is the hardest kind of false green";
        return false;
    }
    const TimelineFrameState state = session->frame_state(target);
    if (!state.present) {
        *problem = "frame " + std::to_string(frame) +
                   " has no remembered digests in this session, so"
                   " there is nothing to digest for it (it was never evaluated)";
        return false;
    }
    last_value_ = session->named_frame_digest().digest;
    if (last_value_.empty()) {
        *problem = "the session handed back no content digest for frame " + std::to_string(frame) +
                   " (its evaluator holds no result for that frame)";
        return false;
    }
    *hex = last_value_;
    return true;
}

namespace {

int timeline_display_frame(TimelineSession *session) { return session == nullptr ? -1 : session->display_frame(); }

}

int TimelineSessionDigests::current_frame() const { return timeline_display_frame(session_); }

int TimelineSessionDigests::start_frame() const { return session_ == nullptr ? 0 : session_->meta().start_frame; }

std::string TimelineSessionDigests::preview() const {
    return session_ == nullptr ? std::string() : session_->meta().preview;
}

bool TimelineSessionDigests::edit_data(std::string *hex, std::string *problem) {
    if (session_ == nullptr) {
        *problem = "this digest source is bound to no session, so there is no edit data to digest";
        return false;
    }
    last_value_ = session_->edit_digest_now();
    *hex = last_value_;
    return true;
}

bool TimelineSessionDigests::viewport_batch(std::string *hex, std::string *problem) {
    (void)hex;
    *problem = "this front end drives no window, so there is no viewport assembly to digest: the batch of"
               " bytes that would be uploaded is produced by the window's own assembly, and the session"
               " command digest names it there";
    return false;
}

bool TimelineSessionDigests::one_frame(int frame, std::string *hex, std::string *problem) {
    if (session_ == nullptr) {
        *problem = "this digest source is bound to no session, so there are no frame bytes to digest";
        return false;
    }
    if (frame < 0) {
        *problem = "this session has not evaluated any frame yet, so there is no frame digest to read"
                   " (scrub to a frame first)";
        return false;
    }
    const FrameIndex target = static_cast<FrameIndex>(frame);
    const TimelineFrameSample reached = session_->go_to(target, session_->the_start_point_of_the_preview());
    if (!reached.problem.empty()) {
        *problem = reached.problem;
        return false;
    }
    if (session_->display_frame() != frame) {
        *problem = "the session currently stands at frame " + std::to_string(session_->display_frame()) +
                   ", but what has to be digested is frame " + std::to_string(frame) +
                   ": ask for the frame the session stands on (a fresh frame digest for a frame it does not"
                   " stand on would be about other bytes)";
        return false;
    }
    const TimelineFrameState state = session_->frame_state(target);
    if (!state.present) {
        *problem = "frame " + std::to_string(frame) +
                   " is not a frame this session stands on, so"
                   " there is nothing to digest for it (it was never evaluated)";
        return false;
    }
    last_frame_digests_ = session_->named_frame_digest();
    last_value_ = last_frame_digests_.digest;
    if (last_value_.empty()) {
        *problem = "the session handed back no content digest for frame " + std::to_string(frame) +
                   " (its evaluator holds no result for that frame)";
        return false;
    }
    *hex = last_value_;
    return true;
}

}
}
