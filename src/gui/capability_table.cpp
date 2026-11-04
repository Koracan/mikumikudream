#include "gui/capability_table.h"

namespace mmdm {
namespace gui {

const char *capability_trigger_name(CapabilityTrigger trigger) {
    switch (trigger) {
    case CapabilityTrigger::MenuRow:
        return "menu_row";
    case CapabilityTrigger::InputOperator:
        return "input_operator";
    case CapabilityTrigger::WindowCell:
        return "window_cell";
    }
    return "menu_row";
}

const std::vector<CapabilityRow> &capability_table() {
    static const std::vector<CapabilityRow> table =
        {
            {"file.new_project", "new_project", CapabilityTrigger::MenuRow, "mmdm_action_new_project",
             "the File menu's new-project row clears the session, the undo stack and the selection: new_project is that whole step and nothing else"},
            {"file.import_pmx", "add_model", CapabilityTrigger::MenuRow, "mmdm_action_import_pmx",
             "the File menu's import-PMX row asks for one .pmx and appends that model to the pool and makes it the current one: nothing is removed, reordered or swapped, an empty project (0 model instances) gains its first model through the same append, and that row opens a session only when there is none (inside the built-in script it runs) - add_model is the append"},
            {"file.import_vmd", "open_motion", CapabilityTrigger::MenuRow, "mmdm_action_import_vmd",
             "the File menu's import-VMD row asks for one .vmd and puts that motion into the model this scene is on: open_motion takes exactly that path and installs exactly those bone and morph keys, and the camera keys the file carries are left out and counted (a camera track belongs to the scene and has its own door, open_camera)"},
            {"file.open_project", "open_project", CapabilityTrigger::MenuRow, "mmdm_action_open_project",
             "the File menu's open-project row reads one project file into the session: open_project takes that path and reads that project"},
            {"file.save_project", "save_project", CapabilityTrigger::MenuRow, "mmdm_action_save_project",
             "the File menu's save row (and the save branch of the close-the-window flow) writes the session into its project file: save_project is that write, including the path it asks for only when the session has no landing place yet"},
            {"file.export_baked_vmd", "export_baked_vmd", CapabilityTrigger::MenuRow, "mmdm_action_export_baked_vmd",
             "the File menu's export row bakes the motion of the current model into a VMD: export_baked_vmd names that one model, the product carries no camera key (the scene's track has its own door), and the file it writes is the one the command line writes byte for byte"},
            {"edit.keypose", "keypose", CapabilityTrigger::MenuRow, "mmdm_action_keypose",
             "the Edit menu's key row writes what the selection holds at the frame the window is showing into a key:"
             " keypose takes the bone and the frame and writes that pose as a key, and with the scene camera selected the"
             " same Return lands one camera key of the scene's own track through camera_set_key (the whole key: look-at,"
             " angle, distance, field of view, perspective; a key at that frame is replaced whole, the six curves are"
             " VMD's linear ones, and one Return is one undo entry)"},
            {"edit.undo", "undo", CapabilityTrigger::MenuRow, "mmdm_action_undo",
             "the Edit menu's undo row steps the session's undo stack back one step: undo steps that same stack back one step"},
            {"edit.redo", "redo", CapabilityTrigger::MenuRow, "mmdm_action_redo",
             "the Edit menu's redo row steps the session's undo stack forward one step: redo steps that same stack forward one step"},
            {"edit.undo_keys", "undo", CapabilityTrigger::InputOperator, "window_key",
             "control+z and control+shift+z reach the undo and redo rows through the keymap this window reads, and an empty stack is answered by name instead of silently: the key entry runs that same row"},
            {"edit.build_controllers", "build_controllers", CapabilityTrigger::MenuRow, "mmdm_action_build_controllers",
             "the Edit menu's generate-controllers row builds the IK controllers of the current model's arms and puts their constraints into the session, so the grab-a-controller gesture has a chain to drive: build_controllers is that step, and it refuses by name while the graph this session holds is not the one this action produces"},
            {"structure.row", "select_row", CapabilityTrigger::InputOperator, "structure_row", "clicking a bone, morph or model row in the structure view selects what that row stands for: select_row takes the row's identity (not its visible position) and runs the same session selection, so a fold, a filter or a scroll cannot change which row a click lands on; a row of another model first makes that model the current one (a plain click switches and then selects, a model row just switches), while Ctrl and Shift across models are refused by name and move neither the selection nor the current model"},
            {"structure.menu_delete_model", "delete_model", CapabilityTrigger::InputOperator, "structure_menu",
             "right-clicking a model row in the structure view opens that row's menu and choosing its delete item takes"
             " that one model out of the scene, together with its motion, its morph weights and its constraint graph, as"
             " one undo entry: the item is the session's delete_model, the right button lands the row through the"
             " widget's own default first, and a menu item acts on the row under the mouse only"},
            {"structure.menu_attach_view", "attach_view", CapabilityTrigger::InputOperator, "structure_menu",
             "right-clicking the camera row in the structure view opens that row's menu and choosing its attach item is"
             " the same attach_view the View menu row runs: the item's tick and disabled state read the same session"
             " cell that menu row reads, so the two never disagree"},
            {"structure.group_row", "structure_row", CapabilityTrigger::InputOperator, "structure_row",
             "clicking a group row in the structure view only expands or collapses it and leaves the selection alone: folding is the widget's own business and this one entry is the whole step"},
            {"structure.delete_key", "structure_key", CapabilityTrigger::InputOperator, "structure_key",
             "the delete key typed at the structure view deletes nothing, because that view only selects: this one entry is the whole step and it touches not one key of the motion"},
            {"time_view.scrub", "set_frame", CapabilityTrigger::InputOperator, "time_frame",
             "the frame box of the time view takes a whole frame number and moves the session's cursor onto it, and a text that is not one is refused by name with the text quoted: set_frame moves that same cursor and brings the world to that frame (a frame the cache answers leaves the world where it stands)"},
            {"time_view.key_click", "select_key", CapabilityTrigger::InputOperator, "time_cell",
             "clicking a diamond in the time view selects that one key and moves the cursor onto its frame: select_key takes the row's identity and the frame and does exactly that (an aggregate row, the model row and the display-frame groups, selects no key: it moves the cursor and brings the world with it)"},
            {"time_view.key_delete", "delete_key", CapabilityTrigger::InputOperator, "time_key",
             "the delete key in the time view deletes the key that is selected and nothing else: delete_key deletes exactly that one key (a bone key through motion_delete_key, a morph key through motion_restore_morph_record, a camera key through motion_delete_camera_key) and leaves one undo step"},
            {"time_view.zoom_scroll_filter", "time_display", CapabilityTrigger::InputOperator, "time_display",
             "zooming, scrolling and the row filter change only what the time view shows: this one entry sets those cells and writes neither an undo entry nor a byte of the project file"},
            {"time_view.step", "step_frame", CapabilityTrigger::MenuRow, "mmdm_action_step_forward_one",
             "the View menu's frame rows move the cursor by a relative number of frames, clamp at the first and the last frame and bring the world to the frame they land on: step_frame is that relative step, and the keyboard walks the same one"},
            {"time_view.step_keys", "step_frame", CapabilityTrigger::InputOperator, "window_key",
             "the arrow keys and page up / page down reach the frame rows through the keymap this window reads: the key entry runs that same row, so one table decides what a key and a menu item do"},
            {"time_view.play_pause", "play_pause", CapabilityTrigger::MenuRow, "mmdm_action_play_pause",
             "the View menu's play row starts or stops the playback: while it runs the cursor walks one frame per beat and a write into a key is refused by name; play_pause is that switch, it changes nothing in the edit data and so it is not an undo entry"},
            {"viewport.click", "pick", CapabilityTrigger::InputOperator, "view_mouse",
             "a left click on a pixel of the viewport selects the bone under it, and a click that hits no bone clears the selection: pick takes that pixel pair and does exactly that"},
            {"viewport.drag_handle", "motion_set_key", CapabilityTrigger::InputOperator, "gizmo_mouse",
             "dragging a translate or rotate handle onto a bone writes that bone's transform at that frame: the drag is input, and the write it produces on release is motion_set_key"},
            {"viewport.grab_handle", "ik_takeover", CapabilityTrigger::InputOperator, "gizmo_mouse", "dragging a grab handle on a controller keys that controller at that frame - that key is the whole record of 'this frame is IK driven', and ik_takeover is the operator that makes sure it exists"},
            {"properties.pose_field", "edit_pose", CapabilityTrigger::InputOperator, "properties_field",
             "typing into a pose field of the properties panel previews that one component of the selected bone through the same gesture override a drag holds, and the commit writes exactly one key: edit_pose takes the component and the value and sets it"},
            {"properties.camera_field", "edit_camera", CapabilityTrigger::InputOperator, "properties_field",
             "typing into one of the scene camera's number fields of the properties panel holds that number as the"
             " gesture candidate and the picture's framing follows it, and the Enter writes this frame's whole camera"
             " key through the same writer the Return uses (one key, one undo entry): edit_camera takes the component,"
             " the value in the data layer's own language and its phase, and the panel is where degrees and a positive"
             " distance are converted"},
            {"properties.camera_perspective", "edit_camera", CapabilityTrigger::InputOperator, "properties_field",
             "clicking the perspective cell of the properties panel writes this frame's whole camera key with that flag"
             " flipped, through the same writer the Return uses and as one undo entry: the same edit_camera, with the"
             " switch component and its new state"},
            {"view.orbit_camera", "move_view", CapabilityTrigger::InputOperator, "view_mouse",
             "dragging with the middle button over the viewport turns the camera the view is looking through around its pivot - the editor camera, or while the view is attached the scene camera, where the turn is held as a candidate and Return lands it: move_view takes the orbit gesture and the pixel delta that drag produced"},
            {"view.pan_camera", "move_view", CapabilityTrigger::InputOperator, "view_mouse",
             "shift-dragging with the middle button over the viewport slides the pivot - the editor camera's pivot, or while the view is attached the scene camera's look-at: the same move_view row, with the pan gesture"},
            {"view.zoom_camera", "move_view", CapabilityTrigger::InputOperator, "view_mouse",
             "scrolling the wheel over the viewport dollies the camera the view is looking through - the editor camera's distance, or while the view is attached the scene camera's distance: the same move_view row, with the zoom gesture and the notch count"},
            {"view.attach_view", "attach_view", CapabilityTrigger::MenuRow, "mmdm_action_view_attach",
             "the View menu's attach row makes the viewport look through the scene camera's framing of this frame, and the mouse gestures then write that camera (holding a candidate until Return lands one camera key); turning it off hands the framing back to the editor camera without a jump. attach_view is that cell, it changes a way of looking and the target of those gestures, not the edit data, and the row's tick is read from the same cell"},
            {"view.switch_viewport", "switch_panel", CapabilityTrigger::MenuRow, "mmdm_action_view_viewport",
             "the View menu's viewport row shows or hides the viewport: switch_panel takes the cell's name as its panel parameter and the target the row read off that same cell, and viewport is that one"},
            {"view.switch_time_view", "switch_panel", CapabilityTrigger::MenuRow, "mmdm_action_view_timeline",
             "the View menu's time view row shows or hides the time view: the same switch_panel row, with the panel cell the session keeps for it"},
            {"view.switch_panels", "switch_panel", CapabilityTrigger::MenuRow, "mmdm_action_view_panels",
             "the View menu's panels row shows or hides the structure view and the properties docks: the same switch_panel row, with the panels cell"},
            {"view.switch_console", "switch_panel", CapabilityTrigger::MenuRow, "mmdm_action_view_console",
             "the View menu's console row shows or hides the Python console dock: the same switch_panel row, with the console cell"},
            {"view.export_preview", "set_preview", CapabilityTrigger::MenuRow, "mmdm_action_view_preview_export",
             "the View menu's export-preview row puts the session in the export preview: set_preview takes the preview's name, and export is that one"},
            {"view.real_time_preview", "set_preview", CapabilityTrigger::MenuRow, "mmdm_action_view_preview_real_time",
             "the View menu's real-time-preview row puts the session in the real-time preview: the same set_preview row, with the other name"},
            {"view.switch_physics", "switch_physics", CapabilityTrigger::MenuRow,
             "mmdm_action_view_physics", "the View menu's physics row puts the session's physics profile where the flipped switch says: switch_physics switches that profile in place, and the models, their motions, their identities, the scene order, the undo stack and the selection stay exactly as they were"},
            {"view.reset_physics", "reset_physics", CapabilityTrigger::MenuRow, "mmdm_action_view_reset_physics",
             "the View menu's reset-physics row discards the physics world's history and reseeds it on the frame the session stands on: reset_physics is that reset"},
            {"view.gizmo_switch", "render_display", CapabilityTrigger::MenuRow, "mmdm_action_view_gizmo",
             "the handles over the selected bone can be switched on and off for the viewport, and the menu row is ticked from that same cell: render_display takes that switch, and it changes what is drawn, not the edit data"},
            {"view.grid_switch", "render_display", CapabilityTrigger::MenuRow, "mmdm_action_view_grid",
             "the world grid can be switched on and off for the viewport, and the menu row is ticked from that same cell: the same render_display row, with the grid switch"},
            {"view.axes_switch", "render_display", CapabilityTrigger::MenuRow, "mmdm_action_view_axes",
             "the three world axes can be switched on and off for the viewport, and the menu row is ticked from that same cell: the same render_display row, with the axes switch"},
            {"view.overlay", "render_display", CapabilityTrigger::MenuRow, "mmdm_action_view_bones",
             "the overlay layer - the selected model's bone markers (one per bone, a circle for a bone that cannot translate and a square for one that can, a line to each child and the IK bone's gap filled) together with the scene camera's gizmo (the frustum at its eye and the gaze dot at its look-at), drawn by the gpu renderer - can be switched on and off for the viewport and is off unless somebody names it: the same render_display row, with the fourth display switch"},
            {"ui.switch_language", "set_language", CapabilityTrigger::WindowCell, "mmdm_statusbar_language",
             "clicking the language cell in the status bar puts the window into the other language and redraws its titles, menus and panels in place: set_language takes the language's code"},
    };
    return table;
}

}
}
