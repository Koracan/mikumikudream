import mmdm.types;
#include "core/curve_geometry.h"

#include "core/curve_eval.h"

#include <algorithm>
#include <cmath>

namespace mmdm {

int curve_plot_side(int width, int height) {
    return std::max(0, std::min(std::min(width, height), kCurvePlotLargestSide));
}

CurveRect curve_plot_rect(int side) {
    const double room = std::max(0.0, static_cast<double>(side) - 2 * kCurvePlotMargin);
    return CurveRect{kCurvePlotMargin, kCurvePlotMargin, room, room};
}

double curve_axis_fraction(int value) {
    return static_cast<double>(std::clamp(value, 0, kCurveByteMaximum)) / static_cast<double>(kCurveByteMaximum);
}

int curve_byte(int value) { return std::clamp(value, 0, kCurveByteMaximum); }

InterpolationCurve curve_with_its_number(const InterpolationCurve &curve, int slot, int value) {
    const std::uint8_t number = static_cast<std::uint8_t>(curve_byte(value));
    InterpolationCurve next = curve;
    switch (slot) {
    case 0:
        next.x1 = number;
        break;
    case 1:
        next.y1 = number;
        break;
    case 2:
        next.x2 = number;
        break;
    default:
        next.y2 = number;
        break;
    }
    return next;
}

InterpolationCurve curve_time_number_moved(const InterpolationCurve &curve, int slot, int value) {
    InterpolationCurve next = curve;
    const int moved = curve_byte(value);
    if (slot == 0)
        next.x1 = static_cast<std::uint8_t>(std::min(moved, static_cast<int>(curve.x2)));
    else if (slot == 2)
        next.x2 = static_cast<std::uint8_t>(std::max(moved, static_cast<int>(curve.x1)));
    return next;
}

CurvePoint curve_handle_point(const CurveRect &rect, const InterpolationCurve &curve, int handle) {
    const int across = handle == 1 ? curve.x1 : curve.x2;
    const int up = handle == 1 ? curve.y1 : curve.y2;
    return CurvePoint{rect.left + curve_axis_fraction(across) * rect.width,
                      rect.bottom() - curve_axis_fraction(up) * rect.height};
}

CurvePoint curve_time_point(const CurveRect &rect, const InterpolationCurve &curve, double time) {
    const double value = vmd_bezier_eval(curve, static_cast<float>(time));
    return CurvePoint{rect.left + std::clamp(time, 0.0, 1.0) * rect.width,
                      rect.bottom() - std::clamp(value, 0.0, 1.0) * rect.height};
}

int curve_handle_at(const CurveRect &rect, const InterpolationCurve &curve, CurvePoint at) {
    for (int handle = 1; handle <= 2; handle++) {
        const CurvePoint on = curve_handle_point(rect, curve, handle);
        if (std::hypot(on.x - at.x, on.y - at.y) <= kCurveHitRadius)
            return handle;
    }
    return 0;
}

bool curve_reaches_plot(const CurveRect &rect, CurvePoint at) {
    return at.x >= rect.left - kCurveHitRadius && at.x <= rect.right() + kCurveHitRadius &&
           at.y >= rect.top - kCurveHitRadius && at.y <= rect.bottom() + kCurveHitRadius;
}

InterpolationCurve curve_dragged_to(const CurveRect &rect, const InterpolationCurve &from, int handle, CurvePoint at) {
    if ((handle != 1 && handle != 2) || rect.width <= 0.0 || rect.height <= 0.0 || !curve_reaches_plot(rect, at))
        return from;
    const int across =
        static_cast<int>(std::lround(std::clamp((at.x - rect.left) / rect.width, 0.0, 1.0) * kCurveByteMaximum));
    const int up =
        static_cast<int>(std::lround(std::clamp((rect.bottom() - at.y) / rect.height, 0.0, 1.0) * kCurveByteMaximum));
    InterpolationCurve next = from;
    if (handle == 1)
        next.y1 = static_cast<std::uint8_t>(curve_byte(up));
    else
        next.y2 = static_cast<std::uint8_t>(curve_byte(up));
    return curve_time_number_moved(next, handle == 1 ? 0 : 2, across);
}

void curve_polyline(const CurveRect &rect, const InterpolationCurve &curve, CurvePoint *into) {
    for (int at = 0; at <= kCurvePolylineSegments; at++) {
        const float t = static_cast<float>(at) / static_cast<float>(kCurvePolylineSegments);
        const double across = std::clamp(static_cast<double>(vmd_bezier_eval_x(curve, t)), 0.0, 1.0);
        const double up = std::clamp(static_cast<double>(vmd_bezier_eval_y(curve, t)), 0.0, 1.0);
        into[at] = CurvePoint{rect.left + across * rect.width, rect.bottom() - up * rect.height};
    }
}

}
