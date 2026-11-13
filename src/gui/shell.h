#pragma once

#include "host_next/app_session_host.h"
#include "operators/registry.h"
#include "session/app_session.h"
#include "gui/console_panel.h"
#include "gui/properties_panel.h"
#include "gui/structure_view.h"
#include "gui/usage_text.h"

#include <QtCore/QString>
#include <QtCore/QVector>
#include <QtCore/qnamespace.h>
#include <QtWidgets/QMainWindow>

#include <cstddef>
#include <memory>
#include <string>
#include <vector>

class QAction;
class QCloseEvent;
class QDockWidget;
class QLabel;
class QMenu;
class QPlainTextEdit;
class QProgressBar;
class QSplitter;
class QStatusBar;
class QTimer;
class QToolButton;

namespace mmdm {
namespace gui {

enum class KeyKind {
    Node,
    Widget,
    HiddenPanel,
};

struct KeyWidget {
    const char *name;
    KeyKind kind;
    const char *what;
};

const QVector<KeyWidget> &key_widgets();

//  How often the window reads the export's progress while one is open: fine enough that a bake shorter
//  than a blink still moves the bar frame by frame.
constexpr int kTheProgressPollMillis = 1;

//  这一扇窗口自己的前台名：控件那一半的读数不为某条调用答话，答案里写的就是这一串。
extern const char *const kTheWindowSurface;

//  一次问人：问一个路径（dialog_kind 说哪一种）或者问一个问题（question 与它收的 answers）。
struct TheQuestion {
    std::string dialog_kind;
    std::string question;
    std::vector<std::string> answers;
};

class Viewport;

class TimeView;

class TheBeatClock;

class WindowSessionLender;

class MainWindow : public QMainWindow, private mmdm::OperatorCallListener, private mmdm::host::HostView {
  public:
    explicit MainWindow(QWidget *parent = nullptr);
    ~MainWindow() override;

    void retranslate_ui();

    Viewport *viewport() const { return viewport_; }

    TimeView *time_view() const { return time_view_; }

    mmdm::host::AppSessionHost &host() const { return host_; }

    StructureView *structure() const { return structure_.get(); }
    PropertiesPanel *properties() const { return properties_.get(); }
    ConsolePanel *console() const { return console_.get(); }

    //  这一扇窗口此刻画视口的那一对像素与它的缩放：借条构造那一处从这里取，装配与拾取的每一次调用也各取一次。
    ViewportSite the_viewport_site() const override;
    //  上下（视口 / 时间视图）与左右（结构视图 / 控制台）各一条可拖分隔：被点名的那一块拿走多少像素，
    //  与它共边的那一块就少多少；这个数只住在这扇窗口里（不进撤销栈、不进工程文件、换窗口回默认）。
    struct PaneExtent {
        int minimum = 0;
        int maximum = 0;
    };
    PaneExtent the_pane_extent(session::AppPanel panel) const;
    int the_pane_pixels(session::AppPanel panel) const;
    bool the_pane_is_shown(session::AppPanel panel) const;
    bool put_the_pane_at(session::AppPanel panel, int pixels);
    //  一次真实的指针输入：它就是一次算子调用（与探针驱动控件的是同一批算子），口再把这一下交回控件。
    void the_pointer_arrived(const ViewNavigationEvent &event);
    void the_viewport_pixels_moved();
    bool flush_viewport_uploads(int timeout_ms);
    bool wait_for_viewport_frames(int timeout_ms);
    struct ViewportLedger {
        std::size_t uploads = 0;
        std::string first_identity;
        std::string last_identity;
        int last_scene_frame = 0;
        std::size_t last_vertex_bytes = 0;
        //   最后那一拍的每拍那一半：骨矩阵的行数与字节（行数 × 64）加上形态权重的字节。
        std::size_t last_bone_matrix_rows = 0;
        std::size_t last_bone_matrix_bytes = 0;
        std::size_t last_morph_weight_bytes = 0;
        //   骨骼叠加层那两格（它自己数的）：这一跑重建了几次、两块缓冲多大。
        std::size_t overlay_rebuilds = 0;
        std::size_t overlay_capacity_bytes = 0;
    };
    ViewportLedger viewport_ledger() const;

    const session::AppOutcome &last_outcome() const { return last_outcome_; }

    struct HelpDisplayReport {
        bool attempted = false;
        std::string kind;
        bool headless = false;
        bool interactive = false;
        std::string display;
        std::string reason;
        std::size_t display_calls = 0;
        std::size_t shown = 0;
        bool panel_found = false;
        bool panel_visible = false;
    };
    HelpDisplayReport help_display_report() const;
    QString help_panel_text() const;

    //  时间视图挂到这条时间线上：游标跟上，不把世界推到那一帧（推世界是装配的事）。它是这次刷新读出来的
    //  三份答案说的那一条：状态那一份、行模型那一份与时间线那一份。
    bool attach_the_time_view(const session::AppState &state, const session::RowModel &rows,
                              const session::AppTimeline &timeline);
    //   刷新控件：窗口把会话此刻的样子写进标题、状态行、菜单勾选、视图标志、进度格子、面板与时间视图。
    //   它不碰画面，也不踢拍：控件那一半只有这一处，画面那一半只有常驻拍与具名的泵。两个触发、同一个函数：
    //   最外层作用域的收尾（见 note_the_call / note_the_scope_closed）与那条算子（refresh_widgets）的显式调用。
    void refresh_the_widgets();
    //  播放那一格：播放那条读数（写它的是 play_pause）交回来的那一格，控件不另读会话。
    bool the_playback_running() const;
    //   窗口自己读的那几格值拼成一串：状态、四个面板开关、四个显示开关、播放那一格、导出作业那一格。
    //  "控件还是不是此刻的样子"读的是它与上一次跟上时记下的那一串，不是"这一次调用可能写了哪一半"。
    std::string the_window_cells_text() const;
    bool the_values_the_window_reads_moved() const;
    //  导出作业在不在跑：export_progress 那条读数答的 running 那一格（进度格子亮没亮、钟走不走读的就是它）。
    bool the_export_job_is_running() const;
    //  视口画手柄、判"手上那一条拖拽在不在"要的那一份：这一次跟上读回来的 handles 答案
    //  （控件只持上一次答案，一问一答都不新开，也不回会话里去读）。
    const session::AppGizmoReading *the_gizmo_reading() const { return the_handles_answer_.handles(); }
    //  跟上那一半上一次读回来的那三份答案：菜单行要把参数凑出来时读的是它们，不为一次点击新开调用。
    const OperatorAnswer &the_state_answer() const { return the_state_answer_; }
    const OperatorAnswer &the_display_answer() const { return the_display_answer_; }
    const OperatorAnswer &the_panel_answer() const { return the_panel_answer_; }
    //   导出不改会话，却把窗口自己的进度格子点亮过：那盏灯要有人关，所以这一问与"改没改会话"分开问。
    bool the_progress_cell_is_lit() const;
    //   窗口手里已经是这一批字节：交画面那一格数的是"换了一批"，所以这一问在交之前问一次。
    bool the_window_already_holds(const session::ViewportScene &next) const;
    //   控件上一次刷新之后跑过几条带写那一半的调用：读控件的那几条据此说清自己是不是上一拍的。
    long long writing_calls_since_the_refresh() const { return writing_calls_since_the_refresh_; }
    //  窗口对会话已经变了的响应：口说"一次调用发生了"，这里第一个听见（先注册先听见），
    //  于是后面再上来的观察者读到的是已经跟上会话的那一扇窗口。
    void note_the_call(const mmdm::OperatorCallEvent &the_call) override;
    void note_the_scope_closed(const mmdm::OperatorScopeReport &the_scope) override;

    //   控件尺寸变了交了几次（走一拍那一拍交了几次由这一扇窗口自己数）。
    std::size_t geometry_handovers() const { return geometry_handovers_; }
    std::size_t beat_handovers() const { return beat_handovers_; }
    //   这一扇窗口的钟自己那两个数：钟住在窗口里，没有窗口就没有拍，也没有这两格。
    long long beat_count() const;
    int schedule_lag_ms() const;
    //   一拍那一次调用：钟响一次就走这一处，与脚本显式调 beat_viewport 是同一条路。
    void beat_the_viewport_once();
    //   这一拍的画面：按此刻那一对像素装配并交给视口，或者整拍跳过（手里已经是这一版）。
    void take_the_picture_of_this_beat(session::AppSession &session);
    //   控件被写过几次：控件那一侧的账，搬画面那一侧一格都不读它。
    std::size_t the_widget_refreshes() const { return the_widget_refreshes_; }

    void set_control_port_text(const QString &text);
    QString control_port_text() const;
    QString statusbar_message() const;

    std::string live_widgets_json() const;

    //  控件那一格的读者（探针）：每一次把读数写进进度条之后说一声，说出去的是它刚读到的那一份。
    void set_export_progress_observer(std::function<void(const session::AppExportProgressReport &)> observer);

    struct ExportProgressFeedback {
        long long polls = 0;
        long long widget_writes = 0;
        long long last_frame_drawn = 0;
        bool widget_found = false;
        int widget_value = 0;
        int widget_max = 0;
        QString widget_text;
        bool widget_visible = false;
    };
    ExportProgressFeedback export_progress_feedback() const;

    const session::AppOutcome &run_the_session_operator(const char *name, const mmdm::Params &params,
                                                        const std::string &action = std::string());

    //  界面层那八条算子的收尾就这两处：内层那条命令的答案交给控件（让它跟上）并记下这一次调用落到了
    //  内层；内层那条命令自己已经画过画面时只记后者。探针读的是内层那一份答案，算子不另造一份。
    const session::AppOutcome &land_the_inner_answer(session::AppOutcome outcome);
    const session::AppOutcome &the_inner_answer_landed();
    //  这一下没有落在任何东西上：会话记下这一句拒绝，窗口把它当自己这一次的答案。
    //  那一份会话由算子的借条交进来（口外没有第二个地方拿得到它）。
    const session::AppOutcome &land_the_refusal(session::AppSession &session, const std::string &command,
                                                const std::string &action, const std::string &message) {
        return land_the_inner_answer(session.note_refusal(command, action, message));
    }
    //  同一条落点，只是这一次调用不该在会话上留账（只读调用什么都没做）：窗口自己拼那一句，
    //  会话一个字节都不动。
    const session::AppOutcome &land_the_refusal_without_the_session(const std::string &command,
                                                                    const std::string &action,
                                                                    const std::string &message);
    //  这一条算子的答案由会话自己记一笔（它的世代号因此长一格，收尾时那一份判词也从那里取）。
    void note_what_this_call_did(session::AppSession &session, const std::string &command,
                                 const mmdm::OperatorResult &answer) {
        session.note_what_this_call_did(command, answer);
    }
    //  组合型算子的收尾是“把内层那条命令的答案交出来”：这三格读的就是“这一次交没交、交的是哪一份”，供观察口同样的规矩读（不另造一份）。
    bool the_inner_command_landed() const { return the_inner_command_landed_; }
    //  pixel_of 这一条读数算出来的那份投影：探针两条输入都要印同一行 [PIXEL-OF]，而答案的那一半（data_json）
    //  已经在算子手里算过一次 —— 这里存的就是那一次的结果，读它不重算、也不推世界。
    void remember_the_bone_pixel(const session::GizmoSession::BonePixelProjection &projection) {
        the_bone_pixel_ = projection;
    }
    const session::GizmoSession::BonePixelProjection &the_bone_pixel() const { return the_bone_pixel_; }
    //  右键那一扇门这一下搭出来的菜单：探针那一步印的是这一份（与那条算子的答案同一处来源）。
    void remember_the_row_menu(const RowMenu &menu) { the_row_menu_ = menu; }
    const RowMenu &the_row_menu() const { return the_row_menu_; }
    //  一次最外层调用开始之前清掉：它说的是“这一次”，不是“上一次”。
    void forget_the_inner_answer() { the_inner_command_landed_ = false; }
    const session::AppOutcome &the_answer_in_hand() const { return last_outcome_; }
    //  关窗走真的退出流程：关掉之后这一次调用仍答得出它关掉了（会话由这一次调用的借条交进来）。
    const session::AppOutcome &close_the_window_now(session::AppSession &session);
    //  按一个菜单项（那个 QAction 自己的槽调的就是它）。
    void run_named_action(const QString &name);
    //  这一跑能对窗口做的那五件事：每一件的实现住在用它那一族算子旁边，不都在这一个文件里。
    OperatorResult capture_a_shot(const std::string &name, const std::string &path, const std::string &surface);
    OperatorResult run_a_console_scrap(session::AppSession &session, const std::string &name, const std::string &code,
                                       const std::string &surface);
    OperatorResult press_a_menu_row(const std::string &name, const std::string &action, const std::string &surface);
    OperatorResult ask_the_person(const std::string &name, const TheQuestion &question, const std::string &surface);

    //  窗口级按键入口那一次按下的读数：这个键交给谁、键位表有没有被问过、命中了哪一行、那一行落了什么。
    struct KeyDelivery {
        bool attempted = false;
        std::string command;
        std::string action;
        std::string landed;
        std::string focus;
        std::string gesture;
        std::string gesture_axis;
        bool gesture_drag_ended = false;
        bool focus_is_a_text_input = false;
        bool reached_the_window = false;
        bool the_keymap_was_consulted = false;
        bool taken_by_the_focus_widget = false;
        bool handled = false;
        int focus_input_chars = -1;
    };
    //  带修饰键的一次按键：焦点在文本输入框时按键归那个控件，否则按键位表交给它命名的那一个菜单项。
    KeyDelivery deliver_the_key(int key, Qt::KeyboardModifiers modifiers);
    //  一次按键交到那个控件上：这一段里进来的那个键就是这一次调用自己的那一下（按键入口不再开第二次调用）。
    void hand_the_key_to(QWidget &widget, QKeyEvent &event);
    const KeyDelivery &last_key_delivery() const { return last_key_delivery_; }

    //  窗口侧的接缝：把键盘交给点名的那个控件，接完读一次焦点。它不进会话、不进工程、不进撤销栈。
    //  认不出那个名字、或者那一下焦点没落到它身上，都按名字拒绝，读回来的焦点照旧写进 focus_now。
    bool hand_the_keyboard_to(const std::string &widget, std::string *focus_now, std::string *problem);

  protected:
    void resizeEvent(QResizeEvent *event) override;
    void closeEvent(QCloseEvent *event) override;
    void showEvent(QShowEvent *event) override;
    void keyPressEvent(QKeyEvent *event) override;
    //  键位表里手势那几行在焦点控件之前被窗口收下（文本输入框那一格由 the_key_arrived 那处判定让回去）。
    bool eventFilter(QObject *watched, QEvent *event) override;

  private:
    //  这一跑的那一扇窗口，从宿主那一侧看到的那一格：有没有模态挡着。
    bool modal_is_up() override;
    //  一拍到手的那一批，以及整拍跳过的那一下。
    void take_the_batch(const session::ViewportScene &batch, const cpu_render::DisplayOptions &display);
    void the_beat_was_skipped(const cpu_render::DisplayOptions &display);
    //  缺省那条分隔位置：窗口第一次有了真实高度时按 72 / 28 摆一次，之后归鼠标与算子。
    void place_the_default_divider();
    //   属性面板那一格：停靠区、滚动区与它那三格回调（预览 / 落笔 / 取消）只在那一处装配。
    void build_the_properties_dock();
    void build_menus();
    void sync_menu_states(const session::AppState &state, const SwitchCells &display, const SwitchCells &panels);
    void apply_outcome(session::AppOutcome &outcome);
    //  状态行那一格只有这一处写法：五格挑出来的会话状态，前面一个 session:；判词取自会话携带的证据。
    std::string the_status_cells_text(const session::AppState &state) const;
    //  帮助那一份载荷挂在状态行末尾的那一段（没有就是空的）：两个写手共用它，否则后写的那个会把它抹掉。
    std::string the_help_status_suffix(const session::AppOutcome &outcome) const;
    void write_the_session_status_line(const session::AppState &state);
    //  标题栏那颗星读的是会话那一格"未存盘"；标题只在它变了的时候重设一次。
    QString the_window_title(const session::AppState &state) const;
    void the_title_follows_the_save_point(const session::AppState &state);
    void show_help_payload(const session::AppOutcome &outcome);
    //  进度格子只有这一处写法：读一次 export_progress，写进度条与取消控件、起停那只钟，并说给探针听；
    //  它答的就是刚才那一格里"作业还在跑"这件事，跟上那一半据此收起这一格。
    bool write_the_progress_cell();
    //   上不上屏只问这一扇窗口现在看不看得见；装不装配与它无关。
    bool the_window_is_on_screen() const;
    void apply_view_flags(const SwitchCells &panels);
    void refresh_panels(const OperatorAnswer &state_answer, const OperatorAnswer &rows_answer,
                        const OperatorAnswer &properties_answer, bool playing, bool the_time_view_is_this_windows);
    //  这一次按键进了窗口之后的那一段：按键位表分派（焦点在文本输入框时一个字都不问）。
    void the_key_arrived(QKeyEvent *event);

    mmdm::host::AppSessionHost &host_;
    //  上一次跟上读回来的那几份答案：视口画手柄、收尾那一份姿势与菜单行凑参数读的都是它们
    //  （控件只持"上一次答案"）。
    OperatorAnswer the_state_answer_;
    OperatorAnswer the_display_answer_;
    OperatorAnswer the_panel_answer_;
    OperatorAnswer the_handles_answer_;
    OperatorAnswer the_properties_answer_;
    session::AppOutcome last_outcome_;
    bool the_inner_command_landed_ = false;
    session::GizmoSession::BonePixelProjection the_bone_pixel_;
    RowMenu the_row_menu_;
    std::size_t geometry_handovers_ = 0;
    std::size_t beat_handovers_ = 0;
    std::unique_ptr<TheBeatClock> the_beat_;
    //   刷新自己在跑：这一格里跑出来的内层调用不再开第二次刷新。
    bool the_catch_up_is_running_ = false;
    std::size_t the_widget_refreshes_ = 0;
    long long writing_calls_since_the_refresh_ = 0;
    //   上一次跟上时窗口读到的那些值（see the_window_cells_text）：控件写的就是这一份。
    std::string the_cells_in_hand_;
    int hidden_for_ms_ = 0;
    bool hidden_scheduled_ = false;
    Viewport *viewport_ = nullptr;
    int pixels_width_ = 0;
    int pixels_height_ = 0;
    bool resyncing_pixels_ = false;
    QSplitter *central_splitter_ = nullptr;
    bool the_divider_was_placed_ = false;
    TimeView *time_view_ = nullptr;
    QDockWidget *dock_structure_ = nullptr;
    StructureTree *structure_tree_ = nullptr;
    QDockWidget *dock_properties_ = nullptr;
    QStatusBar *status_ = nullptr;
    std::string status_help_suffix_;
    //  口说给这一扇窗口听的最后一句：那一条答案自己带着它的 status 与 message，状态行读这一份。
    std::string the_last_answer_status_;
    std::string the_last_answer_message_;
    QToolButton *status_language_ = nullptr;
    QLabel *status_port_ = nullptr;
    QString window_title_;
    int language_hook_ = -1;
    QDockWidget *dock_help_ = nullptr;
    QPlainTextEdit *help_text_ = nullptr;
    HelpDisplayReport help_display_;
    QAction *action_console_ = nullptr;
    std::unique_ptr<ConsolePanel> console_;
    std::unique_ptr<WindowSessionLender> console_binding_;
    QProgressBar *progress_ = nullptr;
    QToolButton *progress_cancel_ = nullptr;
    int cancel_after_events_ = 0;
    bool cancel_injected_ = false;
    QTimer *progress_timer_ = nullptr;
    std::function<void(const session::AppExportProgressReport &)> export_progress_observer_;
    ExportProgressFeedback export_feedback_;
    std::unique_ptr<StructureView> structure_;
    std::unique_ptr<PropertiesPanel> properties_;
    KeyDelivery last_key_delivery_;
    //  这一下按键是口交回来的那一下（那一次调用正开着）：入口落到表里那一行，不再开第二次调用。
    bool the_door_delivers_this_key_ = false;
    bool console_was_visible_ = false;
};

QString menu_titles(const QMainWindow &window);

QString i18n_report(const QMainWindow &window, const QString &tag);

QString i18n_tip_report(const QMainWindow &window, const QString &tag);

QString smoke_report(const QMainWindow &window);

QString widget_dump(const QMainWindow &window);

struct ActionReport {
    bool ok = false;
    std::string lines;
    std::size_t missing = 0;
};
ActionReport action_report(const QMainWindow &window);

QString menu_state_report(const QMainWindow &window, const QString &tag = QString());

}
}
