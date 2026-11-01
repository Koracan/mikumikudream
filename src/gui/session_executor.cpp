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

namespace {

//  这一次调用是哪一张前台在问：只在一条调用跑着的时候成立，没有窗口的前台留下的就是空。
WindowSessionAccess *g_the_front_end = nullptr;

class TheFrontEndOfThisCall {
  public:
    explicit TheFrontEndOfThisCall(WindowSessionAccess *front) : previous_(g_the_front_end) { g_the_front_end = front; }
    ~TheFrontEndOfThisCall() { g_the_front_end = previous_; }
    TheFrontEndOfThisCall(const TheFrontEndOfThisCall &) = delete;
    TheFrontEndOfThisCall &operator=(const TheFrontEndOfThisCall &) = delete;

  private:
    WindowSessionAccess *previous_ = nullptr;
};

}

MainWindow *the_window_of_this_call() {
    WindowSessionAccess *front = g_the_front_end;
    return front == nullptr ? nullptr : front->the_window_object();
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
    if (name == "bones")
        return session.bones() ? "off" : "on";
    return std::string();
}

CollectedParams params_of_the_row(session::AppSession &session, const session::AppAction &row) {
    CollectedParams out;
    for (const session::AppActionArg &arg : row.args) {
        std::string value;
        if (arg.from == session::AppArgFrom::Literal) {
            value = arg.value;
        } else if (arg.from == session::AppArgFrom::Frame) {
            value = std::to_string(session.state().frame);
        } else if (arg.from == session::AppArgFrom::DisplaySwitch) {
            value = the_flipped_display_switch(session, arg.name);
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
    const mmdm::CallStatus status = binding.run_the_operator(name, params, result, &problem);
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
    return std::string(row.command) == "set_preview" || std::string(row.command) == "toggle_physics" ||
           std::string(row.command) == "render_display";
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
    if (command == "toggle_physics")
        return session.physics().stepper;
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
            if (name == "bones")
                return session.bones();
        }
        return false;
    }
    return false;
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
    //   一段脚本是一个最外层作用域：里面那几条算子都不自己开火，跑完这一段才收敛一次（自己不说它干了什么，
    //   由跑在里面的调用说）。
    const unsigned the_scope = binding.begin_a_scope(false);
    report = binding.script_interpreter().run(script->source);
    mmdm::set_session_access(outer);
    binding.end_a_scope(the_scope, false);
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

namespace {

//  观察口只交出副本：读的人拿去拼它自己那一步，改不动这一次调用交出去的答案。
void tell_the_call_observer(const WindowCallObserver &observer, const std::string &operator_name,
                            const mmdm::Params &params, mmdm::CallStatus status, const mmdm::OperatorResult &result,
                            const std::string *problem, long long carried_before, std::size_t write_back_before,
                            long long op_ms, bool the_inner_answer_landed) {
    if (!observer)
        return;
    WindowCallObservation observation;
    observation.operator_name = operator_name;
    observation.params = params;
    observation.status = status;
    observation.result = result;
    observation.problem = problem != nullptr ? *problem : std::string();
    observation.carried_generation_before = carried_before;
    observation.write_back_generation_before = write_back_before;
    observation.op_ms = op_ms;
    observation.the_inner_answer_landed = the_inner_answer_landed;
    observer(observation);
}

}

//  一层手势只是开与收两个动作，握住的那一份不留在这一边：一次调用可以把整份会话换掉（打开一份工程、
//  开一份空工程都是），那时候手里那份撤销栈已经不在，收的时候要问的是"现在这一份"。
void WindowSessionAccess::begin_an_edit_gesture(const std::string &operator_name) {
    gesture_open_ = false;
    mmdm::session::TimelineSession *timeline = session_.timeline_session();
    if (timeline == nullptr)
        return;
    timeline->undo_stack().begin_gesture("python: " + operator_name);
    gesture_open_ = true;
}

void WindowSessionAccess::end_an_edit_gesture() {
    if (!gesture_open_)
        return;
    gesture_open_ = false;
    mmdm::session::TimelineSession *timeline = session_.timeline_session();
    if (timeline != nullptr)
        timeline->undo_stack().end_gesture();
}

unsigned WindowSessionAccess::begin_a_scope(bool it_is_a_call) {
    //   深度记在窗口上（一扇窗口里不止一个实例，内层那一次调用走的是另一个实例）；没有窗口的宿主退回自己的
    //   计数器。一层算子调用就是一层；一段脚本只在它自己是最外层时借一层（跑在别人那一层里时它是透明的，
    //   里面的调用仍旧算那一次调用自己的）。
    if (window_ == nullptr) {
        const unsigned depth = calls_in_flight_;
        if (it_is_a_call || depth == 0)
            ++calls_in_flight_;
        return depth;
    }
    const unsigned depth = static_cast<unsigned>(window_->the_call_depth());
    if (!it_is_a_call && depth != 0)
        return depth;
    window_->set_the_call_depth(static_cast<int>(depth) + 1);
    if (depth == 0)
        window_->forget_a_doing_call_ran_inside();
    return depth;
}

void WindowSessionAccess::end_a_scope(unsigned the_depth_it_took, bool it_did_something) {
    if (window_ == nullptr) {
        calls_in_flight_ = the_depth_it_took;
        return;
    }
    window_->set_the_call_depth(static_cast<int>(the_depth_it_took));
    if (the_depth_it_took > 0) {
        //   内层那一次只报"我做了事"，由外面那一段作用域收尾时一次性兑现。
        if (it_did_something)
            window_->note_a_doing_call_ran_inside();
        return;
    }
    //   跟上只有这一处开火：最外层作用域（一条算子调用、一段脚本）跑完、判词也落定之后。做一次的那一次改的是
    //   会话，控件与画面在这一次收敛里一起到齐；读数什么都没改，窗口不为它做一次跟上。
    const bool something_was_done = it_did_something || window_->a_doing_call_ran_inside();
    window_->forget_a_doing_call_ran_inside();
    if (something_was_done || window_->the_progress_cell_is_lit())
        window_->catch_up_to_the_session();
}

mmdm::CallStatus WindowSessionAccess::run_the_operator(const std::string &operator_name, const mmdm::Params &params,
                                                       mmdm::OperatorResult &out, std::string *problem) {
    //   "最外层"按窗口算，不按实例算：一扇窗口里不止一个 WindowSessionAccess（窗口自己、控制台、控制端口、
    //   探针/脚本），按实例算会让一次用户级调用各自算一次最外层 —— 缝会跑多遍。没有窗口的宿主退回自己的计数器。
    const TheFrontEndOfThisCall the_caller(this);
    const unsigned depth_before = begin_a_scope(true);
    const bool the_outermost_call = depth_before == 0;
    const long long carried_before = session_.carried_evidence().generation;
    const std::size_t write_back_before = session_.last_write_back().generation;
    const bool told = the_outermost_call && call_observer_ != nullptr;
    //  “这一次交了没交”要从零量：上一次的那一个不能算在这一次身上。
    if (the_outermost_call && window_ != nullptr)
        window_->forget_the_inner_answer();
    //  最外层调用开始的那一拍：要"这一次调用期间"量出来的读数得从这里起表，收尾那一拍已经晚了一步。
    if (the_outermost_call && call_prepare_)
        call_prepare_(operator_name);
    QElapsedTimer call_clock;
    if (told)
        call_clock.start();
    const mmdm::CallStatus status = mmdm::SessionAccess::run_the_operator(operator_name, params, out, problem);
    const mmdm::Operator *op = mmdm::Registry::instance().find(operator_name);
    if (window_ != nullptr)
        window_->set_the_call_depth(static_cast<int>(depth_before));
    end_a_scope(depth_before, status == mmdm::CallStatus::Ran && op != nullptr && !op->readonly());
    const bool the_inner_answer_landed =
        the_outermost_call && window_ != nullptr && window_->the_inner_command_landed();
    if (told)
        tell_the_call_observer(call_observer_, operator_name, params, status, out, problem, carried_before,
                               write_back_before, call_clock.elapsed(), the_inner_answer_landed);
    return status;
}

mmdm::InteractionContext &WindowSessionAccess::borrow_interaction_context(const std::string &operator_name) {
    //  这一次调用的现场就是这扇窗口此刻画视口的那一对像素：借条构造那一处是它唯一的读者，
    //  于是没有谁再"调用前先同步一次尺寸"。
    return borrow_.borrow(operator_name, window_ != nullptr ? window_->the_viewport_site() : ViewportSite());
}

void WindowSessionAccess::set_the_borrowed_surface(const std::string &surface) { borrow_.set_surface(surface); }

void WindowSessionAccess::restore_the_borrowed_surface() { borrow_.set_surface(surface_); }

void WindowSessionAccess::set_call_observer(WindowCallObserver observer) { call_observer_ = std::move(observer); }

void WindowSessionAccess::set_call_prepare(WindowCallPrepare prepare) { call_prepare_ = std::move(prepare); }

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
