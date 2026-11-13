#include "gui/interface_operators.h"

#include "gui/interface_support.h"

namespace mmdm {
namespace gui {

void register_the_interface_operators() {
    register_the_window_calls();
    register_the_structure_calls();
    register_the_time_calls();
    register_the_viewport_calls();
}

}
}
