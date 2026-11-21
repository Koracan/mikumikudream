#include "gui/window.h"

#include "gui/file_dialogs.h"
#include "gui/interface_support.h"
#include "gui/key_widgets.h"
#include "gui/keymap.h"
#include "gui/language.h"
#include "gui/reading_text.h"

#include "core/app_paths.h"
#include "core/log_line.h"
#include "core/project_value.h"
#include "gpu_render/gpu_frame.h"
#include "io/data_sink_text.h"
#include "io/text_spelling.h"
#include "operators/registry.h"
#include "operators/row_model.h"
#include "operators/values.h"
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
#include <QtWidgets/QApplication>

#include <algorithm>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <map>
#include <utility>

#ifdef _WIN32
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#else
#include <ctime>
#endif

namespace mmdm {
namespace gui {
namespace {

MainWindow *g_window = nullptr;

//   The beat is a grid of whole periods and not a pause between two beats: the next one is due one period after the
//   one it follows, so a beat whose work overruns drops the beats it missed instead of stretching the period.
constexpr std::int64_t kTheBeatPeriodNs = 1000000000LL / kTimelineFPS;
constexpr std::int64_t kTheBeatNsPerMs = 1000000LL;

//   How far one measurement of this thread's cycle rate spins, how many loop turns go by between two reads of the
//   counter, and how many measurements are taken. The counter's own calls are the stretch it does not count, so it is
//   read once per block of plain work; and the fastest of a few measurements is the one no turn of the scheduler sits in.
constexpr std::int64_t kTheCalibrationUs = 400;
constexpr int kTheCalibrationBlock = 100000;
constexpr int kTheCalibrationTries = 3;

//   The one call the clock makes, and the one name it asks the table for before it makes it.
const char *const kThePictureCallName = "beat_viewport";

std::int64_t time_now_ns() {
    return std::chrono::duration_cast<std::chrono::nanoseconds>(std::chrono::steady_clock::now().time_since_epoch())
        .count();
}

//   The cycles this thread has run: the one counter Windows moves for a stretch shorter than its timer tick, which is
//   where the user and kernel times a thread is given stand still. POSIX has that counter in nanoseconds instead, so
//   the same calibration below measures a rate of 1000 per microsecond and the two readers stay one implementation.
unsigned long long cycles_this_thread_has_run() {
#ifdef _WIN32
    unsigned long long cycles = 0;
    ::QueryThreadCycleTime(::GetCurrentThread(), &cycles);
    return cycles;
#else
    timespec now{};
    ::clock_gettime(CLOCK_THREAD_CPUTIME_ID, &now);
    return static_cast<unsigned long long>(now.tv_sec) * 1000000000ULL + static_cast<unsigned long long>(now.tv_nsec);
#endif
}

//   Windows publishes a thread's cycle count and no rate for it, so the two are put side by side once, before the first
//   publish that is timed: the fastest of a few short spins, because a spin that was taken off the CPU midway spends
//   wall time this thread was not running for and would read a rate too low.
std::uint64_t cycles_per_microsecond() {
    static const std::uint64_t measured = [] {
        std::uint64_t fastest = 1;
        for (int try_at = 0; try_at < kTheCalibrationTries; ++try_at) {
            volatile std::uint64_t work = 1;
            const unsigned long long first = cycles_this_thread_has_run();
            const std::int64_t started_ns = time_now_ns();
            unsigned long long last = first;
            std::int64_t elapsed_us = 0;
            while (elapsed_us < kTheCalibrationUs) {
                for (int turn = 0; turn < kTheCalibrationBlock; ++turn)
                    work = work * 3 + static_cast<std::uint64_t>(turn);
                last = cycles_this_thread_has_run();
                elapsed_us = (time_now_ns() - started_ns) / 1000;
            }
            const std::uint64_t rate = (last - first) / static_cast<std::uint64_t>(elapsed_us);
            if (rate > fastest)
                fastest = rate;
        }
        return fastest;
    }();
    return measured;
}

//   The whole microseconds of this thread's own CPU time between two of its cycle counts.
long long microseconds_of_cpu_time(unsigned long long from, unsigned long long to) {
    return static_cast<long long>((to - from) / cycles_per_microsecond());
}

//   The wait until that due moment, in whole milliseconds: a beat already due waits the one millisecond a timer needs.
int wait_ms(std::int64_t due_ns, std::int64_t now_ns) {
    const std::int64_t rounded = (due_ns - now_ns + kTheBeatNsPerMs / 2) / kTheBeatNsPerMs;
    return static_cast<int>(rounded < 1 ? 1 : rounded);
}

//   Whether this run has a window on a display: the offscreen platform builds the same scene and shows it to nobody,
//   so a session born for it is born the way a run with no window is.
bool run_has_a_real_window() { return QGuiApplication::platformName() != QString::fromUtf8("offscreen"); }

QString language_line() {
    return mmdm::gui::tr("status.language").arg(mmdm::gui::tr(std::string("language.") + language_code(language())));
}

//   The types the scene names: the viewport is the one item the QML side creates (the picture's host), and the panels
//   are the backend's own objects, handed to QML as read-only.
void register_qml_types() {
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

const char *const kDeleteModelName = "delete_model";

//   A morph weight lives in [0, 1], which is the morph-key door's domain: the cell lets any number be typed and this
//   layer names the same two ends the door does.
constexpr double kTheWeightLow = 0.0;
constexpr double kTheWeightHigh = 1.0;

}

const char *const MainWindow::kTheWindowName = "mmdm_main_window";

MainWindow *window_of_this_run() { return g_window; }

void note_window(MainWindow &window) { g_window = &window; }

void forget_window(MainWindow &window) {
    if (g_window == &window)
        g_window = nullptr;
}

MainWindow::MainWindow(QObject *parent) : QObject(parent), host_(run_has_a_real_window()) {
    note_window(*this);

    //   The palette the platform handed this run is the one the controls are drawn with: the style is chosen before a
    //   single control is made, and every colour this window paints is read from that same palette.
    QQuickStyle::setStyle("Fusion");

    rows_model_ = std::make_unique<RowsModel>();
    menu_model_ = std::make_unique<MenuModel>();
    structure_ = std::make_unique<StructureView>();
    time_view_ = std::make_unique<TimeView>();
    properties_ = std::make_unique<PropertiesPanel>();
    console_ = std::make_unique<ConsolePanel>();
    choice_ = std::make_unique<ChoiceDialog>();
    number_ = std::make_unique<NumberDialog>();
    time_view_->set_rows_model(rows_model_.get());

    console_->set_line_entered([this](const std::string &code) { this->run_console_line(code); });
    time_view_->set_frame_move_callback([this](int frame) {
        operators::Params params;
        operators::put_param(params, "set_frame", "frame", frame);
        operators::OperatorResult answer;
        call("set_frame", params, answer);
    });
    time_view_->set_problem_callback([this](const std::string &text) { say(text); });
    time_view_->set_play_pause_callback([this] { this->trigger("mmdm_action_play_pause"); });
    time_view_->set_gesture_callback([this] { this->run_time_gesture(); });
    time_view_->set_delete_pressed([this] {
        operators::Params params;
        operators::OperatorResult answer;
        call("delete_key", params, answer);
    });
    structure_->set_row_clicked([this](const std::string &identity, values::SelectMode mode) {
        operators::Params params;
        operators::put_param(params, "select_row", "row", identity);
        operators::put_param(params, "select_row", "mode", select_mode_name(mode));
        operators::OperatorResult answer;
        call("select_row", params, answer);
    });
    structure_->set_row_menu([this](const std::string &identity) { return this->menu_of_row(identity); },
                             [this](const std::string &name, const std::string &identity) {
                                 return this->run_row_menu_item(name, identity);
                             });
    properties_->set_commit_callback(
        [this](const std::string &component, double value, const std::string &phase, std::string *problem) {
            return this->land_a_field(component, value, phase, problem);
        });
    properties_->set_preview_callback([this](const std::string &component, double value, std::string *problem) {
        return this->land_a_field(component, value, "typing", problem);
    });
    properties_->set_step_callback([this](const std::string &component, double notches, std::string *problem) {
        return this->step_a_field(component, notches, problem);
    });
    properties_->set_cancel_callback([this](const std::string &component) {
        operators::Params params;
        operators::put_param(params, "properties_field", "component", component);
        operators::put_param(params, "properties_field", "phase", "cancel");
        operators::OperatorResult answer;
        call("properties_field", params, answer);
    });

    build_menu_rows();

    offscreen_ = make_offscreen_frame();
    set_offscreen_frame_provider([this] { return offscreen_.get(); });

    load_scene();

    //   Every key of this window passes the filter below before the item that holds the keyboard: what a combination
    //   is, is the keymap's answer, and the table is read in one place whatever item has the focus.
    if (QCoreApplication *application = QCoreApplication::instance())
        application->installEventFilter(this);

    operators::OperatorDoor::instance().listen(*this);
    beat_ = new QTimer(this);
    beat_->setObjectName(QString::fromUtf8("mmdm_beat"));
    beat_->setTimerType(Qt::PreciseTimer);
    beat_->setSingleShot(true);
    QObject::connect(beat_, &QTimer::timeout, this, [this] { beat_arrived(); });
    start_beat();

    //   The publish reading is this thread's own CPU time, and the rate its cycle count is read at is measured before
    //   the first publish that is timed.
    cycles_per_microsecond();
    catch_up();
}

MainWindow::~MainWindow() {
    //   The publish reading is one line of this run's own output, written only when a run asked for it: every other entry
    //   of this front end answers in bytes a caller compares, and a reading nobody asked for would move them.
    if (!qEnvironmentVariableIsEmpty("MMDM_PUBLISH_READING")) {
        const PublishTiming timing = publish_timing();
        std::fprintf(stdout,
                     "[PUBLISH] publishes=%lld scopes=%lld notifies=%lld samples=%lld last_us=%lld median_us=%lld"
                     " p95_us=%lld\n",
                     timing.publishes, timing.scopes, timing.notifies, timing.samples, timing.last_us, timing.median_us,
                     timing.p95_us);
        std::fflush(stdout);
    }
    if (beat_ != nullptr)
        stop_beat();
    operators::OperatorDoor::instance().stop_listening(*this);
    engine_.reset();
    window_ = nullptr;
    forget_window(*this);
    set_offscreen_frame_provider(nullptr);
    if (offscreen_ != nullptr) {
        const std::string released = offscreen_->release();
        if (!released.empty()) {
            std::fprintf(stdout, "%s\n", mmdm::log_line(mmdm::LogLevel::Ok, released).c_str());
            std::fflush(stdout);
        }
        offscreen_.reset();
    }
}

//   A window that cannot be shown has to say which line of which file it stopped on; Qt's own warnings go to the
//   debugger when there is no console, and a build machine's log is where they are needed.
namespace {

//   Qt's own lines that say nothing about this window: the exact text Qt writes and why it is not news. The table is
//   this narrow on purpose - every other text Qt writes is still printed, whatever its level.
struct QtLineThatIsNotNews {
    const char *text;
    const char *why;
};

const QtLineThatIsNotNews kQtLinesThatAreNotNews[] = {
    {"Retrying to obtain clipboard.",
     "another process holds the clipboard open and Qt retries on its own; the copy or paste the person asked for still"
     " happens, and this line says only that it took one more try"},
};

}

void MainWindow::print_qt_message(QtMsgType type, const QMessageLogContext &, const QString &text) {
    //   A warning is not a failure: Qt says this when it cannot find a font directory or a device layer for a window
    //   that is meant to have neither (the offscreen way a script runs), and a caller reading the log must be able to
    //   tell that apart from a line where the window stopped.
    const QByteArray said = text.toUtf8();
    for (const QtLineThatIsNotNews &one : kQtLinesThatAreNotNews) {
        if (said == one.text)
            return;
    }
    const char *level = "[FAIL]";
    if (type == QtDebugMsg || type == QtInfoMsg)
        level = "[INFO]";
    else if (type == QtWarningMsg)
        level = "[WARN]";
    std::fprintf(stderr, "%s qt: %s\n", level, said.constData());
}

void MainWindow::load_scene() {
    qInstallMessageHandler(&MainWindow::print_qt_message);
    register_qml_types();
    engine_ = std::make_unique<QQmlApplicationEngine>();
    engine_->rootContext()->setContextProperty(QString::fromUtf8("backend"), this);
    engine_->load(QUrl(QStringLiteral("qrc:/qml/Main.qml")));
    if (engine_->rootObjects().isEmpty()) {
        std::fprintf(stderr,
                     "[FAIL] mmdm_gui: the QML scene did not load from the executable's own resources (the qml/"
                     " modules this window imports are under the Qt install's qml/ directory); nothing was shown\n");
        std::fflush(stderr);
        return;
    }
    if (window_ == nullptr)
        window_ = qobject_cast<QQuickWindow *>(engine_->rootObjects().front());
}

void MainWindow::attach_window(QQuickWindow *window) {
    window_ = window;
    if (window_ != nullptr && !published_.title.empty())
        window_->setTitle(QString::fromStdString(published_.title));
}

void MainWindow::register_named(const QString &name, QObject *item) {
    if (item == nullptr)
        return;
    named_.insert(name, QPointer<QObject>(item));
    QObject::connect(item, &QObject::destroyed, this, [this, name] { named_.remove(name); });
}

QObject *MainWindow::widget_named(const std::string &name) const {
    const auto found = named_.find(QString::fromStdString(name));
    return found == named_.end() ? nullptr : found->data();
}

Viewport *MainWindow::viewport() const { return qobject_cast<Viewport *>(widget_named("mmdm_viewport")); }

bool MainWindow::modal_is_up() { return a_dialog_is_up_ || QApplication::activeModalWidget() != nullptr; }

//   The pixel pair this window stands on is the one its viewport item draws: asked of the one place that answers it, so
//   this window has no second way of working out a canvas from its own geometry.
ViewportSite MainWindow::viewport_site() const {
    std::string refusal;
    return canvas_of_window(&refusal);
}

void MainWindow::build_menu_rows() {
    menu_model_->build_from_table();
    rows_.clear();
    for (const MenuAction &row : menu_actions())
        rows_.push_back(row.name);
}

//   One call of this window: the answer's typed values are written into a sink this scope owns, and what is left of
//   them is the text the panels and the last answer hand on. The window learns no key of any answer that way.
operators::CallStatus MainWindow::call(const std::string &name, const operators::Params &params,
                                       operators::OperatorResult &answer) {
    io::TextSink sink;
    const operators::CallStatus status = host_.call(name, params, answer, &sink);
    last_answer_command_ = name;
    last_answer_text_ = sink.take();
    if (!answer.ok && !answer.error.empty()) {
        std::fprintf(stderr, "[FAIL] %s\n", answer.error.c_str());
        std::fflush(stderr);
    }
    return status;
}

namespace {

//   One report's own text in the order a reader wants it: what it refused with, or what it printed and the traceback
//   an uncaught exception left behind. An empty answer says so instead of looking like a silent success.
std::string text_of_a_report(const ScriptReport &report) {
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

std::string MainWindow::run_console_line(const std::string &code) {
    std::string said;
    {
        const operators::OperatorDoor::ScriptScope scope = host_.open_a_script_scope();
        said = text_of_a_report(interpreter().run(code));
    }
    if (ConsolePanel *panel = console()) {
        panel->append(QString::fromUtf8((">>> " + code).c_str()));
        panel->append(QString::fromStdString(said));
    }
    return said;
}

ScriptReport MainWindow::run_a_script_under_data_root(const std::string &relative_path) {
    ScriptReport report;
    const DataDirs dirs = resolve_data_dirs();
    const bool under_root = !relative_path.empty() && relative_path[0] != '/' && relative_path[0] != '\\' &&
                            relative_path.find("..") == std::string::npos;
    if (dirs.root.empty() || !under_root) {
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
        const operators::OperatorDoor::ScriptScope scope = host_.open_a_script_scope();
        report = interpreter().run_file(path);
    }
    return report;
}

//   The gesture's script is this program's own: it ships beside the executable, which is where a build puts every
//   script of src/python_scripts, and not under the data root, where a person's own scripts live.
void MainWindow::run_time_gesture() {
    const std::string path = mmdm::executable_dir() + "/python_scripts/time_view_gesture.py";
    ScriptReport report;
    if (!mmdm::file_exists(path)) {
        report.refused = true;
        report.exit_code = operators::kRefused;
        report.refusal = "the time view's gesture script is not beside this program (" + path +
                         "), so the gesture was answered and nothing acted on it";
        report.text = report.refusal;
    } else {
        const operators::OperatorDoor::ScriptScope scope = host_.open_a_script_scope();
        report = interpreter().run_file(path);
    }
    if (report.refused || !report.ran || report.exit_code != operators::kJudgedYes) {
        const std::string said = text_of_a_report(report);
        std::fprintf(stderr, "[FAIL] %s\n", said.c_str());
        std::fflush(stderr);
        say("failed: " + said);
    }
}

std::string MainWindow::path_asked_for(const std::string &kind_name, std::string *problem) {
    const FileDialogKind *kind = file_dialog_kind(kind_name);
    if (kind == nullptr) {
        if (problem != nullptr)
            *problem = "this window has no dialog named '" + kind_name + "' (it has " + file_dialog_names(", ") + ")";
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
    QObject *dialog = widget_named("mmdm_file_dialog");
    if (dialog == nullptr) {
        if (problem != nullptr)
            *problem = "this window's scene carries no file dialog, so nobody could be asked; nothing was done";
        return std::string();
    }
    dialog->setProperty("title", mmdm::gui::tr(kind->caption_key));
    dialog->setProperty("nameFilters", name_filters(*kind));
    dialog->setProperty("fileMode", kind->saving ? 1 : 0);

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

    //   The dialog's own verdict says whether a path was picked: a dismissed dialog leaves its last answer behind, and
    //   an empty answer is the person saying no, which is one of the two things a dialog is for - not a failure.
    const bool answered_yes = dialog->property("result").toInt() == 1;
    const QUrl picked = answered_yes ? dialog->property("selectedFile").toUrl() : QUrl();
    if (picked.isEmpty())
        return std::string();
    return picked.isLocalFile() ? picked.toLocalFile().toStdString() : picked.toString().toStdString();
}

std::string MainWindow::number_asked_for(const std::string &question, const std::string &value, std::string *problem) {
    if (QGuiApplication::platformName() == QString::fromUtf8("offscreen")) {
        if (problem != nullptr)
            *problem = std::string("the number box cannot be put on the display: this run draws on the offscreen"
                                   " platform, where a modal box is never shown and nobody could answer it (it would"
                                   " wait forever instead of coming back with a verdict); nothing was done");
        return std::string();
    }
    QObject *dialog = widget_named("mmdm_number_dialog");
    if (number_ == nullptr || dialog == nullptr) {
        if (problem != nullptr)
            *problem = "this window's scene carries no number box, so nobody could be asked; nothing was done";
        return std::string();
    }
    //   The box answers through the event loop, so the wait is one nested loop around it: the window keeps drawing and
    //   the control port holds its queue while a_dialog_is_up_ says a box is up.
    note_a_dialog_opened(true);
    const std::string answer = number_->ask(question, value);
    note_a_dialog_opened(false);
    return answer;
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
        const ScriptReport report = run_a_script_under_data_root(row->command);
        const std::string said = text_of_a_report(report);
        const bool it_failed = report.refused || !report.ran || report.exit_code != operators::kJudgedYes;
        if (it_failed) {
            std::fprintf(stderr, "%s\n", said.c_str());
            if (problem != nullptr)
                *problem = said;
        }
        say(it_failed ? "failed: " + said : status_text());
        return said;
    }
    operators::Params params;
    const session::View &view = host_.session().view();
    std::string panel;
    for (const ActionArg &arg : row->args) {
        //   A row says the target and not the state it stands in, so a switch lands as the opposite of the cell.
        if (arg.from == ArgFrom::Literal) {
            operators::put_param(params, row->command, arg.name, arg.value);
        } else if (arg.from == ArgFrom::Whole) {
            operators::put_param(params, row->command, arg.name, arg.whole);
        } else if (arg.from == ArgFrom::Frame) {
            operators::put_param(params, row->command, arg.name, static_cast<long long>(view.cursor()));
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
            operators::put_param(params, row->command, arg.name, !on);
        } else if (arg.from == ArgFrom::PanelSwitch) {
            session::AppPanel which = session::AppPanel::Viewport;
            if (session::app_panel_from_name(panel, &which)) {
                const bool *cell = session::panel_cell(&view.panels(), which);
                if (cell != nullptr)
                    operators::put_param(params, row->command, arg.name, !*cell);
            }
        } else if (arg.from == ArgFrom::PhysicsSwitch) {
            operators::put_param(params, row->command, arg.name, !host_.session().edit().project().session().physics);
        } else if (arg.from == ArgFrom::PlaybackSwitch) {
            operators::put_param(params, row->command, arg.name, !view.playing());
        } else if (arg.from == ArgFrom::AttachmentSwitch) {
            operators::put_param(params, row->command, arg.name, !view.attached());
        }
        if (arg.name == "panel")
            panel = arg.value;
    }
    operators::OperatorResult answer;
    const operators::CallStatus status = call(row->command, params, answer);
    std::string said = answer.ok ? last_answer_text_ : answer.error;
    if (status != operators::CallStatus::Ran) {
        said = operators::call_status_text(status, answer.ok);
        std::fprintf(stderr, "[FAIL] %s: %s\n", row->command.c_str(), said.c_str());
        std::fflush(stderr);
    }
    say(status == operators::CallStatus::Ran && answer.ok ? status_text() : "failed: " + said);
    return said;
}

//   What this window says: the one sentence the session's own status line cannot say, which is a refusal's. A click that
//   ran no call is a scope of this window's own, so what it said is published at once; a call that is still open closes
//   afterwards and that publish carries it.
void MainWindow::say(const std::string &text) {
    const std::string line = status_text();
    notice_ = text == line ? std::string() : text;
    if (operators::OperatorDoor::instance().depth() == 0)
        publish_projection();
}

std::string MainWindow::status_text() const {
    const session::Session &the = host_.session();
    const GestureOverride &candidate = the.view().candidate();
    return "session: undo_depth=" + std::to_string(the.history().depth()) +
           " undo_cursor=" + std::to_string(the.history().cursor()) +
           " physics=" + (the.edit().project().session().physics ? "on" : "off") +
           " preview=" + (the.view().preview().empty() ? std::string("-") : the.view().preview()) +
           " candidate_poses=" + std::to_string(candidate.bones.size());
}

QString MainWindow::language_text_q() const { return language_line(); }

QVariantMap MainWindow::menu_titles() const {
    QVariantMap titles;
    for (const MenuTitle &one : menus())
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

//   A panel's close was asked for: the panel it stands for is switched off by the call the View menu row makes, so
//   the View is written and the refresh that follows reads the panel as closed.
void MainWindow::panel_was_closed(session::AppPanel panel) {
    ++panel_closes_[panel];
    //   A call that is running lands the view it hands back when it returns, and a write made inside it would be gone,
    //   so a close such a call caused waits for the event loop it returns to.
    if (operators::OperatorDoor::instance().depth() != 0) {
        QTimer::singleShot(0, this, [this, panel] { this->shut_panel(panel); });
        return;
    }
    shut_panel(panel);
}

void MainWindow::shut_panel(session::AppPanel panel) {
    const bool *cell = session::panel_cell(&host_.session().view().panels(), panel);
    if (cell == nullptr || !*cell)
        return;
    operators::Params params;
    operators::put_param(params, "switch_panel", "panel", session::app_panel_name(panel));
    operators::put_param(params, "switch_panel", "on", false);
    operators::OperatorResult answer;
    call("switch_panel", params, answer);
}

long long MainWindow::closes_of(session::AppPanel panel) const {
    const auto found = panel_closes_.find(panel);
    return found == panel_closes_.end() ? 0 : found->second;
}

//   The cell a panel is the face of: one name, one cell. The name asked here is one dock_names_text names.
session::AppPanel MainWindow::cell_of_a_dock(const std::string &name) const {
    if (name == "structure")
        return session::AppPanel::Structure;
    if (name == "properties")
        return session::AppPanel::Properties;
    if (name == "help")
        return session::AppPanel::Help;
    return session::AppPanel::Console;
}

std::string MainWindow::dock_names_text(const std::string &separator) {
    std::string text;
    for (const char *one : {"structure", "properties", "help", "console"}) {
        if (!text.empty())
            text += separator;
        text += one;
    }
    return text;
}

void MainWindow::one_row_of_table(const MenuAction &row, bool *checkable, bool *checked) const {
    const session::Session &the = host_.session();
    const session::View &view = the.view();
    *checkable = row_holds_a_cell(row);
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
    } else if (row.command == "play_pause") {
        *checked = view.playing();
    } else if (row.command == "switch_panel") {
        for (const ActionArg &arg : row.args) {
            session::AppPanel which = session::AppPanel::Viewport;
            if (arg.name == "panel" && session::app_panel_from_name(arg.value, &which)) {
                const bool *cell = session::panel_cell(&view.panels(), which);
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

bool MainWindow::row_can_act(const MenuAction &row) const {
    const session::Session &the = host_.session();
    if (row.command == "undo")
        return the.history().cursor() > 0;
    if (row.command == "redo")
        return the.history().cursor() < the.history().depth();
    return operators::Registry::instance().find(row.command) != nullptr || row.landing == Landing::Script;
}

const MenuRow *MainWindow::row(const std::string &name) const { return menu_model_->find(name); }

void MainWindow::set_row_tick(const std::string &name, bool on) {
    const MenuRow *row = menu_model_->find(name);
    if (row != nullptr && row->checkable)
        menu_model_->set_cells(name, on, row->enabled);
}

bool MainWindow::row_tick(const std::string &name) const {
    const MenuRow *row = menu_model_->find(name);
    return row != nullptr && row->checked;
}

std::string MainWindow::menu_title_lines() const {
    QStringList titles;
    for (const MenuTitle &one : menus()) {
        QString title = a_menu_title(one.object_name);
        title.remove(QLatin1Char('&'));
        titles << title;
    }
    return titles.join(QLatin1Char(',')).toStdString();
}

int MainWindow::rows_in_menu(const std::string &menu) const { return menu_model_->rows_in_menu(menu); }

bool MainWindow::land_a_field(const std::string &component, double value, const std::string &phase,
                              std::string *problem) {
    const bool typing = phase == "typing";
    operators::Params params;
    const char *entry = "properties_field";
    double confirmed = value;
    bool show_it = false;
    if (component == PropertiesPanel::morph_component()) {
        entry = "edit_morph";
        operators::put_param(params, entry, "morph",
                             properties_ != nullptr ? properties_->selected_morph() : std::string());
        confirmed = std::clamp(value, kTheWeightLow, kTheWeightHigh);
        operators::put_param(params, entry, "weight", confirmed);
        show_it = !typing;
    } else if (PropertiesPanel::is_a_camera_component(component)) {
        entry = "edit_camera";
        if (!typing) {
            if (component.rfind("camera_angle_", 0) == 0)
                confirmed = PropertiesPanel::angle_folded(value);
            show_it = true;
        }
        operators::put_param(params, entry, "component", component);
        operators::put_param(params, entry, "value", PropertiesPanel::as_stored(component, confirmed));
    } else {
        operators::put_param(params, entry, "component", component);
        operators::put_param(params, entry, "phase", phase);
        if (!typing)
            operators::put_param(params, entry, "text", io::number_text(value));
    }
    operators::OperatorResult answer;
    const operators::CallStatus status = call(entry, params, answer);
    if (status != operators::CallStatus::Ran || !answer.ok) {
        if (problem != nullptr)
            *problem = answer.error.empty() ? operators::call_status_text(status, answer.ok) : answer.error;
        return false;
    }
    if (show_it && properties_ != nullptr)
        properties_->show_confirmed(component, confirmed);
    return true;
}

//   A step lands on the door the cell already has: a pose cell is the properties call's step phase, which takes how
//   many notches this is, and a weight or a framing number is the panel's own arithmetic handed to the door that holds
//   that number. The panel is where a notch is added, so both roads move a cell by the one table it keeps.
bool MainWindow::step_a_field(const std::string &component, double notches, std::string *problem) {
    const bool a_pose_cell =
        component != PropertiesPanel::morph_component() && !PropertiesPanel::is_a_camera_component(component);
    if (a_pose_cell) {
        operators::Params params;
        operators::put_param(params, "properties_field", "component", component);
        operators::put_param(params, "properties_field", "phase", "step");
        operators::put_param(params, "properties_field", "text", io::number_text(notches));
        operators::OperatorResult answer;
        const operators::CallStatus status = call("properties_field", params, answer);
        if (status != operators::CallStatus::Ran || !answer.ok) {
            if (problem != nullptr)
                *problem = answer.error.empty() ? operators::call_status_text(status, answer.ok) : answer.error;
            return false;
        }
        return true;
    }
    double landed = 0.0;
    if (properties_ == nullptr || !properties_->step_cell(component, notches, &landed)) {
        if (problem != nullptr)
            *problem = "the cell '" + component + "' holds no number a step could move";
        return false;
    }
    return land_a_field(component, landed, "step", problem);
}

std::vector<RowMenuItem> MainWindow::menu_of_row(const std::string &identity) const {
    std::vector<RowMenuItem> items;
    values::RowIdentity row;
    if (!values::parse_row_identity(identity, &row))
        return items;
    if (row.kind == values::RowKind::Model) {
        if (row.index < 0 || static_cast<std::size_t>(row.index) >= host_.session().edit().models())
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
    items.push_back(RowMenuItem{attach->name, an_action_label(attach->name).toStdString(), row_can_act(*attach),
                                row_holds_a_cell(*attach), host_.session().view().attached()});
    return items;
}

std::string MainWindow::run_row_menu_item(const std::string &name, const std::string &identity) {
    if (find_a_menu_action(name) != nullptr)
        return trigger(name);
    values::RowIdentity row;
    if (name == kDeleteModelName && values::parse_row_identity(identity, &row)) {
        const ModelValue *model = host_.session().edit().model_at(static_cast<std::size_t>(row.index));
        if (model == nullptr)
            return std::string();
        operators::Params params;
        operators::put_param(params, kDeleteModelName, "model", model_identity_text(model->model_identity()));
        operators::OperatorResult answer;
        call(kDeleteModelName, params, answer);
        return last_answer_command_;
    }
    return std::string();
}

namespace {

//   The name each pane of this window is registered under, and which of its two lengths a divider hands it. The middle
//   split divides a height and the two side lanes divide a width; the console takes a height at the bottom.
const char *pane_name(session::AppPanel panel) {
    switch (panel) {
    case session::AppPanel::Viewport:
        return "mmdm_viewport";
    case session::AppPanel::Timeline:
        return "mmdm_time_view";
    case session::AppPanel::Structure:
        return "mmdm_dock_structure";
    case session::AppPanel::Properties:
        return "mmdm_dock_properties";
    case session::AppPanel::Console:
        return "mmdm_dock_console";
    case session::AppPanel::Help:
        break;
    }
    return "";
}

bool pane_is_vertical(session::AppPanel panel) {
    return panel == session::AppPanel::Viewport || panel == session::AppPanel::Timeline ||
           panel == session::AppPanel::Console;
}

}

MainWindow::PaneExtent MainWindow::pane_extent(session::AppPanel panel) const {
    PaneExtent extent;
    const auto between = [](int total, int other_minimum) {
        PaneExtent out;
        out.minimum = 0;
        out.maximum = total - other_minimum;
        if (out.maximum < out.minimum)
            out.maximum = out.minimum;
        return out;
    };
    const auto pixels_of = [this](session::AppPanel one) { return this->pane_pixels(one); };
    switch (panel) {
    case session::AppPanel::Viewport:
    case session::AppPanel::Timeline:
        //   The two panes of the middle split share one length, so the range of either one is that length: the two
        //   panes added up, which leaves the handle between them out of the sum already.
        return between(pixels_of(session::AppPanel::Viewport) + pixels_of(session::AppPanel::Timeline), 0);
    case session::AppPanel::Structure:
    case session::AppPanel::Properties:
    case session::AppPanel::Console: {
        //   The shell divides its lanes along one length as well, and the pane hangs in a split of its own, so that
        //   length is the one its frame stands on.
        const QQuickItem *item = qobject_cast<QQuickItem *>(widget_named(pane_name(panel)));
        if (item == nullptr || item->parentItem() == nullptr)
            return extent;
        const QQuickItem *split = item->parentItem();
        return between(static_cast<int>(pane_is_vertical(panel) ? split->height() : split->width()), 0);
    }
    case session::AppPanel::Help:
        break;
    }
    return extent;
}

int MainWindow::pane_pixels(session::AppPanel panel) const {
    const QQuickItem *item = qobject_cast<QQuickItem *>(widget_named(pane_name(panel)));
    if (item == nullptr)
        return 0;
    return static_cast<int>(pane_is_vertical(panel) ? item->height() : item->width());
}

bool MainWindow::pane_is_shown(session::AppPanel panel) const {
    const bool *cell = session::panel_cell(&host_.session().view().panels(), panel);
    return cell != nullptr && *cell;
}

bool MainWindow::put_pane_at(session::AppPanel panel, int pixels) {
    const PaneExtent extent = pane_extent(panel);
    if (!pane_is_shown(panel) || panel == session::AppPanel::Help || pixels < extent.minimum || pixels > extent.maximum)
        return false;
    emit pane_requested(QString::fromUtf8(session::app_panel_name(panel)), pixels);
    //   The scene divides its panes on the polish step of the frame, not on the line that hands the pixels over, so a
    //   caller that reads the pane back has to run that step itself: without it the reading is the pixels from before.
    for (QQuickItem *one = qobject_cast<QQuickItem *>(widget_named(pane_name(panel))); one != nullptr;
         one = one->parentItem()) {
        one->polish();
        one->ensurePolished();
    }
    return true;
}

std::vector<std::string> MainWindow::focusable_names() const {
    std::vector<std::string> names;
    for (const char *one : {"mmdm_viewport", "mmdm_time_view_grid", "mmdm_time_view_frame", "mmdm_structure_tree",
                            "mmdm_properties_body", "mmdm_console_input"}) {
        if (widget_named(one) != nullptr)
            names.push_back(one);
    }
    return names;
}

bool MainWindow::set_focus_to(const std::string &name, std::string *problem) {
    const auto refuse = [this, &name, problem] {
        std::string known;
        for (const std::string &one : focusable_names())
            known += (known.empty() ? "" : ", ") + one;
        if (problem != nullptr)
            *problem = "'" + name +
                       "' is not an item of this window the keyboard can go to (the ones it can right now: " +
                       (known.empty() ? std::string("none") : known) + ")";
        return false;
    };
    QObject *found = widget_named(name);
    QQuickItem *item = qobject_cast<QQuickItem *>(found);
    if (item == nullptr || !item->isEnabled())
        return refuse();
    item->forceActiveFocus(Qt::OtherFocusReason);
    //   An item the scene can name but not take (a dock's split, a menu that is not drawn) leaves the keyboard where it
    //   was, so the answer is the same one an unknown name gets: the press went somewhere else.
    if (focus_name() == name)
        return true;
    return refuse();
}

std::string MainWindow::focus_name() const {
    QQuickItem *focus = window_ != nullptr ? window_->activeFocusItem() : nullptr;
    while (focus != nullptr) {
        if (!focus->objectName().isEmpty())
            return focus->objectName().toStdString();
        focus = focus->parentItem();
    }
    return std::string();
}

//   The window's own help text and the panel it stands in: the text a call put there and the cell that shows it are one
//   thing, so the call hands both back and lands them together.
session::View MainWindow::show_help(const std::string &payload) {
    help_text_ = payload;
    const session::View &view = host_.session().view();
    session::AppViewFlags panels = view.panels();
    bool *cell = session::panel_cell(&panels, session::AppPanel::Help);
    if (cell == nullptr || *cell)
        return view;
    *cell = true;
    return session::write_panels(view, panels);
}

namespace {

//   The cells two rows of the publish table share: the rows of the table with the selection they are drawn with, and the
//   playhead the clock moves between two scopes.
bool rows_moved(const TheProjection &was, const TheProjection &now) {
    return was.rows != now.rows || was.marked != now.marked || was.main != now.main ||
           was.selected_keys != now.selected_keys;
}

bool playhead_moved(const TheProjection &was, const TheProjection &now) {
    return rows_moved(was, now) || was.start_frame != now.start_frame || was.max_key_frame != now.max_key_frame ||
           was.fps != now.fps || was.playhead != now.playhead || was.playing != now.playing;
}

}

const char *const MainWindow::kACellNoRowNames = "(a cell of the projection with no row in the publish table)";

const std::vector<MainWindow::ThePublish> &MainWindow::publish_table() {
    static const std::vector<ThePublish> rows = {
        {"title", [](const TheProjection &was, const TheProjection &now) { return was.title != now.title; },
         &MainWindow::tell_title},
        {"status", [](const TheProjection &was, const TheProjection &now) { return was.status != now.status; },
         &MainWindow::tell_status},
        {"help", [](const TheProjection &was, const TheProjection &now) { return was.help != now.help; },
         &MainWindow::tell_help},
        {"language", [](const TheProjection &was, const TheProjection &now) { return was.language != now.language; },
         &MainWindow::tell_language},
        {"panels",
         [](const TheProjection &was, const TheProjection &now) {
             return was.viewport_shown != now.viewport_shown || was.timeline_shown != now.timeline_shown ||
                    was.structure_shown != now.structure_shown || was.properties_shown != now.properties_shown ||
                    was.console_shown != now.console_shown || was.help_shown != now.help_shown;
         },
         &MainWindow::tell_panels},
        {"rows", rows_moved, &MainWindow::tell_rows},
        {"timeline", playhead_moved, &MainWindow::tell_timeline},
        {"menus", [](const TheProjection &was, const TheProjection &now) { return was.menus != now.menus; },
         &MainWindow::tell_menus},
        {"readings",
         [](const TheProjection &was, const TheProjection &now) {
             return was.state_reading != now.state_reading || was.properties_reading != now.properties_reading;
         },
         &MainWindow::tell_readings},
    };
    return rows;
}

//   The whole projection of this instant: every fact the scene shows, read from the three values the session stands on,
//   from the language this run speaks, and from the two cells this window owns. The two readings are the door's answer
//   about those same values, so no cell here is a conclusion of the window's own.
TheProjection MainWindow::projection_now() {
    TheProjection now;
    const session::Session &the = host_.session();
    const values::RowModel &rows = operators::rows_of(the.edit());

    for (const values::Row &row : rows.rows) {
        TheProjection::Row one;
        one.identity = row.identity.text();
        one.name = row.name;
        one.parent = row.parent;
        one.indent = row.level;
        one.kind = values::row_class_of(row);
        one.aggregate = values::row_is_aggregate(row);
        for (const FrameIndex frame : row.key_frames)
            one.keys.push_back(static_cast<int>(frame));
        now.rows.push_back(std::move(one));
    }
    const values::SelectionRows selected = values::selection_rows_of(the.edit(), the.view().selection(), rows);
    now.marked = selected.members;
    now.main = selected.main;
    now.selected_keys = the.view().selection().keys;

    const TimelineValue &timeline = the.edit().project().timeline();
    now.start_frame = static_cast<int>(timeline.start_frame());
    now.max_key_frame = static_cast<int>(operators::max_key_frame(the.edit()));
    now.fps = the.edit().fps();
    now.playhead = static_cast<int>(the.view().cursor());
    now.playing = the.view().playing();

    for (const MenuAction &row : menu_actions()) {
        TheProjection::Menu cell;
        cell.name = row.name;
        bool checkable = false;
        one_row_of_table(row, &checkable, &cell.checked);
        cell.enabled = row_can_act(row);
        now.menus.push_back(std::move(cell));
    }

    const session::AppViewFlags &panels = the.view().panels();
    now.viewport_shown = panels.viewport;
    now.timeline_shown = panels.timeline;
    now.structure_shown = panels.structure;
    now.properties_shown = panels.properties;
    now.console_shown = panels.console;
    now.help_shown = panels.help;

    now.language = language_code(language());
    now.help = help_text_;
    now.status = notice_.empty() ? status_text() : notice_;

    operators::OperatorResult state;
    operators::OperatorResult selection;
    io::TextSink state_sink;
    io::TextSink properties_sink;
    if (host_.call("state", operators::Params(), state, &state_sink) == operators::CallStatus::Ran)
        now.state_reading = state_sink.take();
    if (host_.call("properties", operators::Params(), selection, &properties_sink) == operators::CallStatus::Ran)
        now.properties_reading = properties_sink.take();
    now.title =
        (mmdm::gui::tr("window.title") + (truth_cell(now.state_reading, "dirty") ? QString::fromUtf8(" *") : QString()))
            .toStdString();
    return now;
}

//   One cell told to the scene, and the record of what it now shows written in the same place: a cell a row never tells
//   stays at the value the scene was last told, which is what makes the self-test's whole-projection compare able to name
//   a row that never says so. The record is written before the scene is told, because a binding the tell re-runs reads
//   that record: a signal sent first would hand every reader the cell from before the move.
void MainWindow::tell_title(const TheProjection &, const TheProjection &now) {
    published_.title = now.title;
    emit title_text_changed();
    if (window_ != nullptr)
        window_->setTitle(QString::fromStdString(now.title));
}

void MainWindow::tell_status(const TheProjection &, const TheProjection &now) {
    published_.status = now.status;
    emit status_text_changed();
}

void MainWindow::tell_help(const TheProjection &, const TheProjection &now) {
    published_.help = now.help;
    emit help_text_changed();
}

void MainWindow::tell_language(const TheProjection &, const TheProjection &now) {
    published_.language = now.language;
    menu_model_->retranslate();
    rows_model_->retranslate();
    structure_->retranslate();
    time_view_->retranslate();
    properties_->retranslate();
    console_->retranslate();
    emit language_changed();
}

void MainWindow::tell_panels(const TheProjection &, const TheProjection &now) {
    published_.viewport_shown = now.viewport_shown;
    published_.timeline_shown = now.timeline_shown;
    published_.structure_shown = now.structure_shown;
    published_.properties_shown = now.properties_shown;
    published_.console_shown = now.console_shown;
    published_.help_shown = now.help_shown;
    console_->set_visible(now.console_shown);
    emit panels_changed();
}

void MainWindow::tell_rows(const TheProjection &, const TheProjection &now) {
    const values::RowModel &rows = operators::rows_of(host_.session().edit());
    rows_model_->show_rows(rows, now.marked, now.main, now.selected_keys);
    structure_->show_rows(rows, now.marked, now.main);
    published_.rows = now.rows;
    published_.marked = now.marked;
    published_.main = now.main;
    //   The key set is a cell of this same publish row: the row delegates paint their keys red from it, so a publish that
    //   forgot to take it would leave a key red after the set was emptied.
    published_.selected_keys = now.selected_keys;
}

void MainWindow::tell_timeline(const TheProjection &, const TheProjection &now) {
    time_view_->set_marked(now.marked, now.main);
    time_view_->show_rows(now.start_frame, now.max_key_frame, now.playhead, now.playing, now.fps);
    published_.start_frame = now.start_frame;
    published_.max_key_frame = now.max_key_frame;
    published_.fps = now.fps;
    published_.playhead = now.playhead;
    published_.playing = now.playing;
}

void MainWindow::tell_menus(const TheProjection &, const TheProjection &now) {
    for (const TheProjection::Menu &cell : now.menus)
        menu_model_->set_cells(cell.name, cell.checked, cell.enabled);
    published_.menus = now.menus;
}

void MainWindow::tell_readings(const TheProjection &, const TheProjection &now) {
    published_.state_reading = now.state_reading;
    published_.properties_reading = now.properties_reading;
    if (!now.properties_shown)
        return;
    properties_->refresh(now.state_reading, now.properties_reading);
}

void MainWindow::record_publish(long long micros) {
    publish_us_last_ = micros;
    publish_us_[publish_us_at_] = micros;
    publish_us_at_ = (publish_us_at_ + 1) % kTheRingSize;
    if (publish_samples_ < kTheRingSize)
        ++publish_samples_;
}

//   The one publish: recompute the projection, compare it whole with the one the scene was told last, and tell the cells
//   that moved. A publish does no device work, waits for no other thread and starts no event loop.
void MainWindow::publish_projection() {
    if (publishing_)
        return;
    publishing_ = true;
    const unsigned long long cycles_at_start = cycles_this_thread_has_run();
    const TheProjection now = projection_now();
    ++publishes_;
    //   Every question is asked of the record as this publish found it, before any row writes it: two rows that stand on
    //   the same cells (the timeline draws the rows the selection picks) would otherwise hide a move from each other.
    std::vector<const ThePublish *> moved;
    for (const ThePublish &row : publish_table()) {
        if (row.moved(published_, now))
            moved.push_back(&row);
    }
    for (const ThePublish *row : moved) {
        ++notifies_;
        (this->*row->tell)(published_, now);
    }
    publishing_ = false;
    record_publish(microseconds_of_cpu_time(cycles_at_start, cycles_this_thread_has_run()));
}

void MainWindow::catch_up() { publish_projection(); }

//   A language call names one cell of the projection, so it takes the same entry: the publish re-reads every label from
//   the catalog once it has seen the cell move.
void MainWindow::retranslate() { publish_projection(); }

std::vector<std::string> MainWindow::unpublished_cells() {
    const TheProjection now = projection_now();
    std::vector<std::string> cells;
    for (const ThePublish &row : publish_table()) {
        if (row.moved(published_, now))
            cells.push_back(row.cell);
    }
    if (cells.empty() && !(now == published_))
        cells.push_back(kACellNoRowNames);
    return cells;
}

MainWindow::PublishTiming MainWindow::publish_timing() const {
    PublishTiming timing;
    timing.publishes = publishes_;
    timing.scopes = scopes_;
    timing.notifies = notifies_;
    timing.samples = publish_samples_;
    timing.last_us = publish_us_last_;
    std::vector<long long> samples = publish_samples_us();
    if (!samples.empty()) {
        std::sort(samples.begin(), samples.end());
        const std::size_t last = samples.size() - 1;
        const std::size_t p95 = static_cast<std::size_t>((samples.size() * 95 + 99) / 100) - 1;
        timing.median_us = samples[last / 2];
        timing.p95_us = samples[p95 < last ? p95 : last];
    }
    return timing;
}

std::vector<long long> MainWindow::publish_samples_us() const {
    std::vector<long long> samples;
    samples.reserve(static_cast<std::size_t>(publish_samples_));
    const int oldest = publish_samples_ < kTheRingSize ? 0 : publish_us_at_;
    for (long long at = 0; at < publish_samples_; ++at) {
        samples.push_back(publish_us_[(oldest + static_cast<int>(at)) % kTheRingSize]);
    }
    return samples;
}

void MainWindow::pointer_arrived(const PointerEvent &event) {
    Viewport *widget = viewport();
    if (widget == nullptr)
        return;
    if (event.phase == "wheel") {
        widget->note_pointer(event);
        const QSize canvas = widget->canvas();
        operators::Params params;
        operators::put_param(params, "move_view", "gesture", "zoom");
        operators::put_param(params, "move_view", "steps", static_cast<long long>(event.steps));
        operators::put_param(params, "move_view", "width", static_cast<long long>(canvas.width()));
        operators::put_param(params, "move_view", "height", static_cast<long long>(canvas.height()));
        operators::OperatorResult answer;
        call("move_view", params, answer);
        return;
    }
    const session::GizmoGesture &gesture = host_.session().view().gesture();
    const bool gizmo =
        event.button == "left" || event.button == "right" || (gesture.modal_dragging && event.phase == "move");
    //   A move or a release is the gizmo's only while a drag of it runs, and every other event that no door acts on
    //   is the item's own reading and goes no further.
    if ((!gizmo && event.button != "middle") ||
        (gizmo && (event.phase == "move" || event.phase == "release") && !gesture.dragging)) {
        widget->note_pointer(event);
        return;
    }
    operators::Params params;
    operators::put_param(params, "viewport_pointer", "phase", event.phase);
    operators::put_param(params, "viewport_pointer", "x", event.x);
    operators::put_param(params, "viewport_pointer", "y", event.y);
    if (!event.button.empty())
        operators::put_param(params, "viewport_pointer", "button", event.button);
    //   A move says the button stays down whether or not one is named: the drag a g or r key runs is driven by
    //   moves that carry no button at all.
    if (event.phase == "move")
        operators::put_param(params, "viewport_pointer", "held", true);
    if (event.ctrl)
        operators::put_param(params, "viewport_pointer", "ctrl", true);
    if (event.shift)
        operators::put_param(params, "viewport_pointer", "shift", true);
    operators::OperatorResult answer;
    call("viewport_pointer", params, answer);
}

void MainWindow::start_beat() {
    beat_->stop();
    beat_anchor_ns_ = time_now_ns();
    beat_ordinal_ = 0;
    beat_lag_ms_ = 0;
    beat_drops_ = 0;
    arm_next_beat(beat_anchor_ns_);
}

void MainWindow::stop_beat() { beat_->stop(); }

void MainWindow::arm_next_beat(std::int64_t now_ns) {
    beat_->start(wait_ms(beat_anchor_ns_ + (beat_ordinal_ + 1) * kTheBeatPeriodNs, now_ns));
}

void MainWindow::beat_arrived() {
    if (operators::OperatorDoor::instance().depth() != 0) {
        arm_next_beat(time_now_ns());
        return;
    }
    beat_once();
    const std::int64_t now_ns = time_now_ns();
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
    arm_next_beat(now_ns);
}

void MainWindow::beat_once() {
    ++beats_;
    const bool beat_was_running = in_beat_;
    in_beat_ = true;
    //   The clock's one call is the picture's, and the picture's operator arrives with the viewport's own ticket: a
    //   build that carries no such name has nothing to hand over, and the clock does not turn that absence into a
    //   refusal line thirty times a second.
    if (operators::Registry::instance().find(kThePictureCallName) != nullptr) {
        operators::OperatorResult answer;
        call(kThePictureCallName, operators::Params(), answer);
    }
    in_beat_ = beat_was_running;
    //   The one cell the beat moves is the playhead, because the clock is the picture's clock and the time view draws
    //   where it stands. That move is recorded in the published projection as well: the scene now shows this frame, and a
    //   publish that found the old one there would call a cell it already drew a leak.
    const int playhead = static_cast<int>(host_.session().view().cursor());
    time_view_->show_frame(playhead);
    published_.playhead = playhead;
    //   The last key stops the playback inside this beat, so the switch is the one cell besides the playhead the beat
    //   moves. The button that draws it and the menu row that ticks it both read a publish, and this is the publish that
    //   says the playback stopped: without it the button keeps saying Pause until the person does something else.
    if (published_.playing != host_.session().view().playing())
        publish_projection();
}

void MainWindow::note_call(const operators::OperatorCallEvent &) {}

void MainWindow::note_scope_closed(const operators::OperatorScopeReport &) {
    ++scopes_;
    //   The clock's own scope moves the world one beat and publishes nothing: the picture is the beat's business and the
    //   scene reads the playhead the beat wrote. A publish of its own would be a second look at the same frame. A scope
    //   that closes while this window is publishing is one of the two readings a publish asks the door for, and what it
    //   reads is already the projection being compared.
    if (publishing_ || in_beat_)
        return;
    publish_projection();
}

bool MainWindow::eventFilter(QObject *watched, QEvent *event) {
    return key_is_taken_before_focus(*this, watched, event);
}

//   The scene asks this for a press the item that holds the keyboard let go: the keymap says what the combination
//   does, and true says the table answered it.
bool MainWindow::key_pressed(int key, int modifiers) { return key_is_taken_after_focus(*this, key, modifiers); }

void MainWindow::menu_row_triggered(const QString &name) { trigger(name.toStdString()); }

void MainWindow::close_panel(const QString &name) { panel_was_closed(cell_of_a_dock(name.toStdString())); }

void MainWindow::language_pressed() {
    operators::Params params;
    operators::put_param(params, "set_language", "language",
                         language_code(language() == Language::Chinese ? Language::English : Language::Chinese));
    operators::OperatorResult answer;
    call("set_language", params, answer);
}

void MainWindow::progress_cancel_pressed() {
    operators::Params params;
    operators::OperatorResult answer;
    call("cancel_export", params, answer);
}

}
}
