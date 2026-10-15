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

// ---- 一块按需读数的**读者**：在宿主那条线程上现读一份 JSON 对象 ----
//
//   视图是界面层那条缝（control/host.h 的 HostView）交上来的；**共享那一半**的读者（分相累计那
//   一条）一个视图都不碰 —— 它读的是会话那一侧的累计账，所以没有界面层的宿主上也读得出来。
class HostView;

//   一份按需读数的答案里，从端口那一侧交进去的几格：这一封答案自己的计数与「此刻有没有模态」。
//   window 那一块报的就是它们，所以它们由端口这一侧交进来（只有端口自己有这几个数）。
struct ControlPortHostReadings {
    long long polls = 0;
    long long served = 0;
    long long dropped = 0;
    bool modal = false;
};

//   空串 = 这一台此刻读不出来（端口已经听着了，而窗口还没把视图接上来）—— 端口据此给一句
//   **具名拒绝**，不是悄悄给一格空对象。
typedef std::string (*ControlPortBlockReader)(HostView* view,
                                              const ControlPortHostReadings& readings);

// ---- 一块按需读数的形状：它在信封块词汇里那一条 ----
//
//   名字与形状住**共享**那一半（信封的词汇，见下面 control_port_blocks()）；"一份答案能不能带它"
//   由逐 op 表那一行说（不带块的 op 那一格是 nullptr）。
struct ControlPortBlockDecl {
    const char* block;                             // 块的名字（它在答案里那一格的键）
    const char* fields_key;                        // 它的形状报在哪张表里（机读出口里那个键名）
    const std::vector<ControlPortField>* fields;   // 那张表本身
};

// ---- 一条 op 的答案**点名叫一块读数**时的那两件事（大多数 op 不带块 ⇒ nullptr）----
//
//     * declared —— 那一块在信封块词汇里那一条（名字与形状都在那里）；
//     * read     —— 谁去读它。读它的是**声明这一条 op 的那一半**：会话那一侧的累计账（分相累计）
//                   不需要视图，所以它写在共享那一半；只有界面层拿得到的（活控件 / 窗口）由界面层
//                   写（见 control_port_interface.h）。
struct ControlPortOpBlock {
    const ControlPortBlockDecl* declared;
    ControlPortBlockReader read;
};

// ---- 逐 op 表：这个端口**收哪几条请求**，每条五格（外加"带哪一块"那一格）----
//
//   这张表是 op 名的**唯一**一份声明：控制类那条分界线（control_port_control_requests）与请求
//   字段里 op 那一格的说明名单都是从它**派生**的，所以「加一条 op」只改这一处。
struct ControlPortOpDecl {
    const char* op;                  // 这条请求的名字（派发比的就是它）
    const char* summary;             // 一句英文接口文本
    const char* takes;               // 它收哪几个请求字段（逗号分隔；空 = 一个都不收）
    bool control;                    // 是不是**控制类**：答案不依赖窗口线程，由端口线程直接答
    const char* why;                 // 为什么它必须由端口线程直接答（非控制类：空串）
    const ControlPortOpBlock* block; // 这条请求的答案多带哪一块（不带 = nullptr）
};

//   **本宿主服务哪些请求**：两半的组合 —— 算子层那一半（下面那张表）＋ 界面层那一半
//   （control_port_interface.h 那一份声明：这个前端链进来哪一份定义，就组合进哪一份）。派发、
//   点名拒绝里那份名单、端口状态报出的那一格，读的都是这一处 —— 所以"这台宿主能收什么"只有一个
//   答案，而它就是这一版二进制的事实（没有界面层的宿主上，那一层的几条请求连一行都没有）。
const std::vector<ControlPortOpDecl>& control_port_ops();

//   算子层那一半本身：每个宿主都有的那几条（线 / 队列 / 信封 / 会话读数 / 控制块 / 端口状态 /
//   跑算子 / 跑脚本 / 让宿主退出）。机读出口里**第一张** op 表报的就是它 —— 界面层那一半报在
//   第二张表里，两张表合起来才是本宿主服务的那一张。
const std::vector<ControlPortOpDecl>& control_port_shared_ops();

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

// ---- 各块的形状：**信封的词汇**（每一个宿主都读得到的那一张表）----
//
//   信封（以及它下面每一块的形状）是**共享**的那一半：请求 / 响应 / 各块在两条宿主上是同一套
//   字段，变的只是"哪一条请求带哪一块"（那由两半的 op 表说，见上面）。所以这几张块形状表在这里
//   声明一次，而"谁来带它、谁去读它"住在界面层那一半（control_port_interface.h）。
//
//   活控件读数那一块的形状：视口自己那份场景、时间轴面板自己那一份，以及"那一处收尾被跑过几次"。
//   它按**需**：只有点名要它的那条请求的答案里有它 —— 别的答案里一格都不带。
const std::vector<ControlPortField>& control_port_widget_fields();

//   分相累计那一块的形状：会话开着的这段时间里八个相位各被跑过几次、一共花了多少毫秒（编辑数据
//   摘要 / 整份动作编码 / 视口装配 / 求值重放 / 状态与日志 / 大纲与活范围 / 实时预览那一拍常驻
//   推进 / 那半"交给窗口与画出去"）。与 widgets 那一块同族：只有点名要它的那条请求才带。
const std::vector<ControlPortField>& control_port_phase_fields();

//   窗口读数那一块的形状：活窗口的宽高、那条线程自己的取件计数、此刻有没有模态挡着，以及状态栏那
//   两格此刻真的印着什么。它与上面两块同族：**按需** —— 它不再出现在每一封普通答案里（那样每答
//   一条都要去读一次活控件），只有点名问它的那条请求才带。
const std::vector<ControlPortField>& control_port_window_fields();

// ---- 信封的**块词汇**：一份答案在固定那几格之外还可能带哪几块读数 ----
//
//   一块读数在信封里是一个**具名**的块，而它的形状住在上面那几张块形状表里（机读出口里那几张表的
//   键名由这一份词汇说了算）。这份词汇是**共享**的那一半：两份出口里逐条相同，因为"这个协议的信封
//   能带哪几块"是线那一侧的事实。
//
//   它**不是**"这台宿主收了什么"：哪一条请求带哪一块由**逐 op 表**说（那些行引用词汇里那一条），
//   而"那几条请求在哪台宿主上在不在"由两半的组合说 —— 没有界面层的宿主上，只有界面层拿得到的那几条
//   请求不在 op 表里，而这份词汇照旧在（那些块的形状本来也在：那份生成的文档与判据按名字取它们）。
//
//   词汇里全部几条（机读出口按它渲染 blocks 那几行与那几张 <块名>_fields 表，一处都不手抄）。
const std::vector<ControlPortBlockDecl>& control_port_blocks();

//   词汇里那一块各一条：逐 op 表那几行引用的是**这一条**，所以名字与形状在整份代码里只写一遍。
const ControlPortBlockDecl& control_port_widgets_block();
const ControlPortBlockDecl& control_port_phases_block();
const ControlPortBlockDecl& control_port_window_block();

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

//   这一台宿主的生死归谁：**非空** = 不归端口（那是一句具名拒绝），空 = 这一台自己管自己的生死
//   （"让它退"那一条真的让它走）。它由**两半的组合**给出（跟逐 op 表同一处来源）：界面层那一半说
//   得出"窗口那一台"（只有它知道那个窗口存在），没有界面层的那一台根本没人能替它说。
const char* control_port_life_refusal();

// ---- 协议号与那几处名字 ----
//
//   端口那三条事实（无鉴权 / 只绑回环 / 不是安全边界）不是 .exe 的调用面：它们的**文字**住在
//   i18n/catalog.tsv 的 readme.control_port.note.<id> 里（两种语言各一句），读的人是包里那份 README
//   的读者；判据比的是**集合**（哪几个 id 在不在），不是措辞（tests/test_82 / test_93）。
const char* control_port_protocol();
//   「哪条前端在问」那一格上，控制端口这条路**自称的名字**：它是**一个**事实（同一个前端的几处读法
//   说的是同一个名字），所以只有这一处写着它 —— 端口核心给没有视图那台宿主拼 state 块、窗口那一跑的
//   两处、以及命令行那台宿主把会话动作交进会话时引的都是它。改名于是只改这一处。
//   （窗口那一跑还有别的名字：控制台 / 脚本入口 / 探针，各说各的 —— 那几个不在端口这份声明里。）
constexpr const char* kControlPortSurface = "control_port";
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
