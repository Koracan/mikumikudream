#pragma once

//   控制端口的**声明**：词汇表（请求字段 / 响应字段 / 各块字段 / 逐 op 表）、协议号、那个端口文件
//   与偏好文件的名字、绑定地址，以及那几条限额的数。
//
//   它单独住一个单元、而且**一个 Qt 头都不带**，因为读它的有两边：
//     · 窗口那一侧（gui/control_port.h 把这一份 include 进来）—— 它只留线：监听 / accept / 队列 /
//       线程 / 回信组装 / 偏好开关 / 报告行；
//     · 命令行那一侧（cli/api_json.cpp 的 --api-json）—— 于是「控制端口能收什么」第一次不读实现
//       就能读到，而命令行那个程序**没有**因此变成 Qt 程序。
//   这一份里只有表与数：它**不执行**任何东西、不写任何文件（那个出口因此仍然只读）。
//
//   名字住在 mmdm：两边都读得到 —— 窗口那一侧在 mmdm::gui 里（按外层名字空间查找），命令行那
//   一侧本来就在 mmdm 里。于是没有一处需要 using 或转发声明（多一处转发就是多一处名字住址）。

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {

// ---- 一份字段的声明（请求字段 / 响应字段 / 各块字段都是这**同一个形状**）----

struct ControlPortField {
    const char* name;
    bool required;    // 这一族请求 / 这一块里必填的那几格
    const char* meaning;
};

// ---- 逐 op 表：这个端口**收哪几条请求**，每条五格 ----
//
//   这张表是 op 名的**唯一**一份声明：控制类那条分界线（control_port_control_requests）与请求
//   字段里 op 那一格的说明名单都是从它**派生**的，所以「加一条 op」只改这一处。
struct ControlPortOpDecl {
    const char* op;        // 这条请求的名字（派发比的就是它）
    const char* summary;   // 一句英文接口文本
    const char* takes;     // 它收哪几个请求字段（逗号分隔；空 = 一个都不收）
    bool control;          // 是不是**控制类**：答案不依赖窗口线程，由端口线程直接答
    const char* why;       // 为什么它必须由端口线程直接答（非控制类：空串）
};
const std::vector<ControlPortOpDecl>& control_port_ops();

// ---- 控制类请求：答案**不依赖窗口线程**的那一类 ----
//
//   分界线只有一条：这一类的答案**不读会话、不读活控件**，所以它可以在**端口线程上直接答** ——
//   窗口线程被一条不合作的脚本卡住时，它是唯一还答得出来的东西。status 与 kill 是这一类里的两条。
//   它们的响应只含 ok / exit_code / refusal / text / control 这类**自证**的东西，
//   会话读数（state / window / log / outputs / traceback）**一格都不带**：那几格在这条路上是
//   "没有"，而不是"上一次的旧值"—— 见下面 control_port_control_absent_fields()。
//
//   为什么要把这条分界线写成表、而不是靠约定：留给人直觉的话，下一条请求就会凭感觉选边，
//   而选错的那一边只在窗口卡住时才暴露。
//
//   这张表是**派生**出来的（逐 op 表里 control == true 的那几行，连字符串都是同一份），
//   不是第二份名单。
struct ControlPortControlRequest {
    const char* op;        // 这一类里的一条请求（status / kill）
    const char* takes;     // 它收哪几个请求字段（逗号分隔；空 = 一个都不收）
    const char* summary;   // 一句英文接口文本
    const char* why;       // 为什么它必须由端口线程直接答（为什么不能在窗口线程上排队）
};
const std::vector<ControlPortControlRequest>& control_port_control_requests();

// ---- 请求字段：协议的全部词汇 ----
//
//   请求里出现**不在这张表里**的字段一律**点名拒绝**（本仓既有不变量：拼错的名字不许被静默忽略）。
//   这张表是请求词汇**唯一**的一份声明：协议拒绝按它点名、判据按它比对响应里少了哪几格，
//   所以「表里写了什么」与「协议收什么」不可能漂成两份。
//   op 那一格的说明里那份 op 名单是从逐 op 表生成的（这里不手抄第二份）。
const std::vector<ControlPortField>& control_port_request_fields();

// ---- 响应的字段 ----
const std::vector<ControlPortField>& control_port_response_fields();

//   那条**按需**的只读 op（op=widgets）多出来的那一块：活控件读数（视口自己那份场景、
//   时间轴面板自己那一份，以及"那一处收尾被跑过几次"）。只有问它的那条请求的答案里有它 ——
//   别的答案里一格都不带（见 control_port_widget_fields()）。
const std::vector<ControlPortField>& control_port_widget_fields();

//   另一条**按需**的只读 op（op=phases）多出来的那一块：会话开着的这段时间里八个相位各被跑过几次、
//   一共花了多少毫秒（编辑数据摘要 / 整份动作编码 / 视口装配 / 求值重放 / 状态与日志 / 大纲与活范围
//   / 实时预览那一拍常驻推进 / 那半"交给窗口与画出去"）。
//   与 widgets 那一块同族：只有问它的那条请求的答案里有它。
const std::vector<ControlPortField>& control_port_phase_fields();

//   状态位：为将来的「延迟完成」留位。每个答案都在它那条请求跑完之后才组装，所以恒为 finished。
const std::vector<ControlPortField>& control_port_status_fields();

//   三条限额（请求大小上限 / 客户端超时 / 发送超时）：报出来就是为了**可判**。
const std::vector<ControlPortField>& control_port_limit_fields();

//   控制类回答**不带**的那几格（会话读数，以及"窗口线程真的跑过东西"才有的那几格）。
//   判据按这张表比对响应里真的少了哪几格 ⇒「没有」是**声明出来的**，不是碰巧缺席。
const std::vector<ControlPortField>& control_port_control_absent_fields();

//   控制类回答**多出来**的那一块（control）：端口自己做了什么 —— 此刻在跑的是哪一条、谁的、
//   跑了多久，kill 杀掉了哪一条，以及它清掉了几条排队的。它是自证的字据（端口自己的账），不是
//   会话读数。
const std::vector<ControlPortField>& control_port_control_block_fields();

// ---- 协议号与那几处名字 ----
//
//   端口那三条事实（无鉴权 / 只绑回环 / 不是安全边界）不是 .exe 的调用面：它们的**文字**住在
//   i18n/catalog.tsv 的 readme.control_port.note.<id> 里（两种语言各一句），读的人是包里那份 README
//   的读者；判据比的是**集合**（哪几个 id 在不在），不是措辞（tests/test_82 / test_93）。
const char* control_port_protocol();
const char* control_port_preference_file_name();   // 相对便携数据根（偏好开关那份）
const char* control_port_published_file_name();    // 相对便携数据根（报出端口号那份）
const char* control_port_loopback_address();

//   三条限额与那两个常量（同时在挂的连接上限、轮询间隔）：同一份声明，读数与声明不许漂成两份。
std::size_t control_port_max_request_bytes();
int control_port_client_timeout_ms();
int control_port_send_timeout_ms();
int control_port_poll_interval_ms();
std::size_t control_port_max_clients();

std::string control_port_limits_json();   // 那三条，JSON 形态（端口文件与 status 响应都写它）
std::string control_port_limits_text();   // 那三条，key=value 形态（stdout 那一行）

}  // namespace mmdm
