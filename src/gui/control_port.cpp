#include "gui/control_port.h"

#include "cli/embedded_python.h"
#include "gui/app_session.h"
#include "gui/i18n.h"
#include "gui/session_executor.h"
#include "gui/shell.h"
#include "gui/timeline.h"
#include "gui/undo.h"         // EditGesture：改编辑数据的算子在**一个事务**里跑（撤销栈只在事务里收）
#include "core/app_paths.h"   // file_exists()：偏好开关那份文件在不在
#include "io/json_writer.h"
#include "operators/registry.h"
#include "report/sha256.h"
#include "runtime/data_dirs.h"

#include <QtCore/QElapsedTimer>
#include <QtCore/QTimer>
#include <QtGui/QGuiApplication>
#include <QtWidgets/QApplication>
#include <QtWidgets/QDialog>
#include <QtWidgets/QStatusBar>
#include <QtWidgets/QWidget>

#include <atomic>
#include <chrono>
#include <condition_variable>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <deque>
#include <fstream>
#include <map>
#include <memory>
#include <mutex>
#include <string>
#include <thread>
#include <utility>
#include <vector>

#ifdef _WIN32
#include <winsock2.h>
#include <ws2tcpip.h>
#else
#error "the control port is implemented for Windows only (the GUI target is built with vcvars64)"
#endif

namespace mmdm {
namespace gui {
namespace {

// ============================ 三条限额 ============================
//
//   取值照抄官方那条本机桥接（Blender MCP 的 addon.py：中心定时器每 0.05 s 抽一次命令队列、
//   每个客户端 socket 一个有限读超时 —— 那两个数在今天的官方源码里就是 0.05 与 1.0）。
//   请求大小上限与发送超时官方没有给值（它把整条 JSON 攒进 buffer，不设上限），这两条是**这里**
//   定的契约：报在 stdout 那一行、端口文件与每个响应里，判据因此能判「在用的是这一组数」。
constexpr std::size_t kMaxRequestBytes = 1024 * 1024;   // 1 MiB
constexpr int kClientTimeoutMs = 1000;                 // 客户端连上之后多久必须把请求发完
constexpr int kSendTimeoutMs = 10000;                    // 响应从排队到写完的上限
constexpr int kPollIntervalMs = 50;                     // 中心轮询的间隔（官方那个 0.05 s）
constexpr std::size_t kMaxClients = 32;                 // 同时挂着的连接数上限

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

std::string declared_field_names(const std::vector<ControlPortField>& fields)
{
    std::string out;
    for (const ControlPortField& field : fields) {
        if (!out.empty()) out += ", ";
        out += field.name;
    }
    return out;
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

long long now_ms()
{
    using namespace std::chrono;
    return duration_cast<milliseconds>(steady_clock::now().time_since_epoch()).count();
}

//   响应里那个 pid 与端口文件、启动那一行报的是同一个数（同一个进程，同一个 GetCurrentProcessId()）。
long long process_id()
{
    return static_cast<long long>(GetCurrentProcessId());
}

//   这个算子自己声明它改不改编辑数据：问的是注册表那**唯一**一份声明（mmdm --api-json 报的就是
//   它），所以这里不另建名单 —— 事务开不开、要不要重算，跟着声明走。
bool declares_edit_writes(const std::string& name)
{
    const mmdm::Operator* declaration = mmdm::Registry::instance().find(name);
    return declaration != nullptr && declaration->writes_edit_data;
}

//   「谁的」= 对端地址：这个端口**没有鉴权**，所以一条请求的身份只能是它那条连接（序号 + 地址）。
//   kill 点名它杀掉的那一条时要说出这一格。
std::string peer_name(const sockaddr_in& peer)
{
    char host[64] = {0};
    if (::inet_ntop(AF_INET, &peer.sin_addr, host, sizeof(host)) == nullptr) {
        std::snprintf(host, sizeof(host), "(unreadable address)");
    }
    return std::string(host) + ":" + std::to_string(ntohs(peer.sin_port));
}

// ============================ 声明表 ============================

const std::vector<ControlPortField>& request_fields()
{
    //   请求字段就是**协议的全部词汇**：出现表外的字段一律点名拒绝（不静默忽略）。
    static const std::vector<ControlPortField> kFields = {
        {"op", true, "which request this is: status / run_operator / run_script / widgets / kill"},
        {"operator", false, "run_operator: the operator name, the registry's (not an entry's)"},
        {"params", false, "run_operator: its parameters, named without the -- prefix; "
                         "an undeclared one is refused by the operator's own parameter table"},
        {"context", false, "execute (default, needs no interactive context) or invoke "
                           "(the session, selection and timeline cursor in this window)"},
        {"script", false, "run_script: the code to run, inline (exactly one of script / script_path)"},
        {"script_path", false, "run_script: a Python file to run instead of an inline code string"},
        {"namespace", false, "run_script: fresh (default; a new namespace per request) or "
                             "reuse (keep this port's namespace between requests)"},
    };
    return kFields;
}

const std::vector<ControlPortField>& response_fields()
{
    static const std::vector<ControlPortField> kFields = {
        {"protocol", false, "the wire protocol this response comes from"},
        {"op", false, "the request op this response answers"},
        {"context", false, "the execution context this run used"},
        {"ok", false, "it ran and judged yes"},
        {"refused", false, "it was refused: nothing was done"},
        {"exit_code", false, "the one exit-code mapping (0 judged yes / 1 judged no / 2 refused)"},
        {"status", false, "the status bits, reserved for deferred completion (see status fields)"},
        {"duration_ms", false, "how long this run took: on the window's thread, or on the wire "
                               "thread when a control-class request answered it"},
        {"text", false, "what this run printed: the operator's log lines, or the script's output"},
        {"traceback", false, "the Python traceback, when the script itself raised"},
        {"log", false, "the operator's log lines, one array element each"},
        {"outputs", false, "the products this run wrote: role / path / bytes / sha256"},
        {"state", false, "the session state read after the run (the same readings the window shows)"},
        {"window", false, "live window readings: geometry, poll counter, whether a modal is up"},
        {"refusal", false, "the one refusal line, verbatim; empty when the run was not refused"},
        {"queue", false, "the wire thread's own counters, so 'was the port still moving while the "
                         "window was busy' is a reading and not a sentence"},
        {"limits", false, "the three limits in force right now"},
        {"port", false, "the port number (also on the status bar, on stdout and in the port file)"},
        {"pid", false, "the process id of the window that owns this port (the same number the port "
                       "file and the startup line already report)"},
        {"address", false, "the address this port is bound to"},
        {"authentication", false, "always none: this port has no authentication at all"},
    };
    return kFields;
}

//   那条**按需**的只读 op（widgets）多出来的那一块：这个窗口**此刻**显示的是不是会话此刻
//   那份 —— 视口自己那份场景（帧号 / 指纹 / 实例数 / 相机矩阵）与时间轴面板自己那一份
//   （帧号 / 活范围 / 滑块），外加"那一处收尾被跑过几次"。
//
//   它是**按需**的：只有问它的那条请求的答案里有这一块，别的答案里一格都不带（它们是读数，
//   不是信封的一格 —— 塞进每一条答案就是把"读一次"变成"每一条都在读"）。
const std::vector<ControlPortField>& widget_fields()
{
    static const std::vector<ControlPortField> kFields = {
        {"handovers", true, "how many times these widgets were handed the session's current appearance"},
        {"viewport", true, "the scene the viewport widget itself holds right now: frame / fingerprint / "
                           "instances / camera_matrix_sha256"},
        {"timeline", true, "the timeline panel's own readings: has_session / frame / start_frame / "
                           "end_frame / slider_value"},
    };
    return kFields;
}

const std::vector<ControlPortField>& status_fields()
{
    static const std::vector<ControlPortField> kFields = {
        {"state", true, "finished or running: an answer only goes out once its request has run, so "
                         "finished"},
        {"complete", true, "the result in this response is the whole result"},
        {"deferred", true, "reserved: true when the work continues after this response "
                           "(deferred completion is not implemented in this version)"},
    };
    return kFields;
}

const std::vector<ControlPortField>& limit_fields()
{
    static const std::vector<ControlPortField> kFields = {
        {"max_request_bytes", true, "a request larger than this is refused by name"},
        {"client_timeout_ms", true, "how long a connected client has to deliver its whole request"},
        {"send_timeout_ms", true, "how long a response has to go out before the connection is dropped"},
    };
    return kFields;
}

// ============================ 控制类请求 ============================
//
//   答案**不依赖窗口线程**的那一类（kill 是第一条）：它们由端口线程直接答，所以窗口线程被一段
//   不合作的脚本卡住时还答得出来 —— 这就是这一类存在的全部理由。这张表是那条分界线**唯一**的
//   写法：哪几条、收什么、以及为什么它必须在这一类里。帮助渲染它，判据也读它。

const std::vector<ControlPortControlRequest>& control_requests()
{
    static const std::vector<ControlPortControlRequest> kRequests = {
        {"kill", "",
         "kill the request that is running and clear the queue that is waiting for the window",
         "it has to answer while the window's thread is stuck: queued behind the very thing it is "
         "supposed to kill, it would be the same as not doing it at all"},
    };
    return kRequests;
}

//   控制类回答**不带**的那几格：会话读数（只能在窗口线程上现取）与「窗口线程真的跑过东西」才有
//   的那几格。它们在这条路上是"没有"—— 不在响应里（不是 null，更不是上一次的旧值）。
const std::vector<ControlPortField>& control_absent_fields()
{
    static const std::vector<ControlPortField> kFields = {
        {"state", false, "the session state read now: a control-class answer never reads the "
                         "session, so it carries none of it (absent, not a stale copy)"},
        {"window", false, "the live window readings: same - nothing on the window's thread took part "
                          "in this answer"},
        {"log", false, "the session command log lines a run appended: nothing ran, so there are none"},
        {"outputs", false, "the products a run wrote: nothing ran, so there are none"},
        {"traceback", false, "the traceback of a script this very request raised: a control-class "
                             "request runs no script"},
    };
    return kFields;
}

//   控制类回答**多出来**的那一块（control）：端口自己做了什么。它是**自证**的字据（端口自己的账，
//   不是会话读数）—— 判据按它判「杀掉了哪一条、谁的、跑了多久、清掉了几条」，不判措辞。
const std::vector<ControlPortField>& control_block_fields()
{
    static const std::vector<ControlPortField> kFields = {
        {"killed", false, "the request this kill killed: op / connection / peer / running_ms; null "
                          "when nothing was running (null is none, never the previous answer's value)"},
        {"cleared", false, "how many queued requests this kill answered itself with a named refusal "
                           "(nothing was done for them)"},
    };
    return kFields;
}

const std::vector<ControlPortNotice>& notices()
{
    //   这三句是**这个端口的契约**，帮助与包内 README 各渲染它一次（判据比的是**哪几个 id 在**，
    //   不是措辞 —— 措辞归用户反馈迭代，这里不许变成一句劝告代替事实）。
    static const std::vector<ControlPortNotice> kNotices = {
        {"no-authentication",
         "there is no authentication: this port has no credential, no token and no login of any "
         "kind, so any process on this machine can connect and drive this session"},
        {"loopback-only",
         "it binds 127.0.0.1 only, so nothing off this machine can reach it"},
        {"not-a-security-boundary",
         "it is not a security boundary: it protects nothing, it only makes the same session "
         "scriptable from this machine"},
    };
    return kNotices;
}

}  // namespace

// ============================ 声明的出口 ============================

const std::vector<ControlPortField>& control_port_request_fields() { return request_fields(); }
const std::vector<ControlPortField>& control_port_response_fields() { return response_fields(); }
const std::vector<ControlPortField>& control_port_widget_fields() { return widget_fields(); }
const std::vector<ControlPortField>& control_port_status_fields() { return status_fields(); }
const std::vector<ControlPortField>& control_port_limit_fields() { return limit_fields(); }
const std::vector<ControlPortControlRequest>& control_port_control_requests() { return control_requests(); }
const std::vector<ControlPortField>& control_port_control_absent_fields() { return control_absent_fields(); }
const std::vector<ControlPortField>& control_port_control_block_fields() { return control_block_fields(); }
const std::vector<ControlPortNotice>& control_port_notices() { return notices(); }

//   协议版本：线路那三条契约（一连接一请求、回完即关、只绑回环）都变了才该动它。这里动它是因为
//   "忙"的**语义**变了（旧版是具名拒绝且不排队，这一版是排队）—— 旧版本的意思不许被悄悄改写，
//   所以同一条线上跑的是两个名字不同的协议。
const char* control_port_protocol() { return "mmdm.control/2"; }
const char* control_port_preference_file_name() { return "control-port"; }
const char* control_port_published_file_name() { return "control-port.json"; }
const char* control_port_loopback_address() { return "127.0.0.1"; }

std::size_t control_port_max_request_bytes() { return kMaxRequestBytes; }
int control_port_client_timeout_ms() { return kClientTimeoutMs; }
int control_port_send_timeout_ms() { return kSendTimeoutMs; }
int control_port_poll_interval_ms() { return kPollIntervalMs; }

namespace {

std::string limits_json()
{
    std::string out = "{";
    out += "\"max_request_bytes\":" + json::integer(static_cast<long long>(kMaxRequestBytes));
    out += ",\"client_timeout_ms\":" + json::integer(kClientTimeoutMs);
    out += ",\"send_timeout_ms\":" + json::integer(kSendTimeoutMs);
    out += "}";
    return out;
}

}  // namespace

std::string control_port_limits_json() { return limits_json(); }

std::string control_port_limits_text()
{
    return "max_request_bytes=" + std::to_string(kMaxRequestBytes) +
           " client_timeout_ms=" + std::to_string(kClientTimeoutMs) +
           " send_timeout_ms=" + std::to_string(kSendTimeoutMs);
}

std::string control_port_help_section()
{
    //   整段由上面那几张声明表渲染（协议里收什么、答什么，这里就写什么）—— 帮助与协议不可能漂。
    const auto render = [](const std::vector<ControlPortField>& fields) {
        std::size_t width = 0;
        std::vector<std::string> tokens;
        for (const ControlPortField& field : fields) {
            std::string token = std::string(field.name) + (field.required ? " (required)" : "");
            if (token.size() > width) width = token.size();
            tokens.push_back(token);
        }
        std::string out;
        for (std::size_t i = 0; i < fields.size(); ++i) {
            out += "    " + tokens[i] + std::string(width - tokens[i].size() + 2, ' ') +
                   fields[i].meaning + "\n";
        }
        return out;
    };
    std::string out = "\ncontrol port:\n";
    out += "  the window opens one on " + std::string(control_port_loopback_address()) +
           " at startup; " + std::string(control_port_protocol()) + "\n";
    out += "  one connection carries one request and one response, each a JSON text ended by a NUL byte\n";
    out += "  request fields:\n";
    out += render(request_fields());
    out += "  response fields:\n";
    out += render(response_fields());
    //   那一条按需的只读 op（op 那一格里的 widgets）：它由**窗口线程**答，报的是活控件读数。
    //   这一段与上面那张表一样是**渲染**出来的，所以帮助与协议不可能漂。
    out += "  a widgets request is read-only (it runs nothing) and answers with these live widget\n";
    out += "  readings - and only that request carries them (a reading is not a part of the envelope):\n";
    out += render(widget_fields());
    out += "  each of them is null when this window has no such widget in its tree\n";
    out += "  status bits (reserved for deferred completion):\n";
    out += render(status_fields());
    out += "  limits: " + control_port_limits_text() + "\n";
    out += "  the flags --port <n> and --no-port pick the port for this run and turn it off for it,\n";
    out += "  and " + std::string(control_port_preference_file_name()) +
           " in the config directory is the preference switch (on / off; absent = on)\n";
    out += "  the wire side (listen / accept / read / queue / write) runs on its own thread, so a long\n";
    out += "  request does not stop the port from accepting and reading: it gets queued and is seen to be\n";
    out += "  queued; execution and the answer stay on the window's thread and run one at a time, in\n";
    out += "  arrival order; while a modal dialog is up requests queue instead of being refused by name\n";
    out += "  the port number is on the status bar, on one stdout line and in " +
           std::string(control_port_published_file_name()) + " in the config directory\n";
    //   执行那一侧的收尾：agent 的编辑与窗口里的编辑落在**同一条**撤销栈上，而且改完要重算。
    //   这两件事是算子自己的声明决定的（谁改编辑数据写在注册表里），所以这里说的是行为，不是名单。
    out += "  a run_operator request with context=invoke edits the session this window shows: one request is\n";
    out += "  one undo step (the same stack the window's own edits go on), and the session is re-evaluated\n";
    out += "  afterwards, so the viewport, the dumps and the bakes read the edit and not the bytes from before\n";
    //   控制类请求那一段：哪几条、收什么、回答里少了哪几格、多出哪一块，以及 kill 的退出码与它
    //   **固有的边界**。这一段是用户（与包内 README 的读者）读到的东西，所以边界如实写在这里，
    //   不另开一份文档。
    out += "  control-class requests (answered on the wire thread itself, so they still answer while\n";
    out += "  the window's thread is busy; they carry no session readings at all):\n";
    for (const ControlPortControlRequest& request : control_requests()) {
        out += "    " + std::string(request.op) + ":" + std::string(" ") + request.summary + "\n";
        out += "      it takes: " +
               (std::string(request.takes).empty() ? std::string("nothing") : std::string(request.takes)) +
               "\n";
        out += "      why it is answered here, and not on the window's thread:\n";
        for (const std::string& line : wrap_lines(request.why, 120)) out += "        " + line + "\n";
    }
    out += "  a control-class answer leaves these fields out (they are session or window readings, so\n";
    out += "  there is nothing to report - and a stale copy of the last answer is not a reading):\n";
    out += render(control_absent_fields());
    out += "  it adds this block of its own instead, the facts about what this port itself did:\n";
    out += render(control_block_fields());
    out += "  ok is false whenever this answer's own verdict is no (exit code 1 or 2); exit_code is the\n";
    out += "  one mapping: 0 = judged yes, 1 = judged no, 2 = refused and nothing was done.\n";
    out += "  kill's exit codes: 0 = it killed the request that was running; 1 = it ran and the verdict\n";
    out += "  is no (nothing was running); 2 = it was refused and nothing was done. Every request that\n";
    out += "  was waiting in the queue gets its own named refusal (nothing was done for it), so nothing\n";
    out += "  takes over the same work after a kill.\n";
    out += "  kill's boundary, told as it is: the interrupt lands at a pure-Python bytecode boundary, so\n";
    out += "  work that is blocked inside a C call (a long sleep, for example) cannot be killed - that\n";
    out += "  is not a shortfall of this implementation, it is what this path can do. And nothing is\n";
    out += "  ever interrupted because time passed: there is no execution budget, the exit is a person\n";
    out += "  asking for it.\n";
    out += "  notices:\n";
    for (const ControlPortNotice& notice : notices()) {
        out += std::string("    ") + notice.id + ": " + notice.text + "\n";
    }
    return out;
}

// ============================ 偏好开关 ============================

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

namespace {

// ============================ 请求的 JSON ============================
//
//   这一族协议要**读** JSON，而仓里只有写的那一半（io/json_writer.h）：所以读的那一半住在这里，
//   只实现「一个 JSON 值」这一种形状。读不出来 / 不是对象 ⇒ **点名拒绝**（不猜、不静默）。

struct JsonValue {
    enum class Kind { Null, Bool, Number, String, Array, Object };
    Kind kind = Kind::Null;
    bool boolean = false;
    double number = 0.0;
    std::string text;
    std::vector<JsonValue> items;
    std::vector<std::pair<std::string, JsonValue>> members;
};

class JsonReader {
public:
    explicit JsonReader(const std::string& source) : text_(source) {}

    bool parse(JsonValue* out, std::string* error)
    {
        skip_space();
        if (!value(out, 0)) {
            *error = problem_;
            return false;
        }
        skip_space();
        if (at_ != text_.size()) {
            *error = "there is text after the JSON value at byte " + std::to_string(at_);
            return false;
        }
        return true;
    }

private:
    static constexpr int kMaxDepth = 32;

    void skip_space()
    {
        while (at_ < text_.size()) {
            const char c = text_[at_];
            if (c != ' ' && c != '\t' && c != '\n' && c != '\r') break;
            ++at_;
        }
    }

    bool literal(const char* word)
    {
        const std::size_t size = std::char_traits<char>::length(word);
        if (text_.compare(at_, size, word) != 0) return false;
        at_ += size;
        return true;
    }

    static void append_utf8(std::string& out, std::uint32_t code)
    {
        if (code <= 0x7F) {
            out.push_back(static_cast<char>(code));
        } else if (code <= 0x7FF) {
            out.push_back(static_cast<char>(0xC0 | (code >> 6)));
            out.push_back(static_cast<char>(0x80 | (code & 0x3F)));
        } else {
            out.push_back(static_cast<char>(0xE0 | (code >> 12)));
            out.push_back(static_cast<char>(0x80 | ((code >> 6) & 0x3F)));
            out.push_back(static_cast<char>(0x80 | (code & 0x3F)));
        }
    }

    bool hex4(std::uint32_t* out)
    {
        if (at_ + 4 > text_.size()) return false;
        std::uint32_t code = 0;
        for (int i = 0; i < 4; ++i) {
            const char c = text_[at_++];
            code <<= 4;
            if (c >= '0' && c <= '9') {
                code |= static_cast<std::uint32_t>(c - '0');
            } else if (c >= 'a' && c <= 'f') {
                code |= static_cast<std::uint32_t>(c - 'a' + 10);
            } else if (c >= 'A' && c <= 'F') {
                code |= static_cast<std::uint32_t>(c - 'A' + 10);
            } else {
                return false;
            }
        }
        *out = code;
        return true;
    }

    bool string_value(std::string* out)
    {
        if (at_ >= text_.size() || text_[at_] != '"') return false;
        ++at_;
        out->clear();
        while (at_ < text_.size()) {
            const char c = text_[at_++];
            if (c == '"') return true;
            if (c != '\\') {
                out->push_back(c);
                continue;
            }
            if (at_ >= text_.size()) return false;
            const char escape = text_[at_++];
            switch (escape) {
                case '"': out->push_back('"'); break;
                case '\\': out->push_back('\\'); break;
                case '/': out->push_back('/'); break;
                case 'b': out->push_back('\b'); break;
                case 'f': out->push_back('\f'); break;
                case 'n': out->push_back('\n'); break;
                case 'r': out->push_back('\r'); break;
                case 't': out->push_back('\t'); break;
                case 'u': {
                    std::uint32_t code = 0;
                    if (!hex4(&code)) return false;
                    if (code >= 0xD800 && code <= 0xDBFF && at_ + 1 < text_.size() &&
                        text_[at_] == '\\' && text_[at_ + 1] == 'u') {
                        at_ += 2;
                        std::uint32_t low = 0;
                        if (!hex4(&low)) return false;
                        if (low >= 0xDC00 && low <= 0xDFFF) {
                            code = 0x10000 + ((code - 0xD800) << 10) + (low - 0xDC00);
                        } else {
                            append_utf8(*out, 0xFFFD);
                            code = low;
                        }
                    }
                    append_utf8(*out, code);
                    break;
                }
                default:
                    return false;
            }
        }
        return false;
    }

    bool value(JsonValue* out, int depth)
    {
        if (depth > kMaxDepth) {
            problem_ = "it nests deeper than " + std::to_string(kMaxDepth) + " levels";
            return false;
        }
        if (at_ >= text_.size()) {
            problem_ = "it ends before the value";
            return false;
        }
        const char c = text_[at_];
        if (c == '{') {
            ++at_;
            out->kind = JsonValue::Kind::Object;
            skip_space();
            if (at_ < text_.size() && text_[at_] == '}') {
                ++at_;
                return true;
            }
            for (;;) {
                skip_space();
                std::string key;
                if (!string_value(&key)) {
                    problem_ = "an object key at byte " + std::to_string(at_) +
                               " is not a quoted name";
                    return false;
                }
                skip_space();
                if (at_ >= text_.size() || text_[at_] != ':') {
                    problem_ = "the key '" + key + "' is not followed by ':'";
                    return false;
                }
                ++at_;
                skip_space();
                JsonValue member;
                if (!value(&member, depth + 1)) return false;
                out->members.emplace_back(key, std::move(member));
                skip_space();
                if (at_ < text_.size() && text_[at_] == ',') {
                    ++at_;
                    continue;
                }
                if (at_ < text_.size() && text_[at_] == '}') {
                    ++at_;
                    return true;
                }
                problem_ = "the object is not closed at byte " + std::to_string(at_);
                return false;
            }
        }
        if (c == '[') {
            ++at_;
            out->kind = JsonValue::Kind::Array;
            skip_space();
            if (at_ < text_.size() && text_[at_] == ']') {
                ++at_;
                return true;
            }
            for (;;) {
                skip_space();
                JsonValue item;
                if (!value(&item, depth + 1)) return false;
                out->items.push_back(std::move(item));
                skip_space();
                if (at_ < text_.size() && text_[at_] == ',') {
                    ++at_;
                    continue;
                }
                if (at_ < text_.size() && text_[at_] == ']') {
                    ++at_;
                    return true;
                }
                problem_ = "the array is not closed at byte " + std::to_string(at_);
                return false;
            }
        }
        if (c == '"') {
            out->kind = JsonValue::Kind::String;
            if (!string_value(&out->text)) {
                problem_ = "a string is not closed at byte " + std::to_string(at_);
                return false;
            }
            return true;
        }
        if (literal("true")) {
            out->kind = JsonValue::Kind::Bool;
            out->boolean = true;
            return true;
        }
        if (literal("false")) {
            out->kind = JsonValue::Kind::Bool;
            out->boolean = false;
            return true;
        }
        if (literal("null")) {
            out->kind = JsonValue::Kind::Null;
            return true;
        }
        if (c == '-' || (c >= '0' && c <= '9')) {
            std::size_t end = at_;
            if (text_[end] == '-') ++end;
            while (end < text_.size() && text_[end] >= '0' && text_[end] <= '9') ++end;
            if (end < text_.size() && text_[end] == '.') {
                ++end;
                while (end < text_.size() && text_[end] >= '0' && text_[end] <= '9') ++end;
            }
            if (end < text_.size() && (text_[end] == 'e' || text_[end] == 'E')) {
                ++end;
                if (end < text_.size() && (text_[end] == '+' || text_[end] == '-')) ++end;
                while (end < text_.size() && text_[end] >= '0' && text_[end] <= '9') ++end;
            }
            const std::string token = text_.substr(at_, end - at_);
            char* stop = nullptr;
            const double number = std::strtod(token.c_str(), &stop);
            if (stop == nullptr || *stop != '\0') {
                problem_ = "'" + token + "' is not a number";
                return false;
            }
            at_ = end;
            out->kind = JsonValue::Kind::Number;
            out->number = number;
            return true;
        }
        problem_ = "byte " + std::to_string(at_) + " is not the start of a JSON value";
        return false;
    }

    const std::string& text_;
    std::size_t at_ = 0;
    std::string problem_;
};

const JsonValue* member_of(const JsonValue& object, const std::string& name)
{
    for (const auto& pair : object.members) {
        if (pair.first == name) return &pair.second;
    }
    return nullptr;
}

std::string string_array_json(const std::vector<std::string>& lines)
{
    std::string out = "[";
    for (std::size_t i = 0; i < lines.size(); ++i) {
        if (i != 0) out += ",";
        out += json::quote(lines[i]);
    }
    out += "]";
    return out;
}

// ============================ 请求的点名与分类 ============================
//
//   端口线程在把一条请求交给窗口线程**之前**先把它认出来（它是哪条 op、在干什么），这样
//   kill 才说得出它杀掉了哪一条（"哪条请求、谁的、跑了多久"里的前两格）。

std::string first_line_of(const std::string& text, std::size_t limit)
{
    std::size_t begin = 0;
    for (;;) {
        const std::size_t end = text.find('\n', begin);
        const std::string line =
            trim(text.substr(begin, end == std::string::npos ? std::string::npos : end - begin));
        if (!line.empty()) {
            return line.size() > limit ? line.substr(0, limit) + "..." : line;
        }
        if (end == std::string::npos) return std::string();
        begin = end + 1;
    }
}

//   请求字段的声明检查：**两条路共用**（窗口线程那条与端口线程那条 —— 同一份表、同一句点名）。
//   空 = 每个字段都认得；非空 = 那一句具名拒绝。
std::string undeclared_field_refusal(const JsonValue& root)
{
    for (const auto& pair : root.members) {
        bool declared = false;
        for (const ControlPortField& field : request_fields()) {
            declared = declared || field.name == pair.first;
        }
        if (declared) continue;
        //   ★ 拼错的字段**点名拒绝**（本仓既有不变量：静默忽略一个不认识的名字，
        //   会让人以为它生效了）
        return "control_port: refusing: the request has no field named '" + pair.first +
               "' (it declares: " + declared_field_names(request_fields()) +
               "); an undeclared field would be silently ignored, so it is refused; nothing was done";
    }
    return std::string();
}

struct RequestName {
    std::string op;        // 空 = 认不出来（窗口线程会自己具名拒绝它）
    std::string summary;   // 一句人话：脚本的第一行 / 算子名 / 问状态
};

RequestName name_of(const std::string& text)
{
    RequestName name;
    JsonValue root;
    std::string problem;
    JsonReader reader(text);
    if (!reader.parse(&root, &problem) || root.kind != JsonValue::Kind::Object) return name;
    const JsonValue* op = member_of(root, "op");
    if (op == nullptr || op->kind != JsonValue::Kind::String) return name;
    name.op = op->text;
    if (name.op == "run_script") {
        const JsonValue* code = member_of(root, "script");
        const JsonValue* path = member_of(root, "script_path");
        if (code != nullptr && code->kind == JsonValue::Kind::String) {
            name.summary = "run_script: " + first_line_of(code->text, 60);
        } else if (path != nullptr && path->kind == JsonValue::Kind::String) {
            name.summary = "run_script: " + path->text;
        } else {
            name.summary = "run_script";
        }
    } else if (name.op == "run_operator") {
        const JsonValue* which = member_of(root, "operator");
        name.summary = which != nullptr && which->kind == JsonValue::Kind::String
                           ? "run_operator: " + which->text
                           : std::string("run_operator");
    } else {
        name.summary = name.op;
    }
    return name;
}

//   这一条是不是**控制类**请求（答案不依赖窗口线程）：是 ⇒ 报出它在声明表里的那个名字。
bool is_control_request(const RequestName& name, std::string* op)
{
    if (name.op.empty()) return false;
    for (const ControlPortControlRequest& request : control_requests()) {
        if (name.op == request.op) {
            *op = name.op;
            return true;
        }
    }
    return false;
}

//   这一条控制类请求收哪些字段（声明表写的那一串，逗号分隔；空 = 一个都不收）。
bool control_request_takes(const std::string& op, const std::string& field)
{
    for (const ControlPortControlRequest& request : control_requests()) {
        if (op != request.op) continue;
        const std::string list = request.takes;
        std::size_t begin = 0;
        for (;;) {
            const std::size_t comma = list.find(',', begin);
            const std::string token =
                trim(list.substr(begin, comma == std::string::npos ? std::string::npos : comma - begin));
            if (!token.empty() && token == field) return true;
            if (comma == std::string::npos) return false;
            begin = comma + 1;
        }
    }
    return false;
}

std::string control_request_takes_text(const std::string& op)
{
    for (const ControlPortControlRequest& request : control_requests()) {
        if (op != request.op) continue;
        const std::string takes = request.takes;
        return takes.empty() ? std::string("no argument at all") : ("these fields: " + takes);
    }
    return "no argument at all";
}

// ============================ 响应 ============================

struct PortOutcome {
    bool refused = false;
    int exit_code = 0;
    std::string op;
    //   那一条只读 op 的活控件读数（空 = 这条答案不带它：它只属于问它的那条请求）。
    std::string widgets;
    std::string context = "execute";
    std::string text;
    std::string traceback;
    std::vector<std::string> log;
    std::vector<mmdm::OperatorOutput> outputs;
    std::string refusal;
};

std::string status_bits_json()
{
    //   状态位为「延迟完成」留位：每个答案都在它那条请求跑完之后才组装，所以恒为 finished / true /
    //   false。三格都在声明表 control_port_status_fields() 里；去掉任何一格，那条判据就会红。
    std::string out = "{";
    out += json::quote("state") + ":\"finished\",";
    out += json::quote("complete") + ":true,";
    out += json::quote("deferred") + ":false";
    out += "}";
    return out;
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

//   端口线程自己的那一份计数（响应里 queue 那一格）。判据靠它看"窗口线程被一条长活占住的时候
//   端口还在不在动"，而不是靠实现自报的一句话：accept 了几条、从线上读完了几条、放进队列几条、
//   窗口线程开跑几条 / 答出几条、真的写到连接上几条、已经没有连接可写的几条、这一刻还排着几条，
//   以及**这一条**从被读进来到被答出去等了多久（毫秒与端口线程的 tick 两个读数）。
struct PortQueue {
    long long polls = 0;
    long long accepted = 0;
    long long received = 0;
    long long queued = 0;
    long long started = 0;
    long long answers = 0;
    //   控制类请求（kill）由端口线程**自己**答：它们没有进过队列，所以它们既不算 answers
    //   （那是窗口线程组装出来的），也不算 queued。这一格是「绕过队列」这件事的字据。
    long long control_answers = 0;
    //   被 kill 清掉的那些排队请求：每一条各回一句具名拒绝（什么都没做）。
    long long cleared = 0;
    long long delivered = 0;
    long long undelivered = 0;
    long long depth = 0;
    long long waited_ms = 0;
    long long waited_polls = 0;
    bool modal_when_read = false;
};

std::string queue_json(const PortQueue& queue)
{
    std::string out = "{";
    out += json::quote("polls") + ":" + json::integer(queue.polls);
    out += "," + json::quote("accepted") + ":" + json::integer(queue.accepted);
    out += "," + json::quote("received") + ":" + json::integer(queue.received);
    out += "," + json::quote("queued") + ":" + json::integer(queue.queued);
    out += "," + json::quote("started") + ":" + json::integer(queue.started);
    out += "," + json::quote("answers") + ":" + json::integer(queue.answers);
    out += "," + json::quote("control_answers") + ":" + json::integer(queue.control_answers);
    out += "," + json::quote("cleared") + ":" + json::integer(queue.cleared);
    out += "," + json::quote("delivered") + ":" + json::integer(queue.delivered);
    out += "," + json::quote("undelivered") + ":" + json::integer(queue.undelivered);
    out += "," + json::quote("depth") + ":" + json::integer(queue.depth);
    out += "," + json::quote("waited_ms") + ":" + json::integer(queue.waited_ms);
    out += "," + json::quote("waited_polls") + ":" + json::integer(queue.waited_polls);
    out += "," + json::quote("modal_when_read") + ":" +
           std::string(queue.modal_when_read ? "true" : "false");
    out += "}";
    return out;
}

std::string response_json(const MainWindow& window, const PortOutcome& outcome, long long duration_ms,
                         long long polls, long long served, long long dropped, bool modal, int port,
                         const PortQueue& queue)
{
    std::string out = "{";
    out += json::quote("protocol") + ":" + json::quote(control_port_protocol());
    out += "," + json::quote("op") + ":" + json::quote(outcome.op);
    out += "," + json::quote("context") + ":" + json::quote(outcome.context);
    out += "," + json::quote("ok") + ":" + std::string(outcome.refused ? "false" : "true");
    out += "," + json::quote("refused") + ":" + std::string(outcome.refused ? "true" : "false");
    out += "," + json::quote("exit_code") + ":" + json::integer(outcome.exit_code);
    out += "," + json::quote("status") + ":" + status_bits_json();
    out += "," + json::quote("duration_ms") + ":" + json::integer(duration_ms);
    out += "," + json::quote("text") + ":" + json::quote(outcome.text);
    out += "," + json::quote("traceback") + ":" + json::quote(outcome.traceback);
    out += "," + json::quote("log") + ":" + string_array_json(outcome.log);
    out += "," + json::quote("outputs") + ":[";
    for (std::size_t i = 0; i < outcome.outputs.size(); ++i) {
        if (i != 0) out += ",";
        out += "{" + json::quote("role") + ":" + json::quote(outcome.outputs[i].role);
        out += "," + json::quote("path") + ":" + json::quote(outcome.outputs[i].path);
        out += "," + json::quote("bytes") + ":" + json::integer(outcome.outputs[i].bytes);
        out += "," + json::quote("sha256") + ":" + json::quote(outcome.outputs[i].sha256) + "}";
    }
    out += "]";
    out += "," + json::quote("state") + ":" +
           session_state_json(window.session(), has_a_real_window(), "control_port");
    out += "," + json::quote("window") + ":" +
           window_readings_json(window, polls, served, dropped, modal);
    //   按需的那一块：只有问它的那条请求（op=widgets）才带上（见 control_port_widget_fields）。
    if (!outcome.widgets.empty()) {
        out += "," + json::quote("widgets") + ":" + outcome.widgets;
    }
    out += "," + json::quote("refusal") + ":" + json::quote(outcome.refusal);
    out += "," + json::quote("queue") + ":" + queue_json(queue);
    out += "," + json::quote("limits") + ":" + limits_json();
    out += "," + json::quote("port") + ":" + json::integer(port);
    out += "," + json::quote("pid") + ":" + json::integer(process_id());
    out += "," + json::quote("address") + ":" + json::quote(control_port_loopback_address());
    out += "," + json::quote("authentication") + ":" + json::quote("none");
    out += "}";
    return out;
}

PortOutcome refusal_outcome(const std::string& op, const std::string& context, const std::string& line)
{
    PortOutcome outcome;
    outcome.op = op;
    outcome.context = context;
    outcome.refused = true;
    outcome.exit_code = mmdm::exit_code_refused();
    outcome.refusal = line;
    outcome.text = line;
    return outcome;
}

// ============================ 控制类回答（端口线程上装配） ============================

//   那一块自证的字据（响应里 control 那一格）：端口自己做了什么。killed 为 false ⇒ 那一格是
//   **null** ——「没有」就是没有，不是上一次的旧值。
struct ControlFacts {
    bool killed = false;
    std::string killed_op;                     // 杀掉的是哪一条请求（run_script / run_operator / …）
    unsigned long long killed_connection = 0;  // 谁的：那条连接（这个端口没有鉴权，身份就是它）
    std::string killed_peer;                   // 谁的：对端地址
    long long killed_running_ms = 0;           // 它已经跑了多久
    long long cleared = 0;                     // 清掉了几条排队的（每条各回一句具名拒绝）
};

//   控制类回答的装配：与 response_json 同一份信封，去掉的正是那几格会话读数（state / window /
//   log / outputs / traceback）—— 它们在这条路上是"没有"，而且这条线程**取不到**它们，所以
//   「不许是上一次的旧值」是结构上成立的，不是靠纪律守出来的。
//
//   ok 在这一族里就是**判定**：0 = judged yes，其余（1 判定否 / 2 被拒）都是 false。
std::string control_response_json(const PortOutcome& outcome, long long duration_ms, const PortQueue& queue,
                                  const ControlFacts& facts, int port)
{
    std::string out = "{";
    out += json::quote("protocol") + ":" + json::quote(control_port_protocol());
    out += "," + json::quote("op") + ":" + json::quote(outcome.op);
    out += "," + json::quote("context") + ":" + json::quote(outcome.context);
    out += "," + json::quote("ok") + ":" +
           std::string(outcome.exit_code == 0 && !outcome.refused ? "true" : "false");
    out += "," + json::quote("refused") + ":" + std::string(outcome.refused ? "true" : "false");
    out += "," + json::quote("exit_code") + ":" + json::integer(outcome.exit_code);
    out += "," + json::quote("status") + ":" + status_bits_json();
    out += "," + json::quote("duration_ms") + ":" + json::integer(duration_ms);
    out += "," + json::quote("text") + ":" + json::quote(outcome.text);
    out += "," + json::quote("refusal") + ":" + json::quote(outcome.refusal);
    out += "," + json::quote("control") + ":{" + json::quote("killed") + ":";
    if (facts.killed) {
        out += "{" + json::quote("op") + ":" + json::quote(facts.killed_op);
        out += "," + json::quote("connection") + ":" +
               json::integer(static_cast<long long>(facts.killed_connection));
        out += "," + json::quote("peer") + ":" + json::quote(facts.killed_peer);
        out += "," + json::quote("running_ms") + ":" + json::integer(facts.killed_running_ms);
        out += "}";
    } else {
        out += "null";
    }
    out += "," + json::quote("cleared") + ":" + json::integer(facts.cleared);
    out += "}";
    out += "," + json::quote("queue") + ":" + queue_json(queue);
    out += "," + json::quote("limits") + ":" + limits_json();
    out += "," + json::quote("port") + ":" + json::integer(port);
    out += "," + json::quote("pid") + ":" + json::integer(process_id());
    out += "," + json::quote("address") + ":" + json::quote(control_port_loopback_address());
    out += "," + json::quote("authentication") + ":" + json::quote("none");
    out += "}";
    return out;
}

// ============================ 线那一侧：连接 / 排队中的请求 / 交回去的答案 ============================
//
//   ★ 这三样就是两条线程之间**全部**的接口：窗口线程只看见 PendingRequest（值）与它要交回的
//   FinishedAnswer（值）。连接对象、socket、部分发送的缓冲只属于端口线程 —— 窗口线程手里永远
//   没有 Client&，所以"重入那一帧把一个响应写到一条已经失效的连接上"在构造上不存在：答案按序号
//   交回去，端口线程找不到那条连接就记一次 undelivered（看得见，不静默丢）。

struct Client {
    SOCKET socket = INVALID_SOCKET;
    unsigned long long sequence = 0;   // 这条连接的那一条请求 / 答案的序号
    std::string peer;                  // 对端地址：这个端口没有鉴权，「谁的」就是这条连接
    std::string incoming;
    std::string request;
    bool overflow = false;    // 请求超了上限：还在收（客户端要能把请求发完才读得到答复），但不再攒
    bool saw_eof = false;
    bool ready = false;       // 一条完整的请求已经在手里（超限那一条是"该答了"）
    long long ready_ms = 0;
    bool answer_pending = false;   // 已经交给窗口线程（执行或具名拒绝），不许再排一次
    //   那条拒绝的理由是「整条请求没送达」（客户端超时那一档）：它只是**停了下来**，随时可能接着写，
    //   所以这一条连接不按"回完即关"关，见写那一侧的注释与 drain_client()。名额用完那条拒绝走在
    //   同一种局面里，但那一条的收尾今天一个字都不动（那条拒绝不由这里管）。
    bool refused_unfinished = false;
    bool draining = false;         // 发送那一半已经半关（FIN）：只剩把入站读干，读完就关
    bool answered = false;         // 答案已经交回这条连接（回完即关）
    bool dead = false;
    long long last_progress_ms = 0;
    std::string outgoing;
    std::size_t sent = 0;
    long long queued_ms = 0;
};

//   端口线程 -> 窗口线程的一条：要执行的请求文本，或者线那一层已经判定好的具名拒绝
//   （后者**什么都不执行**，只把那一句答出去）。
struct PendingRequest {
    unsigned long long sequence = 0;   // 哪一条连接在等这个答案
    std::string peer;                  // 从哪条连接来（kill 要点名「谁的」）
    std::string text;
    std::string refusal;
    std::string op;                    // 端口线程读请求时认出它是什么（kill 点名要用）
    std::string summary;               // 一句点名它在干什么的话（脚本第一行 / 算子名 / 问状态）
    long long read_ms = 0;             // 端口线程把它读完的那一刻
    long long read_polls = 0;          // 那一刻端口线程的 tick 计数
    long long started_ms = 0;          // 窗口线程把它取出来跑的那一刻（0 = 没跑过）
    long long started_polls = 0;
    bool modal_when_read = false;
};

//   窗口线程**此刻在跑哪一条**：kill 要点名它杀掉了什么（哪条请求、谁的、跑了多久）。
//   串行队列至多一条在跑，所以这里只有一个位置 —— 不需要 job id。
struct RunningRequest {
    bool active = false;
    unsigned long long sequence = 0;
    std::string op;
    std::string summary;
    std::string peer;
    long long started_ms = 0;
};

//   窗口线程 -> 端口线程的一条：组装好的响应（JSON + NUL）。
struct FinishedAnswer {
    unsigned long long sequence = 0;
    std::string body;
};

//   两边的计数（都在同一把锁下写读）。窗口线程报 event_polls / served / dropped 那三格，
//   端口线程报 queue 那一格 —— 两套计数**分开**，因为"窗口线程还在不在动"与"端口还在不在动"
//   是两件事，混成一个数就判不出"忙的时候端口仍然在动"。
struct PortCounters {
    long long polls = 0;        // 窗口线程取件流水的次数
    long long served = 0;       // 窗口线程组装过答案的请求数
    long long dropped = 0;      // 没有执行的连接数（超限 / 超时 / 写不出去）
    long long accepted = 0;     // 接受的连接数（端口线程）
    long long received = 0;     // 从线上读完整了的请求数（端口线程）
    long long queued = 0;       // 放进队列等着执行的请求数（端口线程）
    long long polls_wire = 0;   // 端口线程的 tick 计数
    long long started = 0;      // 窗口线程开始跑的请求数
    long long answers = 0;      // 窗口线程组装出来的答案数（执行 + 不执行的具名拒绝）
    long long control_answers = 0;  // 端口线程自己答的控制类请求数（它们**没有**进过队列）
    long long cleared = 0;          // 被 kill 清掉、各回一句具名拒绝的排队请求数
    long long delivered = 0;    // 真的写到一条活着的连接上的答案数
    long long undelivered = 0;  // 连接已经不在了、没能写出去的答案数
};

}  // namespace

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

// ============================ 服务本体 ============================

//   一次执行期间立着的「忙」旗标：跑完（或者抛出去）一定放下来 —— 于是"一次一条"永远不会
//   因为一条请求半路抛异常而永久卡住。
struct BusyFlag {
    bool* flag;
    explicit BusyFlag(bool* target) : flag(target) { *flag = true; }
    ~BusyFlag() { *flag = false; }
};

//   一段「解释器里**真的有一段 Python 在跑**」的旗标：进这一段置起来、出去放下（抛出去也放下）。
//   端口线程读它，只在它为真时才发那一次解释器中断。
struct ScriptRunningFlag {
    std::atomic<bool>* flag;
    explicit ScriptRunningFlag(std::atomic<bool>* target) : flag(target) { flag->store(true); }
    ~ScriptRunningFlag() { flag->store(false); }
};

struct ControlPort::Impl {
    // ================= 窗口线程那一侧（执行与响应组装） =================
    MainWindow* window = nullptr;
    std::unique_ptr<WindowSessionBinding> binding;
    std::unique_ptr<mmdm::ScriptInterpreter> interpreter;   // namespace=reuse 的那一份命名空间
    QTimer drain_timer;             // 窗口线程的取件流水（不许每请求一个定时器）
    bool busy = false;              // 一条请求正在这个线程上跑（含它泵起来的嵌套事件循环）
    std::atomic<bool> modal{false}; // 「此刻有没有模态」：窗口线程写，端口线程读
    mmdm::BoneSelection selected;   // 借给这一次调用的选择（现读，不缓存）
    //   解释器里此刻**真的有一段 Python 在跑**吗：窗口线程写，端口线程读。kill 只在它为真时发
    //   那一次解释器中断 —— 否则那一次中断会落在**下一条**执行上（一次没人按过的打断变成静默
    //   状态，正是本仓在别处反复拒绝的那种失败模式）。
    std::atomic<bool> script_running{false};
    //   可协作取消的长活那一个旗标的持有者（AppSession::request_export_cancel 是任何线程都可以
    //   置的）：端口线程拿到的是这个**指针**，不是窗口对象 —— 端口线程不碰 MainWindow。
    std::atomic<AppSession*> session_for_cancel{nullptr};

    // ================= 两条线程的交界 =================
    mutable std::mutex mutex;
    std::condition_variable wakeup;      // 端口线程的起床号：停，或者有答案要写出去
    std::condition_variable started_cv;  // start() 在这里等端口线程把监听做完
    std::thread thread;
    bool stop_requested = false;
    bool startup_ready = false;          // 端口线程报到了（成或败都算报到了）
    std::string startup_problem;         // 起不来时那一整句具名拒绝
    std::deque<PendingRequest> queue;      // 端口线程 -> 窗口线程：等着执行的
    std::deque<PendingRequest> refusals;   // 端口线程 -> 窗口线程：只答不执行的
    std::deque<FinishedAnswer> finished;   // 窗口线程 -> 端口线程
    RunningRequest running;                // 窗口线程取件时置、答完清；端口线程读（kill 靠它点名）
    PortCounters counters;
    unsigned long long next_sequence = 1;  // 只由端口线程动

    // ================= 端口线程那一侧 =================
    SOCKET listener = INVALID_SOCKET;
    bool winsock_ready = false;
    std::vector<Client> clients;
    int wanted_port = 0;
    bool listening = false;
    int port = 0;
    std::string address;
    std::string file;
    std::string source;

    ~Impl() { stop_thread(); }

    static void set_non_blocking(SOCKET socket)
    {
        u_long mode = 1;
        ::ioctlsocket(socket, FIONBIO, &mode);
    }

    // ================= 停：把端口线程收回来（幂等） =================

    void stop_thread()
    {
        {
            std::lock_guard<std::mutex> lock(mutex);
            if (!thread.joinable()) {
                listening = false;
                return;
            }
            stop_requested = true;
        }
        wakeup.notify_all();
        thread.join();
        std::lock_guard<std::mutex> lock(mutex);
        listening = false;
    }

    //   「此刻有没有模态」读的是**活控件**：树上有没有一个顶层的、亮着的模态窗口。
    //   为什么不是光问 QApplication::activeModalWidget()：offscreen 下没有真的激活，那个函数会答
    //   nullptr，于是无头下这一档会被绕过去。**只有窗口线程**碰控件树：每轮取件时重算一次、存进
    //   那个原子标志，端口线程读它（"这一条到的时候模态挡着吗"）。
    bool live_modal_up() const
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

    //   一条正在答的请求的那一份读数（调用方持锁）。
    PortQueue readings_of(const PendingRequest& item) const
    {
        PortQueue out;
        out.polls = counters.polls_wire;
        out.accepted = counters.accepted;
        out.received = counters.received;
        out.queued = counters.queued;
        out.started = counters.started;
        out.answers = counters.answers;
        out.control_answers = counters.control_answers;
        out.cleared = counters.cleared;
        out.delivered = counters.delivered;
        out.undelivered = counters.undelivered;
        out.depth = static_cast<long long>(queue.size());
        //   这一条等的那一段：从端口线程读完它，到窗口线程把它取出来跑（没跑过的那种量到这一刻）。
        const long long started_ms = item.started_ms > 0 ? item.started_ms : now_ms();
        const long long started_polls =
            item.started_polls > 0 ? item.started_polls : counters.polls_wire;
        out.waited_ms = started_ms - item.read_ms;
        out.waited_polls = started_polls - item.read_polls;
        out.modal_when_read = item.modal_when_read;
        return out;
    }

    //   端口线程自己答的那一条的一份读数：它**没有进过队列**，所以等的那两格是 0（不是"等了
    //   一会儿"）——「绕过队列」因此是一个读数，不是一句自报的散文。
    PortQueue wire_readings() const
    {
        std::lock_guard<std::mutex> lock(mutex);
        PortQueue out;
        out.polls = counters.polls_wire;
        out.accepted = counters.accepted;
        out.received = counters.received;
        out.queued = counters.queued;
        out.started = counters.started;
        out.answers = counters.answers;
        out.control_answers = counters.control_answers;
        out.cleared = counters.cleared;
        out.delivered = counters.delivered;
        out.undelivered = counters.undelivered;
        out.depth = static_cast<long long>(queue.size());
        out.waited_ms = 0;
        out.waited_polls = 0;
        out.modal_when_read = modal.load();
        return out;
    }

    //   被 kill 清掉的那一条的读数：它**等过**（那一段是真的，说 0 就是撒谎），只是没跑起来。
    PortQueue killed_wait_readings(const PendingRequest& queued) const
    {
        std::lock_guard<std::mutex> lock(mutex);
        PendingRequest as_if = queued;
        as_if.started_ms = now_ms();
        as_if.started_polls = counters.polls_wire;
        return readings_of(as_if);
    }

    //   一条答案的出口（**唯一**组装响应的地方）：现取活会话与活控件的读数 → 组装 → 记一笔 →
    //   把那条完整响应按序号交回端口线程。响应里的读数因此只可能在这条线程上取。
    void finish(const PendingRequest& item, const PortOutcome& outcome, long long duration_ms)
    {
        long long polls = 0;
        long long served = 0;
        long long dropped = 0;
        PortQueue readings;
        {
            std::lock_guard<std::mutex> lock(mutex);
            ++counters.answers;
            ++counters.served;
            readings = readings_of(item);
            polls = counters.polls;
            served = counters.served;
            dropped = counters.dropped;
        }
        const std::string body =
            response_json(*window, outcome, duration_ms, polls, served, dropped, live_modal_up(), port,
                          readings) + std::string(1, '\0');
        {
            std::lock_guard<std::mutex> lock(mutex);
            finished.push_back(FinishedAnswer{item.sequence, body});
        }
        wakeup.notify_all();   // 端口线程马上把这一条写出去，不必等下一个 tick
    }

    //   线那一层自己判定的那几条（连接数超限 / 请求超限 / 客户端没把请求发完）：它们什么都不执行，
    //   所以窗口线程一空下来就先答掉，不让它们排在要执行的请求后面。
    void answer_wire_refusals()
    {
        for (;;) {
            PendingRequest item;
            {
                std::lock_guard<std::mutex> lock(mutex);
                if (refusals.empty()) return;
                item = refusals.front();
                refusals.pop_front();
            }
            finish(item, refusal_outcome("", "execute", item.refusal), 0);
        }
    }

    //   从队列头取一条（到达顺序）跑掉。**一次一条**：跑着的时候忙旗标立着，所以导出泵起来的那些
    //   嵌套事件循环帧里取不走第二条，也不会有第二个响应被组装出来。
    void answer_one_request()
    {
        PendingRequest item;
        {
            std::lock_guard<std::mutex> lock(mutex);
            if (queue.empty()) return;
            item = queue.front();
            queue.pop_front();
            item.started_ms = now_ms();
            item.started_polls = counters.polls_wire;
            ++counters.started;
            //   ★ 「正在跑的是哪一条」只有一个位置（串行队列至多一条在跑，所以不需要 job id）：
            //   kill 靠它说出它杀掉了哪条请求、谁的、跑了多久。
            running.active = true;
            running.sequence = item.sequence;
            running.op = item.op;
            running.summary = item.summary;
            running.peer = item.peer;
            running.started_ms = item.started_ms;
        }
        const long long began = now_ms();
        PortOutcome outcome;
        {
            BusyFlag busy_here(&busy);
            outcome = run_request(item.text);
        }
        finish(item, outcome, now_ms() - began);
        {
            std::lock_guard<std::mutex> lock(mutex);
            //   kill 可能已经把这一条杀掉了（它先把 running 清掉）：那一次收尾是它的事，这里只在
            //   还是**这一条**的时候收尾。
            if (running.active && running.sequence == item.sequence) running.active = false;
        }
    }

    //   窗口线程的取件流水（QTimer 每 control_port_poll_interval_ms() 一次；**不许**每请求一个
    //   定时器）：① 从活控件树上重算「有没有模态」存进原子标志（端口线程读它）；② 线那一层已经判定
    //   好的那几条先答掉（它们不执行任何东西）；③ 正在跑的那条没完 ⇒ 谁都不取；④ 模态挡着 ⇒ 不取要
    //   执行的（队伍等的是对话框关掉 —— 旧版在这里是具名拒绝且不排队）；⑤ 取一条执行。
    void drain()
    {
        const bool modal_now = live_modal_up();
        {
            std::lock_guard<std::mutex> lock(mutex);
            ++counters.polls;
        }
        modal.store(modal_now);
        if (busy) return;
        answer_wire_refusals();
        if (modal_now) return;
        answer_one_request();
    }

    // ================= 端口线程：线那一侧 =================
    //
    //   这个线程碰的东西只有这些：socket、连接表、共享队列、计数器、以及那个只读的模态原子标志。
    //   它**不碰** MainWindow / 会话 / 控件 —— 那些读数只能在窗口线程上取。

    std::string cannot_listen_message(int port_number, const std::string& why) const
    {
        return "[FAIL] the control port cannot listen on " +
               std::string(control_port_loopback_address()) + ":" + std::to_string(port_number) + ": " +
               why + "; nothing was done (the window did not start)";
    }

    void publish_startup_failure(const std::string& message)
    {
        std::lock_guard<std::mutex> lock(mutex);
        startup_problem = message;
        startup_ready = true;
    }

    //   监听是**这个线程**的事（绑定、listen、拿到真的端口号），做完才让 start() 往下走。
    bool open_listener()
    {
        WSADATA startup;
        if (WSAStartup(MAKEWORD(2, 2), &startup) != 0) {
            publish_startup_failure(cannot_listen_message(wanted_port, "the socket library did not start "
                                                                       "(WSAStartup failed)"));
            return false;
        }
        winsock_ready = true;
        const SOCKET opened = ::socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
        if (opened == INVALID_SOCKET) {
            publish_startup_failure(cannot_listen_message(wanted_port, "the socket could not be created"));
            return false;
        }
        set_non_blocking(opened);
        sockaddr_in local;
        std::memset(&local, 0, sizeof(local));
        local.sin_family = AF_INET;
        local.sin_port = htons(static_cast<unsigned short>(wanted_port));
        //   ★ 只绑回环：INADDR_ANY（0.0.0.0）会让别的机器连上来，而这一族**没有鉴权**。
        local.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
        if (::bind(opened, reinterpret_cast<sockaddr*>(&local), sizeof(local)) != 0 ||
            ::listen(opened, 8) != 0) {
            const int failure = WSAGetLastError();
            ::closesocket(opened);
            const std::string why =
                failure == WSAEADDRINUSE
                    ? std::string("that port number is already in use")
                    : ("the socket refused to listen (Win32 error " + std::to_string(failure) + ")");
            publish_startup_failure(cannot_listen_message(wanted_port, why));
            return false;
        }
        sockaddr_in bound;
        std::memset(&bound, 0, sizeof(bound));
        int bound_size = sizeof(bound);
        ::getsockname(opened, reinterpret_cast<sockaddr*>(&bound), &bound_size);
        listener = opened;
        std::lock_guard<std::mutex> lock(mutex);
        port = ntohs(bound.sin_port);
        address = control_port_loopback_address();
        return true;
    }

    void close_all()
    {
        if (listener != INVALID_SOCKET) {
            ::closesocket(listener);
            listener = INVALID_SOCKET;
        }
        for (Client& client : clients) {
            if (client.socket != INVALID_SOCKET) ::closesocket(client.socket);
        }
        clients.clear();
        if (winsock_ready) {
            WSACleanup();
            winsock_ready = false;
        }
        std::lock_guard<std::mutex> lock(mutex);
        listening = false;
    }

    void wire_loop()
    {
        const bool opened = open_listener();
        {
            std::lock_guard<std::mutex> lock(mutex);
            startup_ready = true;
        }
        started_cv.notify_all();
        while (opened) {
            wire_tick();
            std::unique_lock<std::mutex> lock(mutex);
            if (stop_requested) break;
            wakeup.wait_for(lock, std::chrono::milliseconds(kPollIntervalMs));
            if (stop_requested) break;
        }
        close_all();
    }

    //   一次线那一侧的轮询：accept / 收 / 交给队列 / 两条超时 / 收答案 / 写 / 收尸。
    void wire_tick()
    {
        {
            std::lock_guard<std::mutex> lock(mutex);
            ++counters.polls_wire;
        }
        accept_new();
        read_clients();
        hand_requests_over();
        timeout_clients();
        collect_answers();
        write_clients();
        apply_send_timeout();
        reap_dead();
    }

    void accept_new()
    {
        for (;;) {
            sockaddr_in peer;
            int peer_size = sizeof(peer);
            const SOCKET accepted = ::accept(listener, reinterpret_cast<sockaddr*>(&peer), &peer_size);
            if (accepted == INVALID_SOCKET) return;   // 非阻塞监听：没有新连接就走这里
            set_non_blocking(accepted);
            Client client;
            client.socket = accepted;
            client.sequence = next_sequence++;
            client.peer = peer_name(peer);
            client.last_progress_ms = now_ms();
            //   名额用完了：具名拒绝 + 关闭（失败要看得见）。它不读请求 —— 反正没人听。
            const bool too_many = clients.size() >= kMaxClients;
            clients.push_back(client);
            if (too_many) {
                clients.back().ready = true;
                clients.back().answer_pending = true;
            }
            PendingRequest item;
            item.sequence = client.sequence;
            item.read_ms = now_ms();
            item.modal_when_read = modal.load();
            if (too_many) {
                item.refusal = "control_port: refusing: " + std::to_string(kMaxClients) +
                               " connections are already open on this port; this one was not run; "
                               "nothing was done";
            }
            std::lock_guard<std::mutex> lock(mutex);
            item.read_polls = counters.polls_wire;
            ++counters.accepted;
            if (too_many) {
                ++counters.dropped;
                refusals.push_back(item);
            }
        }
    }

    void read_clients()
    {
        for (Client& client : clients) {
            if (client.dead) continue;
            //   已经给出具名拒绝、发送那一半也半关了的那些：在这里接着读 —— 读到的字节**丢掉**。
            if (client.draining) {
                drain_client(client);
                continue;
            }
            if (client.ready || client.answer_pending) continue;
            read_client(client);
        }
    }

    void read_client(Client& client)
    {
        char buffer[16384];
        for (;;) {
            const int got = ::recv(client.socket, buffer, sizeof(buffer), 0);
            if (got > 0) {
                client.last_progress_ms = now_ms();
                if (client.overflow) {
                    //   超限之后仍然把这一批读完，但只找那个 NUL：客户端要能把请求发完，
                    //   否则我们在它还在写的时候关连接，它读不到那句点名拒绝（只会看到 reset）。
                    if (memchr(buffer, 0, static_cast<std::size_t>(got)) != nullptr) client.ready = true;
                    continue;
                }
                if (client.incoming.size() + static_cast<std::size_t>(got) > kMaxRequestBytes) {
                    client.overflow = true;
                    client.incoming.clear();
                    continue;
                }
                client.incoming.append(buffer, static_cast<std::size_t>(got));
                continue;
            }
            if (got == 0) {
                client.saw_eof = true;
                break;
            }
            const int failure = WSAGetLastError();
            if (failure == WSAEWOULDBLOCK) break;
            client.dead = true;
            break;
        }
        if (client.ready) {
            if (client.ready_ms == 0) client.ready_ms = now_ms();
            return;
        }
        if (client.overflow) {
            //   超限的那一条：等那个 NUL 或者对端关掉写的那一半，再给点名拒绝。
            if (client.saw_eof) {
                client.ready = true;
                client.ready_ms = now_ms();
            }
            return;
        }
        const std::size_t nul = client.incoming.find('\0');
        if (nul != std::string::npos) {
            client.request = client.incoming.substr(0, nul);
            client.incoming.erase(0, nul + 1);
            client.ready = true;
            client.ready_ms = now_ms();
            return;
        }
        //   半关也算一条请求的结尾（客户端发完就 shutdown(WRITE) 是自然的「我说完了」）。
        if (client.saw_eof && !client.incoming.empty()) {
            client.request = client.incoming;
            client.incoming.clear();
            client.ready = true;
            client.ready_ms = now_ms();
        }
    }

    //   ★ 已经写出去那句具名拒绝、发送那一半也半关（FIN）之后的收尾：把客户端**还在写**的东西读完。
    //   这一条就是那句拒绝能**送到对端**的前提 —— 带着没读完的入站字节关一个 socket，系统会把它
    //   换成 RST，刚写出去的那句拒绝被冲掉，客户端只拿到一个裸 socket 错误。理由是 read_client()
    //   超限那条分支里写着的那一句（"客户端要能把请求发完，否则我们在它还在写的时候关连接，它读不到
    //   那句点名拒绝（只会看到 reset）"），这里照同一份说法的口径。
    //   读到的字节一律**丢掉**：这条请求已经具名拒绝过，什么都不做（它**不**进队列）。
    //   什么时候算"读干了"：对端关掉写的那一半（recv 返回 0），或者它终于把整条请求发完（见到结尾
    //   那个 NUL）—— 与超限那条分支等的是同两样东西。它一直写、也不收尾，就一直留着这条连接
    //   （名额仍受 kMaxClients 管）：这是"那句拒绝必须送得到"要付的价，超限那条分支今天付的是同一笔。
    void drain_client(Client& client)
    {
        char buffer[16384];
        for (;;) {
            const int got = ::recv(client.socket, buffer, sizeof(buffer), 0);
            if (got > 0) {
                client.last_progress_ms = now_ms();
                if (memchr(buffer, 0, static_cast<std::size_t>(got)) != nullptr) {
                    client.dead = true;
                    return;
                }
                continue;
            }
            if (got == 0) {
                client.dead = true;
                return;
            }
            if (WSAGetLastError() == WSAEWOULDBLOCK) return;   // 现在没得读：下一次轮询再来
            client.dead = true;
            return;
        }
    }

    //   一条完整请求从连接上搬进队列：这是**唯一**一个把请求交给窗口线程的地方。
    //   ★ 控制类请求（答案不依赖窗口线程）**不走这里**：本线程当场就把它答掉（绕过队列）。
    void hand_requests_over()
    {
        for (Client& client : clients) {
            if (client.dead || !client.ready || client.answer_pending) continue;
            const std::string text = client.request;
            const RequestName name = name_of(text);
            std::string control_op;
            const bool control = !client.overflow && is_control_request(name, &control_op);
            PendingRequest item;
            item.sequence = client.sequence;
            item.peer = client.peer;
            item.read_ms = client.ready_ms;
            item.modal_when_read = modal.load();
            item.op = control ? control_op : name.op;
            item.summary = name.summary;
            {
                std::lock_guard<std::mutex> lock(mutex);
                item.read_polls = counters.polls_wire;
                ++counters.received;
                if (client.overflow) {
                    item.refusal = "control_port: refusing: the request is larger than " +
                                   control_port_limits_text() +
                                   "; it was not run and nothing was done";
                    ++counters.dropped;
                    refusals.push_back(item);
                } else if (!control) {
                    item.text = text;
                    ++counters.queued;
                    queue.push_back(item);
                }
            }
            client.request.clear();
            client.answer_pending = true;
            //   ★ 这一条不排队：它在**这条线程**上被答掉，所以窗口线程被卡住时照样答得出来。
            if (control) answer_control_request(text, item);
        }
    }

    void timeout_clients()
    {
        const long long clock = now_ms();
        for (Client& client : clients) {
            if (client.dead) continue;
            //   ★ 已经把那句拒绝送出去、发送那一半也半关了的那些（draining）：那句拒绝不重复，但
            //   **无进展**那道时钟照样管它们 —— 收到拒绝之后既不接着写、也不收尾的客户端不能永远
            //   占着一个连接位。它还在写就是有进展（drain_client() 每收到一段字节都把那一格推到当下），
            //   所以"还在把整条请求送完"的客户端照旧留着；停下来了就按**同一个数**收掉，名额还回去。
            if (client.draining) {
                if (clock - client.last_progress_ms <= kClientTimeoutMs) continue;
                client.dead = true;
                continue;
            }
            if (client.ready || client.answer_pending) continue;
            if (clock - client.last_progress_ms <= kClientTimeoutMs) continue;
            //   客户端连上了却没把一条请求发完：具名拒绝 + 关闭（不静默挂着）—— 收尾那一步走
            //   "半关 + 把入站读干再关"，见 write_clients() 与 drain_client()。
            //   ★ 这句话要说清**这条限额管的是什么**：管的是"把整条请求送达"，不是"答案最多跑多久"
            //   —— 一条长活在这条限额下照样跑得完（它自己的限额是 send_timeout_ms，报在同一句里）。
            PendingRequest item;
            item.sequence = client.sequence;
            item.read_ms = clock;
            item.modal_when_read = modal.load();
            item.refusal =
                "control_port: refusing: the client had not delivered a whole request within " +
                std::to_string(kClientTimeoutMs) + " ms (" + control_port_limits_text() +
                "); that limit is about delivering the request, not about how long the answer may "
                "run; the connection was dropped and nothing was done";
            {
                std::lock_guard<std::mutex> lock(mutex);
                item.read_polls = counters.polls_wire;
                ++counters.dropped;
                refusals.push_back(item);
            }
            client.answer_pending = true;
            //   这一条拒绝不按"回完即关"关：客户端只是停了下来，随时可能接着写（见 drain_client()）。
            client.refused_unfinished = true;
        }
    }

    //   把窗口线程组装好的答案按序号交回它的连接。连接已经不在了（客户端超时那一档、对端关掉、
    //   发送超时把连接收了）就记一次 undelivered —— 看一眼计数就知道有没有答案写到了空处。
    void collect_answers()
    {
        std::deque<FinishedAnswer> taken;
        {
            std::lock_guard<std::mutex> lock(mutex);
            taken.swap(finished);
        }
        for (const FinishedAnswer& answer : taken) {
            Client* client = nullptr;
            for (Client& candidate : clients) {
                if (!candidate.dead && candidate.sequence == answer.sequence) {
                    client = &candidate;
                    break;
                }
            }
            if (client == nullptr) {
                std::lock_guard<std::mutex> lock(mutex);
                ++counters.undelivered;
                continue;
            }
            client->outgoing = answer.body;
            client->sent = 0;
            client->queued_ms = now_ms();
            client->answered = true;
            std::lock_guard<std::mutex> lock(mutex);
            ++counters.delivered;
        }
    }

    void write_clients()
    {
        //   ★ 部分发送**排队**，下一次轮询续写。非阻塞 socket 上用阻塞式 sendall 会在这里抛
        //   WSAEWOULDBLOCK 或者干脆把线程挂住 —— 两种都留下半截响应。
        for (Client& client : clients) {
            if (client.dead || !client.answered) continue;
            while (client.sent < client.outgoing.size()) {
                const std::size_t left = client.outgoing.size() - client.sent;
                const int chunk = static_cast<int>(left > 0x4000 ? 0x4000 : left);
                const int sent = ::send(client.socket, client.outgoing.data() + client.sent, chunk, 0);
                if (sent > 0) {
                    client.sent += static_cast<std::size_t>(sent);
                    continue;
                }
                if (sent < 0) {
                    const int failure = WSAGetLastError();
                    if (failure == WSAEWOULDBLOCK) break;   // 下一次轮询续写
                    client.dead = true;
                    break;
                }
                client.dead = true;
                break;
            }
            //   draining 的那些**不再进这一支**：它们的响应早就写完了，再进来一次会把下面那格
            //   "无进展"的起点一直往后推，那道界就永远不响。
            if (!client.dead && !client.draining && !client.outgoing.empty() &&
                client.sent >= client.outgoing.size()) {
                //   ★ 回完即关，只有一档例外：那条拒绝的理由是「整条请求没送达」的时候，客户端可能
                //   还在写，而带着没读完的入站字节关 socket 会被系统换成 RST，把刚送出去的那句拒绝
                //   冲掉。于是这里先把它那一半**半关**（已经写出去的那句拒绝 + FIN 照样送到），剩下的
                //   交给 drain_client()：它把客户端还在写的读完（或者对端关掉写的那一半）才关。
                if (client.refused_unfinished) {
                    if (::shutdown(client.socket, SD_SEND) != 0) {
                        client.dead = true;
                    } else {
                        client.draining = true;
                        //   那句拒绝刚刚送出去：从现在起数"无进展"（客户端要么接着写、要么收尾），
                        //   见 timeout_clients() 里管 draining 的那一支。
                        client.last_progress_ms = now_ms();
                    }
                } else {
                    client.dead = true;   // 回完即关
                }
            }
        }
    }

    void apply_send_timeout()
    {
        const long long clock = now_ms();
        for (Client& client : clients) {
            //   已经写完、只是还留着让客户端把该发的发完的那些（draining）不算：这条限额管的是
            //   "响应从排队到写完"，它的响应已经写完了。
            if (client.dead || client.draining || !client.answered) continue;
            if (clock - client.queued_ms <= kSendTimeoutMs) continue;
            //   响应写不出去（客户端不收）：到这里就**放弃**并关掉，而不是永远挂着。
            {
                std::lock_guard<std::mutex> lock(mutex);
                ++counters.dropped;
            }
            std::fprintf(stderr,
                         "[WARN] control_port: a response was still unsent %lld ms after it was "
                         "queued (%s); the connection was dropped\n",
                         static_cast<long long>(clock - client.queued_ms),
                         control_port_limits_text().c_str());
            std::fflush(stderr);
            client.dead = true;
        }
    }

    void reap_dead()
    {
        for (std::size_t i = 0; i < clients.size();) {
            if (clients[i].dead) {
                if (clients[i].socket != INVALID_SOCKET) ::closesocket(clients[i].socket);
                clients.erase(clients.begin() + static_cast<std::ptrdiff_t>(i));
                continue;
            }
            ++i;
        }
    }

    // ================= 端口线程：控制类请求（不排队，直接答） =================

    //   端口线程**直接**把一条答案交给它那条连接：控制类回答，以及 kill 清掉的那些排队请求的
    //   具名拒绝。同一条线程，所以不经过 finished 那条交回的路 —— 窗口线程被卡住时这条路照样
    //   走得通。回完即关由 write_clients() 照旧负责。
    void deliver_on_wire(unsigned long long sequence, const std::string& body)
    {
        Client* client = nullptr;
        for (Client& candidate : clients) {
            if (!candidate.dead && candidate.sequence == sequence) {
                client = &candidate;
                break;
            }
        }
        if (client == nullptr) {
            std::lock_guard<std::mutex> lock(mutex);
            ++counters.undelivered;
            return;
        }
        client->outgoing = body;
        client->sent = 0;
        client->queued_ms = now_ms();
        client->answered = true;
        std::lock_guard<std::mutex> lock(mutex);
        ++counters.delivered;
    }

    //   ★ kill 的契约（**只有这一处定义它**，别处不重复）：杀掉**正在跑的那一条** +
    //   **清空队列**（每一条排队的请求各回一句具名拒绝：什么都没做）+ **点名它杀掉了什么**
    //   （哪条请求、谁的、跑了多久）。退出码：杀掉了 = 0；什么都没在跑 = 1（跑了，但判定否）；
    //   被拒 = 2。它**绕过队列**（排在被它要杀的那条活后面等于没做），所以整段跑在端口线程上。
    PortOutcome do_kill(const PendingRequest& item, ControlFacts* facts)
    {
        RunningRequest victim;
        std::deque<PendingRequest> cleared;
        {
            std::lock_guard<std::mutex> lock(mutex);
            victim = running;
            running = RunningRequest();   // 杀掉之后就没有"正在跑"的那一条了
            cleared.swap(queue);          // 清空队列：后面排着的活不会立刻接管同一块画面
            counters.cleared += static_cast<long long>(cleared.size());
        }
        facts->killed = victim.active;
        facts->killed_op = victim.op;
        facts->killed_connection = victim.sequence;
        facts->killed_peer = victim.peer;
        facts->killed_running_ms = victim.active ? now_ms() - victim.started_ms : 0;
        facts->cleared = static_cast<long long>(cleared.size());

        //   它覆盖**两端**：失控的脚本（发一次解释器中断）与可协作取消的长活（置那个取消旗标，
        //   而那个旗标是任何线程都可以置的）。没有活的时候**什么都不做**。
        const bool interruptible = victim.active && script_running.load();
        if (victim.active) {
            if (AppSession* session = session_for_cancel.load()) session->request_export_cancel();
            //   只在解释器里**真的有一段 Python 在跑**的时候发那一次中断：否则它会落在**下一条**
            //   执行上（一次没人按过的打断变成静默状态）。
            if (interruptible) mmdm::interrupt_running_script();
        }

        const std::string victim_text =
            "the " + (victim.op.empty() ? std::string("unnamed") : victim.op) + " request" +
            (victim.summary.empty() ? std::string() : " (" + victim.summary + ")") +
            " from connection " + std::to_string(victim.sequence) + " (" + victim.peer +
            "), which had been running for " + std::to_string(facts->killed_running_ms) + " ms";

        //   每一条排队的请求各回一句**具名**拒绝：它什么都没做，而且说得出是谁把它清掉的。
        for (const PendingRequest& queued : cleared) {
            PortOutcome refused;
            refused.op = queued.op;
            refused.context = "execute";
            refused.refused = true;
            refused.exit_code = mmdm::exit_code_refused();
            refused.refusal =
                "control_port: refusing: a kill cleared the queue before this request ran; nothing was "
                "done (it was waiting behind " + victim_text + ")";
            refused.text = refused.refusal;
            const PortQueue readings = killed_wait_readings(queued);
            const std::string body =
                control_response_json(refused, now_ms() - queued.read_ms, readings, *facts, port) +
                std::string(1, '\0');
            deliver_on_wire(queued.sequence, body);
        }

        PortOutcome outcome;
        outcome.op = item.op;
        outcome.context = "execute";
        if (!victim.active) {
            outcome.exit_code = mmdm::exit_code_judged(false);
            outcome.text =
                "control_port: kill ran and the verdict is no: nothing was running on the window's "
                "thread, so there was nothing to kill" +
                (cleared.empty()
                     ? std::string(" and nothing was waiting in the queue")
                     : " (the " + std::to_string(cleared.size()) +
                           " request(s) waiting in the queue were refused by name: nothing was done for "
                           "them)");
            return outcome;
        }
        outcome.exit_code = mmdm::exit_code_judged(true);
        outcome.text =
            "control_port: kill killed " + victim_text + ": " +
            (interruptible
                 ? std::string("a single interpreter interrupt was raised for it")
                 : std::string("it was not running Python, so no interpreter interrupt was raised")) +
            ", and a cancellable long task was asked to cancel itself. " +
            (cleared.empty()
                 ? std::string("Nothing was waiting in the queue.")
                 : std::to_string(cleared.size()) +
                       " request(s) that were waiting behind it were refused by name (nothing was done "
                       "for them); the queue is empty now.");
        return outcome;
    }

    //   兜住一条控制类请求：解析 → 声明检查 → 该拒的拒、该杀的杀。**整段都在端口线程上**，
    //   所以窗口线程被卡住时这一条照样有答案。
    void answer_control_request(const std::string& text, const PendingRequest& item)
    {
        const long long began = now_ms();
        PortOutcome outcome;
        outcome.op = item.op;
        outcome.context = "execute";
        ControlFacts facts;
        JsonValue root;
        std::string problem;
        JsonReader reader(text);
        std::string undeclared;
        std::string extra;
        if (!reader.parse(&root, &problem) || root.kind != JsonValue::Kind::Object) {
            outcome = refusal_outcome(item.op, "execute",
                                      "control_port: refusing: the request is not one JSON object (" +
                                          problem + "); nothing was done");
        } else {
            undeclared = undeclared_field_refusal(root);
            if (undeclared.empty()) {
                for (const auto& pair : root.members) {
                    if (pair.first == "op") continue;
                    if (control_request_takes(item.op, pair.first)) continue;
                    if (extra.empty()) extra = pair.first;
                }
            }
            if (!undeclared.empty()) {
                outcome = refusal_outcome(item.op, "execute", undeclared);
            } else if (!extra.empty()) {
                outcome = refusal_outcome(
                    item.op, "execute",
                    "control_port: refusing: the request '" + item.op + "' takes " +
                        control_request_takes_text(item.op) + ", so '" + extra +
                        "' is not its argument (it would be silently ignored, so it is refused); "
                        "nothing was done");
            } else {
                outcome = do_kill(item, &facts);
            }
        }
        const PortQueue readings = wire_readings();
        const std::string body =
            control_response_json(outcome, now_ms() - began, readings, facts, port) + std::string(1, '\0');
        {
            std::lock_guard<std::mutex> lock(mutex);
            ++counters.control_answers;
        }
        deliver_on_wire(item.sequence, body);
    }

    // ---- 一次请求的派发：算子走注册表那一份，脚本走执行器那一份 ----
    PortOutcome run_request(const std::string& text)
    {
        PortOutcome outcome;
        outcome.op = "status";
        JsonValue root;
        std::string problem;
        JsonReader reader(text);
        if (!reader.parse(&root, &problem)) {
            return refusal_outcome("", "execute",
                                   "control_port: refusing: the request is not one JSON value (" +
                                       problem + "); nothing was done");
        }
        if (root.kind != JsonValue::Kind::Object) {
            return refusal_outcome("", "execute",
                                   "control_port: refusing: the request is not a JSON object; "
                                   "nothing was done");
        }
        //   字段的声明检查只有**一处**（端口线程那条控制类请求的路也问它）：同一份表、同一句点名。
        const std::string undeclared = undeclared_field_refusal(root);
        if (!undeclared.empty()) return refusal_outcome("", "execute", undeclared);

        const JsonValue* op = member_of(root, "op");
        if (op == nullptr || op->kind != JsonValue::Kind::String) {
            return refusal_outcome("", "execute",
                                   "control_port: refusing: the request has no 'op' field naming what "
                                   "it wants (one of: status / run_operator / run_script / widgets / kill); "
                                   "nothing was done");
        }
        const std::string name = op->text;
        outcome.op = name;
        if (name == "status") {
            outcome.text = "the control port on " + std::string(control_port_loopback_address()) +
                           " answered a status request without running anything";
            return outcome;
        }
        //   那条**按需**的只读 op：**窗口线程**上现读那两个控件自己那一份（这条请求跑在窗口
        //   线程上，所以它读到的就是此刻真的在被画的那份 —— 端口线程读控件是跨线程读，不许）。
        //   它什么都不跑 ⇒ 也不推控件（推它的是下面那两条跑过东西的）。
        if (name == "widgets") {
            outcome.widgets = window->live_widgets_json();
            outcome.text = "the window's live widget readings (the viewport's own scene and the timeline "
                           "panel's own frame / live range / slider) are in the widgets block; this "
                           "request ran nothing";
            return outcome;
        }
        if (name == "run_operator") return run_operator(root);
        if (name == "run_script") return run_script(root);
        return refusal_outcome(name, outcome.context,
                               "control_port: refusing: no request op named '" + name +
                                   "' (it declares: status / run_operator / run_script / widgets / kill); nothing "
                                   "was done");
    }

    bool context_of(const JsonValue& root, std::string* context, std::string* problem)
    {
        *context = "execute";
        const JsonValue* value = member_of(root, "context");
        if (value == nullptr) return true;
        if (value->kind != JsonValue::Kind::String) {
            *problem = "control_port: refusing: 'context' is not a string (execute or invoke); "
                       "nothing was done";
            return false;
        }
        if (value->text == "execute" || value->text == "invoke") {
            *context = value->text;
            return true;
        }
        *problem = "control_port: refusing: no execution context named '" + value->text +
                   "' (it declares: execute / invoke); nothing was done";
        return false;
    }

    //   交互上下文：窗口里那个会话的一次**便宜借用视图**（会话、选择、时间轴游标）。
    //   没有会话时它就是一个**答复**（scene 为空 ⇒ 算子自己的 poll 点名缺什么），不是没填的字段。
    mmdm::InteractionContext borrow_context()
    {
        mmdm::InteractionContext context;
        selected = mmdm::BoneSelection();
        AppSession& session = window->session();
        const int bone = session.state().selected_bone;
        if (bone >= 0) {
            selected.model = 0;
            selected.bones.push_back(static_cast<std::size_t>(bone));
        }
        context.selection = &selected;
        TimelineSession* timeline = session.timeline_session();
        if (timeline == nullptr) return context;
        context.scene = &timeline->scene_for_write_back();
        context.active_model = 0;
        context.frame = static_cast<mmdm::FrameIndex>(session.state().frame);
        context.journal = &timeline->undo_stack();
        context.ik_graph = timeline->ik_graph_for_write_back();
        return context;
    }

    PortOutcome run_operator(const JsonValue& root)
    {
        PortOutcome outcome;
        outcome.op = "run_operator";
        std::string problem;
        if (!context_of(root, &outcome.context, &problem)) {
            return refusal_outcome("run_operator", "execute", problem);
        }
        const JsonValue* name = member_of(root, "operator");
        if (name == nullptr || name->kind != JsonValue::Kind::String) {
            return refusal_outcome("run_operator", outcome.context,
                                   "control_port: refusing: a run_operator request has no 'operator' "
                                   "field naming the operator to run; nothing was done");
        }
        mmdm::Params params;
        const JsonValue* table = member_of(root, "params");
        if (table != nullptr) {
            if (table->kind != JsonValue::Kind::Object) {
                return refusal_outcome("run_operator", outcome.context,
                                       "control_port: refusing: 'params' is not an object of "
                                       "parameter names and values; nothing was done");
            }
            for (const auto& pair : table->members) {
                if (pair.second.kind != JsonValue::Kind::String &&
                    pair.second.kind != JsonValue::Kind::Number &&
                    pair.second.kind != JsonValue::Kind::Bool) {
                    return refusal_outcome("run_operator", outcome.context,
                                           "control_port: refusing: the parameter '" + pair.first +
                                               "' is not a string, a number or a boolean; nothing "
                                               "was done");
                }
                std::string value;
                if (pair.second.kind == JsonValue::Kind::Number) {
                    char buffer[64];
                    std::snprintf(buffer, sizeof(buffer), "%.17g", pair.second.number);
                    value = buffer;
                } else if (pair.second.kind == JsonValue::Kind::Bool) {
                    value = pair.second.boolean ? "true" : "false";
                } else {
                    value = pair.second.text;
                }
                params[pair.first] = value;
            }
        }

        mmdm::InteractionContext borrowed;
        mmdm::InteractionContext* context = nullptr;
        if (outcome.context == "invoke") {
            borrowed = borrow_context();
            context = &borrowed;
        }
        mmdm::OperatorResult result;
        std::string why;
        //   ★ 改编辑数据的算子必须在**一个事务**里跑：撤销栈只在 begin_gesture/end_gesture 之间收
        //   delta，事务外的 delta 会被记成 dangling 并在下一次 begin 时丢掉 —— 于是"agent 的每一步
        //   都进同一条撤销栈"这句话在端口这条路上就是假的。窗口那几条编辑路各自开一个（GizmoSession
        //   在 seam 之前开），这里开的是同一个东西：一条请求 = 一步撤销。
        //   要不要开跟着**声明**走（declares_edit_writes），所以不写数据的算子一条历史都不会多。
        const bool writes_edits = context != nullptr && declares_edit_writes(name->text);
        TimelineSession* edit_timeline = writes_edits ? window->session().timeline_session() : nullptr;
        std::unique_ptr<EditGesture> gesture;
        if (edit_timeline != nullptr) {
            //   同一个栈：borrow_context() 填进 context.journal 的就是它的 EditJournal 那一面
            //   （journal 只收 delta，开事务要的是 EditStack）。
            gesture.reset(new EditGesture(edit_timeline->undo_stack(), "control-port: " + name->text));
        }
        //   ★ 算子**只有一份**：命令行走的就是这个 call_operator()，所以「同一个参数组合在两个前端
        //   得到同一句点名、同一个退出码、同样的产物字节」是结构上成立的，不是两处对齐出来的。
        const mmdm::CallStatus status =
            mmdm::call_operator(name->text, params, result,
                                outcome.context == "invoke" ? mmdm::ExecutionPath::Invoke
                                                            : mmdm::ExecutionPath::Execute,
                                context, &why);
        //   ★ 改过编辑数据之后要把会话重新求值一次（与窗口那几条编辑路同一步）：活范围重算 + 帧缓存
        //   与世界作废 + 站在活范围里的那一帧重跑。不重算的话，同一帧读出来还是编辑前的字节（视图、
        //   dump 与烘焙读的都是它）—— 编辑"看得见"这件事是这一条请求的一部分。
        std::string refresh_note;
        if (writes_edits && status == mmdm::CallStatus::Ran) {
            refresh_note = window->session().refresh_after_edit();
        }
        //   ★ 这一条**真的跑了东西** ⇒ 窗口跟着会话走（时间轴挂活范围与当前帧、视口收下
        //   会话此刻那份字节、两个面板刷新）。收尾那一处只有一份（MainWindow::show_the_session_now()）
        //   —— 窗口自己的命令路走的是同一个函数，这里不是第二份判据。被拒的算子什么都没做 ⇒ 不推。
        if (status == mmdm::CallStatus::Ran) window->show_the_session_now();
        outcome.log = result.log;
        outcome.outputs = result.outputs;
        outcome.exit_code = mmdm::exit_code_for(status, result.ok);
        outcome.refused = outcome.exit_code == mmdm::exit_code_refused();
        std::string text;
        for (const std::string& line : result.log) {
            if (!text.empty()) text += "\n";
            text += line;
        }
        //   收尾那一步失败要说出来（它是**收尾**，不是拒绝：编辑已经落进会话里了）。
        if (!refresh_note.empty()) {
            if (!text.empty()) text += "\n";
            text += "[WARN] control_port: the session could not be re-evaluated after this edit:" + refresh_note;
        }
        outcome.text = text;
        if (outcome.refused) {
            outcome.refusal =
                why.empty() ? ("control_port: the operator '" + name->text + "' refused the call (" +
                               std::string(mmdm::call_status_name(status)) +
                               "); nothing was done")
                            : why;
            outcome.text = outcome.refusal;
        }
        return outcome;
    }

    PortOutcome run_script(const JsonValue& root)
    {
        PortOutcome outcome;
        outcome.op = "run_script";
        std::string problem;
        if (!context_of(root, &outcome.context, &problem)) {
            return refusal_outcome("run_script", "execute", problem);
        }

        const JsonValue* inline_code = member_of(root, "script");
        const JsonValue* file = member_of(root, "script_path");
        if (inline_code != nullptr && file != nullptr) {
            return refusal_outcome("run_script", outcome.context,
                                   "control_port: refusing: a run_script request names both 'script' "
                                   "and 'script_path' (they are two forms of the same thing, and "
                                   "silently picking one of them would be guessing); nothing was "
                                   "done");
        }
        std::string code;
        if (inline_code != nullptr) {
            if (inline_code->kind != JsonValue::Kind::String) {
                return refusal_outcome("run_script", outcome.context,
                                       "control_port: refusing: 'script' is not a string of code; "
                                       "nothing was done");
            }
            code = inline_code->text;
        } else if (file != nullptr) {
            if (file->kind != JsonValue::Kind::String) {
                return refusal_outcome("run_script", outcome.context,
                                       "control_port: refusing: 'script_path' is not a string; "
                                       "nothing was done");
            }
            std::ifstream input(file->text.c_str(), std::ios::binary);
            if (!input.good()) {
                return refusal_outcome("run_script", outcome.context,
                                       "control_port: refusing: cannot open the script '" +
                                           file->text + "'; nothing was done");
            }
            std::getline(input, code, '\0');
        } else {
            return refusal_outcome("run_script", outcome.context,
                                   "control_port: refusing: a run_script request has neither 'script' "
                                   "nor 'script_path' (inline code or a file path); nothing was done");
        }

        bool reuse = false;
        const JsonValue* space = member_of(root, "namespace");
        if (space != nullptr) {
            if (space->kind != JsonValue::Kind::String ||
                (space->text != "fresh" && space->text != "reuse")) {
                const std::string named =
                    space->kind == JsonValue::Kind::String ? space->text : std::string("(not a string)");
                return refusal_outcome("run_script", outcome.context,
                                       "control_port: refusing: no namespace named '" + named +
                                           "' (it declares: fresh / reuse); nothing was done");
            }
            reuse = space->text == "reuse";
        }

        //   ★ 执行器**只有一份**（cli/embedded_python.cpp 的 ScriptInterpreter）：控制台、命令行上的
        //   脚本入口与这个端口都调它。会话由**这一次**的绑定给出，绑与解都在执行之内完成。
        std::unique_ptr<mmdm::ScriptInterpreter> fresh;
        if (reuse) {
            if (interpreter == nullptr) interpreter.reset(new mmdm::ScriptInterpreter());
        } else {
            fresh.reset(new mmdm::ScriptInterpreter());
        }
        mmdm::ScriptInterpreter& runner = reuse ? *interpreter : *fresh;
        set_session_binding(binding.get());
        //   ★ 「解释器里此刻真的有一段 Python 在跑」：端口线程的 kill 只在它为真时才发那一次
        //   解释器中断（否则那一次中断会落在**下一条**执行上）。它盖住 run() 的整段。
        const ScriptRunningFlag script_running_here(&script_running);
        const mmdm::ScriptReport report = runner.run(code);
        clear_session_binding();
        if (binding != nullptr) binding->note(code, report);
        //   ★ 同一件事的另一半 —— 脚本跑过东西 ⇒ 窗口跟着会话走。没跑起来 / 被拒的那几条
        //   什么都没做 ⇒ 不推（它就是"只有跑了东西的请求触发它"那一条判据的另一半）。
        if (report.ran) window->show_the_session_now();
        outcome.text = report.text;
        outcome.traceback = report.traceback;
        outcome.exit_code = report.exit_code;
        if (report.refused || !report.ran) {
            outcome.refused = report.refused;
            outcome.refusal = report.refused ? report.refusal : report.problem;
            if (outcome.refusal.empty()) {
                outcome.refusal =
                    "control_port: the script did not run (" + report.problem + "); nothing was done";
            }
        }
        return outcome;
    }
};

ControlPort::ControlPort() : impl_(new Impl()) {}

ControlPort::~ControlPort() { stop(); }

bool ControlPort::listening() const
{
    if (impl_ == nullptr) return false;
    std::lock_guard<std::mutex> lock(impl_->mutex);
    return impl_->listening;
}
int ControlPort::port() const
{
    if (impl_ == nullptr) return 0;
    std::lock_guard<std::mutex> lock(impl_->mutex);
    return impl_->port;
}
std::string ControlPort::address() const
{
    if (impl_ == nullptr) return std::string();
    std::lock_guard<std::mutex> lock(impl_->mutex);
    return impl_->address;
}
std::string ControlPort::file() const { return impl_ != nullptr ? impl_->file : std::string(); }
std::string ControlPort::source() const { return impl_ != nullptr ? impl_->source : std::string(); }
long long ControlPort::polls() const
{
    if (impl_ == nullptr) return 0;
    std::lock_guard<std::mutex> lock(impl_->mutex);
    return impl_->counters.polls;
}
long long ControlPort::served() const
{
    if (impl_ == nullptr) return 0;
    std::lock_guard<std::mutex> lock(impl_->mutex);
    return impl_->counters.served;
}
long long ControlPort::dropped() const
{
    if (impl_ == nullptr) return 0;
    std::lock_guard<std::mutex> lock(impl_->mutex);
    return impl_->counters.dropped;
}
long long ControlPort::wire_polls() const
{
    if (impl_ == nullptr) return 0;
    std::lock_guard<std::mutex> lock(impl_->mutex);
    return impl_->counters.polls_wire;
}
bool ControlPort::modal_up() const { return impl_ != nullptr && impl_->modal.load(); }

namespace {

//   报出的三处之一：stdout **一行**。它由这一处生成，所以「三处是同一个数字」是结构上成立的。
std::string report_line(bool listening, const std::string& address, int port, const std::string& source,
                        const std::string& reason, const std::string& file, const std::string& warning)
{
    char pid[32];
    std::snprintf(pid, sizeof(pid), "%lld", static_cast<long long>(GetCurrentProcessId()));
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

ControlPortStart ControlPort::start(MainWindow& window, const ControlPortPlan& plan)
{
    ControlPortStart started;
    Impl& impl = *impl_;
    impl.window = &window;
    //   可协作取消的长活那一端交给端口线程的是**这个指针**（AppSession::request_export_cancel
    //   是任何线程都可以置的）：端口线程因此不碰 MainWindow，也不碰会话。
    impl.session_for_cancel.store(&window.session());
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

    //   ★ 监听 / accept / 收 / 排队 / 写都在**端口线程**上：这里只把它叫起来，然后等它把监听做完
    //   （拿到真的端口号或者一句具名拒绝）。窗口线程从这一刻起只从队列里取请求。
    impl.wanted_port = plan.port;
    impl.source = plan.source;
    Impl* const port_side = &impl;   // 端口线程按**指针**拿这一份实现：start() 返回后引用就没了
    impl.thread = std::thread([port_side]() { port_side->wire_loop(); });
    {
        std::unique_lock<std::mutex> lock(impl.mutex);
        impl.started_cv.wait_for(lock, std::chrono::seconds(10),
                                 [&impl]() { return impl.startup_ready; });
    }
    if (!impl.startup_problem.empty() || !impl.startup_ready) {
        impl.stop_thread();
        //   开不起来 = **具名拒绝**：窗口不跑、端口不写、进程按 rc=2 退出。
        started.refused = true;
        started.exit_code = mmdm::exit_code_refused();
        started.message =
            impl.startup_problem.empty()
                ? impl.cannot_listen_message(plan.port, "the port thread did not come up in 10 s")
                : impl.startup_problem;
        return started;
    }
    {
        std::lock_guard<std::mutex> lock(impl.mutex);
        impl.listening = true;
    }

    impl.binding.reset(new WindowSessionBinding(&window.session(), &window, has_a_real_window(),
                                                 std::string("control_port")));

    //   ★ 一个**中心取件流水**（QTimer，不许每请求一个定时器）：窗口线程每轮重算一次「有没有模态」
    //   并最多取一条请求执行。执行与响应组装都留在这条线程上（那两件事读的是活会话与活控件）。
    QObject::connect(&impl.drain_timer, &QTimer::timeout, &impl.drain_timer,
                     [this]() { impl_->drain(); });
    impl.drain_timer.start(control_port_poll_interval_ms());

    // ---- 端口文件（报出之二）：便携数据目录里那份 JSON，干净退出时删掉 ----
    const mmdm::DataDirs dirs = mmdm::resolve_data_dirs();
    std::string ensure_error;
    std::string warning;
    if (!mmdm::ensure_data_dirs(dirs, &ensure_error)) {
        warning = "the port file could not be placed: " + ensure_error;
    } else {
        const std::string path = port_file_path();
        char pid[32];
        std::snprintf(pid, sizeof(pid), "%lld", static_cast<long long>(GetCurrentProcessId()));
        std::string body = "{";
        body += json::quote("address") + ":" + json::quote(impl.address);
        body += "," + json::quote("port") + ":" + json::integer(impl.port);
        body += "," + json::quote("protocol") + ":" + json::quote(control_port_protocol());
        body += "," + json::quote("pid") + ":" + json::quote(pid);
        body += "," + json::quote("authentication") + ":" + json::quote("none");
        body += "," + json::quote("limits") + ":" + limits_json();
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
    started.address = impl.address;
    started.port = impl.port;
    started.file = impl.file;
    started.report_line =
        report_line(true, impl.address, impl.port, plan.source, plan.reason, impl.file, warning);

    // ---- 状态栏那一格（报出之一）：同一个数字，界面文案走语言目录 ----
    const std::string shown = impl.address + ":" + std::to_string(impl.port);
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
        //   还要过半个轮询间隔才轮到。标志的**维护**仍然只在这条线程上（这里与 drain() 两处）。
        impl.modal.store(impl.live_modal_up());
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
    impl.drain_timer.stop();
    //   端口线程收回来之后再动别的东西：join 之后它已经把监听、连接与 socket 库全收干净了
    //   （关连接只发生在它那一条线程上）。
    impl.stop_thread();
    impl.session_for_cancel.store(nullptr);   // 那一份活已经收回来了，它不再需要这个指针
    if (!impl.file.empty()) {
        std::remove(impl.file.c_str());
        impl.file.clear();
    }
    impl.interpreter.reset();
    impl.binding.reset();
    if (impl.window != nullptr) impl.window->set_control_port_text(QString());
    impl.window = nullptr;
}

}  // namespace gui
}  // namespace mmdm
