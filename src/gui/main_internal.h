#ifndef MMDM_GUI_MAIN_INTERNAL_H
#define MMDM_GUI_MAIN_INTERNAL_H

#include <QtWidgets/QApplication>
#include <QtWidgets/QWidget>

#include <cstddef>

#include "gui/control_port.h"
#include "gui/python_command.h"
#include "session/app_session.h"

namespace mmdm {
namespace gui {

class MainWindow;

namespace main_detail {

int language_clicks();
int printVersion();
int runSelfTest(int argc, char **argv);
int runSmokeTest(int argc, char **argv);
int settle_layout(QApplication &app, QWidget &window);
//  帮助那一行证据：正文、面板、状态行三处说的是同一份，外加那张三行的判定表。
void print_help_evidence(const mmdm::gui::MainWindow &window, std::size_t index,
                         const mmdm::session::AppOutcome &outcome);
int runWindowScript(const WindowScriptRequest &args, int argc, char **argv);
int runWindow(int argc, char **argv, const mmdm::gui::ControlPortRequest &port_request);

}
}
}

#endif
