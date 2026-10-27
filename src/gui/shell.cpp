#include "gui/shell.h"
#include "core/env.h"

#include "gui/i18n.h"
#include "gui/interface_layer_operators.h"
#include "gui/keymap.h"
#include "cpu_render/renderer.h"
#include "session/phase_ledger.h"
#include "gui/interface_layer_operators.h"
#include "gui/session_executor.h"
#include "gui/time_view.h"
#include "gui/usage_text.h"
#include "gui/viewport.h"
#include "gpu_render/gpu_frame.h"
#include "gpu_render/viewport_rhi.h"
#include "io/json_writer.h"
#include "session/bone_overlay.h"
#include "report/digest.h"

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
#include <QtWidgets/QAbstractSpinBox>
#include <QtWidgets/QApplication>
#include <QtWidgets/QDockWidget>
#include <QtWidgets/QLabel>
#include <QtWidgets/QLayout>
#include <QtWidgets/QLineEdit>
#include <QtWidgets/QMenu>
#include <QtWidgets/QMenuBar>
#include <QtWidgets/QPlainTextEdit>
#include <QtWidgets/QProgressBar>
#include <QtWidgets/QSplitter>
#include <QtWidgets/QStatusBar>
#include <QtWidgets/QTextEdit>
#include <QtWidgets/QToolButton>
#include <QtWidgets/QTreeWidget>
#include <QtWidgets/QTreeWidgetItem>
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

//  上下分隔的缺省是视口 72 / 时间视图 28：两个数同进同出，窗口改宽时按同一比例分。
constexpr int kViewportStretch = 72;
constexpr int kTimeViewStretch = 28;

bool pixel_moves_are_ignored() {
    const QString text = qEnvironmentVariable("MMDM_VIEWPORT_IGNORE_GEOMETRY");
    return text == QString::fromUtf8("1");
}

std::string parameter_number_text(double value) {
    char buffer[64];
    const std::to_chars_result written = std::to_chars(buffer, buffer + sizeof(buffer), value);
    return std::string(buffer, written.ptr);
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
    const char *text = mmdm::environment("MMDM_WINDOW_ZERO_VIEWPORT");
    return text != nullptr && *text != '\0' && std::string(text) != "0";
}

//  焦点在文本输入框时按键归输入框：打字、插入与它自己的撤销都在它那里，所以那个键不进键位表。
//  这是一条关于"焦点在哪"的规则，不是关于某个键的：输入框没接的键（例如它不理的 Ctrl+P）也不归窗口。
bool the_focus_is_a_text_input(const QWidget *focus) {
    return qobject_cast<const QLineEdit *>(focus) != nullptr ||
           qobject_cast<const QPlainTextEdit *>(focus) != nullptr ||
           qobject_cast<const QTextEdit *>(focus) != nullptr ||
           qobject_cast<const QAbstractSpinBox *>(focus) != nullptr;
}

//  菜单项此刻能不能按：撤销 / 重做读的是撤销栈自己的两格（游标与深度），其余读它的落点还在不在。
bool the_row_can_act(const AppState &state, const AppAction &row) {
    const std::string command = row.command;
    if (command == "undo")
        return state.undo_cursor > 0;
    if (command == "redo")
        return state.undo_cursor < state.undo_depth;
    return the_landing_is_there(row);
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
        {"mmdm_time_view", KeyKind::Widget, "time view (frame box / time / play / grid)"},
        {"mmdm_time_view_grid", KeyKind::Widget, "time view content: the frame columns and the diamonds"},
        {"mmdm_time_view_frame", KeyKind::Widget, "time view: the frame number box"},
        {"mmdm_time_view_play", KeyKind::Widget, "time view: the play / pause button"},
        {"mmdm_dock_structure", KeyKind::Widget, "panel: structure view (dock)"},
        {"mmdm_structure_tree", KeyKind::Widget, "panel content: the structure view tree"},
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
    resize(1280, 800);

    console_.reset(new ConsolePanel(this));
    console_binding_ =
        std::make_unique<WindowSessionAccess>(&session_, this, has_a_real_window(), std::string("console"));
    console_->set_target_provider([this]() -> mmdm::SessionAccess * { return console_binding_.get(); });
    addDockWidget(Qt::BottomDockWidgetArea, console_->dock());
    console_->dock()->hide();

    build_menus();

    QSplitter *central = new QSplitter(Qt::Vertical, this);
    central->setObjectName(QString::fromUtf8("mmdm_central"));
    central->setChildrenCollapsible(false);

    Viewport *viewport = new Viewport(central);
    viewport->setObjectName(QString::fromUtf8("mmdm_viewport"));
    viewport->setMinimumSize(64, 64);
    central->addWidget(viewport);
    viewport_ = viewport;
    viewport->set_pixels_moved_callback([this]() { this->the_viewport_pixels_moved(); });
    //  键位表里 g / r 那两行在这一层先落下（见 eventFilter）：焦点在谁手上都走同一条手势入口。
    QCoreApplication::instance()->installEventFilter(this);

    TimeView *time_view = new TimeView(central);
    time_view->setObjectName(QString::fromUtf8("mmdm_time_view"));
    time_view->set_scrub_callback([this](int) { sync_viewport_to_session(); });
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
    //   骨骼叠加层的事实由装配交出来、由这一格递给离屏那一帧的渲染器入口（窗口这一侧的视口读 scene_）。
    set_the_bone_overlay_facts_provider([] { return the_handed_bone_overlay_facts(); });
    //   视口和会话是同一份：点骨头、拖手柄、按 G / R 都走这条指针路（探针那两个入口也走同一个控件）。
    viewport->set_gizmo_session(&session_.gizmo());
    viewport->set_gizmo_outcome_callback(
        [this](const GizmoOpResult &result) { this->the_pointer_outcome_arrived(result); });
    //  回车确认那条动作：驻留节拍在不在跑是窗口这一侧的读数（播放中写在哪一帧不可预测），交键时说一次。
    viewport->set_confirm_callback([this]() {
        session_.note_the_beat_runs(time_view_ != nullptr && time_view_->playing());
        run_named_action(QString::fromUtf8("mmdm_action_keypose"));
    });
    central->addWidget(time_view);
    central->setStretchFactor(0, kViewportStretch);
    central->setStretchFactor(1, kTimeViewStretch);
    central->setSizes({kViewportStretch, kTimeViewStretch});
    central_splitter_ = central;
    time_view_ = time_view;
    //   一格菱形与一次删除走的是会话自己那两条算子：控件只交出去"点到了哪一格"，改会话的只有算子。
    time_view->set_cell_clicked([this](const std::string &identity, int frame) {
        sync_viewport_size();
        mmdm::Params params;
        params["row"] = identity;
        params["frame"] = std::to_string(frame);
        run_the_session_operator("select_key", params, std::string("mmdm_time_view"));
    });
    time_view->set_delete_pressed([this] {
        sync_viewport_size();
        run_the_session_operator("delete_key", mmdm::Params{}, std::string("mmdm_time_view"));
    });
    setCentralWidget(central);

    QDockWidget *structure = new QDockWidget(i18n::tr("dock.structure"), this);
    structure->setObjectName(QString::fromUtf8("mmdm_dock_structure"));
    StructureTree *structure_tree = new StructureTree(structure);
    structure_tree->setObjectName(QString::fromUtf8(StructureView::tree_object_name()));
    structure_tree->setHeaderLabels(
        {i18n::tr("structure.column.object"), i18n::tr("structure.column.kind"), i18n::tr("structure.column.keys")});
    structure_tree->setMinimumWidth(StructureView::kDefaultObjectWidth + StructureView::kDefaultKindWidth);
    structure_tree->setSizePolicy(QSizePolicy::Ignored, QSizePolicy::Ignored);
    structure->setWidget(structure_tree);
    addDockWidget(Qt::LeftDockWidgetArea, structure);
    dock_structure_ = structure;
    structure_tree_ = structure_tree;
    structure_.reset(new StructureView(structure_tree));
    structure_->set_row_clicked([this](const std::string &identity, SelectMode mode) {
        sync_viewport_size();
        mmdm::Params params;
        params["row"] = identity;
        params["mode"] = select_mode_name(mode);
        run_the_session_operator("select_row", params, std::string("mmdm_structure_tree"));
    });

    QDockWidget *properties = new QDockWidget(i18n::tr("dock.properties"), this);
    properties->setObjectName(QString::fromUtf8("mmdm_dock_properties"));
    QWidget *body = new QWidget(properties);
    body->setObjectName(QString::fromUtf8("mmdm_properties_body"));
    properties->setWidget(body);
    addDockWidget(Qt::RightDockWidgetArea, properties);
    dock_properties_ = properties;
    properties_.reset(new PropertiesPanel(body));
    //  输入中的预览只走那条手势覆盖（同一条算子、同一个 phase），落笔那一格才经过写回缝。
    //   形态那一格与骨那七格是两条算子（edit_morph / edit_pose），主语不同；两条都由这一处派发，
    //   面板只报"哪一格、什么数"，决定走哪条算子的是这一格自己。
    properties_->set_preview_callback([this](const std::string &component, double value, std::string *problem) {
        sync_viewport_size();
        const bool a_morph = component == PropertiesPanel::morph_field_component();
        mmdm::Params params;
        if (a_morph) {
            params["morph"] = session_.state().selected_morph;
            params["weight"] = parameter_number_text(value);
        } else {
            params["component"] = component;
            params["value"] = parameter_number_text(value);
        }
        params["phase"] = "preview";
        const AppOutcome &outcome =
            run_the_session_operator(a_morph ? "edit_morph" : "edit_pose", params, std::string("mmdm_properties_body"));
        if (!outcome.ok) {
            if (problem != nullptr)
                *problem = outcome.message;
            return false;
        }
        return true;
    });
    properties_->set_commit_callback([this](const std::string &component, double value, std::string *problem) {
        sync_viewport_size();
        const bool a_morph = component == PropertiesPanel::morph_field_component();
        mmdm::Params params;
        if (a_morph) {
            params["morph"] = session_.state().selected_morph;
            params["weight"] = parameter_number_text(value);
            params["phase"] = "commit";
        } else {
            params["component"] = component;
            params["value"] = parameter_number_text(value);
        }
        const AppOutcome &outcome =
            run_the_session_operator(a_morph ? "edit_morph" : "edit_pose", params, std::string("mmdm_properties_body"));
        if (!outcome.ok) {
            if (problem != nullptr)
                *problem = outcome.message;
            return false;
        }
        return true;
    });
    properties_->set_cancel_callback([this]() {
        if (TimelineSession *live = session_.timeline_session()) {
            //  取消：覆盖交还给编辑数据，这一帧照着编辑数据再算一遍，再交一次画面（与拖动取消同一个形状）。
            live->clear_gesture_override();
            hand_over_the_beat();
        }
        refresh_panels();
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
        const char *env = mmdm::environment("MMDM_EXPORT_CANCEL_AFTER");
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
        const char *env = mmdm::environment("MMDM_WINDOW_HIDDEN_MS");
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
        const char *env = mmdm::environment("MMDM_EXPORT_PROGRESS");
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
    the_title_follows_the_save_point();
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
    if (dock_structure_ != nullptr)
        dock_structure_->setWindowTitle(i18n::tr("dock.structure"));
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
    if (structure_tree_ != nullptr) {
        structure_tree_->setHeaderLabels({i18n::tr("structure.column.object"), i18n::tr("structure.column.kind"),
                                          i18n::tr("structure.column.keys")});
    }
    if (status_language_ != nullptr)
        status_language_->setText(language_status_text());
    if (time_view_ != nullptr)
        time_view_->retranslate();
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
        //  菜单项的快捷键读的是那份键位表：组合显示在菜单里，与按键入口是同一个事实的两个读者。
        //  它只在菜单自己有焦点时才会被派发（快捷键上下文的默认值会让它在窗口里先于焦点控件吃掉这个键），
        //  而激活只走窗口那一条按键入口：焦点在文本输入框时按键归输入框，栈空时撤销那一行是灰的也要答得出话。
        if (const KeyRow *key = find_key_row_for_action(spec.name)) {
            action->setShortcut(key_sequence(*key));
            action->setShortcutContext(Qt::WidgetShortcut);
        }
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
    const AppState state = session_.state();
    for (const AppAction &spec : app_actions()) {
        QAction *action = findChild<QAction *>(QString::fromUtf8(spec.name));
        if (action == nullptr)
            continue;
        if (the_row_is_checkable(spec))
            action->setChecked(the_row_is_checked(session_, spec));
        action->setEnabled(the_row_can_act(state, spec));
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

const AppOutcome &MainWindow::land_the_inner_answer(AppOutcome outcome) {
    last_outcome_ = std::move(outcome);
    the_inner_command_landed_ = true;
    apply_outcome(last_outcome_);
    return last_outcome_;
}

const AppOutcome &MainWindow::the_inner_answer_landed() {
    the_inner_command_landed_ = true;
    return last_outcome_;
}

const AppOutcome &MainWindow::close_the_window_now() {
    close();
    last_outcome_.notes.push_back(std::string("[CLOSE] window close-event outcome_closes=") +
                                  (last_outcome_.window_closes ? "1" : "0") +
                                  " window_visible=" + (isVisible() ? "1" : "0"));
    the_inner_command_landed_ = true;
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

//  手势那几行说"这一下交给那条手势入口"，处理者是视口那一处。窗口在焦点控件之前把它们收下：焦点停在
//  结构视图、时间视图或视口都一样到得了（结构视图会把可打印的键吃掉、当键盘搜索，所以不能只等它冒上来）。
//  文本输入框那一格仍归输入框 —— the_key_arrived 里那一处焦点判定不派发，这个键随即让回去。
//  表里其余各行不经过这里，仍旧由冒上来的按键派发。
bool MainWindow::eventFilter(QObject *watched, QEvent *event) {
    QWidget *receiver = qobject_cast<QWidget *>(watched);
    if (event == nullptr || event->type() != QEvent::KeyPress || receiver == nullptr ||
        (receiver != this && !isAncestorOf(receiver)))
        return QMainWindow::eventFilter(watched, event);
    QKeyEvent *key = static_cast<QKeyEvent *>(event);
    const KeyRow *row =
        find_key_row(key->key(), (key->modifiers() & Qt::ControlModifier) != 0,
                     (key->modifiers() & Qt::ShiftModifier) != 0, (key->modifiers() & Qt::AltModifier) != 0);
    if (row == nullptr || !the_row_is_a_gesture_key(*row, nullptr))
        return QMainWindow::eventFilter(watched, event);
    the_key_arrived(key);
    if (last_key_delivery_.handled)
        return true;
    return QMainWindow::eventFilter(watched, event);
}

void MainWindow::keyPressEvent(QKeyEvent *event) {
    if (event != nullptr) {
        the_key_arrived(event);
        if (last_key_delivery_.handled) {
            event->accept();
            return;
        }
    }
    QMainWindow::keyPressEvent(event);
}

void MainWindow::the_key_arrived(QKeyEvent *event) {
    KeyDelivery delivery;
    delivery.attempted = true;
    delivery.reached_the_window = true;
    const QWidget *focus = focusWidget();
    if (focus != nullptr && focus != this)
        delivery.focus = focus->objectName().toStdString();
    delivery.focus_is_a_text_input = the_focus_is_a_text_input(focus);
    if (!delivery.focus_is_a_text_input) {
        const Qt::KeyboardModifiers modifiers = event->modifiers();
        const KeyRow *row = find_key_row(event->key(), (modifiers & Qt::ControlModifier) != 0,
                                         (modifiers & Qt::ShiftModifier) != 0, (modifiers & Qt::AltModifier) != 0);
        //  手势那几行的处理者是视口那一处手势入口：换轴那一行按的是哪个键由这一下自己说（row->key）。
        GestureKey which = GestureKey::Translate;
        const bool the_row_is_a_gesture_here =
            row != nullptr && the_row_is_a_gesture_key(*row, &which) && viewport_ != nullptr;
        if (the_row_is_a_gesture_here) {
            delivery.the_keymap_was_consulted = true;
            delivery.command = key_combination_text(*row);
            delivery.action = row->action;
            delivery.gesture = gesture_key_name(which);
            const Viewport::GestureKeyAnswer gesture = viewport_->the_gesture_key_arrived(which, row->key);
            delivery.gesture_axis = gesture.axis;
            delivery.gesture_drag_ended = gesture.drag_ended;
            delivery.landed = last_outcome_.command;
            delivery.handled = true;
        } else if (row != nullptr) {
            delivery.the_keymap_was_consulted = true;
            delivery.command = key_combination_text(*row);
            delivery.action = row->action;
            run_named_action(QString::fromUtf8(row->action));
            delivery.landed = last_outcome_.command;
            delivery.handled = true;
        }
    }
    last_key_delivery_ = delivery;
}

MainWindow::KeyDelivery MainWindow::deliver_the_key(int key, Qt::KeyboardModifiers modifiers) {
    KeyDelivery attempt;
    attempt.attempted = true;
    const bool shift = (modifiers & Qt::ShiftModifier) != 0;
    const QWidget *focus = focusWidget();
    if (focus != nullptr && focus != this)
        attempt.focus = focus->objectName().toStdString();
    attempt.focus_is_a_text_input = the_focus_is_a_text_input(focus);
    const QLineEdit *input = qobject_cast<const QLineEdit *>(focus);
    if (input != nullptr)
        attempt.focus_input_chars = input->text().size();
    //  这一下先给焦点控件：它收下了就是这个键归它（打字、它自己的撤销都在它那里）；它不收下才冒上来，
    //  窗口这一层才按键位表问一次 —— 与真的按一下走的是同一条路。
    last_key_delivery_ = KeyDelivery{};
    const QString typed = QString::fromStdString(key_text_of(key, shift));
    QKeyEvent press(QEvent::KeyPress, key, modifiers, typed);
    QCoreApplication::sendEvent(focus != nullptr ? const_cast<QWidget *>(focus) : this, &press);
    if (input != nullptr)
        attempt.focus_input_chars = input->text().size();
    KeyDelivery delivery = last_key_delivery_;
    delivery.attempted = true;
    if (delivery.focus.empty())
        delivery.focus = attempt.focus;
    delivery.focus_is_a_text_input = attempt.focus_is_a_text_input;
    delivery.focus_input_chars = attempt.focus_input_chars;
    delivery.taken_by_the_focus_widget = !delivery.reached_the_window;
    last_key_delivery_ = delivery;
    return delivery;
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
    session_.set_viewport_pixel_ratio(static_cast<float>(viewport_->devicePixelRatio()));
    pixels_width_ = viewport_->width();
    pixels_height_ = viewport_->height();
}

bool MainWindow::the_pane_is_shown(AppPanel panel) const {
    switch (panel) {
    case AppPanel::Viewport:
        return viewport_ != nullptr && viewport_->isVisible();
    case AppPanel::Timeline:
        return time_view_ != nullptr && time_view_->isVisible();
    case AppPanel::Panels:
        return dock_structure_ != nullptr && dock_structure_->isVisible();
    case AppPanel::Console:
        return console_ != nullptr && console_->dock() != nullptr && console_->dock()->isVisible();
    }
    return false;
}

MainWindow::PaneExtent MainWindow::the_pane_extent(AppPanel panel) const {
    PaneExtent extent;
    //  共边的两块分同一段长度：被点名的那一块自己有一个下限，另一块也有一个，剩下的都在这一段里。
    const auto between = [](int total, int own_minimum, int other_minimum) {
        PaneExtent out;
        out.minimum = own_minimum;
        out.maximum = total - other_minimum;
        if (out.maximum < out.minimum)
            out.maximum = out.minimum;
        return out;
    };
    switch (panel) {
    case AppPanel::Viewport:
        if (central_splitter_ == nullptr || viewport_ == nullptr || time_view_ == nullptr)
            return extent;
        return between(central_splitter_->height() - central_splitter_->handleWidth(), viewport_->minimumHeight(),
                       time_view_->minimumHeight());
    case AppPanel::Timeline:
        if (central_splitter_ == nullptr || viewport_ == nullptr || time_view_ == nullptr)
            return extent;
        return between(central_splitter_->height() - central_splitter_->handleWidth(), time_view_->minimumHeight(),
                       viewport_->minimumHeight());
    case AppPanel::Panels:
        if (dock_structure_ == nullptr || centralWidget() == nullptr)
            return extent;
        return between(dock_structure_->width() + centralWidget()->width(), dock_structure_->minimumSizeHint().width(),
                       centralWidget()->minimumSizeHint().width());
    case AppPanel::Console: {
        QDockWidget *dock = console_ != nullptr ? console_->dock() : nullptr;
        if (dock == nullptr || centralWidget() == nullptr)
            return extent;
        return between(dock->height() + centralWidget()->height(), dock->minimumSizeHint().height(),
                       centralWidget()->minimumSizeHint().height());
    }
    }
    return extent;
}

int MainWindow::the_pane_pixels(AppPanel panel) const {
    switch (panel) {
    case AppPanel::Viewport:
        return viewport_ != nullptr ? viewport_->height() : 0;
    case AppPanel::Timeline:
        return time_view_ != nullptr ? time_view_->height() : 0;
    case AppPanel::Panels:
        return dock_structure_ != nullptr ? dock_structure_->width() : 0;
    case AppPanel::Console:
        return console_ != nullptr && console_->dock() != nullptr ? console_->dock()->height() : 0;
    }
    return 0;
}

bool MainWindow::put_the_pane_at(AppPanel panel, int pixels) {
    const PaneExtent extent = the_pane_extent(panel);
    if (!the_pane_is_shown(panel) || pixels < extent.minimum || pixels > extent.maximum)
        return false;
    switch (panel) {
    case AppPanel::Viewport:
    case AppPanel::Timeline: {
        if (central_splitter_ == nullptr)
            return false;
        const int total = central_splitter_->height() - central_splitter_->handleWidth();
        const int viewport_pixels = panel == AppPanel::Viewport ? pixels : total - pixels;
        central_splitter_->setSizes({viewport_pixels, total - viewport_pixels});
        break;
    }
    case AppPanel::Panels:
        if (dock_structure_ == nullptr)
            return false;
        resizeDocks({dock_structure_}, {pixels}, Qt::Horizontal);
        break;
    case AppPanel::Console: {
        QDockWidget *dock = console_ != nullptr ? console_->dock() : nullptr;
        if (dock == nullptr)
            return false;
        resizeDocks({dock}, {pixels}, Qt::Vertical);
        break;
    }
    }
    return true;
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
    //   控件改了尺寸要重交的是**手里那一批**：装配这一帧是谁点名的谁负责（具名的 flush / 被驱动那一侧），
    //   不是"控件变宽了"。这里若重新装配，导出预览里一条只挪游标的命令就会把世界跑一遍。
    sync_viewport_size();
    hand_over_session_scene(ViewportScene(viewport_->scene()));
    refresh_panels();
    resyncing_pixels_ = false;
}

void MainWindow::the_pointer_outcome_arrived(const GizmoOpResult &result) {
    const std::string command = "pointer_" + (result.kind.empty() ? std::string("event") : result.kind);
    last_outcome_ = session_.note_gizmo_outcome(result, command, "mmdm_viewport");
    if (result.kind == "move") {
        //   拖动的一个显示帧就是一拍：求值（候选姿态）已经由那一步做完，这里只剩装配与交接——常驻那一份
        //   装配、一次蒙皮、一次交接，然后由视口把它传上去画出来。拖动里没有新键，所以没有落笔那几件事。
        refresh_panels();
        write_the_session_status_line();
        hand_over_the_beat();
        return;
    }
    apply_outcome(last_outcome_);
}

void MainWindow::showEvent(QShowEvent *event) {
    QMainWindow::showEvent(event);
    place_the_default_divider();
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
        //   显示开关随每次交画面一起交下去：会话是唯一来源，控件不自己留一份。
        viewport_->set_display_options(session_.display_options());
        // set_scene 会标脏，下一次 render 按身份重建该重建的那几族缓冲（顶点流那一族看批次身份）。

        const bool same = !viewport_->scene_dirty() && viewport_->scene().frame == next.frame &&
                          viewport_->scene().instances.size() == next.instances.size() &&
                          viewport_->scene().identity == next.identity &&
                          viewport_->scene().camera_matrix_sha256 == next.camera_matrix_sha256 &&
                          the_same_bone_overlay(viewport_->scene().bone_overlay, next.bone_overlay);
        if (!same) {
            viewport_->set_scene(std::move(next));
            batch_width_ = pixels_width_;
            batch_height_ = pixels_height_;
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
    place_the_default_divider();
    sync_viewport_size();
}

void MainWindow::place_the_default_divider() {
    if (the_divider_was_placed_ || central_splitter_ == nullptr || viewport_ == nullptr || time_view_ == nullptr)
        return;
    const int total = central_splitter_->height() - central_splitter_->handleWidth();
    if (total <= viewport_->minimumHeight() + time_view_->minimumHeight())
        return;
    const int lower = total * kTimeViewStretch / (kViewportStretch + kTimeViewStretch);
    the_divider_was_placed_ = true;
    central_splitter_->setSizes({total - lower, lower});
}

namespace {

//  状态行只说这几格（撤销深度、撤销游标、物理开合、预览模式、候选姿态数）：名单之外的格仍然在会话状态那一份里，
//  只是不印在这一行。名单按格名写，所以它是"这一行印什么"的唯一一份声明。
const char *const kStatusLineCells[] = {"undo_depth", "undo_cursor", "physics", "preview", "candidate_poses"};

std::string the_cells_the_status_line_says(const std::string &state_text) {
    std::string text;
    std::string field;
    bool quoted = false;
    const auto keep = [&text](const std::string &one) {
        const std::string::size_type equals = one.find('=');
        if (equals == std::string::npos)
            return;
        const std::string name = one.substr(0, equals);
        for (const char *known : kStatusLineCells) {
            if (name == known) {
                if (!text.empty())
                    text += " ";
                text += one;
                return;
            }
        }
    };
    for (const char character : state_text) {
        if (character == '\'')
            quoted = !quoted;
        if (character == ' ' && !quoted) {
            keep(field);
            field.clear();
            continue;
        }
        field.push_back(character);
    }
    keep(field);
    return text;
}

} // namespace

std::string MainWindow::the_status_cells_text() const { return the_cells_the_status_line_says(session_.state_text()); }

std::string MainWindow::the_status_text_of(const AppOutcome &outcome) const {
    //  状态栏那一格的两句话：成功了说的是"会话现在是什么样"（只挑那五格），失败了说的是"这一条判词"。
    //  写在这里一处，因为除了应用那一步之外，这一格还要在算子返回之后补写一次。
    if (outcome.ok) {
        std::string text = "session:" + the_status_cells_text();
        if (!outcome.help_payload.empty()) {
            text += "; Help -> " + (outcome.help_kind == "about" ? std::string("about") : std::string("usage")) + ":" +
                    one_line(outcome.help_payload);
        }
        return text;
    }
    return outcome.command.empty() ? std::string() : "failed: " + outcome.message;
}

void MainWindow::write_the_status_line(const AppOutcome &outcome) {
    if (status_ == nullptr)
        return;
    const std::string text = the_status_text_of(outcome);
    if (!text.empty())
        status_->showMessage(QString::fromUtf8(text.c_str()));
}

void MainWindow::write_the_session_status_line() {
    if (status_ == nullptr)
        return;
    status_->showMessage(QString::fromUtf8(("session:" + the_status_cells_text()).c_str()));
}

QString MainWindow::the_window_title() const {
    QString title = i18n::tr("window.title");
    if (session_.state().dirty)
        title += QString::fromUtf8(" *");
    return title;
}

void MainWindow::the_title_follows_the_save_point() {
    const QString title = the_window_title();
    if (title == window_title_)
        return;
    window_title_ = title;
    setWindowTitle(title);
}

void MainWindow::apply_outcome(AppOutcome &outcome) {
    the_title_follows_the_save_point();
    if (status_ != nullptr) {
        write_the_status_line(outcome);
        if (!outcome.ok && !outcome.command.empty()) {
            std::fprintf(stderr, "[FAIL] %s\n", outcome.message.c_str());
            std::fflush(stderr);
        }
    }
    if (outcome.cursor_only) {
        //   这一步只挪了游标：世界没有跑，所以画面与姿态仍是世界那一帧，跟着游标的那几格自己跟上。
        outcome.pose = session_.pose_if_computed();
        sync_the_widgets_now();
        return;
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
    if (time_view_ != nullptr)
        time_view_->setVisible(flags.timeline);
    if (dock_structure_ != nullptr)
        dock_structure_->setVisible(flags.panels);
    if (dock_properties_ != nullptr)
        dock_properties_->setVisible(flags.panels);
    if (console_ != nullptr) {
        console_->set_visible(flags.console);
        //  面板开合的这一刻把键盘接到一处确定的地方：打开控制台接到它的输入行，关掉它还给视口。
        //  只在开合那一下做（不是每次结论），否则用户正打字的那个控件会被一次重画抢走焦点。
        if (flags.console != console_was_visible_) {
            if (flags.console && console_->dock() != nullptr) {
                if (QLineEdit *input =
                        console_->dock()->findChild<QLineEdit *>(QString::fromUtf8("mmdm_console_input")))
                    input->setFocus(Qt::OtherFocusReason);
            } else if (viewport_ != nullptr) {
                viewport_->setFocus(Qt::OtherFocusReason);
            }
        }
        console_was_visible_ = flags.console;
    }
}

void MainWindow::refresh_panels() {
    if (properties_ != nullptr)
        properties_->refresh(session_);
    if (structure_ != nullptr)
        structure_->refresh(session_);
    if (time_view_ != nullptr)
        time_view_->refresh(session_);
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
