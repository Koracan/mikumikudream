#pragma once

#include "cli/embedded_python.h"
#include "session/app_session.h"
#include "session/session_borrow.h"
//   会话状态那一份的**渲染**住在会话库那一侧（session/session_state_json.h）：给定了那几个 flags
//   就能直接调用，不需要任何视图。这一份头只把它带进来，界面层不自己拼那份文本。
#include "session/session_state_json.h"
#include "operators/registry.h"      // 可见性（Visible / Internal）：内置脚本与算子同一套语义
#include "operators/session_actions.h"
//   会话动作里**只碰会话**的那半（唯一一份实现，两台宿主共用同一个 class）：界面层这一半是它上面的
//   装饰 —— 这一层自己那两条算子（窗口读数 / 截图）由这里做，其余全部转交给它。
#include "session/session_action_host.h"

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

//   哪几条动作**点名要了外观**（它们答的东西就是"要上传的那批字节"或窗口里画的那一份）：端口那条
//   收尾（"窗口跟着会话走"）只对点了名的那条请求推，别的一律不装配。
bool names_the_appearance(const std::string& name);

//   会驱动会话的那些动作的**宿主**：算子层那个借用接口（mmdm::SessionActions）在**界面层这一侧**
//   的那一份实现。它不做那些行本身 —— 那是它上面那一条缝的**装饰**：
//
//     * 这一层自己那两条算子（读眼前那个窗口 / 把它写成 PNG）由这里做：只有这一层手里有那个窗口与
//       活控件，而"眼前有没有一个**真**窗口"也只有这里说得出来。它们不在会话那张声明表里 ——
//       名字与声明住这一层那份算子清单（gui/interface_layer_operators.cpp）；
//     * 其余每一行（装载 / 擦洗 / 编辑 / 撤销 / 导出 / 那几条读数…）**原样转交**给会话那一侧那一份
//       实现（SessionActionHost，住会话库）—— 没有界面层的宿主用的也是那同一个 class，于是"两处
//       宿主各写一份"在结构上不成立，四类前端读到的永远是同一份实现。
//
//   哪几条是这一层自己的**在这里按名字认**（answers_the_window，读的就是那两个名字符号），不再问
//   声明表里某一列 —— 那两条根本不指着会话。
class WindowSessionActions : public mmdm::SessionActions {
public:
    WindowSessionActions(AppSession* session, MainWindow* window, bool real_window, std::string surface);

    mmdm::SessionActionAnswer run(const std::string& label, const std::string& action,
                                  const std::vector<std::string>& positional,
                                  const std::vector<std::pair<std::string, std::string>>& named) override;
    std::string refusal(const std::string& label, const std::string& action,
                        const std::vector<std::string>& positional,
                        const std::vector<std::pair<std::string, std::string>>& named) const override;
    //   眼前有没有一个**真**窗口（离屏那个空壳不算）：它是个事实，不是这次调用的参数 —— 那两条
    //   答"眼前这个窗口"的算子按它具名拒绝（拒绝的句子仍来自那唯一一处实现）。
    bool has_window() const;

    bool has_a_session() const;
    const std::string& surface() const { return surface_; }
    //   会话自己那本账（只追加）。
    std::vector<std::string> session_account() const;
    //   手上那个会话对象（前端记录那一笔要用它）。
    AppSession* app_session() const { return session_; }

    //   这一段脚本跑了这条名字：它若属于"点名要外观"那几条，这一次执行就算点了名（判定只有
    //   一处：names_the_appearance）。**只置位、不读走**（读走的是端口那一条收尾），所以一段脚本里
    //   任何一条这样的调用点了名，这一次执行都算点了名。
    void the_script_named(const std::string& name);

    //   这一次执行**点名要过外观、而且窗口还没被交过**没有：端口那条收尾问的就是它。读走即清
    //   （下一次执行重新算），所以"这一次"不会读到上一次的答案；而自己就把窗口交掉的那条动作
    //   （抓窗口那一条）是当场付掉的，它不会在这里再被问一次"交不交"。
    bool take_the_naming();

protected:
    //   这一层自己那两条：调用方那两格 + 名字与参数。跑之前照样问一次这一层自己那份形状判定
    //   （抓窗口要一个路径），而"有没有真窗口"在调用点就问过了。
    mmdm::SessionActionAnswer run_the_windows_own_action(
        const SessionCaller& caller, const std::string& name,
        const std::vector<std::string>& positional,
        const std::vector<std::pair<std::string, std::string>>& named);

    AppSession* session_ = nullptr;
    MainWindow* window_ = nullptr;
    bool real_window_ = false;
    std::string surface_;
    //   会话那一侧那一份实现（**同一个 class**：没有界面层的宿主用的就是它）。只碰会话的那些行
    //   全部转交给它，包括"这一次到底拒没拒"那一次判定。
    SessionActionHost session_side_;
    bool named_the_appearance_ = false;
};

// 把「一个窗口 / 一个没有窗口的会话」交成**这个前端自己**那条路够得到的那一份：窗口里的控制台、
// 内置脚本与探针那条 op 都用它（它们各自"谁在问"那一格不同，所以各有一份）。控制端口**不走这一份**
// —— 那条路借的会话访问**由宿主**给出（control/host_session_access.h），它借的同样是会话自己那条
// 借条；这一个类只负责把**它自己那一份会话动作宿主**（下面 session_actions()）交进会话。
class WindowSessionAccess : public mmdm::SessionAccess {
public:
    WindowSessionAccess(AppSession* session, MainWindow* window, bool real_window, std::string surface);

    std::vector<std::string> session_account() const override;
    void the_script_named(const std::string& operator_name) override;
    //   这一次算子调用借的那份上下文：**只有一处**摆它（session/session_borrow.cpp 那条借条），
    //   本前端的两条路（控制台 / 脚本出口）与宿主那一份会话访问借的是同一个地方。
    void borrow_interaction_context(const std::string& operator_name,
                                    mmdm::InteractionContext* context) override;

    //   界面层那一层给脚本的能力（问一句 / 要一个路径）：答复从**这一次会话**手上那条答案队列取，
    //   所以脚本问的东西与窗口自己点对话框问的东西是同一份实现、同一个答案来源。
    mmdm::UiAskAnswer ask_choice(const std::string& question,
                                 const std::vector<std::string>& options) override;
    mmdm::UiAskAnswer ask_path(const std::string& kind) override;

    //   这一次前端借的**会话动作那一份实现**（界面层那一半的装饰，带着眼前这个窗口）：宿主把它
    //   交进会话（会话自己那条借条从此指向它），脚本那条路与 invoke 那条路于是看到同一份动作 ——
    //   "这一段脚本点了名"那一位也在这一份上（抓窗口那条动作当场把它付掉，端口那条收尾读的是它）。
    mmdm::SessionActions& session_actions() { return actions_; }

    // 这一次执行在前端记录里留下的**恰好一行**（否则「每条 op 恰好一行」那条契约有洞）。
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
