#include "gui/control_port.h"
#include "core/env.h"

#include "control/control_port.h"
#include "control/control_port_declaration.h"
#include "core/app_paths.h"
#include "gui/i18n.h"
#include "gui/interface_layer_operators.h"
#include "gui/interface_reading_operators.h"
#include "gui/session_executor.h"
#include "gui/shell.h"
#include "io/json_writer.h"
#include "runtime/data_dirs.h"

#include <QtCore/QCoreApplication>
#include <QtCore/QTimer>
#include <QtGui/QGuiApplication>
#include <QtWidgets/QApplication>
#include <QtWidgets/QDialog>
#include <QtWidgets/QWidget>

#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <memory>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {
namespace {

std::string join_path(const std::string &dir, const std::string &name) {
    if (dir.empty())
        return std::string();
    if (name.empty())
        return dir;
    const char last = dir.back();
    if (last == '/' || last == static_cast<char>(0x5C))
        return dir + name;
    return dir + "/" + name;
}

std::string trim(const std::string &text) {
    std::size_t begin = 0;
    std::size_t end = text.size();
    while (begin < end && (text[begin] == ' ' || text[begin] == '\t' || text[begin] == '\r' || text[begin] == '\n')) {
        ++begin;
    }
    while (end > begin &&
           (text[end - 1] == ' ' || text[end - 1] == '\t' || text[end - 1] == '\r' || text[end - 1] == '\n')) {
        --end;
    }
    return text.substr(begin, end - begin);
}

std::vector<std::string> wrap_lines(const std::string &text, std::size_t width) {
    std::vector<std::string> lines;
    std::string line;
    std::size_t begin = 0;
    for (;;) {
        const std::size_t space = text.find(' ', begin);
        const std::string word = text.substr(begin, space == std::string::npos ? std::string::npos : space - begin);
        if (!word.empty()) {
            if (!line.empty() && line.size() + 1 + word.size() > width) {
                lines.push_back(line);
                line.clear();
            }
            if (!line.empty())
                line += " ";
            line += word;
        }
        if (space == std::string::npos)
            break;
        begin = space + 1;
    }
    if (!line.empty())
        lines.push_back(line);
    if (lines.empty())
        lines.push_back(std::string());
    return lines;
}

std::string data_root() { return mmdm::resolve_data_dirs().root; }

std::string port_file_path() {
    const std::string root = data_root();
    if (root.empty())
        return std::string();
    return join_path(join_path(root, "config"), control_port_published_file_name());
}

std::string preference_file_path() {
    const std::string root = data_root();
    if (root.empty())
        return std::string();
    return join_path(join_path(root, "config"), control_port_preference_file_name());
}

}

ControlPortPreference read_control_port_preference() {
    ControlPortPreference preference;
    const std::string path = preference_file_path();
    preference.source = "default";
    if (path.empty()) {
        preference.reason = "no portable data root, so the preference switch has nowhere to live "
                            "(the port stays on)";
        return preference;
    }
    if (!mmdm::file_exists(path)) {
        preference.reason = "no " + path + " (a new install: the port is on unless you turn it off)";
        return preference;
    }
    std::ifstream input(path.c_str(), std::ios::binary);
    if (!input.good()) {
        preference.refused = true;
        preference.message = "[FAIL] the control port preference " + path +
                             " cannot be read (it exists but opening it failed); nothing was done";
        return preference;
    }
    std::string text;
    std::getline(input, text);
    const std::string value = trim(text);
    preference.source = "preference";
    if (value == "on") {
        preference.enabled = true;
        preference.reason = path + " says on";
        return preference;
    }
    if (value == "off") {
        preference.enabled = false;
        preference.reason = path + " says off";
        return preference;
    }
    preference.refused = true;
    preference.message = "[FAIL] the control port preference " + path + " holds '" + value +
                         "', which is neither on nor off (those two are the only values); "
                         "nothing was done - put on or off in that file, or delete it for the default";
    return preference;
}

ControlPortRequestParse parse_control_port_request(const std::vector<std::string> &args) {
    ControlPortRequestParse parsed;
    for (std::size_t i = 0; i < args.size(); ++i) {
        const std::string &token = args[i];
        std::string key = token;
        std::string value;
        bool value_in_token = false;
        if (token.compare(0, 2, "--") == 0) {
            const std::size_t eq = token.find('=');
            if (eq != std::string::npos) {
                key = token.substr(0, eq);
                value = token.substr(eq + 1);
                value_in_token = true;
            }
        }
        if (key == "--no-port") {
            if (parsed.request.no_port || parsed.request.port_given) {
                parsed.refused = true;
                parsed.exit_code = mmdm::exit_code_refused();
                parsed.message = "[FAIL] entry 'window' got --no-port twice (it takes this global flag "
                                 "once); nothing was done";
                return parsed;
            }
            parsed.request.no_port = true;
            continue;
        }
        if (key != "--port") {
            parsed.refused = true;
            parsed.exit_code = mmdm::exit_code_refused();
            parsed.message = "[FAIL] entry 'window' has no global flag named '" + token +
                             "' (this front end takes --port <n> and --no-port here; the rest of "
                             "its arguments would be silently ignored, so they are refused); nothing "
                             "was done";
            return parsed;
        }
        if (!value_in_token) {
            if (i + 1 >= args.size()) {
                parsed.refused = true;
                parsed.exit_code = mmdm::exit_code_refused();
                parsed.message = "[FAIL] entry 'window' --port needs a port number after it "
                                 "(--port 0 lets the system pick a free one; nothing was done)";
                return parsed;
            }
            value = args[++i];
        }
        char *end = nullptr;
        const long number = std::strtol(value.c_str(), &end, 10);
        if (value.empty() || end == nullptr || *end != '\0' || number < 0 || number > 65535) {
            parsed.refused = true;
            parsed.exit_code = mmdm::exit_code_refused();
            parsed.message = "[FAIL] entry 'window' --port " + value +
                             " is not a port number (0 to 65535, 0 lets the system pick a free "
                             "one); nothing was done";
            return parsed;
        }
        if (parsed.request.port_given || parsed.request.no_port) {
            parsed.refused = true;
            parsed.exit_code = mmdm::exit_code_refused();
            parsed.message = "[FAIL] entry 'window' got --port twice (it takes this global flag once); "
                             "nothing was done";
            return parsed;
        }
        parsed.request.port_given = true;
        parsed.request.port = static_cast<int>(number);
    }
    return parsed;
}

ControlPortPlan plan_control_port(const ControlPortRequest &request) {
    ControlPortPlan plan;
    if (request.no_port) {
        plan.enabled = false;
        plan.source = "command-line";
        plan.reason = "--no-port turned it off for this run";
        return plan;
    }
    const ControlPortPreference preference = read_control_port_preference();
    if (preference.refused) {
        plan.refused = true;
        plan.exit_code = mmdm::exit_code_refused();
        plan.message = preference.message;
        return plan;
    }
    plan.enabled = preference.enabled;
    plan.source = preference.source;
    plan.reason = preference.reason;
    if (request.port_given) {
        plan.port = request.port;
        plan.source = "command-line";
        plan.reason = "--port " + std::to_string(request.port) + " (asked for on the command line)";
    }
    return plan;
}

namespace {

bool live_modal_up() {
    for (QWidget *widget : QApplication::topLevelWidgets()) {
        if (widget == nullptr || !widget->isVisible())
            continue;
        if (widget->isModal() || widget->testAttribute(Qt::WA_ShowModal) || widget->windowModality() != Qt::NonModal) {
            return true;
        }
    }
    return QApplication::activeModalWidget() != nullptr || QApplication::activePopupWidget() != nullptr;
}

std::string window_readings_json(const MainWindow &window, long long polls, long long served, long long dropped,
                                 bool modal) {
    //   那两格几何的来源是 window 算子的答案（the_window_answer），端口自己不另量一遍。
    const TheWindowAnswer geometry = the_window_answer(window, std::string(kControlPortSurface));
    std::string out = "{";
    out += json::quote("width") + ":" + json::integer(geometry.width);
    out += "," + json::quote("height") + ":" + json::integer(geometry.height);
    out += "," + json::quote("event_polls") + ":" + json::integer(polls);
    out += "," + json::quote("served") + ":" + json::integer(served);
    out += "," + json::quote("dropped") + ":" + json::integer(dropped);
    out += "," + json::quote("modal") + ":" + std::string(modal ? "true" : "false");
    out += "," + json::quote("statusbar") + ":" + json::quote(window.statusbar_message().toStdString());
    out += "," + json::quote("statusbar_port") + ":" + json::quote(window.control_port_text().toStdString());
    out += "}";
    return out;
}

std::string report_line(bool listening, const std::string &address, int port, const std::string &source,
                        const std::string &reason, const std::string &file, const std::string &warning) {
    char pid[32];
    std::snprintf(pid, sizeof(pid), "%lld", static_cast<long long>(QCoreApplication::applicationPid()));
    std::string line = "[PORT] listening=" + std::string(listening ? "1" : "0");
    line += " address=" + address;
    line += " port=" + std::to_string(listening ? port : 0);
    line += " protocol=" + std::string(control_port_protocol());
    line += " pid=" + std::string(pid);
    line += " authentication=none";
    line += " limits=" + control_port_limits_text();
    line += " file=" + (file.empty() ? std::string("(none)") : file);
    line += " source=" + source;
    line += " reason=\"" + reason + "\"";
    if (!warning.empty())
        line += " [WARN] " + warning;
    return line;
}

}

class WindowPortView final : public mmdm::HostView {
  public:
    explicit WindowPortView(MainWindow &window)
        : window_(window), binding_(new WindowSessionAccess(&window.session(), &window, has_a_real_window(),
                                                            std::string(kControlPortSurface))) {}

    std::string session_state_json() override {
        return mmdm::gui::session_state_json(window_.session(), std::string(kControlPortSurface), nullptr, nullptr,
                                             nullptr);
    }

    std::string window_readings_json(long long polls, long long served, long long dropped, bool modal) override {
        return mmdm::gui::window_readings_json(window_, polls, served, dropped, modal);
    }

    bool modal_is_up() override { return mmdm::gui::live_modal_up(); }

    //   这一块由 widgets 算子背书：同一个 binding、同一个答案，端口不另有一份活控件读数。
    std::string live_widgets_json() override {
        mmdm::OperatorResult answer;
        std::string problem;
        binding_->run_the_operator(kWidgetsOperatorName, mmdm::Params(), answer, &problem);
        return answer.data_json;
    }

    void show_the_session_now() override { window_.show_the_session_now(); }

    void ask_choice(const std::string &question, const std::vector<std::string> &options,
                    mmdm::UiAskAnswer *answer) override {
        if (answer != nullptr)
            *answer = binding_->ask_choice(question, options);
    }

    void ask_path(const std::string &kind, mmdm::UiAskAnswer *answer) override {
        if (answer != nullptr)
            *answer = binding_->ask_path(kind);
    }

    void the_script_named(const std::string &operator_name) override { binding_->the_script_named(operator_name); }

    bool take_the_naming() override { return binding_->take_the_naming(); }

    mmdm::CallStatus run_the_operator(const std::string &operator_name, const mmdm::Params &params,
                                      mmdm::OperatorResult &out, std::string *problem) override {
        return binding_->run_the_operator(operator_name, params, out, problem);
    }

    mmdm::HostMarker *host_marker() { return binding_->as_a_host_marker(); }

  private:
    MainWindow &window_;
    std::unique_ptr<WindowSessionAccess> binding_;
};

class WindowDrain final : public mmdm::HostDrain {
  public:
    void begin(mmdm::QueueDrainer &queue) override {
        queue_ = &queue;
        QObject::connect(&timer_, &QTimer::timeout, &timer_, [this]() {
            if (queue_ != nullptr)
                queue_->drain_once();
        });
        timer_.start(control_port_poll_interval_ms());
    }

    void end() override {
        timer_.stop();
        queue_ = nullptr;
    }

  private:
    QTimer timer_;
    mmdm::QueueDrainer *queue_ = nullptr;
};

struct ControlPort::Impl {
    mmdm::SessionHost *host = nullptr;
    MainWindow *window = nullptr;
    std::unique_ptr<WindowPortView> view;
    WindowDrain drain;
    std::string file;
    std::string source;
};

ControlPort::ControlPort() : impl_(new Impl()) {}

ControlPort::~ControlPort() { stop(); }

bool ControlPort::listening() const {
    if (impl_ == nullptr || impl_->host == nullptr)
        return false;
    return impl_->host->port().listening();
}
int ControlPort::port() const {
    if (impl_ == nullptr || impl_->host == nullptr)
        return 0;
    return impl_->host->port().port();
}
std::string ControlPort::address() const {
    if (impl_ == nullptr || impl_->host == nullptr)
        return std::string();
    return impl_->host->port().address();
}
std::string ControlPort::file() const { return impl_ != nullptr ? impl_->file : std::string(); }
std::string ControlPort::source() const { return impl_ != nullptr ? impl_->source : std::string(); }
long long ControlPort::polls() const {
    if (impl_ == nullptr || impl_->host == nullptr)
        return 0;
    return impl_->host->port().polls();
}
long long ControlPort::served() const {
    if (impl_ == nullptr || impl_->host == nullptr)
        return 0;
    return impl_->host->port().served();
}
long long ControlPort::dropped() const {
    if (impl_ == nullptr || impl_->host == nullptr)
        return 0;
    return impl_->host->port().dropped();
}
long long ControlPort::wire_polls() const {
    if (impl_ == nullptr || impl_->host == nullptr)
        return 0;
    return impl_->host->port().wire_polls();
}
bool ControlPort::modal_up() const {
    if (impl_ == nullptr || impl_->host == nullptr)
        return false;
    return impl_->host->port().modal_up();
}

ControlPortStart ControlPort::start(MainWindow &window, const ControlPortPlan &plan) {
    ControlPortStart started;
    Impl &impl = *impl_;
    impl.host = &window.host();
    impl.window = &window;
    impl.source = plan.source;
    started.source = plan.source;
    started.reason = plan.reason;

    if (!plan.enabled) {
        window.set_control_port_text(i18n::tr("status.control_port_off").arg(plan.reason.c_str()));
        started.report_line = report_line(false, control_port_loopback_address(), 0, plan.source, plan.reason,
                                          std::string(), std::string());
        return started;
    }

    const mmdm::PortWireStart wire = impl.host->port().start_the_wire(plan.port);
    if (wire.refused) {
        started.refused = true;
        started.exit_code = wire.exit_code;
        started.message = wire.message;
        return started;
    }

    impl.view.reset(new WindowPortView(window));
    impl.host->session().use_the_host(impl.view->host_marker(), std::string(kControlPortSurface));
    impl.host->attach_the_view(*impl.view);

    impl.drain.begin(impl.host->port());

    const mmdm::DataDirs dirs = mmdm::resolve_data_dirs();
    std::string ensure_error;
    std::string warning;
    if (!mmdm::ensure_data_dirs(dirs, &ensure_error)) {
        warning = "the port file could not be placed: " + ensure_error;
    } else {
        const std::string path = port_file_path();
        char pid[32];
        std::snprintf(pid, sizeof(pid), "%lld", static_cast<long long>(QCoreApplication::applicationPid()));
        std::string body = "{";
        body += json::quote("address") + ":" + json::quote(wire.address);
        body += "," + json::quote("port") + ":" + json::integer(wire.port);
        body += "," + json::quote("protocol") + ":" + json::quote(control_port_protocol());
        body += "," + json::quote("pid") + ":" + json::quote(pid);
        body += "," + json::quote("authentication") + ":" + json::quote("none");
        body += "," + json::quote("limits") + ":" + control_port_limits_json();
        body += "}\n";
        std::ofstream output(path.c_str(), std::ios::binary | std::ios::trunc);
        if (!output.good()) {
            warning = "cannot write " + path;
        } else {
            output << body;
            output.flush();
            if (!output.good()) {
                warning = "cannot write " + path;
            } else {
                impl.file = path;
            }
        }
    }

    started.listening = true;
    started.address = wire.address;
    started.port = wire.port;
    started.file = impl.file;
    started.report_line = report_line(true, wire.address, wire.port, plan.source, plan.reason, impl.file, warning);

    const std::string shown = wire.address + ":" + std::to_string(wire.port);
    window.set_control_port_text(i18n::tr("status.control_port").arg(shown.c_str()));

    const char *injection = mmdm::environment("MMDM_CONTROL_PORT_MODAL");
    if (injection != nullptr && *injection != '\0' && std::string(injection) != "0") {
        const long long stays_up_ms = std::strtoll(injection, nullptr, 10);
        QDialog *dialog = new QDialog(&window);
        dialog->setObjectName(QString::fromUtf8("mmdm_control_port_modal"));
        dialog->setWindowTitle(QString::fromUtf8("control port busy (acceptance injection)"));
        dialog->setModal(true);
        dialog->resize(240, 120);
        dialog->show();
        impl.host->port().refresh_modal();
        if (stays_up_ms > 0) {
            const long long clamped = stays_up_ms > 3600000 ? 3600000 : stays_up_ms;
            QTimer::singleShot(static_cast<int>(clamped), dialog, [dialog]() { dialog->close(); });
        }
    }
    return started;
}

void ControlPort::stop() {
    if (impl_ == nullptr)
        return;
    Impl &impl = *impl_;
    impl.drain.end();
    if (impl.host != nullptr)
        impl.host->port().stop();
    if (!impl.file.empty()) {
        std::remove(impl.file.c_str());
        impl.file.clear();
    }
    impl.view.reset();
    if (impl.window != nullptr)
        impl.window->set_control_port_text(QString());
    impl.window = nullptr;
}

}
}
