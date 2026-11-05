#include "gui/window_beat_clock.h"

namespace mmdm {
namespace gui {

WindowBeatClock::WindowBeatClock() {
    //  Windows 可合并定时器：整毫秒的请求会被抬到系统时钟栅格。
    timer_.setTimerType(Qt::PreciseTimer);
    QObject::connect(&timer_, &QTimer::timeout, &timer_, [this]() { this->the_beat_arrived(); });
}

void WindowBeatClock::arm_after(int interval_ms) { timer_.start(interval_ms); }

void WindowBeatClock::stop() { timer_.stop(); }

}
}
