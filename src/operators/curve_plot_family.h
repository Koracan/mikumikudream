#pragma once

namespace mmdm {
namespace operators {

//   The plot a curve is drawn in and pressed with, answered to anyone outside this process: the sampled polyline, the two
//   handles, which handle a press lands on, whether a pointer is still on the plot, and the four numbers a drag drafts.
//   It reads the three values' none and writes none of them.
void register_curve_plot_family();

}
}
