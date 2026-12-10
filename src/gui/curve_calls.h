#pragma once

#include "operators/answer.h"

#include <string>
#include <vector>

namespace mmdm {
namespace gui {

class CurveSection;
class MainWindow;

//   One item of the curve section as the window's tree holds it: where it stands in the window, how big it is and
//   whether it is shown at all.
struct CurveBox {
    bool present = false;
    int x = 0;
    int y = 0;
    int width = 0;
    int height = 0;
};

struct CurveCellBox {
    std::string component;
    CurveBox box;
    //   The words the cell holds, and the two arrows that step it: a hand presses them at these pixels.
    std::string text;
    CurveBox step_left;
    CurveBox step_right;
};

//   The pixels the scene's own items add to the section's: the plot's place in the window, and the two handles and the
//   cursor point carried onto it. A script presses these pairs with mmdm.ui.pointer, so they are window coordinates.
struct CurveGeometry {
    CurveBox page;
    CurveBox plot;
    double point1_x = 0.0;
    double point1_y = 0.0;
    double point2_x = 0.0;
    double point2_y = 0.0;
    double cursor_x = 0.0;
    double cursor_y = 0.0;
    //   One box per channel of the key, by the channel's own slot, and the switch that stands at the end of that row.
    std::vector<CurveBox> channels;
    CurveBox all_switch;
    //   The three buttons of the section's own edits: the linear curve, the clipboard's copy and its paste.
    CurveBox linear_button;
    CurveBox copy_button;
    CurveBox paste_button;
    std::vector<CurveCellBox> cells;
};

CurveGeometry curve_geometry_of(const MainWindow &window, const CurveSection &section);

//   One key's curve as the window holds it right now: the address of the key, the segment it governs, every channel's
//   four numbers, where the section's items stand in the window, and the sentence it prints under its plot. The curve
//   object of the widgets answer and of its declaration, written by one function so the two cannot differ.
void write_curve_data(operators::OperatorData &data, const CurveSection &section, const CurveGeometry &geometry);

}
}
