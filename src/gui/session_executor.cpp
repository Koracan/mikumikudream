#include "gui/session_executor.h"

#include "control/host.h"
#include "core/app_paths.h"
#include "gui/file_dialogs.h"
#include "gui/i18n.h"
#include "gui/interface_layer_operators.h"
#include "gui/interface_reading_operators.h"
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
#include "operators/interaction_context.h"
#include "runtime/data_dirs.h"
#include "session/session_state.h"
#include "session/session_state_json.h"

namespace mmdm {
namespace gui {
namespace {

//  这一跑的那一扇窗口（一跑只有一扇）：宿主与借条上都不再带它，界面层自己记着这一格。
MainWindow *g_the_window = nullptr;

std::string without_the_fail_mark(const std::string &text) {
    const std::string mark = "[FAIL] ";
    return text.compare(0, mark.size(), mark) == 0 ? text.substr(mark.size()) : text;
}

}

bool has_a_real_window() { return QGuiApplication::platformName() != QString::fromUtf8("offscreen"); }

MainWindow *the_window_of_this_call() { return g_the_window; }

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
    facts.ask_a_path = [](const session::FileDialogRequest &request) {
        return ask_file(request, &mmdm::SessionHost::the_one(mmdm::session::HostFacts()).file_dialog_answers());
    };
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

//  问一个路径是宿主的半件事：答案队列住在宿主面，窗口那一侧的对话框就是它的读者。
AskedPath ask_for_a_path(mmdm::SessionHost &host, session::FileDialogKind kind) {
    const session::FileDialogResult answer = ask_file(session::file_dialog_request(kind), &host.file_dialog_answers());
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

//  一个菜单行指向的脚本是数据根下的一条相对路径（绝对路径是用户自己的脚本，走控制台或命令行）；
//  数据根在一跑里不变，所以这里问一次就够。
const std::string &the_data_root() {
    static const std::string root = mmdm::resolve_data_dirs().root;
    return root;
}

bool a_path_under_the_data_root(const std::string &path) {
    if (path.empty() || path[0] == '/' || path[0] == '\\')
        return false;
    return !(path.size() > 1 && path[1] == ':');
}

std::string the_script_file(const std::string &path_under_the_data_root) {
    if (!a_path_under_the_data_root(path_under_the_data_root))
        return std::string();
    const std::string &root = the_data_root();
    if (root.empty())
        return std::string();
    return root + "/" + path_under_the_data_root;
}

struct CollectedParams {
    bool ok = false;
    std::string refusal;
    mmdm::Params values;
    std::vector<std::string> notes;
    std::string source;
    bool from_queue = false;
};

//   翻面只有一处：那一格取反，交给只说目标的算子。面板、物理与显示开关三份各读各的答案。
std::string the_switched_panel(const SwitchCells &panels, const std::string &panel_name) {
    session::AppPanel panel = session::AppPanel::Viewport;
    //   闭集外的名字在这里没有格可翻，交出去的空值由算子按名拒绝。
    if (!session::app_panel_from_name(panel_name, &panel))
        return std::string();
    bool on = false;
    return panels.the_cell(session::app_panel_name(panel), &on) ? (on ? "off" : "on") : std::string();
}

std::string the_switched_physics(const session::AppState &state) { return state.physics ? "off" : "on"; }

std::string the_flipped_display_switch(const SwitchCells &display, const std::string &name) {
    bool on = false;
    return display.the_cell(name, &on) ? (on ? "off" : "on") : std::string();
}

CollectedParams params_of_the_row(mmdm::SessionHost &host, const session::AppAction &row) {
    CollectedParams out;
    //   这一行要的每一格都是窗口上一次跟上时读回来的那份答案：凑参数不新开一条调用。
    const MainWindow *window = the_window_of_this_call();
    const session::AppState *state = window != nullptr ? window->the_state_answer().state() : nullptr;
    const SwitchCells *display = window != nullptr ? window->the_display_answer().switches() : nullptr;
    const SwitchCells *panels = window != nullptr ? window->the_panel_answer().switches() : nullptr;
    //   The row's arguments are resolved in the order the table lists them, so the switch behind a panel
    //   reads the panel name this same row already resolved.
    std::string panel;
    for (const session::AppActionArg &arg : row.args) {
        std::string value;
        if (arg.from == session::AppArgFrom::Literal) {
            value = arg.value;
        } else if (arg.from == session::AppArgFrom::Frame) {
            value = state != nullptr ? std::to_string(state->frame) : std::string();
        } else if (arg.from == session::AppArgFrom::DisplaySwitch) {
            value = display != nullptr ? the_flipped_display_switch(*display, arg.name) : std::string();
        } else if (arg.from == session::AppArgFrom::PanelSwitch) {
            value = panels != nullptr ? the_switched_panel(*panels, panel) : std::string();
        } else if (arg.from == session::AppArgFrom::PhysicsSwitch) {
            value = state != nullptr ? the_switched_physics(*state) : std::string();
        } else {
            session::FileDialogKind kind = session::FileDialogKind::OpenModel;
            if (std::string(row.command) == "open_motion")
                kind = session::FileDialogKind::OpenMotion;
            if (std::string(row.command) == "open_project")
                kind = session::FileDialogKind::OpenProject;
            if (std::string(row.command) == "export_baked_vmd")
                kind = session::FileDialogKind::ExportBakedVmd;
            const AskedPath asked = ask_for_a_path(host, kind);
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

//  这一下没有落在任何东西上：窗口把这一句当自己这一次的答案。它手上没有借条，会话一个字节都不动。
session::AppOutcome refuse_the_click(const session::AppAction &row, const std::string &reason) {
    session::AppOutcome outcome;
    outcome.command = row.command;
    outcome.action = std::string(row.name).empty() ? std::string(row.command) : std::string(row.name);
    outcome.status = "refused";
    outcome.message = reason;
    outcome.log_line = "[FAIL] " + outcome.command + ": " + outcome.message;
    return outcome;
}

session::AppOutcome run_the_operator_row(mmdm::SessionHost &host, WindowSessionAccess &binding,
                                         const session::AppAction &row) {
    const CollectedParams args = params_of_the_row(host, row);
    if (!args.ok) {
        session::AppOutcome outcome = refuse_the_click(row, args.refusal);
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
    return run_the_operator_call(host, binding, row.command, args.values, row.name, asked_a_path ? &asked : nullptr);
}

//  这一行报的是那段脚本自己的结论：拒绝说它的拒词，跑不起来说它的理由，崩了把它写下的与那一段
//  traceback 一起交出去（文件名与行号就在里面）。
std::string the_verdict_of_a_script(const mmdm::ScriptReport &report) {
    if (!report.refusal.empty())
        return without_the_fail_mark(report.refusal);
    if (!report.problem.empty())
        return report.problem;
    std::string said = report.text;
    if (!report.traceback.empty()) {
        if (!said.empty() && said[said.size() - 1] != '\n')
            said += "\n";
        said += report.traceback;
    }
    return mmdm::one_line(said);
}

void fill_the_verdict_of_a_script(session::AppOutcome *outcome, const mmdm::ScriptReport &report) {
    outcome->ok = report.ran && !report.refused && report.exit_code == mmdm::exit_code_judged(true);
    outcome->status = outcome->ok ? "ok" : "refused";
    outcome->message = the_verdict_of_a_script(report);
}

session::AppOutcome run_the_script_row(mmdm::SessionHost &host, WindowSessionAccess &binding,
                                       const session::AppAction &row) {
    //  这一段跑在脚本作用域里（一次调用开着）：它最内层那一条调用在会话上记下的那一份从借条给的会话读。
    session::AppSession &session = the_session_of(binding.borrow_interaction_context(row.command));
    const long long carried_before = session.carried_evidence().generation;
    const mmdm::ScriptReport report = run_builtin_script(row.command, host, binding);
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
        outcome.help_kind = carried.help_kind;
        outcome.help_payload = carried.help_payload;
    }
    outcome.state = session.state();
    outcome.views = session.views();
    //   一次拒绝也是这一跑里前端做的事：与算子那一行的 fold_the_answer 同一条规则。它不判"落了没有"，
    //   判的是这一行自己的结论；成功那一句由它内层那条算子给出。
    if (!outcome.ok) {
        outcome = refuse_the_click(row, outcome.message);
        outcome.state = session.state();
        outcome.views = session.views();
    }
    return outcome;
}

}

session::AppOutcome fold_the_answer(const std::string &command, const std::string &action, mmdm::CallStatus status,
                                    const mmdm::OperatorResult &result, const std::string &problem) {
    if (status != mmdm::CallStatus::Ran) {
        //  没跑起来的那一次没有记录：窗口照口交回来的那一句自己说。
        session::AppOutcome refusal;
        refusal.command = command;
        refusal.action = action.empty() ? command : action;
        refusal.status = "refused";
        refusal.message = problem.empty() ? session::one_line_verdict(result.log) : problem;
        refusal.log_line = "[FAIL] " + refusal.command + ": " + refusal.message;
        return refusal;
    }
    //  答案自己带着这一次调用留下的那一份：窗口不再回去翻会话。
    session::AppOutcome outcome = result.record != nullptr ? *result.record : session::AppOutcome{};
    outcome.command = command;
    outcome.action = action;
    outcome.ok = result.ok;
    outcome.status = result.ok ? "ok" : "refused";
    outcome.message = session::one_line_verdict(result.log);
    if (!result.ok && outcome.message.empty()) {
        outcome.message = command + ": the operator ran and judged it no; nothing was done";
    }
    return outcome;
}

session::AppOutcome run_the_operator_call(mmdm::SessionHost &host, WindowSessionAccess &binding,
                                          const std::string &name, const mmdm::Params &params,
                                          const std::string &action, const AskedFile *asked,
                                          mmdm::CallStatus *status_out) {
    //  这一次调用的借条：它给出的会话只用在这一条调用上（借在调之前，读完它留下的账就放手）。
    session::AppSession &session = the_session_of(binding.borrow_interaction_context(name));
    const std::size_t write_back_before = session.last_write_back().generation;
    const long long carried_before = session.carried_evidence().generation;
    mmdm::OperatorResult result;
    std::string problem;
    const mmdm::CallStatus status = host.call(name, params, result, binding.the_surface(), &problem);
    if (status_out != nullptr)
        *status_out = status;
    session::AppOutcome outcome = fold_the_answer(name, action, status, result, problem);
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
        outcome.help_kind = carried.help_kind;
        outcome.help_payload = carried.help_payload;
    }
    const session::AppWriteBack &write_back = session.last_write_back();
    if (write_back.generation != write_back_before) {
        outcome.edit_attempted = write_back.attempted;
        outcome.edit_wrote = write_back.wrote;
        outcome.edit_operator = write_back.operator_name;
        outcome.edit_has_translation = write_back.has_translation;
        outcome.edit_has_rotation = write_back.has_rotation;
        outcome.edit_projection = write_back.projection;
    }
    return outcome;
}

bool the_row_is_checkable(const session::AppAction &row) {
    return std::string(row.command) == "set_preview" || std::string(row.command) == "switch_physics" ||
           std::string(row.command) == "render_display" || std::string(row.command) == "attach_view";
}

bool the_row_is_checked(const session::AppState &state, const SwitchCells &display, const session::AppAction &row) {
    const std::string command = row.command;
    if (command == "set_preview") {
        for (const session::AppActionArg &arg : row.args) {
            if (std::string(arg.name) == "name")
                return state.preview == arg.value;
        }
        return false;
    }
    if (command == "switch_physics")
        return state.physics;
    if (command == "attach_view")
        return state.view_attached;
    if (command == "render_display") {
        for (const session::AppActionArg &arg : row.args) {
            bool on = false;
            if (display.the_cell(arg.name, &on))
                return on;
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
        return mmdm::file_exists(the_script_file(row.command));
    }
    return false;
}

mmdm::ScriptReport run_builtin_script(const std::string &file_under_the_data_root, mmdm::SessionHost &host,
                                      WindowSessionAccess &binding) {
    mmdm::ScriptReport report;
    if (!a_path_under_the_data_root(file_under_the_data_root)) {
        report.refused = true;
        report.exit_code = mmdm::exit_code_refused();
        report.refusal = "a menu row of this window names its script as a path under this run's data root, and '" +
                         file_under_the_data_root + "' is not one; nothing was done";
        report.text = report.refusal;
        return report;
    }
    const std::string path = the_script_file(file_under_the_data_root);
    if (!mmdm::file_exists(path)) {
        report.refused = true;
        report.exit_code = mmdm::exit_code_refused();
        report.refusal = "no script is at " + path +
                         " (the menu row names it relative to this run's data root);"
                         " nothing was done";
        report.text = report.refusal;
        return report;
    }
    {
        //   一段脚本是一个最外层作用域：里面那几条算子都不自己开火，跑完这一段才收敛一次（自己不说它干了什么，
        //   由跑在里面的调用说）。这一段跑在哪一份会话、哪一份绑定上，由宿主这一侧交进来。
        const mmdm::OperatorDoor::ScriptScope the_scope = host.open_a_script_scope(binding);
        report = binding.script_interpreter().run_file(path);
    }
    return report;
}

session::AppOutcome run_menu_action(mmdm::SessionHost &host, WindowSessionAccess &binding,
                                    const session::AppAction &row) {
    if (row.ticket != 0) {
        return refuse_the_click(row, gui::not_implemented_text(row));
    }
    if (!the_landing_is_there(row)) {
        return refuse_the_click(row,
                                "the menu row " + std::string(row.name) + " lands on the " +
                                    (row.landing == session::AppActionLanding::Operator ? "operator '" : "script '") +
                                    row.command + "', and this run holds no such " +
                                    (row.landing == session::AppActionLanding::Operator ? "operator" : "script") +
                                    "; nothing was done");
    }
    switch (row.landing) {
    case session::AppActionLanding::Operator:
        return run_the_operator_row(host, binding, row);
    case session::AppActionLanding::Script:
        return run_the_script_row(host, binding, row);
    }
}

WindowSessionAccess::WindowSessionAccess(mmdm::SessionHost &host, std::string surface)
    : host_(host), surface_(std::move(surface)), borrowed_surface_(surface_) {}

mmdm::InteractionContext &WindowSessionAccess::borrow_interaction_context(const std::string &operator_name) {
    //  这一次调用的现场就是这扇窗口此刻画视口的那一对像素：借条构造那一处是它唯一的读者，
    //  于是没有谁再"调用前先同步一次尺寸"。借条本身由宿主借出、这一次调用结束就放掉。
    return host_.borrow_a_ticket(operator_name, borrowed_surface_);
}

void WindowSessionAccess::set_the_borrowed_surface(const std::string &surface) { borrowed_surface_ = surface; }

void WindowSessionAccess::restore_the_borrowed_surface() { borrowed_surface_ = surface_; }

mmdm::ScriptInterpreter &WindowSessionAccess::script_interpreter() {
    if (scripts_ == nullptr)
        scripts_ = std::make_unique<mmdm::ScriptInterpreter>();
    return *scripts_;
}

}
}
