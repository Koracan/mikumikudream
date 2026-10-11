#pragma once

#include "cli/embedded_python.h"
#include "gui/app_session.h"

#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace gui {

class MainWindow;

// ---- 执行器的**宿主**这一半：脚本跑在哪一个会话上 ----
//
// 执行器只有一份（src/cli/embedded_python.cpp 的 mmdm::ScriptInterpreter）。窗口里的控制台、
// 窗口探针那条「跑代码」的 op、命令行上的脚本入口都调它 —— 这一层只回答「绑哪一个会话」：
//
//   控制台   : 眼前这个窗口持有的会话 + 窗口（surface = "console"）
//   探针的 op: 同上（surface = "window_probe"）—— 那条 op 走的就是控制台面板本身
//   脚本入口 : 按会话来源参数组开出来的那个会话 + 一个窗口（surface = "script_entry"）
//
// 「眼前有没有一个**真**窗口」是独立的一格：无头平台的空壳不算（offscreen 没有像素），
// 于是「缺窗口」是一次**具名**拒绝，而不是一个看起来成功的读数。

// 会话命令 -> 会话上那一条。**唯一**的映射：命令名与它收哪几个参数都读 session_command_decls()
// （cli/embedded_python.cpp 那一份声明），所以「模块里有什么」与「这里实现了什么」同源。
mmdm::SessionCommandResult run_session_command(AppSession& session, const std::string& command,
                                               const std::vector<std::string>& positional,
                                               const std::vector<std::pair<std::string, std::string>>& named,
                                               bool has_window);

// 会话状态的机器可读形态（**现读**，不是缓存的一份）。脚本、探针与判据读的是这一个函数。
//
// evidence 非空 ⇒ 这是**点名要证据**的那条命令的答案：多出来的是产物那两格。别的答案里一格都不带，
// 所以"常规答案里有没有它"这件事只有一个答案（就是这一格传没传）。
//
// appearance 非空 ⇒ 这是**点名要外观**的那条命令的答案：多出来的是装配那几格（指纹 / 帧号 /
// 顶点 / 索引）。digest 非空 ⇒ 这是**点名要摘要**的那条命令的答案：多出来的是作用域与那 64 位
// （与帧有关的两个作用域再带上它是哪一帧的）。三次点名各管各的：点名了一条不会顺手带上另一条。
std::string session_state_json(const AppSession& session, bool has_window,
                               const std::string& surface,
                               const AppEvidence* evidence = nullptr,
                               const AppAppearance* appearance = nullptr,
                               const AppDigest* digest = nullptr);

//   哪几条会话命令**点名要了外观**（它们答的东西就是"要上传的那批字节"或窗口里画的那一份）：
//   端口那条收尾（"窗口跟着会话走"）只对点了名的那条请求推，别的一律不装配。
bool names_the_appearance(const std::string& command);

// 把「一个窗口 / 一个没有窗口的会话」绑成脚本看得见的那一个。
class WindowSessionBinding : public mmdm::SessionBinding {
public:
    WindowSessionBinding(AppSession* session, MainWindow* window, bool real_window,
                         std::string surface);

    bool has_session() const override;
    bool has_window() const override;
    std::string surface() const override;
    std::string state_json() const override;
    std::vector<std::string> command_log() const override;
    mmdm::SessionCommandResult run(const std::string& command,
                                   const std::vector<std::string>& positional,
                                   const std::vector<std::pair<std::string, std::string>>& named) override;

    // 这一次执行在会话命令日志里留下的**恰好一行**（否则「每条 op 恰好一行」那条契约有洞）。
    AppOutcome note(const std::string& code, const mmdm::ScriptReport& report);

    //   这一次执行**点名要过外观、而且窗口还没被交过**没有：端口那条收尾问的就是它。读走即清
    //   （下一次执行重新算），所以"这一次"不会读到上一次的答案；而自己就把窗口交掉的那条命令
    //   （抓窗口那一条）是当场付掉的，它不会在这里再被问一次"交不交"。
    bool take_the_naming();

private:
    AppSession* session_ = nullptr;
    MainWindow* window_ = nullptr;
    bool real_window_ = false;
    std::string surface_;
    bool named_the_appearance_ = false;
};

// 眼下有没有一个**真**窗口（offscreen 的空壳不算）：控制台、探针与脚本入口问的是这一个函数。
bool has_a_real_window();

}  // namespace gui
}  // namespace mmdm
