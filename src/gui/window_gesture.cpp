#include "gui/window_gesture.h"

#include "gui/platform.h"
#include "gui/window.h"

#include "host/control_port.h"
#include "host/control_port_declaration.h"
#include "host/host_hooks.h"
#include "io/json_writer.h"
#include "operators/answer.h"
#include "operators/door.h"
#include "runtime/data_dirs.h"

#include <QtCore/QCoreApplication>
#include <QtCore/QTimer>
#include <QtGui/QGuiApplication>

#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <string>

namespace mmdm {
namespace gui {

namespace {

//   What one request means, answered here: the port owns the wire, and this window owns the session a request runs
//   on, so the two things the port cannot do itself are done by this.
class TheWindowErrands final : public PortErrands {
  public:
    explicit TheWindowErrands(host::SessionHost &the_host) : the_host_(the_host) {}

    ScriptReport run_the_code(ScriptInterpreter &the_interpreter, const std::string &code) override {
        const operators::OperatorDoor::ScriptScope the_scope = the_host_.open_a_script_scope();
        return the_interpreter.run_fresh(code);
    }

    void cancel_the_export() override {
        operators::Params no_params;
        operators::OperatorResult ignored;
        (void)the_host_.call("cancel_export", no_params, ignored);
    }

  private:
    host::SessionHost &the_host_;
};

//   The port is drained on this window's own turn: one timer, one tick, one drain. A modal that is up holds the queue
//   (a request waits for the person, exactly as a click does), so the same tick reads the window's dialog state.
class TheDrain final {
  public:
    TheDrain(ControlPort &port, host::HostView &view) : port_(port), view_(view) {
        QObject::connect(&timer_, &QTimer::timeout, &timer_, [this]() { tick(); });
    }

    void start() {
        port_.attach_the_view(&view_);
        timer_.start(control_port_poll_interval_ms());
    }
    void stop() { timer_.stop(); }

  private:
    void tick() {
        port_.refresh_modal();
        port_.drain_once();
    }

    ControlPort &port_;
    host::HostView &view_;
    QTimer timer_;
};

struct PortWish {
    bool given = false;
    bool none = false;
    int port = 0;
    std::string problem;
};

PortWish the_wish_this_line_names(int argc, char **argv) {
    PortWish wish;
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
            wish.problem = "'" + token + "' is not an argument of this gesture (it takes --port <n> and --no-port)";
            return wish;
        }
        if (at + 1 >= argc) {
            wish.problem = "--port needs a number after it (0 lets the system pick a free one)";
            return wish;
        }
        const std::string value = argv[++at];
        char *end = nullptr;
        const long number = std::strtol(value.c_str(), &end, 10);
        if (value.empty() || end == nullptr || *end != '\0' || number < 0 || number > 65535) {
            wish.problem = "--port " + value + " is not a port number (0 to 65535)";
            return wish;
        }
        wish.given = true;
        wish.port = static_cast<int>(number);
    }
    return wish;
}

//   The one switch a person can leave behind: a file under the portable data root saying whether the port is on. No
//   file is a new install, and a new install has it on.
bool the_port_is_on(std::string *reason, std::string *source) {
    *source = "default";
    const DataDirs dirs = resolve_data_dirs();
    if (dirs.root.empty()) {
        *reason = "no data root, so the switch has nowhere to live (the port stays on)";
        return true;
    }
    const std::string path = dirs.root + "/config/" + control_port_preference_file_name();
    std::ifstream input(path.c_str(), std::ios::binary);
    if (!input.good()) {
        *reason = "no " + path + " (a new install: the port is on unless that file says off)";
        return true;
    }
    *source = "preference";
    std::string value;
    std::getline(input, value);
    while (!value.empty() &&
           (value.back() == ' ' || value.back() == '\r' || value.back() == '\n' || value.back() == '\t'))
        value.pop_back();
    if (value == "off") {
        *reason = path + " says off";
        return false;
    }
    *reason = path + " says " + (value.empty() ? std::string("(nothing)") : value) + " (the port stays on)";
    return true;
}

std::string the_published_path() {
    const DataDirs dirs = resolve_data_dirs();
    if (dirs.root.empty())
        return std::string();
    return dirs.root + "/config/" + control_port_published_file_name();
}

bool write_the_published_file(const std::string &path, const PortWireStart &wire) {
    if (path.empty())
        return false;
    const std::filesystem::path parent = std::filesystem::path(path).parent_path();
    std::error_code failed;
    if (!parent.empty())
        std::filesystem::create_directories(parent, failed);
    std::ofstream output(path.c_str(), std::ios::binary | std::ios::trunc);
    if (!output.good())
        return false;
    std::string body = "{";
    body += json::quote("address") + ":" + json::quote(wire.address);
    body += "," + json::quote("port") + ":" + json::integer(wire.port);
    body += "," + json::quote("protocol") + ":" + json::quote(control_port_protocol());
    body += "," + json::quote("pid") + ":" + json::quote(std::to_string(QCoreApplication::applicationPid()));
    body += "," + json::quote("authentication") + ":" + json::quote("none");
    body += "," + json::quote("limits") + ":" + control_port_limits_json();
    body += "}\n";
    output << body;
    output.flush();
    return output.good();
}

std::string the_port_line(bool listening, const PortWireStart &wire, const std::string &file, const std::string &source,
                          const std::string &reason) {
    std::string line = "[PORT] listening=" + std::string(listening ? "1" : "0");
    line += " address=" + (listening ? wire.address : std::string(control_port_loopback_address()));
    line += " port=" + std::to_string(listening ? wire.port : 0);
    line += " protocol=" + std::string(control_port_protocol());
    line += " pid=" + std::to_string(QCoreApplication::applicationPid());
    line += " authentication=none";
    line += " limits=" + control_port_limits_text();
    line += " file=" + (file.empty() ? std::string("(none)") : file);
    line += " source=" + source;
    line += " reason=\"" + reason + "\"";
    return line;
}

}

int the_window_runs(int argc, char **argv) {
    const PortWish wish = the_wish_this_line_names(argc, argv);
    if (!wish.problem.empty()) {
        std::fprintf(stderr, "[FAIL] mmdm_gui: %s; nothing was done\n", wish.problem.c_str());
        std::fflush(stderr);
        return operators::kRefused;
    }
    if (const std::string refusal = the_platform_refusal(); !refusal.empty()) {
        std::fprintf(stderr, "%s\n", refusal.c_str());
        std::fflush(stderr);
        return operators::kRefused;
    }
    use_the_display_unless_the_machine_has_none();

    qInstallMessageHandler(&MainWindow::print_the_qt_message);
    QGuiApplication app(argc, argv);
    QCoreApplication::setApplicationName("MikuMikuDream");
    QCoreApplication::setApplicationVersion(MMDM_VERSION);

    MainWindow window;
    app.processEvents();

    std::string reason;
    std::string source;
    bool port_is_on = the_port_is_on(&reason, &source);
    if (wish.none) {
        port_is_on = false;
        source = "command-line";
        reason = "--no-port turned it off for this run";
    } else if (wish.given) {
        source = "command-line";
        reason = "--port " + std::to_string(wish.port) + " (asked for on the command line)";
    }
    ControlPort port;
    //   The errands outlive the port: the port keeps the pointer and calls it on a later turn, so an errands
    //   object scoped to the block below would be a dangling reference by the time the first request arrives.
    TheWindowErrands errands(window.host());
    PortWireStart wire;
    std::string file;
    if (port_is_on) {
        port.use_the_errands(errands);
        wire = port.start_the_wire(wish.given ? wish.port : 0);
        if (wire.refused) {
            std::fprintf(stderr, "%s\n", wire.message.c_str());
            std::fflush(stderr);
            return wire.exit_code;
        }
        file = the_published_path();
        if (!file.empty() && !write_the_published_file(file, wire)) {
            std::fprintf(stderr,
                         "[WARN] the port file %s could not be written: this window answers on the loopback address,"
                         " but a later gesture cannot find the number it answers on\n",
                         file.c_str());
            std::fflush(stderr);
        }
    }
    std::fputs((the_port_line(port_is_on, wire, file, source, reason) + "\n").c_str(), stdout);
    std::fflush(stdout);

    TheDrain drain(port, window);
    if (port_is_on)
        drain.start();
    const int code = app.exec();
    drain.stop();
    port.stop();
    if (!file.empty())
        std::remove(file.c_str());
    return code == 0 ? operators::kJudgedYes : code;
}

}
}
