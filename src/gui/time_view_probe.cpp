#include "gui/time_view.h"

#include "gui/i18n.h"
#include "session/phase_ledger.h"

#include <QtCore/QSignalBlocker>
#include <QtWidgets/QLineEdit>

#include <algorithm>
#include <string>

namespace mmdm {
namespace gui {
namespace {

int clamp_int(int value, int low, int high) { return std::max(low, std::min(high, value)); }

} // namespace

//  一条入口把面板挂在自己的一份时间线上（探针那一跑）：游标与世界由这里走，窗口没有一份会话交给它。
//  产品那一跑的两步走的是算子：跳帧是 set_frame，走一拍是 beat。
void TimeView::apply_frame(int frame, bool sync_text) {
    frame_ = clamp_int(frame, start_, end_);
    follow_the_cursor();
    if (sync_text && frame_edit_ != nullptr && !frame_edit_->hasFocus()) {
        const QSignalBlocker blocker(*frame_edit_);
        frame_edit_->setText(QString::number(frame_));
    }
    if (session_ != nullptr) {
        const session::TimelineFrameSample &sample = session_->go_to(static_cast<FrameIndex>(frame_));
        report_.cache = sample.cache;
        report_.identity = sample.identity.text();
        report_.edit_identity = sample.edit_identity;
        report_.error = session_->last_error();
    }
    sync_view();
    refresh_labels();
}

void TimeView::set_frame(int frame) { apply_frame(frame, true); }

void TimeView::tick() {
    if (!playing())
        return;
    const int live_end = session_ != nullptr ? static_cast<int>(session_->timeline_end()) : end_;
    if (frame_ >= live_end) {
        set_playing(false);
        return;
    }
    if (session_ == nullptr) {
        apply_frame(frame_ + 1, true);
        return;
    }
    const session::TimelineFrameSample &sample = session_->advance();
    if (!session_->last_error().empty()) {
        report_.error = session_->last_error();
        set_playing(false);
        return;
    }
    land_the_beat(sample);
}

} // namespace gui
} // namespace mmdm
