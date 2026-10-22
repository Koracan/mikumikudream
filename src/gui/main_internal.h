#ifndef MMDM_GUI_MAIN_INTERNAL_H
#define MMDM_GUI_MAIN_INTERNAL_H

#include <QtWidgets/QApplication>
#include <QtWidgets/QWidget>

#include <string>
#include <vector>

#include "gui/control_port.h"
#include "gui/entries.h"
#include "gui/screenshot.h"
#include "gui/window_op_dialect.h"
#include "session/app_session.h"

namespace mmdm {
namespace gui {
namespace main_detail {

struct WindowProbeRequest {
    std::vector<mmdm::gui::WindowOp> ops;
    bool profile_given = false;
    std::string profile;
    bool shot_requested = false;
    std::string shot_path;
    //  另一种输入：一个 Python 文件（只收文件，不收内联源码），经窗口那一条 Python 出口驱动同一扇窗口。
    bool script_given = false;
    std::string script_path;
    std::string script_source;
};

void printUsage();
int language_clicks();
int printVersion();
int runSelfTest(int argc, char **argv);
int runSmokeTest(int argc, char **argv);
int runPythonScript(const std::string &script, const std::vector<std::string> &script_args);
int settle_layout(QApplication &app, QWidget &window);
int runScreenshot(const mmdm::gui::ScreenshotRequest &request, int argc, char **argv);
bool window_probe_request_from(const mmdm::gui::EntryArgs &args, WindowProbeRequest *request, std::string *message);
int runWindowProbe(const WindowProbeRequest &args, int argc, char **argv);
int runWindow(int argc, char **argv, const mmdm::gui::ControlPortRequest &port_request);
std::string render_entry_help(const mmdm::gui::Entry &entry);
int run_gui_entry(const mmdm::gui::Entry &entry, const std::vector<std::string> &args, int argc, char **argv);

}
}
}

#endif
