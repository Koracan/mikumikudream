#include "gui_next/time_view.h"

#include "gui_next/language.h"

#include <algorithm>

namespace mmdm {
namespace gui {
namespace {

int clamped(int value, int low, int high) { return value < low ? low : (value > high ? high : value); }

}

const char *const TimeView::kPlayName = "mmdm_time_view_play";
const char *const TimeView::kFrameName = "mmdm_time_view_frame";
const char *const TimeView::kRangeName = "mmdm_time_view_range";
const char *const TimeView::kTimeName = "mmdm_time_view_time";
const char *const TimeView::kFilterName = "mmdm_time_view_filter";
const char *const TimeView::kFilterKeysName = "mmdm_time_view_filter_keys";
const char *const TimeView::kFilterSelectedName = "mmdm_time_view_filter_selected";
const char *const TimeView::kDataName = "mmdm_time_view_data";
const char *const TimeView::kHScrollName = "mmdm_time_view_hscroll";
const char *const TimeView::kVScrollName = "mmdm_time_view_vscroll";

const char *row_filter_name(RowFilter filter) {
    switch (filter) {
    case RowFilter::Selected:
        return "selected";
    case RowFilter::WithKeys:
        return "with-keys";
    case RowFilter::All:
        return "all";
    }
    return "selected";
}

bool row_filter_named(const std::string &name, RowFilter *out) {
    for (const RowFilter one : {RowFilter::Selected, RowFilter::WithKeys, RowFilter::All}) {
        if (name != row_filter_name(one))
            continue;
        if (out != nullptr)
            *out = one;
        return true;
    }
    return false;
}

std::string row_filter_names_text(const std::string &separator) {
    std::string names;
    for (const RowFilter one : {RowFilter::Selected, RowFilter::WithKeys, RowFilter::All})
        names += (names.empty() ? "" : separator) + std::string(row_filter_name(one));
    return names;
}

TimeRowsFilter::TimeRowsFilter(QObject *parent) : QSortFilterProxyModel(parent) { setDynamicSortFilter(true); }

void TimeRowsFilter::set_the_filter(RowFilter filter) {
    if (filter_ == filter)
        return;
    filter_ = filter;
    refilter();
}

void TimeRowsFilter::refilter() {
    beginFilterChange();
    endFilterChange(QSortFilterProxyModel::Direction::Rows);
}

bool TimeRowsFilter::filterAcceptsRow(int row, const QModelIndex &parent) const {
    const QAbstractItemModel *source = sourceModel();
    if (source == nullptr || parent.isValid())
        return true;
    const QModelIndex at = source->index(row, 0);
    if (filter_ == RowFilter::All)
        return true;
    if (filter_ == RowFilter::Selected)
        return at.data(RowsModel::MarkedRole).toBool();
    return !at.data(RowsModel::KeyFramesRole).toList().isEmpty();
}

TimeView::TimeView(QObject *parent) : QObject(parent) { filter_model_ = new TimeRowsFilter(this); }

void TimeView::set_the_rows_model(RowsModel *model) {
    rows_model_ = model;
    filter_model_->setSourceModel(model);
}

QObject *TimeView::rows_model() { return filter_model_; }

int TimeView::clamped_frame(int frame) const { return clamped(frame, start_, std::max(start_, end_)); }

int TimeView::clamp_scroll_frame(int frame) const { return clamped(frame, start_, std::max(start_, end_)); }

void TimeView::set_range(int start_frame, int end_frame) {
    start_ = start_frame;
    end_ = std::max(start_frame, end_frame);
    frame_ = clamped_frame(frame_);
    emit range_changed();
    emit frame_changed();
}

void TimeView::show_rows(const std::vector<TimelineRow> &rows, int start_frame, int end_frame, int cursor_frame,
                         bool playing, int fps) {
    all_rows_ = rows;
    start_ = start_frame;
    end_ = std::max(start_frame, end_frame);
    frame_ = clamped_frame(cursor_frame);
    fps_ = fps;
    const bool the_switch_moved = playing_ != playing;
    playing_ = playing;
    scroll_frame_ = clamp_scroll_frame(scroll_frame_);
    emit range_changed();
    emit frame_changed();
    if (the_switch_moved)
        emit playing_changed();
}

void TimeView::show_frame(int frame) {
    const int next = clamped_frame(frame);
    if (next == frame_)
        return;
    frame_ = next;
    emit frame_changed();
}

void TimeView::set_marked(const std::vector<std::string> &marked, const std::string &the_main) {
    marked_ = marked;
    the_main_ = the_main;
    filter_model_->refilter();
}

void TimeView::retranslate() { emit language_changed(); }

TimeView::Display TimeView::display() const {
    Display display;
    display.px_per_frame = px_per_frame_;
    display.scroll_frame = scroll_frame_;
    display.scroll_row = scroll_row_;
    display.filter = filter_;
    return display;
}

int TimeView::set_display(int px_per_frame, int scroll_frame, int scroll_row, int filter) {
    RowFilter named = filter_;
    (void)row_filter_named(filter >= 0 ? row_filter_name(static_cast<RowFilter>(filter)) : std::string(), &named);
    const int next_px = clamped(px_per_frame, kMinPxPerFrame, kMaxPxPerFrame);
    const int next_frame = clamp_scroll_frame(scroll_frame);
    const int next_row = std::max(0, scroll_row);
    const int moved = (next_px != px_per_frame_ ? 1 : 0) + (next_frame != scroll_frame_ ? 1 : 0) +
                      (next_row != scroll_row_ ? 1 : 0) + (named != filter_ ? 1 : 0);
    px_per_frame_ = next_px;
    scroll_frame_ = next_frame;
    scroll_row_ = next_row;
    if (named != filter_) {
        filter_ = named;
        filter_model_->set_the_filter(filter_);
    }
    if (moved != 0)
        emit display_changed();
    return moved;
}

int TimeView::last_scroll_row() const { return std::max(0, static_cast<int>(all_rows_.size()) - 1); }

TimeView::FrameSubmission TimeView::submit_frame_text(const QString &text) {
    FrameSubmission out;
    bool is_a_number = false;
    const int asked = text.trimmed().toInt(&is_a_number);
    if (!is_a_number) {
        out.problem = mmdm::gui::tr("time_view.frame_problem").arg(text).toStdString();
        frame_text_error_ = out.problem;
        emit frame_changed();
        return out;
    }
    out.ok = true;
    out.frame = clamped_frame(asked);
    frame_text_error_.clear();
    emit frame_changed();
    return out;
}

void TimeView::submit_the_frame(const QString &text) {
    const FrameSubmission attempt = submit_frame_text(text);
    if (attempt.ok && frame_move_)
        frame_move_(attempt.frame);
}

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
    filter_ = named;
    filter_model_->set_the_filter(filter_);
    emit display_changed();
}

QString TimeView::filter_name_q() const { return QString::fromUtf8(row_filter_name(filter_)); }

QString TimeView::play_label() const {
    return playing_ ? mmdm::gui::tr("time_view.pause") : mmdm::gui::tr("time_view.play");
}

QString TimeView::filter_selected_label() const { return mmdm::gui::tr("time_view.filter_selected"); }

QString TimeView::filter_keys_label() const { return mmdm::gui::tr("time_view.filter_with_keys"); }

QString TimeView::filter_all_label() const { return mmdm::gui::tr("time_view.filter_all"); }

QString TimeView::frame_text() const { return QString::number(frame_); }

QString TimeView::frame_tip() { return mmdm::gui::tr("time_view.frame_tooltip"); }

void TimeView::set_frame_move_callback(std::function<void(int frame)> callback) { frame_move_ = std::move(callback); }

void TimeView::set_play_pause_callback(std::function<void()> callback) { play_pause_ = std::move(callback); }

void TimeView::set_cell_clicked(std::function<void(const std::string &, int)> callback) {
    cell_clicked_ = std::move(callback);
}

void TimeView::set_delete_pressed(std::function<void()> callback) { delete_pressed_ = std::move(callback); }

bool TimeView::send_key(int key) {
    if (key != Qt::Key_Delete)
        return false;
    ++delete_presses_;
    if (delete_pressed_)
        delete_pressed_();
    return true;
}

std::string TimeView::range_text() const {
    return mmdm::gui::tr("time_view.range").arg(frame_).arg(start_).arg(end_).toStdString();
}

std::string TimeView::time_text() const {
    const double seconds = fps_ > 0 ? static_cast<double>(frame_) / static_cast<double>(fps_) : 0.0;
    return mmdm::gui::tr("time_view.time").arg(seconds, 0, 'f', 1).arg(fps_).toStdString();
}

std::string TimeView::data_text() const {
    return mmdm::gui::tr("time_view.data").arg(frame_).arg(QString::fromUtf8("none")).arg(QString()).toStdString();
}

std::string TimeView::data_counts_text() const {
    std::size_t keys = 0;
    for (const TimelineRow &one : all_rows_)
        keys += one.keys.size();
    return mmdm::gui::tr("time_view.data_rows")
        .arg(frame_)
        .arg(static_cast<qlonglong>(all_rows_.size()))
        .arg(static_cast<qlonglong>(keys))
        .toStdString();
}

}
}
