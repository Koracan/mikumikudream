#pragma once

#include "cli/embedded_python.h"
#include "session/app_session.h"
#include "session/session_borrow.h"
//   会话状态那一份的**渲染**住在会话库那一侧（session/session_state_json.h）：给定了那几个 flags
//   就能直接调用，不需要任何视图。这一份头只把它带进来，界面层不自己拼那份文本。
#include "session/session_state_json.h"
#include "operators/registry.h"      // 可见性（Visible / Internal）：内置脚本与算子同一套语义

#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace gui {

class MainWindow;
class WindowSessionAccess;   // 定义在本头文件下面（这里只用它的引用）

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
mmdm::ScriptReport run_builtin_script(const std::string& name, WindowSessionAccess& binding);

//   把**一行菜单项**落到它的落点上（界面层那张表的 landing 那一列），把结论包成一份 AppOutcome
//   （状态栏 / 面板 / 探针读的就是它）。三类落点各走各的路，而"这一下到底是哪一条"只由那一行说：
//
//     * Operator —— 名字与参数递给**算子**那一条入口（借条摆上下文），界面层不直调会话实现；
//     * Script   —— 跑那条内置脚本（它自己串算子）；
//     * Window   —— 窗口自己的事（面板开关 / 帮助 / 退出 / 视角），不碰会话。
//
//   一次点击**恰好留一行账**：落到会话上的那些由那条动作自己的实现记（会话账），什么都没落上去的
//   那一下由这里记（前端记录，说清这一下被拒了）—— 两列都不长说明这一下没留下任何一行。
AppOutcome run_menu_action(AppSession& session, WindowSessionAccess& binding, const AppAction& row);

//   **这一行自己问来的**那个路径（只有菜单那一行有：它按声明里的"来自用户"那一格去问人）。
//   窗口那条逐 op 的路不传它 —— 它把 op 里写的那个路径原样交给会话，问人的那一处仍是会话自己
//   （于是"没有会话时先具名拒绝、不去问人"这条次序一条路都不动）。
struct AskedFile {
    std::string path;                 // 问到的那条路径
    std::string source;               // 路径从哪来（结论里那一格）
    bool from_queue = false;
    std::vector<std::string> notes;   // [DIALOG] 那一行 + 注入的 [INFO]（探针原样打印它们）
};

//   一条算子的一次调用 -> 这一下的结论：跑（借上下文与窗口自己那两件杂务都在
//   WindowSessionAccess::run_the_operator 里）、折（fold_the_answer）、再把**答案带不走**的那几笔
//   接上去（这一下问来的路径、"谁写了编辑数据"、以及会话留着的装载账 / 产物那一句 / 导出过程账）。
//   菜单那一行与窗口那条逐 op 的路读的都是这一份 —— "凑参数 + 跑 + 折"因此只有这一处。
AppOutcome run_the_operator_call(AppSession& session, WindowSessionAccess& binding,
                                 const std::string& name, const mmdm::Params& params,
                                 const std::string& action, const AskedFile* asked = nullptr,
                                 mmdm::CallStatus* status = nullptr);

//   一条算子的**一次调用** -> 窗口这一侧的结论（AppOutcome）。**只有这一处**从答案拼结论：
//   * 跑过了：结论那一句 = 答案自己的 log（折成一行，那一个读法只有一处：one_line_verdict），
//     状态与视图 = 那一跑自己的状态（这一跑真的改过会话，状态是它留下的那一份）；
//   * 没跑（注册表里没有它 / 参数不对 / 上下文规则说这个上下文里不能跑）：什么都没做，这一下
//     记在**前端记录**里（一句具名拒绝 —— 它点名的是这一次调用为什么没跑）。
//
//   菜单那一行（run_the_operator_row）与窗口那条逐 op 的路（MainWindow::run_window_op）读的是同一
//   份：各拼一份就是两份会漂的读法。
AppOutcome fold_the_answer(AppSession& session, const std::string& command, const std::string& action,
                          mmdm::CallStatus status, const mmdm::OperatorResult& result,
                          const std::string& problem);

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
//   探针的 op: 同上（它走的就是控制台面板本身，所以"谁在问"那一格也是 console）
//   脚本入口 : 按会话来源参数组开出来的那个会话 + 一个窗口（surface = "script_entry"）
//   控制端口 : 同上（surface = "control_port"）
//
// 「眼前有没有一个**真**窗口」是独立的一格：无头平台的空壳不算（offscreen 没有像素），
// 于是「缺窗口」是一次**具名**拒绝，而不是一个看起来成功的读数。

//   哪几条动作**点名要了外观**（它们答的东西就是"要上传的那批字节"或窗口里画的那一份）：端口那条
//   收尾（"窗口跟着会话走"）只对点了名的那条请求推，别的一律不装配。
bool names_the_appearance(const std::string& name);

//   **前端自己那份会话访问**：一次算子调用借的上下文、脚本那条路问的两条能力（问一句 / 要一个路径）、
//   前端记录那一行、以及"这一段脚本点了名"那一位，都在这一份上。窗口里的控制台、窗口探针那条 op、
//   脚本出口与控制端口的视图各有一份（各自"谁在问"那一格不同），而**摆上下文**只有一处代码
//   （session/session_borrow.cpp 那条借条）。
//
//   这一份**就是**交互上下文里那一格宿主标记（mmdm::HostMarker）：要真窗口的两条算子从上下文里拿到
//   它，静态向下转换回这一类，再问 `the_window()` —— 那条路不经过名字，所以"这一台有没有窗口"是
//   一个空指针，而不是谁按名字去认。空（这一台没有真窗口）⇒ 那两条按注册表那唯一一句具名拒绝。
class WindowSessionAccess final : public mmdm::SessionAccess, public mmdm::HostMarker {
public:
    WindowSessionAccess(AppSession* session, MainWindow* window, bool real_window, std::string surface);

    std::vector<std::string> session_account() const override;
    void the_script_named(const std::string& operator_name) override;
    //   这一次算子调用借的那份上下文：**只有一处**摆它（session/session_borrow.cpp 那条借条）——
    //   本前端的两条路（控制台 / 脚本出口）与控制端口的视图借的是同一个地方。
    void borrow_interaction_context(const std::string& operator_name,
                                    mmdm::InteractionContext* context) override;
    //   跑一条 invoke 算子：窗口自己的那两件杂务就住在这里（跑之前 / 跑完各一次），而借上下文与跑
    //   那一处 call_operator 走的是那一份默认的实现。窗口里的控制台、探针、脚本出口与菜单那条路都
    //   经这一处 —— 于是那两件杂务**只有一处**。
    mmdm::CallStatus run_the_operator(const std::string& operator_name, const mmdm::Params& params,
                                      mmdm::OperatorResult& out, std::string* problem) override;

    //   界面层那一层给脚本的能力（问一句 / 要一个路径）：答复从**这一次会话**手上那条答案队列取，
    //   所以脚本问的东西与窗口自己点对话框问的东西是同一份实现、同一个答案来源。
    mmdm::UiAskAnswer ask_choice(const std::string& question,
                                 const std::vector<std::string>& options) override;
    mmdm::UiAskAnswer ask_path(const std::string& kind) override;

    //   这一个前端手里的那个窗口。离屏那个空壳**不算**：它一个像素也没画出来，所以那两条要真窗口
    //   的算子按具名拒绝结束（这也是"这一台有没有窗口"的唯一一处判定）。
    MainWindow* the_window() const { return real_window_ ? window_ : nullptr; }
    //   交互上下文里那一格宿主标记的值：空 = 这一台没有（真）窗口。
    mmdm::HostMarker* as_a_host_marker() {
        return real_window_ ? static_cast<mmdm::HostMarker*>(this) : nullptr;
    }
    //   抓窗口那一条动作当场把"这一段脚本点了名"那一位付掉（它在抓之前就把窗口交出去了），所以
    //   那一条读得到这一对：置位由 the_script_named，读走由端口那条收尾。
    void the_naming_is_paid() { named_the_appearance_ = false; }
    bool take_the_naming();

    // 这一次执行在前端记录里留下的**恰好一行**（否则「每条 op 恰好一行」那条契约有洞）。
    AppOutcome note(const std::string& code, const mmdm::ScriptReport& report);

    //   内置脚本自己那一个命名空间。懒启动（菜单上没点过它之前，解释器一次都不起），而且**不是**
    //   控制台那个 REPL：用户在控制台里定义的名字不该漏进一条菜单动作里（看不见的东西）。
    mmdm::ScriptInterpreter& script_interpreter();

private:
    MainWindow* window_ = nullptr;
    bool real_window_ = false;
    AppSession* session_ = nullptr;
    std::string surface_;
    SessionBorrow borrow_;
    bool named_the_appearance_ = false;
    std::unique_ptr<mmdm::ScriptInterpreter> scripts_;
};

// 眼下有没有一个**真**窗口（offscreen 的空壳不算）：控制台、探针与脚本入口问的是这一个函数。
bool has_a_real_window();

//   **界面层交付给会话的那几样**：有没有真窗口、平台名、用法文本、关于框那两行、以及"问人要一个
//   路径"那一半 —— 会话库（src/session/）不链 Qt，这几样它自己问不到（HostFacts 的注释逐格说清
//   每一格是谁的）。窗口那一跑在构造会话时把它交进去（gui/shell.cpp 的 MainWindow 构造）。
HostFacts session_host_facts();

//   「这一条菜单项还没实现」那一句：显示文本与那句人话都走目录（i18n::action_label / action_tip，
//   按稳定名取）—— 探针那边比的就是这一份，两边永远是同一份查表的结果。它是**界面层的话**
//   （文案是界面层的事），所以它住界面层：会话库不链 Qt，取不到目录里那两句。
std::string not_implemented_text(const AppAction& action);

}  // namespace gui
}  // namespace mmdm
