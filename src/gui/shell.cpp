#include "gui/shell.h"

#include "gui/timeline_panel.h"   // 票 15：时间轴 = 真的控件（帧号/时刻/擦洗/播放暂停）
#include "gui/usage_text.h"         // ★ 票 11：用法文本的唯一来源 + 显示决策的纯函数 ★
#include "gui/viewport.h"   // 票 14：视口 = QRhiWidget（默认 D3D11；后端断言见 viewport_rhi.h）

#include <QtCore/QCoreApplication>   // ★ 票 12：事件循环**泵**（窗口这一层的事）★
#include <QtCore/QElapsedTimer>
#include <QtCore/QEventLoop>          // ★ 票 12：processEvents 的 flags ★
#include <QtCore/QHash>
#include <QtCore/QTimer>
#include <QtCore/QStringList>
#include <QtCore/QThread>
#include <QtGui/QAction>
#include <QtGui/QGuiApplication>   // ★ 票 11：platformName()（显示决策的第一个输入）★
#include <QtGui/QPaintEvent>
#include <QtGui/QResizeEvent>
#include <QtWidgets/QApplication>
#include <QtWidgets/QDockWidget>
#include <QtWidgets/QLabel>
#include <QtWidgets/QLayout>
#include <QtWidgets/QMenu>
#include <QtWidgets/QMenuBar>
#include <QtWidgets/QPlainTextEdit>   // ★ 票 11：帮助面板的正文控件 ★
#include <QtWidgets/QProgressBar>      // ★ 票 12：导出进度那一条（状态栏里）★
#include <QtWidgets/QStatusBar>
#include <QtWidgets/QTreeWidget>
#include <QtWidgets/QTreeWidgetItem>
#include <QtWidgets/QVBoxLayout>
#include <QtWidgets/QWidget>

#include <cstdio>
#include <cstdlib>   // ★ 票 07：getenv（$MMDM_WINDOW_ZERO_VIEWPORT 的唯一读点在 sync_viewport_size 里）★
#include <functional>   // ★ 票 12：探针装的那个进度观察者 ★
#include <stdexcept>    // ★ 票 12：$MMDM_EXPORT_PROGRESS=throw 抛的那一个（注入）★
#include <string>
#include <utility>

namespace mmdm {
namespace gui {
namespace {

// ★ 票 12：导出期间"替会话转一圈事件循环"的等待上限（毫秒）。选 5ms 的理由：小到让窗口的响应
// 看起来是连续的，大到不至于把 UI 线程烧成忙等（真窗口下它同时还在派发绘制/输入/定时器事件）。
constexpr int kExportPumpMillis = 5;

// ★ 票 12：阶段名的**显示**（原始名字是 ASCII、由算子的进度事件给出；这里只做人读的翻译）。
// "进度条停在 100%" 这件事因此是**说出来**的（"帧已烘完 · 自洽核对 第 1/8 轮"），不是藏着的。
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

// 建一个菜单并按 objectName 记上（动作清单里的 menu 字段就是这些名字）。
QMenu* add_menu(QMenuBar* bar, const char* object_name, const QString& title) {
    QMenu* menu = bar->addMenu(title);
    menu->setObjectName(QString::fromUtf8(object_name));
    return menu;
}

// 「这个控件真的被某个布局管着吗」—— 递归找它所在的那层布局。
//
// 为什么需要这一条：**有 parent ≠ 进了布局**。Qt 会给一个"造出来、挂了 parent、但没人
// addWidget"的子控件一个默认几何（100x30 这类），它在真窗口里既可见、尺寸也非零，
// 却根本不在该在的位置上。只断言 isVisible() + 尺寸非零抓不到这种坏法（实测：把视口
// 从布局里摘掉，报告里是 visible=1 size=100x64 —— 绿）。所以中央区那两个占位额外要求
// 「在 central 的布局树里」。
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

// ★ 票 07：$MMDM_WINDOW_ZERO_VIEWPORT=1 —— **测试注入**（唯一读点就在 sync_viewport_size 里）。
// 它只做一件事：把"视口控件的真几何"换成 0x0，好让"尺寸为零 ⇒ 点名拒绝"这条失败路径有判据。
// 默认关（不设 / 设成 "0" / 空串都算关）。
bool window_zero_viewport() {
    const char* text = std::getenv("MMDM_WINDOW_ZERO_VIEWPORT");
    return text != nullptr && *text != '\0' && std::string(text) != "0";
}

bool managed_by_parent_layout(const QWidget* widget) {
    const QWidget* parent = widget->parentWidget();
    if (parent == nullptr || parent->layout() == nullptr) return true;   // 没有布局就没什么可判的
    return layout_tree_contains(parent->layout(), widget);
}

// 一条关键控件的判定结果：通过 -> line 是打进日志的那一行；不通过 -> line 是**点名**的失败行。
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
        // 菜单栏 / 菜单：判它「挂了几个菜单 / 项」，不判它自己的几何（见 KeyKind 的注释）。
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
    // 顺序就是报告里的顺序。这张表是本票「骨架真的成树」的契约本身。
    // ★ 票 01：这一张表**一个字都没动**（动作清单是另一张表：app_actions()）★ —— 于是
    // tests/test_13/15/16/18/34 里那些 "key widgets=13/13" 的钉全部照旧。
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
    setWindowTitle(QString::fromUtf8("MikuMikuDream"));
    resize(1280, 800);

    // ---- 菜单栏：File / Edit / View / Help（票 01：每一项都来自**动作清单**并真的接上命令）----
    build_menus();

    // ---- 中央区：视口（撑满）+ 时间轴（底部）----
    QWidget* central = new QWidget(this);
    central->setObjectName(QString::fromUtf8("mmdm_central"));
    QVBoxLayout* central_layout = new QVBoxLayout(central);
    central_layout->setContentsMargins(0, 0, 0, 0);
    central_layout->setSpacing(0);

    // 票 14：视口 = QRhiWidget（默认 D3D11）。控件树与 objectName **一个字都没变**
    // —— 票 13 的冒烟（按 objectName 找 mmdm_viewport 并判可见/尺寸/在布局里）继续是验收。
    // 提示标签（mmdm_viewport_hint）没了：视口现在自己画东西，压一层子控件只会挡住 RHI 纹理。
    Viewport* viewport = new Viewport(central);
    viewport->setObjectName(QString::fromUtf8("mmdm_viewport"));
    viewport->setMinimumSize(64, 64);
    central_layout->addWidget(viewport, 1);
    viewport_ = viewport;   // 票 14：渲染模式用的就是这一个控件（见 shell.h 的说明）

    TimelinePanel* timeline = new TimelinePanel(central);
    timeline->setObjectName(QString::fromUtf8("mmdm_timeline"));
    // ★ 票 04：**人**拖滑块 / 播放滴答之后，把视口那批字节带到**会话此刻那一帧** ★
    //   （滑块 -> 会话 go_to/advance 是控件那半的事；"画面跟着动"是这一行的事。）
    //   它**不是**命令：不追加命令日志，于是"每条 op 恰好一行"这条判据一个字都没变。
    timeline->set_scrub_callback([this](int) { sync_viewport_to_session(); });
    // ★★ 票 10：视口的鼠标导航（中键轨道 / Shift+中键平移 / 滚轮推拉）★★
    //
    //   ① 回调 = MainWindow::navigate_view（把事件变成**一条命令**：AppSession::navigate_view）；
    //   ② 投递方式与票 16/18 同一条口径：真窗口那条路交给 **Qt 自己**投递（"鼠标事件真的走 Qt 到
    //      控件"这条链），无头（offscreen）下走 Direct（实测：offscreen 里非自发事件不会被投递）。
    //      投递没进 handler 时**不静默退回** —— 控件把它记成 delivery_failures，探针的 [NAV] 行印出来
    //      （不为 0 时那一条 op 点名拒绝）。
    viewport->set_view_navigation_callback(
        [this](const ViewNavigationEvent& event) { return this->navigate_view(event); });
    viewport->set_gizmo_mouse_delivery(QGuiApplication::platformName() == QString::fromUtf8("offscreen")
                                           ? Viewport::GizmoMouseDelivery::Direct
                                           : Viewport::GizmoMouseDelivery::QtEvent);
    central_layout->addWidget(timeline, 0);
    timeline_ = timeline;   // 票 15：真窗口/探针用的就是这一个控件（见 shell.h 的说明）
    setCentralWidget(central);

    // ---- 面板：两个 dock（票面要求「至少一个 dock/面板」）----
    //
    // ★ 票 03：内容换成**真的**面板 —— 但控件树本身**一个字都没变**：
    //   * 大纲仍然是 mmdm_outliner_tree（OutlinerPanel 粘在它上面，现读会话列 1 模型 + N 骨）；
    //   * 属性体仍然是 mmdm_properties_body（PropertiesPanel 在它里面加七个数值框 +
    //     票 01 那一格 mmdm_properties_state 还在原处）。
    //   于是 key_widgets()（票 13 的 13 条）与它的每一处钉**一个数字都没动**。
    QDockWidget* outliner = new QDockWidget(QString::fromUtf8("大纲 / Outliner"), this);
    outliner->setObjectName(QString::fromUtf8("mmdm_dock_outliner"));
    QTreeWidget* tree = new QTreeWidget(outliner);
    tree->setObjectName(QString::fromUtf8("mmdm_outliner_tree"));
    tree->setHeaderLabels({QString::fromUtf8("对象"), QString::fromUtf8("类型")});
    outliner->setWidget(tree);
    addDockWidget(Qt::LeftDockWidgetArea, outliner);
    dock_outliner_ = outliner;
    outliner_tree_ = tree;
    outliner_.reset(new OutlinerPanel(tree));
    // ★ 控件这条线（ADR-0007）★：点一行 ⇒ **一条命令**（模型那一行 ⇒ select_model；骨那一行 ⇒
    //   select_bone）。面板自己**不**改会话状态 —— 反证 B（"只改控件状态、不进会话结论"）钉在这里。
    outliner_->set_row_callback([this](int bone) {
        sync_viewport_size();   // ★ 票 04：命令之前把真控件像素交给会话（装配的输入）★
        last_outcome_ = bone < 0 ? session_.select_model(std::string("mmdm_outliner_tree"))
                                 : session_.select_bone(bone, std::string("mmdm_outliner_tree"));
        apply_outcome(last_outcome_);
    });

    QDockWidget* properties = new QDockWidget(QString::fromUtf8("属性 / Properties"), this);
    properties->setObjectName(QString::fromUtf8("mmdm_dock_properties"));
    QWidget* body = new QWidget(properties);
    body->setObjectName(QString::fromUtf8("mmdm_properties_body"));
    properties->setWidget(body);
    addDockWidget(Qt::RightDockWidgetArea, properties);
    dock_properties_ = properties;
    properties_.reset(new PropertiesPanel(body));
    // ★ 控件这条线（ADR-0007）★：改一个数 ⇒ **一条命令**（AppSession::edit_pose ⇒ 写回缝）。
    //   面板自己**不**碰 Scene（反证 A：面板直接改 Scene ⇒ $MMDM_EDIT_BYPASS 那条守卫当场红）。
    properties_->set_edit_callback([this](const std::string& component, double value) {
        sync_viewport_size();   // ★ 票 04：命令之前把真控件像素交给会话（装配的输入）★
        last_outcome_ = session_.edit_pose(component, value, std::string("mmdm_properties_body"));
        apply_outcome(last_outcome_);
    });

    // ---- 状态栏 ----
    QStatusBar* status = statusBar();
    status->setObjectName(QString::fromUtf8("mmdm_statusbar"));
    status_ = status;

    // ---- ★ 票 11：帮助面板（Help → 用法 / 关于 显示东西的地方）----
    //
    // 为什么是一个**面板**而不是模态对话框：① 无头下模态 exec() 会永远等下去（票 02 的规矩，
    // 票 11 的纯函数在无头下根本不走"显示"那一支）；② 面板在**同一个窗口**里，于是 --window-shot
    // 那张"给眼睛看"的图里真的看得见它；③ 它的正文是**活控件**，探针能按 objectName 读出来与
    // 结论里的载荷逐字比（比"弹过一个对话框"强）。
    //
    // 默认**隐藏**：亮不亮由纯函数 help_display_decision(平台, 窗口是否可见) 决定（见 show_help_payload）。
    // 它**不**进 key_widgets()：那张表是启动时的骨架契约，而 KeyKind::Widget 要求"可见"。
    QDockWidget* help_dock = new QDockWidget(QString::fromUtf8("帮助 / Help"), this);
    help_dock->setObjectName(QString::fromUtf8("mmdm_dock_help"));
    QPlainTextEdit* help_text = new QPlainTextEdit(help_dock);
    help_text->setObjectName(QString::fromUtf8("mmdm_help_text"));
    help_text->setReadOnly(true);
    help_dock->setWidget(help_text);
    // 放**它自己的**一块区域（底部），默认**隐藏**：亮不亮由纯函数决定（见 show_help_payload）。
    //   ★ 试过把它 tabify 到属性面板那一块区域里（想法是"亮出来不改视口像素"），实测会让票 01 的
    //   头号判据当场红：toggle_panels 把面板藏掉时属性面板的数值框失去焦点 ⇒ QDoubleSpinBox 的
    //   editingFinished ⇒ **凭空多一条 edit_pose 命令**（"每条 trigger 恰好一行"变成 2 行）。
    //   代价写在票面 §9：这一块区域是新的 ⇒ 真窗口里 Help 按下去视口像素会变，那一条 op 的
    //   [PIXELS] 会报 matched=0（下一条命令重新同步；没有任何判据跑这条组合）。
    addDockWidget(Qt::BottomDockWidgetArea, help_dock);
    dock_help_ = help_dock;
    help_text_ = help_text;
    help_dock->hide();

    // ---- ★★ 票 12：导出不冻结界面 + 进度进控件的那**一个**地方 ★★
    //
    // 三件事，顺序有意：
    //   ① **泵**：会话不认识 Qt 的事件循环 —— 它只会在等工作线程的时候问一句"能不能替我转一圈"，
    //      这里装的就是那一圈（QCoreApplication::processEvents）。"窗口不冻结"因此是**可以被探针
    //      看见**的：探针自己的 1ms 定时器只可能在事件循环真的转的时候滴答（[PROGRESS] 行的 ticks）。
    //   ② **进度回调**：会话把进度事件交给这里，这里写进**一个**控件（on_export_progress），
    //      再转发给探针装的观察者 —— 控件里那一份与探针读到的那一份**同源**（不是两套）。
    //   ③ **控件**：状态栏里的 QProgressBar（objectName = mmdm_progress），只在导出期间亮。
    //      为什么不是模态进度对话框：无头（offscreen）下模态 exec() 会永远等下去（票 02/11 的规矩），
    //      而状态栏里的控件在无头下照样能被探针按 objectName 读出 value/max/text（判据读**活控件**）。
    //      ★ 它**不**进 key_widgets()：那张表是**启动时**的骨架契约、且要求"可见"，而这一条只在导出
    //      期间亮 —— 与票 11 的帮助面板**同一个理由**（默认隐藏的控件塞进去自相矛盾）★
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
    // 注入（**测试/探针用**；默认 on —— 产品里这一层永远是装着的）：
    //   $MMDM_EXPORT_PROGRESS=off   ⇒ 这一层**不装**进度回调（"开了进度与不开进度，产物逐字节
    //                                 相同"那条判据要的就是这个"不开"的现场；控件因此一条都不写）；
    //   $MMDM_EXPORT_PROGRESS=throw ⇒ 装一个**会抛异常**的回调（票面验收项："进度回调抛异常不许
    //                                 把窗口卡住"）。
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
        // 转**一圈**：一个嵌套事件循环 + 5ms 的单次定时器 —— "有事件就早回来，没有就等到 5ms 到期"。
        //   ★ 为什么不直接 processEvents(AllEvents, 5ms)：实测它**不保证**等满 —— 无事件可处理时它
        //   立刻返回（夹具那一次 31ms 里转了 2292 圈 = 74k 圈/秒：窗口是"响应"了，可 UI 线程烧成了
        //   忙等，真资产 150 秒的烘焙要白烧一个核）。嵌套循环 + 定时器把这一圈**钉在** ≤5ms 上：
        //   事件（绘制 / 输入 / 定时器）在这一圈里照样被派发，而代价有上界。
        QEventLoop loop;
        QTimer::singleShot(kExportPumpMillis, &loop, &QEventLoop::quit);
        loop.exec();
    });

    // 开场把面板/状态栏/显隐按**默认结论**刷一遍 —— 与每一条命令之后走的是**同一个** apply_outcome()
    // （一处刷新，不许再有第二条）。默认结论 = 空会话：没有模型、三块都可见。
    apply_outcome(AppOutcome{});
}

// ★ 票 01：菜单 = 动作清单（app_actions()）★
//
// 显示文本（label）只是显示文本；**稳定名**（name = QAction::objectName）才是键。
// 每一项都接在同一条路上：triggered -> run_named_action(稳定名) -> AppSession::trigger_action()。
//
// ★ 反证 A/B 就在下面那一行 connect 上 ★：注掉它（或把它接到一个空 lambda）⇒ 那个菜单项
// 触发之后**一行命令日志都不长**，--window-probe 当场点名那个动作、rc=1 —— 判的是"接上了"，
// 不是"这个对象存在"（两条反证共用 main.cpp 的 check_window_op()）。
void MainWindow::build_menus() {
    QMenuBar* bar = menuBar();
    bar->setObjectName(QString::fromUtf8("mmdm_menubar"));
    QHash<QString, QMenu*> menus;
    menus.insert(QString::fromUtf8("mmdm_menu_file"), add_menu(bar, "mmdm_menu_file", QString::fromUtf8("File")));
    menus.insert(QString::fromUtf8("mmdm_menu_edit"), add_menu(bar, "mmdm_menu_edit", QString::fromUtf8("Edit")));
    menus.insert(QString::fromUtf8("mmdm_menu_view"), add_menu(bar, "mmdm_menu_view", QString::fromUtf8("View")));
    menus.insert(QString::fromUtf8("mmdm_menu_help"), add_menu(bar, "mmdm_menu_help", QString::fromUtf8("Help")));

    for (const AppAction& spec : app_actions()) {
        QMenu* menu = menus.value(QString::fromUtf8(spec.menu), nullptr);
        if (menu == nullptr) {
            // 清单里的菜单名写错了：这一项**建不出来** —— 探针的 action_report() 会点名它
            // （不许静默：那会让"清单与窗口漂了"变成看不见的事）。
            continue;
        }
        if (spec.separator_before) menu->addSeparator();
        QAction* action = menu->addAction(QString::fromUtf8(spec.label));
        action->setObjectName(QString::fromUtf8(spec.name));
        action->setStatusTip(QString::fromUtf8(spec.what));
        // ★ 票 09：「物理预览」那一项带上勾 —— 菜单里一眼看得见"现在是不是在跑物理"（
        //   勾的状态由 apply_outcome() 每条命令之后现读会话刷新；见下面 apply_physics_indicator）。
        if (std::string(spec.command) == "toggle_physics") action->setCheckable(true);
        const QString name = action->objectName();
        QObject::connect(action, &QAction::triggered, this, [this, name]() {
            this->run_named_action(name);
        });
    }
}

void MainWindow::run_named_action(const QString& name) {
    sync_viewport_size();   // ★ 票 04：命令之前把真控件像素交给会话（装配的输入）★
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
    // 「退出」的那一个副作用：清单里它的命令是 quit（命令本身只记一行 —— 这是"退出也接上了"的字据）。
    if (last_outcome_.command == "quit") qApp->quit();
}

const AppOutcome& MainWindow::run_window_op(const WindowOp& op) {
    // ★ 票 04：每一条 op 之前都把**真控件像素**交给会话 ★（trigger 那一路由 run_named_action 再做一次，
    //   两次都是同一对读数，没有第二份来源）。
    sync_viewport_size();
    if (op.kind == WindowOpKind::Trigger) {
        // **真的** QAction::trigger()：探针判的就是"这一项接上了没有"，不是"这个对象在不在"。
        // 没接上时 trigger() 什么都不做 ⇒ last_outcome() 还是**上一条**结论，而命令日志一行都不长 ——
        // 判据在 main.cpp 的 check_window_op()（「恰好一行」）。
        if (QAction* action = findChild<QAction*>(QString::fromUtf8(op.name.c_str()))) {
            action->trigger();
        }
        return last_outcome_;
    }
    AppOutcome outcome;
    switch (op.kind) {
        case WindowOpKind::OpenModel: outcome = session_.open_model(op.path); break;
        case WindowOpKind::OpenMotion: outcome = session_.open_motion(op.path); break;
        // ★ 票 02：工程文件那两个 op（路径留空 = 走文件对话框，与菜单那一项**同一条命令**）★
        case WindowOpKind::OpenProject: outcome = session_.open_project(op.path); break;
        case WindowOpKind::SaveProject: outcome = session_.save_project(op.path); break;
        // ★ 票 05：导出烘焙 VMD（路径留空 = 走文件对话框，与上面两条**同一个**薄壳）★
        case WindowOpKind::ExportBakedVmd: outcome = session_.export_baked_vmd(op.path); break;
        // ★ 票 09：骨骼出口（把**这个会话此刻那一帧**的每骨世界矩阵写成 JSONL；与 CLI 的
        //   dump_bones --format json 同一批字段 ⇒ "看见的那一帧"与"导出的那一帧"可逐位对账）★
        case WindowOpKind::DumpBones: outcome = session_.dump_bones(op.path); break;
        case WindowOpKind::SetFrame: outcome = session_.set_frame(op.frame); break;
        case WindowOpKind::Undo: outcome = session_.undo(); break;
        case WindowOpKind::Redo: outcome = session_.redo(); break;
        case WindowOpKind::SelectBone: outcome = session_.select_bone(op.bone); break;
        // ---- ★ 票 03：四条新路（拾取 / 大纲点行 / 面板改数 / 打关键帧）----
        //
        // pick / keypose / drag|grab 走**命令面**（与菜单那一侧汇在同一条路上）。
        // outline / pose 不在这里构造结论：它们**真的**驱动控件（点那一行 / 改那个框），
        // 结论由控件那条线（回调 -> 命令 -> apply_outcome）产生 —— 与 trigger: 用
        // QAction::trigger() 同一个形状：判的是"接上了"，不是"这个对象存在"。
        // ★ 票 04：装配（纯读 + 点名）/ 真上传账本（要真窗口）/ 播放（真的驱动时间轴控件）★
        case WindowOpKind::Assemble: outcome = session_.assemble_viewport_command(); break;
        case WindowOpKind::Play: {
            if (timeline_ == nullptr) {
                outcome = session_.refuse("playback_ticks", "mmdm_timeline",
                                          "播放：这个窗口里没有时间轴控件（骨架里 mmdm_timeline 不见了）——"
                                          "没有东西可以推");
                break;
            }
            // **真的**驱动控件：play -> tick × n -> pause（每一滴答走会话的 advance()）。
            // 收尾一定是 pause：不然那个 33ms 的 QTimer 会在后面抽事件时自己往前跑（不确定）。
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
        // ★★ 票 10：视图导航（编辑器相机）—— 三条手势 + 对齐 + 骨像素 + 真鼠标事件 ★★
        case WindowOpKind::Orbit: outcome = session_.orbit_view(op.dx, op.dy); break;
        case WindowOpKind::Pan: outcome = session_.pan_view(op.dx, op.dy); break;
        case WindowOpKind::Zoom: outcome = session_.zoom_view(op.steps); break;
        case WindowOpKind::AlignCamera: outcome = session_.align_camera(); break;
        case WindowOpKind::PixelOf: outcome = session_.pixel_of(op.bone); break;
        case WindowOpKind::ViewMouse: {
            // **真的**把这一次鼠标/滚轮事件交给视口控件（控件 -> 回调 -> AppSession::navigate_view）。
            // 结论 = 控件那条线里那条命令的结论（与 pose: / outline: 同一个形状）。
            if (viewport_ == nullptr) {
                outcome = session_.refuse("view_navigation", "mmdm_viewport",
                                          "视图导航：这个窗口里没有视口控件（骨架里 mmdm_viewport 不见了）"
                                          "—— 没有地方可点");
                break;
            }
            const int before = viewport_->view_navigation_events().events;
            viewport_->deliver_view_mouse(op.view_mouse);
            if (viewport_->view_navigation_events().events == before) {
                // 控件**没有**把这一次事件交出去（没有回调 / 这一次 move 不在拖拽里）⇒ 点名拒绝，
                // 仍然恰好一行命令日志（与 outline 那一条同一个形状）。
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
            // 控件里没有这一行（会话没有模型 / 行号越界）：**点名**拒绝，但照样恰好一行命令日志。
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

// ★★ 票 04 + 票 07：视口与时间轴真的绑在会话上（三条线）★★
//
// ① 真控件像素 -> 会话。**装配**（相机矩阵的 aspect）与**拾取**（像素 -> 射线的相机）用的就是这一对
//    读数 —— 一处读、两处用（AppSession::set_viewport_size 把它同时交给两边）。票 01 的 1280x800
//    常数两条路上都撤掉了（票 04 撤装配、票 07 撤拾取）。
//    为什么由**窗口**交：会话不认识 Qt 控件；而「画多大」是装配与射线的**共同输入**。
//    调用点：每条命令之前（run_named_action / run_window_op / 两块面板的回调）+ 窗口缩放时。
// ★★ 票 10：视口的鼠标 -> 一条命令 -> 控件（"画面跟着相机动"）★★
//
// 三件事，顺序有意：
//   ① 命令之前把**真控件像素**交给会话（装配与拾取用的那一对；与每一条 op/命令同一个形状）；
//   ② 一条命令 = 恰好一行日志（AppSession::navigate_view）；
//   ③ apply_outcome 把结论里那一份 ViewportScene（**新相机**的矩阵在里面）交给视口。
//      ★ 为此 apply_outcome 的去重把**相机矩阵指纹**也算进去了（票 10）★ —— 否则"字节没变、
//      只是相机变了"会被当成"同一份"跳过 set_scene，画面就不跟鼠标走了（那正是本票要修的病）。
//
// 返回 handled：中键 / Shift+中键 / 滚轮 / 中键松开 ⇒ true（导航吃了它）；左键 ⇒ false
//（控件据此走拾取/操作器那条老路）。
bool MainWindow::navigate_view(const ViewNavigationEvent& event) {
    sync_viewport_size();
    last_outcome_ = session_.navigate_view(event, std::string("mmdm_viewport"));
    apply_outcome(last_outcome_);
    return last_outcome_.view_nav.handled;
}

void MainWindow::sync_viewport_size() {
    if (viewport_ == nullptr) return;
    // ★ 票 07：$MMDM_WINDOW_ZERO_VIEWPORT=1（**测试注入**，默认关）：故意交一对 0x0 —— 让"尺寸为零"
    //   这条失败路径变成有判据的（装配 / 拾取 / --window-shot 都要**点名拒绝**，绝不拿常数顶上）。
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

// ② **人**拖时间轴滑块 / 播放滴答之后：把**会话此刻那一帧**的蒙皮结果交给视口。
//
// 它**不是**命令（不追加命令日志 —— 一次擦洗只是一次视图刷新，「每条 op 恰好一行」不受影响），
// 但它走的是**同一份**装配（AppSession::assemble_viewport -> build_viewport_scene_from_session）
// 与同一个 set_scene：没有第二条装配、也没有第二条交出路径。
// 装配不出来（没有会话 / 没有模型 / 尺寸没交进来）⇒ 交**空场景**（画面清空，绝不留旧几何）。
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

// ③ 真窗口那条路：抽事件直到控件把**新的一批字节**真的传上去（= 资源不再脏）。
//
// offscreen 下 QRhiWidget 拿不到 RHI ⇒ render() 不会跑 ⇒ 永远脏 ⇒ 返回 false（**不假装传过了**）。
// 真窗口下 WM_PAINT 不是必然来的 ⇒ 主动 update()（与票 14/18 的等待同一个形状）。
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

// 真窗口那条路：等 initialize() + 至少一帧（票 14/18 的等待同一个形状）。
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

// 真上传账本的**活控件**读数（探针与 `ledger` 那条命令读的就是它）。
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
    // 新的真控件像素交给会话（下一次装配用它）。这里**不**重发命令：那会凭空多出一行命令日志。
    sync_viewport_size();
}

// ★ 票 01：一条命令之后，窗口这一侧**唯一**的刷新点 ★
//
// 状态栏 / 时间轴 / 视口 / 面板读的都是同一份结论（AppOutcome）与同一个 state_text()。
void MainWindow::apply_outcome(const AppOutcome& outcome) {
    // ① 状态栏（★ 票 02：**失败面**也在这里 ★）。
    //    成功 ⇒ 会话状态那一行（唯一拼写 = AppSession::state_text()；票 01 立的契约不动）；
    //    失败 ⇒ 「失败：<点名文本>」—— 那一条**带着文件名与原因**（消息由命令点名的那一份原样搬来）。
    //    同时 stderr 打**一行**（同一条文本）：GUI 从控制台 / 日志启动时留一条字据。
    //    ★ 本票**不**弹模态消息框 ★：无头下没有人可点它（探针会挂住），真窗口下状态栏够用 ——
    //    无头下没有人可点它（探针会挂住），真窗口下状态栏够用 —— 见 ADR-0017 决定 4 与 gui/file_dialogs.h 的 ③。
    //    （构造函数的开场调用是默认结论：command 为空 ⇒ 不打印，见下面那一格。）
    if (status_ != nullptr) {
        if (outcome.ok) {
            // ★ 票 05：成功的**文件产物**命令（导出烘焙 VMD）把产物那一笔账**接在**会话状态那一行后面：
            //   状态栏里真的写着产物路径与字节数（票面要求），而前缀仍是票 01 的那一行 ——
            //   "成功 ⇒ 状态栏 = 会话状态那一行"这条契约一个字都没动（没有产物的命令文本逐字不变）。
            std::string text = "会话：" + session_.state_text();
            if (!outcome.product_summary.empty()) text += "；" + outcome.product_summary;
            // ★★ 票 11：Help 的结论也要在**状态栏**里看得见 ★★
            //   无头（面板不亮）时这一行就是"人唯一的出口"，所以把载荷**原样**（多行折成一行，
            //   唯一的折叠实现 = gui/usage_text.h 的 one_line）接在后面：**不截断** —— 截断会让
            //   "漂一个字"在屏幕上藏起来（同源判据正是靠逐字比）。前缀仍是「会话：…」（票 01 的契约）。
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
    // ② 时间轴控件（票 15）：挂/脱会话 —— 控件**只读**会话（擦洗不进撤销栈、不写编辑数据）。
    if (timeline_ != nullptr) {
        if (TimelineSession* live = session_.timeline_session()) {
            const AppState state = session_.state();
            const int initial = state.frame >= 0 ? state.frame : state.start_frame;
            timeline_->attach_session(live, state.start_frame, state.end_frame, initial);
        } else {
            timeline_->detach_session();
        }
    }
    // ③ 视口控件（票 14）：把**会话装配出来的那批字节**交给它（唯一的装配实现在 AppSession 里：
    //    gui/viewport_scene.h 的 build_viewport_scene_from_session）。装配不出来/没有会话 ⇒
    //    交一份空场景（画面清空）—— 绝不留着上一条命令的旧几何（那会看起来像绿）。
    if (viewport_ != nullptr) {
        const ViewportScene next = outcome.upload_ok ? outcome.upload_scene : ViewportScene{};
        // ★ 票 04：要画的东西**一个字节都没变**（同一帧 + 同一批字节）就不重传 ★
        // 为什么：set_scene() 会标脏 ⇒ 下一次 render 重建一整批 GPU 缓冲。每一条命令都来一次的话，
        // 真窗口下 Viewport::uploads() 的次数就变成"命令数"，而不是"画面变了没有" —— 那条判据
        //（"擦洗之后次数与指纹都变"）会**空转**（每次都变，等于没判）。取舍与 --gizmo-window 那条路
        // 一致（它也是"字节没变就不 set_scene"）。帧号也算在里面：字节相同但帧不同 ⇒ 照样交出去
        //（控件手里那份的帧号必须与会话一致 —— 那是 [VIEWPORT] 那一行的判据）。
        //   ★ 票 10：**相机矩阵的指纹**也算在里面 ★ —— 鼠标导航只改相机（顶点/索引字节一个都不变），
        //   不把它算进去的话 set_scene 会被跳过，画面就不跟鼠标走了（"转了半天没反应"）。
        //   它本来就是"要交给视口的那份数据"的一部分（ViewportScene::matrices -> 那个 uniform buffer）。
        const bool same = !viewport_->scene_dirty() &&
                          viewport_->scene().frame == next.frame &&
                          viewport_->scene().instances.size() == next.instances.size() &&
                          viewport_->scene().fingerprint == next.fingerprint &&
                          viewport_->scene().camera_matrix_sha256 == next.camera_matrix_sha256;
        if (!same) viewport_->set_scene(next);
    }
    // ④ View 菜单的四项。
    apply_view_flags(outcome.views);
    // ④b ★ 票 09：「物理预览」那一项的勾 = 会话**此刻**跑不跑物理（现读；不缓存一份）★
    if (QAction* physics = findChild<QAction*>(QString::fromUtf8("mmdm_action_view_physics"))) {
        physics->setChecked(session_.physics().stepper);
    }
    // ④c0 ★★ 票 12：导出跑完 ⇒ 把进度条收起来（它只在导出期间亮）★★
    //   * 导出**正在跑**（嵌套命令也会走到这里）⇒ 不动它（进度条还得亮着）；
    //   * 这条命令之后导出已经结束（就是导出自己那一条）⇒ 收起。
    if (progress_ != nullptr && !session_.export_in_progress()) progress_->setVisible(false);
    // ④c ★ 票 11：Help 的载荷（写进帮助面板 + 由纯函数决定亮不亮；无头下只记日志）★
    show_help_payload(outcome);
    // ⑤ 面板。
    refresh_panels();
}

// ★★ 票 11：Help 的「显示」那一步 —— **唯一**一处 ★★
//
// 三件事，顺序有意：
//   ① 载荷**逐字**写进帮助面板（一处来源：面板里的就是结论里的那一份 —— 探针读活控件文本判它）；
//   ② 显示决策 = **纯函数** help_display_decision(平台是否无头, 窗口是否可见)；
//   ③ 只有 show 那一支才 show() 面板；log-only 那一支**一个控件都不碰**（无头下没有窗口，
//      模态 exec() 会永远等下去 —— 票 02 的规矩；结论已经在状态栏那一行里）。
void MainWindow::show_help_payload(const AppOutcome& outcome) {
    if (outcome.help_payload.empty()) return;
    if (help_text_ != nullptr) {
        help_text_->setPlainText(QString::fromUtf8(outcome.help_payload.c_str()));
    }
    const bool headless = QGuiApplication::platformName() == QString::fromUtf8("offscreen");
    // 「是否交互」这一格**不看平台**：它只回答"窗口是不是真的显示在屏幕上"（两个输入互不相消，
    // 于是无头 + 可见这个组合也是真值表里的一格 —— 平台那一格先判）。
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

// ★★ 票 12：一条进度事件 -> 控件（**唯一**一处）★★
//
// 顺序有意：① 写控件（"进度进控件"只有这一处）；② 转发给探针装的观察者（探针记的是**同一条**事件，
// 于是"控件里那份"与"探针记的那份"不可能漂）。
//
// 异常：$MMDM_EXPORT_PROGRESS=throw 时第 5 条事件**抛出去** —— 这是票面验收项的现场
//（"进度回调抛异常不许把窗口卡住"）。谁兜住它？调用方那一侧（AppSession 的 drain：兜住 + 点名 +
// 让导出照样跑完）—— 所以这里**故意**不 catch（catch 在这里就等于把那条判据变成空转）。
void MainWindow::on_export_progress(const AppExportProgress& event) {
    ++export_feedback_.callbacks;
    if (export_progress_mode_ == "throw" && export_feedback_.callbacks == 5) {
        ++export_feedback_.thrown;
        throw std::runtime_error("进度回调故意抛异常（$MMDM_EXPORT_PROGRESS=throw）：第 5 条进度事件");
    }
    if (progress_ != nullptr) {
        if (event.frame_kind) {
            // ★ 进度条的写入**按步长节流**（≈1% 一格；首条、末条与每一步都在内）。
            //   为什么：实测每一次 setValue/setFormat（文本变了 ⇒ 状态栏重新布局）≈1ms ——
            //   7192 帧的事件逐条写就是 7 秒白花在一条 240 像素的进度条上。节流之后：
            //   真资产 ≈100 次写入、肉眼上仍然是连续走的，而"最后到 100%"由**末条强制写**保证。
            //   节流**只**影响"多久画一次"，一个进度事件本身仍然逐条交给控件这一层（账在下面）。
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
            // 帧烘完之后的那一段（自洽核对 / 最终核对）：进度条仍然是"帧"那一条（100%），
            // 文字把**阶段**点名 —— 不把一根 100% 的条当成"马上就好"（那才是假进度）。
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
        // text() = **控件真的显示什么**（活控件读数，不是"源码里写了什么"）。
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

// ★ 票 03：柱子（面板）的**唯一**刷新点。两块面板都是"现读会话"：
//   * 属性面板：状态标签 + 选中骨**当前帧**的位姿（求值器现读）；
//   * 大纲：1 个模型 + N 根骨（N 现读）+ 选中行跟着**会话**（视口拾取 ⇒ 那一行也亮）。
// refresh() 里程序化的选中改动**不**触发回调（否则会成"刷新 -> 命令 -> 刷新"的环）。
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

// ★ 票 01：动作清单 vs 真的 QAction ★ —— 三条判据（探针与正控读的是**同一份**报告）：
//   ① 按稳定 objectName 找得到那个 QAction；
//   ② 它挂在**清单说的那个菜单**上（挂错菜单 = 用户点的位置不对，这是真缺陷）；
//   ③ 结论里的 command / ticket 与清单一致（台账可读）。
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
