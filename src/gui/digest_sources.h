//   摘要算子的宿主视图：这个前端的会话（窗口持有它）。接口住在算子层
//   （operators/interaction_context.h 的 DigestSources），实现住在这里 —— 三个作用域今天产值的
//   代码全在这一层，一个字节都不改：
//     * edit_data      -> TimelineSession::edit_digest_now()：与 edit_digest() 同一份喂法
//                        （版本前缀 + Scene 那一半 + 图那一格），差的只是"这一次当场算一遍"；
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

}  // namespace gui
}  // namespace mmdm
