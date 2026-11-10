#include <QtCore/QString>
#include <QtWidgets/QApplication>

#include <cstdio>
#include <string>

#include "gui/control_port.h"
#include "core/log_line.h"
#include "gui/platform_plugin.h"
#include "gui/shell.h"
#include "report/digest.h"
#include "session/offscreen_session.h"

#include "gui/main_internal.h"

using namespace mmdm::gui::main_detail;

namespace mmdm {
namespace gui {
namespace main_detail {
int runWindow(int argc, char **argv, const mmdm::gui::ControlPortRequest &port_request) {
    if (const std::string refusal = mmdm::gui::platform_plugin_refusal(); !refusal.empty())
        return mmdm::gui::say_platform_refusal(refusal);

    const mmdm::gui::ControlPortPlan plan = mmdm::gui::plan_control_port(port_request);
    if (plan.refused) {
        std::fprintf(stderr, "%s\n", plan.message.c_str());
        std::fflush(stderr);
        return plan.exit_code;
    }

    QApplication app(argc, argv);
    mmdm::gui::MainWindow window;
    window.show();

    mmdm::gui::ControlPort port;
    const mmdm::gui::ControlPortStart started = port.start(window, plan);
    if (started.refused) {
        std::fprintf(stderr, "%s\n", started.message.c_str());
        std::fflush(stderr);
        return started.exit_code;
    }
    std::fputs((started.report_line + "\n").c_str(), stdout);
    std::fflush(stdout);

    const int code = app.exec();
    //   窗口这一侧的收尾：离屏设备在这里点名还回去——QApplication 还活着，而宿主比它走得晚。
    if (const std::string released = mmdm::session::let_go_of_the_offscreen_session(); !released.empty()) {
        std::fprintf(stdout, "%s\n", mmdm::log_line(mmdm::LogLevel::Ok, released).c_str());
        std::fflush(stdout);
    }
    port.stop();
    return code;
}
}
}
}
