#pragma once

#include "control/resident_beat.h"

#include <QtCore/QTimer>

namespace mmdm {
namespace gui {

//  这一跑的事件循环能给的那一次唤醒：一个定时器，多久之后叫由宿主的日程说（它是宿主的钟，不是这一扇窗口的）。
class WindowBeatClock final : public mmdm::HostBeatClock {
  public:
    WindowBeatClock();

    void arm_after(int interval_ms) override;
    void stop() override;

  private:
    QTimer timer_;
};

}
}
