module;

#include <cstddef>

export module mmdm.curve;

import mmdm.types;

export namespace mmdm {

//   The one cubic the keys and the pre-roll curve share: (0,0), the curve's two control points and (1,1), each quantised
//   the way a VMD key quantises it (see kCurveByteMaximum).
float vmd_bezier_eval_x(const InterpolationCurve &curve, float t);
float vmd_bezier_eval_y(const InterpolationCurve &curve, float t);
float vmd_bezier_find_x(const InterpolationCurve &curve, float time);
float vmd_bezier_eval(const InterpolationCurve &curve, float time);

//   How far along one span stands, as the curve measures it. MMD's linear curve is the identity map, and
//   vmd_bezier_eval's bisection stops within a tolerance of the number it was given rather than on it, so the linear
//   curve answers the span's own fraction: a span that carries the linear curve then interpolates as the plain lerp it
//   replaces, and not within 1e-5 of it.
float curve_fraction(const InterpolationCurve &curve, float time);

}

export namespace mmdm {

//   The plot a curve is drawn in and pressed with: the square a window hands the section, the rectangle inside it, and the
//   one reading of a curve's four numbers as pixels. The key editor and the pre-roll page draw and press with this, so
//   what is drawn and what a press lands on cannot part company.
struct CurvePoint {
    double x = 0.0;
    double y = 0.0;
};

struct CurveRect {
    double left = 0.0;
    double top = 0.0;
    double width = 0.0;
    double height = 0.0;

    double right() const { return left + width; }
    double bottom() const { return top + height; }
};

//   The largest square a plot takes, the room its rectangle keeps inside that square, the radius a press reaches, and
//   the segments the polyline is cut into.
inline constexpr int kCurvePlotLargestSide = 240;
inline constexpr double kCurvePlotMargin = 10.0;
inline constexpr double kCurveHitRadius = 8.0;
inline constexpr int kCurvePolylineSegments = 64;

//   The window asks the plot how big it may be, and the plot keeps the margin inside that answer.
int curve_plot_side(int width, int height);
CurveRect curve_plot_rect(int side);
//   A byte's place along an axis: the evaluator reads the curve at v/127.
double curve_axis_fraction(int value);
//   A number the format can carry: the four numbers of a curve are whole and never past kCurveByteMaximum.
int curve_byte(int value);
//   The curve with one of its four numbers moved: slot 0..3 in the VMD order x1, y1, x2, y2.
InterpolationCurve curve_with_its_number(const InterpolationCurve &curve, int slot, int value);
//   One of the two time numbers moved (slot 0 or 2), clamped against the other one: a handle never passes the handle it
//   is dragged towards, and the number that did not move keeps what it had.
InterpolationCurve curve_time_number_moved(const InterpolationCurve &curve, int slot, int value);
//   One handle's place: 1 stands on x1/y1 and 2 on x2/y2. The value axis points up and the time axis right.
CurvePoint curve_handle_point(const CurveRect &rect, const InterpolationCurve &curve, int handle);
//   Where the curve stands at this time across the rectangle, 0 being its left edge.
CurvePoint curve_time_point(const CurveRect &rect, const InterpolationCurve &curve, double time);
//   The handle a press at this point lands on: the first within kCurveHitRadius, and 0 when neither is that close.
int curve_handle_at(const CurveRect &rect, const InterpolationCurve &curve, CurvePoint at);
//   Whether a pointer is still on the plot within its radius: a drag past this drafts nothing.
bool curve_reaches_plot(const CurveRect &rect, CurvePoint at);
//   The curve a held handle drafts when it is dragged to this point: the value axis follows the pointer, the time axis
//   stays the other handle's, and the two time numbers keep their order. Anything that drafts nothing is the curve as it
//   stood.
InterpolationCurve curve_dragged_to(const CurveRect &rect, const InterpolationCurve &from, int handle, CurvePoint at);
//   The polyline: the curve's own x against its own y, so the two handles are its control points and MMD's linear curve
//   is the diagonal. It is kCurvePolylineSegments + 1 points long, and the buffer has to hold them all.
inline constexpr std::size_t curve_polyline_size() { return static_cast<std::size_t>(kCurvePolylineSegments) + 1; }

void curve_polyline(const CurveRect &rect, const InterpolationCurve &curve, CurvePoint *into);

}
