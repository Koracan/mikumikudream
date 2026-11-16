#pragma once

#include "operators/operator.h"
#include "session/view.h"

#include <string>
#include <vector>

namespace mmdm {
namespace gui {

//   The six panel cells as one object, and the same six as one declaration: the switches reading, the two sides of a
//   close and the data cell each of them answers all spell them here, so no two of them can drift apart.
std::string the_panel_switches_text(const session::AppViewFlags &panels);
const std::vector<operators::DataField> &the_panel_cell_declaration();

//   The calls of this window's shell that are not about one panel's own content: the two switch readings, the play
//   reading, the language, and the divider between two panes.
void register_the_panel_calls();

}
}
