#pragma once

#include "operators/operator.h"
#include "session/view.h"

#include <string>
#include <vector>

namespace mmdm {
namespace gui {

//   The calls of this window's shell that are not about one panel's own content: the two switch readings, the play
//   reading, the language, and the divider between two panes.
void register_the_panel_calls();

}
}
