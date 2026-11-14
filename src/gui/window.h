#pragma once

#include "gui/action_table.h"
#include "gui/console_panel.h"
#include "gui/properties_panel.h"
#include "gui/structure_view.h"
#include "gui/time_view.h"
#include "gui/viewport.h"
#include "gpu_render/offscreen_frame.h"
#include "host/host_hooks.h"
#include "host/python_script.h"
#include "host/session_host.h"
#include "operators/door.h"

#include <QtCore/QString>
#include <QtWidgets/QMainWindow>

#include <cstdint>
#include <memory>
#include <string>
#include <vector>

class QAction;
class QDockWidget;
class QLabel;
class QPlainTextEdit;
class QProgressBar;
class QSplitter;
class QStatusBar;
class QTimer;
class QToolButton;

namespace mmdm {
namespace gui {

struct KeyRow;

//   The one window this front end has. It holds the host (the three values this run stands on), the widgets that show
//   them, and the menu rows; a call of the interface layer reads it out of the environment and reads this window.
class MainWindow : public QMainWindow, public host::HostView, private operators::OperatorCallListener {
  public:
    explicit MainWindow(QWidget *parent = nullptr);
    ~MainWindow() override;

    static const char *const kTheWindowName;

    host::SessionHost &host() { return host_; }

    //   What the control port asks a window it may have to answer for: whether a dialog of this window is up (the
    //   question is asked of this window's own bookkeeping, because activeModalWidget() answers wrongly on the
    //   offscreen platform) and the pixel pair one request would draw into.
    bool modal_is_up() override;
    ViewportSite the_viewport_site() const override;
    void note_a_dialog_opened(bool opened) { a_dialog_is_up_ = opened; }
    const session::Session &the_session() const { return host_.the_session(); }

    Viewport *viewport() const { return viewport_; }
    TimeView *time_view() const { return time_view_; }
    StructureView *structure() const { return structure_.get(); }
    PropertiesPanel *properties() const { return properties_.get(); }
    ConsolePanel *console() const { return console_.get(); }
    QDockWidget *dock_structure() const { return dock_structure_; }
    QDockWidget *dock_properties() const { return dock_properties_; }
    QDockWidget *dock_help() const { return dock_help_; }
    QSplitter *central_splitter() const { return central_; }
    QPlainTextEdit *help_text() const { return help_text_; }
    QToolButton *language_button() const { return status_language_; }
    QProgressBar *progress_bar() const { return progress_; }
    QToolButton *progress_cancel_button() const { return progress_cancel_; }

    //   One call of this window: the door runs it and lands what it wrote, then the window catches up. The status the
    //   door answered with and the answer itself are handed back unchanged.
    operators::CallStatus call(const std::string &name, const operators::Params &params,
                               operators::OperatorResult &answer);

    //   One menu row: its arguments are resolved here out of the values this window shows (a switch row names the
    //   target, not the state), and the row lands on the door as one call. The answer's own line comes back. A row that
    //   lands on a script runs that file under this run's data root, on this window's session. A row whose argument is
    //   a file asks for it through this window's one dialog; when nothing could be asked or handed on, the sentence
    //   comes back in *problem and the row runs nothing.
    std::string trigger(const std::string &row_name, std::string *problem = nullptr);

    //   One file dialog, named by the kind this build declares, put on the display by the one place that does that,
    //   with this window's modal bookkeeping around it (the control port holds its queue while a dialog is up). A name
    //   this build has no kind for is refused with the ones it has.
    std::string the_path_asked_for(const std::string &kind, std::string *problem);

    //   The console's one line: a request of this window's interpreter, in the namespace the panel keeps. One request
    //   is one outermost scope, exactly like one click, so the checkpoint is pushed once when it closes.
    std::string run_the_console_line(const std::string &code);

    //   A menu row that lands on a script: the file is named relative to this run's data root, it runs on this window's
    //   session as one outermost scope, and its report comes back unchanged (a row whose file is not there is a
    //   refusal that names the path, never a silence).
    ScriptReport run_a_script_under_the_data_root(const std::string &relative_path);

    //   Put the widgets where the values now stand. It is the one place the window reads a value into a widget.
    void catch_up();
    void retranslate();

    //   The one sentence the status bar carries: the cells the session stands on, or the verdict of the last call.
    std::string the_status_text() const;
    void say(const std::string &text);
    const std::string &the_last_answer_text() const { return last_answer_text_; }
    const std::string &the_last_answer_command() const { return last_answer_command_; }

    //   The widgets' own entries: a pointer event and a key both become one call, exactly like a probe would make it.
    void the_pointer_arrived(const PointerEvent &event);
    //   One row of the keymap, run: a menu row goes through the entry a click on it uses, the viewport's keys go to
    //   that widget's keyboard call, and a row that names a call runs it with no parameters. The line comes back.
    std::string run_a_key_row(const KeyRow &row);

    long long refreshes() const { return refreshes_; }
    //   The beats that ran, and how many the schedule has counted: the second minus the first is what a stalled beat dropped.
    long long beats() const { return beats_; }
    long long beats_due() const { return beat_ordinal_; }
    int beat_lag_ms() const { return beat_lag_ms_; }
    long long beats_dropped() const { return beat_drops_; }
    void beat_once();
    void the_beat_arrived();

    //   The pane a divider call names: how many pixels it may take and how many it has now. The two panes of the
    //   central splitter share one length, the two docks share the row they stand in, so each has a range and not a
    //   number.
    struct PaneExtent {
        int minimum = 0;
        int maximum = 0;
    };
    PaneExtent the_pane_extent(session::AppPanel panel) const;
    int the_pane_pixels(session::AppPanel panel) const;
    bool the_pane_is_shown(session::AppPanel panel) const;
    bool put_the_pane_at(session::AppPanel panel, int pixels);

    //   The docks this window carries, by the name a call names one, and the dock that name stands for: structure and
    //   properties are the two the panels cell shows, the help text and the console are docks of their own.
    static std::string the_dock_names_text(const std::string &separator);
    QDockWidget *the_dock_named(const std::string &name) const;
    session::AppPanel the_cell_of_a_dock(const std::string &name) const;

    //   Which widget the keyboard goes to, by name. The names are the roster this window can hand it to right now.
    QWidget *the_widget_named(const std::string &name) const;
    std::vector<std::string> the_focusable_names() const;
    bool set_the_focus_to(const std::string &name, std::string *problem);
    std::string the_focus_name() const;
    session::View show_the_help(const std::string &payload);
    //   Two entries of one keymap: the filter takes the rows a focused widget would keep for itself, and every row the
    //   widget lets through still arrives here on its way up.
    bool eventFilter(QObject *watched, QEvent *event) override;
    void keyPressEvent(QKeyEvent *event) override;

    //   The menu rows this window built, in the order the menus hold them, with the panel toggle among them.
    const std::vector<std::string> &the_rows() const { return rows_; }
    QAction *the_row_action(const std::string &name) const;
    std::string the_menu_titles() const;
    int rows_in_the_menu(const std::string &menu) const;
    void set_the_row_tick(const std::string &name, bool on);
    bool the_row_tick(const std::string &name) const;
    //   Whether a row of this window's menus can be pressed right now: the name it lands on is in this run's table (a
    //   script row is a file this run carries), and the two rows that move the edit history say whether there is a
    //   step to move. The menu bar and a row's own context menu read this one answer.
    bool the_row_can_act(const MenuAction &row) const;

    //   A call is one scope and a script's calls are one scope together, so the window follows the values once, when
    //   the outermost scope closes -- the moment the checkpoint lands too. The calls themselves are not answered one by
    //   one: a window that did both would rebuild every panel twice per call.
    void note_the_call(const operators::OperatorCallEvent &the_call) override;
    void note_the_scope_closed(const operators::OperatorScopeReport &the_scope) override;

  protected:
    void showEvent(QShowEvent *event) override;
    void resizeEvent(QResizeEvent *event) override;

  private:
    void build_the_menus();
    void build_the_central_area();
    void build_the_docks();
    void build_the_status_bar();
    void place_the_default_divider();
    void apply_the_panels();
    //   One dock's title bar asked to close: that panel is switched off by the same call the View menu row makes.
    void the_panel_was_closed(session::AppPanel panel);
    std::vector<std::string> the_marked_rows() const;
    std::string the_main_mark() const;
    std::vector<TimelineRow> the_timeline_rows(const values::RowModel &rows) const;
    void refresh_the_properties();
    void refresh_the_menus();
    void the_title_follows_the_save_point();
    bool the_focus_is_a_text_input() const;
    std::vector<RowMenuItem> the_menu_of_the_row(const std::string &identity) const;
    std::string run_the_row_menu_item(const std::string &name, const std::string &identity);
    bool land_a_field(const std::string &component, double value, const char *phase, std::string *problem);
    ScriptInterpreter &interpreter();

    host::SessionHost host_;
    std::unique_ptr<ScriptInterpreter> interpreter_;
    //   A dialog of this window is up: the control port holds its queue while it is, and the answer is this window's
    //   own bookkeeping (the offscreen platform reports no active modal widget).
    bool a_dialog_is_up_ = false;
    //   这一跑那台离屏设备：一扇窗口一个（这类前端一个进程一扇），批次画在它上面，退出时由它说出这一跑真建过什么。
    std::unique_ptr<OffscreenFrame> offscreen_;
    Viewport *viewport_ = nullptr;
    TimeView *time_view_ = nullptr;
    QSplitter *central_ = nullptr;
    QDockWidget *dock_structure_ = nullptr;
    QDockWidget *dock_properties_ = nullptr;
    QDockWidget *dock_help_ = nullptr;
    QPlainTextEdit *help_text_ = nullptr;
    QStatusBar *status_ = nullptr;
    QLabel *status_port_ = nullptr;
    QToolButton *status_language_ = nullptr;
    QProgressBar *progress_ = nullptr;
    QToolButton *progress_cancel_ = nullptr;
    std::unique_ptr<StructureView> structure_;
    std::unique_ptr<PropertiesPanel> properties_;
    std::unique_ptr<ConsolePanel> console_;
    void start_the_beat();
    void stop_the_beat();
    void arm_the_next_beat(std::int64_t now_ns);

    QTimer *the_beat_ = nullptr;
    //   The schedule the beat is due on: the moment beat zero was due, the number of the last beat that arrived, and how
    //   late that one was.
    std::int64_t beat_anchor_ns_ = 0;
    long long beat_ordinal_ = 0;
    int beat_lag_ms_ = 0;
    long long beat_drops_ = 0;
    std::vector<std::string> rows_;
    std::string last_answer_text_;
    std::string last_answer_command_;
    std::string status_text_;
    std::string the_reading_in_hand_;
    bool the_divider_was_placed_ = false;
    bool catching_up_ = false;
    bool in_the_beat_ = false;
    long long refreshes_ = 0;
    long long beats_ = 0;
};

//   The window this run has: the calls of this layer read it out of the environment, because a Qt widget tree is not
//   one of the three values and a call cannot be handed it.
MainWindow *the_window_of_this_run();
void note_the_window(MainWindow &window);
void forget_the_window(MainWindow &window);

}
}
