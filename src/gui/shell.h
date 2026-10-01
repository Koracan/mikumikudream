// 票 13：主窗口骨架（菜单 / 面板 / 时间轴占位 / 视口占位）与它的**无头冒烟**。
//
// 两条纪律写在代码里（它们是本票验收的依据，也是后面 14～20 不断加控件时的护栏）：
//
//   1) **每个关键控件都有 objectName**，冒烟只按名字找控件（findChild）——
//      不许靠指针、下标或截图：GUI 的胶水要能在无头环境被验证（spec 的 19/20 条用户故事）。
//   2) **关键控件的清单只有一份**（key_widgets()）：控件被删掉、被改名、没挂进布局（尺寸 0）
//      或没进 show() 的可见树，冒烟都会**逐条点名**那个 objectName 并让进程以非零码退出。
//
// 票 13 刻意**不画 3D**：视口当时是一个占位 widget，票 14 已按计划把它换成 QRhiWidget
// （默认 D3D11 + 后端断言，见 src/gui/viewport.h）；时间轴仍是占位（票 15 接擦洗与播放）。
// 这里只要求「骨架真的成树」—— 控件树与 objectName 从票 13 起**一个字都没变**。
//
// ★ 票 01（.scratch/gui-wiring）：窗口**持有会话** ★
//
// 票 13 交付的是一棵**空壳**树：菜单项是 addAction(文本) 出来的死项，整个 src/gui/** 里只有一处
// connect()（退出）—— 用户点「新建工程」什么都不发生（spec 的 Problem Statement）。本票做两件事：
//   * MainWindow 持有 AppSession（gui/app_session.h：会话的所有者 + 命令面 + 一份点名结论）；
//   * 菜单项来自**动作清单**（app_actions()，唯一一份），每一项都有**稳定 objectName**
//     （"mmdm_action_*"）并**真的接到**一条命令上；没实现的那几项返回 ok=false + 点名"这一票还没做
//     （票 0X）"（不是死项、也不假装完成）。
// 判据是 --window-probe（真的 QAction::trigger() 每一个菜单项，然后数命令日志的行数）：
// **每条 trigger 恰好产生一行日志**；摘掉一处 connect（或把它接到空 lambda）⇒ 当场点名 rc=1。
// 控件清单 key_widgets() 的 13 条契约**本票一个字都没动**（动作清单是**另一张**表）。
#pragma once

#include "gui/app_session.h"        // 票 01：会话（AppSession / AppOutcome / AppAction / WindowOp）
#include "gui/outliner.h"            // ★ 票 03：大纲面板（模型 -> 骨骼两级；粘在既有的树上）
#include "gui/properties_panel.h"    // ★ 票 03：属性面板（选中骨当前帧的位姿，可就地编辑）
#include "gui/usage_text.h"          // ★ 票 11：Help 的显示决策（纯函数）★

#include <QtCore/QString>
#include <QtCore/QVector>
#include <QtWidgets/QMainWindow>

#include <cstddef>
#include <memory>
#include <string>

// 前向声明（**全局作用域**：它们是 Qt 的类，不是 mmdm::gui 里的同名类型 ——
// 写在 namespace 里面会造出一批新类型，编译期会以"T 无法转换为 QAction*"这种形状炸出来）。
class QAction;
class QDockWidget;
class QLabel;
class QMenu;
class QPlainTextEdit;
class QProgressBar;
class QStatusBar;
class QTreeWidget;

namespace mmdm {
namespace gui {

// 关键控件分两类（判据不同，别混成一种）：
//   Node   = 只要求「按 objectName 找得到」且「有内容」。菜单属于这一类：QMenu 只有在弹出时才
//            被赋予几何，拿它的 width()/height() 做断言等于在断言 Qt 的内部时机，不是断言我们的树。
//   Widget = 找得到 + **可见** + **尺寸非零**。控件建了却没进布局（或没被 show() 带上）会在这里红。
enum class KeyKind { Node, Widget };

struct KeyWidget {
    const char* name;  // objectName —— 冒烟的查找键，也是红的时候点名的东西
    KeyKind kind;
    const char* what;  // 人话：报错文本里告诉人这是哪个控件
};

// 关键控件清单（唯一一份）。冒烟、报错文本、文档都取这里。
const QVector<KeyWidget>& key_widgets();

// 票 14：视口控件的类型（完整定义在 gui/viewport.h；这里只要一个前向声明）。
class Viewport;

// 票 15：时间轴控件的类型（完整定义在 gui/timeline_panel.h）。票 13 的占位换成了它，
// objectName 仍然是 mmdm_timeline（冒烟契约一个字都没变）。
class TimelinePanel;

// 票 13 的主窗口骨架 + 票 01 的会话。
class MainWindow : public QMainWindow {
public:
    explicit MainWindow(QWidget* parent = nullptr);

    // 票 14：视口控件（objectName = mmdm_viewport）。返回的就是构造函数里创建的那**一个**控件；
    // 冒烟仍然按 objectName 找（key_widgets() 那份清单一个字都没变），所以改名/改结构照样会红 ——
    // 两者不会漂。为什么不做成 findChild<Viewport*>：本仓不开 AUTOMOC、控件类没有 Q_OBJECT
    // （findChild 的模板参数要求它），直接给指针比再找一次更诚实。
    Viewport* viewport() const { return viewport_; }

    // 票 15：时间轴控件（objectName = mmdm_timeline）。理由同 viewport()：
    // 本仓不开 AUTOMOC、控件类没有 Q_OBJECT，findChild<Viewport*> 过不了静态断言，
    // 直接给指针比再找一次更诚实；冒烟仍然按 objectName 找（key_widgets() 那份清单）。
    TimelinePanel* timeline() const { return timeline_; }

    // ★ 票 01：窗口持有的那个**会话**（菜单项接的就是它的命令）★
    AppSession& session() { return session_; }
    const AppSession& session() const { return session_; }

    // ★ 票 03：两块面板（探针读**活控件**时用它；两个控件自己仍然是 key_widgets() 里那两个
    //   objectName：mmdm_outliner_tree / mmdm_properties_body）★
    OutlinerPanel* outliner() const { return outliner_.get(); }
    PropertiesPanel* properties() const { return properties_.get(); }

    // ★★ 票 04：视口与时间轴真的绑在会话上 ★★
    //
    // 三条线（都是窗口这一层的事 —— 会话不认识 Qt 控件）：
    //   ① sync_viewport_size()         把视口控件**此刻的真实像素**交给会话（每条命令之前）。
    //                                 票 01 的 1280x800 常数撤掉了：真窗口里视口是 750x651 这种大小；
    //                                 ★ 票 07：这一对**同时**是拾取（像素 -> 射线）的输入 ★ ——
    //                                 AppSession::set_viewport_size 一处读、两处用（装配 + 拾取），
    //                                 探针把两个数并排打在 [PIXELS] 行上（判据：逐字相同）；
    //   ② sync_viewport_to_session()   **人**拖时间轴滑块 / 播放滴答之后的视图刷新：把**会话此刻那一帧**
    //                                  的蒙皮结果交给视口（**不是**命令：不追加日志行）；
    //   ③ flush_viewport_uploads()     真窗口那条路：抽事件直到控件把新的一批字节**真的**上传；
    //      viewport_ledger()           真上传账本（Viewport::uploads()）的活控件读数。
    //
    // 判据（tests/test_62_viewport_timeline_binding.py）：探针打印 viewport=WxH 与 --smoke-test 里
    // 视口控件的 size=WxH 对账、与 --viewport-dump --viewport-size WxH 的 aspect/camera 逐字对账；
    // 真窗口下判 Viewport::uploads() 的次数与指纹。
    void sync_viewport_size();
    void sync_viewport_to_session();
    bool flush_viewport_uploads(int timeout_ms);
    // 真窗口那条路：抽事件直到视口**真的**画过至少一帧（= initialize() 走到了 render()）；
    // offscreen 下 RHI 拿不到 ⇒ 永远是 false（调用方据此点名"要有 RHI 的真窗口"）。
    bool wait_for_viewport_frames(int timeout_ms);
    struct ViewportLedger {
        std::size_t uploads = 0;
        std::string first_fingerprint;
        std::string last_fingerprint;
        int last_scene_frame = 0;
        std::size_t last_vertex_bytes = 0;
    };
    ViewportLedger viewport_ledger() const;

    // ★★ 票 10：**视图导航**（编辑器相机；"看的方式"）—— 视口与命令之间**那一根线** ★★
    //
    // 形状与时间轴的擦洗回调**一样**：控件（gui/viewport.cpp）把鼠标/滚轮事件交出来，窗口把它变成
    // 一条命令（AppSession::navigate_view：**恰好一行**日志），然后把结论交给控件（apply_outcome
    // 里的 set_scene 会把**新相机**那一份矩阵交给视口 —— 画面跟着相机动）。
    //
    // 返回值 = "这一次事件被导航吃了"（中键 / Shift+中键 / 滚轮 ⇒ true；**左键 ⇒ false**，
    // 控件据此把它交给拾取/操作器那条老路 —— "左键没有变成 orbit"就是这条返回值的字据）。
    bool navigate_view(const ViewNavigationEvent& event);

    // ★ 票 01：最近一次命令的**那一份结论** ★ —— 状态栏 / 面板 / 探针读的都是它（同一个对象，
    // 不是"控件一套、探针一套"）。没接过命令时是默认值（ok=false、空 action）。
    const AppOutcome& last_outcome() const { return last_outcome_; }

    // ★★ 票 11：Help 的「显示」那一步（一个真的面板 + 一个纯函数的结论）★★
    //
    // 病根：Help → 用法 / 关于 的结论**只进了命令日志与探针**，窗口里没有任何东西显示它。本票把
    // 「要显示的那段话」（AppOutcome::help_payload）接到两个**看得见**的地方：
    //   * 帮助面板 mmdm_dock_help（里面 mmdm_help_text）：载荷**逐字**写进去；
    //   * 状态栏那一行（apply_outcome ① 把载荷折成一行接在会话状态后面）—— 无头下这是"人唯一的出口"。
    //
    // 「亮不亮面板」由**纯函数** gui/usage_text.h 的 help_display_decision(平台, 窗口是否可见) 决定：
    // 无头（offscreen）⇒ log-only（票 02 的规矩：无头下模态 exec() 会永远等下去；这里也**不 show()**），
    // 真窗口 + 窗口可见 ⇒ show。探针的 [HELP] 行把这个结论与真值表一起印出来（判据在
    // tests/test_67_help_is_visible.py）。
    //
    // 这个面板**不**进 key_widgets()：那张表是**启动时**的骨架契约，而 KeyKind::Widget 要求"可见"
    // —— 帮助面板默认是**隐藏**的（Help 点下去才亮），塞进去自相矛盾。它的判据比"找得到"更强：
    // 活控件里的文本必须与结论里的载荷**逐字**相同（[HELP] 行的 panel_text_matches_payload）。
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
    // 帮助面板的**活文本**（按 objectName 找；找不到 = 空串）—— 探针用它判"面板里的就是载荷"。
    QString help_panel_text() const;

    // ★★ 票 12：导出的**进度反馈**（窗口这一侧）★★
    //
    // 病根：导出是 UI 线程上的一次长算子调用（分钟级）—— 窗口不响应、没有任何反馈。
    // 本票把算子挪到**工作线程**上（AppSession 那一段），窗口这一侧做两件事：
    //   ① **泵事件循环**（set_event_loop_pump：QCoreApplication::processEvents —— 会话不认识 Qt，
    //      "怎么转一圈"是窗口的知识）；② 把会话交出来的进度事件写进**一个**控件
    //      （on_export_progress —— "进度进控件的唯一一处"），并转发给探针装的观察者。
    //
    // 控件 = 状态栏里的 QProgressBar（objectName = mmdm_progress），**空闲时隐藏**：
    // 为什么不做模态进度对话框：无头（offscreen）下模态 exec() 会永远等下去（票 02/11 的规矩）；
    // 为什么要一个**活控件**：判据读它的 value/maximum/formatText（不是读一句源码里的话）。
    // 它**不**进 key_widgets()：那张表是**启动时**的骨架契约、且要求"可见"（默认隐藏的控件塞进去
    // 自相矛盾）—— 与票 11 的帮助面板**同一个理由**（见上面 HelpDisplayReport 那一段的注）。
    //
    // **取消**：本票**不提供取消**（界面里没有取消按钮；进度条的文字里写着这一句）—— 见
    // src/gui/app_session.cpp 的结论与票面 Comments 的"取消：做出的决定"。
    void set_export_progress_observer(std::function<void(const AppExportProgress&)> observer);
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

    // ★ 票 01：跑一条脚本 op（--window-probe 的每一行）★
    //   * Trigger 那一种**真的** QAction::trigger()（菜单那一条路本身；不许直接调命令）；
    //   * 其余几种走命令面 + apply_outcome —— 与菜单那一侧**汇在同一条路**上，
    //     于是探针读到的结论就是控件读到的那一份。
    // 返回的就是 last_outcome()（引用；调用方要数日志行数就自己前后各读一次 command_log().size()）。
    const AppOutcome& run_window_op(const WindowOp& op);

protected:
    // ★ 票 04：窗口被缩放 ⇒ 把新的真控件像素交给会话（下一次装配用它；**不**在这里重发命令 ——
    // 那会凭空多出一行命令日志）★
    void resizeEvent(QResizeEvent* event) override;

private:
    void build_menus();
    void run_named_action(const QString& name);
    void apply_outcome(const AppOutcome& outcome);
    // ★ 票 11：Help 的载荷 -> 面板 + 显示决策（**唯一**一处；apply_outcome 每条命令调一次）。
    void show_help_payload(const AppOutcome& outcome);
    // ★ 票 12：一条进度事件 -> 控件（**唯一**一处）+ 探针的观察者（顺序：先写控件，再转发）。
    void on_export_progress(const AppExportProgress& event);
    void apply_view_flags(const AppViewFlags& flags);
    void refresh_panels();

    AppSession session_;
    AppOutcome last_outcome_;
    Viewport* viewport_ = nullptr;
    TimelinePanel* timeline_ = nullptr;
    QDockWidget* dock_outliner_ = nullptr;
    QDockWidget* dock_properties_ = nullptr;
    QTreeWidget* outliner_tree_ = nullptr;     // 键位契约里那一个（面板粘在它上面）
    QStatusBar* status_ = nullptr;
    // ★ 票 11：帮助面板（Help → 用法 / 关于 显示东西的地方；默认隐藏）
    QDockWidget* dock_help_ = nullptr;
    QPlainTextEdit* help_text_ = nullptr;
    HelpDisplayReport help_display_;
    // ★ 票 12：导出进度那一条（状态栏里的 QProgressBar）+ 探针的观察者 + 反馈账
    QProgressBar* progress_ = nullptr;
    std::function<void(const AppExportProgress&)> export_progress_observer_;
    ExportProgressFeedback export_feedback_;
    std::string export_progress_mode_;   // "on"（默认）/ "off" / "throw"（$MMDM_EXPORT_PROGRESS）
    // ★ 票 03：两块面板（它们**不**新建关键控件；objectName 与票 13 那一份清单一个字都没变）★
    std::unique_ptr<OutlinerPanel> outliner_;
    std::unique_ptr<PropertiesPanel> properties_;
};

// 菜单栏上每个菜单的标题（去掉助记符 &），逗号分隔；没有菜单栏时空串。
QString menu_titles(const QMainWindow& window);

// 无头冒烟（**只读**：不显示窗口、不写文件、不等待输入、不碰求值/物理）。
// 返回空串 = 绿；否则是逐条点名的多行失败文本（缺哪个 objectName / 期望什么 / 实际拿到什么）。
QString smoke_report(const QMainWindow& window);

// 绿的时候打在日志里的那一行一条：每个关键控件一行（objectName [人话]: visible=1 size=WxH / found=1 actions=N）。
// 它和 smoke_report() 走同一套查找逻辑 —— 报告里印出来的就是断言时看的那棵树。
QString widget_dump(const QMainWindow& window);

// ★ 票 01：**形状可判**的那一条报告的生成器（动作清单 vs 真的 QAction）★
//
// 探针（--window-probe）与正控都读它：每个动作**一行**，缺谁 / 挂错菜单 / objectName 漂了就**点名**。
// 形式（schema 固定；tests/test_59_window_wiring.py 独立钉一份名单，双向比）：
//   [OK]   window action <稳定名> found=1 objectName=<...> menu=<...> command=<...> ticket=<n> label=<显示文本>
//   [FAIL] window action <稳定名> found=0 ...（点名：按 objectName 找不到 / 不在清单说的那个菜单里）
struct ActionReport {
    bool ok = false;                 // 全部动作都通过
    std::string lines;               // 每个动作一行（[OK] / [FAIL]）
    std::size_t missing = 0;         // 没通过的动作数
};
ActionReport action_report(const QMainWindow& window);

}  // namespace gui
}  // namespace mmdm
