#include "gui/time_view.h"

#include "gui/language.h"

#include "core/log_line.h"

#include <QtCore/QTimer>

#include <algorithm>
#include <cmath>
#include <cstdio>

namespace mmdm {
namespace gui {
namespace {

int clamped(int value, int low, int high) { return value < low ? low : (value > high ? high : value); }

//   A press that stays this close to its first pixel is a click, not a drag: the rectangle only appears once the
//   pointer really moved.
constexpr double kTheBandThreshold = 4.0;

int floor_divide(int value, int by) {
    if (by <= 0)
        return 0;
    return value >= 0 ? value / by : -((-value + by - 1) / by);
}

struct TheFilterNames {
    RowFilter filter;
    const char *name;
    const char *object_name;
};

const TheFilterNames kTheFilters[] = {
    {RowFilter::Selected, "selected", "mmdm_time_view_filter"},
    {RowFilter::WithKeys, "with_keys", "mmdm_time_view_filter_with_keys"},
    {RowFilter::All, "all", "mmdm_time_view_filter_all"},
};

const std::string kAnEmptyIdentity;

//   How many frames stand between two numbers of the ruler: the columns get a number each while they are wide, ten frames
//   apart at the default zoom, and coarser still when they are narrow, so that two numbers never land on each other.
int ruler_step_for(int px_per_frame) {
    if (px_per_frame >= 24)
        return 1;
    if (px_per_frame >= 12)
        return 5;
    if (px_per_frame >= 6)
        return 10;
    return 50;
}

//   The rows the two selection-shaped filters stand on: the marked rows, and, with nothing marked, the one row the main
//   mark names (the model row of the model the session stands on).
std::vector<std::string> rows_the_selection_stands_on(const std::vector<std::string> &marked,
                                                      const std::string &the_main) {
    if (!marked.empty())
        return marked;
    std::vector<std::string> out;
    if (!the_main.empty())
        out.push_back(the_main);
    return out;
}

bool is_among(const std::vector<std::string> &identities, const std::string &identity) {
    return std::find(identities.begin(), identities.end(), identity) != identities.end();
}

//   These rows together with the chain that runs from the model row down to them: the chain is read off each row's own
//   parent cell, so a row the selection names brings what it hangs under and nothing else comes with it.
std::vector<bool> rows_with_their_ancestors(const RowsModel &rows, const std::vector<std::string> &identities) {
    std::vector<bool> wanted(static_cast<std::size_t>(rows.rows()), false);
    for (const std::string &identity : identities) {
        std::string cursor = identity;
        while (!cursor.empty()) {
            int at = -1;
            for (int row = 0; row < rows.rows(); ++row) {
                if (rows.identity_of(row) == cursor) {
                    at = row;
                    break;
                }
            }
            if (at < 0 || wanted[static_cast<std::size_t>(at)])
                break;
            wanted[static_cast<std::size_t>(at)] = true;
            cursor = rows.parent_of(at);
        }
    }
    return wanted;
}

}

const char *const TimeView::kPlayName = "mmdm_time_view_play";
const char *const TimeView::kFrameName = "mmdm_time_view_frame";
const char *const TimeView::kRangeName = "mmdm_time_view_range";
const char *const TimeView::kTimeName = "mmdm_time_view_time";
const char *const TimeView::kFilterName = "mmdm_time_view_filter";
const char *const TimeView::kFilterKeysName = "mmdm_time_view_filter_with_keys";
const char *const TimeView::kFilterSelectedName = "mmdm_time_view_filter_selected";
const char *const TimeView::kDataName = "mmdm_time_view_data";
const char *const TimeView::kHScrollName = "mmdm_time_view_hscroll";
const char *const TimeView::kVScrollName = "mmdm_time_view_vscroll";

const char *row_filter_name(RowFilter filter) {
    for (const TheFilterNames &one : kTheFilters) {
        if (one.filter == filter)
            return one.name;
    }
    return "selected";
}

bool row_filter_named(const std::string &name, RowFilter *out) {
    for (const TheFilterNames &one : kTheFilters) {
        if (name != one.name)
            continue;
        if (out != nullptr)
            *out = one.filter;
        return true;
    }
    return false;
}

std::string row_filter_names_text(const std::string &separator) {
    std::string text;
    for (const TheFilterNames &one : kTheFilters) {
        if (!text.empty())
            text += separator;
        text += one.name;
    }
    return text;
}

TimeRowsFilter::TimeRowsFilter(TimeView *view) : QSortFilterProxyModel(view), view_(view) {
    setDynamicSortFilter(true);
}

void TimeRowsFilter::refilter() {
    beginFilterChange();
    endFilterChange(QSortFilterProxyModel::Direction::Rows);
}

bool TimeRowsFilter::filterAcceptsRow(int row, const QModelIndex &parent) const {
    if (view_ == nullptr || parent.isValid())
        return true;
    return view_->row_is_drawn(row);
}

TimeView::TimeView(QObject *parent) : QObject(parent) {
    filter_model_ = new TimeRowsFilter(this);
    the_node_report_ = new QTimer(this);
    the_node_report_->setSingleShot(true);
    the_node_report_->setInterval(50);
    QObject::connect(the_node_report_, &QTimer::timeout, this, [this] { report_the_row_nodes(); });
}

TimeView::~TimeView() = default;

void TimeView::set_the_rows_model(RowsModel *model) {
    rows_model_ = model;
    filter_model_->setSourceModel(model);
    choose_the_rows();
}

QObject *TimeView::rows_model() { return filter_model_; }

int TimeView::end_frame() const { return std::max(start_, std::max(max_key_frame_, frame_)); }

//   The last frame column the grid can start on: the one where the grid's last column is the last frame, which is
//   what the end of a bar means. A grid with no room yet cannot say, so the whole range is its answer.
int TimeView::last_scroll_frame() const {
    const int columns = columns_on_screen();
    if (columns <= 0)
        return end_frame();
    return start_ + std::max(0, end_frame() - start_ - columns + 1);
}

int TimeView::clamp_scroll_frame(int frame) const {
    return clamped(frame, start_, std::max(start_, last_scroll_frame()));
}

int TimeView::rows_on_screen() const {
    const int space = grid_height_ - kRulerHeight;
    return space <= 0 ? 0 : space / kRowHeight;
}

int TimeView::columns_on_screen() const {
    const int space = grid_width_ - kLabelWidth;
    return space <= 0 ? 0 : space / std::max(1, px_per_frame_);
}

int TimeView::last_scroll_row() const {
    const int total = static_cast<int>(drawn_.size());
    const int page = rows_on_screen();
    if (page <= 0)
        return std::max(0, total - 1);
    return std::max(0, total - page);
}

int TimeView::clamp_scroll_row(int row) const { return clamped(row, 0, last_scroll_row()); }

int TimeView::x_of_frame(int frame) const { return kLabelWidth + (frame - scroll_frame_) * px_per_frame_; }

int TimeView::frame_of_x(int x) const { return scroll_frame_ + floor_divide(x - kLabelWidth, px_per_frame_); }

//   The diamond TimeRow draws: half its width and half its height, one number because the shape is a square turned on
//   its corner. The row gives the size, so a dense row of keys is a chain of marks rather than a row of specks.
int TimeView::diamond_paint_half() const { return kRowHeight / 3; }

//   The diamond a press takes: the mark's size, capped by the column it stands in. The cap is what keeps the press off
//   the neighbour: a mark wider than its column paints over the key beside it, and the outer ring of that paint belongs
//   to the neighbour's column, so a press there picks the neighbour or nothing at all. That ring is the price of a mark
//   that stays readable when the columns are narrow, and it is cheaper than letting the two marks overlap: an overlap
//   would leave no pixel between two dense keys to press on.
int TimeView::diamond_hit_half() const { return std::min(diamond_paint_half(), px_per_frame_ / 2); }

double TimeView::row_bar_position() const {
    const int total = static_cast<int>(drawn_.size());
    return total > 0 ? static_cast<double>(scroll_row_) / total : 0.0;
}

double TimeView::row_bar_size() const {
    const int total = static_cast<int>(drawn_.size());
    const int page = rows_on_screen();
    if (total <= 0 || page <= 0)
        return 1.0;
    return std::min(1.0, static_cast<double>(page) / total);
}

double TimeView::frame_bar_position() const {
    const int frames = end_frame() - start_ + 1;
    return frames > 0 ? static_cast<double>(scroll_frame_ - start_) / frames : 0.0;
}

double TimeView::frame_bar_size() const {
    const int frames = end_frame() - start_ + 1;
    const int columns = columns_on_screen();
    if (frames <= 0 || columns <= 0)
        return 1.0;
    return std::min(1.0, static_cast<double>(columns) / frames);
}

//   The key a press lands on: the nearest key of this row whose hit reaches the pixel, measured in the same
//   Manhattan distance the drawn shape has. The reach is the hit's, not the paint's, so a marked pixel that stands
//   outside its own column names the key of the column it stands in, or no key at all.
int TimeView::key_at(int row, double x, double y) const {
    const int source = table_row_of(row);
    if (source < 0 || rows_model_ == nullptr || rows_model_->row_is_aggregate(source))
        return -1;
    //   Half a pixel: a row's own centre can sit between two device pixels, and the pixel a hand clicks on the line
    //   between two columns still belongs to one of them.
    const double reach = diamond_hit_half() + 0.5;
    const double centre_y = kRulerHeight + (row - scroll_row_) * kRowHeight + kRowHeight / 2.0;
    int best = -1;
    double best_distance = 0.0;
    for (const int frame : keys_of_row(row)) {
        if (frame < start_)
            continue;
        const double centre_x = x_of_frame(frame);
        const double distance = std::abs(x - centre_x) + std::abs(y - centre_y);
        if (distance > reach)
            continue;
        if (best < 0 || distance < best_distance || (distance == best_distance && frame < best)) {
            best = frame;
            best_distance = distance;
        }
    }
    return best;
}

int TimeView::row_at(int y) const {
    const int slot = floor_divide(y - kRulerHeight, kRowHeight);
    const int row = scroll_row_ + slot;
    return row >= 0 && row < static_cast<int>(drawn_.size()) ? row : -1;
}

int TimeView::last_row_on_screen() const {
    int last = row_at(grid_height_ - 1);
    if (last < 0)
        last = scroll_row_ + std::max(0, rows_on_screen() - 1);
    return std::min(last, static_cast<int>(drawn_.size()) - 1);
}

int TimeView::last_frame_on_screen() const {
    if (grid_width_ <= kLabelWidth)
        return scroll_frame_;
    return frame_of_x(grid_width_ - 1);
}

int TimeView::row_on_screen(int y) const {
    const int row = scroll_row_ + floor_divide(y - kRulerHeight, kRowHeight);
    return clamped(row, scroll_row_, std::max(scroll_row_, last_row_on_screen()));
}

int TimeView::frame_on_screen(int x) const {
    return clamped(frame_of_x(x), scroll_frame_, std::max(scroll_frame_, last_frame_on_screen()));
}

QRect TimeView::band_rect() const { return band_active_ ? gesture_.band_rect : QRect(); }

QRect TimeView::band_between(int from_slot, int to_slot, int from_frame, int to_frame) const {
    const int from_row = std::min(from_slot, to_slot);
    const int to_row = std::max(from_slot, to_slot);
    const int the_from_frame = std::min(from_frame, to_frame);
    const int the_to_frame = std::max(from_frame, to_frame);
    const int the_left = kLabelWidth + (the_from_frame - scroll_frame_) * px_per_frame_;
    const int the_right = kLabelWidth + (the_to_frame + 1 - scroll_frame_) * px_per_frame_;
    const int the_top = kRulerHeight + (from_row - scroll_row_) * kRowHeight;
    const int the_bottom = kRulerHeight + (to_row + 1 - scroll_row_) * kRowHeight;
    const int left = clamped(the_left, kLabelWidth, std::max(kLabelWidth, grid_width_));
    const int right = clamped(the_right, kLabelWidth, std::max(kLabelWidth, grid_width_));
    const int top = clamped(the_top, kRulerHeight, std::max(kRulerHeight, grid_height_));
    const int bottom = clamped(the_bottom, kRulerHeight, std::max(kRulerHeight, grid_height_));
    return QRect(left, top, std::max(0, right - left), std::max(0, bottom - top));
}

int TimeView::table_row_of(int slot) const {
    if (slot < 0 || slot >= static_cast<int>(drawn_.size()))
        return -1;
    return drawn_[static_cast<std::size_t>(slot)];
}

const std::string &TimeView::identity_of_row(int row) const {
    const int source = table_row_of(row);
    if (source < 0 || rows_model_ == nullptr)
        return kAnEmptyIdentity;
    return rows_model_->identity_of(source);
}

const std::string &TimeView::drawn_identity(int slot) const { return identity_of_row(slot); }

const std::vector<int> &TimeView::keys_of_row(int row) const {
    static const std::vector<int> none;
    const int source = table_row_of(row);
    if (source < 0 || rows_model_ == nullptr)
        return none;
    return rows_model_->key_frames_of(source);
}

bool TimeView::cell_of(int row, int frame) const {
    for (const int one : keys_of_row(row)) {
        if (one == frame)
            return true;
    }
    return false;
}

//   The page is the one thing both sides ask: the rows the filter let through, from scroll_row_ on, as many as the grid
//   holds. The list the scene builds carries exactly these rows, so it never scrolls and can hold no offset of its own.
bool TimeView::row_is_drawn(int row) const {
    if (row < 0 || static_cast<std::size_t>(row) >= drawn_at_.size())
        return false;
    const int slot = drawn_at_[static_cast<std::size_t>(row)];
    return slot >= scroll_row_ && slot < scroll_row_ + rows_on_screen();
}

int TimeView::ruler_step() const { return ruler_step_for(px_per_frame_); }

TimeView::TimeBefore TimeView::before() const {
    TimeBefore was;
    was.frame = frame_;
    was.start = start_;
    was.end = end_frame();
    was.fps = fps_;
    was.playing = playing_;
    was.px = px_per_frame_;
    was.scroll_frame = scroll_frame_;
    was.scroll_row = scroll_row_;
    was.filter = filter_;
    was.grid_height = grid_height_;
    was.grid_width = grid_width_;
    was.drawn_rows = drawn_.size();
    was.drawn_keys = keys_of_the_drawn_rows();
    return was;
}

void TimeView::announce(const TimeBefore &was) {
    const bool the_range_moved = was.start != start_ || was.end != end_frame() || was.fps != fps_;
    const bool the_frame_moved = was.frame != frame_;
    const bool the_switch_moved = was.playing != playing_;
    //   The two bars read the display too: their handles stand on how many rows the filter let through, how many of
    //   them fit, how many frames the range spans and how many columns the grid holds, so a display that moved any of
    //   those moved the bars.
    const bool the_display_moved = was.px != px_per_frame_ || was.scroll_frame != scroll_frame_ ||
                                   was.scroll_row != scroll_row_ || was.filter != filter_ ||
                                   was.drawn_rows != drawn_.size() || was.grid_width != grid_width_ ||
                                   was.grid_height != grid_height_;
    //   The list the scene builds is one page of the rows the filter lets through: a page that moved, by the scroll row or
    //   by the room the grid has, builds it again even though no row entered or left the filter.
    if ((was.scroll_row != scroll_row_ || was.grid_height != grid_height_) && filter_model_ != nullptr)
        filter_model_->refilter();
    const int line_x = x_of_frame(frame_);
    const bool the_line_moved = line_x != line_x_;
    line_x_ = line_x;
    if (the_frame_moved)
        emit frame_changed();
    if (the_line_moved)
        emit line_x_changed();
    if (the_range_moved)
        emit range_changed();
    if (the_switch_moved)
        emit playing_changed();
    if (the_display_moved)
        emit display_changed();
    //   The four lines answer with cells that enter from four sides: a range or an fps that moved while the frame
    //   stood still still changes them, and so does a filter that let other rows through.
    const bool the_rows_moved = was.drawn_rows != drawn_.size() || was.drawn_keys != keys_of_the_drawn_rows();
    if (the_frame_moved || the_range_moved || the_rows_moved)
        emit labels_changed();
    if (the_rows_moved && the_node_report_ != nullptr)
        the_node_report_->start();
}

void TimeView::show_rows(int start_frame, int max_key_frame, int cursor_frame, bool playing, int fps) {
    const TimeBefore was = before();
    playing_ = playing;
    fps_ = fps;
    start_ = start_frame;
    max_key_frame_ = max_key_frame;
    frame_ = std::max(cursor_frame, start_);
    //   The grid begins where the timeline begins: a new start frame moves the page even though the cursor already
    //   stands past it, and a page that stayed left of it would paint the frames this session no longer begins at.
    scroll_frame_ = clamp_scroll_frame(scroll_frame_);
    choose_the_rows();
    follow_the_cursor();
    announce(was);
}

//   The cursor is bounded on the left by the start frame and by nothing on the right: a frame past every key is a frame
//   the grid grows a column for, so a refresh that brings one in moves the right end with it.
void TimeView::show_frame(int frame) {
    const TimeBefore was = before();
    frame_ = std::max(frame, start_);
    follow_the_cursor();
    announce(was);
}

void TimeView::set_marked(const std::vector<std::string> &marked, const std::string &the_main) {
    const TimeBefore was = before();
    marked_ = marked;
    the_main_ = the_main;
    choose_the_rows();
    announce(was);
}

void TimeView::retranslate() {
    emit language_changed();
    emit labels_changed();
}

TimeView::Display TimeView::display() const {
    Display out;
    out.px_per_frame = px_per_frame_;
    out.scroll_frame = scroll_frame_;
    out.scroll_row = scroll_row_;
    out.filter = filter_;
    return out;
}

int TimeView::set_display(int px_per_frame, int scroll_frame, int scroll_row, int filter) {
    const TimeBefore was = before();
    int changed = 0;
    if (px_per_frame >= 0) {
        const int wanted = clamped(px_per_frame, kMinPxPerFrame, kMaxPxPerFrame);
        if (wanted != px_per_frame_)
            ++changed;
        px_per_frame_ = wanted;
    }
    if (scroll_frame >= 0) {
        const int wanted = clamp_scroll_frame(scroll_frame);
        if (wanted != scroll_frame_)
            ++changed;
        scroll_frame_ = wanted;
    }
    if (filter >= 0) {
        const RowFilter wanted = static_cast<RowFilter>(clamped(filter, 0, 2));
        if (wanted != filter_) {
            ++changed;
            filter_ = wanted;
            choose_the_rows();
        }
    }
    if (scroll_row >= 0) {
        const int wanted = clamp_scroll_row(scroll_row);
        if (wanted != scroll_row_)
            ++changed;
        scroll_row_ = wanted;
    }
    announce(was);
    return changed;
}

void TimeView::choose_the_rows() {
    const std::vector<std::string> standing = rows_the_selection_stands_on(marked_, the_main_);
    std::vector<bool> under_the_selection;
    if (rows_model_ != nullptr && filter_ == RowFilter::Selected)
        under_the_selection = rows_with_their_ancestors(*rows_model_, standing);
    const int rows = rows_model_ != nullptr ? rows_model_->rows() : 0;
    drawn_.clear();
    drawn_at_.assign(static_cast<std::size_t>(rows), -1);
    for (int index = 0; index < rows; ++index) {
        bool show = false;
        switch (filter_) {
        case RowFilter::Selected:
            show = static_cast<std::size_t>(index) < under_the_selection.size() &&
                   under_the_selection[static_cast<std::size_t>(index)];
            break;
        case RowFilter::WithKeys:
            show = !rows_model_->key_frames_of(index).empty() || is_among(standing, rows_model_->identity_of(index));
            break;
        case RowFilter::All:
            show = true;
            break;
        }
        if (!show)
            continue;
        drawn_at_[static_cast<std::size_t>(index)] = static_cast<int>(drawn_.size());
        drawn_.push_back(index);
    }
    scroll_row_ = clamp_scroll_row(scroll_row_);
    if (filter_model_ != nullptr)
        filter_model_->refilter();
}

void TimeView::follow_the_cursor() {
    if (frame_ == last_followed_frame_)
        return;
    last_followed_frame_ = frame_;
    const int columns = columns_on_screen();
    if (columns <= 0)
        return;
    if (frame_ >= scroll_frame_ && frame_ < scroll_frame_ + columns)
        return;
    scroll_frame_ = clamp_scroll_frame(frame_ - std::max(1, columns / 4));
}

void TimeView::land_a_frame(int frame) {
    if (frame_move_)
        frame_move_(std::max(frame, start_));
}

TimeView::FrameSubmission TimeView::submit_frame_text(const QString &text) {
    FrameSubmission out;
    const QString trimmed = text.trimmed();
    bool is_a_number = false;
    const int asked = trimmed.toInt(&is_a_number);
    if (trimmed.isEmpty() || !is_a_number) {
        out.problem = "the frame box holds '" + trimmed.toStdString() +
                      "', and that is not a whole frame number; the cursor did not move";
        frame_text_error_ = out.problem;
        emit labels_changed();
        return out;
    }
    out.ok = true;
    out.frame = std::max(asked, start_);
    frame_text_error_.clear();
    land_a_frame(out.frame);
    emit labels_changed();
    return out;
}

void TimeView::submit_the_frame(const QString &text) { (void)submit_frame_text(text); }

QString TimeView::frame_text() const { return QString::number(frame_); }

TimeView::FrameSubmission TimeView::submit_start_text(const QString &text) {
    FrameSubmission out;
    const QString trimmed = text.trimmed();
    bool is_a_number = false;
    const int asked = trimmed.toInt(&is_a_number);
    if (trimmed.isEmpty() || !is_a_number) {
        out.problem = "the start box holds '" + trimmed.toStdString() +
                      "', and that is not a whole frame number; the start frame did not move";
        frame_text_error_ = out.problem;
        emit labels_changed();
        return out;
    }
    out.ok = true;
    out.frame = asked;
    frame_text_error_.clear();
    if (start_move_)
        start_move_(asked);
    emit labels_changed();
    return out;
}

void TimeView::submit_the_start(const QString &text) { (void)submit_start_text(text); }

QString TimeView::start_text() const { return QString::number(start_); }

void TimeView::play_pause_pressed() {
    if (play_pause_)
        play_pause_();
}

void TimeView::choose_the_filter(const QString &name) {
    RowFilter named = filter_;
    if (!row_filter_named(name.toStdString(), &named))
        return;
    if (named == filter_)
        return;
    const TimeBefore was = before();
    filter_ = named;
    choose_the_rows();
    announce(was);
}

//   A press records where it landed and nothing else: what it means is decided when the pointer comes up, so a press
//   that turns into a drag never writes a click first. The answer is read back out of gesture(), and the script behind
//   this window is what acts on it.
TimeView::Gesture::Region TimeView::region_of(double x, double y) const {
    if (x < 0.0 || y < 0.0 || x >= grid_width_ || y >= grid_height_)
        return Gesture::Region::Outside;
    if (static_cast<int>(x) < kLabelWidth)
        return a_diamond_reaches(x, y) ? Gesture::Region::Grid : Gesture::Region::Names;
    if (static_cast<int>(y) < kRulerHeight)
        return Gesture::Region::Ruler;
    return Gesture::Region::Grid;
}

//   The leftmost column's diamond is painted on that column's own left edge, so half of it stands over the names
//   column. That half names the same key as the half on the grid's side, so a pixel it reaches is a pixel of the grid;
//   every other pixel of the names column stays the names column, where a press does nothing.
bool TimeView::a_diamond_reaches(double x, double y) const {
    if (static_cast<int>(x) >= kLabelWidth || static_cast<int>(y) < kRulerHeight)
        return false;
    return key_at(row_at(static_cast<int>(y)), x, y) >= 0;
}

void TimeView::note_the_pointer(double x, double y) {
    gesture_.pointer = region_of(x, y);
    gesture_.to_slot = drawn_.empty() ? -1 : row_on_screen(static_cast<int>(y));
    gesture_.to_frame = clamped(frame_on_screen(static_cast<int>(x)), start_, end_frame());
    const double the_way_x = x - gesture_.press_x;
    const double the_way_y = y - gesture_.press_y;
    gesture_.beyond = the_way_x * the_way_x + the_way_y * the_way_y > kTheBandThreshold * kTheBandThreshold;
    gesture_.band = gesture_.band || gesture_.beyond;
    //   Under the last row there is no cell to band over: the room below the rows is a blank press either way. The
    //   rectangle is the page's own pixels, so it follows the pointer to the grid's edge and stops there.
    gesture_.band_rect =
        gesture_.names_a_row() && gesture_.to_slot >= 0
            ? band_between(gesture_.from_slot, gesture_.to_slot, frame_on_screen(static_cast<int>(gesture_.press_x)),
                           frame_on_screen(static_cast<int>(x)))
            : QRect();
}

void TimeView::note_the_press(double x, double y, int modifiers) {
    gesture_ = Gesture();
    gesture_.phase = Gesture::Phase::Press;
    gesture_.ctrl = (modifiers & Qt::ControlModifier) != 0;
    gesture_.shift = (modifiers & Qt::ShiftModifier) != 0;
    gesture_.region = region_of(x, y);
    gesture_.press_x = x;
    gesture_.press_y = y;
    if (gesture_.region == Gesture::Region::Grid)
        gesture_.from_slot = row_at(static_cast<int>(y));
    gesture_.from_frame = frame_on_screen(static_cast<int>(x));
    if (gesture_.names_a_row()) {
        gesture_.aggregate = rows_model_ != nullptr && rows_model_->row_is_aggregate(table_row_of(gesture_.from_slot));
        gesture_.has_key = cell_of(gesture_.from_slot, gesture_.from_frame);
        const int key = key_at(gesture_.from_slot, x, y);
        if (key >= 0) {
            gesture_.key_frame = key;
            gesture_.key_x = x_of_frame(key);
            gesture_.key_y = kRulerHeight + (gesture_.from_slot - scroll_row_) * kRowHeight + kRowHeight / 2;
        }
    }
    note_the_pointer(x, y);
}

void TimeView::press_the_grid(double x, double y, int modifiers) {
    //   A press records where it landed and calls nobody: what it means is decided when the pointer moves or lets go.
    if (band_active_) {
        band_active_ = false;
        emit band_changed();
    }
    note_the_press(x, y, modifiers);
}

void TimeView::drag_the_grid(double x, double y) {
    if (!gesture_.pressing())
        return;
    const int was_slot = gesture_.to_slot;
    const int was_frame = gesture_.to_frame;
    gesture_.phase = Gesture::Phase::Drag;
    note_the_pointer(x, y);
    const bool the_band_now = gesture_.beyond && gesture_.names_a_row();
    const bool the_cells_moved = gesture_.to_slot != was_slot || gesture_.to_frame != was_frame;
    if (the_band_now != band_active_ || (the_band_now && the_cells_moved)) {
        band_active_ = the_band_now;
        emit band_changed();
    }
    if (gesture_happened_)
        gesture_happened_();
}

void TimeView::release_the_grid(double x, double y) {
    if (!gesture_.pressing())
        return;
    gesture_.phase = Gesture::Phase::Release;
    note_the_pointer(x, y);
    const bool the_band_was_drawn = band_active_;
    band_active_ = false;
    if (the_band_was_drawn)
        emit band_changed();
    if (gesture_happened_)
        gesture_happened_();
}

void TimeView::wheel_the_grid(int notches, bool ctrl, bool shift) {
    if (notches == 0)
        return;
    if (ctrl)
        set_display(clamped(px_per_frame_ + notches, kMinPxPerFrame, kMaxPxPerFrame), -1, -1, -1);
    else if (shift)
        set_display(-1, scroll_frame_ - notches * 5, -1, -1);
    else
        set_display(-1, -1, scroll_row_ - notches, -1);
}

void TimeView::slide_to_row(double position) {
    const int total = static_cast<int>(drawn_.size());
    set_display(-1, -1, static_cast<int>(std::lround(position * total)), -1);
}

void TimeView::slide_to_frame(double position) {
    const int frames = end_frame() - start_ + 1;
    set_display(-1, start_ + static_cast<int>(std::lround(position * frames)), -1, -1);
}

void TimeView::set_the_grid_extent(int width, int height) {
    if (width == grid_width_ && height == grid_height_)
        return;
    const TimeBefore was = before();
    grid_width_ = width;
    grid_height_ = height;
    scroll_frame_ = clamp_scroll_frame(scroll_frame_);
    scroll_row_ = clamp_scroll_row(scroll_row_);
    announce(was);
}

void TimeView::note_a_row_node(bool built) {
    row_nodes_ += built ? 1 : -1;
    if (row_nodes_ < 0)
        row_nodes_ = 0;
    emit row_nodes_changed();
    //   The scene builds and drops a delegate one at a time, so the line is said once the scene has settled: the wait
    //   restarts on every change, so a whole rebuild is one line and a scene that stopped moving says nothing.
    if (the_node_report_ != nullptr)
        the_node_report_->start();
}

void TimeView::report_the_row_nodes() {
    const int rows = static_cast<int>(drawn_.size());
    const int keys = static_cast<int>(keys_of_the_drawn_rows());
    if (row_nodes_ == reported_row_nodes_ && rows == reported_rows_ && keys == reported_keys_)
        return;
    reported_row_nodes_ = row_nodes_;
    reported_rows_ = rows;
    reported_keys_ = keys;
    std::printf("%s\n", mmdm::log_line(mmdm::LogLevel::Ok, "time view: " + std::to_string(row_nodes_) +
                                                               " row delegate(s) carry " +
                                                               std::to_string(drawn_.size()) + " row(s) and " +
                                                               std::to_string(keys_of_the_drawn_rows()) + " key(s)")
                            .c_str());
    std::fflush(stdout);
}

std::size_t TimeView::keys_of_the_drawn_rows() const {
    std::size_t keys = 0;
    if (rows_model_ == nullptr)
        return keys;
    for (const int source : drawn_) {
        for (const int frame : rows_model_->key_frames_of(source)) {
            if (frame >= start_)
                ++keys;
        }
    }
    return keys;
}

void TimeView::set_frame_move_callback(std::function<void(int frame)> callback) { frame_move_ = std::move(callback); }

void TimeView::set_start_move_callback(std::function<void(int frame)> callback) { start_move_ = std::move(callback); }

void TimeView::set_play_pause_callback(std::function<void()> callback) { play_pause_ = std::move(callback); }

void TimeView::set_gesture_callback(std::function<void()> callback) { gesture_happened_ = std::move(callback); }

void TimeView::set_delete_pressed(std::function<void()> callback) { delete_pressed_ = std::move(callback); }

bool TimeView::send_key(int key) {
    if (key != Qt::Key_Delete)
        return false;
    ++delete_presses_;
    if (delete_pressed_)
        delete_pressed_();
    return true;
}

QString TimeView::filter_name_q() const { return QString::fromUtf8(row_filter_name(filter_)); }

QString TimeView::play_label() const {
    return playing_ ? mmdm::gui::tr("time_view.pause") : mmdm::gui::tr("time_view.play");
}

QString TimeView::filter_selected_label() const { return mmdm::gui::tr("time_view.filter_selected"); }

QString TimeView::filter_keys_label() const { return mmdm::gui::tr("time_view.filter_with_keys"); }

QString TimeView::filter_all_label() const { return mmdm::gui::tr("time_view.filter_all"); }

QString TimeView::frame_tip() { return mmdm::gui::tr("time_view.frame_tooltip"); }

QString TimeView::start_label() const { return mmdm::gui::tr("time_view.start"); }

QString TimeView::start_tip() const { return mmdm::gui::tr("time_view.start_tooltip"); }

std::string TimeView::range_text() const {
    return mmdm::gui::tr("time_view.range").arg(frame_).arg(start_).arg(end_frame()).toStdString();
}

std::string TimeView::time_text() const {
    const double seconds = fps_ > 0 ? static_cast<double>(frame_) / static_cast<double>(fps_) : 0.0;
    return mmdm::gui::tr("time_view.time").arg(seconds, 0, 'f', 1).arg(fps_).toStdString();
}

std::string TimeView::data_text() const {
    return mmdm::gui::tr("time_view.data").arg(frame_).arg(QString::fromUtf8("none")).arg(QString()).toStdString();
}

std::string TimeView::data_counts_text() const {
    return mmdm::gui::tr("time_view.data_rows")
        .arg(frame_)
        .arg(static_cast<qlonglong>(drawn_.size()))
        .arg(static_cast<qlonglong>(keys_of_the_drawn_rows()))
        .toStdString();
}

}
}
