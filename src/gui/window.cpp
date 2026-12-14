#include "gui/window.h"

#include "gui/curve_section.h"
#include "gui/keymap.h"
#include "gui/language.h"
#include "gui/panel_fields.h"

#include "core/editor_camera.h"
#include "core/log_line.h"
#include "core/text_builder.h"

#include "gpu_render/gpu_frame.h"
#include "operators/values.h"
#include "operators/param.h"
#include "operators/table.h"

#include <QtCore/QCoreApplication>
#include <QtCore/QTimer>
#include <QtCore/QUrl>
#include <QtGui/QGuiApplication>
#include <QtQml/QQmlApplicationEngine>
#include <QtQml/QQmlContext>
#include <QtQml/qqml.h>
#include <QtQuick/QQuickWindow>
#include <QtQuickControls2/QQuickStyle>
#include <QtWidgets/QApplication>

#include <cstdio>
#include <string>

namespace mmdm {
namespace gui {
namespace {

MainWindow *g_window = nullptr;

//   The call this window's pointer entry makes, and the name it asks the table for before it makes it: one phase
//   of a pointer.
const char *const kThePointerCallName = "_pointer_step";

//   The application property this window hangs itself on, for the module a script reaches the window through.
const char *const kTheBackendProperty = "mmdm_backend";

//   How often one read of the export's progress is taken while the bake runs.
constexpr int kTheExportPollMilliseconds = 100;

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
        operators::put_param(params, "set_frame", operators::kFrame, frame);
        operators::OperatorResult answer;
        call("set_frame", params, answer);
    });
    time_view_->set_problem_callback([this](const std::string &text) {
        say(mmdm::gui::tr("toast.problem.time_view").arg(QString::fromStdString(text)).toStdString(),
            ToastKind::Failure);
    });
    time_view_->set_play_pause_callback([this] { this->run_menu_row("mmdm_action_play_pause"); });
    time_view_->set_gesture_callback([this] { emit time_gesture(); });
    structure_->set_row_clicked([this](const values::RowIdentity &row, values::SelectMode mode) {
        operators::Params params;
        const std::string row_text = row.text();
        operators::put_param(params, "select_row", operators::kRow, row_text);
        operators::put_param(params, "select_row", operators::kMode, select_mode_name(mode));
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
    properties_->set_cancel_callback([this](const std::string &) {
        operators::Params params;
        operators::OperatorResult answer;
        call("discard_candidate_pose", params, answer);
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
    //   The backend outlives the interpreter; disconnect its Python slots while they can still release their callables.
    QObject::disconnect(this, &MainWindow::time_gesture, nullptr, nullptr);
    QObject::disconnect(this, &MainWindow::files_dropped, nullptr, nullptr);
    QObject::disconnect(this, &MainWindow::ik_switch_requested, nullptr, nullptr);
    QObject::disconnect(this, &MainWindow::ik_clear_requested, nullptr, nullptr);
    QObject::disconnect(this, &MainWindow::language_changed, nullptr, nullptr);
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
    load_actions();
    load_plugins();
    translate_scene();
    check_keymap_targets();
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

ViewportSite MainWindow::viewport_site() const {
    //   The item answers the pair, not the window: it is the one thing that knows which pixels a pointer's own
    //   coordinates are in, and a second answer in the window would be a second source of one fact.
    const Viewport *item = viewport();
    ViewportSite site;
    if (item == nullptr)
        return site;
    const QSize canvas = item->canvas();
    site.width = canvas.width();
    site.height = canvas.height();
    return site;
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

void MainWindow::pointer_arrived(const PointerEvent &event) {
    Viewport *widget = viewport();
    if (widget == nullptr || !event.phase)
        return;
    if (event.phase == ViewPointerPhase::Wheel) {
        widget->note_pointer(event);
        const QSize canvas = widget->canvas();
        operators::Params params;
        operators::put_param(params, "_move_view", operators::kGesture, "zoom");
        operators::put_param(params, "_move_view", operators::kSteps, static_cast<long long>(event.steps));
        operators::put_param(params, "_move_view", operators::kWidth, static_cast<long long>(canvas.width()));
        operators::put_param(params, "_move_view", operators::kHeight, static_cast<long long>(canvas.height()));
        operators::OperatorResult answer;
        call("_move_view", params, answer);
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
    const QSize canvas = widget->canvas();
    operators::Params params;
    operators::put_param(params, kThePointerCallName, operators::kPhase, view_pointer_phase_name(*event.phase));
    operators::put_param(params, kThePointerCallName, operators::kX, event.x);
    operators::put_param(params, kThePointerCallName, operators::kY, event.y);
    operators::put_param(params, kThePointerCallName, operators::kWidth, static_cast<long long>(canvas.width()));
    operators::put_param(params, kThePointerCallName, operators::kHeight, static_cast<long long>(canvas.height()));
    if (event.button)
        operators::put_param(params, kThePointerCallName, operators::kButton, view_pointer_button_name(*event.button));
    //   A move says the button stays down whether or not one is named: the drag a g or r key runs is driven by
    //   moves that carry no button at all.
    if (event.phase == ViewPointerPhase::Move)
        operators::put_param(params, kThePointerCallName, operators::kHeld, true);
    if (event.ctrl)
        operators::put_param(params, kThePointerCallName, operators::kCtrl, true);
    if (event.shift)
        operators::put_param(params, kThePointerCallName, operators::kShift, true);
    operators::OperatorResult answer;
    call(kThePointerCallName, params, answer);
}

bool MainWindow::eventFilter(QObject *watched, QEvent *event) {
    return key_is_taken_before_focus(*this, watched, event);
}

//   The scene asks this for a press the item that holds the keyboard let go: the keymap says what the combination
//   does, and true says the table answered it.
bool MainWindow::key_pressed(int key, int modifiers) { return key_is_taken_after_focus(*this, key, modifiers); }

void MainWindow::language_pressed() {
    const QString refusal = setLanguage(
        QString::fromUtf8(language_code(language() == Language::Chinese ? Language::English : Language::Chinese)));
    if (!refusal.isEmpty()) {
        say(refusal.toStdString(), ToastKind::Failure);
        return;
    }
    retranslate();
}

void MainWindow::progress_cancel_pressed() {
    operators::Params params;
    operators::OperatorResult answer;
    call("cancel_export", params, answer);
}

}
}
