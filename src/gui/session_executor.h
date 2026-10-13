#pragma once

#include "cli/embedded_python.h"
#include "gui/app_session.h"
#include "gui/session_borrow.h"
#include "operators/registry.h"      // 可见性（Visible / Internal）：内置脚本与算子同一套语义
#include "operators/session_actions.h"

#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace gui {

class MainWindow;
class WindowSessionBinding;   // 定义在本头文件下面（这里只用它的引用）

// ---- 内置脚本：界面层那一族"一条动作要串几步"的入口 ----
//
//   它按名字注册、由**界面层**跑（脚本说的是"这个前端此刻怎么做这件事"），可见性与算子同一套语义
//   （Visible 进文档与帮助、Internal 只注册不露）。一条动作要串几步 / 要按输入选路 / 要问一句时
//   落在这里 —— 算子层不许为了它们长出多出来的参数，而界面层不许自己实现一份业务，所以这条脚本
//   只**串算子、选路与提问**：它调的每一样东西都还是算子。
//
//   为什么"问一句"的答案由既有的那个入口喂：路径与答案的喂入口只有一处（FileDialogAnswers /
//   真对话框，见 gui/file_dialogs.h）—— 于是驱动这条脚本的方式与驱动任何一条探针 op 的方式同形，
//   脚本不需要长得只有菜单用得到的样子。
struct BuiltinScriptDecl {
    std::string name;                  // 稳定名（菜单那一行的 command 就是它）
    OperatorVisibility visibility = OperatorVisibility::Visible;
    std::string doc;                   // 一句英文接口文本
    std::string source;                // 脚本本体（Python：只串算子、选路与提问）
};

//   那一族里"保存工程"那一个的**名字**：它只写在这一处 —— 注册（那一族的声明表）、菜单那一行
//   （landing=Script 那一行的落点名）与退出流程的保存支读的都是它。改名于是只改这一处，而改行为
//   本来就只有一处（那条脚本自己）：那两件事实各只有一处来源，才谈得上"两个入口调的是同一条脚本"。
extern const char* const kSaveProjectScriptName;

//   按声明顺序（= 帮助与文档里的顺序）。
const std::vector<BuiltinScriptDecl>& builtin_scripts();
//   nullptr = 没有这个名字（调用方据此具名拒绝，不许静默当成某一条）。
const BuiltinScriptDecl* find_builtin_script(const std::string& name);

//   把一条内置脚本跑在这个前端的会话上（脚本自己那一个命名空间，不是控制台的 REPL）。
//   答案就是执行器那一份报告：结论、拒绝句、以及这一次真的落到会话账上的那几行。
//   没有这个名字 ⇒ 具名拒绝（什么都不做），不是静默当成某一条。
mmdm::ScriptReport run_builtin_script(const std::string& name, WindowSessionBinding& binding);

//   把**一行菜单项**落到它的落点上（界面层那张表的 landing 那一列），把结论包成一份 AppOutcome
//   （状态栏 / 面板 / 探针读的就是它）。三类落点各走各的路，而"这一下到底是哪一条"只由那一行说：
//
//     * Operator —— 名字与参数递给**算子**那一条入口（借条摆上下文），界面层不直调会话实现；
//     * Script   —— 跑那条内置脚本（它自己串算子）；
//     * Window   —— 窗口自己的事（面板开关 / 帮助 / 退出 / 视角），不碰会话。
//
//   一次点击**恰好留一行账**：落到会话上的那些由那条动作自己的实现记（会话账），什么都没落上去的
//   那一下由这里记（前端记录，说清这一下被拒了）—— 两列都不长说明这一下没留下任何一行。
AppOutcome run_menu_action(AppSession& session, WindowSessionBinding& binding, const AppAction& row);

// ---- 勾选态与可用性：都从**下层读**（菜单项自己不刷新）----
//
//   这一族只有一处说法，因为"哪一行勾的是什么 / 哪一行此刻能不能用"是与行同源的事实：
//     * the_row_is_checkable —— 会话语义里那几行是有勾选态的（切值 / 开关），其余没有；
//     * the_row_is_checked    —— 勾的是**会话自己那一格**（窗口、面板、脚本、端口读的是同一格）；
//     * the_landing_is_there  —— 落点在不在：算子真的在注册表里 / 内置脚本真的注册了 / 窗口真的
//                               认得那条命令。指向不存在的东西的菜单项必须是**灭的** ——
//                               点下去什么都不发生，就是"死项"。
bool the_row_is_checkable(const AppAction& row);
bool the_row_is_checked(AppSession& session, const AppAction& row);
bool the_landing_is_there(const AppAction& row);

// ---- 执行器的**宿主**这一半：脚本跑在哪一个会话上 ----
//
// 执行器只有一份（src/cli/embedded_python.cpp 的 mmdm::ScriptInterpreter）。窗口里的控制台、
// 窗口探针那条「跑代码」的 op、命令行上的脚本入口都调它 —— 这一层只回答「绑哪一个会话」：
//
//   控制台   : 眼前这个窗口持有的会话 + 窗口（surface = "console"）
//   探针的 op: 同上（surface = "window_probe"）—— 那条 op 走的就是控制台面板本身
//   脚本入口 : 按会话来源参数组开出来的那个会话 + 一个窗口（surface = "script_entry"）
//   控制端口 : 同上（surface = "control_port"）
//
// 「眼前有没有一个**真**窗口」是独立的一格：无头平台的空壳不算（offscreen 没有像素），
// 于是「缺窗口」是一次**具名**拒绝，而不是一个看起来成功的读数。

//   一条会话动作的**调用方**那两格：它在具名拒绝里怎么称呼自己（旧面说 session.<命令>，算子面
//   说算子名），以及那份数据里"这份答案从哪个前端出去"那一格（旧面那一格逐字就是 session）。
//   实现里一个字节都不许自己拼这两样 —— 一个动作在两个面上说两个名字，只有调用方知道它叫谁。
struct SessionCaller {
    std::string label;
    std::string surface;
};

// 会话动作 -> 会话上那一条。**唯一**的映射：命令名与它收哪几个参数都读算子层那一份声明表
// （operators/session_family.h），所以「那一族有什么」与「这里实现了什么」同源。
mmdm::SessionCommandResult run_session_command(AppSession& session, const SessionCaller& caller,
                                               const std::string& command,
                                               const std::vector<std::string>& positional,
                                               const std::vector<std::pair<std::string, std::string>>& named,
                                               bool has_window);

//   一条会话动作在**碰会话之前**就会给出的那些拒绝（空串 = 会跑）：形状 / 缺什么 / 这一刻做不做得了。
//   一处实现、两个问法 —— 算子自己的 poll 与实现本身都问它，所以"拒绝"在算子面上也是 rc=2 且真的
//   什么都没做，而不是跑完才发现判定否。session 可以为空（这个前端没有会话对象）。
std::string session_action_refusal(const AppSession* session, const SessionCaller& caller,
                                   const std::string& command,
                                   const std::vector<std::string>& positional,
                                   const std::vector<std::pair<std::string, std::string>>& named,
                                   bool has_window);

// 会话状态的机器可读形态（**现读**，不是缓存的一份）。脚本、探针与判据读的是这一个函数。
//
// evidence 非空 ⇒ 这是**点名要证据**的那条命令的答案：多出来的是产物那两格。别的答案里一格都不带，
// 所以"常规答案里有没有它"这件事只有一个答案（就是这一格传没传）。
//
// appearance 非空 ⇒ 这是**点名要外观**的那条命令的答案：多出来的是装配那几格（身份 / 帧号 /
// 顶点 / 索引）。digest 非空 ⇒ 这是**点名要摘要**的那条命令的答案：多出来的是作用域与那 64 位
// （与帧有关的两个作用域再带上它是哪一帧的）。三次点名各管各的：点名了一条不会顺手带上另一条。
std::string session_state_json(const AppSession& session, bool has_window,
                               const std::string& surface,
                               const AppEvidence* evidence = nullptr,
                               const AppAppearance* appearance = nullptr,
                               const AppDigest* digest = nullptr);

//   哪几条会话动作**点名要了外观**（它们答的东西就是"要上传的那批字节"或窗口里画的那一份）：
//   端口那条收尾（"窗口跟着会话走"）只对点了名的那条请求推，别的一律不装配。
bool names_the_appearance(const std::string& command);

//   会话那一族那个**宿主**：算子层那个借用接口（mmdm::SessionActions）的实现，也是旧面那条绑定
//   手里那一份。两条面的差别只有"谁在问"那两格 —— 实现、账与那份答案只有一份。
class WindowSessionActions : public mmdm::SessionActions {
public:
    WindowSessionActions(AppSession* session, MainWindow* window, bool real_window, std::string surface);

    // 算子面：算子层借过来调的那一条。
    mmdm::SessionActionAnswer run(const std::string& label, const std::string& action,
                                  const std::vector<std::string>& positional,
                                  const std::vector<std::pair<std::string, std::string>>& named) override;
    std::string refusal(const std::string& label, const std::string& action,
                        const std::vector<std::string>& positional,
                        const std::vector<std::pair<std::string, std::string>>& named) const override;
    //   会话状态那一份现在长什么样（宿主现读、唯一那个序列化点的产物）：**旧面那条绑定**问的就是
    //   它（mmdm.session.state() 与那一封信封的 state 那一格），不是算子答案的数据那一半 ——
    //   后者是"这一次运行产出的那份文档"（见 session_family.cpp 那一处）。
    std::string state_json() const;
    //   眼前有没有一个**真**窗口（离屏那个空壳不算）：它是个事实，不是这次调用的参数 —— 那两条
    //   答"眼前这个窗口"的动作按它具名拒绝（拒绝的句子仍来自那唯一一处实现）。
    bool has_window() const;

    // 旧面那一条入口（mmdm.session.*）：与上面**同一份实现**，只是它说自己是 session.<命令>、
    // 数据里那一格是 session。
    mmdm::SessionCommandResult run_as_session_commands(
        const std::string& command, const std::vector<std::string>& positional,
        const std::vector<std::pair<std::string, std::string>>& named);

    bool has_a_session() const;
    const std::string& surface() const { return surface_; }
    //   会话自己那本账（旧面 log() 那一条读的就是它）。
    std::vector<std::string> session_account() const;
    //   手上那个会话对象（旧面那条绑定的命令记账与日志要用它）。
    AppSession* app_session() const { return session_; }

    //   这一次执行**点名要过外观、而且窗口还没被交过**没有：端口那条收尾问的就是它。读走即清
    //   （下一次执行重新算），所以"这一次"不会读到上一次的答案；而自己就把窗口交掉的那条命令
    //   （抓窗口那一条）是当场付掉的，它不会在这里再被问一次"交不交"。
    bool take_the_naming();

protected:
    //   两条面的公共实现：调用方那两格 + 命令与参数。**唯一**一条会话动作的实现。
    mmdm::SessionCommandResult run_the_action(
        const SessionCaller& caller, const std::string& command,
        const std::vector<std::string>& positional,
        const std::vector<std::pair<std::string, std::string>>& named);

    AppSession* session_ = nullptr;
    MainWindow* window_ = nullptr;
    bool real_window_ = false;
    std::string surface_;
    bool named_the_appearance_ = false;
};

// 把「一个窗口 / 一个没有窗口的会话」绑成脚本看得见的那一个，也绑成算子借得到的那个宿主。
class WindowSessionBinding : public mmdm::SessionBinding {
public:
    WindowSessionBinding(AppSession* session, MainWindow* window, bool real_window,
                         std::string surface);

    bool has_session() const override;
    bool has_window() const override;
    std::string surface() const override;
    std::string state_json() const override;
    std::vector<std::string> session_account() const override;
    mmdm::SessionCommandResult run(const std::string& command,
                                   const std::vector<std::string>& positional,
                                   const std::vector<std::pair<std::string, std::string>>& named) override;
    //   这一次算子调用借的那份上下文：**只有一处**摆它（gui/session_borrow.cpp 那条借条），
    //   控制端口的 invoke 路借的是同一个地方。
    void borrow_interaction_context(const std::string& operator_name,
                                    mmdm::InteractionContext* context) override;

    //   界面层那一层给脚本的能力（问一句 / 要一个路径）：答复从**这一次会话**手上那条答案队列取，
    //   所以脚本问的东西与窗口自己点对话框问的东西是同一份实现、同一个答案来源。
    mmdm::UiAskAnswer ask_choice(const std::string& question,
                                 const std::vector<std::string>& options) override;
    mmdm::UiAskAnswer ask_path(const std::string& kind) override;

    // 这一次执行在会话命令日志里留下的**恰好一行**（否则「每条 op 恰好一行」那条契约有洞）。
    AppOutcome note(const std::string& code, const mmdm::ScriptReport& report);

    bool take_the_naming();

    //   内置脚本自己那一个命名空间。懒启动（菜单上没点过它之前，解释器一次都不起），而且**不是**
    //   控制台那个 REPL：用户在控制台里定义的名字不该漏进一条菜单动作里（看不见的东西）。
    mmdm::ScriptInterpreter& script_interpreter();

private:
    WindowSessionActions actions_;
    SessionBorrow borrow_;
    std::unique_ptr<mmdm::ScriptInterpreter> scripts_;
};

// 眼下有没有一个**真**窗口（offscreen 的空壳不算）：控制台、探针与脚本入口问的是这一个函数。
bool has_a_real_window();

}  // namespace gui
}  // namespace mmdm
