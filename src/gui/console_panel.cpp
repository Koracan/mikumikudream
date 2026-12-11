#include "gui/console_panel.h"

#include <QtCore/QString>
#include <QtGui/QFontDatabase>
#include <QtGui/QGuiApplication>

namespace mmdm {
namespace gui {

const char *const ConsolePanel::kDockName = "mmdm_dock_console";
const char *const ConsolePanel::kOutputName = "mmdm_console_output";
const char *const ConsolePanel::kInputName = "mmdm_console_input";
const char *const ConsolePanel::kPromptName = "mmdm_console_prompt";

ConsolePanel::ConsolePanel(QObject *parent) : QObject(parent) {}

//   The prompt is drawn both where the line is typed and over the line once it is part of the session, so the space
//   after it belongs to the prompt and not to either reader.
QString ConsolePanel::prompt_text() const { return QString::fromUtf8(waiting_ ? "... " : ">>> "); }

//   A console is read in columns, so the session is drawn in the one font this run keeps for that: the platform's own
//   fixed font, at the size this window writes in.
QFont ConsolePanel::font() const {
    QFont fixed = QFontDatabase::systemFont(QFontDatabase::FixedFont);
    fixed.setPointSizeF(QGuiApplication::font().pointSizeF());
    return fixed;
}

void ConsolePanel::set_line_entered(std::function<void(const std::string &)> callback) {
    line_entered_ = std::move(callback);
}

void ConsolePanel::hand_typed_line_over(const QString &code) {
    //   An empty line is a line of the session only while a block is open: it is the line that closes the block.
    if (!waiting_ && code.trimmed().isEmpty())
        return;
    ++lines_;
    if (!code.trimmed().isEmpty()) {
        history_.push_back(code.toStdString());
        history_at_ = history_.size();
    }
    if (line_entered_)
        line_entered_(code.toStdString());
}

QString ConsolePanel::earlier_line() {
    if (history_at_ == 0)
        return QString();
    --history_at_;
    return QString::fromStdString(history_[history_at_]);
}

QString ConsolePanel::later_line() {
    if (history_at_ >= history_.size())
        return QString();
    ++history_at_;
    return history_at_ == history_.size() ? QString() : QString::fromStdString(history_[history_at_]);
}

void ConsolePanel::set_visible(bool on) {
    if (visible_ == on)
        return;
    visible_ = on;
}

void ConsolePanel::set_pending(bool more, const std::string &indent) {
    indent_ = more ? indent : std::string();
    if (waiting_ == more)
        return;
    waiting_ = more;
    emit prompt_changed();
}

void ConsolePanel::echo(const QString &line) { append(prompt_text() + line); }

void ConsolePanel::append(const QString &piece) {
    if (piece.isEmpty())
        return;
    if (!output_.empty() && output_.back() != '\n')
        output_.push_back('\n');
    output_ += piece.toStdString();
    emit output_changed();
}

std::string ConsolePanel::output_text() const { return output_; }

}
}
