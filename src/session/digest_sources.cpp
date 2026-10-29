#include "session/digest_sources.h"

#include "session/app_session.h"
#include "session/session_borrow.h"
#include "session/timeline.h"
#include "session/content_digest.h"
#include "operators/registry.h"

#include <string>
#include <vector>

namespace mmdm {
namespace gui {
namespace {

TimelineSession *timeline_of(AppSession *session) { return session == nullptr ? nullptr : session->timeline_session(); }

TimelineSession *timeline_of(const AppSession *session) {
    return session == nullptr ? nullptr : const_cast<AppSession *>(session)->timeline_session();
}

}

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
    last_value_ = session->edit_digest_now();
    *hex = last_value_;
    return true;
}

bool AppSessionDigests::viewport_batch(std::string *hex, std::string *problem) {
    if (session_ == nullptr) {
        *problem = "there is no session yet, so there is nothing to assemble";
        return false;
    }
    const AppSession::AppViewport assembly = session_->assemble_viewport();
    if (!assembly.ok) {
        *problem = assembly.problem.empty() ? std::string("the batch of bytes the viewport would upload cannot"
                                                          " be assembled")
                                            : assembly.problem;
        return false;
    }
    last_value_ = viewport_scene_digest(assembly.scene);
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
    std::string why;
    if (!session->ensure_evaluation_at(target, &why)) {
        *problem = why.empty() ? ("the session cannot reach frame " + std::to_string(frame)) : why;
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
        *problem = "there is no session yet, so there is no edit data to digest";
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
        *problem = "there is no session yet, so there are no frame bytes to digest";
        return false;
    }
    if (frame < 0) {
        *problem = "this session has not evaluated any frame yet, so there is no frame digest to read"
                   " (scrub to a frame first)";
        return false;
    }
    const FrameIndex target = static_cast<FrameIndex>(frame);
    std::string why;
    if (!session_->ensure_evaluation_at(target, &why)) {
        *problem = why.empty() ? ("the session cannot reach frame " + std::to_string(frame)) : why;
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

namespace {
std::string verdict_of(const std::vector<std::string> &lines) {
    for (const std::string &line : lines) {
        if (line.compare(0, 7, "[FAIL] ") == 0)
            return line.substr(7);
    }
    if (lines.empty())
        return std::string();
    const std::string &line = lines.back();
    for (const char *marker : {"[OK] ", "[INFO] ", "[WARN] "}) {
        const std::string prefix(marker);
        if (line.compare(0, prefix.size(), prefix) == 0)
            return line.substr(prefix.size());
    }
    return line;
}
}

bool named_frame_digest(TimelineSession &session, FrameIndex frame, std::string *hex, std::string *problem,
                        TimelineFrameDigests *cells) {
    if (hex != nullptr)
        hex->clear();
    if (problem != nullptr)
        problem->clear();
    if (cells != nullptr)
        *cells = TimelineFrameDigests{};
    TimelineSessionDigests sources(&session);
    Params params;
    params["scope"] = kDigestScopeFrame;
    InteractionContext ctx;
    borrow_session_for_operator(kContentDigestOperatorName, &session, &ctx);
    //   摘要的字节是整份会话的（每一个模型都在里面），content_digest 不读"当前模型"那一格：这里没有它可读。
    ctx.frame = frame;
    ctx.digest_sources = &sources;
    OperatorResult result;
    std::string why;
    const CallStatus status = call_operator(kContentDigestOperatorName, params, result, Way::Invoke, &ctx, &why);
    if (status != CallStatus::Ran || !result.ok) {
        if (problem != nullptr) {
            const std::string verdict = verdict_of(result.log);
            *problem = !verdict.empty() ? verdict
                                        : (why.empty() ? ("the content digest operator '" +
                                                          std::string(kContentDigestOperatorName) + "' did not run")
                                                       : why);
        }
        return false;
    }
    if (hex != nullptr)
        *hex = sources.last_value();
    if (cells != nullptr)
        *cells = sources.last_frame_digests();
    return true;
}

bool named_edit_data_digest(TimelineSession &session, std::string *hex, std::string *problem) {
    if (hex != nullptr)
        hex->clear();
    if (problem != nullptr)
        problem->clear();
    TimelineSessionDigests sources(&session);
    Params params;
    params["scope"] = kDigestScopeEditData;
    InteractionContext ctx;
    borrow_session_for_operator(kContentDigestOperatorName, &session, &ctx);
    //   同上：编辑数据那一份摘要也是整份会话的字节，不按模型分。
    ctx.frame = static_cast<FrameIndex>(session.display_frame());
    ctx.digest_sources = &sources;
    OperatorResult result;
    std::string why;
    const CallStatus status = call_operator(kContentDigestOperatorName, params, result, Way::Invoke, &ctx, &why);
    if (status != CallStatus::Ran || !result.ok) {
        if (problem != nullptr) {
            const std::string verdict = verdict_of(result.log);
            *problem = !verdict.empty() ? verdict
                                        : (why.empty() ? ("the content digest operator '" +
                                                          std::string(kContentDigestOperatorName) + "' did not run")
                                                       : why);
        }
        return false;
    }
    if (hex != nullptr)
        *hex = sources.last_value();
    return true;
}

}
}
