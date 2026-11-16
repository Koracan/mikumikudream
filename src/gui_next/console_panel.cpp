#include "gui_next/console_panel.h"

#include "gui_next/language.h"

#include <QtCore/QString>

namespace mmdm {
namespace gui {

const char *const ConsolePanel::kDockName = "mmdm_dock_console";
const char *const ConsolePanel::kOutputName = "mmdm_console_output";
const char *const ConsolePanel::kInputName = "mmdm_console_input";
const char *const ConsolePanel::kRunName = "mmdm_console_run";
const char *const ConsolePanel::kPromptName = "mmdm_console_prompt";

ConsolePanel::ConsolePanel(QObject *parent) : QObject(parent) {}

QString ConsolePanel::prompt_text() const { return QString::fromUtf8(">>>"); }

QString ConsolePanel::hint_text() const { return mmdm::gui::tr("console.hint"); }

QString ConsolePanel::run_label() const { return mmdm::gui::tr("console.run"); }

void ConsolePanel::set_line_entered(std::function<void(const std::string &)> callback) {
    line_entered_ = std::move(callback);
}

void ConsolePanel::hand_the_typed_line_over(const QString &code) {
    if (code.trimmed().isEmpty())
        return;
    ++lines_;
    if (line_entered_)
        line_entered_(code.toStdString());
}

void ConsolePanel::set_visible(bool on) {
    if (visible_ == on)
        return;
    visible_ = on;
}

void ConsolePanel::append(const QString &line) {
    if (!output_.empty())
        output_ += "\n";
    output_ += line.toStdString();
    emit output_changed();
}

std::string ConsolePanel::output_text() const { return output_; }

void ConsolePanel::retranslate() { emit language_changed(); }

}
}
