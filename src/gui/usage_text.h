// ★ 票 11（.scratch/gui-wiring）：**用法文本的唯一来源** + 「Help 的结论要不要显示出来」的**纯函数** ★
//
// 病根（票面 §为什么）：AppSession::help_usage() / help_about() 确实返回了 ok=1 与一段 message、
// 也确实记了一行日志，**但窗口里没有任何东西显示它**：状态栏那一行只放会话状态，那段话的唯一消费者
// 是探针。本文件把「显示那一步」的两块地基做成代码事实：
//
//   ① usage_text() —— 窗口 **--help 打印的那一份** 与 **Help → 用法 显示的那一份** 是**同一份**：
//      main.cpp 的 printUsage() 只是 fputs(usage_text())，app_session 的 help_usage() 只是
//      payload = usage_text()。判据 = 两处**逐字**相同（漂一个字就红）：tests/test_67_help_is_visible.py
//      拿 mmdm_gui --help 的 stdout 与窗口探针打出来的载荷逐字节比。
//   ② help_display_decision() —— 「显示还是不显示」是一个**纯函数**（输入：平台是否无头 / 窗口是否
//      交互；输出：show / log-only）。无头下**绝不**显示（票 02 的规矩：模态 exec() 会永远等下去），
//      结论改走状态栏那一行；探针判的就是这个函数的结论（含真值表）。
#pragma once

#include <string>

namespace mmdm {
namespace gui {

// 窗口的用法文本（**唯一一份**）：mmdm_gui --help 打印的就是它，Help → 用法 显示的也是它
//（两处逐字相同：漂一个字就红）。
std::string usage_text();

// 多行文本 -> 一行（换行 -> " / "）：状态栏只放一行，而「要显示的那段话」是多行的。
// **唯一**一份实现（状态栏那一路用它；探针与测试按同一条规则读回来）。
std::string one_line(const std::string &text);

// ---- 「显示还是不显示」：纯函数（无 Qt、无副作用、可判）----
enum class HelpDisplay { Show, LogOnly };

struct HelpDisplayDecision {
    HelpDisplay display = HelpDisplay::LogOnly;
    std::string name;    // "show" / "log-only"（探针与测试读的就是它）
    std::string reason;  // 为什么这么决定（**点名**；log-only 时说清为什么不能显示）
};

// 输入只有两个（都是事实，不是猜测）：
//   * headless    —— 平台是无头插件（offscreen）：没有窗口、没有人点得动模态对话框；
//   * interactive —— 窗口真的显示在屏幕上（show() 过）。这一格**不看平台**：两个输入互不相消。
// 平台先判：无头 ⇒ 只记日志（哪怕控件树自己那套"可见"成立）；真平台但窗口没显示 ⇒ 也只记日志。
HelpDisplayDecision help_display_decision(bool headless, bool interactive);

}  // namespace gui
}  // namespace mmdm
