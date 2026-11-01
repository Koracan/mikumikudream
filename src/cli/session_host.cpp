#include "cli/session_host.h"
#include "core/env.h"

#ifdef _WIN32
#include <winsock2.h>
#include <ws2tcpip.h>
#include <windows.h>
#else
#error "the session host is implemented for Windows only (Win32 named pipes and process handles are the host there)"
#endif

#include "control/control_port.h"
#include "control/control_port_declaration.h"
#include "control/host.h"
#include "cpu_render/renderer.h"
#include "io/json_writer.h"
#include "operators/registry.h"
#include "runtime/data_dirs.h"
#include "session/app_session.h"
#include "session/offscreen_session.h"

#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <string>
#include <thread>
#include <vector>

namespace mmdm {
namespace {

constexpr int kStartWaitMs = 5000;

constexpr int kStopWaitMs = 10000;

constexpr int kClaimAttempts = 20;
constexpr int kClaimWaitMs = 1000;
constexpr int kClaimPollMs = 50;

const char *const kHostLineTag = "[SESSION] host ";
const char *const kStartLineTag = "[SESSION] start ";
const char *const kStopLineTag = "[SESSION] stop ";

long long current_process_id() { return static_cast<long long>(GetCurrentProcessId()); }

long long now_ms() {
    using namespace std::chrono;
    return duration_cast<milliseconds>(steady_clock::now().time_since_epoch()).count();
}

void say(const std::string &line) {
    std::fputs((line + "\n").c_str(), stdout);
    std::fflush(stdout);
}

void refuse(const std::string &why) {
    std::fprintf(stderr, "%s\n", mmdm::log_line(mmdm::LogLevel::Fail, why).c_str());
    std::fflush(stderr);
}

void warn(const std::string &what) {
    std::fprintf(stderr, "%s\n", mmdm::log_line(mmdm::LogLevel::Warn, what).c_str());
    std::fflush(stderr);
}

std::string port_line(const char *tag, const std::string &address, int port, long long pid) {
    std::string line = tag;
    line += "address=" + address;
    line += " port=" + std::to_string(port);
    line += " protocol=" + std::string(control_port_protocol());
    line += " pid=" + std::to_string(pid);
    line += " authentication=none";
    return line;
}

bool number_field_of(const std::string &line, const char *name, long long *value) {
    const std::string needle = std::string(" ") + name + "=";
    const std::size_t at = line.find(needle);
    if (at == std::string::npos)
        return false;
    const char *begin = line.c_str() + at + needle.size();
    char *end = nullptr;
    const long long parsed = std::strtoll(begin, &end, 10);
    if (end == begin)
        return false;
    *value = parsed;
    return true;
}

constexpr int kCanvasWidth = 1280;
constexpr int kCanvasHeight = 800;

struct PortExchange {
    bool connected = false;
    bool answered = false;
    std::string body;
    std::string problem;
};

struct SocketWorld {
    bool ready = false;

    SocketWorld() {
        WSADATA startup;
        ready = ::WSAStartup(MAKEWORD(2, 2), &startup) == 0;
    }
    ~SocketWorld() {
        if (ready)
            ::WSACleanup();
    }
    SocketWorld(const SocketWorld &) = delete;
    SocketWorld &operator=(const SocketWorld &) = delete;
};

// 请求以 NUL 结尾，客户端不半关；空闲连接两分钟后被环境拆掉。

PortExchange exchange_with_the_host(int port, const std::string &request) {
    PortExchange out;
    SOCKET sock = ::socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
    if (sock == INVALID_SOCKET) {
        out.problem = "no socket could be opened (Win32 error " + std::to_string(::WSAGetLastError()) + ")";
        return out;
    }
    sockaddr_in target{};
    target.sin_family = AF_INET;
    target.sin_port = htons(static_cast<u_short>(port));
    ::inet_pton(AF_INET, control_port_loopback_address(), &target.sin_addr);
    if (::connect(sock, reinterpret_cast<sockaddr *>(&target), sizeof(target)) != 0) {
        const int failure = ::WSAGetLastError();
        ::closesocket(sock);
        out.problem = "nothing is listening on " + std::string(control_port_loopback_address()) + ":" +
                      std::to_string(port) + " (Win32 error " + std::to_string(failure) + ")";
        return out;
    }
    out.connected = true;
    DWORD timeout = static_cast<DWORD>(control_port_send_timeout_ms());
    ::setsockopt(sock, SOL_SOCKET, SO_RCVTIMEO, reinterpret_cast<const char *>(&timeout), sizeof(timeout));

    const std::string payload = request + std::string(1, '\0');
    std::size_t sent = 0;
    while (sent < payload.size()) {
        const int wrote = ::send(sock, payload.data() + sent, static_cast<int>(payload.size() - sent), 0);
        if (wrote <= 0) {
            out.problem = "the request could not be sent (Win32 error " + std::to_string(::WSAGetLastError()) + ")";
            ::closesocket(sock);
            return out;
        }
        sent += static_cast<std::size_t>(wrote);
    }

    std::string body;
    char buffer[4096];
    for (;;) {
        const int got = ::recv(sock, buffer, sizeof(buffer), 0);
        if (got <= 0)
            break;
        body.append(buffer, static_cast<std::size_t>(got));
        if (body.find('\0') != std::string::npos) {
            out.answered = true;
            body.erase(body.find('\0'));
            break;
        }
        if (body.size() > control_port_max_request_bytes())
            break;
    }
    if (!out.answered && out.problem.empty()) {
        out.problem = "the port at " + std::string(control_port_loopback_address()) + ":" + std::to_string(port) +
                      " closed without answering";
    }
    out.body = body;
    ::closesocket(sock);
    return out;
}

// 判活只认连一次问答、收到本方协议号；读不回来就判否，不猜活着。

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

bool json_field_of(const std::string &json, const char *name, std::string *value) {
    const std::string needle = std::string("\"") + name + "\"";
    std::size_t at = 0;
    for (;;) {
        at = json.find(needle, at);
        if (at == std::string::npos)
            return false;
        std::size_t cursor = at + needle.size();
        while (cursor < json.size() && json[cursor] == ' ')
            ++cursor;
        if (cursor >= json.size() || json[cursor] != ':') {
            at += needle.size();
            continue;
        }
        ++cursor;
        while (cursor < json.size() && json[cursor] == ' ')
            ++cursor;
        if (cursor >= json.size())
            return false;
        if (json[cursor] == '"') {
            const std::size_t end = json.find('"', cursor + 1);
            if (end == std::string::npos)
                return false;
            *value = json.substr(cursor + 1, end - cursor - 1);
            return true;
        }
        std::size_t end = cursor;
        while (end < json.size() && json[end] != ',' && json[end] != '}' && json[end] != ' ' && json[end] != '\n' &&
               json[end] != '\r') {
            ++end;
        }
        if (end == cursor)
            return false;
        *value = json.substr(cursor, end - cursor);
        return true;
    }
}

struct PortFile {
    bool exists = false;
    bool readable = false;
    std::string path;
    std::string problem;
    int port = 0;
    long long pid = 0;
    std::string protocol;
};

PortFile read_the_port_file() {
    PortFile file;
    const mmdm::DataDirs dirs = mmdm::resolve_data_dirs();
    if (dirs.root.empty()) {
        file.problem = dirs.error.empty() ? std::string("this program reports no portable data root, so there is "
                                                        "nowhere a host could publish itself")
                                          : dirs.error;
        return file;
    }
    file.path = join_path(join_path(dirs.root, "config"), mmdm::control_port_published_file_name());
    if (::GetFileAttributesA(file.path.c_str()) == INVALID_FILE_ATTRIBUTES)
        return file;
    file.exists = true;
    std::ifstream input(file.path.c_str(), std::ios::binary);
    if (!input.good()) {
        file.problem = "the port file " + file.path + " exists but cannot be read";
        return file;
    }
    std::string body;
    std::getline(input, body, '\0');
    std::string port_text;
    if (!json_field_of(body, "port", &port_text)) {
        file.problem = "the port file " + file.path +
                       " is not one JSON object with a 'port' field, so "
                       "it says nothing about which host is here (it was written by a host of this "
                       "program; delete it to start a host here)";
        return file;
    }
    char *end = nullptr;
    const long number = std::strtol(port_text.c_str(), &end, 10);
    if (end == port_text.c_str() || *end != '\0' || number <= 0 || number > 65535) {
        file.problem = "the port file " + file.path + " names the port '" + port_text +
                       "', which is not a port number (delete it to start a host here)";
        return file;
    }
    file.port = static_cast<int>(number);
    std::string pid_text;
    if (json_field_of(body, "pid", &pid_text))
        file.pid = std::strtoll(pid_text.c_str(), nullptr, 10);
    std::string protocol;
    if (json_field_of(body, "protocol", &protocol))
        file.protocol = protocol;
    file.readable = true;
    return file;
}

std::string port_file_body(const std::string &address, int port, long long pid) {
    std::string body = "{";
    body += json::quote("address") + ":" + json::quote(address);
    body += "," + json::quote("port") + ":" + json::integer(port);
    body += "," + json::quote("protocol") + ":" + json::quote(control_port_protocol());
    body += "," + json::quote("pid") + ":" + json::quote(std::to_string(pid));
    body += "," + json::quote("authentication") + ":" + json::quote("none");
    body += "," + json::quote("limits") + ":" + control_port_limits_json();
    body += "}\n";
    return body;
}

std::wstring wide_path(const std::string &utf8) {
    if (utf8.empty())
        return std::wstring();
    const int size = ::MultiByteToWideChar(CP_UTF8, 0, utf8.data(), static_cast<int>(utf8.size()), nullptr, 0);
    if (size <= 0)
        return std::wstring();
    std::wstring out(static_cast<std::size_t>(size), L'\0');
    ::MultiByteToWideChar(CP_UTF8, 0, utf8.data(), static_cast<int>(utf8.size()), out.data(), size);
    return out;
}

std::string narrow_text(const std::wstring &utf16) {
    if (utf16.empty())
        return std::string();
    const int size =
        ::WideCharToMultiByte(CP_UTF8, 0, utf16.data(), static_cast<int>(utf16.size()), nullptr, 0, nullptr, nullptr);
    if (size <= 0)
        return std::string();
    std::string out(static_cast<std::size_t>(size), '\0');
    ::WideCharToMultiByte(CP_UTF8, 0, utf16.data(), static_cast<int>(utf16.size()), out.data(), size, nullptr, nullptr);
    return out;
}

// 端口文件用 CREATE_NEW 独占创建：先查再写在并发下两边都会先看过，会起两台。

enum class Claim { Mine, Taken, Failed };

Claim claim_the_port_file(const std::string &path, const std::string &body, std::string *problem) {
    if (path.empty()) {
        *problem = "this program reports no portable data root, so there is nowhere a host could "
                   "publish itself";
        return Claim::Failed;
    }
    const mmdm::DataDirs dirs = mmdm::resolve_data_dirs();
    std::string ensure_error;
    if (!mmdm::ensure_data_dirs(dirs, &ensure_error)) {
        *problem = "the portable data root could not be made ready (" + ensure_error + ")";
        return Claim::Failed;
    }
    const std::wstring native = wide_path(path);
    if (native.empty()) {
        *problem = "the port file path cannot be read as a Windows path";
        return Claim::Failed;
    }
    HANDLE handle = ::CreateFileW(native.c_str(), GENERIC_WRITE, FILE_SHARE_READ, nullptr, CREATE_NEW,
                                  FILE_ATTRIBUTE_NORMAL, nullptr);
    if (handle == INVALID_HANDLE_VALUE) {
        const DWORD why = ::GetLastError();
        if (why == ERROR_FILE_EXISTS || why == ERROR_ALREADY_EXISTS)
            return Claim::Taken;
        *problem = "cannot create " + path + " (Win32 error " + std::to_string(why) + ")";
        return Claim::Failed;
    }
    DWORD written = 0;
    const bool wrote = ::WriteFile(handle, body.data(), static_cast<DWORD>(body.size()), &written, nullptr) != 0 &&
                       written == static_cast<DWORD>(body.size());
    ::CloseHandle(handle);
    if (!wrote) {
        ::DeleteFileW(native.c_str());
        *problem = "cannot write " + path;
        return Claim::Failed;
    }
    return Claim::Mine;
}

bool remove_the_port_file(const std::string &path, int port, long long pid) {
    if (path.empty())
        return false;
    const PortFile file = read_the_port_file();
    if (!file.readable || file.path != path)
        return false;
    if (file.port != port)
        return false;
    if (file.pid != 0 && pid != 0 && file.pid != pid)
        return false;
    return std::remove(path.c_str()) == 0;
}

struct Liveness {
    bool connected = false;
    bool answered = false;
    bool ours = false;
    std::string problem;
};

//  一条会立刻被拒的请求就是这台宿主的探针：谁在这个号上答得出五格，谁就是这一版的控制端口
//  （旧形状答的是另一种信封，所以形状本身就分得出对面是不是这一版）。

Liveness ask_the_host(int port) {
    Liveness out;
    const PortExchange exchange = exchange_with_the_host(port, "{\"type\":\"no_such_request_type\"}");
    out.connected = exchange.connected;
    out.answered = exchange.answered;
    out.problem = exchange.problem;
    if (!exchange.answered)
        return out;
    std::string status;
    if (!json_field_of(exchange.body, "status", &status) || status != "error") {
        out.problem = "what answered there is not one control port answer of this version (no error status for a"
                      " request it does not serve)";
        return out;
    }
    std::string message;
    if (!json_field_of(exchange.body, "message", &message)) {
        out.problem = "what answered there carries no message cell";
        return out;
    }
    out.ours = true;
    return out;
}

enum class HostHere { NoRoot, NoFile, Unreadable, Stale, Alive };

struct HostLook {
    HostHere state = HostHere::NoFile;
    std::string path;
    int port = 0;
    long long pid = 0;
    std::string protocol;
    Liveness liveness;
    std::string why;
    bool cleared = false;
};

HostLook look_for_the_host() {
    HostLook look;
    const PortFile file = read_the_port_file();
    look.path = file.path;
    if (file.path.empty()) {
        look.state = HostHere::NoRoot;
        look.why = file.problem;
        return look;
    }
    if (!file.exists) {
        look.state = HostHere::NoFile;
        return look;
    }
    if (!file.readable) {
        look.state = HostHere::Unreadable;
        look.why = file.problem;
        return look;
    }
    look.port = file.port;
    look.pid = file.pid;
    look.protocol = file.protocol;
    look.liveness = ask_the_host(file.port);
    if (look.liveness.ours && (file.protocol.empty() || file.protocol == std::string(control_port_protocol()))) {
        look.state = HostHere::Alive;
        return look;
    }
    if (look.liveness.ours) {
        look.liveness.problem =
            "that port file says protocol=" + file.protocol + ", not " + std::string(control_port_protocol());
    }
    look.state = HostHere::Stale;
    look.cleared = std::remove(file.path.c_str()) == 0;
    return look;
}

std::string already_serving_text(const HostLook &look, const char *gesture) {
    return std::string(gesture) + ": a host is already serving this data root: port=" + std::to_string(look.port) +
           " pid=" + (look.pid > 0 ? std::to_string(look.pid) : std::string("(not in that file)")) + ", published in " +
           look.path + (look.protocol.empty() ? std::string() : (", protocol=" + look.protocol)) +
           "; a second host was not started; nothing was done";
}

std::string stale_file_text(const HostLook &look) {
    std::string what = "the port file " + look.path + " named " + std::string(control_port_loopback_address()) + ":" +
                       std::to_string(look.port) +
                       (look.pid > 0 ? (" (pid " + std::to_string(look.pid) + ")") : std::string());
    std::string why = look.liveness.connected
                          ? ("nothing answered there as " + std::string(control_port_protocol()) +
                             (look.liveness.problem.empty() ? std::string() : (" (" + look.liveness.problem + ")")))
                          : ("no one was listening there" +
                             (look.liveness.problem.empty() ? std::string() : (" (" + look.liveness.problem + ")")));
    return what + ", and " + why + "; that stale file was " +
           (look.cleared ? std::string("removed") : std::string("not removed (deleting it failed)")) +
           " instead of being trusted";
}

struct SessionGesture {
    std::string name;
    int port = 0;
    bool port_given = false;
};

const char *const kGestureNames[] = {"start", "stop", "host"};

std::string gesture_names_text() {
    std::string out;
    for (const char *name : kGestureNames) {
        if (!out.empty())
            out += " / ";
        out += name;
    }
    return out;
}

bool port_value_of(const std::string &text, int *port, std::string *problem) {
    if (text.empty()) {
        *problem = "--port needs a port number after it (0 lets the system pick a free one)";
        return false;
    }
    char *end = nullptr;
    const long number = std::strtol(text.c_str(), &end, 10);
    if (end == nullptr || *end != '\0' || number < 0 || number > 65535) {
        *problem = "--port " + text +
                   " is not a port number (0 to 65535, 0 lets the system pick a free "
                   "one)";
        return false;
    }
    *port = static_cast<int>(number);
    return true;
}

bool parse_session_gesture(const std::vector<std::string> &args, SessionGesture *gesture, std::string *problem) {
    if (args.empty()) {
        *problem = "--session needs one of these values: " + gesture_names_text() +
                   " (--session on its own would be silently ignored, so it is refused); nothing was "
                   "done";
        return false;
    }
    const std::string name = args[0];
    bool known = false;
    for (const char *candidate : kGestureNames) {
        if (name == candidate)
            known = true;
    }
    if (!known) {
        *problem = "--session got '" + name + "', which is not one of " + gesture_names_text() + "; nothing was done";
        return false;
    }
    gesture->name = name;
    for (std::size_t i = 1; i < args.size(); ++i) {
        const std::string &token = args[i];
        if (token.compare(0, 7, "--port=") == 0) {
            if (gesture->port_given) {
                *problem = "--session " + name + " got --port twice (it takes this one once); nothing was done";
                return false;
            }
            if (!port_value_of(token.substr(7), &gesture->port, problem))
                return false;
            gesture->port_given = true;
            continue;
        }
        if (token == "--port") {
            if (gesture->port_given) {
                *problem = "--session " + name + " got --port twice (it takes this one once); nothing was done";
                return false;
            }
            const std::string value = i + 1 < args.size() ? args[++i] : std::string();
            if (!port_value_of(value, &gesture->port, problem))
                return false;
            gesture->port_given = true;
            continue;
        }
        *problem = "--session " + name + " has no option named '" + token +
                   "' (this gesture takes --port <n> here; the rest of its arguments would be silently "
                   "ignored, so they are refused); nothing was done";
        return false;
    }
    if (gesture->name == "stop" && gesture->port_given) {
        *problem = "--session stop does not take --port any more: which host is meant comes from the "
                   "port file the host published in this program's data root (config/" +
                   std::string(control_port_published_file_name()) +
                   "), so there is exactly one reading of it; the number that start printed is no "
                   "longer how this gesture finds a host; nothing was done";
        return false;
    }
    return true;
}

//  这一台宿主没有窗口，所以没有一扇窗可以关：它的收尾只有两条路 —— 信号（Ctrl+C / Ctrl+Break /
//  控制台被关掉）与按进程号（--session stop 结束那个号）。主循环只认前者。

std::atomic<bool> stop_when_signalled{false};

BOOL WINAPI leave_the_loop_on_a_signal(DWORD signal) {
    if (signal == CTRL_C_EVENT || signal == CTRL_BREAK_EVENT || signal == CTRL_CLOSE_EVENT) {
        stop_when_signalled.store(true);
        return TRUE;
    }
    return FALSE;
}

class CliHostDrain final : public mmdm::HostDrain {
  public:
    void begin(mmdm::QueueDrainer &queue) override {
        queue_ = &queue;
        ::SetConsoleCtrlHandler(leave_the_loop_on_a_signal, TRUE);
        while (!stop_when_signalled.load()) {
            queue_->drain_once();
            std::this_thread::sleep_for(std::chrono::milliseconds(control_port_poll_interval_ms()));
        }
    }

    void end() override {
        ::SetConsoleCtrlHandler(leave_the_loop_on_a_signal, FALSE);
        queue_ = nullptr;
    }

  private:
    mmdm::QueueDrainer *queue_ = nullptr;
};

int run_the_host(const SessionGesture &gesture) {
    mmdm::SessionHost &host = mmdm::SessionHost::the_one(mmdm::gui::HostFacts());
    host.session().use_the_surface(std::string(kControlPortSurface));
    //   这一台宿主没有窗口：它装配的那块画布就是它每一次调用交出去的那一对像素。
    host.the_canvas_is(kCanvasWidth, kCanvasHeight);
    //   这一台宿主缺省用哪个渲染器：cpu（它不需要任何图形后端，所以每一版程序里都兑现得了）。
    //   会话自己的初值就是它 —— 这一句是**这一台宿主说的一次**（窗口那一跑说的是 gpu）。
    host.session().the_host_draws_with(cpu_render::kCpuRendererName);
    mmdm::ControlPort &port = host.port();

    const mmdm::PortWireStart wire = port.start_the_wire(gesture.port);
    if (wire.refused) {
        say(wire.message);
        return wire.exit_code;
    }

    const PortFile file = read_the_port_file();
    const std::string body = port_file_body(wire.address, wire.port, current_process_id());
    std::string claim_problem = "another host is claiming this data root right now";
    bool claimed = false;
    if (const char *const hold = mmdm::environment("MMDM_SESSION_HOST_CLAIM_HOLD"); hold != nullptr && *hold != '\0') {
        std::this_thread::sleep_for(std::chrono::milliseconds(std::strtoll(hold, nullptr, 10)));
    }
    const long long claim_deadline = now_ms() + kClaimWaitMs;
    for (int attempt = 0; attempt < kClaimAttempts; ++attempt) {
        const Claim claim = claim_the_port_file(file.path, body, &claim_problem);
        if (claim == Claim::Mine) {
            claimed = true;
            break;
        }
        if (claim == Claim::Failed)
            break;
        const HostLook there = look_for_the_host();
        if (there.state == HostHere::Alive) {
            port.stop();
            say(mmdm::log_line(mmdm::LogLevel::Fail, already_serving_text(there, "--session host")));
            return mmdm::exit_code_refused();
        }
        if (there.state == HostHere::Stale) {
            if (there.cleared)
                warn(stale_file_text(there));
            continue;
        }
        claim_problem = there.why.empty() ? claim_problem : there.why;
        if (now_ms() >= claim_deadline)
            break;
        std::this_thread::sleep_for(std::chrono::milliseconds(kClaimPollMs));
    }
    if (!claimed) {
        port.stop();
        say(mmdm::log_line(mmdm::LogLevel::Fail,
                           "--session host: this host cannot claim " + file.path + " (" + claim_problem +
                               "), so nothing could see it or ask it to go down; the port was taken "
                               "down again and nothing is left running"));
        return mmdm::exit_code_refused();
    }

    const char *const publishing = mmdm::environment("MMDM_SESSION_HOST_PUBLISH");
    if (publishing == nullptr || std::string(publishing) != "silent") {
        say(port_line(kHostLineTag, wire.address, wire.port, current_process_id()));
    }

    CliHostDrain drain;
    drain.begin(port);
    drain.end();

    //   离屏那几张图的设备、目标与核心在这里点名还回去：这台宿主活得比它所在的栈还久，等到析构才放，
    //   放的就是一块已经不在的图形设备。
    if (const std::string released = mmdm::let_go_of_the_offscreen_session(); !released.empty())
        say(mmdm::log_line(mmdm::LogLevel::Ok, released));
    port.stop();
    remove_the_port_file(file.path, wire.port, current_process_id());
    return mmdm::exit_code_judged(true);
}

std::wstring this_executable() {
    std::vector<wchar_t> buffer(1024);
    for (;;) {
        const DWORD got = ::GetModuleFileNameW(nullptr, buffer.data(), static_cast<DWORD>(buffer.size()));
        if (got == 0)
            return std::wstring();
        if (got < buffer.size() - 1)
            return std::wstring(buffer.data(), got);
        buffer.resize(buffer.size() * 2);
    }
}

std::wstring host_command_line(const std::wstring &exe, int port) {
    return std::wstring(1, L'"') + exe + std::wstring(1, L'"') + L" --session host --port " + std::to_wstring(port);
}

struct Publication {
    bool published = false;
    long long port = 0;
    long long pid = 0;
    bool child_gone = false;
    bool timed_out = false;
    std::string other_lines;
};

Publication wait_for_the_publication(HANDLE read_end, HANDLE child, int wait_ms) {
    Publication out;
    std::string incoming;
    const long long deadline = now_ms() + wait_ms;
    for (;;) {
        char buffer[4096];
        DWORD available = 0;
        DWORD got = 0;
        if (::PeekNamedPipe(read_end, nullptr, 0, nullptr, &available, nullptr) && available > 0 &&
            ::ReadFile(read_end, buffer, sizeof(buffer), &got, nullptr) && got > 0) {
            incoming.append(buffer, got);
            std::size_t begin = 0;
            for (;;) {
                const std::size_t end = incoming.find('\n', begin);
                if (end == std::string::npos)
                    break;
                const std::string line = incoming.substr(begin, end - begin);
                begin = end + 1;
                if (line.compare(0, std::strlen(kHostLineTag), kHostLineTag) == 0) {
                    long long port = 0;
                    long long pid = 0;
                    if (number_field_of(line, "port", &port) && number_field_of(line, "pid", &pid)) {
                        out.published = true;
                        out.port = port;
                        out.pid = pid;
                    }
                } else if (!line.empty()) {
                    if (!out.other_lines.empty())
                        out.other_lines += "\n";
                    out.other_lines += line;
                }
            }
            incoming.erase(0, begin);
            continue;
        }
        if (out.published)
            return out;
        if (::WaitForSingleObject(child, 0) == WAIT_OBJECT_0) {
            out.child_gone = true;
            return out;
        }
        if (now_ms() >= deadline) {
            out.timed_out = true;
            return out;
        }
        std::this_thread::sleep_for(std::chrono::milliseconds(5));
    }
}

int start_the_host(const SessionGesture &gesture) {
    {
        const SocketWorld sockets;
        if (!sockets.ready) {
            refuse("--session start: the socket library did not start (WSAStartup failed), so this "
                   "program cannot ask whether a host is already serving this data root; nothing was "
                   "done");
            return mmdm::exit_code_refused();
        }
        const HostLook here = look_for_the_host();
        if (here.state == HostHere::Alive) {
            refuse(already_serving_text(here, "--session start"));
            return mmdm::exit_code_refused();
        }
        if (here.state == HostHere::Unreadable) {
            refuse(std::string("--session start: ") + here.why + "; nothing was done");
            return mmdm::exit_code_refused();
        }
        if (here.state == HostHere::Stale)
            warn(stale_file_text(here));
        if (here.state == HostHere::NoRoot) {
            refuse(std::string("--session start: ") + here.why + "; nothing was done");
            return mmdm::exit_code_refused();
        }
    }

    const std::wstring exe = this_executable();
    if (exe.empty()) {
        refuse("--session start: this program's own path could not be read (GetModuleFileNameW "
               "failed), so the host process cannot be started; nothing was done");
        return mmdm::exit_code_refused();
    }

    SECURITY_ATTRIBUTES inheritable{};
    inheritable.nLength = sizeof(inheritable);
    inheritable.bInheritHandle = TRUE;
    HANDLE read_end = nullptr;
    HANDLE write_end = nullptr;
    if (!::CreatePipe(&read_end, &write_end, &inheritable, 0)) {
        refuse("--session start: the pipe the host publishes its port on could not be created; "
               "nothing was done");
        return mmdm::exit_code_refused();
    }
    ::SetHandleInformation(read_end, HANDLE_FLAG_INHERIT, 0);

    HANDLE nothing = ::CreateFileW(L"NUL", GENERIC_READ | GENERIC_WRITE, FILE_SHARE_READ | FILE_SHARE_WRITE,
                                   &inheritable, OPEN_EXISTING, 0, nullptr);
    if (nothing == INVALID_HANDLE_VALUE) {
        ::CloseHandle(read_end);
        ::CloseHandle(write_end);
        refuse("--session start: the null device could not be opened for the host process's own "
               "streams; nothing was done");
        return mmdm::exit_code_refused();
    }

    // 子进程继承面收成白名单，否则父进程一切可继承句柄都会过去。

    HANDLE inherited[2] = {write_end, nothing};
    SIZE_T attribute_size = 0;
    ::InitializeProcThreadAttributeList(nullptr, 1, 0, &attribute_size);
    std::vector<char> attribute_buffer(attribute_size);
    STARTUPINFOEXW startup{};
    startup.StartupInfo.cb = sizeof(startup);
    startup.StartupInfo.dwFlags = STARTF_USESTDHANDLES;
    startup.StartupInfo.hStdInput = nothing;
    startup.StartupInfo.hStdOutput = write_end;
    startup.StartupInfo.hStdError = nothing;
    startup.lpAttributeList = reinterpret_cast<LPPROC_THREAD_ATTRIBUTE_LIST>(attribute_buffer.data());
    const BOOL list_ready = ::InitializeProcThreadAttributeList(startup.lpAttributeList, 1, 0, &attribute_size) &&
                            ::UpdateProcThreadAttribute(startup.lpAttributeList, 0, PROC_THREAD_ATTRIBUTE_HANDLE_LIST,
                                                        inherited, sizeof(inherited), nullptr, nullptr);

    std::wstring command = host_command_line(exe, gesture.port);
    PROCESS_INFORMATION child{};
    const BOOL started =
        list_ready && ::CreateProcessW(exe.c_str(), command.data(), nullptr, nullptr, TRUE,
                                       EXTENDED_STARTUPINFO_PRESENT, nullptr, nullptr, &startup.StartupInfo, &child);
    const DWORD why = ::GetLastError();
    if (list_ready)
        ::DeleteProcThreadAttributeList(startup.lpAttributeList);
    ::CloseHandle(write_end);
    ::CloseHandle(nothing);
    if (!started) {
        ::CloseHandle(read_end);
        refuse("--session start: the host process could not be started (Win32 error " +
               std::to_string(static_cast<long long>(why)) + "); nothing was done");
        return mmdm::exit_code_refused();
    }
    ::CloseHandle(child.hThread);
    const long long child_pid = static_cast<long long>(child.dwProcessId);

    const Publication publication = wait_for_the_publication(read_end, child.hProcess, kStartWaitMs);
    ::CloseHandle(read_end);

    if (publication.published) {
        ::CloseHandle(child.hProcess);
        say(port_line(kStartLineTag, control_port_loopback_address(), static_cast<int>(publication.port),
                      publication.pid));
        return mmdm::exit_code_judged(true);
    }

    if (publication.timed_out) {
        ::TerminateProcess(child.hProcess, 1);
        ::WaitForSingleObject(child.hProcess, 5000);
    } else {
        ::WaitForSingleObject(child.hProcess, 5000);
    }
    ::CloseHandle(child.hProcess);
    refuse("--session start: the host process " + std::to_string(child_pid) +
           (publication.timed_out ? " did not publish its port within " + std::to_string(kStartWaitMs) +
                                        " ms; it was killed and nothing is left running"
                                  : " exited before it published its port") +
           " (nothing was done)");
    if (!publication.other_lines.empty()) {
        std::fprintf(stderr, "%s\n", publication.other_lines.c_str());
        std::fflush(stderr);
    }
    return mmdm::exit_code_refused();
}

enum class ProcessHere { Gone, Ours, AnotherProgram, Unreadable };

struct ProcessLook {
    ProcessHere state = ProcessHere::Gone;
    HANDLE handle = nullptr;
    std::string image;
    unsigned long why = 0;
};

bool same_path(const std::wstring &one, const std::wstring &other) {
    if (one.empty() || other.empty())
        return false;
    return ::CompareStringOrdinal(one.c_str(), -1, other.c_str(), -1, TRUE) == CSTR_EQUAL;
}

ProcessLook look_for_the_published_process(long long pid) {
    ProcessLook look;
    if (pid <= 0 || pid > 0xFFFFFFFFll) {
        look.state = ProcessHere::Gone;
        return look;
    }
    look.handle = ::OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION | PROCESS_TERMINATE | SYNCHRONIZE, FALSE,
                                static_cast<DWORD>(pid));
    if (look.handle == nullptr) {
        look.why = ::GetLastError();
        look.state = look.why == ERROR_INVALID_PARAMETER ? ProcessHere::Gone : ProcessHere::Unreadable;
        return look;
    }
    std::vector<wchar_t> buffer(1024);
    DWORD size = static_cast<DWORD>(buffer.size());
    if (!::QueryFullProcessImageNameW(look.handle, 0, buffer.data(), &size)) {
        look.why = ::GetLastError();
        look.state = ProcessHere::Unreadable;
        ::CloseHandle(look.handle);
        look.handle = nullptr;
        return look;
    }
    const std::wstring image(buffer.data(), size);
    look.image = narrow_text(image);
    if (same_path(image, this_executable())) {
        look.state = ProcessHere::Ours;
        return look;
    }
    look.state = ProcessHere::AnotherProgram;
    ::CloseHandle(look.handle);
    look.handle = nullptr;
    return look;
}

std::string stale_process_text(const PortFile &file, bool removed) {
    return "the port file " + file.path + " named " + std::string(control_port_loopback_address()) + ":" +
           std::to_string(file.port) + " (pid " + std::to_string(file.pid) + "), and pid " + std::to_string(file.pid) +
           " is not in the process list; that stale file was " +
           (removed ? std::string("removed") : std::string("not removed (deleting it failed)")) +
           " instead of being trusted";
}

std::string stop_line(const std::string &address, int port, long long pid, bool gone) {
    std::string line = kStopLineTag;
    line += "address=" + address;
    line += " port=" + std::to_string(port);
    line += " protocol=" + std::string(control_port_protocol());
    line += " pid=" + std::to_string(pid);
    line += " authentication=none";
    line += " exit_code=" + std::to_string(gone ? 0 : 1);
    line += " reason=";
    line += '"';
    line += gone ? "the process this data root published was ended by pid and is no longer in the process list"
                 : "the process this data root published was asked to end and was still in the process list "
                   "within " +
                       std::to_string(kStopWaitMs) + " ms";
    line += '"';
    return line;
}

int stop_the_host() {
    const PortFile file = read_the_port_file();
    if (file.path.empty()) {
        refuse("--session stop: " +
               (file.problem.empty() ? std::string("this program reports no portable data root, so there is "
                                                   "nowhere a host could have published itself")
                                     : file.problem) +
               "; nothing was done");
        return mmdm::exit_code_refused();
    }
    if (!file.exists) {
        refuse("--session stop: no host is serving this data root (there is no " + file.path +
               "), so there was nothing to end; nothing was done");
        return mmdm::exit_code_refused();
    }
    if (!file.readable) {
        refuse("--session stop: " + file.problem + "; nothing was done");
        return mmdm::exit_code_refused();
    }
    const int port = file.port;
    const long long pid = file.pid;
    if (pid <= 0) {
        refuse("--session stop: the port file " + file.path + " names " + std::string(control_port_loopback_address()) +
               ":" + std::to_string(port) +
               " but no pid, so there is no process this gesture could end; nothing was done");
        return mmdm::exit_code_refused();
    }

    ProcessLook there = look_for_the_published_process(pid);
    if (there.state == ProcessHere::Gone) {
        const bool removed = std::remove(file.path.c_str()) == 0;
        refuse("--session stop: " + stale_process_text(file, removed) + "; nothing was done");
        return mmdm::exit_code_refused();
    }
    if (there.state == ProcessHere::Unreadable) {
        refuse("--session stop: the port file " + file.path + " names pid " + std::to_string(pid) +
               ", which cannot be read as a running process (Win32 error " + std::to_string(there.why) +
               "); nothing was done");
        return mmdm::exit_code_refused();
    }
    if (there.state == ProcessHere::AnotherProgram) {
        const std::string image = there.image;
        refuse("--session stop: the port file " + file.path + " named " + std::string(control_port_loopback_address()) +
               ":" + std::to_string(port) + " (pid " + std::to_string(pid) + "), and that pid is " + image +
               ", which is not this program; this gesture ends only the background host this program starts, "
               "and a host with a window lives until that window closes; nothing was done");
        return mmdm::exit_code_refused();
    }

    const bool ended = ::TerminateProcess(there.handle, 1) != 0;
    const unsigned long end_problem = ended ? 0 : ::GetLastError();
    bool gone = ended && ::WaitForSingleObject(there.handle, static_cast<DWORD>(kStopWaitMs)) == WAIT_OBJECT_0;
    const bool already_gone = !ended && ::WaitForSingleObject(there.handle, 0) == WAIT_OBJECT_0;
    ::CloseHandle(there.handle);
    there.handle = nullptr;
    if (!ended && !already_gone) {
        refuse("--session stop: the process this data root published (pid " + std::to_string(pid) +
               ") could not be ended (Win32 error " + std::to_string(end_problem) + "); nothing was done");
        return mmdm::exit_code_refused();
    }
    gone = gone || already_gone;

    bool file_removed = false;
    if (gone)
        file_removed = remove_the_port_file(file.path, port, pid);

    say(stop_line(control_port_loopback_address(), port, pid, gone));
    if (gone && !file_removed) {
        const PortFile still_there = read_the_port_file();
        if (still_there.exists) {
            warn("--session stop: the host went down but " + still_there.path + " is still there (it names port=" +
                 std::to_string(still_there.port) + "); the next start will see it as stale, name it and remove it");
        }
    }
    return gone ? mmdm::exit_code_judged(true) : mmdm::exit_code_judged(false);
}

}

int run_session_gesture(const std::vector<std::string> &args) {
    SessionGesture gesture;
    std::string problem;
    if (!parse_session_gesture(args, &gesture, &problem)) {
        refuse(problem);
        return mmdm::exit_code_refused();
    }
    if (gesture.name == "host")
        return run_the_host(gesture);
    if (gesture.name == "start")
        return start_the_host(gesture);
    return stop_the_host();
}

}
