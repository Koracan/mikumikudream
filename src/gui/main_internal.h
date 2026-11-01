#ifndef MMDM_GUI_MAIN_INTERNAL_H
#define MMDM_GUI_MAIN_INTERNAL_H

#include <QtWidgets/QApplication>
#include <QtWidgets/QWidget>

#include <string>
#include <vector>

#include "gui/control_port.h"
#include "gui/entries.h"
#include "gui/screenshot.h"
#include "session/app_session.h"
#include "session/timeline.h"

namespace mmdm {
namespace gui {
namespace main_detail {

struct WindowScriptRequest {
    bool profile_given = false;
    std::string profile;
    bool shot_requested = false;
    std::string shot_path;
    //  唯一输入：一个 Python 文件（只收文件，不收内联源码），经窗口那一条 Python 出口驱动同一扇窗口。
    bool script_given = false;
    std::string script_path;
    std::string script_source;
    //  会话来源那一组参数（--project-load 与它的伙伴）：给了就先开好会话，再跑脚本。
    mmdm::session::TimelineRequest session_request;
    //  --model / --motion 是两次调用的组合里的那两份文件：先开会话，再把它们各自走自己的门。
    mmdm::session::SessionFiles files;
    bool frame_given = false;
    int frame_hint = 0;
};

void printUsage();
int language_clicks();
int printVersion();
int runSelfTest(int argc, char **argv);
int runSmokeTest(int argc, char **argv);
int runPythonScript(const std::string &script, const std::vector<std::string> &script_args);
int settle_layout(QApplication &app, QWidget &window);
int runScreenshot(const mmdm::gui::ScreenshotRequest &request, int argc, char **argv);
bool window_script_request_from(const std::string &entry_name, const mmdm::gui::EntryArgs &args,
                                WindowScriptRequest *request, std::string *message);
int runWindowScript(const WindowScriptRequest &args, int argc, char **argv);
int runWindow(int argc, char **argv, const mmdm::gui::ControlPortRequest &port_request);
std::string render_entry_help(const mmdm::gui::Entry &entry);
int run_gui_entry(const mmdm::gui::Entry &entry, const std::vector<std::string> &args, int argc, char **argv);

}
}
}

#endif
