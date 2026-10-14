#include <QtCore/QByteArray>
#include <QtCore/QElapsedTimer>
#include <QtCore/QEventLoop>
#include <QtCore/QSize>
#include <QtCore/QString>
#include <QtCore/QTimer>
#include <QtCore/qglobal.h>
#include <QtGui/QGuiApplication>
#include <QtWidgets/QApplication>
#include <QtWidgets/QLabel>
#include <QtWidgets/QMainWindow>
#include <QtWidgets/QProgressBar>
#include <QtWidgets/QStatusBar>
#include <QtWidgets/QToolButton>
#include <QtWidgets/QVBoxLayout>
#include <QtWidgets/QWidget>

#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

#include "cli/api_json.h"        // --api-json 的正文只有一处渲染（与命令行那个程序同一份）
#include "cli/embedded_python.h"
#include "gui/control_port.h"
#include "session/digest_sources.h"
#include "gui/entries.h"
#include "gui/gizmo_cli.h"
#include "gui/i18n.h"
#include "gui/screenshot.h"
#include "gui/session_executor.h"   // not_implemented_text：那一条菜单项还没实现时的那一句（界面层的话）
#include "gui/timeline_cli.h"
#include "gui/viewport.h"
#include "gui/viewport_cli.h"
#include "gui/shell.h"
#include "gui/timeline_panel.h"
#include "gui/usage_text.h"
#include "report/digest.h"
#include "physics/physics_profile.h"

//   窗口怎么被建起来（以及控制端口那一句"先于窗口的决定"），入口声明表怎么渲染帮助、怎么按
//   switch 分派到各自的实现。

#include "gui/main_internal.h"

using namespace mmdm::gui::main_detail;

namespace mmdm {
namespace gui {
namespace main_detail {
//   控制端口：GUI 一启动就开一个（默认开，两个显式开关：--port <n> / --no-port，
//   外加便携数据目录里那个偏好开关）。开不开是**先于窗口**的一个决定：偏好开关认不出来时
//   什么都不做（连窗口都不建），因为「拒绝 = 什么都没做」。
int runWindow(int argc, char** argv, const mmdm::gui::ControlPortRequest& port_request)
{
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
    //   报出点之二：stdout **一行**（端口号、绑定地址、三条限额、端口文件、为什么是这个开关）。
    std::fputs((started.report_line + "\n").c_str(), stdout);
    std::fflush(stdout);

    const int code = app.exec();
    port.stop();
    return code;
}
}  // namespace main_detail
}  // namespace gui
}  // namespace mmdm

namespace {
//   新形态 "mmdm_gui <entry> --key value"：参数先按**声明**收（没声明的一律点名拒绝），参数表是
//   解析期的事，于是拒绝 = 什么都没做（退出码问注册表那一份映射要）。截图尺寸的判定仍走
//   parse_screenshot_size —— 那是唯一一份尺寸校验，新旧两种拼写共用它。
bool screenshot_request_from(const mmdm::gui::EntryArgs& args, mmdm::gui::ScreenshotRequest* request,
                             std::string* message)
{
    request->path = QString::fromStdString(args.value("output"));
    const std::string size = args.value("size");
    if (size.empty()) return true;
    QString why;
    if (mmdm::gui::parse_screenshot_size(QString::fromStdString(size), &request->width, &request->height,
                                          &why)) {
        return true;
    }
    char buffer[256];
    std::snprintf(buffer, sizeof(buffer),
                  "[FAIL] entry 'screenshot': --size %s is not a size: write it as width x height, both "
                  "sides above zero and neither wider than %d (for example %dx%d); nothing was done",
                  size.c_str(), mmdm::gui::kMaxScreenshotSide, mmdm::gui::kDefaultScreenshotWidth,
                  mmdm::gui::kDefaultScreenshotHeight);
    *message = buffer;
    return false;
}
}  // namespace

namespace mmdm {
namespace gui {
namespace main_detail {
//   一个入口的**帮助**只有这一份渲染："--help <入口>" 与 "<入口> --help" 两个拼写都走它，
//   所以那两段文本逐字相同（判据就钉这一条）。入口自己声明的一段附加段落接在参数表后面 ——
//   哪一段由这一层按入口名说（就像下面那张分派表一样：入口的行为在这一层，不在渲染器里），
//   段落的内容由**唯一的那个来源**生成，所以它与解析期的点名拒绝不可能漂成两份。
std::string render_entry_help(const mmdm::gui::Entry& entry)
{
    std::string text = mmdm::gui::entry_help_text(entry);
    if (entry.name == "window_probe") {
        // op 语法是这一族的私有词汇（合成鼠标 / 按像素拾取 / 逐行大纲…），所以它**不**进面向用户的
        // 清单，只在这条**内部**入口自己的帮助里 —— 而这一段与拒绝文本读的是同一个函数
        // （mmdm::gui::window_op_grammar()），于是「登记了没有」只有一个答案。
        text += "\nop grammar (one --op per operation, run in the order given):\n  ";
        text += mmdm::gui::window_op_grammar();
        text += "\n";
    }
    return text;
}

//   一个入口的实现只有这一份：新形态与旧拼写（--version / --self-test / --smoke-test /
//   --screenshot）都走到下面这几行。第二套业务逻辑会长出来的位置就是这张分派表，所以它
//   是 switch 而不是第二份实现。
int run_gui_entry(const mmdm::gui::Entry& entry, const std::vector<std::string>& args, int argc, char** argv)
{
    const mmdm::gui::EntryArgs parsed = mmdm::gui::parse_entry_args(entry, args, 1);
    if (parsed.refused) {
        std::fprintf(stderr, "%s\n", parsed.message.c_str());
        std::fflush(stderr);
        return parsed.exit_code;
    }
    if (parsed.help) {
        std::fputs(render_entry_help(entry).c_str(), stdout);
        std::fflush(stdout);
        return mmdm::exit_code_judged(true);
    }
    if (entry.name == "version") return printVersion();
    if (entry.name == "self_test") return runSelfTest(argc, argv);
    if (entry.name == "smoke_test") return runSmokeTest(argc, argv);
    if (entry.name == "screenshot") {
        mmdm::gui::ScreenshotRequest request;
        std::string message;
        if (!screenshot_request_from(parsed, &request, &message)) {
            std::fprintf(stderr, "%s\n", message.c_str());
            std::fflush(stderr);
            return mmdm::exit_code_refused();
        }
        return runScreenshot(request, argc, argv);
    }
    //   视口的三个形态（数据路径 / 真窗口渲染 / 后端探针）：参数已经按声明收过，这里只把取值
    //   判定接上——没声明的名字在解析期就 rc=2 了，所以这一段做不出「拒绝」以外的别的东西。
    if (entry.name == "viewport_dump" || entry.name == "viewport_render" ||
        entry.name == "rhi_probe") {
        const mmdm::gui::ViewportArgs viewport = mmdm::gui::viewport_args_from_entry(entry, parsed);
        if (viewport.refused) {
            std::fprintf(stderr, "%s\n", viewport.message.c_str());
            std::fflush(stderr);
            return viewport.exit_code;
        }
        use_offscreen_unless_overridden();
        return mmdm::gui::run_viewport_mode(viewport, argc, argv);
    }
    //   脚本入口：与时间轴那三个入口共用**一份**「会话来源」解析（同一个函数），只是拿它去
    //   开一个会话、再把一段 Python 交给那**一个**执行器（控制台与它共用）。
    //   时间轴的三个形态（数据路径 / 真窗口 / 探针）是三个入口，参数表共用「会话来源」那份
    //   参数组。参数表与「未声明就点名拒绝」在上面已经过了一遍，这里只把文本变成会话请求。
    if (entry.name == "python") {
        mmdm::gui::TimelineArgs script;
        std::string message;
        if (!mmdm::gui::timeline_args_from_entry(entry.name, parsed, &script, &message)) {
            std::fprintf(stderr, "%s\n", message.c_str());
            std::fflush(stderr);
            return mmdm::exit_code_refused();
        }
        use_offscreen_unless_overridden();
        return mmdm::gui::run_timeline_mode(script, argc, argv);
    }
    if (entry.name == "timeline_dump" || entry.name == "timeline_window" ||
        entry.name == "timeline_probe") {
        mmdm::gui::TimelineArgs timeline;
        std::string message;
        if (!mmdm::gui::timeline_args_from_entry(entry.name, parsed, &timeline, &message)) {
            std::fprintf(stderr, "%s\n", message.c_str());
            std::fflush(stderr);
            return mmdm::exit_code_refused();
        }
        use_offscreen_unless_overridden();
        return mmdm::gui::run_timeline_mode(timeline, argc, argv);
    }
    if (entry.name == "window_probe") {
        WindowProbeRequest request;
        std::string message;
        if (!window_probe_request_from(parsed, &request, &message)) {
            std::fprintf(stderr, "%s\n", message.c_str());
            std::fflush(stderr);
            return mmdm::exit_code_refused();
        }
        return runWindowProbe(request, argc, argv);
    }
    //   手柄的三个形态 = 三个入口（数据路径 / 探针 / 真窗口）：入口名**就是**形态，参数表来自
    //   那份声明。取值判定与"探针与真窗口不接数据路径操作器"那条判决都在 gizmo_cli 里做。
    if (entry.name == "gizmo_dump" || entry.name == "gizmo_probe" || entry.name == "gizmo_window") {
        mmdm::gui::GizmoArgs gizmo;
        std::string message;
        if (!mmdm::gui::gizmo_request_from(entry, parsed, &gizmo, &message)) {
            std::fprintf(stderr, "%s\n", message.c_str());
            std::fflush(stderr);
            return mmdm::exit_code_refused();
        }
        return mmdm::gui::run_gizmo_mode(gizmo, argc, argv);
    }
    // 声明里有、这里没有实现的入口：当场点名，绝不静默跑成别的东西。
    std::fprintf(stderr,
                 "[FAIL] entry '%s' is declared, but this front end has no implementation for it "
                 "(rc=%d)\n",
                 entry.name.c_str(), mmdm::exit_code_no_entry());
    std::fflush(stderr);
    return mmdm::exit_code_no_entry();
}
}  // namespace main_detail
}  // namespace gui
}  // namespace mmdm
