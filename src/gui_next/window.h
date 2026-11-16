#pragma once

#include "gui_next/action_table.h"
#include "gui_next/console_panel.h"
#include "gui_next/menu_model.h"
#include "gui_next/properties_panel.h"
#include "gui_next/rows_model.h"
#include "gui_next/structure_view.h"
#include "gui_next/time_view.h"
#include "gui_next/viewport.h"

#include "gui_next/palette.h"
#include "gui_next/window_gesture.h"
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

//   The one window this front end has: the host it stands on, the five panels it shows, the menu table it answers
//   from, the names it can hand the keyboard to, and the beat that moves the playhead. It is a QObject because the
//   window is drawn by the QML scene; the scene is handed to it, never guessed.
class MainWindow : public QObject, public host::HostView, private operators::OperatorCallListener {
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
    Q_PROPERTY(QString helpText READ help_text_q NOTIFY help_text_changed)
    Q_PROPERTY(QObject *rowsModel READ rows_model_object CONSTANT)
    Q_PROPERTY(QObject *menuModel READ menu_model_object CONSTANT)
    Q_PROPERTY(StructureView *structureView READ structure CONSTANT)
    Q_PROPERTY(TimeView *timeView READ time_view CONSTANT)
    Q_PROPERTY(PropertiesPanel *propertiesPanel READ properties CONSTANT)
    Q_PROPERTY(ConsolePanel *consolePanel READ console CONSTANT)
    Q_PROPERTY(QColor colorWindow READ color_window CONSTANT)
    Q_PROPERTY(QColor colorWindowText READ color_window_text CONSTANT)
    Q_PROPERTY(QColor colorText READ color_text CONSTANT)
    Q_PROPERTY(QColor colorMid READ color_mid CONSTANT)
    Q_PROPERTY(QColor colorLink READ color_link CONSTANT)
    Q_PROPERTY(QColor colorHighlight READ color_highlight CONSTANT)
    Q_PROPERTY(QColor colorHighlightedText READ color_highlighted_text CONSTANT)
    Q_PROPERTY(QColor colorBase READ color_base CONSTANT)
    Q_PROPERTY(QColor colorAlternateBase READ color_alternate_base CONSTANT)
    Q_PROPERTY(QColor colorRowBand READ color_row_band CONSTANT)
    Q_PROPERTY(QColor colorSelectionMain READ color_selection_main CONSTANT)
    Q_PROPERTY(QColor colorSelectionMember READ color_selection_member CONSTANT)
    Q_PROPERTY(QColor colorSelectionText READ color_selection_text CONSTANT)
    Q_PROPERTY(QColor colorCheckFill READ color_check_fill CONSTANT)
    Q_PROPERTY(QColor colorCheckText READ color_check_text CONSTANT)

  public:
    explicit MainWindow(QObject *parent = nullptr);
    ~MainWindow() override;

    static const char *const kTheWindowName;

    //   Where this window's own warnings go: the one line of Qt's own that a run without a console would lose.
    static void print_the_qt_message(QtMsgType type, const QMessageLogContext &context, const QString &text);

    host::SessionHost &host() { return host_; }

    //   What the control port asks a window it may have to answer for: whether a dialog of this window is up (the
    //   question is asked of this window's own bookkeeping, because the offscreen platform answers it wrongly) and the
    //   pixel pair one request would draw into.
    bool modal_is_up() override;
    ViewportSite the_viewport_site() const override;
    void note_a_dialog_opened(bool opened) { a_dialog_is_up_ = opened; }
    const session::Session &the_session() const { return host_.the_session(); }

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

    //   One file dialog, named by the kind this build declares, put on the display by the one place that does that,
    //   with this window's modal bookkeeping around it (the control port holds its queue while a dialog is up).
    std::string the_path_asked_for(const std::string &kind, std::string *problem);

    std::string run_the_console_line(const std::string &code);
    ScriptReport run_a_script_under_the_data_root(const std::string &relative_path);

    void catch_up();
    void retranslate();

    std::string the_status_text() const;
    void say(const std::string &text);
    const std::string &the_last_answer_text() const { return last_answer_text_; }
    const std::string &the_last_answer_command() const { return last_answer_command_; }

    void the_pointer_arrived(const PointerEvent &event);

    long long refreshes() const { return refreshes_; }
    long long beats() const { return beats_; }
    long long beats_due() const { return beat_ordinal_; }
    int beat_lag_ms() const { return beat_lag_ms_; }
    long long beats_dropped() const { return beat_drops_; }
    void beat_once();
    void the_beat_arrived();

    //   The pane a divider call names: how many pixels it may take and how many it has now. The two panes of the
    //   central split share one length, so each has a range and not a number.
    struct PaneExtent {
        int minimum = 0;
        int maximum = 0;
    };
    PaneExtent the_pane_extent(session::AppPanel panel) const;
    int the_pane_pixels(session::AppPanel panel) const;
    bool the_pane_is_shown(session::AppPanel panel) const;
    bool put_the_pane_at(session::AppPanel panel, int pixels);

    //   The panels this window carries, by the name a call names one, and the cell that name stands for.
    static std::string the_dock_names_text(const std::string &separator);
    session::AppPanel the_cell_of_a_dock(const std::string &name) const;
    //   How many times this panel's close was asked for (a deferred close is one request, counted once).
    long long the_closes_of(session::AppPanel panel) const;
    void the_panel_was_closed(session::AppPanel panel);

    //   Which item the keyboard goes to, by name. The names are the roster this window can hand it to right now.
    QObject *the_widget_named(const std::string &name) const;
    std::vector<std::string> the_focusable_names() const;
    bool set_the_focus_to(const std::string &name, std::string *problem);
    std::string the_focus_name() const;
    session::View show_the_help(const std::string &payload);

    //   The menu rows this window built, in the order the menus hold them.
    const std::vector<std::string> &the_rows() const { return rows_; }
    const MenuRow *the_row(const std::string &name) const;
    std::string the_menu_titles() const;
    int rows_in_the_menu(const std::string &menu) const;
    void set_the_row_tick(const std::string &name, bool on);
    bool the_row_tick(const std::string &name) const;
    bool the_row_can_act(const MenuAction &row) const;

    void note_the_call(const operators::OperatorCallEvent &the_call) override;
    void note_the_scope_closed(const operators::OperatorScopeReport &the_scope) override;

    //   The QML side of this window: it hands the scene over once, registers every item a call may name, and calls
    //   these entries back. Nothing here climbs the object tree to find something.
    Q_INVOKABLE void attach_window(QQuickWindow *window);
    QQuickWindow *the_window() const { return window_.data(); }
    Q_INVOKABLE void register_named(const QString &name, QObject *item);
    Q_INVOKABLE void menu_row_triggered(const QString &name);
    //   The scene's half of the key entry: a press the item that holds the keyboard let go, answered by the keymap
    //   (true = the table took it). The other half is the filter every key of this window passes first.
    Q_INVOKABLE bool key_pressed(int key, int modifiers);
    bool eventFilter(QObject *watched, QEvent *event) override;
    Q_INVOKABLE void close_the_panel(const QString &name);
    Q_INVOKABLE void console_line_entered(const QString &code);
    Q_INVOKABLE void language_pressed();
    Q_INVOKABLE void progress_cancel_pressed();

    QString title_text() const { return QString::fromStdString(title_text_); }
    QString status_text_q() const { return QString::fromStdString(status_text_); }
    QString language_text_q() const;
    QVariantMap menu_titles() const;
    QVariantMap dock_titles() const;
    QString help_text_q() const { return QString::fromStdString(help_text_); }
    QObject *rows_model_object() { return rows_model_.get(); }
    QObject *menu_model_object() { return menu_model_.get(); }

    bool viewport_is_shown() const { return viewport_is_shown_; }
    bool timeline_is_shown() const { return timeline_is_shown_; }
    bool structure_is_shown() const { return structure_is_shown_; }
    bool properties_are_shown() const { return properties_is_shown_; }
    bool console_is_shown() const { return console_is_shown_; }
    bool help_is_shown() const { return help_is_shown_; }

    QColor color_window() const { return the_application_colour(QPalette::Window); }
    QColor color_window_text() const { return the_application_colour(QPalette::WindowText); }
    QColor color_text() const { return the_application_colour(QPalette::Text); }
    QColor color_mid() const { return the_application_colour(QPalette::Mid); }
    QColor color_link() const { return the_application_colour(QPalette::Link); }
    QColor color_highlight() const { return the_application_colour(QPalette::Highlight); }
    QColor color_highlighted_text() const { return the_application_colour(QPalette::HighlightedText); }
    QColor color_base() const { return the_application_colour(QPalette::Base); }
    QColor color_alternate_base() const { return the_application_colour(QPalette::AlternateBase); }
    QColor color_row_band() const { return the_row_band_colour(); }
    QColor color_selection_main() const { return the_selection_fill(true); }
    QColor color_selection_member() const { return the_selection_fill(false); }
    QColor color_selection_text() const { return the_selection_text(); }
    QColor color_check_fill() const { return the_check_paint().fill; }
    QColor color_check_text() const { return the_check_paint().text; }

  signals:
    void title_text_changed();
    void status_text_changed();
    void language_changed();
    void panels_changed();
    void help_text_changed();
    void pane_requested(const QString &panel, int pixels);

  private:
    void load_the_scene();
    void build_the_menu_rows();
    void the_one_row_of_the_table(const MenuAction &row, bool *checkable, bool *checked) const;
    void apply_the_panels();
    void shut_the_panel(session::AppPanel panel);
    std::vector<std::string> the_marked_rows() const;
    std::string the_main_mark() const;
    std::vector<TimelineRow> the_timeline_rows(const values::RowModel &rows) const;
    void refresh_the_properties();
    void refresh_the_menus();
    void the_title_follows_the_save_point();
    std::vector<RowMenuItem> the_menu_of_the_row(const std::string &identity) const;
    std::string run_the_row_menu_item(const std::string &name, const std::string &identity);
    bool land_a_field(const std::string &component, double value, const char *phase, std::string *problem);
    ScriptInterpreter &interpreter();
    void start_the_beat();
    void stop_the_beat();
    void arm_the_next_beat(std::int64_t now_ns);

    host::SessionHost host_;
    std::unique_ptr<ScriptInterpreter> interpreter_;
    bool a_dialog_is_up_ = false;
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

    QTimer *the_beat_ = nullptr;
    std::int64_t beat_anchor_ns_ = 0;
    long long beat_ordinal_ = 0;
    int beat_lag_ms_ = 0;
    long long beat_drops_ = 0;

    std::vector<std::string> rows_;
    std::string last_answer_text_;
    std::string last_answer_command_;
    std::string status_text_;
    std::string title_text_;
    std::string help_text_;
    bool viewport_is_shown_ = true;
    bool timeline_is_shown_ = true;
    bool structure_is_shown_ = true;
    bool properties_is_shown_ = true;
    bool console_is_shown_ = false;
    bool help_is_shown_ = false;
    std::map<session::AppPanel, long long> panel_closes_;
    bool catching_up_ = false;
    bool in_the_beat_ = false;
    long long refreshes_ = 0;
    long long beats_ = 0;
};

//   The window this run has: the calls of this layer read it out of the environment, because the scene is not one of
//   the three values and a call cannot be handed it.
MainWindow *the_window_of_this_run();
void note_the_window(MainWindow &window);
void forget_the_window(MainWindow &window);

}
}
