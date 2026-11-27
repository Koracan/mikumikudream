#include "gui/window.h"

#include "gui/curve_section.h"
#include "gui/interface_support.h"
#include "gui/key_widgets.h"
#include "gui/keymap.h"
#include "gui/language.h"

#include "core/app_paths.h"
#include "core/log_line.h"
#include "core/project_value.h"
#include "core/text_builder.h"
#include "gpu_render/gpu_frame.h"
#include "io/data_sink_text.h"
#include "io/json_reader.h"
#include "core/json_writer.h"
#include "io/text_spelling.h"
#include "operators/registry.h"
#include "operators/scope.h"
#include "operators/values.h"
#include "runtime/data_dirs.h"
#include "session/view_write.h"

#include <QtCore/QCoreApplication>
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

//   The export this window shows: the call that starts it, the reading its popup is filled from, and how often that
//   reading is taken while the bake runs.
const char *const kTheExportCallName = "export_baked_vmd";
const char *const kTheExportProgressCallName = "export_progress";
constexpr int kTheExportPollMilliseconds = 100;

//   The application property this window hangs itself on, for the module a script reaches the window through.
const char *const kTheBackendProperty = "mmdm_backend";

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
    qmlRegisterUncreatableType<CurveSection>("Mmdm", 1, 0, "CurveSection", "the properties panel owns this section");
    qmlRegisterUncreatableType<ConsolePanel>("Mmdm", 1, 0, "ConsolePanel", "the window owns this panel");
}

const char *const kDeleteModelName = "delete_model";
const char *const kAttachRowName = "mmdm_action_view_attach";

//   The two object names the scene's own menu rows and menus begin with: the words a row shows are the catalog's line
//   for the name it declares, so a row added in QML is translated without anyone listing it a second time.
const char *const kAnActionNamePrefix = "mmdm_action_";
const char *const kAMenuNamePrefix = "mmdm_menu_";

//   The menu a row stands in is the nearest parent the scene keys as a menu.
std::string the_menu_a_row_stands_in(const QObject &row) {
    for (QObject *at = row.parent(); at != nullptr; at = at->parent()) {
        const std::string name = at->objectName().toStdString();
        if (name.rfind(kAMenuNamePrefix, 0) == 0)
            return name;
    }
    return std::string();
}

//   Every item the scene names, one visit each: a row (an Action, with the menu it stands in) or a menu. One walk answers
//   both the pass that writes the words into the scene and the listing that reads them back out of it.
template <typename OnRow, typename OnMenu>
void for_each_scene_item(const QQuickWindow *window, OnRow on_row, OnMenu on_menu) {
    if (window == nullptr)
        return;
    for (QObject *item : window->findChildren<QObject *>()) {
        const std::string name = item->objectName().toStdString();
        if (name.rfind(kAnActionNamePrefix, 0) == 0 && item->inherits("QQuickAction"))
            on_row(*item, name, the_menu_a_row_stands_in(*item));
        else if (name.rfind(kAMenuNamePrefix, 0) == 0 && item->inherits("QQuickMenu"))
            on_menu(*item, name);
    }
}

//   The commands module is a person's file under this run's data root: this program imports it, hands it the window it
//   publishes on, and reads back whether it arrived. The path is put in as one literal, so the file it names and the
//   file this text runs cannot drift apart.
std::string commands_import_source(const std::string &path) {
    return TextBuilder()
        .literal("import importlib.util\n"
                 "import sys\n"
                 "from PySide6.QtGui import QGuiApplication\n"
                 "from PySide6.QtQml import QQmlEngine\n"
                 "from PySide6.QtQuick import QQuickWindow\n"
                 "\n"
                 "spec = importlib.util.spec_from_file_location('commands', ")
        .literal(json::quote(path))
        .literal(")\n"
                 "module = importlib.util.module_from_spec(spec)\n"
                 "sys.modules['commands'] = module\n"
                 "spec.loader.exec_module(module)\n"
                 "scene = next((window for window in QGuiApplication.topLevelWindows()\n"
                 "              if isinstance(window, QQuickWindow)), None)\n"
                 "if scene is None:\n"
                 "    raise RuntimeError('the scene has no window to publish the commands object on')\n"
                 "context = QQmlEngine.contextForObject(scene)\n"
                 "context.contextProperty('backend').publish_commands(module.the_commands)\n")
        .take();
}

//   The plugins module ships beside the executable and is handed the two roots this run resolved, so the directories
//   it scans are the ones this executable was built to scan.
std::string plugins_import_source(const std::string &data_root, const std::string &exe_dir) {
    return TextBuilder()
        .literal("import mmdm_plugins\n"
                 "mmdm_plugins.start(")
        .literal(json::quote(data_root))
        .literal(", ")
        .literal(json::quote(exe_dir))
        .literal(")\n")
        .take();
}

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
    //   A script that has not seen this run start finds the window through the application object, so the window hangs
    //   itself there before the scene exists: a run whose scene never loads still has to be able to say so.
    if (QCoreApplication *application = QCoreApplication::instance())
        application->setProperty(kTheBackendProperty, QVariant::fromValue<QObject *>(this));

    //   The palette the platform handed this run is the one the controls are drawn with: the style is chosen before a
    //   single control is made, and every colour this window paints is read from that same palette.
    QQuickStyle::setStyle("Fusion");

    rows_model_ = std::make_unique<RowsModel>();
    structure_ = std::make_unique<StructureView>();
    time_view_ = std::make_unique<TimeView>();
    properties_ = std::make_unique<PropertiesPanel>();
    console_ = std::make_unique<ConsolePanel>();
    toasts_ = std::make_unique<ToastStack>();
    //   The kind's word is the catalog's, so the rows already on the screen are laid out again on the one language
    //   publish this window has.
    connect(this, &MainWindow::language_changed, toasts_.get(), &ToastStack::retranslate);
    time_view_->set_rows_model(rows_model_.get());

    console_->set_line_entered([this](const std::string &code) { this->run_console_line(code); });
    time_view_->set_frame_move_callback([this](int frame) {
        operators::Params params;
        operators::put_param(params, "set_frame", "frame", frame);
        operators::OperatorResult answer;
        call("set_frame", params, answer);
    });
    time_view_->set_problem_callback([this](const std::string &text) {
        say(mmdm::gui::tr("toast.problem.time_view").arg(QString::fromStdString(text)).toStdString(),
            ToastKind::Failure);
    });
    time_view_->set_play_pause_callback([this] { this->run_menu_row("mmdm_action_play_pause"); });
    time_view_->set_gesture_callback([this] { this->run_time_gesture(); });
    time_view_->set_delete_pressed([this] {
        operators::Params params;
        operators::OperatorResult answer;
        call("delete_key", params, answer);
    });
    structure_->set_row_clicked([this](const values::RowIdentity &row, values::SelectMode mode) {
        operators::Params params;
        operators::put_param(params, "select_row", "row", row.text());
        operators::put_param(params, "select_row", "mode", select_mode_name(mode));
        operators::OperatorResult answer;
        call("select_row", params, answer);
    });
    structure_->set_row_menu(
        [this](const values::RowIdentity &row) { return this->menu_of_row(row); },
        [this](const std::string &name, const values::RowIdentity &row) { return this->run_row_menu_item(name, row); });
    properties_->set_commit_callback(
        [this](const std::string &component, double value, EditPhase phase, std::string *problem) {
            return this->land_a_field(component, value, phase, problem);
        });
    properties_->set_preview_callback([this](const std::string &component, double value, std::string *problem) {
        return this->land_a_field(component, value, EditPhase::Typing, problem);
    });
    properties_->set_step_callback([this](const std::string &component, double notches, std::string *problem) {
        return this->step_a_field(component, notches, problem);
    });
    properties_->set_targets_callback([this](const std::string &model, std::vector<std::string> *bones,
                                             std::string *problem) { this->bones_of_a_target(model, bones, problem); });
    properties_->set_cancel_callback([this](const std::string &component) {
        operators::Params params;
        operators::put_param(params, "properties_field", "component", component);
        operators::put_param(params, "properties_field", "phase", edit_phase_name(EditPhase::Cancel));
        operators::OperatorResult answer;
        call("properties_field", params, answer);
    });
    properties_->curve()->set_candidate_callback(
        [this](const std::string &channel, InterpolationCurve curve, bool all, CurvePhase phase, std::string *problem) {
            return this->hold_the_candidate_curve(phase, channel, curve, all, problem);
        });
    properties_->curve()->set_write_callback(
        [this](const std::string &channel, InterpolationCurve curve, bool all, std::string *problem) {
            return this->write_the_curve(channel, curve, all, problem);
        });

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
    export_poll_ = new QTimer(this);
    export_poll_->setObjectName(QString::fromUtf8("mmdm_export_poll"));
    export_poll_->setInterval(kTheExportPollMilliseconds);
    QObject::connect(export_poll_, &QTimer::timeout, this, [this] { read_export_progress(); });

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
    //   A window that goes away leaves no handle behind: a script running while this one closes would otherwise read a
    //   pointer to an object that is not there any more.
    if (QCoreApplication *application = QCoreApplication::instance())
        application->setProperty(kTheBackendProperty, QVariant());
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
    //   The File menu's rows name the commands object before the module that answers for it has been imported: the name
    //   stands in the context with nothing behind it, and the import below fills it.
    engine_->rootContext()->setContextProperty(QString::fromUtf8("commands"), QVariant::fromValue<QObject *>(nullptr));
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
    load_commands();
    load_plugins();
    translate_scene();
    check_keymap_targets();
}

//   One import, once per run: the module runs inside the embedded interpreter, so a broken one is a failed execution
//   and not a crash, and the window it stands in goes on with the seven rows that module answers for switched off.
void MainWindow::load_commands() {
    const DataDirs dirs = resolve_data_dirs();
    const std::string path = TextBuilder().literal(dirs.root).literal("/python_scripts/commands.py").take();
    ScriptReport report;
    //   The line stderr and commandsProblem carry is the English contract; the row this window says is the same fact
    //   read out of the catalog in the language this run speaks.
    QString said;
    if (dirs.root.empty()) {
        commands_problem_ = "this run has no data root, so its commands module has no path";
        said = mmdm::gui::tr("toast.problem.commands_no_data_root");
    } else if (!file_exists(path)) {
        commands_problem_ = TextBuilder().literal("no commands module is at ").literal(path).take();
        said = mmdm::gui::tr("toast.problem.commands_missing").arg(QString::fromStdString(path));
    } else {
        report = interpreter().run_fresh(commands_import_source(path));
    }
    const bool arrived = the_run_completed(report) && commands_ != nullptr;
    if (commands_problem_.empty() && arrived) {
        commands_ready_ = true;
        emit commands_changed();
        return;
    }
    if (commands_problem_.empty()) {
        const bool published = the_run_completed(report);
        const std::string reason = the_last_line_of(report.traceback);
        commands_problem_ = TextBuilder()
                                .literal("the commands module at ")
                                .literal(path)
                                .literal(published ? " published no object" : " could not be imported: ")
                                .literal(published ? std::string() : reason)
                                .take();
        said = published ? mmdm::gui::tr("toast.problem.commands_no_object").arg(QString::fromStdString(path))
                         : mmdm::gui::tr("toast.problem.commands_import")
                               .arg(QString::fromStdString(path), QString::fromStdString(reason));
    }
    std::fprintf(stderr, "[FAIL] %s\n", commands_problem_.c_str());
    if (!report.stderr_text.empty())
        std::fprintf(stderr, "%s\n", report.stderr_text.c_str());
    std::fflush(stderr);
    say(said.toStdString(), ToastKind::Failure);
    emit commands_changed();
}

//   The plugin host is this program's own module beside the executable: it scans the two roots, imports every plugin and
//   publishes the one object the scene reads. A host that does not arrive costs the plugin rows and nothing else.
void MainWindow::load_plugins() {
    const DataDirs dirs = resolve_data_dirs();
    const std::string exe_dir = mmdm::executable_dir();
    const std::string path = TextBuilder().literal(exe_dir).literal("/python_scripts/mmdm_plugins.py").take();
    ScriptReport report;
    std::string problem;
    QString said;
    if (!file_exists(path)) {
        problem = TextBuilder().literal("no plugins module is at ").literal(path).take();
        said = mmdm::gui::tr("toast.problem.plugins_missing").arg(QString::fromStdString(path));
    } else {
        report = interpreter().run_fresh(plugins_import_source(dirs.root, exe_dir));
    }
    //   What the host wrote on stderr is a reading of this run and not the answer to one question, so it is printed
    //   whether or not the host arrived: a skipped plugin directory has nowhere else to be said.
    if (!report.stderr_text.empty()) {
        std::fprintf(stderr, "%s\n", report.stderr_text.c_str());
        std::fflush(stderr);
    }
    const bool arrived = report.ran && report.exit_code == operators::kJudgedYes && plugins_ != nullptr;
    if (arrived)
        return;
    if (problem.empty()) {
        const bool published = the_run_completed(report);
        const std::string reason = the_last_line_of(report.traceback);
        problem = TextBuilder()
                      .literal("the plugins module at ")
                      .literal(path)
                      .literal(published ? " published no object" : " could not be imported: ")
                      .literal(published ? std::string() : reason)
                      .take();
        said = published ? mmdm::gui::tr("toast.problem.plugins_no_object").arg(QString::fromStdString(path))
                         : mmdm::gui::tr("toast.problem.plugins_import")
                               .arg(QString::fromStdString(path), QString::fromStdString(reason));
    }
    std::fprintf(stderr, "[FAIL] %s\n", problem.c_str());
    std::fflush(stderr);
    say(said.toStdString(), ToastKind::Failure);
}

void MainWindow::publish_commands(QObject *commands) {
    commands_ = commands;
    if (engine_ != nullptr)
        engine_->rootContext()->setContextProperty(QString::fromUtf8("commands"), commands);
}

void MainWindow::plugin_status(const QString &text) { say(text.toStdString(), ToastKind::Info); }

void MainWindow::publish_plugins(QObject *plugins) {
    plugins_ = plugins;
    if (engine_ != nullptr)
        engine_->rootContext()->setContextProperty(QString::fromUtf8("plugins"), plugins);
}

//   The language pass ends on the plugin rows: the window's own menus are rewritten first, so a plugin row is told after
//   the pass that would overwrite a row named like one of the window's.
void MainWindow::retranslate_plugins() {
    if (plugins_ != nullptr)
        QMetaObject::invokeMethod(plugins_, "retranslate");
}

//   The scene's rows and menus carry the names the catalog is keyed by, so one walk of the tree says every word: what a
//   row shows is its label, the sentence about it and the combination the one keymap answered for it.
void MainWindow::translate_scene() {
    for_each_scene_item(
        window_,
        [](QObject &row, const std::string &name, const std::string &) {
            row.setProperty("text", an_action_label(name));
            row.setProperty("toolTip", an_action_tip(name));
            const KeyRow *key = find_a_key_row_of_a_menu_row(name);
            row.setProperty("shortcutText",
                            key != nullptr ? QString::fromStdString(key_combination_text(*key)) : QString());
        },
        [](QObject &menu, const std::string &name) { menu.setProperty("title", a_menu_title(name)); });
}

//   The one walk once the scene is up: a key whose landing this scene never wrote does nothing, and this is the moment
//   to say which keys those are. The window starts either way; the scene may legitimately be missing a row.
void MainWindow::check_keymap_targets() {
    for (const KeyTarget &target : key_targets(window_)) {
        if (target.found)
            continue;
        const std::string said = a_key_with_no_row_text(target.combination, target.target);
        std::fprintf(stderr, "[FAIL] mmdm_gui: %s\n", said.c_str());
        std::fflush(stderr);
        say(mmdm::gui::tr("toast.problem.key_without_a_row")
                .arg(QString::fromStdString(target.combination), QString::fromStdString(target.target))
                .toStdString(),
            ToastKind::Failure);
    }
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

bool MainWindow::modal_is_up() { return QApplication::activeModalWidget() != nullptr; }

//   The pixel pair this window stands on is the one its viewport item draws: asked of the one place that answers it, so
//   this window has no second way of working out a canvas from its own geometry.
ViewportSite MainWindow::viewport_site() const {
    std::string refusal;
    return canvas_of_window(&refusal);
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

std::unique_ptr<operators::Scope> MainWindow::open_a_scope() { return host_.open_a_scope(); }

void MainWindow::command_failed(const std::string &line) {
    say(mmdm::gui::tr("toast.problem.command_line").arg(QString::fromStdString(line)).toStdString(),
        ToastKind::Failure);
}

ScriptInterpreter &MainWindow::interpreter() {
    if (interpreter_ == nullptr)
        interpreter_ = std::make_unique<ScriptInterpreter>();
    return *interpreter_;
}

std::string MainWindow::run_console_line(const std::string &code) {
    std::string said;
    {
        const std::unique_ptr<operators::Scope> scope = host_.open_a_scope();
        const ScriptReport report = interpreter().run(code);
        //   A line typed into the console owns a layer of its own, so a line that did not finish puts that layer back;
        //   the same line run from inside a script joins the script's layer and leaves the verdict to the script.
        if (scope != nullptr && !the_run_completed(report))
            scope->it_failed(why_the_run_did_not_complete(report));
        said = text_of_a_report(report);
    }
    if (ConsolePanel *panel = console()) {
        panel->append(QString::fromStdString(TextBuilder().literal(">>> ").literal(code).take()));
        panel->append(QString::fromStdString(said));
    }
    return said;
}

//   The gesture's script is this program's own: it ships beside the executable, which is where a build puts every
//   script of src/python_scripts, and not under the data root, where a person's own scripts live.
void MainWindow::run_time_gesture() {
    const std::string path =
        TextBuilder().literal(mmdm::executable_dir()).literal("/python_scripts/time_view_gesture.py").take();
    ScriptReport report;
    const bool missing = !mmdm::file_exists(path);
    if (missing) {
        report.refused = true;
        report.exit_code = operators::kRefused;
        report.refusal = TextBuilder()
                             .literal("the time view's gesture script is not beside this program (")
                             .literal(path)
                             .literal("), so the gesture was answered and nothing acted on it")
                             .take();
        report.text = report.refusal;
    } else {
        const std::unique_ptr<operators::Scope> scope = host_.open_a_scope();
        report = interpreter().run_file(path);
        if (scope != nullptr && !the_run_completed(report))
            scope->it_failed(why_the_run_did_not_complete(report));
    }
    if (report.refused || !report.ran || report.exit_code != operators::kJudgedYes) {
        const std::string said = text_of_a_report(report);
        std::fprintf(stderr, "[FAIL] %s\n", said.c_str());
        std::fflush(stderr);
        //   The script's own sentence is a foreign one, so it goes inside a translated frame as data; a missing script
        //   is this window's own sentence and says so whole.
        say(missing
                ? mmdm::gui::tr("toast.problem.gesture_script_missing").arg(QString::fromStdString(path)).toStdString()
                : mmdm::gui::tr("toast.problem.gesture_failed").arg(QString::fromStdString(said)).toStdString(),
            ToastKind::Failure);
    }
}

//   The IK switch's own scripts, beside the executable as every script of this program is: on and off write this frame's
//   record and none takes it out, and all three read the chain and the frame off the session's own reading. A script that
//   is not there, or that did not land, says its one sentence on the panel the cells were clicked on, like every other
//   refusal that panel's cells earn.
void MainWindow::run_ik_script(const char *script) {
    const std::string path =
        TextBuilder().literal(mmdm::executable_dir()).literal("/python_scripts/").literal(script).take();
    ScriptReport report;
    if (!mmdm::file_exists(path)) {
        report.refused = true;
        report.exit_code = operators::kRefused;
        report.refusal = TextBuilder()
                             .literal("the IK switch script is not beside this program (")
                             .literal(path)
                             .literal("), so nothing was written")
                             .take();
        report.text = report.refusal;
    } else {
        const std::unique_ptr<operators::Scope> scope = host_.open_a_scope();
        report = interpreter().run_file(path);
        if (scope != nullptr && !the_run_completed(report))
            scope->it_failed(why_the_run_did_not_complete(report));
    }
    const bool landed = !report.refused && report.ran && report.exit_code == operators::kJudgedYes;
    //   The panel prints one sentence, so a script that crashed hands it the line the crash is named by; the whole
    //   traceback stays in this run's log, which is where a person reads why. A landed click clears that sentence.
    std::string line;
    if (!landed) {
        line = report.refusal.empty() ? the_last_line_of(report.traceback) : report.refusal;
        if (line.empty())
            line = text_of_a_report(report);
    }
    if (properties_ != nullptr)
        properties_->show_problem(line);
    if (landed)
        return;
    std::fprintf(stderr, "[FAIL] %s\n", text_of_a_report(report).c_str());
    std::fflush(stderr);
}

//   The external parent cell's one write: the node the cell stands on, the frame it was read at, and - for a bind -
//   the model and the bone the two dropdowns were left on. One call is one layer, so one click is one step, and a refusal
//   is the sentence the panel shows over its pages.
void MainWindow::external_parent_bound() {
    if (properties_ == nullptr)
        return;
    operators::Params params;
    if (!properties_->external_parent_model_identity().empty())
        operators::put_param(params, "external_parent", "model", properties_->external_parent_model_identity());
    operators::put_param(params, "external_parent", "node", properties_->external_parent_node());
    operators::put_param(params, "external_parent", "frame", properties_->external_parent_frame());
    operators::put_param(params, "external_parent", "target_model", properties_->external_parent_chosen_model());
    operators::put_param(params, "external_parent", "target_bone", properties_->external_parent_chosen_bone());
    land_an_external_parent(params);
}

void MainWindow::external_parent_unbound() {
    if (properties_ == nullptr)
        return;
    operators::Params params;
    if (!properties_->external_parent_model_identity().empty())
        operators::put_param(params, "external_parent", "model", properties_->external_parent_model_identity());
    operators::put_param(params, "external_parent", "node", properties_->external_parent_node());
    operators::put_param(params, "external_parent", "frame", properties_->external_parent_frame());
    land_an_external_parent(params);
}

void MainWindow::external_parent_model_chosen(int index) {
    if (properties_ != nullptr)
        properties_->external_parent_model_chosen(index);
}

void MainWindow::external_parent_bone_chosen(int index) {
    if (properties_ != nullptr)
        properties_->external_parent_bone_chosen(index);
}

void MainWindow::land_an_external_parent(const operators::Params &params) {
    operators::OperatorResult answer;
    const operators::CallStatus status = call("external_parent", params, answer);
    if (status == operators::CallStatus::Ran && answer.ok)
        return;
    if (properties_ != nullptr)
        properties_->show_problem(answer.error.empty() ? operators::call_status_text(status, answer.ok) : answer.error);
}

//   The bones one model offers as a parent, read through the one call that answers that skeleton: the cell holds them
//   until the model its first dropdown stands on moves, because no edit of the action moves a bone.
void MainWindow::bones_of_a_target(const std::string &model, std::vector<std::string> *bones, std::string *problem) {
    operators::Params params;
    operators::put_param(params, "external_parent_targets", "model", model);
    io::TextSink sink;
    operators::OperatorResult answer;
    const operators::CallStatus status = host_.call("external_parent_targets", params, answer, &sink);
    if (status != operators::CallStatus::Ran || !answer.ok) {
        if (problem != nullptr)
            *problem = answer.error.empty() ? operators::call_status_text(status, answer.ok) : answer.error;
        return;
    }
    if (bones != nullptr)
        *bones = Reading(sink.take()).texts_cell("bones");
}

void MainWindow::ik_switch_on() { run_ik_script("ik_switch_on.py"); }

void MainWindow::ik_switch_off() { run_ik_script("ik_switch_off.py"); }

void MainWindow::ik_switch_clear() { run_ik_script("ik_switch_clear.py"); }

//   A row the scene writes is an Action of the menu bar, and its name is the one a click and a key both give it: a
//   checkable row toggles its own tick and then says it was triggered, so both roads reach one handler. A greyed row is
//   one neither road can act on.
std::string MainWindow::run_menu_row(const std::string &name, std::string *problem) {
    QObject *row = menu_row_of_the_scene(window_, name);
    if (row == nullptr) {
        const KeyRow *key = find_a_key_row_of_a_menu_row(name);
        const std::string said = key != nullptr ? a_key_with_no_row_text(key_combination_text(*key), name)
                                                : TextBuilder()
                                                      .literal("this scene writes no row named '")
                                                      .literal(name)
                                                      .literal("'; nothing was done")
                                                      .take();
        std::fprintf(stderr, "[FAIL] mmdm_gui: %s\n", said.c_str());
        std::fflush(stderr);
        if (problem != nullptr)
            *problem = said;
        say(key != nullptr
                ? mmdm::gui::tr("toast.problem.key_without_a_row")
                      .arg(QString::fromStdString(key_combination_text(*key)), QString::fromStdString(name))
                      .toStdString()
                : mmdm::gui::tr("toast.problem.menu_row_missing").arg(QString::fromStdString(name)).toStdString(),
            ToastKind::Failure);
        return std::string();
    }
    if (row->property("enabled").toBool())
        QMetaObject::invokeMethod(row, "trigger", Q_ARG(QObject *, nullptr));
    return last_answer_text();
}

//   What this window says: one row of its own stack. It writes no cell of the session, so it publishes nothing and asks
//   no scope; the readings the status line carries are where they were.
void MainWindow::say(const std::string &text, ToastKind kind) { toasts_->raise(text, kind); }

int MainWindow::raise_toast(const QString &text, const QString &kind) {
    return toasts_->raise(text.toStdString(), toast_kind_named(kind.toStdString()));
}

QVariantList MainWindow::toasts_read() const { return toasts_->reading(); }

void MainWindow::attach_toast_layer(QQuickItem *layer) { toasts_->settle_on(layer); }

void MainWindow::note_control_port(int port) {
    const QString text = port > 0 ? QString::number(port) : QString();
    if (text == port_text_)
        return;
    port_text_ = text;
    emit port_text_changed();
}

QVariantMap MainWindow::export_popup() const {
    QVariantMap popup;
    popup.insert("visible", export_visible_);
    popup.insert("running", export_running_);
    popup.insert("frames", export_frames_);
    popup.insert("total", export_total_);
    popup.insert("text", export_popup_text());
    popup.insert("button", export_running_ ? "cancel" : "close");
    popup.insert("title", mmdm::gui::tr("export.title"));
    popup.insert("buttonText", export_running_ ? mmdm::gui::tr("export.cancel") : mmdm::gui::tr("export.close"));
    popup.insert("buttonTooltip", export_running_ ? mmdm::gui::tr("export.cancel_tooltip") : QString());
    return popup;
}

//   The one sentence the popup carries: while the bake runs it is the frames of that bake, and once the bake has ended
//   it is what the bake's own record says about its end, so the numbers and the reason never come from two readings.
QString MainWindow::export_popup_text() const {
    if (!export_visible_)
        return QString();
    if (export_running_) {
        const long long percent = export_total_ > 0 ? export_frames_ * 100 / export_total_ : 0;
        return mmdm::gui::tr("export.progress.format").arg(export_frames_).arg(export_total_).arg(percent);
    }
    if (!export_problem_.empty())
        return QString::fromStdString(export_problem_);
    return mmdm::gui::tr("export.progress.format_done").arg(export_landed_).arg(export_wanted_).arg(export_bytes_);
}

void MainWindow::export_popup_pressed() {
    if (export_running_) {
        progress_cancel_pressed();
        return;
    }
    if (!export_visible_)
        return;
    export_visible_ = false;
    emit export_popup_changed();
}

std::string MainWindow::status_text() const {
    const session::Session &the = host_.session();
    const GestureOverride &candidate = the.view().candidate();
    return TextBuilder()
        .literal("session: undo_depth=")
        .integer(the.history().depth())
        .literal(" undo_cursor=")
        .integer(the.history().cursor())
        .literal(" physics=")
        .literal(the.edit().project().session().physics ? "on" : "off")
        .literal(" preview=")
        .literal(the.view().preview().empty() ? std::string("-") : the.view().preview())
        .literal(" candidate_poses=")
        .integer(static_cast<long long>(candidate.bones.size()))
        .take();
}

QString MainWindow::language_text_q() const { return language_line(); }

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
    if (operators::OperatorDoor::instance().a_scope_is_open()) {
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

//   The docks this window carries: one name and the cell that name stands for. The one table behind every question a
//   dock's name is asked - which cell it is, what the call names, and what a refusal lists.
namespace {

struct DockName {
    const char *name;
    session::AppPanel panel;
};

const DockName kTheDocks[] = {
    {"structure", session::AppPanel::Structure},
    {"properties", session::AppPanel::Properties},
    {"help", session::AppPanel::Help},
    {"console", session::AppPanel::Console},
};

}

bool MainWindow::dock_named(const std::string &name, session::AppPanel *out) {
    for (const DockName &one : kTheDocks) {
        if (name != one.name)
            continue;
        if (out != nullptr)
            *out = one.panel;
        return true;
    }
    return false;
}

std::string MainWindow::dock_names_text(const std::string &separator) {
    TextBuilder text;
    for (const DockName &one : kTheDocks) {
        if (text.value().size() != 0)
            text.literal(separator);
        text.literal(one.name);
    }
    return text.take();
}

bool MainWindow::land_a_field(const std::string &component, double value, EditPhase phase, std::string *problem) {
    const bool typing = phase == EditPhase::Typing;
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
        show_it = !typing;
        operators::put_param(params, entry, "component", component);
        operators::put_param(params, entry, "value", PropertiesPanel::as_stored(component, confirmed));
    } else {
        operators::put_param(params, entry, "component", component);
        operators::put_param(params, entry, "phase", edit_phase_name(phase));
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
    if (PropertiesPanel::is_a_curve_component(component))
        return curve() != nullptr && curve()->step_a_number(component, notches, problem);
    const bool a_pose_cell =
        component != PropertiesPanel::morph_component() && !PropertiesPanel::is_a_camera_component(component);
    if (a_pose_cell) {
        operators::Params params;
        operators::put_param(params, "properties_field", "component", component);
        operators::put_param(params, "properties_field", "phase", edit_phase_name(EditPhase::Step));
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
            *problem = TextBuilder()
                           .literal("the cell '")
                           .literal(component)
                           .literal("' holds no number a step could move")
                           .take();
        return false;
    }
    return land_a_field(component, landed, EditPhase::Step, problem);
}

std::vector<RowMenuItem> MainWindow::menu_of_row(const values::RowIdentity &row) const {
    std::vector<RowMenuItem> items;
    if (row.kind == values::RowKind::Model) {
        if (row.index < 0 || static_cast<std::size_t>(row.index) >= host_.session().edit().models())
            return items;
        items.push_back(RowMenuItem{kDeleteModelName, mmdm::gui::tr("structure.menu.delete_model").toStdString(), true,
                                    false, false});
        return items;
    }
    if (row.kind != values::RowKind::Camera)
        return items;
    items.push_back(RowMenuItem{kAttachRowName, an_action_label(kAttachRowName).toStdString(), true, true,
                                host_.session().view().attached()});
    return items;
}

std::string MainWindow::run_row_menu_item(const std::string &name, const values::RowIdentity &row) {
    //   The camera row's attach item is this window's own call: it hands setAttached the state the view is not in.
    if (name == kAttachRowName) {
        setAttached(!host_.session().view().attached());
        return last_answer_command();
    }
    if (name == kDeleteModelName) {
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
                            "mmdm_properties_body", "mmdm_console_input", "mmdm_curve_plot"}) {
        if (widget_named(one) != nullptr)
            names.push_back(one);
    }
    return names;
}

bool MainWindow::set_focus_to(const std::string &name, std::string *problem) {
    const auto refuse = [this, &name, problem] {
        TextBuilder known;
        for (const std::string &one : focusable_names()) {
            if (known.value().size() != 0)
                known.literal(", ");
            known.literal(one);
        }
        if (problem != nullptr)
            *problem = TextBuilder()
                           .literal("'")
                           .literal(name)
                           .literal("' is not an item of this window the keyboard can go to (the ones it can right"
                                    " now: ")
                           .literal(known.value().size() == 0 ? std::string("none") : std::string(known.value()))
                           .literal(")")
                           .take();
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
    drop_the_curve_draft_if_its_key_left();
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

void MainWindow::pointer_arrived(const PointerEvent &event) {
    Viewport *widget = viewport();
    if (widget == nullptr || !event.phase)
        return;
    if (event.phase == ViewPointerPhase::Wheel) {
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
    const bool gizmo = event.button == ViewPointerButton::Left || event.button == ViewPointerButton::Right ||
                       (gesture.modal_dragging && event.phase == ViewPointerPhase::Move);
    //   A move or a release is the gizmo's only while a drag of it runs, and every other event that no door acts on
    //   is the item's own reading and goes no further.
    if ((!gizmo && event.button != ViewPointerButton::Middle) ||
        (gizmo && (event.phase == ViewPointerPhase::Move || event.phase == ViewPointerPhase::Release) &&
         !gesture.dragging)) {
        widget->note_pointer(event);
        return;
    }
    operators::Params params;
    operators::put_param(params, "viewport_pointer", "phase", view_pointer_phase_name(*event.phase));
    operators::put_param(params, "viewport_pointer", "x", event.x);
    operators::put_param(params, "viewport_pointer", "y", event.y);
    if (event.button)
        operators::put_param(params, "viewport_pointer", "button", view_pointer_button_name(*event.button));
    //   A move says the button stays down whether or not one is named: the drag a g or r key runs is driven by
    //   moves that carry no button at all.
    if (event.phase == ViewPointerPhase::Move)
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
    if (operators::OperatorDoor::instance().a_scope_is_open()) {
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
    if (CurveSection *section = curve())
        section->show_cursor(playhead);
    published_.playhead = playhead;
    //   The last key stops the playback inside this beat, so the switch is the one cell besides the playhead the beat
    //   moves. The button that draws it and the menu row that ticks it both read a publish, and this is the publish that
    //   says the playback stopped: without it the button keeps saying Pause until the person does something else.
    if (published_.playing != host_.session().view().playing())
        publish_projection();
}

bool MainWindow::reads_call(const std::string &name, const operators::Writes &, operators::CallStatus, int) const {
    return name == kTheExportCallName;
}

void MainWindow::note_call(const operators::OperatorCallEvent &call) {
    if (call.status != operators::CallStatus::Ran || !call.answer.ok)
        return;
    if (reading_export_progress_)
        return;
    read_export_progress();
}

//   The one read of the export's progress. It goes through the door the same way a script's call does, so the answer is
//   the same shape; the guard is what keeps a read made from a listener from being heard as a second start and starting
//   the timer again.
void MainWindow::read_export_progress() {
    if (reading_export_progress_)
        return;
    reading_export_progress_ = true;
    io::TextSink sink;
    operators::OperatorResult answer;
    const operators::CallStatus status = host_.call(kTheExportProgressCallName, operators::Params(), answer, &sink);
    const std::string reading = sink.take();
    reading_export_progress_ = false;
    if (status != operators::CallStatus::Ran || !answer.ok)
        return;
    json::Value fields;
    std::string parse_problem;
    if (!json::parse(reading, &fields, &parse_problem) || !fields.is_object())
        return;
    const auto field = [&fields](const char *name) -> const json::Value * { return fields.find(name); };
    const auto truth_of = [&field](const char *name) {
        const json::Value *one = field(name);
        return one != nullptr && one->is_bool() && one->boolean;
    };
    const auto integer_of = [&field](const char *name) -> long long {
        const json::Value *one = field(name);
        return one != nullptr && one->is_number() ? one->integer : 0;
    };
    const auto text_of = [&field](const char *name) -> std::string {
        const json::Value *one = field(name);
        return one != nullptr && one->is_string() ? one->text : std::string();
    };
    const bool running = truth_of("running");
    //   The first read is the one that decides whether this export is shown at all: a call the door refused never
    //   started a bake, and an export that had already ended before this read leaves no popup behind.
    if (!export_visible_ && !running)
        return;
    export_visible_ = true;
    export_running_ = running;
    export_frames_ = integer_of("frames");
    export_total_ = integer_of("frame_total");
    export_landed_ = integer_of("products_landed");
    export_wanted_ = integer_of("products_wanted");
    export_bytes_ = 0;
    if (const json::Value *products = field("products"); products != nullptr && products->is_array()) {
        for (const json::Value &one : products->array) {
            if (const json::Value *bytes = one.find("bytes"); bytes != nullptr && bytes->is_number())
                export_bytes_ += bytes->integer;
        }
    }
    export_problem_ = text_of("problem");
    emit export_popup_changed();
    if (running)
        export_poll_->start();
    else
        export_poll_->stop();
}

void MainWindow::note_scope_closed(const operators::OperatorScopeReport &) {
    ++scopes_;
    //   The clock's own scope moves the world one beat and publishes nothing: the picture is the beat's business and the
    //   scene reads the playhead the beat wrote. A publish of its own would be a second look at the same frame. A scope
    //   that closes while this window is publishing is one of the two readings a publish asks the door for, and what it
    //   reads is already the projection being compared.
    if (publishing_ || in_beat_ || reading_export_progress_)
        return;
    publish_projection();
}

bool MainWindow::eventFilter(QObject *watched, QEvent *event) {
    return key_is_taken_before_focus(*this, watched, event);
}

//   The scene asks this for a press the item that holds the keyboard let go: the keymap says what the combination
//   does, and true says the table answered it.
bool MainWindow::key_pressed(int key, int modifiers) { return key_is_taken_after_focus(*this, key, modifiers); }

void MainWindow::close_panel(const QString &name) {
    session::AppPanel cell = session::AppPanel::Console;
    dock_named(name.toStdString(), &cell);
    panel_was_closed(cell);
}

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
