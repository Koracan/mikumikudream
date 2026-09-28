#include "gui/shell.h"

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
#include <QtWidgets/QVBoxLayout>
#include <QtWidgets/QWidget>

namespace mmdm {
namespace gui {
namespace {

// ---- 视口占位（票 14 会把本类换成 QRhiWidget）----
//
// 「占位」具体指：resizeGL / paintGL 是**空的**（本票不画 3D），但这两个钩子现在就存在，
// 于是票 14 只换实现、不动控件树，也不会让本票的冒烟失效。
class ViewportPlaceholder : public QWidget {
public:
    explicit ViewportPlaceholder(QWidget* parent = nullptr) : QWidget(parent) {}

protected:
    void resizeGL(int /*width*/, int /*height*/) {}  // 票 14：QRhiWidget::resizeGL 的等价物
    void paintGL() {}                                // 票 14：QRhiWidget::paintGL 的等价物
    void resizeEvent(QResizeEvent* event) override {
        resizeGL(event->size().width(), event->size().height());
        QWidget::resizeEvent(event);
    }
    void paintEvent(QPaintEvent* event) override {
        paintGL();
        QWidget::paintEvent(event);
    }
};

// ---- 时间轴占位（票 15 接擦洗与播放）----
class TimelinePlaceholder : public QWidget {
public:
    explicit TimelinePlaceholder(QWidget* parent = nullptr) : QWidget(parent) {
        setMinimumHeight(96);
        QVBoxLayout* layout = new QVBoxLayout(this);
        QLabel* hint = new QLabel(QString::fromUtf8("时间轴占位（票 13；票 15 接擦洗与播放）"), this);
        hint->setObjectName(QString::fromUtf8("mmdm_timeline_hint"));
        hint->setAlignment(Qt::AlignCenter);
        layout->addWidget(hint);
    }
};

QMenu* add_menu(QMenuBar* bar, const char* object_name, const QString& title,
                const QStringList& items) {
    QMenu* menu = bar->addMenu(title);
    menu->setObjectName(QString::fromUtf8(object_name));
    for (const QString& item : items) {
        menu->addAction(item);
    }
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
    static const QVector<KeyWidget> keys = {
        {"mmdm_menubar", KeyKind::Node, "菜单栏"},
        {"mmdm_menu_file", KeyKind::Node, "File 菜单"},
        {"mmdm_menu_edit", KeyKind::Node, "Edit 菜单"},
        {"mmdm_menu_view", KeyKind::Node, "View 菜单"},
        {"mmdm_menu_help", KeyKind::Node, "Help 菜单（票面要求：必须有帮助菜单）"},
        {"mmdm_central", KeyKind::Widget, "中央区"},
        {"mmdm_viewport", KeyKind::Widget, "视口占位"},
        {"mmdm_timeline", KeyKind::Widget, "时间轴占位"},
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

    // ---- 菜单栏：File / Edit / View / Help ----
    QMenuBar* bar = menuBar();
    bar->setObjectName(QString::fromUtf8("mmdm_menubar"));
    QMenu* file = add_menu(bar, "mmdm_menu_file", QString::fromUtf8("File"),
                           {QString::fromUtf8("新建工程（票 20）"),
                            QString::fromUtf8("导入 PMX / VMD（票 04）"),
                            QString::fromUtf8("导出烘焙 VMD（票 09）")});
    add_menu(bar, "mmdm_menu_edit", QString::fromUtf8("Edit"),
             {QString::fromUtf8("撤销（票 17）"), QString::fromUtf8("重做（票 17）"),
              QString::fromUtf8("打关键帧（票 18）")});
    add_menu(bar, "mmdm_menu_view", QString::fromUtf8("View"),
             {QString::fromUtf8("视口（票 14）"), QString::fromUtf8("时间轴（票 15）"),
              QString::fromUtf8("面板")});
    add_menu(bar, "mmdm_menu_help", QString::fromUtf8("Help"),
             {QString::fromUtf8("用法（--help）"), QString::fromUtf8("关于 MikuMikuDream")});
    file->addSeparator();
    QAction* quit = file->addAction(QString::fromUtf8("退出"));
    QObject::connect(quit, &QAction::triggered, qApp, &QApplication::quit);

    // ---- 中央区：视口占位（撑满）+ 时间轴占位（底部）----
    QWidget* central = new QWidget(this);
    central->setObjectName(QString::fromUtf8("mmdm_central"));
    QVBoxLayout* central_layout = new QVBoxLayout(central);
    central_layout->setContentsMargins(0, 0, 0, 0);
    central_layout->setSpacing(0);

    ViewportPlaceholder* viewport = new ViewportPlaceholder(central);
    viewport->setObjectName(QString::fromUtf8("mmdm_viewport"));
    viewport->setMinimumSize(64, 64);
    QVBoxLayout* viewport_layout = new QVBoxLayout(viewport);
    QLabel* viewport_hint = new QLabel(
        QString::fromUtf8("视口占位（票 13；票 14 换成 QRhiWidget 并断言 D3D11 后端）"), viewport);
    viewport_hint->setObjectName(QString::fromUtf8("mmdm_viewport_hint"));
    viewport_hint->setAlignment(Qt::AlignCenter);
    viewport_layout->addWidget(viewport_hint);
    central_layout->addWidget(viewport, 1);

    TimelinePlaceholder* timeline = new TimelinePlaceholder(central);
    timeline->setObjectName(QString::fromUtf8("mmdm_timeline"));
    central_layout->addWidget(timeline, 0);
    setCentralWidget(central);

    // ---- 面板：两个 dock（票面要求「至少一个 dock/面板」）----
    QDockWidget* outliner = new QDockWidget(QString::fromUtf8("大纲 / Outliner"), this);
    outliner->setObjectName(QString::fromUtf8("mmdm_dock_outliner"));
    QTreeWidget* tree = new QTreeWidget(outliner);
    tree->setObjectName(QString::fromUtf8("mmdm_outliner_tree"));
    tree->setHeaderLabels({QString::fromUtf8("对象"), QString::fromUtf8("类型")});
    outliner->setWidget(tree);
    addDockWidget(Qt::LeftDockWidgetArea, outliner);

    QDockWidget* properties = new QDockWidget(QString::fromUtf8("属性 / Properties"), this);
    properties->setObjectName(QString::fromUtf8("mmdm_dock_properties"));
    QWidget* body = new QWidget(properties);
    body->setObjectName(QString::fromUtf8("mmdm_properties_body"));
    QVBoxLayout* body_layout = new QVBoxLayout(body);
    QLabel* body_hint = new QLabel(QString::fromUtf8("属性占位（票 18 起接编辑控件）"), body);
    body_hint->setObjectName(QString::fromUtf8("mmdm_properties_hint"));
    body_hint->setAlignment(Qt::AlignCenter);
    body_layout->addWidget(body_hint);
    properties->setWidget(body);
    addDockWidget(Qt::RightDockWidgetArea, properties);

    // ---- 状态栏 ----
    QStatusBar* status = statusBar();
    status->setObjectName(QString::fromUtf8("mmdm_statusbar"));
    status->showMessage(
        QString::fromUtf8("就绪：无头冒烟 = mmdm_gui --smoke-test（见 docs/build/qt-gui.md）"));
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

}  // namespace gui
}  // namespace mmdm
