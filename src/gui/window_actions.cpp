#include "gui/window.h"

#include "operators/answer.h"
#include "operators/operator.h"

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
    say(status == operators::CallStatus::Ran && answer.ok ? status_text() : "failed: " + said);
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
    operators::put_param(params, "keypose", "frame", static_cast<long long>(host_.session().view().cursor()));
    land_a_call("keypose", params);
}

void MainWindow::stepFrame(int frames) {
    operators::Params params;
    operators::put_param(params, "step_frame", "frames", frames);
    land_a_call("step_frame", params);
}

void MainWindow::setPanel(const QString &name, bool on) {
    operators::Params params;
    operators::put_param(params, "switch_panel", "panel", name.toStdString());
    operators::put_param(params, "switch_panel", "on", on);
    land_a_call("switch_panel", params);
}

void MainWindow::setDisplay(const QString &name, bool on) {
    operators::Params params;
    operators::put_param(params, "render_display", display_switch_named(name.toStdString()), on);
    land_a_call("render_display", params);
}

void MainWindow::setPhysics(bool on) {
    operators::Params params;
    operators::put_param(params, "switch_physics", "on", on);
    land_a_call("switch_physics", params);
}

void MainWindow::setAttached(bool on) {
    operators::Params params;
    operators::put_param(params, "attach_view", "attached", on);
    land_a_call("attach_view", params);
}

void MainWindow::setPreview(const QString &name) {
    operators::Params params;
    operators::put_param(params, "set_preview", "name", name.toStdString());
    land_a_call("set_preview", params);
}

void MainWindow::setPlaying(bool on) {
    operators::Params params;
    operators::put_param(params, "play_pause", "playing", on);
    land_a_call("play_pause", params);
}

void MainWindow::resetPhysics() {
    operators::Params params;
    land_a_call("reset_physics", params);
}

void MainWindow::helpUsage() {
    operators::Params params;
    land_a_call("help_usage", params);
}

void MainWindow::helpAbout() {
    operators::Params params;
    land_a_call("help_about", params);
}

}
}
