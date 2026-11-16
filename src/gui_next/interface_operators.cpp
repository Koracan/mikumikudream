#include "gui_next/interface_operators.h"

#include "gui_next/interface_properties.h"
#include "gui_next/interface_support.h"

namespace mmdm {
namespace gui {

void register_the_interface_operators() {
    register_the_window_calls();
    register_the_structure_calls();
    register_the_time_calls();
    register_the_viewport_calls();
    register_the_properties_calls();
}

}
}
