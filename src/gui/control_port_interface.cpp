#include "control/control_port_interface.h"

#include "control/host.h"                 // HostView：界面层那一半的活读数那条缝
#include "session/phase_ledger.h"        // 分相累计那一条读数（会话那一侧那份账）

//   **窗口宿主**组合进来的界面层那一半：这个前端有界面层，所以它的端口表里多出三条**按需**的
//   请求 —— 窗口读数 / 活控件读数 / 分相累计。三条各自带一块读数，而那一块的形状是信封的共享
//   词汇（control_port_declaration.cpp 里那三张 *_fields 表）；这一份声明说的是"哪一条请求带
//   哪一块、谁去读它"。
//
//   为什么这三样属于**这一层**：它们读的都是"窗口这一跑里才存在的东西" —— 活控件的场景与时间轴、
//   窗口自己的几何与状态栏、以及常驻那一拍里"交给窗口并画出去"那半格。算子层那一半（线 / 队列 /
//   信封 / 会话读数 / 控制块，与端口状态 / 跑算子 / 跑脚本 / 让宿主退出）一个字节都不认得它们，
//   所以没有界面层的那台宿主上它们连一行声明都没有。
//
//   三条都是**按需**的：读它们要钱（读一次活控件、算一次内容摘要、读一次窗口几何），所以它们不
//   进每一封普通答案，只有点名问它的那条请求才带那一块 —— 而"点名"就是一个名字，不是一个开关。

namespace mmdm {
namespace {

// ---- 三条读数：**只有界面层答得出来**的那三块 ----
//
//   每一条都在**宿主那条线程**上现读（执行与响应组装都住在那条线程上），所以它们读到的就是此刻
//   真的在被画、真的挂着的那些东西。空串 = 这一台此刻读不出来（端口已经听着了，而窗口还没把视图
//   接上来）—— 端口据此给一句具名拒绝，而不是悄悄给一格空对象。

std::string read_the_widgets(HostView* view, const ControlPortHostReadings& readings)
{
    (void)readings;
    return view != nullptr ? view->live_widgets_json() : std::string();
}

std::string read_the_phases(HostView* view, const ControlPortHostReadings& readings)
{
    (void)view;
    (void)readings;
    //   这一块读的是会话那一侧那份**累计**账（不碰控件）：八个相位各被跑过几次、一共多少毫秒。
    return mmdm::gui::phase_totals_json();
}

std::string read_the_window(HostView* view, const ControlPortHostReadings& readings)
{
    //   窗口那几格里有**活控件**上的两个读数（状态栏那两格），所以这一条也只有在视图接上之后才
    //   读得出来；其余几格是这一封答案自己的计数，由端口那一侧交进来。
    return view != nullptr ? view->window_readings_json(readings.polls, readings.served, readings.dropped,
                                                       readings.modal)
                           : std::string();
}

// ---- 三块（词汇里那一条 + 谁去读它）----
//
//   名字与形状不写在这里：它们住在共享的块词汇里（control_port_blocks），这里只说"这三块各由这一
//   层的哪个函数现读"。
const ControlPortInterfaceBlock kWidgetBlock = {&control_port_widgets_block(), &read_the_widgets};
const ControlPortInterfaceBlock kPhaseBlock = {&control_port_phases_block(), &read_the_phases};
const ControlPortInterfaceBlock kWindowBlock = {&control_port_window_block(), &read_the_window};

// ---- 三条请求（名字 / 一句接口文本 / 它收哪几个请求字段 / 它带哪一块）----
//
//   三条都**不收**请求字段：它们是只读的，"问什么"已经写在名字里了（多给一个字段会被点名拒绝）。
const std::vector<ControlPortInterfaceOpDecl> kOps = {
    {"widgets",
     "answer with the window's live widget readings (the viewport's own scene and the timeline panel's "
     "own frame / live range / slider) without running anything",
     "", &kWidgetBlock},
    {"phases",
     "answer with how long each phase of this session's work has taken so far (a call count and a total "
     "in milliseconds per phase: the edit data digest, the whole-motion encode, the viewport assembly, "
     "the evaluation replay, the state and log line, the outliner and the live range, the resident beat "
     "of the real-time preview and the half of that beat that reaches the window) without running "
     "anything",
     "", &kPhaseBlock},
    {"window",
     "answer with the live window readings (its geometry, the host thread's own counters, whether a "
     "modal is up, and what the status bar holds right now) without running anything",
     "", &kWindowBlock},
};

const ControlPortInterfaceHalf kHalf = {&kOps};

}  // namespace

const ControlPortInterfaceHalf* control_port_interface_half()
{
    return &kHalf;
}

}  // namespace mmdm
