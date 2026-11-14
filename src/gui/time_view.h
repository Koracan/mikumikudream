#pragma once

#include "core/key_types.h"
#include "gui/selection_paint.h"

#include <QtWidgets/QWidget>

#include <functional>
#include <string>
#include <vector>

class QLabel;
class QLineEdit;
class QScrollBar;
class QToolButton;

namespace mmdm {
namespace gui {

//   The three ways the time view chooses which rows it shows. The names live here beside the widget, because the
//   calls of this layer refuse an unknown one by naming these.
enum class RowFilter { Selected, WithKeys, All };

const char *row_filter_name(RowFilter filter);
bool row_filter_named(const std::string &name, RowFilter *out);
std::string row_filter_names_text(const std::string &separator);

//   One row the time view draws: which row of the structure view it is, the words beside it, the row it hangs under,
//   and the frames it holds a key on. It is read off the row model, which is the one copy of that answer.
struct TimelineRow {
    std::string identity;
    std::string name;
    std::string parent;
    std::vector<FrameIndex> keys;
};

//   The cell half: one name column and one column per whole frame, a diamond where a row holds a key, a vertical line
//   on the cursor. It holds no session: what it draws is handed in, and a click hands out which cell it landed on.
class TimeGrid : public QWidget {
  public:
    explicit TimeGrid(QWidget *parent = nullptr);

    static const char *object_name() { return "mmdm_time_view_grid"; }

    static constexpr int kLabelWidth = 168;
    static constexpr int kRowHeight = 16;
    static constexpr int kRulerHeight = 14;

    void set_rows(const std::vector<TimelineRow> &rows);
    void set_range(int start_frame, int end_frame);
    void set_view(int px_per_frame, int scroll_frame, int scroll_row, int cursor_frame);
    void set_marked(const std::vector<std::string> &marked, const std::string &the_main);

    int visible_rows() const { return static_cast<int>(rows_.size()); }
    int rows_on_screen() const;
    int columns_on_screen() const;
    int x_of_frame(int frame) const;
    int frame_of_x(int x) const;
    int row_at(int y) const;
    const std::string &identity_of_row(int row) const;
    bool cell_of(int row, int frame) const;
    bool row_is_marked(const std::string &identity) const;
    //   Which tier of the selection this row stands in: the same question the structure view asks of its own rows.
    SelectionPaint mark_of(const std::string &identity) const;
    int line_x() const { return line_x_; }

    void set_cell_clicked(std::function<void(const std::string &, int)> callback);
    void set_frame_clicked(std::function<void(int)> callback);
    void set_delete_pressed(std::function<void()> callback);
    void set_wheel_moved(std::function<void(int)> callback);
    long long delete_presses() const { return delete_presses_; }
    bool send_key(int key);

  protected:
    void paintEvent(QPaintEvent *event) override;
    void mousePressEvent(QMouseEvent *event) override;
    void mouseMoveEvent(QMouseEvent *event) override;
    void mouseReleaseEvent(QMouseEvent *event) override;
    void wheelEvent(QWheelEvent *event) override;
    void keyPressEvent(QKeyEvent *event) override;

  private:
    void report_a_dragged_frame(int frame);

    std::vector<TimelineRow> rows_;
    std::vector<std::string> marked_;
    std::string the_main_;
    int px_per_frame_ = 8;
    int scroll_frame_ = 0;
    int scroll_row_ = 0;
    int cursor_frame_ = 0;
    int start_frame_ = 0;
    int end_frame_ = 0;
    int line_x_ = 0;
    long long delete_presses_ = 0;
    bool scrubbing_ = false;
    int dragged_frame_ = 0;
    std::function<void(const std::string &, int)> cell_clicked_;
    std::function<void(int)> frame_clicked_;
    std::function<void()> delete_pressed_;
    std::function<void(int)> wheel_moved_;
};

//   The time view: a play button, a frame number box, the frame and time readings, the row filter, the grid and its
//   two scrollbars. Zoom, scroll and filter are this window's own state: they enter no undo step and no project file.
class TimeView : public QWidget {
  public:
    explicit TimeView(QWidget *parent = nullptr);
    ~TimeView() override;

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

    static constexpr int kDefaultPxPerFrame = 8;
    static constexpr int kMinPxPerFrame = 3;
    static constexpr int kMaxPxPerFrame = 48;

    struct Display {
        int px_per_frame = kDefaultPxPerFrame;
        int scroll_frame = 0;
        int scroll_row = 0;
        RowFilter filter = RowFilter::Selected;
    };

    void set_range(int start_frame, int end_frame);
    int start_frame() const { return start_; }
    int end_frame() const { return end_; }
    int frame() const { return frame_; }
    bool playing() const { return playing_; }

    //   The rows on show, the frames the time view stands on, how fast the timeline runs, and the three cells this
    //   window keeps: the caller hands all of that in, so the widget asks the session nothing.
    void show_rows(const std::vector<TimelineRow> &rows, int start_frame, int end_frame, int cursor_frame, bool playing,
                   int fps);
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

    enum class CellClick { Unknown, Aggregate, Selected };
    CellClick click_cell(const std::string &identity, int frame);

    void set_frame_move_callback(std::function<void(int frame)> callback);
    void set_play_pause_callback(std::function<void()> callback);
    void set_cell_clicked(std::function<void(const std::string &, int)> callback);
    void set_delete_pressed(std::function<void()> callback);
    bool send_key(int key);
    long long delete_presses() const;

    TimeGrid *grid() const { return grid_; }
    QLineEdit *frame_box() const { return frame_edit_; }
    const std::vector<TimelineRow> &rows() const { return drawn_; }
    const std::vector<std::string> &marked_rows() const { return marked_; }
    const std::string &the_main_mark() const { return the_main_; }
    void set_marked(const std::vector<std::string> &marked, const std::string &the_main);

    int line_x() const { return grid_ != nullptr ? grid_->line_x() : 0; }
    std::string range_text() const;
    std::string time_text() const;
    std::string data_text() const;
    //   The counts of the rows drawn and the keys they hold: the tail line says the frame alone, so the counts are the
    //   line's tooltip.
    std::string data_counts_text() const;
    QString frame_tip();

  protected:
    void resizeEvent(QResizeEvent *event) override;

  private:
    void refresh_labels();
    void choose_the_rows();
    void sync_filter_buttons();
    void sync_view();
    void sync_scrollbars();
    void follow_the_cursor();
    void land_a_frame(int frame);
    int clamp_scroll_frame(int frame) const;
    int clamp_scroll_row(int row) const;

    TimeGrid *grid_ = nullptr;
    QToolButton *play_button_ = nullptr;
    QLineEdit *frame_edit_ = nullptr;
    QLabel *range_label_ = nullptr;
    QLabel *time_label_ = nullptr;
    QToolButton *filter_buttons_[3] = {nullptr, nullptr, nullptr};
    QLabel *data_label_ = nullptr;
    QScrollBar *hscroll_ = nullptr;
    QScrollBar *vscroll_ = nullptr;
    std::vector<TimelineRow> all_rows_;
    std::vector<TimelineRow> drawn_;
    std::vector<std::string> marked_;
    std::string the_main_;
    int start_ = 0;
    int end_ = 0;
    int frame_ = 0;
    int fps_ = 0;
    bool playing_ = false;
    RowFilter filter_ = RowFilter::Selected;
    int px_per_frame_ = kDefaultPxPerFrame;
    int scroll_frame_ = 0;
    int scroll_row_ = 0;
    int last_followed_frame_ = -1;
    bool syncing_scrollbars_ = false;
    std::string frame_text_error_;
    std::function<void(int)> frame_move_;
    std::function<void()> play_pause_;
    std::function<void(const std::string &, int)> cell_clicked_;
    std::function<void()> delete_pressed_;
};

}
}
