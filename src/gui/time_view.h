#pragma once

#include "gui/rows_model.h"

#include <QtCore/QObject>
#include <QtCore/QRect>
#include <QtCore/QSortFilterProxyModel>
#include <QtCore/QString>

class QTimer;

#include <functional>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {

//   The three ways the time view chooses which rows it shows. The names live here beside the panel, because the calls
//   of this layer refuse an unknown one by naming these.
enum class RowFilter { Selected, WithKeys, All };

const char *row_filter_name(RowFilter filter);
bool row_filter_named(const std::string &name, RowFilter *out);
std::string row_filter_names_text(const std::string &separator);

class TimeView;

//   The time view's own reading of the shared row table: the three ways it chooses rows are this view's cells, so they
//   live on a filter over that one table instead of on a second copy of the rows. Which rows pass is the view's answer,
//   because the chain a selected row hangs under is read off that same table.
class TimeRowsFilter : public QSortFilterProxyModel {
    Q_OBJECT
  public:
    explicit TimeRowsFilter(TimeView *view);

    //   The rows moved (the selection, the keys or the filter changed) and the filter has to look at them again.
    void refilter();

  protected:
    bool filterAcceptsRow(int row, const QModelIndex &parent) const override;

  private:
    TimeView *view_ = nullptr;
};

//   The time view: the play switch, the frame box, the two readings, the row filter and the grid the rows are drawn on.
//   Zoom, scroll and filter are this window's own state: they enter no undo step and no project file. The grid itself is
//   a scene: this object is what the row delegates read, and the coordinates a press lands on are worked out here, so the
//   hit rules do not live in the drawing.
class TimeView : public QObject {
    Q_OBJECT
    Q_PROPERTY(int frame READ frame NOTIFY frame_changed)
    Q_PROPERTY(bool playing READ playing NOTIFY playing_changed)
    Q_PROPERTY(int startFrame READ start_frame NOTIFY range_changed)
    Q_PROPERTY(int endFrame READ end_frame NOTIFY range_changed)
    Q_PROPERTY(int fps READ fps NOTIFY range_changed)
    Q_PROPERTY(QString filterName READ filter_name_q NOTIFY display_changed)
    Q_PROPERTY(QObject *rowsModel READ rows_model CONSTANT)
    Q_PROPERTY(int zoom READ zoom NOTIFY display_changed)
    Q_PROPERTY(int scrollFrame READ scroll_frame NOTIFY display_changed)
    Q_PROPERTY(int scrollRow READ scroll_row NOTIFY display_changed)
    Q_PROPERTY(int diamondPaintHalf READ diamond_paint_half NOTIFY display_changed)
    Q_PROPERTY(double rowBarPosition READ row_bar_position NOTIFY display_changed)
    Q_PROPERTY(double rowBarSize READ row_bar_size NOTIFY display_changed)
    Q_PROPERTY(double frameBarPosition READ frame_bar_position NOTIFY display_changed)
    Q_PROPERTY(double frameBarSize READ frame_bar_size NOTIFY display_changed)
    Q_PROPERTY(int rulerStep READ ruler_step NOTIFY display_changed)
    Q_PROPERTY(int lineX READ line_x NOTIFY line_x_changed)
    Q_PROPERTY(bool bandActive READ band_active NOTIFY band_changed)
    Q_PROPERTY(QRect bandRect READ band_rect NOTIFY band_changed)
    Q_PROPERTY(int labelWidth READ label_width CONSTANT)
    Q_PROPERTY(int rowHeight READ row_height CONSTANT)
    Q_PROPERTY(int rulerHeight READ ruler_height CONSTANT)
    Q_PROPERTY(int rowNodes READ row_nodes NOTIFY row_nodes_changed)
    Q_PROPERTY(QString rangeText READ range_text_q NOTIFY labels_changed)
    Q_PROPERTY(QString timeText READ time_text_q NOTIFY labels_changed)
    Q_PROPERTY(QString dataText READ data_text_q NOTIFY labels_changed)
    Q_PROPERTY(QString dataCountsText READ data_counts_q NOTIFY labels_changed)
    Q_PROPERTY(QString frameText READ frame_text NOTIFY frame_changed)
    Q_PROPERTY(QString startText READ start_text NOTIFY range_changed)
    Q_PROPERTY(QString startLabel READ start_label NOTIFY language_changed)
    Q_PROPERTY(QString startTip READ start_tip NOTIFY language_changed)
    Q_PROPERTY(QString playLabel READ play_label NOTIFY playing_changed)
    Q_PROPERTY(QString filterSelectedLabel READ filter_selected_label NOTIFY language_changed)
    Q_PROPERTY(QString filterKeysLabel READ filter_keys_label NOTIFY language_changed)
    Q_PROPERTY(QString filterAllLabel READ filter_all_label NOTIFY language_changed)

  public:
    static const char *const kPlayName;
    static const char *const kFrameName;
    static const char *const kRangeName;
    static const char *const kTimeName;
    static const char *const kFilterName;
    static const char *const kFilterKeysName;
    static const char *const kFilterSelectedName;
    static const char *const kDataName;
    static const char *const kHScrollName;
    static const char *const kVScrollName;

    static constexpr int kLabelWidth = 168;
    static constexpr int kRowHeight = 16;
    static constexpr int kRulerHeight = 14;
    static constexpr int kDefaultPxPerFrame = 8;
    static constexpr int kMinPxPerFrame = 3;
    static constexpr int kMaxPxPerFrame = 48;
    struct Display {
        int px_per_frame = kDefaultPxPerFrame;
        int scroll_frame = 0;
        int scroll_row = 0;
        RowFilter filter = RowFilter::Selected;
    };

    explicit TimeView(QObject *parent = nullptr);
    ~TimeView() override;

    void set_the_rows_model(RowsModel *model);
    QObject *rows_model();

    int start_frame() const { return start_; }
    //   The right end of the grid is one cell of this view's own, computed and never stored: it is the largest of the
    //   start frame, the last frame the keys reach and the frame the cursor stands on, so a cursor past every key
    //   still has a column to stand in.
    int end_frame() const;
    int frame() const { return frame_; }
    bool playing() const { return playing_; }
    int fps() const { return fps_; }

    void show_rows(int start_frame, int end_frame, int cursor_frame, bool playing, int fps);
    void show_frame(int frame);
    void retranslate();

    Display display() const;
    int set_display(int px_per_frame, int scroll_frame, int scroll_row, int filter);
    RowFilter filter() const { return filter_; }
    int last_scroll_row() const;

    struct FrameSubmission {
        bool ok = false;
        int frame = 0;
        std::string problem;
    };
    FrameSubmission submit_frame_text(const QString &text);
    QString frame_text() const;
    std::string frame_text_error() const { return frame_text_error_; }
    //   The start box takes the same two answers the frame box does, and decides nothing the door decides: it parses the
    //   text and hands the number on, so a frame the timeline cannot hold is refused by the call and not by this box.
    FrameSubmission submit_start_text(const QString &text);
    QString start_text() const;

    void set_frame_move_callback(std::function<void(int frame)> callback);
    void set_start_move_callback(std::function<void(int frame)> callback);
    void set_play_pause_callback(std::function<void()> callback);
    //   The one thing this view does with a gesture it has recorded: it tells the window, which runs the gesture's
    //   script. The view decides nothing itself - what a press means is the script's call, made from the answer below.
    void set_gesture_callback(std::function<void()> callback);
    void set_delete_pressed(std::function<void()> callback);
    bool send_key(int key);
    long long delete_presses() const { return delete_presses_; }

    void set_marked(const std::vector<std::string> &marked, const std::string &the_main);
    //   The rows this view shows, in the table's own order: how many the filter let through, and the identity the table
    //   gives the row one slot of that list stands on. A row's keys, its aggregate mark and the words beside it are read
    //   off that same table, so this is the filter's answer and not a second copy of any row.
    int drawn_count() const { return static_cast<int>(drawn_.size()); }
    const std::string &drawn_identity(int slot) const;
    const std::vector<std::string> &marked_rows() const { return marked_; }
    const std::string &main_mark() const { return the_main_; }

    int line_x() const { return line_x_; }
    bool band_active() const { return band_active_; }
    QRect band_rect() const;

    //   One gesture of the pointer over the grid, as this view holds it: where the press landed, where the pointer
    //   stands now, what the two cells name and what the diamonds under the press are. Every cell of it is read off the
    //   page the grid draws, so a press and the diamonds under it cannot disagree. Recording one writes this view and
    //   nothing else, and it is answered as it stands: an answer nothing acts on leaves the session where it was.
    struct Gesture {
        enum class Phase { None, Press, Drag, Release };
        enum class Region { Outside, Names, Ruler, Grid };
        Phase phase = Phase::None;
        Region region = Region::Outside;  // where the press landed
        Region pointer = Region::Outside; // where the pointer stands now
        bool ctrl = false;
        bool shift = false;
        double press_x = 0.0;
        double press_y = 0.0;
        int from_slot = -1; // the row the press landed on, -1 when it landed on none
        int from_frame = 0;
        int to_slot = -1; // the row the pointer stands on, clamped to the page the grid shows
        int to_frame = 0;
        bool aggregate = false; // the pressed row folds the rows under it, so its diamond is hollow
        bool has_key = false;   // the pressed cell holds a key
        int key_frame = -1;     // the diamond the press stands on, -1 when the pixel is on none
        int key_x = 0;          // that diamond's centre, in the grid's pixels
        int key_y = 0;
        bool band = false;   // the pointer has been more than the threshold away from the press at some point
        bool beyond = false; // it is more than the threshold away right now, which is what the grid draws
        QRect band_rect;     // the rectangle the two cells cover, in the grid's pixels
        bool pressing() const { return phase == Phase::Press || phase == Phase::Drag; }
        bool names_a_row() const { return from_slot >= 0; }
    };
    const Gesture &gesture() const { return gesture_; }
    std::string range_text() const;
    std::string time_text() const;
    std::string data_text() const;
    std::string data_counts_text() const;
    QString frame_tip();
    QString start_label() const;
    QString start_tip() const;

    int zoom() const { return px_per_frame_; }
    int scroll_frame() const { return scroll_frame_; }
    int scroll_row() const { return scroll_row_; }
    //   The diamond is drawn by the row and hit by the column: two numbers, each with its own name, both worked out
    //   here so that the drawing and the press cannot drift apart.
    int diamond_paint_half() const;
    int diamond_hit_half() const;
    //   The two bars read these: the handle's leading edge and its length, both as a fraction of the track, on the
    //   one convention a scrollbar has (the edge runs from 0 to 1 minus the length). The rows and the frames get the
    //   same pair, so a bar never carries an arithmetic of its own.
    double row_bar_position() const;
    double row_bar_size() const;
    double frame_bar_position() const;
    double frame_bar_size() const;
    //   The far end of either axis: the last row, and the last frame with the last column still in the grid. One
    //   answer per axis, because both the bar's travel and the wheel's clamp are read off it.
    int last_scroll_frame() const;
    int label_width() const { return kLabelWidth; }
    int row_height() const { return kRowHeight; }
    int ruler_height() const { return kRulerHeight; }
    int ruler_step() const;
    int row_nodes() const { return row_nodes_; }
    //   Which rows the filter lets through, by the row's place in the table the refresh handed in: the one question the
    //   proxy and the readout both ask.
    bool row_is_drawn(int row) const;

    Q_INVOKABLE void submit_the_frame(const QString &text);
    Q_INVOKABLE void submit_the_start(const QString &text);
    Q_INVOKABLE void play_pause_pressed();
    Q_INVOKABLE void choose_the_filter(const QString &name);
    Q_INVOKABLE void press_the_grid(double x, double y, int modifiers);
    Q_INVOKABLE void drag_the_grid(double x, double y);
    Q_INVOKABLE void release_the_grid(double x, double y);
    Q_INVOKABLE void wheel_the_grid(int notches, bool ctrl, bool shift);
    //   The one door a bar has: it hands the view where its handle stands and the view writes the scroll row or the
    //   first frame from it. A bar is a requester, never a second writer.
    Q_INVOKABLE void slide_to_row(double position);
    Q_INVOKABLE void slide_to_frame(double position);
    Q_INVOKABLE void set_the_grid_extent(int width, int height);
    Q_INVOKABLE void note_a_row_node(bool built);
    void report_the_row_nodes();

    QString filter_name_q() const;
    QString range_text_q() const { return QString::fromStdString(range_text()); }
    QString time_text_q() const { return QString::fromStdString(time_text()); }
    QString data_text_q() const {
        return QString::fromStdString(frame_text_error_.empty() ? data_text() : frame_text_error_);
    }
    QString data_counts_q() const { return QString::fromStdString(data_counts_text()); }
    QString play_label() const;
    QString filter_selected_label() const;
    QString filter_keys_label() const;
    QString filter_all_label() const;

  signals:
    void frame_changed();
    void playing_changed();
    void range_changed();
    //   The four lines under the controls answer with cells that enter from more than one side: the frame, the range,
    //   the fps, the rows the filter lets through and the language. Any of them moving is this one signal.
    void labels_changed();
    void display_changed();
    void line_x_changed();
    void band_changed();
    void language_changed();
    void row_nodes_changed();

  private:
    //   The cells a refresh answers with, read before the refresh moves them: a signal leaves only for a cell that
    //   really moved, so a refresh that changed nothing tells the scene nothing.
    struct TimeBefore {
        int frame = 0;
        int start = 0;
        int end = 0;
        int fps = 0;
        bool playing = false;
        int px = kDefaultPxPerFrame;
        int scroll_frame = 0;
        int scroll_row = 0;
        RowFilter filter = RowFilter::Selected;
        int grid_height = 0;
        int grid_width = 0;
        std::size_t drawn_rows = 0;
        std::size_t drawn_keys = 0;
    };

    TimeBefore before() const;
    void announce(const TimeBefore &was);
    int clamp_scroll_frame(int frame) const;
    int clamp_scroll_row(int row) const;
    int rows_on_screen() const;
    int columns_on_screen() const;
    int x_of_frame(int frame) const;
    int frame_of_x(int x) const;
    int row_at(int y) const;
    //   The diamond a pixel of one row stands on: the nearest key whose diamond reaches it, -1 when none does. It is
    //   the one hit rule the press and the answer both read.
    int key_at(int row, double x, double y) const;
    bool a_diamond_reaches(double x, double y) const;
    Gesture::Region region_of(double x, double y) const;
    void note_the_press(double x, double y, int modifiers);
    void note_the_pointer(double x, double y);
    QRect band_between(int from_slot, int to_slot, int from_frame, int to_frame) const;
    int row_on_screen(int y) const;
    int frame_on_screen(int x) const;
    int last_row_on_screen() const;
    int last_frame_on_screen() const;
    bool cell_of(int row, int frame) const;
    //   The row of the table a slot of this view's list stands on, -1 for a slot the list does not have.
    int table_row_of(int slot) const;
    const std::string &identity_of_row(int row) const;
    const std::vector<int> &keys_of_row(int row) const;
    void choose_the_rows();
    void follow_the_cursor();
    void land_a_frame(int frame);
    void report_a_dragged_frame(int frame);
    std::size_t keys_of_the_drawn_rows() const;

    TimeRowsFilter *filter_model_ = nullptr;
    RowsModel *rows_model_ = nullptr;
    //   The rows the filter let through, by their place in the shared table, in that table's order; and, per table row,
    //   the place it took in that list or -1 for a row the filter dropped. The list is what both the grid and a press
    //   ask: the grid draws the page it names from scroll_row_ on, and a press reads the slot back out of the same two.
    std::vector<int> drawn_;
    std::vector<int> drawn_at_;
    std::vector<std::string> marked_;
    std::string the_main_;
    int start_ = 0;
    int max_key_frame_ = 0;
    int frame_ = 0;
    int fps_ = 0;
    bool playing_ = false;
    RowFilter filter_ = RowFilter::Selected;
    int px_per_frame_ = kDefaultPxPerFrame;
    int scroll_frame_ = 0;
    int scroll_row_ = 0;
    int grid_width_ = 0;
    int grid_height_ = 0;
    int line_x_ = 0;
    int last_followed_frame_ = -1;
    long long delete_presses_ = 0;
    int row_nodes_ = 0;
    int reported_row_nodes_ = 0;
    int reported_rows_ = 0;
    int reported_keys_ = 0;
    QTimer *the_node_report_ = nullptr;
    Gesture gesture_;
    bool band_active_ = false;
    std::string frame_text_error_;
    std::function<void(int)> frame_move_;
    std::function<void(int)> start_move_;
    std::function<void()> play_pause_;
    std::function<void()> gesture_happened_;
    std::function<void()> delete_pressed_;
};

}
}
