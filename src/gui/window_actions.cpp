import mmdm.gizmo;
import mmdm.operator_values;
import mmdm.session;

#include "gui/window.h"

#include "gui/language.h"
import mmdm.operator_base;
import mmdm.operators;

#include <QtCore/QString>

#include <cstdio>
#include <string>

namespace mmdm {
namespace gui {
std::string MainWindow::say_call(operators::OperatorId id, const operators::Error &error) {
    if (!error)
        return std::string();
    say(mmdm::gui::tr("toast.problem.call_failed")
            .arg(QString::fromStdString(std::string(operators::name_of(id))), QString::fromStdString(*error))
            .toStdString(),
        ToastKind::Failure);
    return *error;
}

void MainWindow::newProject() { (void)land_a_call(operators::op::new_project{}); }

void MainWindow::undo() { land_a_call(operators::op::undo{}); }

void MainWindow::redo() { land_a_call(operators::op::redo{}); }

//   The frame a key lands on is the one the cursor stands on: the call names it rather than leaving the door to read it.
void MainWindow::keypose() {
    (void)land_a_call(operators::op::keypose{.frame = static_cast<long long>(host_.session().view().cursor())});
}

void MainWindow::stepFrame(int frames) {
    (void)land_a_call(operators::op::step_frame{.frames = static_cast<long long>(frames)});
}

void MainWindow::setPanel(const QString &name, bool on) {
    const std::string panel = name.toStdString();
    (void)land_a_call(operators::op::switch_panel{.panel = panel, .on = on});
}

void MainWindow::setDisplay(const QString &name, bool on) {
    const std::string field = name.toStdString();
    operators::op::render_display args{};
    if (field == "gizmo")
        args.gizmo = operators::Optional<bool>(on);
    else if (field == "grid")
        args.grid = operators::Optional<bool>(on);
    else if (field == "axes")
        args.axes = operators::Optional<bool>(on);
    else if (field == "overlay")
        args.overlay = operators::Optional<bool>(on);
    (void)land_a_call(args);
}

void MainWindow::setPhysics(bool on) { (void)land_a_call(operators::op::_switch_physics{.on = on}); }

void MainWindow::setAttached(bool on) { (void)land_a_call(operators::op::attach_view{.attached = on}); }

void MainWindow::setPreview(const QString &name) {
    const std::string preview = name.toStdString();
    (void)land_a_call(operators::op::set_preview{.name = preview});
}

void MainWindow::setPlaying(bool on) { (void)land_a_call(operators::op::play_pause{.playing = on}); }

void MainWindow::resetPhysics() { (void)land_a_call(operators::op::reset_physics{}); }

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
