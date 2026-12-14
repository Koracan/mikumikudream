#include "gui/window.h"

#include "gui/curve_section.h"

#include "core/model_asset.h"

#include "operators/param.h"
#include "operators/table.h"
#include "operators/viewport_steps.h"

#include <QtCore/QTimer>

#include <chrono>
#include <cstdint>
#include <utility>

namespace mmdm {
namespace gui {
namespace {

//   The beat is a grid of whole periods and not a pause between two beats: the next one is due one period after the
//   one it follows, so a beat whose work overruns drops the beats it missed instead of stretching the period.
constexpr std::int64_t kTheBeatPeriodNs = 1000000000LL / kTimelineFPS;
constexpr std::int64_t kTheBeatNsPerMs = 1000000LL;

//   The call this window's clock makes, and the name it asks the table for before it makes it: the beat of the
//   picture.
const char *const kThePictureCallName = "beat";

std::int64_t time_now_ns() {
    return std::chrono::duration_cast<std::chrono::nanoseconds>(std::chrono::steady_clock::now().time_since_epoch())
        .count();
}

//   The wait until that due moment, in whole milliseconds: a beat already due waits the one millisecond a timer needs.
int wait_ms(std::int64_t due_ns, std::int64_t now_ns) {
    const std::int64_t rounded = (due_ns - now_ns + kTheBeatNsPerMs / 2) / kTheBeatNsPerMs;
    return static_cast<int>(rounded < 1 ? 1 : rounded);
}

}

void MainWindow::start_beat() {
    beat_->stop();
    beat_anchor_ns_ = time_now_ns();
    beat_ordinal_ = 0;
    beat_lag_ms_ = 0;
    beat_drops_ = 0;
    arm_next_beat(beat_anchor_ns_);
}

void MainWindow::stop_beat() { beat_->stop(); }

void MainWindow::arm_next_beat(std::int64_t now_ns) {
    beat_->start(wait_ms(beat_anchor_ns_ + (beat_ordinal_ + 1) * kTheBeatPeriodNs, now_ns));
}

void MainWindow::beat_arrived() {
    if (operators::OperatorDoor::instance().a_scope_is_open()) {
        arm_next_beat(time_now_ns());
        return;
    }
    beat_once();
    const std::int64_t now_ns = time_now_ns();
    const long long walked = beat_ordinal_ + 1;
    const std::int64_t due_ns = beat_anchor_ns_ + walked * kTheBeatPeriodNs;
    if (now_ns - due_ns >= kTheBeatPeriodNs) {
        beat_drops_ += 1;
        beat_anchor_ns_ = now_ns - walked * kTheBeatPeriodNs;
        beat_lag_ms_ = 0;
    } else {
        beat_lag_ms_ = now_ns <= due_ns ? 0 : static_cast<int>((now_ns - due_ns) / kTheBeatNsPerMs);
    }
    beat_ordinal_ = walked;
    arm_next_beat(now_ns);
}

void MainWindow::beat_once() {
    ++beats_;
    const bool beat_was_running = in_beat_;
    in_beat_ = true;
    //   The clock's one call is the picture's, and the picture's operator arrives with the viewport's own ticket: a
    //   build that carries no such name has nothing to hand over, and the clock does not turn that absence into a
    //   refusal line thirty times a second.
    Viewport *widget = viewport();
    if (widget != nullptr && operators::OperatorTable::instance().find(kThePictureCallName) != nullptr) {
        const QSize canvas = widget->canvas();
        operators::Params params;
        operators::put_param(params, kThePictureCallName, operators::kWidth, static_cast<long long>(canvas.width()));
        operators::put_param(params, kThePictureCallName, operators::kHeight, static_cast<long long>(canvas.height()));
        operators::put_param(params, kThePictureCallName, operators::kHeldBatch, widget->batch_key());
        operators::OperatorResult answer;
        call(kThePictureCallName, params, answer);
        //   The batch the beat assembled is the store's until this window takes it: a beat that found the picture it
        //   composes already in the item's hand assembled nothing, and then there is none to take.
        operators::BeatBatchSlot batch = operators::take_beat_batch();
        //   A batch laid out for another canvas is not this item's: a script that named its own pair assembled one, and
        //   handing it over would draw a picture laid out for pixels this item does not have.
        if (batch.holds && batch.site.width == canvas.width() && batch.site.height == canvas.height())
            widget->take_batch(std::move(batch.scene), batch.display, batch.handles, batch.key, batch.site);
    }
    in_beat_ = beat_was_running;
    //   The one cell the beat moves is the playhead, because the clock is the picture's clock and the time view draws
    //   where it stands. That move is recorded in the published projection as well: the scene now shows this frame, and a
    //   publish that found the old one there would call a cell it already drew a leak.
    const int playhead = static_cast<int>(host_.session().view().cursor());
    time_view_->show_frame(playhead);
    if (CurveSection *section = curve())
        section->show_cursor(playhead);
    published_.playhead = playhead;
    //   The last key stops the playback inside this beat, so the switch is the one cell besides the playhead the beat
    //   moves. The button that draws it and the menu row that ticks it both read a publish, and this is the publish that
    //   says the playback stopped: without it the button keeps saying Pause until the person does something else.
    if (published_.playing != host_.session().view().playing())
        publish_projection();
}

}
}
