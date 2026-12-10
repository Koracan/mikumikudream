#pragma once

#include "operators/answer.h"
#include "session/view.h"

namespace mmdm {
namespace operators {

//   The readings of the cells this view is drawn from: the display switches, the panels and the playhead. They read the
//   view and write nothing of it, so the run without a window reads them the same way the window does.
void register_view_reads_family();

//   The panel cells, written where the caller stands: the switches reading writes them at the top of its data, so the
//   names come from the one table of panels and are spelled in this one place.
void write_panel_switches(OperatorData &data, const session::AppViewFlags &panels);

}
}
