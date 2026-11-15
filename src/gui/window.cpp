#include "gui/window.h"

#include "gui/closable_dock.h"
#include "gui/file_dialogs.h"
#include "gui/language.h"
#include "gui/keymap.h"
#include "gui/reading_text.h"

#include "core/app_paths.h"
#include "core/log_line.h"
#include "core/project_value.h"
#include "gpu_render/gpu_frame.h"
#include "host/python_script.h"
#include "host/session_host.h"
#include "io/text_spelling.h"
#include "operators/picture.h"
#include "operators/registry.h"
#include "runtime/data_dirs.h"
#include "session/view_write.h"

#include <algorithm>

#include <QtCore/QCoreApplication>
#include <QtCore/QSize>
#include <QtCore/QString>
#include <QtCore/QTimer>
#include <QtGui/QAction>
#include <QtGui/QKeyEvent>
#include <QtGui/QResizeEvent>
#include <QtWidgets/QDockWidget>
#include <QtWidgets/QFrame>
#include <QtWidgets/QLabel>
#include <QtWidgets/QMenu>
#include <QtWidgets/QMenuBar>
#include <QtWidgets/QAbstractSpinBox>
#include <QtWidgets/QPlainTextEdit>
#include <QtWidgets/QApplication>
#include <QtWidgets/QLabel>
#include <QtWidgets/QLineEdit>
#include <QtWidgets/QTextEdit>
#include <QtWidgets/QProgressBar>
#include <QtWidgets/QScrollArea>
#include <QtWidgets/QSplitter>
#include <QtWidgets/QStatusBar>
#include <QtWidgets/QToolButton>
#include <QtWidgets/QTreeWidget>
#include <QtWidgets/QVBoxLayout>

#include <algorithm>
#include <cctype>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <map>
#include <utility>

namespace mmdm {
namespace gui {
namespace {

MainWindow *g_the_window = nullptr;

//   The size the window opens at. It is a default and not a promise: Qt widens a window whose labels ask for more
//   room, so the size the layout lands on belongs to the font and the language, not to this program.
const QSize kTheDefaultWindowSize(1280, 800);

//   The two numbers the central splitter divides by: the viewport takes the larger part and the timeline the rest,
//   and both move together when the window grows.
constexpr int kViewportStretch = 72;
constexpr int kTimeViewStretch = 28;

//   The beat is a grid of whole periods and not a pause between two beats: the next one is due one period after the one
//   it follows, so a beat whose work overruns drops the beats it missed instead of stretching the period. A period that
//   carries the work in it makes the world walk slower than the clock it is watched by.
constexpr std::int64_t kTheBeatPeriodNs = 1000000000LL / kTimelineFPS;
constexpr std::int64_t kTheBeatNsPerMs = 1000000LL;

std::int64_t the_time_now_ns() {
    return std::chrono::duration_cast<std::chrono::nanoseconds>(std::chrono::steady_clock::now().time_since_epoch())
        .count();
}

//   The wait until that due moment, in whole milliseconds: a beat already due waits the one millisecond a timer needs.
int the_wait_ms(std::int64_t due_ns, std::int64_t now_ns) {
    const std::int64_t rounded = (due_ns - now_ns + kTheBeatNsPerMs / 2) / kTheBeatNsPerMs;
    return static_cast<int>(rounded < 1 ? 1 : rounded);
}

const char *const kDeleteModelName = "delete_model";

//   Whether this run has a window on a display: the offscreen platform builds the same tree and shows it to nobody, so
//   a session born for it is born the way a run with no window is.
bool the_run_has_a_real_window() { return QApplication::platformName() != QString::fromUtf8("offscreen"); }

QMenu *add_a_menu(QMenuBar *bar, const char *object_name, const QString &title) {
    QMenu *menu = bar->addMenu(title);
    menu->setObjectName(QString::fromUtf8(object_name));
    return menu;
}

QString the_language_line() {
    return mmdm::gui::tr("status.language")
        .arg(mmdm::gui::tr(std::string("language.") + language_code(the_language())));
}

}

const char *const MainWindow::kTheWindowName = "mmdm_main_window";

MainWindow *the_window_of_this_run() { return g_the_window; }

void note_the_window(MainWindow &window) { g_the_window = &window; }

void forget_the_window(MainWindow &window) {
    if (g_the_window == &window)
        g_the_window = nullptr;
}

bool MainWindow::modal_is_up() { return a_dialog_is_up_; }

ViewportSite MainWindow::the_viewport_site() const {
    ViewportSite site;
    if (viewport_ == nullptr)
        return site;
    site.width = viewport_->width();
    site.height = viewport_->height();
    return site;
}

MainWindow::MainWindow(QWidget *parent) : QMainWindow(parent), host_(the_run_has_a_real_window()) {
    note_the_window(*this);
    setObjectName(QString::fromUtf8(kTheWindowName));
    resize(kTheDefaultWindowSize);

    //   The console's dock is made first so that the bottom area it will come back into exists before any other dock
    //   claims one; it starts hidden, exactly like the View menu row says.
    console_ = std::make_unique<ConsolePanel>(this);
    addDockWidget(Qt::BottomDockWidgetArea, console_->dock());
    console_->dock()->hide();
    console_->set_close_callback([this] { this->the_panel_was_closed(session::AppPanel::Console); });
    console_->set_line_entered([this](const std::string &code) {
        operators::Params params;
        params["code"] = code;
        operators::OperatorResult answer;
        call("console", params, answer);
    });

    offscreen_ = make_the_offscreen_frame();
    //   设备在这一扇窗口手里：渲染器表是函数表，渲染帧那条调用问不到控件，所以这一跑把它挂在这一格上。
    set_the_offscreen_frame_provider([this] { return offscreen_.get(); });
    build_the_menus();
    build_the_central_area();
    build_the_docks();
    build_the_status_bar();

    operators::OperatorDoor::instance().listen(*this);
    the_beat_ = new QTimer(this);
    the_beat_->setObjectName(QString::fromUtf8("mmdm_beat"));
    //   A whole-millisecond request is lifted onto the system clock's own grid, so the timer is asked for the precise one.
    the_beat_->setTimerType(Qt::PreciseTimer);
    //   The next beat is armed by the beat that is done: the clock never calls a second time from inside one it is running.
    the_beat_->setSingleShot(true);
    QObject::connect(the_beat_, &QTimer::timeout, this, [this] { the_beat_arrived(); });
    start_the_beat();
    //   Every key of this window passes this filter before the focused widget: what the keymap names is answered here,
    //   whatever widget holds the focus.
    QCoreApplication::instance()->installEventFilter(this);

    retranslate();
    catch_up();
}

MainWindow::~MainWindow() {
    if (the_beat_ != nullptr)
        stop_the_beat();
    operators::OperatorDoor::instance().stop_listening(*this);
    forget_the_window(*this);
    //   这一扇走了，它挂上去的那一格一起摘下来：设备交给下面那一句点名还回去。
    set_the_offscreen_frame_provider(nullptr);
    //   这一扇窗口走了，离屏那一台设备就点名还回去（QApplication 还活着，宿主比窗口活得久）：那一行说的是这一跑
    //   真建过什么（devices/targets/pipelines），不是一个从不存在的设备编出来的读数。
    if (offscreen_ != nullptr) {
        const std::string released = offscreen_->release();
        if (!released.empty()) {
            std::fprintf(stdout, "%s\n", mmdm::log_line(mmdm::LogLevel::Ok, released).c_str());
            std::fflush(stdout);
        }
        offscreen_.reset();
    }
}

void MainWindow::build_the_menus() {
    QMenuBar *bar = menuBar();
    bar->setObjectName(QString::fromUtf8("mmdm_menubar"));
    std::map<std::string, QMenu *> menus;
    for (const MenuTitle &one : the_menus())
        menus[one.object_name] = add_a_menu(bar, one.object_name, a_menu_title(one.object_name));
    for (const MenuAction &row : the_menu_actions()) {
        const auto found = menus.find(row.menu);
        if (found == menus.end())
            continue;
        QMenu *menu = found->second;
        if (row.separator_before)
            menu->addSeparator();
        QAction *action = menu->addAction(an_action_label(row.name));
        action->setObjectName(QString::fromStdString(row.name));
        action->setStatusTip(an_action_tip(row.name));
        if (the_row_holds_a_cell(row))
            action->setCheckable(true);
        //   The combination a menu row carries is the keymap's own answer, so the menu and the keyboard read one table.
        //   It is a widget shortcut because the keyboard reaches this window through one entry that a focused text input
        //   keeps for itself: the shortcut here is the hint beside the row, not a second way into the same call.
        if (const KeyRow *key = find_a_key_row_of_a_menu_row(row.name)) {
            action->setShortcut(QKeySequence(QString::fromStdString(key_combination_text(*key))));
            action->setShortcutContext(Qt::WidgetShortcut);
        }
        const std::string name = row.name;
        QObject::connect(action, &QAction::triggered, this, [this, name] { this->trigger(name); });
        rows_.push_back(row.name);
    }
}

void MainWindow::build_the_central_area() {
    central_ = new QSplitter(Qt::Vertical, this);
    central_->setObjectName(QString::fromUtf8("mmdm_central"));
    central_->setChildrenCollapsible(false);

    viewport_ = new Viewport(central_);
    central_->addWidget(viewport_);
    viewport_->set_pointer_callback([this](const PointerEvent &event) { this->the_pointer_arrived(event); });

    time_view_ = new TimeView(central_);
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
    central_->addWidget(time_view_);
    central_->setStretchFactor(0, kViewportStretch);
    central_->setStretchFactor(1, kTimeViewStretch);
    central_->setSizes({kViewportStretch, kTimeViewStretch});
    setCentralWidget(central_);
}

void MainWindow::build_the_docks() {
    ClosableDock *structure_dock = new ClosableDock(mmdm::gui::tr("dock.structure"), this);
    dock_structure_ = structure_dock;
    dock_structure_->setObjectName(QString::fromUtf8("mmdm_dock_structure"));
    //   The title bar's close is the View menu row's call: this dock's own cell is written off here, so the refresh
    //   that follows reads the dock as closed instead of putting it back.
    structure_dock->set_close_callback([this] { this->the_panel_was_closed(session::AppPanel::Structure); });
    QTreeWidget *tree = new QTreeWidget(dock_structure_);
    structure_ = std::make_unique<StructureView>(tree);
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
    dock_structure_->setWidget(tree);
    addDockWidget(Qt::LeftDockWidgetArea, dock_structure_);

    ClosableDock *properties_dock = new ClosableDock(mmdm::gui::tr("dock.properties"), this);
    dock_properties_ = properties_dock;
    dock_properties_->setObjectName(QString::fromUtf8("mmdm_dock_properties"));
    properties_dock->set_close_callback([this] { this->the_panel_was_closed(session::AppPanel::Properties); });
    //   The panel scrolls inside its own row, so how tall its cells are cannot decide how many pixels the console below
    //   it gets: this dock's minimum height is the scroll area's, not the content's.
    QScrollArea *scroll = new QScrollArea(dock_properties_);
    scroll->setObjectName(QString::fromUtf8("mmdm_properties_scroll"));
    scroll->setWidgetResizable(true);
    scroll->setFrameShape(QFrame::NoFrame);
    scroll->setMinimumWidth(PropertiesPanel::minimum_width());
    QWidget *body = new QWidget();
    scroll->setWidget(body);
    dock_properties_->setWidget(scroll);
    addDockWidget(Qt::RightDockWidgetArea, dock_properties_);
    properties_ = std::make_unique<PropertiesPanel>(body);
    properties_->set_commit_callback([this](const std::string &component, double value, std::string *problem) {
        return this->land_a_field(component, value, "commit", problem);
    });
    properties_->set_preview_callback([this](const std::string &component, double value, std::string *problem) {
        return this->land_a_field(component, value, "typing", problem);
    });
    properties_->set_cancel_callback([this] {
        operators::Params params;
        operators::Params cancel;
        cancel["component"] = properties_ != nullptr ? properties_->selected_morph() : std::string();
        cancel["phase"] = "cancel";
        operators::OperatorResult answer;
        call("properties_field", cancel, answer);
    });

    ClosableDock *help_dock = new ClosableDock(mmdm::gui::tr("dock.help"), this);
    dock_help_ = help_dock;
    dock_help_->setObjectName(QString::fromUtf8("mmdm_dock_help"));
    help_dock->set_close_callback([this] { this->the_panel_was_closed(session::AppPanel::Help); });
    help_text_ = new QPlainTextEdit(dock_help_);
    help_text_->setObjectName(QString::fromUtf8("mmdm_help_text"));
    help_text_->setReadOnly(true);
    dock_help_->setWidget(help_text_);
    addDockWidget(Qt::BottomDockWidgetArea, dock_help_);
    dock_help_->hide();
}

void MainWindow::build_the_status_bar() {
    QStatusBar *bar = statusBar();
    bar->setObjectName(QString::fromUtf8("mmdm_statusbar"));
    status_ = bar;
    status_port_ = new QLabel(bar);
    status_port_->setObjectName(QString::fromUtf8("mmdm_statusbar_port"));
    status_port_->setText(QString());
    bar->addPermanentWidget(status_port_);
    status_language_ = new QToolButton(bar);
    status_language_->setObjectName(QString::fromUtf8("mmdm_statusbar_language"));
    status_language_->setFocusPolicy(Qt::NoFocus);
    status_language_->setAutoRaise(true);
    status_language_->setFixedHeight(QFontMetrics(bar->font()).height());
    bar->addPermanentWidget(status_language_);
    //   The export's progress cell: it is part of the status line, it stands hidden while no bake runs, and the
    //   progress reading of the export family is what fills it.
    progress_ = new QProgressBar(bar);
    progress_->setObjectName(QString::fromUtf8("mmdm_progress"));
    progress_->setRange(0, 1);
    progress_->setValue(0);
    progress_->setTextVisible(true);
    progress_->setMinimumWidth(240);
    progress_->setVisible(false);
    bar->addPermanentWidget(progress_);
    progress_cancel_ = new QToolButton(bar);
    progress_cancel_->setObjectName(QString::fromUtf8("mmdm_progress_cancel"));
    progress_cancel_->setAutoRaise(true);
    progress_cancel_->setFocusPolicy(Qt::NoFocus);
    progress_cancel_->setFixedHeight(QFontMetrics(bar->font()).height());
    progress_cancel_->setVisible(false);
    bar->addPermanentWidget(progress_cancel_);
    QObject::connect(progress_cancel_, &QToolButton::clicked, this, [this] {
        operators::Params params;
        operators::OperatorResult answer;
        call("cancel_export", params, answer);
    });
    QObject::connect(status_language_, &QToolButton::clicked, this, [this] {
        operators::Params params;
        params["language"] = language_code(the_language() == Language::Chinese ? Language::English : Language::Chinese);
        operators::OperatorResult answer;
        call("set_language", params, answer);
    });
}

void MainWindow::retranslate() {
    for (const MenuTitle &one : the_menus()) {
        for (QAction *menu_action : menuBar()->actions()) {
            if (menu_action->menu() == nullptr ||
                menu_action->menu()->objectName() != QString::fromUtf8(one.object_name))
                continue;
            menu_action->menu()->setTitle(a_menu_title(one.object_name));
        }
    }
    for (const MenuAction &row : the_menu_actions()) {
        if (QAction *action = the_row_action(row.name)) {
            action->setText(an_action_label(row.name));
            action->setStatusTip(an_action_tip(row.name));
        }
    }
    if (dock_structure_ != nullptr)
        dock_structure_->setWindowTitle(mmdm::gui::tr("dock.structure"));
    if (dock_properties_ != nullptr)
        dock_properties_->setWindowTitle(mmdm::gui::tr("dock.properties"));
    if (dock_help_ != nullptr)
        dock_help_->setWindowTitle(mmdm::gui::tr("dock.help"));
    if (console_ != nullptr)
        console_->retranslate();
    if (structure_ != nullptr)
        structure_->retranslate();
    if (properties_ != nullptr)
        properties_->retranslate();
    if (time_view_ != nullptr)
        time_view_->retranslate();
    if (status_language_ != nullptr)
        status_language_->setText(the_language_line());
    the_title_follows_the_save_point();
}

QAction *MainWindow::the_row_action(const std::string &name) const {
    return findChild<QAction *>(QString::fromStdString(name));
}

void MainWindow::set_the_row_tick(const std::string &name, bool on) {
    if (QAction *action = the_row_action(name); action != nullptr && action->isCheckable())
        action->setChecked(on);
}

bool MainWindow::the_row_tick(const std::string &name) const {
    const QAction *action = the_row_action(name);
    return action != nullptr && action->isChecked();
}

std::string MainWindow::the_menu_titles() const {
    QStringList titles;
    for (QAction *action : menuBar()->actions()) {
        if (action->menu() == nullptr)
            continue;
        QString title = action->text();
        title.remove(QLatin1Char('&'));
        titles << title;
    }
    return titles.join(QLatin1Char(',')).toStdString();
}

int MainWindow::rows_in_the_menu(const std::string &menu) const {
    const QMenu *found = findChild<QMenu *>(QString::fromStdString(menu));
    return found == nullptr ? 0 : found->actions().size();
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
    if (ConsolePanel *panel = console(); panel != nullptr) {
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
    note_a_dialog_opened(true);
    const std::string path = ask_for_a_path(this, *kind, problem);
    note_a_dialog_opened(false);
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
        //   A script that refused answers with its own sentence: that line already names the call and the reason, so
        //   the row hands it on instead of writing a second prefix in front of it.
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
    //   The status line carries the five cells the session stands on, or the verdict of the call that failed. The prose
    //   of an answer is that answer's own and never a status line.
    say(status == operators::CallStatus::Ran && answer.ok ? the_status_text() : "failed: " + said);
    if (row->name == "mmdm_action_quit" || row->name == "mmdm_action_help_usage" ||
        row->name == "mmdm_action_help_about")
        return said;
    return said;
}

void MainWindow::say(const std::string &text) {
    status_text_ = text;
    if (status_ != nullptr)
        status_->showMessage(QString::fromStdString(text));
}

std::string MainWindow::the_status_text() const {
    const session::Session &the = host_.the_session();
    const GestureOverride &candidate = the.view().candidate();
    std::string text = "session: undo_depth=" + std::to_string(the.history().depth()) +
                       " undo_cursor=" + std::to_string(the.history().cursor()) +
                       " physics=" + (the.edit().project().session().physics ? "on" : "off") +
                       " preview=" + (the.view().preview().empty() ? std::string("-") : the.view().preview()) +
                       " candidate_poses=" + std::to_string(candidate.bones.size());
    return text;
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
    if (viewport_ != nullptr)
        viewport_->setVisible(panels.viewport);
    if (time_view_ != nullptr)
        time_view_->setVisible(panels.timeline);
    if (dock_structure_ != nullptr)
        dock_structure_->setVisible(panels.structure);
    if (dock_properties_ != nullptr)
        dock_properties_->setVisible(panels.properties);
    if (console_ != nullptr)
        console_->set_visible(panels.console);
    if (dock_help_ != nullptr)
        dock_help_->setVisible(panels.help);
}

//   A dock's title bar asked to close: the panel it stands for is switched off by the call the View menu row makes, so
//   the View is written and the refresh that follows reads the panel as closed. The hide the View asks for sends no
//   close event, so nothing the View does comes back here as a second close.
void MainWindow::the_panel_was_closed(session::AppPanel panel) {
    //   A call that is running lands the view it hands back when it returns, and a write made inside it would be gone,
    //   so a close such a call caused waits for the event loop it returns to.
    if (operators::OperatorDoor::instance().depth() != 0) {
        QTimer::singleShot(0, this, [this, panel] {
            //   A panel somebody showed again in the meantime is not closed by the close this one is late for.
            if (!this->the_pane_is_shown(panel))
                this->the_panel_was_closed(panel);
        });
        return;
    }
    const bool *cell = session::the_panel_cell(&host_.the_session().view().panels(), panel);
    if (cell == nullptr || !*cell)
        return;
    operators::Params params;
    params["panel"] = session::app_panel_name(panel);
    params["on"] = "off";
    operators::OperatorResult answer;
    call("switch_panel", params, answer);
}

//   The cell a dock is the face of: one dock, one cell. The name asked here is one the_dock_named already answered.
session::AppPanel MainWindow::the_cell_of_a_dock(const std::string &name) const {
    if (name == "structure")
        return session::AppPanel::Structure;
    if (name == "properties")
        return session::AppPanel::Properties;
    if (name == "help")
        return session::AppPanel::Help;
    return session::AppPanel::Console;
}

void MainWindow::refresh_the_menus() {
    const session::Session &the = host_.the_session();
    const session::View &view = the.view();
    for (const MenuAction &row : the_menu_actions()) {
        QAction *action = the_row_action(row.name);
        if (action == nullptr)
            continue;
        if (action->isCheckable()) {
            bool checked = false;
            if (row.command == "set_preview") {
                for (const ActionArg &arg : row.args) {
                    if (arg.name == "name")
                        checked = !arg.value.empty() && view.preview() == arg.value;
                }
            } else if (row.command == "switch_physics") {
                checked = the.edit().project().session().physics;
            } else if (row.command == "attach_view") {
                checked = view.attached();
            } else if (row.command == "switch_panel") {
                for (const ActionArg &arg : row.args) {
                    session::AppPanel which = session::AppPanel::Viewport;
                    if (arg.name == "panel" && session::app_panel_from_name(arg.value, &which)) {
                        const bool *cell = session::the_panel_cell(&view.panels(), which);
                        checked = cell != nullptr && *cell;
                    }
                }
            } else if (row.command == "render_display") {
                for (const ActionArg &arg : row.args) {
                    if (arg.name == "gizmo")
                        checked = view.display().gizmo;
                    else if (arg.name == "grid")
                        checked = view.display().grid;
                    else if (arg.name == "axes")
                        checked = view.display().axes;
                    else if (arg.name == "overlay")
                        checked = view.overlay();
                }
            }
            action->setChecked(checked);
        }
        action->setEnabled(the_row_can_act(row));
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

//   The panel is filled from two answers and from nothing else: the state of the session (which model it stands on, the
//   frame, the undo stack and the selection) is the summary, and the properties of the selection are the numbers. Both
//   are read on every refresh, so a state that moved is a panel that moved.
void MainWindow::refresh_the_properties() {
    if (properties_ == nullptr || dock_properties_ == nullptr || !dock_properties_->isVisible())
        return;
    operators::OperatorResult state;
    operators::OperatorResult selection;
    const operators::CallStatus state_status = host_.call("state", operators::Params(), state);
    const operators::CallStatus selection_status = host_.call("properties", operators::Params(), selection);
    if (state_status != operators::CallStatus::Ran || selection_status != operators::CallStatus::Ran)
        return;
    properties_->refresh(state.reading.text, selection.reading.text);
}

//   The title says whether the value still stands on the save point, and the state reading is the one place that
//   comparison is made: the window copies that cell out instead of holding a second save point beside it.
void MainWindow::the_title_follows_the_save_point() {
    operators::OperatorResult answer;
    if (host_.call("state", operators::Params(), answer) != operators::CallStatus::Ran)
        return;
    const QString title = mmdm::gui::tr("window.title") +
                          (truth_cell(answer.reading.text, "dirty") ? QString::fromUtf8(" *") : QString());
    if (title != windowTitle())
        setWindowTitle(title);
}

//   A morph weight lives in [0, 1], which is the slider's own range and the morph-key door's domain. The cell lets any
//   number be typed and the door holds every phase inside it; the confirm shows the number it landed, so this layer
//   names the same two ends the door does.
constexpr double kTheWeightLow = 0.0;
constexpr double kTheWeightHigh = 1.0;

//   One field of the panel, landed on the entry that owns its subject: a pose component is one number of the selected
//   bone's pose, the morph cell is one weight of the selected morph, and a camera cell is one number of the scene
//   camera's framing. The panel speaks the numbers a person reads, so a camera number is turned back into the data
//   layer's language here, and a switch cell arrives as the 1 and 0 its entry takes. Typing holds the number as it was
//   typed; the confirm is the one moment a number is closed - a camera angle folded into [-180, 180] - and the cells show
//   what it landed. No phase of this door writes a key: the Return that does is keypose (it reads this candidate first).
bool MainWindow::land_a_field(const std::string &component, double value, const char *phase, std::string *problem) {
    const bool typing = std::string(phase) == "typing";
    operators::Params params;
    const char *entry = "properties_field";
    //   What the confirm landed in the panel's own language, when the cell that has to show it back is not the pose
    //   entry's: the pose cells are written back by the entry that computed their numbers.
    double confirmed = value;
    bool show_it = false;
    //   The one place that decides the panel never lands a key: the two entries above the pose one take a phase, and the
    //   panel always asks for the one that holds the number as the gesture candidate.
    if (component == PropertiesPanel::the_morph_component()) {
        entry = "edit_morph";
        params["morph"] = properties_ != nullptr ? properties_->selected_morph() : std::string();
        confirmed = std::clamp(value, kTheWeightLow, kTheWeightHigh);
        params["weight"] = io::number_text(confirmed);
        params["phase"] = "preview";
        //   The cell shows the weight the candidate landed, which is the nearer end of the range for a number typed
        //   outside it: the picture, the cell and the key all carry the one number.
        show_it = !typing;
    } else if (PropertiesPanel::is_a_camera_component(component)) {
        entry = "edit_camera";
        if (!typing) {
            //   An angle is the one number the confirm changes without changing the framing: 200 degrees and -160 are
            //   the same turn, so the cell is written back with the smaller spelling of it.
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
        //   A preview names no text: the cell already holds the words the hand put there, and a formatted number written
        //   back into it on every press would move the caret and round the next digit away.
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
    //   The two panes of one splitter share one length: the pane named keeps its own floor and the other keeps its, so
    //   what is left is this pane's ceiling.
    const auto between = [](int total, int own_minimum, int other_minimum) {
        PaneExtent out;
        out.minimum = own_minimum;
        out.maximum = total - other_minimum;
        if (out.maximum < out.minimum)
            out.maximum = out.minimum;
        return out;
    };
    switch (panel) {
    case session::AppPanel::Viewport:
        if (central_ == nullptr || viewport_ == nullptr || time_view_ == nullptr)
            return extent;
        return between(central_->height() - central_->handleWidth(), viewport_->minimumHeight(),
                       time_view_->minimumHeight());
    case session::AppPanel::Timeline:
        if (central_ == nullptr || viewport_ == nullptr || time_view_ == nullptr)
            return extent;
        return between(central_->height() - central_->handleWidth(), time_view_->minimumHeight(),
                       viewport_->minimumHeight());
    case session::AppPanel::Structure:
        if (dock_structure_ == nullptr || centralWidget() == nullptr)
            return extent;
        return between(dock_structure_->width() + centralWidget()->width(), dock_structure_->minimumSizeHint().width(),
                       centralWidget()->minimumSizeHint().width());
    case session::AppPanel::Properties:
        if (dock_properties_ == nullptr || centralWidget() == nullptr)
            return extent;
        return between(dock_properties_->width() + centralWidget()->width(),
                       dock_properties_->minimumSizeHint().width(), centralWidget()->minimumSizeHint().width());
    case session::AppPanel::Console: {
        QDockWidget *dock = console_ != nullptr ? console_->dock() : nullptr;
        if (dock == nullptr || centralWidget() == nullptr)
            return extent;
        return between(dock->height() + centralWidget()->height(), dock->minimumSizeHint().height(),
                       centralWidget()->minimumSizeHint().height());
    }
    case session::AppPanel::Help:
        break;
    }
    return extent;
}

int MainWindow::the_pane_pixels(session::AppPanel panel) const {
    switch (panel) {
    case session::AppPanel::Viewport:
        return viewport_ != nullptr ? viewport_->height() : 0;
    case session::AppPanel::Timeline:
        return time_view_ != nullptr ? time_view_->height() : 0;
    case session::AppPanel::Structure:
        return dock_structure_ != nullptr ? dock_structure_->width() : 0;
    case session::AppPanel::Properties:
        return dock_properties_ != nullptr ? dock_properties_->width() : 0;
    case session::AppPanel::Console:
        return console_ != nullptr && console_->dock() != nullptr ? console_->dock()->height() : 0;
    case session::AppPanel::Help:
        break;
    }
    return 0;
}

bool MainWindow::the_pane_is_shown(session::AppPanel panel) const {
    switch (panel) {
    case session::AppPanel::Viewport:
        return viewport_ != nullptr && viewport_->isVisible();
    case session::AppPanel::Timeline:
        return time_view_ != nullptr && time_view_->isVisible();
    case session::AppPanel::Structure:
        return dock_structure_ != nullptr && dock_structure_->isVisible();
    case session::AppPanel::Properties:
        return dock_properties_ != nullptr && dock_properties_->isVisible();
    case session::AppPanel::Console:
        return console_ != nullptr && console_->dock() != nullptr && console_->dock()->isVisible();
    case session::AppPanel::Help:
        return dock_help_ != nullptr && dock_help_->isVisible();
    }
    return false;
}

bool MainWindow::put_the_pane_at(session::AppPanel panel, int pixels) {
    const PaneExtent extent = the_pane_extent(panel);
    if (!the_pane_is_shown(panel) || pixels < extent.minimum || pixels > extent.maximum)
        return false;
    switch (panel) {
    case session::AppPanel::Viewport:
    case session::AppPanel::Timeline: {
        if (central_ == nullptr)
            return false;
        const int total = central_->height() - central_->handleWidth();
        const int viewport_pixels = panel == session::AppPanel::Viewport ? pixels : total - pixels;
        central_->setSizes({viewport_pixels, total - viewport_pixels});
        the_divider_was_placed_ = true;
        return true;
    }
    case session::AppPanel::Structure:
        if (dock_structure_ == nullptr)
            return false;
        resizeDocks({dock_structure_}, {pixels}, Qt::Horizontal);
        return true;
    case session::AppPanel::Properties:
        if (dock_properties_ == nullptr)
            return false;
        resizeDocks({dock_properties_}, {pixels}, Qt::Horizontal);
        return true;
    case session::AppPanel::Console: {
        QDockWidget *dock = console_ != nullptr ? console_->dock() : nullptr;
        if (dock == nullptr)
            return false;
        resizeDocks({dock}, {pixels}, Qt::Vertical);
        return true;
    }
    case session::AppPanel::Help:
        break;
    }
    return false;
}

bool MainWindow::the_focus_is_a_text_input() const {
    const QWidget *focus = QApplication::focusWidget();
    if (focus == nullptr)
        focus = focusWidget();
    return qobject_cast<const QLineEdit *>(focus) != nullptr ||
           qobject_cast<const QPlainTextEdit *>(focus) != nullptr ||
           qobject_cast<const QTextEdit *>(focus) != nullptr ||
           qobject_cast<const QAbstractSpinBox *>(focus) != nullptr;
}

QWidget *MainWindow::the_widget_named(const std::string &name) const {
    return findChild<QWidget *>(QString::fromStdString(name));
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

QDockWidget *MainWindow::the_dock_named(const std::string &name) const {
    if (name == "structure")
        return dock_structure_;
    if (name == "properties")
        return dock_properties_;
    if (name == "help")
        return dock_help_;
    if (name == "console")
        return console_ != nullptr ? console_->dock() : nullptr;
    return nullptr;
}

std::vector<std::string> MainWindow::the_focusable_names() const {
    std::vector<std::string> names;
    const QWidget *candidates[] = {viewport_,
                                   time_view_ != nullptr ? time_view_->grid() : nullptr,
                                   time_view_ != nullptr ? time_view_->frame_box() : nullptr,
                                   dock_structure_ != nullptr ? dock_structure_->widget() : nullptr,
                                   properties_ != nullptr ? properties_->body() : nullptr,
                                   console_ != nullptr ? console_->input_widget() : nullptr};
    for (const QWidget *one : candidates) {
        if (one == nullptr)
            continue;
        names.push_back(one->objectName().toStdString());
    }
    return names;
}

bool MainWindow::set_the_focus_to(const std::string &name, std::string *problem) {
    QWidget *widget = the_widget_named(name);
    if (widget == nullptr || !widget->isEnabled()) {
        std::string known;
        for (const std::string &one : the_focusable_names())
            known += (known.empty() ? "" : ", ") + one;
        if (problem != nullptr)
            *problem = "'" + name +
                       "' is not a widget of this window the keyboard can go to (the ones it can right now: " +
                       (known.empty() ? std::string("none") : known) + ")";
        return false;
    }
    widget->setFocus(Qt::OtherFocusReason);
    return true;
}

std::string MainWindow::the_focus_name() const {
    const QWidget *focus = QApplication::focusWidget();
    if (focus == nullptr)
        focus = focusWidget();
    return focus == nullptr ? std::string() : focus->objectName().toStdString();
}

//   The help text and the view that shows the panel it stands in: the text a call put there and the cell that shows it
//   are one thing, so the call hands both back and lands them together.
session::View MainWindow::show_the_help(const std::string &payload) {
    if (help_text_ != nullptr)
        help_text_->setPlainText(QString::fromStdString(payload));
    const session::View &view = host_.the_session().view();
    session::AppViewFlags panels = view.panels();
    bool *cell = session::the_panel_cell(&panels, session::AppPanel::Help);
    if (cell == nullptr || *cell)
        return view;
    *cell = true;
    return session::write_the_panels(view, panels);
}

//   The rows this filter takes off the focused widget: a printable letter or digit, which the structure tree's keyboard
//   search and the time view's own search would swallow, and the three keys of a gesture no widget has a use for. A row
//   that names a key a widget navigates with is not here: the widget gets it first, and what it lets through arrives at
//   keyPressEvent on the way up.
bool the_row_is_taken_from_the_focus(const KeyRow &row) {
    const std::string name = row.key;
    if (name.size() == 1)
        return std::isalnum(static_cast<unsigned char>(name[0])) != 0;
    return name == "space" || name == "escape" || name == "return";
}

//   The keymap read before the focused widget rather than after it, for the rows above: a widget that keeps a printable
//   key for its own keyboard search would answer a press the user aimed at a command. A text input keeps every key it
//   needs, and a menu or a dialog on top answers its own rows.
bool MainWindow::eventFilter(QObject *watched, QEvent *event) {
    if (event == nullptr || event->type() != QEvent::KeyPress)
        return QMainWindow::eventFilter(watched, event);
    const QWidget *receiver = qobject_cast<QWidget *>(watched);
    if (receiver == nullptr || (receiver != this && !isAncestorOf(receiver)))
        return QMainWindow::eventFilter(watched, event);
    //   A menu and a dialog are windows of their own: their arrows, their Enter and their Escape answer their own rows,
    //   and a question this window puts to the person is not one of the keymap's commands.
    if (QApplication::activePopupWidget() != nullptr || QApplication::activeModalWidget() != nullptr || modal_is_up() ||
        the_focus_is_a_text_input())
        return QMainWindow::eventFilter(watched, event);
    const QKeyEvent *key = static_cast<QKeyEvent *>(event);
    const KeyRow *row =
        find_a_key_row(key->key(), (key->modifiers() & Qt::ControlModifier) != 0,
                       (key->modifiers() & Qt::ShiftModifier) != 0, (key->modifiers() & Qt::AltModifier) != 0);
    if (row == nullptr || !the_row_is_taken_from_the_focus(*row))
        return QMainWindow::eventFilter(watched, event);
    event->accept();
    run_a_key_row(*row);
    return true;
}

//   The rows the filter left alone, when the widget they went to did not use them: the keymap says what this
//   combination does, and the row it names says which of the three landings the press takes. A text input keeps its
//   keys to itself, so typing a letter into a field never starts a drag or moves the cursor.
void MainWindow::keyPressEvent(QKeyEvent *event) {
    if (event == nullptr || the_focus_is_a_text_input()) {
        QMainWindow::keyPressEvent(event);
        return;
    }
    const KeyRow *row =
        find_a_key_row(event->key(), (event->modifiers() & Qt::ControlModifier) != 0,
                       (event->modifiers() & Qt::ShiftModifier) != 0, (event->modifiers() & Qt::AltModifier) != 0);
    if (row == nullptr) {
        QMainWindow::keyPressEvent(event);
        return;
    }
    event->accept();
    run_a_key_row(*row);
}

std::string MainWindow::run_a_key_row(const KeyRow &row) {
    if (row.landing == KeyLanding::MenuRow)
        return trigger(row.target);
    operators::Params params;
    if (row.landing == KeyLanding::ViewportKey)
        params["key"] = row.key;
    operators::OperatorResult answer;
    const operators::CallStatus status = call(the_landing_name(row), params, answer);
    return status == operators::CallStatus::Ran ? (answer.ok ? answer.reading.text : answer.refusal)
                                                : operators::call_status_text(status, answer.ok);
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
    if (structure_ != nullptr)
        structure_->show_rows(rows, marked, the_main);
    if (time_view_ != nullptr) {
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
                              the.view().cursor(), the.view().playing(), the.edit().fps());
    }
    apply_the_panels();
    refresh_the_menus();
    refresh_the_properties();
    the_title_follows_the_save_point();
    say(the_status_text());
    catching_up_ = false;
}

//   Which call one pointer event is: the left and the right button are the gizmo's (a pick, the handle it grabs, and
//   the two ways a drag a key began ends), the middle button and the wheel are the view's own navigation. A move with
//   no button held is the drag of a g or r key, which follows the pointer alone; with no such drag it is nothing at all.
const char *the_call_of_this_pointer(const PointerEvent &event, bool a_modal_drag_runs) {
    if (event.phase == "wheel")
        return "view_mouse";
    if (event.button == "middle")
        return "view_mouse";
    if (event.button == "left" || event.button == "right")
        return "gizmo_mouse";
    if (a_modal_drag_runs && event.phase == "move")
        return "gizmo_mouse";
    return nullptr;
}

void MainWindow::the_pointer_arrived(const PointerEvent &event) {
    const session::GizmoGesture &gesture = host_.the_session().view().gesture();
    const char *const name = the_call_of_this_pointer(event, gesture.modal_dragging);
    if (name == nullptr)
        return;
    const bool the_gizmo = std::string(name) == "gizmo_mouse";
    //   A gizmo move or release with no drag behind it belongs to a plain click: the press already picked, there is
    //   nothing to follow and nothing to end. The machine's refusal for those two is for a caller asking for one on its
    //   own. The view's own navigation is not a drag of the gizmo's, so its moves are untouched.
    if (the_gizmo && (event.phase == "move" || event.phase == "release") && !gesture.dragging)
        return;
    operators::Params params;
    params["phase"] = event.phase;
    params["x"] = std::to_string(event.x);
    params["y"] = std::to_string(event.y);
    if (the_gizmo) {
        if (event.ctrl)
            params["ctrl"] = "on";
        //   Which button this press is about: a bare move carries none, and the drag a key began reads it to tell the
        //   left hand (end it here) from the right one (drop it).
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
    //   A call of somebody else's is open -- a script, or another call's own pump: this beat does not open a second one
    //   inside it, and the clock arms the beat that comes after, which is the one nobody is inside.
    if (operators::OperatorDoor::instance().depth() != 0) {
        arm_the_next_beat(the_time_now_ns());
        return;
    }
    beat_once();
    //   The schedule is absolute: the due moment is counted by beat number, and a beat that overran its slot by a whole
    //   period re-anchors. The beats it missed are dropped and never caught up, so a stall costs frames and never
    //   stretches the period that follows it.
    const std::int64_t now_ns = the_time_now_ns();
    const long long walked = beat_ordinal_ + 1;
    const std::int64_t due_ns = beat_anchor_ns_ + walked * kTheBeatPeriodNs;
    if (now_ns - due_ns >= kTheBeatPeriodNs) {
        //   The beat overran its slot by a whole period: the beats between it and now never arrive, which is the delay this
        //   count pays for and the period never does.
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
    //   The clock's beat is the picture's, not the panels': the one scope this call closes refreshes nothing, so an
    //   idle window rebuilds no widget. The one cell the beat moves is the playhead, because the clock is the
    //   picture's clock and the time view draws where it stands.
    const bool the_beat_was_running = in_the_beat_;
    in_the_beat_ = true;
    operators::OperatorResult answer;
    call("beat_viewport", operators::Params(), answer);
    in_the_beat_ = the_beat_was_running;
    TimeView *view = time_view();
    if (view == nullptr)
        return;
    const int cursor = static_cast<int>(host_.the_session().view().cursor());
    if (cursor != view->frame())
        view->show_frame(cursor);
}

void MainWindow::note_the_call(const operators::OperatorCallEvent &) {}

void MainWindow::note_the_scope_closed(const operators::OperatorScopeReport &) {
    if (catching_up_ || in_the_beat_)
        return;
    catch_up();
}

void MainWindow::place_the_default_divider() {
    if (the_divider_was_placed_ || central_ == nullptr || viewport_ == nullptr || time_view_ == nullptr)
        return;
    const int total = central_->height() - central_->handleWidth();
    if (total <= viewport_->minimumHeight() + time_view_->minimumHeight())
        return;
    const int lower = total * kTimeViewStretch / (kViewportStretch + kTimeViewStretch);
    the_divider_was_placed_ = true;
    central_->setSizes({total - lower, lower});
}

void MainWindow::showEvent(QShowEvent *event) {
    QMainWindow::showEvent(event);
    place_the_default_divider();
    //   The window's first picture: this widget tree has its pixel pair now, so the frame the session was born on is
    //   assembled and handed over before anybody presses anything.
    catch_up();
    //   The first picture arrives through the clock's own door, so the beat number keeps step with the beats that ran.
    the_beat_arrived();
}

void MainWindow::resizeEvent(QResizeEvent *event) {
    QMainWindow::resizeEvent(event);
    place_the_default_divider();
}

}
}
