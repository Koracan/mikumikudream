#include "gui/shell.h"

#include "gui/i18n.h"
#include "cpu_render/renderer.h"
#include "session/phase_ledger.h"
#include "gui/session_executor.h"
#include "gui/timeline_panel.h"
#include "gui/usage_text.h"
#include "gui/viewport.h"
#include "gui/viewport_rhi.h"
#include "io/json_writer.h"

#include <QtCore/QCoreApplication>
#include <QtCore/QElapsedTimer>
#include <QtCore/QEvent>
#include <QtCore/QEventLoop>
#include <QtCore/QHash>
#include <QtCore/QTimer>
#include <QtCore/QStringList>
#include <QtCore/QThread>
#include <QtGui/QAction>
#include <QtGui/QCloseEvent>
#include <QtGui/QGuiApplication>
#include <QtGui/QKeyEvent>
#include <QtGui/QPaintEvent>
#include <QtGui/QResizeEvent>
#include <QtWidgets/QAbstractButton>
#include <QtWidgets/QApplication>
#include <QtWidgets/QDockWidget>
#include <QtWidgets/QHeaderView>
#include <QtWidgets/QLabel>
#include <QtWidgets/QLayout>
#include <QtWidgets/QMenu>
#include <QtWidgets/QMenuBar>
#include <QtWidgets/QPlainTextEdit>
#include <QtWidgets/QProgressBar>
#include <QtWidgets/QStatusBar>
#include <QtWidgets/QToolButton>
#include <QtWidgets/QTreeWidget>
#include <QtWidgets/QTreeWidgetItem>
#include <QtWidgets/QVBoxLayout>
#include <QtWidgets/QWidget>

#include <charconv>
#include <cstdio>
#include <cstdlib>
#include <functional>
#include <stdexcept>
#include <string>
#include <utility>

namespace mmdm {
namespace gui {
namespace {

constexpr int kExportPumpMillis = 5;

constexpr int kOutlinerNameWidth = 150;
constexpr int kOutlinerKindWidth = 100;

QString export_stage_label(const mmdm::gui::AppExportProgress &event) {
    QString label;
    if (event.stage == "finalize") {
        label = i18n::tr("export.stage.finalize");
    } else {
        label = QString::fromUtf8(event.stage.c_str());
    }
    if (event.steps > 0) {
        label += i18n::tr("export.stage.round").arg(event.step).arg(event.steps);
    }
    return label;
}

QMenu *add_menu(QMenuBar *bar, const char *object_name, const QString &title) {
    QMenu *menu = bar->addMenu(title);
    menu->setObjectName(QString::fromUtf8(object_name));
    return menu;
}

QString menu_label(const std::string &object_name) {
    const std::string prefix = "mmdm_menu_";
    const std::string suffix = object_name.rfind(prefix, 0) == 0 ? object_name.substr(prefix.size()) : object_name;
    return i18n::tr("menu." + suffix);
}

bool pixel_moves_are_ignored() {
    const QString text = qEnvironmentVariable("MMDM_VIEWPORT_IGNORE_GEOMETRY");
    return text == QString::fromUtf8("1");
}

int pane_step_pixels() {
    bool ok = false;
    const int pixels = qEnvironmentVariable("MMDM_WINDOW_PANE_STEP").toInt(&ok);
    return ok && pixels > 0 ? pixels : 0;
}

std::string parameter_number_text(double value) {
    char buffer[64];
    const std::to_chars_result written = std::to_chars(buffer, buffer + sizeof(buffer), value);
    return std::string(buffer, written.ptr);
}

//   只写这一条手势要的那几个参数：多写一个会被算子按名拒绝。
mmdm::Params move_camera_params(EditorCameraGesture gesture, float dx, float dy, int steps) {
    mmdm::Params params;
    params["gesture"] = editor_camera_gesture_name(gesture);
    const EditorCameraGestureNumbers wanted = editor_camera_gesture_numbers(gesture);
    if (wanted.dx)
        params["dx"] = parameter_number_text(dx);
    if (wanted.dy)
        params["dy"] = parameter_number_text(dy);
    if (wanted.steps)
        params["steps"] = std::to_string(steps);
    return params;
}

QString language_status_text() {
    QString label = i18n::tr("status.language");
    if (label.contains(QLatin1String("%1")))
        label = label.arg(i18n::language_name(i18n::language()));
    const std::string notice = i18n::catalog_notice();
    if (notice.empty())
        return label;
    return QString::fromStdString(notice) + QLatin1Char(' ') + label;
}

bool layout_tree_contains(QLayout *layout, const QWidget *widget) {
    if (layout == nullptr)
        return false;
    for (int i = 0; i < layout->count(); ++i) {
        QLayoutItem *item = layout->itemAt(i);
        if (item == nullptr)
            continue;
        if (item->widget() == widget)
            return true;
        if (item->layout() != nullptr && layout_tree_contains(item->layout(), widget))
            return true;
    }
    return false;
}

bool window_zero_viewport() {
    const char *text = std::getenv("MMDM_WINDOW_ZERO_VIEWPORT");
    return text != nullptr && *text != '\0' && std::string(text) != "0";
}

bool managed_by_parent_layout(const QWidget *widget) {
    const QWidget *parent = widget->parentWidget();
    if (parent == nullptr || parent->layout() == nullptr)
        return true;
    return layout_tree_contains(parent->layout(), widget);
}

struct Check {
    bool ok = false;
    QString line;
};

QString failure(const QString &name, const QString &what, const QString &why) {
    return QString::fromUtf8("[FAIL]   %1 [%2]: %3").arg(name, what, why);
}

Check check_key_widget(const QMainWindow &window, const KeyWidget &key) {
    Check check;
    const QString name = QString::fromUtf8(key.name);
    const QString what = QString::fromUtf8(key.what);
    QObject *found = window.findChild<QObject *>(name);
    if (found == nullptr) {
        check.line = failure(name, what,
                             QString::fromUtf8("cannot find this widget by objectName"
                                               " (findChild returned null: it was deleted / it was renamed / "
                                               "it is not attached to the window tree?)"));
        return check;
    }
    if (key.kind == KeyKind::Node) {
        if (QMenuBar *bar = qobject_cast<QMenuBar *>(found)) {
            if (bar->actions().isEmpty()) {
                check.line = failure(name, what, QString::fromUtf8("the menu bar has not a single menu"));
                return check;
            }
            check.ok = true;
            check.line =
                QString::fromUtf8("[OK]   %1 [%2]: found=1 menus=%3").arg(name, what).arg(bar->actions().size());
            return check;
        }
        QMenu *menu = qobject_cast<QMenu *>(found);
        if (menu == nullptr) {
            check.line = failure(
                name, what,
                QString::fromUtf8("there is an object with the same name, but it is neither a QMenuBar nor a QMenu"));
            return check;
        }
        if (menu->actions().isEmpty()) {
            check.line = failure(
                name, what,
                QString::fromUtf8("the menu is empty (0 items) - the objectName is there but there is no content"));
            return check;
        }
        check.ok = true;
        check.line =
            QString::fromUtf8("[OK]   %1 [%2]: found=1 actions=%3").arg(name, what).arg(menu->actions().size());
        return check;
    }
    QWidget *widget = qobject_cast<QWidget *>(found);
    if (widget == nullptr) {
        check.line =
            failure(name, what, QString::fromUtf8("there is an object with the same name, but it is not a QWidget"));
        return check;
    }
    if (key.kind == KeyKind::HiddenPanel) {
        if (widget->isVisible()) {
            check.line = failure(
                name, what,
                QString::fromUtf8("a panel that is hidden by default is VISIBLE right now - the window lit it up"
                                  " as soon as it was built (is the initial value of that View menu item wrong?)"));
            return check;
        }
        check.ok = true;
        check.line = QString::fromUtf8("[OK]   %1 [%2]: found=1 hidden_by_default=1").arg(name, what);
        return check;
    }
    if (!widget->isVisible()) {
        check.line =
            failure(name, what,
                    QString::fromUtf8(
                        "the widget is in the tree but NOT visible (show() did not include it / was it hidden?)"));
        return check;
    }
    if (widget->width() <= 0 || widget->height() <= 0) {
        check.line = failure(name, what,
                             QString::fromUtf8("size %1x%2 (non-zero required: the layout did not place it?)")
                                 .arg(widget->width())
                                 .arg(widget->height()));
        return check;
    }
    if (!managed_by_parent_layout(widget)) {
        check.line = failure(
            name, what,
            QString::fromUtf8(
                "not in the layout of its parent widget (having a parent is not the same as being laid out:"
                " Qt gives such a child widget a default geometry, so it looks like it has a size and is visible,"
                " but in a real window it is not where it should be)"));
        return check;
    }
    check.ok = true;
    check.line = QString::fromUtf8("[OK]   %1 [%2]: visible=1 size=%3x%4")
                     .arg(name, what)
                     .arg(widget->width())
                     .arg(widget->height());
    return check;
}

}

const QVector<KeyWidget> &key_widgets() {
    static const QVector<KeyWidget> keys = {
        {"mmdm_menubar", KeyKind::Node, "menu bar"},
        {"mmdm_menu_file", KeyKind::Node, "File menu"},
        {"mmdm_menu_edit", KeyKind::Node, "Edit menu"},
        {"mmdm_menu_view", KeyKind::Node, "View menu"},
        {"mmdm_menu_help", KeyKind::Node, "Help menu (the ticket requires a help menu)"},
        {"mmdm_central", KeyKind::Widget, "central area"},
        {"mmdm_viewport", KeyKind::Widget, "viewport placeholder"},
        {"mmdm_timeline", KeyKind::Widget, "timeline (frame number / time / scrub / play)"},
        {"mmdm_dock_outliner", KeyKind::Widget, "panel: outliner (dock)"},
        {"mmdm_outliner_tree", KeyKind::Widget, "panel content: the outliner tree"},
        {"mmdm_dock_properties", KeyKind::Widget, "panel: properties (dock)"},
        {"mmdm_properties_body", KeyKind::Widget, "panel content: the properties body"},
        {"mmdm_statusbar", KeyKind::Widget, "status bar"},
        {"mmdm_dock_console", KeyKind::HiddenPanel, "panel: Python console (hidden by default)"},
        {"mmdm_console_output", KeyKind::HiddenPanel, "panel content: the console output"},
    };
    return keys;
}

MainWindow::MainWindow(QWidget *parent)
    : QMainWindow(parent), host_(mmdm::SessionHost::the_one(mmdm::gui::session_host_facts())),
      session_(host_.session()) {
    if (has_a_real_window() && rhi_can_arrive()) {
        session_.the_host_starts_the_session_in(kPreviewRealTime);
    }
    //   窗口这一台缺省 gpu；兑现不了的名字什么都不改，所以那一格留在会话自己的初值（cpu）上。
    session_.the_host_draws_with(cpu_render::kGpuRendererName);
    setObjectName(QString::fromUtf8("mmdm_main_window"));
    setWindowTitle(i18n::tr("window.title"));
    resize(1280, 800);
    pane_step_ = pane_step_pixels();
    if (pane_step_ > 0) {
        std::fprintf(stderr,
                     "[WARN] $MMDM_WINDOW_PANE_STEP=%d is injected: %d px after the first hand-over the"
                     " outliner splitter is pushed that much further - this is a TEST INJECTION, not a normal"
                     " path.\n",
                     pane_step_, pane_step_);
        std::fflush(stderr);
    }

    console_.reset(new ConsolePanel(this));
    console_binding_ =
        std::make_unique<WindowSessionAccess>(&session_, this, has_a_real_window(), std::string("console"));
    console_->set_target_provider([this]() -> mmdm::SessionAccess * { return console_binding_.get(); });
    addDockWidget(Qt::BottomDockWidgetArea, console_->dock());
    console_->dock()->hide();

    build_menus();

    QWidget *central = new QWidget(this);
    central->setObjectName(QString::fromUtf8("mmdm_central"));
    QVBoxLayout *central_layout = new QVBoxLayout(central);
    central_layout->setContentsMargins(0, 0, 0, 0);
    central_layout->setSpacing(0);

    Viewport *viewport = new Viewport(central);
    viewport->setObjectName(QString::fromUtf8("mmdm_viewport"));
    viewport->setMinimumSize(64, 64);
    central_layout->addWidget(viewport, 1);
    viewport_ = viewport;
    viewport->set_pixels_moved_callback([this]() { this->the_viewport_pixels_moved(); });

    TimelinePanel *timeline = new TimelinePanel(central);
    timeline->setObjectName(QString::fromUtf8("mmdm_timeline"));
    timeline->set_scrub_callback([this](int) { sync_viewport_to_session(); });
    viewport->set_view_navigation_callback(
        [this](const ViewNavigationEvent &event) { return this->navigate_view(event); });
    viewport->set_handle_provider([this]() {
        GizmoSession &gizmo = session_.gizmo();
        std::string why;
        return gizmo.handle_geometry(gizmo.grab_mode(), &why);
    });
    viewport->set_gizmo_mouse_delivery(QGuiApplication::platformName() == QString::fromUtf8("offscreen")
                                           ? Viewport::GizmoMouseDelivery::Direct
                                           : Viewport::GizmoMouseDelivery::QtEvent);
    //   视口和会话是同一份：点骨头、拖手柄、按 G / R 都走这条指针路（探针那两个入口也走同一个控件）。
    viewport->set_gizmo_session(&session_.gizmo());
    viewport->set_gizmo_outcome_callback(
        [this](const GizmoOpResult &result) { this->the_pointer_outcome_arrived(result); });
    central_layout->addWidget(timeline, 0);
    timeline_ = timeline;
    setCentralWidget(central);

    QDockWidget *outliner = new QDockWidget(i18n::tr("dock.outliner"), this);
    outliner->setObjectName(QString::fromUtf8("mmdm_dock_outliner"));
    QTreeWidget *tree = new QTreeWidget(outliner);
    tree->setObjectName(QString::fromUtf8("mmdm_outliner_tree"));
    tree->setHeaderLabels({i18n::tr("outliner.column.object"), i18n::tr("outliner.column.type")});
    tree->header()->setSectionResizeMode(QHeaderView::Fixed);
    tree->header()->resizeSection(0, kOutlinerNameWidth);
    tree->header()->resizeSection(1, kOutlinerKindWidth);
    tree->setMinimumWidth(kOutlinerNameWidth + kOutlinerKindWidth);
    tree->setSizePolicy(QSizePolicy::Ignored, QSizePolicy::Ignored);
    outliner->setWidget(tree);
    addDockWidget(Qt::LeftDockWidgetArea, outliner);
    dock_outliner_ = outliner;
    outliner_tree_ = tree;
    outliner_.reset(new OutlinerPanel(tree));
    outliner_->set_row_callback([this](int bone) {
        sync_viewport_size();
        if (bone < 0) {
            run_the_session_operator("select_model", mmdm::Params(), std::string("mmdm_outliner_tree"));
            return;
        }
        mmdm::Params params;
        params["index"] = std::to_string(bone);
        run_the_session_operator("select_bone", params, std::string("mmdm_outliner_tree"));
    });

    QDockWidget *properties = new QDockWidget(i18n::tr("dock.properties"), this);
    properties->setObjectName(QString::fromUtf8("mmdm_dock_properties"));
    QWidget *body = new QWidget(properties);
    body->setObjectName(QString::fromUtf8("mmdm_properties_body"));
    properties->setWidget(body);
    addDockWidget(Qt::RightDockWidgetArea, properties);
    dock_properties_ = properties;
    properties_.reset(new PropertiesPanel(body));
    properties_->set_edit_callback([this](const std::string &component, double value) {
        sync_viewport_size();
        mmdm::Params params;
        params["component"] = component;
        params["value"] = parameter_number_text(value);
        run_the_session_operator("edit_pose", params, std::string("mmdm_properties_body"));
    });

    QStatusBar *status = statusBar();
    status->setObjectName(QString::fromUtf8("mmdm_statusbar"));
    status_ = status;

    QLabel *port_cell = new QLabel(status);
    port_cell->setObjectName(QString::fromUtf8("mmdm_statusbar_port"));
    port_cell->setText(QString());
    status->addPermanentWidget(port_cell);
    status_port_ = port_cell;

    QToolButton *language = new QToolButton(status);
    language->setObjectName(QString::fromUtf8("mmdm_statusbar_language"));
    language->setFocusPolicy(Qt::NoFocus);
    language->setAutoRaise(true);
    language->setFixedHeight(QFontMetrics(status->font()).height());
    status->addPermanentWidget(language);
    status_language_ = language;
    //   点一下与脚本 / 端口做的是同一件事；重画由 i18n 的 set_language 那一个钩子做。
    QObject::connect(language, &QToolButton::clicked, this, [this] {
        const i18n::Language next =
            i18n::language() == i18n::Language::Chinese ? i18n::Language::English : i18n::Language::Chinese;
        mmdm::Params params;
        params["language"] = i18n::language_code(next);
        this->run_the_session_operator("set_language", params);
    });

    QDockWidget *help_dock = new QDockWidget(i18n::tr("dock.help"), this);
    help_dock->setObjectName(QString::fromUtf8("mmdm_dock_help"));
    QPlainTextEdit *help_text = new QPlainTextEdit(help_dock);
    help_text->setObjectName(QString::fromUtf8("mmdm_help_text"));
    help_text->setReadOnly(true);
    help_dock->setWidget(help_text);
    addDockWidget(Qt::BottomDockWidgetArea, help_dock);
    dock_help_ = help_dock;
    help_text_ = help_text;
    help_dock->hide();

    {
        QProgressBar *progress = new QProgressBar(status);
        progress->setObjectName(QString::fromUtf8("mmdm_progress"));
        progress->setRange(0, 1);
        progress->setValue(0);
        progress->setTextVisible(true);
        progress->setFormat(i18n::tr("export.progress.format").arg(i18n::tr("export.progress.cancel")));
        progress->setToolTip(i18n::tr("export.progress.tooltip"));
        progress->setMinimumWidth(240);
        progress->setVisible(false);
        status->addPermanentWidget(progress);
        progress_ = progress;
    }
    {
        QToolButton *cancel = new QToolButton(status);
        cancel->setObjectName(QString::fromUtf8("mmdm_progress_cancel"));
        cancel->setText(i18n::tr("export.cancel"));
        cancel->setToolTip(i18n::tr("export.cancel_tooltip"));
        cancel->setAutoRaise(true);
        cancel->setFocusPolicy(Qt::NoFocus);
        cancel->setFixedHeight(QFontMetrics(status->font()).height());
        cancel->setVisible(false);
        QObject::connect(cancel, &QToolButton::clicked, this, [this]() { session_.request_export_cancel(); });
        status->addPermanentWidget(cancel);
        progress_cancel_ = cancel;
    }
    {
        const char *env = std::getenv("MMDM_EXPORT_CANCEL_AFTER");
        cancel_after_events_ = env == nullptr ? 0 : std::atoi(env);
        if (cancel_after_events_ > 0) {
            std::fprintf(
                stderr,
                "[WARN] $MMDM_EXPORT_CANCEL_AFTER=%d is injected: the cancel control next to the progress"
                " cell is pressed once, after that many progress events (a TEST INJECTION, not a normal path).\n",
                cancel_after_events_);
            std::fflush(stderr);
        }
    }
    {
        const char *env = std::getenv("MMDM_WINDOW_HIDDEN_MS");
        if (env != nullptr && *env != '\0') {
            char *end = nullptr;
            const long parsed = std::strtol(env, &end, 10);
            if (end != nullptr && *end == '\0' && parsed > 0) {
                hidden_for_ms_ = static_cast<int>(parsed > 600000 ? 600000 : parsed);
                std::fprintf(stderr,
                             "[WARN] $MMDM_WINDOW_HIDDEN_MS=%d is injected: this window is hidden as soon as it is"
                             " built and is shown again after that many milliseconds, so that 'the resident loop stops"
                             " while the window is not visible' and 'it carries on once the window is visible again'"
                             " can both be read on ONE window. This is a TEST INJECTION (the counter-proof of the"
                             " visibility rule), not a normal path.\n",
                             hidden_for_ms_);
                std::fflush(stderr);
            }
        }
    }
    {
        const char *env = std::getenv("MMDM_EXPORT_PROGRESS");
        export_progress_mode_ = (env == nullptr || *env == '\0') ? std::string("on") : std::string(env);
        if (export_progress_mode_ != "off") {
            session_.set_export_progress_callback(
                [this](const AppExportProgress &event) { this->on_export_progress(event); });
            export_feedback_.wired = true;
        }
        export_feedback_.mode = export_progress_mode_;
    }
    session_.set_event_loop_pump([]() {
        // processEvents(AllEvents, 5ms) 不保证等满（无事件时提前返回）。

        QEventLoop loop;
        QTimer::singleShot(kExportPumpMillis, &loop, &QEventLoop::quit);
        loop.exec();
    });

    AppOutcome opened_with_no_session;
    apply_outcome(opened_with_no_session);
    language_hook_ = i18n::on_language_changed([this] { this->retranslate_ui(); });
    retranslate_ui();
}

MainWindow::~MainWindow() {
    if (console_ != nullptr && console_->dock() != nullptr) {
        QObject::disconnect(console_->dock(), nullptr, this, nullptr);
    }
    i18n::forget_language_hook(language_hook_);
}

void MainWindow::retranslate_ui() {
    setWindowTitle(i18n::tr("window.title"));
    if (QMenuBar *bar = menuBar(); bar != nullptr) {
        for (QAction *menu_action : bar->actions()) {
            if (QMenu *menu = menu_action->menu(); menu != nullptr) {
                menu->setTitle(menu_label(menu->objectName().toStdString()));
            }
        }
    }
    for (const AppAction &spec : app_actions()) {
        if (QAction *action = findChild<QAction *>(QString::fromUtf8(spec.name))) {
            action->setText(i18n::action_label(spec.name));
            action->setStatusTip(i18n::action_tip(spec.name));
        }
    }
    if (dock_outliner_ != nullptr)
        dock_outliner_->setWindowTitle(i18n::tr("dock.outliner"));
    if (dock_properties_ != nullptr)
        dock_properties_->setWindowTitle(i18n::tr("dock.properties"));
    if (dock_help_ != nullptr)
        dock_help_->setWindowTitle(i18n::tr("dock.help"));
    if (console_ != nullptr)
        console_->retranslate();
    if (action_console_ != nullptr) {
        action_console_->setText(i18n::tr("view.console"));
        action_console_->setStatusTip(i18n::tr("view.console_tip"));
    }
    if (outliner_tree_ != nullptr) {
        outliner_tree_->setHeaderLabels({i18n::tr("outliner.column.object"), i18n::tr("outliner.column.type")});
    }
    if (status_language_ != nullptr)
        status_language_->setText(language_status_text());
    if (timeline_ != nullptr) {
        timeline_->set_range(timeline_->start_frame(), timeline_->end_frame());
        if (auto *play = timeline_->findChild<QToolButton *>(QString::fromUtf8("mmdm_timeline_play"))) {
            play->setToolTip(i18n::tr("timeline.play_tooltip"));
        }
    }
    if (progress_ != nullptr)
        progress_->setToolTip(i18n::tr("export.progress.tooltip"));
    if (progress_cancel_ != nullptr) {
        progress_cancel_->setText(i18n::tr("export.cancel"));
        progress_cancel_->setToolTip(i18n::tr("export.cancel_tooltip"));
    }
    refresh_panels();
}

void MainWindow::build_menus() {
    QMenuBar *bar = menuBar();
    bar->setObjectName(QString::fromUtf8("mmdm_menubar"));
    QHash<QString, QMenu *> menus;
    menus.insert(QString::fromUtf8("mmdm_menu_file"), add_menu(bar, "mmdm_menu_file", menu_label("mmdm_menu_file")));
    menus.insert(QString::fromUtf8("mmdm_menu_edit"), add_menu(bar, "mmdm_menu_edit", menu_label("mmdm_menu_edit")));
    menus.insert(QString::fromUtf8("mmdm_menu_view"), add_menu(bar, "mmdm_menu_view", menu_label("mmdm_menu_view")));
    menus.insert(QString::fromUtf8("mmdm_menu_help"), add_menu(bar, "mmdm_menu_help", menu_label("mmdm_menu_help")));

    for (const AppAction &spec : app_actions()) {
        QMenu *menu = menus.value(QString::fromUtf8(spec.menu), nullptr);
        if (menu == nullptr) {
            continue;
        }
        if (spec.separator_before)
            menu->addSeparator();
        QAction *action = menu->addAction(i18n::action_label(spec.name));
        action->setObjectName(QString::fromUtf8(spec.name));
        action->setStatusTip(i18n::action_tip(spec.name));
        if (the_row_is_checkable(spec))
            action->setCheckable(true);
        const QString name = action->objectName();
        QObject::connect(action, &QAction::triggered, this, [this, name]() { this->run_named_action(name); });
    }

    if (QMenu *view = menus.value(QString::fromUtf8("mmdm_menu_view"), nullptr); view != nullptr) {
        QAction *toggle = view->addAction(i18n::tr("view.console"));
        toggle->setObjectName(QString::fromUtf8("mmdm_action_view_console"));
        toggle->setStatusTip(i18n::tr("view.console_tip"));
        toggle->setCheckable(true);
        //   会话记着这一格，窗口在 apply_view_flags 里照着它显隐；勾选态照旧从活控件读回来。
        QObject::connect(toggle, &QAction::triggered, this, [this](bool) {
            mmdm::Params params;
            params["panel"] = app_panel_name(AppPanel::Console);
            this->run_the_session_operator("toggle_panel", params);
        });
        if (console_ != nullptr && console_->dock() != nullptr) {
            QObject::connect(console_->dock(), &QDockWidget::visibilityChanged, this,
                             [this](bool) { this->sync_menu_states(); });
        }
        action_console_ = toggle;
    }
    sync_menu_states();
}

void MainWindow::sync_menu_states() {
    for (const AppAction &spec : app_actions()) {
        QAction *action = findChild<QAction *>(QString::fromUtf8(spec.name));
        if (action == nullptr)
            continue;
        if (the_row_is_checkable(spec))
            action->setChecked(the_row_is_checked(session_, spec));
        action->setEnabled(the_landing_is_there(spec));
    }
    if (action_console_ != nullptr) {
        action_console_->setChecked(console_ != nullptr && console_->visible());
    }
}

void MainWindow::run_named_action(const QString &name) {
    sync_viewport_size();
    const AppAction *spec = find_app_action(name.toStdString());
    if (spec == nullptr) {
        AppOutcome missing;
        missing.action = name.toStdString();
        missing.command = name.toStdString();
        missing.status = "refused";
        missing.message = "the menu action " + name.toStdString() + " is not in the action list (app_actions())";
        missing.log_line = "[FAIL] " + missing.command + ": " + missing.message;
        last_outcome_ = missing;
        apply_outcome(last_outcome_);
        return;
    }
    last_outcome_ = mmdm::gui::run_menu_action(session_, *console_binding_, *spec);
    apply_outcome(last_outcome_);
    if (last_outcome_.window_closes)
        qApp->quit();
}

const AppOutcome &MainWindow::run_the_session_operator(const char *name, const mmdm::Params &params,
                                                       const std::string &action) {
    last_outcome_ = mmdm::gui::run_the_operator_call(session_, *console_binding_, name, params,
                                                     action.empty() ? std::string(name) : action);
    apply_outcome(last_outcome_);
    return last_outcome_;
}

const AppOutcome &MainWindow::run_the_path_operator(const char *name, const std::string &path) {
    mmdm::Params params;
    params["path"] = path;
    return run_the_session_operator(name, params);
}

namespace {

QEvent::Type pointer_type_of(ViewPointerPhase phase) {
    switch (phase) {
    case ViewPointerPhase::Press:
        return QEvent::MouseButtonPress;
    case ViewPointerPhase::Drag:
        return QEvent::MouseMove;
    case ViewPointerPhase::Release:
        return QEvent::MouseButtonRelease;
    case ViewPointerPhase::Wheel:
        break;
    }
    return QEvent::MouseMove;
}

int qt_key_of(const std::string &name) {
    if (name == "g")
        return Qt::Key_G;
    if (name == "r")
        return Qt::Key_R;
    if (name == "x")
        return Qt::Key_X;
    if (name == "y")
        return Qt::Key_Y;
    if (name == "z")
        return Qt::Key_Z;
    if (name == "escape")
        return Qt::Key_Escape;
    if (name == "return")
        return Qt::Key_Return;
    return Qt::Key_Space;
}

} // namespace

const AppOutcome &MainWindow::run_window_op(const WindowOp &op) {
    sync_viewport_size();
    if (op.kind == WindowOpKind::Trigger) {
        if (QAction *action = findChild<QAction *>(QString::fromUtf8(op.name.c_str()))) {
            action->trigger();
        }
        return last_outcome_;
    }
    AppOutcome outcome;
    switch (op.kind) {
    case WindowOpKind::OpenModel:
        return run_the_path_operator("open_model", op.path);
    case WindowOpKind::OpenMotion:
        return run_the_path_operator("open_motion", op.path);
    case WindowOpKind::OpenProject:
        return run_the_path_operator("open_project", op.path);
    case WindowOpKind::SaveProject:
        return run_the_path_operator("save_project", op.path);
    case WindowOpKind::ExportBakedVmd:
        return run_the_path_operator("export_baked_vmd", op.path);
    case WindowOpKind::DumpBones: {
        mmdm::Params params;
        params["output"] = op.path;
        return run_the_session_operator("dump_bones", params);
    }
    case WindowOpKind::SetFrame: {
        mmdm::Params params;
        params["frame"] = std::to_string(op.frame);
        return run_the_session_operator("set_frame", params);
    }
    case WindowOpKind::Undo:
        return run_the_session_operator("undo", mmdm::Params());
    case WindowOpKind::Redo:
        return run_the_session_operator("redo", mmdm::Params());
    case WindowOpKind::SelectBone: {
        mmdm::Params params;
        params["index"] = std::to_string(op.bone);
        return run_the_session_operator("select_bone", params);
    }
    case WindowOpKind::Assemble:
        outcome = session_.note_viewport_assembly();
        break;
    case WindowOpKind::Play: {
        if (timeline_ == nullptr) {
            outcome = session_.note_refusal(
                "playback_ticks", "mmdm_timeline",
                "play: this window has no timeline widget (mmdm_timeline is gone from the skeleton) -"
                " there is nothing to advance");
            break;
        }
        const int from = timeline_->frame();
        timeline_->play();
        for (int k = 0; k < op.count; k++)
            timeline_->tick();
        timeline_->pause();
        outcome = session_.note_playback(op.count, from, timeline_->frame(), session_.state().frame);
        break;
    }
    case WindowOpKind::ViewportLedger: {
        const ViewportLedger ledger = viewport_ledger();
        //   这一拍那几格（新建了几个缓冲、传了多少字节、凭什么跳过）跟着最后那一条记录走。
        UploadFacts facts;
        if (viewport_ != nullptr && !viewport_->uploads().empty())
            facts = viewport_->uploads().back().facts;
        outcome = session_.note_viewport_ledger(ledger.uploads, ledger.first_identity, ledger.last_identity,
                                                ledger.last_scene_frame, ledger.last_vertex_bytes,
                                                QGuiApplication::platformName().toStdString(), facts);
        break;
    }
    //   四条手势是一条算子，op 串那几个前缀只是把一段文本写成参数。
    case WindowOpKind::Orbit:
        return run_the_session_operator("move_camera", move_camera_params(EditorCameraGesture::Orbit, op.dx, op.dy, 0));
    case WindowOpKind::Pan:
        return run_the_session_operator("move_camera", move_camera_params(EditorCameraGesture::Pan, op.dx, op.dy, 0));
    case WindowOpKind::Zoom:
        return run_the_session_operator("move_camera",
                                        move_camera_params(EditorCameraGesture::Zoom, 0.0f, 0.0f, op.steps));
    case WindowOpKind::AlignCamera:
        return run_the_session_operator("move_camera", move_camera_params(EditorCameraGesture::Align, 0.0f, 0.0f, 0));
    case WindowOpKind::PixelOf:
        outcome = session_.note_bone_pixel(op.bone);
        break;
    case WindowOpKind::ViewMouse: {
        if (viewport_ == nullptr) {
            outcome = session_.note_refusal(
                "view_navigation", "mmdm_viewport",
                "view navigation: this window has no viewport widget (mmdm_viewport is gone from the skeleton)"
                "- there is nowhere to click");
            break;
        }
        const int before = viewport_->view_navigation_events().events;
        viewport_->deliver_view_mouse(op.view_mouse);
        if (viewport_->view_navigation_events().events == before) {
            std::string failure = viewport_->view_navigation_events().last_failure;
            if (failure.empty()) {
                failure = "the viewport widget did not hand over this mouse event (" +
                          std::string(view_pointer_phase_name(op.view_mouse.phase)) + ":" +
                          std::string(view_pointer_button_name(op.view_mouse.button)) +
                          "): is it not wired up (set_view_navigation_callback)? or is this move not part of a"
                          " drag (a drag starts with a press)";
            }
            outcome = session_.note_refusal("view_navigation", "mmdm_viewport", failure);
            break;
        }
        return last_outcome_;
    }
    case WindowOpKind::Pick: {
        mmdm::Params params;
        params["x"] = mmdm::json::number(op.px);
        params["y"] = mmdm::json::number(op.py);
        return run_the_session_operator("pick", params);
    }
    case WindowOpKind::KeyPose: {
        mmdm::Params params;
        params["bone"] = op.name;
        params["frame"] = std::to_string(op.frame);
        return run_the_session_operator("keypose", params);
    }
    case WindowOpKind::Mouse:
        outcome = session_.mouse_op(op.gizmo);
        break;
    case WindowOpKind::Pose: {
        if (properties_ != nullptr)
            properties_->commit_field(op.component, op.value);
        return last_outcome_;
    }
    case WindowOpKind::OutlineRow: {
        if (outliner_ != nullptr && outliner_->activate_row(op.row))
            return last_outcome_;
        const int rows = outliner_ != nullptr ? outliner_->rows_in_widget() : 0;
        last_outcome_ = session_.note_refusal(
            "outline", "mmdm_outliner_tree",
            "outline row " + std::to_string(op.row) + " does NOT exist (the live widget currently has " +
                std::to_string(rows) + " rows; row 0 is the model, row r is bone r-1, the session has " +
                std::to_string(session_.state().bones) +
                " bones) - clicking a row has to land on the row that really is there");
        apply_outcome(last_outcome_);
        return last_outcome_;
    }
    case WindowOpKind::CloseWindow: {
        this->close();
        last_outcome_.notes.push_back(std::string("[CLOSE] window close-event outcome_closes=") +
                                      (last_outcome_.window_closes ? "1" : "0") +
                                      " window_visible=" + (isVisible() ? "1" : "0"));
        return last_outcome_;
    }
    case WindowOpKind::GizmoMouse: {
        if (viewport_ == nullptr) {
            outcome = session_.note_refusal(
                "gizmo_mouse", "mmdm_viewport",
                "viewport gizmo mouse: this window has no viewport widget (mmdm_viewport is gone from the skeleton)"
                " - there is nothing to press");
            break;
        }
        const int before = viewport_->gizmo_events().events;
        viewport_->deliver_gizmo_mouse(pointer_type_of(op.view_mouse.phase), op.view_mouse.x, op.view_mouse.y,
                                       op.view_mouse.phase != ViewPointerPhase::Release);
        if (viewport_->gizmo_events().events == before) {
            outcome = session_.note_refusal(
                "gizmo_mouse", "mmdm_viewport",
                "viewport gizmo mouse (" + std::string(view_pointer_phase_name(op.view_mouse.phase)) + " at pixel (" +
                    std::to_string(op.view_mouse.x) + ", " + std::to_string(op.view_mouse.y) +
                    ")): the widget did NOT hand over this event (its own record stayed at " + std::to_string(before) +
                    " gizmo events) - the widget holds no gizmo session, so it can neither pick a bone nor drag a"
                    " handle; Viewport::set_gizmo_session is what attaches one");
            break;
        }
        return last_outcome_;
    }
    case WindowOpKind::Key: {
        if (viewport_ == nullptr) {
            outcome = session_.note_refusal(
                "gizmo_key", "mmdm_viewport",
                "viewport key: this window has no viewport widget (mmdm_viewport is gone from the skeleton)"
                " - there is nothing to type at");
            break;
        }
        const int before = viewport_->gizmo_events().events;
        QKeyEvent key_event(QEvent::KeyPress, qt_key_of(op.key_name), Qt::NoModifier);
        QCoreApplication::sendEvent(viewport_, &key_event);
        if (viewport_->gizmo_events().events == before) {
            outcome = session_.note_refusal(
                "gizmo_key", "mmdm_viewport",
                "viewport key '" + op.key_name + "': the widget did NOT handle this key (its own record stayed at " +
                    std::to_string(before) +
                    " gizmo events) - the viewport widget has no keyboard path at all, so no key can start a grab");
            break;
        }
        return last_outcome_;
    }
    case WindowOpKind::Display: {
        mmdm::Params params;
        for (const auto &switcher : op.switches)
            params[switcher.first] = switcher.second;
        return run_the_session_operator("render_display", params);
    }
    case WindowOpKind::Console: {
        if (console_ == nullptr) {
            outcome = session_.note_refusal("console", "mmdm_dock_console",
                                            "console: this window has no console panel (mmdm_dock_console "
                                            "is gone from the tree) - there is nowhere to run code");
            break;
        }
        const mmdm::ScriptReport report = console_->run(op.code);
        if (console_binding_ != nullptr)
            outcome = console_binding_->note(op.code, report);
        break;
    }
    case WindowOpKind::Trigger:
        break;
    }
    last_outcome_ = std::move(outcome);
    apply_outcome(last_outcome_);
    return last_outcome_;
}

bool MainWindow::navigate_view(const ViewNavigationEvent &event) {
    sync_viewport_size();
    last_outcome_ = session_.navigate_view(event, std::string("mmdm_viewport"));
    if (!last_outcome_.view_nav.handled)
        return false; // 不是导航：这次的判词由指针那条路给（它自己记账、自己重画）
    apply_outcome(last_outcome_);
    return true;
}

void MainWindow::closeEvent(QCloseEvent *event) {
    run_named_action(QString::fromUtf8("mmdm_action_quit"));
    if (last_outcome_.window_closes) {
        event->accept();
    } else {
        event->ignore();
    }
}

void MainWindow::sync_viewport_size() {
    if (viewport_ == nullptr)
        return;
    if (window_zero_viewport()) {
        static bool warned = false;
        if (!warned) {
            warned = true;
            std::fprintf(
                stderr,
                "[WARN] $MMDM_WINDOW_ZERO_VIEWPORT=1 is injected: what sync_viewport_size() hands over is "
                "0x0 (the real geometry of the viewport widget is deliberately dropped) - this is a TEST INJECTION, not a normal path;"
                " assembly / picking / --shot must all be a NAMED REFUSAL.\n");
            std::fflush(stderr);
        }
        session_.set_viewport_size(0, 0);
        pixels_width_ = 0;
        pixels_height_ = 0;
        return;
    }
    session_.set_viewport_size(viewport_->width(), viewport_->height());
    pixels_width_ = viewport_->width();
    pixels_height_ = viewport_->height();
}

void MainWindow::the_viewport_pixels_moved() {
    if (pixel_moves_are_ignored())
        return;
    if (viewport_ == nullptr || resyncing_pixels_)
        return;
    const int width = viewport_->width();
    const int height = viewport_->height();
    if (width <= 0 || height <= 0)
        return;
    if (width == pixels_width_ && height == pixels_height_)
        return;
    resyncing_pixels_ = true;
    show_the_session_now();
    resyncing_pixels_ = false;
}

void MainWindow::the_pointer_outcome_arrived(const GizmoOpResult &result) {
    const std::string command = "pointer_" + (result.kind.empty() ? std::string("event") : result.kind);
    last_outcome_ = session_.note_gizmo_outcome(result, command, "mmdm_viewport");
    if (result.kind == "move") {
        if (status_ != nullptr)
            status_->showMessage(QString::fromUtf8(("session:" + session_.state_text()).c_str()));
        return; // 拖拽过程里没有新键：重装配留到松开 / 确认那一下
    }
    apply_outcome(last_outcome_);
}

void MainWindow::sync_viewport_to_session() {
    sync_viewport_size();
    if (viewport_ == nullptr)
        return;
    AppSession::AppViewport assembly = session_.assemble_viewport();
    if (status_ != nullptr && session_.has_session()) {
        status_->showMessage(QString::fromUtf8(("session:" + session_.state_text()).c_str()));
    }
    hand_over_session_scene(assembly.ok ? std::move(assembly.scene) : ViewportScene{});
    refresh_panels();
}

void MainWindow::show_the_session_now() {
    sync_viewport_size();
    if (viewport_ == nullptr)
        return;
    AppSession::AppViewport assembly = session_.assemble_viewport();
    show_the_session_now(assembly.ok ? std::move(assembly.scene) : ViewportScene{});
}

void MainWindow::show_the_session_now(ViewportScene &&next) {
    if (timeline_ != nullptr) {
        if (TimelineSession *live = session_.timeline_session()) {
            const AppState state = session_.state();
            const int initial = state.frame >= 0 ? state.frame : state.start_frame;
            timeline_->attach_session(live, state.start_frame, state.end_frame, initial);
        } else {
            timeline_->detach_session();
        }
    }
    hand_over_session_scene(std::move(next));
    refresh_panels();
    sync_resident_beat();
}

void MainWindow::resident_world_beat() {
    if (!session_.resident_world_beat())
        return;
    sync_viewport_size();
    if (viewport_ == nullptr)
        return;
    AppSession::AppViewport assembly = session_.assemble_viewport();
    if (!assembly.ok)
        return;
    viewport_->arm_beat_present();
    PhaseTimer timer(Phase::ViewportBeatHandOver);
    hand_over_session_scene(std::move(assembly.scene));
}

bool MainWindow::resident_beat_wanted() const {
    if (!isVisible() || isMinimized())
        return false;
    return session_.resident_loop_wanted();
}

void MainWindow::sync_resident_beat() {
    if (timeline_ == nullptr)
        return;
    const bool wanted = resident_beat_wanted();
    if (wanted == resident_beat_installed_)
        return;
    resident_beat_installed_ = wanted;
    if (wanted) {
        timeline_->set_resident_beat([this]() { this->resident_world_beat(); });
    } else {
        timeline_->set_resident_beat(std::function<void()>());
    }
}

void MainWindow::showEvent(QShowEvent *event) {
    QMainWindow::showEvent(event);
    if (hidden_for_ms_ > 0 && !hidden_scheduled_) {
        hidden_scheduled_ = true;
        const int span = hidden_for_ms_;
        QTimer::singleShot(0, this, [this, span]() {
            hide();
            QTimer::singleShot(span, this, [this]() { show(); });
        });
    }
    sync_resident_beat();
}

void MainWindow::hideEvent(QHideEvent *event) {
    QMainWindow::hideEvent(event);
    sync_resident_beat();
}

void MainWindow::changeEvent(QEvent *event) {
    QMainWindow::changeEvent(event);
    if (event != nullptr && event->type() == QEvent::WindowStateChange)
        sync_resident_beat();
}

void MainWindow::hand_over_session_scene(ViewportScene &&next) {
    if (resyncing_pixels_) {
        ++geometry_handovers_;
    } else {
        ++scene_handovers_;
    }
    if (viewport_ != nullptr) {
        //   三个显示开关随每次交画面一起交下去：会话是唯一来源，控件不自己留一份。
        viewport_->set_display_options(session_.display_options());
        // set_scene 会标脏，下一次 render 按身份重建该重建的那几族缓冲（顶点流那一族看批次身份）。

        const bool same = !viewport_->scene_dirty() && viewport_->scene().frame == next.frame &&
                          viewport_->scene().instances.size() == next.instances.size() &&
                          viewport_->scene().identity == next.identity &&
                          viewport_->scene().camera_matrix_sha256 == next.camera_matrix_sha256;
        if (!same) {
            viewport_->set_scene(std::move(next));
            batch_width_ = pixels_width_;
            batch_height_ = pixels_height_;
        }
        if (pane_step_ > 0 && !pane_step_fired_ && !next.instances.empty() && dock_outliner_ != nullptr) {
            pane_step_fired_ = true;
            const int width = dock_outliner_->width() + pane_step_;
            QTimer::singleShot(0, this, [this, width]() { resizeDocks({dock_outliner_}, {width}, Qt::Horizontal); });
        }
    }
}

bool MainWindow::flush_viewport_uploads(int timeout_ms) {
    if (viewport_ == nullptr)
        return false;
    if (!viewport_->scene_dirty())
        return true;
    QElapsedTimer timer;
    timer.start();
    while (timer.elapsed() < timeout_ms) {
        QApplication::processEvents(QEventLoop::AllEvents, 50);
        if (!viewport_->scene_dirty())
            return true;
        viewport_->update();
        QThread::msleep(5);
    }
    return !viewport_->scene_dirty();
}

bool MainWindow::wait_for_viewport_frames(int timeout_ms) {
    if (viewport_ == nullptr)
        return false;
    QElapsedTimer timer;
    timer.start();
    while (timer.elapsed() < timeout_ms) {
        QApplication::processEvents(QEventLoop::AllEvents, 50);
        if (viewport_->report().attempted && viewport_->report().frames >= 1)
            return true;
        viewport_->update();
        QThread::msleep(5);
    }
    return viewport_->report().attempted && viewport_->report().frames >= 1;
}

MainWindow::ViewportLedger MainWindow::viewport_ledger() const {
    ViewportLedger ledger;
    if (viewport_ == nullptr)
        return ledger;
    const std::vector<Viewport::UploadRecord> &records = viewport_->uploads();
    ledger.uploads = records.size();
    if (records.empty())
        return ledger;
    ledger.first_identity = records.front().identity;
    ledger.last_identity = records.back().identity;
    ledger.last_scene_frame = records.back().frame;
    ledger.last_vertex_bytes = records.back().vertex_bytes;
    return ledger;
}

void MainWindow::resizeEvent(QResizeEvent *event) {
    QMainWindow::resizeEvent(event);
    sync_viewport_size();
}

void MainWindow::apply_outcome(AppOutcome &outcome) {
    if (status_ != nullptr) {
        if (outcome.ok) {
            std::string text = "session:" + session_.state_text();
            if (!outcome.product_summary.empty())
                text += "; " + outcome.product_summary;
            if (!outcome.help_payload.empty()) {
                text += "; Help -> " + (outcome.help_kind == "about" ? std::string("about") : std::string("usage")) +
                        ":" + one_line(outcome.help_payload);
            }
            status_->showMessage(QString::fromUtf8(text.c_str()));
        } else if (!outcome.command.empty()) {
            const std::string text = "failed: " + outcome.message;
            status_->showMessage(QString::fromUtf8(text.c_str()));
            std::fprintf(stderr, "[FAIL] %s\n", outcome.message.c_str());
            std::fflush(stderr);
        }
    }
    if (!outcome.upload_attempted)
        session_.name_the_appearance(&outcome);
    outcome.pose = session_.selected_pose();
    //   这一批从答案里拿：答案要留着它（读它的那几格在交画面之后才被读），所以交出去的是它的一份
    //   句柄拷贝 —— 顶点流与资产几何都是共享所有权，拷贝里没有那些字节。
    show_the_session_now(outcome.upload_ok ? ViewportScene(outcome.upload_scene) : ViewportScene{});
    apply_view_flags(outcome.views);
    sync_menu_states();
    if (progress_ != nullptr && !session_.export_in_progress())
        progress_->setVisible(false);
    if (progress_cancel_ != nullptr && !session_.export_in_progress())
        progress_cancel_->setVisible(false);
    show_help_payload(outcome);
    sync_resident_beat();
}

void MainWindow::show_help_payload(const AppOutcome &outcome) {
    if (outcome.help_payload.empty())
        return;
    if (help_text_ != nullptr) {
        help_text_->setPlainText(QString::fromUtf8(outcome.help_payload.c_str()));
    }
    const bool headless = QGuiApplication::platformName() == QString::fromUtf8("offscreen");
    const bool interactive = isVisible();
    const HelpDisplayDecision decision = help_display_decision(headless, interactive);
    ++help_display_.display_calls;
    help_display_.attempted = true;
    help_display_.kind = outcome.help_kind;
    help_display_.headless = headless;
    help_display_.interactive = interactive;
    help_display_.display = decision.name;
    help_display_.reason = decision.reason;
    if (decision.display == HelpDisplay::Show && dock_help_ != nullptr) {
        dock_help_->show();
        ++help_display_.shown;
    }
    help_display_.panel_found =
        help_text_ != nullptr && findChild<QPlainTextEdit *>(QString::fromUtf8("mmdm_help_text")) != nullptr;
    help_display_.panel_visible = dock_help_ != nullptr && dock_help_->isVisible();
}

MainWindow::HelpDisplayReport MainWindow::help_display_report() const {
    HelpDisplayReport report = help_display_;
    report.panel_found =
        help_text_ != nullptr && findChild<QPlainTextEdit *>(QString::fromUtf8("mmdm_help_text")) != nullptr;
    report.panel_visible = dock_help_ != nullptr && dock_help_->isVisible();
    return report;
}

QString MainWindow::help_panel_text() const {
    QPlainTextEdit *edit = findChild<QPlainTextEdit *>(QString::fromUtf8("mmdm_help_text"));
    return edit != nullptr ? edit->toPlainText() : QString();
}

void MainWindow::on_export_progress(const AppExportProgress &event) {
    ++export_feedback_.callbacks;
    if (export_progress_mode_ == "throw" && export_feedback_.callbacks == 5) {
        ++export_feedback_.thrown;
        throw std::runtime_error(
            "the progress callback deliberately threw ($MMDM_EXPORT_PROGRESS=throw): on the 5th progress event");
    }
    if (progress_ != nullptr) {
        if (event.frame_kind) {
            const long long stride = event.total > 100 ? event.total / 100 : 1;
            const bool draw = event.done <= 1 || event.done >= event.total ||
                              event.done - export_feedback_.last_frame_drawn >= stride;
            if (draw) {
                ++export_feedback_.widget_writes;
                export_feedback_.last_frame_drawn = event.done;
                progress_->setRange(0, event.total > 0 ? static_cast<int>(event.total) : 1);
                progress_->setValue(static_cast<int>(event.done));
                progress_->setFormat(i18n::tr("export.progress.format").arg(i18n::tr("export.progress.cancel")));
            }
            progress_->setVisible(true);
        } else {
            ++export_feedback_.widget_writes;
            progress_->setFormat(i18n::tr("export.progress.format_done")
                                     .arg(progress_->value())
                                     .arg(progress_->maximum())
                                     .arg(export_stage_label(event))
                                     .arg(i18n::tr("export.progress.cancel")));
            progress_->setVisible(true);
        }
    }
    if (progress_cancel_ != nullptr)
        progress_cancel_->setVisible(true);
    if (cancel_after_events_ > 0 && export_feedback_.callbacks == cancel_after_events_ && progress_cancel_ != nullptr) {
        progress_cancel_->click();
    }
    if (export_progress_observer_)
        export_progress_observer_(event);
}

void MainWindow::set_control_port_text(const QString &text) {
    if (status_port_ != nullptr)
        status_port_->setText(text);
}

QString MainWindow::control_port_text() const {
    const QLabel *cell = findChild<QLabel *>(QString::fromUtf8("mmdm_statusbar_port"));
    return cell != nullptr ? cell->text() : QString();
}

QString MainWindow::statusbar_message() const {
    const QStatusBar *bar = findChild<QStatusBar *>(QString::fromUtf8("mmdm_statusbar"));
    return bar != nullptr ? bar->currentMessage() : QString();
}

std::string MainWindow::live_widgets_json() const {
    std::string out = "{";
    out += json::quote("handovers") + ":" + json::integer(static_cast<long long>(scene_handovers_)) + "," +
           json::quote("geometry_handovers") + ":" + json::integer(static_cast<long long>(geometry_handovers_));
    out += "," + json::quote("viewport") + ":";
    if (viewport_ == nullptr) {
        out += "null";
    } else {
        const ViewportScene &scene = viewport_->scene();
        out += "{" + json::quote("frame") + ":" + json::integer(scene.frame) + "," + json::quote("identity") + ":" +
               json::quote(scene.identity) + "," + json::quote("instances") + ":" +
               json::integer(static_cast<long long>(scene.instances.size())) + "," +
               json::quote("camera_matrix_sha256") + ":" + json::quote(scene.camera_matrix_sha256) + "," +
               json::quote("pixel_width") + ":" + json::integer(static_cast<long long>(viewport_->width())) + "," +
               json::quote("pixel_height") + ":" + json::integer(static_cast<long long>(viewport_->height())) + "," +
               json::quote("batch_width") + ":" + json::integer(static_cast<long long>(batch_width_)) + "," +
               json::quote("batch_height") + ":" + json::integer(static_cast<long long>(batch_height_));
        out += "," + json::quote("batch_sha256") + ":" + json::quote(viewport_scene_digest(scene)) + "}";
    }
    out += "," + json::quote("timeline") + ":";
    if (timeline_ == nullptr) {
        out += "null";
    } else {
        const TimelinePanel::Report &report = timeline_->report();
        out += "{" + json::quote("has_session") + ":" + std::string(report.has_session ? "true" : "false") + "," +
               json::quote("frame") + ":" + json::integer(report.frame) + "," + json::quote("start_frame") + ":" +
               json::integer(report.start_frame) + "," + json::quote("end_frame") + ":" +
               json::integer(report.end_frame) + "," + json::quote("slider_value") + ":" +
               json::integer(report.slider_value) + "," + json::quote("interval_ms") + ":" +
               json::quote(nominal_beat_period_ms_text()) + "," + json::quote("beat_count") + ":" +
               json::integer(timeline_->beat_count()) + "," + json::quote("schedule_lag_ms") + ":" +
               json::integer(timeline_->schedule_lag_ms()) + "}";
    }
    out += "}";
    return out;
}

void MainWindow::set_export_progress_observer(std::function<void(const AppExportProgress &)> observer) {
    export_progress_observer_ = std::move(observer);
}

MainWindow::ExportProgressFeedback MainWindow::export_progress_feedback() const {
    ExportProgressFeedback report = export_feedback_;
    report.widget_found = progress_ != nullptr;
    if (progress_ != nullptr) {
        report.widget_value = progress_->value();
        report.widget_max = progress_->maximum();
        report.widget_text = progress_->text();
        report.widget_visible = progress_->isVisible();
    }
    return report;
}

void MainWindow::apply_view_flags(const AppViewFlags &flags) {
    if (viewport_ != nullptr)
        viewport_->setVisible(flags.viewport);
    if (timeline_ != nullptr)
        timeline_->setVisible(flags.timeline);
    if (dock_outliner_ != nullptr)
        dock_outliner_->setVisible(flags.panels);
    if (dock_properties_ != nullptr)
        dock_properties_->setVisible(flags.panels);
    if (console_ != nullptr)
        console_->set_visible(flags.console);
}

void MainWindow::refresh_panels() {
    if (properties_ != nullptr)
        properties_->refresh(session_);
    if (outliner_ != nullptr)
        outliner_->refresh(session_);
}

QString menu_titles(const QMainWindow &window) {
    const QMenuBar *bar = window.menuBar();
    if (bar == nullptr)
        return QString();
    QStringList titles;
    for (QAction *action : bar->actions()) {
        if (action->menu() == nullptr)
            continue;
        QString title = action->text();
        title.remove(QLatin1Char('&'));
        titles << title;
    }
    return titles.join(QLatin1Char(','));
}

QString i18n_report(const QMainWindow &window, const QString &tag) {
    const i18n::Catalog &catalog = i18n::catalog();
    const auto flat = [](QString text) {
        text.replace(QLatin1Char('\n'), QLatin1Char('|'));
        text.replace(QLatin1Char('\r'), QLatin1Char('|'));
        return QLatin1Char('"') + text + QLatin1Char('"');
    };
    const auto child_label = [&window, &flat](const char *name) {
        const QLabel *label = window.findChild<QLabel *>(QString::fromUtf8(name));
        return flat(label != nullptr ? label->text() : QString::fromUtf8("-"));
    };
    const auto child_button = [&window, &flat](const char *name) {
        const QAbstractButton *button = window.findChild<QAbstractButton *>(QString::fromUtf8(name));
        return flat(button != nullptr ? button->text() : QString::fromUtf8("-"));
    };
    const auto child_tip = [&window, &flat](const char *name) {
        const QWidget *widget = window.findChild<QWidget *>(QString::fromUtf8(name));
        return flat(widget != nullptr ? widget->toolTip() : QString::fromUtf8("-"));
    };
    const auto child_visible = [&window, &flat](const char *name) {
        const QWidget *widget = window.findChild<QWidget *>(QString::fromUtf8(name));
        return flat(widget != nullptr && widget->isVisible() ? QString::fromUtf8("1") : QString::fromUtf8("0"));
    };
    const auto dock_visible = [&window](const char *name) {
        const QDockWidget *dock = window.findChild<QDockWidget *>(QString::fromUtf8(name));
        return dock != nullptr && dock->isVisible() ? QString::fromUtf8("1") : QString::fromUtf8("0");
    };
    const auto dock_title = [&window](const char *name) {
        const QDockWidget *dock = window.findChild<QDockWidget *>(QString::fromUtf8(name));
        return dock != nullptr ? dock->windowTitle() : QString::fromUtf8("-");
    };
    QStringList action_labels;
    for (const AppAction &spec : app_actions()) {
        const QAction *action = window.findChild<QAction *>(QString::fromUtf8(spec.name));
        action_labels << (action != nullptr ? action->text() : QString::fromUtf8("-"));
    }
    const QString docks = flat(
        QStringList{dock_title("mmdm_dock_outliner"), dock_title("mmdm_dock_properties"), dock_title("mmdm_dock_help")}
            .join(QLatin1Char('|')));
    const QTreeWidget *tree = window.findChild<QTreeWidget *>(QString::fromUtf8("mmdm_outliner_tree"));
    const QString outliner_kind = flat(tree != nullptr && tree->topLevelItemCount() > 0 ? tree->topLevelItem(0)->text(1)
                                                                                        : QString::fromUtf8("-"));
    const QString panels =
        QStringList{
            QStringLiteral("properties_state=") + child_label("mmdm_properties_state"),
            QStringLiteral("properties_pose=") + child_label("mmdm_prop_pose_line"),
            QStringLiteral("timeline_frame=") + child_label("mmdm_timeline_frame"),
            QStringLiteral("timeline_time=") + child_label("mmdm_timeline_time"),
            QStringLiteral("timeline_data=") + child_label("mmdm_timeline_data"),
            QStringLiteral("timeline_play=") + child_button("mmdm_timeline_play"),
            QStringLiteral("timeline_play_tip=") + child_tip("mmdm_timeline_play"),
            QStringLiteral("outliner_kind=") + outliner_kind,
            QStringLiteral("progress_tip=") + child_tip("mmdm_progress"),
            QStringLiteral("progress_cancel=") + child_button("mmdm_progress_cancel"),
            QStringLiteral("progress_cancel_tip=") + child_tip("mmdm_progress_cancel"),
            QStringLiteral("progress_cancel_visible=") + child_visible("mmdm_progress_cancel"),
            QStringLiteral("console_dock=") + dock_title("mmdm_dock_console"),
            QStringLiteral("console_visible=") + dock_visible("mmdm_dock_console"),
        }
            .join(QLatin1Char(' '));
    const QString head =
        QString::fromUtf8(
            "[I18N] %1: language=%2 requested=%3 locale=%4 fallback=%5 catalog=%6 entries=%7 skipped=%8 notice=%9")
            .arg(tag, QString::fromUtf8(i18n::language_code(i18n::language())),
                 QString::fromStdString(i18n::language_request()), QString::fromStdString(i18n::system_locale()),
                 flat(QString::fromStdString(i18n::language_fallback())),
                 QString::fromUtf8(catalog.loaded ? "loaded" : "missing"),
                 QString::number(static_cast<qulonglong>(catalog.entries)),
                 QString::number(static_cast<qulonglong>(catalog.skipped)),
                 flat(QString::fromStdString(i18n::catalog_notice())));
    const QString titles =
        QString::fromUtf8("[I18N] %1 titles: window_title=%2 menu_titles=%3 docks=%4 "
                          "status_label=%5 action_labels=%6 panels=%7")
            .arg(tag, flat(window.windowTitle()), flat(menu_titles(window)), docks,
                 child_button("mmdm_statusbar_language"), flat(action_labels.join(QLatin1Char('|'))), panels);
    return QStringList{head, titles}.join(QLatin1Char('\n'));
}

QString i18n_tip_report(const QMainWindow &window, const QString &tag) {
    const auto quoted = [](QString text) {
        text.replace(QLatin1Char('\n'), QLatin1Char('|'));
        text.replace(QLatin1Char('\r'), QLatin1Char('|'));
        return QLatin1Char('"') + text + QLatin1Char('"');
    };
    QStringList lines;
    for (const AppAction &spec : app_actions()) {
        const QAction *action = window.findChild<QAction *>(QString::fromUtf8(spec.name));
        lines << QString::fromUtf8("[I18N] %1 tip %2=%3")
                     .arg(tag, QString::fromUtf8(spec.name),
                          quoted(action != nullptr ? action->statusTip() : QString::fromUtf8("-")));
    }
    return lines.join(QLatin1Char('\n'));
}

QString widget_dump(const QMainWindow &window) {
    QStringList lines;
    for (const KeyWidget &key : key_widgets()) {
        const Check check = check_key_widget(window, key);
        if (check.ok)
            lines << check.line;
    }
    return lines.join(QString::fromUtf8("\n"));
}

QString smoke_report(const QMainWindow &window) {
    QStringList failures;
    for (const KeyWidget &key : key_widgets()) {
        const Check check = check_key_widget(window, key);
        if (!check.ok)
            failures << check.line;
    }
    if (failures.isEmpty())
        return QString();
    return QString::fromUtf8(
               "[FAIL] gui smoke: %1/%2 key widgets did not pass (they are found by objectName only; the list is in"
               " key_widgets() in src/gui/shell.cpp):\n")
               .arg(failures.size())
               .arg(key_widgets().size()) +
           failures.join(QString::fromUtf8("\n"));
}

QString menu_state_report(const QMainWindow &window, const QString &tag) {
    QStringList lines;
    QStringList summary;
    const QString lead = tag.isEmpty() ? QString() : tag + QString::fromUtf8(" ");
    for (const AppAction &spec : app_actions()) {
        const char *landing = "operator";
        if (spec.landing == AppActionLanding::Script)
            landing = "script";
        if (spec.landing == AppActionLanding::Window)
            landing = "window";
        summary << QString::fromUtf8(landing);
        QStringList args;
        for (const AppActionArg &arg : spec.args)
            args << QString::fromUtf8(arg.name);
        const QAction *action = window.findChild<QAction *>(QString::fromUtf8(spec.name));
        const bool checkable = action != nullptr && action->isCheckable();
        lines << QString::fromUtf8(
                     "[MENU] window menu %1row %2 landing=%3 target=%4 args=%5 checkable=%6 checked=%7 enabled=%8")
                     .arg(lead, QString::fromUtf8(spec.name), QString::fromUtf8(landing),
                          QString::fromUtf8(spec.command),
                          args.isEmpty() ? QString::fromUtf8("-") : args.join(QString::fromUtf8(",")))
                     .arg(checkable ? 1 : 0)
                     .arg(action != nullptr && action->isChecked() ? 1 : 0)
                     .arg(action != nullptr && action->isEnabled() ? 1 : 0);
    }
    const int operators = summary.count(QString::fromUtf8("operator"));
    const int scripts = summary.count(QString::fromUtf8("script"));
    const int windows = summary.count(QString::fromUtf8("window"));
    lines.prepend(QString::fromUtf8("[MENU] window menu %1rows=%2 operator=%3 script=%4 window=%5")
                      .arg(lead)
                      .arg(summary.size())
                      .arg(operators)
                      .arg(scripts)
                      .arg(windows));
    return lines.join(QString::fromUtf8("\n"));
}

ActionReport action_report(const QMainWindow &window) {
    ActionReport report;
    QStringList lines;
    for (const AppAction &spec : app_actions()) {
        const QString name = QString::fromUtf8(spec.name);
        QStringList fields;
        fields << QString::fromUtf8("window action %1").arg(name);
        QAction *action = window.findChild<QAction *>(name);
        QMenu *menu = window.findChild<QMenu *>(QString::fromUtf8(spec.menu));
        if (action == nullptr) {
            fields << QString::fromUtf8("found=0");
            lines << QString::fromUtf8("[FAIL] ") + fields.join(QLatin1Char(' ')) +
                         QString::fromUtf8(
                             ": cannot find this menu item by objectName (it was deleted / it was renamed / "
                             "it is not attached to the window tree? the action list is app_actions())");
            ++report.missing;
            continue;
        }
        if (menu == nullptr || !menu->actions().contains(action)) {
            fields << QString::fromUtf8("found=1");
            fields << QString::fromUtf8("objectName=%1").arg(action->objectName());
            lines << QString::fromUtf8("[FAIL] ") + fields.join(QLatin1Char(' ')) +
                         QString::fromUtf8(": this menu item is not in the menu the list names (%1) - "
                                           "the place the user clicked is wrong")
                             .arg(QString::fromUtf8(spec.menu));
            ++report.missing;
            continue;
        }
        fields << QString::fromUtf8("found=1");
        fields << QString::fromUtf8("objectName=%1").arg(action->objectName());
        fields << QString::fromUtf8("menu=%1").arg(menu->objectName());
        fields << QString::fromUtf8("command=%1").arg(QString::fromUtf8(spec.command));
        fields << QString::fromUtf8("ticket=%1").arg(spec.ticket);
        fields << QString::fromUtf8("label=%1").arg(action->text());
        lines << QString::fromUtf8("[OK]   ") + fields.join(QLatin1Char(' '));
    }
    report.ok = report.missing == 0;
    report.lines = lines.join(QString::fromUtf8("\n")).toStdString();
    return report;
}

}
}
