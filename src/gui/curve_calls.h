#pragma once

#include "operators/answer.h"

namespace mmdm {
namespace gui {

class CurveSection;

//   One key's curve as the window holds it right now: the address of the key, the segment it governs, every channel's
//   four numbers and the sentence the section prints under its plot. The curve object of the widgets answer and of its
//   declaration, written by one function so the two cannot differ.
void write_curve_data(operators::OperatorData &data, const CurveSection &section);

}
}
