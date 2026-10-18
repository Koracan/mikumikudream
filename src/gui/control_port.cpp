#include "gui/control_port.h"

#include "control/control_port.h"   // 端口核心：线 / 队列 / 信封 / 控制类 / 派发（不链 Qt 的那一半）
#include "control/control_port_declaration.h"   // 协议号 / 绑定地址 / 三条限额 / 逐 op 声明表
#include "core/app_paths.h"         // file_exists()：偏好开关那份文件在不在
#include "gui/i18n.h"
#include "gui/session_executor.h"   // WindowSessionAccess / has_a_real_window / session_state_json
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

std::string join_path(const std::string& dir, const std::string& name)
{
    if (dir.empty()) return std::string();
    if (name.empty()) return dir;
    const char last = dir.back();
    if (last == '/' || last == static_cast<char>(0x5C)) return dir + name;
    return dir + "/" + name;
}

std::string trim(const std::string& text)
{
    std::size_t begin = 0;
    std::size_t end = text.size();
    while (begin < end && (text[begin] == ' ' || text[begin] == '\t' || text[begin] == '\r' ||
                           text[begin] == '\n')) {
        ++begin;
    }
    while (end > begin && (text[end - 1] == ' ' || text[end - 1] == '\t' || text[end - 1] == '\r' ||
                           text[end - 1] == '\n')) {
        --end;
    }
    return text.substr(begin, end - begin);
}

//   把一段人话按宽度折成几行：帮助那一段有一条**行宽**判据，而这里折的是声明表里的那几句
//   （数据，长度不受这一段控制），所以折行是渲染这一侧的事。
std::vector<std::string> wrap_lines(const std::string& text, std::size_t width)
{
    std::vector<std::string> lines;
    std::string line;
    std::size_t begin = 0;
    for (;;) {
        const std::size_t space = text.find(' ', begin);
        const std::string word =
            text.substr(begin, space == std::string::npos ? std::string::npos : space - begin);
        if (!word.empty()) {
            if (!line.empty() && line.size() + 1 + word.size() > width) {
                lines.push_back(line);
                line.clear();
            }
            if (!line.empty()) line += " ";
            line += word;
        }
        if (space == std::string::npos) break;
        begin = space + 1;
    }
    if (!line.empty()) lines.push_back(line);
    if (lines.empty()) lines.push_back(std::string());
    return lines;
}

std::string data_root()
{
    return mmdm::resolve_data_dirs().root;
}

std::string port_file_path()
{
    const std::string root = data_root();
    if (root.empty()) return std::string();
    return join_path(join_path(root, "config"), control_port_published_file_name());
}

std::string preference_file_path()
{
    const std::string root = data_root();
    if (root.empty()) return std::string();
    return join_path(join_path(root, "config"), control_port_preference_file_name());
}

}  // namespace

ControlPortPreference read_control_port_preference()
{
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

// ============================ 命令行上那一个开关 ============================

ControlPortRequestParse parse_control_port_request(const std::vector<std::string>& args)
{
    ControlPortRequestParse parsed;
    for (std::size_t i = 0; i < args.size(); ++i) {
        const std::string& token = args[i];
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
            //   给两次与给拼错的名字是一类问题：第二次那个会被静默忽略，而「我以为我开了/关了」
            //   与「程序做了什么」不一致 ⇒ 点名拒绝。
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
            //   这两个 flag 只属于「不带参数 = 开窗口」那条路，所以那条路上的**任何**别的名字
            //   都是拼错的（静默忽略它，开出来的窗口与问的人想的那件事不是一回事）。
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
        char* end = nullptr;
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

// ============================ 开不开、开在几号（先于窗口的决定） ============================

ControlPortPlan plan_control_port(const ControlPortRequest& request)
{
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
        //   命令行给的端口号赢过偏好开关（「这一跑我要监听几号」是最具体的那一份意图）；
        //   --no-port 则赢过一切（它明确说这一跑不要它）。
        plan.port = request.port;
        plan.source = "command-line";
        plan.reason = "--port " + std::to_string(request.port) + " (asked for on the command line)";
    }
    return plan;
}

namespace {

//   「此刻有没有模态」读的是**活控件**：树上有没有一个顶层的、亮着的模态窗口。
//   为什么不是光问 QApplication::activeModalWidget()：offscreen 下没有真的激活，那个函数会答
//   nullptr，于是无头下这一档会被绕过去。**只有窗口线程**碰控件树：每轮取件时重算一次、存进
//   端口那一侧那个原子标志，端口线程读它（"这一条到的时候模态挡着吗"）。
bool live_modal_up()
{
    for (QWidget* widget : QApplication::topLevelWidgets()) {
        if (widget == nullptr || !widget->isVisible()) continue;
        if (widget->isModal() || widget->testAttribute(Qt::WA_ShowModal) ||
            widget->windowModality() != Qt::NonModal) {
            return true;
        }
    }
    return QApplication::activeModalWidget() != nullptr ||
           QApplication::activePopupWidget() != nullptr;
}

std::string window_readings_json(const MainWindow& window, long long polls, long long served,
                                long long dropped, bool modal)
{
    std::string out = "{";
    out += json::quote("width") + ":" + json::integer(window.width());
    out += "," + json::quote("height") + ":" + json::integer(window.height());
    out += "," + json::quote("event_polls") + ":" + json::integer(polls);
    out += "," + json::quote("served") + ":" + json::integer(served);
    out += "," + json::quote("dropped") + ":" + json::integer(dropped);
    out += "," + json::quote("modal") + ":" + std::string(modal ? "true" : "false");
    //   状态栏那两格此刻**真的印着**什么（活控件读数，不是缓存的一份）：三处报出之一在第二格。
    out += "," + json::quote("statusbar") + ":" + json::quote(window.statusbar_message().toStdString());
    out += "," + json::quote("statusbar_port") + ":" +
           json::quote(window.control_port_text().toStdString());
    out += "}";
    return out;
}

//   报出的三处之一：stdout **一行**。它由这一处生成，所以「三处是同一个数字」是结构上成立的。
std::string report_line(bool listening, const std::string& address, int port, const std::string& source,
                        const std::string& reason, const std::string& file, const std::string& warning)
{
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
    if (!warning.empty()) line += " [WARN] " + warning;
    return line;
}

}  // namespace

// ============================ 视图：窗口那一半（HostView 的实现） ============================

//   **视图**：附着在宿主上的窗口那一半（界面层那一份实现）。它就是**那个窗口** —— 窗口那几样读数、
//   模态、活控件读数、"把会话画出去"、界面层那两条问法（问一句 / 要一个路径）与前端口记录都问它。
//   脚本那条路借的**会话访问不住在这里**：它由宿主给出（control/host_session_access.h），而这一层
//   把它自己那两条能力经 HostView 那几条交给它。端口核心既不认得这个类，也不认得 Qt。
//
//   绑定在构造这一刻就建起来（它带着**这个前端**那一份会话动作宿主，surface = "control_port"），
//   而视图**只在端口起来了之后**才被造出来（见下面 start() 的顺序）—— 于是"进到取件流水的每一条
//   请求，这一份绑定都已经在会话里"这件事与搬动之前一样。
class WindowPortView final : public mmdm::HostView {
public:
    explicit WindowPortView(MainWindow& window)
        : window_(window),
          binding_(new WindowSessionAccess(&window.session(), &window, has_a_real_window(),
                                           std::string(kControlPortSurface))) {}

    std::string session_state_json() override
    {
        //   会话状态那一份的**渲染**只有一处，而且住在会话库那一侧（session/session_state_json.cpp）：
        //   端口这条路只把自己那两格交进去 —— 活会话现读、surface = "control_port"、不问证据 /
        //   外观 / 摘要。没有界面层的宿主问的是同一个函数。
        return mmdm::gui::session_state_json(window_.session(), std::string(kControlPortSurface),
                                             nullptr, nullptr, nullptr);
    }

    std::string window_readings_json(long long polls, long long served, long long dropped,
                                     bool modal) override
    {
        return mmdm::gui::window_readings_json(window_, polls, served, dropped, modal);
    }

    bool modal_is_up() override { return mmdm::gui::live_modal_up(); }

    std::string live_widgets_json() override { return window_.live_widgets_json(); }

    void show_the_session_now() override { window_.show_the_session_now(); }

    //   界面层那一层给脚本的两条能力：答复由**这一层**喂（答案队列 / 真对话框）—— 宿主那一份
    //   会话访问把问法转到这里，所以脚本问的东西与窗口自己点对话框问的东西是同一份实现。
    void ask_choice(const std::string& question, const std::vector<std::string>& options,
                    mmdm::UiAskAnswer* answer) override
    {
        if (answer != nullptr) *answer = binding_->ask_choice(question, options);
    }

    void ask_path(const std::string& kind, mmdm::UiAskAnswer* answer) override
    {
        if (answer != nullptr) *answer = binding_->ask_path(kind);
    }

    //   这一段脚本跑了这条名字：判定"哪几条点名要外观"与那一位都在绑定那一份上（它同时是抓窗口
    //   那条动作当场付掉、端口那条收尾读走的那一位）。
    void the_script_named(const std::string& operator_name) override
    {
        binding_->the_script_named(operator_name);
    }

    bool take_the_naming() override { return binding_->take_the_naming(); }

    //   端口那条 invoke 路跑一条算子：**经这个前端那一份会话访问**（窗口自己的那两件杂务就在那里，
    //   与窗口控制台 / 脚本出口 / 菜单那条路是同一处）。
    mmdm::CallStatus run_the_operator(const std::string& operator_name, const mmdm::Params& params,
                                      mmdm::OperatorResult& out, std::string* problem) override
    {
        return binding_->run_the_operator(operator_name, params, out, problem);
    }

    //   这个前端"我是谁"那一份：端口那条 Python 出口借的是**会话自己那条借条**，所以会话也得知道
    //   同一个宿主标记（要真窗口的那两条算子从上下文里取的就是它）。离屏那个空壳交的是空。
    mmdm::HostMarker* host_marker() { return binding_->as_a_host_marker(); }

private:
    MainWindow& window_;
    std::unique_ptr<WindowSessionAccess> binding_;
};

// ============================ 排水口：窗口宿主那一份（HostDrain 的实现） ============================
//
//   「谁跑队列里那条请求」在窗口这一跑里就是**窗口线程上的一个 QTimer**，每
//   control_port_poll_interval_ms() 一拍（那个间隔是端口那一份声明表里的数；**不许**每请求一个
//   定时器）。取件流水本身只有一份（端口核心那一条 drain_once），这里只负责拍节拍。
//   命令行宿主那一份将来接的是它自己的主循环。

class WindowDrain final : public mmdm::HostDrain {
public:
    void begin(mmdm::QueueDrainer& queue) override
    {
        queue_ = &queue;
        QObject::connect(&timer_, &QTimer::timeout, &timer_,
                         [this]() { if (queue_ != nullptr) queue_->drain_once(); });
        timer_.start(control_port_poll_interval_ms());
    }

    void end() override
    {
        timer_.stop();
        queue_ = nullptr;
    }

private:
    QTimer timer_;
    mmdm::QueueDrainer* queue_ = nullptr;
};

// ============================ 窗口宿主：把宿主上那一条端口接起来 ============================

struct ControlPort::Impl {
    mmdm::SessionHost* host = nullptr;   // 那一台宿主（一个进程里至多一台）
    MainWindow* window = nullptr;
    //   附着上去的视图（造它的同一步里把这一份绑定接上，并把它的动作交进会话）：端口核心问
    //   窗口那几样读数、界面层那两条问法与"把会话画出去"都问它。
    std::unique_ptr<WindowPortView> view;
    WindowDrain drain;                   // 排水口：窗口线程的定时器
    std::string file;                    // 端口文件（报出之三）：干净退出时删掉
    std::string source;
};

ControlPort::ControlPort() : impl_(new Impl()) {}

ControlPort::~ControlPort() { stop(); }

bool ControlPort::listening() const
{
    if (impl_ == nullptr || impl_->host == nullptr) return false;
    return impl_->host->port().listening();
}
int ControlPort::port() const
{
    if (impl_ == nullptr || impl_->host == nullptr) return 0;
    return impl_->host->port().port();
}
std::string ControlPort::address() const
{
    if (impl_ == nullptr || impl_->host == nullptr) return std::string();
    return impl_->host->port().address();
}
std::string ControlPort::file() const { return impl_ != nullptr ? impl_->file : std::string(); }
std::string ControlPort::source() const { return impl_ != nullptr ? impl_->source : std::string(); }
long long ControlPort::polls() const
{
    if (impl_ == nullptr || impl_->host == nullptr) return 0;
    return impl_->host->port().polls();
}
long long ControlPort::served() const
{
    if (impl_ == nullptr || impl_->host == nullptr) return 0;
    return impl_->host->port().served();
}
long long ControlPort::dropped() const
{
    if (impl_ == nullptr || impl_->host == nullptr) return 0;
    return impl_->host->port().dropped();
}
long long ControlPort::wire_polls() const
{
    if (impl_ == nullptr || impl_->host == nullptr) return 0;
    return impl_->host->port().wire_polls();
}
bool ControlPort::modal_up() const
{
    if (impl_ == nullptr || impl_->host == nullptr) return false;
    return impl_->host->port().modal_up();
}

ControlPortStart ControlPort::start(MainWindow& window, const ControlPortPlan& plan)
{
    ControlPortStart started;
    Impl& impl = *impl_;
    //   端口是**宿主**的端口，窗口是**附着**在宿主上的视图：这一处只把两者接起来。
    impl.host = &window.host();
    impl.window = &window;
    impl.source = plan.source;
    started.source = plan.source;
    started.reason = plan.reason;

    if (!plan.enabled) {
        //   关掉是**看得见**的：状态栏那一格与 stdout 那一行都说明白为什么没开。
        window.set_control_port_text(i18n::tr("status.control_port_off").arg(plan.reason.c_str()));
        started.report_line =
            report_line(false, control_port_loopback_address(), 0, plan.source, plan.reason,
                        std::string(), std::string());
        return started;
    }

    //   监听 / accept / 收 / 排队 / 写都在**端口线程**上，那些事住宿主那一半（src/control/）：
    //   这里只把它叫起来，然后等它把监听做完（拿到真的端口号或者一句具名拒绝）。
    const mmdm::PortWireStart wire = impl.host->port().start_the_wire(plan.port);
    if (wire.refused) {
        //   开不起来 = **具名拒绝**：窗口不跑、端口文件不写，进程按 rc=2 退出。
        started.refused = true;
        started.exit_code = wire.exit_code;
        started.message = wire.message;
        return started;
    }

    //   视图接上（造它的同一步里把**这一次前端**那份会话访问建起来：它是这个前端"谁在问"那一格、
    //   窗口自己的那两件杂务、以及"这一段脚本点了名"那一位），**再**把取件流水接上：取件流水一开始
    //   就可能有请求要答，而那些读数只能在窗口线程上、经这个视图取。端口那条 invoke 路与脚本那条路
    //   看到的同一个前端，就是这一份（宿主那一份会话访问把它整份转过来）。
    impl.view.reset(new WindowPortView(window));
    //   会话也得知同这一份"我是谁"：端口那条 Python 出口借的是**会话自己那条借条**，而那条借条里
    //   那两格（宿主标记 / 谁在问）就是这一份 —— 于是抓窗口那一条在脚本里与在 run_operator 里
    //   看到的是同一个前端。
    impl.host->session().use_the_host(impl.view->host_marker(),
                                      std::string(kControlPortSurface));
    impl.host->attach_the_view(*impl.view);

    //   一个**中心取件流水**（排水口，窗口宿主那一份）：窗口线程每轮重算一次「有没有模态」并最多
    //   取一条请求执行。执行与响应组装都留在这条线程上（那两件事读的是活会话与活控件）。
    impl.drain.begin(impl.host->port());

    // ---- 端口文件（报出之二）：便携数据目录里那份 JSON，干净退出时删掉 ----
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
    started.report_line =
        report_line(true, wire.address, wire.port, plan.source, plan.reason, impl.file, warning);

    // ---- 状态栏那一格（报出之一）：同一个数字，界面文案走语言目录 ----
    const std::string shown = wire.address + ":" + std::to_string(wire.port);
    window.set_control_port_text(i18n::tr("status.control_port").arg(shown.c_str()));

    //   验收注入：让"模态挡着"这个局面能被**无头**驱动（$MMDM_CONTROL_PORT_MODAL=<毫秒> ⇒ 真开一个
    //   模态对话框，它自己在这个毫秒数之后关掉 —— 无头下没有用户去按它，而"排着队的请求在对话框关掉
    //   之后跑"这件事必须判得出来）。它只负责**造出那个局面**；「有没有模态」读的是活控件树，不是
    //   这个变量。
    const char* injection = std::getenv("MMDM_CONTROL_PORT_MODAL");
    if (injection != nullptr && *injection != '\0' && std::string(injection) != "0") {
        const long long stays_up_ms = std::strtoll(injection, nullptr, 10);
        QDialog* dialog = new QDialog(&window);
        dialog->setObjectName(QString::fromUtf8("mmdm_control_port_modal"));
        dialog->setWindowTitle(QString::fromUtf8("control port busy (acceptance injection)"));
        dialog->setModal(true);
        dialog->resize(240, 120);
        dialog->show();
        //   注入的这一瞬间就得把标志立起来：端口线程可能在任何一刻读完一条请求，而第一条取件流水
        //   还要过半个轮询间隔才轮到。标志的**维护**仍然只在这条线程上（这里与取件流水那一处）。
        impl.host->port().refresh_modal();
        if (stays_up_ms > 0) {
            //   上限一小时：只为了让那个 int 不溢出（注入的是判据，不是产品行为）。
            const long long clamped = stays_up_ms > 3600000 ? 3600000 : stays_up_ms;
            QTimer::singleShot(static_cast<int>(clamped), dialog, [dialog]() { dialog->close(); });
        }
    }
    return started;
}

void ControlPort::stop()
{
    if (impl_ == nullptr) return;
    Impl& impl = *impl_;
    //   顺序与搬动之前一致：先把取件流水停掉（之后没有谁再动那条队列），再把端口线程收回来
    //   （join 之后它已经把监听、连接与 socket 库全收干净了：关连接只发生在它那一条线程上），
    //   最后收端口文件、视图（这一份绑定归它持有，交进会话的也是它）与状态栏那一格 —— 停掉之后
    //   没有谁再借会话那条借条，所以把这一份留到这一刻收是安全的。
    impl.drain.end();
    if (impl.host != nullptr) impl.host->port().stop();
    if (!impl.file.empty()) {
        std::remove(impl.file.c_str());
        impl.file.clear();
    }
    impl.view.reset();
    if (impl.window != nullptr) impl.window->set_control_port_text(QString());
    impl.window = nullptr;
}

}  // namespace gui
}  // namespace mmdm
