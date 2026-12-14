#include "gui/key_widgets.h"

namespace mmdm {
namespace gui {

const std::vector<KeyWidget> &key_widgets() {
    static const std::vector<KeyWidget> keys = {
        {"mmdm_menubar", "menu bar"},
        {"mmdm_menu_file", "File menu"},
        {"mmdm_menu_edit", "Edit menu"},
        {"mmdm_menu_view", "View menu"},
        {"mmdm_menu_playback", "Playback menu"},
        {"mmdm_menu_help", "Help menu"},
        {"mmdm_central", "central area"},
        {"mmdm_viewport", "viewport placeholder"},
        {"mmdm_time_view", "time view (frame box / time / play / grid)"},
        {"mmdm_time_view_grid", "time view content: the frame columns and the diamonds"},
        {"mmdm_time_view_frame", "time view: the frame number box"},
        {"mmdm_time_view_play", "time view: the play / pause button"},
        {"mmdm_time_view_vscroll", "time view: the bar that scrolls the rows"},
        {"mmdm_time_view_hscroll", "time view: the bar that scrolls the frame columns"},
        {"mmdm_dock_structure", "panel: structure view (dock)"},
        {"mmdm_structure_tree", "panel content: the structure view tree"},
        {"mmdm_dock_properties", "panel: properties (dock)"},
        {"mmdm_properties_body", "panel content: the properties body"},
        {"mmdm_properties_scrollbar", "panel content: the bar that scrolls the properties body"},
        {"mmdm_curve_page", "panel content: the interpolation curve of the main selected key"},
        {"mmdm_curve_plot", "panel content: that key's curve drawn as a bezier (the four numbers as a plot)"},
        {"mmdm_statusbar", "status bar"},
        {"mmdm_dock_console", "panel: Python console (hidden by default)"},
        {"mmdm_console_output", "panel content: the console output"},
        {"mmdm_dock_help", "panel: help page (hidden by default)"},
    };
    return keys;
}

}
}
