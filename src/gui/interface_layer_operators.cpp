#include "operators/interface_layer_operators.h"

#include "gui/interface_layer_operators.h"
#include "gui/i18n.h"
#include "gui/interface_reading_operators.h"

#include "gui/interface_action_operators.h"
#include "gui/interface_input_operators.h"
#include "gui/i18n.h"             // 语言目录与 set_language：换语言只有那一份实现
#include "gui/screenshot.h"       // capture_screenshot：抓取只有那一份实现
#include "gui/session_executor.h" // WindowSessionAccess：交互上下文里那一格宿主标记就是它
#include "gui/shell.h"            // MainWindow：那个窗口（这一批上 GPU / 几何 / 控件的像素）

#include <QtCore/QCoreApplication>
#include <QtCore/QEventLoop>
#include <QtCore/QString>
#include <QtWidgets/QWidget>

#include <functional>
#include <string>
#include <utility>
#include <vector>

#include "io/json_writer.h"
#include "operators/interaction_context.h"
#include "operators/registry.h"
#include "session/app_session.h" // AppOutcome：算子答案搬的那一份

namespace mmdm {
namespace gui {

const char *const kTheWindowReadingOperatorName = "window";
const char *const kTheScreenshotOperatorName = "screenshot";
const char *const kSetLanguageOperatorName = "set_language";

const char *const kStructureRowOperatorName = "structure_row";
const char *const kStructureKeyOperatorName = "structure_key";
const char *const kStructureDisplayOperatorName = "structure_display";
const char *const kTimeCellOperatorName = "time_cell";
const char *const kTimeKeyOperatorName = "time_key";
const char *const kTimeFrameOperatorName = "time_frame";
const char *const kTimeDisplayOperatorName = "time_display";
const char *const kViewMouseOperatorName = "view_mouse";
const char *const kGizmoMouseOperatorName = "gizmo_mouse";
const char *const kViewportKeyOperatorName = "viewport_key";
const char *const kTriggerActionOperatorName = "trigger_action";
const char *const kConsoleOperatorName = "console";
const char *const kCloseWindowOperatorName = "close_window";
const char *const kPlayOperatorName = "play";
const char *const kWindowKeyOperatorName = "window_key";
const char *const kWindowFocusOperatorName = "window_focus";
const char *const kPlayPauseOperatorName = "play_pause";
const char *const kPropertiesFieldOperatorName = "properties_field";
const char *const kDividerOperatorName = "divider";

namespace {

std::string the_screenshot_needs_a_path(const std::string &label) {
    return label + " needs path: a .png file to write the window into (an empty path writes nothing);"
                   " nothing was done";
}

OperatorResult capture_the_window(QWidget &window, const std::string &path, const std::string &label,
                                  const std::string &surface) {
    OperatorResult out;
    if (path.empty()) {
        out.refuse(the_screenshot_needs_a_path(label));
        return out;
    }
    ScreenshotRequest request;
    request.path = QString::fromStdString(path);
    request.label = QString::fromStdString(label);
    request.width = window.width();
    request.height = window.height();
    const ScreenshotOutcome shot = capture_screenshot(window, request);
    if (!shot.ok) {
        std::string why = shot.failure.toStdString();
        const std::string marker = "[FAIL] ";
        if (why.compare(0, marker.size(), marker) == 0)
            why.erase(0, marker.size());
        out.refuse(why + "; nothing was done");
        return out;
    }
    const long long bytes = static_cast<long long>(shot.bytes);
    const std::string size = std::to_string(shot.width) + "x" + std::to_string(shot.height);
    const std::string grab = std::to_string(shot.grab_width) + "x" + std::to_string(shot.grab_height);
    const std::string conclusion =
        label + ": the whole window in front of this session is written to " + path + " (" + std::to_string(bytes) +
        " bytes, sha256 " + shot.sha256.toStdString() + ", " + size +
        (shot.normalized ? "; the pixels grab() handed over are " + grab +
                               " and were resampled to this window's own size (normalized=true)"
                         : "; the pixels grab() handed over are already this window's own size"
                           " (normalized=false)") +
        ")";
    out.ok = true;
    out.log.assign(1, log_line(LogLevel::Ok, conclusion));
    out.data_json =
        std::string("{\"surface\":") + json::quote(surface) + ",\"has_window\":true,\"path\":" + json::quote(path) +
        ",\"bytes\":" + json::integer(bytes) + ",\"sha256\":" + json::quote(shot.sha256.toStdString()) +
        ",\"width\":" + json::integer(shot.width) + ",\"height\":" + json::integer(shot.height) +
        ",\"window_width\":" + json::integer(request.width) + ",\"window_height\":" + json::integer(request.height) +
        ",\"grab_width\":" + json::integer(shot.grab_width) + ",\"grab_height\":" + json::integer(shot.grab_height) +
        ",\"normalized\":" + (shot.normalized ? "true" : "false") + "}";
    return out;
}

std::string the_language_is_not_one_this_window_has(const std::string &label, const std::string &code) {
    return label + ": refusing: '" + code + "' is not a language this window has (it has " +
           i18n::language_codes_text(" / ") + "); nothing was done - the window keeps the language it is in";
}

//   抓窗口要一个路径，换语言要一个这一版有的语言码。算子自己那条上下文规则与它的实现问的是同一段。
//   换语言不要真窗口：语言目录住在这个程序里，不在那扇窗口里，所以离屏的那一次窗口探针照样换得动它。
bool needs_the_window(const std::string &name) { return name != kSetLanguageOperatorName; }

std::string the_windows_own_refusal(const ReadingContext *ctx, const std::string &name, const Params &params) {
    if (!needs_the_window(name)) {
        i18n::Language wanted = i18n::Language::English;
        const std::string code = param_text(params, "language");
        if (!i18n::language_named(code, &wanted)) {
            return the_language_is_not_one_this_window_has(name, code);
        }
        return {};
    }
    if (ctx == nullptr)
        return std::string(); // 框架那一位已经点过名了
    //  这一族要的是"真的窗口"（抓图 / 读窗口那几格要真像素），于是与"有没有窗口对象"分开问。
    if (the_window_of(*ctx) == nullptr || !has_a_real_window())
        return missing_context_reason(kNeedsWindow, name);
    if (name == kTheScreenshotOperatorName && param_text(params, "path").empty()) {
        return the_screenshot_needs_a_path(name);
    }
    return {};
}

OperatorResult run_the_windows_own_action(const std::string &name, const Params &params, ReadingContext &ctx) {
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
        out.log.assign(
            1, log_line(LogLevel::Ok, name + ": the window's language -> " + after + " (it was " + before +
                                          (before == after ? "; it was already that one, so nothing was redrawn"
                                                           : "; the window's own titles, menus, panel titles and action"
                                                             " texts were redrawn in place") +
                                          "; nothing was done to the session: not an edit, so no undo entry"
                                          " and not one byte of the project file)"));
        out.data_json = std::string("{\"surface\":") + json::quote(ctx.surface) +
                        ",\"has_window\":true,\"language\":" + json::quote(after) +
                        ",\"before\":" + json::quote(before) + ",\"changed\":" + (before == after ? "false" : "true") +
                        "}";
        //   换语言改的是这扇窗口，会话自己记下这一次调用（一次调用一行账的唯一判词在窗口那一处数它）。
        if (ctx.session != nullptr)
            ctx.session->note_what_this_call_did(kSetLanguageOperatorName, out);
        return out;
    }
    WindowSessionAccess *front = static_cast<WindowSessionAccess *>(ctx.host);
    MainWindow &window = *front->the_window_object();
    if (name == kTheWindowReadingOperatorName) {
        out.ok = true;
        out.log.assign(1, log_line(LogLevel::Ok, "the window in front of this session is real; ask the viewport for"
                                                 " its pixels"));
        //   这一格几何只有一份答案：控制端口的 window 块从这里取它的那两格（the_window_answer）。
        const TheWindowAnswer answer = the_window_answer(window, ctx.surface);
        out.data_json = answer.json;
        return out;
    }
    window.flush_the_picture_now();
    return capture_the_window(window, mmdm::param_text(params, "path"), name, ctx.surface);
}

Operator make_the_windows_own_operator(const char *name, const char *summary, std::vector<OperatorParam> params) {
    Operator op{name, {kWayInvoke, true, OperatorVisibility::Visible}};
    op.summary = summary;
    op.params = std::move(params);
    op.context_requirements = kNeedsWindow;
    op.rules_of_the_context = [the_name = std::string(name)](const Params &values, const InteractionContext *context) {
        return the_windows_own_refusal(context, the_name, values);
    };
    op.reads = [the_name = std::string(name)](const Params &values, ReadingContext &context) {
        return run_the_windows_own_action(the_name, values, context);
    };
    return op;
}

}
}

namespace gui {

MainWindow *the_window_of(const ReadingContext &ctx) {
    const WindowSessionAccess *front = static_cast<const WindowSessionAccess *>(ctx.host);
    return front == nullptr ? nullptr : front->the_window_object();
}

std::string the_window_is_missing(const InteractionContext *ctx, const std::string &name) {
    if (ctx == nullptr)
        return std::string(); // 框架那一位已经点过名了
    if (the_window_of(*ctx) == nullptr)
        return missing_context_reason(kNeedsWindow, name);
    return std::string();
}

namespace {

//  界面层那几条共用的那一份声明：要窗口、只走交互那一条路、语义那几格由两条工厂各自决定。
Operator the_window_operator(const char *name, const char *summary, std::vector<OperatorParam> params,
                             std::function<std::string(const Params &, const InteractionContext *)> refusal) {
    Operator op{name, {kWayInvoke, /*answer_carries_data=*/true, OperatorVisibility::Internal}};
    op.summary = summary;
    for (OperatorParam &spec : params) {
        spec.ways = kWayInvoke;
        op.params.push_back(std::move(spec));
    }
    op.context_requirements = kNeedsWindow;
    op.rules_of_the_context = std::move(refusal);
    return op;
}

}

Operator make_a_window_operator(const char *name, const char *summary, std::vector<OperatorParam> params,
                                std::function<std::string(const Params &, const InteractionContext *)> refusal,
                                std::function<OperatorResult(const Params &, InteractionContext &)> invoke) {
    Operator op = the_window_operator(name, summary, std::move(params), std::move(refusal));
    op.does = std::move(invoke);
    return op;
}

Operator make_a_window_reading(const char *name, const char *summary, std::vector<OperatorParam> params,
                               std::function<std::string(const Params &, const InteractionContext *)> refusal,
                               std::function<OperatorResult(const Params &, ReadingContext &)> answer) {
    Operator op = the_window_operator(name, summary, std::move(params), std::move(refusal));
    op.reads = std::move(answer);
    return op;
}

OperatorResult the_answer_of_the_inner_command(const AppOutcome &outcome, const std::string &surface) {
    OperatorResult answer;
    answer.ok = outcome.ok;
    if (!outcome.ok) {
        answer.refused = true;
        answer.refusal = outcome.message;
    }
    answer.log.assign(1, log_line(outcome.ok ? LogLevel::Ok : LogLevel::Fail, outcome.message));
    answer.data_json = std::string("{\"surface\":") + json::quote(surface) +
                       ",\"has_window\":true,\"landed\":" + json::quote(outcome.command) +
                       ",\"ok\":" + (outcome.ok ? "true" : "false") + "}";
    return answer;
}

}

std::vector<Operator> interface_layer_operators() {
    std::vector<Operator> ops = {
        gui::make_the_windows_own_operator(
            gui::kTheWindowReadingOperatorName,
            "what the window in front of this session shows; refused by name when there is none", {}),
        gui::make_the_windows_own_operator(gui::kTheScreenshotOperatorName,
                                           "write the whole window in front of this session as a PNG: screenshot(path)",
                                           {OperatorParam{"path", true, "where to write the PNG of the whole window",
                                                          "", ParamType::Text, kWayInvoke}}),
        gui::make_the_windows_own_operator(
            gui::kSetLanguageOperatorName,
            "put this window into one of the languages it has (the window's own titles, menus, panel"
            " titles and action texts are redrawn in place): set_language(language)",
            {OperatorParam{"language", /*required=*/true,
                           "which language to put this window into (the values cell lists the ones this"
                           " build has)",
                           gui::i18n::language_codes_text(","), ParamType::Text, kWayInvoke}}),
    };
    for (Operator &op : gui::interface_input_operators())
        ops.push_back(std::move(op));
    for (Operator &op : gui::interface_action_operators())
        ops.push_back(std::move(op));
    for (Operator &op : gui::interface_reading_operators())
        ops.push_back(std::move(op));
    return ops;
}

}
