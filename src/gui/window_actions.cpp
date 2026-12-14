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
namespace {

//   The display switches are the operator's own names, except the one the menu row and its cell call bones: the overlay
//   layer is the switch that row turns.
std::string display_switch_named(const std::string &name) { return name == "bones" ? "overlay" : name; }

}

//   One call landed as a menu row lands it: the answer's own text, and the line the scene shows when the call refused.
//   A call that ran says the session's line, which is the one a refusal replaces.
std::string MainWindow::land_a_call(const std::string &name, const operators::Params &params) {
    operators::OperatorResult answer;
    const operators::CallStatus status = call(name, params, answer);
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

void MainWindow::undo() {
    operators::Params params;
    land_a_call("undo", params);
}

void MainWindow::redo() {
    operators::Params params;
    land_a_call("redo", params);
}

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
    operators::put_param(params, "render_display", display_switch_named(name.toStdString()), on);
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

//   The script at the end of the quit road is the only thing that knows whether this session may close: it asks, it saves
//   what the answer says to save, and what it answers is what the window does. A run whose module never arrived has no
//   such script, and a module that answers no quit is broken and says so: neither leaves anything to ask, so the
//   window closes.
bool MainWindow::the_quit_script_says_close() {
    if (commands_ == nullptr)
        return true;
    bool closes = false;
    if (QMetaObject::invokeMethod(commands_, "quit", Qt::DirectConnection, Q_RETURN_ARG(bool, closes)))
        return closes;
    const std::string said = "this run's commands module answers no quit command, so a session with unsaved changes"
                             " closes without asking";
    std::fprintf(stderr, "[FAIL] %s\n", said.c_str());
    std::fflush(stderr);
    say(mmdm::gui::tr("toast.problem.quit_unanswered").toStdString(), ToastKind::Failure);
    return true;
}

void MainWindow::quit() {
    if (quit_is_running_)
        return;
    quit_is_running_ = true;
    const bool closes = the_quit_script_says_close();
    if (closes && window_ != nullptr)
        window_->close();
    quit_is_running_ = false;
}

//   The title bar's X is the File menu's quit row, and the answer it gets is the one the window applies here: the
//   window cannot be closed from inside the close event that asked (Qt drops a close asked for inside a close), so a yes
//   is this event going ahead. The close the row itself asks for arrives with the road still running, and goes ahead for
//   that reason.
bool MainWindow::close_goes_ahead() {
    if (quit_is_running_)
        return true;
    return the_quit_script_says_close();
}

}
}
