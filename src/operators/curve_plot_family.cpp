module;
#include "core/project_value.h"
#include "core/gesture_override.h"
#include "core/evaluation_model_sources.h"
#include "core/editor_camera.h"
#include "core/display_options.h"
#include "core/pose_set.h"
#include "operators/bind.inc"

#include "core/curve_geometry.h"
#include <array>
#include <cmath>
#include <cstddef>
#include <optional>
#include <string>
#include <algorithm>
#include <vector>
#include "io/data_sink_declaring.h"
#include "core/camera.h"
#include <cstdint>
#include <string_view>
#include "core/physics_profile.h"
#include "io/declared_shape.h"
#include <concepts>
#include <type_traits>
#include <utility>
#include "core/viewport_site.h"
#include <atomic>
#include <condition_variable>
#include <functional>
#include <memory>
#include <mutex>
#include <thread>
#include <span>

module mmdm.operators;

import mmdm.crossings;
import mmdm.edit;
import mmdm.eval;
import mmdm.gizmo;
import mmdm.math;
import mmdm.merkle;
import mmdm.model;
import mmdm.motion;
import mmdm.operator_base;
import mmdm.operator_values;
import mmdm.session;
import mmdm.text;
import mmdm.types;

namespace mmdm {
namespace operators {
std::string analysis_curve_help() {
    return TextBuilder()
        .literal("the four numbers of the curve, in the VMD order x1,y1,x2,y2, each in ")
        .literal(curve_range_text())
        .take();
}

namespace {

void write_a_point(OperatorData data, const CurvePoint &point) {
    data.key("x").number(point.x);
    data.key("y").number(point.y);
}

void write_curve_plot_data(OperatorData data, const CurveRect &rect, const CurvePoint &point1, const CurvePoint &point2,
                           const std::array<CurvePoint, curve_polyline_size()> &points,
                           const std::optional<long long> &hit, const std::optional<bool> &reaches,
                           const std::optional<InterpolationCurve> &drafted) {
    data.key("plot").begin_object();
    data.key("x").number(rect.left);
    data.key("y").number(rect.top);
    data.key("width").number(rect.width);
    data.key("height").number(rect.height);
    data.end_object();
    data.key("point1").begin_object();
    write_a_point(data, point1);
    data.end_object();
    data.key("point2").begin_object();
    write_a_point(data, point2);
    data.end_object();
    data.key("points").begin_array();
    for (const CurvePoint &point : points) {
        data.begin_object();
        write_a_point(data, point);
        data.end_object();
    }
    data.end_array();
    data.key("hit").nullable(hit.has_value()).integer(hit.value_or(0));
    data.key("reaches").nullable(reaches.has_value()).truth(reaches.value_or(false));
    const OperatorData draft = data.key("drafted").nullable(drafted.has_value());
    const InterpolationCurve curve = drafted.value_or(InterpolationCurve{});
    draft.begin_array();
    draft.integer(curve.x1);
    draft.integer(curve.y1);
    draft.integer(curve.x2);
    draft.integer(curve.y2);
    draft.end_array();
}

void declare_curve_plot_data(io::DataSink &sink) {
    const std::array<CurvePoint, curve_polyline_size()> points{};
    write_curve_plot_data(OperatorData(sink), CurveRect{}, CurvePoint{}, CurvePoint{}, points, std::nullopt,
                          std::nullopt, std::nullopt);
}

//   The four numbers a call gives, read in full before anything is answered: the refusal names the parameter it refused.
bool curve_plot_numbers(OperatorId op, const Quad &numbers, InterpolationCurve *curve, std::string *why) {
    const std::string problem = curve_problem("the curve", numbers);
    if (!problem.empty()) {
        *why = TextBuilder()
                   .literal(name_of(op))
                   .literal(": refusing: ")
                   .literal(problem)
                   .literal("; nothing was read")
                   .take();
        return false;
    }
    *curve = InterpolationCurve{static_cast<std::uint8_t>(numbers[0]), static_cast<std::uint8_t>(numbers[1]),
                                static_cast<std::uint8_t>(numbers[2]), static_cast<std::uint8_t>(numbers[3])};
    return true;
}

int a_pixel(double value) { return static_cast<int>(std::lround(value)); }

Verdict curve_plot_read(const op::curve_plot &args, OperatorData data, const EditData &, const session::View &,
                        const session::EditStack &) {
    const OperatorId op = args.operator_id;
    Verdict answer;
    InterpolationCurve curve;
    std::string why;
    if (!curve_plot_numbers(op, *args.curve, &curve, &why)) {
        answer.refuse(why);
        return answer;
    }
    long long handle = 0;
    if (args.handle) {
        handle = *args.handle;
        if (handle != 1 && handle != 2) {
            answer.refuse(TextBuilder()
                              .literal(name_of(op))
                              .literal(": refusing: handle=")
                              .integer(handle)
                              .literal(" is not a handle of this plot (1 or 2); nothing was read")
                              .take());
            return answer;
        }
    }
    const PlotPair &extent = *args.extent;
    const bool a_pointer = static_cast<bool>(args.point);
    const PlotPair pointer = args.point.value_or({});
    const CurveRect rect = curve_plot_rect(curve_plot_side(a_pixel(extent[0]), a_pixel(extent[1])));
    const CurvePoint point1 = curve_handle_point(rect, curve, 1);
    const CurvePoint point2 = curve_handle_point(rect, curve, 2);
    std::array<CurvePoint, curve_polyline_size()> points{};
    curve_polyline(rect, curve, points.data());
    const CurvePoint pointer_point{pointer[0], pointer[1]};
    std::optional<long long> hit;
    std::optional<bool> reaches;
    std::optional<InterpolationCurve> drafted;
    if (a_pointer) {
        hit = static_cast<long long>(curve_handle_at(rect, curve, pointer_point));
        reaches = curve_reaches_plot(rect, pointer_point);
        if (handle != 0 && *reaches)
            drafted = curve_dragged_to(rect, curve, static_cast<int>(handle), pointer_point);
    }
    write_curve_plot_data(data, rect, point1, point2, points, hit, reaches, drafted);
    return answer;
}

}

MMDM_BIND(curve_plot, curve_plot_read, nullptr, declare_curve_plot_data,
          "read the plot a curve is drawn in: the rectangle inside the given extent, the two handles and the "
          "sampled polyline; with a point, the handle it lands on and whether it is still on the plot; with a "
          "handle and a point on the plot, the four numbers a drag of that handle drafts")

}
}
