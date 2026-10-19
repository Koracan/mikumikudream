#include "operators/interface_layer_operators.h"

#include "gui/interface_layer_operators.h"

#include "gui/i18n.h"          // 语言目录与 set_language：换语言只有那一份实现
#include "gui/screenshot.h"    // capture_screenshot：抓取只有那一份实现
#include "gui/session_executor.h"   // WindowSessionAccess：交互上下文里那一格宿主标记就是它
#include "gui/shell.h"             // MainWindow：那个窗口（show_the_session_now / 几何 / 控件的像素）

#include <QtCore/QCoreApplication>
#include <QtCore/QEventLoop>
#include <QtCore/QString>
#include <QtWidgets/QWidget>

#include <string>
#include <utility>

#include "io/json_writer.h"
#include "operators/interaction_context.h"   // InteractionContext / HostMarker：那两条算子从这儿取窗口
#include "operators/registry.h"              // missing_context_reason / param_text / log_line

//   **窗口宿主**组合进来的那一份算子清单：这个前端有界面层，所以它的注册表里多出两条要**真窗口**
//   的算子 —— 读眼前那个窗口的样子，以及把它写成一个 PNG。
//
//   为什么要这一层自己声明它们（而不是留在会话那张声明表里）：这两条说的不是会话上的事。它们读的是
//   眼前那个窗口、写的是那个窗口的像素，而会话库不链 Qt、拿不到其中任何一样。留在那张表里就等于让
//   会话库替一个它看不见的东西声明名字，并且让"这一版程序有没有它"变成一句运行期的具名拒绝
//   （"有，但这台宿主没有那种能力"）—— 而正确的答案是**这个前端根本没有这条算子**。
//
//   组合是**链接期**的：这一份定义只链进窗口那个前端（src/gui/CMakeLists.txt 收这个目录下的每一个
//   .cpp），没有窗口的那些目标链的是 src/cli 那一份空表。于是"这台宿主有哪些算子"是这一版二进制的
//   事实（见 operators/interface_layer_operators.h）。
//
//   实现就在这一份里：**没有第二处按名字分派的门**。它们要的那个窗口从交互上下文里那一格宿主标记
//   来（一个不透明指针，静态向下转换回这个前端的会话访问），空 = 这一台没有窗口 ⇒ 那唯一一句具名
//   拒绝。于是"这条算子需要窗口"这件事在类型上就是那一格，而不是谁按名字去认。

namespace mmdm {
namespace gui {

const char* const kTheWindowReadingOperatorName = "window";
const char* const kTheScreenshotOperatorName = "screenshot";
const char* const kSetLanguageOperatorName = "set_language";

namespace {

//   「抓窗口要一个路径」那一句：它有两个读者（这一条算子自己的前置判定，与它真正跑起来的那一支），
//   所以写一次 —— 两处各写一份就是会漂的第二句措辞。
std::string the_screenshot_needs_a_path(const std::string& label)
{
    return label + " needs path: a .png file to write the window into (an empty path writes nothing);"
                   " nothing was done";
}

//   「把眼前这个窗口写成 PNG」那一条。抓取只有一份实现（gui/screenshot.cpp 的 capture_screenshot）；
//   这里只把请求拼出来，再把那几个读数变成答案的数据那一半 —— 逐次读数搭在它上面（脚本与端口读的
//   就是这一个）。path **原样**回显（相对路径就是相对路径）。
OperatorResult capture_the_window(QWidget& window, const std::string& path, const std::string& label,
                                  const std::string& surface)
{
    OperatorResult out;
    if (path.empty()) {
        out.refuse(the_screenshot_needs_a_path(label));
        return out;
    }
    ScreenshotRequest request;
    request.path = QString::fromStdString(path);
    request.label = QString::fromStdString(label);
    //   整个窗口、它自己那一对几何：这条动作没有尺寸参数 ⇒ 不缩放、也不封顶。
    request.width = window.width();
    request.height = window.height();
    const ScreenshotOutcome shot = capture_screenshot(window, request);
    if (!shot.ok) {
        //   capture_screenshot 那一行**已经是**一份点名（哪一处 / 哪条路径 / 什么原因）：这一族读的
        //   是同一份诊断，只是不带入口那个 [FAIL] 标记，并接上"什么都没做"（半成品已丢掉）。
        std::string why = shot.failure.toStdString();
        const std::string marker = "[FAIL] ";
        if (why.compare(0, marker.size(), marker) == 0) why.erase(0, marker.size());
        out.refuse(why + "; nothing was done");
        return out;
    }
    const long long bytes = static_cast<long long>(shot.bytes);
    const std::string size = std::to_string(shot.width) + "x" + std::to_string(shot.height);
    const std::string grab = std::to_string(shot.grab_width) + "x" + std::to_string(shot.grab_height);
    //   屏幕的像素比（缩放的显示）上 grab() 交出来的比窗口自己的那一对大，这里**说出来**：不然
    //   调用方分不清"这就是窗口自己那么大"与"抓到的像素被缩到了这么大"。
    const std::string conclusion =
        label + ": the whole window in front of this session is written to " + path + " (" +
        std::to_string(bytes) + " bytes, sha256 " + shot.sha256.toStdString() + ", " + size +
        (shot.normalized
             ? "; the pixels grab() handed over are " + grab +
                   " and were resampled to this window's own size (normalized=true)"
             : "; the pixels grab() handed over are already this window's own size"
               " (normalized=false)") +
        ")";
    out.ok = true;
    out.log.assign(1, log_line(LogLevel::Ok, conclusion));
    out.data_json = std::string("{\"surface\":") + json::quote(surface) +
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
    return out;
}

//   「眼前这个窗口」那一格：空 = 这一台没有（真）窗口。它是**一个事实**，不是这次调用的参数 ——
//   那两条算子按它具名拒绝（拒绝的句子仍来自那唯一一处实现）。
MainWindow* the_window_of(const InteractionContext& ctx)
{
    const WindowSessionAccess* front = static_cast<const WindowSessionAccess*>(ctx.host);
    return front == nullptr ? nullptr : front->the_window();
}

std::string the_language_is_not_one_this_window_has(const std::string& label,
                                                    const std::string& code)
{
    return label + ": refusing: '" + code + "' is not a language this window has (it has " +
           i18n::language_codes_text(" / ") +
           "); nothing was done - the window keeps the language it is in";
}

//   这一层自己那一条"碰窗口之前"的判定（空串 = 会跑）：有没有那个窗口（有就是那唯一一句具名拒绝），
//   抓窗口要一个路径，换语言要一个这一版有的语言码。算子自己那条上下文规则与它的实现问的是同一段。
//
//   换语言不要真窗口：语言目录住在这个程序里，不在那扇窗口里，所以离屏的那一次窗口探针照样换得动它。
bool needs_the_window(const std::string& name) { return name != kSetLanguageOperatorName; }

std::string the_windows_own_refusal(const InteractionContext* ctx, const std::string& name,
                                    const Params& params)
{
    if (!needs_the_window(name)) {
        i18n::Language wanted = i18n::Language::English;
        const std::string code = param_text(params, "language");
        if (!i18n::language_named(code, &wanted)) {
            return the_language_is_not_one_this_window_has(name, code);
        }
        return {};
    }
    if (ctx == nullptr) return std::string();   // 框架那一位已经点过名了
    if (the_window_of(*ctx) == nullptr) return missing_context_reason(kNeedsWindow, name);
    if (name == kTheScreenshotOperatorName && param_text(params, "path").empty()) {
        return the_screenshot_needs_a_path(name);
    }
    return {};
}

//   那两条自己那一支：读眼前那个窗口的几何，或者把它写成 PNG。跑之前那一句就是上面那段判定。
OperatorResult run_the_windows_own_action(const std::string& name, const Params& params,
                                          InteractionContext& ctx)
{
    OperatorResult out;
    const std::string early = the_windows_own_refusal(&ctx, name, params);
    if (!early.empty()) {
        out.refuse(early);
        return out;
    }
    if (name == kSetLanguageOperatorName) {
        //   换语言：目录与"改了就重画"那一钩子都住这一层（会话库不链 Qt，看不见它）。这一条算子
        //   就是状态栏那一格点下去做的同一件事 —— 它会同步触发 retranslate_ui（窗口标题 / 菜单 /
        //   面板标题 / 动作文本一起重画），所以结论里那一格是改完之后的那一种语言。
        i18n::Language wanted = i18n::Language::English;
        const std::string code = param_text(params, "language");
        if (!i18n::language_named(code, &wanted)) {
            out.refuse(the_language_is_not_one_this_window_has(name, code));
            return out;
        }
        const std::string before = i18n::language_code(i18n::language());
        i18n::set_language(wanted);
        const std::string after = i18n::language_code(i18n::language());
        out.ok = true;
        out.log.assign(1, log_line(LogLevel::Ok,
                                   name + ": the window's language -> " + after + " (it was " + before +
                                       (before == after
                                            ? "; it was already that one, so nothing was redrawn"
                                            : "; the window's own titles, menus, panel titles and action"
                                              " texts were redrawn in place") +
                                       "; nothing was done to the session: not an edit, so no undo entry"
                                       " and not one byte of the project file)"));
        out.data_json = std::string("{\"surface\":") + json::quote(ctx.surface) +
                        ",\"has_window\":true,\"language\":" + json::quote(after) +
                        ",\"before\":" + json::quote(before) + ",\"changed\":" +
                        (before == after ? "false" : "true") + "}";
        return out;
    }
    WindowSessionAccess* front = static_cast<WindowSessionAccess*>(ctx.host);
    MainWindow& window = *front->the_window();
    if (name == kTheWindowReadingOperatorName) {
        //   「眼前有没有一个窗口」是一个事实，不是一个参数：没有就是**具名拒绝**（上面那段判定），
        //   而不是给一个看起来成功的读数。答案的数据那一半说的是**眼前这个窗口** —— 那一格在会话
        //   状态里已经没有了（那里没有"窗口"这个概念）。
        out.ok = true;
        out.log.assign(1, log_line(LogLevel::Ok,
                                    "the window in front of this session is real; ask the viewport for"
                                    " its pixels"));
        const MainWindow::ViewportLedger ledger = window.viewport_ledger();
        out.data_json = std::string("{\"surface\":") + json::quote(ctx.surface) +
                        ",\"has_window\":true,"
                        "\"width\":" + json::integer(window.width()) +
                        ",\"height\":" + json::integer(window.height()) +
                        ",\"uploads\":" + json::integer(static_cast<long long>(ledger.uploads)) + "}";
        return out;
    }
    //   抓窗口：为什么**先推后抓** —— 照片是证据，它照的必须是会话此刻的样子。抓取拿的是窗口此刻
    //   真的画着的那一份，而「这一次点名要了外观」那条收尾住在端口那一侧、跑在整条请求**之后**：
    //   顺序反过来的话，第一张照片照的会是一棵**还没被交过**会话的窗口树（第二张才稳定）。
    //   所以这里在抓之前就把会话交给窗口：这是这一条算子手里那个窗口，交给它的那一次点名就在这里
    //   付掉了（下面那一句清掉本前端那一位 —— 端口那条收尾不必再交一遍，否则同一批字节会被交两次，
    //   "交了几次"那条读数也跟着多一格）。
    window.show_the_session_now();
    //   为什么还要抽一遍事件：交给窗口的那一份字节要**真的**落到像素上才算交过 —— 上传与面板重排都
    //   排在事件队列里，抓之前不抽一遍事件，抓到的会是上一批像素。
    QCoreApplication::processEvents(QEventLoop::AllEvents, 50);
    front->the_naming_is_paid();
    return capture_the_window(window, mmdm::param_text(params, "path"), name, ctx.surface);
}

//   一条界面层算子的声明：名字 / 一句人话 / 参数表 / 要什么上下文，以及**它自己的实现**（上面那一段）
//   —— 只有交互那一条路、答案带数据、用户可见。
Operator make_the_windows_own_operator(const char* name, const char* summary,
                                       std::vector<OperatorParam> params) {
    Operator op{name, {kWayInvoke, /*writes_edit_data=*/false, /*answer_carries_data=*/true,
                       OperatorVisibility::Visible}};
    op.summary = summary;
    op.params = std::move(params);
    //   kNeedsWindow 是"要在交互上下文里"（operators/registry.cpp 的 needs_context）；"那扇窗必须是真的"
    //   是这一层自己那一句，只有读窗口 / 抓窗口问它。
    op.context_requirements = kNeedsWindow;
    op.rules_of_the_context = [the_name = std::string(name)](const Params& values,
                                                            const InteractionContext* context) {
        return the_windows_own_refusal(context, the_name, values);
    };
    op.invoke = [the_name = std::string(name)](const Params& values, InteractionContext& context) {
        return run_the_windows_own_action(the_name, values, context);
    };
    return op;
}

}  // namespace
}  // namespace gui

std::vector<Operator> interface_layer_operators() {
    // 两句人话与两个名字都是**逐字**搬过来的（它们进机读出口、帮助与随包那三份文本）。
    return {
        gui::make_the_windows_own_operator(
            gui::kTheWindowReadingOperatorName,
            "what the window in front of this session shows; refused by name when there is none", {}),
        gui::make_the_windows_own_operator(
            gui::kTheScreenshotOperatorName,
            "write the whole window in front of this session as a PNG: screenshot(path)",
            {OperatorParam{"path", /*required=*/true,
                           "where to write the PNG of the whole window", "", ParamType::Text,
                           kWayInvoke}}),
        gui::make_the_windows_own_operator(
            gui::kSetLanguageOperatorName,
            "put this window into one of the languages it has (the window's own titles, menus, panel"
            " titles and action texts are redrawn in place): set_language(language)",
            {OperatorParam{"language", /*required=*/true,
                           "which language to put this window into (the values cell lists the ones this"
                           " build has)",
                           gui::i18n::language_codes_text(","), ParamType::Text, kWayInvoke}}),
    };
}

}  // namespace mmdm
