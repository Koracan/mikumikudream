#include "gui/curve_section.h"

#include "gui/language.h"

#include "eval/motion_sampler.h"

#include <algorithm>
#include <cmath>

namespace mmdm {
namespace gui {
namespace {

//   A share of the way from one key to the next, in whole per cents: the two numbers the reading line carries.
QString a_share(double fraction) { return QString::number(std::lround(fraction * 100.0)); }

}

CurveSection::CurveSection(QObject *parent) : QObject(parent) {}

void CurveSection::show_reading(const CurveReading &reading) {
    if (reading_ == reading)
        return;
    reading_ = reading;
    if (active_ >= reading_.channels)
        active_ = 0;
    emit changed();
}

void CurveSection::show_cursor(int frame) {
    if (frame_ == frame)
        return;
    frame_ = frame;
    emit changed();
}

void CurveSection::choose_channel(const std::string &name) {
    for (int at = 0; at < reading_.channels; ++at) {
        if (reading_.curves[static_cast<std::size_t>(at)].name != name)
            continue;
        if (active_ == at)
            return;
        active_ = at;
        emit changed();
        return;
    }
}

const CurveChannel *CurveSection::active() const {
    if (active_ < 0 || active_ >= reading_.channels)
        return nullptr;
    return &reading_.curves[static_cast<std::size_t>(active_)];
}

std::string CurveSection::note() const {
    if (!reading_.visible || !reading_.problem.empty())
        return reading_.problem;
    return std::string();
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

}
}
