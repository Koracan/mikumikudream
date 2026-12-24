import mmdm.gizmo;
import mmdm.operators;
import mmdm.session;

import mmdm.text;
#include "gui/window_gesture.h"

#include "gui/platform.h"
#include "gui/scene_graph_backend.h"
#include "gui/window.h"

#include "gpu_render/viewport_rhi.h"

#include "host/control_port.h"
#include "host/control_port_declaration.h"
#include "mmdm_version.h"
import mmdm.operator_base;
#include "runtime/data_dirs.h"
#include "runtime/process_log.h"

#include <QtCore/QCoreApplication>
#include <QtCore/QTimer>
#include <QtQuick/QQuickWindow>
#include <QtWidgets/QApplication>

#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <string>
#include <string_view>

namespace mmdm {
namespace gui {

namespace {

std::string without_fail_tag(std::string text) {
    constexpr std::string_view kTag = "[FAIL] ";
    if (text.compare(0, kTag.size(), kTag) == 0)
        text.erase(0, kTag.size());
    return text;
}

struct WindowWish {
    bool given = false;
    bool none = false;
    int port = 0;
    std::vector<std::string> paths;
    std::string problem;
};

WindowWish wish_this_line_names(int argc, char **argv) {
    WindowWish wish;
    for (int at = 1; at < argc; at++) {
        const std::string token = argv[at];
        if (token == "--no-port") {
            if (wish.none || wish.given) {
                wish.problem = "--no-port came with another port flag; this run takes one";
                return wish;
            }
            wish.none = true;
            continue;
        }
        if (token != "--port") {
            if (!token.empty() && token[0] == '-') {
                wish.problem = TextBuilder()
                                   .literal("'")
                                   .literal(token)
                                   .literal("' is not an argument of this gesture (it takes --port <n>, --no-port and"
                                            " file paths)")
                                   .take();
                return wish;
            }
            wish.paths.push_back(token);
            continue;
        }
        if (at + 1 >= argc) {
            wish.problem = "--port needs a number after it (0 lets the system pick a free one)";
            return wish;
        }
        const std::string value = argv[++at];
        char *end = nullptr;
        const long number = std::strtol(value.c_str(), &end, 10);
        if (value.empty() || end == nullptr || *end != '\0' || number < 0 || number > 65535) {
            wish.problem =
                TextBuilder().literal("--port ").literal(value).literal(" is not a port number (0 to 65535)").take();
            return wish;
        }
        wish.given = true;
        wish.port = static_cast<int>(number);
    }
    return wish;
}

//   The one switch a person can leave behind: a file under the portable data root saying whether the port is on. No
//   file is a new install, and a new install has it on.
bool port_is_on(std::string *reason, std::string *source) {
    *source = "default";
    const DataDirs dirs = resolve_data_dirs();
    if (dirs.root.empty()) {
        *reason = "no data root, so the switch has nowhere to live (the port stays on)";
        return true;
    }
    const std::string path =
        TextBuilder().literal(dirs.root).literal("/config/").literal(control_port_preference_file_name()).take();
    std::ifstream input(path.c_str(), std::ios::binary);
    if (!input.good()) {
        *reason = TextBuilder()
                      .literal("no ")
                      .literal(path)
                      .literal(" (a new install: the port is on unless that file says off)")
                      .take();
        return true;
    }
    *source = "preference";
    std::string value;
    std::getline(input, value);
    while (!value.empty() &&
           (value.back() == ' ' || value.back() == '\r' || value.back() == '\n' || value.back() == '\t'))
        value.pop_back();
    if (value == "off") {
        *reason = TextBuilder().literal(path).literal(" says off").take();
        return false;
    }
    *reason = TextBuilder()
                  .literal(path)
                  .literal(" says ")
                  .literal(value.empty() ? std::string("(nothing)") : value)
                  .literal(" (the port stays on)")
                  .take();
    return true;
}

std::string published_path() {
    const DataDirs dirs = resolve_data_dirs();
    if (dirs.root.empty())
        return std::string();
    return TextBuilder().literal(dirs.root).literal("/config/").literal(control_port_published_file_name()).take();
}

bool write_published_file(const std::string &path, const PortWireStart &wire) {
    if (path.empty())
        return false;
    const std::filesystem::path parent = std::filesystem::path(path).parent_path();
    std::error_code failed;
    if (!parent.empty())
        std::filesystem::create_directories(parent, failed);
    std::ofstream output(path.c_str(), std::ios::binary | std::ios::trunc);
    if (!output.good())
        return false;
    TextBuilder body;
    body.literal("{");
    body.text("address").literal(":").text(wire.address);
    body.literal(",").text("port").literal(":").integer(wire.port);
    body.literal(",").text("pid").literal(":\"");
    body.integer(static_cast<long long>(QCoreApplication::applicationPid())).literal("\"");
    body.literal(",").text("authentication").literal(":").text("none");
    body.literal(",").text("limits").literal(":");
    write_control_port_limits(body);
    body.literal("}\n");
    output << body.take();
    output.flush();
    return output.good();
}

std::string port_line(bool listening, const PortWireStart &wire, const std::string &file, const std::string &source,
                      const std::string &reason) {
    TextBuilder line;
    line.literal("[PORT] listening=").literal(listening ? "1" : "0");
    line.literal(" address=")
        .literal(listening ? std::string_view(wire.address) : std::string_view(control_port_loopback_address()));
    line.literal(" port=").integer(listening ? wire.port : 0);
    line.literal(" pid=").integer(static_cast<long long>(QCoreApplication::applicationPid()));
    line.literal(" authentication=none limits=");
    write_control_port_limits_text(line);
    line.literal(" file=").literal(file.empty() ? std::string_view("(none)") : std::string_view(file));
    line.literal(" source=").literal(source);
    line.literal(" reason=\"").literal(reason).literal("\"");
    return line.take();
}

}

int window_runs(int argc, char **argv) {
    const WindowWish wish = wish_this_line_names(argc, argv);
    if (!wish.problem.empty()) {
        ProcessLog::instance().set_terminal(LogTerminal::Stderr);
        ProcessLog::instance().note_front_problem(
            TextBuilder().literal("mmdm_gui: ").literal(wish.problem).literal("; nothing was done").take());
        return operators::kRefused;
    }
    if (const std::string refusal = platform_refusal(); !refusal.empty()) {
        ProcessLog::instance().set_terminal(LogTerminal::Stderr);
        ProcessLog::instance().note_front_problem(refusal);
        return operators::kRefused;
    }
    use_display_unless_machine_has_none();
    //   The scene graph's backend is pinned before the first window exists: Qt on Linux would pick OpenGL, which
    //   cannot read a SPIR-V pack, and the run's own request is the only thing that may decide it. Nobody asking for
    //   one leaves the per-platform default, which is the same default the offscreen side gets.
    RhiRequest scene_graph;
    std::string scene_graph_failure;
    if (!backend_this_run_asks_for(&scene_graph, &scene_graph_failure)) {
        ProcessLog::instance().set_terminal(LogTerminal::Stderr);
        ProcessLog::instance().note_front_problem(without_fail_tag(scene_graph_failure));
        return operators::kRefused;
    }
    //   A backend the platform named here cannot bring up is not pinned: Qt's scene graph ends the process when it is
    //   asked for a Vulkan device that the headless plugin has no instance for, and a run that dies has no answer to
    //   give. Asking costs nothing and the run instead stays alive on the cpu raster.
    const bool vulkan_stands =
        scene_graph.backend != RhiBackend::Vulkan || the_named_platform_hands_out_a_vulkan_instance();
    if (!vulkan_stands) {
        ProcessLog::instance().note_front_warning(
            "mmdm_gui: this platform hands out no Vulkan instance, so no graphics device is pinned: the run is born on"
            " the cpu raster and every frame that names a device is answered with the reason");
    }
    QQuickWindow::setGraphicsApi(vulkan_stands ? scene_graph_api_of(scene_graph.backend) : QSGRendererInterface::Null);

    qInstallMessageHandler(&MainWindow::print_qt_message);
    QApplication app(argc, argv);
    QCoreApplication::setApplicationName("MikuMikuDream");
    QCoreApplication::setApplicationVersion(MMDM_VERSION);

    MainWindow window;
    app.processEvents();
    if (!wish.paths.empty())
        window.open_paths(wish.paths);

    std::string reason;
    std::string source;
    bool port_on = port_is_on(&reason, &source);
    if (wish.none) {
        port_on = false;
        source = "command-line";
        reason = "--no-port turned it off for this run";
    } else if (wish.given) {
        source = "command-line";
        reason = TextBuilder().literal("--port ").integer(wish.port).literal(" (asked for on the command line)").take();
    }
    ControlPort port(window);
    PortWireStart wire;
    std::string file;
    if (port_on) {
        wire = port.start_wire(wish.given ? wish.port : 0);
        if (wire.refused) {
            ProcessLog::instance().set_terminal(LogTerminal::Stderr);
            ProcessLog::instance().note_front_problem(without_fail_tag(wire.message));
            return wire.exit_code;
        }
        file = published_path();
        if (!file.empty() && !write_published_file(file, wire)) {
            ProcessLog::instance().note_front_warning(
                TextBuilder()
                    .literal("the port file ")
                    .literal(file)
                    .literal(" could not be written: this window answers on the loopback address, but a later gesture"
                             " cannot find the number it answers on")
                    .take());
        }
    }
    window.note_control_port(wire.port);
    const std::string line = port_line(port_on, wire, file, source, reason);
    std::fprintf(stdout, "%s\n", line.c_str());
    std::fflush(stdout);

    QTimer drain;
    QObject::connect(&drain, &QTimer::timeout, &drain, [&port]() { port.drain_once(); });
    if (port_on)
        drain.start(control_port_poll_interval_ms());
    const int code = app.exec();
    drain.stop();
    port.stop();
    if (!file.empty())
        std::remove(file.c_str());
    return code == 0 ? operators::kJudgedYes : code;
}

}
}
