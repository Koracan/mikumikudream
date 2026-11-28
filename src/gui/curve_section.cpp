#include "gui/curve_section.h"

#include "gui/language.h"

#include "core/curve_eval.h"
#include "core/text_builder.h"
#include "eval/motion_sampler.h"

#include <QtCore/QString>
#include <QtCore/QVariantMap>

#include <algorithm>
#include <cmath>
#include <utility>

namespace mmdm {
namespace gui {
namespace {

//   The most samples the polyline is cut into: the curve is drawn from these points and the Canvas evaluates nothing.
constexpr int kThePolylineSamples = 64;
//   The room the drawing rectangle keeps inside its square, so a handle on either end still stands on the plot.
constexpr double kThePlotMargin = 10.0;
//   MMD's own linear curve: the four numbers a channel carries when it moves at one speed.
constexpr InterpolationCurve kTheLinearCurve{};

QString a_share(double fraction) { return QString::number(std::lround(fraction * 100.0)); }

bool same_curve(const InterpolationCurve &left, const InterpolationCurve &right) {
    return left.x1 == right.x1 && left.y1 == right.y1 && left.x2 == right.x2 && left.y2 == right.y2;
}

//   One cell's words as a number this section takes: whole digits and at most the curve's own byte range, nothing else.
bool a_curve_number(const std::string &text, int *value) {
    if (text.empty() || text.size() > 3)
        return false;
    int read = 0;
    for (char c : text) {
        if (c < '0' || c > '9')
            return false;
        read = read * 10 + (c - '0');
    }
    if (read > kCurveByteMaximum)
        return false;
    *value = read;
    return true;
}

int a_byte(int value) { return std::clamp(value, 0, kCurveByteMaximum); }

//   A byte's place along an axis: the evaluator reads the curve at v/127, so the handles are drawn at that same
//   fraction, and a byte past 127 that only a malformed file carries stands on the edge instead of off the plot.
double a_fraction(int value) {
    return static_cast<double>(std::clamp(value, 0, kCurveByteMaximum)) / static_cast<double>(kCurveByteMaximum);
}

}

CurveSection::CurveSection(QObject *parent) : QObject(parent) {}

void CurveSection::set_candidate_callback(CandidateCallback callback) { candidate_ = std::move(callback); }

void CurveSection::set_write_callback(WriteCallback callback) { write_ = std::move(callback); }

//   A refresh of the same key leaves the hand alone: the four numbers it shows are the key's until a gesture drafts
//   something, and a draft is not a cell of this reading. A key of another address is a new paragraph, so the hand
//   lets go of it; the candidate itself is dropped by the window before the publish that brought this reading.
void CurveSection::show_reading(const CurveReading &reading) {
    const bool was_showing = reading_.visible;
    const values::RowIdentity was_row = reading_.row;
    const int was_frame = reading_.key_frame;
    if (reading_ == reading)
        return;
    reading_ = reading;
    if (active_ >= reading_.channels)
        active_ = 0;
    hovered_ = 0;
    if (!was_showing || was_row != reading_.row || was_frame != reading_.key_frame) {
        drop_the_hand();
        candidate_held_ = false;
        refusal_.clear();
    }
    emit changed();
    if (!was_showing || was_row != reading_.row || was_frame != reading_.key_frame)
        emit address_changed();
}

void CurveSection::show_cursor(int frame) {
    if (frame_ == frame)
        return;
    frame_ = frame;
    emit changed();
}

void CurveSection::retranslate() { emit changed(); }

bool CurveSection::can_edit() const { return plot_shown() && active() != nullptr; }

const InterpolationCurve &CurveSection::key_curve() const {
    const CurveChannel *channel = active();
    return channel != nullptr ? channel->curve : kTheLinearCurve;
}

const InterpolationCurve &CurveSection::shown_curve() const { return draft_shown_ ? draft_curve_ : key_curve(); }

bool CurveSection::gesture_held() const { return dragging_ || typing_ || draft_shown_ || candidate_held_; }

std::string CurveSection::draft_text() const {
    if (!draft_shown_ && !candidate_held_)
        return std::string();
    if (dragging_)
        return "drag";
    if (!typing_component_.empty())
        return typing_component_;
    return "draft";
}

void CurveSection::drop_the_hand() {
    dragging_ = false;
    drag_outside_ = false;
    typing_ = false;
    typing_component_.clear();
    draft_shown_ = false;
}

bool CurveSection::hold_the_candidate() {
    const CurveChannel *channel = active();
    if (!candidate_ || channel == nullptr)
        return false;
    std::string why;
    if (!candidate_(channel->name, draft_curve_, all_, CurvePhase::Hold, &why)) {
        candidate_held_ = false;
        draft_shown_ = false;
        refusal_ = why;
        return false;
    }
    candidate_held_ = true;
    return true;
}

void CurveSection::drop_the_candidate() {
    if (!candidate_held_)
        return;
    candidate_held_ = false;
    if (!candidate_)
        return;
    std::string why;
    (void)candidate_(std::string(), kTheLinearCurve, false, CurvePhase::Drop, &why);
}

//   The one key write a gesture lands: the numbers it drafted, on the channel it is looking at or on every channel the
//   key carries. The candidate goes in the same breath, because the key now says what the picture showed.
void CurveSection::land(const InterpolationCurve &numbers, std::string *problem) {
    if (problem != nullptr)
        problem->clear();
    const CurveChannel *channel = active();
    bool wrote = false;
    if (write_ && channel != nullptr)
        wrote = write_(channel->name, numbers, all_, problem);
    draft_shown_ = false;
    drop_the_candidate();
    if (wrote)
        refusal_.clear();
}

void CurveSection::abandon_draft() {
    const bool held = gesture_held();
    drop_the_hand();
    drop_the_candidate();
    refusal_.clear();
    if (held)
        emit changed();
}

void CurveSection::choose_channel(const QString &name) {
    const std::string wanted = name.toStdString();
    for (int at = 0; at < reading_.channels; ++at) {
        if (reading_.curves[static_cast<std::size_t>(at)].name != wanted)
            continue;
        if (active_ == at)
            return;
        active_ = at;
        drop_the_hand();
        drop_the_candidate();
        emit changed();
        return;
    }
}

void CurveSection::set_all(bool on) {
    if (all_ == on)
        return;
    all_ = on;
    emit all_changed();
    emit changed();
}

bool CurveSection::a_slot_of(const std::string &component, int *slot) const {
    if (component == "curve_x1")
        *slot = 0;
    else if (component == "curve_y1")
        *slot = 1;
    else if (component == "curve_x2")
        *slot = 2;
    else if (component == "curve_y2")
        *slot = 3;
    else
        return false;
    return true;
}

InterpolationCurve CurveSection::numbers_with(int slot, int value) const {
    InterpolationCurve next = shown_curve();
    const std::uint8_t byte = static_cast<std::uint8_t>(a_byte(value));
    switch (slot) {
    case 0:
        next.x1 = byte;
        break;
    case 1:
        next.y1 = byte;
        break;
    case 2:
        next.x2 = byte;
        break;
    default:
        next.y2 = byte;
        break;
    }
    return next;
}

//   A typed number is a draft like a dragged one: the candidate carries it, so the picture moves while the cell is
//   still holding the keyboard, and nothing of the key changes.
bool CurveSection::type_into(const std::string &component, const std::string &text) {
    int slot = 0;
    int value = 0;
    if (!can_edit() || !a_slot_of(component, &slot) || !a_curve_number(text, &value))
        return false;
    typing_ = true;
    typing_component_ = component;
    const InterpolationCurve next = numbers_with(slot, value);
    if (same_curve(next, key_curve())) {
        const bool was = draft_shown_;
        draft_shown_ = false;
        drop_the_candidate();
        if (was)
            emit changed();
        return true;
    }
    if (draft_shown_ && same_curve(next, draft_curve_))
        return true;
    draft_curve_ = next;
    draft_shown_ = true;
    const bool held = hold_the_candidate();
    emit changed();
    return held;
}

//   The cell closes: a number it takes is one key write, a number it does not take leaves the key's own numbers in
//   place, and both leave no candidate behind.
bool CurveSection::land_cell(const std::string &component, const std::string &text, std::string *problem) {
    int slot = 0;
    if (!a_slot_of(component, &slot))
        return false;
    int value = 0;
    const bool a_number = a_curve_number(text, &value);
    typing_ = false;
    typing_component_.clear();
    const InterpolationCurve next = numbers_with(slot, value);
    if (!can_edit() || !a_number || same_curve(next, key_curve())) {
        const bool was = gesture_held();
        draft_shown_ = false;
        drop_the_candidate();
        if (was)
            emit changed();
        return true;
    }
    land(next, problem);
    emit changed();
    return problem == nullptr || problem->empty();
}

//   One notch of a cell's arrow or of a drag across it: the number moves, and that number is one key write. A step
//   holds no candidate, so nothing is left hanging when the press is over.
bool CurveSection::step_a_number(const std::string &component, double notches, std::string *problem) {
    int slot = 0;
    if (!can_edit() || !a_slot_of(component, &slot)) {
        if (problem != nullptr)
            refuse(problem, TextBuilder()
                                .literal("the curve's cell '")
                                .literal(component)
                                .literal("' holds no number a step could move"));
        return false;
    }
    const int step = static_cast<int>(std::lround(notches));
    if (step == 0)
        return true;
    const InterpolationCurve now = shown_curve();
    const int at[] = {now.x1, now.y1, now.x2, now.y2};
    const int moved = a_byte(at[slot] + step);
    if (moved == at[slot])
        return true;
    InterpolationCurve next = numbers_with(slot, moved);
    if (slot == 0)
        next.x1 = static_cast<std::uint8_t>(std::min(static_cast<int>(next.x1), static_cast<int>(next.x2)));
    if (slot == 2)
        next.x2 = static_cast<std::uint8_t>(std::max(static_cast<int>(next.x2), static_cast<int>(next.x1)));
    draft_curve_ = next;
    draft_shown_ = true;
    emit changed();
    land(next, problem);
    emit changed();
    return problem == nullptr || problem->empty();
}

//   MMD's own linear curve on the channel the section is looking at (on every channel when All is on): one write, and
//   a key that already carries it answers no_op instead of a second step of history.
void CurveSection::make_linear() {
    if (!can_edit())
        return;
    std::string why;
    land(kTheLinearCurve, &why);
    refusal_ = why;
    emit changed();
}

void CurveSection::copy_curve() {
    if (!can_edit())
        return;
    clipboard_ = shown_curve();
    clipboard_held_ = true;
    emit changed();
}

void CurveSection::paste_curve() {
    if (!can_edit() || !clipboard_held_)
        return;
    std::string why;
    land(clipboard_, &why);
    refusal_ = why;
    emit changed();
}

const CurveChannel *CurveSection::active() const {
    if (active_ < 0 || active_ >= reading_.channels)
        return nullptr;
    return &reading_.curves[static_cast<std::size_t>(active_)];
}

int CurveSection::a_number(int slot) const {
    const CurveChannel *channel = active();
    if (channel == nullptr)
        return 0;
    const InterpolationCurve &curve = shown_curve();
    switch (slot) {
    case 0:
        return curve.x1;
    case 1:
        return curve.y1;
    case 2:
        return curve.x2;
    default:
        break;
    }
    return curve.y2;
}

bool CurveSection::linear() const {
    const CurveChannel *channel = active();
    return channel != nullptr && shown_curve().linear();
}

bool CurveSection::plot_shown() const {
    return reading_.visible && reading_.editable && reading_.problem.empty() && reading_.channels > 0 &&
           reading_.subject != CurveSubject::NoCurve;
}

QString CurveSection::subject_q() const { return QString::fromUtf8(curve_subject_name(reading_.subject)); }
QString CurveSection::heading_q() const { return mmdm::gui::tr("curve.heading"); }
QString CurveSection::title_q() const { return QString::fromStdString(reading_.title); }

QString CurveSection::active_q() const {
    const CurveChannel *channel = active();
    return channel != nullptr ? QString::fromStdString(channel->name) : QString();
}

//   The one line beside the title: whether the key still carries the block the file gave it, and whether the channel
//   the section is on is MMD's own linear curve or a custom one. The camera key has no block, so only the second half
//   of the pair is there.
QString CurveSection::state_line_q() const {
    if (!reading_.editable)
        return QString();
    const QString shape = linear() ? mmdm::gui::tr("curve.linear") : mmdm::gui::tr("curve.custom");
    if (!reading_.has_file_block)
        return shape;
    return (reading_.from_file ? mmdm::gui::tr("curve.block") : mmdm::gui::tr("curve.block.none")) +
           QString::fromUtf8(" · ") + shape;
}

//   Every channel of the key, with the two words a button carries: the short one it shows and the full one it shows on
//   hover. The catalog holds both, so neither is an English key name in a language that is not English.
QVariantList CurveSection::channel_list() const {
    QVariantList out;
    for (int at = 0; at < reading_.channels; ++at) {
        const CurveChannel &channel = reading_.curves[static_cast<std::size_t>(at)];
        const std::string &name = channel.name;
        QVariantMap one;
        one.insert("name", QString::fromStdString(name));
        one.insert("label", channel_label(name));
        one.insert("full", channel_full_label(name));
        one.insert("linear", channel.curve.linear());
        one.insert("active", at == active_);
        out.push_back(one);
    }
    return out;
}

QString CurveSection::channel_label(const std::string &name) {
    return mmdm::gui::tr(TextBuilder().literal("curve.channel.").literal(name).take());
}

QString CurveSection::channel_full_label(const std::string &name) {
    return mmdm::gui::tr(TextBuilder().literal("curve.channel_full.").literal(name).take());
}

std::string CurveSection::note() const {
    if (!refusal_.empty())
        return refusal_;
    if (!reading_.visible)
        return std::string();
    return reading_.problem;
}

std::string CurveSection::reading_line() const {
    if (!reading_.visible || reading_.subject == CurveSubject::NoCurve || reading_.channels <= 0)
        return std::string();
    if (reading_.previous_key_frame < 0 || reading_.key_frame <= reading_.previous_key_frame)
        return mmdm::gui::tr("curve.no_interval").toStdString();
    if (frame_ <= reading_.previous_key_frame || frame_ > reading_.key_frame)
        return mmdm::gui::tr("curve.outside").arg(frame_).toStdString();
    const CurveChannel *channel = active();
    if (channel == nullptr)
        return std::string();
    const double span = static_cast<double>(reading_.key_frame - reading_.previous_key_frame);
    const double time = static_cast<double>(frame_ - reading_.previous_key_frame) / span;
    const double value = vmd_bezier_eval(shown_curve(), static_cast<float>(time));
    return mmdm::gui::tr("curve.reading")
        .arg(frame_)
        .arg(a_share(time))
        .arg(a_share(std::clamp(value, 0.0, 1.0)))
        .toStdString();
}

QRectF CurveSection::a_plot_rect() const {
    const double side = static_cast<double>(side_);
    return QRectF(kThePlotMargin, kThePlotMargin, std::max(0.0, side - 2 * kThePlotMargin),
                  std::max(0.0, side - 2 * kThePlotMargin));
}

QRectF CurveSection::plot_rect() const { return a_plot_rect(); }

void CurveSection::set_plot_extent(int width, int height) {
    const int side = std::max(0, std::min(std::min(width, height), kLargestSide));
    if (side_ == side)
        return;
    side_ = side;
    emit changed();
}

//   One handle of the channel: its own two numbers read as the fraction of the way from the low end of the value axis
//   to the high one, with the value axis pointing up and the time axis pointing right.
QPointF CurveSection::a_handle(int handle) const {
    const QRectF rect = a_plot_rect();
    const int x = handle == 1 ? x1() : x2();
    const int y = handle == 1 ? y1() : y2();
    return QPointF(rect.x() + a_fraction(x) * rect.width(), rect.bottom() - a_fraction(y) * rect.height());
}

QPointF CurveSection::cursor_point() const {
    const CurveChannel *channel = active();
    if (channel == nullptr || reading_.previous_key_frame < 0 || reading_.key_frame <= reading_.previous_key_frame)
        return QPointF();
    const double span = static_cast<double>(reading_.key_frame - reading_.previous_key_frame);
    const double time = static_cast<double>(frame_ - reading_.previous_key_frame) / span;
    const double value = vmd_bezier_eval(shown_curve(), static_cast<float>(time));
    const QRectF rect = a_plot_rect();
    return QPointF(rect.x() + std::clamp(time, 0.0, 1.0) * rect.width(),
                   rect.bottom() - std::clamp(value, 0.0, 1.0) * rect.height());
}

bool CurveSection::cursor_shown() const {
    return plot_shown() && reading_.previous_key_frame >= 0 && reading_.key_frame > reading_.previous_key_frame &&
           frame_ > reading_.previous_key_frame && frame_ <= reading_.key_frame;
}

//   The curve itself, sampled once here: the Canvas walks these points and evaluates nothing of its own. The points
//   are the parametric curve the four numbers define - its own x against its own y - so the two handles are that
//   curve's control points and MMD's linear curve is the diagonal.
QVariantList CurveSection::curve_points() const {
    QVariantList out;
    const CurveChannel *channel = active();
    if (channel == nullptr || !plot_shown())
        return out;
    const QRectF rect = a_plot_rect();
    const InterpolationCurve curve = shown_curve();
    for (int at = 0; at <= kThePolylineSamples; ++at) {
        const float t = static_cast<float>(at) / static_cast<float>(kThePolylineSamples);
        const double across = std::clamp(static_cast<double>(vmd_bezier_eval_x(curve, t)), 0.0, 1.0);
        const double up = std::clamp(static_cast<double>(vmd_bezier_eval_y(curve, t)), 0.0, 1.0);
        out.push_back(QPointF(rect.x() + across * rect.width(), rect.bottom() - up * rect.height()));
    }
    return out;
}

//   Which handle a pixel stands on: the nearest one the hit radius reaches, and none when neither is that close.
int CurveSection::hovered_handle() const { return held_handle_ != 0 ? held_handle_ : hovered_; }

int CurveSection::handle_at(double x, double y) const {
    const QPointF point(x, y);
    for (int handle = 1; handle <= 2; ++handle) {
        const QPointF at = a_handle(handle);
        if (std::hypot(at.x() - point.x(), at.y() - point.y()) <= kHitRadius)
            return handle;
    }
    return 0;
}

void CurveSection::hover_at(double x, double y) {
    const int was = hovered_handle();
    hovered_ = plot_shown() ? handle_at(x, y) : 0;
    if (hovered_handle() != was)
        emit changed();
}

//   A press on a handle is the handle being held: the plot draws the ring a hand needs to see that it has one, and
//   nothing of the key moves until the release writes the numbers the drag drafted.
void CurveSection::press_at(double x, double y) {
    const int was = hovered_handle();
    held_handle_ = plot_shown() ? handle_at(x, y) : 0;
    dragging_ = false;
    drag_outside_ = false;
    if (hovered_handle() != was)
        emit changed();
}

//   The pointer moves with a handle held: every move drafts the handle's two numbers, hands them to the view as the
//   candidate and lets the next beat draw them. A pointer past the plot's own square drafts nothing and holds nothing,
//   so a release out there writes no key.
void CurveSection::drag_at(double x, double y) {
    if (held_handle_ == 0) {
        hover_at(x, y);
        return;
    }
    if (!can_edit())
        return;
    const QRectF rect = a_plot_rect();
    if (rect.width() <= 0.0 || rect.height() <= 0.0)
        return;
    const bool inside = rect.adjusted(-kHitRadius, -kHitRadius, kHitRadius, kHitRadius).contains(QPointF(x, y));
    if (!inside) {
        if (drag_outside_)
            return;
        drag_outside_ = true;
        dragging_ = true;
        draft_shown_ = false;
        drop_the_candidate();
        emit changed();
        return;
    }
    drag_outside_ = false;
    const int across =
        static_cast<int>(std::lround(std::clamp((x - rect.x()) / rect.width(), 0.0, 1.0) * kCurveByteMaximum));
    const int up =
        static_cast<int>(std::lround(std::clamp((rect.bottom() - y) / rect.height(), 0.0, 1.0) * kCurveByteMaximum));
    const InterpolationCurve at = shown_curve();
    InterpolationCurve next = at;
    if (held_handle_ == 1) {
        next.x1 = static_cast<std::uint8_t>(std::min(across, static_cast<int>(at.x2)));
        next.y1 = static_cast<std::uint8_t>(a_byte(up));
    } else {
        next.x2 = static_cast<std::uint8_t>(std::max(across, static_cast<int>(at.x1)));
        next.y2 = static_cast<std::uint8_t>(a_byte(up));
    }
    dragging_ = true;
    if (draft_shown_ && same_curve(next, draft_curve_))
        return;
    draft_curve_ = next;
    draft_shown_ = true;
    hold_the_candidate();
    emit changed();
}

//   The release is the one moment a drag writes: the numbers it drafted become one key write, and the candidate goes
//   whether that write landed or was refused. A drag that ended where it started writes nothing.
void CurveSection::release_at(double x, double y) {
    const int handle = held_handle_;
    const bool a_drag_lands =
        handle != 0 && dragging_ && !drag_outside_ && draft_shown_ && !same_curve(draft_curve_, key_curve());
    held_handle_ = 0;
    dragging_ = false;
    drag_outside_ = false;
    if (a_drag_lands) {
        std::string why;
        land(draft_curve_, &why);
        refusal_ = why;
    } else {
        drop_the_hand();
        drop_the_candidate();
    }
    hovered_ = plot_shown() ? handle_at(x, y) : 0;
    emit changed();
}

}
}
