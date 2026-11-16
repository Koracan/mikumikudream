#include "gui_next/window.h"

#include "gui_next/file_dialogs.h"
#include "gui_next/key_widgets.h"
#include "gui_next/language.h"
#include "gui_next/platform.h"
#include "gui_next/reading_text.h"

#include "core/app_paths.h"
#include "core/log_line.h"
#include "core/project_value.h"
#include "gpu_render/gpu_frame.h"
#include "host/control_port.h"
#include "host/control_port_declaration.h"
#include "io/json_writer.h"
#include "io/text_spelling.h"
#include "operators/registry.h"
#include "operators/row_model.h"
#include "runtime/data_dirs.h"
#include "session/view_write.h"

#include <QtCore/QCoreApplication>
#include <QtCore/QEventLoop>
#include <QtCore/QTimer>
#include <QtCore/QUrl>
#include <QtGui/QGuiApplication>
#include <QtQml/QQmlApplicationEngine>
#include <QtQml/QQmlContext>
#include <QtQml/qqml.h>
#include <QtQuick/QQuickItem>
#include <QtQuick/QQuickWindow>
#include <QtQuickControls2/QQuickStyle>

#include <algorithm>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <map>
#include <utility>

namespace mmdm {
namespace gui {
namespace {

MainWindow *g_the_window = nullptr;

//   The beat is a grid of whole periods and not a pause between two beats: the next one is due one period after the
//   one it follows, so a beat whose work overruns drops the beats it missed instead of stretching the period.
constexpr std::int64_t kTheBeatPeriodNs = 1000000000LL / kTimelineFPS;
constexpr std::int64_t kTheBeatNsPerMs = 1000000LL;

//   The one call the clock makes, and the one name it asks the table for before it makes it.
const char *const kThePictureCallName = "beat_viewport";

std::int64_t the_time_now_ns() {
    return std::chrono::duration_cast<std::chrono::nanoseconds>(std::chrono::steady_clock::now().time_since_epoch())
        .count();
}

//   The wait until that due moment, in whole milliseconds: a beat already due waits the one millisecond a timer needs.
int the_wait_ms(std::int64_t due_ns, std::int64_t now_ns) {
    const std::int64_t rounded = (due_ns - now_ns + kTheBeatNsPerMs / 2) / kTheBeatNsPerMs;
    return static_cast<int>(rounded < 1 ? 1 : rounded);
}

//   Whether this run has a window on a display: the offscreen platform builds the same scene and shows it to nobody,
//   so a session born for it is born the way a run with no window is.
bool the_run_has_a_real_window() { return QGuiApplication::platformName() != QString::fromUtf8("offscreen"); }

QString the_language_line() {
    return mmdm::gui::tr("status.language")
        .arg(mmdm::gui::tr(std::string("language.") + language_code(the_language())));
}

//   The types the scene names: the viewport is the one item the QML side creates (the picture's host), and the panels
//   are the backend's own objects, handed to QML as read-only.
void register_the_qml_types() {
    static bool done = false;
    if (done)
        return;
    done = true;
    qmlRegisterType<Viewport>("Mmdm", 1, 0, "Viewport");
    qmlRegisterUncreatableType<StructureView>("Mmdm", 1, 0, "StructureView", "the window owns this panel");
    qmlRegisterUncreatableType<TimeView>("Mmdm", 1, 0, "TimeView", "the window owns this panel");
    qmlRegisterUncreatableType<PropertiesPanel>("Mmdm", 1, 0, "PropertiesPanel", "the window owns this panel");
    qmlRegisterUncreatableType<ConsolePanel>("Mmdm", 1, 0, "ConsolePanel", "the window owns this panel");
}

//   A window that cannot be shown has to say which line of which file it stopped on; Qt's own warnings go to the
//   debugger when there is no console, and a build machine's log is where they are needed.
void print_the_qt_message(QtMsgType, const QMessageLogContext &, const QString &text) {
    std::fprintf(stderr, "[FAIL] qt: %s\n", text.toUtf8().constData());
}

const char *const kDeleteModelName = "delete_model";

//   A morph weight lives in [0, 1], which is the morph-key door's domain: the cell lets any number be typed and this
//   layer names the same two ends the door does.
constexpr double kTheWeightLow = 0.0;
constexpr double kTheWeightHigh = 1.0;

}

const char *const MainWindow::kTheWindowName = "mmdm_main_window";

MainWindow *the_window_of_this_run() { return g_the_window; }

void note_the_window(MainWindow &window) { g_the_window = &window; }

void forget_the_window(MainWindow &window) {
    if (g_the_window == &window)
        g_the_window = nullptr;
}

MainWindow::MainWindow(QObject *parent) : QObject(parent), host_(the_run_has_a_real_window()) {
    note_the_window(*this);

    //   The palette the platform handed this run is the one the controls are drawn with: the style is chosen before a
    //   single control is made, and every colour this window paints is read from that same palette.
    QQuickStyle::setStyle("Fusion");

    rows_model_ = std::make_unique<RowsModel>();
    menu_model_ = std::make_unique<MenuModel>();
    structure_ = std::make_unique<StructureView>();
    time_view_ = std::make_unique<TimeView>();
    properties_ = std::make_unique<PropertiesPanel>();
    console_ = std::make_unique<ConsolePanel>();
    time_view_->set_the_rows_model(rows_model_.get());

    console_->set_line_entered([this](const std::string &code) { this->run_the_console_line(code); });
    time_view_->set_frame_move_callback([this](int frame) {
        operators::Params params;
        params["frame"] = std::to_string(frame);
        operators::OperatorResult answer;
        call("set_frame", params, answer);
    });
    time_view_->set_play_pause_callback([this] { this->trigger("mmdm_action_play_pause"); });
    time_view_->set_cell_clicked([this](const std::string &identity, int frame) {
        operators::Params params;
        params["row"] = identity;
        params["frame"] = std::to_string(frame);
        operators::OperatorResult answer;
        call("select_key", params, answer);
    });
    time_view_->set_delete_pressed([this] {
        operators::Params params;
        operators::OperatorResult answer;
        call("delete_key", params, answer);
    });
    structure_->set_row_clicked([this](const std::string &identity, values::SelectMode mode) {
        operators::Params params;
        params["row"] = identity;
        params["mode"] = select_mode_name(mode);
        operators::OperatorResult answer;
        call("select_row", params, answer);
    });
    structure_->set_the_row_menu([this](const std::string &identity) { return this->the_menu_of_the_row(identity); },
                                 [this](const std::string &name, const std::string &identity) {
                                     return this->run_the_row_menu_item(name, identity);
                                 });
    properties_->set_commit_callback([this](const std::string &component, double value, std::string *problem) {
        return this->land_a_field(component, value, "commit", problem);
    });
    properties_->set_preview_callback([this](const std::string &component, double value, std::string *problem) {
        return this->land_a_field(component, value, "typing", problem);
    });
    properties_->set_cancel_callback([this] {
        operators::Params params;
        params["component"] = properties_ != nullptr ? properties_->selected_morph() : std::string();
        params["phase"] = "cancel";
        operators::OperatorResult answer;
        call("properties_field", params, answer);
    });

    build_the_menu_rows();

    offscreen_ = make_the_offscreen_frame();
    set_the_offscreen_frame_provider([this] { return offscreen_.get(); });

    load_the_scene();

    operators::OperatorDoor::instance().listen(*this);
    the_beat_ = new QTimer(this);
    the_beat_->setObjectName(QString::fromUtf8("mmdm_beat"));
    the_beat_->setTimerType(Qt::PreciseTimer);
    the_beat_->setSingleShot(true);
    QObject::connect(the_beat_, &QTimer::timeout, this, [this] { the_beat_arrived(); });
    start_the_beat();

    retranslate();
    catch_up();
}

MainWindow::~MainWindow() {
    if (the_beat_ != nullptr)
        stop_the_beat();
    operators::OperatorDoor::instance().stop_listening(*this);
    engine_.reset();
    window_ = nullptr;
    forget_the_window(*this);
    set_the_offscreen_frame_provider(nullptr);
    if (offscreen_ != nullptr) {
        const std::string released = offscreen_->release();
        if (!released.empty()) {
            std::fprintf(stdout, "%s\n", mmdm::log_line(mmdm::LogLevel::Ok, released).c_str());
            std::fflush(stdout);
        }
        offscreen_.reset();
    }
}

void MainWindow::load_the_scene() {
    qInstallMessageHandler(print_the_qt_message);
    register_the_qml_types();
    engine_ = std::make_unique<QQmlApplicationEngine>();
    engine_->rootContext()->setContextProperty(QString::fromUtf8("backend"), this);
    engine_->load(QUrl(QStringLiteral("qrc:/qml/Main.qml")));
    if (engine_->rootObjects().isEmpty()) {
        std::fprintf(stderr,
                     "[FAIL] mmdm_gui_next: the QML scene did not load from the executable's own resources (the qml/"
                     " modules this window imports are under the Qt install's qml/ directory); nothing was shown\n");
        std::fflush(stderr);
        return;
    }
    if (window_ == nullptr)
        window_ = qobject_cast<QQuickWindow *>(engine_->rootObjects().front());
}

void MainWindow::attach_window(QQuickWindow *window) {
    window_ = window;
    if (window_ != nullptr && !title_text_.empty())
        window_->setTitle(QString::fromStdString(title_text_));
}

void MainWindow::register_named(const QString &name, QObject *item) {
    if (item == nullptr)
        return;
    named_.insert(name, QPointer<QObject>(item));
    QObject::connect(item, &QObject::destroyed, this, [this, name] { named_.remove(name); });
}

QObject *MainWindow::the_widget_named(const std::string &name) const {
    const auto found = named_.find(QString::fromStdString(name));
    return found == named_.end() ? nullptr : found->data();
}

Viewport *MainWindow::viewport() const { return qobject_cast<Viewport *>(the_widget_named("mmdm_viewport")); }

bool MainWindow::modal_is_up() { return a_dialog_is_up_; }

ViewportSite MainWindow::the_viewport_site() const {
    ViewportSite site;
    const Viewport *item = viewport();
    if (item == nullptr)
        return site;
    const qreal ratio = item->window() != nullptr ? item->window()->devicePixelRatio() : 1.0;
    site.width = static_cast<int>(item->width() * ratio);
    site.height = static_cast<int>(item->height() * ratio);
    return site;
}

void MainWindow::build_the_menu_rows() {
    menu_model_->build_from_the_table();
    rows_.clear();
    for (const MenuAction &row : the_menu_actions())
        rows_.push_back(row.name);
}

operators::CallStatus MainWindow::call(const std::string &name, const operators::Params &params,
                                       operators::OperatorResult &answer) {
    const operators::CallStatus status = host_.call(name, params, answer);
    last_answer_command_ = name;
    last_answer_text_ = answer.reading.text;
    if (!answer.ok) {
        const std::string why =
            answer.refusal.empty() ? (answer.log.empty() ? std::string() : answer.log.front()) : answer.refusal;
        std::fprintf(stderr, "[FAIL] %s\n", why.c_str());
        std::fflush(stderr);
    }
    return status;
}

namespace {

//   One report's own text in the order a reader wants it: what it refused with, or what it printed and the traceback
//   an uncaught exception left behind. An empty answer says so instead of looking like a silent success.
std::string the_text_of_a_report(const ScriptReport &report) {
    if (report.refused)
        return report.refusal.empty() ? std::string("the request was refused") : report.refusal;
    std::string out = report.text;
    if (!report.traceback.empty()) {
        if (!out.empty() && out[out.size() - 1] != '\n')
            out += "\n";
        out += report.traceback;
    }
    return out.empty() ? std::string("(no output)") : out;
}

}

ScriptInterpreter &MainWindow::interpreter() {
    if (interpreter_ == nullptr)
        interpreter_ = std::make_unique<ScriptInterpreter>();
    return *interpreter_;
}

std::string MainWindow::run_the_console_line(const std::string &code) {
    std::string said;
    {
        const operators::OperatorDoor::ScriptScope the_scope = host_.open_a_script_scope();
        said = the_text_of_a_report(interpreter().run(code));
    }
    if (ConsolePanel *panel = console()) {
        panel->append(QString::fromUtf8((">>> " + code).c_str()));
        panel->append(QString::fromStdString(said));
    }
    return said;
}

ScriptReport MainWindow::run_a_script_under_the_data_root(const std::string &relative_path) {
    ScriptReport report;
    const DataDirs dirs = resolve_data_dirs();
    const bool under_the_root = !relative_path.empty() && relative_path[0] != '/' && relative_path[0] != '\\' &&
                                relative_path.find("..") == std::string::npos;
    if (dirs.root.empty() || !under_the_root) {
        report.refused = true;
        report.exit_code = operators::kRefused;
        report.refusal = "a menu row of this window names its script as a path under this run's data root, and '" +
                         relative_path + "' is not one (the data root is " +
                         (dirs.root.empty() ? std::string("(none)") : dirs.root) + "); nothing was done";
        report.text = report.refusal;
        return report;
    }
    const std::string path = dirs.root + "/" + relative_path;
    if (!file_exists(path)) {
        report.refused = true;
        report.exit_code = operators::kRefused;
        report.refusal = "no script is at " + path +
                         " (the menu row names it relative to this run's data root, which is " + dirs.root +
                         "); nothing was done";
        report.text = report.refusal;
        return report;
    }
    {
        const operators::OperatorDoor::ScriptScope the_scope = host_.open_a_script_scope();
        report = interpreter().run_file(path);
    }
    return report;
}

std::string MainWindow::the_path_asked_for(const std::string &kind_name, std::string *problem) {
    const FileDialogKind *kind = the_file_dialog_kind(kind_name);
    if (kind == nullptr) {
        if (problem != nullptr)
            *problem =
                "this window has no dialog named '" + kind_name + "' (it has " + the_file_dialog_names(", ") + ")";
        return std::string();
    }
    if (QGuiApplication::platformName() == QString::fromUtf8("offscreen")) {
        if (problem != nullptr)
            *problem = std::string("the '") + kind->name +
                       "' dialog cannot be put on the display: this run draws on the offscreen platform, where a"
                       " modal file dialog is never shown and nobody could answer it (it would wait forever instead"
                       " of coming back with a verdict); nothing was done";
        return std::string();
    }
    QObject *dialog = the_widget_named("mmdm_file_dialog");
    if (dialog == nullptr) {
        if (problem != nullptr)
            *problem = "this window's scene carries no file dialog, so nobody could be asked; nothing was done";
        return std::string();
    }
    dialog->setProperty("title", mmdm::gui::tr(kind->caption_key));
    dialog->setProperty("nameFilters", the_name_filters(*kind));
    dialog->setProperty("fileMode", kind->saving ? 1 : 0);
    dialog->setProperty("selectedFile", QUrl());

    //   The dialog answers through the event loop, so the wait is one nested loop around it, exactly as the modal
    //   dialog of the widget tree was: the control port holds its queue while a_dialog_is_up_ says a dialog is up.
    note_a_dialog_opened(true);
    QEventLoop loop;
    const QMetaObject::Connection accepted = QObject::connect(dialog, SIGNAL(accepted()), &loop, SLOT(quit()));
    const QMetaObject::Connection rejected = QObject::connect(dialog, SIGNAL(rejected()), &loop, SLOT(quit()));
    QMetaObject::invokeMethod(dialog, "open");
    loop.exec();
    QObject::disconnect(accepted);
    QObject::disconnect(rejected);
    note_a_dialog_opened(false);

    //   The dialog's own verdict says whether a path was picked: a dismissed dialog leaves its last answer behind.
    const bool answered_yes = dialog->property("result").toInt() == 1;
    const QUrl picked = answered_yes ? dialog->property("selectedFile").toUrl() : QUrl();
    const std::string path = picked.isEmpty() ? std::string()
                                              : (picked.isLocalFile() ? picked.toLocalFile().toStdString()
                                                                      : picked.toString().toStdString());
    if (path.empty()) {
        if (problem != nullptr)
            *problem = std::string("the '") + kind->name +
                       "' dialog came back with no path (the person cancelled), so there is nothing to hand on;"
                       " nothing was done";
        return std::string();
    }
    if (!the_chosen_path_is_usable(*kind, path, problem))
        return std::string();
    return path;
}

std::string MainWindow::trigger(const std::string &row_name, std::string *problem) {
    const MenuAction *row = find_a_menu_action(row_name);
    if (row == nullptr) {
        const std::string said = "the menu row '" + row_name + "' is not in this window's table";
        if (problem != nullptr)
            *problem = said;
        say("failed: " + said);
        return std::string();
    }
    if (row->landing == Landing::Script) {
        const ScriptReport report = run_a_script_under_the_data_root(row->command);
        const std::string said = the_text_of_a_report(report);
        const bool it_failed = report.refused || !report.ran || report.exit_code != operators::kJudgedYes;
        if (it_failed) {
            std::fprintf(stderr, "%s\n", said.c_str());
            if (problem != nullptr)
                *problem = said;
        }
        say(it_failed ? "failed: " + said : the_status_text());
        return said;
    }
    operators::Params params;
    const session::View &view = host_.the_session().view();
    std::string panel;
    for (const ActionArg &arg : row->args) {
        std::string value;
        if (arg.from == ArgFrom::Literal) {
            value = arg.value;
        } else if (arg.from == ArgFrom::Frame) {
            value = std::to_string(view.cursor());
        } else if (arg.from == ArgFrom::DisplaySwitch) {
            bool on = false;
            if (arg.name == "gizmo")
                on = view.display().gizmo;
            else if (arg.name == "grid")
                on = view.display().grid;
            else if (arg.name == "axes")
                on = view.display().axes;
            else if (arg.name == "overlay")
                on = view.overlay();
            value = on ? "off" : "on";
        } else if (arg.from == ArgFrom::PanelSwitch) {
            session::AppPanel which = session::AppPanel::Viewport;
            if (session::app_panel_from_name(panel, &which)) {
                const bool *cell = session::the_panel_cell(&view.panels(), which);
                value = cell != nullptr && *cell ? "off" : "on";
            }
        } else if (arg.from == ArgFrom::PhysicsSwitch) {
            value = host_.the_session().edit().project().session().physics ? "off" : "on";
        } else if (arg.from == ArgFrom::Path) {
            std::string why;
            value = the_path_asked_for(arg.dialog_kind, &why);
            if (value.empty()) {
                const std::string said = row_name + ": refusing: " + why;
                if (problem != nullptr)
                    *problem = said;
                std::fprintf(stderr, "[FAIL] %s\n", said.c_str());
                std::fflush(stderr);
                say("failed: " + said);
                return said;
            }
        }
        params[arg.name] = value;
        if (arg.name == "panel")
            panel = value;
    }
    operators::OperatorResult answer;
    const operators::CallStatus status = call(row->command, params, answer);
    std::string said = answer.ok ? answer.reading.text : (answer.refusal.empty() ? std::string() : answer.refusal);
    if (status != operators::CallStatus::Ran) {
        said = operators::call_status_text(status, answer.ok);
        std::fprintf(stderr, "[FAIL] %s: %s\n", row->command.c_str(), said.c_str());
        std::fflush(stderr);
    }
    say(status == operators::CallStatus::Ran && answer.ok ? the_status_text() : "failed: " + said);
    return said;
}

void MainWindow::say(const std::string &text) {
    if (status_text_ == text)
        return;
    status_text_ = text;
    emit status_text_changed();
}

std::string MainWindow::the_status_text() const {
    const session::Session &the = host_.the_session();
    const GestureOverride &candidate = the.view().candidate();
    return "session: undo_depth=" + std::to_string(the.history().depth()) +
           " undo_cursor=" + std::to_string(the.history().cursor()) +
           " physics=" + (the.edit().project().session().physics ? "on" : "off") +
           " preview=" + (the.view().preview().empty() ? std::string("-") : the.view().preview()) +
           " candidate_poses=" + std::to_string(candidate.bones.size());
}

QString MainWindow::language_text_q() const { return the_language_line(); }

QVariantMap MainWindow::menu_titles() const {
    QVariantMap titles;
    for (const MenuTitle &one : the_menus())
        titles.insert(QString::fromUtf8(one.object_name), a_menu_title(one.object_name));
    return titles;
}

QVariantMap MainWindow::dock_titles() const {
    QVariantMap titles;
    titles.insert(QString::fromUtf8("structure"), mmdm::gui::tr("dock.structure"));
    titles.insert(QString::fromUtf8("properties"), mmdm::gui::tr("dock.properties"));
    titles.insert(QString::fromUtf8("console"), mmdm::gui::tr("dock.console"));
    titles.insert(QString::fromUtf8("help"), mmdm::gui::tr("dock.help"));
    return titles;
}

void MainWindow::retranslate() {
    menu_model_->retranslate();
    rows_model_->retranslate();
    structure_->retranslate();
    time_view_->retranslate();
    properties_->retranslate();
    console_->retranslate();
    emit language_changed();
    the_title_follows_the_save_point();
}

std::vector<std::string> MainWindow::the_marked_rows() const {
    const session::Session &the = host_.the_session();
    return values::selection_rows_of(the.edit(), the.view().selection(), operators::the_rows_of(the.edit())).members;
}

std::string MainWindow::the_main_mark() const {
    const session::Session &the = host_.the_session();
    return values::selection_rows_of(the.edit(), the.view().selection(), operators::the_rows_of(the.edit())).main;
}

std::vector<TimelineRow> MainWindow::the_timeline_rows(const values::RowModel &rows) const {
    std::vector<TimelineRow> out;
    for (const values::Row &row : rows.rows) {
        TimelineRow one;
        one.identity = row.identity.text();
        one.name = row.name;
        one.parent = row.parent;
        one.keys = row.key_frames;
        out.push_back(std::move(one));
    }
    return out;
}

void MainWindow::apply_the_panels() {
    const session::AppViewFlags &panels = host_.the_session().view().panels();
    const bool viewport = panels.viewport;
    const bool timeline = panels.timeline;
    const bool structure = panels.structure;
    const bool properties = panels.properties;
    const bool console = panels.console;
    const bool help = panels.help;
    const bool moved = viewport != viewport_is_shown_ || timeline != timeline_is_shown_ ||
                       structure != structure_is_shown_ || properties != properties_is_shown_ ||
                       console != console_is_shown_ || help != help_is_shown_;
    viewport_is_shown_ = viewport;
    timeline_is_shown_ = timeline;
    structure_is_shown_ = structure;
    properties_is_shown_ = properties;
    console_is_shown_ = console;
    help_is_shown_ = help;
    console_->set_visible(console);
    if (moved)
        emit panels_changed();
}

//   A panel's close was asked for: the panel it stands for is switched off by the call the View menu row makes, so
//   the View is written and the refresh that follows reads the panel as closed.
void MainWindow::the_panel_was_closed(session::AppPanel panel) {
    ++panel_closes_[panel];
    //   A call that is running lands the view it hands back when it returns, and a write made inside it would be gone,
    //   so a close such a call caused waits for the event loop it returns to.
    if (operators::OperatorDoor::instance().depth() != 0) {
        QTimer::singleShot(0, this, [this, panel] { this->shut_the_panel(panel); });
        return;
    }
    shut_the_panel(panel);
}

void MainWindow::shut_the_panel(session::AppPanel panel) {
    const bool *cell = session::the_panel_cell(&host_.the_session().view().panels(), panel);
    if (cell == nullptr || !*cell)
        return;
    operators::Params params;
    params["panel"] = session::app_panel_name(panel);
    params["on"] = "off";
    operators::OperatorResult answer;
    call("switch_panel", params, answer);
}

long long MainWindow::the_closes_of(session::AppPanel panel) const {
    const auto found = panel_closes_.find(panel);
    return found == panel_closes_.end() ? 0 : found->second;
}

//   The cell a panel is the face of: one name, one cell. The name asked here is one the_dock_names_text names.
session::AppPanel MainWindow::the_cell_of_a_dock(const std::string &name) const {
    if (name == "structure")
        return session::AppPanel::Structure;
    if (name == "properties")
        return session::AppPanel::Properties;
    if (name == "help")
        return session::AppPanel::Help;
    return session::AppPanel::Console;
}

std::string MainWindow::the_dock_names_text(const std::string &separator) {
    std::string text;
    for (const char *one : {"structure", "properties", "help", "console"}) {
        if (!text.empty())
            text += separator;
        text += one;
    }
    return text;
}

void MainWindow::the_one_row_of_the_table(const MenuAction &row, bool *checkable, bool *checked) const {
    const session::Session &the = host_.the_session();
    const session::View &view = the.view();
    *checkable = the_row_holds_a_cell(row);
    *checked = false;
    if (!*checkable)
        return;
    if (row.command == "set_preview") {
        for (const ActionArg &arg : row.args) {
            if (arg.name == "name")
                *checked = !arg.value.empty() && view.preview() == arg.value;
        }
    } else if (row.command == "switch_physics") {
        *checked = the.edit().project().session().physics;
    } else if (row.command == "attach_view") {
        *checked = view.attached();
    } else if (row.command == "switch_panel") {
        for (const ActionArg &arg : row.args) {
            session::AppPanel which = session::AppPanel::Viewport;
            if (arg.name == "panel" && session::app_panel_from_name(arg.value, &which)) {
                const bool *cell = session::the_panel_cell(&view.panels(), which);
                *checked = cell != nullptr && *cell;
            }
        }
    } else if (row.command == "render_display") {
        for (const ActionArg &arg : row.args) {
            if (arg.name == "gizmo")
                *checked = view.display().gizmo;
            else if (arg.name == "grid")
                *checked = view.display().grid;
            else if (arg.name == "axes")
                *checked = view.display().axes;
            else if (arg.name == "overlay")
                *checked = view.overlay();
        }
    }
}

void MainWindow::refresh_the_menus() {
    for (const MenuAction &row : the_menu_actions()) {
        bool checkable = false;
        bool checked = false;
        the_one_row_of_the_table(row, &checkable, &checked);
        menu_model_->set_the_cells(row.name, checked, the_row_can_act(row));
    }
}

bool MainWindow::the_row_can_act(const MenuAction &row) const {
    const session::Session &the = host_.the_session();
    if (row.command == "undo")
        return the.history().cursor() > 0;
    if (row.command == "redo")
        return the.history().cursor() < the.history().depth();
    return operators::Registry::instance().find(row.command) != nullptr || row.landing == Landing::Script;
}

const MenuRow *MainWindow::the_row(const std::string &name) const { return menu_model_->find(name); }

void MainWindow::set_the_row_tick(const std::string &name, bool on) {
    const MenuRow *row = menu_model_->find(name);
    if (row != nullptr && row->checkable)
        menu_model_->set_the_cells(name, on, row->enabled);
}

bool MainWindow::the_row_tick(const std::string &name) const {
    const MenuRow *row = menu_model_->find(name);
    return row != nullptr && row->checked;
}

std::string MainWindow::the_menu_titles() const {
    QStringList titles;
    for (const MenuTitle &one : the_menus()) {
        QString title = a_menu_title(one.object_name);
        title.remove(QLatin1Char('&'));
        titles << title;
    }
    return titles.join(QLatin1Char(',')).toStdString();
}

int MainWindow::rows_in_the_menu(const std::string &menu) const { return menu_model_->rows_in_the_menu(menu); }

void MainWindow::refresh_the_properties() {
    if (properties_ == nullptr || !properties_is_shown_)
        return;
    operators::OperatorResult state;
    operators::OperatorResult selection;
    const operators::CallStatus state_status = host_.call("state", operators::Params(), state);
    const operators::CallStatus selection_status = host_.call("properties", operators::Params(), selection);
    if (state_status != operators::CallStatus::Ran || selection_status != operators::CallStatus::Ran)
        return;
    properties_->refresh(state.reading.text, selection.reading.text);
}

void MainWindow::the_title_follows_the_save_point() {
    operators::OperatorResult answer;
    if (host_.call("state", operators::Params(), answer) != operators::CallStatus::Ran)
        return;
    const std::string title = (mmdm::gui::tr("window.title") +
                               (truth_cell(answer.reading.text, "dirty") ? QString::fromUtf8(" *") : QString()))
                                  .toStdString();
    if (title == title_text_)
        return;
    title_text_ = title;
    emit title_text_changed();
    if (window_ != nullptr)
        window_->setTitle(QString::fromStdString(title_text_));
}

bool MainWindow::land_a_field(const std::string &component, double value, const char *phase, std::string *problem) {
    const bool typing = std::string(phase) == "typing";
    operators::Params params;
    const char *entry = "properties_field";
    double confirmed = value;
    bool show_it = false;
    if (component == PropertiesPanel::the_morph_component()) {
        entry = "edit_morph";
        params["morph"] = properties_ != nullptr ? properties_->selected_morph() : std::string();
        confirmed = std::clamp(value, kTheWeightLow, kTheWeightHigh);
        params["weight"] = io::number_text(confirmed);
        params["phase"] = "preview";
        show_it = !typing;
    } else if (PropertiesPanel::is_a_camera_component(component)) {
        entry = "edit_camera";
        if (!typing) {
            if (component.rfind("camera_angle_", 0) == 0)
                confirmed = PropertiesPanel::the_angle_folded(value);
            show_it = true;
        }
        params["component"] = component;
        params["value"] = io::number_text(PropertiesPanel::as_stored(component, confirmed));
        params["phase"] = "preview";
    } else {
        params["component"] = component;
        params["phase"] = phase;
        if (!typing)
            params["text"] = std::to_string(value);
    }
    operators::OperatorResult answer;
    const operators::CallStatus status = call(entry, params, answer);
    if (status != operators::CallStatus::Ran || !answer.ok) {
        if (problem != nullptr)
            *problem = answer.refusal.empty() ? operators::call_status_text(status, answer.ok) : answer.refusal;
        return false;
    }
    if (show_it && properties_ != nullptr)
        properties_->show_the_confirmed(component, confirmed);
    return true;
}

std::vector<RowMenuItem> MainWindow::the_menu_of_the_row(const std::string &identity) const {
    std::vector<RowMenuItem> items;
    values::RowIdentity row;
    if (!values::parse_row_identity(identity, &row))
        return items;
    if (row.kind == values::RowKind::Model) {
        if (row.index < 0 || static_cast<std::size_t>(row.index) >= host_.the_session().edit().models())
            return items;
        items.push_back(RowMenuItem{kDeleteModelName, mmdm::gui::tr("structure.menu.delete_model").toStdString(), true,
                                    false, false});
        return items;
    }
    if (row.kind != values::RowKind::Camera)
        return items;
    const MenuAction *attach = find_a_menu_action("mmdm_action_view_attach");
    if (attach == nullptr)
        return items;
    items.push_back(RowMenuItem{attach->name, an_action_label(attach->name).toStdString(), the_row_can_act(*attach),
                                the_row_holds_a_cell(*attach), host_.the_session().view().attached()});
    return items;
}

std::string MainWindow::run_the_row_menu_item(const std::string &name, const std::string &identity) {
    if (find_a_menu_action(name) != nullptr)
        return trigger(name);
    values::RowIdentity row;
    if (name == kDeleteModelName && values::parse_row_identity(identity, &row)) {
        const ModelValue *model = host_.the_session().edit().model_at(static_cast<std::size_t>(row.index));
        if (model == nullptr)
            return std::string();
        operators::Params params;
        params["model"] = "#" + std::to_string(model->model_identity());
        operators::OperatorResult answer;
        call(kDeleteModelName, params, answer);
        return last_answer_command_;
    }
    return std::string();
}

MainWindow::PaneExtent MainWindow::the_pane_extent(session::AppPanel panel) const {
    PaneExtent extent;
    const auto between = [](int total, int own_minimum, int other_minimum) {
        PaneExtent out;
        out.minimum = own_minimum;
        out.maximum = total - other_minimum;
        if (out.maximum < out.minimum)
            out.maximum = out.minimum;
        return out;
    };
    const auto the_length = [](QQuickItem *item, bool vertical) {
        if (item == nullptr)
            return 0;
        return static_cast<int>(vertical ? item->height() : item->width());
    };
    const auto the_parent_length = [&](const char *name, bool vertical) {
        QQuickItem *item = qobject_cast<QQuickItem *>(the_widget_named(name));
        if (item == nullptr || item->parentItem() == nullptr)
            return 0;
        return the_length(item->parentItem(), vertical);
    };
    switch (panel) {
    case session::AppPanel::Viewport:
    case session::AppPanel::Timeline:
        return between(the_parent_length("mmdm_viewport", true), 0, 0);
    case session::AppPanel::Structure:
        return between(the_parent_length("mmdm_dock_structure", false), 0, 0);
    case session::AppPanel::Properties:
        return between(the_parent_length("mmdm_dock_properties", false), 0, 0);
    case session::AppPanel::Console:
        return between(the_parent_length("mmdm_dock_console", true), 0, 0);
    case session::AppPanel::Help:
        break;
    }
    return extent;
}

int MainWindow::the_pane_pixels(session::AppPanel panel) const {
    const auto size_of = [&](const char *name, bool vertical) {
        const QQuickItem *item = qobject_cast<QQuickItem *>(the_widget_named(name));
        if (item == nullptr)
            return 0;
        return static_cast<int>(vertical ? item->height() : item->width());
    };
    switch (panel) {
    case session::AppPanel::Viewport:
        return size_of("mmdm_viewport", true);
    case session::AppPanel::Timeline:
        return size_of("mmdm_time_view", true);
    case session::AppPanel::Structure:
        return size_of("mmdm_dock_structure", false);
    case session::AppPanel::Properties:
        return size_of("mmdm_dock_properties", false);
    case session::AppPanel::Console:
        return size_of("mmdm_dock_console", true);
    case session::AppPanel::Help:
        break;
    }
    return 0;
}

bool MainWindow::the_pane_is_shown(session::AppPanel panel) const {
    const bool *cell = session::the_panel_cell(&host_.the_session().view().panels(), panel);
    return cell != nullptr && *cell;
}

bool MainWindow::put_the_pane_at(session::AppPanel panel, int pixels) {
    const PaneExtent extent = the_pane_extent(panel);
    if (!the_pane_is_shown(panel) || panel == session::AppPanel::Help || pixels < extent.minimum ||
        pixels > extent.maximum)
        return false;
    emit pane_requested(QString::fromUtf8(session::app_panel_name(panel)), pixels);
    return true;
}

std::vector<std::string> MainWindow::the_focusable_names() const {
    std::vector<std::string> names;
    for (const char *one : {"mmdm_viewport", "mmdm_time_view_grid", "mmdm_time_view_frame", "mmdm_structure_tree",
                            "mmdm_properties_body", "mmdm_console_input"}) {
        if (the_widget_named(one) != nullptr)
            names.push_back(one);
    }
    return names;
}

bool MainWindow::set_the_focus_to(const std::string &name, std::string *problem) {
    QObject *found = the_widget_named(name);
    QQuickItem *item = qobject_cast<QQuickItem *>(found);
    if (item == nullptr || !item->isEnabled() || !item->isVisible()) {
        std::string known;
        for (const std::string &one : the_focusable_names())
            known += (known.empty() ? "" : ", ") + one;
        if (problem != nullptr)
            *problem = "'" + name +
                       "' is not an item of this window the keyboard can go to (the ones it can right now: " +
                       (known.empty() ? std::string("none") : known) + ")";
        return false;
    }
    item->forceActiveFocus(Qt::OtherFocusReason);
    return true;
}

std::string MainWindow::the_focus_name() const {
    QQuickItem *focus = window_ != nullptr ? window_->activeFocusItem() : nullptr;
    while (focus != nullptr) {
        if (!focus->objectName().isEmpty())
            return focus->objectName().toStdString();
        focus = focus->parentItem();
    }
    return std::string();
}

//   The help text and the panel it stands in: the text a call put there and the cell that shows it are one thing, so
//   the call hands both back and lands them together.
session::View MainWindow::show_the_help(const std::string &payload) {
    help_text_ = payload;
    emit help_text_changed();
    const session::View &view = host_.the_session().view();
    session::AppViewFlags panels = view.panels();
    bool *cell = session::the_panel_cell(&panels, session::AppPanel::Help);
    if (cell == nullptr || *cell)
        return view;
    *cell = true;
    return session::write_the_panels(view, panels);
}

void MainWindow::catch_up() {
    if (catching_up_)
        return;
    catching_up_ = true;
    ++refreshes_;
    const session::Session &the = host_.the_session();
    const values::RowModel &rows = operators::the_rows_of(the.edit());
    const std::vector<std::string> marked = the_marked_rows();
    const std::string the_main = the_main_mark();
    rows_model_->show_rows(rows, marked, the_main);
    structure_->show_rows(rows, marked, the_main);
    time_view_->set_marked(marked, the_main);
    const TimelineValue &timeline = the.edit().project().timeline();
    int end = static_cast<int>(timeline.start_frame());
    for (const values::Row &row : rows.rows) {
        for (const FrameIndex frame : row.key_frames) {
            if (static_cast<int>(frame) > end)
                end = static_cast<int>(frame);
        }
    }
    const PersistentVector<CameraKeyframe> &camera_keys = the.edit().camera_keys();
    for (std::size_t index = 0; index < camera_keys.size(); ++index) {
        if (static_cast<int>(camera_keys.at(index).frame) > end)
            end = static_cast<int>(camera_keys.at(index).frame);
    }
    if (timeline.end_pinned() && static_cast<int>(timeline.pinned_end()) > end)
        end = static_cast<int>(timeline.pinned_end());
    time_view_->show_rows(the_timeline_rows(rows), static_cast<int>(timeline.start_frame()), end,
                          static_cast<int>(the.view().cursor()), the.view().playing(), the.edit().fps());
    apply_the_panels();
    refresh_the_menus();
    refresh_the_properties();
    the_title_follows_the_save_point();
    say(the_status_text());
    catching_up_ = false;
}

void MainWindow::the_pointer_arrived(const PointerEvent &event) {
    const session::GizmoGesture &gesture = host_.the_session().view().gesture();
    const bool a_gizmo_drag_runs = gesture.modal_dragging;
    const char *name = nullptr;
    if (event.phase == "wheel" || event.button == "middle")
        name = "view_mouse";
    else if (event.button == "left" || event.button == "right")
        name = "gizmo_mouse";
    else if (a_gizmo_drag_runs && event.phase == "move")
        name = "gizmo_mouse";
    if (name == nullptr)
        return;
    const bool the_gizmo = std::string(name) == "gizmo_mouse";
    if (the_gizmo && (event.phase == "move" || event.phase == "release") && !gesture.dragging)
        return;
    operators::Params params;
    params["phase"] = event.phase;
    params["x"] = std::to_string(event.x);
    params["y"] = std::to_string(event.y);
    if (the_gizmo) {
        if (event.ctrl)
            params["ctrl"] = "on";
        if (event.button == "left" || event.button == "right")
            params["button"] = event.button;
    } else {
        if (!event.button.empty())
            params["button"] = event.button;
        if (event.steps != 0)
            params["steps"] = std::to_string(event.steps);
        if (event.shift)
            params["shift"] = "on";
    }
    operators::OperatorResult answer;
    call(name, params, answer);
}

void MainWindow::start_the_beat() {
    the_beat_->stop();
    beat_anchor_ns_ = the_time_now_ns();
    beat_ordinal_ = 0;
    beat_lag_ms_ = 0;
    beat_drops_ = 0;
    arm_the_next_beat(beat_anchor_ns_);
}

void MainWindow::stop_the_beat() { the_beat_->stop(); }

void MainWindow::arm_the_next_beat(std::int64_t now_ns) {
    the_beat_->start(the_wait_ms(beat_anchor_ns_ + (beat_ordinal_ + 1) * kTheBeatPeriodNs, now_ns));
}

void MainWindow::the_beat_arrived() {
    if (operators::OperatorDoor::instance().depth() != 0) {
        arm_the_next_beat(the_time_now_ns());
        return;
    }
    beat_once();
    const std::int64_t now_ns = the_time_now_ns();
    const long long walked = beat_ordinal_ + 1;
    const std::int64_t due_ns = beat_anchor_ns_ + walked * kTheBeatPeriodNs;
    if (now_ns - due_ns >= kTheBeatPeriodNs) {
        beat_drops_ += 1;
        beat_anchor_ns_ = now_ns - walked * kTheBeatPeriodNs;
        beat_lag_ms_ = 0;
    } else {
        beat_lag_ms_ = now_ns <= due_ns ? 0 : static_cast<int>((now_ns - due_ns) / kTheBeatNsPerMs);
    }
    beat_ordinal_ = walked;
    arm_the_next_beat(now_ns);
}

void MainWindow::beat_once() {
    ++beats_;
    const bool the_beat_was_running = in_the_beat_;
    in_the_beat_ = true;
    //   The clock's one call is the picture's, and the picture's operator arrives with the viewport's own ticket: a
    //   build that carries no such name has nothing to hand over, and the clock does not turn that absence into a
    //   refusal line thirty times a second.
    if (operators::Registry::instance().find(kThePictureCallName) != nullptr) {
        operators::OperatorResult answer;
        call(kThePictureCallName, operators::Params(), answer);
    }
    in_the_beat_ = the_beat_was_running;
    //   The one cell the beat moves is the playhead, because the clock is the picture's clock and the time view draws
    //   where it stands.
    time_view_->show_frame(static_cast<int>(host_.the_session().view().cursor()));
}

void MainWindow::note_the_call(const operators::OperatorCallEvent &) {}

void MainWindow::note_the_scope_closed(const operators::OperatorScopeReport &) {
    if (catching_up_ || in_the_beat_)
        return;
    catch_up();
}

void MainWindow::menu_row_triggered(const QString &name) { trigger(name.toStdString()); }

void MainWindow::close_the_panel(const QString &name) { the_panel_was_closed(the_cell_of_a_dock(name.toStdString())); }

void MainWindow::console_line_entered(const QString &code) { run_the_console_line(code.toStdString()); }

void MainWindow::language_pressed() {
    operators::Params params;
    params["language"] = language_code(the_language() == Language::Chinese ? Language::English : Language::Chinese);
    operators::OperatorResult answer;
    call("set_language", params, answer);
}

void MainWindow::progress_cancel_pressed() {
    operators::Params params;
    operators::OperatorResult answer;
    call("cancel_export", params, answer);
}

namespace {

//   What one request means, answered here: the port owns the wire, and this window owns the session a request runs
//   on, so the two things the port cannot do itself are done by this.
class TheWindowErrands final : public PortErrands {
  public:
    explicit TheWindowErrands(host::SessionHost &the_host) : the_host_(the_host) {}

    ScriptReport run_the_code(ScriptInterpreter &the_interpreter, const std::string &code) override {
        const operators::OperatorDoor::ScriptScope the_scope = the_host_.open_a_script_scope();
        return the_interpreter.run_fresh(code);
    }

    void cancel_the_export() override {
        operators::Params no_params;
        operators::OperatorResult ignored;
        (void)the_host_.call("cancel_export", no_params, ignored);
    }

  private:
    host::SessionHost &the_host_;
};

//   The port is drained on this window's own turn: one timer, one tick, one drain. A modal that is up holds the queue
//   (a request waits for the person, exactly as a click does), so the same tick reads the window's dialog state.
class TheDrain final {
  public:
    TheDrain(ControlPort &port, host::HostView &view) : port_(port), view_(view) {
        QObject::connect(&timer_, &QTimer::timeout, &timer_, [this]() { tick(); });
    }

    void start() {
        port_.attach_the_view(&view_);
        timer_.start(control_port_poll_interval_ms());
    }
    void stop() { timer_.stop(); }

  private:
    void tick() {
        port_.refresh_modal();
        port_.drain_once();
    }

    ControlPort &port_;
    host::HostView &view_;
    QTimer timer_;
};

struct PortWish {
    bool given = false;
    bool none = false;
    int port = 0;
    std::string problem;
};

PortWish the_wish_this_line_names(int argc, char **argv) {
    PortWish wish;
    for (int at = 1; at < argc; at++) {
        const std::string token = argv[at];
        if (token == "--no-port") {
            if (wish.none || wish.given) {
                wish.problem = "--no-port came with another port flag; this run takes one";
                return wish;
            }
            wish.none = true;
            continue;
        }
        if (token != "--port") {
            wish.problem = "'" + token + "' is not an argument of this gesture (it takes --port <n> and --no-port)";
            return wish;
        }
        if (at + 1 >= argc) {
            wish.problem = "--port needs a number after it (0 lets the system pick a free one)";
            return wish;
        }
        const std::string value = argv[++at];
        char *end = nullptr;
        const long number = std::strtol(value.c_str(), &end, 10);
        if (value.empty() || end == nullptr || *end != '\0' || number < 0 || number > 65535) {
            wish.problem = "--port " + value + " is not a port number (0 to 65535)";
            return wish;
        }
        wish.given = true;
        wish.port = static_cast<int>(number);
    }
    return wish;
}

//   The one switch a person can leave behind: a file under the portable data root saying whether the port is on. No
//   file is a new install, and a new install has it on.
bool the_port_is_on(std::string *reason, std::string *source) {
    *source = "default";
    const DataDirs dirs = resolve_data_dirs();
    if (dirs.root.empty()) {
        *reason = "no data root, so the switch has nowhere to live (the port stays on)";
        return true;
    }
    const std::string path = dirs.root + "/config/" + control_port_preference_file_name();
    std::ifstream input(path.c_str(), std::ios::binary);
    if (!input.good()) {
        *reason = "no " + path + " (a new install: the port is on unless that file says off)";
        return true;
    }
    *source = "preference";
    std::string value;
    std::getline(input, value);
    while (!value.empty() &&
           (value.back() == ' ' || value.back() == '\r' || value.back() == '\n' || value.back() == '\t'))
        value.pop_back();
    if (value == "off") {
        *reason = path + " says off";
        return false;
    }
    *reason = path + " says " + (value.empty() ? std::string("(nothing)") : value) + " (the port stays on)";
    return true;
}

std::string the_published_path() {
    const DataDirs dirs = resolve_data_dirs();
    if (dirs.root.empty())
        return std::string();
    return dirs.root + "/config/" + control_port_published_file_name();
}

bool write_the_published_file(const std::string &path, const PortWireStart &wire) {
    if (path.empty())
        return false;
    const std::filesystem::path parent = std::filesystem::path(path).parent_path();
    std::error_code failed;
    if (!parent.empty())
        std::filesystem::create_directories(parent, failed);
    std::ofstream output(path.c_str(), std::ios::binary | std::ios::trunc);
    if (!output.good())
        return false;
    std::string body = "{";
    body += json::quote("address") + ":" + json::quote(wire.address);
    body += "," + json::quote("port") + ":" + json::integer(wire.port);
    body += "," + json::quote("protocol") + ":" + json::quote(control_port_protocol());
    body += "," + json::quote("pid") + ":" + json::quote(std::to_string(QCoreApplication::applicationPid()));
    body += "," + json::quote("authentication") + ":" + json::quote("none");
    body += "," + json::quote("limits") + ":" + control_port_limits_json();
    body += "}\n";
    output << body;
    output.flush();
    return output.good();
}

std::string the_port_line(bool listening, const PortWireStart &wire, const std::string &file, const std::string &source,
                          const std::string &reason) {
    std::string line = "[PORT] listening=" + std::string(listening ? "1" : "0");
    line += " address=" + (listening ? wire.address : std::string(control_port_loopback_address()));
    line += " port=" + std::to_string(listening ? wire.port : 0);
    line += " protocol=" + std::string(control_port_protocol());
    line += " pid=" + std::to_string(QCoreApplication::applicationPid());
    line += " authentication=none";
    line += " limits=" + control_port_limits_text();
    line += " file=" + (file.empty() ? std::string("(none)") : file);
    line += " source=" + source;
    line += " reason=\"" + reason + "\"";
    return line;
}

}

int the_window_runs(int argc, char **argv) {
    const PortWish wish = the_wish_this_line_names(argc, argv);
    if (!wish.problem.empty()) {
        std::fprintf(stderr, "[FAIL] mmdm_gui_next: %s; nothing was done\n", wish.problem.c_str());
        std::fflush(stderr);
        return operators::kRefused;
    }
    if (const std::string refusal = the_platform_refusal(); !refusal.empty()) {
        std::fprintf(stderr, "%s\n", refusal.c_str());
        std::fflush(stderr);
        return operators::kRefused;
    }

    qInstallMessageHandler(print_the_qt_message);
    QGuiApplication app(argc, argv);
    QCoreApplication::setApplicationName("MikuMikuDream");
    QCoreApplication::setApplicationVersion(MMDM_VERSION);

    MainWindow window;
    app.processEvents();

    std::string reason;
    std::string source;
    bool port_is_on = the_port_is_on(&reason, &source);
    if (wish.none) {
        port_is_on = false;
        source = "command-line";
        reason = "--no-port turned it off for this run";
    } else if (wish.given) {
        source = "command-line";
        reason = "--port " + std::to_string(wish.port) + " (asked for on the command line)";
    }
    ControlPort port;
    PortWireStart wire;
    std::string file;
    if (port_is_on) {
        TheWindowErrands errands(window.host());
        port.use_the_errands(errands);
        wire = port.start_the_wire(wish.given ? wish.port : 0);
        if (wire.refused) {
            std::fprintf(stderr, "%s\n", wire.message.c_str());
            std::fflush(stderr);
            return wire.exit_code;
        }
        file = the_published_path();
        if (!file.empty() && !write_the_published_file(file, wire)) {
            std::fprintf(stderr,
                         "[WARN] the port file %s could not be written: this window answers on the loopback address,"
                         " but a later gesture cannot find the number it answers on\n",
                         file.c_str());
            std::fflush(stderr);
        }
    }
    std::fputs((the_port_line(port_is_on, wire, file, source, reason) + "\n").c_str(), stdout);
    std::fflush(stdout);

    TheDrain drain(port, window);
    if (port_is_on)
        drain.start();
    const int code = app.exec();
    drain.stop();
    port.stop();
    if (!file.empty())
        std::remove(file.c_str());
    return code == 0 ? operators::kJudgedYes : code;
}

}
}
