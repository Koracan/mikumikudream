#include "control/control_port_interface.h"

#include "control/host.h"                 // HostView：界面层那一半的活读数那条缝

//   **窗口宿主**组合进来的界面层那一半：这个前端有界面层，所以它的端口表里多出两条**按需**的
//   请求 —— 窗口读数与活控件读数。两条各自带一块读数，而那一块的形状与名字是信封的共享词汇
//   （control_port_declaration.cpp 里那三张 *_fields 表）；这一份声明说的是"哪一条请求带哪一块、
//   谁去读它"。
//
//   为什么这两样属于**这一层**：它们读的都是"窗口这一跑里才存在的东西" —— 活控件的场景与时间轴、
//   窗口自己的几何与状态栏。算子层那一半（线 / 队列 / 信封 / 会话读数 / 控制块，与端口状态 /
//   跑算子 / 跑脚本 / 让宿主退出）一个字节都不认得它们，所以没有界面层的那台宿主上它们连一行
//   声明都没有。
//
//   与它们同族的第三条**分相累计**不住在这里：那一块读的是会话那一侧那份累计账，一个视图都不碰，
//   所以它是共享那一半的一条按需 op（control_port_declaration.cpp）—— 没有窗口的宿主上它照旧答
//   得出（那八个相位里由窗口线程推进的那半格在那种宿主上读 0，那是诚实的读数）。
//
//   两条都是**按需**的：读它们要钱（读一次活控件、读一次窗口几何），所以它们不进每一封普通答案，
//   只有点名问它的那条请求才带那一块 —— 而"点名"就是一个名字，不是一个开关。

namespace mmdm {
namespace {

// ---- 两块读数：**只有界面层答得出来**的那两块 ----
//
//   每一条都在**宿主那条线程**上现读（执行与响应组装都住在那条线程上），所以它们读到的就是此刻
//   真的在被画、真的挂着的那些东西。空串 = 这一台此刻读不出来（端口已经听着了，而窗口还没把视图
//   接上来）—— 端口据此给一句具名拒绝，而不是悄悄给一格空对象。

std::string read_the_widgets(HostView* view, const ControlPortHostReadings& readings)
{
    (void)readings;
    return view != nullptr ? view->live_widgets_json() : std::string();
}

std::string read_the_window(HostView* view, const ControlPortHostReadings& readings)
{
    //   窗口那几格里有**活控件**上的两个读数（状态栏那两格），所以这一条也只有在视图接上之后才
    //   读得出来；其余几格是这一封答案自己的计数，由端口那一侧交进来。
    return view != nullptr ? view->window_readings_json(readings.polls, readings.served, readings.dropped,
                                                       readings.modal)
                           : std::string();
}

// ---- 两块（词汇里那一条 + 谁去读它）----
//
//   名字与形状不写在这里：它们住在共享的块词汇里（control_port_blocks），这里只说"这两块各由这一
//   层的哪个函数现读"。
const ControlPortOpBlock kWidgetsOnDemand = {&control_port_widgets_block(), &read_the_widgets};
const ControlPortOpBlock kWindowOnDemand = {&control_port_window_block(), &read_the_window};

// ---- 两条请求（名字 / 一句接口文本 / 它收哪几个请求字段 / 它带哪一块）----
//
//   两条都**不收**请求字段：它们是只读的，"问什么"已经写在名字里了（多给一个字段会被点名拒绝）。
const std::vector<ControlPortInterfaceOpDecl> kOps = {
    {"widgets",
     "answer with the window's live widget readings (the viewport's own scene and the timeline panel's "
     "own frame / live range / slider) without running anything",
     "", &kWidgetsOnDemand},
    {"window",
     "answer with the live window readings (its geometry, the host thread's own counters, whether a "
     "modal is up, and what the status bar holds right now) without running anything",
     "", &kWindowOnDemand},
};

// ---- 宿主的生死归谁（这一层说得出来）----
//
//   窗口这一跑的生死在**那个窗口**手里：收掉它的那一步是关窗口（未保存改动那道保护、那条内置脚本
//   都在界面层），端口这一侧一步都做不了。所以"让它退"那一条在这里的结局是**具名拒绝** —— 一句
//   它做得到的话，而不是一句它做不到的话。
const ControlPortLifeOwner kLife = {
    false,
    "control_port: refusing: this host's life belongs to the window in front of it, and closing that "
    "window is what takes it down; the port cannot end this host; nothing was done"};

const ControlPortInterfaceHalf kHalf = {&kOps, &kLife};

}  // namespace

const ControlPortInterfaceHalf* control_port_interface_half()
{
    return &kHalf;
}

}  // namespace mmdm
