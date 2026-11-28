#pragma once

#include "core/key_types.h"

namespace mmdm {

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
