#include "cli/session_host.h"

#ifdef _WIN32
#include <winsock2.h>
#include <ws2tcpip.h>
#include <windows.h>
#else
#error "the session host is implemented for Windows only (the command line target is built with vcvars64)"
#endif

#include "control/control_port.h"              // ControlPort / PortWireStart（不链 Qt 的核心那一半）
#include "control/control_port_declaration.h"  // 协议号 / 绑定地址 / 轮询间隔 / 三条限额
#include "control/host.h"                      // 宿主（一个进程里至多一台）与它那两条缝
#include "operators/registry.h"                // exit_code_* / log_line / LogLevel（各只有一份）
#include "session/app_session.h"               // HostFacts（缺省那一份 = 没有界面层的宿主）
#include "session/session_action_host.h"       // 会话动作**只碰会话**的那半（两台宿主共用的那一份实现）

#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <thread>
#include <vector>

namespace mmdm {
namespace {

// ============================ 这一条路的两个数 ============================

//   父进程等子进程发布端口号的**界**（毫秒）：它是"有界等待"这一条契约里的那个数 —— 到点就
//   **什么都没发生**（刚起的那个子进程被收掉、父进程自己不印任何东西、rc=2）。
//   对一个"进程起来 + 绑一个回环端口 + 印一行"来说它很宽：它管的是"起不来"，不是"起得慢"。
constexpr int kStartWaitMs = 5000;

//   等那台宿主真的走（毫秒）：--session stop 发出 quit 之后，再连它一次 —— 端口不再答应了就是
//   它已经收摊。这一个界同样只回答"走没走"，不回答"走得快不快"。
constexpr int kStopWaitMs = 10000;

//   停一拍之间的间隔（毫秒）。
constexpr int kPollMs = 50;

// ============================ 报出来的那几行 ============================
//
//   同一个形状（key=value，空格分开）：
//     * 子进程发布那一行（[SESSION] host ...）：父进程**有界等**的就是它，端口号与 pid 是宿主
//       自己报的，不是父进程猜的；
//     * 父进程报出来那一行（[SESSION] start ...）：终端上那一行；
//     * [SESSION] stop ...：那条手势自己的读数（它跑了 / 判定为否 / 什么都没做）。
const char* const kHostLineTag = "[SESSION] host ";
const char* const kStartLineTag = "[SESSION] start ";
const char* const kStopLineTag = "[SESSION] stop ";

long long current_process_id()
{
    return static_cast<long long>(GetCurrentProcessId());
}

long long now_ms()
{
    using namespace std::chrono;
    return duration_cast<milliseconds>(steady_clock::now().time_since_epoch()).count();
}

void say(const std::string& line)
{
    std::fputs((line + "\n").c_str(), stdout);
    std::fflush(stdout);
}

//   拒绝那一句走 stderr（与别的入口同一条纪律：什么都没做的那些话不混进 stdout 的结果里）。
void refuse(const std::string& why)
{
    std::fprintf(stderr, "%s\n", mmdm::log_line(mmdm::LogLevel::Fail, why).c_str());
    std::fflush(stderr);
}

std::string port_line(const char* tag, const std::string& address, int port, long long pid)
{
    std::string line = tag;
    line += "address=" + address;
    line += " port=" + std::to_string(port);
    line += " protocol=" + std::string(control_port_protocol());
    line += " pid=" + std::to_string(pid);
    line += " authentication=none";
    return line;
}

//   " ... port=<n> ..." 那一格：找不到、或者不是一个数就给 false（调用点按"这一行不合形状"处理，
//   不猜）。
bool number_field_of(const std::string& line, const char* name, long long* value)
{
    const std::string needle = std::string(" ") + name + "=";
    const std::size_t at = line.find(needle);
    if (at == std::string::npos) return false;
    const char* begin = line.c_str() + at + needle.size();
    char* end = nullptr;
    const long long parsed = std::strtoll(begin, &end, 10);
    if (end == begin) return false;
    *value = parsed;
    return true;
}

//   这一台宿主**没有控件，但有一块画布**：装配（相机矩阵的 aspect）与拾取（像素 -> 射线）用**同一对**
//   像素，而那一对是**宿主的事实**（谁画、按多大画）。所以它在这里被显式地交一次 —— 与窗口那一跑每条
//   命令之前交真控件的宽高是同一件事；会话自己**不会**发明一对缺省（没交过 ⇒ 装配 / 拾取 / 装载具名
//   拒绝，那条守卫抓的正是"这个调用方忘了交"）。1.6 与会话相机的那个默认 aspect 同一个比例。
constexpr int kCanvasWidth = 1280;
constexpr int kCanvasHeight = 800;

// ============================ 手势与它的那两个开关 ============================

struct SessionGesture {
    std::string name;          // start / stop / host
    int port = 0;              // 0 = 让系统挑一个空闲的（只有 start / host 允许不给）
    bool port_given = false;
};

//   三条手势的名字住这一处：解析、拒绝那一句与帮助里那几行读的都是它。
const char* const kGestureNames[] = {"start", "stop", "host"};

std::string gesture_names_text()
{
    std::string out;
    for (const char* name : kGestureNames) {
        if (!out.empty()) out += " / ";
        out += name;
    }
    return out;
}

//   一条 --port：0..65535（0 = 让系统挑一个空闲的）。认不出来就是**点名拒绝** —— 不静默按默认判。
bool port_value_of(const std::string& text, int* port, std::string* problem)
{
    if (text.empty()) {
        *problem = "--port needs a port number after it (0 lets the system pick a free one)";
        return false;
    }
    char* end = nullptr;
    const long number = std::strtol(text.c_str(), &end, 10);
    if (end == nullptr || *end != '\0' || number < 0 || number > 65535) {
        *problem = "--port " + text + " is not a port number (0 to 65535, 0 lets the system pick a free "
                                      "one)";
        return false;
    }
    *port = static_cast<int>(number);
    return true;
}

bool parse_session_gesture(const std::vector<std::string>& args, SessionGesture* gesture,
                           std::string* problem)
{
    if (args.empty()) {
        *problem = "--session needs one of these values: " + gesture_names_text() +
                   " (--session on its own would be silently ignored, so it is refused); nothing was "
                   "done";
        return false;
    }
    const std::string name = args[0];
    bool known = false;
    for (const char* candidate : kGestureNames) {
        if (name == candidate) known = true;
    }
    if (!known) {
        *problem = "--session got '" + name + "', which is not one of " + gesture_names_text() +
                   "; nothing was done";
        return false;
    }
    gesture->name = name;
    for (std::size_t i = 1; i < args.size(); ++i) {
        const std::string& token = args[i];
        if (token.compare(0, 7, "--port=") == 0) {
            if (gesture->port_given) {
                *problem = "--session " + name +
                           " got --port twice (it takes this one once); nothing was done";
                return false;
            }
            if (!port_value_of(token.substr(7), &gesture->port, problem)) return false;
            gesture->port_given = true;
            continue;
        }
        if (token == "--port") {
            if (gesture->port_given) {
                *problem = "--session " + name +
                           " got --port twice (it takes this one once); nothing was done";
                return false;
            }
            const std::string value = i + 1 < args.size() ? args[++i] : std::string();
            if (!port_value_of(value, &gesture->port, problem)) return false;
            gesture->port_given = true;
            continue;
        }
        *problem = "--session " + name + " has no option named '" + token +
                   "' (this gesture takes --port <n> here; the rest of its arguments would be silently "
                   "ignored, so they are refused); nothing was done";
        return false;
    }
    //   stop 必须被告知**哪一台**宿主：今天它是"从 start 印出来的那一行里读端口号"的那一份。
    //   自己去把宿主找出来的那一份（同一份便携数据根上至多一台后台宿主、第二次发起点名拒绝、
    //   陈旧端口文件判活清理）不在这里 —— 这一条不为它先做一半。
    if (gesture->name == "stop" && !gesture->port_given) {
        *problem = "--session stop needs --port <n>: the number --session start printed with that host's "
                   "pid (this version is told which host to stop; it does not go looking for one); "
                   "nothing was done";
        return false;
    }
    return true;
}

// ============================ 宿主自己：--session host ============================
//
//   排水口：**谁跑队列里那条请求**（HostDrain 那一处声明，见 host.h）。
//
//   命令行这一跑里它就是**这个进程的主循环**：每 control_port_poll_interval_ms() 一拍（那个间隔
//   是端口那一份声明表里的数）取一条；取件流水本身只有一份（端口核心那一条 drain_once）——
//   窗口那一跑接的是窗口线程的定时器（gui/control_port.cpp 的 WindowDrain），两处宿主**不各写
//   一份排水**。
class CliHostDrain final : public mmdm::HostDrain {
public:
    explicit CliHostDrain(mmdm::ControlPort& port) : port_(port) {}

    void begin(mmdm::QueueDrainer& queue) override
    {
        queue_ = &queue;
        for (;;) {
            queue_->drain_once();
            //   有人点名 quit（而且那封答案真的写出去了）⇒ 收摊。"退"这一件事的收尾（清队列时每条
            //   排队的请求各回一句具名拒绝、中断正在跑的那一条）就接在这个退出点上。
            if (port_.wait_for_a_named_quit(control_port_poll_interval_ms())) return;
        }
    }

    void end() override { queue_ = nullptr; }

private:
    mmdm::ControlPort& port_;
    mmdm::QueueDrainer* queue_ = nullptr;
};

int run_the_host(const SessionGesture& gesture)
{
    //   宿主持有的会话：缺省 HostFacts = **没有界面层**（没有真窗口、没有平台名、没有用法文本、
    //   不给人弹对话框）。预览初值因此是会话自己那一份（导出预览）：窗口那一跑在自己启动时显式
    //   切到实时预览，那一步不在命令行这一侧。
    mmdm::SessionHost& host = mmdm::SessionHost::the_one(mmdm::gui::HostFacts());
    //   **这一台宿主有会话动作那一层**（只碰会话的那些行）：它是会话那一侧那一份实现，与窗口那一台
    //   用的是**同一个 class**（界面层那一半在那边只是它上面的装饰）。宿主在这一刻把它交进会话 ——
    //   于是这一台上装模型 / 擦洗 / 编辑 / 撤销 / 导出整条真的跑得起来，而不是"缺会话动作那一层"。
    //   surface 由**这一侧**说：这条路上只有控制端口在问（窗口那一台有几个前端在问，各说各的）。
    //   要**宿主能力**的那两行（读眼前那个窗口 / 把它写成 PNG）在这一台上是具名拒绝 —— 那一句仍只有
    //   一处实现（声明里那一列说它们要那种能力，这一台没有窗口，也没有活控件）。
    mmdm::gui::SessionActionHost actions(&host.session(), kControlPortSurface);
    host.session().use_the_session_actions(actions);
    //   这一台按多大的一块画布装配与拾取：由**宿主自己**交出去（上面那两个常量）。只交一次 —— 它
    //   没有控件，画布不会跟着谁变；窗口那一跑每一刻都可能变，所以那条路每条命令之前交一次。
    host.session().set_viewport_size(kCanvasWidth, kCanvasHeight);
    mmdm::ControlPort& port = host.port();

    const mmdm::PortWireStart wire = port.start_the_wire(gesture.port);
    if (wire.refused) {
        //   开不起来 = **具名拒绝**：什么都不做（宿主不跑），进程按 rc=2 退出。这一句顺着发布那根
        //   管子回到父进程手里，所以父进程报出来的就是这一句（逐字）。
        say(wire.message);
        return wire.exit_code;
    }

    //   ---- 发布端口号：父进程有界等的就是这一行 ----
    //   顺带说明这台宿主没有终端：不新增日志文件（它做过什么读会话账）。发布那一行是**父子之间**
    //   那根管子上的话，不是给人看的一本流水。
    //
    //   验收注入（判据的开关，不是产品行为）：$MMDM_SESSION_HOST_PUBLISH=silent ⇒ 这一台**不发布**
    //   端口号，照旧绑着端口跑起来。它让"父进程有界等待、到点什么都没发生"那一条能被**无头**驱动
    //   （与 $MMDM_CONTROL_PORT_SEND_FAULT / $MMDM_QUIT_PROMPT 同族：造出那个局面，别的一步不改）。
    const char* const publishing = std::getenv("MMDM_SESSION_HOST_PUBLISH");
    if (publishing == nullptr || std::string(publishing) != "silent") {
        say(port_line(kHostLineTag, wire.address, wire.port, current_process_id()));
    }

    CliHostDrain drain(port);
    drain.begin(port);
    drain.end();

    //   干净收摊：线那一侧收回来（join 之后监听、连接与 socket 库都收干净了），宿主的会话随
    //   进程结束一起收掉。那条具名的 quit 已经在端口那一侧答完了（见 wait_for_a_named_quit）。
    port.stop();
    return mmdm::exit_code_judged(true);
}

// ============================ 父进程：--session start ============================

std::wstring this_executable()
{
    std::vector<wchar_t> buffer(1024);
    for (;;) {
        const DWORD got =
            ::GetModuleFileNameW(nullptr, buffer.data(), static_cast<DWORD>(buffer.size()));
        if (got == 0) return std::wstring();
        if (got < buffer.size() - 1) return std::wstring(buffer.data(), got);
        buffer.resize(buffer.size() * 2);
    }
}

std::wstring host_command_line(const std::wstring& exe, int port)
{
    //   子进程就是**这个 exe**：宿主那一台是同一个程序的另一条手势（--session host），所以
    //   "两个程序各写一份宿主"在结构上不存在。
    return std::wstring(1, L'"') + exe + std::wstring(1, L'"') + L" --session host --port " +
           std::to_wstring(port);
}

struct Publication {
    bool published = false;
    long long port = 0;
    long long pid = 0;
    bool child_gone = false;
    bool timed_out = false;
    std::string other_lines;   // 子进程还说了别的（例如那一句具名拒绝）：原样交回调用点
};

//   有界等那一行：子进程把端口号印出来（或者它自己走了、或者到点）。
//   读的是**那根管子**：父进程手里只有读的那一端，子进程手里只有写的那一端 —— 它一死，这一端就
//   再也读不到东西了。
Publication wait_for_the_publication(HANDLE read_end, HANDLE child, int wait_ms)
{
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
                if (end == std::string::npos) break;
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
                    if (!out.other_lines.empty()) out.other_lines += "\n";
                    out.other_lines += line;
                }
            }
            incoming.erase(0, begin);
            continue;
        }
        if (out.published) return out;
        if (::WaitForSingleObject(child, 0) == WAIT_OBJECT_0) {
            //   子进程已经走了：上面那一遍已经把它说过的话读干了（管道断了就读不出东西），
            //   这里判"没有发布" —— 它要么报了一句拒绝，要么什么都没说。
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

int start_the_host(const SessionGesture& gesture)
{
    const std::wstring exe = this_executable();
    if (exe.empty()) {
        refuse("--session start: this program's own path could not be read (GetModuleFileNameW "
               "failed), so the host process cannot be started; nothing was done");
        return mmdm::exit_code_refused();
    }

    //   那根管子：父进程只读这一端、子进程只写那一端。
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

    //   子进程的 stdin / stderr 是 NUL 设备。为什么 stderr 不是"跟着父进程走"：Windows 上子进程会
    //   把父进程那些**可继承的**句柄一起接过去 —— 而父进程的 stdout / stderr 往往是别人（判据、
    //   包装脚本、终端）给自己的管子；后台宿主一直活着、又攥着那根管子，那个人就**永远等不到
    //   EOF**。这一条同时也是"这台宿主没有终端"那句话的实现（它不新增日志文件：做过什么读会话账）。
    HANDLE nothing =
        ::CreateFileW(L"NUL", GENERIC_READ | GENERIC_WRITE, FILE_SHARE_READ | FILE_SHARE_WRITE,
                      &inheritable, OPEN_EXISTING, 0, nullptr);
    if (nothing == INVALID_HANDLE_VALUE) {
        ::CloseHandle(read_end);
        ::CloseHandle(write_end);
        refuse("--session start: the null device could not be opened for the host process's own "
               "streams; nothing was done");
        return mmdm::exit_code_refused();
    }

    //   交给子进程的句柄**只有**下面这两个（管子的写端 + NUL）：PROC_THREAD_ATTRIBUTE_HANDLE_LIST
    //   把继承面收成一张白名单 —— 否则 bInheritHandles=TRUE 会把父进程手里一切可继承的句柄
    //   （包含别人给自己的那几根管子）一并交出去。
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
    const BOOL list_ready =
        ::InitializeProcThreadAttributeList(startup.lpAttributeList, 1, 0, &attribute_size) &&
        ::UpdateProcThreadAttribute(startup.lpAttributeList, 0, PROC_THREAD_ATTRIBUTE_HANDLE_LIST,
                                    inherited, sizeof(inherited), nullptr, nullptr);

    std::wstring command = host_command_line(exe, gesture.port);
    PROCESS_INFORMATION child{};
    const BOOL started =
        list_ready && ::CreateProcessW(exe.c_str(), command.data(), nullptr, nullptr, TRUE,
                                       EXTENDED_STARTUPINFO_PRESENT, nullptr, nullptr,
                                       &startup.StartupInfo, &child);
    const DWORD why = ::GetLastError();
    if (list_ready) ::DeleteProcThreadAttributeList(startup.lpAttributeList);
    //   写那一端只属于子进程：父进程把这一份关掉之后，"子进程没了"就是"这一端读不到东西了"。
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
        //   报出：端口与 pid（端口号是子进程自己报的）。**不等它退出** —— 它是一台后台宿主，
        //   终端从这一刻起就是自由的。
        say(port_line(kStartLineTag, control_port_loopback_address(),
                      static_cast<int>(publication.port), publication.pid));
        return mmdm::exit_code_judged(true);
    }

    //   没有发布 = **什么都没发生**：把那台刚起的子进程收掉，父进程不印任何"成了"的东西。
    if (publication.timed_out) {
        HANDLE victim = ::OpenProcess(PROCESS_TERMINATE, FALSE, static_cast<DWORD>(child_pid));
        if (victim != nullptr) {
            ::TerminateProcess(victim, 1);
            ::CloseHandle(victim);
        }
        //   收掉之后等它彻底走（不然它还会占着监听的那个端口一小会儿）。
        ::WaitForSingleObject(child.hProcess, 5000);
    } else {
        ::WaitForSingleObject(child.hProcess, 5000);
    }
    ::CloseHandle(child.hProcess);
    refuse("--session start: the host process " + std::to_string(child_pid) +
           (publication.timed_out
                ? " did not publish its port within " + std::to_string(kStartWaitMs) +
                      " ms; it was killed and nothing is left running"
                : " exited before it published its port") +
           " (nothing was done)");
    if (!publication.other_lines.empty()) {
        //   它说过的话原样交回去（例如那一句具名拒绝：两台宿主说的是同一句）。
        std::fprintf(stderr, "%s\n", publication.other_lines.c_str());
        std::fflush(stderr);
    }
    return mmdm::exit_code_refused();
}

// ============================ 让它退：--session stop ============================

struct PortExchange {
    bool connected = false;
    bool answered = false;
    std::string problem;
};

//   一条请求一封答案：请求的结束就是那个 NUL 字节，客户端**不半关**（半关之后空闲的那条连接会被
//   环境在两分钟处拆掉）。形态与仓里那套裸 socket 客户端一致。
//
//   这一整个手势在**已经起好的** winsock 上跑（WSAStartup / WSACleanup 各只做一次，见
//   stop_the_host）：每次连完就 WSACleanup，后面那一处判活的 socket 会连创建都失败，而那会被
//   读成"那台宿主走了"—— 一句没有读数的断言，正是这条路最不该有的东西。
PortExchange exchange_with_the_host(int port, const std::string& request)
{
    PortExchange out;
    SOCKET sock = ::socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
    if (sock == INVALID_SOCKET) {
        out.problem = "no socket could be opened (Win32 error " +
                      std::to_string(::WSAGetLastError()) + ")";
        return out;
    }
    sockaddr_in target{};
    target.sin_family = AF_INET;
    target.sin_port = htons(static_cast<u_short>(port));
    ::inet_pton(AF_INET, control_port_loopback_address(), &target.sin_addr);
    if (::connect(sock, reinterpret_cast<sockaddr*>(&target), sizeof(target)) != 0) {
        const int failure = ::WSAGetLastError();
        ::closesocket(sock);
        out.problem = "nothing is listening on " + std::string(control_port_loopback_address()) + ":" +
                      std::to_string(port) + " (Win32 error " + std::to_string(failure) + ")";
        return out;
    }
    out.connected = true;
    //   读那一侧的界用**这条线自己那一个数**：响应从排队到写完的上限（三条限额之一）。
    DWORD timeout = static_cast<DWORD>(control_port_send_timeout_ms());
    ::setsockopt(sock, SOL_SOCKET, SO_RCVTIMEO, reinterpret_cast<const char*>(&timeout),
                 sizeof(timeout));

    const std::string payload = request + std::string(1, '\0');
    std::size_t sent = 0;
    while (sent < payload.size()) {
        const int wrote =
            ::send(sock, payload.data() + sent, static_cast<int>(payload.size() - sent), 0);
        if (wrote <= 0) {
            out.problem = "the request could not be sent (Win32 error " +
                          std::to_string(::WSAGetLastError()) + ")";
            ::closesocket(sock);
            return out;
        }
        sent += static_cast<std::size_t>(wrote);
    }

    std::string body;
    char buffer[4096];
    for (;;) {
        const int got = ::recv(sock, buffer, sizeof(buffer), 0);
        if (got <= 0) break;
        body.append(buffer, static_cast<std::size_t>(got));
        if (body.find('\0') != std::string::npos) {
            out.answered = true;
            break;
        }
        //   这一封不该有这么大：不接着读（那个上限就是这条线自己的请求上限）。
        if (body.size() > control_port_max_request_bytes()) break;
    }
    if (!out.answered && out.problem.empty()) {
        out.problem = "the port at " + std::string(control_port_loopback_address()) + ":" +
                      std::to_string(port) + " closed without answering";
    }
    ::closesocket(sock);
    return out;
}

//   那台宿主走了吗：再连它一次。**只有"这里没人 listen 了"算它走了**（连接被拒）—— 这是"让它退"
//   这件事的读数，不是那封答案里的自报。
//
//   剩下的每一档都说"不知道"（socket 都没建成 / 连接以别的方式失败），而"不知道"按**还在**算：
//   那一头等的是到点，报的是"跑了但判定为否"。判据不许在没有读数的地方替产品说一句好话。
//
//   更严的那一份判活（收得到本方协议号的端口状态才算活着；陈旧的端口文件也按同一条判）不在这里：
//   这一处只问"还答不答应"，所以一个字节都不解析。
bool it_has_gone_away(int port)
{
    SOCKET probe = ::socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
    if (probe == INVALID_SOCKET) return false;
    sockaddr_in target{};
    target.sin_family = AF_INET;
    target.sin_port = htons(static_cast<u_short>(port));
    ::inet_pton(AF_INET, control_port_loopback_address(), &target.sin_addr);
    const int connected = ::connect(probe, reinterpret_cast<sockaddr*>(&target), sizeof(target));
    const int failure = connected == 0 ? 0 : ::WSAGetLastError();
    ::closesocket(probe);
    return failure == WSAECONNREFUSED;
}

int stop_the_host(const SessionGesture& gesture)
{
    const int port = gesture.port;
    //   winsock 整段起一次：下面那条请求与后面那几处判活都在这一层里面（理由见
    //   exchange_with_the_host 上面那一段）。
    WSADATA startup;
    if (::WSAStartup(MAKEWORD(2, 2), &startup) != 0) {
        refuse("--session stop: the socket library did not start (WSAStartup failed); nothing was done");
        return mmdm::exit_code_refused();
    }
    //  ① 一条**控制类**请求：quit。它绕过队列（宿主那条线程被卡住时也答得出来），答案不带任何
    //     会话读数。
    const PortExchange exchange = exchange_with_the_host(port, "{\"op\":\"quit\"}");
    if (!exchange.connected) {
        ::WSACleanup();
        refuse("--session stop: " + exchange.problem +
               " (no host was asked to do anything; nothing was done)");
        return mmdm::exit_code_refused();
    }
    if (!exchange.answered) {
        ::WSACleanup();
        refuse("--session stop: " + exchange.problem +
               " (the quit request was not answered, so nothing can be said about that host; nothing "
               "was done)");
        return mmdm::exit_code_refused();
    }

    //  ② 等它真的走。判定看的是那个端口还答不答应，不是那封答案里的自报：
    //     0 = 它跑了而且判定为是（走了）；1 = 它跑了但判定为否（到点还在答应）。两个码都是
    //     mmdm::exit_code_judged() 那一份映射里的数。
    const long long deadline = now_ms() + kStopWaitMs;
    bool gone = false;
    for (;;) {
        if (it_has_gone_away(port)) {
            gone = true;
            break;
        }
        if (now_ms() >= deadline) break;
        std::this_thread::sleep_for(std::chrono::milliseconds(kPollMs));
    }
    ::WSACleanup();

    std::string line = kStopLineTag;
    line += "address=" + std::string(control_port_loopback_address());
    line += " port=" + std::to_string(port);
    line += " protocol=" + std::string(control_port_protocol());
    line += " authentication=none";
    line += " exit_code=" + std::to_string(gone ? 0 : 1);
    line += " reason=";
    line += '"';
    line += gone ? "the host was asked by name to exit (op=quit) and the port stopped answering"
                 : "the host answered the quit request but the port did not stop answering within " +
                       std::to_string(kStopWaitMs) + " ms";
    line += '"';
    say(line);
    return gone ? mmdm::exit_code_judged(true) : mmdm::exit_code_judged(false);
}

}  // namespace

int run_session_gesture(const std::vector<std::string>& args)
{
    SessionGesture gesture;
    std::string problem;
    if (!parse_session_gesture(args, &gesture, &problem)) {
        refuse(problem);
        return mmdm::exit_code_refused();
    }
    if (gesture.name == "host") return run_the_host(gesture);
    if (gesture.name == "start") return start_the_host(gesture);
    return stop_the_host(gesture);
}

}  // namespace mmdm
