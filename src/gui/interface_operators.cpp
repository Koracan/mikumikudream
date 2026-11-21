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

void register_interface_operators() {
    register_window_calls();
    register_structure_calls();
    register_time_calls();
    register_viewport_calls();
    register_properties_calls();
    register_panel_calls();
    register_help_calls();
    register_dialog_calls();
    register_keymap_calls();
    register_actions_calls();
}

}
}
