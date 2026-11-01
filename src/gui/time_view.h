#pragma once

#include "gui/selection_paint.h"
#include "session/row_model.h"
#include "session/timeline.h"

#include <QtCore/QString>
#include <QtWidgets/QWidget>

#include <cstddef>
#include <cstdint>
#include <functional>
#include <string>
#include <vector>

class QLabel;
class QLineEdit;
class QResizeEvent;
class QScrollBar;
class QTimer;
class QToolButton;

namespace mmdm {

namespace session {
class AppSession;
}

namespace gui {

//   时间视图的行过滤三档：只看选中的那几行（连同它们的组与模型行）、看有键的行（连同选中的那几行）、
//   看全部行。名字的拼法只在这里一处，算子的拒绝与读数都读它。
enum class RowFilter { Selected, WithKeys, All };

const char *row_filter_name(RowFilter filter);
bool row_filter_named(const std::string &name, RowFilter *out);
std::string row_filter_names_text(const std::string &separator);

//   格子那一半：行名一列，整数帧一列一列，有键的格子一个菱形，游标那一帧一条竖线。它不持有会话，
//   画什么由外面交进来；点击只交出去"点到了哪一格"，谁去改会话不是它的事。行名那一列按交进来的那一组
//   把行画成选中，当家那一行字重再重一格。
class TimeGrid : public QWidget {
  public:
    explicit TimeGrid(QWidget *parent = nullptr);

    static const char *object_name() { return "mmdm_time_view_grid"; }

    static constexpr int kLabelWidth = 168;
    static constexpr int kRowHeight = 16;
    static constexpr int kRulerHeight = 14;

    //   一个格子说的是"哪一可见行上的哪一帧有键"：行是下标进 visible_ 的那个槽位，x 由帧号按此刻的
    //   缩放与滚动现算 —— 于是滚动与缩放不必重建格子，画的时候也不必现造字符串去比对身份。
    struct Cell {
        int row = 0;
        int frame = 0;
    };

    //   一行画成什么样：不在选中的那一组里、是那一组的一员、或者就是那一组的当家那一行。
    //   谁是主选中、谁是成员仍由上面那一格选定给；三档与颜色只在 gui/selection_paint.h 一处。
    using RowMark = SelectionPaint;

    //   revision 是"这份行与可见行的那一版"：与上一次建格子时是同一版就一份行也不复制、一个格子也不重建。
    void set_rows(const std::vector<session::Row> &rows, const std::vector<int> &visible, long long revision);
    void set_range(int start_frame, int end_frame);
    void set_view(int px_per_frame, int scroll_frame, int scroll_row, int cursor_frame);
    void set_selection(const std::vector<std::string> &selected, const std::string &main);
    //   画与读数读的都是这一处：一行的标记只有这一个答案。
    RowMark row_mark(const std::string &identity) const;

    const std::vector<Cell> &cells() const { return cells_; }
    //   格子重建的那两笔账（控件建起来以来的累计）：重建了几次、一共造了多少个格子。两张问题
    //   （"一拍重建了几次"与"一次重建造了多少个"）各有一个答案，所以是两格。
    long long cell_rebuilds() const { return cell_rebuilds_; }
    long long cells_built() const { return cells_built_; }
    //   真的画在格子里的那几格：行在可视那一段里、帧列也在可视那一段里（外面那几格画不出来）。
    std::vector<Cell> visible_cells() const;
    struct ChildName {
        std::string name;
        std::string kind;
    };
    int line_x() const { return line_x_; }
    int px_per_frame() const { return px_per_frame_; }
    int scroll_frame() const { return scroll_frame_; }
    int scroll_row() const { return scroll_row_; }
    int visible_rows() const { return static_cast<int>(visible_.size()); }
    int rows_on_screen() const;
    int columns_on_screen() const;
    int x_of_frame(int frame) const;
    int frame_of_x(int x) const;
    int row_at(int y) const;
    std::string identity_of_row(int row) const;
    const Cell *cell_of(int row, int frame) const;

    void set_cell_clicked(std::function<void(const std::string &, int)> callback) {
        cell_clicked_ = std::move(callback);
    }
    void set_frame_clicked(std::function<void(int)> callback) { frame_clicked_ = std::move(callback); }
    void set_delete_pressed(std::function<void()> callback) { delete_pressed_ = std::move(callback); }
    //   滚轮是纯呈现的输入：缩放、横向滚帧、纵向滚行各一条，谁改那三格不是它的事。
    void set_wheel_moved(std::function<void(int notches)> callback) { wheel_moved_ = std::move(callback); }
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
    void rebuild_cells();
    void report_a_dragged_frame(int frame);

    std::vector<session::Row> rows_;
    std::vector<int> visible_;
    std::vector<Cell> cells_;
    //   这一份格子是按哪一版建出来的（-1 = 还没建过），以及那两笔账。
    long long rows_revision_ = -1;
    long long cell_rebuilds_ = 0;
    long long cells_built_ = 0;
    std::vector<std::string> selection_;
    std::string main_selection_;
    int px_per_frame_ = 8;
    int scroll_frame_ = 0;
    int scroll_row_ = 0;
    int cursor_frame_ = 0;
    int start_frame_ = 0;
    int end_frame_ = 0;
    int line_x_ = 0;
    long long delete_presses_ = 0;
    //   拖动的起点在帧那一带（按在一颗菱形上是选那一支键，不是拖游标）；每一步的帧落在 dragged_frame_ 上，
    //   同一帧里挪来挪去不算一步。
    bool scrubbing_ = false;
    int dragged_frame_ = 0;
    std::function<void(const std::string &, int)> cell_clicked_;
    std::function<void(int)> frame_clicked_;
    std::function<void()> delete_pressed_;
    std::function<void(int)> wheel_moved_;
};

//   时间视图：头部是播放按钮、帧号输入框与帧/时间读数，下面那一半是格子。缩放、滚动与行过滤是这一扇
//   窗口自己的状态：不进撤销栈、不进工程文件、换一份会话就回默认。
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
    //   格子的两条滚动条：横向那条覆盖整条时间轴，纵向那条按可见行分页。
    static const char *const kHScrollName;
    static const char *const kVScrollName;

    static constexpr int kDefaultPxPerFrame = 8;
    static constexpr int kMinPxPerFrame = 3;
    static constexpr int kMaxPxPerFrame = 48;

    //   seek=false：只让游标那一格跟上，不把世界推到这一帧（推世界是装配的事，不是控件的事）。
    //   model = 这一扇面板跟的那一个模型（行身份里的号）：行模型只渲染它那一支行。
    //   generation = 这扇窗口的会话那一格（AppSession::session_generation()）：面板记下它挂的是哪一份，
    //   会话换了一份（装载 / 打开工程 / 新建工程）它就跟着换；同一份会话上 refresh 只是跟上，不重挂。
    void attach_session(session::AppSession *owner, session::TimelineSession *session, int start_frame, int end_frame,
                        int initial_frame, bool seek, long long generation, int model = 0);
    void show_frame(int frame);
    //   已经挂在这一份会话上时，"游标跟上"只是移游标：重挂会再走一次 set_range / sync_timer，那不是移游标。
    bool attached_to(const session::TimelineSession *session, long long generation) const {
        return session_ == session && attached_generation_ == generation;
    }
    //   面板手里这一格代数是不是这一代（也许是别人挂进来的那一份会话，例如探针自己的）：是的话窗口不抢。
    bool holds_generation(long long generation) const { return attached_generation_ == generation; }
    void detach_session();
    void refresh(session::AppSession &session);
    void retranslate();

    void set_range(int start_frame, int end_frame);
    int start_frame() const { return start_; }
    int end_frame() const { return end_; }
    int load_end_frame() const { return load_end_frame_; }

    //   帧这一格的后端是移动帧那条算子：点、拖、帧号回车都从这里过，每一步一次调用（一次拖动就是 N 次移动帧）。
    //   控件只交出去"要哪一帧"，改会话的只有算子 —— 它没有一条通往窗口的线。
    void set_frame_move_callback(std::function<void(int frame)> callback) { frame_move_ = std::move(callback); }
    void set_resident_beat(std::function<void()> beat);
    //   一拍走完了（播放时游标刚走了一格）：把这一拍的画面交出去。它与常驻拍推世界那一格不是同一件事。
    void set_beat_handed_over(std::function<void()> hand_over) { beat_handed_over_ = std::move(hand_over); }
    //   播放键那一下交给窗口：开播与停播只有播放那条算子一处，按钮不自己改那一格。
    void set_play_pause_callback(std::function<void()> callback) { play_pause_ = std::move(callback); }

    void set_frame(int frame);
    int frame() const { return frame_; }
    //   播放这一格住在会话里（挂着会话时读的是会话那一格）；手里没有 AppSession 的探针读控件自己那一格。
    bool playing() const;
    //   控件自己那一格，只给手里没有 AppSession 的那个宿主（探针）用。
    void set_playing(bool playing);
    void tick();

    int schedule_lag_ms() const { return schedule_lag_ms_; }
    int beat_count() const { return beat_count_; }

    //   窗口私有的那三格。它们是纯呈现：不进撤销栈、不进工程文件、也不进会话账。
    struct Display {
        int px_per_frame = kDefaultPxPerFrame;
        int scroll_frame = 0;
        int scroll_row = 0;
        RowFilter filter = RowFilter::Selected;
    };
    Display display() const;
    //   wanted 里为 -1 的那几格不动（只改被点名的那一格）。返回这一次真的变了的格数。
    int set_display(int px_per_frame, int scroll_frame, int scroll_row, int filter);
    RowFilter filter() const { return filter_; }
    //   纵向滚动的下界：最后一页停在底部（不是停在最后一根骨，那会在下面留一片空白）。
    int last_scroll_row() const;

    //   帧号输入框提交一格文本。ok=false 时 problem 点名那段文本，游标与游标后面的世界一个字节都没动。
    struct FrameSubmission {
        bool ok = false;
        int frame = 0;
        std::string problem;
    };
    FrameSubmission submit_frame_text(const QString &text);
    QString frame_text() const;

    //   点一格：格子真的在那里才算。组与模型那两行是合计行（跳帧，但不选键）。
    enum class CellClick { Unknown, Aggregate, Selected };
    CellClick click_cell(const std::string &identity, int frame);
    void set_cell_clicked(std::function<void(const std::string &, int)> callback);
    void set_delete_pressed(std::function<void()> callback);
    bool send_key(int key);
    long long delete_presses() const;

    TimeGrid *grid() const { return grid_; }

    struct Report {
        int frame = 0;
        int start_frame = 0;
        int end_frame = 0;
        int load_end_frame = 0;
        bool playing = false;
        std::string interval_ms;
        std::string time_text;
        std::string seconds_text;
        std::string cache;
        std::string identity;
        std::string edit_identity;
        long long edit_records = 0;
        bool has_session = false;
        std::string error;
        std::string frame_text_error;
        int rows = 0;
        int zoom = kDefaultPxPerFrame;
        int scroll_frame = 0;
        int scroll_row = 0;
        bool filter_all = false;
        int line_x = 0;
    };
    const Report &report() const { return report_; }
    QString report_line() const;

    //   一条滚动条此刻的四个数：它就是控件自己的读数，不是另记的一份。
    struct Scrollbar {
        int minimum = 0;
        int maximum = 0;
        int page_step = 0;
        int value = 0;
    };

    //   这一格是时间视图自己的读数：画出来的行、菱形与竖线，加上那三格窗口私有的状态。
    struct LiveReading {
        bool has_session = false;
        bool has_model = false;
        int frame = 0;
        int start_frame = 0;
        int end_frame = 0;
        int line_x = 0;
        int px_per_frame = kDefaultPxPerFrame;
        int scroll_frame = 0;
        int scroll_row = 0;
        RowFilter filter = RowFilter::Selected;
        int rows_on_screen = 0;
        int columns_on_screen = 0;
        std::vector<std::string> identities;
        std::vector<std::string> row_model_identities;
        bool identities_are_the_row_model = false;
        //   这一份行模型是哪一版：会话手里那一格被拼了几次（结构视图读的是同一格，两边报同一个数）。
        long long row_model_builds = 0;
        //   一格菱形画在整窗图里的哪一处：身份、帧号与它此刻站的那个像素（x 由缩放与滚动现算）。
        struct Cell {
            std::string identity;
            int frame = 0;
            int x = 0;
        };
        std::vector<Cell> cells;
        std::size_t cells_total = 0;
        //   格子重建的那两笔账（见 TimeGrid 的同一对名字）。
        long long cell_rebuilds = 0;
        long long cells_built = 0;
        //   格子控件在整窗图里的那一块（窗口坐标）：抓一张整窗图之后裁它。
        struct Box {
            int x = 0;
            int y = 0;
            int width = 0;
            int height = 0;
        };
        Box grid;
        std::vector<TimeGrid::ChildName> children;
        std::size_t selected_rows = 0;
        std::vector<std::string> selected_row_identities;
        std::size_t main_mark_rows = 0;
        std::string main_mark_identity;
        std::vector<std::string> selected_identities;
        std::string selected_row;
        bool selected_key_present = false;
        std::string selected_key_row;
        int selected_key_frame = -1;
        bool playing = false;
        std::string frame_text;
        std::string frame_text_error;
        Scrollbar hscroll;
        Scrollbar vscroll;
    };
    LiveReading live_reading(session::AppSession &session) const;

  protected:
    void resizeEvent(QResizeEvent *event) override;

  private:
    void apply_frame(int frame, bool sync_text);
    void refresh_labels();
    //   行模型只在会话手里那一格的版号（会话、模型号、那一份模型自己的编辑版本）动过时才抄一遍；
    //   可见行只在行模型或选中的那几行动过时重算。两者真的变了才让 rows_revision_ 长一格，格子按它决定要不要重建。
    void rebuild_rows(session::AppSession *owner, int model, bool selection_moved);
    //   行序不变、只换可见的那几行：三档过滤走它，不重新拼行模型。
    void choose_visible_rows();
    void sync_filter_buttons();
    void sync_view();
    void sync_scrollbars();
    void follow_the_cursor();
    void sync_range_from_session();
    void sync_timer();
    void arm_beat_clock();
    void advance_beat_schedule();
    void land_a_frame(int frame);
    void land_the_beat(const session::TimelineFrameSample &sample);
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
    QTimer *timer_ = nullptr;
    session::AppSession *owner_ = nullptr;
    session::TimelineSession *session_ = nullptr;
    std::vector<session::Row> rows_;
    std::vector<int> visible_;
    //   造出 rows_ 的那三个来源与它那一版：来源没动就不重拼行模型，格子按 rows_revision_ 决定重不重建。
    long long rows_revision_ = 0;
    session::TimelineSession *rows_session_ = nullptr;
    int rows_model_ = -1;
    //   会话手里那一份行模型是第几版（命中不换号）：版号没换就不把手里的行再抄一遍。
    //   挂着的那一份没有 AppSession（探针把自己的会话挂上来）时，版号就是它自己的编辑版本。
    bool rows_owned_ = false;
    long long rows_version_ = -1;
    long long rows_edit_version_ = -1;
    //   结构视图选中的那几行（没有选中任何骨时是模型行）：行过滤的前两档都读它。
    std::vector<std::string> selected_rows_;
    //   会话里整组选中的那几根（画成选中的行就是它们）与其中当家那一根。
    std::vector<std::string> selection_;
    std::string main_selection_;
    int start_ = 0;
    int end_ = 0;
    int load_end_frame_ = 0;
    int frame_ = 0;
    //   挂的是哪一代会话（AppSession::session_generation()）：-1 = 手里没有会话。
    long long attached_generation_ = -1;
    bool playing_ = false;
    RowFilter filter_ = RowFilter::Selected;
    int px_per_frame_ = kDefaultPxPerFrame;
    int scroll_frame_ = 0;
    int scroll_row_ = 0;
    //   跟随只在游标真的换了一帧时决定要不要翻页：同一帧上反复刷新不把人的手滚动作废。
    int last_followed_frame_ = -1;
    bool syncing_scrollbars_ = false;
    std::string frame_text_error_;
    std::function<void()> resident_beat_;
    std::function<void()> beat_handed_over_;
    std::function<void(int)> frame_move_;
    std::function<void()> play_pause_;
    std::int64_t beat_anchor_ns_ = 0;
    int beat_count_ = 0;
    int schedule_lag_ms_ = 0;
    std::function<void(const std::string &, int)> cell_clicked_;
    std::function<void()> delete_pressed_;
    Report report_;
};

std::string time_view_reading_json(const std::string &surface, const TimeView::LiveReading &reading);

}
}
