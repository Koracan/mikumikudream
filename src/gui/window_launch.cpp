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

#include "cli/api_json.h"
#include "cli/embedded_python.h"
#include "gui/control_port.h"
#include "session/digest_sources.h"
#include "gui/entries.h"
#include "gui/gizmo_cli.h"
#include "gui/i18n.h"
#include "gui/platform_plugin.h"
#include "gui/screenshot.h"
#include "gui/session_executor.h"
#include "gui/timeline_cli.h"
#include "gui/viewport.h"
#include "gui/viewport_cli.h"
#include "gui/shell.h"
#include "gui/timeline_panel.h"
#include "gui/usage_text.h"
#include "report/digest.h"
#include "physics/physics_profile.h"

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
    port.stop();
    return code;
}
}
}
}

namespace {
bool screenshot_request_from(const mmdm::gui::EntryArgs &args, mmdm::gui::ScreenshotRequest *request,
                             std::string *message) {
    request->path = QString::fromStdString(args.value("output"));
    const std::string size = args.value("size");
    if (size.empty())
        return true;
    QString why;
    if (mmdm::gui::parse_screenshot_size(QString::fromStdString(size), &request->width, &request->height, &why)) {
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
}

namespace mmdm {
namespace gui {
namespace main_detail {
std::string render_entry_help(const mmdm::gui::Entry &entry) {
    std::string text = mmdm::gui::entry_help_text(entry);
    if (entry.name == "window_probe") {
        text += "\nop grammar (one --op per operation, run in the order given):\n  ";
        text += mmdm::gui::window_op_grammar();
        text += "\n";
    }
    return text;
}

int run_gui_entry(const mmdm::gui::Entry &entry, const std::vector<std::string> &args, int argc, char **argv) {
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
    if (entry.name == "version")
        return printVersion();
    if (entry.name == "self_test")
        return runSelfTest(argc, argv);
    if (entry.name == "smoke_test")
        return runSmokeTest(argc, argv);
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
    if (entry.name == "viewport_render" || entry.name == "rhi_probe") {
        const mmdm::gui::ViewportArgs viewport = mmdm::gui::viewport_args_from_entry(entry, parsed);
        if (viewport.refused) {
            std::fprintf(stderr, "%s\n", viewport.message.c_str());
            std::fflush(stderr);
            return viewport.exit_code;
        }
        use_offscreen_unless_overridden_or_stop();
        return mmdm::gui::run_viewport_mode(viewport, argc, argv);
    }
    if (entry.name == "python") {
        mmdm::gui::TimelineArgs script;
        std::string message;
        if (!mmdm::gui::timeline_args_from_entry(entry.name, parsed, &script, &message)) {
            std::fprintf(stderr, "%s\n", message.c_str());
            std::fflush(stderr);
            return mmdm::exit_code_refused();
        }
        use_offscreen_unless_overridden_or_stop();
        return mmdm::gui::run_timeline_mode(script, argc, argv);
    }
    if (entry.name == "timeline_window" || entry.name == "timeline_probe") {
        mmdm::gui::TimelineArgs timeline;
        std::string message;
        if (!mmdm::gui::timeline_args_from_entry(entry.name, parsed, &timeline, &message)) {
            std::fprintf(stderr, "%s\n", message.c_str());
            std::fflush(stderr);
            return mmdm::exit_code_refused();
        }
        use_offscreen_unless_overridden_or_stop();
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
    if (entry.name == "gizmo_probe" || entry.name == "gizmo_window") {
        mmdm::gui::GizmoArgs gizmo;
        std::string message;
        if (!mmdm::gui::gizmo_request_from(entry, parsed, &gizmo, &message)) {
            std::fprintf(stderr, "%s\n", message.c_str());
            std::fflush(stderr);
            return mmdm::exit_code_refused();
        }
        return mmdm::gui::run_gizmo_mode(gizmo, argc, argv);
    }
    std::fprintf(stderr,
                 "[FAIL] entry '%s' is declared, but this front end has no implementation for it "
                 "(rc=%d)\n",
                 entry.name.c_str(), mmdm::exit_code_no_entry());
    std::fflush(stderr);
    return mmdm::exit_code_no_entry();
}
}
}
}
