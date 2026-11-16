#include "gui_next/window.h"

#include "host/control_port.h"
#include "host/control_port_declaration.h"
#include "io/json_writer.h"
#include "operators/answer.h"
#include "runtime/data_dirs.h"

#include <QtCore/QCoreApplication>
#include <QtCore/QTimer>
#include <QtCore/QUrl>
#include <QtCore/qlogging.h>
#include <QtGui/QGuiApplication>
#include <QtQml/QQmlApplicationEngine>
#include <QtQuickControls2/QQuickStyle>

#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <string>

namespace mmdm {
namespace gui {

namespace {

//   A window that cannot be shown has to say which line of which file it stopped on; Qt's own warnings go to the
//   debugger when there is no console, and a build machine's log is where they are needed.
void print_the_qt_message(QtMsgType, const QMessageLogContext &, const QString &text) {
    std::fprintf(stderr, "[FAIL] qt: %s\n", text.toUtf8().constData());
}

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

//   The one switch a person can leave behind: a file under the data root saying whether the port is on. No file is a
//   new install, and a new install has it on.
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

//   The port is drained on this window's own turn: one timer, one tick, one drain. This ticket has no session behind
//   the window yet, so a request is answered with a refusal by the port itself; the wire, the file and the clock are
//   the ones every later ticket keeps.
class TheDrain final {
  public:
    explicit TheDrain(ControlPort &port) : port_(port) {
        QObject::connect(&timer_, &QTimer::timeout, &timer_, [this]() { port_.drain_once(); });
    }

    void start() { timer_.start(control_port_poll_interval_ms()); }
    void stop() { timer_.stop(); }

  private:
    ControlPort &port_;
    QTimer timer_;
};

}

int the_window_runs(int argc, char **argv) {
    const PortWish wish = the_wish_this_line_names(argc, argv);
    if (!wish.problem.empty()) {
        std::fprintf(stderr, "[FAIL] mmdm_gui_next: %s; nothing was done\n", wish.problem.c_str());
        std::fflush(stderr);
        return operators::kRefused;
    }

    qInstallMessageHandler(print_the_qt_message);
    QGuiApplication app(argc, argv);
    QCoreApplication::setApplicationName("MikuMikuDream");
    QCoreApplication::setApplicationVersion(MMDM_VERSION);
    QQuickStyle::setStyle("Fusion");

    QQmlApplicationEngine engine;
    engine.load(QUrl(QStringLiteral("qrc:/qml/Main.qml")));
    if (engine.rootObjects().isEmpty()) {
        std::fprintf(stderr,
                     "[FAIL] mmdm_gui_next: the QML scene did not load from the executable's own resources (the qml/"
                     " modules this window imports are under the Qt install's qml/ directory); nothing was shown\n");
        std::fflush(stderr);
        return operators::kRefused;
    }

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
    PortWireStart wire;
    std::string file;
    if (port_is_on) {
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

    TheDrain drain(port);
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
