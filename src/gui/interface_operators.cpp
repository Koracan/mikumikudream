#include "gui/interface_operators.h"

#include "gui/action_table.h"
#include "gui/interface_dialogs.h"
#include "gui/interface_help.h"
#include "gui/interface_panels.h"
#include "gui/interface_properties.h"
#include "gui/interface_support.h"
#include "gui/keymap.h"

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
