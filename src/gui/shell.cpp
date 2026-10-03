#include "gui/shell.h"

#include "gui/i18n.h"
#include "gui/timeline_panel.h"
#include "gui/usage_text.h"
#include "gui/viewport.h"

#include <QtCore/QCoreApplication>
#include <QtCore/QElapsedTimer>
#include <QtCore/QEventLoop>
#include <QtCore/QHash>
#include <QtCore/QTimer>
#include <QtCore/QStringList>
#include <QtCore/QThread>
#include <QtGui/QAction>
#include <QtGui/QGuiApplication>
#include <QtGui/QPaintEvent>
#include <QtGui/QResizeEvent>
#include <QtWidgets/QApplication>
#include <QtWidgets/QDockWidget>
#include <QtWidgets/QLabel>
#include <QtWidgets/QLayout>
#include <QtWidgets/QMenu>
#include <QtWidgets/QMenuBar>
#include <QtWidgets/QPlainTextEdit>
#include <QtWidgets/QProgressBar>
#include <QtWidgets/QStatusBar>
#include <QtWidgets/QTreeWidget>
#include <QtWidgets/QTreeWidgetItem>
#include <QtWidgets/QVBoxLayout>
#include <QtWidgets/QWidget>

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

QString export_stage_label(const mmdm::gui::AppExportProgress& event) {
    QString label;
    if (event.stage == "self-consistency") {
        label = QString::fromUtf8("自洽核对");
    } else if (event.stage == "final-check") {
        label = QString::fromUtf8("最终核对");
    } else {
        label = QString::fromUtf8(event.stage.c_str());
    }
    if (event.steps > 0) {
        label += QString::fromUtf8(" 第 %1/%2 轮").arg(event.step).arg(event.steps);
    }
    return label;
}

QMenu* add_menu(QMenuBar* bar, const char* object_name, const QString& title) {
    QMenu* menu = bar->addMenu(title);
    menu->setObjectName(QString::fromUtf8(object_name));
    return menu;
}

// 菜单 / 动作的 key 从它们的**稳定名**长出来（objectName、app_actions() 的 name）：
// 加一个动作只改动作清单一处，而 key 仍然稳定 —— 那个名字本身就是兼容性承诺。
std::string key_suffix(const std::string& object_name, const std::string& prefix) {
    return object_name.rfind(prefix, 0) == 0 ? object_name.substr(prefix.size()) : object_name;
}

QString menu_label(const std::string& object_name) {
    return i18n::tr("menu." + key_suffix(object_name, "mmdm_menu_"));
}

QString action_label(const AppAction& spec) {
    return i18n::tr("action." + key_suffix(spec.name, "mmdm_action_"));
}

// 状态栏那一格永远说得出「现在用的是哪一种语言」；目录没读到时同一格里再补一句点名。
QString language_status_text() {
    QString label = i18n::tr("status.language");
    if (label.contains(QLatin1String("%1"))) label = label.arg(i18n::language_name(i18n::language()));
    const std::string notice = i18n::catalog_notice();
    if (notice.empty()) return label;
    return QString::fromStdString(notice) + QLatin1Char(' ') + label;
}

// 为什么需要这一条：**有 parent ≠ 进了布局**。Qt 会给一个"造出来、挂了 parent、但没人
bool layout_tree_contains(QLayout* layout, const QWidget* widget) {
    if (layout == nullptr) return false;
    for (int i = 0; i < layout->count(); ++i) {
        QLayoutItem* item = layout->itemAt(i);
        if (item == nullptr) continue;
        if (item->widget() == widget) return true;
        if (item->layout() != nullptr && layout_tree_contains(item->layout(), widget)) return true;
    }
    return false;
}

bool window_zero_viewport() {
    const char* text = std::getenv("MMDM_WINDOW_ZERO_VIEWPORT");
    return text != nullptr && *text != '\0' && std::string(text) != "0";
}

bool managed_by_parent_layout(const QWidget* widget) {
    const QWidget* parent = widget->parentWidget();
    if (parent == nullptr || parent->layout() == nullptr) return true;   // 没有布局就没什么可判的
    return layout_tree_contains(parent->layout(), widget);
}

struct Check {
    bool ok = false;
    QString line;
};

QString failure(const QString& name, const QString& what, const QString& why) {
    return QString::fromUtf8("[FAIL]   %1 [%2]: %3").arg(name, what, why);
}

Check check_key_widget(const QMainWindow& window, const KeyWidget& key) {
    Check check;
    const QString name = QString::fromUtf8(key.name);
    const QString what = QString::fromUtf8(key.what);
    QObject* found = window.findChild<QObject*>(name);
    if (found == nullptr) {
        check.line = failure(name, what,
                             QString::fromUtf8("按 objectName 找不到这个控件"
                                               "（findChild 返回 null：被删了 / 被改名了 / "
                                               "没挂到窗口这棵树上？）"));
        return check;
    }
    if (key.kind == KeyKind::Node) {
        if (QMenuBar* bar = qobject_cast<QMenuBar*>(found)) {
            if (bar->actions().isEmpty()) {
                check.line = failure(name, what, QString::fromUtf8("菜单栏上一个菜单都没有"));
                return check;
            }
            check.ok = true;
            check.line = QString::fromUtf8("[OK]   %1 [%2]: found=1 menus=%3")
                             .arg(name, what).arg(bar->actions().size());
            return check;
        }
        QMenu* menu = qobject_cast<QMenu*>(found);
        if (menu == nullptr) {
            check.line = failure(name, what,
                                 QString::fromUtf8("有同名对象，但它既不是 QMenuBar 也不是 QMenu"));
            return check;
        }
        if (menu->actions().isEmpty()) {
            check.line = failure(name, what,
                                 QString::fromUtf8("菜单是空的（0 个菜单项）—— objectName 在，但没有任何内容"));
            return check;
        }
        check.ok = true;
        check.line = QString::fromUtf8("[OK]   %1 [%2]: found=1 actions=%3")
                         .arg(name, what).arg(menu->actions().size());
        return check;
    }
    QWidget* widget = qobject_cast<QWidget*>(found);
    if (widget == nullptr) {
        check.line = failure(name, what, QString::fromUtf8("有同名对象，但它不是 QWidget"));
        return check;
    }
    if (!widget->isVisible()) {
        check.line = failure(name, what,
                             QString::fromUtf8("控件在树上但**不可见**（show() 没带上它 / 它被 hide 了？）"));
        return check;
    }
    if (widget->width() <= 0 || widget->height() <= 0) {
        check.line = failure(name, what,
                             QString::fromUtf8("尺寸 %1x%2（要求非零：布局没把它放进去？）")
                                 .arg(widget->width()).arg(widget->height()));
        return check;
    }
    if (!managed_by_parent_layout(widget)) {
        check.line = failure(name, what,
                             QString::fromUtf8("不在父控件的布局里（有 parent ≠ 进了布局："
                                               "Qt 会给这种子控件一个默认几何，看起来又有尺寸又可见，"
                                               "但真窗口里它不在该在的位置上）"));
        return check;
    }
    check.ok = true;
    check.line = QString::fromUtf8("[OK]   %1 [%2]: visible=1 size=%3x%4")
                     .arg(name, what).arg(widget->width()).arg(widget->height());
    return check;
}

}  // namespace

const QVector<KeyWidget>& key_widgets() {
    static const QVector<KeyWidget> keys = {
        {"mmdm_menubar", KeyKind::Node, "菜单栏"},
        {"mmdm_menu_file", KeyKind::Node, "File 菜单"},
        {"mmdm_menu_edit", KeyKind::Node, "Edit 菜单"},
        {"mmdm_menu_view", KeyKind::Node, "View 菜单"},
        {"mmdm_menu_help", KeyKind::Node, "Help 菜单（票面要求：必须有帮助菜单）"},
        {"mmdm_central", KeyKind::Widget, "中央区"},
        {"mmdm_viewport", KeyKind::Widget, "视口占位"},
        {"mmdm_timeline", KeyKind::Widget, "时间轴（票 15：帧号/时刻/擦洗/播放）"},
        {"mmdm_dock_outliner", KeyKind::Widget, "面板：大纲（dock）"},
        {"mmdm_outliner_tree", KeyKind::Widget, "面板内容：大纲树"},
        {"mmdm_dock_properties", KeyKind::Widget, "面板：属性（dock）"},
        {"mmdm_properties_body", KeyKind::Widget, "面板内容：属性体"},
        {"mmdm_statusbar", KeyKind::Widget, "状态栏"},
    };
    return keys;
}

MainWindow::MainWindow(QWidget* parent) : QMainWindow(parent) {
    setObjectName(QString::fromUtf8("mmdm_main_window"));
    setWindowTitle(i18n::tr("window.title"));
    resize(1280, 800);

    build_menus();

    QWidget* central = new QWidget(this);
    central->setObjectName(QString::fromUtf8("mmdm_central"));
    QVBoxLayout* central_layout = new QVBoxLayout(central);
    central_layout->setContentsMargins(0, 0, 0, 0);
    central_layout->setSpacing(0);

    Viewport* viewport = new Viewport(central);
    viewport->setObjectName(QString::fromUtf8("mmdm_viewport"));
    viewport->setMinimumSize(64, 64);
    central_layout->addWidget(viewport, 1);
    viewport_ = viewport;

    TimelinePanel* timeline = new TimelinePanel(central);
    timeline->setObjectName(QString::fromUtf8("mmdm_timeline"));
    timeline->set_scrub_callback([this](int) { sync_viewport_to_session(); });
    //      投递没进 handler 时**不静默退回** —— 控件把它记成 delivery_failures，探针的 [NAV] 行印出来
    viewport->set_view_navigation_callback(
        [this](const ViewNavigationEvent& event) { return this->navigate_view(event); });
    viewport->set_gizmo_mouse_delivery(QGuiApplication::platformName() == QString::fromUtf8("offscreen")
                                           ? Viewport::GizmoMouseDelivery::Direct
                                           : Viewport::GizmoMouseDelivery::QtEvent);
    central_layout->addWidget(timeline, 0);
    timeline_ = timeline;
    setCentralWidget(central);

    QDockWidget* outliner = new QDockWidget(i18n::tr("dock.outliner"), this);
    outliner->setObjectName(QString::fromUtf8("mmdm_dock_outliner"));
    QTreeWidget* tree = new QTreeWidget(outliner);
    tree->setObjectName(QString::fromUtf8("mmdm_outliner_tree"));
    tree->setHeaderLabels({i18n::tr("outliner.column.object"), i18n::tr("outliner.column.type")});
    outliner->setWidget(tree);
    addDockWidget(Qt::LeftDockWidgetArea, outliner);
    dock_outliner_ = outliner;
    outliner_tree_ = tree;
    outliner_.reset(new OutlinerPanel(tree));
    outliner_->set_row_callback([this](int bone) {
        sync_viewport_size();   // 命令之前先把真控件的像素交给会话（装配的输入）
        last_outcome_ = bone < 0 ? session_.select_model(std::string("mmdm_outliner_tree"))
                                 : session_.select_bone(bone, std::string("mmdm_outliner_tree"));
        apply_outcome(last_outcome_);
    });

    QDockWidget* properties = new QDockWidget(i18n::tr("dock.properties"), this);
    properties->setObjectName(QString::fromUtf8("mmdm_dock_properties"));
    QWidget* body = new QWidget(properties);
    body->setObjectName(QString::fromUtf8("mmdm_properties_body"));
    properties->setWidget(body);
    addDockWidget(Qt::RightDockWidgetArea, properties);
    dock_properties_ = properties;
    properties_.reset(new PropertiesPanel(body));
    properties_->set_edit_callback([this](const std::string& component, double value) {
        sync_viewport_size();   // 命令之前先把真控件的像素交给会话（装配的输入）
        last_outcome_ = session_.edit_pose(component, value, std::string("mmdm_properties_body"));
        apply_outcome(last_outcome_);
    });

    QStatusBar* status = statusBar();
    status->setObjectName(QString::fromUtf8("mmdm_statusbar"));
    status_ = status;

    QLabel* language = new QLabel(status);
    language->setObjectName(QString::fromUtf8("mmdm_statusbar_language"));
    status->addPermanentWidget(language);
    status_language_ = language;

    QDockWidget* help_dock = new QDockWidget(i18n::tr("dock.help"), this);
    help_dock->setObjectName(QString::fromUtf8("mmdm_dock_help"));
    QPlainTextEdit* help_text = new QPlainTextEdit(help_dock);
    help_text->setObjectName(QString::fromUtf8("mmdm_help_text"));
    help_text->setReadOnly(true);
    help_dock->setWidget(help_text);
    addDockWidget(Qt::BottomDockWidgetArea, help_dock);
    dock_help_ = help_dock;
    help_text_ = help_text;
    help_dock->hide();

    {
        QProgressBar* progress = new QProgressBar(status);
        progress->setObjectName(QString::fromUtf8("mmdm_progress"));
        progress->setRange(0, 1);
        progress->setValue(0);
        progress->setTextVisible(true);
        progress->setFormat(QString::fromUtf8("导出烘焙 VMD：%v/%m 帧（本票不提供取消）"));
        progress->setToolTip(QString::fromUtf8("导出烘焙 VMD 的进度：帧烘完之后还有一步自洽核对"
                                               "（那一步的百分比是**未知**的，所以它只报名字）；"
                                               "★ 本票**不提供取消** ★ —— 已经开始的那一次会跑完"));
        progress->setMinimumWidth(240);
        progress->setVisible(false);
        status->addPermanentWidget(progress);
        progress_ = progress;
    }
    {
        const char* env = std::getenv("MMDM_EXPORT_PROGRESS");
        export_progress_mode_ = (env == nullptr || *env == '\0') ? std::string("on") : std::string(env);
        if (export_progress_mode_ != "off") {
            session_.set_export_progress_callback(
                [this](const AppExportProgress& event) { this->on_export_progress(event); });
            export_feedback_.wired = true;
        }
        export_feedback_.mode = export_progress_mode_;
    }
    session_.set_event_loop_pump([]() {
        //   ★ 为什么不直接 processEvents(AllEvents, 5ms)：实测它**不保证**等满 —— 无事件可处理时它
        QEventLoop loop;
        QTimer::singleShot(kExportPumpMillis, &loop, &QEventLoop::quit);
        loop.exec();
    });

    apply_outcome(AppOutcome{});
    language_hook_ = i18n::on_language_changed([this] { this->retranslate_ui(); });
    retranslate_ui();
}

MainWindow::~MainWindow() {
    i18n::forget_language_hook(language_hook_);
}

// 窗口标题、菜单标题、动作文本、面板标题、树表头、状态栏那一格都是 Qt 自己管的：
// 建好之后要改语言，只能把它们逐个重新写一遍 —— 这一遍就是「改语言不用重启」的全部。
void MainWindow::retranslate_ui() {
    setWindowTitle(i18n::tr("window.title"));
    if (QMenuBar* bar = menuBar(); bar != nullptr) {
        for (QAction* menu_action : bar->actions()) {
            if (QMenu* menu = menu_action->menu(); menu != nullptr) {
                menu->setTitle(menu_label(menu->objectName().toStdString()));
            }
        }
    }
    for (const AppAction& spec : app_actions()) {
        if (QAction* action = findChild<QAction*>(QString::fromUtf8(spec.name))) {
            action->setText(action_label(spec));
        }
    }
    if (dock_outliner_ != nullptr) dock_outliner_->setWindowTitle(i18n::tr("dock.outliner"));
    if (dock_properties_ != nullptr) dock_properties_->setWindowTitle(i18n::tr("dock.properties"));
    if (dock_help_ != nullptr) dock_help_->setWindowTitle(i18n::tr("dock.help"));
    if (outliner_tree_ != nullptr) {
        outliner_tree_->setHeaderLabels(
            {i18n::tr("outliner.column.object"), i18n::tr("outliner.column.type")});
    }
    if (status_language_ != nullptr) status_language_->setText(language_status_text());
}

void MainWindow::build_menus() {
    QMenuBar* bar = menuBar();
    bar->setObjectName(QString::fromUtf8("mmdm_menubar"));
    QHash<QString, QMenu*> menus;
    menus.insert(QString::fromUtf8("mmdm_menu_file"), add_menu(bar, "mmdm_menu_file", menu_label("mmdm_menu_file")));
    menus.insert(QString::fromUtf8("mmdm_menu_edit"), add_menu(bar, "mmdm_menu_edit", menu_label("mmdm_menu_edit")));
    menus.insert(QString::fromUtf8("mmdm_menu_view"), add_menu(bar, "mmdm_menu_view", menu_label("mmdm_menu_view")));
    menus.insert(QString::fromUtf8("mmdm_menu_help"), add_menu(bar, "mmdm_menu_help", menu_label("mmdm_menu_help")));

    for (const AppAction& spec : app_actions()) {
        QMenu* menu = menus.value(QString::fromUtf8(spec.menu), nullptr);
        if (menu == nullptr) {
            continue;
        }
        if (spec.separator_before) menu->addSeparator();
        QAction* action = menu->addAction(action_label(spec));
        action->setObjectName(QString::fromUtf8(spec.name));
        action->setStatusTip(QString::fromUtf8(spec.what));
        if (std::string(spec.command) == "toggle_physics") action->setCheckable(true);
        const QString name = action->objectName();
        QObject::connect(action, &QAction::triggered, this, [this, name]() {
            this->run_named_action(name);
        });
    }
}

void MainWindow::run_named_action(const QString& name) {
    sync_viewport_size();   // 命令之前先把真控件的像素交给会话（装配的输入）
    const AppAction* spec = find_app_action(name.toStdString());
    if (spec == nullptr) {
        // 走不到这里（每个 QAction 都是从清单里建的）；走不到也要**点名**，不许静默。
        AppOutcome missing;
        missing.action = name.toStdString();
        missing.command = name.toStdString();
        missing.status = "refused";
        missing.message = "菜单动作 " + name.toStdString() + " 不在动作清单（app_actions()）里";
        missing.log_line = "[FAIL] app-session " + missing.message;
        last_outcome_ = missing;
        apply_outcome(last_outcome_);
        return;
    }
    last_outcome_ = session_.trigger_action(*spec);
    apply_outcome(last_outcome_);
    if (last_outcome_.command == "quit") qApp->quit();
}

const AppOutcome& MainWindow::run_window_op(const WindowOp& op) {
    sync_viewport_size();
    if (op.kind == WindowOpKind::Trigger) {
        if (QAction* action = findChild<QAction*>(QString::fromUtf8(op.name.c_str()))) {
            action->trigger();
        }
        return last_outcome_;
    }
    AppOutcome outcome;
    switch (op.kind) {
        case WindowOpKind::OpenModel: outcome = session_.open_model(op.path); break;
        case WindowOpKind::OpenMotion: outcome = session_.open_motion(op.path); break;
        case WindowOpKind::OpenProject: outcome = session_.open_project(op.path); break;
        case WindowOpKind::SaveProject: outcome = session_.save_project(op.path); break;
        case WindowOpKind::ExportBakedVmd: outcome = session_.export_baked_vmd(op.path); break;
        case WindowOpKind::DumpBones: outcome = session_.dump_bones(op.path); break;
        case WindowOpKind::SetFrame: outcome = session_.set_frame(op.frame); break;
        case WindowOpKind::Undo: outcome = session_.undo(); break;
        case WindowOpKind::Redo: outcome = session_.redo(); break;
        case WindowOpKind::SelectBone: outcome = session_.select_bone(op.bone); break;
        case WindowOpKind::Assemble: outcome = session_.assemble_viewport_command(); break;
        case WindowOpKind::Play: {
            if (timeline_ == nullptr) {
                outcome = session_.refuse("playback_ticks", "mmdm_timeline",
                                          "播放：这个窗口里没有时间轴控件（骨架里 mmdm_timeline 不见了）——"
                                          "没有东西可以推");
                break;
            }
            const int from = timeline_->frame();
            timeline_->play();
            for (int k = 0; k < op.count; k++) timeline_->tick();
            timeline_->pause();
            outcome = session_.note_playback(op.count, from, timeline_->frame(),
                                             session_.state().frame);
            break;
        }
        case WindowOpKind::ViewportLedger: {
            const ViewportLedger ledger = viewport_ledger();
            outcome = session_.viewport_ledger(ledger.uploads, ledger.first_fingerprint,
                                               ledger.last_fingerprint, ledger.last_scene_frame,
                                               ledger.last_vertex_bytes);
            break;
        }
        case WindowOpKind::Orbit: outcome = session_.orbit_view(op.dx, op.dy); break;
        case WindowOpKind::Pan: outcome = session_.pan_view(op.dx, op.dy); break;
        case WindowOpKind::Zoom: outcome = session_.zoom_view(op.steps); break;
        case WindowOpKind::AlignCamera: outcome = session_.align_camera(); break;
        case WindowOpKind::PixelOf: outcome = session_.pixel_of(op.bone); break;
        case WindowOpKind::ViewMouse: {
            if (viewport_ == nullptr) {
                outcome = session_.refuse("view_navigation", "mmdm_viewport",
                                          "视图导航：这个窗口里没有视口控件（骨架里 mmdm_viewport 不见了）"
                                          "—— 没有地方可点");
                break;
            }
            const int before = viewport_->view_navigation_events().events;
            viewport_->deliver_view_mouse(op.view_mouse);
            if (viewport_->view_navigation_events().events == before) {
                std::string failure = viewport_->view_navigation_events().last_failure;
                if (failure.empty()) {
                    failure = "视口控件没有把这一次鼠标事件交出去（" +
                              std::string(view_pointer_phase_name(op.view_mouse.phase)) + ":" +
                              std::string(view_pointer_button_name(op.view_mouse.button)) +
                              "）：没有接线（set_view_navigation_callback）？或者这一次 move 不在一次"
                              "拖拽里（一次拖拽要从 press 开始）";
                }
                outcome = session_.refuse("view_navigation", "mmdm_viewport", failure);
                break;
            }
            return last_outcome_;   // 结论由控件那条线（回调 -> 命令 -> apply_outcome）产生
        }
        case WindowOpKind::Pick: outcome = session_.pick(op.px, op.py); break;
        case WindowOpKind::KeyPose: outcome = session_.keypose(op.name, op.frame); break;
        case WindowOpKind::Mouse: outcome = session_.mouse_op(op.gizmo); break;
        case WindowOpKind::Pose: {
            if (properties_ != nullptr) properties_->commit_field(op.component, op.value);
            return last_outcome_;   // 结论 = 控件那条线里那条命令的结论
        }
        case WindowOpKind::OutlineRow: {
            if (outliner_ != nullptr && outliner_->activate_row(op.row)) return last_outcome_;
            const int rows = outliner_ != nullptr ? outliner_->rows_in_widget() : 0;
            last_outcome_ = session_.refuse(
                "outline", "mmdm_outliner_tree",
                "大纲第 " + std::to_string(op.row) + " 行**不存在**（活控件里现在有 " + std::to_string(rows) +
                    " 行；第 0 行是模型、第 r 行是骨 r-1，会话里的骨数 " +
                    std::to_string(session_.state().bones) + "）—— 点一行要落在真的那一行上");
            apply_outcome(last_outcome_);
            return last_outcome_;
        }
        case WindowOpKind::Trigger: break;   // 上面已经返回
    }
    last_outcome_ = std::move(outcome);
    apply_outcome(last_outcome_);
    return last_outcome_;
}

bool MainWindow::navigate_view(const ViewNavigationEvent& event) {
    sync_viewport_size();
    last_outcome_ = session_.navigate_view(event, std::string("mmdm_viewport"));
    apply_outcome(last_outcome_);
    return last_outcome_.view_nav.handled;
}

void MainWindow::sync_viewport_size() {
    if (viewport_ == nullptr) return;
    if (window_zero_viewport()) {
        static bool warned = false;
        if (!warned) {
            warned = true;
            std::fprintf(stderr,
                         "[WARN] $MMDM_WINDOW_ZERO_VIEWPORT=1 已注入：sync_viewport_size() 交出去的是 "
                         "0x0（视口控件的真几何被故意丢掉）—— 这是**测试注入**，不是正常路径；"
                         "装配 / 拾取 / --window-shot 都该**点名拒绝**。\n");
            std::fflush(stderr);
        }
        session_.set_viewport_size(0, 0);
        return;
    }
    session_.set_viewport_size(viewport_->width(), viewport_->height());
}

void MainWindow::sync_viewport_to_session() {
    sync_viewport_size();
    if (viewport_ == nullptr) return;
    const AppSession::AppViewport assembly = session_.assemble_viewport();
    viewport_->set_scene(assembly.ok ? assembly.scene : ViewportScene{});
    if (status_ != nullptr && session_.has_session()) {
        status_->showMessage(QString::fromUtf8(("会话：" + session_.state_text()).c_str()));
    }
    refresh_panels();
}

bool MainWindow::flush_viewport_uploads(int timeout_ms) {
    if (viewport_ == nullptr) return false;
    if (!viewport_->scene_dirty()) return true;
    QElapsedTimer timer;
    timer.start();
    while (timer.elapsed() < timeout_ms) {
        QApplication::processEvents(QEventLoop::AllEvents, 50);
        if (!viewport_->scene_dirty()) return true;
        viewport_->update();
        QThread::msleep(5);
    }
    return !viewport_->scene_dirty();
}

bool MainWindow::wait_for_viewport_frames(int timeout_ms) {
    if (viewport_ == nullptr) return false;
    QElapsedTimer timer;
    timer.start();
    while (timer.elapsed() < timeout_ms) {
        QApplication::processEvents(QEventLoop::AllEvents, 50);
        if (viewport_->report().attempted && viewport_->report().frames >= 1) return true;
        viewport_->update();
        QThread::msleep(5);
    }
    return viewport_->report().attempted && viewport_->report().frames >= 1;
}

MainWindow::ViewportLedger MainWindow::viewport_ledger() const {
    ViewportLedger ledger;
    if (viewport_ == nullptr) return ledger;
    const std::vector<Viewport::UploadRecord>& records = viewport_->uploads();
    ledger.uploads = records.size();
    if (records.empty()) return ledger;
    ledger.first_fingerprint = records.front().fingerprint;
    ledger.last_fingerprint = records.back().fingerprint;
    ledger.last_scene_frame = records.back().frame;
    ledger.last_vertex_bytes = records.back().vertex_bytes;
    return ledger;
}

void MainWindow::resizeEvent(QResizeEvent* event) {
    QMainWindow::resizeEvent(event);
    sync_viewport_size();
}

void MainWindow::apply_outcome(const AppOutcome& outcome) {
    if (status_ != nullptr) {
        if (outcome.ok) {
            std::string text = "会话：" + session_.state_text();
            if (!outcome.product_summary.empty()) text += "；" + outcome.product_summary;
            if (!outcome.help_payload.empty()) {
                text += "；Help → " + (outcome.help_kind == "about" ? std::string("关于") : std::string("用法")) +
                        "：" + one_line(outcome.help_payload);
            }
            status_->showMessage(QString::fromUtf8(text.c_str()));
        } else if (!outcome.command.empty()) {
            const std::string text = "失败：" + outcome.message;
            status_->showMessage(QString::fromUtf8(text.c_str()));
            std::fprintf(stderr, "[FAIL] %s\n", outcome.message.c_str());
            std::fflush(stderr);
        }
    }
    if (timeline_ != nullptr) {
        if (TimelineSession* live = session_.timeline_session()) {
            const AppState state = session_.state();
            const int initial = state.frame >= 0 ? state.frame : state.start_frame;
            timeline_->attach_session(live, state.start_frame, state.end_frame, initial);
        } else {
            timeline_->detach_session();
        }
    }
    if (viewport_ != nullptr) {
        const ViewportScene next = outcome.upload_ok ? outcome.upload_scene : ViewportScene{};
        // 为什么：set_scene() 会标脏 ⇒ 下一次 render 重建一整批 GPU 缓冲。每一条命令都来一次的话，
        const bool same = !viewport_->scene_dirty() &&
                          viewport_->scene().frame == next.frame &&
                          viewport_->scene().instances.size() == next.instances.size() &&
                          viewport_->scene().fingerprint == next.fingerprint &&
                          viewport_->scene().camera_matrix_sha256 == next.camera_matrix_sha256;
        if (!same) viewport_->set_scene(next);
    }
    apply_view_flags(outcome.views);
    if (QAction* physics = findChild<QAction*>(QString::fromUtf8("mmdm_action_view_physics"))) {
        physics->setChecked(session_.physics().stepper);
    }
    if (progress_ != nullptr && !session_.export_in_progress()) progress_->setVisible(false);
    show_help_payload(outcome);
    refresh_panels();
}

void MainWindow::show_help_payload(const AppOutcome& outcome) {
    if (outcome.help_payload.empty()) return;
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
    help_display_.panel_found = help_text_ != nullptr &&
                                findChild<QPlainTextEdit*>(QString::fromUtf8("mmdm_help_text")) != nullptr;
    help_display_.panel_visible = dock_help_ != nullptr && dock_help_->isVisible();
}

MainWindow::HelpDisplayReport MainWindow::help_display_report() const {
    HelpDisplayReport report = help_display_;
    report.panel_found = help_text_ != nullptr &&
                         findChild<QPlainTextEdit*>(QString::fromUtf8("mmdm_help_text")) != nullptr;
    report.panel_visible = dock_help_ != nullptr && dock_help_->isVisible();
    return report;
}

QString MainWindow::help_panel_text() const {
    QPlainTextEdit* edit = findChild<QPlainTextEdit*>(QString::fromUtf8("mmdm_help_text"));
    return edit != nullptr ? edit->toPlainText() : QString();
}

void MainWindow::on_export_progress(const AppExportProgress& event) {
    ++export_feedback_.callbacks;
    if (export_progress_mode_ == "throw" && export_feedback_.callbacks == 5) {
        ++export_feedback_.thrown;
        throw std::runtime_error("进度回调故意抛异常（$MMDM_EXPORT_PROGRESS=throw）：第 5 条进度事件");
    }
    if (progress_ != nullptr) {
        if (event.frame_kind) {
            //   为什么：实测每一次 setValue/setFormat（文本变了 ⇒ 状态栏重新布局）≈1ms ——
            const long long stride = event.total > 100 ? event.total / 100 : 1;
            const bool draw = event.done <= 1 || event.done >= event.total ||
                              event.done - export_feedback_.last_frame_drawn >= stride;
            if (draw) {
                ++export_feedback_.widget_writes;
                export_feedback_.last_frame_drawn = event.done;
                progress_->setRange(0, event.total > 0 ? static_cast<int>(event.total) : 1);
                progress_->setValue(static_cast<int>(event.done));
                progress_->setFormat(QString::fromUtf8("导出烘焙 VMD：%v/%m 帧（本票不提供取消）"));
            }
            progress_->setVisible(true);
        } else {
            ++export_feedback_.widget_writes;
            progress_->setFormat(QString::fromUtf8("导出烘焙 VMD：%1/%2 帧已烘完 · %3（本票不提供取消）")
                                     .arg(progress_->value())
                                     .arg(progress_->maximum())
                                     .arg(export_stage_label(event)));
            progress_->setVisible(true);
        }
    }
    if (export_progress_observer_) export_progress_observer_(event);   // 探针那一份（同一条事件）
}

void MainWindow::set_export_progress_observer(std::function<void(const AppExportProgress&)> observer) {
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

void MainWindow::apply_view_flags(const AppViewFlags& flags) {
    if (viewport_ != nullptr) viewport_->setVisible(flags.viewport);
    if (timeline_ != nullptr) timeline_->setVisible(flags.timeline);
    if (dock_outliner_ != nullptr) dock_outliner_->setVisible(flags.panels);
    if (dock_properties_ != nullptr) dock_properties_->setVisible(flags.panels);
}

void MainWindow::refresh_panels() {
    if (properties_ != nullptr) properties_->refresh(session_);
    if (outliner_ != nullptr) outliner_->refresh(session_);
}

QString menu_titles(const QMainWindow& window) {
    const QMenuBar* bar = window.menuBar();
    if (bar == nullptr) return QString();
    QStringList titles;
    for (QAction* action : bar->actions()) {
        if (action->menu() == nullptr) continue;   // 非菜单项（理论上不会有）不算标题
        QString title = action->text();
        title.remove(QLatin1Char('&'));            // 助记符不属于标题
        titles << title;
    }
    return titles.join(QLatin1Char(','));
}

// 探针读数：现在用的是哪一种语言、目录读到了没有、窗口上**真的**印着的那几句。
// 它报的是活控件的文本，不是目录的内容 —— 所以它能抓住「代码取到的 key 与目录对不上」。
QString i18n_report(const QMainWindow& window) {
    const i18n::Catalog& catalog = i18n::catalog();
    QStringList action_labels;
    for (const AppAction& spec : app_actions()) {
        if (const QAction* action = window.findChild<QAction*>(QString::fromUtf8(spec.name))) {
            action_labels << action->text();
        }
    }
    const auto dock_title = [&window](const char* name) {
        const QDockWidget* dock = window.findChild<QDockWidget*>(QString::fromUtf8(name));
        return dock != nullptr ? dock->windowTitle() : QString::fromUtf8("-");
    };
    QStringList docks;
    docks << dock_title("mmdm_dock_outliner") << dock_title("mmdm_dock_properties")
          << dock_title("mmdm_dock_help");
    const QLabel* language = window.findChild<QLabel*>(QString::fromUtf8("mmdm_statusbar_language"));
    const QString status_label = language != nullptr ? language->text() : QString::fromUtf8("-");
    return QString::fromUtf8(
               "[I18N] window i18n: language=%1 requested=%2 locale=%3 fallback='%4' catalog=%5 "
               "entries=%6 skipped=%7 notice='%8' window_title='%9' menu_titles='%10' docks='%11' "
               "status_label='%12' action_labels='%13'")
        .arg(QString::fromUtf8(i18n::language_code(i18n::language())))
        .arg(QString::fromStdString(i18n::language_request()))
        .arg(QString::fromStdString(i18n::system_locale()))
        .arg(QString::fromStdString(i18n::language_fallback()))
        .arg(QString::fromUtf8(catalog.loaded ? "loaded" : "missing"))
        .arg(QString::number(static_cast<qulonglong>(catalog.entries)))
        .arg(QString::number(static_cast<qulonglong>(catalog.skipped)))
        .arg(QString::fromStdString(i18n::catalog_notice()))
        .arg(window.windowTitle())
        .arg(menu_titles(window))
        .arg(docks.join(QLatin1Char('|')))
        .arg(status_label)
        .arg(action_labels.join(QLatin1Char('|')));
}

QString widget_dump(const QMainWindow& window) {
    QStringList lines;
    for (const KeyWidget& key : key_widgets()) {
        const Check check = check_key_widget(window, key);
        if (check.ok) lines << check.line;
    }
    return lines.join(QString::fromUtf8("\n"));
}

QString smoke_report(const QMainWindow& window) {
    QStringList failures;
    for (const KeyWidget& key : key_widgets()) {
        const Check check = check_key_widget(window, key);
        if (!check.ok) failures << check.line;
    }
    if (failures.isEmpty()) return QString();
    return QString::fromUtf8(
               "[FAIL] gui smoke: %1/%2 个关键控件没通过（只按 objectName 找，清单在 "
               "src/gui/shell.cpp 的 key_widgets()）:\n")
               .arg(failures.size()).arg(key_widgets().size())
           + failures.join(QString::fromUtf8("\n"));
}

ActionReport action_report(const QMainWindow& window) {
    ActionReport report;
    QStringList lines;
    for (const AppAction& spec : app_actions()) {
        const QString name = QString::fromUtf8(spec.name);
        QStringList fields;
        fields << QString::fromUtf8("window action %1").arg(name);
        QAction* action = window.findChild<QAction*>(name);
        QMenu* menu = window.findChild<QMenu*>(QString::fromUtf8(spec.menu));
        if (action == nullptr) {
            fields << QString::fromUtf8("found=0");
            lines << QString::fromUtf8("[FAIL] ") + fields.join(QLatin1Char(' ')) +
                         QString::fromUtf8("：按 objectName 找不到这个菜单项（被删了 / 被改名了 / "
                                           "没挂到窗口这棵树上？动作清单是 app_actions()）");
            ++report.missing;
            continue;
        }
        if (menu == nullptr || !menu->actions().contains(action)) {
            fields << QString::fromUtf8("found=1");
            fields << QString::fromUtf8("objectName=%1").arg(action->objectName());
            lines << QString::fromUtf8("[FAIL] ") + fields.join(QLatin1Char(' ')) +
                         QString::fromUtf8("：这个菜单项不在清单说的那个菜单（%1）里 —— "
                                           "用户点的位置不对").arg(QString::fromUtf8(spec.menu));
            ++report.missing;
            continue;
        }
        fields << QString::fromUtf8("found=1");
        fields << QString::fromUtf8("objectName=%1").arg(action->objectName());
        fields << QString::fromUtf8("menu=%1").arg(menu->objectName());
        fields << QString::fromUtf8("command=%1").arg(QString::fromUtf8(spec.command));
        fields << QString::fromUtf8("ticket=%1").arg(spec.ticket);
        fields << QString::fromUtf8("label=%1").arg(QString::fromUtf8(spec.label));
        lines << QString::fromUtf8("[OK]   ") + fields.join(QLatin1Char(' '));
    }
    report.ok = report.missing == 0;
    report.lines = lines.join(QString::fromUtf8("\n")).toStdString();
    return report;
}

}  // namespace gui
}  // namespace mmdm
