#pragma once

#include "gui/action_table.h"
#include "gui/console_panel.h"
#include "gui/menu_model.h"
#include "gui/properties_panel.h"
#include "gui/rows_model.h"
#include "gui/structure_view.h"
#include "gui/time_view.h"
#include "gui/viewport.h"

#include "gui/palette.h"
#include "gui/selection_paint.h"
#include "gui/window_gesture.h"
#include "gpu_render/offscreen_frame.h"
#include "host/host_hooks.h"
#include "host/python_script.h"
#include "host/session_host.h"
#include "operators/door.h"

#include <QtCore/QHash>
#include <QtCore/QObject>
#include <QtCore/QPointer>
#include <QtCore/QString>
#include <QtCore/QVariantMap>
#include <QtGui/QColor>
#include <QtGui/QPalette>

#include <array>
#include <cstdint>
#include <map>
#include <memory>
#include <string>
#include <vector>

class QQmlApplicationEngine;
class QQuickWindow;
class QTimer;

namespace mmdm {
namespace gui {

//   Every fact this window shows as one value: a pure function of the session, its history, the language this run speaks
//   and the few cells the window owns itself (the help text a call handed it, the sentence it last said). A publish
//   recomputes it, compares it whole with the one it published last, and tells the scene only about the cells that moved.
struct TheProjection {
    //   One row of the table as both panels draw it.
    struct Row {
        std::string identity;
        std::string name;
        std::string parent;
        int indent = 0;
        values::RowClass kind = values::RowClass::Model;
        bool aggregate = false;
        std::vector<int> keys;
        bool operator==(const Row &other) const {
            return identity == other.identity && name == other.name && parent == other.parent &&
                   indent == other.indent && kind == other.kind && aggregate == other.aggregate && keys == other.keys;
        }
    };
    //   One row of this window's menus: the two cells the session answers.
    struct Menu {
        std::string name;
        bool checked = false;
        bool enabled = true;
        bool operator==(const Menu &other) const {
            return name == other.name && checked == other.checked && enabled == other.enabled;
        }
    };

    std::string title;
    std::string status;
    std::string help;
    std::string language;
    bool viewport_shown = true;
    bool timeline_shown = true;
    bool structure_shown = true;
    bool properties_shown = true;
    bool console_shown = false;
    bool help_shown = false;
    std::vector<Row> rows;
    std::vector<std::string> marked;
    std::string main;
    session::KeySelection selected_keys;
    int start_frame = 0;
    int max_key_frame = 0;
    int fps = 0;
    int playhead = 0;
    bool playing = false;
    bool gizmo = true;
    bool grid = true;
    bool axes = true;
    bool bones = false;
    bool physics = false;
    bool attached = false;
    std::string preview;
    bool can_undo = false;
    bool can_redo = false;
    std::vector<Menu> menus;
    std::string state_reading;
    std::string properties_reading;

    bool operator==(const TheProjection &) const = default;
};

//   A menu row the scene writes itself: the name it carries, the menu it stands in, and the words the one translation
//   pass put on it. It says what it is; what a table row lands on is the table's own fact, not the scene's.
struct SceneMenuRow {
    std::string name;
    std::string menu;
    std::string label;
    std::string shortcut;
};

//   The one window this front end has: the host it stands on, the five panels it shows, the menu table it answers
//   from, the names it can hand the keyboard to, and the beat that moves the playhead. It is a QObject because the
//   window is drawn by the QML scene; the scene is handed to it, never guessed.
class MainWindow : public QObject, public host::HostView, public CommandFront, private operators::OperatorCallListener {
    Q_OBJECT
    Q_PROPERTY(QString title READ title_text NOTIFY title_text_changed)
    Q_PROPERTY(QString statusText READ status_text_q NOTIFY status_text_changed)
    Q_PROPERTY(QString languageText READ language_text_q NOTIFY language_changed)
    Q_PROPERTY(QVariantMap menuTitles READ menu_titles NOTIFY language_changed)
    Q_PROPERTY(QVariantMap dockTitles READ dock_titles NOTIFY language_changed)
    Q_PROPERTY(bool viewportVisible READ viewport_is_shown NOTIFY panels_changed)
    Q_PROPERTY(bool timelineVisible READ timeline_is_shown NOTIFY panels_changed)
    Q_PROPERTY(bool structureVisible READ structure_is_shown NOTIFY panels_changed)
    Q_PROPERTY(bool propertiesVisible READ properties_are_shown NOTIFY panels_changed)
    Q_PROPERTY(bool consoleVisible READ console_is_shown NOTIFY panels_changed)
    Q_PROPERTY(bool helpVisible READ help_is_shown NOTIFY panels_changed)
    Q_PROPERTY(bool gizmoVisible READ gizmo_visible NOTIFY display_changed)
    Q_PROPERTY(bool gridVisible READ grid_visible NOTIFY display_changed)
    Q_PROPERTY(bool axesVisible READ axes_visible NOTIFY display_changed)
    Q_PROPERTY(bool bonesVisible READ bones_visible NOTIFY display_changed)
    Q_PROPERTY(bool physicsOn READ physics_on NOTIFY physics_changed)
    Q_PROPERTY(bool attached READ attached NOTIFY attached_changed)
    Q_PROPERTY(QString previewName READ preview_name_q NOTIFY preview_changed)
    Q_PROPERTY(bool playing READ playing NOTIFY playing_changed)
    Q_PROPERTY(bool canUndo READ can_undo NOTIFY history_changed)
    Q_PROPERTY(bool canRedo READ can_redo NOTIFY history_changed)
    Q_PROPERTY(bool commandsReady READ commands_ready NOTIFY commands_changed)
    Q_PROPERTY(QString commandsProblem READ commands_problem_q NOTIFY commands_changed)
    Q_PROPERTY(QString helpText READ help_text_q NOTIFY help_text_changed)
    Q_PROPERTY(int panelInset READ panel_inset CONSTANT)
    Q_PROPERTY(QObject *rowsModel READ rows_model_object CONSTANT)
    Q_PROPERTY(QObject *menuModel READ menu_model_object CONSTANT)
    Q_PROPERTY(StructureView *structureView READ structure CONSTANT)
    Q_PROPERTY(TimeView *timeView READ time_view CONSTANT)
    Q_PROPERTY(PropertiesPanel *propertiesPanel READ properties CONSTANT)
    Q_PROPERTY(ConsolePanel *consolePanel READ console CONSTANT)
    Q_PROPERTY(QColor colorWindow READ color_window CONSTANT)
    Q_PROPERTY(QColor colorWindowText READ color_window_text CONSTANT)
    Q_PROPERTY(QColor colorDisabledText READ color_disabled_text CONSTANT)
    Q_PROPERTY(QColor colorText READ color_text CONSTANT)
    Q_PROPERTY(QColor colorMid READ color_mid CONSTANT)
    Q_PROPERTY(QColor colorButton READ color_button CONSTANT)
    Q_PROPERTY(QColor colorLink READ color_link CONSTANT)
    Q_PROPERTY(QColor colorHighlight READ color_highlight CONSTANT)
    Q_PROPERTY(QColor colorHighlightedText READ color_highlighted_text CONSTANT)
    Q_PROPERTY(QColor colorBase READ color_base CONSTANT)
    Q_PROPERTY(QColor colorAlternateBase READ color_alternate_base CONSTANT)
    Q_PROPERTY(QColor colorRowBand READ color_row_band CONSTANT)
    Q_PROPERTY(QColor colorSelectedKey READ color_selected_key CONSTANT)
    Q_PROPERTY(QColor colorSelectionMain READ color_selection_main CONSTANT)
    Q_PROPERTY(QColor colorSelectionMember READ color_selection_member CONSTANT)
    Q_PROPERTY(QColor colorSelectionText READ color_selection_text CONSTANT)
    Q_PROPERTY(QColor colorCheckFill READ color_check_fill CONSTANT)
    Q_PROPERTY(QColor colorCheckText READ color_check_text CONSTANT)

  public:
    explicit MainWindow(QObject *parent = nullptr);
    ~MainWindow() override;

    static const char *const kTheWindowName;

    //   The one margin a panel keeps from its own frame: its title, its column headers and its rows all stand on it.
    static constexpr int kPanelInset = 8;
    int panel_inset() const { return kPanelInset; }

    //   Where this window's own warnings go: the one line of Qt's own that a run without a console would lose.
    static void print_qt_message(QtMsgType type, const QMessageLogContext &context, const QString &text);

    host::SessionHost &host() { return host_; }

    //   A command of this window opens the door a script opens, and what it failed with goes onto the one line every other
    //   failure of this window goes to.
    std::unique_ptr<operators::OperatorDoor::ScriptScope> open_a_command_scope() override;
    void command_failed(const std::string &line) override;

    //   What the control port asks a window it may have to answer for: whether a native modal is up (Qt's modal
    //   stack), and the pixel pair one request would draw into. That pair is the viewport's own canvas and not a
    //   second reading of the item's geometry: the host port still declares the question, so this window answers it
    //   from the one canvas.
    bool modal_is_up() override;
    ViewportSite viewport_site() const override;
    const session::Session &session() const { return host_.session(); }

    Viewport *viewport() const;
    TimeView *time_view() const { return time_view_.get(); }
    StructureView *structure() const { return structure_.get(); }
    PropertiesPanel *properties() const { return properties_.get(); }
    ConsolePanel *console() const { return console_.get(); }

    //   One call of this window: the door runs it and lands what it wrote, then the window catches up.
    operators::CallStatus call(const std::string &name, const operators::Params &params,
                               operators::OperatorResult &answer);

    //   One menu row: its arguments are resolved here out of the values this window shows, and the row lands on the
    //   door as one call. The answer's own line comes back; a row that cannot run says why in *problem.
    std::string trigger(const std::string &row_name, std::string *problem = nullptr);

    //   One row of this window's menus, by the stable name a click or a key gives it: the scene's own Action, which is
    //   the one object both roads trigger. A name this scene writes no row for says so and runs nothing.
    std::string run_menu_row(const std::string &name, std::string *problem = nullptr);

    std::string run_console_line(const std::string &code);
    ScriptReport run_a_script_under_data_root(const std::string &relative_path);
    //   The one thing this window does with a gesture of the time view: it hands the gesture to the script this program
    //   carries, which reads time_gesture and decides what to write. The window decides nothing itself.
    void run_time_gesture();

    //   One publish, and the one entry a scope close, a click and the refresh call all take: the projection is recomputed,
    //   compared whole with the one this window published last, and only the cells that moved are told to the scene.
    //   Nothing moved says nothing.
    void catch_up();
    //   The language is one cell of that projection, so a language call takes the same entry rather than a second fill.
    void retranslate();

    //   The judge the old mechanism left behind: the cells a publish would tell right now, named by the publish table.
    //   Empty says the scene holds every fact of the session. A difference the table cannot name is published under the
    //   one name below, because that is a cell of the projection with no row to tell anyone about it.
    std::vector<std::string> unpublished_cells();
    static const char *const kACellNoRowNames;

    //   What a publish costs this thread, measured between its first and its last line: recorded in a ring, never judged.
    struct PublishTiming {
        long long publishes = 0;
        long long scopes = 0;
        long long notifies = 0;
        long long samples = 0;
        long long last_us = 0;
        long long median_us = 0;
        long long p95_us = 0;
    };
    PublishTiming publish_timing() const;
    std::vector<long long> publish_samples_us() const;

    std::string status_text() const;
    void say(const std::string &text);
    const std::string &last_answer_text() const { return last_answer_text_; }
    const std::string &last_answer_command() const { return last_answer_command_; }

    void pointer_arrived(const PointerEvent &event);

    long long refreshes() const { return publishes_; }
    long long beats() const { return beats_; }
    long long beats_due() const { return beat_ordinal_; }
    int beat_lag_ms() const { return beat_lag_ms_; }
    long long beats_dropped() const { return beat_drops_; }
    void beat_once();
    void beat_arrived();

    //   The pane a divider call names: how many pixels it may take and how many it has now. The two panes of the
    //   central split share one length, so each has a range and not a number.
    struct PaneExtent {
        int minimum = 0;
        int maximum = 0;
    };
    PaneExtent pane_extent(session::AppPanel panel) const;
    int pane_pixels(session::AppPanel panel) const;
    bool pane_is_shown(session::AppPanel panel) const;
    bool put_pane_at(session::AppPanel panel, int pixels);

    //   The panels this window carries, by the name a call names one, and the cell that name stands for.
    static std::string dock_names_text(const std::string &separator);
    session::AppPanel cell_of_a_dock(const std::string &name) const;
    //   How many times this panel's close was asked for (a deferred close is one request, counted once).
    long long closes_of(session::AppPanel panel) const;
    void panel_was_closed(session::AppPanel panel);

    //   Which item the keyboard goes to, by name. The names are the roster this window can hand it to right now.
    QObject *widget_named(const std::string &name) const;
    std::vector<std::string> focusable_names() const;
    bool set_focus_to(const std::string &name, std::string *problem);
    std::string focus_name() const;
    session::View show_help(const std::string &payload);

    //   The rows the scene writes itself, in the order the menu bar holds them.
    std::vector<SceneMenuRow> scene_menu_rows() const;
    //   The menu rows this window built, in the order the menus hold them.
    const std::vector<std::string> &rows() const { return rows_; }
    const MenuRow *row(const std::string &name) const;
    std::string menu_title_lines() const;
    int rows_in_menu(const std::string &menu) const;
    void set_row_tick(const std::string &name, bool on);
    bool row_tick(const std::string &name) const;
    bool row_can_act(const MenuAction &row) const;

    void note_call(const operators::OperatorCallEvent &call) override;
    void note_scope_closed(const operators::OperatorScopeReport &scope) override;

    //   The QML side of this window: it hands the scene over once, registers every item a call may name, and calls
    //   these entries back. Nothing here climbs the object tree to find something.
    Q_INVOKABLE void attach_window(QQuickWindow *window);
    QQuickWindow *window() const { return window_.data(); }
    Q_INVOKABLE void register_named(const QString &name, QObject *item);
    Q_INVOKABLE void menu_row_triggered(const QString &name);
    //   The scene's half of the key entry: a press the item that holds the keyboard let go, answered by the keymap
    //   (true = the table took it). The other half is the filter every key of this window passes first.
    Q_INVOKABLE bool key_pressed(int key, int modifiers);
    bool eventFilter(QObject *watched, QEvent *event) override;
    Q_INVOKABLE void close_panel(const QString &name);
    Q_INVOKABLE void language_pressed();
    Q_INVOKABLE void progress_cancel_pressed();

    //   The window's own commands as calls, each handed the target it writes: a menu row asks for something to be in
    //   a named state instead of working that state out of the one it finds. A row that holds a cell hands its own new
    //   state in (the checked a QML row carries), and what the call answered is what the row shows.
    Q_INVOKABLE void newProject();
    Q_INVOKABLE void undo();
    Q_INVOKABLE void redo();
    Q_INVOKABLE void keypose();
    Q_INVOKABLE void stepFrame(int frames);
    Q_INVOKABLE void setPanel(const QString &name, bool on);
    Q_INVOKABLE void setDisplay(const QString &name, bool on);
    Q_INVOKABLE void setPhysics(bool on);
    Q_INVOKABLE void setAttached(bool on);
    Q_INVOKABLE void setPreview(const QString &name);
    Q_INVOKABLE void setPlaying(bool on);
    Q_INVOKABLE void resetPhysics();
    Q_INVOKABLE void helpUsage();
    Q_INVOKABLE void helpAbout();
    //   The data root's commands module hands this window the object its File menu calls, once, at startup; what it
    //   published is what the six rows that run a command are switched on for.
    Q_INVOKABLE void publish_commands(QObject *commands);

    QString title_text() const { return QString::fromStdString(published_.title); }
    QString status_text_q() const { return QString::fromStdString(published_.status); }
    QString language_text_q() const;
    QVariantMap menu_titles() const;
    QVariantMap dock_titles() const;
    QString help_text_q() const { return QString::fromStdString(published_.help); }
    QObject *rows_model_object() { return rows_model_.get(); }
    QObject *menu_model_object() { return menu_model_.get(); }

    bool viewport_is_shown() const { return published_.viewport_shown; }
    bool timeline_is_shown() const { return published_.timeline_shown; }
    bool structure_is_shown() const { return published_.structure_shown; }
    bool properties_are_shown() const { return published_.properties_shown; }
    bool console_is_shown() const { return published_.console_shown; }
    bool help_is_shown() const { return published_.help_shown; }

    bool gizmo_visible() const { return published_.gizmo; }
    bool grid_visible() const { return published_.grid; }
    bool axes_visible() const { return published_.axes; }
    bool bones_visible() const { return published_.bones; }
    bool physics_on() const { return published_.physics; }
    bool attached() const { return published_.attached; }
    QString preview_name_q() const { return QString::fromStdString(published_.preview); }
    bool playing() const { return published_.playing; }
    bool can_undo() const { return published_.can_undo; }
    bool can_redo() const { return published_.can_redo; }
    bool commands_ready() const { return commands_ready_; }
    QString commands_problem_q() const { return QString::fromStdString(commands_problem_); }

    QColor color_window() const { return application_colour(QPalette::Window); }
    QColor color_window_text() const { return application_colour(QPalette::WindowText); }
    QColor color_disabled_text() const { return application_colour(QPalette::Disabled, QPalette::WindowText); }
    QColor color_text() const { return application_colour(QPalette::Text); }
    QColor color_mid() const { return application_colour(QPalette::Mid); }
    QColor color_button() const { return application_colour(QPalette::Button); }
    QColor color_link() const { return application_colour(QPalette::Link); }
    QColor color_highlight() const { return application_colour(QPalette::Highlight); }
    QColor color_highlighted_text() const { return application_colour(QPalette::HighlightedText); }
    QColor color_base() const { return application_colour(QPalette::Base); }
    QColor color_alternate_base() const { return application_colour(QPalette::AlternateBase); }
    QColor color_row_band() const { return row_band_colour(); }
    QColor color_selected_key() const { return selected_key_fill(); }
    QColor color_selection_main() const { return selection_fill(true); }
    QColor color_selection_member() const { return selection_fill(false); }
    QColor color_selection_text() const { return selection_text(); }
    QColor color_check_fill() const { return check_paint().fill; }
    QColor color_check_text() const { return check_paint().text; }

  signals:
    void title_text_changed();
    void status_text_changed();
    void language_changed();
    void panels_changed();
    void help_text_changed();
    void display_changed();
    void physics_changed();
    void attached_changed();
    void preview_changed();
    void playing_changed();
    void history_changed();
    void commands_changed();
    void pane_requested(const QString &panel, int pixels);

  private:
    void load_scene();
    void load_commands();
    //   The one pass that puts this run's words on the scene's own menu rows and titles, read from their object names.
    void translate_scene();
    void build_menu_rows();
    //   The one pass that runs once the scene is up: every menu row a key lands on is asked for by name, and the ones
    //   this scene never wrote are said on stderr and the status line instead of being found out by pressing that key.
    void check_keymap_targets();
    void one_row_of_table(const MenuAction &row, bool *checkable, bool *checked) const;
    void shut_panel(session::AppPanel panel);
    std::vector<RowMenuItem> menu_of_row(const std::string &identity) const;
    std::string run_row_menu_item(const std::string &name, const std::string &identity);
    //   One call landed the way a menu row lands it: what the answer said, and the line the scene shows when it refused.
    std::string land_a_call(const std::string &name, const operators::Params &params);
    bool land_a_field(const std::string &component, double value, const std::string &phase, std::string *problem);
    //   A step of a cell: how many notches one arrow or one drag pixel went. A pose cell's step is the properties
    //   call's own (the number is held as the candidate there); a weight and a framing number are held through the
    //   doors of their own, so their step lands as the number the panel moved the cell to.
    bool step_a_field(const std::string &component, double notches, std::string *problem);
    ScriptInterpreter &interpreter();
    void start_beat();
    void stop_beat();
    void arm_next_beat(std::int64_t now_ns);

    //   The publish: the whole projection of this instant, the one write per cell of the table below, and the reading of
    //   what it cost. A publish adds no device work, waits for no other thread and starts no event loop of its own.
    TheProjection projection_now();
    void publish_projection();
    void record_publish(long long micros);

    //   One row of the publish table: the cell of the projection it answers for, the one question "did it move", and the
    //   one write that tells the scene. The table is the whole list of what a publish says, and the roadmap the self-test
    //   reads to name what it found.
    struct ThePublish {
        const char *cell;
        bool (*moved)(const TheProjection &was, const TheProjection &now);
        void (MainWindow::*tell)(const TheProjection &was, const TheProjection &now);
    };
    static const std::vector<ThePublish> &publish_table();
    void tell_title(const TheProjection &was, const TheProjection &now);
    void tell_status(const TheProjection &was, const TheProjection &now);
    void tell_help(const TheProjection &was, const TheProjection &now);
    void tell_language(const TheProjection &was, const TheProjection &now);
    void tell_panels(const TheProjection &was, const TheProjection &now);
    void tell_rows(const TheProjection &was, const TheProjection &now);
    void tell_timeline(const TheProjection &was, const TheProjection &now);
    void tell_menus(const TheProjection &was, const TheProjection &now);
    void tell_readings(const TheProjection &was, const TheProjection &now);
    void tell_display(const TheProjection &was, const TheProjection &now);
    void tell_physics(const TheProjection &was, const TheProjection &now);
    void tell_attached(const TheProjection &was, const TheProjection &now);
    void tell_preview(const TheProjection &was, const TheProjection &now);
    void tell_history(const TheProjection &was, const TheProjection &now);

    host::SessionHost host_;
    std::unique_ptr<ScriptInterpreter> interpreter_;
    std::unique_ptr<OffscreenFrame> offscreen_;

    std::unique_ptr<RowsModel> rows_model_;
    std::unique_ptr<MenuModel> menu_model_;
    std::unique_ptr<StructureView> structure_;
    std::unique_ptr<TimeView> time_view_;
    std::unique_ptr<PropertiesPanel> properties_;
    std::unique_ptr<ConsolePanel> console_;

    QHash<QString, QPointer<QObject>> named_;
    QPointer<QQuickWindow> window_;
    std::unique_ptr<QQmlApplicationEngine> engine_;

    QTimer *beat_ = nullptr;
    std::int64_t beat_anchor_ns_ = 0;
    long long beat_ordinal_ = 0;
    int beat_lag_ms_ = 0;
    long long beat_drops_ = 0;

    std::vector<std::string> rows_;
    std::string last_answer_text_;
    std::string last_answer_command_;
    //   The two cells this window owns rather than reads: the help text a call handed it, and the sentence it said that
    //   the session's own status line does not say (a refusal). Both are inputs of the projection, not copies of it.
    std::string help_text_;
    std::string notice_;
    //   The commands object this run published, whether it arrived, and the sentence that says why it did not.
    QPointer<QObject> commands_;
    bool commands_ready_ = false;
    std::string commands_problem_;
    std::map<session::AppPanel, long long> panel_closes_;
    bool in_beat_ = false;
    long long beats_ = 0;

    //   The projection this window published last, and what publishing it cost. The copy is the one the scene reads: it
    //   is kept honest by recomputing and comparing, not by anyone remembering to overwrite a control.
    TheProjection published_;
    bool publishing_ = false;
    long long publishes_ = 0;
    long long scopes_ = 0;
    long long notifies_ = 0;
    static constexpr int kTheRingSize = 256;
    std::array<long long, kTheRingSize> publish_us_{};
    int publish_us_at_ = 0;
    long long publish_samples_ = 0;
    long long publish_us_last_ = 0;
};

//   The two questions the Edit menu's rows and the two history cells both ask of the undo stack.
inline bool undo_is_available(const session::EditStack &stack) { return stack.cursor() > 0; }
inline bool redo_is_available(const session::EditStack &stack) { return stack.cursor() < stack.depth(); }

//   The window this run has: the calls of this layer read it out of the environment, because the scene is not one of
//   the three values and a call cannot be handed it.
MainWindow *window_of_this_run();
void note_window(MainWindow &window);
void forget_window(MainWindow &window);

}
}
