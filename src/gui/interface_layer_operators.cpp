#include "operators/interface_layer_operators.h"
#include "core/log_line.h"

#include "gui/interface_layer_operators.h"
#include "gui/i18n.h"
#include "gui/interface_reading_operators.h"

#include "gui/file_dialogs.h" // ask_file：问一次路径只有那一份实现（队列、真对话框与它的检查都在那里）
#include "gui/interface_action_operators.h"
#include "gui/interface_input_operators.h"
#include "gui/i18n.h"             // 语言目录与 set_language：换语言只有那一份实现
#include "gui/screenshot.h"       // capture_screenshot：抓取只有那一份实现
#include "gui/session_executor.h" // WindowSessionLender：这一次调用是哪一张前台在问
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
const char *const kAskPathOperatorName = "ask_path";
const char *const kAskChoiceOperatorName = "ask_choice";
const char *const kSetLanguageOperatorName = "set_language";
const char *const kHelpUsageOperatorName = "help_usage";
const char *const kHelpAboutOperatorName = "help_about";

const char *const kStructureRowOperatorName = "structure_row";
const char *const kStructureMenuOperatorName = "structure_menu";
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

std::string the_language_is_not_one_this_window_has(const std::string &label, const std::string &code) {
    return label + ": refusing: '" + code + "' is not a language this window has (it has " +
           i18n::language_codes_text(" / ") + "); nothing was done - the window keeps the language it is in";
}

std::string the_ask_path_kind_refusal(const std::string &name, const std::string &kind) {
    return name + ": there is no file dialog kind named '" + kind +
           "' (this build declares: " + session::declared_file_dialog_kinds() + "); nothing was done";
}

std::string the_ask_choice_has_no_answer(const std::string &name) {
    return name + ": there is no answer to choose from (the parameter --options names none), so this question cannot be"
                  " asked and nothing was done";
}

OperatorResult the_missing_window(const std::string &name) {
    OperatorResult out;
    out.refuse(missing_window_reason(name));
    return out;
}

}

OperatorResult MainWindow::capture_a_shot(const std::string &name, const std::string &path,
                                          const std::string &surface) {
    OperatorResult out;
    if (path.empty()) {
        out.refuse(the_screenshot_needs_a_path(name));
        return out;
    }
    ScreenshotRequest request;
    request.path = QString::fromStdString(path);
    request.label = QString::fromStdString(name);
    request.width = width();
    request.height = height();
    const ScreenshotOutcome shot = capture_screenshot(*this, request);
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
        name + ": the whole window in front of this session is written to " + path + " (" + std::to_string(bytes) +
        " bytes, sha256 " + shot.sha256.toStdString() + ", " + size +
        (shot.normalized ? "; the pixels grab() handed over are " + grab +
                               " and were resampled to this window's own size (normalized=true)"
                         : "; the pixels grab() handed over are already this window's own size"
                           " (normalized=false)") +
        "; colors=" + std::to_string(shot.colors) + " nonblank=" + (shot.nonblank ? "true" : "false") + ")";
    out.ok = true;
    out.log.assign(1, log_line(LogLevel::Ok, conclusion));
    out.data_json =
        std::string("{\"surface\":") + json::quote(surface) + ",\"has_window\":true,\"path\":" + json::quote(path) +
        ",\"bytes\":" + json::integer(bytes) + ",\"sha256\":" + json::quote(shot.sha256.toStdString()) +
        ",\"width\":" + json::integer(shot.width) + ",\"height\":" + json::integer(shot.height) +
        ",\"window_width\":" + json::integer(request.width) + ",\"window_height\":" + json::integer(request.height) +
        ",\"grab_width\":" + json::integer(shot.grab_width) + ",\"grab_height\":" + json::integer(shot.grab_height) +
        ",\"normalized\":" + (shot.normalized ? "true" : "false") + ",\"colors\":" + json::integer(shot.colors) +
        ",\"nonblank\":" + (shot.nonblank ? "true" : "false") + "}";
    return out;
}

//  问一句：那两条问人算子问的是同一件事，问的是一格路径还是一格选项由名字说。
OperatorResult MainWindow::ask_the_person(const std::string &name, const TheQuestion &question,
                                          const std::string &surface) {
    OperatorResult out;
    if (name == kAskPathOperatorName) {
        session::FileDialogKind kind = session::FileDialogKind::OpenModel;
        if (!session::find_file_dialog_kind(question.dialog_kind, &kind)) {
            out.refuse(the_ask_path_kind_refusal(name, question.dialog_kind));
            return out;
        }
        const session::FileDialogResult answer =
            ask_file(session::file_dialog_request(kind), &host_.file_dialog_answers());
        if (!answer.answered) {
            std::string why = answer.error;
            const std::string marker = "[FAIL] ";
            if (why.compare(0, marker.size(), marker) == 0)
                why.erase(0, marker.size());
            out.refuse(why);
            if (!answer.report.empty())
                out.log.push_back(answer.report);
            return out;
        }
        out.ok = true;
        std::string line = name + ": " + session::file_dialog_kind_name(kind) + " -> '" + answer.path + "'";
        line += answer.from_queue ? " (from the answers this run was driven with)" : " (from the window's own dialog)";
        out.log.assign(1, log_line(LogLevel::Ok, line));
        out.log.push_back(answer.report);
        out.log.insert(out.log.end(), answer.notes.begin(), answer.notes.end());
        out.data_json = std::string("{\"surface\":") + json::quote(surface) +
                        ",\"has_window\":true,\"kind\":" + json::quote(session::file_dialog_kind_name(kind)) +
                        ",\"path\":" + json::quote(answer.path) + ",\"source\":" + json::quote(answer.source) +
                        ",\"from_queue\":" + (answer.from_queue ? "true" : "false") + "}";
        return out;
    }
    if (question.answers.empty()) {
        out.refuse(the_ask_choice_has_no_answer(name));
        return out;
    }
    const ChoiceAnswer answer = ask_a_question(question.question, question.answers, &host_.file_dialog_answers());
    if (!answer.answered) {
        std::string why = answer.error;
        const std::string marker = "[FAIL] ";
        if (why.compare(0, marker.size(), marker) == 0)
            why.erase(0, marker.size());
        out.refuse(why);
        out.log.insert(out.log.end(), answer.report.begin(), answer.report.end());
        return out;
    }
    out.ok = true;
    out.log.assign(1, log_line(LogLevel::Ok, name + ": '" + question.question + "' -> '" + answer.option + "'"));
    out.log.insert(out.log.end(), answer.report.begin(), answer.report.end());
    out.data_json = std::string("{\"surface\":") + json::quote(surface) +
                    ",\"has_window\":true,\"option\":" + json::quote(answer.option) + "}";
    return out;
}

namespace {

//   抓窗口要一个路径，换语言要一个这一版有的语言码。算子自己那条上下文规则与它的实现问的是同一段。
//   换语言不要真窗口：语言目录住在这个程序里，不在那扇窗口里，所以离屏的那一次窗口探针照样换得动它。
bool needs_the_window(const std::string &name) { return name != kSetLanguageOperatorName; }

std::string the_windows_own_refusal(const std::string &name, const Params &params) {
    if (!needs_the_window(name)) {
        i18n::Language wanted = i18n::Language::English;
        const std::string code = param_text(params, "language");
        if (!i18n::language_named(code, &wanted)) {
            return the_language_is_not_one_this_window_has(name, code);
        }
        return {};
    }
    //  这一族要的是"真的窗口"（抓图 / 读窗口那几格要真像素），于是与"有没有窗口对象"分开问。
    if (the_window_of_this_call() == nullptr || !has_a_real_window())
        return missing_window_reason(name);
    if (name == kTheScreenshotOperatorName && param_text(params, "path").empty()) {
        return the_screenshot_needs_a_path(name);
    }
    return {};
}

OperatorResult run_the_windows_own_action(const std::string &name, const Params &params, const ReadingContext &ctx) {
    OperatorResult out;
    const std::string early = the_windows_own_refusal(name, params);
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
        return out;
    }
    MainWindow *window = the_window_of_this_call();
    if (name == kTheWindowReadingOperatorName) {
        out.ok = true;
        out.log.assign(1, log_line(LogLevel::Ok, "the window in front of this session is real; ask the viewport for"
                                                 " its pixels"));
        //   这一格几何只有一份答案：控制端口的 window 块从这里取它的那两格（the_window_answer）。
        const TheWindowAnswer answer = the_window_answer(*window, ctx.surface);
        out.data_json = answer.json;
        return out;
    }
    //   抓窗口只抓此刻这一张：不走一拍、不泵事件循环。要新画面的人在脚本里先调 beat_viewport。
    return window->capture_a_shot(name, mmdm::param_text(params, "path"), ctx.surface);
}

std::vector<std::string> the_answers_of_this_question(const std::string &declared) {
    std::vector<std::string> options;
    std::size_t start = 0;
    while (start <= declared.size()) {
        const std::size_t comma = declared.find(',', start);
        const std::string piece =
            declared.substr(start, comma == std::string::npos ? std::string::npos : comma - start);
        const std::size_t first = piece.find_first_not_of(" \t");
        const std::size_t last = piece.find_last_not_of(" \t");
        if (first != std::string::npos)
            options.push_back(piece.substr(first, last - first + 1));
        if (comma == std::string::npos)
            break;
        start = comma + 1;
    }
    return options;
}

Operator make_the_windows_own_operator(const char *name, Writes writes, const char *summary,
                                       std::vector<OperatorParam> params) {
    Operator op{name, {AnswerShape::Text, OperatorVisibility::Visible, writes}};
    op.summary = summary;
    op.params = std::move(params);
    op.refuses = [the_name = std::string(name)](const Params &values, const ReadingContext &) {
        return the_windows_own_refusal(the_name, values);
    };
    op.set_the_implementation([the_name = std::string(name)](const Params &values, const ReadingContext &context) {
        return run_the_windows_own_action(the_name, values, context);
    });
    return op;
}

}
}

namespace gui {

std::string missing_window_reason(const std::string &operator_name) {
    return operator_name +
           ": refusing: this entry needs a window to run in and this call is made by a front end with no window"
           " layer at all, so nothing was done";
}

std::string the_window_is_missing(const std::string &name) {
    if (the_window_of_this_call() == nullptr)
        return missing_window_reason(name);
    return std::string();
}

namespace {

//  界面层那几条共用的那一份声明：只走交互那一条路、语义那几格由两条工厂各自决定。
Operator the_window_operator(const char *name, Writes writes, const char *summary, std::vector<OperatorParam> params,
                             std::function<std::string(const Params &, const ReadingContext &)> refusal,
                             OperatorVisibility visibility) {
    Operator op{name, {AnswerShape::Text, visibility, writes}};
    op.summary = summary;
    for (OperatorParam &spec : params)
        op.params.push_back(std::move(spec));
    op.refuses = std::move(refusal);
    return op;
}

}

Operator make_a_window_operator(const char *name, Writes writes, const char *summary, std::vector<OperatorParam> params,
                                std::function<std::string(const Params &, const ReadingContext &)> refusal,
                                std::function<OperatorResult(const Params &, WritingContext &)> invoke) {
    Operator op =
        the_window_operator(name, writes, summary, std::move(params), std::move(refusal), OperatorVisibility::Internal);
    op.set_the_implementation(std::move(invoke));
    return op;
}

Operator make_a_window_reading(const char *name, Writes writes, const char *summary, std::vector<OperatorParam> params,
                               std::function<std::string(const Params &, const ReadingContext &)> refusal,
                               std::function<OperatorResult(const Params &, const ReadingContext &)> answer,
                               OperatorVisibility visibility) {
    Operator op = the_window_operator(name, writes, summary, std::move(params), std::move(refusal), visibility);
    op.set_the_implementation(std::move(answer));
    return op;
}

OperatorResult the_answer_of_the_inner_command(const session::AppOutcome &outcome, const std::string &surface) {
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
    //  内层那条命令留下的那一份跟着答案走：路径、那一步的手势、写回的那一笔都是这条答案自己的记录。
    answer.record = std::make_shared<const session::AppOutcome>(outcome);
    return answer;
}

OperatorResult the_landed_answer(MainWindow &window, const std::string &name) {
    return the_answer_of_the_inner_command(window.the_inner_answer_landed(), name);
}

OperatorResult the_refusal(MainWindow &window, session::AppOutcome outcome, const std::string &name) {
    return the_answer_of_the_inner_command(window.land_the_inner_answer(std::move(outcome)), name);
}

}

std::vector<Operator> interface_layer_operators() {
    std::vector<Operator> ops = {
        gui::make_the_windows_own_operator(
            gui::kTheWindowReadingOperatorName, kWritesNothing,
            "what the window in front of this session shows; refused by name when there is none", {}),
        gui::make_the_windows_own_operator(
            gui::kTheScreenshotOperatorName, kWritesNothing,
            "write the whole window in front of this session as a PNG: screenshot(path)",
            {OperatorParam{"path", true, "where to write the PNG of the whole window", "", ParamType::Text}}),
        gui::make_a_window_reading(
            gui::kAskPathOperatorName, kWritesNothing,
            "ask the person for one path the way the window's own file dialog does: ask_path(kind)",
            {OperatorParam{"kind", /*required=*/true,
                           "which kind of file dialog to ask for (this build declares the kinds listed here)",
                           session::declared_file_dialog_kinds(","), ParamType::Text}},
            {},
            [](const Params &values, const ReadingContext &context) {
                gui::MainWindow *window = gui::the_window_of_this_call();
                if (window == nullptr)
                    return gui::the_missing_window(gui::kAskPathOperatorName);
                gui::TheQuestion question;
                question.dialog_kind = param_text(values, "kind");
                return window->ask_the_person(gui::kAskPathOperatorName, question, context.surface);
            },
            OperatorVisibility::Internal),
        gui::make_a_window_reading(
            gui::kAskChoiceOperatorName, kWritesNothing,
            "ask the person one question out of the answers you name and wait for the answer:"
            " ask_choice(question, options)",
            {OperatorParam{"question", /*required=*/true, "the question to put to the person", "", ParamType::Text},
             OperatorParam{"options", /*required=*/true,
                           "the answers this question takes, separated by commas (an empty list names no answer at"
                           " all, and a question with no answer is refused)",
                           "", ParamType::Text}},
            {},
            [](const Params &values, const ReadingContext &context) {
                gui::MainWindow *window = gui::the_window_of_this_call();
                if (window == nullptr)
                    return gui::the_missing_window(gui::kAskChoiceOperatorName);
                gui::TheQuestion question;
                question.question = param_text(values, "question");
                question.answers = gui::the_answers_of_this_question(param_text(values, "options"));
                if (question.answers.empty()) {
                    OperatorResult out;
                    out.refuse(gui::the_ask_choice_has_no_answer(gui::kAskChoiceOperatorName));
                    return out;
                }
                return window->ask_the_person(gui::kAskChoiceOperatorName, question, context.surface);
            },
            OperatorVisibility::Internal),
        gui::make_the_windows_own_operator(
            gui::kSetLanguageOperatorName, kWritesNothing,
            "put this window into one of the languages it has (the window's own titles, menus, panel"
            " titles and action texts are redrawn in place): set_language(language)",
            {OperatorParam{"language", /*required=*/true,
                           "which language to put this window into (the values cell lists the ones this"
                           " build has)",
                           gui::i18n::language_codes_text(","), ParamType::Text}}),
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
