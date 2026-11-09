#pragma once

#include "operators/registry.h"
#include "session/app_session.h"

#include <QtCore/QTimer>

#include <cstdint>
#include <functional>
#include <string>

namespace mmdm {
namespace gui {

class MainWindow;

//   窗口那一侧两条正交算子里的第一条：走一拍（推一次实时预览、装配、画视口、泵一次事件循环）。
//   两个触发共用一个实现 —— 这一扇窗口自己的钟每三十三毫秒一次，脚本显式一次。
extern const char *const kBeatViewportOperatorName;

//   钟自己问的那一拍在借条上写的前台名：它问的是这一扇窗口，不是哪一段脚本。
extern const char *const kTheBeatSurface;

//   没有窗口就没有拍：钟住在窗口里，谁也没有第二个入口去叫它。
class TheBeatClock {
  public:
    explicit TheBeatClock(std::function<void()> one_beat);

    TheBeatClock(const TheBeatClock &) = delete;
    TheBeatClock &operator=(const TheBeatClock &) = delete;

    void start();
    void stop();
    long long beat_count() const { return beat_count_; }
    int schedule_lag_ms() const { return schedule_lag_ms_; }

  private:
    void the_beat_arrived();
    void arm_the_next(std::int64_t now_ns);

    std::function<void()> one_beat_;
    QTimer timer_;
    std::int64_t anchor_ns_ = 0;
    long long beat_count_ = 0;
    int schedule_lag_ms_ = 0;
};

//   一拍那一次调用的实现：游标（播放时）或者世界（实时预览里停着）走一格，画面按这一格装配、交给窗口、
//   画一次，答案答画面停在哪一批与钟自己那两个数。
OperatorResult run_the_beat_viewport(MainWindow &window, session::AppSession &session, const std::string &name,
                                     const std::string &surface);

//   拍子那几格只有这一个写法：画面那一侧的读数都读它，控件那一侧一格都没有。
std::string the_beat_cells_json(const MainWindow &window);

}
}
