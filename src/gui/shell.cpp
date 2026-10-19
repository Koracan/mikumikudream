#include "gui/shell.h"

#include "gui/i18n.h"
#include "cpu_render/renderer.h"   // 这一版程序有哪些渲染器（名字的唯一拼法）
#include "session/phase_ledger.h"   // 常驻那一拍"交给窗口"那一段的计时（唯一那份计时帮手）
#include "gui/session_executor.h"
#include "gui/timeline_panel.h"
#include "gui/usage_text.h"
#include "gui/viewport.h"
#include "gui/viewport_rhi.h"   // rhi_can_arrive()：这个平台真的画得出来（"有真窗口 ⇒ 实时预览"那一句的另一半）
#include "io/json_writer.h"   // live_widgets_json()：那几格读数按 JSON 交出去（唯一一份拼 JSON 的实现）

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

// 大纲两列的定宽（理由见构造函数里那一句）：列宽不由表头文案定。
constexpr int kOutlinerNameWidth = 150;
constexpr int kOutlinerKindWidth = 100;

QString export_stage_label(const mmdm::gui::AppExportProgress& event) {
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

QMenu* add_menu(QMenuBar* bar, const char* object_name, const QString& title) {
    QMenu* menu = bar->addMenu(title);
    menu->setObjectName(QString::fromUtf8(object_name));
    return menu;
}

// 菜单标题的 key 从 objectName 长出来（动作那一族在 i18n 里：渲染、报告与打包器共用一份查表）。
QString menu_label(const std::string& object_name) {
    const std::string prefix = "mmdm_menu_";
    const std::string suffix = object_name.rfind(prefix, 0) == 0 ? object_name.substr(prefix.size())
                                                                : object_name;
    return i18n::tr("menu." + suffix);
}

//   两条测试注入（不是产品行为，缺省都不存在 ⇒ 与从前逐字相同）：
//     · $MMDM_VIEWPORT_IGNORE_GEOMETRY=1 —— 控件自己那一对像素变了也不重新装配（修复之前那条路）；
//     · $MMDM_WINDOW_PANE_STEP=<px>      —— 第一批字节交上去之后，把大纲那条分隔线推开 <px>
//       （用户拖那条线做的是同一件事）：于是"控件自己那一对像素"在装配**之后**变了。
//   两个合起来就是那条反证臂：把"像素变了"这件事造出来，再让产品不去理它 ⇒ 判据必须红。
bool pixel_moves_are_ignored() {
    const QString text = qEnvironmentVariable("MMDM_VIEWPORT_IGNORE_GEOMETRY");
    return text == QString::fromUtf8("1");
}

int pane_step_pixels() {
    bool ok = false;
    const int pixels = qEnvironmentVariable("MMDM_WINDOW_PANE_STEP").toInt(&ok);
    return ok && pixels > 0 ? pixels : 0;
}

//   一个数写成**参数文本**：要逐位往返（读回来必须是同一个 double），所以用 to_chars 那个最短且
//   无损的写法 —— 结论里印数的 %.9g 是**读数**的写法，不是交出去的那个值的写法。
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
    if (wanted.dx) params["dx"] = parameter_number_text(dx);
    if (wanted.dy) params["dy"] = parameter_number_text(dy);
    if (wanted.steps) params["steps"] = std::to_string(steps);
    return params;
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
                             QString::fromUtf8("cannot find this widget by objectName"
                             " (findChild returned null: it was deleted / it was renamed / "
                                               "it is not attached to the window tree?)"));
        return check;
    }
    if (key.kind == KeyKind::Node) {
        if (QMenuBar* bar = qobject_cast<QMenuBar*>(found)) {
            if (bar->actions().isEmpty()) {
                check.line = failure(name, what, QString::fromUtf8("the menu bar has not a single menu"));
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
                                 QString::fromUtf8("there is an object with the same name, but it is neither a QMenuBar nor a QMenu"));
            return check;
        }
        if (menu->actions().isEmpty()) {
            check.line = failure(name, what,
                                 QString::fromUtf8("the menu is empty (0 items) - the objectName is there but there is no content"));
            return check;
        }
        check.ok = true;
        check.line = QString::fromUtf8("[OK]   %1 [%2]: found=1 actions=%3")
                         .arg(name, what).arg(menu->actions().size());
        return check;
    }
    QWidget* widget = qobject_cast<QWidget*>(found);
    if (widget == nullptr) {
        check.line = failure(name, what, QString::fromUtf8("there is an object with the same name, but it is not a QWidget"));
        return check;
    }
    //   默认隐藏的面板：契约是「在树上**且此刻不亮**」。它亮着不是缺陷（用户开了它），
    //   但判据读的就是默认状态，所以这一档判 default-hidden 那一格。
    if (key.kind == KeyKind::HiddenPanel) {
        if (widget->isVisible()) {
            check.line = failure(name, what,
                                 QString::fromUtf8("a panel that is hidden by default is VISIBLE right now - the window lit it up"
                                 " as soon as it was built (is the initial value of that View menu item wrong?)"));
            return check;
        }
        check.ok = true;
        check.line = QString::fromUtf8("[OK]   %1 [%2]: found=1 hidden_by_default=1")
                         .arg(name, what);
        return check;
    }
    if (!widget->isVisible()) {
        check.line = failure(name, what,
                             QString::fromUtf8("the widget is in the tree but NOT visible (show() did not include it / was it hidden?)"));
        return check;
    }
    if (widget->width() <= 0 || widget->height() <= 0) {
        check.line = failure(name, what,
                             QString::fromUtf8("size %1x%2 (non-zero required: the layout did not place it?)")
                                 .arg(widget->width()).arg(widget->height()));
        return check;
    }
    if (!managed_by_parent_layout(widget)) {
        check.line = failure(name, what,
                             QString::fromUtf8("not in the layout of its parent widget (having a parent is not the same as being laid out:"
                                               " Qt gives such a child widget a default geometry, so it looks like it has a size and is visible,"
                                               " but in a real window it is not where it should be)"));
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
        //   Python 控制台：默认**隐藏**的可停靠面板（View 菜单开合）。它进这张表是因为它必须
        //   按 objectName 可认；HiddenPanel 那一档判的是「在树上**且此刻不亮**」—— 默认隐藏
        //   本身就是契约，所以它不能按「可见 + 非零尺寸」那一档判（那样它一开就红）。
        {"mmdm_dock_console", KeyKind::HiddenPanel, "panel: Python console (hidden by default)"},
        {"mmdm_console_output", KeyKind::HiddenPanel, "panel content: the console output"},
    };
    return keys;
}

//   会话是**宿主**（窗口那一跑）构造的：界面层那几样读数与那一半实现在这一处交进去
//   （session_host_facts()：有没有真窗口、平台名、用法文本、关于框那两行、问人要一个路径）。
//   宿主是那个"一个进程里至多一台"的东西（SessionHost::the_one，见 control/host.h）：
//   **窗口在它上面当一个视图**，手里只有它那一份会话的引用 —— "谁持有会话"由类型说，不由窗口说。
MainWindow::MainWindow(QWidget* parent)
    : QMainWindow(parent),
      host_(mmdm::SessionHost::the_one(mmdm::gui::session_host_facts())),
      session_(host_.session()) {
    //   窗口宿主在**自己启动时**显式说一次："这个会话跑实时预览"。会话自己的初值是导出预览（会话
    //   里没有"窗口"这个概念，它不知道宿主画不画得出来），所以"眼前有一个真的、画得出来的窗口 ⇒
    //   实时预览"这条推理**只住在这里**：那两处读数（有没有真窗口、这个平台画不画得出来）都是界面层
    //   自己的事实。没有真窗口（离屏那个空壳）或平台画不出来时什么都不说 —— 会话留在它自己的初值上，
    //   那条路上的既有判据因此一个数都不用改。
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
                     " path.\n", pane_step_, pane_step_);
        std::fflush(stderr);
    }

    //   Python 控制台：可停靠面板，**默认隐藏**，View 菜单开合，跑在眼前这个会话上。
    //   绑定是**一次执行**里的事，所以这里给的是一个「这一次绑谁」的提供器；面板与执行器
    //   都在（面板自己不依赖会话怎么来的）。
    console_.reset(new ConsolePanel(this));
    console_binding_ = std::make_unique<WindowSessionAccess>(&session_, this, has_a_real_window(),
                                                              std::string("console"));
    console_->set_target_provider([this]() -> mmdm::SessionAccess* { return console_binding_.get(); });
    addDockWidget(Qt::BottomDockWidgetArea, console_->dock());
    console_->dock()->hide();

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
    //   控件自己那一对像素一变就回到这儿：会话那一对要重交、控件手上那一批要按新的一对重装。
    //   装配出来的相机是拿那一刻的像素算的 ⇒ 这一处不做，"画面"就取决于布局什么时候生效。
    viewport->set_pixels_moved_callback([this]() { this->the_viewport_pixels_moved(); });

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
    // 列宽也是布局的决定：表头那两句（对象 / 类型 vs Object / Type）长度不同，列宽跟着变，
    // 这个 dock 就一宽一窄，中央的视口跟着变 —— 于是「装配与拾取用同一批像素」会随语言漂。
    tree->header()->setSectionResizeMode(QHeaderView::Fixed);
    tree->header()->resizeSection(0, kOutlinerNameWidth);
    tree->header()->resizeSection(1, kOutlinerKindWidth);
    tree->setMinimumWidth(kOutlinerNameWidth + kOutlinerKindWidth);
    //   这个 dock 的宽度同样是**布局的决定**，不是内容的决定：树里一多出几行，竖向滚动条与表头就把
    //   它撑宽几格，中央的视口跟着变窄 —— 于是"装配与拾取用同一批像素"会随会话里有什么而漂。
    //   所以树的尺寸建议不参与布局：宽度只由上面那两个列宽与这一处的最小宽度定。
    tree->setSizePolicy(QSizePolicy::Ignored, QSizePolicy::Ignored);
    outliner->setWidget(tree);
    addDockWidget(Qt::LeftDockWidgetArea, outliner);
    dock_outliner_ = outliner;
    outliner_tree_ = tree;
    outliner_.reset(new OutlinerPanel(tree));
    //   大纲里点一行 = 选骨（row 0 = 模型本身 ⇒ select_model）：**同一个形状**（名字 + 参数），
    //   与窗口探针那条 outline: 走的是同一条算子。
    outliner_->set_row_callback([this](int bone) {
        sync_viewport_size();   // 命令之前先把真控件的像素交给会话（装配的输入）
        if (bone < 0) {
            run_the_session_operator("select_model", mmdm::Params(),
                                     std::string("mmdm_outliner_tree"));
            return;
        }
        mmdm::Params params;
        params["index"] = std::to_string(bone);
        run_the_session_operator("select_bone", params, std::string("mmdm_outliner_tree"));
    });

    QDockWidget* properties = new QDockWidget(i18n::tr("dock.properties"), this);
    properties->setObjectName(QString::fromUtf8("mmdm_dock_properties"));
    QWidget* body = new QWidget(properties);
    body->setObjectName(QString::fromUtf8("mmdm_properties_body"));
    properties->setWidget(body);
    addDockWidget(Qt::RightDockWidgetArea, properties);
    dock_properties_ = properties;
    properties_.reset(new PropertiesPanel(body));
    //   属性面板改一个数 = edit_pose（两个参数：哪一个分量、新值）：与窗口探针那条 pose: 同一条算子。
    properties_->set_edit_callback([this](const std::string& component, double value) {
        sync_viewport_size();   // 命令之前先把真控件的像素交给会话（装配的输入）
        mmdm::Params params;
        params["component"] = component;
        params["value"] = parameter_number_text(value);
        run_the_session_operator("edit_pose", params, std::string("mmdm_properties_body"));
    });

    QStatusBar* status = statusBar();
    status->setObjectName(QString::fromUtf8("mmdm_statusbar"));
    status_ = status;

    //   控制端口那一格（**报出点之一**）：常驻件，所以它不会与会话那一行抢位置。
    //   端口还没开起来时它是空的（空 = 还没有端口，不是「端口号是 0」）。
    QLabel* port_cell = new QLabel(status);
    port_cell->setObjectName(QString::fromUtf8("mmdm_statusbar_port"));
    port_cell->setText(QString());
    status->addPermanentWidget(port_cell);
    status_port_ = port_cell;

    // 状态栏那一格**点一下就换语言**（zh <-> en）：用户要的「改语言不用重启」就是这一下。
    QToolButton* language = new QToolButton(status);
    language->setObjectName(QString::fromUtf8("mmdm_statusbar_language"));
    // 不吃焦点：它只是个开关。抢焦点会把「隐藏面板 ⇒ 焦点离开数字框 ⇒ editingFinished 多记
    // 一条 edit_pose」那条老路重新点亮（那是窗口既有行为，不归这里改）。
    language->setFocusPolicy(Qt::NoFocus);
    language->setAutoRaise(true);
    // 状态栏的高度取常驻件里最大的 sizeHint，而这个按钮比一个普通标签高 1px：中央区就被挤矮
    // 一格（冒烟与探针两次量到的视口高度会差一格）。按「一行文字」的高度钉住它。
    language->setFixedHeight(QFontMetrics(status->font()).height());
    status->addPermanentWidget(language);
    status_language_ = language;
    //   点一下与脚本 / 端口做的是同一件事；重画由 i18n 的 set_language 那一个钩子做。
    QObject::connect(language, &QToolButton::clicked, this, [this] {
        const i18n::Language next = i18n::language() == i18n::Language::Chinese
                                        ? i18n::Language::English
                                        : i18n::Language::Chinese;
        mmdm::Params params;
        params["language"] = i18n::language_code(next);
        this->run_the_session_operator("set_language", params);
    });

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
        progress->setFormat(i18n::tr("export.progress.format")
                                 .arg(i18n::tr("export.progress.cancel")));
        progress->setToolTip(i18n::tr("export.progress.tooltip"));
        progress->setMinimumWidth(240);
        progress->setVisible(false);
        status->addPermanentWidget(progress);
        progress_ = progress;
    }
    {
        //   长活唯一的出口（这一族要的就是它）：导出期间进度那一格旁边亮起这一个控件。它只做一件事 ——
        //   把「这一次导出该停了」告诉会话（request_export_cancel）；停不停、停在哪儿由会话在进度边界上判。
        QToolButton* cancel = new QToolButton(status);
        cancel->setObjectName(QString::fromUtf8("mmdm_progress_cancel"));
        cancel->setText(i18n::tr("export.cancel"));
        cancel->setToolTip(i18n::tr("export.cancel_tooltip"));
        cancel->setAutoRaise(true);
        // 不吃焦点：与状态栏那一格语言按钮同一条理由（抢焦点会把面板里那几个数字框的编辑多记一条）。
        cancel->setFocusPolicy(Qt::NoFocus);
        // 状态栏的高度取常驻件里最大的 sizeHint：它一闪出来就把中央区挤矮一格的话，视口像素会在导出
        // **中间**变一次（装配与拾取用的是同一对像素）。按「一行文字」钉住高度。
        cancel->setFixedHeight(QFontMetrics(status->font()).height());
        cancel->setVisible(false);
        QObject::connect(cancel, &QToolButton::clicked, this, [this]() { session_.request_export_cancel(); });
        status->addPermanentWidget(cancel);
        progress_cancel_ = cancel;
    }
    {
        //   判据侧的**驱动**（不是被测实现的一条路）：第 n 条进度事件之后按一下上面那个控件 —— 走的是
        //   控件自己的 clicked 那条路，与用户用鼠标按下它一模一样；只按一次（同一个进程里第二次导出不按）。
        const char* env = std::getenv("MMDM_EXPORT_CANCEL_AFTER");
        cancel_after_events_ = env == nullptr ? 0 : std::atoi(env);
        if (cancel_after_events_ > 0) {
            std::fprintf(stderr, "[WARN] $MMDM_EXPORT_CANCEL_AFTER=%d is injected: the cancel control next to the progress"
                         " cell is pressed once, after that many progress events (a TEST INJECTION, not a normal path).\n",
                         cancel_after_events_);
            std::fflush(stderr);
        }
    }
    {
        //   测试注入（判据的开关，不是产品行为）：$MMDM_WINDOW_HIDDEN_MS=<n> 让窗口**先隐藏 n 毫秒**再
        //   显示回来 —— 「不可见即停 / 重新可见后接着走（不追补）」这两半因此能在同一台窗口上判到。
        //   窗口建好时读一次；n <= 0 / 没设 / 读不成整数 ⇒ 什么都不做（与从前逐字相同）。
        const char* env = std::getenv("MMDM_WINDOW_HIDDEN_MS");
        if (env != nullptr && *env != '\0') {
            char* end = nullptr;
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
        //   为什么不直接 processEvents(AllEvents, 5ms)：实测它**不保证**等满 —— 无事件可处理时它
        QEventLoop loop;
        QTimer::singleShot(kExportPumpMillis, &loop, &QEventLoop::quit);
        loop.exec();
    });

    AppOutcome opened_with_no_session;
    apply_outcome(opened_with_no_session);   // 建完面板摆一次样子（还没有会话：一份空场景）
    language_hook_ = i18n::on_language_changed([this] { this->retranslate_ui(); });
    retranslate_ui();
}

MainWindow::~MainWindow() {
    //   先断掉"面板可见性变了 ⇒ 重画勾选态"那条线：面板是这个窗口的成员（`console_`），
    //   它析构时 Qt 还会再发一次 visibilityChanged，而那时 `console_` 已经被销毁了 ——
    //   回调再读它就是撞在一块已经自由的内存上（退场时崩，正是这一条）。
    if (console_ != nullptr && console_->dock() != nullptr) {
        QObject::disconnect(console_->dock(), nullptr, this, nullptr);
    }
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
            action->setText(i18n::action_label(spec.name));
            action->setStatusTip(i18n::action_tip(spec.name));
        }
    }
    if (dock_outliner_ != nullptr) dock_outliner_->setWindowTitle(i18n::tr("dock.outliner"));
    if (dock_properties_ != nullptr) dock_properties_->setWindowTitle(i18n::tr("dock.properties"));
    if (dock_help_ != nullptr) dock_help_->setWindowTitle(i18n::tr("dock.help"));
    if (console_ != nullptr) console_->retranslate();
    if (action_console_ != nullptr) {
        action_console_->setText(i18n::tr("view.console"));
        action_console_->setStatusTip(i18n::tr("view.console_tip"));
    }
    if (outliner_tree_ != nullptr) {
        outliner_tree_->setHeaderLabels(
            {i18n::tr("outliner.column.object"), i18n::tr("outliner.column.type")});
    }
    if (status_language_ != nullptr) status_language_->setText(language_status_text());
    // 面板里那几句是**每次刷新时**从会话现读的：语言变了要把它们重新读一遍，否则停在旧语言。
    if (timeline_ != nullptr) {
        // set_range() 会把那几个标签重刷一遍，而它**不**动会话（set_frame() 会再走一次 go_to，
        // 那是一次真正的求值：改语言不该顺手多记一条命令）。
        timeline_->set_range(timeline_->start_frame(), timeline_->end_frame());
        if (auto* play = timeline_->findChild<QToolButton*>(
                QString::fromUtf8("mmdm_timeline_play"))) {
            play->setToolTip(i18n::tr("timeline.play_tooltip"));
        }
    }
    if (progress_ != nullptr) progress_->setToolTip(i18n::tr("export.progress.tooltip"));
    if (progress_cancel_ != nullptr) {
        progress_cancel_->setText(i18n::tr("export.cancel"));
        progress_cancel_->setToolTip(i18n::tr("export.cancel_tooltip"));
    }
    refresh_panels();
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
        QAction* action = menu->addAction(i18n::action_label(spec.name));
        action->setObjectName(QString::fromUtf8(spec.name));
        action->setStatusTip(i18n::action_tip(spec.name));
        //   有没有勾选态由那一行自己说（the_row_is_checkable），勾成什么样由**下层**说
        //   （sync_menu_states 一处读它）。这一条回调不判任何值。
        if (the_row_is_checkable(spec)) action->setCheckable(true);
        const QString name = action->objectName();
        QObject::connect(action, &QAction::triggered, this, [this, name]() {
            this->run_named_action(name);
        });
    }

    //   View → 控制台：开合那个可停靠的面板。它**不是**会话语义的一行（面板开关是窗口自己的事），
    //   所以它是菜单上自己建的那一个 QAction。它的勾选态**也**从下层读：读的是那个面板此刻亮不亮
    //   （面板自己改了可见性也走同一处），不是"这一下被点过没有"。
    if (QMenu* view = menus.value(QString::fromUtf8("mmdm_menu_view"), nullptr);
        view != nullptr) {
        QAction* toggle = view->addAction(i18n::tr("view.console"));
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

//   勾选态与可用性**只有这一处写**，而且两样都从**下层读**：
//     * 会话语义的那几行勾的是**会话自己那一格**（预览 / 物理 profile）—— 窗口、面板、脚本与端口
//       读的是同一格，所以勾不可能与它不一致；
//     * 窗口自己的那一行勾的是那个面板此刻亮不亮；
//     * 可用性 = 落点在不在（算子真的在注册表里 / 脚本真的注册了 / 窗口真的认得那条命令）。
//       指向不存在的东西的菜单项是**灭的**，而不是点下去什么都不发生。
void MainWindow::sync_menu_states() {
    for (const AppAction& spec : app_actions()) {
        QAction* action = findChild<QAction*>(QString::fromUtf8(spec.name));
        if (action == nullptr) continue;
        if (the_row_is_checkable(spec)) action->setChecked(the_row_is_checked(session_, spec));
        action->setEnabled(the_landing_is_there(spec));
    }
    if (action_console_ != nullptr) {
        action_console_->setChecked(console_ != nullptr && console_->visible());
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
        missing.message = "the menu action " + name.toStdString() + " is not in the action list (app_actions())";
        missing.log_line = "[FAIL] " + missing.command + ": " + missing.message;
        last_outcome_ = missing;
        apply_outcome(last_outcome_);
        return;
    }
    //   这一行**是谁的事**由表里那一列说：会话语义的行落在那条算子上（界面层不再直调会话实现），
    //   内置脚本的行落在那条脚本上，窗口自己的事留在窗口里。三类的公共收尾是下面那两步。
    last_outcome_ = mmdm::gui::run_menu_action(session_, *console_binding_, *spec);
    apply_outcome(last_outcome_);
    //   这一下要不要关窗由**那条流程的判定**说（[OK] / [FAIL] 与它无关：取消也是判定成立的一支）：
    //   菜单那一下把判定应用成"退出事件循环"，关窗那一下应用成"接受那个关闭事件"（见 closeEvent）。
    if (last_outcome_.window_closes) qApp->quit();
}

//   改会话的那一下只有这一个形状（见头文件里那一格）：名字 + 参数递给**算子**那一条入口，结论
//   落到这一下的 last_outcome_ 并应用出去 —— 窗口里每一条改会话的支都只给它名字与参数。
const AppOutcome& MainWindow::run_the_session_operator(const char* name, const mmdm::Params& params,
                                                       const std::string& action) {
    last_outcome_ = mmdm::gui::run_the_operator_call(session_, *console_binding_, name, params,
                                                     action.empty() ? std::string(name) : action);
    apply_outcome(last_outcome_);
    return last_outcome_;
}

//   一条**要一个路径**的支（装载 / 保存 / 导出）：op 里写的那个路径**原样**交给那条算子，空 =
//   由会话自己问人（于是"没有会话时先具名拒绝、不去问人"这条次序一条路都不动）。
const AppOutcome& MainWindow::run_the_path_operator(const char* name, const std::string& path) {
    mmdm::Params params;
    params["path"] = path;
    return run_the_session_operator(name, params);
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
        // ---- 改会话的那些支：凑 Params -> 跑那条 invoke 算子 -> 折成结论（一处：上面那个 helper）----
        case WindowOpKind::OpenModel: return run_the_path_operator("open_model", op.path);
        case WindowOpKind::OpenMotion: return run_the_path_operator("open_motion", op.path);
        case WindowOpKind::OpenProject: return run_the_path_operator("open_project", op.path);
        case WindowOpKind::SaveProject: return run_the_path_operator("save_project", op.path);
        case WindowOpKind::ExportBakedVmd: return run_the_path_operator("export_baked_vmd", op.path);
        case WindowOpKind::DumpBones: {
            //   dump-bones 的路径是**必填**的（解析期就拒了空），所以它不问人：位置参数落在 output 上。
            mmdm::Params params;
            params["output"] = op.path;
            return run_the_session_operator("dump_bones", params);
        }
        case WindowOpKind::SetFrame: {
            mmdm::Params params;
            params["frame"] = std::to_string(op.frame);
            return run_the_session_operator("set_frame", params);
        }
        case WindowOpKind::Undo: return run_the_session_operator("undo", mmdm::Params());
        case WindowOpKind::Redo: return run_the_session_operator("redo", mmdm::Params());
        case WindowOpKind::SelectBone: {
            mmdm::Params params;
            params["index"] = std::to_string(op.bone);
            return run_the_session_operator("select_bone", params);
        }
        // ---- 宿主面：这些**不走**算子（视图状态 / 装配与账 / 播放那一拍 / 记账：它们不改会话）----
        case WindowOpKind::Assemble: outcome = session_.note_viewport_assembly(); break;
        case WindowOpKind::Play: {
            if (timeline_ == nullptr) {
                outcome = session_.note_refusal("playback_ticks", "mmdm_timeline",
                                          "play: this window has no timeline widget (mmdm_timeline is gone from the skeleton) -"
                                          " there is nothing to advance");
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
            //   平台名是**这一侧**的事（会话库不链 Qt、也不自己问平台）：读它的人就在这里。
            outcome = session_.note_viewport_ledger(ledger.uploads, ledger.first_identity,
                                                    ledger.last_identity, ledger.last_scene_frame,
                                                    ledger.last_vertex_bytes,
                                                    QGuiApplication::platformName().toStdString());
            break;
        }
        //   四条手势是一条算子，op 串那几个前缀只是把一段文本写成参数。
        case WindowOpKind::Orbit:
            return run_the_session_operator("move_camera",
                                            move_camera_params(EditorCameraGesture::Orbit, op.dx, op.dy, 0));
        case WindowOpKind::Pan:
            return run_the_session_operator("move_camera",
                                            move_camera_params(EditorCameraGesture::Pan, op.dx, op.dy, 0));
        case WindowOpKind::Zoom:
            return run_the_session_operator("move_camera",
                                            move_camera_params(EditorCameraGesture::Zoom, 0.0f, 0.0f, op.steps));
        case WindowOpKind::AlignCamera:
            return run_the_session_operator("move_camera",
                                            move_camera_params(EditorCameraGesture::Align, 0.0f, 0.0f, 0));
        case WindowOpKind::PixelOf: outcome = session_.note_bone_pixel(op.bone); break;
        case WindowOpKind::ViewMouse: {
            if (viewport_ == nullptr) {
                outcome = session_.note_refusal("view_navigation", "mmdm_viewport",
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
            return last_outcome_;   // 结论由控件那条线（回调 -> 命令 -> apply_outcome）产生
        }
        case WindowOpKind::Pick: {
            //   视口里点一下是一条**算子**（pick，两格像素）。两格像素写成参数文本用的是 %.9g 那个
            //   写法（json::number，仓库里"一个数写成文本"的那一份）：读回来还是同一对像素，
            //   与结论里印出来的是同一个写法。
            mmdm::Params params;
            params["x"] = mmdm::json::number(op.px);
            params["y"] = mmdm::json::number(op.py);
            return run_the_session_operator("pick", params);
        }
        case WindowOpKind::KeyPose: {
            //   骨名空 = 会话此刻选中那根（算子面同一个约定）；帧号 -1 = 会话当前那一帧。
            mmdm::Params params;
            params["bone"] = op.name;
            params["frame"] = std::to_string(op.frame);
            return run_the_session_operator("keypose", params);
        }
        case WindowOpKind::Mouse: outcome = session_.mouse_op(op.gizmo); break;
        case WindowOpKind::Pose: {
            if (properties_ != nullptr) properties_->commit_field(op.component, op.value);
            return last_outcome_;   // 结论 = 控件那条线里那条命令的结论
        }
        case WindowOpKind::OutlineRow: {
            if (outliner_ != nullptr && outliner_->activate_row(op.row)) return last_outcome_;
            const int rows = outliner_ != nullptr ? outliner_->rows_in_widget() : 0;
            last_outcome_ = session_.note_refusal(
                "outline", "mmdm_outliner_tree",
                "outline row " + std::to_string(op.row) + " does NOT exist (the live widget currently has " + std::to_string(rows) +
                    " rows; row 0 is the model, row r is bone r-1, the session has " +
                    std::to_string(session_.state().bones) + " bones) - clicking a row has to land on the row that really is there");
            apply_outcome(last_outcome_);
            return last_outcome_;
        }
        case WindowOpKind::CloseWindow: {
            //   关窗那一路**真的**发一个 Qt 关闭事件（closeEvent 里跑的就是用户按那个 X 时那一条）。
            //   这一格的结论 = 那条流程的结论（它已经写进 last_outcome_ 了），这里再把"窗口真的关了
            //   没有"接上去：那是**活控件读数** —— 流程的判定与控件的实际状态是两件事，判据读两格一致。
            this->close();
            last_outcome_.notes.push_back(std::string("[CLOSE] window close-event outcome_closes=") +
                                          (last_outcome_.window_closes ? "1" : "0") +
                                          " window_visible=" + (isVisible() ? "1" : "0"));
            return last_outcome_;
        }
        case WindowOpKind::Console: {
            //   这一条**就是控制台**：窗口探针把代码交给面板，面板交给那**一个**执行器。
            //   所以「控制台那条判据」判的确实是控制台 —— 换成执行器，它就红。
            if (console_ == nullptr) {
                outcome = session_.note_refusal("console", "mmdm_dock_console",
                                                "console: this window has no console panel (mmdm_dock_console "
                                          "is gone from the tree) - there is nowhere to run code");
                break;
            }
            const mmdm::ScriptReport report = console_->run(op.code);
            if (console_binding_ != nullptr) outcome = console_binding_->note(op.code, report);
            break;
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

//   关窗那一路：真的发一个关闭事件时（用户按那个 X、Alt+F4、或者任何人调 close()）走的就是这里。
//   它与菜单里那一项**是同一件事**（同一条流程、同一处提问、同一条内置脚本、同一行账），只是最后
//   那一步由这里应用：判定说关 ⇒ accept（Qt 于是隐藏窗口，最后一个窗口关掉时进程按 Qt 自己的规则退出）；
//   判定说留下（取消 / 保存没成）⇒ ignore，**窗口与那份改动一个字节都没动**。
void MainWindow::closeEvent(QCloseEvent* event) {
    run_named_action(QString::fromUtf8("mmdm_action_quit"));
    if (last_outcome_.window_closes) {
        event->accept();
    } else {
        event->ignore();
    }
}

void MainWindow::sync_viewport_size() {
    if (viewport_ == nullptr) return;
    if (window_zero_viewport()) {
        static bool warned = false;
        if (!warned) {
            warned = true;
            std::fprintf(stderr,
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

//   一对像素变了以后要做的事只有一件：**按新的一对重新装配并交上去**。走的是既有那条入口
//   （show_the_session_now）：尺寸 → 装配 → 交给控件 → 刷面板，与每一条命令同一条路，没有第二份。
//   三处早退各有理由：控件还没有像素（隐藏 / 尚未布局）时没有东西可装；这一对已经交过就不重复装；
//   重装这一趟自己引起的那次重排不再进第二趟（它会自己收敛 —— 交上去的那一批相机没变就不再重传）。
void MainWindow::the_viewport_pixels_moved() {
    //   测试注入（不是产品行为）：$MMDM_VIEWPORT_IGNORE_GEOMETRY=1 —— 像素变了也不重装（修复前那条路）。
    //   它的用处只有一个：证明"控件手上那一批必须配得上它自己那一对像素"那条判据真的会红。
    if (pixel_moves_are_ignored()) return;
    if (viewport_ == nullptr || resyncing_pixels_) return;
    const int width = viewport_->width();
    const int height = viewport_->height();
    if (width <= 0 || height <= 0) return;
    if (width == pixels_width_ && height == pixels_height_) return;
    resyncing_pixels_ = true;
    show_the_session_now();
    resyncing_pixels_ = false;
}

void MainWindow::sync_viewport_to_session() {
    sync_viewport_size();
    if (viewport_ == nullptr) return;
    const AppSession::AppViewport assembly = session_.assemble_viewport();
    if (status_ != nullptr && session_.has_session()) {
        status_->showMessage(QString::fromUtf8(("session:" + session_.state_text()).c_str()));
    }
    hand_over_session_scene(assembly.ok ? assembly.scene : ViewportScene{});
    refresh_panels();
}

//   同一条收尾，只是"这一批字节从哪来"换成**会话此刻**那一份 —— 控制端口那条路手里没有算子的
//   结论（它只有会话）。装配不出来（没有会话 / 尺寸还不知道）时交下去的是一份空场景，与窗口
//   自己的命令路在 upload_ok=false 时做的事逐条相同。
void MainWindow::show_the_session_now() {
    sync_viewport_size();
    if (viewport_ == nullptr) return;
    const AppSession::AppViewport assembly = session_.assemble_viewport();
    show_the_session_now(assembly.ok ? assembly.scene : ViewportScene{});
}

void MainWindow::show_the_session_now(const ViewportScene& next) {
    if (timeline_ != nullptr) {
        if (TimelineSession* live = session_.timeline_session()) {
            const AppState state = session_.state();
            const int initial = state.frame >= 0 ? state.frame : state.start_frame;
            timeline_->attach_session(live, state.start_frame, state.end_frame, initial);
        } else {
            timeline_->detach_session();
        }
    }
    hand_over_session_scene(next);
    refresh_panels();
    //   会话被交上来之后"这一拍该不该有常驻那一半"的答案可能变了（装载了模型 / 换了模式 / 世界刚站到
    //   游标那一帧上）：装 / 卸只有 sync_resident_beat 那一处判。
    sync_resident_beat();
}

//   常驻那一拍（实时预览）。形状是「**一次续走 + 一次点名**」：
//     * 续走在会话里发生（TimelineSession::continue_the_world_one_beat：同一帧上再走一帧的物理量，
//       不推播放头、不换世界帧号、不重置世界）；
//     * 点名就是下面这一次装配 —— 窗口**按需**收下这一拍的世界（与别处同一条移交路、同一个计数）。
//   为什么这一拍不重复做"推帧"那一半：它只在这一个节拍器的**没播放**分支里被叫到（见 TimelinePanel::tick），
//   而推帧那条路本身已经把那一帧的物理量带上了 —— 同一个 tick 里两件只会发生一件。
void MainWindow::resident_world_beat() {
    if (!session_.resident_world_beat()) return;   // 这一拍什么都没走（不在实时预览 / 世界不在游标那一帧上）
    sync_viewport_size();                          // 装配要的那一对像素（与每一条命令同一条路）
    if (viewport_ == nullptr) return;
    const AppSession::AppViewport assembly = session_.assemble_viewport();
    if (!assembly.ok) return;
    //   这一拍的后半段（《交给窗口 + 画出去》）：上面那一次装配是它自己的那一相，这里是剩下那一半 ——
    //   交给视口控件，以及它触发的那一次真的画（那一次在**后面**的事件循环回合里，由 render 记）。
    //   这一拍刚把世界走了一格、身份跟着走了一格，所以交下去的必定是另一批（不是"同一批"）。
    viewport_->arm_beat_present();
    PhaseTimer timer(Phase::ViewportBeatPresent);
    hand_over_session_scene(assembly.scene);
}

//   「窗口不可见即停」的判据落在这里：隐藏与最小化**都算不可见**（最小化时 isVisible() 仍为真，
//   所以两个都要问 —— 只问其中一个就是把"最小化即停"漏掉）。重新可见之后照常接着走：节拍器漏掉的那
//   一段现实时间不会被补回来（Qt 只把"该滴答了"交一次，每一拍只走一拍 ⇒ 不追补）。
bool MainWindow::resident_beat_wanted() const {
    if (!isVisible() || isMinimized()) return false;
    return session_.resident_loop_wanted();
}

//   装 / 卸常驻那一拍只有这一处："这一拍该不该轮到它"的答案变了才动节拍器。卸掉 ⇒ 没播放时节拍器
//   停转 —— 「切到导出预览循环必停」「没有会话 / 没有模型没有循环」都是这一条。
void MainWindow::sync_resident_beat() {
    if (timeline_ == nullptr) return;
    const bool wanted = resident_beat_wanted();
    if (wanted == resident_beat_installed_) return;
    resident_beat_installed_ = wanted;
    if (wanted) {
        timeline_->set_resident_beat([this]() { this->resident_world_beat(); });
    } else {
        timeline_->set_resident_beat(std::function<void()>());
    }
}

//   可见性变了（show / hide / 最小化还原）与"这一拍该不该有"的答案变了是同一个问题：两者都走这一处。
void MainWindow::showEvent(QShowEvent* event) {
    QMainWindow::showEvent(event);
    if (hidden_for_ms_ > 0 && !hidden_scheduled_) {
        hidden_scheduled_ = true;
        const int span = hidden_for_ms_;
        //   这次 show 已经落地之后才隐藏（排在事件循环里），再按那一格定时显示回来。
        QTimer::singleShot(0, this, [this, span]() {
            hide();
            QTimer::singleShot(span, this, [this]() { show(); });
        });
    }
    sync_resident_beat();
}

void MainWindow::hideEvent(QHideEvent* event) {
    QMainWindow::hideEvent(event);
    sync_resident_beat();
}

void MainWindow::changeEvent(QEvent* event) {
    QMainWindow::changeEvent(event);
    if (event != nullptr && event->type() == QEvent::WindowStateChange) sync_resident_beat();
}

void MainWindow::hand_over_session_scene(const ViewportScene& next) {
    //   两本账分开：**有人点名**那一次（"交了几次"= 点名请求几次）与**控件自己像素变了**那一次
    //   （同一份会话状态按另一对宽高比重装一遍）。混成一本，"一条请求恰好交一次"就判不清了。
    if (resyncing_pixels_) {
        ++geometry_handovers_;
    } else {
        ++scene_handovers_;
    }
    if (viewport_ != nullptr) {
        // 为什么：set_scene() 会标脏 ⇒ 下一次 render 重建一整批 GPU 缓冲。每一条命令都来一次的话，
        // 那一批缓冲每一条命令都要重建；这几格一样就说明**手上那份就是这一份**（不比指针）。
        //   这一比的前提是**身份**（帧号 / 起始帧 / 预览态 / 会话侧序号 / 编辑版本号 / 条数）：
        //   它回答的是"是不是刚交过来的那一批"。"这几个字节是什么"是另一件事，
        //   要确认"字节一模一样"就得点名（探针那一行自己现算一把才能回答）。
        const bool same = !viewport_->scene_dirty() &&
                          viewport_->scene().frame == next.frame &&
                          viewport_->scene().instances.size() == next.instances.size() &&
                          viewport_->scene().identity == next.identity &&
                          viewport_->scene().camera_matrix_sha256 == next.camera_matrix_sha256;
        if (!same) {
            viewport_->set_scene(next);
            //   控件手上那一批从此是**拿这一对像素**装配出来的（装配刚用过的那一对就是会话手上那一对）。
            batch_width_ = pixels_width_;
            batch_height_ = pixels_height_;
        }
        //   测试注入：装配完了之后把那条分隔线推开 —— 控件自己那一对像素从此与手上这一批对不上，
        //   一直到（修复之后）上面那一处重装把它追平。缺省不存在 ⇒ 这一段一个动作都没有。
        if (pane_step_ > 0 && !pane_step_fired_ && !next.instances.empty() && dock_outliner_ != nullptr) {
            pane_step_fired_ = true;
            const int width = dock_outliner_->width() + pane_step_;
            QTimer::singleShot(0, this, [this, width]() {
                resizeDocks({dock_outliner_}, {width}, Qt::Horizontal);
            });
        }
    }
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
    ledger.first_identity = records.front().identity;
    ledger.last_identity = records.back().identity;
    ledger.last_scene_frame = records.back().frame;
    ledger.last_vertex_bytes = records.back().vertex_bytes;
    return ledger;
}

void MainWindow::resizeEvent(QResizeEvent* event) {
    QMainWindow::resizeEvent(event);
    sync_viewport_size();
}

void MainWindow::apply_outcome(AppOutcome& outcome) {
    if (status_ != nullptr) {
        if (outcome.ok) {
            std::string text = "session:" + session_.state_text();
            if (!outcome.product_summary.empty()) text += "; " + outcome.product_summary;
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
    //   窗口**要画**：所以它点名要那一批字节（装配与那几格读数只对点了名的调用方产生）；已经
    //   点名要过的那份结论（命令自己就是"谁在问"）不重复装配。窗口自己的命令路交给那一处的就是
    //   这批判定好的字节（装配没成功 ⇒ 一份空场景）。
    if (!outcome.upload_attempted) session_.name_the_appearance(&outcome);
    //   属性面板要报的那个姿态读数同理：窗口这一条命令路**当场**问一次（现算），于是"这一条命令
    //   之后的读音"照旧拿得到，而别的调用方（端口、脚本、命令行）不会被顺手收一笔。
    outcome.pose = session_.selected_pose();
    show_the_session_now(outcome.upload_ok ? outcome.upload_scene : ViewportScene{});
    apply_view_flags(outcome.views);
    //   每一条命令之后的重画：勾选态与可用性都从**下层**现读（那一处只有一份说法）。
    sync_menu_states();
    if (progress_ != nullptr && !session_.export_in_progress()) progress_->setVisible(false);
    // 导出结束了（成了、被拒了、或者被取消了）⇒ 那一格连同取消控件一起收起来：留着它就是一个死按钮。
    if (progress_cancel_ != nullptr && !session_.export_in_progress()) progress_cancel_->setVisible(false);
    show_help_payload(outcome);
    //   每一条命令之后都问一次"这一拍该不该有常驻那一半"（装载 / 切模式 / 挪游标 / 编辑都会改答案）。
    sync_resident_beat();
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
        throw std::runtime_error("the progress callback deliberately threw ($MMDM_EXPORT_PROGRESS=throw): on the 5th progress event");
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
                progress_->setFormat(i18n::tr("export.progress.format")
                                         .arg(i18n::tr("export.progress.cancel")));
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
    if (progress_cancel_ != nullptr) progress_cancel_->setVisible(true);   // 进度与取消同时亮（这一块就是「进度 + 取消」）
    if (cancel_after_events_ > 0 && export_feedback_.callbacks == cancel_after_events_ &&
        progress_cancel_ != nullptr) {
        progress_cancel_->click();   // $MMDM_EXPORT_CANCEL_AFTER 的驱动：与鼠标按下它同一条路
    }
    if (export_progress_observer_) export_progress_observer_(event);   // 探针那一份（同一条事件）
}

void MainWindow::set_control_port_text(const QString& text) {
    if (status_port_ != nullptr) status_port_->setText(text);
}

QString MainWindow::control_port_text() const {
    const QLabel* cell = findChild<QLabel*>(QString::fromUtf8("mmdm_statusbar_port"));
    return cell != nullptr ? cell->text() : QString();
}

QString MainWindow::statusbar_message() const {
    const QStatusBar* bar = findChild<QStatusBar*>(QString::fromUtf8("mmdm_statusbar"));
    return bar != nullptr ? bar->currentMessage() : QString();
}

//   那一条按需的只读 op 报的**活控件读数**（见 shell.h）。它现读，不问会话要一份：问的就是
//   "这两个控件此刻手上拿的是不是会话此刻那份"。widget 不在（窗口树里没有它）就报 null ——
//   "没有这一格"与"这一格是 0"不是一回事。
std::string MainWindow::live_widgets_json() const {
    std::string out = "{";
    out += json::quote("handovers") + ":" + json::integer(static_cast<long long>(scene_handovers_)) +
           "," + json::quote("geometry_handovers") + ":" +
           json::integer(static_cast<long long>(geometry_handovers_));
    out += "," + json::quote("viewport") + ":";
    if (viewport_ == nullptr) {
        out += "null";
    } else {
        const ViewportScene& scene = viewport_->scene();
        out += "{" + json::quote("frame") + ":" + json::integer(scene.frame) +
               "," + json::quote("identity") + ":" + json::quote(scene.identity) +
               "," + json::quote("instances") + ":" +
               json::integer(static_cast<long long>(scene.instances.size())) +
               "," + json::quote("camera_matrix_sha256") + ":" +
               json::quote(scene.camera_matrix_sha256) +
               //   控件此刻自己那一对像素，与**手上那一批是拿哪一对装配的**：两格相等 = 这一批配得上
               //   它自己的像素（相机是按那一对算的）。不相等 = 中间有一次布局重排被吞掉了。
               "," + json::quote("pixel_width") + ":" +
               json::integer(static_cast<long long>(viewport_->width())) +
               "," + json::quote("pixel_height") + ":" +
               json::integer(static_cast<long long>(viewport_->height())) +
               "," + json::quote("batch_width") + ":" +
               json::integer(static_cast<long long>(batch_width_)) +
               "," + json::quote("batch_height") + ":" +
               json::integer(static_cast<long long>(batch_height_));
        //   这一条 op 就是"点名要这些字节"的那一类入口（按需的只读读数），所以它自己付这一份：
        //   **控件手上那一批**的内容摘要，值就是它自己那份场景里的顶点流 + 索引流。
        //   身份（identity 那一格）只回答"是不是刚交过来的那一批" —— 要问"字节一模一样"就读这一格。
        out += "," + json::quote("batch_sha256") + ":" +
               json::quote(viewport_scene_digest(scene)) + "}";
    }
    out += "," + json::quote("timeline") + ":";
    if (timeline_ == nullptr) {
        out += "null";
    } else {
        const TimelinePanel::Report& report = timeline_->report();
        out += "{" + json::quote("has_session") + ":" +
               std::string(report.has_session ? "true" : "false") +
               "," + json::quote("frame") + ":" + json::integer(report.frame) +
               "," + json::quote("start_frame") + ":" + json::integer(report.start_frame) +
               "," + json::quote("end_frame") + ":" + json::integer(report.end_frame) +
               "," + json::quote("slider_value") + ":" + json::integer(report.slider_value) +
               //   钟自己的三个数（与面板那一行同名同义）：名义节拍周期 / 已走拍数 / 日程落后。
               //   后两个现问钟要 —— 它们不是"上一帧画了什么"，抄一份就会在没重画的那一段里说旧话。
               "," + json::quote("interval_ms") + ":" + json::quote(nominal_beat_period_ms_text()) +
               "," + json::quote("beat_count") + ":" + json::integer(timeline_->beat_count()) +
               "," + json::quote("schedule_lag_ms") + ":" + json::integer(timeline_->schedule_lag_ms()) +
               "}";
    }
    out += "}";
    return out;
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
    if (console_ != nullptr) console_->set_visible(flags.console);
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
QString i18n_report(const QMainWindow& window, const QString& tag) {
    const i18n::Catalog& catalog = i18n::catalog();
    const auto flat = [](QString text) {
        text.replace(QLatin1Char('\n'), QLatin1Char('|'));
        text.replace(QLatin1Char('\r'), QLatin1Char('|'));
        return QLatin1Char('"') + text + QLatin1Char('"');
    };
    const auto child_label = [&window, &flat](const char* name) {
        const QLabel* label = window.findChild<QLabel*>(QString::fromUtf8(name));
        return flat(label != nullptr ? label->text() : QString::fromUtf8("-"));
    };
    const auto child_button = [&window, &flat](const char* name) {
        const QAbstractButton* button = window.findChild<QAbstractButton*>(QString::fromUtf8(name));
        return flat(button != nullptr ? button->text() : QString::fromUtf8("-"));
    };
    const auto child_tip = [&window, &flat](const char* name) {
        const QWidget* widget = window.findChild<QWidget*>(QString::fromUtf8(name));
        return flat(widget != nullptr ? widget->toolTip() : QString::fromUtf8("-"));
    };
    //   取消控件「此刻亮不亮」也要报（引号与别的 child_* 读数同一套）：导出一完它就收起来 ——
    //   留一个按下去没用的按钮比没有它更坏。
    const auto child_visible = [&window, &flat](const char* name) {
        const QWidget* widget = window.findChild<QWidget*>(QString::fromUtf8(name));
        return flat(widget != nullptr && widget->isVisible() ? QString::fromUtf8("1") : QString::fromUtf8("0"));
    };
    const auto dock_visible = [&window](const char* name) {
        const QDockWidget* dock = window.findChild<QDockWidget*>(QString::fromUtf8(name));
        return dock != nullptr && dock->isVisible() ? QString::fromUtf8("1") : QString::fromUtf8("0");
    };
    const auto dock_title = [&window](const char* name) {
        const QDockWidget* dock = window.findChild<QDockWidget*>(QString::fromUtf8(name));
        return dock != nullptr ? dock->windowTitle() : QString::fromUtf8("-");
    };
    QStringList action_labels;
    for (const AppAction& spec : app_actions()) {
        const QAction* action = window.findChild<QAction*>(QString::fromUtf8(spec.name));
        action_labels << (action != nullptr ? action->text() : QString::fromUtf8("-"));
    }
    const QString docks = flat(QStringList{dock_title("mmdm_dock_outliner"),
                                           dock_title("mmdm_dock_properties"),
                                           dock_title("mmdm_dock_help")}
                                    .join(QLatin1Char('|')));
    const QTreeWidget* tree = window.findChild<QTreeWidget*>(QString::fromUtf8("mmdm_outliner_tree"));
    const QString outliner_kind =
        flat(tree != nullptr && tree->topLevelItemCount() > 0 ? tree->topLevelItem(0)->text(1)
                                                              : QString::fromUtf8("-"));
    const QString panels = QStringList{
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
    }.join(QLatin1Char(' '));
    const QString head = QString::fromUtf8(
        "[I18N] %1: language=%2 requested=%3 locale=%4 fallback=%5 catalog=%6 entries=%7 skipped=%8 notice=%9")
        .arg(tag, QString::fromUtf8(i18n::language_code(i18n::language())),
             QString::fromStdString(i18n::language_request()),
             QString::fromStdString(i18n::system_locale()),
             flat(QString::fromStdString(i18n::language_fallback())),
             QString::fromUtf8(catalog.loaded ? "loaded" : "missing"),
             QString::number(static_cast<qulonglong>(catalog.entries)),
             QString::number(static_cast<qulonglong>(catalog.skipped)),
             flat(QString::fromStdString(i18n::catalog_notice())));
    const QString titles = QString::fromUtf8("[I18N] %1 titles: window_title=%2 menu_titles=%3 docks=%4 "
                                             "status_label=%5 action_labels=%6 panels=%7")
        .arg(tag, flat(window.windowTitle()), flat(menu_titles(window)), docks,
             child_button("mmdm_statusbar_language"),
             flat(action_labels.join(QLatin1Char('|'))), panels);
    return QStringList{head, titles}.join(QLatin1Char('\n'));
}

// 状态提示**一行一个动作**，单独一份：探针把它打在动作清单**之后**（按动作名找行时先撞上的
// 仍然是 [OK] window action 那一行）。
QString i18n_tip_report(const QMainWindow& window, const QString& tag) {
    const auto quoted = [](QString text) {
        text.replace(QLatin1Char('\n'), QLatin1Char('|'));
        text.replace(QLatin1Char('\r'), QLatin1Char('|'));
        return QLatin1Char('"') + text + QLatin1Char('"');
    };
    QStringList lines;
    for (const AppAction& spec : app_actions()) {
        const QAction* action = window.findChild<QAction*>(QString::fromUtf8(spec.name));
        lines << QString::fromUtf8("[I18N] %1 tip %2=%3")
                     .arg(tag, QString::fromUtf8(spec.name),
                          quoted(action != nullptr ? action->statusTip() : QString::fromUtf8("-")));
    }
    return lines.join(QLatin1Char('\n'));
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
               "[FAIL] gui smoke: %1/%2 key widgets did not pass (they are found by objectName only; the list is in"
               " key_widgets() in src/gui/shell.cpp):\n")
               .arg(failures.size()).arg(key_widgets().size())
           + failures.join(QString::fromUtf8("\n"));
}

//   菜单那一张表读得出来的那几格：每一行**是谁的事**、它的落点叫什么名字、它的勾选态与可用性。
//   行的声明（app_actions()）与这里的读数都是"这一个窗口此刻"的事实 —— 判据不读措辞，只读这几格。
QString menu_state_report(const QMainWindow& window, const QString& tag) {
    QStringList lines;
    QStringList summary;
    const QString lead = tag.isEmpty() ? QString() : tag + QString::fromUtf8(" ");
    for (const AppAction& spec : app_actions()) {
        const char* landing = "operator";
        if (spec.landing == AppActionLanding::Script) landing = "script";
        if (spec.landing == AppActionLanding::Window) landing = "window";
        summary << QString::fromUtf8(landing);
        //   这一行递给落点的那几个参数名（按声明顺序；空 = 它不收参数）。它与算子自己声明的参数表
        //   一致靠**行为**判（多一个少一个都当场具名拒绝），这里报的是这一行的读数。
        QStringList args;
        for (const AppActionArg& arg : spec.args) args << QString::fromUtf8(arg.name);
        const QAction* action = window.findChild<QAction*>(QString::fromUtf8(spec.name));
        const bool checkable = action != nullptr && action->isCheckable();
        lines << QString::fromUtf8("[MENU] window menu %1row %2 landing=%3 target=%4 args=%5 checkable=%6 checked=%7 enabled=%8")
                     .arg(lead, QString::fromUtf8(spec.name), QString::fromUtf8(landing),
                          QString::fromUtf8(spec.command),
                          args.isEmpty() ? QString::fromUtf8("-") : args.join(QString::fromUtf8(",")))
                     .arg(checkable ? 1 : 0)
                     .arg(action != nullptr && action->isChecked() ? 1 : 0)
                     //   可用性读的是**落点在不在**（不是那个控件此刻亮不亮）：指向不存在的东西的
                     //   菜单项是灭的，点下去什么都不发生就是死项。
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
                         QString::fromUtf8(": cannot find this menu item by objectName (it was deleted / it was renamed / "
                                           "it is not attached to the window tree? the action list is app_actions())");
            ++report.missing;
            continue;
        }
        if (menu == nullptr || !menu->actions().contains(action)) {
            fields << QString::fromUtf8("found=1");
            fields << QString::fromUtf8("objectName=%1").arg(action->objectName());
            lines << QString::fromUtf8("[FAIL] ") + fields.join(QLatin1Char(' ')) +
                         QString::fromUtf8(": this menu item is not in the menu the list names (%1) - "
                                           "the place the user clicked is wrong").arg(QString::fromUtf8(spec.menu));
            ++report.missing;
            continue;
        }
        fields << QString::fromUtf8("found=1");
        fields << QString::fromUtf8("objectName=%1").arg(action->objectName());
        fields << QString::fromUtf8("menu=%1").arg(menu->objectName());
        fields << QString::fromUtf8("command=%1").arg(QString::fromUtf8(spec.command));
        fields << QString::fromUtf8("ticket=%1").arg(spec.ticket);
        // label 是**显示文本**（app_session.h 里就是这么写的）⇒ 走目录，读的是控件上印的那一句；
        // spec.what 才是报告里点名用的那一段人话，它留在 app_session.cpp 不动（接口文本）。
        fields << QString::fromUtf8("label=%1").arg(action->text());
        lines << QString::fromUtf8("[OK]   ") + fields.join(QLatin1Char(' '));
    }
    report.ok = report.missing == 0;
    report.lines = lines.join(QString::fromUtf8("\n")).toStdString();
    return report;
}

}  // namespace gui
}  // namespace mmdm
