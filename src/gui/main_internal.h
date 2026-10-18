#ifndef MMDM_GUI_MAIN_INTERNAL_H
#define MMDM_GUI_MAIN_INTERNAL_H

//   这一层是进程入口那一族**内部**的接口：跨文件用到的那几个助手与窗口探针的请求结构。
//   它们住在 mmdm::gui::main_detail（原来是同一个编译单元的匿名命名空间），按族拆开之后
//   各自只有一处定义，别处只读这里的声明。

#include <QtWidgets/QApplication>
#include <QtWidgets/QWidget>

#include <string>
#include <vector>

#include "gui/control_port.h"
#include "gui/entries.h"
#include "gui/screenshot.h"
#include "gui/window_op_dialect.h"   // WindowOp：探针 --op 那门方言的一条请求
#include "session/app_session.h"

namespace mmdm {
namespace gui {
namespace main_detail {

// 为什么是"要上传的那批字节"而不是 viewport->uploads()：offscreen 平台插件拿不到 RHI
//   而"要上传的那批字节"是**同一条装配实现**（session/viewport_scene.h 的
struct WindowProbeRequest {
    std::vector<mmdm::gui::WindowOp> ops;   // --op 给几次就按顺序跑几次（可重复是入口自己的声明）
    bool profile_given = false;
    std::string profile;
    bool shot_requested = false;
    std::string shot_path;
};

void printUsage();
void use_offscreen_unless_overridden();
int language_clicks();
int printVersion();
int runSelfTest(int argc, char** argv);
int runSmokeTest(int argc, char** argv);
int runPythonScript(const std::string& script, const std::vector<std::string>& script_args);
int settle_layout(QApplication& app, QWidget& window);
int runScreenshot(const mmdm::gui::ScreenshotRequest& request, int argc, char** argv);
bool window_probe_request_from(const mmdm::gui::EntryArgs& args, WindowProbeRequest* request,
                               std::string* message);
int runWindowProbe(const WindowProbeRequest& args, int argc, char** argv);
int runWindow(int argc, char** argv, const mmdm::gui::ControlPortRequest& port_request);
std::string render_entry_help(const mmdm::gui::Entry& entry);
int run_gui_entry(const mmdm::gui::Entry& entry, const std::vector<std::string>& args,
                  int argc, char** argv);

}  // namespace main_detail
}  // namespace gui
}  // namespace mmdm

#endif
