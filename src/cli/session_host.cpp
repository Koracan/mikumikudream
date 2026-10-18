#include "cli/session_host.h"

#ifdef _WIN32
#include <winsock2.h>
#include <ws2tcpip.h>
#include <windows.h>
#else
#error "the session host is implemented for Windows only (the command line target is built with vcvars64)"
#endif

#include "control/control_port.h"              // ControlPort / PortWireStart（不链 Qt 的核心那一半）
#include "control/control_port_declaration.h"  // 协议号 / 绑定地址 / 轮询间隔 / 三条限额 / 那份端口文件的名字
#include "control/host.h"                      // 宿主（一个进程里至多一台）与它那两条缝
#include "io/json_writer.h"                    // 那份端口文件与窗口那一跑写的是同一个形状
#include "operators/registry.h"                // exit_code_* / log_line / LogLevel（各只有一份）
#include "runtime/data_dirs.h"                 // 数据根：那份端口文件住那里（写之前先 ensure_data_dirs）
#include "session/app_session.h"               // HostFacts（缺省那一份 = 没有界面层的宿主）
#include "session/session_action_host.h"       // 会话动作**只碰会话**的那半（两台宿主共用的那一份实现）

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

//   --session 那三条手势（命令行**自己的**入口，不是算子 —— 它们不进窗口菜单、控制台与 mcp）：
//
//     * start：在这个程序的**便携数据根**上起一台**后台宿主**（终端立刻返回）。父进程有界等它把
//       端口号发布出来，然后印出端口与 pid；这个数据根上已经有一台活着的宿主 ⇒ **具名拒绝**；
//     * stop：让这个数据根上**那一台**宿主退。它**不带端口号**：哪一台由那块文件说
//       （同一个数据根上至多一台宿主，所以"问谁"只有一种读法）；
//     * host：宿主自己（内部那一条）：原地阻塞着跑，直到收到一条具名的 quit。
//
//   宿主的**生死与可见性**都落在这一份里，靠的是**一份端口文件**（<数据根>/config/ 里那一份，
//   名字与形状来自 control/control_port_declaration.h —— 窗口那一跑写的是同一份）：宿主起来就写
//   自己进去、干净退出就收掉它，于是"这个数据根上有没有宿主"与"它是哪一台（端口、pid）"读的是
//   同一处。那份文件**陈旧**时（连一次问答收不到本方协议号的端口状态）点名清掉它，绝不当成一台
//   活着的宿主。
//
//   宿主没有终端：它的 stdout 是父子之间那根管子、stderr 是 NUL。所以它做过什么读**会话账**，
//   这里不新增日志文件。

// ============================ 这一条路的三个数 ============================

//   父进程等子进程发布端口号的**界**（毫秒）：它是"有界等待"这一条契约里的那个数 —— 到点就
//   **什么都没发生**（刚起的那个子进程被收掉、父进程自己不印任何东西、rc=2）。
//   对一个"进程起来 + 绑一个回环端口 + 印一行"来说它很宽：它管的是"起不来"，不是"起得慢"。
constexpr int kStartWaitMs = 5000;

//   等那台宿主真的走（毫秒）：--session stop 发出 quit 之后，再连它一次 —— 端口不再答应了就是
//   它已经收摊。这一个界同样只回答"走没走"，不回答"走得快不快"。
constexpr int kStopWaitMs = 10000;

//   停一拍之间的间隔（毫秒）。
constexpr int kPollMs = 50;

//   认领那份端口文件的重试：一个文件"在、却读不回来"可能只是另一台正在认领它（那几微秒里它还没
//   写完自己那一行），所以停一拍重读；到点还是读不回来就点名拒绝。拍数与那个界都是"别猜"的代价，
//   不是性能指标。
constexpr int kClaimAttempts = 20;
constexpr int kClaimWaitMs = 1000;
constexpr int kClaimPollMs = 50;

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

//   一条**发生了但没有拦住什么**的话（清掉一份陈旧的端口文件之类）：走 stderr，带 [WARN] 标记。
//   它不进 stdout —— 那一路上的行是"这一条手势的读数"，而这一句说的是这之前顺手做掉的一件事。
void warn(const std::string& what)
{
    std::fprintf(stderr, "%s\n", mmdm::log_line(mmdm::LogLevel::Warn, what).c_str());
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

// ============================ 那根线：一条请求一封答案 ============================

struct PortExchange {
    bool connected = false;
    bool answered = false;
    std::string body;      // 收回来那一封（NUL 之前的部分）
    std::string problem;
};

//   socket 库的起停（整段起一次）：这一份里的每一次连接都在这一层里面 —— 每次连完就 WSACleanup
//   的话，后面那一处判活的 socket 会连创建都失败，而那会被读成"那台宿主走了"（一句没有读数的
//   断言，正是这一条路最不该有的东西）。
struct SocketWorld {
    bool ready = false;

    SocketWorld()
    {
        WSADATA startup;
        ready = ::WSAStartup(MAKEWORD(2, 2), &startup) == 0;
    }
    ~SocketWorld()
    {
        if (ready) ::WSACleanup();
    }
    SocketWorld(const SocketWorld&) = delete;
    SocketWorld& operator=(const SocketWorld&) = delete;
};

//   一条请求一封答案：请求的结束就是那个 NUL 字节，客户端**不半关**（半关之后空闲的那条连接会被
//   环境在两分钟处拆掉）。形态与仓里那套裸 socket 客户端一致。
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
            body.erase(body.find('\0'));
            break;
        }
        //   这一封不该有这么大：不接着读（那个上限就是这条线自己的请求上限）。
        if (body.size() > control_port_max_request_bytes()) break;
    }
    if (!out.answered && out.problem.empty()) {
        out.problem = "the port at " + std::string(control_port_loopback_address()) + ":" +
                      std::to_string(port) + " closed without answering";
    }
    out.body = body;
    ::closesocket(sock);
    return out;
}

//   那台宿主走了吗：再连它一次。**只有"这里没人 listen 了"算它走了**（连接被拒）—— 这是"让它退"
//   这件事的读数，不是那封答案里的自报。
//
//   剩下的每一档都说"不知道"（socket 都没建成 / 连接以别的方式失败），而"不知道"按**还在**算：
//   那一头等的是到点，报的是"跑了但判定为否"。判据不许在没有读数的地方替产品说一句好话。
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

// ============================ 一份数据根、一台宿主 ============================
//
//   宿主在哪儿、还是不是活的：**唯一**一处读法是便携数据根里那份端口文件
//   （<数据根>/config/<control_port_published_file_name()>）。它是"这个数据根上有一台宿主在服务"
//   这句话的报出点，读它的人不止这一份代码（包里那个 mcp 客户端读的是同一份、同一个形状）——
//   所以形状在这里不长第二份：写的就是窗口那一跑写的那几格。

std::string join_path(const std::string& dir, const std::string& name)
{
    if (dir.empty()) return std::string();
    if (name.empty()) return dir;
    const char last = dir.back();
    if (last == '/' || last == static_cast<char>(0x5C)) return dir + name;
    return dir + "/" + name;
}

//   一份 JSON **对象**里那一格的原样文本（字符串去引号，数就是那串数字）。找不到 / 形状不对 ⇒
//   false。它**不是**一个通用 JSON 解析器：它只读本方写的那两样（那份端口文件与端口状态那一封
//   答案），所以不做转义、也不认嵌套。
bool json_field_of(const std::string& json, const char* name, std::string* value)
{
    const std::string needle = std::string("\"") + name + "\"";
    std::size_t at = 0;
    for (;;) {
        at = json.find(needle, at);
        if (at == std::string::npos) return false;
        std::size_t cursor = at + needle.size();
        //   那一格的**名字**后面跟着的必须是 ':'（它也可能是某一段文本里的名字，那就接着往后找）。
        //   空白照 JSON 收（手写的那一份会带空格；本程序自己写的是紧凑的）。
        while (cursor < json.size() && json[cursor] == ' ') ++cursor;
        if (cursor >= json.size() || json[cursor] != ':') {
            at += needle.size();
            continue;
        }
        ++cursor;
        while (cursor < json.size() && json[cursor] == ' ') ++cursor;
        if (cursor >= json.size()) return false;
        if (json[cursor] == '"') {
            const std::size_t end = json.find('"', cursor + 1);
            if (end == std::string::npos) return false;
            *value = json.substr(cursor + 1, end - cursor - 1);
            return true;
        }
        std::size_t end = cursor;
        while (end < json.size() && json[end] != ',' && json[end] != '}' && json[end] != ' ' &&
               json[end] != '\n' && json[end] != '\r') {
            ++end;
        }
        if (end == cursor) return false;
        *value = json.substr(cursor, end - cursor);
        return true;
    }
}

struct PortFile {
    bool exists = false;
    bool readable = false;    // 在、而且读得回来一个端口号
    std::string path;         // 那一份文件本来的位置（数据根拿不到时是空串）
    std::string problem;      // exists == true 而 readable == false 时那一句点名
    int port = 0;
    long long pid = 0;        // 0 = 那一份里没写（或者写了个读不回来的）
    std::string protocol;     // 那一份里报的协议号（读得到才有）
};

PortFile read_the_port_file()
{
    PortFile file;
    const mmdm::DataDirs dirs = mmdm::resolve_data_dirs();
    if (dirs.root.empty()) {
        file.problem = dirs.error.empty()
                           ? std::string("this program reports no portable data root, so there is "
                                         "nowhere a host could publish itself")
                           : dirs.error;
        return file;
    }
    file.path = join_path(join_path(dirs.root, "config"), mmdm::control_port_published_file_name());
    if (::GetFileAttributesA(file.path.c_str()) == INVALID_FILE_ATTRIBUTES) return file;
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
        file.problem = "the port file " + file.path + " is not one JSON object with a 'port' field, so "
                       "it says nothing about which host is here (it was written by a host of this "
                       "program; delete it to start a host here)";
        return file;
    }
    char* end = nullptr;
    const long number = std::strtol(port_text.c_str(), &end, 10);
    if (end == port_text.c_str() || *end != '\0' || number <= 0 || number > 65535) {
        file.problem = "the port file " + file.path + " names the port '" + port_text +
                       "', which is not a port number (delete it to start a host here)";
        return file;
    }
    file.port = static_cast<int>(number);
    std::string pid_text;
    if (json_field_of(body, "pid", &pid_text)) file.pid = std::strtoll(pid_text.c_str(), nullptr, 10);
    std::string protocol;
    if (json_field_of(body, "protocol", &protocol)) file.protocol = protocol;
    file.readable = true;
    return file;
}

//   这一台报出自己那一份的正文（形状与窗口那一跑写的是同一份）。
std::string port_file_body(const std::string& address, int port, long long pid)
{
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

std::wstring wide_path(const std::string& utf8)
{
    if (utf8.empty()) return std::wstring();
    const int size = ::MultiByteToWideChar(CP_UTF8, 0, utf8.data(), static_cast<int>(utf8.size()),
                                           nullptr, 0);
    if (size <= 0) return std::wstring();
    std::wstring out(static_cast<std::size_t>(size), L'\0');
    ::MultiByteToWideChar(CP_UTF8, 0, utf8.data(), static_cast<int>(utf8.size()), out.data(), size);
    return out;
}

//   认领那份文件：**不存在才写**（CreateFileW 的 CREATE_NEW 就是"独占创建"）。
//
//   为什么不能"先看有没有、再写"：这份数据根上两份文件只能留一份，而两次发起几乎同时发生时**两边
//   都可能先看过、且都没看见** —— 于是会起两台，其中一台谁也找不到（那份文件只剩一个人写的）。
//   独占创建把"有没有"与"写进去"捏成同一步：赢的认领成功，输的在这里读到的就是赢的那一台。
//
//   三条结局：Mine = 认领到了（文件里就是这一台）；Taken = 已经有一份（调用点去读它、判活）；
//   Failed = 写不了（数据根拿不到 / 建不出来 / 写不下去）。
enum class Claim { Mine, Taken, Failed };

Claim claim_the_port_file(const std::string& path, const std::string& body, std::string* problem)
{
    if (path.empty()) {
        *problem = "this program reports no portable data root, so there is nowhere a host could "
                   "publish itself";
        return Claim::Failed;
    }
    //   仓里既有的规矩：写文件之前先把数据根建出来。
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
        if (why == ERROR_FILE_EXISTS || why == ERROR_ALREADY_EXISTS) return Claim::Taken;
        *problem = "cannot create " + path + " (Win32 error " + std::to_string(why) + ")";
        return Claim::Failed;
    }
    DWORD written = 0;
    const bool wrote =
        ::WriteFile(handle, body.data(), static_cast<DWORD>(body.size()), &written, nullptr) != 0 &&
        written == static_cast<DWORD>(body.size());
    ::CloseHandle(handle);
    if (!wrote) {
        //   别留一份读不回来的东西在那儿挡着后面的每一次发起。
        ::DeleteFileW(native.c_str());
        *problem = "cannot write " + path;
        return Claim::Failed;
    }
    return Claim::Mine;
}

//   收掉那一份端口文件：**只动这一个文件**，而且只当它还是**这一台**写的（端口号对得上、pid 也
//   对得上）。换了一台宿主之后删掉它的文件，代价是别人看不见那一台。
bool remove_the_port_file(const std::string& path, int port, long long pid)
{
    if (path.empty()) return false;
    const PortFile file = read_the_port_file();
    if (!file.readable || file.path != path) return false;
    if (file.port != port) return false;
    if (file.pid != 0 && pid != 0 && file.pid != pid) return false;
    return std::remove(path.c_str()) == 0;
}

//   连一次问答判活：**只有**收得到一封报着本方协议号的端口状态才算"那里有一台宿主"。陈旧的端口
//   文件、别人的服务、一个回环上没人听的端口都不算 —— 时间戳与"文件在不在"都不是读数，它们说不
//   出那一头是谁。**不猜**：读不回来就是判否。
struct Liveness {
    bool connected = false;
    bool answered = false;
    bool ours = false;
    std::string protocol_seen;
    std::string problem;      // 判否时那一句点名（为什么不算活着）
};

Liveness ask_the_host(int port)
{
    Liveness out;
    const PortExchange exchange = exchange_with_the_host(port, "{\"op\":\"status\"}");
    out.connected = exchange.connected;
    out.answered = exchange.answered;
    out.problem = exchange.problem;
    if (!exchange.answered) return out;
    std::string protocol;
    if (!json_field_of(exchange.body, "protocol", &protocol)) {
        out.problem = "what answered there is not one port status (it has no protocol field)";
        return out;
    }
    out.protocol_seen = protocol;
    out.ours = protocol == std::string(control_port_protocol());
    if (!out.ours) {
        out.problem = "what answered there reports protocol=" + protocol + ", not " +
                      std::string(control_port_protocol());
    }
    return out;
}

//   这个数据根上现在有哪一台宿主（问的是那份端口文件 + 一次**连一次问答**的判活）。清掉一份陈旧
//   文件的那一步也在这里：判否之后立刻清，回答的是**同一个问题**（"这个数据根上有一台活着的宿主
//   吗"）—— 分成两处的话，两处迟早会有一处忘了清。
enum class HostHere { NoRoot, NoFile, Unreadable, Stale, Alive };

struct HostLook {
    HostHere state = HostHere::NoFile;
    std::string path;
    int port = 0;
    long long pid = 0;
    std::string protocol;
    Liveness liveness;
    std::string why;          // 取不到读数时那一句点名（NoRoot / Unreadable）
    bool cleared = false;     // 那一份陈旧的文件真的被清掉了吗
};

HostLook look_for_the_host()
{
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
    if (look.liveness.ours) {
        look.state = HostHere::Alive;
        return look;
    }
    look.state = HostHere::Stale;
    look.cleared = std::remove(file.path.c_str()) == 0;
    return look;
}

//   「这个数据根上已经有一台宿主在服务」那一句具名拒绝（两次发起点名拒绝的就是它）。
std::string already_serving_text(const HostLook& look, const char* gesture)
{
    return std::string(gesture) + ": a host is already serving this data root: port=" +
           std::to_string(look.port) +
           " pid=" + (look.pid > 0 ? std::to_string(look.pid) : std::string("(not in that file)")) +
           ", published in " + look.path +
           (look.protocol.empty() ? std::string() : (", protocol=" + look.protocol)) +
           "; a second host was not started; nothing was done";
}

//   「那一份文件陈旧」那一句点名（清掉它这件事要说出来，不能悄悄做掉）。
std::string stale_file_text(const HostLook& look)
{
    std::string what = "the port file " + look.path + " named " +
                       std::string(control_port_loopback_address()) + ":" + std::to_string(look.port) +
                       (look.pid > 0 ? (" (pid " + std::to_string(look.pid) + ")") : std::string());
    std::string why = look.liveness.connected
                          ? ("nothing answered there as " + std::string(control_port_protocol()) +
                             (look.liveness.problem.empty() ? std::string()
                                                            : (" (" + look.liveness.problem + ")")))
                          : ("no one was listening there" +
                             (look.liveness.problem.empty() ? std::string()
                                                            : (" (" + look.liveness.problem + ")")));
    return what + ", and " + why + "; that stale file was " +
           (look.cleared ? std::string("removed") : std::string("not removed (deleting it failed)")) +
           " instead of being trusted";
}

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
    //   stop **不要端口号** —— 问的是这个数据根上那一台宿主，而它是谁由那份端口文件说
    //   （同一个数据根上至多一台，所以"哪一台"只有一种读法）。收下 --port 而不理它，就是让一个
    //   被静默忽略的开关长得像"我点名了那一台"。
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

// ============================ 宿主自己：--session host ============================
//
//   排水口：**谁跑队列里那条请求**（HostDrain 那一处声明，见 host.h）。
//
//   命令行这一跑里它就是**这个进程的主循环**：每 control_port_poll_interval_ms() 一拍（那个间隔
//   是端口那一份声明表里的数）取一条；取件流水本身只有一份（端口核心那一条 drain_once）——
//   窗口那一跑接的是窗口线程的定时器（gui/control_port.cpp 的 WindowDrain），两处宿主**不各写
//   一份排水**。
//
//   "退"这件事的收尾（清队列时每条排队的请求各回一句具名拒绝、中断正在跑的那一条）**不在这里**：
//   它落在**发起那一条请求那一侧**（端口线程上的那一条控制类 quit）—— 这条线程此刻可能正卡在
//   一条不合作的长活里，而收尾的出口必须在那种时刻也说得出来。这里只负责：等那条具名的 quit
//   答完（答案真的写出去才算），然后把线收回来、把那份端口文件收掉。
class CliHostDrain final : public mmdm::HostDrain {
public:
    explicit CliHostDrain(mmdm::ControlPort& port) : port_(port) {}

    void begin(mmdm::QueueDrainer& queue) override
    {
        queue_ = &queue;
        for (;;) {
            queue_->drain_once();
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
    //   窗口那一台也在它那条端口起来时把它自己那一份交进会话（那一份是这里的装饰）：两台宿主在
    //   "会话自己那条借条指向谁"这件事上同形，而"是哪一份"只由各自那一侧说。
    //   surface 由**这一侧**说：这条路上只有控制端口在问（窗口那一台有几个前端在问，各说各的）。
    //   要**真窗口**的那两条（读眼前那个窗口 / 把它写成 PNG）在这一台上**根本没有**：它们的名字由
    //   界面层那份算子清单声明，而这一份二进制链的是空的那一份（src/cli/interface_layer_operators.cpp）
    //   —— 于是问它们得到的是注册表那句"没有这条算子"，而不是一句"有，但这台宿主没有那种能力"。
    mmdm::gui::SessionActionHost actions(&host.session(), kControlPortSurface);
    host.session().use_the_session_actions(actions);
    //   这一台按多大的一块画布装配与拾取：由**宿主自己**交出去（上面那两个常量）。只交一次 —— 它
    //   没有控件，画布不会跟着谁变；窗口那一跑每一刻都可能变，所以那条路每条命令之前交一次。
    host.session().set_viewport_size(kCanvasWidth, kCanvasHeight);
    mmdm::ControlPort& port = host.port();

    //   这个数据根上至多一台宿主：父进程已经问过一次，真正的收口在下面那一次**独占创建**里
    //   （父进程哪一次两次发起几乎同时"先看"都看不出东西）。这一处先启动线那一侧 —— 认领要报出
    //   端口号，那个号是绑出来的。
    const mmdm::PortWireStart wire = port.start_the_wire(gesture.port);
    if (wire.refused) {
        //   开不起来 = **具名拒绝**：什么都不做（宿主不跑），进程按 rc=2 退出。这一句顺着发布那根
        //   管子回到父进程手里，所以父进程报出来的就是这一句（逐字）。
        say(wire.message);
        return wire.exit_code;
    }

    //   ---- 报出自己：这个数据根上有一台宿主在服务（那份端口文件） ----
    //   在发布那一行**之前**认领：父进程印出"起成了"的时候，那份文件已经在数据根里了（否则"看见它"
    //   与"收掉它"这件事有一个看不见的窗口）。而认领是**独占创建** —— 两次发起几乎同时发生时
    //   两个子进程都绑得上各自的端口，但那份文件只能留一份，"谁认领到"与"写进去"必须是同一步。
    const PortFile file = read_the_port_file();
    const std::string body = port_file_body(wire.address, wire.port, current_process_id());
    std::string claim_problem = "another host is claiming this data root right now";
    bool claimed = false;
    //   验收注入（判据的开关，不是产品行为）：$MMDM_SESSION_HOST_CLAIM_HOLD=<ms> ⇒ 认领之前等这么久。
    //   它把"两次发起几乎同时发生"这个局面**按构造**开出来（不开的话那要靠两个进程启动的时间差去
    //   撞），别的什么都不做 —— 与 $MMDM_SESSION_HOST_PUBLISH=silent 同族。
    if (const char* const hold = std::getenv("MMDM_SESSION_HOST_CLAIM_HOLD");
        hold != nullptr && *hold != '\0') {
        std::this_thread::sleep_for(std::chrono::milliseconds(std::strtoll(hold, nullptr, 10)));
    }
    const long long claim_deadline = now_ms() + kClaimWaitMs;
    for (int attempt = 0; attempt < kClaimAttempts; ++attempt) {
        const Claim claim = claim_the_port_file(file.path, body, &claim_problem);
        if (claim == Claim::Mine) {
            claimed = true;
            break;
        }
        if (claim == Claim::Failed) break;
        //   已经有一份：走**同一处**判活（读它 + 连一次问答问它是谁）。
        const HostLook there = look_for_the_host();
        if (there.state == HostHere::Alive) {
            //   这一台上真的有一台在服务 ⇒ 什么都不留：把线收回来，报那一句具名拒绝（父子那根管子
            //   把它交回父进程手里）。
            port.stop();
            say(mmdm::log_line(mmdm::LogLevel::Fail, already_serving_text(there, "--session host")));
            return mmdm::exit_code_refused();
        }
        if (there.state == HostHere::Stale) {
            //   它已经把那一份陈旧的清掉了（清的动作只动那一个文件），再认领一次。
            if (there.cleared) warn(stale_file_text(there));
            continue;
        }
        //   读不回来：可能是另一台**正在**认领这一份数据根（它刚把文件建出来、还没写完那几微秒）。
        //   停一拍重读；到点还是读不回来就点名拒绝 —— 不猜，也绝不去动别人的文件。
        claim_problem = there.why.empty() ? claim_problem : there.why;
        if (now_ms() >= claim_deadline) break;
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

    //   干净收摊：先把线那一侧收回来（join 之后监听、连接与 socket 库都收干净了），**再**收掉那份
    //   端口文件 —— 反过来的话，中间那一段"端口还答着、文件已经不在了"会让下一次发起看不见这一台
    //   （于是它能起第二台）。宿主退出后不留文件：清的动作只动**那一份**，而且只当它还是这一台写的。
    port.stop();
    remove_the_port_file(file.path, wire.port, current_process_id());
    //   宿主的会话随进程结束一起收掉。那条具名的 quit 已经在端口那一侧答完、队列也清了。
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
    //   ① 同一份数据根上至多一台后台宿主。第二次发起 = **具名拒绝**（报出已有宿主的端口与 pid），
    //      绝不静默地起第二台；而一份**陈旧**的端口文件在这里点名清掉（判活那一步在 look 里）。
    {
        const SocketWorld sockets;
        if (!sockets.ready) {
            //   判活得连一次；连不了的时候**不许**把一份文件当成陈旧的（那一刻它可能正指着一条
            //   活着的宿主），所以这一条拒绝走的是"什么都没做"那一档。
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
        if (here.state == HostHere::Stale) warn(stale_file_text(here));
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
        //   收尾落在**本来就握着的那份句柄**上（CreateProcess 的返回）：它指名的是它自己那个
        //   进程对象，号后来被回收多少次也改不了这一枪指的对象。按号再找一次（OpenProcess）拿到
        //   的是"现在占着这个号的那个人"—— 那台子进程刚走掉、号被别人接手之后，收掉的就是别人。
        ::TerminateProcess(child.hProcess, 1);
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

int stop_the_host()
{
    //   winsock 整段起一次：下面那一次判活、那条请求与后面那几处判活都在这一层里面（理由见
    //   exchange_with_the_host 上面那一段）。
    const SocketWorld sockets;
    if (!sockets.ready) {
        refuse("--session stop: the socket library did not start (WSAStartup failed); nothing was done");
        return mmdm::exit_code_refused();
    }

    //   ① 问**这个数据根**：那一台宿主是谁。没有文件 / 文件陈旧 / 文件读不回来 —— 三条各有各的
    //      一句点名，每一条都说清"什么都没做"（一句话都不许长得像"我停掉了它"）。
    const HostLook here = look_for_the_host();
    if (here.state == HostHere::NoRoot || here.state == HostHere::Unreadable) {
        refuse(std::string("--session stop: ") + here.why + "; nothing was done");
        return mmdm::exit_code_refused();
    }
    if (here.state == HostHere::NoFile) {
        refuse("--session stop: no host is serving this data root (there is no " + here.path +
               "), so there was nothing to ask; nothing was done");
        return mmdm::exit_code_refused();
    }
    if (here.state == HostHere::Stale) {
        refuse("--session stop: " + stale_file_text(here) +
               "; no host was asked to do anything; nothing was done");
        return mmdm::exit_code_refused();
    }
    const int port = here.port;

    //   ② 一条**控制类**请求：quit。它绕过队列（宿主那条线程被卡住时也答得出来），答案不带任何
    //      会话读数 —— 生死归自己的那一台会清队列、中断正在跑的那一条，然后收摊；生死归眼前那个
    //      窗口的那一台**具名拒绝**（能收掉它的是关那个窗口）。
    const PortExchange exchange = exchange_with_the_host(port, "{\"op\":\"quit\"}");
    if (!exchange.connected) {
        refuse("--session stop: " + exchange.problem +
               " (no host was asked to do anything; nothing was done)");
        return mmdm::exit_code_refused();
    }
    if (!exchange.answered) {
        refuse("--session stop: " + exchange.problem +
               " (the quit request was not answered, so nothing can be said about that host; nothing "
               "was done)");
        return mmdm::exit_code_refused();
    }

    //   ③ 那封答案自己说了什么。它是控制类，所以它拒了也是同一封信封（refused / exit_code /
    //      refusal 那三格）：宿主说"我不走"的时候**不等** —— 等 10 s 再报一句"跑了但判定为否"，
    //      就是拿一段时间替掉一句**具名事实**。原样把宿主那句话报出去，码也用它那一个。
    std::string answer_code_text;
    const long long answer_code = json_field_of(exchange.body, "exit_code", &answer_code_text)
                                      ? std::strtoll(answer_code_text.c_str(), nullptr, 10)
                                      : -1;
    if (answer_code == mmdm::exit_code_refused()) {
        std::string said;
        json_field_of(exchange.body, "refusal", &said);
        std::string line = "--session stop: the host at " + std::string(control_port_loopback_address()) +
                           ":" + std::to_string(port) + " did not take itself down: " +
                           (said.empty() ? std::string("it refused this request") : said);
        if (said.find("nothing was done") == std::string::npos) line += "; nothing was done";
        refuse(line);
        return mmdm::exit_code_refused();
    }

    //   ④ 等它真的走。判定看的是那个端口还答不答应，不是那封答案里的自报：
    //      0 = 它跑了而且判定为是（走了）；1 = 它跑了但判定为否（到点还在答应）。两个码都是
    //      mmdm::exit_code_judged() 那一份映射里的数。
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

    //   它走了就把那份端口文件收掉（宿主自己退出时也会收；这里兜的是"它来不及收"那一档）。
    //   **判定为否的时候一格都不动**：那一台上还有人听着，它的文件是下一个人的唯一凭据。
    bool file_removed = false;
    if (gone) file_removed = remove_the_port_file(here.path, here.port, here.pid);

    std::string line = kStopLineTag;
    line += "address=" + std::string(control_port_loopback_address());
    line += " port=" + std::to_string(port);
    line += " protocol=" + std::string(control_port_protocol());
    line += " authentication=none";
    line += " exit_code=" + std::to_string(gone ? 0 : 1);
    line += " reason=";
    line += '"';
    line += gone ? "the host this data root published was asked by name to exit (op=quit) and the "
                   "port stopped answering"
                 : "the host answered the quit request but the port did not stop answering within " +
                       std::to_string(kStopWaitMs) + " ms";
    line += '"';
    say(line);
    //   那份文件在它自己退出时就被收掉了（这里再收一次只是兜底），所以这一句只在**没清掉**、
    //   而端口已经不再答应的时候说得出口 —— 那是"下一次发起会看见一份陈旧文件"这一件要说的事。
    if (gone && !file_removed) {
        const PortFile still_there = read_the_port_file();
        if (still_there.exists) {
            warn("--session stop: the host went down but " + still_there.path +
                 " is still there (it names port=" + std::to_string(still_there.port) +
                 "); the next start will see it as stale, name it and remove it");
        }
    }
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
    return stop_the_host();
}

}  // namespace mmdm
