#include "gui/window.h"

#include "gui/language.h"
#include "operators/answer.h"
#include "operators/operator.h"
#include "operators/param.h"
#include "operators/table.h"

#include <QtCore/QString>

#include <cstdio>
#include <string>

namespace mmdm {
namespace gui {
//   One call landed as a menu row lands it: the answer's own text, and the line the scene shows when the call refused.
//   A call that ran says the session's line, which is the one a refusal replaces.
std::string MainWindow::land_a_call(const std::string &name, const operators::Params &params) {
    operators::OperatorResult answer;
    const operators::CallStatus status = call(name, params, answer);
    return say_call(name, status, answer);
}

std::string MainWindow::say_call(const std::string &name, operators::CallStatus status,
                                 const operators::Verdict &answer) {
    std::string said = answer.ok ? last_answer_text_ : answer.error;
    if (status != operators::CallStatus::Ran) {
        said = operators::call_status_text(status, answer.ok);
        std::fprintf(stderr, "[FAIL] %s: %s\n", name.c_str(), said.c_str());
        std::fflush(stderr);
    }
    if (status != operators::CallStatus::Ran || !answer.ok)
        say(mmdm::gui::tr("toast.problem.call_failed")
                .arg(QString::fromStdString(name), QString::fromStdString(said))
                .toStdString(),
            ToastKind::Failure);
    return said;
}

void MainWindow::newProject() {
    operators::Params params;
    land_a_call("new_project", params);
}

void MainWindow::undo() { land_a_call(operators::op::undo{}); }

void MainWindow::redo() { land_a_call(operators::op::redo{}); }

//   The frame a key lands on is the one the cursor stands on: the call names it rather than leaving the door to read it.
void MainWindow::keypose() {
    operators::Params params;
    operators::put_param(params, "keypose", operators::kFrame, static_cast<long long>(host_.session().view().cursor()));
    land_a_call("keypose", params);
}

void MainWindow::stepFrame(int frames) {
    operators::Params params;
    operators::put_param(params, "step_frame", operators::kFrames, frames);
    land_a_call("step_frame", params);
}

void MainWindow::setPanel(const QString &name, bool on) {
    operators::Params params;
    const std::string panel = name.toStdString();
    operators::put_param(params, "switch_panel", operators::kPanel, panel);
    operators::put_param(params, "switch_panel", operators::kOn, on);
    land_a_call("switch_panel", params);
}

void MainWindow::setDisplay(const QString &name, bool on) {
    operators::Params params;
    operators::put_param(params, "render_display", name.toStdString(), on);
    land_a_call("render_display", params);
}

void MainWindow::setPhysics(bool on) {
    operators::Params params;
    operators::put_param(params, "_switch_physics", operators::kOn, on);
    land_a_call("_switch_physics", params);
}

void MainWindow::setAttached(bool on) {
    operators::Params params;
    operators::put_param(params, "attach_view", operators::kAttached, on);
    land_a_call("attach_view", params);
}

void MainWindow::setPreview(const QString &name) {
    operators::Params params;
    const std::string preview = name.toStdString();
    operators::put_param(params, "set_preview", operators::kName, preview);
    land_a_call("set_preview", params);
}

void MainWindow::setPlaying(bool on) {
    operators::Params params;
    operators::put_param(params, "play_pause", operators::kPlaying, on);
    land_a_call("play_pause", params);
}

void MainWindow::resetPhysics() {
    operators::Params params;
    land_a_call("reset_physics", params);
}

void MainWindow::helpUsage() {
    const QString refusal = showHelpPage(QStringLiteral("usage"));
    if (!refusal.isEmpty())
        say(refusal.toStdString(), ToastKind::Failure);
}

void MainWindow::helpAbout() {
    const QString refusal = showHelpPage(QStringLiteral("about"));
    if (!refusal.isEmpty())
        say(refusal.toStdString(), ToastKind::Failure);
}

void MainWindow::quit() {
    if (!quit_is_running_ && window_ != nullptr)
        window_->close();
}

bool MainWindow::close_goes_ahead() {
    if (quit_is_running_)
        return false;
    if (close_guard_ == nullptr)
        return true;
    quit_is_running_ = true;
    bool closes = false;
    QMetaObject::invokeMethod(close_guard_, "confirm", Qt::DirectConnection, Q_RETURN_ARG(bool, closes));
    quit_is_running_ = false;
    return closes;
}

}
}
