#include "gui/console_panel.h"

#include "gui/closable_dock.h"
#include "gui/language.h"

#include <QtCore/QString>
#include <QtWidgets/QDockWidget>
#include <QtWidgets/QHBoxLayout>
#include <QtWidgets/QLabel>
#include <QtWidgets/QLineEdit>
#include <QtWidgets/QPlainTextEdit>
#include <QtWidgets/QToolButton>
#include <QtWidgets/QVBoxLayout>
#include <QtWidgets/QWidget>

#include <utility>

namespace mmdm {
namespace gui {

const char *const ConsolePanel::kDockName = "mmdm_dock_console";
const char *const ConsolePanel::kOutputName = "mmdm_console_output";
const char *const ConsolePanel::kInputName = "mmdm_console_input";
const char *const ConsolePanel::kRunName = "mmdm_console_run";
const char *const ConsolePanel::kPromptName = "mmdm_console_prompt";

ConsolePanel::ConsolePanel(QWidget *parent) {
    dock_ = new ClosableDock(mmdm::gui::tr("dock.console"), parent);
    dock_->setObjectName(QString::fromUtf8(kDockName));

    QWidget *body = new QWidget(dock_);
    QVBoxLayout *column = new QVBoxLayout(body);
    column->setContentsMargins(4, 4, 4, 4);
    column->setSpacing(2);

    output_ = new QPlainTextEdit(body);
    output_->setObjectName(QString::fromUtf8(kOutputName));
    output_->setReadOnly(true);
    output_->setPlaceholderText(mmdm::gui::tr("console.hint"));
    column->addWidget(output_, 1);

    QWidget *row = new QWidget(body);
    QHBoxLayout *line = new QHBoxLayout(row);
    line->setContentsMargins(0, 0, 0, 0);
    QLabel *prompt = new QLabel(row);
    prompt->setObjectName(QString::fromUtf8(kPromptName));
    prompt->setText(QString::fromUtf8(">>>"));
    line->addWidget(prompt, 0);
    input_ = new QLineEdit(row);
    input_->setObjectName(QString::fromUtf8(kInputName));
    input_->setPlaceholderText(mmdm::gui::tr("console.hint"));
    line->addWidget(input_, 1);
    run_button_ = new QToolButton(row);
    run_button_->setObjectName(QString::fromUtf8(kRunName));
    run_button_->setText(mmdm::gui::tr("console.run"));
    line->addWidget(run_button_, 0);
    column->addWidget(row, 0);

    dock_->setWidget(body);
    dock_->hide();

    QObject::connect(run_button_, &QToolButton::clicked, dock_, [this] { hand_the_typed_line_over(); });
    QObject::connect(input_, &QLineEdit::returnPressed, dock_, [this] { hand_the_typed_line_over(); });
}

void ConsolePanel::set_line_entered(std::function<void(const std::string &)> callback) {
    line_entered_ = std::move(callback);
}

void ConsolePanel::hand_the_typed_line_over() {
    if (input_ == nullptr)
        return;
    const QString code = input_->text();
    if (code.trimmed().isEmpty())
        return;
    input_->clear();
    ++lines_;
    if (line_entered_)
        line_entered_(code.toStdString());
}

void ConsolePanel::set_close_callback(std::function<void()> callback) {
    //   This panel built its own dock, so the type is the one it made: the window only ever hands a callback in.
    static_cast<ClosableDock *>(dock_)->set_close_callback(std::move(callback));
}

bool ConsolePanel::visible() const { return dock_ != nullptr && dock_->isVisible(); }

void ConsolePanel::set_visible(bool on) {
    if (dock_ == nullptr)
        return;
    if (on)
        dock_->show();
    else
        dock_->hide();
}

void ConsolePanel::append(const QString &line) {
    if (output_ != nullptr)
        output_->appendPlainText(line);
}

std::string ConsolePanel::output_text() const {
    return output_ != nullptr ? output_->toPlainText().toStdString() : std::string();
}

void ConsolePanel::retranslate() {
    if (dock_ != nullptr)
        dock_->setWindowTitle(mmdm::gui::tr("dock.console"));
    if (run_button_ != nullptr)
        run_button_->setText(mmdm::gui::tr("console.run"));
    if (output_ != nullptr)
        output_->setPlaceholderText(mmdm::gui::tr("console.hint"));
    if (input_ != nullptr)
        input_->setPlaceholderText(mmdm::gui::tr("console.hint"));
}

}
}
