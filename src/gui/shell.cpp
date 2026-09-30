#include "gui/shell.h"

#include "gui/timeline_panel.h"   // 票 15：时间轴 = 真的控件（帧号/时刻/擦洗/播放暂停）
#include "gui/viewport.h"   // 票 14：视口 = QRhiWidget（默认 D3D11；后端断言见 viewport_rhi.h）

#include <QtCore/QHash>
#include <QtCore/QStringList>
#include <QtGui/QAction>
#include <QtGui/QPaintEvent>
#include <QtGui/QResizeEvent>
#include <QtWidgets/QApplication>
#include <QtWidgets/QDockWidget>
#include <QtWidgets/QLabel>
#include <QtWidgets/QLayout>
#include <QtWidgets/QMenu>
#include <QtWidgets/QMenuBar>
#include <QtWidgets/QStatusBar>
#include <QtWidgets/QTreeWidget>
#include <QtWidgets/QTreeWidgetItem>
#include <QtWidgets/QVBoxLayout>
#include <QtWidgets/QWidget>

#include <cstdio>
#include <string>
#include <utility>

namespace mmdm {
namespace gui {
namespace {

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
    central_layout->addWidget(timeline, 0);
    timeline_ = timeline;   // 票 15：真窗口/探针用的就是这一个控件（见 shell.h 的说明）
    setCentralWidget(central);

    // ---- 面板：两个 dock（票面要求「至少一个 dock/面板」）----
    QDockWidget* outliner = new QDockWidget(QString::fromUtf8("大纲 / Outliner"), this);
    outliner->setObjectName(QString::fromUtf8("mmdm_dock_outliner"));
    QTreeWidget* tree = new QTreeWidget(outliner);
    tree->setObjectName(QString::fromUtf8("mmdm_outliner_tree"));
    tree->setHeaderLabels({QString::fromUtf8("对象"), QString::fromUtf8("类型")});
    outliner->setWidget(tree);
    addDockWidget(Qt::LeftDockWidgetArea, outliner);
    dock_outliner_ = outliner;
    outliner_tree_ = tree;

    QDockWidget* properties = new QDockWidget(QString::fromUtf8("属性 / Properties"), this);
    properties->setObjectName(QString::fromUtf8("mmdm_dock_properties"));
    QWidget* body = new QWidget(properties);
    body->setObjectName(QString::fromUtf8("mmdm_properties_body"));
    QVBoxLayout* body_layout = new QVBoxLayout(body);
    // ★ 票 01：「属性占位（票 18 起接编辑控件）」那句化石**删掉** ★（它是占位时代的产物）。
    // 这里显示的是**会话此刻的状态**（同一个 state_text() 那一份数据的另一种排版）——
    // 真正的位姿编辑控件是票 03 的活，但这一格从此不是"占位"，而是"如实"。
    QLabel* body_state = new QLabel(body);
    body_state->setObjectName(QString::fromUtf8("mmdm_properties_state"));
    body_state->setAlignment(Qt::AlignTop | Qt::AlignLeft);
    body_state->setWordWrap(true);
    body_state->setTextFormat(Qt::PlainText);
    body_layout->addWidget(body_state);
    body_layout->addStretch(1);
    properties->setWidget(body);
    addDockWidget(Qt::RightDockWidgetArea, properties);
    dock_properties_ = properties;
    properties_label_ = body_state;

    // ---- 状态栏 ----
    QStatusBar* status = statusBar();
    status->setObjectName(QString::fromUtf8("mmdm_statusbar"));
    status_ = status;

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
        const QString name = action->objectName();
        QObject::connect(action, &QAction::triggered, this, [this, name]() {
            this->run_named_action(name);
        });
    }
}

void MainWindow::run_named_action(const QString& name) {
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
        case WindowOpKind::SetFrame: outcome = session_.set_frame(op.frame); break;
        case WindowOpKind::Undo: outcome = session_.undo(); break;
        case WindowOpKind::Redo: outcome = session_.redo(); break;
        case WindowOpKind::SelectBone: outcome = session_.select_bone(op.bone); break;
        case WindowOpKind::Trigger: break;   // 上面已经返回
    }
    last_outcome_ = std::move(outcome);
    apply_outcome(last_outcome_);
    return last_outcome_;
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
    //    理由写在 docs/build/qt-gui.md 的「文件动作的真对话框（票 02）」那一节。
    //    （构造函数的开场调用是默认结论：command 为空 ⇒ 不打印，见下面那一格。）
    if (status_ != nullptr) {
        if (outcome.ok) {
            status_->showMessage(QString::fromUtf8(("会话：" + session_.state_text()).c_str()));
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
        if (outcome.upload_ok) {
            viewport_->set_scene(outcome.upload_scene);
        } else {
            viewport_->set_scene(ViewportScene{});
        }
    }
    // ④ View 菜单的三项。
    apply_view_flags(outcome.views);
    // ⑤ 面板。
    refresh_panels();
}

void MainWindow::apply_view_flags(const AppViewFlags& flags) {
    if (viewport_ != nullptr) viewport_->setVisible(flags.viewport);
    if (timeline_ != nullptr) timeline_->setVisible(flags.timeline);
    if (dock_outliner_ != nullptr) dock_outliner_->setVisible(flags.panels);
    if (dock_properties_ != nullptr) dock_properties_->setVisible(flags.panels);
}

void MainWindow::refresh_panels() {
    const AppState state = session_.state();
    if (properties_label_ != nullptr) {
        QString text;
        if (!state.has_session) {
            text = QString::fromUtf8("还没有会话：File → 新建工程 / 导入 PMX · VMD");
        } else {
            const QString selected =
                state.selected_bone >= 0
                    ? QString::fromUtf8("选中骨 #%1 '%2'")
                          .arg(state.selected_bone)
                          .arg(QString::fromStdString(state.selected_bone_name))
                    : QString::fromUtf8("未选中骨");
            text = QString::fromUtf8("model '%1'\n第 %2 帧 / 末帧 %3（装载记录 %4）\n撤销 %5/%6；%7\n%8 根骨")
                       .arg(QString::fromStdString(state.model_name))
                       .arg(state.frame)
                       .arg(state.end_frame)
                       .arg(state.load_end_frame)
                       .arg(static_cast<qulonglong>(state.undo_cursor))
                       .arg(static_cast<qulonglong>(state.undo_depth))
                       .arg(selected)
                       .arg(static_cast<qulonglong>(state.bones));
        }
        properties_label_->setText(text);
    }
    if (outliner_tree_ != nullptr) {
        outliner_tree_->clear();
        if (state.has_model) {
            // 本票只列到**模型**这一层：模型与骨骼的树 + 选中双向同步是票 03 的活。
            QTreeWidgetItem* item = new QTreeWidgetItem(outliner_tree_);
            item->setText(0, QString::fromStdString(state.model_name));
            item->setText(1, QString::fromUtf8("PMX 模型"));
        }
    }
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
