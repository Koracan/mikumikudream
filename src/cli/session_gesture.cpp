#include "cli/session_gesture.h"

#include "core/env.h"
#include "core/log_line.h"
#include "host/control_port.h"
#include "host/control_port_declaration.h"
#include "host/python_script.h"
#include "host/session_host.h"
#include "core/json_writer.h"
#include "core/text_builder.h"
#include "io/json_reader.h"
#include "operators/answer.h"
#include "operators/operator.h"
#include "operators/scope.h"
#include "runtime/data_dirs.h"
#include "session/session.h"
#include "session/undo.h"
#include "session/view.h"

#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <memory>
#include <optional>
#include <string>
#include <string_view>
#include <thread>
#include <vector>

#ifdef _WIN32
#include <winsock2.h>
#include <ws2tcpip.h>
#include <windows.h>
#else
#include <arpa/inet.h>
#include <fcntl.h>
#include <netinet/in.h>
#include <poll.h>
#include <signal.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <unistd.h>
#include <cerrno>
#endif

namespace mmdm {
namespace cli {

namespace {

//   What one request means, answered here: the port below owns the wire, and this front end owns the session a request
//   runs on, so the two things the port cannot do itself are done by this.
class ThePortsErrands final : public PortErrands {
  public:
    explicit ThePortsErrands(host::SessionHost &host) : host_(host) {}

    //   One request is one scope on this run's own turn: the calls it makes are that scope's steps.
    ScriptReport run_code(ScriptInterpreter &interpreter, const std::string &code) override {
        const std::unique_ptr<operators::Scope> scope = host_.open_a_scope();
        const ScriptReport report = interpreter.run_fresh(code);
        if (scope != nullptr && !the_run_completed(report))
            scope->it_failed(why_the_run_did_not_complete(report));
        return report;
    }

    void cancel_export() override {
        operators::Params no_params;
        operators::OperatorResult ignored;
        (void)host_.call("cancel_export", no_params, ignored);
    }

  private:
    host::SessionHost &host_;
};

//   The one way into the foreground service: a parent that puts a port here runs this process as the host. Nothing a
//   person can type enters it.
const char *const kServedPortVariable = "MMDM_SESSION_SERVE_PORT";
#ifdef _WIN32
const wchar_t *const kServedPortVariableW = L"MMDM_SESSION_SERVE_PORT";
#endif
const char *const kHostLineTag = "[SESSION] host ";
const char *const kStartLineTag = "[SESSION] start ";
const char *const kStopLineTag = "[SESSION] stop ";

long long current_process_id() {
#ifdef _WIN32
    return static_cast<long long>(GetCurrentProcessId());
#else
    return static_cast<long long>(::getpid());
#endif
}

void say(const std::string &line) {
    const std::string full = TextBuilder().literal(line).literal("\n").take();
    std::fputs(full.c_str(), stdout);
    std::fflush(stdout);
}

void refuse(std::string_view why) {
    std::fprintf(stderr, "%s\n", mmdm::log_line(mmdm::LogLevel::Fail, why).c_str());
    std::fflush(stderr);
}

std::string joined_path(const std::string &dir, const std::string &name) {
    if (dir.empty())
        return std::string();
    if (name.empty())
        return dir;
    const char last = dir.back();
    if (last == '/' || last == static_cast<char>(0x5C))
        return TextBuilder().literal(dir).literal(name).take();
    return TextBuilder().literal(dir).literal("/").literal(name).take();
}

std::string port_line(const char *tag, const std::string &address, int port, long long pid) {
    return TextBuilder()
        .literal(tag)
        .literal("address=")
        .literal(address)
        .literal(" port=")
        .integer(port)
        .literal(" pid=")
        .integer(pid)
        .literal(" authentication=none")
        .take();
}

bool named_number_in(const std::string &line, const char *name, long long *value) {
    const std::string needle = TextBuilder().literal(" ").literal(name).literal("=").take();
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

bool a_member_of_one_object(const std::string &body, const char *name, std::string *value) {
    const std::size_t end = body.find('\0');
    json::Value root;
    std::string problem;
    if (!json::parse(end == std::string::npos ? body : body.substr(0, end), &root, &problem))
        return false;
    const json::Value *member = root.find(name);
    if (member == nullptr)
        return false;
    if (member->is_string()) {
        *value = member->text;
        return true;
    }
    if (member->is_number() && member->integral) {
        *value = json::integer(member->integer);
        return true;
    }
    return false;
}

//   The published port: one file under the portable data root, written by the host that holds the port and read by the
//   gestures that come later. Which host is here is a reading of this file and of one question put to that port, never
//   a number remembered by whoever started it.
struct PortFile {
    bool exists = false;
    bool readable = false;
    std::string path;
    std::string problem;
    int port = 0;
    long long pid = 0;
};

std::string port_file_path(const DataDirs &dirs) {
    return joined_path(joined_path(dirs.root, "config"), control_port_published_file_name());
}

PortFile read_port_file() {
    PortFile file;
    const DataDirs dirs = resolve_data_dirs();
    if (dirs.root.empty()) {
        file.problem = dirs.error.empty() ? std::string("this program reports no portable data root, so there is"
                                                        " nowhere a host could publish itself")
                                          : dirs.error;
        return file;
    }
    file.path = port_file_path(dirs);
    std::ifstream input(file.path.c_str(), std::ios::binary);
    if (!input.good())
        return file;
    file.exists = true;
    std::string body;
    std::getline(input, body, '\0');
    std::string port_text;
    if (!a_member_of_one_object(body, "port", &port_text)) {
        file.problem = TextBuilder()
                           .literal("the port file ")
                           .literal(file.path)
                           .literal(" is not one JSON object with a port, so it says nothing about which host is "
                                    "here (delete it to start a host)")
                           .take();
        return file;
    }
    file.port = static_cast<int>(std::strtol(port_text.c_str(), nullptr, 10));
    if (file.port <= 0 || file.port > 65535) {
        file.problem = TextBuilder()
                           .literal("the port file ")
                           .literal(file.path)
                           .literal(" names the port '")
                           .literal(port_text)
                           .literal("', which is not a port number (delete it to start a host)")
                           .take();
        return file;
    }
    std::string pid_text;
    if (a_member_of_one_object(body, "pid", &pid_text))
        file.pid = std::strtoll(pid_text.c_str(), nullptr, 10);
    file.readable = true;
    return file;
}

std::string port_file_body(const std::string &address, int port, long long pid) {
    return TextBuilder()
        .literal("{")
        .text("address")
        .literal(":")
        .text(address)
        .literal(",")
        .text("port")
        .literal(":")
        .integer(port)
        .literal(",")
        .text("pid")
        .literal(":")
        .text(json::integer(pid))
        .literal(",")
        .text("authentication")
        .literal(":")
        .text("none")
        .literal(",")
        .text("limits")
        .literal(":")
        .literal(control_port_limits_json())
        .literal("}\n")
        .take();
}

bool socket_library_is_up() {
#ifdef _WIN32
    WSADATA startup;
    return ::WSAStartup(MAKEWORD(2, 2), &startup) == 0;
#else
    return true;
#endif
}

void let_go_of_socket_library() {
#ifdef _WIN32
    ::WSACleanup();
#endif
}

//   One question put to a port: a request it has no name for is answered by every control port of this version and by
//   nothing else, so the shape of the answer is what tells a host of this version from anything else on that number.
#ifdef _WIN32
bool a_host_of_this_version_answers(int port, std::string *problem) {
    SOCKET sock = ::socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
    if (sock == INVALID_SOCKET) {
        *problem = TextBuilder()
                       .literal("no socket could be opened (Win32 error ")
                       .integer(static_cast<long long>(::WSAGetLastError()))
                       .literal(")")
                       .take();
        return false;
    }
    sockaddr_in target{};
    target.sin_family = AF_INET;
    target.sin_port = htons(static_cast<u_short>(port));
    ::inet_pton(AF_INET, control_port_loopback_address(), &target.sin_addr);
    if (::connect(sock, reinterpret_cast<sockaddr *>(&target), sizeof(target)) != 0) {
        *problem = TextBuilder()
                       .literal("nothing is listening on ")
                       .literal(control_port_loopback_address())
                       .literal(":")
                       .integer(port)
                       .literal(" (Win32 error ")
                       .integer(static_cast<long long>(::WSAGetLastError()))
                       .literal(")")
                       .take();
        ::closesocket(sock);
        return false;
    }
    DWORD timeout = static_cast<DWORD>(control_port_send_timeout_ms());
    ::setsockopt(sock, SOL_SOCKET, SO_RCVTIMEO, reinterpret_cast<const char *>(&timeout), sizeof(timeout));
    const std::string payload = std::string("{\"type\":\"no_such_request_type\"}") + std::string(1, '\0');
    std::size_t sent = 0;
    while (sent < payload.size()) {
        const int wrote = ::send(sock, payload.data() + sent, static_cast<int>(payload.size() - sent), 0);
        if (wrote <= 0)
            break;
        sent += static_cast<std::size_t>(wrote);
    }
    std::string body;
    char buffer[2048];
    for (;;) {
        const int got = ::recv(sock, buffer, sizeof(buffer), 0);
        if (got <= 0)
            break;
        body.append(buffer, static_cast<std::size_t>(got));
        if (body.find('\0') != std::string::npos)
            break;
    }
    ::closesocket(sock);
    std::string status;
    if (!a_member_of_one_object(body, "status", &status) || status != "error") {
        *problem = TextBuilder()
                       .literal("what answered at ")
                       .literal(control_port_loopback_address())
                       .literal(":")
                       .integer(port)
                       .literal(" is not one control port of this version")
                       .take();
        return false;
    }
    return true;
}

#else
bool a_host_of_this_version_answers(int port, std::string *problem) {
    const int sock = ::socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
    if (sock < 0) {
        *problem = TextBuilder().literal("no socket could be opened (errno ").integer(errno).literal(")").take();
        return false;
    }
    sockaddr_in target{};
    target.sin_family = AF_INET;
    target.sin_port = htons(static_cast<unsigned short>(port));
    ::inet_pton(AF_INET, control_port_loopback_address(), &target.sin_addr);
    if (::connect(sock, reinterpret_cast<sockaddr *>(&target), sizeof(target)) != 0) {
        *problem = TextBuilder()
                       .literal("nothing is listening on ")
                       .literal(control_port_loopback_address())
                       .literal(":")
                       .integer(port)
                       .literal(" (errno ")
                       .integer(errno)
                       .literal(")")
                       .take();
        ::close(sock);
        return false;
    }
    timeval timeout{};
    const int timeout_ms = control_port_send_timeout_ms();
    timeout.tv_sec = timeout_ms / 1000;
    timeout.tv_usec = static_cast<suseconds_t>((timeout_ms % 1000) * 1000);
    ::setsockopt(sock, SOL_SOCKET, SO_RCVTIMEO, &timeout, sizeof(timeout));
    const std::string payload = std::string("{\"type\":\"no_such_request_type\"}") + std::string(1, '\0');
    std::size_t sent = 0;
    while (sent < payload.size()) {
        const ssize_t wrote = ::send(sock, payload.data() + sent, payload.size() - sent, MSG_NOSIGNAL);
        if (wrote <= 0)
            break;
        sent += static_cast<std::size_t>(wrote);
    }
    std::string body;
    char buffer[2048];
    for (;;) {
        const ssize_t got = ::recv(sock, buffer, sizeof(buffer), 0);
        if (got <= 0)
            break;
        body.append(buffer, static_cast<std::size_t>(got));
        if (body.find('\0') != std::string::npos)
            break;
    }
    ::close(sock);
    std::string status;
    if (!a_member_of_one_object(body, "status", &status) || status != "error") {
        *problem = TextBuilder()
                       .literal("what answered at ")
                       .literal(control_port_loopback_address())
                       .literal(":")
                       .integer(port)
                       .literal(" is not one control port of this version")
                       .take();
        return false;
    }
    return true;
}
#endif

enum class Claimed { Mine, Taken, Failed };

Claimed claim_port_file(const std::string &path, const std::string &body, std::string *problem) {
    if (path.empty()) {
        *problem = "this program reports no portable data root, so there is nowhere a host could publish itself";
        return Claimed::Failed;
    }
    const DataDirs dirs = resolve_data_dirs();
    std::string ensure_error;
    if (!ensure_data_dirs(dirs, &ensure_error)) {
        *problem = TextBuilder()
                       .literal("the portable data root could not be made ready (")
                       .literal(ensure_error)
                       .literal(")")
                       .take();
        return Claimed::Failed;
    }
    //   One host per data root is a claim, not a look: the file is created with no sharing of the name, so two hosts
    //   that both looked first still cannot both take it.
#ifdef _WIN32
    HANDLE handle = ::CreateFileA(path.c_str(), GENERIC_WRITE, FILE_SHARE_READ, nullptr, CREATE_NEW,
                                  FILE_ATTRIBUTE_NORMAL, nullptr);
    if (handle == INVALID_HANDLE_VALUE) {
        const DWORD why = ::GetLastError();
        if (why == ERROR_FILE_EXISTS || why == ERROR_ALREADY_EXISTS)
            return Claimed::Taken;
        *problem = TextBuilder()
                       .literal("cannot create ")
                       .literal(path)
                       .literal(" (Win32 error ")
                       .integer(why)
                       .literal(")")
                       .take();
        return Claimed::Failed;
    }
    DWORD written = 0;
    const bool wrote = ::WriteFile(handle, body.data(), static_cast<DWORD>(body.size()), &written, nullptr) != 0 &&
                       written == static_cast<DWORD>(body.size());
    ::CloseHandle(handle);
    if (!wrote) {
        ::DeleteFileA(path.c_str());
        *problem = TextBuilder().literal("cannot write ").literal(path).take();
        return Claimed::Failed;
    }
#else
    const int handle = ::open(path.c_str(), O_WRONLY | O_CREAT | O_EXCL, 0644);
    if (handle < 0) {
        const int why = errno;
        if (why == EEXIST)
            return Claimed::Taken;
        *problem =
            TextBuilder().literal("cannot create ").literal(path).literal(" (errno ").integer(why).literal(")").take();
        return Claimed::Failed;
    }
    std::size_t written = 0;
    while (written < body.size()) {
        const ssize_t put = ::write(handle, body.data() + written, body.size() - written);
        if (put < 0 && errno == EINTR)
            continue;
        if (put <= 0)
            break;
        written += static_cast<std::size_t>(put);
    }
    const bool wrote = written == body.size();
    ::close(handle);
    if (!wrote) {
        std::remove(path.c_str());
        *problem = TextBuilder().literal("cannot write ").literal(path).take();
        return Claimed::Failed;
    }
#endif
    return Claimed::Mine;
}

bool remove_port_file(const std::string &path, int port, long long pid) {
    if (path.empty())
        return false;
    const PortFile file = read_port_file();
    if (!file.readable || file.path != path || file.port != port)
        return false;
    if (file.pid != 0 && pid != 0 && file.pid != pid)
        return false;
    return std::remove(path.c_str()) == 0;
}

std::atomic<bool> stop_when_signalled{false};

#ifdef _WIN32

BOOL WINAPI leave_loop_on_a_signal(DWORD signal) {
    if (signal == CTRL_C_EVENT || signal == CTRL_BREAK_EVENT || signal == CTRL_CLOSE_EVENT) {
        stop_when_signalled.store(true);
        return TRUE;
    }
    return FALSE;
}

#else

static_assert(std::atomic<bool>::is_always_lock_free, "the handler below stores to this flag, so the store must be"
                                                      " one instruction");

void leave_loop_on_a_signal(int) { stop_when_signalled.store(true); }

void catch_stop_signals() {
    struct sigaction action{};
    action.sa_handler = leave_loop_on_a_signal;
    sigemptyset(&action.sa_mask);
    action.sa_flags = SA_RESTART;
    ::sigaction(SIGINT, &action, nullptr);
    ::sigaction(SIGTERM, &action, nullptr);
    ::sigaction(SIGHUP, &action, nullptr);
}

void let_go_of_stop_signals() {
    struct sigaction action{};
    action.sa_handler = SIG_DFL;
    sigemptyset(&action.sa_mask);
    action.sa_flags = SA_RESTART;
    ::sigaction(SIGINT, &action, nullptr);
    ::sigaction(SIGTERM, &action, nullptr);
    ::sigaction(SIGHUP, &action, nullptr);
}

#endif

//   One host: the port answers on this run's own turn, so the loop below is the host's clock and the wire thread only
//   queues what came in.
int run_host(int wanted_port) {
    if (!socket_library_is_up()) {
        refuse("the session host: the socket library did not start (WSAStartup failed), so no port can be published;"
               " nothing was done");
        return operators::kRefused;
    }
    const PortFile published = read_port_file();
    if (published.readable) {
        std::string problem;
        if (a_host_of_this_version_answers(published.port, &problem)) {
            refuse(TextBuilder()
                       .literal("the session host: a host is already serving this data root: port=")
                       .integer(published.port)
                       .literal(" pid=")
                       .integer(published.pid)
                       .literal(", published in ")
                       .literal(published.path)
                       .literal("; a second host was not started; nothing was done")
                       .value());
            let_go_of_socket_library();
            return operators::kRefused;
        }
        //   A file nobody answers behind is stale: it is named and removed rather than trusted.
        if (std::remove(published.path.c_str()) == 0) {
            TextBuilder line;
            line.literal("the port file ")
                .literal(published.path)
                .literal(" named nothing that answers (")
                .literal(problem)
                .literal("); it was removed instead of being trusted");
            std::fprintf(stderr, "%s\n", mmdm::log_line(mmdm::LogLevel::Warn, line.value()).c_str());
        }
    }

    host::SessionHost host{false};
    //   A command a request calls stands on this host's session and says its failure on stderr, the one line a run with
    //   no window has.
    const host::NoWindowFront front{host};
    ThePortsErrands errands{host};
    ControlPort port;
    port.use_errands(errands);
    const PortWireStart wire = port.start_wire(wanted_port);
    if (wire.refused) {
        say(wire.message);
        let_go_of_socket_library();
        return wire.exit_code;
    }

    const std::string path = published.path.empty() ? port_file_path(resolve_data_dirs()) : published.path;
    std::string claim_problem;
    if (claim_port_file(path, port_file_body(wire.address, wire.port, current_process_id()), &claim_problem) !=
        Claimed::Mine) {
        port.stop();
        refuse(TextBuilder()
                   .literal("the session host: this host cannot claim ")
                   .literal(path)
                   .literal(" (")
                   .literal(claim_problem)
                   .literal("), so nothing could see it or ask it to go down; the port was taken down again and "
                            "nothing is left running")
                   .value());
        let_go_of_socket_library();
        return operators::kRefused;
    }

    const char *const publishing = mmdm::environment("MMDM_SESSION_HOST_PUBLISH");
    if (publishing == nullptr || std::string(publishing) != "silent")
        say(port_line(kHostLineTag, wire.address, wire.port, current_process_id()));

#ifdef _WIN32
    ::SetConsoleCtrlHandler(leave_loop_on_a_signal, TRUE);
#else
    catch_stop_signals();
#endif
    while (!stop_when_signalled.load()) {
        port.drain_once();
        std::this_thread::sleep_for(std::chrono::milliseconds(control_port_poll_interval_ms()));
    }
#ifdef _WIN32
    ::SetConsoleCtrlHandler(leave_loop_on_a_signal, FALSE);
#else
    let_go_of_stop_signals();
#endif
    port.stop();
    remove_port_file(path, wire.port, current_process_id());
    let_go_of_socket_library();
    return operators::kJudgedYes;
}

#ifdef _WIN32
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
//   Two spellings of one path name one file: a shell that hands this program over with a dot segment in its path
//   leaves both this process and its child recording that spelling, and a later start of the same file may not.
std::wstring canonical_path(const std::wstring &path) {
    if (path.empty())
        return std::wstring();
    std::vector<wchar_t> buffer(1024);
    for (;;) {
        const DWORD got = ::GetFullPathNameW(path.c_str(), static_cast<DWORD>(buffer.size()), buffer.data(), nullptr);
        if (got == 0)
            return std::wstring();
        if (got < buffer.size())
            return std::wstring(buffer.data(), got);
        buffer.resize(got + 1);
    }
}
#else
std::string target_of(const std::string &link) {
    std::vector<char> buffer(1024);
    for (;;) {
        const ssize_t got = ::readlink(link.c_str(), buffer.data(), buffer.size());
        if (got < 0)
            return std::string();
        if (static_cast<std::size_t>(got) < buffer.size())
            return std::string(buffer.data(), static_cast<std::size_t>(got));
        buffer.resize(buffer.size() * 2);
    }
}

std::string this_executable() { return target_of("/proc/self/exe"); }

bool image_of(long long pid, std::string *image) {
    *image = target_of(TextBuilder().literal("/proc/").integer(pid).literal("/exe").take());
    return !image->empty();
}

//   A process has ended when its number is in no process list; the host this gesture ends is nobody's child here, so
//   there is nothing to reap and nothing more to wait on than that.
bool process_has_ended(long long pid, int milliseconds) {
    int waited = 0;
    for (;;) {
        if (::kill(static_cast<pid_t>(pid), 0) != 0 && errno == ESRCH)
            return true;
        if (waited >= milliseconds)
            return false;
        std::this_thread::sleep_for(std::chrono::milliseconds(10));
        waited += 10;
    }
}
#endif

//   start puts one host in the background and prints where it answers: the child publishes its own line on a pipe this
//   end read, so the number printed is the child's own reading and not a guess.
int start_host(int wanted_port) {
    if (!socket_library_is_up()) {
        refuse("--session start: the socket library did not start (WSAStartup failed), so this program cannot ask"
               " whether a host is already serving this data root; nothing was done");
        return operators::kRefused;
    }
    const PortFile published = read_port_file();
    if (published.readable) {
        std::string problem;
        if (a_host_of_this_version_answers(published.port, &problem)) {
            refuse(TextBuilder()
                       .literal("--session start: a host is already serving this data root: port=")
                       .integer(published.port)
                       .literal(" pid=")
                       .integer(published.pid)
                       .literal(", published in ")
                       .literal(published.path)
                       .literal("; a second host was not started; nothing was done")
                       .value());
            let_go_of_socket_library();
            return operators::kRefused;
        }
    }
    //   The child's first line is where it answers; nothing else it may print is taken for that line.
    std::string incoming;
    long long published_port = 0;
    long long published_pid = 0;
#ifdef _WIN32
    const std::wstring exe = this_executable();
    if (exe.empty()) {
        refuse("--session start: this program's own path could not be read, so the host process cannot be started;"
               " nothing was done");
        let_go_of_socket_library();
        return operators::kRefused;
    }
    //   The child inherits this process's environment, so the port handed over here is its whole instruction.
    const std::wstring handed_port = std::to_wstring(wanted_port);
    if (!::SetEnvironmentVariableW(kServedPortVariableW, handed_port.c_str())) {
        refuse("--session start: the variable the host process is started with could not be set; nothing was done");
        let_go_of_socket_library();
        return operators::kRefused;
    }

    SECURITY_ATTRIBUTES inheritable{};
    inheritable.nLength = sizeof(inheritable);
    inheritable.bInheritHandle = TRUE;
    HANDLE read_end = nullptr;
    HANDLE write_end = nullptr;
    if (!::CreatePipe(&read_end, &write_end, &inheritable, 0)) {
        refuse("--session start: the pipe the host publishes its port on could not be created; nothing was done");
        let_go_of_socket_library();
        return operators::kRefused;
    }
    ::SetHandleInformation(read_end, HANDLE_FLAG_INHERIT, 0);
    HANDLE nothing = ::CreateFileW(L"NUL", GENERIC_READ | GENERIC_WRITE, FILE_SHARE_READ | FILE_SHARE_WRITE,
                                   &inheritable, OPEN_EXISTING, 0, nullptr);
    if (nothing == INVALID_HANDLE_VALUE) {
        ::CloseHandle(read_end);
        ::CloseHandle(write_end);
        refuse("--session start: the null device could not be opened for the host process's own streams; nothing was"
               " done");
        let_go_of_socket_library();
        return operators::kRefused;
    }
    //   The child inherits exactly two handles and nothing else this process happens to hold.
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
    //   CreateProcessW takes UTF-16 and the builder holds bytes, so the child's command line is assembled here: it
    //   names this program and nothing else.
    std::wstring command(1, L'"');
    command.append(exe);
    command.append(1, L'"');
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
        refuse(TextBuilder()
                   .literal("--session start: the host process could not be started (Win32 error ")
                   .integer(static_cast<long long>(why))
                   .literal("); nothing was done")
                   .value());
        let_go_of_socket_library();
        return operators::kRefused;
    }
    ::CloseHandle(child.hThread);

    DWORD waited = 0;
    while (waited < 5000 && published_port == 0) {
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
                if (line.compare(0, std::strlen(kHostLineTag), kHostLineTag) == 0 &&
                    named_number_in(line, "port", &published_port) && named_number_in(line, "pid", &published_pid)) {
                    break;
                }
                published_port = 0;
            }
            incoming.erase(0, begin);
            continue;
        }
        if (::WaitForSingleObject(child.hProcess, 0) == WAIT_OBJECT_0)
            break;
        std::this_thread::sleep_for(std::chrono::milliseconds(5));
        waited += 5;
    }
    ::CloseHandle(read_end);
    ::CloseHandle(child.hProcess);
#else
    const std::string exe = this_executable();
    if (exe.empty()) {
        refuse("--session start: this program's own path could not be read, so the host process cannot be started;"
               " nothing was done");
        let_go_of_socket_library();
        return operators::kRefused;
    }
    //   The child inherits this process's environment, so the port handed over here is its whole instruction.
    const std::string port_text = std::to_string(wanted_port);
    if (::setenv(kServedPortVariable, port_text.c_str(), 1) != 0) {
        refuse("--session start: the variable the host process is started with could not be set; nothing was done");
        let_go_of_socket_library();
        return operators::kRefused;
    }

    int pipe_ends[2] = {-1, -1};
    if (::pipe(pipe_ends) != 0) {
        refuse("--session start: the pipe the host publishes its port on could not be created; nothing was done");
        let_go_of_socket_library();
        return operators::kRefused;
    }
    const int nothing = ::open("/dev/null", O_RDWR);
    if (nothing < 0) {
        ::close(pipe_ends[0]);
        ::close(pipe_ends[1]);
        refuse("--session start: the null device could not be opened for the host process's own streams; nothing was"
               " done");
        let_go_of_socket_library();
        return operators::kRefused;
    }
    //   The child's own streams are this end's pipe and the null device, so the only thing it says is the line the
    //   gesture is waiting for.
    std::fflush(nullptr);
    const pid_t child = ::fork();
    if (child == 0) {
        if (::dup2(nothing, STDIN_FILENO) < 0 || ::dup2(pipe_ends[1], STDOUT_FILENO) < 0 ||
            ::dup2(nothing, STDERR_FILENO) < 0)
            ::_exit(127);
        if (pipe_ends[1] > STDERR_FILENO)
            ::close(pipe_ends[1]);
        if (pipe_ends[0] > STDERR_FILENO)
            ::close(pipe_ends[0]);
        if (nothing > STDERR_FILENO)
            ::close(nothing);
        //   A reader that goes away is a failed write on this end, not the end of the host process.
        ::signal(SIGPIPE, SIG_IGN);
        ::execl(exe.c_str(), exe.c_str(), static_cast<char *>(nullptr));
        ::_exit(127);
    }
    if (child < 0) {
        const int why = errno;
        ::close(pipe_ends[0]);
        ::close(pipe_ends[1]);
        ::close(nothing);
        refuse(TextBuilder()
                   .literal("--session start: the host process could not be started (errno ")
                   .integer(why)
                   .literal("); nothing was done")
                   .value());
        let_go_of_socket_library();
        return operators::kRefused;
    }
    ::close(pipe_ends[1]);
    ::close(nothing);

    const int read_end = pipe_ends[0];
    int waited = 0;
    while (waited < 5000 && published_port == 0) {
        pollfd waiting{};
        waiting.fd = read_end;
        waiting.events = POLLIN;
        const int ready = ::poll(&waiting, 1, 5);
        waited += 5;
        if (ready > 0) {
            char buffer[4096];
            const ssize_t got = ::read(read_end, buffer, sizeof(buffer));
            if (got <= 0)
                break;
            incoming.append(buffer, static_cast<std::size_t>(got));
            std::size_t begin = 0;
            for (;;) {
                const std::size_t end = incoming.find('\n', begin);
                if (end == std::string::npos)
                    break;
                const std::string line = incoming.substr(begin, end - begin);
                begin = end + 1;
                if (line.compare(0, std::strlen(kHostLineTag), kHostLineTag) == 0 &&
                    named_number_in(line, "port", &published_port) && named_number_in(line, "pid", &published_pid)) {
                    break;
                }
                published_port = 0;
            }
            incoming.erase(0, begin);
            continue;
        }
        if (ready < 0 && errno != EINTR)
            break;
        int child_status = 0;
        if (::waitpid(child, &child_status, WNOHANG) == child)
            break;
    }
    ::close(read_end);
#endif
    let_go_of_socket_library();
    if (published_port == 0) {
        refuse("--session start: the host process did not publish its port within 5000 ms; nothing was done");
        return operators::kRefused;
    }
    say(port_line(kStartLineTag, control_port_loopback_address(), static_cast<int>(published_port), published_pid));
    return operators::kJudgedYes;
}

int stop_host() {
    const PortFile file = read_port_file();
    if (file.path.empty() || !file.exists) {
        TextBuilder why;
        why.literal("--session stop: no host is serving this data root");
        if (file.path.empty())
            why.literal(" (").literal(file.problem).literal(")");
        else
            why.literal(" (there is no ").literal(file.path).literal(")");
        why.literal(", so there was nothing to end; nothing was done");
        refuse(why.value());
        return operators::kRefused;
    }
    if (!file.readable) {
        refuse(TextBuilder().literal("--session stop: ").literal(file.problem).literal("; nothing was done").value());
        return operators::kRefused;
    }
    if (file.pid <= 0) {
        refuse(TextBuilder()
                   .literal("--session stop: the port file ")
                   .literal(file.path)
                   .literal(" names a port but no pid, so there is no process this gesture could end; nothing was done")
                   .value());
        return operators::kRefused;
    }
#ifdef _WIN32
    HANDLE process = ::OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION | PROCESS_TERMINATE | SYNCHRONIZE, FALSE,
                                   static_cast<DWORD>(file.pid));
    if (process == nullptr) {
        //   Absent and unreadable are two different facts: the first is a stale file and is named and removed, the
        //   second is a process this program may not look at and is refused without touching the file.
        const DWORD why = ::GetLastError();
        if (why != ERROR_INVALID_PARAMETER) {
            refuse(TextBuilder()
                       .literal("--session stop: the port file ")
                       .literal(file.path)
                       .literal(" names pid ")
                       .integer(file.pid)
                       .literal(", which cannot be read as a running process (Win32 error ")
                       .integer(why)
                       .literal("); nothing was done")
                       .value());
            return operators::kRefused;
        }
        const bool removed = std::remove(file.path.c_str()) == 0;
        refuse(TextBuilder()
                   .literal("--session stop: the port file ")
                   .literal(file.path)
                   .literal(" named pid ")
                   .integer(file.pid)
                   .literal(", which is not in the process list; that stale file was ")
                   .literal(removed ? "removed" : "not removed")
                   .literal(" instead of being trusted; nothing was done")
                   .value());
        return operators::kRefused;
    }
    //   A number in a file is a number: the process it names may be gone and its number taken by someone else, so the
    //   one this gesture ends is the one whose image is this program and nobody else.
    std::vector<wchar_t> image(1024);
    DWORD image_size = static_cast<DWORD>(image.size());
    const std::wstring self = canonical_path(this_executable());
    const std::wstring there = ::QueryFullProcessImageNameW(process, 0, image.data(), &image_size)
                                   ? canonical_path(std::wstring(image.data(), image_size))
                                   : std::wstring();
    if (self.empty() || there.empty() ||
        ::CompareStringOrdinal(there.c_str(), -1, self.c_str(), -1, TRUE) != CSTR_EQUAL) {
        ::CloseHandle(process);
        refuse(TextBuilder()
                   .literal("--session stop: the port file ")
                   .literal(file.path)
                   .literal(" names pid ")
                   .integer(file.pid)
                   .literal(", which is not this program; this gesture ends only the background host this program "
                            "starts; nothing was done")
                   .value());
        return operators::kRefused;
    }

    const bool ended = ::TerminateProcess(process, 1) != 0;
    const bool gone = ended && ::WaitForSingleObject(process, 10000) == WAIT_OBJECT_0;
    ::CloseHandle(process);
    if (!gone) {
        refuse(TextBuilder()
                   .literal("--session stop: the process this data root published (pid ")
                   .integer(file.pid)
                   .literal(") could not be ended; nothing was done")
                   .value());
        return operators::kRefused;
    }
#else
    //   Absent and unreadable are two different facts: the first is a stale file and is named and removed, the second
    //   is a process this program may not look at and is refused without touching the file.
    const pid_t target = static_cast<pid_t>(file.pid);
    const int probed = ::kill(target, 0);
    const int why = probed == 0 ? 0 : errno;
    if (why != 0 && why != ESRCH) {
        refuse(TextBuilder()
                   .literal("--session stop: the port file ")
                   .literal(file.path)
                   .literal(" names pid ")
                   .integer(file.pid)
                   .literal(", which cannot be read as a running process (errno ")
                   .integer(why)
                   .literal("); nothing was done")
                   .value());
        return operators::kRefused;
    }
    if (why == ESRCH) {
        const bool removed = std::remove(file.path.c_str()) == 0;
        refuse(TextBuilder()
                   .literal("--session stop: the port file ")
                   .literal(file.path)
                   .literal(" named pid ")
                   .integer(file.pid)
                   .literal(", which is not in the process list; that stale file was ")
                   .literal(removed ? "removed" : "not removed")
                   .literal(" instead of being trusted; nothing was done")
                   .value());
        return operators::kRefused;
    }
    //   A number in a file is a number: the process it names may be gone and its number taken by someone else, so the
    //   one this gesture ends is the one whose image is this program and nobody else.
    std::string image;
    const std::string self = this_executable();
    if (self.empty() || !image_of(file.pid, &image) || image != self) {
        refuse(TextBuilder()
                   .literal("--session stop: the port file ")
                   .literal(file.path)
                   .literal(" names pid ")
                   .integer(file.pid)
                   .literal(", which is not this program; this gesture ends only the background host this program "
                            "starts; nothing was done")
                   .value());
        return operators::kRefused;
    }

    ::kill(target, SIGTERM);
    bool gone = process_has_ended(file.pid, 10000);
    if (!gone) {
        ::kill(target, SIGKILL);
        gone = process_has_ended(file.pid, 2000);
    }
    if (!gone) {
        refuse(TextBuilder()
                   .literal("--session stop: the process this data root published (pid ")
                   .integer(file.pid)
                   .literal(") could not be ended; nothing was done")
                   .value());
        return operators::kRefused;
    }
#endif
    remove_port_file(file.path, file.port, file.pid);
    say(TextBuilder()
            .literal(kStopLineTag)
            .literal("address=")
            .literal(control_port_loopback_address())
            .literal(" port=")
            .integer(file.port)
            .literal(" pid=")
            .integer(file.pid)
            .literal(" authentication=none exit_code=0 reason=\"the process this data root published was ended by pid "
                     "and is no longer in the process list\"")
            .take());
    return operators::kJudgedYes;
}

}

int run_session_gesture(const std::vector<std::string> &args) {
    if (args.empty()) {
        refuse("--session needs one of these values: start / stop (--session on its own would be silently ignored,"
               " so it is refused); nothing was done");
        return operators::kRefused;
    }
    const std::string name = args.front();
    int port = 0;
    bool port_given = false;
    for (std::size_t i = 1; i < args.size(); ++i) {
        const std::string &token = args[i];
        std::string value;
        if (token == "--port" && i + 1 < args.size()) {
            value = args[++i];
        } else if (token.compare(0, 7, "--port=") == 0) {
            value = token.substr(7);
        } else {
            refuse(TextBuilder()
                       .literal("--session ")
                       .literal(name)
                       .literal(" has no option named '")
                       .literal(token)
                       .literal("'; nothing was done")
                       .value());
            return operators::kRefused;
        }
        if (port_given) {
            refuse(TextBuilder()
                       .literal("--session ")
                       .literal(name)
                       .literal(" got --port twice (it takes this one once); nothing was done")
                       .value());
            return operators::kRefused;
        }
        char *end = nullptr;
        const long number = std::strtol(value.c_str(), &end, 10);
        if (value.empty() || end == nullptr || *end != '\0' || number < 0 || number > 65535) {
            refuse(TextBuilder()
                       .literal("--port ")
                       .literal(value)
                       .literal(" is not a port number (0 to 65535, and 0 lets the system pick a free one); nothing "
                                "was done")
                       .value());
            return operators::kRefused;
        }
        port = static_cast<int>(number);
        port_given = true;
    }
    if (name == "start")
        return start_host(port);
    if (name == "stop") {
        if (port_given) {
            refuse("--session stop does not take --port: which host is meant comes from the port file the host"
                   " published in this program's data root, so there is exactly one reading of it; nothing was done");
            return operators::kRefused;
        }
        return stop_host();
    }
    refuse(TextBuilder()
               .literal("--session got '")
               .literal(name)
               .literal("', which is not one of start / stop; nothing was done")
               .value());
    return operators::kRefused;
}

std::optional<int> serve_the_port_the_environment_hands_over() {
    const char *const handed = mmdm::environment(kServedPortVariable);
    if (handed == nullptr)
        return std::nullopt;
    char *end = nullptr;
    const long number = std::strtol(handed, &end, 10);
    if (handed[0] == '\0' || end == nullptr || *end != '\0' || number < 0 || number > 65535) {
        refuse(TextBuilder()
                   .literal(kServedPortVariable)
                   .literal(" is not a port number (0 to 65535); nothing was done, and no host was started")
                   .value());
        return operators::kRefused;
    }
    return run_host(static_cast<int>(number));
}

}
}
