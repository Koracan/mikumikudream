#ifndef MMDM_GUI_MAIN_INTERNAL_H
#define MMDM_GUI_MAIN_INTERNAL_H

#include <QtWidgets/QApplication>
#include <QtWidgets/QWidget>

#include <cstddef>
#include <string>
#include <vector>

#include "gui/control_port.h"
#include "gui/entries.h"
#include "gui/screenshot.h"
#include "session/app_session.h"
#include "session/timeline.h"

namespace mmdm {
namespace gui {

class MainWindow;

namespace main_detail {

//  一次真实的指针输入（--pointer）：探针扮演的是那台机器，把一次按下 / 拖动 / 松开交给视口控件，
//  于是它走的是手按的那条路，不是算子那条路。
struct ThePointerRequest {
    std::string text;
    mmdm::session::ViewPointerPhase phase = mmdm::session::ViewPointerPhase::Press;
    mmdm::session::ViewPointerButton button = mmdm::session::ViewPointerButton::Left;
    float x = 0.0f;
    float y = 0.0f;
    bool shift = false;
    bool ctrl = false;
};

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
    //  脚本跑完之后交给视口控件的那几次真实输入（按给出的先后）：每一步都是一次输入，不是一次算子调用。
    std::vector<ThePointerRequest> pointers;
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
//  帮助那一行证据：正文、面板、状态行三处说的是同一份，外加那张三行的判定表。
void print_help_evidence(const mmdm::gui::MainWindow &window, std::size_t index,
                         const mmdm::session::AppOutcome &outcome);
int runWindowScript(const WindowScriptRequest &args, int argc, char **argv);
int runWindow(int argc, char **argv, const mmdm::gui::ControlPortRequest &port_request);
std::string render_entry_help(const mmdm::gui::Entry &entry);
int run_gui_entry(const mmdm::gui::Entry &entry, const std::vector<std::string> &args, int argc, char **argv);

}
}
}

#endif
