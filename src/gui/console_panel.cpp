#include "gui/console_panel.h"

#include "operators/registry.h"

#include <optional>

#include "gui/i18n.h"

#include <QtCore/QStringList>
#include <QtGui/QAction>
#include <QtWidgets/QDockWidget>
#include <QtWidgets/QHBoxLayout>
#include <QtWidgets/QLabel>
#include <QtWidgets/QLineEdit>
#include <QtWidgets/QPlainTextEdit>
#include <QtWidgets/QToolButton>
#include <QtWidgets/QVBoxLayout>
#include <QtWidgets/QWidget>

namespace mmdm {
namespace gui {

namespace {

//  这段代码的前台名：与窗口那一份控制台绑定自己的名字相同（shell.cpp 建它时用的就是这一个）。
const char *const kConsoleSurface = "console";

}

ConsolePanel::ConsolePanel(QWidget *parent) : QObject(nullptr) {
    dock_ = new QDockWidget(i18n::tr("dock.console"), parent);
    dock_->setObjectName(QString::fromUtf8("mmdm_dock_console"));

    QWidget *body = new QWidget(dock_);
    QVBoxLayout *column = new QVBoxLayout(body);
    column->setContentsMargins(4, 4, 4, 4);
    column->setSpacing(2);

    output_ = new QPlainTextEdit(body);
    output_->setObjectName(QString::fromUtf8("mmdm_console_output"));
    output_->setReadOnly(true);
    output_->setPlaceholderText(i18n::tr("console.hint"));
    column->addWidget(output_, 1);

    QWidget *row = new QWidget(body);
    QHBoxLayout *line = new QHBoxLayout(row);
    line->setContentsMargins(0, 0, 0, 0);
    QLabel *prompt = new QLabel(row);
    prompt->setObjectName(QString::fromUtf8("mmdm_console_prompt"));
    prompt->setText(QString::fromUtf8(">>>"));
    line->addWidget(prompt, 0);
    input_ = new QLineEdit(row);
    input_->setObjectName(QString::fromUtf8("mmdm_console_input"));
    input_->setPlaceholderText(i18n::tr("console.hint"));
    line->addWidget(input_, 1);
    run_button_ = new QToolButton(row);
    run_button_->setObjectName(QString::fromUtf8("mmdm_console_run"));
    run_button_->setText(i18n::tr("console.run"));
    line->addWidget(run_button_, 0);
    column->addWidget(row, 0);

    dock_->setWidget(body);
    dock_->hide();

    QObject::connect(run_button_, &QToolButton::clicked, this, [this]() {
        const QString code = input_->text();
        if (code.trimmed().isEmpty())
            return;
        input_->clear();
        this->run(code.toStdString());
    });
    QObject::connect(input_, &QLineEdit::returnPressed, this, [this]() {
        const QString code = input_->text();
        if (code.trimmed().isEmpty())
            return;
        input_->clear();
        this->run(code.toStdString());
    });
}

ConsolePanel::~ConsolePanel() {}

void ConsolePanel::set_target_provider(std::function<mmdm::SessionAccess *()> provider) {
    target_provider_ = std::move(provider);
}

void ConsolePanel::set_session_provider(std::function<mmdm::Session *()> provider) {
    session_provider_ = std::move(provider);
}

long long ConsolePanel::executions() const { return interpreter_.executions(); }

QString ConsolePanel::panel_text() const { return output_ != nullptr ? output_->toPlainText() : QString(); }

bool ConsolePanel::visible() const { return dock_ != nullptr && dock_->isVisible(); }

void ConsolePanel::set_visible(bool on) {
    if (dock_ == nullptr)
        return;
    if (on) {
        dock_->show();
    } else {
        dock_->hide();
    }
}

void ConsolePanel::retranslate() {
    if (dock_ != nullptr)
        dock_->setWindowTitle(i18n::tr("dock.console"));
    if (run_button_ != nullptr)
        run_button_->setText(i18n::tr("console.run"));
    if (output_ != nullptr)
        output_->setPlaceholderText(i18n::tr("console.hint"));
    if (input_ != nullptr)
        input_->setPlaceholderText(i18n::tr("console.hint"));
}

void ConsolePanel::append(const QString &line) { output_->appendPlainText(line); }

mmdm::ScriptReport ConsolePanel::run(const std::string &code) {
    mmdm::SessionAccess *binding = target_provider_ ? target_provider_() : nullptr;
    //   这一段代码跑在别人那一层里（控制台算子从脚本里被叫到时就是如此）：里面那一层放掉之后，外面那一次的
    //   绑定自己还在（一段跑摞在另一段上），于是外面接着调算子时"谁在问"不会丢。
    //   而且外面有一层时，这段代码就跑在**那一层**上：它落的行才是"它发起的那些调用"落的行（一次调用
    //   恰好一行那条判词按这一格分自己的与内层的），换一份绑定会让外面把那些行算成自己的。用户手点控制台
    //   时外面没有那一层，行为与原来逐字节相同。
    //   但"谁在问"仍旧是控制台：脚本叫的是这条算子，是这段代码才去调那些算子。所以借出去那一份
    //   context 的前台名在这一段里临时定成"console"，跑完恢复。
    mmdm::SessionAccess *outer = mmdm::OperatorDoor::instance().the_access_of_this_script();
    const bool running_on_the_outer = outer != nullptr;
    if (running_on_the_outer)
        outer->set_the_borrowed_surface(kConsoleSurface);
    mmdm::SessionAccess *the_one_running = running_on_the_outer ? outer : binding;
    {
        //   控制台这一行是一个最外层作用域：里面那几条算子都不自己开火，这一行跑完才收敛一次。
        mmdm::Session *face = session_provider_ ? session_provider_() : nullptr;
        std::optional<mmdm::OperatorDoor::ScriptScope> the_scope;
        if (face != nullptr && the_one_running != nullptr)
            the_scope.emplace(*face, *the_one_running);
        last_ = interpreter_.run(code);
    }
    if (running_on_the_outer)
        outer->restore_the_borrowed_surface();

    append(QString::fromUtf8((">>> " + code).c_str()));
    if (last_.refused) {
        append(QString::fromUtf8(last_.refusal.c_str()));
        append(QString::fromUtf8("[REFUSED] exit_code=") + QString::number(last_.exit_code));
    } else if (!last_.ran) {
        append(QString::fromUtf8(last_.problem.c_str()));
        append(QString::fromUtf8("[REFUSED] exit_code=") + QString::number(last_.exit_code));
    } else {
        if (!last_.text.empty()) {
            for (const QString &piece : QString::fromUtf8(last_.text.c_str()).split('\n')) {
                if (!piece.isEmpty())
                    append(piece);
            }
        }
        const QByteArray text_bytes = QByteArray::fromStdString(last_.text);
        const QByteArray crash_bytes = QByteArray::fromStdString(last_.traceback);
        const bool already_shown = !crash_bytes.isEmpty() && text_bytes.endsWith(crash_bytes);
        if (!last_.traceback.empty() && !already_shown) {
            for (const QString &piece : QString::fromUtf8(last_.traceback.c_str()).split('\n')) {
                if (!piece.isEmpty())
                    append(piece);
            }
        }
        const bool judged_yes = last_.exit_code == mmdm::exit_code_judged(true);
        append(QString::fromUtf8(judged_yes ? "[OK] exit_code=" : "[FAIL] exit_code=") +
               QString::number(last_.exit_code));
    }
    return last_;
}

}
}
