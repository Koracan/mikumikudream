#pragma once

//   "mmdm --session ..." 那一条手势：**命令行自己的入口**（与 --api-json / -b 同族），**不是算子** ——
//   进了算子注册表，它就会出现在窗口菜单、控制台与 mcp 里（Story 19）。三条：
//     * --session start  起一台**后台宿主**：终端立刻返回，并把端口号与 pid 印出来；
//     * --session stop   让那台宿主退（一条**控制类**请求 quit，答案不带会话读数）；
//     * --session host   宿主**自己**：原地阻塞着跑（内部那一条 —— start 起的就是它）。
//   不带值、或者给了一个不在这三条里的值 => **点名拒绝**（rc 走 mmdm::exit_code_refused() 那**一份**）。
//
//   这条路上没有 Qt，也没有界面层：宿主持有的会话是**同一个** AppSession（src/session），端口是
//   **同一个** ControlPort（src/control），差别只在"没有视图接上来" —— 所以它答得出端口状态、
//   跑**无头那几条算子**（答案里 state 那一块是共享那一份渲染）、**真的跑一段脚本**（脚本看见的
//   就是这一台自己那份会话）与"让宿主退出"，而界面层那两条按需请求（widgets / window）**根本不在
//   它的表里**；脚本里点到界面层那些能力时被拒的是**那一条能力**（按名、什么都没做），不是整条请求
//   （见 control/control_port.h 的 attach_the_view 那一段）。
//
//   父进程**有界等待**子进程发布端口号：到点就"什么都没发生"（把刚起的那个子进程收掉、自己不印
//   任何东西、rc=2）。那个界是 .cpp 里那个具名常量。
//
//   **stop 今天要人给 --port**（那个号由 --session start 印出来）：这一版**不去把宿主找出来** ——
//   那件事（同一份便携数据根上至多一台后台宿主、第二次发起点名拒绝并报出已有宿主的端口与 pid、
//   stop 改读那个端口文件、陈旧端口文件按"连一次问答"判活后点名清掉）不在这里，这一条不为它先做
//   一半。要接的地方在 .cpp 里逐处点名（parse_session_gesture 与 stop_the_host）。

#include <string>
#include <vector>

namespace mmdm {

//   args = --session **之后**的那些（第一个是手势名：start / stop / host）。
//   返回值就是进程退出码。
int run_session_gesture(const std::vector<std::string>& args);

}  // namespace mmdm
