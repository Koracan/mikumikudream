#pragma once

//   控制端口**住在界面层的那一半**（两半已经分家）：**窗口宿主**把宿主（src/control/host.h 的
//   SessionHost）接起来的那几件事 —— 窗口线程的定时器**排水**（排水口那一份实现）、**模态**、
//   对话框**注入**、**i18n**、那个**端口文件**，以及"窗口那一份读数"（视图那一份实现）。
//
//   线那一侧（监听 / accept / 收 / 请求队列 / 写）、信封、控制类请求、派发与那条串行队列都搬到
//   src/control/ 了（那个库不链 Qt、也不 include 界面层的头）。这一侧只经两条缝与它说话：
//     * mmdm::HostView   —— 端口核心问"窗口那几样读数 / 模态 / 把会话画出去 / 脚本那条路的会话
//                           访问"时走的接口（本文件下面的 WindowPortView 实现它）；
//     * mmdm::HostDrain  —— "谁在什么节拍上跑队列里那条请求"（本文件下面的 WindowDrain 实现它：
//                           窗口线程上的一个 QTimer；命令行宿主将来接它自己的主循环）。
//
//   这一侧仍然守着两条：**执行与响应组装住在宿主那条线程上**（窗口那一跑就是窗口线程 —— 每条
//   响应都带活会话与活控件的读数，那些只能在窗口线程上取）；**偏好开关与命令行上那个开关先于
//   窗口**（认不出来时什么都不做）。
//
//   端口号在**三处**报出（状态栏那一格、stdout 一行、便携数据目录里的那个文件），三处是**同一个
//   数字**：报出由本文件这一处生成（report_line() / 那个端口文件），判据因此可以逐字比对。

#include "control/host.h"   // 宿主与那两条缝（不链 Qt 的那一份）

#include <memory>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {

class MainWindow;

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

//   **窗口宿主**：把宿主上那一条端口接起来的那一份界面层实现。
//
//   今天一个进程里就这一台宿主（窗口那一跑），所以这一份也就是**今天唯一**接上的那台。它与端口
//   核心的分工写在自己的 .cpp 里：视图（窗口读数 / 模态 / 脚本绑定）与排水口（窗口线程的 QTimer）
//   都是它造出来的，端口的线那一侧与那条串行队列住在宿主里。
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
    //   窗口线程取件流水的次数：闲时它必须**继续走**（窗口的事件循环没有被端口吃掉）。
    long long polls() const;
    long long served() const;     // 窗口线程组装过答案的请求数
    long long dropped() const;    // 因为超限 / 超时 / 连接已经不在而**没有执行**（或写不出去）的连接数
    //   此刻有没有模态对话框挡着：窗口线程每轮从**活控件树**上重算一次写进端口那一侧那个原子
    //   标志，端口线程读它（"这一条到的时候模态挡着吗"）—— 于是没有任何线程跨线程读控件。
    bool modal_up() const;
    //   端口线程自己的 tick 计数（响应里 queue 那一格报的那个）：它只属于线那一侧，所以
    //   "窗口线程被一条长活占住时端口还在不在动"这件事看它，不看窗口线程那个计数。
    long long wire_polls() const;

private:
    struct Impl;
    std::unique_ptr<Impl> impl_;
};

}  // namespace gui
}  // namespace mmdm
