#pragma once

#include "core/key_types.h"
#include "gui_next/rows_model.h"

#include <QtCore/QObject>
#include <QtCore/QSortFilterProxyModel>
#include <QtCore/QString>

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

//   One row the time view draws: which row of the structure view it is, the words beside it, the row it hangs under,
//   and the frames it holds a key on.
struct TimelineRow {
    std::string identity;
    std::string name;
    std::string parent;
    std::vector<FrameIndex> keys;
};

//   The time view's own reading of the shared row table: the three ways it chooses rows are this view's cells, so they
//   live on a filter over that one table instead of on a second copy of the rows.
class TimeRowsFilter : public QSortFilterProxyModel {
    Q_OBJECT
  public:
    explicit TimeRowsFilter(QObject *parent = nullptr);

    void set_the_filter(RowFilter filter);
    RowFilter filter() const { return filter_; }
    //   The rows moved (the selection or the keys changed) and the filter has to look at them again.
    void refilter();

  protected:
    bool filterAcceptsRow(int row, const QModelIndex &parent) const override;

  private:
    RowFilter filter_ = RowFilter::Selected;
};

//   The time view: the play switch, the frame box, the two readings, the row filter and the grid the rows are drawn on.
//   Zoom, scroll and filter are this window's own state: they enter no undo step and no project file.
class TimeView : public QObject {
    Q_OBJECT
    Q_PROPERTY(int frame READ frame NOTIFY frame_changed)
    Q_PROPERTY(bool playing READ playing NOTIFY playing_changed)
    Q_PROPERTY(int startFrame READ start_frame NOTIFY range_changed)
    Q_PROPERTY(int endFrame READ end_frame NOTIFY range_changed)
    Q_PROPERTY(int fps READ fps NOTIFY range_changed)
    Q_PROPERTY(QString filterName READ filter_name_q NOTIFY display_changed)
    Q_PROPERTY(QObject *rowsModel READ rows_model CONSTANT)
    Q_PROPERTY(QString rangeText READ range_text_q NOTIFY frame_changed)
    Q_PROPERTY(QString timeText READ time_text_q NOTIFY frame_changed)
    Q_PROPERTY(QString dataText READ data_text_q NOTIFY frame_changed)
    Q_PROPERTY(QString frameText READ frame_text NOTIFY frame_changed)
    Q_PROPERTY(QString frameProblem READ frame_problem_q NOTIFY frame_changed)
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

    void set_the_rows_model(RowsModel *model);
    QObject *rows_model();

    void set_range(int start_frame, int end_frame);
    int start_frame() const { return start_; }
    int end_frame() const { return end_; }
    int frame() const { return frame_; }
    bool playing() const { return playing_; }
    int fps() const { return fps_; }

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

    void set_frame_move_callback(std::function<void(int frame)> callback);
    void set_play_pause_callback(std::function<void()> callback);
    void set_cell_clicked(std::function<void(const std::string &, int)> callback);
    void set_delete_pressed(std::function<void()> callback);
    bool send_key(int key);
    long long delete_presses() const { return delete_presses_; }

    void set_marked(const std::vector<std::string> &marked, const std::string &the_main);
    const std::vector<TimelineRow> &rows() const { return all_rows_; }
    const std::vector<std::string> &marked_rows() const { return marked_; }
    const std::string &the_main_mark() const { return the_main_; }

    int line_x() const { return line_x_; }
    std::string range_text() const;
    std::string time_text() const;
    std::string data_text() const;
    std::string data_counts_text() const;
    QString frame_tip();

    Q_INVOKABLE void submit_the_frame(const QString &text);
    Q_INVOKABLE void play_pause_pressed();
    Q_INVOKABLE void choose_the_filter(const QString &name);

    QString filter_name_q() const;
    QString range_text_q() const { return QString::fromStdString(range_text()); }
    QString time_text_q() const { return QString::fromStdString(time_text()); }
    QString data_text_q() const {
        return QString::fromStdString(frame_text_error_.empty() ? data_text() : frame_text_error_);
    }
    QString frame_problem_q() const { return QString::fromStdString(frame_text_error_); }
    QString play_label() const;
    QString filter_selected_label() const;
    QString filter_keys_label() const;
    QString filter_all_label() const;

  signals:
    void frame_changed();
    void playing_changed();
    void range_changed();
    void display_changed();
    void language_changed();

  private:
    int clamped_frame(int frame) const;
    int clamp_scroll_frame(int frame) const;

    TimeRowsFilter *filter_model_ = nullptr;
    RowsModel *rows_model_ = nullptr;
    std::vector<TimelineRow> all_rows_;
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
    int line_x_ = 0;
    long long delete_presses_ = 0;
    std::string frame_text_error_;
    std::function<void(int)> frame_move_;
    std::function<void()> play_pause_;
    std::function<void(const std::string &, int)> cell_clicked_;
    std::function<void()> delete_pressed_;
};

}
}
