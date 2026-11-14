#include "gui/time_view.h"

#include "gui/language.h"

#include <QtCore/QString>
#include <QtCore/QSignalBlocker>
#include <QtGui/QFontMetrics>
#include <QtGui/QMouseEvent>
#include <QtGui/QPainter>
#include <QtGui/QPaintEvent>
#include <QtGui/QResizeEvent>
#include <QtGui/QWheelEvent>
#include <QtWidgets/QHBoxLayout>
#include <QtWidgets/QLabel>
#include <QtWidgets/QLineEdit>
#include <QtWidgets/QScrollBar>
#include <QtWidgets/QToolButton>
#include <QtWidgets/QVBoxLayout>

#include <algorithm>
#include <cstdlib>

namespace mmdm {
namespace gui {
namespace {

int clamped(int value, int low, int high) { return value < low ? low : (value > high ? high : value); }

struct TheFilterNames {
    RowFilter filter;
    const char *name;
    const char *object_name;
    const char *catalog_key;
};

const TheFilterNames kTheFilters[] = {
    {RowFilter::Selected, "selected", "mmdm_time_view_filter", "time_view.filter_selected"},
    {RowFilter::WithKeys, "with_keys", "mmdm_time_view_filter_with_keys", "time_view.filter_with_keys"},
    {RowFilter::All, "all", "mmdm_time_view_filter_all", "time_view.filter_all"},
};

const std::string kAnEmptyIdentity;

const QColor kCanvasFill(44, 46, 50);
const QColor kRulerTick(120, 124, 132);
const QColor kRulerText(196, 200, 206);
const QColor kRulerLine(92, 96, 102);
const QColor kRowLine(58, 61, 66);
const QColor kColumnDivider(92, 96, 102);
const QColor kNameText(210, 214, 220);
const QColor kKeyDiamond(0x7F, 0xC4, 0xF5);
const QColor kCursorLine(226, 96, 96);

//   How many frames stand between two numbers of the ruler: the columns get a number each while they are wide, ten frames
//   apart at the default zoom, and coarser still when they are narrow, so that two numbers never land on each other.
int ruler_step(int px_per_frame) {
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
std::vector<std::string> the_rows_the_selection_stands_on(const std::vector<std::string> &marked,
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
std::vector<bool> the_rows_with_their_ancestors(const std::vector<TimelineRow> &rows,
                                                const std::vector<std::string> &identities) {
    std::vector<bool> wanted(rows.size(), false);
    for (const std::string &identity : identities) {
        std::string cursor = identity;
        while (!cursor.empty()) {
            const auto found = std::find_if(rows.begin(), rows.end(),
                                            [&cursor](const TimelineRow &one) { return one.identity == cursor; });
            if (found == rows.end())
                break;
            const std::size_t at = static_cast<std::size_t>(found - rows.begin());
            if (wanted[at])
                break;
            wanted[at] = true;
            cursor = found->parent;
        }
    }
    return wanted;
}

}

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

TimeGrid::TimeGrid(QWidget *parent) : QWidget(parent) {
    setObjectName(QString::fromUtf8(object_name()));
    setFocusPolicy(Qt::StrongFocus);
    setAutoFillBackground(true);
}

void TimeGrid::set_rows(const std::vector<TimelineRow> &rows) {
    rows_ = rows;
    update();
}

void TimeGrid::set_range(int start_frame, int end_frame) {
    start_frame_ = start_frame;
    end_frame_ = std::max(start_frame, end_frame);
    update();
}

void TimeGrid::set_view(int px_per_frame, int scroll_frame, int scroll_row, int cursor_frame) {
    px_per_frame_ = px_per_frame;
    scroll_frame_ = scroll_frame;
    scroll_row_ = scroll_row;
    cursor_frame_ = cursor_frame;
    line_x_ = x_of_frame(cursor_frame_);
    update();
}

void TimeGrid::set_marked(const std::vector<std::string> &marked, const std::string &the_main) {
    marked_ = marked;
    the_main_ = the_main;
    update();
}

int TimeGrid::rows_on_screen() const {
    const int space = height() - kRulerHeight;
    return space <= 0 ? 0 : space / kRowHeight;
}

int TimeGrid::columns_on_screen() const {
    const int space = width() - kLabelWidth;
    return space <= 0 ? 0 : space / std::max(1, px_per_frame_);
}

int TimeGrid::x_of_frame(int frame) const {
    return kLabelWidth + (frame - scroll_frame_) * px_per_frame_ - px_per_frame_ / 2;
}

int TimeGrid::frame_of_x(int x) const {
    if (x < kLabelWidth)
        return start_frame_ + scroll_frame_;
    return scroll_frame_ + (x - kLabelWidth + px_per_frame_ / 2) / std::max(1, px_per_frame_);
}

int TimeGrid::row_at(int y) const {
    if (y < kRulerHeight)
        return -1;
    const int row = scroll_row_ + (y - kRulerHeight) / kRowHeight;
    return row >= 0 && row < static_cast<int>(rows_.size()) ? row : -1;
}

const std::string &TimeGrid::identity_of_row(int row) const {
    if (row < 0 || row >= static_cast<int>(rows_.size()))
        return kAnEmptyIdentity;
    return rows_[static_cast<std::size_t>(row)].identity;
}

bool TimeGrid::cell_of(int row, int frame) const {
    if (row < 0 || row >= static_cast<int>(rows_.size()))
        return false;
    for (const FrameIndex one : rows_[static_cast<std::size_t>(row)].keys) {
        if (static_cast<int>(one) == frame)
            return true;
    }
    return false;
}

bool TimeGrid::row_is_marked(const std::string &identity) const {
    return std::find(marked_.begin(), marked_.end(), identity) != marked_.end();
}

SelectionPaint TimeGrid::mark_of(const std::string &identity) const {
    if (!row_is_marked(identity))
        return SelectionPaint::None;
    return identity == the_main_ ? SelectionPaint::Main : SelectionPaint::Member;
}

void TimeGrid::set_cell_clicked(std::function<void(const std::string &, int)> callback) {
    cell_clicked_ = std::move(callback);
}

void TimeGrid::set_frame_clicked(std::function<void(int)> callback) { frame_clicked_ = std::move(callback); }

void TimeGrid::set_delete_pressed(std::function<void()> callback) { delete_pressed_ = std::move(callback); }

void TimeGrid::set_wheel_moved(std::function<void(int)> callback) { wheel_moved_ = std::move(callback); }

bool TimeGrid::send_key(int key) {
    if (key != Qt::Key_Delete)
        return false;
    ++delete_presses_;
    if (delete_pressed_)
        delete_pressed_();
    return true;
}

void TimeGrid::paintEvent(QPaintEvent *event) {
    QWidget::paintEvent(event);
    QPainter painter(this);
    painter.fillRect(rect(), kCanvasFill);
    painter.setFont(font());

    //   The ticks and their numbers stay inside the ruler: the key lane below belongs to the diamonds, and a line per
    //   frame down it was what buried them.
    const int step = ruler_step(px_per_frame_);
    const int last_column = scroll_frame_ + columns_on_screen();
    const int first_tick = scroll_frame_ - scroll_frame_ % std::max(1, step);
    for (int frame = first_tick; frame <= last_column + step; frame += step) {
        if (frame < start_frame_ || frame > end_frame_)
            continue;
        const int x = std::max(kLabelWidth, x_of_frame(frame));
        if (x > width())
            break;
        painter.setPen(kRulerTick);
        painter.drawLine(x, 0, x, kRulerHeight);
        painter.setPen(kRulerText);
        painter.drawText(QRect(x + 3, 0, std::max(24, px_per_frame_ * step), kRulerHeight),
                         Qt::AlignLeft | Qt::AlignVCenter, QString::number(frame));
    }

    const int shown = std::min(rows_on_screen(), static_cast<int>(rows_.size()) - scroll_row_);
    for (int slot = 0; slot < shown; ++slot) {
        const TimelineRow &one = rows_[static_cast<std::size_t>(scroll_row_ + slot)];
        const int top = kRulerHeight + slot * kRowHeight;
        const SelectionPaint mark = mark_of(one.identity);
        const SelectionStyle style = selection_style(mark);
        //   A chosen row carries one colour from the name across the key lane: reading a row's keys means following one
        //   band, and two different fills side by side cut that band in half at the name column.
        if (mark != SelectionPaint::None)
            painter.fillRect(0, top, width(), kRowHeight, style.fill);
        QFont name_font = font();
        name_font.setBold(style.bold);
        painter.setFont(name_font);
        painter.setPen(mark == SelectionPaint::None ? kNameText : style.text);
        const QString name =
            QFontMetrics(name_font).elidedText(QString::fromStdString(one.name), Qt::ElideRight, kLabelWidth - 10);
        painter.drawText(QRect(4, top, kLabelWidth - 8, kRowHeight), Qt::AlignLeft | Qt::AlignVCenter, name);
        painter.setFont(font());
        painter.setPen(kRowLine);
        painter.drawLine(0, top + kRowHeight - 1, width(), top + kRowHeight - 1);
    }

    painter.setPen(kRulerLine);
    painter.drawLine(kLabelWidth, kRulerHeight - 1, width(), kRulerHeight - 1);
    painter.setPen(kColumnDivider);
    painter.drawLine(kLabelWidth - 1, 0, kLabelWidth - 1, height());

    //   The diamonds stand over the column line and over a chosen row's fill: where they sit is the answer to "which
    //   frame", and a line drawn across them would take that answer away.
    painter.setPen(Qt::NoPen);
    painter.setBrush(kKeyDiamond);
    const int half = std::max(2, std::min(4, px_per_frame_ / 2));
    for (int slot = 0; slot < shown; ++slot) {
        const TimelineRow &one = rows_[static_cast<std::size_t>(scroll_row_ + slot)];
        const int y = kRulerHeight + slot * kRowHeight + kRowHeight / 2;
        for (const FrameIndex frame : one.keys) {
            const int at = static_cast<int>(frame);
            if (at < scroll_frame_ - 1 || at > last_column + 1)
                continue;
            const int x = x_of_frame(at);
            if (x < kLabelWidth - half || x > width() + half)
                continue;
            const QPoint diamond[4] = {QPoint(x, y - half), QPoint(x + half, y), QPoint(x, y + half),
                                       QPoint(x - half, y)};
            painter.drawPolygon(diamond, 4);
        }
    }
    painter.setBrush(Qt::NoBrush);

    //   The cursor is clamped to the first column: its own x is the centre of frame zero's column and so stands a little
    //   left of the lane, where the line would be hidden under the names.
    const int cursor_x = std::max(kLabelWidth, std::min(line_x_, width()));
    painter.setPen(kCursorLine);
    painter.drawLine(cursor_x, 0, cursor_x, height());
}

void TimeGrid::mousePressEvent(QMouseEvent *event) {
    if (event == nullptr) {
        QWidget::mousePressEvent(event);
        return;
    }
    const int frame = frame_of_x(static_cast<int>(event->position().x()));
    const int row = row_at(static_cast<int>(event->position().y()));
    if (row < 0) {
        scrubbing_ = true;
        dragged_frame_ = frame;
        if (frame_clicked_)
            frame_clicked_(clamped(frame, start_frame_, end_frame_));
        event->accept();
        return;
    }
    if (!cell_of(row, frame))
        return;
    if (cell_clicked_)
        cell_clicked_(identity_of_row(row), frame);
    event->accept();
}

void TimeGrid::mouseMoveEvent(QMouseEvent *event) {
    if (event == nullptr || !scrubbing_) {
        QWidget::mouseMoveEvent(event);
        return;
    }
    report_a_dragged_frame(clamped(frame_of_x(static_cast<int>(event->position().x())), start_frame_, end_frame_));
    event->accept();
}

void TimeGrid::mouseReleaseEvent(QMouseEvent *event) {
    scrubbing_ = false;
    QWidget::mouseReleaseEvent(event);
}

void TimeGrid::wheelEvent(QWheelEvent *event) {
    if (event == nullptr) {
        QWidget::wheelEvent(event);
        return;
    }
    const int notches = event->angleDelta().y() / 120;
    if (notches == 0) {
        QWidget::wheelEvent(event);
        return;
    }
    event->accept();
    if (wheel_moved_)
        wheel_moved_(notches);
}

void TimeGrid::keyPressEvent(QKeyEvent *event) {
    if (event != nullptr && event->key() == Qt::Key_Delete) {
        send_key(Qt::Key_Delete);
        event->accept();
        return;
    }
    QWidget::keyPressEvent(event);
}

void TimeGrid::report_a_dragged_frame(int frame) {
    if (frame == dragged_frame_)
        return;
    dragged_frame_ = frame;
    if (frame_clicked_)
        frame_clicked_(frame);
}

TimeView::TimeView(QWidget *parent) : QWidget(parent) {
    setObjectName(QString::fromUtf8("mmdm_time_view"));
    setMinimumHeight(120);

    QVBoxLayout *outer = new QVBoxLayout(this);
    outer->setContentsMargins(6, 4, 6, 4);
    outer->setSpacing(2);

    QHBoxLayout *row = new QHBoxLayout();
    row->setSpacing(6);
    play_button_ = new QToolButton(this);
    play_button_->setObjectName(QString::fromUtf8(kPlayName));
    row->addWidget(play_button_);

    frame_edit_ = new QLineEdit(this);
    frame_edit_->setObjectName(QString::fromUtf8(kFrameName));
    frame_edit_->setFixedWidth(76);
    frame_edit_->setAlignment(Qt::AlignRight | Qt::AlignVCenter);
    row->addWidget(frame_edit_);

    range_label_ = new QLabel(this);
    range_label_->setObjectName(QString::fromUtf8(kRangeName));
    row->addWidget(range_label_);
    time_label_ = new QLabel(this);
    time_label_->setObjectName(QString::fromUtf8(kTimeName));
    row->addWidget(time_label_);

    row->addStretch(1);
    for (const TheFilterNames &decl : kTheFilters) {
        QToolButton *button = new QToolButton(this);
        button->setObjectName(QString::fromUtf8(decl.object_name));
        button->setCheckable(true);
        filter_buttons_[static_cast<int>(decl.filter)] = button;
        row->addWidget(button);
    }
    outer->addLayout(row);

    QHBoxLayout *grid_row = new QHBoxLayout();
    grid_row->setContentsMargins(0, 0, 0, 0);
    grid_row->setSpacing(0);
    grid_ = new TimeGrid(this);
    grid_row->addWidget(grid_, 1);
    vscroll_ = new QScrollBar(Qt::Vertical, this);
    vscroll_->setObjectName(QString::fromUtf8(kVScrollName));
    grid_row->addWidget(vscroll_);
    outer->addLayout(grid_row, 1);

    hscroll_ = new QScrollBar(Qt::Horizontal, this);
    hscroll_->setObjectName(QString::fromUtf8(kHScrollName));
    outer->addWidget(hscroll_);

    data_label_ = new QLabel(this);
    data_label_->setObjectName(QString::fromUtf8(kDataName));
    outer->addWidget(data_label_);

    QObject::connect(play_button_, &QToolButton::clicked, this, [this] {
        if (play_pause_)
            play_pause_();
    });
    QObject::connect(frame_edit_, &QLineEdit::returnPressed, this, [this] { submit_frame_text(frame_edit_->text()); });
    for (int slot = 0; slot < 3; ++slot) {
        QToolButton *button = filter_buttons_[slot];
        if (button == nullptr)
            continue;
        QObject::connect(button, &QToolButton::clicked, this, [this, slot] { set_display(-1, -1, -1, slot); });
    }
    grid_->set_cell_clicked([this](const std::string &identity, int frame) {
        if (cell_clicked_)
            cell_clicked_(identity, frame);
    });
    grid_->set_frame_clicked([this](int frame) { land_a_frame(frame); });
    grid_->set_delete_pressed([this] {
        if (delete_pressed_)
            delete_pressed_();
    });
    grid_->set_wheel_moved([this](int notches) {
        const Qt::KeyboardModifiers held = QGuiApplication::keyboardModifiers();
        if ((held & Qt::ControlModifier) != 0)
            set_display(clamped(px_per_frame_ + notches, kMinPxPerFrame, kMaxPxPerFrame), -1, -1, -1);
        else if ((held & Qt::ShiftModifier) != 0)
            set_display(-1, scroll_frame_ - notches * 5, -1, -1);
        else
            set_display(-1, -1, scroll_row_ - notches, -1);
    });
    QObject::connect(hscroll_, &QScrollBar::valueChanged, this, [this](int value) {
        if (syncing_scrollbars_)
            return;
        set_display(-1, value, -1, -1);
    });
    QObject::connect(vscroll_, &QScrollBar::valueChanged, this, [this](int value) {
        if (syncing_scrollbars_)
            return;
        set_display(-1, -1, value, -1);
    });
    sync_filter_buttons();
    retranslate();
    sync_view();
    refresh_labels();
}

TimeView::~TimeView() = default;

void TimeView::set_frame_move_callback(std::function<void(int frame)> callback) { frame_move_ = std::move(callback); }

void TimeView::set_play_pause_callback(std::function<void()> callback) { play_pause_ = std::move(callback); }

void TimeView::set_cell_clicked(std::function<void(const std::string &, int)> callback) {
    cell_clicked_ = std::move(callback);
}

void TimeView::set_delete_pressed(std::function<void()> callback) { delete_pressed_ = std::move(callback); }

void TimeView::retranslate() {
    if (play_button_ != nullptr) {
        play_button_->setText(playing() ? mmdm::gui::tr("time_view.pause") : mmdm::gui::tr("time_view.play"));
        play_button_->setToolTip(mmdm::gui::tr("time_view.play_tooltip"));
    }
    if (frame_edit_ != nullptr)
        frame_edit_->setToolTip(mmdm::gui::tr("time_view.frame_tooltip"));
    if (grid_ != nullptr)
        grid_->setToolTip(mmdm::gui::tr("time_view.keys_tooltip"));
    for (const TheFilterNames &decl : kTheFilters) {
        QToolButton *button = filter_buttons_[static_cast<int>(decl.filter)];
        if (button == nullptr)
            continue;
        button->setText(mmdm::gui::tr(decl.catalog_key));
        button->setToolTip(mmdm::gui::tr("time_view.filter_all_tooltip"));
    }
    refresh_labels();
}

void TimeView::show_rows(const std::vector<TimelineRow> &rows, int start_frame, int end_frame, int cursor_frame,
                         bool playing, int fps) {
    playing_ = playing;
    fps_ = fps;
    all_rows_ = rows;
    start_ = start_frame;
    end_ = std::max(start_frame, end_frame);
    frame_ = clamped(cursor_frame, start_, end_);
    choose_the_rows();
    if (frame_edit_ != nullptr && !frame_edit_->hasFocus()) {
        const QSignalBlocker blocker(*frame_edit_);
        frame_edit_->setText(QString::number(frame_));
    }
    sync_view();
    refresh_labels();
}

void TimeView::show_frame(int frame) {
    frame_ = clamped(frame, start_, end_);
    follow_the_cursor();
    if (frame_edit_ != nullptr && !frame_edit_->hasFocus()) {
        const QSignalBlocker blocker(*frame_edit_);
        frame_edit_->setText(QString::number(frame_));
    }
    sync_view();
    refresh_labels();
}

void TimeView::set_range(int start_frame, int end_frame) {
    start_ = start_frame;
    end_ = std::max(start_frame, end_frame);
    frame_ = clamped(frame_, start_, end_);
    scroll_frame_ = clamp_scroll_frame(scroll_frame_);
    sync_view();
    refresh_labels();
}

void TimeView::set_marked(const std::vector<std::string> &marked, const std::string &the_main) {
    marked_ = marked;
    the_main_ = the_main;
    if (grid_ != nullptr)
        grid_->set_marked(marked_, the_main_);
    choose_the_rows();
}

void TimeView::choose_the_rows() {
    const std::vector<std::string> standing = the_rows_the_selection_stands_on(marked_, the_main_);
    std::vector<bool> under_the_selection;
    if (filter_ == RowFilter::Selected)
        under_the_selection = the_rows_with_their_ancestors(all_rows_, standing);
    drawn_.clear();
    for (std::size_t index = 0; index < all_rows_.size(); ++index) {
        const TimelineRow &one = all_rows_[index];
        bool show = false;
        switch (filter_) {
        case RowFilter::Selected:
            show = under_the_selection[index];
            break;
        case RowFilter::WithKeys:
            show = !one.keys.empty() || is_among(standing, one.identity);
            break;
        case RowFilter::All:
            show = true;
            break;
        }
        if (show)
            drawn_.push_back(one);
    }
    scroll_row_ = clamp_scroll_row(scroll_row_);
    if (grid_ != nullptr)
        grid_->set_rows(drawn_);
}

void TimeView::sync_filter_buttons() {
    for (const TheFilterNames &decl : kTheFilters) {
        QToolButton *button = filter_buttons_[static_cast<int>(decl.filter)];
        if (button != nullptr)
            button->setChecked(decl.filter == filter_);
    }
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
            sync_filter_buttons();
            choose_the_rows();
        }
    }
    if (scroll_row >= 0) {
        const int wanted = clamp_scroll_row(scroll_row);
        if (wanted != scroll_row_)
            ++changed;
        scroll_row_ = wanted;
    }
    sync_view();
    refresh_labels();
    return changed;
}

int TimeView::last_scroll_row() const {
    const int total = static_cast<int>(drawn_.size());
    const int page = grid_ != nullptr ? grid_->rows_on_screen() : 0;
    if (page <= 0)
        return std::max(0, total - 1);
    return std::max(0, total - page);
}

int TimeView::clamp_scroll_frame(int frame) const { return clamped(frame, start_, std::max(start_, end_)); }

int TimeView::clamp_scroll_row(int row) const { return clamped(row, 0, last_scroll_row()); }

void TimeView::follow_the_cursor() {
    if (frame_ == last_followed_frame_)
        return;
    last_followed_frame_ = frame_;
    const int columns = grid_ != nullptr ? grid_->columns_on_screen() : 0;
    if (columns <= 0)
        return;
    if (frame_ < scroll_frame_)
        scroll_frame_ = clamp_scroll_frame(frame_);
    else if (frame_ > scroll_frame_ + columns)
        scroll_frame_ = clamp_scroll_frame(frame_ - columns);
}

void TimeView::land_a_frame(int frame) {
    if (frame_move_)
        frame_move_(clamped(frame, start_, end_));
}

void TimeView::sync_view() {
    if (grid_ == nullptr)
        return;
    grid_->set_range(start_, end_);
    grid_->set_view(px_per_frame_, scroll_frame_, scroll_row_, frame_);
    sync_scrollbars();
}

void TimeView::sync_scrollbars() {
    syncing_scrollbars_ = true;
    const int columns = grid_ != nullptr ? grid_->columns_on_screen() : 0;
    if (hscroll_ != nullptr) {
        hscroll_->setRange(start_, std::max(start_, end_));
        hscroll_->setPageStep(std::max(1, columns));
        hscroll_->setValue(scroll_frame_);
    }
    if (vscroll_ != nullptr) {
        const int page = grid_ != nullptr ? grid_->rows_on_screen() : 0;
        vscroll_->setRange(0, last_scroll_row());
        vscroll_->setPageStep(std::max(1, page));
        vscroll_->setValue(scroll_row_);
    }
    syncing_scrollbars_ = false;
}

void TimeView::resizeEvent(QResizeEvent *event) {
    QWidget::resizeEvent(event);
    sync_view();
}

TimeView::FrameSubmission TimeView::submit_frame_text(const QString &text) {
    FrameSubmission out;
    const QString trimmed = text.trimmed();
    bool ok = false;
    const int asked = trimmed.toInt(&ok);
    if (trimmed.isEmpty() || !ok) {
        out.problem = "the frame box holds '" + trimmed.toStdString() +
                      "', and that is not a whole frame number; the cursor did not move";
        frame_text_error_ = out.problem;
        refresh_labels();
        return out;
    }
    out.ok = true;
    out.frame = clamped(asked, start_, end_);
    frame_text_error_.clear();
    land_a_frame(out.frame);
    return out;
}

QString TimeView::frame_text() const { return frame_edit_ != nullptr ? frame_edit_->text() : QString(); }

QString TimeView::frame_tip() { return mmdm::gui::tr("time_view.frame_tooltip"); }

TimeView::CellClick TimeView::click_cell(const std::string &identity, int frame) {
    if (grid_ == nullptr)
        return CellClick::Unknown;
    int row = -1;
    for (int slot = 0; slot < grid_->visible_rows(); ++slot) {
        if (grid_->identity_of_row(slot) == identity) {
            row = slot;
            break;
        }
    }
    if (row < 0)
        return CellClick::Unknown;
    if (!grid_->cell_of(row, frame))
        return CellClick::Unknown;
    //   A row that names a group or a model speaks for the keys beneath it: on those rows a diamond says this frame has
    //   keys, so the click moves the cursor and selects no key.
    if (identity.rfind("group:", 0) == 0 || identity.rfind("model:", 0) == 0 || identity == "model:0") {
        land_a_frame(frame);
        return CellClick::Aggregate;
    }
    if (cell_clicked_)
        cell_clicked_(identity, frame);
    return CellClick::Selected;
}

bool TimeView::send_key(int key) { return grid_ != nullptr && grid_->send_key(key); }

long long TimeView::delete_presses() const { return grid_ == nullptr ? 0 : grid_->delete_presses(); }

std::string TimeView::range_text() const {
    return mmdm::gui::tr("time_view.range").arg(frame_).arg(start_).arg(end_).toStdString();
}

std::string TimeView::time_text() const {
    const double seconds = fps_ > 0 ? static_cast<double>(frame_) / static_cast<double>(fps_) : 0.0;
    return mmdm::gui::tr("time_view.time").arg(seconds, 0, 'f', 1).arg(fps_).toStdString();
}

//   The one line under the grid: the frame the cursor stands on and what the frame cache holds. This session keeps no
//   frame cache at all, so that cell has nothing to name and says none, which is the word the line had when nothing was
//   cached; the two counts ride in the tooltip so that the line stays one line.
std::string TimeView::data_text() const {
    return mmdm::gui::tr("time_view.data").arg(frame_).arg(QString::fromUtf8("none")).arg(QString()).toStdString();
}

std::string TimeView::data_counts_text() const {
    std::size_t keys = 0;
    for (const TimelineRow &one : drawn_)
        keys += one.keys.size();
    return mmdm::gui::tr("time_view.data_rows")
        .arg(frame_)
        .arg(static_cast<qlonglong>(drawn_.size()))
        .arg(static_cast<qlonglong>(keys))
        .toStdString();
}

void TimeView::refresh_labels() {
    if (play_button_ != nullptr)
        play_button_->setText(playing() ? mmdm::gui::tr("time_view.pause") : mmdm::gui::tr("time_view.play"));
    if (range_label_ != nullptr)
        range_label_->setText(QString::fromStdString(range_text()));
    if (time_label_ != nullptr)
        time_label_->setText(QString::fromStdString(time_text()));
    if (data_label_ != nullptr) {
        data_label_->setToolTip(QString::fromStdString(data_counts_text()));
        data_label_->setText(frame_text_error_.empty() ? QString::fromStdString(data_text())
                                                       : QString::fromStdString(frame_text_error_));
    }
}

}
}
