#include "gui/session_executor.h"

#include "gui/file_dialogs.h"   // ask_a_question / ask_file：这一层问人的那两条路只有这一处实现
#include "gui/i18n.h"           // not_implemented_text 里那两句显示文本（目录里那一份）
#include "gui/screenshot.h"
#include "gui/shell.h"
#include "gui/usage_text.h"     // usage_text()：用法文本的唯一来源（宿主交给会话的那一格）
#include "gui/viewport_rhi.h"   // rhi_can_arrive()：这个平台真的画得出来吗（平台集成自报的能力）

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
#include "operators/session_decls.h"    // 会话上那些动作与四条点名读数的**唯一**声明表（名字与参数）
#include "operators/session_state.h"     // 会话状态那一份**唯一**的有类型的来源（窗口只负责填空）

namespace mmdm {
namespace gui {
namespace {

// 「没有会话」「没有窗口」两句具名拒绝：它们问的是注册表那**唯一**的一份实现（算子的 poll 也问
// 它），所以同一件拒绝在命令行、在控制台、在端口上是逐字相同的那一句。**叫谁的名字由调用方给**
// （就是那条算子的名字）。
std::string refuse_missing_session(const SessionCaller& caller)
{
    return mmdm::no_session_refusal(caller.label);
}

std::string refuse_missing_window(const SessionCaller& caller)
{
    return mmdm::no_window_refusal(caller.label);
}

//   「这一行要不要一份**现成**的会话」：这两样都由声明回答，这里只是把那两列读成一句话。
//     * 那一列写着 Session 的（改会话的那些动作与三条贵读数）：要；
//     * 自己**造**会话的那四条：不要 —— 新建工程之后当然还没有会话（那是静默拒绝）；
//     * 读状态那一条：不要 —— 它答的就是那份状态文档本身，而"还没有会话"正是它里面的一格
//       （has_session），要一份现成的会话才肯答就成了"问它有没有会话得先有会话"；
//     * 答眼前那个窗口的两条：不要（它们读的是窗口，不是会话里头的什么东西）。
//   表里没有这一行时按最严的那一档：按名字拒的那一句由下面那一段自己说（这里不替它猜）。
bool needs_an_existing_session(const mmdm::SessionDecl* row)
{
    if (row == nullptr) return true;
    if (row->creates_the_session) return false;
    return row->context == mmdm::SessionDeclContext::Session;
}

//   参数按**声明**取：命令名与参数名都读算子层那一张声明表（operators/session_decls.h），
//   所以「那一族写着收哪几个」与「这里读哪几个」不可能漂成两份。关键字按名字填，位置参数按
//   声明顺序补齐。拒绝文本里的名字是调用方给的那个标签。
struct Collected {
    bool ok = false;
    std::string problem;
    std::vector<std::string> values;
    std::string at(std::size_t index) const { return index < values.size() ? values[index] : std::string(); }
};

Collected collect(const SessionCaller& caller, const std::string& name,
                  const std::vector<std::string>& positional,
                  const std::vector<std::pair<std::string, std::string>>& named)
{
    Collected out;
    const mmdm::SessionDecl* row = mmdm::find_session_decl(name);
    if (row == nullptr) {
        out.problem = caller.label + ": no action of this session has that name; nothing was done";
        return out;
    }
    //   参数名从声明表的参数逐格取：关键字参数匹配的就是这里这些名字。
    std::vector<std::string> names;
    names.reserve(row->params.size());
    for (const mmdm::SessionDeclParam& param : row->params) names.push_back(param.name);
    out.values.assign(names.size(), std::string());
    std::vector<bool> filled(names.size(), false);
    for (const auto& pair : named) {
        bool matched = false;
        for (std::size_t k = 0; k < names.size(); ++k) {
            if (names[k] != pair.first) continue;
            out.values[k] = pair.second;
            filled[k] = true;
            matched = true;
            break;
        }
        if (!matched) {
            std::string declared;
            for (std::size_t k = 0; k < names.size(); ++k) {
                if (k != 0) declared += ", ";
                declared += names[k];
            }
            out.problem = caller.label + " takes no parameter named " + pair.first +
                          (declared.empty() ? " (it declares no parameters)"
                                            : " (it declares: " + declared + ")") +
                          "; nothing was done";
            return out;
        }
    }
    //   位置参数按**声明顺序**填，但只填这一条路真的收的那几个（声明表那一行说谁收它）：一个名字
    //   两条路的那一行里，位置参数因此落在这一条路收的第一个参数上，命令行那条路的开关不会被一个
    //   位置值悄悄填上 —— 填上了就会绕过"这条路上它会被具名拒绝"那一条。
    std::size_t next = 0;
    for (const std::string& value : positional) {
        while (next < names.size() &&
               (filled[next] || (row->params[next].paths & mmdm::kOnTheSessionPath) == 0)) {
            ++next;
        }
        if (next >= names.size()) {
            out.problem = caller.label + " got " + std::to_string(positional.size()) +
                          " positional values but declares fewer parameters; nothing was done";
            return out;
        }
        out.values[next] = value;
        filled[next] = true;
    }
    //   必填那一格读声明（只有"两条路都真的需要"的那几个）：某一条路自己的要求由那一条路的实现
    //   具名拒绝（命令行那条路缺 --model 就是那样），不在这里替它把关。
    for (std::size_t k = 0; k < names.size(); ++k) {
        if (filled[k] || !row->params[k].required) continue;
        out.problem = caller.label + " needs " + names[k] + "; nothing was done";
        return out;
    }
    out.ok = true;
    return out;
}

bool parse_int(const std::string& text, int* out)
{
    if (text.empty()) return false;
    char* end = nullptr;
    const long value = std::strtol(text.c_str(), &end, 10);
    if (end == nullptr || *end != '\0') return false;
    *out = static_cast<int>(value);
    return true;
}

bool parse_double(const std::string& text, double* out)
{
    if (text.empty()) return false;
    char* end = nullptr;
    const double value = std::strtod(text.c_str(), &end);
    if (end == nullptr || *end != '\0') return false;
    *out = value;
    return true;
}

//   一个参数在哪条路真的会被履行、哪条路上它是一根钉子：读声明表那一行那一格（唯一一处）。
bool this_path_takes(const mmdm::SessionDeclParam& param)
{
    return (param.paths & mmdm::kOnTheSessionPath) != 0;
}

bool this_path_pins_it(const mmdm::SessionDeclParam& param)
{
    return (param.paths & mmdm::kAsAPinOnTheSessionPath) != 0;
}

//   一行的参数**按名字**取：一个名字两条路的那一行里，位置参数落在哪一个参数上由声明表定，
//   调度那一处按名字读，不按序号猜。
std::string value_of(const mmdm::SessionDecl* row, const Collected& args, const std::string& name)
{
    if (row == nullptr) return {};
    for (std::size_t k = 0; k < row->params.size() && k < args.values.size(); ++k) {
        if (row->params[k].name == name) return args.values[k];
    }
    return {};
}

bool in_csv_list(const std::string& list, const std::string& value)
{
    std::size_t start = 0;
    while (start <= list.size()) {
        const std::size_t comma = list.find(',', start);
        const std::string item = list.substr(start, comma == std::string::npos ? std::string::npos : comma - start);
        if (item == value) return true;
        if (comma == std::string::npos) return false;
        start = comma + 1;
    }
    return false;
}

mmdm::SessionActionAnswer refused(const std::string& line)
{
    mmdm::SessionActionAnswer result;
    result.refused = true;
    result.text = line;
    return result;
}

std::string fold_line(const std::string& text)
{
    std::string out = text;
    for (char& c : out) {
        if (c == '\n' || c == '\r') c = ' ';
    }
    return out;
}

//   [FAIL] 那个标记只加一次：一条结论里出现两个标记会读成两条结论（对话框那一层与这里各剥一次，
//   两处读的是同一件事：这一个函数就是那**一处**）。
std::string without_the_fail_mark(const std::string& text)
{
    const std::string mark = "[FAIL] ";
    return text.compare(0, mark.size(), mark) == 0 ? text.substr(mark.size()) : text;
}

//   「把眼前这个窗口写成 PNG」那条动作。抓取只有一份实现（gui/screenshot.cpp 的
//   capture_screenshot）；这里只把请求拼出来，再把那几个读数变成响应的字段 —— 与 window 那条
//   一样，逐次读数搭在返回的 JSON 上（脚本与端口读的就是这一个）。名字由调用方给。
mmdm::SessionActionAnswer capture_the_window(QWidget& window, const std::string& path,
                                              const SessionCaller& caller)
{
    if (path.empty()) {
        return refused(caller.label + " needs path: a .png file to write the window into "
                                     "(an empty path writes nothing); nothing was done");
    }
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
//   ① 有没有真窗口：has_a_real_window()（唯一那一处说它）加上"这个平台真的画得出来"
//      （rhi_can_arrive()：平台集成自报的 RhiBasedRendering 能力）—— 两者今天读的都是 Qt 的
//      平台名 / 平台集成，会话库自己问不到。**这一格将来会整个收掉**（由宿主的报告说）。
//   ② 平台名与 ④ 那两行里的平台名：全仓问 QGuiApplication::platformName() 的界面层实例就是这里
//      —— 一处说它，报的那几处（上传账本 / 关于框）读的是同一个来源。**这一格将来跟着一起动。**
//   ③ 用法文本：gui/usage_text.cpp 那一份（与 mmdm_gui --help 逐字相同）。
//   ⑤ 问人要一个路径：gui/file_dialogs.cpp 的 ask_file（队列优先、真对话框次之、无头平台拒绝）。
HostFacts session_host_facts()
{
    HostFacts facts;
    facts.real_window = has_a_real_window() && rhi_can_arrive();
    facts.platform_name = []() { return QGuiApplication::platformName().toStdString(); };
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
    return name == "appearance" || name == "window" || name == "screenshot";
}

std::string session_state_json(const AppSession& session, bool has_window, const std::string& surface,
                               const AppEvidence* evidence, const AppAppearance* appearance,
                               const AppDigest* digest)
{
    //   现读（AppSession::state() 每一次都重新读一遍），不是缓存的一份：脚本、探针与判据
    //   读的是这一个函数，所以三个地方看到的逐字相同。
    const AppState state = session.state();
    //   这一侧只做一件事：把会话现读出来的那些格子**填进**那份有类型的来源（operators/session_state.h）。
    //   文本由它唯一那个序列化点交出来 —— 格子数、键序与"哪几格什么时候缺席"住在那儿，不住在这里：
    //   前端再拼一遍就是同一个事实的第二处来源。
    mmdm::SessionStateCells cells;
    cells.has_model = state.has_model;
    cells.has_motion = state.has_motion;
    cells.model_path = state.model_path;
    cells.motion_path = state.motion_path;
    cells.model_name = state.model_name;
    cells.frame = state.frame;
    cells.world_frame = state.world_frame;
    cells.start_frame = state.start_frame;
    cells.end_frame = state.end_frame;
    cells.undo_depth = static_cast<long long>(state.undo_depth);
    cells.undo_cursor = static_cast<long long>(state.undo_cursor);
    cells.selected_bone = state.selected_bone;
    cells.selected_bone_name = state.selected_bone_name;
    cells.bones = static_cast<long long>(state.bones);
    cells.account_lines = static_cast<long long>(state.account_lines);
    cells.from_project = state.from_project;
    cells.project_path = state.project_path;
    cells.profile = state.profile;
    cells.substeps = state.substeps;
    cells.step_seconds = state.step_seconds;
    cells.physics = state.physics;
    cells.preview = state.preview;
    cells.dirty = state.dirty;
    mmdm::SessionState answer;
    answer.surface = surface;
    answer.has_window = has_window;
    answer.has_session = state.has_session;
    answer.cells = &cells;
    //   点名要的那三族：空指针 = 这一条请求没点名要它 ⇒ 那几格**缺席**（不是空串、不是上一次的旧值）。
    //   编辑数据那 64 位不在这里 —— 它是摘要那条请求的事。
    mmdm::SessionEvidence named_evidence;
    if (evidence != nullptr) {
        named_evidence.product_bytes = static_cast<long long>(evidence->product_bytes);
        named_evidence.product_sha256 = evidence->product_sha256;
        answer.evidence = &named_evidence;
    }
    mmdm::SessionAppearance named_appearance;
    if (appearance != nullptr) {
        named_appearance.identity = appearance->identity;
        named_appearance.batch_sha256 = appearance->batch_sha256;
        named_appearance.frame = appearance->frame;
        named_appearance.vertices = static_cast<long long>(appearance->vertices);
        named_appearance.indices = static_cast<long long>(appearance->indices);
        answer.appearance = &named_appearance;
    }
    mmdm::SessionDigest named_digest;
    if (digest != nullptr) {
        //   这个作用域与"某一帧"无关时 frame < 0 ⇒ digest_frame 那一格缺席（不是 -1）。
        named_digest.scope = digest->scope;
        named_digest.value = digest->value;
        named_digest.frame = digest->frame;
        answer.digest = &named_digest;
    }
    return mmdm::session_state_text(answer);
}

std::string session_action_refusal(const AppSession* session, const SessionCaller& caller,
                                   const std::string& name,
                                   const std::vector<std::string>& positional,
                                   const std::vector<std::pair<std::string, std::string>>& named,
                                   bool has_window)
{
    //   顺序就是"碰会话之前"的顺序：先看有没有会话对象、再收参数、再看有没有现成的会话、
    //   再看形状、最后看那两条要真窗口的。**这里一个字节都不许改会话** —— 算子面的 poll 问的
    //   就是它，答否就是"什么都没做"。
    if (session == nullptr) return refuse_missing_session(caller);
    const Collected args = collect(caller, name, positional, named);
    if (!args.ok) return args.problem;
    const mmdm::SessionDecl* row = mmdm::find_session_decl(name);
    //   一个名字两条路的那一行：这张参数表是**并集**，所以"这一条路不履行的那些"要给出来 ——
    //   收下不动是禁止的（给开关的人会以为那件事做了）。哪条路收哪个参数只有一个出处：表里
    //   那一格（paths），这一处只是把那一格读成一句话。它排在"碰会话之前"，所以拒绝 = 什么都没做。
    if (row != nullptr) {
        for (std::size_t k = 0; k < row->params.size() && k < args.values.size(); ++k) {
            if (args.values[k].empty()) continue;
            const mmdm::SessionDeclParam& param = row->params[k];
            if (this_path_takes(param) || this_path_pins_it(param)) continue;
            return caller.label + ": refusing: --" + param.name + " is a parameter of the headless entry (the"
                                  " one that walks a model file through a motion); this entry writes the frame"
                                  " this session stands on, with the physics this session has, so it refuses --" +
                                  param.name + " instead of ignoring it - not one byte was written";
        }
    }
    //   两条路的闭集**不同**的那一格（今天只有 dump_bones 的 --format）：这一条路只收它自己那几个
    //   取值。闭集相同的那几格不在这里判 —— 那是实现自己的话（它本来就在拒绝值不合法的那些）。
    if (row != nullptr) {
        for (std::size_t k = 0; k < row->params.size() && k < args.values.size(); ++k) {
            if (args.values[k].empty()) continue;
            const mmdm::SessionDeclParam& param = row->params[k];
            if (param.session_values.empty() || param.session_values == param.values) continue;
            if (in_csv_list(param.session_values, args.values[k])) continue;
            return caller.label + ": refusing: --" + param.name + " '" + args.values[k] + "' is not one this"
                                  " entry writes (it writes " + param.session_values + "); '" + args.values[k] +
                                  "' is the headless entry's other shape, and this entry writes the shape json"
                                  " writes - not one byte was written";
        }
    }
    //   「这个前端还没有会话」不是**不要现成会话**那几行的拒绝理由：那一问只有一处实现
    //   （needs_an_existing_session，读的就是声明里那两列）。
    if (needs_an_existing_session(row) && !session->has_session()) {
        return refuse_missing_session(caller);
    }
    //   形状判定：取值不合法就是**拒绝**（什么都没做），不进会话。
    int frame = 0;
    int index = 0;
    double value = 0.0;
    if (name == "set_frame" && !parse_int(args.at(0), &frame)) {
        return caller.label + " needs frame as a decimal integer, got '" + args.at(0) +
               "'; nothing was done";
    }
    if (name == "select_bone" && (!parse_int(args.at(0), &index) || index < 0)) {
        return caller.label + " needs index as a non-negative decimal integer, got '" + args.at(0) +
               "'; nothing was done";
    }
    if (name == "edit_pose" && !parse_double(args.at(1), &value)) {
        return caller.label + " needs value as a decimal number, got '" + args.at(1) +
               "'; nothing was done";
    }
    if (name == "keypose" && !parse_int(args.at(1), &frame)) {
        return caller.label + " needs frame as a decimal integer, got '" + args.at(1) +
               "'; nothing was done";
    }
    //   那两条答"眼前这个窗口"的动作要一个**真**窗口：那是个事实，不是一个参数（离屏那个空壳
    //   不算）。抓窗口那条先看窗口再看路径 —— 与它自己的实现同一个顺序。
    if (row != nullptr && row->context == mmdm::SessionDeclContext::Window && !has_window) {
        return refuse_missing_window(caller);
    }
    if (name == "screenshot" && args.at(0).empty()) {
        return caller.label + " needs path: a .png file to write the window into "
                              "(an empty path writes nothing); nothing was done";
    }
    return {};
}

mmdm::SessionActionAnswer run_session_action(
    AppSession& session, const SessionCaller& caller, const std::string& name,
    const std::vector<std::string>& positional,
    const std::vector<std::pair<std::string, std::string>>& named, bool has_window)
{
    const std::string early =
        session_action_refusal(&session, caller, name, positional, named, has_window);
    if (!early.empty()) return refused(early);
    const Collected args = collect(caller, name, positional, named);
    //   这一行的声明（命令名与它收哪几个参数都读它）：调度那一处要按**名字**取参数值（一个名字
    //   两条路的那一行里，位置参数落在哪一个参数上由表序 + paths 那一格定）。
    const mmdm::SessionDecl* row = mmdm::find_session_decl(name);

    //   形状判定在上面的前置判定里已经过了，这里再解析一次同样的几格（上面的判定是**拒绝**，
    //   这里是给下面那几条路用的值）。
    int frame = 0;
    int index = 0;
    double value = 0.0;
    if (name == "set_frame") (void)parse_int(args.at(0), &frame);
    if (name == "select_bone") (void)parse_int(args.at(0), &index);
    if (name == "edit_pose") (void)parse_double(args.at(1), &value);
    if (name == "keypose") (void)parse_int(args.at(1), &frame);

    AppOutcome outcome;
    AppEvidence evidence;
    AppAppearance appearance;
    AppDigest digest;
    // 点名要的那三份读数是**现算**的（证据 = 摘要 + 产物；外观 = 那一批要上传的字节；摘要 =
    // 摘要算子按作用域交回来的那 64 位），而且各只有那一条命令带出门：走别的命令时下面那几格不传，
    // 答案里就没有它们。
    const bool named_the_evidence = (name == "evidence");
    const bool named_the_appearance = (name == "appearance");
    const bool named_the_digest = (name == "digest");
    //   读状态那一条：它答的就是那份会话状态文档**本身**（下面收尾那一处交的就是它），所以这一条
    //   命令没有第二件要算的事。它也因此与别人有两处不同：读一次不碰会话、也不在会话那本账上留
    //   一行（读状态那条动作走的就是这条路：直接把这份文档交出去，它不是一条会改会话的动作）。
    //   结论那一句**读声明表里那一句人话**（算子面的 summary 与它是同一份），不在这里写第二遍。
    if (name == "state") {
        outcome.ok = true;
        outcome.status = "ok";
        //   到不了 row == nullptr（上面那一段前置判定已经按表问过一次）；真到了也只是那一句人话
        //   是空的，而这份文档照旧交出去。
        outcome.message = caller.label + ": " + (row != nullptr ? row->doc : std::string());
    }
    else if (named_the_evidence) outcome = session.evidence_command(&evidence);
    else if (named_the_appearance) outcome = session.appearance_command(&appearance);
    //   摘要那条命令：四格按**声明**取（作用域 + 三个上下文钉子），原样交给摘要算子 ——
    //   这条命令自己不算摘要，也不做任何形状判定（那都是算子声明里的事实）。
    else if (name == "digest") {
        outcome = session.digest_command(args.at(0), args.at(1), args.at(2), args.at(3), &digest);
    }
    else if (name == "new_project") outcome = session.new_project();
    else if (name == "open_model") outcome = session.open_model(args.at(0));
    else if (name == "open_motion") outcome = session.open_motion(args.at(0));
    else if (name == "open_project") outcome = session.open_project(args.at(0));
    else if (name == "save_project") outcome = session.save_project(args.at(0));
    else if (name == "export_baked_vmd") outcome = session.export_baked_vmd(args.at(0));
    else if (name == "dump_bones") {
        //   两条路合一个名字那一行：位置参数落在 output 上（表里它是这一条路收的第一个参数），
        //   而 --model 在这一条路上是一根**钉子**（省略 = 用会话此刻那个模型）：点名了就必须是
        //   这个会话此刻那个模型，对不上具名拒绝、一个字节都不写。那一格由实现自己判 —— 只有宿主
        //   看得见"这个会话此刻那个模型"（算子层看不见会话），与摘要那条命令那几根钉子是同一个
        //   位置、同一个理由。
        outcome = session.dump_bones(value_of(row, args, "output"), std::string(), value_of(row, args, "model"));
    }
    else if (name == "select_model") outcome = session.select_model();
    else if (name == "undo") outcome = session.undo();
    else if (name == "redo") outcome = session.redo();
    else if (name == "set_frame") outcome = session.set_frame(frame);
    else if (name == "select_bone") outcome = session.select_bone(index);
    else if (name == "edit_pose") outcome = session.edit_pose(args.at(0), value);
    //   "None" / "" = 用会话当前选中那根骨（与菜单那条路同一个约定）。
    else if (name == "keypose") {
        outcome = session.keypose(args.at(0) == "None" ? std::string() : args.at(0), frame);
    } else if (name == "set_preview") {
        //   与菜单同一个命令名、同一处实现：AppSession::set_preview（值不合法 ⇒ 具名拒绝，什么都不做）。
        outcome = session.set_preview(args.at(0));
    } else if (name == "reset_physics") {
        //   与菜单同一个命令名、同一处实现：AppSession::reset_physics（只在实时预览下做事，别处具名拒绝）。
        outcome = session.reset_physics();
    } else if (name == "toggle_physics") {
        //   与菜单同一个命令名、同一处实现：AppSession::toggle_physics（切的是会话的 profile，
        //   切一次 = 用新 profile 重建会话；没有会话时具名拒绝）。
        outcome = session.toggle_physics();
    } else {
        return refused(caller.label + ": no action of this session has that name; nothing was done");
    }

    //   结论按那唯一一份状态到退出码的映射分档：动作点名拒绝了 = 什么都没做 = 2。
    mmdm::SessionActionAnswer result;
    if (!outcome.ok) {
        result.refused = true;
        result.text = fold_line(outcome.message.empty()
                                      ? (caller.label + ": the action on this session refused it (status " +
                                         outcome.status + "); nothing was done")
                                      : outcome.message);
    } else {
        result.text = fold_line(outcome.message);
    }
    // 被拒的那条（什么都没做）也不带读数：那几格跟着"这次请求真的答出来了"一起给。
    result.state_json = session_state_json(session, has_window, caller.surface,
                                           (named_the_evidence && outcome.ok) ? &evidence : nullptr,
                                           (named_the_appearance && outcome.ok) ? &appearance : nullptr,
                                           (named_the_digest && outcome.ok) ? &digest : nullptr);
    return result;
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
        mmdm::call_operator(row.command, args.values, result, mmdm::ExecutionPath::Invoke,
                            &borrowed, &problem);
    if (status != mmdm::CallStatus::Ran) {
        //   这条算子没跑（注册表里没有它 / 参数不对 / 它自己的 poll 说这个上下文里不能跑）：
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
    : session_(session), window_(window), real_window_(real_window), surface_(std::move(surface))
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
    const SessionCaller caller{label, surface_};
    return session_action_refusal(session_, caller, action, positional, named, has_window());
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
    const mmdm::SessionActionAnswer result = run_the_action(caller, action, positional, named);
    mmdm::SessionActionAnswer answer;
    answer.refused = result.refused;
    answer.text = result.text;
    answer.state_json = result.state_json;
    return answer;
}

mmdm::SessionActionAnswer WindowSessionActions::run_the_action(
    const SessionCaller& caller, const std::string& name,
    const std::vector<std::string>& positional,
    const std::vector<std::pair<std::string, std::string>>& named)
{
    const std::string early =
        session_action_refusal(session_, caller, name, positional, named, has_window());
    if (!early.empty()) return refused(early);
    if (name == "window") {
        //   「眼前有没有一个窗口」是一个事实，不是一个参数：没有就是**具名拒绝**（说清缺什么），
        //   而不是给一个看起来成功的读数（缺窗口那一条在**前置判定**里已经拒过了）。
        const Collected args = collect(caller, name, positional, named);
        if (!args.ok) return refused(args.problem);
        mmdm::SessionActionAnswer result;
        result.text = "the window in front of this session is real; ask the viewport for its pixels";
        const MainWindow::ViewportLedger ledger = window_->viewport_ledger();
        result.state_json = std::string("{\"surface\":") + json::quote(caller.surface) +
                           ",\"has_window\":true,"
                           + "\"width\":" + json::integer(window_->width()) +
                           ",\"height\":" + json::integer(window_->height()) +
                           ",\"uploads\":" + json::integer(static_cast<long long>(ledger.uploads)) + "}";
        return result;
    }
    if (name == "screenshot") {
        const Collected args = collect(caller, name, positional, named);
        if (!args.ok) return refused(args.problem);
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
        const mmdm::SessionActionAnswer shot = capture_the_window(*window_, args.at(0), caller);
        window_->sync_resident_beat();
        return shot;
    }
    const mmdm::SessionActionAnswer result =
        run_session_action(*session_, caller, name, positional, named, has_window());
    //   一条会话动作就能把"这一拍该不该有常驻那一半"的答案改掉（set_preview / set_frame / open_model /
    //   open_motion / undo…）：窗口在这里重新问一次。控制台与控制端口**共用这一条绑定**，所以两条路
    //   都问到了 —— 而这一条路不经过窗口的命令收尾（apply_outcome），少这一下就会"命令改了答案但
    //   节拍器还停在旧答案上"。
    if (window_ != nullptr) window_->sync_resident_beat();
    return result;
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
    //   **恰好一行** —— 否则「每条 op 恰好一行」那条契约有洞。
    //   三格各管各的（执行器那一侧是一条规则）：拒绝句在 refusal、印出来的东西在 text、崩掉的
    //   那一次自己的 traceback 在 traceback。这一行是**一句话**的结论，所以这里挑那一段：拒绝
    //   就报拒绝句；没拒绝就报印出来的那些；印了东西又崩了的，traceback 追在那一串后面（它才是
    //   那一段代码的结论）；什么都没有（没印、没崩、没拒绝）才是 (no output)。
    std::string verdict;
    if (report.refused) {
        verdict = report.refusal;
    } else {
        verdict = report.text;
        if (!report.traceback.empty()) {
            if (!verdict.empty() && verdict[verdict.size() - 1] != '\n') verdict += "\n";
            verdict += report.traceback;
        }
    }
    if (verdict.empty()) verdict = "(no output)";
    //   「判过吗」按那唯一一份状态到退出码的映射：跑完了且退出码是 0 才算判过。脚本自己崩了（rc=1）
    //   也是「跑了」，但**判定否** ⇒ 那一行是 [FAIL]；拒绝（rc=2）同样是 [FAIL]。
    const bool judged_yes = report.ran && report.exit_code == mmdm::exit_code_judged(true);
    return session->note_console(fold_line(code), fold_line(verdict), judged_yes);
}

}  // namespace gui
}  // namespace mmdm