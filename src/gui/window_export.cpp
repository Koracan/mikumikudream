#include "gui/window.h"

#include "gui/language.h"

#include "io/data_sink_text.h"
#include "io/json_reader.h"

#include <QtCore/QString>
#include <QtCore/QTimer>
#include <QtCore/QVariantMap>

#include <string>

namespace mmdm {
namespace gui {
namespace {

//   The export this window shows: the call that starts it, and the reading its popup is filled from.
const char *const kTheExportCallName = "export_baked_vmd";
const char *const kTheExportProgressCallName = "export_progress";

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

bool MainWindow::reads_call(const std::string &name, const operators::Writes &, operators::CallStatus, int) const {
    return name == kTheExportCallName;
}

void MainWindow::note_call(const operators::OperatorCallEvent &call) {
    if (call.status != operators::CallStatus::Ran || !call.answer.ok)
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
    io::TextSink sink;
    operators::OperatorResult answer;
    const operators::CallStatus status = host_.call(kTheExportProgressCallName, operators::Params(), answer, &sink);
    const std::string reading = sink.take();
    reading_export_progress_ = false;
    if (status != operators::CallStatus::Ran || !answer.ok)
        return;
    json::Value fields;
    std::string parse_problem;
    if (!json::parse(reading, &fields, &parse_problem) || !fields.is_object())
        return;
    const auto field = [&fields](const char *name) -> const json::Value * { return fields.find(name); };
    const auto truth_of = [&field](const char *name) {
        const json::Value *one = field(name);
        return one != nullptr && one->is_bool() && one->boolean;
    };
    const auto integer_of = [&field](const char *name) -> long long {
        const json::Value *one = field(name);
        return one != nullptr && one->is_number() ? one->integer : 0;
    };
    const auto text_of = [&field](const char *name) -> std::string {
        const json::Value *one = field(name);
        return one != nullptr && one->is_string() ? one->text : std::string();
    };
    const bool running = truth_of("running");
    //   The first read is the one that decides whether this export is shown at all: a call the door refused never
    //   started a bake, and an export that had already ended before this read leaves no popup behind.
    if (!export_visible_ && !running)
        return;
    export_visible_ = true;
    export_running_ = running;
    export_frames_ = integer_of("frames");
    export_total_ = integer_of("frame_total");
    export_landed_ = integer_of("products_landed");
    export_wanted_ = integer_of("products_wanted");
    export_bytes_ = 0;
    if (const json::Value *products = field("products"); products != nullptr && products->is_array()) {
        for (const json::Value &one : products->array) {
            if (const json::Value *bytes = one.find("bytes"); bytes != nullptr && bytes->is_number())
                export_bytes_ += bytes->integer;
        }
    }
    export_problem_ = text_of("problem");
    emit export_popup_changed();
    if (running)
        export_poll_->start();
    else
        export_poll_->stop();
}

}
}
