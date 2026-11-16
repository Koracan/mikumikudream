#include "gui_next/interface_operators.h"

#include "gui_next/action_table.h"
#include "gui_next/interface_dialogs.h"
#include "gui_next/interface_help.h"
#include "gui_next/interface_panels.h"
#include "gui_next/interface_properties.h"
#include "gui_next/interface_support.h"
#include "gui_next/keymap.h"

namespace mmdm {
namespace gui {

void register_the_interface_operators() {
    register_the_window_calls();
    register_the_structure_calls();
    register_the_time_calls();
    register_the_viewport_calls();
    register_the_properties_calls();
    register_the_panel_calls();
    register_the_help_calls();
    register_the_dialog_calls();
    register_the_keymap_calls();
    register_the_actions_calls();
}

}
}
