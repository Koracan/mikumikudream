#pragma once

#include "control/host.h"   // 宿主：会话由它持有，这个窗口是**附着**在它上面的一个视图
#include "session/app_session.h"
#include "gui/console_panel.h"
#include "gui/window_op_dialect.h"   // 窗口探针那条命令行自己的方言（定义 / 解析 / 语法文本三样都在界面层）
#include "gui/outliner.h"
#include "gui/properties_panel.h"
#include "gui/usage_text.h"

#include <QtCore/QString>
#include <QtCore/QVector>
#include <QtWidgets/QMainWindow>

#include <cstddef>
#include <memory>
#include <string>

class QAction;
class QCloseEvent;
class QDockWidget;
class QLabel;
class QMenu;
class QPlainTextEdit;
class QProgressBar;
class QStatusBar;
class QToolButton;
class QTreeWidget;

namespace mmdm {
namespace gui {

enum class KeyKind {
    Node,          // 菜单栏 / 菜单：内容非空即可
    Widget,        // 默认就亮着的控件：可见 + 非零尺寸 + 在父控件的布局里
    HiddenPanel,   // 默认**隐藏**的面板（可停靠的控制台）：在树上，且此刻就是不亮的
};

struct KeyWidget {
    const char* name;  // objectName —— 冒烟的查找键，也是红的时候点名的东西
    KeyKind kind;
    const char* what;  // 人话：报错文本里告诉人这是哪个控件
};

const QVector<KeyWidget>& key_widgets();

class Viewport;

class TimelinePanel;

// 控制台那一次执行所绑的会话（gui/session_executor.h 里的那一个）。这里只存一个指针：真正
// 的类型在 .cpp 里（这个头文件不需要知道执行器怎么实现）。
class WindowSessionAccess;

class MainWindow : public QMainWindow {
public:
    explicit MainWindow(QWidget* parent = nullptr);
    ~MainWindow() override;

    // 语言变了以后由 i18n 的钩子叫它：窗口标题、菜单、动作、面板标题、树表头、状态栏语言那一格。
    void retranslate_ui();

    // 两者不会漂。为什么不做成 findChild<Viewport*>：本仓不开 AUTOMOC、控件类没有 Q_OBJECT
    Viewport* viewport() const { return viewport_; }

    TimelinePanel* timeline() const { return timeline_; }

    AppSession& session() { return session_; }
    const AppSession& session() const { return session_; }

    //   宿主（一个进程里至多一台）：这个窗口是**附着**在它上面的一个**视图** —— 会话由宿主持有，
    //   窗口手里只是它的引用。控制端口那条路（gui/control_port.cpp）从这台宿主上把它接起来；
    //   一条内置脚本、一次 set_profile 之类要动宿主那一份会话的调用，走的也是这里。
    mmdm::SessionHost& host() { return host_; }

    OutlinerPanel* outliner() const { return outliner_.get(); }
    PropertiesPanel* properties() const { return properties_.get(); }
    // 窗口里那个 Python 控制台（默认隐藏；View 菜单开合）。窗口探针那条「跑代码」的 op
    // 走的就是它 —— 所以「控制台那条判据」判的真的是控制台，不是另一条执行路径。
    ConsolePanel* console() const { return console_.get(); }

    void sync_viewport_size();
    void sync_viewport_to_session();
    //   窗口上「显示会话此刻的样子」只有**这一处** —— 时间轴面板挂到活范围与当前帧、
    //   视口按「与手上那份一样就不重传」收下新场景、两个面板刷新。窗口自己的命令路
    //   （apply_outcome）与控制端口那条路（经端口**点名要了外观**之后）都走它：判据只有一份，
    //   再抄一份就会漂。这个形态按**会话此刻**的样子现装配一批字节（端口那条路手里没有结论）
    //   —— 所以它只在有人点名时被调（调用方就是那个点名的人）。
    void show_the_session_now();
    //   视口控件自己那一对像素变了（用户拖窗口、任何一次布局重排）：会话手上那一对要跟着走，而
    //   控件手上那一批是按**旧**那一对装配出来的 —— 不重装的话，同一份会话状态会因为它画在哪种
    //   宽高比上而写出两种画面。判据侧读得到这件事：那条按需读数里的 pixel_* 与 batch_*。
    void the_viewport_pixels_moved();
    bool flush_viewport_uploads(int timeout_ms);
    bool wait_for_viewport_frames(int timeout_ms);
    struct ViewportLedger {
        std::size_t uploads = 0;
        std::string first_identity;
        std::string last_identity;
        int last_scene_frame = 0;
        std::size_t last_vertex_bytes = 0;
    };
    ViewportLedger viewport_ledger() const;

    bool navigate_view(const ViewNavigationEvent& event);

    const AppOutcome& last_outcome() const { return last_outcome_; }

    struct HelpDisplayReport {
        bool attempted = false;         // 最近一条带载荷的命令走到了"显示决策"那一步
        std::string kind;               // "usage" / "about"
        bool headless = false;          // 平台是无头插件（offscreen）
        bool interactive = false;       // 窗口真的显示在屏幕上（isVisible()）
        std::string display;            // "show" / "log-only"（纯函数 help_display_decision 的结论）
        std::string reason;             // 为什么这么决定（log-only 时点名）
        std::size_t display_calls = 0;  // 走到决策那一步的次数
        std::size_t shown = 0;          // 真的把面板亮出来的次数（无头下**一定**是 0）
        bool panel_found = false;       // 面板的两个 objectName 在树上
        bool panel_visible = false;     // 面板此刻真的亮着吗（活控件读数）
    };
    HelpDisplayReport help_display_report() const;
    QString help_panel_text() const;

    //   这一拍该不该有常驻那一半（实时预览 + 世界站在游标那一帧上 + 窗口看得见）：装 / 卸只有这一处判。
    //   **公开**的理由：会驱动会话的那条路（控制台与控制端口共用的那个执行器绑定）跑完之后也要问一次 ——
    //   一条 set_preview / set_frame / open_model 就能把答案改掉，而它那条路不经过窗口的命令收尾。
    void sync_resident_beat();

    //   控制端口在状态栏那一格（**报出点之一**）。界面文案走语言目录，端口号本身是接口文本。
    //   关掉端口时这一格说明白「为什么没开」—— 关掉必须是**看得见**的。
    void set_control_port_text(const QString& text);
    QString control_port_text() const;
    //   状态栏此刻真的印着的那一行（活控件读数，不是缓存的一份）。
    QString statusbar_message() const;

    //   那条**按需**的只读 op（控制端口的 widgets）报的活控件读数：视口自己那份场景
    //   （帧号 / 身份 / 实例数 / 相机矩阵）与时间轴面板自己那一份（帧号 / 活范围 / 滑块），
    //   外加「那一处」被跑过多少次。它们只住在那条请求的答案里 —— 不是信封的一格，别的答案里没有。
    std::string live_widgets_json() const;

    void set_export_progress_observer(std::function<void(const AppExportProgress&)> observer);

    //   长活唯一的出口：导出期间进度那一格旁边亮起一个「取消」控件，点一下就置会话的取消旗标
    //   （AppSession::request_export_cancel）。槽里只做这一件事 —— 取消**不是**第二条执行路径。
    //   判据侧的驱动是 $MMDM_EXPORT_CANCEL_AFTER=<n>：第 n 条进度事件之后按一下那个控件，按一次。
    struct ExportProgressFeedback {
        bool wired = false;             // 回调装上了没有（$MMDM_EXPORT_PROGRESS=off ⇒ false）
        std::string mode;               // "on" / "off" / "throw"（注入；见 .cpp 那一处）
        long long callbacks = 0;        // 回调被调了几次（= 交给控件这一层的条数）
        long long widget_writes = 0;    // 真的写进控件的次数（帧事件**按 ≈1% 节流**；首/末条必写）
        long long last_frame_drawn = 0; // 上一次写进控件的帧号（节流的锚；**只影响画多勤**，不影响事件本身）
        long long thrown = 0;           // 故意抛出去的异常次数（throw 模式）
        bool widget_found = false;      // 控件在树上吗（活控件读数）
        int widget_value = 0;
        int widget_max = 0;
        QString widget_text;            // 控件此刻真的显示什么（formatText 的结果）
        bool widget_visible = false;
    };
    ExportProgressFeedback export_progress_feedback() const;

    //   * Trigger 那一种**真的** QAction::trigger()（菜单那一条路本身；不许直接调命令）；
    const AppOutcome& run_window_op(const WindowOp& op);
    //   **改会话的那一下只有这一个形状**：名字 + 参数 -> 结论。凑参数、跑那条 invoke 算子、把答案
    //   折成结论、再接上答案带不走的那几笔（装载账 / 产物那一句 / 导出过程账 / 谁写了编辑数据）都在
    //   gui/session_executor.cpp 的 run_the_operator_call 里；这里只负责"跑完就是这一下的结论"那一步
    //   （状态栏 / 面板 / 视口都跟着走的那一处：apply_outcome）。run_window_op 的每一条改会话的支、
    //   大纲与属性面板的两条回调都只给它名字与参数。
    const AppOutcome& run_the_session_operator(const char* name, const mmdm::Params& params,
                                              const std::string& action = std::string());
    //   要**一个路径**的那几条（装载 / 保存 / 导出）：op 里写的那个路径原样交给那条算子
    //   （空 = 由会话自己问人）。
    const AppOutcome& run_the_path_operator(const char* name, const std::string& path);

protected:
    void resizeEvent(QResizeEvent* event) override;
    //   关窗那一路（用户按窗口那个 X / Alt+F4 / 任何人调 close()）：它走的是**菜单那一行**那条流程
    //   （同一条提问、同一条内置脚本、同一处判定），只是最后那一步由这里 accept / ignore 那个事件。
    //   判定否（取消，或保存没成）时事件被忽略 ⇒ 窗口留下、什么都没做。
    void closeEvent(QCloseEvent* event) override;
    //   窗口可见不可见只有窗口自己知道：常驻那一半的"不可见即停 / 重新可见后接着走"落在这两处。
    void showEvent(QShowEvent* event) override;
    void hideEvent(QHideEvent* event) override;
    void changeEvent(QEvent* event) override;

private:
    void build_menus();
    void run_named_action(const QString& name);
    //   勾选态与可用性只有这一处写，而且两样都从下层读（会话语义的行读会话那一格 / 窗口自己的行
    //   读那个面板 / 可用性读落点在不在）。菜单项自己不刷新自己的状态。
    void sync_menu_states();
    //   结论**按值进出**：窗口要画，所以它点名要那一批字节（AppSession::name_the_appearance），
    //   而点名的读数写回这份结论里 —— 于是探针读到的就是窗口真的收下的那一批。
    void apply_outcome(AppOutcome& outcome);
    //   拿到**这一批字节**的那个形态（窗口自己的命令路手里已经有结论里那批判定好的字节）。
    //   两个形态落到的是同一段代码。
    void show_the_session_now(const ViewportScene& next);
    //   「与手上那份一样就不重传」那一串判据**只在这里**（全仓唯一一份）：给了谁都在这一段里。
    //   擦洗那条路（面板动了 ⇒ 会话那一帧重求值）也用它，但它不碰时间轴面板本身。
    void hand_over_session_scene(const ViewportScene& next);
    void show_help_payload(const AppOutcome& outcome);
    void on_export_progress(const AppExportProgress& event);
    //   常驻那一拍（实时预览）：会话那边**续走一帧的物理量**，然后**按需**把这一拍的世界交给窗口。
    //   它挂在时间轴面板那**一个**节拍器上，而且只在没播放时才轮到 —— 推帧与常驻互斥。
    void resident_world_beat();
    //   这一拍该不该轮到常驻那一半：会话那一格说实时预览、世界站在游标那一帧上，而且**窗口看得见**
    //   （最小化 / 隐藏 ⇒ 停）。装了它节拍器在没播放时也转；卸掉它 ⇒ 停。
    bool resident_beat_wanted() const;
    void apply_view_flags(const AppViewFlags& flags);
    void refresh_panels();

    //   先走的是宿主（会话由它持有），再走的是它那一份会话的引用：两者都与这个窗口同生。
    //   **一个进程里至多一台宿主**这件事由 SessionHost 那个类型说（见 control/host.h），这里
    //   不重复一遍纪律。
    mmdm::SessionHost& host_;
    AppSession& session_;
    AppOutcome last_outcome_;
    //   那一处被跑过多少次（那条按需的只读 op 报的读数之一）：「只有跑过东西的请求才会
    //   推它」判在它上面，而不是判在实现里。
    std::size_t scene_handovers_ = 0;
    //   控件自己像素变了引起的那几次重装（同一份会话状态、另一对宽高比）：它们不算"有人点名"。
    std::size_t geometry_handovers_ = 0;
    //   常驻那一拍此刻装没装（装/卸只在 sync_resident_beat 那一处判）。
    bool resident_beat_installed_ = false;
    //   测试注入（判据的开关，不是产品行为）：$MMDM_WINDOW_HIDDEN_MS=<n> —— 窗口建好时读一次，先把
    //   窗口隐藏 n 毫秒再显示回来，于是"不可见即停 / 重新可见后接着走（不追补）"这两半能在**同一台
    //   窗口**上判到。<= 0 / 没设 / 读不成整数 ⇒ 与从前逐字相同（窗口一建好就是亮的）。
    int hidden_for_ms_ = 0;
    bool hidden_scheduled_ = false;
    Viewport* viewport_ = nullptr;
    //   最近一次交给会话的那一对像素（装配的输入），以及控件手上那一批**是拿哪一对算出来的**。
    //   两者在稳态下相等；不相等就是"控件手上那一批配不上它自己的像素"。
    int pixels_width_ = 0;
    int pixels_height_ = 0;
    int batch_width_ = 0;
    int batch_height_ = 0;
    //   重装那一趟自己也会改面板（面板重排 ⇒ 视口又变）：这一位把重入挡在外面。
    bool resyncing_pixels_ = false;
    //   $MMDM_WINDOW_PANE_STEP=<px>（测试注入）：装配之后把大纲那条分隔线推开几格；0 = 不存在。
    int pane_step_ = 0;
    bool pane_step_fired_ = false;
    TimelinePanel* timeline_ = nullptr;
    QDockWidget* dock_outliner_ = nullptr;
    QDockWidget* dock_properties_ = nullptr;
    QTreeWidget* outliner_tree_ = nullptr;     // 键位契约里那一个（面板粘在它上面）
    QStatusBar* status_ = nullptr;
    QToolButton* status_language_ = nullptr;   // 状态栏常驻那一格：现在用的是哪一种语言（点一下换）
    QLabel* status_port_ = nullptr;              // 状态栏常驻那一格：控制端口在几号（报出点之一）
    int language_hook_ = -1;
    QDockWidget* dock_help_ = nullptr;
    QPlainTextEdit* help_text_ = nullptr;
    HelpDisplayReport help_display_;
    QAction* action_console_ = nullptr;
    std::unique_ptr<ConsolePanel> console_;
    std::unique_ptr<WindowSessionAccess> console_binding_;
    QProgressBar* progress_ = nullptr;
    QToolButton* progress_cancel_ = nullptr;    // 进度旁边那个「取消」控件（导出期间才亮；点它 = 置会话的取消旗标）
    int cancel_after_events_ = 0;               // $MMDM_EXPORT_CANCEL_AFTER=<n>：第 n 条进度事件之后按一下它（0 = 没人按）
    std::function<void(const AppExportProgress&)> export_progress_observer_;
    ExportProgressFeedback export_feedback_;
    std::string export_progress_mode_;   // "on"（默认）/ "off" / "throw"（$MMDM_EXPORT_PROGRESS）
    std::unique_ptr<OutlinerPanel> outliner_;
    std::unique_ptr<PropertiesPanel> properties_;
};

QString menu_titles(const QMainWindow& window);

// 探针读数（tag 是这一段的前缀，例如 "window i18n" / "window i18n after-clicks clicks=1"）。
QString i18n_report(const QMainWindow& window, const QString& tag);

// 状态提示一行一个动作；探针把它打在动作清单之后（理由见 .cpp 里那一句）。
QString i18n_tip_report(const QMainWindow& window, const QString& tag);

QString smoke_report(const QMainWindow& window);

QString widget_dump(const QMainWindow& window);

struct ActionReport {
    bool ok = false;                 // 全部动作都通过
    std::string lines;               // 每个动作一行（[OK] / [FAIL]）
    std::size_t missing = 0;         // 没通过的动作数
};
ActionReport action_report(const QMainWindow& window);

//   菜单那一张表**读得出来**的那几格（探针的一行读数）：每一行是谁的事（landing）、它的落点叫什么
//   名字（target）、它递给落点哪几个参数（args）、以及它的勾选态与可用性此刻是什么。后两样都从
//   下层现读 —— 判据读的就是这一行。tag 说这一行是什么时候读的（"" = 建好之后那一次；
//   "after-ops" = 那一串 op 跑完之后再读一次），所以"勾选态跟着会话走"这件事读得到。
QString menu_state_report(const QMainWindow& window, const QString& tag = QString());

}  // namespace gui
}  // namespace mmdm
