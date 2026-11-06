#pragma once

#include "session/app_session.h"

#include <cstddef>
#include <cstdint>
#include <functional>
#include <memory>
#include <utility>

namespace mmdm {

class HostSessionAccess;

//  播放走一格那一条算子的名字：一拍开它一次（钟响，或者一条具名的泵点名），实现与答案形状在界面层那一侧
//  —— 那一半要一块视口与一份时间视图，宿主手里没有。
extern const char *const kBeatOperatorName;

//  这一跑那一口钟借条上的前台名：一拍开起来的那条调用是钟自己问的，不是哪一扇窗口问的。
extern const char *const kTheBeatSurface;

//  这一跑的事件循环能给的那一次唤醒：宿主说多久之后要它；日程（到点时刻、走过的拍数、欠了多少）住在宿主那一侧。
class HostBeatClock {
  public:
    virtual ~HostBeatClock() = default;

    virtual void arm_after(int interval_ms) = 0;
    virtual void stop() = 0;

    void the_beat_is(std::function<void()> beat) { beat_ = std::move(beat); }

  protected:
    void the_beat_arrived() const {
        if (beat_)
            beat_();
    }

  private:
    std::function<void()> beat_;
};

//  常驻拍：宿主的钟。一拍三件事 —— 推世界、装配、把装好的那一批交给这一跑的视口。
//  看不见的窗口与没有窗口的那一跑走的是同一拍：前者只是不上屏，后者的那一批留在会话手里。
class ResidentBeat {
  public:
    ResidentBeat(session::AppSession &session, HostSessionAccess &access);

    ResidentBeat(const ResidentBeat &) = delete;
    ResidentBeat &operator=(const ResidentBeat &) = delete;

    //  这一拍到了：钟响，或者一条具名的泵点名。
    void the_beat_arrived();
    //  这一跑换了一口气（程序起来、换了一份工程）：日程从现在重新锚定。
    void the_schedule_starts_again();
    void use_the_clock(std::unique_ptr<HostBeatClock> clock);

    std::size_t hand_overs() const { return hand_overs_; }
    int beat_count() const { return beat_count_; }
    int schedule_lag_ms() const { return schedule_lag_ms_; }

  private:
    //  播放那一半：一条调用把游标与世界往前带一格。
    void open_the_playback_call();
    void hand_the_picture_over(mmdm::ViewportSite site);
    void advance_the_schedule();

    session::AppSession &session_;
    HostSessionAccess &access_;
    std::unique_ptr<HostBeatClock> clock_;
    std::int64_t anchor_ns_ = 0;
    //  日程锚在哪一份会话上：换了一份（号长了一格）就重新锚定，不问谁登记了一声。
    long long the_generation_ = 0;
    int beat_count_ = 0;
    int schedule_lag_ms_ = 0;
    std::size_t hand_overs_ = 0;
};

}
