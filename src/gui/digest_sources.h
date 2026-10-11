//   摘要算子的宿主视图：这个前端的会话（窗口持有它）。接口住在算子层
//   （operators/interaction_context.h 的 DigestSources），实现住在这里 —— 三个作用域今天产值的
//   代码全在这一层，一个字节都不改：
//     * edit_data      -> TimelineSession::edit_digest_now()：版本前缀 + Scene 那一半 + 图那一格，
//                        值是这一段拼出来的那一个，而且每一次点名都真的再算一遍；
//     * viewport_batch -> AppSession::assemble_viewport()：装配只有那一处实现，值就是它的
//                        fingerprint（与 appearance 那条命令读的是同一批字节）；
//     * one_frame      -> TimelineSession::ensure_evaluation_at() + frame_state()：会话自己
//                        记住的那一帧的指纹，也就是时间轴面板与 [PHYSICS] 读数读的那一份。
#pragma once

#include "operators/interaction_context.h"

#include <string>

namespace mmdm {
namespace gui {

class AppSession;
class TimelineSession;

class AppSessionDigests : public DigestSources {
public:
    AppSessionDigests() = default;
    explicit AppSessionDigests(AppSession* session) : session_(session) {}

    int current_frame() const override;
    int start_frame() const override;
    std::string preview() const override;
    bool edit_data(std::string* hex, std::string* problem) override;
    bool viewport_batch(std::string* hex, std::string* problem) override;
    bool one_frame(int frame, std::string* hex, std::string* problem) override;

    //   这一次点名算出来的那 64 位：会话命令把它放进自己那一封答案里（digest_value 那一格）。
    //   它只由上面那三个入口写；调用方在同一次点名之前先清一次，于是读到的**一定**是这一次算的
    //   （不是上一次的旧值 —— 没被点名时它就该是空的）。
    const std::string& last_value() const { return last_value_; }

private:
    AppSession* session_ = nullptr;
    std::string last_value_;
};


//   会话（没有窗口）那一侧的宿主视图：时间轴 dump 与 gizmo dump 那一族**点名**要一份编辑数据摘要时
//   借的就是它。三个作用域里只有两个与"没有窗口的会话"有关：
//     * edit_data      -> TimelineSession::edit_digest_now()：与窗口那一侧同一个值、同一条喂法；
//     * frame          -> 会话自己记住的那一帧的指纹（frame_state，与窗口那一侧同一个来源）；
//     * viewport_batch -> 那一批字节是**装配**的产物、住在窗口那一侧 ⇒ 这里具名拒绝（交回一份看起来
//                         成功的空值比拒绝更坏）。
class TimelineSessionDigests : public DigestSources {
public:
    TimelineSessionDigests() = default;
    explicit TimelineSessionDigests(TimelineSession* session) : session_(session) {}

    int current_frame() const override;
    int start_frame() const override;
    std::string preview() const override;
    bool edit_data(std::string* hex, std::string* problem) override;
    bool viewport_batch(std::string* hex, std::string* problem) override;
    bool one_frame(int frame, std::string* hex, std::string* problem) override;

    const std::string& last_value() const { return last_value_; }

private:
    TimelineSession* session_ = nullptr;
    std::string last_value_;
};

//   点名要这一份编辑数据摘要：**经摘要算子**（本仓唯一按请求算内容摘要的地方）走一遍，交回那 64 位。
//   成功 ⇒ true 并填 hex；失败 ⇒ false 并把具名理由填进 problem（什么都没算）。
//   为什么不是直接调 TimelineSession::edit_digest_now()：绕过算子去算内容摘要就是第二条缝。
bool named_edit_data_digest(TimelineSession& session, std::string* hex, std::string* problem);

}  // namespace gui
}  // namespace mmdm
