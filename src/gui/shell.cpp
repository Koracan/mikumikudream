#include "gui/shell.h"
#include "core/env.h"
#include "core/log_line.h"

#include "gui/i18n.h"
#include "gui/interface_input_operators.h"
#include "gui/interface_layer_operators.h"
#include "gui/interface_reading_operators.h"
#include "gui/interface_viewport_input_operators.h"
#include "gui/parameter_text.h"
#include "gui/keymap.h"
#include "session/phase_ledger.h"
#include "gui/interface_layer_operators.h"
#include "gui/session_executor.h"
#include "gui/structure_menu.h"
#include "gui/time_view.h"
#include "gui/the_beat.h"
#include "gui/usage_text.h"
#include "gui/viewport.h"
#include "gpu_render/gpu_frame.h"
#include "io/json_writer.h"
#include "session/bone_overlay.h"
#include "session/offscreen_session.h"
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

struct TheKeyIsBeingDelivered {
    explicit TheKeyIsBeingDelivered(bool &the_flag) : flag(the_flag) { flag = true; }
    ~TheKeyIsBeingDelivered() { flag = false; }
    TheKeyIsBeingDelivered(const TheKeyIsBeingDelivered &) = delete;
    TheKeyIsBeingDelivered &operator=(const TheKeyIsBeingDelivered &) = delete;
    bool &flag;
};

QString export_stage_label(const session::AppExportProgressReport &reading) {
    QString label;
    if (reading.stage == "finalize") {
        label = i18n::tr("export.stage.finalize");
    } else {
        label = QString::fromUtf8(reading.stage.c_str());
    }
    if (reading.stage_steps > 0) {
        label += i18n::tr("export.stage.round")
                     .arg(static_cast<qlonglong>(reading.stage_step))
                     .arg(static_cast<qlonglong>(reading.stage_steps));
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

//  焦点在文本输入框时按键归输入框：打字、插入与它自己的撤销都在它那里，所以那个键不进键位表。
//  这是一条关于"焦点在哪"的规则，不是关于某个键的：输入框没接的键（例如它不理的 Ctrl+P）也不归窗口。
bool the_focus_is_a_text_input(const QWidget *focus) {
    return qobject_cast<const QLineEdit *>(focus) != nullptr ||
           qobject_cast<const QPlainTextEdit *>(focus) != nullptr ||
           qobject_cast<const QTextEdit *>(focus) != nullptr ||
           qobject_cast<const QAbstractSpinBox *>(focus) != nullptr;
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

const char *const kTheWindowSurface = "mmdm_main_window";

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
    : QMainWindow(parent), host_(mmdm::host::the_host_of_this_run(mmdm::gui::session_host_facts())) {
    //  这一扇窗口是口上第一个听众：界面层的每一次调用都从它身上认出"这一次能对窗口做什么"。
    note_the_window(*this);
    mmdm::OperatorDoor::instance().listen(*this);
    setObjectName(QString::fromUtf8("mmdm_main_window"));
    resize(1280, 800);

    console_.reset(new ConsolePanel(this));
    console_binding_ = std::make_unique<WindowSessionLender>(host_, std::string("console"));
    //   人按下的那一行交给窗口这一侧：跑它是控制台那条算子，开这一段作用域的也是那条算子的实现。
    console_->set_line_entered([this](const std::string &code) {
        mmdm::Params params;
        params["code"] = code;
        run_the_session_operator(kConsoleOperatorName, params, std::string("console"));
    });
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
    //   移动帧那一条算子就是帧这一格的后端：点、拖、帧号回车都落到它上面，控件不再有一条通往窗口的线。
    time_view->set_frame_move_callback([this](int frame) {
        mmdm::Params params;
        params["frame"] = std::to_string(frame);
        run_the_session_operator("set_frame", params, std::string("mmdm_time_view"));
    });
    //  真实的指针输入：控件交出来一次，窗口就开一次调用（与探针驱动控件的是同一批算子）。
    viewport->set_pointer_callback([this](const ViewNavigationEvent &event) { this->the_pointer_arrived(event); });
    //  空格那条确认不在键位表里，它从控件自己那里来，走的是同一条口。
    viewport->set_key_callback([this](const std::string &key) {
        mmdm::Params params;
        params["key"] = key;
        run_the_session_operator(kViewportKeyOperatorName, params, std::string("mmdm_viewport"));
    });
    //   手柄与"手上那条拖拽在不在"是同一份答案的同一处来源：控件读窗口上一次跟上读回来的那一格。
    viewport->set_handle_provider([this]() { return the_gizmo_reading(); });
    //   骨骼叠加层的事实由装配交出来、由这一格递给离屏那一帧的渲染器入口（窗口这一侧的视口读 scene_）。
    set_the_bone_overlay_facts_provider([] { return session::the_handed_bone_overlay_facts(); });
    central->addWidget(time_view);
    central->setStretchFactor(0, kViewportStretch);
    central->setStretchFactor(1, kTimeViewStretch);
    central->setSizes({kViewportStretch, kTimeViewStretch});
    central_splitter_ = central;
    time_view_ = time_view;
    //  播放键那一下与菜单那一行走同一个名字：开播与停播只有播放那条算子一处。
    time_view->set_play_pause_callback(
        [this]() { this->run_named_action(QString::fromUtf8("mmdm_action_play_pause")); });
    //   一格菱形与一次删除走的是会话自己那两条算子：控件只交出去"点到了哪一格"，改会话的只有算子。
    time_view->set_cell_clicked([this](const std::string &identity, int frame) {
        mmdm::Params params;
        params["row"] = identity;
        params["frame"] = std::to_string(frame);
        run_the_session_operator("select_key", params, std::string("mmdm_time_view"));
    });
    time_view->set_delete_pressed(
        [this] { run_the_session_operator("delete_key", mmdm::Params{}, std::string("mmdm_time_view")); });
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
    structure_->set_row_clicked([this](const std::string &identity, session::SelectMode mode) {
        mmdm::Params params;
        params["row"] = identity;
        params["mode"] = select_mode_name(mode);
        run_the_session_operator("select_row", params, std::string("mmdm_structure_tree"));
    });
    //   右键菜单那两项读的仍是既有的事：哪几项由鼠标下那一行的身份与状态答案决定，选中之后走的就是菜单栏 / 算子那两条路。
    structure_->set_the_row_menu(
        [this](const std::string &identity) {
            const OperatorAnswer state_answer = the_reading_answer(host_, kStateReadingName, kTheWindowSurface);
            return state_answer.state() != nullptr ? the_menu_of_the_row(*state_answer.state(), identity)
                                                   : std::vector<RowMenuItem>();
        },
        [this](const std::string &name, const std::string &identity) {
            const OperatorAnswer state_answer = the_reading_answer(host_, kStateReadingName, kTheWindowSurface);
            if (state_answer.state() != nullptr)
                run_the_row_menu_item(*this, *state_answer.state(), name, identity);
        });

    build_the_properties_dock();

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
        //  取消这一下也是一条算子调用：会话被请求停下那一次烘焙，窗口在那一次调用的收尾里跟上。
        QObject::connect(cancel, &QToolButton::clicked, this, [this]() {
            this->run_the_session_operator("cancel_export", mmdm::Params{}, std::string("mmdm_progress_cancel"));
        });
        status->addPermanentWidget(cancel);
        progress_cancel_ = cancel;
    }
    {
        const char *env = mmdm::environment("MMDM_EXPORT_CANCEL_AFTER");
        cancel_after_events_ = env == nullptr ? 0 : std::atoi(env);
        if (cancel_after_events_ > 0) {
            std::fprintf(
                stderr,
                "[WARN] $MMDM_EXPORT_CANCEL_AFTER=%d is set: the cancel control next to the progress"
                " cell is pressed once, after that many progress events (a simulation of an outside input, not a"
                " normal path).\n",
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
                             "[WARN] $MMDM_WINDOW_HIDDEN_MS=%d is set: this window is hidden as soon as it is"
                             " built and is shown again after that many milliseconds, so that 'the picture is still"
                             " assembled and handed over while the window is not visible' and 'nothing is drawn in"
                             " that span, and it is drawn again once the window is back' can both be read on ONE"
                             " window. This simulates a state of the outside world (a window that goes away and comes"
                             " back), not a normal path.\n",
                             hidden_for_ms_);
                std::fflush(stderr);
            }
        }
    }
    {
        progress_timer_ = new QTimer(this);
        progress_timer_->setObjectName(QString::fromUtf8("mmdm_progress_timer"));
        progress_timer_->setInterval(kTheProgressPollMillis);
        QObject::connect(progress_timer_, &QTimer::timeout, this, [this]() { this->write_the_progress_cell(); });
    }

    session::AppOutcome opened_with_no_session;
    apply_outcome(opened_with_no_session);
    language_hook_ = i18n::on_language_changed([this] { this->retranslate_ui(); });
    retranslate_ui();
    //   这一扇窗口就是这一跑的那一份视口；拍子的钟住在这扇窗口里 —— 没有窗口就没有人叫它。
    host_.attach_the_view(this);
    the_beat_.reset(new TheBeatClock([this]() { this->beat_the_viewport_once(); }));
    the_beat_->start();
}

long long MainWindow::beat_count() const { return the_beat_ != nullptr ? the_beat_->beat_count() : 0; }

int MainWindow::schedule_lag_ms() const { return the_beat_ != nullptr ? the_beat_->schedule_lag_ms() : 0; }

void MainWindow::beat_the_viewport_once() {
    //   一拍 = 一条调用。日程由钟自己排，这一处不做任何决定：走的是什么由算子说，窗口只把这一拍问出去。
    mmdm::OperatorResult answer;
    std::string problem;
    host_.call(kBeatViewportOperatorName, mmdm::Params(), answer, std::string(kTheBeatSurface), &problem);
}

MainWindow::~MainWindow() {
    forget_the_window(*this);
    if (the_beat_ != nullptr)
        the_beat_->stop();
    host_.forget_the_view(this);
    mmdm::OperatorDoor::instance().stop_listening(*this);
    if (console_ != nullptr && console_->dock() != nullptr) {
        QObject::disconnect(console_->dock(), nullptr, this, nullptr);
    }
    i18n::forget_language_hook(language_hook_);
    //   每一扇窗口各自造一个 QApplication，而宿主比它活得久：这一扇窗走了就把离屏设备点名还回去，
    //   于是"设备在 Qt 还在的时候就被放下"对每一条窗口入口都成立，不只对有名字的那一处收尾成立。
    if (const std::string released = mmdm::session::let_go_of_the_offscreen_session(); !released.empty()) {
        std::fprintf(stdout, "%s\n", mmdm::log_line(mmdm::LogLevel::Ok, released).c_str());
        std::fflush(stdout);
    }
}

void MainWindow::retranslate_ui() {
    const OperatorAnswer state_answer = the_reading_answer(host_, kStateReadingName, kTheWindowSurface);
    if (state_answer.state() != nullptr)
        the_title_follows_the_save_point(*state_answer.state());
    if (QMenuBar *bar = menuBar(); bar != nullptr) {
        for (QAction *menu_action : bar->actions()) {
            if (QMenu *menu = menu_action->menu(); menu != nullptr) {
                menu->setTitle(menu_label(menu->objectName().toStdString()));
            }
        }
    }
    for (const session::AppAction &spec : session::app_actions()) {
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
    if (structure_ != nullptr)
        structure_->retranslate();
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
    const OperatorAnswer rows_answer = the_reading_answer(host_, kRowModelReadingName, kTheWindowSurface);
    const OperatorAnswer timeline_answer = the_reading_answer(host_, kTimelineReadingName, kTheWindowSurface);
    if (state_answer.state() == nullptr || rows_answer.row_model() == nullptr || timeline_answer.timeline() == nullptr)
        return;
    const bool the_time_view_is_this_windows =
        attach_the_time_view(*state_answer.state(), *rows_answer.row_model(), *timeline_answer.timeline());
    the_properties_answer_ = the_reading_answer(host_, kPropertiesReadingName, kTheWindowSurface);
    refresh_panels(state_answer, rows_answer, the_properties_answer_, the_playback_running(),
                   the_time_view_is_this_windows);
}

void MainWindow::build_menus() {
    QMenuBar *bar = menuBar();
    bar->setObjectName(QString::fromUtf8("mmdm_menubar"));
    QHash<QString, QMenu *> menus;
    menus.insert(QString::fromUtf8("mmdm_menu_file"), add_menu(bar, "mmdm_menu_file", menu_label("mmdm_menu_file")));
    menus.insert(QString::fromUtf8("mmdm_menu_edit"), add_menu(bar, "mmdm_menu_edit", menu_label("mmdm_menu_edit")));
    menus.insert(QString::fromUtf8("mmdm_menu_view"), add_menu(bar, "mmdm_menu_view", menu_label("mmdm_menu_view")));
    menus.insert(QString::fromUtf8("mmdm_menu_help"), add_menu(bar, "mmdm_menu_help", menu_label("mmdm_menu_help")));

    for (const session::AppAction &spec : session::app_actions()) {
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
        //   会话记着这一格，窗口在 apply_view_flags 里照着它显隐，勾选态读的是同一份面板开关答案。
        //   这一行也是翻面：读会话那一格、取反之后交给只说目标的算子（与动作表里那三行同一处翻法）。
        //   这一行自己带着这一次的勾选态（它由面板开关那条读数写进来），所以这一次的靶子读它，
        //   不再另开一次调用来问会话。
        QObject::connect(toggle, &QAction::triggered, this, [this](bool on) {
            mmdm::Params params;
            params["panel"] = app_panel_name(session::AppPanel::Console);
            params["on"] = on ? "on" : "off";
            this->run_the_session_operator("switch_panel", params);
        });
        action_console_ = toggle;
    }
    const OperatorAnswer state_answer = the_reading_answer(host_, kStateReadingName, kTheWindowSurface);
    const OperatorAnswer display_answer = the_reading_answer(host_, kDisplaySwitchesOperatorName, kTheWindowSurface);
    const OperatorAnswer panel_answer = the_reading_answer(host_, kPanelSwitchesOperatorName, kTheWindowSurface);
    if (state_answer.state() != nullptr && display_answer.switches() != nullptr && panel_answer.switches() != nullptr)
        sync_menu_states(*state_answer.state(), *display_answer.switches(), *panel_answer.switches());
}

void MainWindow::sync_menu_states(const session::AppState &state, const SwitchCells &display,
                                  const SwitchCells &panels) {
    for (const session::AppAction &spec : session::app_actions()) {
        QAction *action = findChild<QAction *>(QString::fromUtf8(spec.name));
        if (action == nullptr)
            continue;
        if (the_row_is_checkable(spec))
            action->setChecked(the_row_is_checked(state, display, spec));
        action->setEnabled(the_row_can_act(state, spec));
    }
    bool console = false;
    if (action_console_ != nullptr && panels.the_cell(app_panel_name(session::AppPanel::Console), &console))
        action_console_->setChecked(console);
}

void MainWindow::run_named_action(const QString &name) {
    const session::AppAction *spec = session::find_app_action(name.toStdString());
    if (spec == nullptr) {
        session::AppOutcome missing;
        missing.action = name.toStdString();
        missing.command = name.toStdString();
        missing.status = "refused";
        missing.message = "the menu action " + name.toStdString() + " is not in the action list (app_actions())";
        missing.log_line = "[FAIL] " + missing.command + ": " + missing.message;
        last_outcome_ = missing;
        apply_outcome(last_outcome_);
        return;
    }
    last_outcome_ = mmdm::gui::run_menu_action(host_, *console_binding_, *spec);
    the_inner_command_landed_ = true;
    apply_outcome(last_outcome_);
}

const session::AppOutcome &MainWindow::run_the_session_operator(const char *name, const mmdm::Params &params,
                                                                const std::string &action) {
    last_outcome_ = mmdm::gui::run_the_operator_call(host_, *console_binding_, name, params,
                                                     action.empty() ? std::string(name) : action);
    the_inner_command_landed_ = true;
    apply_outcome(last_outcome_);
    return last_outcome_;
}

const session::AppOutcome &MainWindow::land_the_inner_answer(session::AppOutcome outcome) {
    last_outcome_ = std::move(outcome);
    the_inner_command_landed_ = true;
    apply_outcome(last_outcome_);
    return last_outcome_;
}

const session::AppOutcome &MainWindow::land_the_refusal_without_the_session(const std::string &command,
                                                                            const std::string &action,
                                                                            const std::string &message) {
    session::AppOutcome refusal;
    refusal.command = command;
    refusal.action = action.empty() ? command : action;
    refusal.status = "refused";
    refusal.message = message;
    refusal.log_line = "[FAIL] " + refusal.command + ": " + refusal.message;
    return land_the_inner_answer(std::move(refusal));
}

const session::AppOutcome &MainWindow::the_inner_answer_landed() {
    the_inner_command_landed_ = true;
    return last_outcome_;
}

const session::AppOutcome &MainWindow::close_the_window_now(session::AppSession &session) {
    last_outcome_ = session.note_quit(true, "the exit flow closed this window");
    close();
    last_outcome_.notes.push_back(std::string("[CLOSE] window close-event outcome_closes=") +
                                  (last_outcome_.window_closes ? "1" : "0") +
                                  " window_visible=" + (isVisible() ? "1" : "0"));
    the_inner_command_landed_ = true;
    return last_outcome_;
}

void MainWindow::closeEvent(QCloseEvent *event) {
    //  人点的这一下走退出那条流程，关不关由它说完；流程里关窗那一步（close_window）进来时窗口已经不在，
    //  不再问一遍，也不再跑那一段脚本。
    const bool a_person_asked = event->spontaneous();
    if (a_person_asked)
        run_named_action(QString::fromUtf8("mmdm_action_quit"));
    if (a_person_asked && isVisible())
        event->ignore();
    else
        event->accept();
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
        if (the_row_is_a_gesture_here && !the_door_delivers_this_key_) {
            //  真实的一次按键就是一次调用：它落到视口那条按键算子上，那一次调用再把这一下交回这条入口，
            //  于是手按的与探针驱动的是同一串调用，下面那一份读数就是这一下的读数。
            mmdm::Params params;
            params["key"] = row->key;
            last_key_delivery_ = KeyDelivery{}; // 这一次调用没把键交回来时，这一下就没有被谁接住
            run_the_session_operator(kViewportKeyOperatorName, params, std::string("mmdm_viewport"));
            return;
        }
        if (the_row_is_a_gesture_here) {
            delivery.the_keymap_was_consulted = true;
            delivery.command = key_combination_text(*row);
            delivery.action = row->action;
            delivery.gesture = gesture_key_name(which);
            const Viewport::GestureKeyAnswer &gesture = viewport_->the_gesture_key_answer();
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

void MainWindow::hand_the_key_to(QWidget &widget, QKeyEvent &event) {
    const TheKeyIsBeingDelivered delivering(the_door_delivers_this_key_);
    QCoreApplication::sendEvent(&widget, &event);
}

ViewportSite MainWindow::the_viewport_site() const {
    ViewportSite site;
    if (viewport_ == nullptr)
        return site;
    site.width = viewport_->width();
    site.height = viewport_->height();
    return site;
}

bool MainWindow::the_pane_is_shown(session::AppPanel panel) const {
    switch (panel) {
    case session::AppPanel::Viewport:
        return viewport_ != nullptr && viewport_->isVisible();
    case session::AppPanel::Timeline:
        return time_view_ != nullptr && time_view_->isVisible();
    case session::AppPanel::Panels:
        return dock_structure_ != nullptr && dock_structure_->isVisible();
    case session::AppPanel::Console:
        return console_ != nullptr && console_->dock() != nullptr && console_->dock()->isVisible();
    }
    return false;
}

MainWindow::PaneExtent MainWindow::the_pane_extent(session::AppPanel panel) const {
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
    case session::AppPanel::Viewport:
        if (central_splitter_ == nullptr || viewport_ == nullptr || time_view_ == nullptr)
            return extent;
        return between(central_splitter_->height() - central_splitter_->handleWidth(), viewport_->minimumHeight(),
                       time_view_->minimumHeight());
    case session::AppPanel::Timeline:
        if (central_splitter_ == nullptr || viewport_ == nullptr || time_view_ == nullptr)
            return extent;
        return between(central_splitter_->height() - central_splitter_->handleWidth(), time_view_->minimumHeight(),
                       viewport_->minimumHeight());
    case session::AppPanel::Panels:
        if (dock_structure_ == nullptr || centralWidget() == nullptr)
            return extent;
        return between(dock_structure_->width() + centralWidget()->width(), dock_structure_->minimumSizeHint().width(),
                       centralWidget()->minimumSizeHint().width());
    case session::AppPanel::Console: {
        QDockWidget *dock = console_ != nullptr ? console_->dock() : nullptr;
        if (dock == nullptr || centralWidget() == nullptr)
            return extent;
        return between(dock->height() + centralWidget()->height(), dock->minimumSizeHint().height(),
                       centralWidget()->minimumSizeHint().height());
    }
    }
    return extent;
}

int MainWindow::the_pane_pixels(session::AppPanel panel) const {
    switch (panel) {
    case session::AppPanel::Viewport:
        return viewport_ != nullptr ? viewport_->height() : 0;
    case session::AppPanel::Timeline:
        return time_view_ != nullptr ? time_view_->height() : 0;
    case session::AppPanel::Panels:
        return dock_structure_ != nullptr ? dock_structure_->width() : 0;
    case session::AppPanel::Console:
        return console_ != nullptr && console_->dock() != nullptr ? console_->dock()->height() : 0;
    }
    return 0;
}

bool MainWindow::put_the_pane_at(session::AppPanel panel, int pixels) {
    const PaneExtent extent = the_pane_extent(panel);
    if (!the_pane_is_shown(panel) || pixels < extent.minimum || pixels > extent.maximum)
        return false;
    switch (panel) {
    case session::AppPanel::Viewport:
    case session::AppPanel::Timeline: {
        if (central_splitter_ == nullptr)
            return false;
        const int total = central_splitter_->height() - central_splitter_->handleWidth();
        const int viewport_pixels = panel == session::AppPanel::Viewport ? pixels : total - pixels;
        central_splitter_->setSizes({viewport_pixels, total - viewport_pixels});
        break;
    }
    case session::AppPanel::Panels:
        if (dock_structure_ == nullptr)
            return false;
        resizeDocks({dock_structure_}, {pixels}, Qt::Horizontal);
        break;
    case session::AppPanel::Console: {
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
    if (viewport_ == nullptr || resyncing_pixels_)
        return;
    const ViewportSite site = the_viewport_site();
    if (!site.known())
        return;
    if (site.width == pixels_width_ && site.height == pixels_height_)
        return;
    pixels_width_ = site.width;
    pixels_height_ = site.height;
    resyncing_pixels_ = true;
    //   控件改了尺寸要重交的是**手里那一批**：装配这一帧是谁点名的谁负责（钟那一条 / 被驱动那一侧），
    //   不是"控件变宽了"。这里若重新装配，导出预览里一条只挪游标的命令就会把世界跑一遍。
    //   尺寸变了：手柄那一份答案跟着这一对像素重读一次（画出来的手柄与拾取按的是同一对），显示开关那三格
    //   读的是同一条读数。
    the_display_answer_ = the_reading_answer(host_, kDisplaySwitchesOperatorName, kTheWindowSurface);
    viewport_->set_display_options(the_display_options(the_display_answer_));
    the_handles_answer_ = the_reading_answer(host_, kHandlesReadingName, kTheWindowSurface);
    ++geometry_handovers_;
    if (viewport_->scene_dirty())
        viewport_->set_scene(session::ViewportScene(viewport_->scene()));
    resyncing_pixels_ = false;
}

void MainWindow::the_pointer_arrived(const ViewNavigationEvent &event) {
    const ThePointerCall call = the_pointer_call_of(event);
    run_the_session_operator(call.name, call.params, std::string("mmdm_viewport"));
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
}

bool MainWindow::the_window_already_holds(const session::ViewportScene &next) const {
    if (viewport_ == nullptr)
        return false;
    //   The batch's own name says which frame of which edit at which view; the bytes it would hand over are named by
    //   their own digests. The pose digest is compared here, not inside the name, because a pose can move while the
    //   frame, the view and the edit data all stand still (a real-time preview carries its world's history).
    return viewport_->scene().frame == next.frame && viewport_->scene().instances.size() == next.instances.size() &&
           viewport_->scene().identity == next.identity &&
           viewport_->scene().bone_matrix_sha256 == next.bone_matrix_sha256 &&
           viewport_->scene().camera_matrix_sha256 == next.camera_matrix_sha256 &&
           the_same_bone_overlay(viewport_->scene().bone_overlay, next.bone_overlay);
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
    ledger.last_bone_matrix_rows = records.back().facts.uploaded_bone_matrix_rows;
    ledger.last_bone_matrix_bytes = records.back().facts.uploaded_bone_matrix_bytes;
    ledger.last_morph_weight_bytes = records.back().facts.uploaded_morph_weight_bytes;
    //   叠加层那两格不属于上传记录：它们在每一次绘制里数，所以从那一层自己手上取（与记录无关）。
    const BoneOverlayReading &overlay = viewport_->overlay_reading();
    ledger.overlay_rebuilds = overlay.rebuilds;
    ledger.overlay_capacity_bytes = overlay.capacity_bytes;
    return ledger;
}

void MainWindow::resizeEvent(QResizeEvent *event) {
    QMainWindow::resizeEvent(event);
    place_the_default_divider();
    const ViewportSite site = the_viewport_site();
    pixels_width_ = site.width;
    pixels_height_ = site.height;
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

std::string MainWindow::the_status_cells_text(const session::AppState &state) const {
    return "undo_depth=" + std::to_string(state.undo_depth) + " undo_cursor=" + std::to_string(state.undo_cursor) +
           " physics=" + (state.physics ? "on" : "off") +
           " preview=" + (state.preview.empty() ? std::string("-") : state.preview) +
           " candidate_poses=" + std::to_string(state.candidate_poses);
}

std::string MainWindow::the_help_status_suffix(const session::AppOutcome &outcome) const {
    if (outcome.help_payload.empty())
        return std::string();
    return "; Help -> " + (outcome.help_kind == "about" ? std::string("about") : std::string("usage")) + ":" +
           one_line(outcome.help_payload);
}

void MainWindow::write_the_session_status_line(const session::AppState &state) {
    if (status_ == nullptr)
        return;
    //  这一格的两句话：这一条判词落了没有 — 落了失败的就是"failed: 那句话"，否则说的是"会话现在是什么样"
    //  （只挑那五格，末尾挂着帮助那一份载荷）。两句都取这一扇窗口自己收到的最后一条答案，不另问一处。
    const bool it_failed = the_last_answer_status_ == "refused" || the_last_answer_status_ == "cancelled";
    const std::string text = it_failed ? "failed: " + the_last_answer_message_
                                       : "session:" + the_status_cells_text(state) + status_help_suffix_;
    status_->showMessage(QString::fromUtf8(text.c_str()));
}

QString MainWindow::the_window_title(const session::AppState &state) const {
    QString title = i18n::tr("window.title");
    if (state.dirty)
        title += QString::fromUtf8(" *");
    return title;
}

void MainWindow::the_title_follows_the_save_point(const session::AppState &state) {
    const QString title = the_window_title(state);
    if (title == window_title_)
        return;
    window_title_ = title;
    setWindowTitle(title);
}

void MainWindow::apply_outcome(session::AppOutcome &outcome) {
    //   调用路径上只剩说话：失败判词到 stderr、帮助正文到面板。窗口对会话状态的全部响应在跟上那一处；
    //   这里不碰任何格子，也就不存在"判为假绿的调用先画了一笔"。
    if (!outcome.ok && !outcome.command.empty()) {
        std::fprintf(stderr, "[FAIL] %s\n", outcome.message.c_str());
        std::fflush(stderr);
    }
    //  姿势那一格读的是跟上那一半刚才读回来的那份答案：这一步的调用已经把控件读新了，不必再开一次调用。
    if (the_properties_answer_.properties() != nullptr)
        outcome.pose = the_properties_answer_.properties()->pose;
    //   帮助那一份载荷挂在状态行末尾，它活得与它所在的那一句话一样久：下一个不帮助的判词把它清掉。
    if (outcome.help_payload.empty())
        status_help_suffix_.clear();
    else
        show_help_payload(outcome);
}

void MainWindow::show_help_payload(const session::AppOutcome &outcome) {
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
    //   这里只置状态行末尾那一段：这一行由刷新控件那一处写，这一次调用收尾时它自己会写。
    status_help_suffix_ = the_help_status_suffix(outcome);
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

bool MainWindow::write_the_progress_cell() {
    const OperatorAnswer answer = the_reading_answer(host_, kExportProgressReadingName, kTheWindowSurface);
    const session::AppExportProgressReport *read = answer.export_progress();
    if (read == nullptr) {
        if (progress_ != nullptr)
            progress_->setVisible(false);
        if (progress_cancel_ != nullptr)
            progress_cancel_->setVisible(false);
        if (progress_timer_ != nullptr && progress_timer_->isActive())
            progress_timer_->stop();
        return false;
    }
    const session::AppExportProgressReport reading = *read;
    const long long total = reading.frame_total > 0 ? reading.frame_total : 1;
    ++export_feedback_.polls;
    if (progress_ != nullptr) {
        if (!reading.finished) {
            const long long stride = total > 100 ? total / 100 : 1;
            const bool draw = reading.frame_done <= 1 || reading.frame_done >= total ||
                              reading.frame_done - export_feedback_.last_frame_drawn >= stride;
            if (draw) {
                ++export_feedback_.widget_writes;
                export_feedback_.last_frame_drawn = reading.frame_done;
                progress_->setRange(0, static_cast<int>(total));
                progress_->setValue(static_cast<int>(reading.frame_done));
                progress_->setFormat(i18n::tr("export.progress.format").arg(i18n::tr("export.progress.cancel")));
            }
            progress_->setVisible(true);
            if (progress_cancel_ != nullptr)
                progress_cancel_->setVisible(true);
            if (progress_timer_ != nullptr && !progress_timer_->isActive())
                progress_timer_->start();
        } else {
            ++export_feedback_.widget_writes;
            export_feedback_.last_frame_drawn = reading.frame_done;
            progress_->setRange(0, static_cast<int>(total));
            progress_->setValue(static_cast<int>(reading.frame_done));
            progress_->setFormat(i18n::tr("export.progress.format_done")
                                     .arg(static_cast<qlonglong>(reading.frame_done))
                                     .arg(static_cast<qlonglong>(total))
                                     .arg(export_stage_label(reading))
                                     .arg(i18n::tr("export.progress.cancel")));
            progress_->setVisible(false);
            if (progress_cancel_ != nullptr)
                progress_cancel_->setVisible(false);
            if (progress_timer_ != nullptr && progress_timer_->isActive())
                progress_timer_->stop();
        }
    }
    if (cancel_after_events_ > 0 && !cancel_injected_ &&
        reading.frame_events + reading.stage_events >= cancel_after_events_ && progress_cancel_ != nullptr) {
        cancel_injected_ = true;
        progress_cancel_->click();
    }
    if (export_progress_observer_)
        export_progress_observer_(reading);
    return reading.running();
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

void MainWindow::set_export_progress_observer(std::function<void(const session::AppExportProgressReport &)> observer) {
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

void MainWindow::apply_view_flags(const SwitchCells &panels) {
    bool viewport = false;
    bool timeline = false;
    bool the_panels = false;
    bool console = false;
    if (!panels.the_cell(session::app_panel_name(session::AppPanel::Viewport), &viewport) ||
        !panels.the_cell(session::app_panel_name(session::AppPanel::Timeline), &timeline) ||
        !panels.the_cell(session::app_panel_name(session::AppPanel::Panels), &the_panels) ||
        !panels.the_cell(session::app_panel_name(session::AppPanel::Console), &console))
        return;
    if (viewport_ != nullptr)
        viewport_->setVisible(viewport);
    if (time_view_ != nullptr)
        time_view_->setVisible(timeline);
    if (dock_structure_ != nullptr)
        dock_structure_->setVisible(the_panels);
    if (dock_properties_ != nullptr)
        dock_properties_->setVisible(the_panels);
    if (console_ != nullptr) {
        console_->set_visible(console);
        //  面板开合的这一刻把键盘接到一处确定的地方：打开控制台接到它的输入行，关掉它还给视口。
        //  只在开合那一下做（不是每次结论），否则用户正打字的那个控件会被一次重画抢走焦点。
        if (console != console_was_visible_) {
            if (console && console_->dock() != nullptr) {
                if (QLineEdit *input =
                        console_->dock()->findChild<QLineEdit *>(QString::fromUtf8("mmdm_console_input")))
                    input->setFocus(Qt::OtherFocusReason);
            } else if (viewport_ != nullptr) {
                viewport_->setFocus(Qt::OtherFocusReason);
            }
        }
        console_was_visible_ = console;
    }
}

void MainWindow::refresh_panels(const OperatorAnswer &state_answer, const OperatorAnswer &rows_answer,
                                const OperatorAnswer &properties_answer, bool playing,
                                bool the_time_view_is_this_windows) {
    const session::AppState *state = state_answer.state();
    const session::RowModel *rows = rows_answer.row_model();
    if (state == nullptr || rows == nullptr)
        return;
    if (properties_ != nullptr && properties_answer.properties() != nullptr) {
        //   姿势读的是已经算好的那一份：刷新控件不推世界（properties 那条读数也不会）。
        const session::AppProperties &cells = *properties_answer.properties();
        properties_->refresh(*state, cells.computed, cells.morph, cells.camera);
    }
    if (structure_ != nullptr)
        structure_->refresh(rows_answer, state_answer);
    if (time_view_ != nullptr && the_time_view_is_this_windows)
        time_view_->refresh(*state, *rows, playing);
}

QString i18n_tip_report(const QMainWindow &window, const QString &tag) {
    const auto quoted = [](QString text) {
        text.replace(QLatin1Char('\n'), QLatin1Char('|'));
        text.replace(QLatin1Char('\r'), QLatin1Char('|'));
        return QLatin1Char('"') + text + QLatin1Char('"');
    };
    QStringList lines;
    for (const session::AppAction &spec : session::app_actions()) {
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
    for (const session::AppAction &spec : session::app_actions()) {
        const char *landing = "operator";
        if (spec.landing == session::AppActionLanding::Script)
            landing = "script";
        summary << QString::fromUtf8(landing);
        QStringList args;
        for (const session::AppActionArg &arg : spec.args)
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
    lines.prepend(QString::fromUtf8("[MENU] window menu %1rows=%2 operator=%3 script=%4")
                      .arg(lead)
                      .arg(summary.size())
                      .arg(operators)
                      .arg(scripts));
    return lines.join(QString::fromUtf8("\n"));
}

ActionReport action_report(const QMainWindow &window) {
    ActionReport report;
    QStringList lines;
    for (const session::AppAction &spec : session::app_actions()) {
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
