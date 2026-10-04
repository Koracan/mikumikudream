#pragma once

//   控制端口：GUI 一启动就在**回环地址**上开一个本机监听端口。一条连接发一个 NUL 字节分隔的
//   JSON 请求、收一个同样以 NUL 结尾的 JSON 响应，然后连接关掉。
//
//   三条纪律（这一族与别的前端不同的地方全在这里）：
//     ① 执行器**只有一份**：跑脚本走的是 cli/embedded_python.cpp 的 mmdm::ScriptInterpreter
//        （控制台、命令行脚本入口与端口共用它），端口**不**自己长第二条执行路径。
//     ② 算子**只有一份**：请求里的算子名与参数交给 operators/registry.cpp 的 call_operator()
//        —— 与命令行同一个函数、同一段点名文本、同一份参数表。
//     ③ 一个**中心轮询**（QTimer，不许每请求一个定时器）跑在 GUI 线程上：accept / 收 / 执行 /
//        把响应写出去。socket 一律非阻塞，部分发送排队下一次轮询续写（**不许**在非阻塞 socket
//        上用阻塞式 sendall：那会留下半截响应）。
//
//   端口号在**三处**报出（状态栏那一格、stdout 一行、便携数据目录里的那个文件），三处是**同一个
//   数字**：报出由本文件这一处生成（report_line() / write_port_file()），判据因此可以逐字比对。

#include <memory>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {

class MainWindow;

// ---- 声明表（唯一的一份）：帮助渲染、协议拒绝与判据读的都是它 ----
//
//   请求里出现**不在这张表里**的字段一律**点名拒绝**（本仓既有不变量：拼错的名字不许被静默忽略）。
//   表与帮助里的那一段是同一份渲染，所以「帮助写了什么」与「协议收什么」不可能漂成两份。

struct ControlPortField {
    const char* name;
    bool required;    // 这一族请求里必填的那几格
    const char* meaning;
};

const std::vector<ControlPortField>& control_port_request_fields();
const std::vector<ControlPortField>& control_port_response_fields();
//   状态位：为将来的「延迟完成」留位而**不改协议版本**（v1 每个请求都在这一次跑完，所以恒为 finished）。
const std::vector<ControlPortField>& control_port_status_fields();
//   三条限额（请求大小上限 / 客户端超时 / 发送超时）：报出来就是为了**可判**。
const std::vector<ControlPortField>& control_port_limit_fields();

//   帮助与 README 都要说的那三句（无鉴权 / 只绑回环 / 不是安全边界）。写在这里**一次**，
//   帮助与包内 README 各渲染它一次，判据比对的是**集合**（哪几个 id 在不在），不是措辞。
struct ControlPortNotice {
    const char* id;
    const char* text;
};
const std::vector<ControlPortNotice>& control_port_notices();

const char* control_port_protocol();
const char* control_port_preference_file_name();   // 相对便携数据根（偏好开关那份）
const char* control_port_published_file_name();    // 相对便携数据根（报出端口号那份）
const char* control_port_loopback_address();

std::size_t control_port_max_request_bytes();
int control_port_client_timeout_ms();
int control_port_send_timeout_ms();
int control_port_poll_interval_ms();

std::string control_port_limits_json();   // 那三条，JSON 形态（端口文件与 status 响应都写它）
std::string control_port_limits_text();   // 那三条，key=value 形态（stdout 那一行）
std::string control_port_help_section();  // mmdm_gui --help 里的「control port」那一段

// ---- 命令行上的那一个偏好开关（全局 flag，不是入口参数） ----
//
//   --port <n>   这一跑要监听哪个端口（0 = 让系统挑一个空闲的）；--no-port 这一跑不开端口。
//   两者都是**全局 flag**：只有「不带参数 = 开窗口」那条路收它们（入口的参数表里没有它们 ⇒
//   别的入口给了它们就是一条点名拒绝）。

struct ControlPortRequest {
    bool no_port = false;
    bool port_given = false;
    int port = 0;            // 0..65535
};

struct ControlPortRequestParse {
    ControlPortRequest request;
    bool refused = false;
    int exit_code = 0;
    std::string message;     // 拒绝那一句（逐字；进 stderr）
};

ControlPortRequestParse parse_control_port_request(const std::vector<std::string>& args);

// ---- 起停 ----

// ---- 开不开、开在几号：这是一个**先于窗口**的决定 ----
//
//   偏好开关 = <便携数据根>/<preference file> 里一行 on / off。文件不在 = 默认开（新装默认开）；
//   认不出的取值 = 具名拒绝（**不**静默按默认判）⇒ 什么都不做：不开窗口、不开端口、不写文件
//   （与 $MMDM_DATA_MODE 认不出时同一条纪律）。

struct ControlPortPlan {
    bool enabled = true;
    int port = 0;             // 0 = 让系统挑一个空闲的
    std::string source;       // "command-line" / "preference" / "default"
    std::string reason;       // 为什么是这个 source（人话，进 stdout 那一行）
    bool refused = false;
    int exit_code = 0;
    std::string message;
};
ControlPortPlan plan_control_port(const ControlPortRequest& request);

struct ControlPortStart {
    bool listening = false;
    //   refused = 这个端口**开不起来**（那个端口号被占了 / socket 拒绝监听）⇒ 具名拒绝：
    //   窗口不跑、端口文件不写，进程按 rc=2 退出。
    bool refused = false;
    int exit_code = 0;
    std::string message;
    std::string address;
    int port = 0;
    std::string file;        // 端口文件落在哪（空 = 没写）
    std::string source;       // "command-line" / "preference" / "default"
    std::string reason;       // 为什么是这个 source（人话，进 stdout 那一行）
    std::string report_line;  // stdout 那一行（三处报出之一）
};

//   偏好开关读了什么（plan_control_port 问它）：<便携数据根>/<preference file> 里一行 on / off。
struct ControlPortPreference {
    bool enabled = true;
    bool refused = false;
    std::string message;
    std::string source;       // "default" / "preference"
    std::string reason;
};
ControlPortPreference read_control_port_preference();

class ControlPort {
public:
    ControlPort();
    ~ControlPort();
    ControlPort(const ControlPort&) = delete;
    ControlPort& operator=(const ControlPort&) = delete;

    ControlPortStart start(MainWindow& window, const ControlPortPlan& plan);
    void stop();

    bool listening() const;
    int port() const;
    std::string address() const;
    std::string file() const;
    std::string source() const;
    //   中心轮询的次数：闲时它必须**继续走**（窗口的事件循环没有被端口吃掉），忙完也继续走。
    long long polls() const;
    long long served() const;     // 服务过的请求数
    long long dropped() const;    // 因为超限 / 超时 / 忙而**没有执行**的连接数
    bool modal_up() const;        // 此刻有没有模态对话框挡着（忙的判定读的是活控件，不是一个标志位）

private:
    struct Impl;
    std::unique_ptr<Impl> impl_;
};

}  // namespace gui
}  // namespace mmdm
