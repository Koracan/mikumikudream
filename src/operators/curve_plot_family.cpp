#include "operators/curve_plot_family.h"

#include "core/curve_geometry.h"
#include "core/text_builder.h"
#include "operators/answer.h"
#include "operators/edit_writes_internal.h"
#include "operators/operator.h"
#include "operators/registry.h"

#include <array>
#include <cmath>
#include <cstddef>
#include <string>

namespace mmdm {
namespace operators {
namespace {

//   One answer of this family: the rectangle the plot is drawn in, the two handles, the polyline, which handle a press
//   lands on, whether a pointer is still on the plot, and the four numbers a drag of the held handle drafts.
struct CurvePlotCells {
    CurveRect rect;
    CurvePoint point1;
    CurvePoint point2;
    std::array<CurvePoint, curve_polyline_size()> points{};
    long long hit = 0;
    bool reaches = false;
    InterpolationCurve drafted;
};

void write_a_point(OperatorData &data, const CurvePoint &point) {
    data.key("x").number(point.x);
    data.key("y").number(point.y);
}

void write_curve_plot_data(OperatorData &data, const CurvePlotCells &cells) {
    data.key("plot").begin_object();
    data.key("x").number(cells.rect.left);
    data.key("y").number(cells.rect.top);
    data.key("width").number(cells.rect.width);
    data.key("height").number(cells.rect.height);
    data.end_object();
    data.key("point1").begin_object();
    write_a_point(data, cells.point1);
    data.end_object();
    data.key("point2").begin_object();
    write_a_point(data, cells.point2);
    data.end_object();
    data.key("points").begin_array();
    for (const CurvePoint &point : cells.points) {
        data.begin_object();
        write_a_point(data, point);
        data.end_object();
    }
    data.end_array();
    data.key("hit").integer(cells.hit);
    data.key("reaches").truth(cells.reaches);
    data.key("drafted").begin_array();
    data.integer(cells.drafted.x1);
    data.integer(cells.drafted.y1);
    data.integer(cells.drafted.x2);
    data.integer(cells.drafted.y2);
    data.end_array();
}

CurvePlotCells curve_plot_cells_of(const InterpolationCurve &curve, int width, int height, const CurvePoint &pointer,
                                   bool a_pointer, int handle) {
    CurvePlotCells cells;
    cells.rect = curve_plot_rect(curve_plot_side(width, height));
    cells.point1 = curve_handle_point(cells.rect, curve, 1);
    cells.point2 = curve_handle_point(cells.rect, curve, 2);
    curve_polyline(cells.rect, curve, cells.points.data());
    cells.drafted = curve;
    if (!a_pointer)
        return cells;
    cells.hit = curve_handle_at(cells.rect, curve, pointer);
    cells.reaches = curve_reaches_plot(cells.rect, pointer);
    cells.drafted = curve_dragged_to(cells.rect, curve, handle, pointer);
    return cells;
}

//   The four numbers a call gives, read in full before anything is answered: the refusal names the parameter it refused.
bool curve_plot_numbers(const std::string &op, const Params &params, InterpolationCurve *curve, std::string *why) {
    std::array<double, kCurveNumbers> numbers{};
    const NumbersView given = param_numbers(params, "curve");
    for (std::size_t at = 0; at < numbers.size(); at++)
        numbers[at] = given[at];
    const std::string problem = curve_problem("the curve", numbers);
    if (!problem.empty()) {
        *why = TextBuilder().literal(op).literal(": refusing: ").literal(problem).literal("; nothing was read").take();
        return false;
    }
    *curve = InterpolationCurve{static_cast<std::uint8_t>(numbers[0]), static_cast<std::uint8_t>(numbers[1]),
                                static_cast<std::uint8_t>(numbers[2]), static_cast<std::uint8_t>(numbers[3])};
    return true;
}

int a_pixel(double value) { return static_cast<int>(std::lround(value)); }

Answer curve_plot_read(const Params &params, OperatorData data, const EditData &, const session::View &,
                       const session::EditStack &) {
    const std::string op = "curve_plot";
    Answer answer;
    InterpolationCurve curve;
    std::string why;
    if (!curve_plot_numbers(op, params, &curve, &why)) {
        answer.refuse(why);
        return answer;
    }
    long long handle = 0;
    if (param_named(params, "handle")) {
        handle = param_integer(params, "handle");
        if (handle != 1 && handle != 2) {
            answer.refuse(TextBuilder()
                              .literal(op)
                              .literal(": refusing: handle=")
                              .integer(handle)
                              .literal(" is not a handle of this plot (1 or 2); nothing was read")
                              .take());
            return answer;
        }
    }
    const NumbersView extent = param_numbers(params, "extent");
    const bool a_pointer = param_named(params, "point");
    const NumbersView pointer = param_numbers(params, "point");
    write_curve_plot_data(data,
                          curve_plot_cells_of(curve, a_pixel(extent[0]), a_pixel(extent[1]),
                                              CurvePoint{pointer[0], pointer[1]}, a_pointer, static_cast<int>(handle)));
    return answer;
}

using CurvePlotRead = decltype(&curve_plot_read);

static_assert(writes_of_implementation<CurvePlotRead>.empty(), "this call writes none of the three values");
static_assert(!touches_state_of_implementation<CurvePlotRead>);

}

void register_curve_plot_family() {
    Operator plot{"curve_plot", OperatorVisibility::Visible};
    plot.summary =
        "read the plot a curve is drawn in and where a press on it lands: curve_plot(curve, extent, point, handle)."
        " It answers the"
        " rectangle inside the extent it is given, the two handles, the sampled polyline, which handle a press at point"
        " lands on, whether that point is still on the plot, and the four numbers a drag of the held handle to that point"
        " drafts. The key editor draws and presses with this same geometry, so what that plot draws and what this answer"
        " says are one reading; it reads no cell of the three values and writes none";
    plot.params = {
        OperatorParam{"curve", true,
                      TextBuilder()
                          .literal("the four numbers of the curve, in the VMD order x1,y1,x2,y2, each in ")
                          .literal(curve_range_text())
                          .take(),
                      std::string(), ParamType::Numbers, static_cast<std::uint8_t>(kCurveNumbers)},
        OperatorParam{
            "extent", true,
            "the width and height the plot is drawn in, in its own pixels: the square it uses is the smaller of"
            " the two, at most 240",
            std::string(), ParamType::Numbers, 2},
        OperatorParam{"point", false,
                      "x, y: where the pointer is, in the plot's own pixels; left out means nobody is pointing at it"
                      " and no handle is being dragged",
                      std::string(), ParamType::Numbers, 2},
        OperatorParam{"handle", false,
                      "which handle the pointer holds while it is dragged, 1 or 2; left out means no drag is in flight",
                      std::string(), ParamType::Integer},
    };
    plot.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        CurvePlotCells cells;
        curve_polyline(cells.rect, cells.drafted, cells.points.data());
        cells.point1 = curve_handle_point(cells.rect, cells.drafted, 1);
        cells.point2 = curve_handle_point(cells.rect, cells.drafted, 2);
        write_curve_plot_data(data, cells);
    };
    plot.set_implementation(curve_plot_read);
    add_operator(plot);
}

}
}
