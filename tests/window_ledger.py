#!/usr/bin/env python3
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
MODULES = os.path.join(HERE, "modules")
sys.path.insert(0, ROOT)
from tools.package_docs import package_names  # noqa: E402


# 一次窗口调用算一次进程启动；worker 在 spawn 处数真实 launch，超预算即作废该模块的结论。
WINDOW_COLD_START_BUDGETS = {
    "test_169_the_render_device_is_a_cell": (2, "TWO launches: one offscreen window (what a window with no graphics"
        " device is born drawing with) and one real window (a session with the fixture's model, one choice written,"
        " the three pictures drawn from that session and one name the build does not carry). The whole string runs in"
        " the real window because the cell, the state that reads it back and the picture the call draws belong to one"
        " view; the offscreen launch is the only way to ask what a window with no device is born drawing with, and no"
        " real platform hands out such a window. The windowless arm runs beside them and opens no window. Two launches"
        " in one run (measured 2026-12-01); the number is the bound"),
    "test_171_the_part_colours_ride_with_the_picture": (1, "ONE launch carries the whole string (a session with the"
        " fixture's model and motion, the camera the two patches are seen from, the display switches that leave the model"
        " alone, the same call twice, the same call without the parameter, and the two renderers the cell is judged"
        " against) because the pictures, the table the answer carries and the renderer that refuses it belong to one"
        " view: a second launch would be another window, another device and another table. The windowless arm runs"
        " beside it and opens no window. One launch in one run (measured 2026-11-28); the number is the bound"),
    "test_168_the_physics_configuration_box_is_one_call_per_change": (4, "three of the four arms are the same row"
        " answered three ways, and a fake that answers the dialog cannot be taken back out in one process: the row with"
        " the box's answer installed, the row with a box already up (a second box cannot be made, and the box stands on"
        " that process's own widgets), and the row on the offscreen platform, whose guard can only speak where no fake"
        " is installed. The fourth is the box itself: one launch carries the whole string it is asked about (opened on"
        " the session's cells, a length landed with a checkpoint and an undo, a drag held and landed, a drag cancelled,"
        " the reset row, and the words in both languages) because every one of them is about one session and one"
        " history, and a second launch would stand on another session. 4 launches in one run of this module (measured"
        " 2026-11-28); the number is the bound"),
    "test_11_portable_package": (37, "the whole-package acceptance drives the packaged window program"
        " (MikuMikuDream.exe, the package's name for the same program) through five blocks, and every arm starts its"
        " own process: its own data root, its own stdout and its own control port are the evidence, so one process"
        " cannot stand in for another. On top of that every whole-package judgement asks that program's own Python"
        " entry to import PySide6 and report qVersion and QLibraryInfo (check_the_bindings): the bindings are only"
        " proven by the process that ships with them, and the three judgements in this module (the real stage and the"
        " two copies of the counter-evidence arm) pay one launch each. 37 launches in one run of this module (measured"
        " 2026-11-21); the number is the bound, so an arm that starts another window has to be argued for here instead"
        " of added silently"),
    "test_16_packaged_acceptance_extended": (6, "the extended package acceptance starts its own copy of the packaged"
        " window program per arm (the class-level session that the picture and the operator answers come from, the"
        " sanitized control-port arm and the window-path arm), because the sanitized environment's data root sits next"
        " to that process's own exe copy: 6 launches in one run of this module (measured 2026-11-15)"),
    "test_17_packaged_menu_row": (3, "each answer is its own run: the packaged row with its dialog answered (and then saved a second time, so the empty path"
        " and the session's own path are the same window), the same row answered on the dev build the package is compared with, and the packaged row on the"
        " offscreen platform, which can only speak where no fake is installed. One process holds one answer, so three answers are three launches (measured"
        " 2026-11-21); the number is the bound"),
    "test_34_packaged_api_doc": (4, "the packaged API document is judged against what the packaged window"
        " program itself prints, so every arm has to ask that program again: the class-level payload plus the arms"
        " that doctor the package and ask again. 4 launches in one run of this module (measured 2026-11-15); the"
        " number is the bound"),
    "test_72_run_all_subtree": (1, "the subtree arm starts the real window program exactly once, as the process the"
        " block hands down to the run: that process is what the killed run has to collect, and the criterion reads its"
        " end by identity (its own handle) instead of starting a second window. One launch in one run (measured"
        " 2026-11-15); a second window would mean the criterion judged a process the block never opened"),
    "test_84_the_time_view_ends_at_the_max_key_frame": (1, "ONE control port carries the whole string (a session, three"
        " keys, the frame push and the doctored project file) because the right end, the scroll page and the playhead line"
        " belong to one time view, and the properties panel's second cell comes out of that same window's publish. A"
        " second launch would be another widget and another publish"),
    "test_124_dragging_a_curve_previews_then_writes": (1, "ONE control port carries the whole string (a session with"
        " the fixture's own bone keys and their file block, one camera track, two clicks into the section's channel row,"
        " five drags on the plot, four typed cells and the two undo presses) because the drag, the candidate the picture"
        " follows, the key the release lands and the history that undo walks are one window's own session: a second"
        " launch would be another panel, another plot pixel and another history"),
    "test_126_the_curve_gestures_land_one_write": (1, "ONE control port carries the whole string (a session with the"
        " fixture's own bone keys and their file block, two camera keys, twenty clicks on the section's buttons, its"
        " switch and two of its number cells, and the undo presses between them) because the four gestures write one"
        " window's own session through the same panel, and the key each one lands has to be read back with the history"
        " that undo walks: a second launch would be another selection and another history"),
    "test_123_the_curve_section_is_read_only": (1, "ONE control port carries the whole string (a session with three"
        " bone keys, the camera's two, a morph key and the doctored motion file that puts two records on one frame,"
        " two clicks on the section's own buttons, one language switch, and the turns of the wheel that scroll the"
        " panel to its end and back) because the section, the plot its publish draws and the numbers beside it belong"
        " to one window and one selection: a second launch would be another panel, another set of pixels and another"
        " scroll position"),
    "test_122_the_main_key_carries_the_curve_reading": (1, "ONE control port carries the whole string (a session"
        " with three bone keys, the camera's two, a morph key and the doctored motion file that puts two records on one"
        " frame) because the main key, the curve reading and the properties panel's four numbers are one window's own"
        " publish: a second launch would be another selection and another publish, and the readings would no longer be"
        " about one click"),
    "test_102_a_drag_follows_the_pointer": (1, "ONE launch carries the whole question: the g key, the six"
        " hover moves and the escape are all presses and moves on the same viewport item of the same window, and the"
        " bone dumps before, during and after them are that window's own publish. A second window would be another"
        " item and another picture, so the three dumps would not be about one drag"),
    "test_140_the_axis_key_goes_back_to_the_drag_start": (1, "ONE launch carries the whole question: the two g"
        " drags, the left press that stages the first one, the x and y that go back to the drag's start, and the escape"
        " that drops everything are presses, moves and keys on the same viewport item of the same window, and the poses"
        " read in between are that window's own properties answer. A second window would be another selection and"
        " another history, so the poses would not be about one drag"),
    "test_100_the_visibility_sweep_turns_sixteen_names": (1, "one launch of the window program prints the --api-json"
        " export the package documents are rendered from, and that export is the only place the question (which names"
        " are visible, and what the two documents hold) is answered; the calls arm runs on a host with no window and"
        " pays no window at all"),
    "test_99_the_two_switches_name_their_target": (1, "one control port carries every gesture: a session, a model,"
        " the two doors' own answers, ctrl+P, one click on the time view's play button and the View menu's two rows. Each"
        " gesture is its own request, because the window publishes when a request ends and a row hands the tick that"
        " publish gave it. The button's geometry, the menu row and the playback cell belong to one window's publish, so a"
        " second launch would be another publish and another click on another button"),
    "test_97_the_three_edit_doors_hold_candidates": (1, "one control port carries the window arm (a session, a typing"
        " into a property cell and two Returns) because the cell, the candidate and the publish their numbers land on"
        " belong to one window: a second launch would be another scene with another focus. The module's operator arms"
        " run on a host with no window, so this one launch is the whole window budget"),
    "test_89_the_return_key_closes_the_box": (1, "one control port carries the whole string (a session, a key, three"
        " presses and one click into a cell) because the frame box, that cell and the publish their numbers land on"
        " belong to one window: a second launch would be another scene with another focus"),
    "test_91_the_covered_operator_names_are_gone": (2, "the table under test is the window program's own --api-json"
        " (the only place the interface layer's names appear at all), and the unknown-name arm has to ask that same"
        " program's Python entry: two launches, one per question, because a name the table does not carry can only be"
        " judged by the front end that would have carried it"),
    "test_81_the_max_key_frame_is_the_last_key": (1, "the playback arm: ONE real-display control port carries the whole"
        " string (a session, two keys, the play command and eight beats) because the beat that has to stop at the last"
        " key is that window's own clock, and the frame it stops on is that window's own viewport batch. A second"
        " launch would be another clock and another session. Every other arm (the readings, the saved file, the old"
        " file and the key-count comparison) runs on a host with no window, which costs no window at all"),
    "test_105_the_two_readers_read_one_catalog": (1, "one control port carries both languages: the window's own reader"
        " is asked through the rows its capability table publishes and the words its own Actions carry, and the Python"
        " reader runs in the same process beside it, so one window answers for both readers. A second launch would"
        " resolve another catalog and another language, and the comparison would stop being about one file"),
    "test_106_the_menu_row_asks_through_the_dialog_helper": (3, "each arm is a different answer in its own run: a fake"
        " that answers a number, a fake that dismisses the box, and the product's own offscreen guard, which can only"
        " speak where no fake is installed. One process cannot hold the guard and a fake at once, and a dismissal's"
        " reading is the session before and after the same row, so the three answers are three launches (measured"
        " 2026-11-22)"),
    "test_107_the_import_and_open_rows_hand_over_the_chosen_path": (7, "three rows are judged, and each one needs a run"
        " that answers its box and another that dismisses it: a dismissal's reading is the session before and after the"
        " same row, and one process holds one answer. The product's own offscreen guard can only speak where no fake is"
        " installed, so it is one more launch beside the three answered and the three dismissed ones (measured"
        " 2026-11-22); the number is the bound"),
    "test_109_the_save_and_export_rows_ask_the_dialog_helper": (6, "each arm is a different answer to one save"
        " dialog, and a fake that answers cannot be installed twice in one process: the save row answered (it then"
        " saves a second time, and after a new project a third time to a named answer, so that the empty path, the"
        " session's own path and a named text name are the same window), the save row"
        " dismissed, the save row with no fake on the offscreen platform, and the same three answers for the export"
        " row, whose answered arm seeds a scene the bake can walk before it triggers the row a second time. A"
        " dismissal's reading is the session before and after the same row, so six answers are six launches (measured"
        " 2026-11-21)"),
    "test_108_the_quit_row_asks_before_it_closes": (5, "each answer is its own run of the same row and its own session:"
        " the seam's driver runs the row once on the session with nothing unsaved, and the probe then makes that session"
        " unsaved and runs the row again, so one launch cannot carry two answers (save, discard, cancel, dismissed,"
        " offscreen). 5 launches in one run of this module (measured 2026-11-22); the number is the bound"),
    "test_110_the_file_rows_are_actions_the_scene_writes": (1, "one control port carries the whole question: the two"
        " languages, the words the scene's own rows and menu carry, the combinations the keymap gave them and the"
        " new-project row's landing are all cells of one window's tree, and a second launch would be another scene that"
        " read another catalog and another keymap (measured 2026-11-22); the number is the bound"),
    "test_113_the_view_rows_are_the_scene_writes": (1, "one control port carries the whole question: the nineteen"
        " rows' words in both languages, the cells their ticks follow (every one of them moved by a click and again by"
        " an operator), the two previews' one choice, the four steps' frames and the keys that reach those same rows are"
        " all cells of one window's tree and one session, and a second launch would be another scene that read another"
        " catalog and stood on another cursor (measured 2026-11-21); the number is the bound"),
    "test_112_the_edit_and_help_rows_are_the_scene_writes": (1, "one control port carries the whole question: the six"
        " rows' words in both languages, the history the two rows move, the keys that reach those same rows, the keypose"
        " row's keys, the two help pages and the start-frame row's dialog are all cells of one window's tree and one"
        " session, and a second launch would be another scene that read another catalog and stood on another history"
        " (measured 2026-11-21); the number is the bound"),
    "test_114_the_keys_reach_the_rows": (1, "one control port carries the whole question: the greyed rows of a"
        " session with no history, the combinations and the session each of them moves, and the row deliberately renamed"
        " so that its key has no target left are all cells of one window's tree; a second launch would be another scene"
        " with another history and another keymap"),
    "test_147_the_clipboard_carries_one_motion_key": (1, "one control port carries the whole question: the scene"
        " the keys stand on, the four clipboard scripts' own lines, the values the pastes land, the two models the"
        " cross-model refusal names and the driven link the precheck and the write gate both refuse are all cells of"
        " one window's session, its history and its clipboard; a second launch would be another clipboard (it is that"
        " session's own, never on disk) and another history to step back through"),
    "test_115_the_camera_rows_menu_attaches_the_view": (1, "one control port carries the whole question: the"
        " camera row's menu in both languages, the item it holds and the cell choosing it turns, and the bone and"
        " model rows' menus that must not carry it are all cells of one window's structure view and one session, and"
        " a second launch would be another view and another selection (measured 2026-11-22); the number is the"
        " bound"),
    "test_116_the_close_button_asks_before_it_closes": (5, "each answer is its own run of the same window: a session"
        " with nothing unsaved, the three answers to the question, and the product's own offscreen guard, which can only"
        " speak where no fake is installed. A session is unsaved once per process and the question is answered once in"
        " it, so five answers are five launches; the number is the bound"),
    "test_135_the_elided_sentence_and_the_expand_key": (1, "one control port carries the whole question: the"
        " elided row, the key a click opens it with, the rows that make way, the second row that takes the place of"
        " the first and the informational row's own clock are all rows of one live stack, and a second launch would"
        " be another stack with another set of rows and another clock (one launch; the number is the bound)"),
    "test_136_the_stack_keeps_three_on_the_screen": (1, "one control port carries the whole question: the four"
        " sentences and the two duplicates, the click that frees a place and the informational row's own clock that"
        " frees another are all rows of one live stack, and a second launch would be another stack with another set"
        " of rows and another clock (one launch; the number is the bound)"),
    "test_137_the_export_gets_its_popup": (1, "one control port carries the whole question: the menu row that starts"
        " the export, the popup's numbers while the bake runs, the click and the key the modal popup has to keep out of"
        " the main window, the cancel, the successful and failing ends, and the reading a script gets back are all cells"
        " of one live scene and one session. A second launch would be another scene, another session and another stack"
        " of sentences, so it cannot stand in for this one (one launch; the number is the bound)"),
    "test_133_a_sentence_is_a_toast": (1, "one control port carries the whole question: the sentence the script says"
        " and the reading it reads back are one live scene's own rows, the row that leaves on the window's clock and the"
        " row that is clicked away are rows of that same scene, and the two borders are attributes of the items it drew."
        " A second launch would be another stack with another set of rows. The no-window arm runs that program's own"
        " Python entry on a host with no window, so it starts no window at all (one launch; the number is the bound)"),
    "test_138_the_port_serves_beside_a_dialog": (1, "ONE launch carries both halves: the box is raised on that"
        " window and the request that answers beside it is served by that same window's own turn, so a second launch"
        " would be another window with another dialog stack (one launch; the number is the bound)"),
    "test_134_the_port_cell_carries_the_number": (2, "two launches, one per port state: the open arm reads the cell"
        " over that window's own control port (the handle and the label the scene drew are that process's own), and the"
        " closed arm has no port to enter at all, so its script runs inside the window process on the data root whose"
        " preference says off. One process holds one port state, so the two answers are two launches (measured"
        " 2026-11-22); the no-window arm runs that program's own Python entry on a host with no window and costs no"
        " window"),
    "test_132_the_first_scope_is_a_step": (1, "one control port carries the whole question: the born aspect, the"
        " one step new_project lands and both directions of the cursor are read off the same live scene. A second"
        " launch would be another session born with another document (one launch; the number is the bound)"),
    "test_128_the_pmm_asks_before_it_replaces": (1, "one control port carries the whole question: five answers to"
        " the same question, each one a click on the plugin's row in the same live scene, and what each answer"
        " left behind is read off that scene and that window's status line. A second launch would be another"
        " scene whose history the next answer would have to inherit (one launch; the number is the bound)"),
    "test_127_the_pmm_says_what_it_left_out": (1, "one control port carries the whole question: three imports in"
        " the same live scene, each one a click on the plugin's row and each answer read off that window's own"
        " status line, which is only published when a command scope closes. A second launch would be another"
        " scene with another status line (one launch; the number is the bound)"),
    "test_124_the_pmm_row_imports_from_the_file_menu": (1, "one control port carries the whole question: the File"
        " menu's order, the row's text in the two languages the arm switches through, the caption key the click asks"
        " with and the session that click leaves are all cells of one live scene. A second launch would be another"
        " data root with another copy of the plugin and another menu (one launch; the number is the bound)"),
    "test_121_a_camera_key_previews_its_candidate_curve": (1, "one control port carries the whole question: the"
        " camera keys the arm writes, the candidate the window's own internal call puts into the view, the framing"
        " readings on either side of the section, the held framing that outranks it and the edit identity and undo depth"
        " around them are all cells of one live scene, and a second launch would be another scene whose history and"
        " candidate the next reading would inherit (one launch; the number is the bound)"),
    "test_130_the_plugins_reach_the_package": (2, "two launches, one per data root the packaged window has to read from:"
        " the package's own root beside its exe, and the user-mode root (which is another directory, so the plugin"
        " beside the exe is the only one it can load). One process holds one of those roots, so the two answers are two"
        " launches; the number is the bound"),
    "test_120_a_bone_key_previews_its_candidate_curve": (1, "one control port carries the whole question: the keys the"
        " arm writes, the candidate the window's own internal call puts into the view, the pose readings on either side of"
        " the section and the edit identity and undo depth around them are all cells of one live scene, and a second"
        " launch would be another scene whose history the next reading would inherit (one launch; the number is the bound)"),
    "test_144_the_ik_switch_is_a_cell": (1, "ONE control port carries the whole string (one model, the wrist's row,"
        " the box's own pixels from that window's publish, the two clicks that write the frame and put it back, and the"
        " third selection whose bone switches nothing) because the box, the reading that fills it and the record each"
        " click writes are one window's own session and one panel: a second launch would be another panel, another row"
        " and another session"),
    "test_142_a_script_that_fails_lands_nothing": (1, "ONE control port carries every arm that needs a window: a"
        " console line (mmdm.ui.console) answers only where a window stands, and the window's own run has to be judged"
        " against the command line's on the same failing script. A second launch would be another session whose reading"
        " the next arm would inherit, so one window serves the whole module (one launch; the number is the bound)"),
    "test_150_the_editor_sees_a_bone": (1, "ONE control port carries the whole string (one model, two controller keys,"
        " the typing into the panel's cells, the returns that land them, the escape and the frame change that drop the"
        " candidate, one click into a curve cell, one drag of the plot's handle, the time view's delete with its undo,"
        " and the two selections the panel's sentence and the viewport's marker are read on) because the panel, its"
        " curve section, the selection and the history are one window's own session: a second launch would be another"
        " panel, another plot pixel, another selection and another history"),
    "test_155_two_root_bones_take_one_gesture": (2, "one launch per gesture: the arm that drags both root bones and"
        " the arm that drags one of them are two selections of two different shapes, and a key write lands in the"
        " session that holds it, so one window cannot answer both (2 launches)"),
    "test_165_the_cell_in_the_window": (1, "ONE control port carries the whole string (two models, the prop's root"
        " bone, the one line the panel keeps of that edge, the menu row that greys and says why, the bind, the unbind and"
        " the delete with the undo and redo between them, and the deletion of the target model) because the line, the"
        " menu row's two cells and the history undo walks are one window's own panel and one session: a second launch"
        " would be another panel, another selection and another history. The dialog itself is a Qt box that the offscreen"
        " platform never shows, so what it would decide is imported as its pure plan and the row's one offscreen refusal"
        " is the only dialog road this launch pays for; the windowless arm runs the command-line program beside it"
        " (mmdm.exe, not the window program), which opens no window at all (1 launch, measured 2026-11-27)"),
    "test_164_the_drag_and_the_key_land_in_the_parent_space": (1, "ONE control port carries the whole string (six"
        " scenes built, bound, dragged and keyed inside one window: the loose bone's drag and its key, the same bone"
        " hung on a turned parent bone, the same scene with one binding elsewhere, the controller hung on that parent,"
        " and the two halves of a leg chain whose goal is a bone - hung and not hung - made the goal of the pose the"
        " frame shows), because a drag is one window's own hand - the pixel g stands on, the hover moves it lives on,"
        " the candidate the picture follows and the key Return lands are one viewport, one camera and one session"
        " (1 launch, measured 2026-11-27)"),
    "test_172_select_all_keys_reads_the_rows_the_filter_shows": (1, "ONE control port carries the whole string (a"
        " session with one model and three keys on two bones, the structure selection that marks one row, a click on"
        " each of the time view's three filter cells, and ctrl+a after each), because the rows the time view shows,"
        " the keys those rows hold and the selection they land in are one window's own filter, one session and one"
        " key entry: a second launch would be another scene with another selection and another set of rows"),
}

WINDOWLESS_HOST_MODULES = {}

WINDOW_HOST_CLASSES = {
    "window-run": "what it judges is a window, a live widget, pixels, a screenshot, a menu, a modal, geometry or RHI - or the object under test is the window program itself",
}

WINDOW_HOST_REASONS = {
    "test_169_the_render_device_is_a_cell": "[window-run] what it judges is the renderer a window's own run is born"
        " drawing with and the picture that window's session draws on request: the gpu renderer exists only in the"
        " build that links the interface layer, and its offscreen device belongs to that window's process, which is"
        " the thing that makes one renderer draw a material where the other draws a grey model. A host with no window"
        " carries no gpu cell at all, so the arm that writes one and reads the picture back can only stand on the"
        " window host; the windowless arm runs beside it in the same module",
    "test_171_the_part_colours_ride_with_the_picture": "[window-run] what it judges is a picture the gpu renderer"
        " draws with a colour per material segment, read back pixel by pixel against the table the same answer carries:"
        " the gpu renderer exists only in the build that links the interface layer, and its offscreen device belongs to"
        " a window's process, so the arm that asks for a coloured picture and reads its pixels can only stand on the"
        " window host. The arms that judge the refusals run beside it on a host with no window",
    "test_168_the_physics_configuration_box_is_one_call_per_change": "[window-run] what it judges is a window's own"
        " box: the row it is opened from is that scene's Action, found by its object name and triggered as a click"
        " does; the document it writes is that window's session, and the picture the drag moves is that session's world,"
        " rebuilt under the candidate the drag holds; and the box itself stands on the QApplication that window made,"
        " which is the only one a host with no window does not have. A host with no window has no scene, no row, no"
        " session and no QApplication, so this row stays on the window host and pays for its four launches",
    "test_144_the_ik_switch_is_a_cell": "[window-run] what it judges is a row of cells of a window's own properties"
        " panel: their pixels come from that window's publish, the click is a press and a release into its item tree, and"
        " the fill it is compared against is that scene's own binding of the panel's state. The write is the window's own"
        " script, which runs where that window runs, so a host with no window has no panel, no cell, no pointer delivery"
        " and no script, and this row stays on the window host and pays for its one launch",
    "test_91_the_covered_operator_names_are_gone": "[window-run] the names it judges are the window program's own: the"
        " interface layer registers them, so the table that can still carry one is that program's --api-json, and the"
        " refusal a removed name earns is that program's Python entry. A host with no window carries neither, so this"
        " row stays on the window host and pays for its two launches",
    "test_100_the_visibility_sweep_turns_sixteen_names": "[window-run] the table it judges is the window program's"
        " own --api-json, and the two documents are rendered from that same export: a host with no window registers"
        " fewer names and none of the widget doors, so it cannot stand in for the table this row is about. One launch"
        " pays for it; the seven doors' calls run on a host with no window",
    "test_124_dragging_a_curve_previews_then_writes": "[window-run] what it judges is a window's own hand on its own"
        " panel: the plot's handles are pixels that window published, the drag is a press-move-release into its item"
        " tree, the candidate changes the pose and the framing that same window's properties answer reads, and the key"
        " the release writes and the history undo walks are that process's session. A host with no window has no plot,"
        " no pointer delivery and no history, so this row stays on the window host and pays for its one launch",
    "test_126_the_curve_gestures_land_one_write": "[window-run] what it judges is a window's own hand on its own"
        " panel: the Linear, Copy, Paste and step controls are items of that scene clicked at the pixels its publish"
        " gives, the All switch is that panel's own cell, the keys they land are read off that process's session and"
        " the history undo walks is its own. A host with no window has no panel, no controls and no history, so this"
        " row stays on the window host and pays for its one launch",
    "test_123_the_curve_section_is_read_only": "[window-run] what it judges is a window's own panel: the section"
        " stands in that panel's scroll content, its plot and number cells answer with the geometry that window"
        " published, its channel buttons are clicked at those pixels, and the words it shows are that window's"
        " catalog. A host with no window has no panel, no plot and no widgets door at all, so this row stays on the"
        " window host and pays for its one launch",
    "test_122_the_main_key_carries_the_curve_reading": "[window-run] what it judges is a window's own selection:"
        " which key the last click left as the main one is the publish's own cell, the curve reading is that window's"
        " read of the key the main cell names, and the properties panel's numbers are what its publish wrote. The"
        " widgets roster is that window's tree and a host with no window has no time view, no panel and no widgets"
        " door at all, so this row stays on the window host and pays for its one launch",
    "test_102_a_drag_follows_the_pointer": "[window-run] what it judges is a window's own hand: a key that"
        " lands on the viewport, the hover moves a keyboard drag lives on (no button is held, so they reach the item"
        " only as hover events) and the escape that lets it go. A host with no window has no viewport item, no hover"
        " and no keyboard, so this row stays on the window host and pays for its one launch",
    "test_140_the_axis_key_goes_back_to_the_drag_start": "[window-run] what it judges is a window's own hand: a"
        " key that lands on the viewport item, the bare moves a keyboard drag lives on, the left press that stages the"
        " candidate and the axis keys that go back to the drag's start. A host with no window has no viewport item, no"
        " pointer delivery and no keyboard, so this row stays on the window host and pays for its one launch",
    "test_99_the_two_switches_name_their_target": "[window-run] what it judges is the window's own hand on its own"
        " rows: ctrl+P, one click on the time view's play button and the View menu's two Actions all land on rows that"
        " window builds, and the geometry they are clicked at comes from that window's publish. A host with no window"
        " has no menu rows, no button and no keyboard, and neither play_pause nor attach_view is registered there at"
        " all, so this row stays on the window host and pays for its one launch",
    "test_97_the_three_edit_doors_hold_candidates": "[window-run] one of its arms is the properties panel itself: the"
        " words a cell carries while the hand types into it, the candidate that typing holds and the key the viewport's"
        " Return lands afterwards are that window's own publish, and a host with no window has no cell, no keyboard and"
        " no viewport to press. One launch pays for that arm; the operator arms of the module run on a host with no"
        " window and cost no window at all",
    "test_89_the_return_key_closes_the_box": "[window-run] what it judges is a window's own hand: which item holds the"
        " keyboard after a Return, which words the frame box carries after the session moved, and whether one click into"
        " a property cell closes that cell the same way. A host with no window has no box, no cell and no keyboard at"
        " all, so this row stays on the window host and pays for its one launch",
    "test_84_the_time_view_ends_at_the_max_key_frame": "[window-run] what it judges is the window's own time view: its"
        " right end, the page it is scrolled to and the playhead line are read off the widget the scene built, and the"
        " properties panel's second cell is what that same window's publish shows (the widgets call walks the scene's own"
        " items and the roster's geometry). A host with no window has no time view and no panel at all, so this row stays"
        " on the window host and pays for its one launch",
    "test_11_portable_package": "[window-run] the object under test is the shipped package, and one of the things it"
        " has to show is that the window program inside it really comes up: the window path, the control port in a"
        " sanitized environment and the preference-off arm each need that process's own stdout and its own data root."
        " A host with no window cannot stand in (there is no window program there at all), so this row stays on the"
        " window host and pays for its launches",
    "test_16_packaged_acceptance_extended": "[window-run] it drives the packaged window program as an agent would: the"
        " control port it opens, the window path of the new entry name and the picture that comes back are that"
        " process's own answers. The windowless host serves the byte products, not those answers, so this row stays"
        " on the window host and pays for its launches",
    "test_17_packaged_menu_row": "[window-run] the object under test is the shipped package's own menu row: the script, the catalog and the dialog helper it"
        " asks through all come out of the package, and the row's reading is that window's session before and after it. A host with no window runs neither"
        " the row nor the dialog helper, so this row stays on the window host and pays for its three launches",
    "test_34_packaged_api_doc": "[window-run] the object it reads is the packaged window program's own payload:"
        " --api-json of that program is the independent source the document is reconciled against, and an arm that"
        " doctors the package has to ask that program again rather than trust the first answer. A host with no"
        " window has no such program to ask, so this row stays on the window host and pays for its launches",
    "test_81_the_max_key_frame_is_the_last_key": "[window-run] one arm judges the window's own beat: the playback"
        " has to walk the cursor and stop at the last key, and the frame it stops on is the batch that beat assembled"
        " (beat_viewport and the viewport widget exist only in the program that links the interface layer). A host"
        " with no window has no beat to judge, so this row stays on the window host and pays for its one launch; the"
        " seven other criteria of that module read a host with no window",
    "test_72_run_all_subtree": "[window-run] it needs a real window process to kill: the run it judges has to hand a"
        " process down to a block and then be killed, and the only process whose survival is a defect is the real"
        " window program (it holds build/mmdm_gui.exe open). A stand-in process would prove nothing about the lock"
        " the product's own exe takes",
    "test_105_the_two_readers_read_one_catalog": "[window-run] the two readers it compares have to stand in one process"
        " over one catalog: the window's reader is only reachable through the words that window publishes (the rows its"
        " capability table names, the words its own Actions carry and the four menu titles), and the Python reader reads MMDM_UI_LANG"
        " from the same environment the window writes it to. A host with no window publishes no words and resolves no"
        " catalog, so this row stays on the window host and pays for its one launch",
    "test_106_the_menu_row_asks_through_the_dialog_helper": "[window-run] what it judges is that window's own menu row:"
        " the row lands on a script, that script asks the shared dialog helper, and the box's parent, its catalog"
        " labels and the offscreen guard all belong to the window program. A host with no window carries no action"
        " table and no row to trigger, so this row stays on the window host and pays for its three launches",
    "test_107_the_import_and_open_rows_hand_over_the_chosen_path": "[window-run] what it judges is three of that"
        " window's own menu rows: each row is an Action the scene writes, its command asks the shared dialog helper, and"
        " the operator the answer is handed to is the one the window program registers. A host with no window carries"
        " no scene, no commands object and no row to trigger, so these rows stay on the window host and pay for their"
        " seven launches; the project file one arm opens is written by a host with no window, which costs no window at"
        " all",
    "test_109_the_save_and_export_rows_ask_the_dialog_helper": "[window-run] what it judges is that window's own menu"
        " row: the row is an Action the scene writes, its command asks the shared dialog helper, and what the answered"
        " path becomes is that window's own session writing (the project file it opens back and the VMD it bakes). A"
        " host with no window carries no scene, no commands object and no row to trigger, so this row stays on the"
        " window host and pays for its six launches",
    "test_110_the_file_rows_are_actions_the_scene_writes": "[window-run] what it reads is the window's own scene: the"
        " object names of its File rows, the words the one translation pass writes into them and into the menu title,"
        " the combinations the keymap gave them and the C++ row's landing on the session. A host with no window has no"
        " scene, no catalog-backed words and no keymap, so this row stays on the window host and pays for its one"
        " launch",
    "test_113_the_view_rows_are_the_scene_writes": "[window-run] what it reads is the window's own scene: the object"
        " names of its View rows, the words the one translation pass writes into them and into the title, the tick each"
        " checkable row holds against the session cell behind it (a panel's visibility, the four display switches, the"
        " physics and attachment cells, the two previews and the playback), the cursor the four step rows move and the"
        " keys the keymap sends into those same Actions. A host with no window has no scene, no catalog-backed words, no"
        " panel and no keymap, so this row stays on the window host and pays for its one launch",
    "test_112_the_edit_and_help_rows_are_the_scene_writes": "[window-run] what it reads is the window's own scene: the"
        " object names of its Edit and Help rows, the words the one translation pass writes into them and into the two"
        " titles, the history cells their enabled bits follow, the keys the keymap sends into those same Actions and the"
        " dialog the start-frame row asks through. A host with no window has no scene, no catalog-backed words, no keymap"
        " and no commands object, so this row stays on the window host and pays for its one launch",
    "test_114_the_keys_reach_the_rows": "[window-run] what it reads is the window's own key entry: the Actions its"
        " combinations land on, the session those presses move, the sentence a key with no target leaves on the status"
        " line and on stderr. A host with no window has no scene, no Action and no keyboard, so this row stays on the"
        " window host and pays for its one launch",
    "test_147_the_clipboard_carries_one_motion_key": "[window-run] what it reads is a window's own key entry and"
        " its own clipboard: the selection is the time view's (time_view is registered by the window, not by the"
        " operator layer), the four clipboard scripts are that window's menu rows' implementations, and the undo it"
        " steps back through is that window's history. A host with no window has no time view and no clipboard, so"
        " this row stays on the window host and pays for its one launch",
    "test_135_the_elided_sentence_and_the_expand_key": "[window-run] what it judges is the shape of that window's"
        " own rows: the elision is measured with the font the scene draws with, the key is an item of that scene's tree,"
        " and the informational row's clock is that window's timer. A host with no window has no stack, no item tree and"
        " no clock to observe, so this row stays on the window host and pays for its one launch",
    "test_136_the_stack_keeps_three_on_the_screen": "[window-run] what it judges is how many rows that window keeps"
        " on its own screen: the queue lives on the window rather than on the interpreter, a place is freed by a"
        " click into that window's item tree, and an informational row's own clock is that window's timer. A host"
        " with no window has no stack, no item tree and no clock to observe, so this row stays on the window host"
        " and pays for its one launch",
    "test_137_the_export_gets_its_popup": "[window-run] what it judges is the window's own export: the menu row that"
        " starts it, the popup the scene draws in the middle of the window, the modal shield that keeps a click and a"
        " key out of the main window, the progress reading the popup is filled from, and the cancel and close keys are"
        " all cells of one live scene. A host with no window has no menu row, no scene, no shield and no progress popup,"
        " and its own answer is the no-window arm beside it (one launch; the number is the bound)",
    "test_133_a_sentence_is_a_toast": "[window-run] what it judges is the window's own sentences: the stack lives on"
        " the window rather than on the interpreter, the rows are placed at the lower left of that window's picture, one"
        " of them leaves on that window's own clock and one is closed by a click into that window's item tree, and the"
        " two borders are the colours the scene drew. A host with no window has no stack, no item tree and no clock to"
        " observe, and its own answer is the no-window arm beside it, so this row stays on the window host and pays for"
        " its one launch",
    "test_138_the_port_serves_beside_a_dialog": "[window-run] what it judges is a dialog standing on that window and"
        " a request served beside it: the box is a widget of the window program's own process (its modal stack, its"
        " event loop and its own turn), and a host with no window has no dialog stack and no turn to serve in. One"
        " launch pays for it",
    "test_134_the_port_cell_carries_the_number": "[window-run] what it judges is the status line's own second cell:"
        " the number the window was handed at startup, the text that window's QML label carries, and the empty cell of"
        " a run that opened no port are all that process's own scene, and a host with no window has no status line at"
        " all. Two launches pay for the two port states; the no-window answer beside them costs no window",
    "test_132_the_first_scope_is_a_step": "[window-run] what it reads is the window's own history: the document"
        " it was born with, the step the first writing scope lands above it, and where undo and redo put the cursor."
        " A host with no window has no session and no history, so this row stays on the window host and pays for its"
        " one launch",
    "test_128_the_pmm_asks_before_it_replaces": "[window-run] what it judges is the question a dirty session"
        " gets and what each of its answers leaves in that window's session, and the question itself is a dialog"
        " the window would show; a host without a window has no scene to keep or replace. One launch pays for it",
    "test_127_the_pmm_says_what_it_left_out": "[window-run] the object under test is the line the plugin puts on"
        " that window's status bar: the summary of a rich project, the one line for a bone name that cannot fit"
        " and the silence of a project that landed whole are all that window's own publishing, and no host"
        " without a window has a status bar. One launch pays for it",
    "test_124_the_pmm_row_imports_from_the_file_menu": "[window-run] what it reads is the window's own File menu"
        " and one click on the plugin's row: where that row sits, the text the language pass writes into it and the"
        " session the click's import leaves are all cells of a live scene, and no host without a window builds a menu"
        " or a plugin row. One launch pays for it",
    "test_121_a_camera_key_previews_its_candidate_curve": "[window-run] what it judges is the window's own preview:"
        " the candidate curve is held by an internal call the window program registers, the framing that follows it is"
        " that process's own scene camera, and the key's six curves, the held framing that outranks it and the undo"
        " depth are read off the same session. A host with no window registers neither the call nor the scene camera, so"
        " this row stays on the window host and pays for its one launch",
    "test_130_the_plugins_reach_the_package": "[window-run] the object under test is the plugin row of the window"
        " program inside the package: the rows its plugin host adds, the text the plugin's own catalog gives them, and"
        " the data root that program resolved (beside its exe, or the user directory) are all cells of a live scene. A"
        " host with no window loads no plugin and builds no menu, so this row stays on the window host and pays for its"
        " two launches",
    "test_120_a_bone_key_previews_its_candidate_curve": "[window-run] what it judges is the window's own preview:"
        " the candidate curve is held by an internal call the window program registers, the pose reading that follows it"
        " is that process's own evaluation of one frame, and the key's four numbers and the undo depth are read off the"
        " same session. A host with no window registers neither the call nor the beat, so this row stays on the window"
        " host and pays for its one launch",
    "test_116_the_close_button_asks_before_it_closes": "[window-run] what it judges is that window's own close: the"
        " close is the scene's closing handler, the question it asks and its three answers are read from the catalog that"
        " program resolves, the save answer runs that window's own save, and whether the window closed is that same"
        " window's visibility afterwards. A host with no window has no scene and no window to close, so this row stays"
        " on the window host and pays for its five launches",
    "test_108_the_quit_row_asks_before_it_closes": "[window-run] what it judges is that window's own quit row and the"
        " window it closes: the row is an Action the scene writes, its command saves through the commands object, its"
        " question and three answers are read from the catalog that program resolves, and whether the window closed is"
        " that same window's own visibility afterwards. A host with no window carries no scene and has no window to"
        " close, so this row stays on the window host and pays for its five launches",
    "test_142_a_script_that_fails_lands_nothing": "[window-run] two of its arms read the window itself: the console"
        " line runs a line on that window's session and answers only where a window stands, and one arm is the"
        " window's own control port answering a run that raised, read back through that window's session. A host with no"
        " window refuses the console call and has no window run to compare with the command line's, so this row stays on"
        " the window host and pays for its one launch",
    "test_165_the_cell_in_the_window": "[window-run] what it judges is a row of a window's own properties panel and the"
        " menu row that opens its dialog: the line, its box and the row's two cells are that window's own publish, and"
        " the writes that bind, unbind or delete are that window's own calls landing in that process's session and"
        " history. A host with no window has no panel, no menu row and no history, and the dialog's own script is the"
        " one the window imports, so this row stays on the window host and pays for its one launch",
    "test_155_two_root_bones_take_one_gesture": "[window-run] what it judges is a window's own hand on its own"
        " viewport: the two root bones of a 206 bone model are selected through its structure rows, the drag is the"
        " viewport's own keyboard gesture (g, the bare moves it lives on and the left press that stages the candidate)"
        " and the keys are landed by its Return. A host with no window has no viewport item, no pointer delivery, no"
        " keyboard and no selection, so this row stays on the window host and pays for its two launches",
    "test_150_the_editor_sees_a_bone": "[window-run] what it judges is a window's own hand on its own panel and its"
        " own views: the seven cells and the sentence above them are that window's publish, the numbers are typed into"
        " its cell items and landed by its viewport's Return, the curve section's plot and cells are the pixels that"
        " window published, the structure rows' labels are the words its delegates drew, the time view's Delete is its"
        " own key, and the controller's marker is the shape its picking answers for one of its viewport pixels. A host"
        " with no window has no panel, no plot, no delegate, no time view and no picking at all",
    "test_115_the_camera_rows_menu_attaches_the_view": "[window-run] what it judges is the structure view's own"
        " right-click menu: the camera row it opens, the catalog-backed label of the item it holds, and the cell"
        " choosing that item turns are all that window's own tree and session, and no host without a window builds a"
        " structure view or a row menu. One launch pays for it",
    "test_164_the_drag_and_the_key_land_in_the_parent_space": "[window-run] what it judges is a window's own hand on"
        " its own viewport: g lands on that window's viewport item, the bare moves a keyboard drag lives on reach it as"
        " hover events, the handle's pixels are that window's own handle geometry, and the candidate the picture"
        " follows, the key Return lands and the frame whose goal a chain takes over are that process's session over one"
        " frame. A host with no window has no viewport item, no pointer delivery, no keyboard and no handle, so this row"
        " stays on the window host and pays for its one launch",
    "test_172_select_all_keys_reads_the_rows_the_filter_shows": "[window-run] what it judges is a window's own time"
        " view: which rows it draws is that scene's filter cell, what those rows hold is that process's session, the"
        " key is the Edit menu's select-all row the keymap sends ctrl+a to, and the selection it leaves is read back out"
        " of that same window. A host with no window has no time view, no filter cell and no key entry, so this row"
        " stays on the window host and pays for its one launch",
}

# 数窗口冷启的钩子按可执行文件名认，不依赖 PATH 与环境变量，任何机器上数的是同一件事。
# 构建目录与包里的两个入口名取自打包那一侧的唯一来源。
WINDOW_BINARY_NAME = package_names.GUI_BUILD_NAME
WINDOW_PACKAGED_BINARY_NAME = package_names.GUI_PACKAGE_NAME
WINDOW_BINARY_NAMES = (WINDOW_BINARY_NAME, WINDOW_PACKAGED_BINARY_NAME)

COLD_START_COMMAND_SAMPLE = 12

WINDOW_MODULE_MARK = "WINDOW-MODULE:"


def host_distribution_problems(windowless, reasons, budgets):
    problems = []
    for name in sorted(windowless):
        if not os.path.isfile(os.path.join(MODULES, name + ".py")):
            problems.append("%s: tests/modules/%s.py does not exist (every module in the host-distribution table has to really exist)"
                            % (name, name))
        if not str(windowless[name] or "").strip():
            problems.append("%s: the reason is empty (a module that moved to the host with no window has to say why its criteria read the same there)"
                            % name)
        if name in budgets:
            problems.append("%s: it is registered as running on the host with no window **and** as having a window cold-start budget (one module, one host)"
                            % name)
    for name in sorted(reasons):
        if not os.path.isfile(os.path.join(MODULES, name + ".py")):
            problems.append("%s: tests/modules/%s.py does not exist (every module in the host-distribution table has to really exist)"
                            % (name, name))
        reason = str(reasons[name] or "").strip()
        if not reason:
            problems.append("%s: the reason is empty (every module that stays on the host with a window has to name what it needs there and the host with no window does not serve)"
                            % name)
            continue
        tag = reason[1:].split("]", 1)[0] if reason.startswith("[") and "]" in reason else None
        if tag not in WINDOW_HOST_CLASSES:
            problems.append("%s: its reason does not start with one of the known host classes %s (got %r): the migration list has to say which kind of blocker it is"
                            % (name, sorted(WINDOW_HOST_CLASSES), reason[:60]))
        elif not reason.split("]", 1)[1].strip():
            problems.append("%s: its reason is only the class tag [%s] (every entry has to say what that module needs)"
                            % (name, tag))
    used = set()
    for reason in reasons.values():
        text = str(reason or "").strip()
        if text.startswith("[") and "]" in text:
            used.add(text[1:].split("]", 1)[0])
    for name in sorted(set(WINDOW_HOST_CLASSES) - used):
        problems.append("the host class [%s] is defined but no reason uses it (a class with no row is a false"
                        " statement about the world: %d classes are defined, %d of them are in use)"
                        % (name, len(WINDOW_HOST_CLASSES), len(used)))
    for name in sorted(budgets):
        if name not in reasons:
            problems.append("%s: it has a window cold-start budget but the host-distribution table does not say why it stays there"
                            % name)
    for name in sorted(reasons):
        if name not in budgets:
            problems.append("%s: the host-distribution table says it stays on the host with a window, but it has no window cold-start budget"
                            % name)
    return problems


def declared_window_modules(names=None):
    if names is None:
        from run_all_collect import module_names
        names = module_names("test_*.py")
    found = []
    for name in names:
        try:
            with open(os.path.join(MODULES, name + ".py"), "r", encoding="utf-8") as handle:
                text = handle.read()
        except OSError:
            continue
        if WINDOW_MODULE_MARK in text:
            found.append(name)
    return found
