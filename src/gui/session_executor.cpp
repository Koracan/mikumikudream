#include "gui/session_executor.h"

#include "gui/file_dialogs.h"   // ask_a_question / ask_file：这一层问人的那两条路只有这一处实现
#include "gui/i18n.h"           // not_implemented_text 里那两句显示文本（目录里那一份）
#include "gui/interface_layer_operators.h"   // 这一层自己那两条算子的名字（唯一一处）
#include "gui/screenshot.h"
#include "gui/shell.h"
#include "gui/usage_text.h"     // usage_text()：用法文本的唯一来源（宿主交给会话的那一格）

#include <QtCore/QCoreApplication>
#include <QtCore/QEventLoop>
#include <QtCore/QString>
#include <QtCore/qglobal.h>     // QT_VERSION_STR（"关于"框那两行里的编译期版本）
#include <QtGui/QGuiApplication>
#include <QtWidgets/QMainWindow>
#include <QtWidgets/QWidget>

#include <cstdio>
#include <cstdlib>
#include <memory>
#include <string>
#include <vector>

#include "io/json_writer.h"
#include "session/session_state.h"     // 会话状态那一份**唯一**的有类型的来源（窗口只负责填空）

namespace mmdm {
namespace gui {
namespace {

//   [FAIL] 那个标记只加一次：一条结论里出现两个标记会读成两条结论（对话框那一层与这里各剥一次，
//   两处读的是同一件事：这一个函数就是那**一处**）。
std::string without_the_fail_mark(const std::string& text)
{
    const std::string mark = "[FAIL] ";
    return text.compare(0, mark.size(), mark) == 0 ? text.substr(mark.size()) : text;
}

//   「抓窗口要一个路径」那一句：它有两个读者（这一条动作自己的前置判定，与它真正跑起来的那一支），
//   所以写一次 —— 两处各写一份就是会漂的第二句措辞。
std::string the_screenshot_needs_a_path(const std::string& label)
{
    return label + " needs path: a .png file to write the window into (an empty path writes nothing);"
                   " nothing was done";
}

//   一条**具名**参数的值（没有就是空串）：这两条算子的参数表就是它们声明里那一张，框架已经按它收过
//   值，所以这里按名字读，不再自己解析一遍（位置参数不进算子面）。
std::string named_value(const std::vector<std::pair<std::string, std::string>>& named,
                        const std::string& name)
{
    for (const auto& pair : named) {
        if (pair.first == name) return pair.second;
    }
    return {};
}

//   「把眼前这个窗口写成 PNG」那条动作。抓取只有一份实现（gui/screenshot.cpp 的
//   capture_screenshot）；这里只把请求拼出来，再把那几个读数变成响应的字段 —— 与 window 那条
//   一样，逐次读数搭在返回的 JSON 上（脚本与端口读的就是这一个）。名字由调用方给。
mmdm::SessionActionAnswer capture_the_window(QWidget& window, const std::string& path,
                                              const SessionCaller& caller)
{
    if (path.empty()) return refused(the_screenshot_needs_a_path(caller.label));
    mmdm::gui::ScreenshotRequest request;
    request.path = QString::fromStdString(path);
    request.label = QString::fromStdString(caller.label);
    //   整个窗口、它自己那一对几何：这条动作没有尺寸参数 ⇒ 不缩放、也不封顶。
    request.width = window.width();
    request.height = window.height();
    const mmdm::gui::ScreenshotOutcome shot = mmdm::gui::capture_screenshot(window, request);
    if (!shot.ok) {
        //   capture_screenshot 那一行**已经是**一份点名（哪一处 / 哪条路径 / 什么原因）：这一族
        //   读的是同一份诊断，只是不带入口那个 [FAIL] 标记，并接上"什么都没做"（半成品已丢掉）。
        std::string why = shot.failure.toStdString();
        const std::string marker = "[FAIL] ";
        if (why.compare(0, marker.size(), marker) == 0) why.erase(0, marker.size());
        return refused(why + "; nothing was done");
    }
    const long long bytes = static_cast<long long>(shot.bytes);
    const std::string size = std::to_string(shot.width) + "x" + std::to_string(shot.height);
    const std::string grab = std::to_string(shot.grab_width) + "x" + std::to_string(shot.grab_height);
    mmdm::SessionActionAnswer result;
    //   path **原样**回显（相对路径就是相对路径）—— 与这一族里另外几条写文件的动作同一种形状。
    //   屏幕的像素比（缩放的显示）上 grab() 交出来的比窗口自己的那一对大，这里**说出来**：
    //   不然调用方分不清"这就是窗口自己那么大"与"抓到的像素被缩到了这么大"。
    result.text = caller.label + ": the whole window in front of this session is written to " + path +
                  " (" + std::to_string(bytes) + " bytes, sha256 " + shot.sha256.toStdString() + ", " + size +
                  (shot.normalized
                       ? "; the pixels grab() handed over are " + grab +
                             " and were resampled to this window's own size (normalized=true)"
                       : "; the pixels grab() handed over are already this window's own size"
                         " (normalized=false)") +
                  ")";
    result.state_json = std::string("{\"surface\":") + json::quote(caller.surface) +
                        ",\"has_window\":true,\"path\":" + json::quote(path) +
                        ",\"bytes\":" + json::integer(bytes) +
                        ",\"sha256\":" + json::quote(shot.sha256.toStdString()) +
                        // 产品（PNG）自己的那一对 = 这一次抓取请求的那一对。
                        ",\"width\":" + json::integer(shot.width) +
                        ",\"height\":" + json::integer(shot.height) +
                        // 取图那一刻窗口的几何（= 请求的那一对）。
                        ",\"window_width\":" + json::integer(request.width) +
                        ",\"window_height\":" + json::integer(request.height) +
                        // grab() 交出来的**原生**像素，与"它有没有被归一化"这一格。
                        ",\"grab_width\":" + json::integer(shot.grab_width) +
                        ",\"grab_height\":" + json::integer(shot.grab_height) +
                        ",\"normalized\":" + (shot.normalized ? "true" : "false") + "}";
    return result;
}

}  // namespace

//   内置脚本那一族里"保存工程"那一个的**名字**（唯一一处写着它的地方）：注册、菜单那一行
//   （landing=Script 那一行的落点名）与退出流程的保存支读的都是它。于是改一次名只改这一处，
//   改一次行为本来就只有一处（那条脚本自己）。
const char *const kSaveProjectScriptName = "save_project";

bool has_a_real_window()
{
    //   offscreen 是一个**空壳**：它把控件排好版，但一个像素也没画出来，也没有 RHI。
    //   「眼前有没有一个窗口」这件事必须说真话，否则「缺窗口」那条拒绝在无头下会被绕过。
    return QGuiApplication::platformName() != QString::fromUtf8("offscreen");
}

namespace {

//   "关于"框里那两行界面层的读数：Qt 的编译期 / 运行期版本与平台名。它们从前长在
//   AppSession::about_text() 里（会话实现搬走那一次交出来的三处 Qt 用法之一）：会话库不链 Qt，
//   所以它们住界面层，由主交给会话（HostFacts::about_environment_lines），那一段文本的布局不动。
std::string about_environment_lines()
{
    return std::string("  Qt: build ") + QT_VERSION_STR + " / runtime " + qVersion() +
           " (dynamically linked: an end user can replace the Qt libraries)\n  platform: " +
           QGuiApplication::platformName().toStdString() + "\n";
}

}  // namespace

//   **界面层交付给会话的那几样**（逐格的理由见 session/app_session.h 的 HostFacts 那个注释）：
//   ① 用法文本：gui/usage_text.cpp 那一份（与 mmdm_gui --help 逐字相同）。
//   ② 关于框那两行：Qt 的编译期 / 运行期版本与平台名（上面那个函数）。
//   ③ 问人要一个路径：gui/file_dialogs.cpp 的 ask_file（队列优先、真对话框次之、无头平台拒绝）。
//
//   这里**没有**"眼前有没有一个真窗口"，也没有平台名：会话里没有"窗口"这个概念 —— 那一格属于宿主。
//   这个前端眼下有没有一个真的、画得出来的窗口仍然是**这一层**的事实（has_a_real_window() 与
//   rhi_can_arrive() 那两处读数），而它的用处只剩两处：窗口那两条算子按它具名拒绝
//   （WindowSessionActions::has_window），以及**窗口启动时**按它把这一会话显式切到实时预览
//   （gui/shell.cpp 的 MainWindow 构造）。
HostFacts session_host_facts()
{
    HostFacts facts;
    facts.usage_text = []() { return usage_text(); };
    facts.about_environment_lines = []() { return about_environment_lines(); };
    facts.ask_a_path = &ask_file;
    return facts;
}

//   「这一条菜单项还没实现」那一句（显示文本 + 人话都走目录）：会话实现搬走那一次交出来的
//   QString 那一处用法 —— 界面层的话住界面层。
std::string not_implemented_text(const AppAction &action)
{
    std::string number = std::to_string(action.ticket);
    if (number.size() < 2) number = "0" + number;
    const QString label = i18n::action_label(action.name);
    const QString what = i18n::action_tip(action.name);
    return label.toStdString() + ": this is not implemented yet (ticket " + number + ") - " + what.toStdString();
}

//   哪几条会话动作点名要了外观：它们答的东西就是要上传的那一批字节（装配与它的身份），所以
//   它们要的是那一处收尾。别的动作答的是会话状态 / 姿态 / 证据，与"窗口里画的那一份"无关。
//   抓窗口那条动作也在这一组里（它要的就是那一批字节），但它**自己**手里就是那个窗口：它那一次
//   交给窗口的时机与别处不同（见下面那条动作自己的分支），所以它不走端口那条收尾。
bool names_the_appearance(const std::string& name)
{
    return name == "appearance" || name == kTheWindowReadingOperatorName ||
           name == kTheScreenshotOperatorName;
}

//   「这条名字是这一层自己的算子吗」：读的是这一层那份清单里的名字（gui/interface_layer_operators.cpp
//   用同一份符号声明它们），而不是会话声明表里那一列 —— 那两条算子从此**只有**这一层认得。
bool answers_the_window(const std::string& name)
{
    return name == kTheWindowReadingOperatorName || name == kTheScreenshotOperatorName;
}

//   界面层这两条自己那一份"碰窗口之前"的判定（空串 = 会跑）：只有一条 —— 抓窗口要一个路径。
//   「这一台有没有真窗口」不在这里：它是一个**事实**，由调用点问一次（has_window），答否就是那唯一
//   一处写下的"缺窗口"那一句。
std::string the_windows_own_refusal(const SessionCaller& caller, const std::string& name,
                                    const std::vector<std::pair<std::string, std::string>>& named)
{
    if (name != kTheScreenshotOperatorName) return {};
    if (named_value(named, "path").empty()) return the_screenshot_needs_a_path(caller.label);
    return {};
}

// ---- 内置脚本那一族 + 一行菜单项落到落点上 ----

namespace {

//   界面层这一族按名字注册：第一条实例是"保存工程"（它被菜单项与退出流程的保存分支共用 ——
//   "改名或改行为只改一处"那条要求靠的就是这一张表）。
//
//   脚本只**串算子、选路与提问**：它调的每一样东西都还是算子，"问一句"的答案由既有的那个入口喂
//   （注入队列 / 真对话框），所以驱动它的方式与驱动任何一条探针 op 的方式同形。
const std::vector<BuiltinScriptDecl>& script_table() {
    static const std::vector<BuiltinScriptDecl> table = {
        {kSaveProjectScriptName, OperatorVisibility::Visible,
         "save the session into its project file, asking for a path only when it has none yet",
         "import mmdm\n"
         "import mmdm_gui\n"
         "\n"
         "# one action, several steps: ask the session where it already writes; only when it has no\n"
         "# landing place AND there is something to save does this step ask the interface layer for a\n"
         "# path (the interface layer's own capability: the window's dialogs and this script take their\n"
         "# answers out of the SAME queue, so what drives one drives the other).\n"
         "_cell = mmdm.invoke_operator('state')['data']\n"
         "_path = _cell['project_path']\n"
         "if _cell['has_session'] and not _path:\n"
         "    _path = mmdm_gui.ask_path('save-project')\n"
         "_answer = mmdm.invoke_operator('save_project', path=_path)\n"
         "# the operator's own conclusion is what this row reports: a script relays, it does not\n"
         "# write a second sentence for the same step.\n"
         "print(_answer['log'][0])\n"},
    };
    return table;
}

//   这一行要一个路径：答案由**唯一**那个入口给（注入队列 / 真对话框），拒绝也由它点名。
struct AskedPath {
    bool answered = false;
    std::string path;
    std::string refusal;              // answered=false 时的具名拒绝
    std::vector<std::string> notes;   // [DIALOG] 那一行 + 注入的 [INFO]（探针原样打印）
    std::string source;               // 路径从哪来（结论里那一格）
    bool from_queue = false;
};

AskedPath ask_for_a_path(AppSession& session, FileDialogKind kind) {
    const FileDialogResult answer = session.ask_the_user_for_a_path(kind);
    AskedPath out;
    //   [DIALOG] 那一行 + 注入队列那条 [INFO]：两者都由对话框那一层给（探针原样打印它们）。
    if (!answer.report.empty()) out.notes.push_back(answer.report);
    for (const std::string& note : answer.notes) out.notes.push_back(note);
    out.source = answer.source;
    out.from_queue = answer.from_queue;
    if (answer.answered) {
        out.answered = true;
        out.path = answer.path;
        return out;
    }
    out.refusal = without_the_fail_mark(answer.error);
    return out;
}

//   菜单那一行的参数：按声明里的顺序逐格取（值从哪来由那一行说：字面值 / 用户给的路径 / 会话此刻
//   那一帧）。缺一个值就是一次具名拒绝 —— 不许拿一个默认值顶过去。
struct CollectedParams {
    bool ok = false;
    std::string refusal;
    mmdm::Params values;
    std::vector<std::string> notes;
    std::string source;
    bool from_queue = false;
};

CollectedParams params_of_the_row(AppSession& session, const AppAction& row) {
    CollectedParams out;
    for (const AppActionArg& arg : row.args) {
        std::string value;
        if (arg.from == AppArgFrom::Literal) {
            value = arg.value;
        } else if (arg.from == AppArgFrom::Frame) {
            //   会话此刻站着的那一帧：现读（不缓存），"没有会话"由那条算子自己具名拒绝。
            value = std::to_string(session.state().frame);
        } else {
            FileDialogKind kind = FileDialogKind::OpenModel;
            if (std::string(row.command) == "open_motion") kind = FileDialogKind::OpenMotion;
            if (std::string(row.command) == "open_project") kind = FileDialogKind::OpenProject;
            if (std::string(row.command) == "export_baked_vmd") kind = FileDialogKind::ExportBakedVmd;
            const AskedPath asked = ask_for_a_path(session, kind);
            out.notes = asked.notes;
            out.source = asked.source;
            out.from_queue = asked.from_queue;
            if (!asked.answered) {
                out.refusal = asked.refusal;
                return out;   // 没拿到路径：什么都没做（这一下由外层记进前端记录）
            }
            value = asked.path;
        }
        out.values[arg.name] = value;
    }
    out.ok = true;
    return out;
}

//   一次点击**恰好留一行账**：落到会话上的那些由那条动作自己的实现记（finish() 里那一处判定），
//   什么都没落上去的那一下由这一处记（前端记录，说清这一下被拒了 / 什么都没做成）—— 两列都一动
//   没动，说明这一下没留下任何一行，而那与"每一条命令恰好一行"是同一件事。
bool the_click_left_no_line(const AppSession& session, std::size_t account_before,
                            std::size_t record_before) {
    return session.session_account().size() == account_before &&
           session.front_end_record().size() == record_before;
}

//   没有落到会话上的那一下：一条具名拒绝，落在**前端记录**里（这一格是"这个前端做了什么"）。
AppOutcome refuse_the_click(AppSession& session, const AppAction& row, const std::string& reason) {
    AppOutcome outcome = session.refuse(row.command, row.name, reason);
    return outcome;
}

//   一条落在**算子**上的菜单项。
AppOutcome run_the_operator_row(AppSession& session, WindowSessionAccess& binding,
                                const AppAction& row) {
    const std::size_t account_before = session.session_account().size();
    const std::size_t record_before = session.front_end_record().size();
    const CollectedParams args = params_of_the_row(session, row);
    if (!args.ok) {
        AppOutcome outcome = refuse_the_click(session, row, args.refusal);
        outcome.notes = args.notes;
        outcome.file_source = args.source;
        outcome.file_from_queue = args.from_queue;
        return outcome;
    }
    //   借这一次调用的交互上下文：**只有一处**摆它（那条借条），控制端口与窗口控制台借的是同一处。
    mmdm::InteractionContext borrowed;
    binding.borrow_interaction_context(row.command, &borrowed);
    //   写回缝的世代号（见 AppWriteBack）：这一下点击到底有没有穿过缝，只有比它才知道。
    const std::size_t write_back_before = session.last_write_back().generation;
    mmdm::OperatorResult result;
    std::string problem;
    const mmdm::CallStatus status =
        mmdm::call_operator(row.command, args.values, result, mmdm::Way::Invoke,
                            &borrowed, &problem);
    if (status != mmdm::CallStatus::Ran) {
        //   这条算子没跑（注册表里没有它 / 参数不对 / 上下文规则说这个上下文里不能跑）：
        //   什么都没做，这一下记在前端记录里。
        AppOutcome outcome = refuse_the_click(session, row, problem.empty()
                                                              ? one_line_verdict(result.log)
                                                              : problem);
        outcome.notes = args.notes;
        return outcome;
    }
    AppOutcome outcome;
    outcome.command = row.command;
    outcome.action = row.name;
    outcome.ok = result.ok;
    outcome.status = result.ok ? "ok" : "refused";
    outcome.message = one_line_verdict(result.log);
    outcome.notes = args.notes;
    outcome.file_path = args.values.count("path") != 0 ? args.values.at("path") : std::string();
    outcome.file_source = args.source;
    outcome.file_from_queue = args.from_queue;
    if (!result.ok && one_line_verdict(result.log).empty()) {
        outcome.message = row.command + std::string(": the operator ran and judged it no; nothing was done");
    }
    //   写回缝那一笔：算子面拼出来的结论只有答案的文本与数据（它**看不见**缝），而窗口那条逐 op
    //   的证据行（[GIZMO] 那几格）问的正是"谁写了编辑数据"。世代号一动 = 这一次调用真的穿过了缝，
    //   于是那几格照着会话上那一笔填；没动 = 这一下没写编辑数据（"没写"与"写了但读数掉了"分得开）。
    const AppWriteBack& write_back = session.last_write_back();
    if (write_back.generation != write_back_before) {
        outcome.edit_attempted = write_back.attempted;
        outcome.edit_wrote = write_back.wrote;
        outcome.edit_bypassed = write_back.bypassed;
        outcome.edit_operator = write_back.operator_name;
        outcome.edit_has_translation = write_back.has_translation;
        outcome.edit_has_rotation = write_back.has_rotation;
    }
    //   落了账吗：这条动作自己的实现记过了（会话账或前端记录），所以这里一行都不再添。
    outcome.state = session.state();
    outcome.views = session.views();
    if (the_click_left_no_line(session, account_before, record_before)) {
        //   到不了：跑过的会话动作都经过 finish()。真到了也只是账上少一行 —— 如实报出来而不是
        //   静默补一行（补一行就是拿一个看起来对的数量顶掉一个缺陷）。
        std::fprintf(stderr,
                     "[FAIL] the menu row %s ran the operator %s and not one accounting line was written\n",
                     row.name, row.command);
        std::fflush(stderr);
    }
    return outcome;
}

//   一份脚本报告 -> 这一下的结论那三格：拒绝句在 refusal、起不来在那句 problem、跑了就报它印出来的
//   那一句（一行一条结论：多行压成一行）。**唯一**一处这个读法 —— 菜单那一行（Script 落点）与退出
//   流程的保存支读的是同一处（同一条脚本、同一份读法）。
void fill_the_verdict_of_a_script(AppOutcome *outcome, const mmdm::ScriptReport &report) {
    outcome->ok = report.ran && !report.refused && report.exit_code == mmdm::exit_code_judged(true);
    outcome->status = outcome->ok ? "ok" : "refused";
    outcome->message = !report.refusal.empty() ? report.refusal
                                               : (report.problem.empty() ? fold_line(report.text)
                                                                         : report.problem);
}

//   一条落在**内置脚本**上的菜单项。
AppOutcome run_the_script_row(AppSession& session, WindowSessionAccess& binding,
                              const AppAction& row) {
    const std::size_t account_before = session.session_account().size();
    const std::size_t record_before = session.front_end_record().size();
    const mmdm::ScriptReport report = run_builtin_script(row.command, binding);
    AppOutcome outcome;
    outcome.command = row.command;
    outcome.action = row.name;
    fill_the_verdict_of_a_script(&outcome, report);
    outcome.state = session.state();
    outcome.views = session.views();
    if (the_click_left_no_line(session, account_before, record_before)) {
        //   这一下什么都没落到会话上（被拒 / 解释器起不来）：这一下是**前端**走的一步，
        //   记在前端记录里。落到会话上的那几行由脚本自己串的那几步各记各的。
        return refuse_the_click(session, row, outcome.message);
    }
    return outcome;
}

//   ---- 退出那条流程（菜单那一项与关窗那一处共用这一条）----
//
//   三分支住**界面层**：问一句走的是界面层问人的那**一条**能力（答复与窗口自己点的那些对话框来自
//   同一条 $MMDM_FILE_DIALOG_ANSWERS 队列），而"保存"那一支**落到那条内置脚本上**（那条脚本
//   自己串算子：先问会话有没有落点、没有才向界面层要一个路径）。两件事因此同时成立：**问的住在
//   界面层，保存的落在脚本上** —— 界面层只组合、选路与提问，业务还在算子那一侧。
//
//   没有未保存的改动时**一次都不问**；问的那一次三支各走到该走的地方：
//     * save    —— 跑那条脚本；**跑成了才关窗**（保存没成 ⇒ 窗口留下：一份没保存的改动不许被关掉）；
//     * discard —— 不存，关窗；
//     * cancel  —— 什么都不做，窗口留下。
//
//   "有没有未保存的改动"这一格不是这里算的：它是会话自己的一格（AppSession::state().dirty），
//   流程只是它的读者（与状态文档、状态栏、脚本读到的是同一格）。

//   判据的**反证开关**（测试注入，不是产品行为）：一条判据要能红，就得有一条"故意弄坏"的路径。
//     * $MMDM_QUIT_PROMPT=off             —— 摘掉"问一次"那一下（有改动也直接关：那是"少了一步"的形状）；
//     * $MMDM_QUIT_SAVE_ENTRANCE=operator —— 保存那一支**绕开**那条内置脚本、界面层直接调会话保存
//       （"两个入口各调一条"就是这个形状：判据读的 landed 那一格会点到它）。
const char *const kQuitPromptEnv = "MMDM_QUIT_PROMPT";
const char *const kQuitSaveEntranceEnv = "MMDM_QUIT_SAVE_ENTRANCE";
const char *const kQuitSaveEntranceOperator = "operator";

std::string injected_quit_switch(const char *name) {
    const char *value = std::getenv(name);
    if (value == nullptr || *value == '\0') return std::string();
    static std::vector<std::string> warned;
    bool seen = false;
    for (const std::string &line : warned) {
        if (line == name) seen = true;
    }
    if (!seen) {
        warned.push_back(name);
        std::fprintf(stderr,
                     "[WARN] $%s=%s is injected: this is a TEST INJECTION (the counter-proof of the quit flow),"
                     " not a normal path - it deliberately breaks 'there are unsaved changes => ask once' or"
                     " 'the save branch runs that one built-in script'.\n",
                     name, value);
        std::fflush(stderr);
    }
    return std::string(value);
}

//   那三个答案：它们同时是**驱动方与这条流程之间的机读值**（注入队列里喂的就是这三个词），所以它们是
//   稳定的英文小写词，不是显示文本（显示文本随语言走，而这三个词要能被逐字喂进来）。
const std::vector<std::string> &quit_answers() {
    static const std::vector<std::string> answers = {"save", "discard", "cancel"};
    return answers;
}

//   问的那一句是接口文本（它出现在报告行与拒绝句里，与对话框那一层的 what 同一类）。
const char *const kQuitQuestion = "Save before quitting?";

//   这一次退出的**读数**：唯一一份 —— [QUIT] 那一行是它印出来的，结论那句人话也是它给的。
struct QuitStep {
    bool dirty = false;   // 流程看到的那一格（会话自己现读）
    bool asked = false;   // 真的问了**一次**吗
    std::string branch;   // clean / 三个答案之一 / "-"（该问而没问：注入把它摘掉了）
    std::string landed;   // 保存落在哪：script:<名字> / operator:<名字> / "-"
    bool closes = false;  // 这一下把窗口关掉吗

    std::string report_line() const {
        return std::string("[QUIT] quit dirty=") + (dirty ? "1" : "0") + " asked=" + (asked ? "1" : "0") +
               " branch=" + (branch.empty() ? std::string("-") : branch) + " landed=" +
               (landed.empty() ? std::string("-") : landed) + " closes=" + (closes ? "1" : "0");
    }
    std::string sentence() const {
        if (branch == "cancel") {
            return "the person chose 'cancel': the window stays open and not one byte of the session was touched";
        }
        if (branch == "discard") {
            return "the person chose 'discard': the unsaved changes were left behind on purpose and the window closed";
        }
        if (branch == "-") {
            return "there are unsaved changes and they were NOT asked about ($MMDM_QUIT_PROMPT=off is injected, a"
                   " TEST INJECTION): the window closed anyway";
        }
        return "there is nothing unsaved in this session (dirty=0), so the window closed without asking";
    }
};

//   一次退出：问一句（界面层的能力）→ 三支里的一支 → 关窗或留下。返回值就是这一行的结论。
AppOutcome quit_the_window(AppSession &session, WindowSessionAccess &binding, const AppAction &row) {
    const AppState state = session.state();
    QuitStep step;
    step.dirty = state.dirty;
    std::vector<std::string> notes;
    if (step.dirty && injected_quit_switch(kQuitPromptEnv) == "off") {
        step.branch = "-";
    } else if (step.dirty) {
        //   问一句：答复从**这一次会话**手上那条队列取（与窗口自己点对话框、与脚本 ask_choice 是同一条）。
        //   没人能答 / 答复不在那一列里都是**具名拒绝**：这一次退出什么都没做，窗口留下（绝不猜成
        //   "不保存"、也绝不静默当成用户取消了）。
        const ChoiceAnswer answer = ask_a_question(kQuitQuestion, quit_answers(), &session.dialogs());
        notes = answer.report;
        if (!answer.answered) {
            step.branch = "-";
            AppOutcome outcome = session.refuse("quit", row.name, without_the_fail_mark(answer.error));
            outcome.notes = notes;
            outcome.notes.push_back(step.report_line());
            return outcome;
        }
        step.asked = true;
        step.branch = answer.option;
    } else {
        step.branch = "clean";
    }

    if (step.branch == "save") {
        //   保存那一支：**落到那条内置脚本上** —— 与菜单里"保存工程"是同一个落点（同一个名字、同一个
        //   注册项、同一处读法），所以改名或改行为只改一处。
        const std::size_t account_before = session.session_account().size();
        const std::size_t record_before = session.front_end_record().size();
        AppOutcome outcome;
        outcome.command = "quit";
        outcome.action = row.name;
        if (injected_quit_switch(kQuitSaveEntranceEnv) == kQuitSaveEntranceOperator) {
            //   反证开关：绕开那条脚本、界面层直接调会话保存（"两个入口各调一条"的坏形）。
            step.landed = "operator:" + std::string(kSaveProjectScriptName);
            const AppOutcome direct = session.save_project(state.project_path, row.name);
            outcome.ok = direct.ok;
            outcome.status = direct.status;
            outcome.message = direct.message;
        } else {
            step.landed = "script:" + std::string(kSaveProjectScriptName);
            const mmdm::ScriptReport report = run_builtin_script(kSaveProjectScriptName, binding);
            fill_the_verdict_of_a_script(&outcome, report);
        }
        //   保存没成 ⇒ 窗口**留下**（那一支自己的 ok 就是那个判定）：一份没保存的改动不许被关掉。
        step.closes = outcome.ok;
        if (the_click_left_no_line(session, account_before, record_before)) {
            //   这一下什么都没落到会话上（那条脚本在碰会话之前就被拒了 / 解释器起不来）：这一下是
            //   **前端**走的一步 —— 与 Script 落点那一行同一条规则：一次点击恰好留一行账。
            outcome = refuse_the_click(session, row, outcome.message);
        }
        outcome.window_closes = step.closes;
        outcome.state = session.state();
        outcome.views = session.views();
        outcome.notes = notes;
        outcome.notes.push_back(step.report_line());
        return outcome;
    }

    step.closes = step.branch != "cancel";
    AppOutcome outcome = session.quit(step.closes, step.sentence(), row.name);
    outcome.notes = notes;
    outcome.notes.push_back(step.report_line());
    return outcome;
}

//   窗口自己那几条命令（面板开关 / 帮助 / 退出 / 视角）：**一张表**说"有哪些、各怎么做"，
//   而"这一行现在能不能用"与"这一行怎么执行"问的是同一张表 —— 没有第二处名单。
//
//   它们是**窗口自己的事**：不碰会话、不经过算子（判掉"能不能用"的是落点在不在）。
//   签名的第二格是那个**绑定**：只有"退出"那一行看它（保存那一支要落到一条内置脚本上，
//   而跑一条脚本要一个绑定）。别的几行不碰会话以外的东西，也不看它。
struct WindowOwnCommand {
    const char* name;
    AppOutcome (*run)(AppSession& session, WindowSessionAccess& binding, const AppAction& row);
};

AppOutcome do_toggle_viewport(AppSession& session, WindowSessionAccess&, const AppAction& row) { return session.toggle_view("viewport", row.name); }
AppOutcome do_toggle_timeline(AppSession& session, WindowSessionAccess&, const AppAction& row) { return session.toggle_view("timeline", row.name); }
AppOutcome do_toggle_panels(AppSession& session, WindowSessionAccess&, const AppAction& row) { return session.toggle_view("panels", row.name); }
AppOutcome do_align_camera(AppSession& session, WindowSessionAccess&, const AppAction& row) { return session.align_camera(row.name); }
AppOutcome do_help_usage(AppSession& session, WindowSessionAccess&, const AppAction& row) { return session.help_usage(row.name); }
AppOutcome do_help_about(AppSession& session, WindowSessionAccess&, const AppAction& row) { return session.help_about(row.name); }
AppOutcome do_quit(AppSession& session, WindowSessionAccess& binding, const AppAction& row) { return quit_the_window(session, binding, row); }



const std::vector<WindowOwnCommand>& window_own_commands() {
    static const std::vector<WindowOwnCommand> table = {
        {"toggle_viewport", do_toggle_viewport},
        {"toggle_timeline", do_toggle_timeline},
        {"toggle_panels", do_toggle_panels},
        {"align_camera", do_align_camera},
        {"help_usage", do_help_usage},
        {"help_about", do_help_about},
        {"quit", do_quit},
    };
    return table;
}

const WindowOwnCommand* find_window_own_command(const std::string& name) {
    for (const WindowOwnCommand& row : window_own_commands()) {
        if (name == row.name) return &row;
    }
    return nullptr;
}

//   一条落在**窗口自己**身上的菜单项：它不碰会话（面板开关 / 帮助 / 退出 / 视角）。
AppOutcome run_the_window_row(AppSession& session, WindowSessionAccess& binding, const AppAction& row) {
    const WindowOwnCommand* own = find_window_own_command(row.command);
    if (own != nullptr) return own->run(session, binding, row);
    return refuse_the_click(session, row,
                            "the menu row " + std::string(row.name) + " names the window's own command " +
                                std::string(row.command) +
                                " and this window does not implement it (that is a defect, not not-done)");
}

}  // namespace

bool the_row_is_checkable(const AppAction& row) {
    //   会话语义里只有"切值"那几行有勾选态：预览那两格与物理预览那一个开关。勾的是**会话那一格**，
    //   所以勾不可能与状态栏 / 脚本 / 端口读到的那个值不一致。
    return std::string(row.command) == "set_preview" || std::string(row.command) == "toggle_physics";
}

bool the_row_is_checked(AppSession& session, const AppAction& row) {
    const std::string command = row.command;
    if (command == "set_preview") {
        for (const AppActionArg& arg : row.args) {
            if (std::string(arg.name) == "name") return session.preview_cell() == arg.value;
        }
        return false;
    }
    if (command == "toggle_physics") return session.physics().stepper;
    return false;
}

bool the_landing_is_there(const AppAction& row) {
    switch (row.landing) {
        case AppActionLanding::Operator:
            return Registry::instance().find(row.command) != nullptr;
        case AppActionLanding::Script:
            return find_builtin_script(row.command) != nullptr;
        case AppActionLanding::Window:
            return find_window_own_command(row.command) != nullptr;
    }
    return false;
}

const std::vector<BuiltinScriptDecl>& builtin_scripts() { return script_table(); }

const BuiltinScriptDecl* find_builtin_script(const std::string& name) {
    for (const BuiltinScriptDecl& script : script_table()) {
        if (script.name == name) return &script;
    }
    return nullptr;
}

mmdm::ScriptReport run_builtin_script(const std::string& name, WindowSessionAccess& binding) {
    const BuiltinScriptDecl* script = find_builtin_script(name);
    mmdm::ScriptReport report;
    if (script == nullptr) {
        report.refused = true;
        report.exit_code = mmdm::exit_code_refused();
        report.refusal = "no built-in script has the name " + name + "; nothing was done";
        report.text = report.refusal;
        return report;
    }
    //   绑一次执行的会话 → 跑 → 解绑（与控制台、命令行上的脚本入口同一条路：执行器只有一份）。
    mmdm::set_session_access(&binding);   // binding 是引用：这里要的是那个对象的地址
    report = binding.script_interpreter().run(script->source);
    mmdm::clear_session_access();
    return report;
}

AppOutcome run_menu_action(AppSession& session, WindowSessionAccess& binding, const AppAction& row) {
    if (row.ticket != 0) {
        //   还没实现的动作不许是死项：具名拒绝，说清是哪一项（这一条与从前逐字相同）。
        return refuse_the_click(session, row, not_implemented_text(row));
    }
    switch (row.landing) {
        case AppActionLanding::Operator: return run_the_operator_row(session, binding, row);
        case AppActionLanding::Script:   return run_the_script_row(session, binding, row);
        case AppActionLanding::Window:   return run_the_window_row(session, binding, row);
    }
    return refuse_the_click(session, row, "the menu row " + std::string(row.name) + " declares no landing");
}

WindowSessionActions::WindowSessionActions(AppSession* session, MainWindow* window, bool real_window,
                                           std::string surface)
    : session_(session), window_(window), real_window_(real_window), surface_(std::move(surface)),
      // 会话那一侧那一份实现：**同一个 class**，与没有界面层的宿主用的是同一份（差别只有 surface
      // 那一格 —— "哪条前端在问"）。只碰会话的那些行全部转交给它。
      session_side_(session, surface_)
{
}

bool WindowSessionActions::has_a_session() const { return session_ != nullptr; }

bool WindowSessionActions::has_window() const { return window_ != nullptr && real_window_; }

void WindowSessionActions::the_script_named(const std::string& /*name*/)
{
    named_the_appearance_ = true;
}

bool WindowSessionActions::take_the_naming()
{
    const bool named = named_the_appearance_;
    named_the_appearance_ = false;
    return named;
}

std::vector<std::string> WindowSessionActions::session_account() const
{
    if (session_ == nullptr) return std::vector<std::string>();
    return session_->session_account();
}


std::string WindowSessionActions::refusal(
    const std::string& label, const std::string& action, const std::vector<std::string>& positional,
    const std::vector<std::pair<std::string, std::string>>& named) const
{
    //   算子面问的那一问：这一段判定就是跑起来之后**头一件事**，所以答否 = 什么都没做。
    //   数据里那一格（surface）在这一问里用不上 —— 拒绝不带数据。
    //
    //   这一层自己那两条（窗口读数 / 截图）**不**问会话那一侧：它们不在会话那张声明表里，而"眼前有
    //   没有一个**真**窗口"只有这一层说得出来 —— 没有就是那唯一一处写下的具名拒绝，有才轮到形状。
    const SessionCaller caller{label, surface_};
    if (answers_the_window(action)) {
        if (!has_window()) return mmdm::missing_context_reason(kNeedsWindow, label);
        return the_windows_own_refusal(caller, action, named);
    }
    return session_action_refusal(session_, caller, action, positional, named);
}

mmdm::SessionActionAnswer WindowSessionActions::run(
    const std::string& label, const std::string& action, const std::vector<std::string>& positional,
    const std::vector<std::pair<std::string, std::string>>& named)
{
    //   点名要外观的那几条（"哪几条"只有那一处判定：names_the_appearance）要的是**窗口自己的像素**：
    //   跑之前先把真控件的宽高交给会话 —— 不然装配用的相机矩阵是按会话手上那份还没交过的宽高算的
    //   而"谁在问"不该把答案的字节也换掉。
    //   它**不置**"这一次执行点了名"那一位：一条 run_operator 不是一次脚本执行，那一位会被**下一条**
    //   脚本当成自己点的名（脚本那条路问的是 SessionAccess::the_script_named）。
    if (names_the_appearance(action) && window_ != nullptr) window_->sync_viewport_size();
    const SessionCaller caller{label, surface_};
    mmdm::SessionActionAnswer result;
    if (answers_the_window(action)) {
        //   这一层自己那两条：眼前有一个真的、画得出来的窗口 ⇒ 这一层做；没有 ⇒ 那唯一一处写下的
        //   具名拒绝（与上面那一问同一句，所以"问一次"与"跑一次"不会各说一句）。
        result = has_window() ? run_the_windows_own_action(caller, action, positional, named)
                              : refused(mmdm::missing_context_reason(kNeedsWindow, label));
    } else {
        //   其余每一行都交给会话那一侧那一份实现 —— 拒没拒、拒的是哪一句，都由它那一处判定
        //   （这一层不自己拼）。
        result = session_side_.run(label, action, positional, named);
    }
    //   一条会话动作就能把"这一拍该不该有常驻那一半"的答案改掉（set_preview / set_frame / open_model /
    //   open_motion / undo…）：窗口在这里重新问一次。控制台与控制端口**共用这一条绑定**，所以两条路
    //   都问到了 —— 而这一条路不经过窗口的命令收尾（apply_outcome），少这一下就会"命令改了答案但
    //   节拍器还停在旧答案上"。这一层自己那两条也是命令（抓完窗口、读完几何），照样问一次。
    if (window_ != nullptr) window_->sync_resident_beat();
    return result;
}

mmdm::SessionActionAnswer WindowSessionActions::run_the_windows_own_action(
    const SessionCaller& caller, const std::string& name,
    const std::vector<std::string>& positional,
    const std::vector<std::pair<std::string, std::string>>& named)
{
    //   位置参数不进算子面（那四条前端交进来的参数按名字走），这里收它是为了与 run 那一支同形。
    (void)positional;
    //   碰窗口之前的那一次判定：这一台**有**那种能力（调用点就是这么问的），所以那一条不会拒；
    //   这一层自己那一份形状判定（抓窗口要一个路径）照样问一次 —— "什么都没做"只有那一处说。
    const std::string early = the_windows_own_refusal(caller, name, named);
    if (!early.empty()) return refused(early);
    if (name == kTheWindowReadingOperatorName) {
        //   「眼前有没有一个窗口」是一个事实，不是一个参数：没有就是**具名拒绝**（说清缺什么），
        //   而不是给一个看起来成功的读数（缺窗口那一条在调用点那一问里已经拒过了）。
        mmdm::SessionActionAnswer result;
        result.text = "the window in front of this session is real; ask the viewport for its pixels";
        const MainWindow::ViewportLedger ledger = window_->viewport_ledger();
        //   这一份是**这一条动作自己那份答案**（不是会话状态那一份）：它说的是"眼前这个窗口"——
        //   那一格在会话状态里已经没有了（那里没有"窗口"这个概念），而这里答的正是那个窗口本身。
        result.state_json = std::string("{\"surface\":") + json::quote(caller.surface) +
                           ",\"has_window\":true,"
                           + "\"width\":" + json::integer(window_->width()) +
                           ",\"height\":" + json::integer(window_->height()) +
                           ",\"uploads\":" + json::integer(static_cast<long long>(ledger.uploads)) + "}";
        return result;
    }
    if (name == kTheScreenshotOperatorName) {
        //   为什么**先推后抓**：照片是证据，它照的必须是会话此刻的样子。抓取拿的是窗口此刻真的
        //   画着的那一份，而「这一次点名要了外观」那条收尾住在端口那一侧、跑在整条请求**之后**
        //   —— 顺序反过来的话，第一张照片照的会是一棵**还没被交过**会话的窗口树（第二张才稳定）。
        //   所以这里在抓之前就把会话交给窗口：这是这一条命令手里那个窗口，交给它的那一次点名
        //   就在这里付掉了，端口那条收尾不必再交一遍（不然同一批字节会被交两次，"交了几次"
        //   那条读数也跟着多一格）。
        window_->show_the_session_now();
        //   为什么还要抽一遍事件：交给窗口的那一份字节要**真的**落到像素上才算交过 —— 上传与面板
        //   重排都排在事件队列里，抓之前不抽一遍事件，抓到的会是上一批像素。
        QCoreApplication::processEvents(QEventLoop::AllEvents, 50);
        named_the_appearance_ = false;
        //   这一下把窗口交出去了（上面那两句就是交出去的那一次），所以"这一段脚本点了名"那一位
        //   当场清掉：端口那条收尾不必再交一遍。节拍器由调用点（run）问一次 —— 这一支不重复问。
        return capture_the_window(*window_, named_value(named, "path"), caller);
    }
    //   到不了：这一支只接这一层自己那两条（answers_the_window 就是那两个名字），而它们在上面各自
    //   答掉了。真到了就交回会话那一侧那一份实现 —— 它照样按名字拒绝，而不是给一个看起来成功的读数。
    return session_side_.run(caller.label, name, positional, named);
}

WindowSessionAccess::WindowSessionAccess(AppSession* session, MainWindow* window, bool real_window,
                                         std::string surface)
    : actions_(session, window, real_window, std::move(surface)), borrow_(session, &actions_)
{
}

std::vector<std::string> WindowSessionAccess::session_account() const
{
    return actions_.session_account();
}

//   脚本里跑过的那条名字点名要了外观吗：判定只有一处（names_the_appearance，"哪几条"就写在它那里），
//   而这里只做一件事 —— 告诉宿主"这一段脚本点了名"。只有**脚本**那条路问它：端口自己那条
//   run_operator 不问，所以那个"点了名"的位不会被漏给下一条脚本。
void WindowSessionAccess::the_script_named(const std::string& operator_name)
{
    if (names_the_appearance(operator_name)) actions_.the_script_named(operator_name);
}

mmdm::ScriptInterpreter& WindowSessionAccess::script_interpreter() {
    if (scripts_ == nullptr) scripts_ = std::make_unique<mmdm::ScriptInterpreter>();
    return *scripts_;
}

bool WindowSessionAccess::take_the_naming() { return actions_.take_the_naming(); }

void WindowSessionAccess::borrow_interaction_context(const std::string& operator_name,
                                                     mmdm::InteractionContext* context)
{
    if (context == nullptr) return;
    *context = borrow_.borrow(operator_name);
}

mmdm::UiAskAnswer WindowSessionAccess::ask_choice(const std::string& question,
                                                    const std::vector<std::string>& options)
{
    mmdm::UiAskAnswer out;
    AppSession* session = actions_.app_session();
    if (session == nullptr) {
        //   这一次执行连会话对象都没有（没有窗口那一层）：这与"缺窗口"是**同一件事**，所以句子问
        //   那唯一一份判词，不在这里另写一句。
        out.refused = true;
        out.refusal = mmdm::no_window_refusal("mmdm_gui.ask_choice");
        return out;
    }
    const ChoiceAnswer answer = ask_a_question(question, options, &session->dialogs());
    out.report = answer.report;
    if (!answer.answered) {
        out.refused = true;
        out.refusal = answer.error;
        return out;
    }
    out.answer = answer.option;
    return out;
}

mmdm::UiAskAnswer WindowSessionAccess::ask_path(const std::string& kind)
{
    mmdm::UiAskAnswer out;
    AppSession* session = actions_.app_session();
    if (session == nullptr) {
        out.refused = true;
        out.refusal = mmdm::no_window_refusal("mmdm_gui.ask_path");
        return out;
    }
    FileDialogKind dialog_kind = FileDialogKind::OpenModel;
    if (!find_file_dialog_kind(kind, &dialog_kind)) {
        out.refused = true;
        out.refusal = "mmdm_gui.ask_path: no file dialog kind is named '" + kind +
                      "' (it declares: " + declared_file_dialog_kinds() + "); nothing was done";
        return out;
    }
    //   路径那条路与窗口点菜单那条路是**同一个入口**（AppSession::ask_the_user_for_a_path → 宿主交进来
    //   的那一半，即 gui/file_dialogs.cpp 的 ask_file）：过滤条件、默认文件名与"这条路径能不能用"
    //   的判定都只有一处，所以脚本要到的路径与窗口要到的路径受同一套检查。
    const FileDialogResult answer = session->ask_the_user_for_a_path(dialog_kind);
    out.report.push_back(answer.report);
    out.report.insert(out.report.end(), answer.notes.begin(), answer.notes.end());
    if (!answer.answered) {
        out.refused = true;
        out.refusal = answer.error;
        return out;
    }
    out.answer = answer.path;
    return out;
}

AppOutcome WindowSessionAccess::note(const std::string& code, const mmdm::ScriptReport& report)
{
    AppSession* session = actions_.app_session();
    if (session == nullptr) return AppOutcome{};
    //   这一行**不是**会话上的动作（那些是脚本自己调的那些），但每一次执行都要在前端记录里留下
    //   **恰好一行** —— 否则「每条 op 恰好一行」那条契约有洞。挑那一段只有一处实现（执行器那一侧
    //   那一份，控制端口那条收尾读的也是它），这一层只把挑回来的那两段交给会话。
    const mmdm::ScriptRecordLine line = mmdm::script_record_line(code, report);
    return session->note_console(line.code, line.verdict, line.judged_yes);
}

}  // namespace gui
}  // namespace mmdm