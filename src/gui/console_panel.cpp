#include "gui/console_panel.h"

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

ConsolePanel::ConsolePanel(QWidget* parent)
{
    //   面板标题与「运行」那一格都是**界面文案**：走语言目录，源码里不留中文字面量。
    //   它印在控件上的**结论**是接口文本（英文）：那是执行器给的契约，逐字钉着。
    dock_ = new QDockWidget(i18n::tr("dock.console"), parent);
    dock_->setObjectName(QString::fromUtf8("mmdm_dock_console"));

    QWidget* body = new QWidget(dock_);
    QVBoxLayout* column = new QVBoxLayout(body);
    column->setContentsMargins(4, 4, 4, 4);
    column->setSpacing(2);

    output_ = new QPlainTextEdit(body);
    output_->setObjectName(QString::fromUtf8("mmdm_console_output"));
    output_->setReadOnly(true);
    output_->setPlaceholderText(i18n::tr("console.hint"));
    column->addWidget(output_, 1);

    QWidget* row = new QWidget(body);
    QHBoxLayout* line = new QHBoxLayout(row);
    line->setContentsMargins(0, 0, 0, 0);
    QLabel* prompt = new QLabel(row);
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
    //   默认隐藏是契约：它进关键控件表，但冒烟认的是「在树上**且默认不亮**」。
    dock_->hide();

    //   连接的对象用 dock_（一个真正的 QObject）：ConsolePanel 本身不是 QObject，而 Qt 的
    //   context-object 那一重要的就是一个 QObject —— 它保证面板先死时这段 lambda 不再跑。
    QObject::connect(run_button_, &QToolButton::clicked, dock_, [this]() {
        const QString code = input_->text();
        if (code.trimmed().isEmpty()) return;
        input_->clear();
        this->run(code.toStdString());
    });
    QObject::connect(input_, &QLineEdit::returnPressed, dock_, [this]() {
        const QString code = input_->text();
        if (code.trimmed().isEmpty()) return;
        input_->clear();
        this->run(code.toStdString());
    });
}

ConsolePanel::~ConsolePanel()
{
    //   解释器在它之前就死掉了（成员按声明顺序逆序析构）：析构它会 Finalize 掉 CPython。
}

void ConsolePanel::set_target_provider(std::function<mmdm::SessionBinding*()> provider)
{
    target_provider_ = std::move(provider);
}

long long ConsolePanel::executions() const { return interpreter_.executions(); }

QString ConsolePanel::panel_text() const
{
    return output_ != nullptr ? output_->toPlainText() : QString();
}

bool ConsolePanel::visible() const { return dock_ != nullptr && dock_->isVisible(); }

void ConsolePanel::set_visible(bool on)
{
    if (dock_ == nullptr) return;
    if (on) {
        dock_->show();
    } else {
        dock_->hide();
    }
}

void ConsolePanel::retranslate()
{
    if (dock_ != nullptr) dock_->setWindowTitle(i18n::tr("dock.console"));
    if (run_button_ != nullptr) run_button_->setText(i18n::tr("console.run"));
    if (output_ != nullptr) output_->setPlaceholderText(i18n::tr("console.hint"));
    if (input_ != nullptr) input_->setPlaceholderText(i18n::tr("console.hint"));
}

void ConsolePanel::append(const QString& line) { output_->appendPlainText(line); }

mmdm::ScriptReport ConsolePanel::run(const std::string& code)
{
    //   绑一次执行的会话 → 跑 → 解绑。三步都在**执行器**之内，所以「跑一段 Python」这条路
    //   只有一条：面板的按钮、探针那条 op、命令行上的脚本入口都从这里过。
    mmdm::SessionBinding* binding = target_provider_ ? target_provider_() : nullptr;
    set_session_binding(binding);
    last_ = interpreter_.run(code);
    clear_session_binding();

    append(QString::fromUtf8((">>> " + code).c_str()));
    //   三格的意义是**一条规则**（执行器那一侧没有分支）：refusal = 那**一句**具名拒绝、text =
    //   这一段**印出来**的东西、traceback = 这段代码自己抛了才有。所以面板按「拒绝 → 文本 →
    //   traceback」依次取 —— 拒绝句读 refusal 那一格（它**不是**文本），文本读 text，崩溃的
    //   traceback 读 traceback 那一格。
    if (last_.refused) {
        //   拒绝那一行**逐字**是命令行打印的那一行（同一段文本的执行器）。
        append(QString::fromUtf8(last_.refusal.c_str()));
        append(QString::fromUtf8("[REFUSED] exit_code=") + QString::number(last_.exit_code));
    } else if (!last_.ran) {
        append(QString::fromUtf8(last_.problem.c_str()));
        append(QString::fromUtf8("[REFUSED] exit_code=") + QString::number(last_.exit_code));
    } else {
        if (!last_.text.empty()) {
            for (const QString& piece : QString::fromUtf8(last_.text.c_str()).split('\n')) {
                if (!piece.isEmpty()) append(piece);
            }
        }
        //   崩溃那一条**只在它还没印过的时候**印：text 里可能已经带着同一份 traceback（script:
        //   那一格是「这一次执行里印出来的东西」的账，崩了的那一次 traceback 也是那一段自己印的
        //   那一串的一部分）。判据是内容，不是某一次的形状。
        const QByteArray text_bytes = QByteArray::fromStdString(last_.text);
        const QByteArray crash_bytes = QByteArray::fromStdString(last_.traceback);
        const bool already_shown = !crash_bytes.isEmpty() && text_bytes.endsWith(crash_bytes);
        if (!last_.traceback.empty() && !already_shown) {
            for (const QString& piece : QString::fromUtf8(last_.traceback.c_str()).split('\n')) {
                if (!piece.isEmpty()) append(piece);
            }
        }
        //   崩了的那一次不是 OK：判过没有按那唯一一份状态到退出码的映射（0 = 判过）——
        //   拒绝 / 崩溃都是 [FAIL]，而且崩溃时退出码是 1。
        const bool judged_yes = last_.exit_code == mmdm::exit_code_judged(true);
        append(QString::fromUtf8(judged_yes ? "[OK] exit_code=" : "[FAIL] exit_code=") +
               QString::number(last_.exit_code));
    }
    return last_;
}

}  // namespace gui
}  // namespace mmdm
