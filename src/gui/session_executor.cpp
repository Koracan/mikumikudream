#include "gui/session_executor.h"

#include "gui/file_dialogs.h"
#include "gui/i18n.h"
#include "gui/interface_layer_operators.h"
#include "gui/screenshot.h"
#include "gui/shell.h"
#include "gui/usage_text.h"

#include <QtCore/QCoreApplication>
#include <QtCore/QElapsedTimer>
#include <QtCore/QEventLoop>
#include <QtCore/QString>
#include <QtCore/qglobal.h>
#include <QtGui/QGuiApplication>
#include <QtWidgets/QMainWindow>
#include <QtWidgets/QWidget>

#include <memory>
#include <string>
#include <vector>

#include "io/json_writer.h"
#include "session/session_state.h"

namespace mmdm {
namespace gui {
namespace {

std::string without_the_fail_mark(const std::string &text) {
    const std::string mark = "[FAIL] ";
    return text.compare(0, mark.size(), mark) == 0 ? text.substr(mark.size()) : text;
}

}

const char *const kSaveProjectScriptName = "save_project";
const char *const kAddModelScriptName = "add_model";

bool has_a_real_window() { return QGuiApplication::platformName() != QString::fromUtf8("offscreen"); }

//   翻面只有一处：会话自己的那一格取反，交给只说目标的算子。面板与物理的这一份和显示开关那一份并列。
std::string the_switched_panel(const session::AppSession &session, const std::string &panel_name) {
    session::AppPanel panel = session::AppPanel::Viewport;
    //   闭集外的名字在这里没有格可翻，交出去的空值由算子按名拒绝。
    if (!session::app_panel_from_name(panel_name, &panel))
        return std::string();
    const session::AppViewFlags views = session.views();
    const bool *cell = session::the_panel_cell(&views, panel);
    return cell != nullptr && *cell ? "off" : "on";
}

std::string the_switched_physics(session::AppSession &session) { return session.physics().stepper ? "off" : "on"; }

namespace {

//  这一跑的那一扇窗口（一跑只有一扇）：界面层问"这一次调用是哪一张前台在问"时落到它上面。
MainWindow *g_the_window = nullptr;

}

MainWindow *the_window_of_this_call() {
    if (mmdm::OperatorDoor::instance().the_surface_of_this_call().empty())
        return nullptr;
    return g_the_window;
}

void note_the_window(MainWindow &window) { g_the_window = &window; }

void forget_the_window(MainWindow &window) {
    if (g_the_window == &window)
        g_the_window = nullptr;
}

namespace {

std::string about_environment_lines() {
    return std::string("  Qt: build ") + QT_VERSION_STR + " / runtime " + qVersion() +
           " (dynamically linked: an end user can replace the Qt libraries)\n  platform: " +
           QGuiApplication::platformName().toStdString() + "\n";
}

}

session::HostFacts session_host_facts() {
    session::HostFacts facts;
    //   这一跑有一扇窗，而这一台平台上的那扇窗是不是真的画得出来：运行方式那三格由这两格推导，设备那一格
    //   兑现不了时由会话自己问、自己点名（窗口这一跑要的是 gpu）。
    facts.has_a_window = true;
    facts.real_window = has_a_real_window();
    facts.usage_text = []() { return usage_text(); };
    facts.about_environment_lines = []() { return about_environment_lines(); };
    facts.ask_a_path = &ask_file;
    return facts;
}

std::string not_implemented_text(const session::AppAction &action) {
    std::string number = std::to_string(action.ticket);
    if (number.size() < 2)
        number = "0" + number;
    const QString label = i18n::action_label(action.name);
    const QString what = i18n::action_tip(action.name);
    return label.toStdString() + ": this is not implemented yet (ticket " + number + ") - " + what.toStdString();
}

namespace {

struct AskedPath {
    bool answered = false;
    std::string path;
    std::string refusal;
    std::vector<std::string> notes;
    std::string source;
    bool from_queue = false;
};

AskedPath ask_for_a_path(session::AppSession &session, session::FileDialogKind kind) {
    const session::FileDialogResult answer = session.ask_the_user_for_a_path(kind);
    AskedPath out;
    if (!answer.report.empty())
        out.notes.push_back(answer.report);
    for (const std::string &note : answer.notes)
        out.notes.push_back(note);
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

const std::vector<BuiltinScriptDecl> &script_table() {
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
        {kAddModelScriptName, OperatorVisibility::Visible,
         "open a session when there is none, then append the model the person picks and make it the current one",
         "import mmdm\n"
         "import mmdm_gui\n"
         "\n"
         "# two steps: a model is appended into the scene a session holds, and a session is opened by its own\n"
         "# entry - so this row reads whether a session is there and opens one only when it is not.\n"
         "_cell = mmdm.invoke_operator('state')['data']\n"
         "if not _cell['has_session']:\n"
         "    mmdm.invoke_operator('new_project')\n"
         "_path = mmdm_gui.ask_path('open-model')\n"
         "_answer = mmdm.invoke_operator('add_model', path=_path)\n"
         "print(_answer['log'][0])\n"},
    };
    return table;
}

struct CollectedParams {
    bool ok = false;
    std::string refusal;
    mmdm::Params values;
    std::vector<std::string> notes;
    std::string source;
    bool from_queue = false;
};

//   四个显示开关此刻各是开是关，只有一处知道：会话那一份。菜单那一行翻的是它，不是写死的值。
std::string the_flipped_display_switch(const session::AppSession &session, const std::string &name) {
    const cpu_render::DisplayOptions &display = session.display_options();
    if (name == "gizmo")
        return display.gizmo ? "off" : "on";
    if (name == "grid")
        return display.grid ? "off" : "on";
    if (name == "axes")
        return display.axes ? "off" : "on";
    if (name == "overlay")
        return session.overlay() ? "off" : "on";
    return std::string();
}

CollectedParams params_of_the_row(session::AppSession &session, const session::AppAction &row) {
    CollectedParams out;
    //   The row's arguments are resolved in the order the table lists them, so the switch behind a panel
    //   reads the panel name this same row already resolved.
    std::string panel;
    for (const session::AppActionArg &arg : row.args) {
        std::string value;
        if (arg.from == session::AppArgFrom::Literal) {
            value = arg.value;
        } else if (arg.from == session::AppArgFrom::Frame) {
            value = std::to_string(session.state().frame);
        } else if (arg.from == session::AppArgFrom::DisplaySwitch) {
            value = the_flipped_display_switch(session, arg.name);
        } else if (arg.from == session::AppArgFrom::PanelSwitch) {
            value = the_switched_panel(session, panel);
        } else if (arg.from == session::AppArgFrom::PhysicsSwitch) {
            value = the_switched_physics(session);
        } else {
            session::FileDialogKind kind = session::FileDialogKind::OpenModel;
            if (std::string(row.command) == "open_motion")
                kind = session::FileDialogKind::OpenMotion;
            if (std::string(row.command) == "open_project")
                kind = session::FileDialogKind::OpenProject;
            if (std::string(row.command) == "export_baked_vmd")
                kind = session::FileDialogKind::ExportBakedVmd;
            const AskedPath asked = ask_for_a_path(session, kind);
            out.notes = asked.notes;
            out.source = asked.source;
            out.from_queue = asked.from_queue;
            if (!asked.answered) {
                out.refusal = asked.refusal;
                return out;
            }
            value = asked.path;
        }
        out.values[arg.name] = value;
        if (std::string(arg.name) == "panel")
            panel = value;
    }
    out.ok = true;
    return out;
}

session::AppOutcome refuse_the_click(session::AppSession &session, const session::AppAction &row,
                                     const std::string &reason) {
    session::AppOutcome outcome = session.note_refusal(row.command, row.name, reason);
    return outcome;
}

session::AppOutcome run_the_operator_row(session::AppSession &session, WindowSessionAccess &binding,
                                         const session::AppAction &row) {
    const CollectedParams args = params_of_the_row(session, row);
    if (!args.ok) {
        session::AppOutcome outcome = refuse_the_click(session, row, args.refusal);
        outcome.notes = args.notes;
        outcome.file_source = args.source;
        outcome.file_from_queue = args.from_queue;
        return outcome;
    }
    AskedFile asked;
    const bool asked_a_path = args.values.count("path") != 0;
    if (asked_a_path) {
        asked.path = args.values.at("path");
        asked.source = args.source;
        asked.from_queue = args.from_queue;
        asked.notes = args.notes;
    }
    return run_the_operator_call(session, binding, row.command, args.values, row.name, asked_a_path ? &asked : nullptr);
}

void fill_the_verdict_of_a_script(session::AppOutcome *outcome, const mmdm::ScriptReport &report) {
    outcome->ok = report.ran && !report.refused && report.exit_code == mmdm::exit_code_judged(true);
    outcome->status = outcome->ok ? "ok" : "refused";
    outcome->message = !report.refusal.empty()
                           ? report.refusal
                           : (report.problem.empty() ? mmdm::one_line(report.text) : report.problem);
}

session::AppOutcome run_the_script_row(session::AppSession &session, WindowSessionAccess &binding,
                                       const session::AppAction &row) {
    const long long carried_before = session.carried_evidence().generation;
    const mmdm::ScriptReport report = run_builtin_script(row.command, binding);
    session::AppOutcome outcome;
    outcome.command = row.command;
    outcome.action = row.name;
    fill_the_verdict_of_a_script(&outcome, report);
    //   这一步问过的路径与它来自哪一格由它内层那一次调用交出（与算子那一行走的是同一处取法）：
    //   窗口那一行"这个路径是谁给的"因此不因为它是一条脚本而缺席。
    const session::AppCarriedEvidence &carried = session.carried_evidence();
    if (carried.generation != carried_before) {
        outcome.file_path = carried.file_path;
        outcome.file_source = carried.file_source;
        outcome.file_from_queue = carried.file_from_queue;
    }
    outcome.state = session.state();
    outcome.views = session.views();
    //   一次拒绝也是这一跑里前端做的事：与算子那一行的 fold_the_answer 同一条规则。它不判"落了没有"，
    //   判的是这一行自己的结论；成功那一句由它内层那条算子给出。
    if (!outcome.ok) {
        outcome = refuse_the_click(session, row, outcome.message);
        outcome.state = session.state();
        outcome.views = session.views();
    }
    return outcome;
}

const std::vector<std::string> &quit_answers() {
    static const std::vector<std::string> answers = {"save", "discard", "cancel"};
    return answers;
}

const char *const kQuitQuestion = "Save before quitting?";

struct QuitStep {
    bool dirty = false;
    bool asked = false;
    std::string branch;
    std::string landed;
    bool closes = false;

    std::string report_line() const {
        return std::string("[QUIT] quit dirty=") + (dirty ? "1" : "0") + " asked=" + (asked ? "1" : "0") +
               " branch=" + (branch.empty() ? std::string("-") : branch) +
               " landed=" + (landed.empty() ? std::string("-") : landed) + " closes=" + (closes ? "1" : "0");
    }
    std::string sentence() const {
        if (branch == "cancel") {
            return "the person chose 'cancel': the window stays open and not one byte of the session was touched";
        }
        if (branch == "discard") {
            return "the person chose 'discard': the unsaved changes were left behind on purpose and the window closed";
        }
        return "there is nothing unsaved in this session (dirty=0), so the window closed without asking";
    }
};

session::AppOutcome quit_the_window(session::AppSession &session, WindowSessionAccess &binding,
                                    const session::AppAction &row) {
    const session::AppState state = session.state();
    QuitStep step;
    step.dirty = state.dirty;
    std::vector<std::string> notes;
    if (step.dirty) {
        const ChoiceAnswer answer = ask_a_question(kQuitQuestion, quit_answers(), &session.dialogs());
        notes = answer.report;
        if (!answer.answered) {
            step.branch = "-";
            session::AppOutcome outcome = session.note_refusal("quit", row.name, without_the_fail_mark(answer.error));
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
        session::AppOutcome outcome;
        outcome.command = "quit";
        outcome.action = row.name;
        step.landed = "script:" + std::string(kSaveProjectScriptName);
        const mmdm::ScriptReport report = run_builtin_script(kSaveProjectScriptName, binding);
        fill_the_verdict_of_a_script(&outcome, report);
        //  一次拒绝也是这一跑里前端做的事，与 run_the_script_row 同一条规则：成功那一句由它内层那条算子
        //  给出，失败时这一跑自己没有结论。
        if (!outcome.ok)
            outcome = refuse_the_click(session, row, outcome.message);
        step.closes = outcome.ok;
        outcome.window_closes = step.closes;
        outcome.state = session.state();
        outcome.views = session.views();
        outcome.notes = notes;
        outcome.notes.push_back(step.report_line());
        return outcome;
    }

    step.closes = step.branch != "cancel";
    session::AppOutcome outcome = session.note_quit(step.closes, step.sentence(), row.name);
    outcome.notes = notes;
    outcome.notes.push_back(step.report_line());
    return outcome;
}

struct WindowOwnCommand {
    const char *name;
    session::AppOutcome (*run)(session::AppSession &session, WindowSessionAccess &binding,
                               const session::AppAction &row);
};

session::AppOutcome do_help_usage(session::AppSession &session, WindowSessionAccess &, const session::AppAction &row) {
    return session.note_help_usage(row.name);
}
session::AppOutcome do_help_about(session::AppSession &session, WindowSessionAccess &, const session::AppAction &row) {
    return session.note_help_about(row.name);
}
session::AppOutcome do_quit(session::AppSession &session, WindowSessionAccess &binding, const session::AppAction &row) {
    return quit_the_window(session, binding, row);
}

const std::vector<WindowOwnCommand> &window_own_commands() {
    static const std::vector<WindowOwnCommand> table = {
        {"help_usage", do_help_usage},
        {"help_about", do_help_about},
        {"quit", do_quit},
    };
    return table;
}

const WindowOwnCommand *find_window_own_command(const std::string &name) {
    for (const WindowOwnCommand &row : window_own_commands()) {
        if (name == row.name)
            return &row;
    }
    return nullptr;
}

session::AppOutcome run_the_window_row(session::AppSession &session, WindowSessionAccess &binding,
                                       const session::AppAction &row) {
    const WindowOwnCommand *own = find_window_own_command(row.command);
    if (own != nullptr)
        return own->run(session, binding, row);
    return refuse_the_click(session, row,
                            "the menu row " + std::string(row.name) + " names the window's own command " +
                                std::string(row.command) +
                                " and this window does not implement it (that is a defect, not not-done)");
}

}

session::AppOutcome fold_the_answer(session::AppSession &session, const std::string &command, const std::string &action,
                                    mmdm::CallStatus status, const mmdm::OperatorResult &result,
                                    const std::string &problem) {
    if (status != mmdm::CallStatus::Ran) {
        session::AppOutcome outcome =
            session.note_refusal(command, action, problem.empty() ? session::one_line_verdict(result.log) : problem);
        return outcome;
    }
    session::AppOutcome outcome;
    outcome.command = command;
    outcome.action = action;
    outcome.ok = result.ok;
    outcome.status = result.ok ? "ok" : "refused";
    outcome.message = session::one_line_verdict(result.log);
    if (!result.ok && outcome.message.empty()) {
        outcome.message = command + ": the operator ran and judged it no; nothing was done";
    }
    outcome.state = session.state();
    outcome.views = session.views();
    return outcome;
}

session::AppOutcome run_the_operator_call(session::AppSession &session, WindowSessionAccess &binding,
                                          const std::string &name, const mmdm::Params &params,
                                          const std::string &action, const AskedFile *asked,
                                          mmdm::CallStatus *status_out) {
    const std::size_t write_back_before = session.last_write_back().generation;
    const long long carried_before = session.carried_evidence().generation;
    mmdm::OperatorResult result;
    std::string problem;
    const mmdm::CallStatus status =
        mmdm::OperatorDoor::instance().call(name, params, result, binding.borrow_interaction_context(name), &problem);
    if (status_out != nullptr)
        *status_out = status;
    session::AppOutcome outcome = fold_the_answer(session, name, action, status, result, problem);
    if (asked != nullptr) {
        outcome.notes = asked->notes;
        if (status == mmdm::CallStatus::Ran) {
            outcome.file_path = asked->path;
            outcome.file_source = asked->source;
            outcome.file_from_queue = asked->from_queue;
        }
    }
    if (status != mmdm::CallStatus::Ran)
        return outcome;
    const session::AppCarriedEvidence &carried = session.carried_evidence();
    if (carried.generation != carried_before) {
        //   算子回不了这一步的读数（答案只有文本与数据两半），所以它跟着世代号走这条既有的取法。
        outcome.view_nav = carried.view_nav;
        if (asked == nullptr) {
            outcome.file_path = carried.file_path;
            outcome.file_source = carried.file_source;
            outcome.file_from_queue = carried.file_from_queue;
        }
        outcome.notes.insert(outcome.notes.end(), carried.notes.begin(), carried.notes.end());
        outcome.product_summary = carried.product_summary;
        outcome.export_progress = carried.export_progress;
        outcome.log_line = carried.log_line;
        outcome.status = carried.status;
    }
    const session::AppWriteBack &write_back = session.last_write_back();
    if (write_back.generation != write_back_before) {
        outcome.edit_attempted = write_back.attempted;
        outcome.edit_wrote = write_back.wrote;
        outcome.edit_operator = write_back.operator_name;
        outcome.edit_has_translation = write_back.has_translation;
        outcome.edit_has_rotation = write_back.has_rotation;
    }
    return outcome;
}

bool the_row_is_checkable(const session::AppAction &row) {
    return std::string(row.command) == "set_preview" || std::string(row.command) == "switch_physics" ||
           std::string(row.command) == "render_display" || std::string(row.command) == "attach_view";
}

bool the_row_is_checked(session::AppSession &session, const session::AppAction &row) {
    const std::string command = row.command;
    if (command == "set_preview") {
        for (const session::AppActionArg &arg : row.args) {
            if (std::string(arg.name) == "name")
                return session.preview_cell() == arg.value;
        }
        return false;
    }
    if (command == "switch_physics")
        return session.physics().stepper;
    if (command == "attach_view")
        return session.view_attached();
    if (command == "render_display") {
        const cpu_render::DisplayOptions &display = session.display_options();
        for (const session::AppActionArg &arg : row.args) {
            const std::string name = arg.name;
            if (name == "gizmo")
                return display.gizmo;
            if (name == "grid")
                return display.grid;
            if (name == "axes")
                return display.axes;
            if (name == "overlay")
                return session.overlay();
        }
        return false;
    }
    return false;
}

//  菜单项此刻能不能按：撤销 / 重做读的是撤销栈自己的两格（游标与深度），其余读它的落点还在不在。
//  菜单栏那一行与结构视图右键菜单那一项都问这一处，所以两处不会一处灰、一处能按。
bool the_row_can_act(const session::AppState &state, const session::AppAction &row) {
    const std::string command = row.command;
    if (command == "undo")
        return state.undo_cursor > 0;
    if (command == "redo")
        return state.undo_cursor < state.undo_depth;
    return the_landing_is_there(row);
}

bool the_landing_is_there(const session::AppAction &row) {
    switch (row.landing) {
    case session::AppActionLanding::Operator:
        return Registry::instance().find(row.command) != nullptr;
    case session::AppActionLanding::Script:
        return find_builtin_script(row.command) != nullptr;
    case session::AppActionLanding::Window:
        return find_window_own_command(row.command) != nullptr;
    }
    return false;
}

const std::vector<BuiltinScriptDecl> &builtin_scripts() { return script_table(); }

const BuiltinScriptDecl *find_builtin_script(const std::string &name) {
    for (const BuiltinScriptDecl &script : script_table()) {
        if (script.name == name)
            return &script;
    }
    return nullptr;
}

mmdm::ScriptReport run_builtin_script(const std::string &name, WindowSessionAccess &binding) {
    const BuiltinScriptDecl *script = find_builtin_script(name);
    mmdm::ScriptReport report;
    if (script == nullptr) {
        report.refused = true;
        report.exit_code = mmdm::exit_code_refused();
        report.refusal = "no built-in script has the name " + name + "; nothing was done";
        report.text = report.refusal;
        return report;
    }
    //   这一段跑在别人那一层里（脚本经菜单项落回一条内置脚本时就是如此）：跑完要把外面那一次的绑定
    //   还回去，否则外面接着调算子时"谁在问"就丢了，那些算子会当场说没有窗口。
    mmdm::SessionAccess *outer = mmdm::bound_session_access();
    mmdm::set_session_access(&binding);
    {
        //   一段脚本是一个最外层作用域：里面那几条算子都不自己开火，跑完这一段才收敛一次（自己不说它干了什么，
        //   由跑在里面的调用说）。
        const mmdm::OperatorDoor::ScriptScope the_scope(binding.the_session());
        report = binding.script_interpreter().run(script->source);
    }
    mmdm::set_session_access(outer);
    return report;
}

session::AppOutcome run_menu_action(session::AppSession &session, WindowSessionAccess &binding,
                                    const session::AppAction &row) {
    if (row.ticket != 0) {
        return refuse_the_click(session, row, gui::not_implemented_text(row));
    }
    switch (row.landing) {
    case session::AppActionLanding::Operator:
        return run_the_operator_row(session, binding, row);
    case session::AppActionLanding::Script:
        return run_the_script_row(session, binding, row);
    case session::AppActionLanding::Window:
        return run_the_window_row(session, binding, row);
    }
    return refuse_the_click(session, row, "the menu row " + std::string(row.name) + " declares no landing");
}

WindowSessionAccess::WindowSessionAccess(session::AppSession &session, MainWindow *window, bool real_window,
                                         std::string surface)
    : window_(window), real_window_(real_window), session_(session), surface_(std::move(surface)),
      borrow_(session, surface_) {}

mmdm::InteractionContext &WindowSessionAccess::borrow_interaction_context(const std::string &operator_name) {
    //  这一次调用的现场就是这扇窗口此刻画视口的那一对像素：借条构造那一处是它唯一的读者，
    //  于是没有谁再"调用前先同步一次尺寸"。
    return borrow_.borrow(operator_name, window_ != nullptr ? window_->the_viewport_site() : ViewportSite());
}

void WindowSessionAccess::set_the_borrowed_surface(const std::string &surface) { borrow_.set_surface(surface); }

void WindowSessionAccess::restore_the_borrowed_surface() { borrow_.set_surface(surface_); }

mmdm::ScriptInterpreter &WindowSessionAccess::script_interpreter() {
    if (scripts_ == nullptr)
        scripts_ = std::make_unique<mmdm::ScriptInterpreter>();
    return *scripts_;
}

mmdm::UiAskAnswer WindowSessionAccess::ask_choice(const std::string &question,
                                                  const std::vector<std::string> &options) {
    mmdm::UiAskAnswer out;
    const ChoiceAnswer answer = ask_a_question(question, options, &session_.dialogs());
    out.report = answer.report;
    if (!answer.answered) {
        out.refused = true;
        out.refusal = answer.error;
        return out;
    }
    out.answer = answer.option;
    return out;
}

mmdm::UiAskAnswer WindowSessionAccess::ask_path(const std::string &kind) {
    mmdm::UiAskAnswer out;
    session::FileDialogKind dialog_kind = session::FileDialogKind::OpenModel;
    if (!find_file_dialog_kind(kind, &dialog_kind)) {
        out.refused = true;
        out.refusal = "mmdm_gui.ask_path: no file dialog kind is named '" + kind +
                      "' (it declares: " + session::declared_file_dialog_kinds() + "); nothing was done";
        return out;
    }
    const session::FileDialogResult answer = session_.ask_the_user_for_a_path(dialog_kind);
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

session::AppOutcome WindowSessionAccess::note(const std::string &code, const mmdm::ScriptReport &report) {
    const mmdm::ScriptRecordLine line = mmdm::script_record_line(code, report);
    return session_.note_console(line.code, line.verdict, line.judged_yes);
}

}
}
