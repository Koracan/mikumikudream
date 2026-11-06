#pragma once

#include <functional>
#include <string>
#include <vector>

#include "operators/registry.h"

namespace mmdm {
struct InteractionContext;
struct ReadingContext;

namespace session {
struct AppOutcome;
class AppSession;
}

namespace gui {

class MainWindow;

extern const char *const kTheWindowReadingOperatorName;
extern const char *const kTheScreenshotOperatorName;
//  问人那两条：问路径（五个已声明的种类之一，答案是一格路径）与问一句（答案是一格选项文本）。
//  没有窗口的那一跑里这一版没有它们。
extern const char *const kAskPathOperatorName;
extern const char *const kAskChoiceOperatorName;
//   这个窗口用哪一种界面语言（一个必填的语言代码）。
extern const char *const kSetLanguageOperatorName;
//   帮助那两条：同一段文本写进帮助面板与状态行，名字与菜单行要的那个名字是同一个。
extern const char *const kHelpUsageOperatorName;
extern const char *const kHelpAboutOperatorName;

//   窗口接输入的那几件事与窗口自己那三件事的算子名：注册仍只有 interface_layer_operators() 那一份清单。
extern const char *const kStructureRowOperatorName;
//  结构视图那一行的右键菜单：有哪几项、哪一项被选中（探针那一步印的就是它）。
extern const char *const kStructureMenuOperatorName;
extern const char *const kStructureKeyOperatorName;
extern const char *const kStructureDisplayOperatorName;
extern const char *const kTimeCellOperatorName;
extern const char *const kTimeKeyOperatorName;
extern const char *const kTimeFrameOperatorName;
extern const char *const kTimeDisplayOperatorName;
extern const char *const kViewMouseOperatorName;
extern const char *const kGizmoMouseOperatorName;
extern const char *const kViewportKeyOperatorName;
extern const char *const kTriggerActionOperatorName;
extern const char *const kConsoleOperatorName;
extern const char *const kCloseWindowOperatorName;
extern const char *const kPlayOperatorName;
//  带修饰键的窗口级按键入口（键位表的第二个读者）与播放 / 暂停那一条（表里第三行指向它）。
extern const char *const kWindowKeyOperatorName;
//  把键盘交给点名的那个控件：窗口私有那一档，不进会话、不进工程、不进撤销栈。
extern const char *const kWindowFocusOperatorName;
extern const char *const kPlayPauseOperatorName;
//  属性面板那一格数值输入：打字 / 回车 / 离开这一格，走的是控件自己那一条路。
extern const char *const kPropertiesFieldOperatorName;
//  分隔位置那一格：哪一块面板得到多少像素（上下与左右各一条分隔，同一条算子驱动）。
extern const char *const kDividerOperatorName;

//  借条上那一份会话：界面层这组算子的实现从这里拿到它（会话的引用只在一次调用里离开宿主）。
//  会改会话的那一张借条交得出可写的那一份；只读的那一张只交得出只读的这一份。
session::AppSession &the_session_of(InteractionContext &ticket);
const session::AppSession &the_session_this_call_reads(const ReadingContext &ticket);
//  只读算子的收尾仍要在会话上记一笔（一次调用一行账）：只读的那张借条交不出可写的那一份，
//  于是与会话行那两半同一取法，从借条那一格取宽的那一份。
session::AppSession &the_session_this_call_writes(ReadingContext &ticket);

//  这一次调用没有一张带窗口的前台在问，就没有可动的东西：界面层按名拒绝。
std::string the_window_is_missing(const std::string &name);
std::string missing_window_reason(const std::string &operator_name);

//  界面层这组算子共用这一份声明：只走交互那一条路、不落自己的账。参数面、上下文规则与实现由
//  各家族给（参数的路在这里补齐，免得谁少写一格而装不上）。
Operator make_a_window_operator(const char *name, const char *summary, std::vector<OperatorParam> params,
                                std::function<std::string(const Params &, const InteractionContext &)> refusal,
                                std::function<OperatorResult(const Params &, InteractionContext &)> invoke);

//  窗口自己那几件事里只动窗口的那几条（三栏宽度 / 呈现那三格 / 分隔像素 / 键盘交给谁 / 被拿走的删除键）：
//  它们收的是借条的只读视图，一条都改不到会话。
Operator make_a_window_reading(const char *name, const char *summary, std::vector<OperatorParam> params,
                               std::function<std::string(const Params &, const InteractionContext &)> refusal,
                               std::function<OperatorResult(const Params &, ReadingContext &)> answer,
                               OperatorVisibility visibility);

//  它们的答案就是内层那条命令的答案：那一行账由内层落，所以答案也只搬它说的话与它落的那个命令名。
OperatorResult the_answer_of_the_inner_command(const session::AppOutcome &outcome, const std::string &surface);
//  内层那一次调用回答之后的两条落点：一条搬它已经落下的那一行，一条把这一下自己的拒绝落进会话。
OperatorResult the_landed_answer(MainWindow &window, const std::string &name);
OperatorResult the_refusal(MainWindow &window, session::AppOutcome outcome, const std::string &name);
//   读数那一族（Internal）：一根骨落在哪个像素、视口那批真上传账、活控件此刻的读数、单拍推进报停在哪一批。
extern const char *const kPixelOfOperatorName;
extern const char *const kViewportLedgerOperatorName;
extern const char *const kWidgetsOperatorName;
//  刷新控件：与最外层作用域收尾那一次是同一个函数（标题、状态行、菜单勾选、视图标志、进度格子、面板、时间视图），
//  它不碰画面，只把拍子的钟踢一下。
extern const char *const kRefreshWidgetsOperatorName;
extern const char *const kFlushOperatorName;
extern const char *const kStructureViewOperatorName;
//  键位表自己那一条读数：表里那几行，与菜单项此刻真的带着的那个组合。
extern const char *const kKeymapOperatorName;
extern const char *const kTimeViewOperatorName;

std::vector<mmdm::Operator> interface_reading_operators();

}
}
