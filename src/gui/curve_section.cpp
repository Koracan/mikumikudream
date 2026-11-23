#include "gui/curve_section.h"

#include "gui/language.h"

#include "eval/motion_sampler.h"

#include <QtCore/QString>
#include <QtCore/QVariantMap>

#include <algorithm>
#include <cmath>

namespace mmdm {
namespace gui {
namespace {

//   The most samples the polyline is cut into: the curve is drawn from these points and the Canvas evaluates nothing.
constexpr int kThePolylineSamples = 64;
constexpr double kTheByteScale = 255.0;
//   The room the drawing rectangle keeps inside its square, so a handle on either end still stands on the plot.
constexpr double kThePlotMargin = 10.0;

QString a_share(double fraction) { return QString::number(std::lround(fraction * 100.0)); }

}

CurveSection::CurveSection(QObject *parent) : QObject(parent) {}

void CurveSection::show_reading(const CurveReading &reading) {
    const bool was_showing = reading_.visible;
    const std::string was_row = reading_.row;
    const int was_frame = reading_.key_frame;
    if (reading_ == reading)
        return;
    reading_ = reading;
    if (active_ >= reading_.channels)
        active_ = 0;
    hovered_ = 0;
    if (!reading_.visible)
        drop_draft();
    const bool a_new_address = !was_showing || was_row != reading_.row || was_frame != reading_.key_frame;
    emit changed();
    if (a_new_address)
        emit address_changed();
}

void CurveSection::show_cursor(int frame) {
    if (frame_ == frame)
        return;
    frame_ = frame;
    emit changed();
}

void CurveSection::retranslate() { emit changed(); }

void CurveSection::choose_channel(const QString &name) {
    const std::string wanted = name.toStdString();
    for (int at = 0; at < reading_.channels; ++at) {
        if (reading_.curves[static_cast<std::size_t>(at)].name != wanted)
            continue;
        if (active_ == at)
            return;
        active_ = at;
        drop_draft();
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

void CurveSection::hold_draft(const std::string &component) {
    draft_held_ = true;
    draft_component_ = component;
}

void CurveSection::drop_draft() {
    draft_held_ = false;
    draft_component_.clear();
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
    const InterpolationCurve &curve = channel->curve;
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
    return channel != nullptr && channel->curve.linear();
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

QString CurveSection::channel_label(const std::string &name) { return mmdm::gui::tr("curve.channel." + name); }

QString CurveSection::channel_full_label(const std::string &name) {
    return mmdm::gui::tr("curve.channel_full." + name);
}

std::string CurveSection::note() const {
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
    const double value = vmd_bezier_eval(channel->curve, static_cast<float>(time));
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
    return QPointF(rect.x() + static_cast<double>(x) / kTheByteScale * rect.width(),
                   rect.bottom() - static_cast<double>(y) / kTheByteScale * rect.height());
}

QPointF CurveSection::cursor_point() const {
    const CurveChannel *channel = active();
    if (channel == nullptr || reading_.previous_key_frame < 0 || reading_.key_frame <= reading_.previous_key_frame)
        return QPointF();
    const double span = static_cast<double>(reading_.key_frame - reading_.previous_key_frame);
    const double time = static_cast<double>(frame_ - reading_.previous_key_frame) / span;
    const double value = vmd_bezier_eval(channel->curve, static_cast<float>(time));
    const QRectF rect = a_plot_rect();
    return QPointF(rect.x() + std::clamp(time, 0.0, 1.0) * rect.width(),
                   rect.bottom() - std::clamp(value, 0.0, 1.0) * rect.height());
}

bool CurveSection::cursor_shown() const {
    return plot_shown() && reading_.previous_key_frame >= 0 && reading_.key_frame > reading_.previous_key_frame &&
           frame_ > reading_.previous_key_frame && frame_ <= reading_.key_frame;
}

//   The curve itself, sampled once here: the Canvas walks these points and evaluates nothing of its own.
QVariantList CurveSection::curve_points() const {
    QVariantList out;
    const CurveChannel *channel = active();
    if (channel == nullptr || !plot_shown())
        return out;
    const QRectF rect = a_plot_rect();
    for (int at = 0; at <= kThePolylineSamples; ++at) {
        const double time = static_cast<double>(at) / kThePolylineSamples;
        const double value = vmd_bezier_eval(channel->curve, static_cast<float>(time));
        out.push_back(
            QPointF(rect.x() + time * rect.width(), rect.bottom() - std::clamp(value, 0.0, 1.0) * rect.height()));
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
//   nothing of the key moves until a gesture of this section writes one.
void CurveSection::press_at(double x, double y) {
    const int was = hovered_handle();
    held_handle_ = plot_shown() ? handle_at(x, y) : 0;
    if (hovered_handle() != was)
        emit changed();
}

void CurveSection::release_at(double x, double y) {
    const int was = hovered_handle();
    held_handle_ = 0;
    hovered_ = plot_shown() ? handle_at(x, y) : 0;
    if (hovered_handle() != was)
        emit changed();
}

}
}
