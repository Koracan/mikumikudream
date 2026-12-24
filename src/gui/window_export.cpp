import mmdm.gizmo;
import mmdm.operator_base;
import mmdm.operator_values;
import mmdm.session;

#include "gui/window.h"

#include "gui/language.h"

#include "io/data_sink.h"
import mmdm.operators;

#include <QtCore/QString>
#include <QtCore/QTimer>
#include <QtCore/QVariantMap>

#include <string>
#include <string_view>

namespace mmdm {
namespace gui {
namespace {

class ExportProgressSink : public io::NullSink {
  public:
    ExportProgressSink(bool visible, bool &running, long long &frames, long long &total, long long &landed,
                       long long &wanted, long long &bytes, std::string &problem)
        : write_(visible), running_(running), frames_(frames), total_(total), landed_(landed), wanted_(wanted),
          bytes_(bytes), problem_(problem) {}

    void key(std::string_view name) override { key_ = name; }

    void truth(bool value) override {
        if (key_ == "running") {
            if (value)
                write_ = true;
            if (write_)
                running_ = value;
        }
        key_ = {};
    }

    void integer(long long value) override {
        if (write_) {
            if (key_ == "frame_last")
                frames_ = value;
            else if (key_ == "frame_total")
                total_ = value;
            else if (key_ == "products_wanted")
                wanted_ = value;
            else if (in_products_ && key_ == "bytes")
                bytes_ += value;
        }
        key_ = {};
    }

    void text(std::string_view value) override {
        if (write_ && key_ == "problem")
            problem_.assign(value);
        key_ = {};
    }

    void begin_array() override {
        if (key_ == "products") {
            if (write_) {
                landed_ = 0;
                bytes_ = 0;
            }
            in_products_ = true;
        }
        key_ = {};
    }

    void end_array() override {
        in_products_ = false;
        key_ = {};
    }

    void begin_object() override {
        if (in_products_ && write_)
            ++landed_;
        key_ = {};
    }

    void end_object() override { key_ = {}; }

  private:
    bool write_ = false;
    bool &running_;
    long long &frames_;
    long long &total_;
    long long &landed_;
    long long &wanted_;
    long long &bytes_;
    std::string &problem_;
    std::string_view key_;
    bool in_products_ = false;
};

}

QVariantMap MainWindow::export_popup() const {
    QVariantMap popup;
    popup.insert("visible", export_visible_);
    popup.insert("running", export_running_);
    popup.insert("frames", export_frames_);
    popup.insert("total", export_total_);
    popup.insert("text", export_popup_text());
    popup.insert("button", export_running_ ? "cancel" : "close");
    popup.insert("title", mmdm::gui::tr("export.title"));
    popup.insert("buttonText", export_running_ ? mmdm::gui::tr("export.cancel") : mmdm::gui::tr("export.close"));
    popup.insert("buttonTooltip", export_running_ ? mmdm::gui::tr("export.cancel_tooltip") : QString());
    return popup;
}

//   The one sentence the popup carries: while the bake runs it is the frames of that bake, and once the bake has ended
//   it is what the bake's own record says about its end, so the numbers and the reason never come from two readings.
QString MainWindow::export_popup_text() const {
    if (!export_visible_)
        return QString();
    if (export_running_) {
        const long long percent = export_total_ > 0 ? export_frames_ * 100 / export_total_ : 0;
        return mmdm::gui::tr("export.progress.format").arg(export_frames_).arg(export_total_).arg(percent);
    }
    if (!export_problem_.empty())
        return QString::fromStdString(export_problem_);
    return mmdm::gui::tr("export.progress.format_done").arg(export_landed_).arg(export_wanted_).arg(export_bytes_);
}

void MainWindow::export_popup_pressed() {
    if (export_running_) {
        progress_cancel_pressed();
        return;
    }
    if (!export_visible_)
        return;
    export_visible_ = false;
    emit export_popup_changed();
}

bool MainWindow::reads_call(operators::OperatorId id, const operators::Writes &, operators::CallStatus, int) const {
    return id == operators::OperatorId::export_baked_vmd;
}

void MainWindow::note_call(const operators::OperatorCallEvent &call) {
    if (call.status != operators::CallStatus::Ran || call.error)
        return;
    if (reading_export_progress_)
        return;
    read_export_progress();
}

//   The one read of the export's progress. It goes through the door the same way a script's call does, so the answer is
//   the same shape; the guard is what keeps a read made from a listener from being heard as a second start and starting
//   the timer again.
void MainWindow::read_export_progress() {
    if (reading_export_progress_)
        return;
    reading_export_progress_ = true;
    ExportProgressSink sink(export_visible_, export_running_, export_frames_, export_total_, export_landed_,
                            export_wanted_, export_bytes_, export_problem_);
    const auto result = host_.call(operators::op::export_progress{}, sink);
    reading_export_progress_ = false;
    if (result)
        return;
    const bool running = export_running_;
    //   The first read is the one that decides whether this export is shown at all: a call the door refused never
    //   started a bake, and an export that had already ended before this read leaves no popup behind.
    if (!export_visible_ && !running)
        return;
    export_visible_ = true;
    emit export_popup_changed();
    if (running)
        export_poll_->start();
    else
        export_poll_->stop();
}

}
}
