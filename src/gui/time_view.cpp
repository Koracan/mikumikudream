#include "gui/time_view.h"

#include "gui/i18n.h"
#include "io/json_writer.h"
#include "session/app_session.h"
#include "session/phase_ledger.h"

#include <QtCore/QCoreApplication>
#include <QtCore/QSignalBlocker>
#include <QtCore/QTimer>
#include <QtGui/QFontMetrics>
#include <QtGui/QGuiApplication>
#include <QtGui/QKeyEvent>
#include <QtGui/QMouseEvent>
#include <QtGui/QPainter>
#include <QtGui/QPaintEvent>
#include <QtGui/QResizeEvent>
#include <QtGui/QWheelEvent>
#include <QtWidgets/QButtonGroup>
#include <QtWidgets/QHBoxLayout>
#include <QtWidgets/QLabel>
#include <QtWidgets/QLineEdit>
#include <QtWidgets/QScrollBar>
#include <QtWidgets/QToolButton>
#include <QtWidgets/QVBoxLayout>

#include <algorithm>
#include <chrono>
#include <cstdio>
#include <cstdint>
#include <string>

namespace mmdm {
namespace gui {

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

namespace {

//   一档的三个名字：算子参数取的那一个（闭集的一处来源）、控件名、目录那一行的键。
struct RowFilterDecl {
    RowFilter filter;
    const char *value;
    const char *object_name;
    const char *catalog_key;
};

const RowFilterDecl kRowFilters[3] = {
    {RowFilter::Selected, "selected", TimeView::kFilterSelectedName, "time_view.filter_selected"},
    {RowFilter::WithKeys, "with_keys", TimeView::kFilterKeysName, "time_view.filter_with_keys"},
    {RowFilter::All, "all", TimeView::kFilterName, "time_view.filter_all"},
};

std::string plain(const QString &text) { return text.toUtf8().toStdString(); }

std::int64_t steady_ns() {
    return std::chrono::duration_cast<std::chrono::nanoseconds>(std::chrono::steady_clock::now().time_since_epoch())
        .count();
}

int floor_divide(int value, int by) {
    if (by <= 0)
        return 0;
    return value >= 0 ? value / by : -((-value + by - 1) / by);
}

int clamp_int(int value, int low, int high) { return std::max(low, std::min(high, value)); }

//   列上的刻度：缩放小的时候每隔十帧、五十帧才写一个数字，缩放大的时候每帧都写。
int ruler_step(int px_per_frame) {
    if (px_per_frame >= 24)
        return 1;
    if (px_per_frame >= 12)
        return 5;
    if (px_per_frame >= 6)
        return 10;
    return 50;
}

//   一个整帧号：只有数字、不许多余的符号、不许前导零（"012" 是另一个写法，不是 12）。
bool whole_frame(const QString &text, int *out) {
    const QString trimmed = text.trimmed();
    if (trimmed.isEmpty() || trimmed.size() > 9)
        return false;
    if (trimmed.size() > 1 && trimmed.at(0) == QLatin1Char('0'))
        return false;
    int value = 0;
    for (const QChar ch : trimmed) {
        if (ch < QLatin1Char('0') || ch > QLatin1Char('9'))
            return false;
        value = value * 10 + (ch.unicode() - '0');
    }
    *out = value;
    return true;
}

}

const char *row_filter_name(RowFilter filter) {
    for (const RowFilterDecl &decl : kRowFilters) {
        if (decl.filter == filter)
            return decl.value;
    }
    return kRowFilters[0].value;
}

bool row_filter_named(const std::string &name, RowFilter *out) {
    for (const RowFilterDecl &decl : kRowFilters) {
        if (name == decl.value) {
            *out = decl.filter;
            return true;
        }
    }
    return false;
}

std::string row_filter_names_text(const std::string &separator) {
    std::string out;
    for (const RowFilterDecl &decl : kRowFilters) {
        if (!out.empty())
            out += separator;
        out += decl.value;
    }
    return out;
}

TimeGrid::TimeGrid(QWidget *parent) : QWidget(parent) {
    setObjectName(QString::fromUtf8(object_name()));
    setFocusPolicy(Qt::StrongFocus);
    setMinimumHeight(kRulerHeight + kRowHeight * 4);
    setSizePolicy(QSizePolicy::Expanding, QSizePolicy::Expanding);
}

void TimeGrid::set_rows(const std::vector<session::Row> &rows, const std::vector<int> &visible, long long revision) {
    if (revision == rows_revision_)
        return;
    rows_revision_ = revision;
    rows_ = rows;
    visible_ = visible;
    rebuild_cells();
    update();
}

void TimeGrid::set_range(int start_frame, int end_frame) {
    const int end = std::max(start_frame, end_frame);
    const bool moved = start_frame != start_frame_ || end != end_frame_;
    start_frame_ = start_frame;
    end_frame_ = end;
    if (moved)
        update();
}

void TimeGrid::set_view(int px_per_frame, int scroll_frame, int scroll_row, int cursor_frame) {
    const int zoom = std::max(1, px_per_frame);
    const int line_x = x_of_frame(cursor_frame);
    const bool moved =
        zoom != px_per_frame_ || scroll_frame != scroll_frame_ || scroll_row != scroll_row_ || line_x != line_x_;
    px_per_frame_ = zoom;
    scroll_frame_ = scroll_frame;
    scroll_row_ = scroll_row;
    cursor_frame_ = cursor_frame;
    line_x_ = line_x;
    if (moved)
        update();
}

void TimeGrid::set_selection(const std::vector<std::string> &selected, const std::string &main) {
    if (selected == selection_ && main == main_selection_)
        return;
    selection_ = selected;
    main_selection_ = main;
    update();
}

TimeGrid::RowMark TimeGrid::row_mark(const std::string &identity) const {
    if (identity.empty() || std::find(selection_.begin(), selection_.end(), identity) == selection_.end())
        return RowMark::None;
    return identity == main_selection_ ? RowMark::Main : RowMark::Member;
}

void TimeGrid::rebuild_cells() {
    cells_.clear();
    ++cell_rebuilds_;
    for (int slot = 0; slot < static_cast<int>(visible_.size()); ++slot) {
        const int index = visible_[static_cast<std::size_t>(slot)];
        if (index < 0 || index >= static_cast<int>(rows_.size()))
            continue;
        const session::Row &row = rows_[static_cast<std::size_t>(index)];
        for (const FrameIndex frame : row.key_frames) {
            Cell cell;
            cell.row = slot;
            cell.frame = static_cast<int>(frame);
            cells_.push_back(cell);
        }
    }
    cells_built_ += static_cast<long long>(cells_.size());
}

std::vector<TimeGrid::Cell> TimeGrid::visible_cells() const {
    std::vector<Cell> out;
    const int shown = std::min(rows_on_screen(), static_cast<int>(visible_.size()) - scroll_row_);
    for (const Cell &cell : cells_) {
        const int x = x_of_frame(cell.frame);
        if (x < kLabelWidth - 4 || x > width() + 4)
            continue;
        if (cell.row < scroll_row_ || cell.row >= scroll_row_ + shown)
            continue;
        out.push_back(cell);
    }
    return out;
}

int TimeGrid::rows_on_screen() const {
    const int room = height() - kRulerHeight;
    return room <= 0 ? 0 : room / kRowHeight;
}

int TimeGrid::columns_on_screen() const {
    const int room = width() - kLabelWidth;
    return room <= 0 ? 0 : room / std::max(1, px_per_frame_);
}

int TimeGrid::x_of_frame(int frame) const { return kLabelWidth + (frame - scroll_frame_) * px_per_frame_; }

int TimeGrid::frame_of_x(int x) const { return scroll_frame_ + floor_divide(x - kLabelWidth, px_per_frame_); }

int TimeGrid::row_at(int y) const {
    const int slot = floor_divide(y - kRulerHeight, kRowHeight);
    if (slot < 0 || slot >= static_cast<int>(visible_.size()))
        return -1;
    return slot;
}

std::string TimeGrid::identity_of_row(int row) const {
    if (row < 0 || row >= static_cast<int>(visible_.size()))
        return std::string();
    const int index = visible_[static_cast<std::size_t>(row)];
    if (index < 0 || index >= static_cast<int>(rows_.size()))
        return std::string();
    return rows_[static_cast<std::size_t>(index)].identity.text();
}

const TimeGrid::Cell *TimeGrid::cell_of(int row, int frame) const {
    if (row < 0 || row >= static_cast<int>(visible_.size()))
        return nullptr;
    for (const Cell &cell : cells_) {
        if (cell.frame == frame && cell.row == row)
            return &cell;
    }
    return nullptr;
}

bool TimeGrid::send_key(int key) {
    const long long before = delete_presses_;
    QKeyEvent event(QEvent::KeyPress, key, Qt::NoModifier);
    QCoreApplication::sendEvent(this, &event);
    return delete_presses_ != before;
}

void TimeGrid::paintEvent(QPaintEvent *event) {
    (void)event;
    QPainter painter(this);
    painter.fillRect(rect(), palette().base());
    const QRect area(kLabelWidth, kRulerHeight, std::max(0, width() - kLabelWidth),
                     std::max(0, height() - kRulerHeight));
    painter.fillRect(area, palette().alternateBase());

    const int first_column = scroll_frame_;
    const int last_column = scroll_frame_ + std::max(0, columns_on_screen());
    const int step = ruler_step(px_per_frame_);
    painter.setPen(palette().color(QPalette::WindowText));
    for (int frame = first_column - (first_column % step == 0 ? 0 : step); frame <= last_column + step; frame += step) {
        if (frame < start_frame_ || frame > end_frame_)
            continue;
        const int x = x_of_frame(frame);
        if (x < kLabelWidth)
            continue;
        painter.drawLine(x, 0, x, kRulerHeight);
        painter.drawText(QRect(x + 2, 0, std::max(24, px_per_frame_ * step), kRulerHeight),
                         Qt::AlignLeft | Qt::AlignVCenter, QString::number(frame));
    }

    const int shown = std::min(rows_on_screen(), static_cast<int>(visible_.size()) - scroll_row_);
    for (int slot = 0; slot < shown; ++slot) {
        const int row = scroll_row_ + slot;
        const int index = visible_[static_cast<std::size_t>(row)];
        if (index < 0 || index >= static_cast<int>(rows_.size()))
            continue;
        const int y = kRulerHeight + slot * kRowHeight;
        if (slot % 2 == 1)
            painter.fillRect(QRect(0, y, width(), kRowHeight), palette().alternateBase().color().lighter(103));
        const RowMark mark = row_mark(rows_[static_cast<std::size_t>(index)].identity.text());
        const SelectionStyle style = selection_style(mark);
        if (mark != RowMark::None)
            painter.fillRect(QRect(0, y, kLabelWidth, kRowHeight), style.fill);
        QFont name_font = font();
        name_font.setBold(style.bold);
        painter.setFont(name_font);
        painter.setPen(mark == RowMark::None ? palette().color(QPalette::WindowText) : style.text);
        const QString name = QFontMetrics(name_font).elidedText(
            QString::fromStdString(rows_[static_cast<std::size_t>(index)].name), Qt::ElideRight, kLabelWidth - 10);
        painter.drawText(QRect(4, y, kLabelWidth - 8, kRowHeight), Qt::AlignLeft | Qt::AlignVCenter, name);
        painter.setFont(font());
        painter.setPen(palette().color(QPalette::Mid));
        painter.drawLine(0, y + kRowHeight - 1, width(), y + kRowHeight - 1);
    }
    painter.setPen(palette().color(QPalette::Mid));
    painter.drawLine(kLabelWidth - 1, 0, kLabelWidth - 1, height());

    painter.setPen(Qt::NoPen);
    painter.setBrush(palette().color(QPalette::Link));
    for (const Cell &cell : cells_) {
        const int x = x_of_frame(cell.frame);
        if (x < kLabelWidth - 4 || x > width() + 4)
            continue;
        if (cell.row < scroll_row_ || cell.row >= scroll_row_ + shown)
            continue;
        const int y = kRulerHeight + (cell.row - scroll_row_) * kRowHeight + kRowHeight / 2;
        const int half = std::max(2, std::min(4, px_per_frame_ / 2));
        const QPoint diamond[4] = {QPoint(x, y - half), QPoint(x + half, y), QPoint(x, y + half), QPoint(x - half, y)};
        painter.drawPolygon(diamond, 4);
    }

    if (line_x_ >= kLabelWidth && line_x_ <= width()) {
        painter.setBrush(Qt::NoBrush);
        painter.setPen(QPen(palette().color(QPalette::Highlight), 2));
        painter.drawLine(line_x_, 0, line_x_, height());
    }
}

void TimeGrid::mousePressEvent(QMouseEvent *event) {
    if (event == nullptr || event->button() != Qt::LeftButton) {
        QWidget::mousePressEvent(event);
        return;
    }
    setFocus(Qt::MouseFocusReason);
    const int row = row_at(static_cast<int>(event->position().y()));
    const int frame = frame_of_x(static_cast<int>(event->position().x()));
    if (row >= 0) {
        if (const Cell *cell = cell_of(row, frame)) {
            const std::string identity = identity_of_row(row);
            const int key_frame = cell->frame;
            event->accept();
            if (cell_clicked_)
                cell_clicked_(identity, key_frame);
            return;
        }
    }
    if (static_cast<int>(event->position().x()) >= kLabelWidth && frame_clicked_) {
        event->accept();
        scrubbing_ = true;
        dragged_frame_ = frame;
        frame_clicked_(frame);
        return;
    }
    QWidget::mousePressEvent(event);
}

//   拖游标：一格一步，每一步都是一次移动帧的调用（画面与账本由那次调用自己走）。
void TimeGrid::mouseMoveEvent(QMouseEvent *event) {
    if (!scrubbing_ || event == nullptr || (event->buttons() & Qt::LeftButton) == 0) {
        QWidget::mouseMoveEvent(event);
        return;
    }
    event->accept();
    report_a_dragged_frame(frame_of_x(static_cast<int>(event->position().x())));
}

//   松手停在松手那一帧（最后一格若与上一步不同，它自己是一次调用）。
void TimeGrid::mouseReleaseEvent(QMouseEvent *event) {
    if (!scrubbing_) {
        QWidget::mouseReleaseEvent(event);
        return;
    }
    scrubbing_ = false;
    if (event == nullptr || event->button() != Qt::LeftButton)
        return;
    event->accept();
    report_a_dragged_frame(frame_of_x(static_cast<int>(event->position().x())));
}

//   同一帧里挪来挪去不算一步：一步说的是帧真的换了。
void TimeGrid::report_a_dragged_frame(int frame) {
    if (frame == dragged_frame_)
        return;
    dragged_frame_ = frame;
    if (frame_clicked_)
        frame_clicked_(frame);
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
        ++delete_presses_;
        event->accept();
        if (delete_pressed_)
            delete_pressed_();
        return;
    }
    QWidget::keyPressEvent(event);
}

TimeView::TimeView(QWidget *parent) : QWidget(parent) {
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
    QButtonGroup *filter_group = new QButtonGroup(this);
    for (const RowFilterDecl &decl : kRowFilters) {
        QToolButton *button = new QToolButton(this);
        button->setObjectName(QString::fromUtf8(decl.object_name));
        button->setCheckable(true);
        filter_buttons_[static_cast<int>(decl.filter)] = button;
        filter_group->addButton(button, static_cast<int>(decl.filter));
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

    timer_ = new QTimer(this);
    // Windows 可合并定时器：整毫秒的请求会被抬到系统时钟栅格。
    timer_->setTimerType(Qt::PreciseTimer);
    timer_->setInterval(session::beat_interval_ms(session::kBeatPeriodNs, 0));
    QObject::connect(timer_, &QTimer::timeout, this, [this] {
        tick();
        advance_beat_schedule();
    });
    QObject::connect(play_button_, &QToolButton::clicked, this, [this] {
        if (play_pause_)
            play_pause_();
    });
    QObject::connect(frame_edit_, &QLineEdit::returnPressed, this, [this] { submit_frame_text(frame_edit_->text()); });
    QObject::connect(filter_group, &QButtonGroup::idClicked, this, [this](int id) { set_display(-1, -1, -1, id); });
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
        if ((QGuiApplication::keyboardModifiers() & Qt::ControlModifier) != 0) {
            set_display(clamp_int(px_per_frame_ + notches, kMinPxPerFrame, kMaxPxPerFrame), -1, -1, -1);
        } else if ((QGuiApplication::keyboardModifiers() & Qt::ShiftModifier) != 0) {
            set_display(-1, scroll_frame_ - notches * 5, -1, -1);
        } else {
            set_display(-1, -1, scroll_row_ - notches, -1);
        }
    });
    //   控件那一侧的滚动条与算子那一侧的 set_display 是同一条路：拉一下就是改那一格，别的不动。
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

void TimeView::retranslate() {
    if (play_button_ != nullptr) {
        play_button_->setText(playing() ? i18n::tr("time_view.pause") : i18n::tr("time_view.play"));
        play_button_->setToolTip(i18n::tr("time_view.play_tooltip"));
    }
    if (frame_edit_ != nullptr)
        frame_edit_->setToolTip(i18n::tr("time_view.frame_tooltip"));
    for (const RowFilterDecl &decl : kRowFilters) {
        QToolButton *button = filter_buttons_[static_cast<int>(decl.filter)];
        if (button == nullptr)
            continue;
        button->setText(i18n::tr(decl.catalog_key));
        button->setToolTip(i18n::tr("time_view.filter_all_tooltip"));
    }
    refresh_labels();
}

void TimeView::attach_session(session::AppSession *owner, session::TimelineSession *session, int start_frame,
                              int end_frame, int initial_frame, bool seek, long long generation, int model) {
    const bool another_session = session_ != session || attached_generation_ != generation;
    owner_ = owner;
    session_ = session;
    attached_generation_ = generation;
    load_end_frame_ = end_frame;
    set_range(start_frame, session != nullptr ? static_cast<int>(session->timeline_end()) : end_frame);
    if (another_session) {
        //   换一份会话就回默认：缩放、滚动与行过滤是这一扇窗口自己的状态，不跨会话。
        px_per_frame_ = kDefaultPxPerFrame;
        scroll_frame_ = start_;
        scroll_row_ = 0;
        filter_ = RowFilter::Selected;
        frame_text_error_.clear();
        last_followed_frame_ = -1;
        sync_filter_buttons();
    }
    frame_ = clamp_int(initial_frame, start_, end_);
    rebuild_rows(owner, model, true);
    if (seek)
        apply_frame(frame_, true);
    else
        show_frame(frame_);
    sync_view();
    sync_timer();
    refresh_labels();
}

void TimeView::refresh(session::AppSession &session) {
    session::TimelineSession *live = session.timeline_session();
    //   挂上来不等于推世界：refresh 只让控件跟上会话，把世界推到这一帧是装配的事（attach_the_time_view(false)）。
    //   会话那一侧没有会话时不在这里摘掉面板：挂 / 摘各有它自己的那一处（跟上 / attach_the_time_view）。
    const session::AppState state = session.state();
    const int the_model = static_cast<int>(state.current_model.index);
    //   会话换了一份（装载 / 打开工程 / 新建工程）才重挂：同一份会话上这一步只是"跟上"。
    //   手里这一格代数是外面挂进来的那一份（探针自己的会话）时不抢：它不是这扇窗口的会话。
    const long long generation = session.session_generation();
    if (live != nullptr && holds_generation(generation) && !attached_to(live, generation))
        return;
    if (live != nullptr && !attached_to(live, generation))
        attach_session(&session, live, state.start_frame, state.end_frame,
                       state.frame >= 0 ? state.frame : state.start_frame, false, generation, the_model);
    //   结构视图选中的是一组骨，主选中是其中当家那一根；一根都没选中时"选中的那几行"只剩模型行
    //   （行过滤那两档读它），但画成选中的一行都没有——那一格说的是"这一行属于那份集合"。
    selection_.clear();
    main_selection_.clear();
    if (state.has_model) {
        for (const int bone : state.selected_bone_indices)
            selection_.push_back(row_identity_text(session::RowKind::Bone, bone, std::string(), the_model));
        for (const int morph : state.selected_morph_indices)
            selection_.push_back(row_identity_text(session::RowKind::Morph, morph, std::string(), the_model));
        if (state.selected_bone >= 0)
            main_selection_ = row_identity_text(session::RowKind::Bone, state.selected_bone, std::string(), the_model);
        else if (!state.selected_morph_indices.empty())
            main_selection_ = row_identity_text(session::RowKind::Morph, state.selected_morph_indices.back(),
                                                std::string(), the_model);
        else
            main_selection_ = row_identity_text(session::RowKind::Model, 0, std::string(), the_model);
    }
    const std::vector<std::string> previous_rows = selected_rows_;
    selected_rows_ = selection_;
    if (selected_rows_.empty() && state.has_model)
        selected_rows_.push_back(row_identity_text(session::RowKind::Model, 0, std::string(), the_model));
    if (live != nullptr)
        rebuild_rows(&session, the_model, selected_rows_ != previous_rows);
    sync_view();
    //  播放这一格在会话里：跟上它，钟与按钮的字都读那一格，控件不留第二份。
    sync_timer();
    refresh_labels();
}

void TimeView::show_frame(int frame) {
    frame_ = clamp_int(frame, start_, end_);
    follow_the_cursor();
    if (frame_edit_ != nullptr && !frame_edit_->hasFocus()) {
        const QSignalBlocker blocker(*frame_edit_);
        frame_edit_->setText(QString::number(frame_));
    }
    sync_view();
    refresh_labels();
}

void TimeView::sync_range_from_session() {
    if (session_ == nullptr)
        return;
    const Scene &scene = session_->scene();
    const int start = static_cast<int>(scene.timeline.start);
    const int end = static_cast<int>(scene.timeline.end);
    if (start == start_ && end == end_)
        return;
    start_ = start;
    end_ = std::max(start_, end);
    frame_ = clamp_int(frame_, start_, end_);
}

void TimeView::detach_session() {
    owner_ = nullptr;
    session_ = nullptr;
    attached_generation_ = -1;
    frame_ = 0;
    start_ = 0;
    end_ = 0;
    load_end_frame_ = 0;
    playing_ = false;
    px_per_frame_ = kDefaultPxPerFrame;
    scroll_frame_ = 0;
    scroll_row_ = 0;
    filter_ = RowFilter::Selected;
    last_followed_frame_ = -1;
    selected_rows_.clear();
    selection_.clear();
    main_selection_.clear();
    rows_.clear();
    visible_.clear();
    ++rows_revision_;
    frame_text_error_.clear();
    if (timer_ != nullptr && timer_->isActive())
        timer_->stop();
    sync_filter_buttons();
    sync_timer();
    report_ = Report{};
    sync_view();
    refresh_labels();
}

void TimeView::set_range(int start_frame, int end_frame) {
    start_ = start_frame;
    end_ = std::max(start_frame, end_frame);
    frame_ = clamp_int(frame_, start_, end_);
    scroll_frame_ = clamp_scroll_frame(scroll_frame_);
    sync_view();
    refresh_labels();
}

int TimeView::clamp_scroll_frame(int frame) const { return clamp_int(frame, start_, std::max(start_, end_)); }

int TimeView::last_scroll_row() const {
    const int total = static_cast<int>(visible_.size());
    const int page = grid_ != nullptr ? grid_->rows_on_screen() : 0;
    if (page <= 0)
        return std::max(0, total - 1);
    return std::max(0, total - page);
}

int TimeView::clamp_scroll_row(int row) const { return clamp_int(row, 0, last_scroll_row()); }

void TimeView::apply_frame(int frame, bool sync_text) {
    frame_ = clamp_int(frame, start_, end_);
    follow_the_cursor();
    if (sync_text && frame_edit_ != nullptr && !frame_edit_->hasFocus()) {
        const QSignalBlocker blocker(*frame_edit_);
        frame_edit_->setText(QString::number(frame_));
    }
    if (session_ != nullptr) {
        const session::TimelineFrameSample &sample = session_->go_to(static_cast<FrameIndex>(frame_));
        report_.cache = sample.cache;
        report_.identity = sample.identity.text();
        report_.edit_identity = sample.edit_identity;
        report_.error = session_->last_error();
    }
    sync_view();
    refresh_labels();
}

void TimeView::land_a_frame(int frame) {
    //   这一步就是一个算子调用：改会话的只有移动帧那条算子，窗口在那一次调用的收尾里跟上。
    if (frame_move_)
        frame_move_(clamp_int(frame, start_, end_));
}

void TimeView::set_frame(int frame) { apply_frame(frame, true); }

bool TimeView::playing() const { return owner_ != nullptr ? owner_->playing() : playing_; }

void TimeView::set_playing(bool playing) {
    playing_ = playing;
    sync_timer();
    refresh_labels();
}

void TimeView::sync_timer() {
    if (timer_ == nullptr)
        return;
    const bool wanted = playing() || resident_beat_ != nullptr;
    if (wanted && !timer_->isActive()) {
        arm_beat_clock();
        timer_->start();
    }
    if (!wanted && timer_->isActive())
        timer_->stop();
}

void TimeView::arm_beat_clock() {
    if (timer_ == nullptr)
        return;
    beat_anchor_ns_ = steady_ns();
    beat_count_ = 0;
    schedule_lag_ms_ = 0;
    timer_->setInterval(session::beat_interval_ms(session::beat_due_ns(beat_anchor_ns_, 1), beat_anchor_ns_));
}

void TimeView::advance_beat_schedule() {
    if (timer_ == nullptr)
        return;
    const std::int64_t now_ns = steady_ns();
    const int walked = beat_count_ + 1;
    const std::int64_t due_ns = session::beat_due_ns(beat_anchor_ns_, walked);
    if (now_ns - due_ns >= session::kBeatPeriodNs) {
        beat_anchor_ns_ = now_ns - walked * session::kBeatPeriodNs;
        schedule_lag_ms_ = 0;
    } else {
        schedule_lag_ms_ = session::beat_schedule_lag_ms(now_ns, due_ns);
    }
    beat_count_ = walked;
    timer_->setInterval(session::beat_interval_ms(session::beat_due_ns(beat_anchor_ns_, beat_count_ + 1), now_ns));
}

void TimeView::set_resident_beat(std::function<void()> beat) {
    resident_beat_ = std::move(beat);
    sync_timer();
}

void TimeView::tick() {
    if (!playing()) {
        if (resident_beat_)
            resident_beat_();
        return;
    }
    //  播放这一格住在会话里：走哪一拍、以及在末帧停下，都在那一处问，控件不自己算第二次。
    if (owner_ != nullptr) {
        const session::TimelineFrameSample *sample = owner_->the_playback_walks_a_beat();
        if (sample == nullptr) {
            sync_timer();
            report_.error = session_ != nullptr ? session_->last_error() : std::string();
            refresh_labels();
            return;
        }
        land_the_beat(*sample);
        return;
    }
    //  手里没有 AppSession（探针挂的是它自己那一份会话）：控件自己走一拍，末帧照旧停住。
    const int live_end = session_ != nullptr ? static_cast<int>(session_->timeline_end()) : end_;
    if (frame_ >= live_end) {
        set_playing(false);
        return;
    }
    if (session_ == nullptr) {
        apply_frame(frame_ + 1, true);
        return;
    }
    const session::TimelineFrameSample &sample = session_->advance();
    if (!session_->last_error().empty()) {
        report_.error = session_->last_error();
        set_playing(false);
        return;
    }
    land_the_beat(sample);
}

void TimeView::land_the_beat(const session::TimelineFrameSample &sample) {
    frame_ = clamp_int(session_->display_frame(), start_, end_);
    follow_the_cursor();
    report_.cache = sample.cache;
    report_.identity = sample.identity.text();
    report_.edit_identity = sample.edit_identity;
    report_.error = session_->last_error();
    sync_view();
    refresh_labels();
    if (beat_handed_over_)
        beat_handed_over_();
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
        const int wanted = clamp_int(px_per_frame, kMinPxPerFrame, kMaxPxPerFrame);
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
    //   行过滤先落：它换掉的是可见行的集合，"最后一页停在底部"要按换完之后的那个集合算。
    if (filter >= 0) {
        const RowFilter wanted = static_cast<RowFilter>(clamp_int(filter, 0, 2));
        if (wanted != filter_) {
            ++changed;
            filter_ = wanted;
            sync_filter_buttons();
            choose_visible_rows();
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

void TimeView::set_cell_clicked(std::function<void(const std::string &, int)> callback) {
    cell_clicked_ = std::move(callback);
}

void TimeView::set_delete_pressed(std::function<void()> callback) { delete_pressed_ = std::move(callback); }

bool TimeView::send_key(int key) { return grid_ != nullptr && grid_->send_key(key); }

long long TimeView::delete_presses() const { return grid_ == nullptr ? 0 : grid_->delete_presses(); }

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
    if (grid_->cell_of(row, frame) == nullptr)
        return CellClick::Unknown;
    session::RowIdentity parsed;
    if (!session::parse_row_identity(identity, &parsed))
        return CellClick::Unknown;
    if (parsed.kind == session::RowKind::Model || parsed.kind == session::RowKind::Group) {
        //   合计行上的菱形说的是"这一帧下面有键"：它跳帧，但不选某一支键（那里没有一支键）。
        land_a_frame(frame);
        return CellClick::Aggregate;
    }
    if (cell_clicked_)
        cell_clicked_(identity, frame);
    return CellClick::Selected;
}

TimeView::FrameSubmission TimeView::submit_frame_text(const QString &text) {
    FrameSubmission out;
    int value = 0;
    std::string problem;
    if (!whole_frame(text, &value)) {
        problem = "the frame box holds '" + plain(text) +
                  "': that is not a whole frame number (digits only, no sign, no leading zero, at most nine digits)";
    } else if (value < start_ || value > end_) {
        problem = "the frame box holds '" + plain(text) + "': frame " + std::to_string(value) + " is outside [" +
                  std::to_string(start_) + ".." + std::to_string(end_) + "]";
    }
    if (!problem.empty()) {
        frame_text_error_ =
            problem + "; the cursor stays at frame " + std::to_string(frame_) + " and the session was not touched";
        refresh_labels();
        out.problem = frame_text_error_;
        out.frame = frame_;
        return out;
    }
    frame_text_error_.clear();
    land_a_frame(value);
    out.ok = true;
    out.frame = value;
    return out;
}

QString TimeView::frame_text() const { return frame_edit_ == nullptr ? QString() : frame_edit_->text(); }

void TimeView::rebuild_rows(session::AppSession *owner, int model, bool selection_moved) {
    //   会话手里那一格是这一份行模型的来源：命中就一个字节都不动，真拼过才把行抄一遍。
    //   探针把面板挂在自己的会话上（那一份没有 AppSession）时按它自己的编辑版本认，与结构视图无关。
    const long long version =
        owner != nullptr ? owner->the_row_model_version() : (session_ != nullptr ? session_->edit_version() : 0);
    const bool owned = owner != nullptr;
    const bool source_moved = session_ != rows_session_ || model != rows_model_ || owned != rows_owned_ ||
                              (owned ? version != rows_version_ : version != rows_edit_version_);
    if (source_moved) {
        rows_ = owned ? owner->the_row_model().rows
                      : (session_ == nullptr ? std::vector<session::Row>()
                                             : session::build_row_model(session_->scene()).rows);
        rows_session_ = session_;
        rows_model_ = model;
        rows_owned_ = owned;
        if (owned)
            rows_version_ = version;
        else
            rows_edit_version_ = version;
        ++rows_revision_;
    }
    if (source_moved || selection_moved)
        choose_visible_rows();
}

void TimeView::choose_visible_rows() {
    std::vector<int> next;
    switch (filter_) {
    case RowFilter::Selected:
        //   选中的那几行连同从模型行到它们的那条祖先链；一根骨都没选中时只剩模型行。
        next = row_indices_with_ancestors(rows_, selected_rows_);
        break;
    case RowFilter::WithKeys:
        for (std::size_t index = 0; index < rows_.size(); ++index) {
            const session::Row &row = rows_[index];
            const bool selected =
                std::find(selected_rows_.begin(), selected_rows_.end(), row.identity.text()) != selected_rows_.end();
            if (selected || !row.key_frames.empty())
                next.push_back(static_cast<int>(index));
        }
        break;
    case RowFilter::All:
        for (std::size_t index = 0; index < rows_.size(); ++index)
            next.push_back(static_cast<int>(index));
        break;
    }
    if (next == visible_)
        return;
    visible_ = std::move(next);
    ++rows_revision_;
    scroll_row_ = clamp_scroll_row(scroll_row_);
}

//   三个按钮就是那一格的读者：档次换了它们跟着换，点哪一个都走 set_display 那一条路。
void TimeView::sync_filter_buttons() {
    for (const RowFilterDecl &decl : kRowFilters) {
        QToolButton *button = filter_buttons_[static_cast<int>(decl.filter)];
        if (button != nullptr)
            button->setChecked(decl.filter == filter_);
    }
}

void TimeView::sync_view() {
    if (grid_ == nullptr)
        return;
    scroll_frame_ = clamp_scroll_frame(scroll_frame_);
    grid_->set_rows(rows_, visible_, rows_revision_);
    grid_->set_selection(selection_, main_selection_);
    grid_->set_range(start_, end_);
    grid_->set_view(px_per_frame_, scroll_frame_, scroll_row_, frame_);
    report_.rows = grid_->visible_rows();
    report_.zoom = px_per_frame_;
    report_.scroll_frame = scroll_frame_;
    report_.scroll_row = scroll_row_;
    report_.filter_all = filter_ == RowFilter::All;
    report_.line_x = grid_->line_x();
    sync_scrollbars();
}

//   两条滚动条就是那三格的读者：横向那条的起止即会话的时间轴，纵向那条的下界是最后一页。
void TimeView::sync_scrollbars() {
    if (grid_ == nullptr || hscroll_ == nullptr || vscroll_ == nullptr)
        return;
    syncing_scrollbars_ = true;
    hscroll_->setRange(start_, std::max(start_, end_));
    hscroll_->setPageStep(std::max(1, grid_->columns_on_screen()));
    hscroll_->setSingleStep(1);
    hscroll_->setValue(scroll_frame_);
    vscroll_->setRange(0, last_scroll_row());
    vscroll_->setPageStep(std::max(1, grid_->rows_on_screen()));
    vscroll_->setSingleStep(1);
    vscroll_->setValue(scroll_row_);
    syncing_scrollbars_ = false;
}

//   游标跑出可视范围才翻一页，把它停在靠左约四分之一处；在范围内就一个字节都不动。
void TimeView::follow_the_cursor() {
    if (grid_ == nullptr || frame_ == last_followed_frame_)
        return;
    last_followed_frame_ = frame_;
    const int columns = grid_->columns_on_screen();
    if (columns <= 0)
        return;
    if (frame_ >= scroll_frame_ && frame_ < scroll_frame_ + columns)
        return;
    scroll_frame_ = clamp_scroll_frame(frame_ - std::max(1, columns / 4));
}

void TimeView::resizeEvent(QResizeEvent *event) {
    QWidget::resizeEvent(event);
    sync_view();
}

void TimeView::refresh_labels() {
    sync_range_from_session();
    report_.frame = frame_;
    report_.start_frame = start_;
    report_.end_frame = end_;
    report_.load_end_frame = load_end_frame_;
    report_.playing = playing();
    report_.interval_ms = session::nominal_beat_period_ms_text();
    report_.has_session = session_ != nullptr;
    report_.frame_text_error = frame_text_error_;
    report_.rows = grid_ == nullptr ? 0 : grid_->visible_rows();
    report_.line_x = grid_ == nullptr ? 0 : grid_->line_x();
    const session::FrameTime time = session::frame_time(static_cast<FrameIndex>(frame_));
    report_.time_text = std::to_string(time.numerator) + "/" + std::to_string(time.denominator);
    report_.seconds_text = session::frame_time_seconds_text(static_cast<FrameIndex>(frame_), session::kTimeBaseInteger);
    const std::string seconds_display = session::display_text(
        session::frame_time_seconds_value(static_cast<FrameIndex>(frame_), session::kTimeBaseInteger));
    report_.edit_records = session_ == nullptr ? 0 : session_->edit_records_written();
    if (session_ == nullptr)
        report_.cache = "none";

    if (play_button_ != nullptr)
        play_button_->setText(playing() ? i18n::tr("time_view.pause") : i18n::tr("time_view.play"));
    if (session_ == nullptr) {
        if (range_label_ != nullptr)
            range_label_->setText(i18n::tr("time_view.no_session_short"));
        if (time_label_ != nullptr)
            time_label_->setText(i18n::tr("time_view.no_session_short"));
        if (frame_edit_ != nullptr && !frame_edit_->hasFocus()) {
            const QSignalBlocker blocker(*frame_edit_);
            frame_edit_->clear();
        }
        if (data_label_ != nullptr)
            data_label_->setText(i18n::tr("time_view.no_session"));
        return;
    }
    if (range_label_ != nullptr)
        range_label_->setText(i18n::tr("time_view.range").arg(frame_).arg(start_).arg(end_));
    if (time_label_ != nullptr)
        time_label_->setText(i18n::tr("time_view.time").arg(seconds_display.c_str()).arg(kTimelineFPS));
    if (data_label_ != nullptr) {
        if (!frame_text_error_.empty()) {
            data_label_->setText(QString::fromStdString(frame_text_error_));
        } else {
            data_label_->setText(i18n::tr("time_view.data")
                                     .arg(frame_)
                                     .arg(report_.cache.c_str())
                                     .arg(QString::fromStdString(report_.identity)));
        }
    }
}

QString TimeView::report_line() const {
    return QString::fromUtf8("[OK] gui time view: rows=%1 zoom=%2 scroll=%3 scroll_row=%4 filter_all=%5 line_x=%6 "
                             "frame=%7 start=%8 end=%9 playing=%10 interval_ms=%11 beat_count=%12 "
                             "schedule_lag_ms=%13 time=%14 seconds=%15 cache=%16 has_session=%17 edit_records=%18 "
                             "error=%19 load_end=%20 identity=%21 frame_error=%22")
        .arg(report_.rows)
        .arg(report_.zoom)
        .arg(report_.scroll_frame)
        .arg(report_.scroll_row)
        .arg(report_.filter_all ? 1 : 0)
        .arg(report_.line_x)
        .arg(report_.frame)
        .arg(report_.start_frame)
        .arg(report_.end_frame)
        .arg(report_.playing ? 1 : 0)
        .arg(QString::fromStdString(report_.interval_ms))
        .arg(beat_count_)
        .arg(schedule_lag_ms_)
        .arg(QString::fromStdString(report_.time_text))
        .arg(QString::fromStdString(report_.seconds_text))
        .arg(QString::fromStdString(report_.cache))
        .arg(report_.has_session ? 1 : 0)
        .arg(static_cast<qlonglong>(report_.edit_records))
        .arg(QString::fromStdString(report_.error))
        .arg(report_.load_end_frame)
        .arg(QString::fromStdString(report_.identity))
        .arg(QString::fromStdString(report_.frame_text_error));
}

TimeView::LiveReading TimeView::live_reading(session::AppSession &session) const {
    LiveReading out;
    const session::AppState state = session.state();
    out.has_session = state.has_session;
    out.has_model = state.has_model;
    out.frame = frame_;
    out.start_frame = start_;
    out.end_frame = end_;
    out.playing = playing();
    out.frame_text = plain(frame_text());
    out.frame_text_error = frame_text_error_;
    if (grid_ != nullptr) {
        out.line_x = grid_->line_x();
        out.px_per_frame = grid_->px_per_frame();
        out.scroll_frame = grid_->scroll_frame();
        out.scroll_row = grid_->scroll_row();
        out.rows_on_screen = grid_->rows_on_screen();
        out.columns_on_screen = grid_->columns_on_screen();
        for (const TimeGrid::Cell &cell : grid_->visible_cells()) {
            LiveReading::Cell one;
            one.identity = grid_->identity_of_row(cell.row);
            one.frame = cell.frame;
            one.x = grid_->x_of_frame(cell.frame);
            out.cells.push_back(std::move(one));
        }
        out.cells_total = grid_->cells().size();
        out.cell_rebuilds = grid_->cell_rebuilds();
        out.cells_built = grid_->cells_built();
        //   抓一张整窗图之后要裁的那一块：格子控件在这个窗口里的左上角与它自己的宽高。
        const QPoint at = grid_->mapTo(grid_->window(), QPoint(0, 0));
        out.grid.x = at.x();
        out.grid.y = at.y();
        out.grid.width = grid_->width();
        out.grid.height = grid_->height();
        for (int slot = 0; slot < grid_->visible_rows(); ++slot)
            out.identities.push_back(grid_->identity_of_row(slot));
        //   画成选中的行：数与身份都从格子自己那一处标记来，按它这一档持有的行算。
        for (int slot = 0; slot < grid_->visible_rows(); ++slot) {
            const std::string identity = grid_->identity_of_row(slot);
            const TimeGrid::RowMark mark = grid_->row_mark(identity);
            if (mark == TimeGrid::RowMark::None)
                continue;
            ++out.selected_rows;
            out.selected_row_identities.push_back(identity);
            if (mark == TimeGrid::RowMark::Main) {
                ++out.main_mark_rows;
                if (out.main_mark_identity.empty())
                    out.main_mark_identity = identity;
            }
        }
    }
    if (hscroll_ != nullptr) {
        out.hscroll.minimum = hscroll_->minimum();
        out.hscroll.maximum = hscroll_->maximum();
        out.hscroll.page_step = hscroll_->pageStep();
        out.hscroll.value = hscroll_->value();
    }
    if (vscroll_ != nullptr) {
        out.vscroll.minimum = vscroll_->minimum();
        out.vscroll.maximum = vscroll_->maximum();
        out.vscroll.page_step = vscroll_->pageStep();
        out.vscroll.value = vscroll_->value();
    }
    out.filter = filter_;
    const session::AppSelectedKey key = session.selected_key();
    out.selected_key_present = key.present;
    out.selected_key_row = key.row;
    out.selected_key_frame = key.frame;
    //   这一块面板自己的孩子（名字 + 类名）：播放按钮与帧 / 时间读数住在这里，而滑块那一族一个都不在。
    for (const QObject *child : findChildren<QObject *>()) {
        if (child == nullptr || child->objectName().isEmpty())
            continue;
        out.children.push_back(TimeGrid::ChildName{
            plain(child->objectName()),
            child->metaObject() == nullptr ? std::string() : std::string(child->metaObject()->className())});
    }
    const int the_model = static_cast<int>(state.current_model.index);
    if (state.has_model) {
        for (const int bone : state.selected_bone_indices)
            out.selected_identities.push_back(
                row_identity_text(session::RowKind::Bone, bone, std::string(), the_model));
    }
    out.selected_row =
        state.has_model
            ? (state.selected_bone >= 0
                   ? row_identity_text(session::RowKind::Bone, state.selected_bone, std::string(), the_model)
                   : row_identity_text(session::RowKind::Model, 0, std::string(), the_model))
            : std::string();
    const session::RowModel &model = session.the_row_model();
    out.row_model_builds = session::phase_totals().phase[static_cast<int>(session::Phase::RowModel)].calls;
    for (const session::Row &row : model.rows)
        out.row_model_identities.push_back(row.identity.text());
    //   行身份不变：显示出来的每一行都是行模型里的那一行，顺序也还是行模型里的顺序（过滤只拿掉行，不换行）。
    std::size_t cursor = 0;
    out.identities_are_the_row_model = true;
    for (const std::string &identity : out.identities) {
        while (cursor < out.row_model_identities.size() && out.row_model_identities[cursor] != identity)
            ++cursor;
        if (cursor >= out.row_model_identities.size()) {
            out.identities_are_the_row_model = false;
            break;
        }
        ++cursor;
    }
    return out;
}

namespace {

std::string quote_list(const std::vector<std::string> &values) {
    std::string out = "[";
    for (std::size_t index = 0; index < values.size(); ++index) {
        if (index != 0)
            out += ",";
        out += json::quote(values[index]);
    }
    out += "]";
    return out;
}

}

std::string time_view_reading_json(const std::string &surface, const TimeView::LiveReading &reading) {
    std::string cells = "[";
    for (std::size_t index = 0; index < reading.cells.size(); ++index) {
        if (index != 0)
            cells += ",";
        cells += "{" + json::quote("identity") + ":" + json::quote(reading.cells[index].identity) + "," +
                 json::quote("frame") + ":" + json::integer(reading.cells[index].frame) + "," + json::quote("x") + ":" +
                 json::integer(reading.cells[index].x) + "}";
    }
    cells += "]";
    const std::string grid = std::string("{") + json::quote("x") + ":" + json::integer(reading.grid.x) + "," +
                             json::quote("y") + ":" + json::integer(reading.grid.y) + "," + json::quote("width") + ":" +
                             json::integer(reading.grid.width) + "," + json::quote("height") + ":" +
                             json::integer(reading.grid.height) + "}";
    std::string children = "[";
    for (std::size_t index = 0; index < reading.children.size(); ++index) {
        if (index != 0)
            children += ",";
        children += "{" + json::quote("name") + ":" + json::quote(reading.children[index].name) + "," +
                    json::quote("kind") + ":" + json::quote(reading.children[index].kind) + "}";
    }
    children += "]";
    const auto bar = [](const TimeView::Scrollbar &scrollbar) {
        return std::string("{") + json::quote("minimum") + ":" + json::integer(scrollbar.minimum) + "," +
               json::quote("maximum") + ":" + json::integer(scrollbar.maximum) + "," + json::quote("page_step") + ":" +
               json::integer(scrollbar.page_step) + "," + json::quote("value") + ":" + json::integer(scrollbar.value) +
               "}";
    };
    return std::string("{") + json::quote("surface") + ":" + json::quote(surface) + "," + json::quote("has_window") +
           ":true," + json::quote("has_session") + ":" + (reading.has_session ? "true" : "false") + "," +
           json::quote("has_model") + ":" + (reading.has_model ? "true" : "false") + "," + json::quote("frame") + ":" +
           json::integer(reading.frame) + "," + json::quote("start_frame") + ":" + json::integer(reading.start_frame) +
           "," + json::quote("end_frame") + ":" + json::integer(reading.end_frame) + "," + json::quote("line_x") + ":" +
           json::integer(reading.line_x) + "," + json::quote("px_per_frame") + ":" +
           json::integer(reading.px_per_frame) + "," + json::quote("scroll_frame") + ":" +
           json::integer(reading.scroll_frame) + "," + json::quote("scroll_row") + ":" +
           json::integer(reading.scroll_row) + "," + json::quote("filter") + ":" +
           json::quote(row_filter_name(reading.filter)) + "," + json::quote("rows_on_screen") + ":" +
           json::integer(reading.rows_on_screen) + "," + json::quote("columns_on_screen") + ":" +
           json::integer(reading.columns_on_screen) + "," + json::quote("rows") + ":" +
           json::integer(static_cast<long long>(reading.identities.size())) + "," + json::quote("identities") + ":" +
           quote_list(reading.identities) + "," + json::quote("row_model_rows") + ":" +
           json::integer(static_cast<long long>(reading.row_model_identities.size())) + "," +
           json::quote("row_model_builds") + ":" + json::integer(reading.row_model_builds) + "," +
           json::quote("identities_are_the_row_model") + ":" +
           (reading.identities_are_the_row_model ? "true" : "false") + "," + json::quote("cells_total") + ":" +
           json::integer(static_cast<long long>(reading.cells_total)) + "," + json::quote("cell_rebuilds") + ":" +
           json::integer(reading.cell_rebuilds) + "," + json::quote("cells_built") + ":" +
           json::integer(reading.cells_built) + "," + json::quote("grid") + ":" + grid + "," + json::quote("cells") +
           ":" + cells + "," + json::quote("selected_rows") + ":" +
           json::integer(static_cast<long long>(reading.selected_rows)) + "," + json::quote("selected_row_identities") +
           ":" + quote_list(reading.selected_row_identities) + "," + json::quote("main_mark_rows") + ":" +
           json::integer(static_cast<long long>(reading.main_mark_rows)) + "," + json::quote("main_mark_identity") +
           ":" + json::quote(reading.main_mark_identity) + "," + json::quote("selected_identities") + ":" +
           quote_list(reading.selected_identities) + "," + json::quote("selected_row") + ":" +
           json::quote(reading.selected_row) + "," + json::quote("selected_key_present") + ":" +
           (reading.selected_key_present ? "true" : "false") + "," + json::quote("selected_key_row") + ":" +
           json::quote(reading.selected_key_row) + "," + json::quote("selected_key_frame") + ":" +
           json::integer(reading.selected_key_frame) + "," + json::quote("playing") + ":" +
           (reading.playing ? "true" : "false") + "," + json::quote("frame_text") + ":" +
           json::quote(reading.frame_text) + "," + json::quote("frame_text_error") + ":" +
           json::quote(reading.frame_text_error) + "," + json::quote("children") + ":" + children + "," +
           json::quote("hscroll") + ":" + bar(reading.hscroll) + "," + json::quote("vscroll") + ":" +
           bar(reading.vscroll) + "}";
}

}
}
