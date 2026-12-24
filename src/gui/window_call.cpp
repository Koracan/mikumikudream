import mmdm.gizmo;
import mmdm.operator_values;
import mmdm.session;

#include "gui/window.h"

#include "gui/language.h"

import mmdm.operator_base;
import mmdm.operators;

#include <memory>
#include <string>

namespace mmdm {
namespace gui {

void MainWindow::remember_call(operators::OperatorId id, const operators::Error &error) {
    last_answer_command_ = id;
    (void)error;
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

void MainWindow::show_properties_problem(const QString &line) {
    if (properties_ != nullptr)
        properties_->show_problem(line.toStdString());
}

}
}
