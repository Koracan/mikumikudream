#include "gui/window.h"

#include "gui/language.h"

#include "io/data_sink_text.h"
#include "operators/answer.h"
#include "operators/scope.h"

#include <cstdio>
#include <memory>
#include <string>

namespace mmdm {
namespace gui {

//   One call of this window: the answer's typed values are written into a sink this scope owns, and what is left of
//   them is the text the panels and the last answer hand on. The window learns no key of any answer that way.
operators::CallStatus MainWindow::call(const std::string &name, const operators::Params &params,
                                       operators::OperatorResult &answer) {
    return call(name, params, answer, nullptr);
}

operators::CallStatus MainWindow::call(const std::string &name, const operators::Params &params,
                                       operators::OperatorResult &answer, std::string *values) {
    io::TextSink sink;
    const operators::CallStatus status = host_.call(name, params, answer, &sink);
    remember_call(name, answer, sink);
    if (values != nullptr)
        *values = last_answer_text_;
    return status;
}

void MainWindow::remember_call(const std::string &name, const operators::Verdict &answer, io::TextSink &sink) {
    last_answer_command_ = name;
    last_answer_text_ = sink.take();
    if (!answer.ok && !answer.error.empty()) {
        std::fprintf(stderr, "[FAIL] %s\n", answer.error.c_str());
        std::fflush(stderr);
    }
}

std::unique_ptr<operators::Scope> MainWindow::open_a_scope() { return host_.open_a_scope(); }

void MainWindow::command_failed(const std::string &line) {
    say(mmdm::gui::tr("toast.problem.command_line").arg(QString::fromStdString(line)).toStdString(),
        ToastKind::Failure);
}

ScriptInterpreter &MainWindow::interpreter() {
    if (interpreter_ == nullptr)
        interpreter_ = std::make_unique<ScriptInterpreter>(*this);
    return *interpreter_;
}

std::string MainWindow::run_console_line(const std::string &code) {
    if (ConsolePanel *panel = console())
        panel->echo(QString::fromStdString(code));
    const ScriptReport report = interpreter().push(code);
    if (ConsolePanel *panel = console())
        panel->set_pending(report.more, report.more ? interpreter().pending_indent() : std::string());
    std::string said;
    if (!report.more && !(report.text.empty() && report.traceback.empty()))
        said = text_of_a_report(report);
    if (ConsolePanel *panel = console(); panel != nullptr && !said.empty())
        panel->append(QString::fromStdString(said));
    return said;
}

void MainWindow::show_properties_problem(const QString &line) {
    if (properties_ != nullptr)
        properties_->show_problem(line.toStdString());
}

}
}
