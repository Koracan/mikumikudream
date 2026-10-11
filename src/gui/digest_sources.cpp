#include "gui/digest_sources.h"

#include "gui/app_session.h"
#include "gui/session_borrow.h"   // 借哪一份场景由算子自己的声明决定（读的人只拿只读视图）
#include "gui/timeline.h"
#include "operators/content_digest.h"   // 作用域那三个名字（唯一一份）
#include "operators/registry.h"         // call_operator：点名要摘要走的就是那条算子

#include <string>
#include <vector>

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
    //   它**当场算一遍**（本仓没有"记住的那一份"那种捷径）：点名要的这一份就是这一次请求里算出来的
    //   那一份，没被点名时那个值不存在，读数格不许拿上一次的旧值顶替它 —— 相位账 edit_digest 那一格
    //   的 calls 也就读得出这一次点名。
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
    //   装配只有一处实现（AppSession::assemble_viewport -> build_viewport_scene_from_session），而装配**不算**
    //   内容摘要（它只拼身份）⇒ 那 64 位在这里现算：喂进去的就是装配出来的
    //   那几个 vector。这一次点名之前它不存在（装配也不记得一份旧值）。
    const AppSession::AppViewport assembly = session_->assemble_viewport();
    if (!assembly.ok) {
        *problem = assembly.problem.empty() ? std::string("the batch of bytes the viewport would upload cannot"
                                                          " be assembled")
                                            : assembly.problem;
        return false;
    }
    last_value_ = viewport_scene_fingerprint(assembly.scene);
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


//   会话（没有窗口）那一侧：时间轴 dump 与 gizmo dump 那一族点名要摘要时借的是它。
namespace {

int timeline_display_frame(TimelineSession *session) {
    return session == nullptr ? -1 : session->display_frame();
}

}  // namespace

int TimelineSessionDigests::current_frame() const { return timeline_display_frame(session_); }

int TimelineSessionDigests::start_frame() const {
    return session_ == nullptr ? 0 : session_->meta().start_frame;
}

std::string TimelineSessionDigests::preview() const {
    return session_ == nullptr ? std::string() : session_->meta().preview;
}

bool TimelineSessionDigests::edit_data(std::string *hex, std::string *problem) {
    if (session_ == nullptr) {
        *problem = "there is no session yet, so there is no edit data to digest";
        return false;
    }
    //   当场算一遍（不走任何"记住的那一份"的捷径）：点名要的这一份就是这一次请求里算出来的那一份。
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
        *problem = "frame " + std::to_string(frame) + " has no remembered fingerprints in this session, so"
                   " there is nothing to digest for it (it was never evaluated)";
        return false;
    }
    last_value_ = state.frames.fingerprint;
    *hex = last_value_;
    return true;
}

namespace {
//   算子的判词就住在算子那一侧：这里只把标记前缀去掉，好让这一句能直接进另一条结论行。
std::string verdict_of(const std::vector<std::string> &lines) {
    for (const std::string &line : lines) {
        if (line.compare(0, 7, "[FAIL] ") == 0) return line.substr(7);
    }
    if (lines.empty()) return std::string();
    const std::string &line = lines.back();
    for (const char *marker : {"[OK] ", "[INFO] ", "[WARN] "}) {
        const std::string prefix(marker);
        if (line.compare(0, prefix.size(), prefix) == 0) return line.substr(prefix.size());
    }
    return line;
}
}  // namespace

bool named_edit_data_digest(TimelineSession &session, std::string *hex, std::string *problem) {
    if (hex != nullptr) hex->clear();
    if (problem != nullptr) problem->clear();
    TimelineSessionDigests sources(&session);
    Params params;
    params["scope"] = kDigestScopeEditData;
    InteractionContext ctx;
    //   poll 问的是"会话在不在"，而"给不给可变引用"是另一件事：摘要算子不写编辑数据，所以它借到的
    //   只有只读视图 —— 点名要一份摘要是**只读**请求，它不涨编辑版本号（借哪一份问的是算子自己的
    //   声明，不在这里抄一份名单）。
    borrow_session_for_operator(kContentDigestOperatorName, &session, &ctx);
    ctx.active_model = 0;
    ctx.frame = static_cast<FrameIndex>(session.display_frame());
    ctx.digest_sources = &sources;
    OperatorResult result;
    std::string why;
    const CallStatus status =
        call_operator(kContentDigestOperatorName, params, result, ExecutionPath::Invoke, &ctx, &why);
    if (status != CallStatus::Ran || !result.ok) {
        if (problem != nullptr) {
            const std::string verdict = verdict_of(result.log);
            *problem = !verdict.empty()
                           ? verdict
                           : (why.empty() ? ("the content digest operator '" +
                                             std::string(kContentDigestOperatorName) + "' did not run")
                                          : why);
        }
        return false;
    }
    if (hex != nullptr) *hex = sources.last_value();
    return true;
}

}  // namespace gui
}  // namespace mmdm
