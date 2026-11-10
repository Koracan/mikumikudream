#!/usr/bin/env python3
import os

HERE = os.path.dirname(os.path.abspath(__file__))


# 一次窗口调用 = 一次 mmdm_gui.exe 的进程启动，worker 在 spawn 那条缝上数真的 launch 次数，超预算即作废该模块结论
WINDOW_COLD_START_BUDGETS = {
    "test_13_gui_shell": (7, "smoke plus five entry points, one each: version / smoke / screenshot / python script; byte-identical command lines share one launch"),
    "test_28_gui_screenshot": (3, "the screenshot family is the screenshot operator alone, so a window is needed three times and no two of them can share one: one real-window run (the window geometry and the pixels are read together, two pictures of that same window), one headless run (the refusal), and one real-window run that asks for an unwritable path (the refusal and the empty directory). The operator is called from each run's own script, and its answer's data half is what the script prints"),
    "test_59_window_wiring": (26, "the window-wiring family: one window per family drives a string of ops and reads them op by op (the runs with real fixtures do not share); 'the row really lands on the operator' is read on a window with NO session (the operator's own refusal, versus the silent fall-through a direct session call would give). The project file the open-project action needs is built by the command line program's reading, which costs no window. 26 is what the worker's own counter reads after ticket 12: the same launches, plus ONE machine-readable exit of the window program (--api-json) that lists the operator face; whether a call is a reading or a doing is no longer judged here (ticket 07: the product's own verdict refuses a violation before it lands)"),
    "test_67_help_is_visible": (15, "help visibility: byte-identical commands share one window"),
    "test_82_i18n_catalog": (19, "the text catalog: one window per language reads a string of ops"),
    "test_150_the_view_state_names_are_operators": (3, "the view state as operators: THREE launches of"
        " that program, and no two of them can share one - one machine-readable exit (the operator tables,"
        " which is the only place set_language can be read from) and TWO offscreen windows. ONE carries the"
        " arms that are refused: the same request answered on the port path and on the python export path"
        " inside that one process, because 'the same code and the same sentence' needs both paths of the"
        " same session. ONE carries the three things really done (a camera move, a panel switch four times,"
        " a language switch) plus the View menu's two flip rows pressed twice each after the saves together with the undo stack / save point / project file readings around them:" 
        " that session has to be loaded and saved first, and the readings are that session's own cells"
        " before and after"),
    "test_211_the_structure_columns_can_be_dragged": (3, "the structure view's own three column widths: THREE"
        " launches of the window program, and no two of them can share one. ONE window drives the whole string (the"
        " widths and the reading that follows them, the hover text of a name its column cannot show whole, the"
        " header's horizontal scrollbar, the project's bytes around a width change, and a refresh of the rows):"
        " every reading is that live widget's own state, and one script is one process. ONE window nobody has"
        " touched reads the three defaults back - a window reset is a second process, not a second call. ONE is"
        " that program's machine-readable exit: the operator's declaration is a link-time fact of the program"
        " that links the interface layer"),
    "test_204_the_time_view_shows_the_selected_rows": (1, "the time view's row set: ONE launch of the window"
        " program carries the whole string (no bone selected / one bone / three bones in two groups / the three"
        " row levels / one refused level / a click on a diamond and its delete / a new session). Every reading is"
        " that live panel's own row reading in a process that built the panel, and one script is one process"),
    "test_199_the_capability_table_lands": (2, "the capability table: TWO launches of the window program,"
        " and neither can share the other. ONE is a real window whose script reads the table's own reading and"
        " then clicks every menu cell once: what a menu row really lands on and whether the input entries answer"
        " as themselves is only readable inside a process that built that window. The other ONE is that same"
        " exe's machine-readable exit (--api-json): the operator table is a link-time fact, so the two exits"
        " have to be read in their own processes, and the names that live in the interface layer (set_language,"
        " the input operators) are only in the table of the program that links that layer"),
    "test_124_session_actions_are_operators": (3, "the session actions as operators: one window for the script entry (the mmdm module builds the interaction context out of that session binding), one offscreen control port that answers run_operator for a session action, refuses the two window actions by name, and answers the execute path, and one machine-readable exit of that same window program: which operators that version has is a link-time fact, so the window version's own operator table is only readable inside it, and this criterion compares it with the command line one operator by operator (ticket 02 moved the window actions out of the session declaration table and into that layer's own list)"),
    "test_127_the_answer_says_it_refused": (4, "the answer's refusal cell: four launches, and no two of them"
        " can share a window. ONE offscreen control port reads the whole string (a script opens the session,"
        " the same five refusals run on the operator face and on the old face, the port's run_operator"
        " answers are read cell by cell, and the same launch answers the judgement arm too). The two"
        " counter-proof arms each need a window of their own because $MMDM_OPERATOR_ANSWER_REFUSAL is read"
        " once when the process starts: 'drop' folds that cell away (the shape before this ticket) and"
        " 'force' dresses a judgement up as a refusal, and neither value can ride along with the control"
        " arm's launch. The fourth is the script entry, which reads the **process code** of a run whose"
        " refusal escaped (that entry is a process of its own and its code cannot be read off the port's"
        " window). Those four launches are the whole module now: the command-line readings of the same cell"
        " (rc=1 for a judgement, rc=2 for the injected refusal, and which stream the line goes to) start no"
        " window at all -- mmdm.exe does not link Qt --"
        " the command-line half of the same cell, which starts no window at all"),
    "test_135_the_windowless_host_edits": (1, "the named refusal on a host that has no window is worded"
        " word for word the same on a host that has one: ONE offscreen window with its control port is the"
        " whole module now -- that one launch reads the same refusal on the port path and on the python"
        " export path, and that the row which only needs the session still runs on both hosts. What is"
        " read there is that the very same refusal is worded word for word the same on the host that does"
        " have a window layer (through the port path and through the python export path inside that one"
        " process), and that the row which only needs the session still runs on both hosts"),
    "test_138_run_script_really_runs_on_a_windowless_host": (1, "one script, two hosts: the whole point is"
        " that the SAME script request answers on a host that has no window layer and on one that has it."
        " The first host is a background host (mmdm.exe --session start), which costs no window cold start"
        " at all -- and it is where this ticket's own readings live (the script really running and driving"
        " that host's session, the one capability refusing by name while the request itself runs, and the"
        " kill that ends a run-away script). The ONE launch is an offscreen window with its control port,"
        " and it cannot share anything with the background host: 'the two answers are the same byte for"
        " byte outside the process cells' has to be read from two processes, so a second host is the"
        " minimum (a fresh launch would be yet another host, not the same one)"),
    "test_144_the_cursor_parks_on_the_old_frame_or_the_named_one": (1, "ONE window probe (one --script) drives the whole"
        " string on ONE session (the real fixtures opened, the cursor moved away from the frame the handle"
        " request was pinned to at load time, the read-only path taken, the cursor moved again, the read-only"
        " path taken again) and every reading is that one run's own cells: the cursor after an op comes off"
        " the [STEP] row the probe prints once that op has returned, and the frame the answer named comes off"
        " the [PIXEL-OF] row printed right after it. The two reads are not two windows: they are two steps of"
        " one session's own history, and a second launch would be another session's cursor. Every"
        " counter-proof of this module is the same judging function fed doctored frame numbers (a third"
        " landing place, an unread cell, an empty set of readings) and starts no window at all"),
    "test_130_quit_with_save_prompt": (6, "the quit row lands on the one built-in script, and each arm is one"
        " mmdm_gui.exe launch of its own because the answer queue is read once per process: a clean quit (the"
        " queue is not armed, so 'it asked nothing' is read as 'this run is still green'), the save branch (the"
        " question plus the path its save step asks for), the cancel branch, the discard branch, the question"
        " that CANNOT BE ASKED (unsaved changes with no armed queue under the offscreen shell: a NAMED refusal"
        " that also has to finish at all, because a modal exec() under a headless platform never returns), and"
        " the save that fails (the fed path sits in a directory that does not exist: a NAMED refusal that has to"
        " hold the window open). Six is what the worker's own counter reads: every arm reads the window it kept"
        " or closed, so no two arms can share one. Every counter-proof of this module is the same judging"
        " function fed a doctored reading and starts no window at all"),
    "test_128_one_module_and_the_two_asking_operators": (3, "the one module and the two asking operators are read off three mmdm_gui.exe launches: (1) the machine-readable exit (mmdm_gui --api-json), (2) the script entry (mmdm_gui python --script -- that one process runs the asking arms: the normal answer, a question with no answer at all, and an answer that is not one of the options; the answer queue is read once per process, so every arm has to run in that one process) and (3) the same exit again in an EMPTY working directory (what it leaves on disk is only readable there). Three is the minimum: the exit starts no interpreter at all, so the module surface can never be read from it, and neither of the other two can carry a different working directory. The command line side (its own --api-json, and the import probe that has to fail by name) is plain processes"),
    "test_91_console_and_executor": (17, "the console: one window per family reads a string of ops; the console output is fed one line at a time. 17 is what the worker's own counter reads for this module (the counter is the judge: one launch more and this module's verdict is void). The launches that cannot share a window with anything else: the interpreter captures what the script prints (one window drives the whole string of ops: print, echo, crash, no-stdout, restore) and the script entry prints into its own text (the entry is a process of its own: two launches, one that prints and one that prints then crashes). Ticket 02's two injected runs are gone with the acceptance switch ticket 08 removed (each one fed one broken text, and that switch was read from the environment once per launch, so the two texts could never share a window either)"),
    "test_62_viewport_timeline_binding": (12, "the viewport/timeline binding: one window per family drives a string of ops. 12 is what the worker's own counter reads (11 before the family where a reading assembles for its answer: that one cannot ride on another family's window, because the reading has to sit between a writing call and the beat that hands the picture over)"),
    "test_63_export_baked_vmd": (21, "per-frame export of the bake: one window per frame (that is precisely what this family judges), the rest share; 21 is what the worker's own counter reads now that the materialise step runs the command line program (22 before that)"),
    "test_65_physics_in_the_window": (20, "physics in a real window: one window per family drives a string of ops and reads them op by op. ONE of the 20 is the switch's unhonourable target: it needs a session opened on a profile FILE (--profile <path>) that the script then deletes, and the physics switch of that session is what gets refused - no other window can carry it. 20 is what the worker's own counter reads for this module (the counter is the judge: one launch more and this module's verdict is void)"),
    "test_66_viewport_navigation": (14, "viewport navigation: one window per family drives a string of calls (one script shares one launch), and the real-window arm adds one launch that draws that string. The pixel an arm clicks comes from the command line program's gizmo reading, which costs no window. 14 is what the worker's own counter reads for this module (the counter is the judge: one launch more and this module's verdict is void)"),
    "test_68_export_progress": (6, "export progress: one window per family drives a string of calls (one script); the point-by-point progress sampling shares that one launch. 6 is what the worker's own counter reads for this module (ticket 08's full-tier reading: measured 6, the table said 7 - the number is the counter's, not a hand-copied constant; one launch more and this module's verdict is void)"),
    "test_70_atomic_bake_products": (6, "atomic write of bake products: every export this module drives is a session export, and a session export needs a window process of its own, so the count is the families: the report family twice (the seam on and off are two processes), the held-open target twice (one reference export, one export into the file somebody else holds open) and the two processes that race for one relative target. No launch is one per assertion: each one is a single script driving its calls"),
    "test_98_mcp_can_act": (4, "the mcp verbs that can act: one offscreen window serves the operator / script / undo / refusal families, one real-display window carries the two pictures the wrapper writes of that same window (their pixels have to differ after an edit made through the wrapper), and two headless script-entry runs print the two named refusal sentences the wrapper has to pass through (missing window and missing model - the control port speaks a third one about that same empty project, and that one is judged too, as a different sentence),"),
    "test_99_mcp_kill": (1, "the wrapper's kill verb: one window process for the whole module - the run-away script that wedges its thread, the kill that is answered anyway, and the status readings before and after all happen on that one window; the wire shape and the byte-for-byte pass-through (no window at all: the criterion builds its own stub port) has no window of its own any more, so that one window is the whole module"),
    "test_102_command_phases": (1, "the per-phase readings of a command: one offscreen window runs the whole string of ops -- it opens the real"
        " fixtures, then runs one bracket each for a read command and an edit command, taking the on-demand phase reading before and after each -- and"
        " every criterion reads that one window's own numbers (the block by name, the set of top-level keys of an ordinary answer, and the"
        " accumulation only ever growing). One bracket is not one window: two launches here would only buy the same readings twice"),
    "test_105_evidence_leaves_the_ordinary_answer": (1, "the evidence leaves the ordinary answer: one offscreen window runs the whole string of"
        " requests -- it opens the real fixtures, reads the cells of an ordinary answer and of the answer to the named request (both from that"
        " session's own answers), takes one bracket over an ordinary edit and one over the named request (the on-demand phase reading before and"
        " after each), asks for an ordinary answer again after the naming, and finally loads the reproducible fixture so the named product can be"
        " compared with the bytes the command line writes for the same edit. One window is the point: the two key sets, the two phase brackets and"
        " the product all have to come from ONE session, and a second launch would only re-read the same numbers"),
    "test_106_the_appearance_leaves_the_ordinary_answer": (1, "the batch of bytes the viewport uploads leaves the ordinary answer, and the number it costs:"
        " one offscreen window runs the whole string of requests (it opens the real fixtures, reads the cells of an ordinary answer and of the answer to"
        " the named request, takes one phase bracket over an ordinary command and one over the named request, asks for an ordinary answer again after the"
        " naming, and reads the live widget readings through the on-demand op). What it costs is judged here as a **count** (the viewport_assembly call"
        " delta of an ordinary command against the named one); the per-call milliseconds used to be timed in a second, headless launch and have"
        " moved to bench -- that number cannot be read through the port at all (duration_ms carries a per-request floor and is a different"
        " account). 1 is what the worker's own counter reads: one offscreen window runs the whole string and nothing here starts a second"
        " process"),
    "test_107_nothing_replays_unless_someone_names_it": (2, "in export preview nothing replays unless a request names it: one offscreen window runs the whole"
        " string of requests -- it opens the real fixtures, takes one phase bracket each for two commands that changed nothing, then pushes the world away"
        " (a scrub to a far frame and back, which the frame cache answers) and takes one bracket each for an ordinary command and for the named read that"
        " has to run the world back to the frame the session stands on -- and ONE python-entry launch (one --script) runs the same shape on the window"
        " path (set_frame 5, then two select_bone calls) so the frame, the world's own sha256s and the bytes to upload can be compared op by op. Two launches is the minimum: the phase"
        " ledger is only readable through the port, and the world's frame and its readings are only printed by the probe. The command line bake that judges"
        " the delivery path is a plain process, not a window"),
    "test_108_the_packaged_texts_say_what_an_ordinary_answer_carries": (1, "its two api_exit() call sites"
        " read **the window program's own machine-readable exit** (mmdm_gui --api-json) -- the exit"
        " tools/pack_portable.py renders the three packaged texts from, so this criterion has to read the same"
        " one (a command line exit renders three texts that are missing the interface layer's own operators,"
        " and this family judges prose and examples, so it would stay green either way). 1 is what the worker's"
        " own counter reads: both call sites are byte-identical command lines and test_13_gui_shell.run_gui"
        " notes them once. The behaviour half runs on a background host (mmdm.exe), which costs no window"),
    "test_118_the_packaged_texts_say_which_copy": (1, "its three api_exit() call sites read **the window"
        " program's own machine-readable exit** (mmdm_gui --api-json) -- the exit the packager renders the"
        " three packaged texts from. 1 is what the worker's own counter reads: the three call sites are"
        " byte-identical command lines and share one launch. The examples and the control host of this module"
        " are mmdm.exe runs, which cost no window at all"),
    "test_112_the_mode_is_a_session_cell": (5, "the preview mode is a cell of session state: ONE offscreen control port runs the whole string of requests (the default cell, the set-value switch, the refused unknown name, the undo stack over a switch, the project file and the three faces that read the same cell), ONE **real-display** control port proves a real window defaults to the real-time preview, ONE offscreen python-entry run triggers the GUI menu action and prints the state line and the status bar, and TWO script-entry runs judge the entry parameter --preview (one that names the mode, one that names a bad one). Five launches is the minimum: each of them answers a question the other four cannot (the port surface, the real-window default, the menu and the status bar, the entry parameter's good arm, its refusal arm)"),
    "test_377_the_deleted_names_move_no_answer": (1, "the five switches this program no longer reads: ONE"
        " offscreen window of that program (its python entry) carries the whole script - five calls, and the"
        " readings after every one of them are that window's own (the properties state cell, the time view cursor,"
        " the pose fields and the pixel pair the assembly was built for). It is one launch because the five names"
        " are set in that one process's environment: the subject is 'the answers do not move when those names are"
        " there', and every counter-proof is that run's own readings doctored in memory, so none of them starts a"
        " window"),
    "test_115_menu_face": (1, "the menu face of those same two commands: ONE python-entry run clicks the menu item --"
        " it has to carry the same command name, really run it, and refuse by name outside the real-time preview --"
        " and that face is only readable through the probe"),
    "test_115_start_frame_hint": (3, "the start-frame hint: THREE script entries, each a different opening"
        " declaration and therefore a different session -- all-export (the reference), real-time + --start N (the"
        " arm whose answer has to carry the named hint, and the twin of a world seeded on that frame), export +"
        " --start N (the arm that must not)"),
    "test_115_switching_and_resetting": (1, "switching and resetting the physics: ONE offscreen"
        " control port carries the whole family on the SAME session (the switch to the export preview with its"
        " synchronous rebuild and the continuous run from the start frame, the switch back that keeps the world,"
        " switching back and forth, the reset in place and the named refusal outside the real-time preview), plus"
        " the port whose world lags its cursor when the reset lands (that one reads the bytes of the frame it seeded)"),
    "test_119_nothing_replays_unless_named_in_real_time": (2, "in the real-time preview no command pays the"
        " replay-to-your-frame account any more, and the export path still pays it honestly: TWO offscreen control"
        " ports, one per preview, and each of them runs the whole small script (three frames far apart, a real edit"
        " at each, and the named read that follows it) ONE REQUEST PER COMMAND, reading the on-demand phase block"
        " before and after every command -- the two arms are one and the same script one word apart (the declared"
        " copy), so no two of them can share a launch. TWO launches is the minimum: one window cannot be in both"
        " previews at once, and every reading this criterion compares is that run's own numbers (the per-command"
        " phase deltas, and the product the script names at the end of each arm). The minute-long 268-command arms"
        " are ticket 09's ticket readings, not a fast-tier case"),
    "test_122_the_beat_clock_keeps_its_schedule": (1, "the beat clock after the window thread was held: ONE"
        " **real-display** control port carries **both** tiers (3 s and 6 s) -- the thing that holds the window"
        " thread is a script run on that window's own thread (a run_script with a time.sleep in it, the same"
        " thing as one long export command), and every cell this criterion reads is that one window's: the phase"
        " account (op=phases), the clock's own two numbers (op=widgets), the holding script's own report of how"
        " long it held the thread, and the 12 s of sampling after each release. One launch is the minimum: 'this"
        " clock, held, comes back without making up the lost time' is one clock's own history, so the two tiers"
        " have to be the same process -- a second launch would be a different clock (a fresh anchor and a fresh"
        " beat count) and the reading would be about that one instead"),
    "test_160_the_viewport_takes_the_pointer_and_the_gizmo_keys": (3, "three window launches and no two of them"
        " can share a window: ONE only reads the pixel of the bone the handles are drawn over (the drag op string"
        " has to be built after that reading, so it cannot ride along with the arm that presses there), ONE drives"
        " the pointer arm (press on the handle, move, release, the Return that writes it, and then a press on"
        " empty pixels as the counter-proof of the same run), and ONE drives the keyboard arm (G, R and Esc in"
        " one session, because each confirm writes a key and only that running session carries the history"
        " the three arms compare)."
        " The readings are the probe's own op-by-op cells, which only that program prints"),
    "test_156_the_window_shows_the_grid_the_axes_and_the_handles": (7, "seven window launches, and no two of"
        " them can share a window: one picture is one run (a screenshot call at the end of that run writes the"
        " window once), so every arm of every difference is a launch of its own. THREE arms read the grid and the axes"
        " (all switches on / grid off / axes off: each of the two switches is the other's control), THREE arms"
        " read the handle (translate mode / rotate mode / the handles off: the three differ in one call each,"
        " the mode being the one the window is put into - a handle picked by the pointer, or the modal drag the"
        " G / R key starts), and ONE arm is the window half of 'the same frame lands in the same"
        " place', whose other half is a plain mmdm.exe run (the one command, which starts no window at all)"),
    "test_161_the_menu_turns_the_display_switches": (1, "ONE window launch: the four clicks (grid / axes /"
        " gizmo / grid again) run in one probe over one session, and the menu table the probe prints before"
        " the ops and after them is that same window's own reading - 1 is what the worker's own counter"
        " reads"),
    "test_163_the_gpu_draws_once_per_material": (1, "ONE real-display window with its control port"
        " carries the whole module: the two fixtures are opened one after the other on that one session, and"
        " the four pictures (two fixtures x the gpu arm / the cpu arm) are four render_frame requests on it."
        " 1 is what the worker's own counter reads. The expected colours are read out of the fixtures' PMX"
        " bytes by the criterion itself, and every counter-proof is arithmetic over readings it builds, so"
        " nothing else here starts a process"),
    "test_166_the_textures_alpha_test_and_the_cannot_draw_gate": (2, "two window launches, and neither can"
        " share the other's window: ONE real-display window with its control port carries the nine copies of"
        " the sample (nine new-project / import-model / open-motion triples on that one session, one"
        " render_frame request each),"
        " because every picture is that session's own camera and the nine pictures are each other's control"
        " arm; ONE offscreen window is the other half (the renderer this host cannot honour is refused by name,"
        " its startup line is the reading, and the cell stays cpu). 2 is what the worker's own counter reads:"
        " the camera the pictures are measured against is the command line program's viewport reading"
        " (mmdm.exe links no Qt, so it starts no window at all), and every counter-proof is arithmetic over"
        " readings the criterion builds itself"),
    "test_170_the_standard_asset_through_both_renderers": (1, "ONE real-display window with its control port"
        " carries the whole module: the standard asset is opened on that one session, and every picture (the two"
        " draws of one configuration, the two arms, the material's far side and the same pair on the other side)"
        " is a render_frame request on it - each pair has to be drawn by ONE camera, and the one byte that differs"
        " between the asset and its copy is only observable in that session's own pictures, so a second launch"
        " would be another camera and another world. 1 is what the worker's own counter reads. The missing-asset"
        " criterion is the shared channel of tests/ground_truth.py, and every counter-proof is arithmetic over"
        " readings it builds itself, so nothing else here starts a process"),
    "test_155_the_window_run_draws_with_the_gpu": (2, "two window launches, and neither can share the"
        " other's window: ONE real-display window with its control port carries the whole first half (the"
        " host's own default cell, the frame the gpu draws and the four corners of it, and the cpu arm of"
        " that same frame with the three overlay switches off, so that where the two renderers put it is one"
        " run's own difference) - a real window is the only host where this program may build a graphics"
        " device at all. ONE offscreen window with its control port is the other half: the named refusal of"
        " 'gpu' on a host that has no graphics backend, and the very same request without the device. 2 is"
        " what the worker's own counter reads: the third reading (what the command line host's cell says) is"
        " a background host (mmdm.exe) and starts no window at all"),
    "test_177_the_viewport_rebuilds_only_what_changed": (2, "TWO real-display window runs, one per arm: the"
        " Direct3D11 one (the reusable vertex buffer) and the one where the backend judgment reports another"
        " backend (the fallback that creates the buffer again every beat). They cannot share one window: the"
        " backend judgment is read once per process, so the two arms are two runs. 2 is what the worker's own"
        " counter reads: the batch identity and the whole-stream numbers come out of the same two runs, and"
        " every counter-proof is arithmetic over readings the criterion builds itself"),
    "test_178_the_camera_move_does_not_skin": (2, "the camera move: TWO real-display window runs, one per arm"
        " (the ordinary one and the one where the pose identity is held still) - they cannot share one window,"
        " because the injection is read from the environment once per process. 2 is what the worker's own counter"
        " reads: the upload ledger's cells (the transferred vertex bytes, the skin count, the created buffers)"
        " only exist where a graphics device came up, and every counter-proof of this module is arithmetic over"
        " readings it builds itself"),
    "test_174_the_beat_hands_over_and_draws_in_two_cells": (2, "the two halves of one beat: TWO window"
        " launches, and they cannot share one - ONE real-display window with its control port carries the half"
        " that really draws (the upload-and-draw cell moves there, so the hand-over cell is charged once per beat"
        " while the draw happened: that is what shows the two cells hold one thing each), and ONE offscreen"
        " window carries the half that draws nothing (that platform gets no RHI, so the upload-and-draw cell is"
        " empty while every beat is still handed over: that is what shows the upload-and-draw cell holds no"
        " hand-over). 2 is what the worker's own counter reads: the phase names are read from the machine-readable"
        " exit of the command line program (mmdm.exe), which starts no window at all"),
    "test_184_the_window_takes_input_and_acts": (6, "SIX launches of the window program, and none of them can share"
        " another. The eight names still have to be reachable through the exit (one --api-json run); the facts of one"
        " call are read off the one script that drives the whole string (one); the console's own ledger is read off a"
        " second script that drives the session three times (one); play, the three refusals and the close each need"
        " their own window because the state after them is what is judged (three). The before/after comparison against"
        " a frozen build used to cost four more: it is a one-off acceptance, read once and recorded in the ticket and"
        " the ADR, not a test - a test may not hold this tree to a shape it no longer has"),
    "test_185_the_window_readings_and_the_catch_up_seam": (3, "the four readings and the catch-up"
        " seam: THREE launches of that exe, and no two of the windows can share one. ONE is the"
        " machine-readable exit (the four declarations are a link-time fact, so they are only readable inside"
        " the program that has the interface layer), and it builds no window. ONE offscreen window with its"
        " control port carries the 'a reading writes not one accounting line' arm (the four readings called"
        " once each, the session account read on both sides of every call), the named refusal of the upload"
        " ledger on a shell with no real window, the 'assemble is not a name' arm, and the read-only"
        " requests' own field / block / limit sets - all of it one session, one window. ONE **real-display**"
        " window with its control port carries the comparison of the two answers (the widget side and the"
        " state side after every step of one string of actions) together with the beat_viewport arm against the real"
        " upload ledger. THREE is what the worker's own counter reads: every counter-proof of this module is"
        " arithmetic over readings the criterion builds itself (the widget side left on the step before, a"
        " stale beat_viewport, a lying ledger), so none of them starts a window"),
    "test_191_the_structure_view_selects_only": (1, "the structure view only selects: ONE offscreen window"
        " carries the whole string (open the model and the motion, click a bone row by identity, fold a group,"
        " click a bone inside the folded group, click the model row, type the delete key at the widget, and ask"
        " the structure view reading after each step). Every cell the criterion reads is that one window's own"
        " answer and the state document of that same session, so a second launch would only be a second session"
        " to reconcile; the delete-key arm reads the row model of that same session before and after the key."
        " ONE is what the worker's own counter reads"),
    "test_186_the_probe_takes_a_script": (7, "the probe's one input, and no two launches can share one. The string"
        " that drives the whole run is one; a path that is not there and a directory that is not a script are one each"
        " (a refusal has to be read off its own run); the crashing script is one; the script whose call is refused is"
        " one; the entry help is one; and the arm that names the refused operator is the same run as that refusal. The"
        " two-arm comparison against the frozen build used to cost two more: it is a one-off acceptance, read once and"
        " recorded in the ticket and the ADR, not a test"),
    "test_195_the_keymap_and_the_window_key": (1, "the keymap and the window's key entry: ONE offscreen"
        " window carries the whole string (open the fixtures, press the keys on an empty stack, make one edit,"
        " Ctrl+Z, Ctrl+Shift+Z, type into the console's input line, close it again, play / pause, and read the"
        " keymap's own row cells at three points of that one session). Every cell the criterion reads is that"
        " window's own answer (the keymap reading, each key press's answer, the state document's undo cells and"
        " the probe's [MENU] rows), so a second launch would only be a second session; the same two steps are"
        " read a second time on a background host (mmdm.exe), which costs this row no window at all. ONE is"
        " what the worker's own counter reads"),
    "test_189_the_bone_line_is_a_cone_between_two_markers": (1, "ONE launch of the window program, and it is"
        " the whole module: three arms (two cones between markers at two distances, one cone of a bone with"
        " no child) each render this session's frame through the gpu renderer into a file, and the two marker"
        " centres a cone runs between come from the same session - a second launch would be a second camera"
        " and a second pair of marker positions, which is a second ruler for the same measurement"),
    "test_220_the_marker_measures_what_it_picks": (1, "ONE launch of the window program, and it is the whole"
        " module: five arms (two shapes, one of them selected, the same two after a camera orbit, a control"
        " skeleton and a copy of it with three bones filtered out) each render this session's frame through"
        " the gpu renderer into a file. The picks are asked inside that same process because a pick answers"
        " about the session the picture was drawn from (the same camera and the same viewport size)"),
    "test_221_the_marker_is_a_circle_or_a_square": (1, "ONE launch of the window program, and it is the whole"
        " module: the same skeleton in two copies (one bit per bone moved) each renders this session's frame"
        " through the gpu renderer into a file, and both pictures are read against the marker centres that"
        " same session projects. A second launch would be a second camera, so the two copies would no longer"
        " be read at the same places"),
    "test_270_the_fixed_axis_bone_draws_a_cross": (1, "the cross: ONE launch, and it is the whole module. The"
        " offscreen window carries the four-tier skeleton and the copy of it that holds only the fixed-axis"
        " bones; every reading and every picture number comes from that session's own projection and its own"
        " frame. Its counter-arm changes one cell of that session's own reading (the count of crosses is"
        " written to 0), which costs no window at all"),
    "test_250_the_gesture_keeps_its_keys_wherever_the_focus_is": (1, "the keys: ONE offscreen window carries the"
        " whole string (the table reading, the keyboard handed to the structure view once, and every press after"
        " it); what it judges is one live widget's key route and the one gesture entry those keys land on, and a"
        " host without a window has neither a focus nor a key route"),
    "test_251_the_window_hands_the_keyboard_to_a_widget": (2, "the hand-over: TWO offscreen windows, and neither"
        " can share the other's. ONE carries the whole string (the keyboard handed to the structure view and to"
        " the viewport, the two names it cannot go to, the session state on both sides of them, and the two"
        " keystrokes that show the input line still holds it) - every cell is that one window's own focus. The"
        " other ONE is 'close it and open a new window': the default focus of a window started afterwards is a"
        " second process, not a second call on the same window"),
    "test_275_the_panel_closes_the_cells": (1, "the panel's cells: ONE offscreen window carries the whole"
        " string (five bones selected one at a time with the panel's own per-cell reading after each, a closed"
        " cell typed into and committed, an open cell committed for position and for rotation, one text that is"
        " not a number, and one headless edit_pose). Every step's premise is the session the step before it left"
        " (the selection, the undo stack, the keys), and a second launch would be a second session"),
    "test_278_the_typed_rotation_follows_the_fixed_axis": (1, "a typed rotation on a fixed-axis bone: ONE"
        " offscreen window carries the whole string (two bones selected one at a time, two cells written on each"
        " with the panel's own reading, the child bone's world position and the window's own ledger line after"
        " every typing and every Enter). Every step's premise is the selection the step before it left and the"
        " key that step wrote, so a second launch would be a second session"),
    "test_257_the_morph_weight_becomes_something_you_can_write": (1, "the morph weight's own slice: ONE offscreen"
        " window, and it carries only the arm that needs one - the Return refused while the resident beat runs"
        " (play_pause is the time view's own switch, so a host with no time view cannot start the beat, and the"
        " refusal is one session's own cell). Every other arm of that module is one windowless host's run_operator"
        " answers and the VMD / project bytes those runs leave behind, which cost no window at all"),
    "test_247_the_keymap_owns_g_and_r": (1, "the key: ONE offscreen window carries the whole string (the table"
        " reading and every press after it); what it judges is one live widget's key route, and a host without"
        " a window has no key route at all"),
    "test_231_the_marker_wears_the_colours_of_its_bone": (1, "ONE launch of the window program, and it is the"
        " whole module: five arms (three selections of one skeleton, the IK constraint moved to another bone,"
        " and two IK hosts) each render this session's frame through the gpu renderer into a file. Every"
        " colour is read at the marker centres that same process projects, so one launch is one camera and"
        " one viewport for all five pictures"),
    "test_196_the_menu_opens_the_bone_overlay": (4, "the menu row, the key that names it, and the picture it"
        " opens: FOUR real-display windows, one per state of that switch (untouched / after one click / after"
        " one press of the key that names that row / after that key's second press). The state is what cannot"
        " share: the probe prints the menu block before the ops and after them, once per process, so the check"
        " mark of each of those four states is one run of its own; the picture each arm reads is the frame that"
        " same run renders through the session's gpu renderer (render_frame, not the window screenshot, so the"
        " reading is device pixels at dpr = 1). Every other reading of the module is that same run's"
        " [MENU] / [STEP] rows, which only the probe prints"),
    "test_197_the_properties_follow_the_number": (2, "TWO windows, and no two of them can share one: ONE is"
        " a real-display python script on the window program (the frame, the upload ledger, the state block, the"
        " edit-data digest and the live properties panel are that window's own cells, read after every typed"
        " number, after the Enter, after the blur and after the refusal), and ONE is a control-port window, which"
        " is the only place the phase account (op=phases: the replay / assembly call counts) is readable, and"
        " which is what says typing replays nothing. 2 is what the worker's own counter reads"),
    "test_192_a_drag_is_a_beat_per_displayed_frame": (3, "THREE windows on a real display, and no two of"
        " them can share one: TWO are the same python script, one per physics profile (the profile is chosen"
        " when the session is created, so the arm that refuses a physics-driven bone and its positive control"
        " cannot ride in one process), and ONE is a control-port window, which is the only place the phase"
        " account (op=phases: the replay / assembly / resident-beat call counts) and the resident beat are"
        " readable. Every reading is that window's own cells - the upload ledger, the state block, the phase"
        " account, the viewport's pixels - and 3 is what the worker's own counter reads"),
    "test_213_the_structure_view_shows_the_whole_selection": (1, "the structure view's own drawing: ONE"
        " offscreen python entry carries the whole string (the fixtures opened, one bone clicked, two more added"
        " across two display-frame groups, one taken out of the set, the model row to empty it) and every cell"
        " this module reads is that live widget's own reading (how many rows it draws as selected and which,"
        " which one row carries the main-selection mark, one level of indentation and how far each row really"
        " sits) together with the session's own state answer after every step. ONE is what the worker's own"
        " counter reads: every counter-proof of this module is arithmetic over readings the criterion builds"
        " itself"),
    "test_214_the_time_view_draws_the_whole_selection": (1, "the time view's own drawing: ONE offscreen python"
        " entry carries the whole string (the fixtures opened, one bone clicked, two more added across two"
        " display-frame groups, the row level switched to all and to the rows-with-keys one and back, one bone"
        " taken out of the set, the model row to empty it) and every cell this module reads is that live grid's"
        " own reading (how many of the rows it holds it draws as selected and which, which one row carries the"
        " main-selection mark) together with the session's own state answer after every step. ONE is what the"
        " worker's own counter reads: every counter-proof of this module is arithmetic over readings the"
        " criterion builds itself"),
    "test_202_the_selection_is_a_set": (1, "ONE python-entry window carries the whole string: every arm is a"
        " step of the same live session (the set is assembled through one entry and then read through another,"
        " the candidate pose is held across a blank click, and the selection goes back to its default when"
        " another model is opened) - a second launch would be a second session's set, and the structure view's"
        " own reading is that live widget's cell. 1 is what the worker's own counter reads"),
    "test_201_the_candidate_waits_for_the_return": (1, "ONE python-entry window carries the whole string: every"
        " arm is a step of the same live session (the candidate pose is cleared by a frame change, an undo and"
        " another model, and each of those needs the history the steps before it left), and the status-line"
        " sentence is that window's own live status bar, which only the probe entry prints. 1 is what the"
        " worker's own counter reads"),
    "test_203_a_drag_moves_the_selected_group": (3, "THREE python-entry windows, and they cannot share one."
        " ONE carries the whole non-physics string on one live session (the candidate group is assembled through"
        " one entry and read back through another, the rotate setup keys two parents before the group gesture,"
        " every group Return is followed by an undo and a second bake to compare bytes, and the same session is"
        " then replaced by the IK model for the IK-head refusal), so every arm needs the history the steps"
        " before it left. ONE is the physics arm: the profile is chosen when the session is created, so the"
        " arm that refuses a group with a physics-driven bone and its positive control (the same group with that"
        " bone removed) cannot ride in the process that runs with physics off. ONE is the status-line arm (a"
        " separate window because its pointer history is its own: the cells it reads are the lines that window's"
        " own session wrote); a fourth launch would be a second session with a different pointer history. 3 is what"
        " the worker's own counter reads; every key number is read from the VMD bytes the window writes, which"
        " cost no window"),
    "test_194_the_time_view": (1, "the time view is judged as one window's own panel: ONE offscreen"
        " python entry carries the whole string (open the model and the motion, read the row model / the"
        " structure view / the time view, turn the row filter on and off, zoom and scroll, click a diamond,"
        " delete the selected key, undo it, type into the frame box twice, save project files between the"
        " steps, open a second session, and on that second session zoom until the timeline no longer fits,"
        " land the cursor outside the visible columns, scroll the grid by hand and scroll it to the bottom),"
        " and every criterion reads that one run's own readings plus the"
        " project files it wrote. A second session has to be that same window's second session (the point is"
        " that the window's own cells go back to their defaults when the session is replaced), and the"
        " panel's own children are only readable inside that process. ONE is what the worker's own counter"
        " reads"),
    "test_188_the_probe_is_the_python_entry": (5, "FIVE launches of that program, and no two of them can"
        " share one: ONE hands the removed entry name in (the argv gate is that program's, and this arm judges"
        " that it answers 'no entry named'), ONE is the --help render (the entry list, where that name has to be"
        " absent), TWO are that entry's own parameter face (an empty --shot path and a profile name that does"
        " not exist - each is refused before a session is created, so neither can ride along with the reading"
        " run), and ONE is the run the four process-level readings are read off (key widgets, the menu state,"
        " i18n and the i18n tips are that window's own cells, so that arm needs a window of its own). 5 is what"
        " the worker's own counter reads: every counter-proof of the module is arithmetic over that one run's"
        " own output, so it costs no window"),
    "test_198_frame_stepping": (1, "the keyboard half is ONE offscreen window and cannot be shared: the key"
        " presses land on one live widget tree, and the time view's own cursor / frame text are read after"
        " each press, so a second launch would only be a second session to reconcile. The script half is a"
        " host with no window (one mmdm.exe, which links no Qt) running the same session operators, which"
        " costs this row no window at all. ONE is what the worker's own counter reads"),
    "test_210_the_status_line_and_the_star": (2, "the status line and the title are two cells of ONE window:"
        " ONE offscreen python entry carries the whole green string (open the fixture, flip two display switches,"
        " edit once, save the project, switch the preview, then hold a bone with the pointer down and move it),"
        " and ONE more carries the two refusals (a save into a directory that is not there, an open of a model"
        " that is not there) - a refusal writes the failed: line into that same status bar and leaves the star"
        " alone, and the probe prints one [STATUS] / [TITLE] pair per call, so those two readings cannot be"
        " separated from the calls that make them. TWO is what the worker's own counter reads"),
    "test_212_the_divider_between_the_viewport_and_the_time_view": (3, "THREE launches of the window"
        " program, and none of them can share another: TWO are real-display windows on the python entry. The"
        " window reading this ticket adds its two cells to (viewport_height / time_view_height) is refused by name"
        " on the offscreen platform - that path has no real window - so the arm that drives the divider string and"
        " reads the two heights back after every call has to be a real-display one, and the arm that judges 'a"
        " window started afterwards is back at the 28 percent default' is a second cold window (a cached run would"
        " be the same window's answer). ONE is that program's machine-readable exit (the operator's face is a"
        " link-time fact, only readable inside the program that has the interface layer), which builds no window."
        " 3 is what the worker's own counter reads: every counter-proof of this module is arithmetic over those"
        " runs' own readings"),
    "test_276_a_curve_can_be_written": (1, "ONE offscreen launch carries the playback arm: one session opens"
        " the fixture pair, starts the resident beat, hands that fact to the session the only way it is ever"
        " handed over (the Return on the viewport), asks the curve write to land while the beat runs and then"
        " again after stopping it, and reads the undo stack around both. Every reading in that arm is a live"
        " window's own hand-over plus the session's own cells; the rest of the module (the sampled value, the"
        " exported bytes, the undo restore, the project round trip) runs on a host with no window, which costs"
        " this row no window at all. 1 is what the worker's own counter reads"),
    "test_269_a_key_can_extend_the_span": (1, "ONE offscreen launch carries the whole window arm: one"
        " session opens the fixture pair, reads the time view's visible interval, writes one key past the motion's"
        " end through the session operator that recomputes the end, and reads the interval again - both readings"
        " are that one live panel's own cells, and the rest of the module (the four entry points, the two"
        " refusals, the saved document) runs on a host with no window, which costs this row no window at all."
        " 1 is what the worker's own counter reads"),
    "test_283_the_camera_track_has_its_own_door": (1, "the last arm asks which camera the pick samples:"
        " that is the [NAV] line of the window program's own probe, and the pick's camera is a reading no host"
        " without a widget prints. ONE offscreen launch carries the whole string on one session (the empty"
        " project, one model, the camera door) and the arm reads two of that launch's own [NAV] lines, before and"
        " after the door. Everything else in the module (the two model segments, the frames of the scene track,"
        " the 0-model session's pictures, the two doors' counters, the source cell, the two refusals) runs on a"
        " host with no window, which costs this row no window at all. 1 is what the worker's own counter reads"),
    "test_286_a_session_with_no_model_reads_the_same": (2, "the three panels of a scene that holds no model:"
        " ONE offscreen window runs the whole string (set_frame / add_model / set_frame), and the same command's"
        " two readings are the two worlds - the panel cell set at startup (0 models, the [I18N] block printed"
        " before the script) against the same cells after the model arrived (the after-ops block), plus each"
        " call's own [TIME-VIEW] / [TIME-VIEW-LIVE] / [STRUCTURE] / [PROPS] rows. Every cell is a live widget's"
        " own reading, so a host with no window has nothing to answer here. The second launch is the"
        " counter-proof: the empty name is put back by an injection a process reads once when it starts, so it"
        " cannot ride along with the control run. 2 is what the worker's own counter reads"),
    "test_293_the_offscreen_pictures_keep_their_device": (1, "the offscreen pictures keep their device: ONE"
        " real-display window carries the whole module (one session, five render_frame requests of the same"
        " size). The four counts the answer line reports (device / target / pipeline / static-geometry uploads)"
        " are that host's own account of what it built, and gpu exists only in the program that links the"
        " interface layer and only draws where a real display gave it an RHI - a host with no window draws no"
        " picture and answers none of those cells"),
    "test_294_a_new_size_rebuilds_the_target_and_keeps_the_geometry": (1, "the resize: ONE real-display window"
        " carries the whole module - four pictures and the divider call between them (the target and the pipeline"
        " rebuild once, the device and the static geometry do not), and then the close that ends that same"
        " process, whose release line is the reading 'the device was given back by name'. Every cell compared"
        " here is that one host's own counters, and a window started afterwards would be a different host with"
        " its own account"),
    "test_331_the_writes_are_in_the_key": (2, "the injection: TWO launches, and neither can share the"
        " other's window. ONE window carries the run under $MMDM_STATE_VERSION_STUCK_ON_WRITES=1 - that switch is"
        " read when the process starts - and its [WARN] line about the injection is only readable on that"
        " program's own stderr (a host with no window runs the session in a detached process whose stderr nobody"
        " reads). ONE window carries the same string of commands without it: the control arm every red in the"
        " injected arm is measured against"),
    "test_295_the_offscreen_device_is_built_inside_the_gate": (2, "the gate: TWO launches, and neither can share"
        " the other. ONE real-display window carries the injected run (a new device for every picture, and the"
        " same two judging functions of 293 / 294 - imported, not copied - go red on its readings), because that"
        " switch is read when the process starts. ONE offscreen window carries the refusal (gpu is named, no"
        " picture is written, and the host's own release line reports zero devices). The CPU-only arm is a"
        " background host (mmdm.exe, which links no Qt) and costs this row no window"),
    "test_337_the_overlay_is_a_template_and_an_instance": (2, "the bone overlay's own cells and the pictures it"
        " draws: TWO launches of the window program, one per arm - the template-plus-instance one, and the injected one"
        " where every draw expands the template on the CPU. The injection is read from the environment once when the"
        " process starts, so the two arms cannot share a launch. Both are that program's offscreen picture path"
        " (render_frame with device=gpu): gpu exists only in the program that links the interface layer, and only a"
        " real display gives it an RHI. Every reading is that run's own answer and every counter-proof is arithmetic"
        " over those readings"),
    "test_338_the_ledger_carries_the_overlay_cells": (1, "the bone overlay's three cells on the upload ledger: ONE"
        " real-display window runs one script (the model opened, the overlay switched on, two still beats, one camera"
        " move) and every cell it judges is that window's own upload ledger - which is refused by name where no RHI ever"
        " receives a batch, so a host with no window has no such cell. The window's own draw count is the same answer's"
        " premise, and the counter-proof is arithmetic over that one run's readings"),
    "test_370_the_two_blues_and_the_indicator": (1, "the two boxes of the row the selection stands on and the"
        " colour every row is painted: ONE launch, and it is the whole module. One real-display window opens the"
        " fixtures, clicks the root row so the selection stands on it and reads the expander's cell / the name out"
        " of that live widget, then stands on three bones so each row reports which of the two blues it is painted"
        " with, then presses a group row's expander cell three times and reads the two counters after each - the"
        " geometry a style lays out and a control paints exists nowhere on a host with no window, and a press on a"
        " cell is that widget's own hit path. Every expected value is a cell the product reports, so this row pays"
        " for one window and nothing else"),
    "test_371_the_forged_paints_go_red": (1, "the counter-proof of the judgements of test_370: ONE launch,"
        " because the clean reading it doctors is a real window's (a forged control would prove nothing about"
        " what 370 reads). Every arm after the control is arithmetic over a copy of that reading and starts no"
        " window at all"),
    "test_382_the_phase_table_is_a_reading_operator": (1, "the phase table as a reading operator: ONE"
        " launch, because one of the two hosts the one ledger has to read the same on is that window"
        " program with its control port. The other host is a background host (mmdm.exe --session start),"
        " which costs this row no window at all. The second family starts no window: the help, the"
        " machine-readable exit and the two documents it renders are all the command line program's"),
    "test_383_the_kill_reaches_a_stuck_host": (1, "the modal gate is the ONE launch here: the dialog the"
        " product puts up itself exists only in the window program, and what is read is that a request sent"
        " while it is up waits in the queue and runs once it closes. Everything else this module judges (the"
        " kill answering through an endless loop, the requests it drops out of the queue, the answer when"
        " nothing is running) is one background host's own session (mmdm.exe --session start), which costs"
        " this row no window at all"),
    "test_381_the_wire_runs_one_request": (1, "the wire's own shape: ONE launch, because the same two"
        " requests have to be read on both kinds of host. That one is the window program with its control"
        " port; the other host is a background host (mmdm.exe --session start), which costs this row no"
        " window at all. Everything else in the module (the five cells, the error channel, the three"
        " limits and the four levels of concurrent connections, the protocol number on the startup line"
        " and in the port file) is read on that background host and starts no window"),
    "test_92_the_preference_switch": (4, "the preference switch is four launches that cannot share, because"
        " each is a different answer about the same one line: a fresh install with no preference file,"
        " the preference file saying off, a value the file does not recognize, and the command line switch"
        " --no-port"),
    "test_387_the_outline_switches_the_model": (1, "the outline as an editing surface: ONE offscreen launch"
        " carries the whole string (two models opened, the project saved first so the unsaved marker starts clean,"
        " a click on the other model's bone, the later model's model row, clearing the selection, and the"
        " cross-model add / remove refusals, then the camera row, then a second project whose motion holds one"
        " controller track and a click on that controller row), because every arm is a step of the same live"
        " session's history and the two readings that have to agree - the structure view's own row selection and"
        " the session's state answer - exist together only in a process that built that widget. Every counter-proof"
        " is"
        " arithmetic over that one run's readings doctored in memory and starts no window"),
    "test_391_the_camera_key_can_be_deleted": (1, "ONE offscreen launch carries the whole widget arm (select the"
        " camera row, read the time view, click one of its diamonds, press Delete, undo, and save the project"
        " before / after / after the undo): every step's premise is the session the step before it left, and a"
        " second launch would be another session's track. The script half (the named operator's face, the track"
        " the session saves, the one undo entry) runs on a background host (mmdm.exe), which costs this row no"
        " window, and every counter-proof is arithmetic over that one run's readings doctored on disk and starts"
        " no window"),
    "test_398_the_overlay_switch_owns_both_layers": (1, "the overlay switch owns two layers and both are judged"
        " on pixels the gpu renderer drew and read back out of a real window process: ONE launch drives the whole"
        " string (open a model and a camera track, turn the editor camera away, the switched-off arm with its two"
        " pictures, the switched-on free arm, the attached arm, and the journey back to off) and every arm is a step"
        " of that one session's own history - a second launch would be another session, another camera and other"
        " pixels"),
    "test_388_the_camera_is_in_the_viewport": (1, "the camera gizmo's pixels are drawn by the gpu renderer and"
        " read back out of a real window process: ONE launch drives the whole string (open a model and a camera"
        " track, turn the editor camera away from the scene camera, take the unselected and the selected picture,"
        " pick along a radius, read the panel on two frames) and every arm is a step of that one session's own"
        " history - a second launch would be another session, another camera and other pixels"),
    "test_386_the_beat_owns_the_picture": (2, "the beat against the screen: TWO real-display launches and no two"
        " of them can share one. The first window is one session's own history read in four spans (the world"
        " walking in the real-time preview, the cursor walked by the same clock, the export preview standing"
        " still while its clock keeps skipping beats, and a middle-button turn of the camera) - a second launch"
        " would be another session's beats, another cursor and another camera. The second launch is the other"
        " side of the visibility rule: the same window hidden for the whole run ($MMDM_WINDOW_HIDDEN_MS), and"
        " 'the picture is still handed over and nothing is drawn' has to be read while it IS hidden, which one"
        " window cannot be twice"),
    "test_390_the_camera_drag_holds_a_candidate": (1, "the grab-a-camera gesture and its two keys live in the"
        " interface layer (window_key / gizmo_mouse / camera_gizmo exist only in the program that links it): ONE"
        " offscreen launch carries the whole string (a camera track opened, the editor camera turned away, the"
        " camera row selected, g and a pointer move, a release, an Esc, a second grab and a Return, one undo),"
        " because every arm is a step of one session's own history - the candidate a drag holds and the frames"
        " the camera row carries only exist together in that one session. Every counter-proof is arithmetic over"
        " that one run's readings doctored in memory and starts no window"),
    "test_393_the_camera_page_is_writable": (1, "the camera page of the properties panel lives only in the program"
        " that links the interface layer (properties_field / widgets / beat_viewport are that window's own readings): ONE"
        " offscreen launch carries the whole string (a model and a camera track opened, the camera row selected, a"
        " distance typed into its cell and the Enter, the same key written by the Return, one undo, an angle typed"
        " in degrees, a fractional field of view, and the perspective cell clicked), because every arm is a step of"
        " one session's own history - the panel's live cells, the batch the beat_viewport hands over and the camera track"
        " the session exports only exist together in that one process. Every counter-proof is arithmetic over that"
        " one run's readings or over the bytes on disk and starts no window"),
    "test_396_the_outline_has_a_context_menu": (1, "the context menu lives in the structure view: ONE offscreen"
        " launch carries the whole string (two models opened and the project saved, a right click on a bone row and"
        " on a group row, a model deleted through the menu with one undo, a model deleted through the session's own"
        " door with one undo, the camera row's attach chosen and then taken away by the View menu row), because"
        " every arm is a step of that one live session's history and the menu's item states and the widget's own"
        " selection exist together only in a process that built it. Every counter-proof is arithmetic over that"
        " one run's readings doctored in memory and starts no window"),
    "test_394_the_view_attaches_to_the_scene_camera": (1, "the attach cell lives in the window: the View menu"
        " row's tick, the batch the widget really holds, whether the camera gizmo is drawn and whether a click on"
        " its gaze dot selects it, and the three mouse gestures delivered as real pointer events. ONE offscreen"
        " launch carries the whole string on one session (a model and an out-of-bounds camera track opened, the"
        " editor camera turned away, the row clicked, the three pointer gestures, a Return, the detach, a second"
        " attach), because every arm is a step of that one session's history - a second launch would be another"
        " session, another batch and another menu state. Every counter-proof is arithmetic over that one run's"
        " readings doctored in memory and starts no window"),
    "test_397_the_panel_shows_only_the_page_that_applies": (1, "which page of the properties panel is on the panel"
        " is that window's own state (the widgets reading and properties_field exist only in the program that links"
        " the interface layer): ONE offscreen launch carries the whole string (a model and a motion opened, four"
        " selections - nothing / the camera / a bone / a morph - each read once, and a typing into a cell of a page"
        " that is not there), because every arm is a step of that one session's own selection and a second launch"
        " would be another session. Every counter-proof is arithmetic over that one run's readings doctored in"
        " memory and starts no window"),
    "test_420_the_beat_is_one_call": (1, "the beat is one call: ONE real-display control port carries the whole"
        " string (the fixture opened, physics on, the live preview, then whatever number of beats the product's own"
        " clock reports) because what is judged is that clock's own count next to the cells one beat charges - a"
        " second launch would be another clock and another count. The host with no window is an mmdm.exe run"
        " (--session start), which costs no window at all. Every counter-proof is arithmetic over that one run's"
        " readings doctored in memory and starts no window"),
    "test_422_a_render_frame_is_the_reproducible_picture": (1, "the two previews' one frame: ONE offscreen"
        " control port carries the whole string (the export preview's picture at the frame the session stands on,"
        " then the live preview walked beat by beat with beat_viewport, the world account on both sides of the live"
        " picture, and one more beat after it) because the two arms have to be the SAME pair of widget pixels, the"
        " SAME frame and the SAME world - a second launch would be another viewport size and another world, and the"
        " byte comparison would be about two different things. The host with no window is an mmdm.exe run"
        " (--session start), which costs no window at all; every counter-proof of this module is arithmetic over"
        " that one run's readings"),
    "test_428_the_range_shrinks_and_the_cursor_stays": (1, "the beat after the edit that shrinks the live range:"
        " ONE real-display control port carries the whole string (the three keys written, physics on, the live"
        " preview, one beat, the last key deleted, one beat, the named scrub and the undo) because the beat that"
        " must not print the range sentence is that window's own clock and its own viewport batch, and the batch"
        " it hands over is one session's own history - a second launch would be another clock, another world and"
        " another batch. The host with no window is an mmdm.exe run (--session start), which costs no window at"
        " all and is where the byte products (the pose dump and the rendered picture) live. Every counter-proof is"
        " arithmetic over those two runs' readings doctored in memory and starts no window"),
    "test_399_the_two_drags_do_not_fork": (1, "the two cameras' one drag and one dolly: ONE offscreen launch of"
        " the window program's script entry carries the whole string on one session (a model opened, the free"
        " view's 100 px horizontal and 100 px vertical drags, the view attached, the same two drags again, both"
        " views dragged 200 px past the top twice, the view detached, and four dolly steps). Every cell judged is"
        " that one run's own [PIXEL-OF] / [NAV] reading - the two bones' pixels, the assembly camera and the"
        " distance - and the comparison IS 'the same drag from the same framing in both views', so the two arms"
        " have to be the same session's own history: a second launch would be a second framing and a second"
        " distance, and the whole judgement would be about two different things. Every counter-proof is that"
        " same run's readings doctored in memory and starts no window"),
    "test_430_the_three_paths_leave_one_value": (2, "one action, three paths: TWO offscreen control ports, and"
        " neither can share the other. ONE window carries the six actions' window-side and control-port arms on one"
        " session, because every arm has to be that same session's own state (the row and the operator it lands on"
        " are two readings of one session; a second launch would be a second session). The OTHER window is the"
        " playback switch alone: its arm reads the switch's own reading after the menu row and after the control"
        " port's own call, and that reading is a cell of the window that links the interface layer. The command"
        " line's arms are mmdm.exe runs, which cost no window at all. Every counter-proof is arithmetic over those"
        " readings doctored in memory and starts no window"),
}

WINDOWLESS_HOST_MODULES = {
    "test_395_the_attached_view_leaves_the_export_face_alone": "the export face is the session layer's own: one"
        " background host runs the whole string (a model and a camera track loaded, the editor camera turned away,"
        " the view attached) and every reading is an answer of that same host's control port (render_frame's own"
        " camera line, appearance's camera cell, the state answer's view_attached cell). A window would add a second"
        " viewport and a second batch to the very pair this criterion says is one, so the windowless host is the"
        " host the question is asked on",
    "test_285_a_session_with_no_model_is_a_session": "the whole family is four readings on hosts with no interface"
        " layer (run_operator, context=invoke): the two project files it judges are written by the product itself"
        " on one such host (the door, one camera track through its own door, two save_project calls), and each"
        " arm then opens one of them and reads state / row_model / appearance. Every cell it compares is that"
        " answer's own data block, so the same bytes are answered one host over; the counter-proof arm is one"
        " more launch because the injection it puts back is read when the process starts. A host with no window"
        " serves every operator this module names (open_project / save_project / open_camera / row_model / state"
        " / appearance), and none of those readings comes from a widget - the session itself is what is being"
        " asked. The controller itself (an injection flag the product keeps off by default) is on the same"
        " footing one host over",
    "test_190_the_row_model_reads_the_disk": "the whole family is the **row model** asked as a named"
        " operator (run_operator, context=invoke) on ONE session of a host with no interface layer: two opens,"
        " then the same reading twice, then one more read. Every cell it compares is that answer's own data"
        " block (row identities, order, levels, parents and keyed frames) against the bytes of"
        " assets/fixtures/structure-groups.pmx / .vmd, which the module parses itself with"
        " tests/fixture_bytes.py; the 'a read moves the session not' arm reads the session's own change count"
        " before and after those reads. A host with no window serves run_operator on its own"
        " session (the launch is one mmdm.exe, which does not link Qt) and the row model is derived from the"
        " scene, not from any widget: the reading is the same bytes one host over, and the point that it needs"
        " no window is exactly what this module is here to judge",
    "test_97_mcp_skeleton": "the mcp wrapper is a **client of the port**: the only host launch in this module is one live port it talks to through the wrapper, and the two requests it puts on that wire are op=status and one named operator (a refusal arm). A host with no window serves both (its table is status / run_operator / run_script / phases / kill / quit), the readings it takes are that answer's own cells (the same bytes on both hosts), and a host that is not a Qt process means this module starts no window at all - so the criterion reads exactly what it read before, one host over",
    "test_109_the_cost_stops_growing_with_the_project_size": "the behaviour half of this family is a"
        " string of **run_script** requests on ONE session (the real model opened, then for each of the three"
        " motion scales -- 1x / 2x / 4x, built by tools/mmd_harness/scale_motion.py into that module's own"
        " temp root -- the scale's motion loaded, three brackets over the same read-only script and two over"
        " the same edit, each bracket reading the on-demand phase block before and after), and every"
        " criterion reads that run's own numbers: the phase account's call counts (op=phases) and the undo"
        " depth out of the answer's own state block. A host with no interface layer really runs that script"
        " on its own session (the launch is one mmdm.exe, which does not link Qt) and serves the requests"
        " this module sends (run_script / phases), and the readings it takes are counts, not the window's"
        " own cells -- so the criterion reads exactly what it read before, one host over. One host is still"
        " the point: the three scales have to be measured on ONE session (a fresh launch per scale would pay"
        " a different warm-up inside the first bracket of each scale, and the paired readings would not be"
        " comparable), and that one launch starts no window at all",
    "test_125_the_readings_are_their_own_operators": "the named readings the declaration table carries are"
        " asked through the **operator face** on ONE session (run_operator, context=invoke) and the same"
        " readings are asked through the **script face** (the JSON the script prints), each bracket reading the"
        " on-demand phase account before and after; every cell this criterion compares is that same session's"
        " own answer, and every counter-proof is arithmetic over those readings. A host with no interface layer"
        " serves exactly those two faces (run_operator / run_script / phases) and really runs the script on its"
        " own session (the launch is one mmdm.exe, which does not link Qt), so the readings are the same bytes"
        " one host over; one session is still the point - the two faces have to answer the same document (a"
        " second launch would be another session's document, not the one this comparison is about), and that"
        " one launch starts no window at all",
    "test_104_edit_digest_once": "the whole family is one string of **run_script** requests on ONE session"
        " (the real fixtures opened, one cheap frame warmed, then one bracket each for a command that changed"
        " nothing, one that really changed the edit data, and one that writes the same value again), and"
        " every criterion reads that run's own numbers: the port's phase account (op=phases, read before and"
        " after each bracket) and the undo depth out of the answer's own state block. A host with no"
        " interface layer really runs that script on its own session (a host launch is one mmdm.exe, which"
        " does not link Qt) and serves the requests this module sends (run_script / phases), so the readings"
        " are the same bytes one host over; one bracket is not one host - the brackets have to run on ONE"
        " session to mean anything (a fresh launch would reload the fixtures and start from an empty memory),"
        " and that is one launch of a host that starts no window at all",
    "test_101_the_queued_request_gets_its_answer": "the wrapper is judged as an **external tool** on ONE host:"
        " the one long request that really runs 220 s (a self-timed spin script carrying a marker file that"
        " proves it is running) and the one ordinary request that queues behind it are two wrapper calls against"
        " that one host, and the reading is the **port's own** queue account (queue.waited_ms > 120000, with the"
        " 120.0 s at which the environment tears down a half-closed idle connection falling inside it -"
        "). A host with no interface layer serves both calls (run_script, and the queue account every"
        " answer's envelope carries) and really runs that script on its own session, so the reading is the same"
        " bytes one host over; one host is still the point - \"a request that queued for two minutes still gets"
        " its answer\" is one queue's own history (a second launch would be another queue), and that one launch"
        " starts no window at all",
    "test_392_the_camera_numbers_are_editable": "the whole family is the scene camera's nine numbers typed on hosts"
        " with no interface layer (run_operator, context=invoke): one host opens a model and a camera track and then,"
        " for every one of the nine components, previews it, commits it and undoes it, reading the camera row's key"
        " frames, the undo depth / cursor, the camera track export_camera writes and the PNG render_frame writes;"
        " two more arms read the refusal of a fractional field of view and of a name outside the closed set. Every"
        " cell it compares is one of those answers' own data blocks or the bytes the product wrote, so the same"
        " bytes are answered one host over; a host with no window serves every operator this module names (add_model"
        " / open_camera / set_frame / row_model / state / edit_camera / export_camera / render_frame / undo) and"
        " none of those readings comes from a widget - the session itself is what is being asked, and the picture is"
        " the one render_frame writes, not a screen",
    "test_389_the_camera_key_is_written_on_the_return": "the whole family is one camera key written on hosts with"
        " no interface layer (run_operator, context=invoke): one host opens a camera track, writes a key through"
        " camera_set_key, exports the track and undoes it; one host plants two keys and takes the Return at a frame"
        " between them, reading the camera row's key frames and the pictures before and after it; and the"
        " round-trip arm is two more hosts (one saves the project, one opens it) plus a third that opens a project"
        " file this criterion changed on disk. Every cell it compares is one of those answers' own data blocks or"
        " the bytes the product wrote (the exported camera track, the rendered PNG), so the same bytes are answered"
        " one host over; a host with no window serves every operator this module names (open_camera /"
        " camera_set_key / keypose / export_camera / save_project / open_project / row_model / render_frame / undo /"
        " state) and none of those readings comes from a widget - the session itself is what is being asked, and"
        " the picture is the one render_frame writes, not a screen",
}

WINDOW_HOST_CLASSES = {
    "window-run": "what it judges is a window, a live widget, pixels, a screenshot, a menu, a modal, geometry or RHI - or the object under test is the window program itself",
    "packaged-artifact": "the evidence is the packaged artifact, not a running session",
}

WINDOW_HOST_REASONS = {
    "test_13_gui_shell": "[window-run] the object under test is the window program itself: its --smoke-test report (platform name + the key widgets and their sizes), its version and screenshot entry points and its python script entry - none of those exists in a program that has no Qt",
    "test_28_gui_screenshot": "[window-run] the readings are pixels and the window itself: the operator's two pictures of one window, the geometry-and-pixels run, the headless refusal and the unwritable path - a host with no window has no picture to write",
    "test_59_window_wiring": "[window-run] the object under test **is** the wiring between a session and its widgets: every reading is a live widget row or the probe's op-by-op lines, and the refusal arm needs a window with no session",
    "test_67_help_is_visible": "[window-run] the readings are the window program's help text and its menu rows (what a user can see and reach in that program)",
    "test_82_i18n_catalog": "[window-run] the text catalog is read as the **window program** renders it: one window per language plus the menu rows and a python-entry run",
    "test_212_the_divider_between_the_viewport_and_the_time_view": "[window-run] the object under test is the"
        " live layout of the window: the two heights are read out of that program's own window reading, which is"
        " refused by name on the offscreen platform (no real window), so the two data arms start real-display"
        " windows and read the widgets' own geometry - a host with no interface layer has neither that reading nor"
        " those widgets; the seventh arm reads that program's own machine-readable exit",
    "test_91_console_and_executor": "[window-run] the console front end lives in the window (its text is what that window captured), and the ConsoleDrivesTheSessionInFrontOfTheUserTest family is read through python-entry rows: what is left here is that live front end",
    "test_98_mcp_can_act": "[window-run] the wrapper's acting verbs put run_script on the wire (op=py is the surviving verb), and what keeps this module on the window host is its **real-display** arm: the two screenshots the wrapper takes of that window have to differ in their pixels after a change made through the wrapper - a host with no window has no picture to write. The other three launches are that same program as well (one offscreen window serves the operator / script / undo / refusal families, two are its script entry)",
    "test_99_mcp_kill": "[window-run] two of the things it judges are the **window's own**, and neither exists on a host with no window: tests/test_99_mcp_kill.py:113 sends op=window (WINDOW_REQUEST) and :633 window_reading() reads that answer, because the event_polls / statusbar_port cells only come back in the on-demand window block (:634); and the class ties the kill to that one live counter - tests/test_99_mcp_kill.py:742-747 asserts after_polls > before_polls, i.e. the window's own poll counter really moved across the wedging. The point of the whole family is the other one: tests/test_99_mcp_kill.py:771 test_the_kill_was_answered_while_the_window_thread_was_stuck() - the command still gets through and answers within 5 s **while** that window's thread really is wedged in an endless loop (:777-779). A host with no window has neither that block nor that thread",
    "test_102_command_phases": "[window-run] what it judges is the shape of the answer itself: a command here **is** one script request (a read command is several ops in one request), so the request boundary the phase account is read over is the script's own - and that answer is only obtainable in the window run, where the same session also answers the **widgets** block",
    "test_105_evidence_leaves_the_ordinary_answer": "[window-run] what it judges is the shape of the answer itself: the set of top-level keys of an ordinary answer against the answer to the named request - and that answer is only obtainable in the window run",
    "test_106_the_appearance_leaves_the_ordinary_answer": "[window-run] ONE offscreen window of that program runs the whole string of requests and every criterion reads that session's own answers: the key set of an ordinary answer against the answer to the named request, the **widgets** block (which a host with no window does not have at all), the phase bracket that shows who pays for the assembly, and the product the named request's cells point at. 1 is what the worker's own counter reads",
    "test_107_nothing_replays_unless_someone_names_it": "[window-run] the phase brackets are taken around run_script commands **and one arm is a window probe launch** on the window path (one --script: set_frame 5 and two select_bone calls compared op by op): the probe is that program's own process, and the frame and world readings it prints are the other side of that comparison. The command line bake that judges the delivery path is a plain process, not a window",
    "test_108_the_packaged_texts_say_what_an_ordinary_answer_carries": "[packaged-artifact] the three texts it judges are the ones the packager renders from the **window program's** machine-readable exit (tools/pack_portable.py's packaged_api_exit), and the readings are those rendered bytes against that exit -- so the launch behind them is the program whose exit ships with the package. The behaviour half (the examples, the named-request readings) runs on a background host (mmdm.exe) and costs this row no window",
    "test_377_the_deleted_names_move_no_answer": "[window-run] what it judges is a window's own readings against"
        " the session behind it: the properties panel's state cell, the time view's cursor, the pose fields and the"
        " pixel pair the assembly and the picking were built for - none of those exists in a host with no widget."
        " Offscreen is enough (no pixel is compared here), and the five switches are set in that one process's"
        " environment, so one launch carries the whole subject",
    "test_112_the_mode_is_a_session_cell": "[window-run] five launches: a real-display port (a real window defaults to the real-time preview), a python-entry run that clicks the menu action and reads the status bar, two script-entry runs for the entry parameter, and one offscreen port",
    "test_115_menu_face": "[window-run] the reading is a python-entry click on the menu item (that face is only readable through the probe)",
    "test_115_start_frame_hint": "[window-run] the three arms are the window program's script entry with three different opening declarations (all-export / real-time + --start N / export + --start N): each arm's answer is read off the process that entry starts, the named hint is what that run prints, and no two arms are the same session",
    "test_115_switching_and_resetting": "[window-run] the reading is the window program's own control port on its own window: what is judged is one window's session switching previews and resetting the world in place, and that port exists only in a host that has the window",
    "test_118_the_packaged_texts_say_which_copy": "[packaged-artifact] the three texts it judges are the ones the packager renders from the **window program's** machine-readable exit (tools/pack_portable.py's packaged_api_exit); every reading is those rendered bytes against that exit and against the closed set it declares -- so the launch behind them is the program whose exit ships with the package. The examples and the control host of this module are mmdm.exe runs and cost this row no window",
    "test_119_nothing_replays_unless_named_in_real_time": "[window-run] what it judges is the shape of the answer itself: every command of the small script is one request and the phase bracket is taken around exactly that request (ONE REQUEST PER COMMAND) - and that answer is only obtainable in the window run",
    "test_122_the_beat_clock_keeps_its_schedule": "[window-run] the whole reading is one **real-display** control port whose window thread is held by a run_script (two tiers on one and the same clock), and the upload ledger's block carries the clock's own two numbers",
    "test_150_the_view_state_names_are_operators": "[window-run] what it judges is this program's own"
        " answers: an offscreen window answers the same request twice - once through its control port and"
        " once through the python export path inside that same process - and the three ways of looking are"
        " really done on one live session (that one's own cells before and after, and the project file it"
        " wrote). set_language exists only in the program that links the interface layer, so its rows are"
        " judged on that program as well",
    "test_204_the_time_view_shows_the_selected_rows": "[window-run] what it judges is which rows a live grid"
        " really shows and in what order: the row identities the panel reports after a selection, the level the"
        " panel says it is on, the diamonds that follow from it, and the project file's bytes around a level"
        " switch - a host with no window has no grid to lay rows out in and no selection to follow",
    "test_211_the_structure_columns_can_be_dragged": "[window-run] what it judges is a live widget's own state:"
        " the three column widths of the structure tree, which row names the object column cannot show whole and"
        " what hover text those rows carry, and the header's horizontal scrollbar - none of that exists where no"
        " window is attached. The operator that drives the widths exists only in the program that links the"
        " interface layer, so its declaration is read from that program's own machine-readable exit",
    "test_199_the_capability_table_lands": "[window-run] two launches: one real window whose script reads"
        " the capability table's own reading (the table is the product's declaration, and 'the window really"
        " carries this entry' is a live widget question) and clicks every menu cell once (what a menu row lands"
        " on is that window's own answer), and one machine-readable exit of the same program (the operator table"
        " is a link-time fact, so the interface layer's names are only readable inside the exe that links it)",
    "test_124_session_actions_are_operators": "[window-run] three launches: the window program's script entry (the mmdm module builds the interaction context out of that session binding), one offscreen window of that same program whose port refuses the two window actions by name, and its own machine-readable exit. What is judged is what that program's own operator face answers, not a host question; and the operator table itself exists only inside each front end (which of them has the window actions is a link-time fact), so the two exits have to be read in their own processes",
    "test_127_the_answer_says_it_refused": "[window-run] four launches and no two of them can share a window: one offscreen window of that program runs the whole string as scripts, two arms are the same program started with $MMDM_OPERATOR_ANSWER_REFUSAL (read once when the process starts, so each value needs a launch of its own), and the fourth is its script entry, whose refusal escapes as the process code - a process code is only readable from an entry of its own",
    "test_128_one_module_and_the_two_asking_operators": "[window-run] three mmdm_gui.exe launches (the machine-readable exit, the script entry that runs the asking arms and the refusals, and the same exit again in an empty working directory): the object under test is the window program's python export",
    "test_130_quit_with_save_prompt": "[window-run] the quit prompt is a modal inside a real window and the menu row is what triggers the built-in script: each of the eight launches reads one step of that one session's own history",
    "test_144_the_cursor_parks_on_the_old_frame_or_the_named_one": "[window-run] the reading is the window program's own probe rows: the cursor after an op comes off the [STEP] line the probe prints once that op has returned, and the frame the answer named comes off the [PIXEL-OF] line printed right after it - the object under test is that string of ops as that program runs it (a host with no window answers an operator face, not this string), and every counter-proof of the module is arithmetic over those readings",
    "test_135_the_windowless_host_edits": "[window-run] one launch is an offscreen window with its control port: it is the reading that the very same refusal is worded word for word on the host that does have a window layer (through the port path and through the python export path inside that one process)",
    "test_138_run_script_really_runs_on_a_windowless_host": "[window-run] one launch is an offscreen window with its control port: it is the **second** host of 'the same script gives the same conclusion on both hosts' -- the host that has the interface layer. The other host, where this module's own readings come from (the script running, that one capability refusing by name, the kill), is a background host (mmdm.exe), which is not a window process at all. Nothing can be shared between the two: the comparison is between two processes, and the block of window readings is not read here at all",
    "test_62_viewport_timeline_binding": "[window-run] the binding between the viewport and the timeline is a widget-level fact (cursor moves, timeline row, viewport repaint) plus a screenshot",
    "test_63_export_baked_vmd": "[window-run] the export is driven and read through the window's menu rows and probes, one window per frame of the bake: the per-frame-ness is what that family judges",
    "test_65_physics_in_the_window": "[window-run] physics in the window is read off the window's own rows and probes (every reading is what that live window shows after a string of ops)",
    "test_66_viewport_navigation": "[window-run] viewport navigation is mouse and keyboard input into a live viewport plus its screenshot",
    "test_68_export_progress": "[window-run] the progress the export reports is the window's own progress row sampled point by point while a live window really exports",
    "test_70_atomic_bake_products": "[window-run] the bake is driven through the window's entries and its status rows, plus the mid-way failure path of a real window run",
    "test_160_the_viewport_takes_the_pointer_and_the_gizmo_keys": "[window-run] the object under test is the"
        " viewport widget's own pointer and keyboard path: the probe hands a real mouse event / a real key event"
        " to mmdm_viewport and reads the session's edit-data digest back per event. Press / move / release and"
        " the key handler live in that widget, so no host without a widget can produce or read them. Three"
        " launches: one reads the pivot pixel the drag has to land on, one drives the pointer arm and one the"
        " keyboard arm",
    "test_156_the_window_shows_the_grid_the_axes_and_the_handles": "[window-run] the readings are pixels of a"
        " real window: the grid, the three axes and the handle exist only where a viewport widget really draws"
        " (an offscreen window draws not one pixel, so --shot refuses there by name), and every criterion is a"
        " difference between two of those pictures read inside the viewport rectangle the probe reports. One of"
        " the two arms of the same-place reading is a plain mmdm.exe run, which costs this row no window",
    "test_161_the_menu_turns_the_display_switches": "[window-run] what it judges is a **menu**: the three"
        " rows of the View menu that turn the display switches around, what each of them lands on, whether"
        " it is checkable and whether the check mark follows the session. A host with no widget has no menu"
        " and no check mark, so those readings exist only where the window is attached",
    "test_163_the_gpu_draws_once_per_material": "[window-run] what it judges is the pixels the gpu renderer"
        " writes: gpu only exists in the program that links the interface layer (mmdm.exe has none of it,"
        " which is a link-time fact), and only a real-display window can build a graphics backend to draw"
        " with - an offscreen window refuses gpu by name and leaves no picture. ONE launch runs the whole"
        " module: one session, two fixtures opened one after the other, four render_frame requests",
    "test_166_the_textures_alpha_test_and_the_cannot_draw_gate": "[window-run] what it judges is the pixels"
        " the gpu renderer writes when a material carries a diffuse texture: the texture is sampled, the final"
        " alpha goes through the 0.5 test, and a texture that cannot be decoded is drawn as the 1x1 magenta"
        " marker - gpu only exists in the program that links the interface layer (mmdm.exe has none of it, which"
        " is a link-time fact), and only a real-display window can build a graphics backend to draw with (an"
        " offscreen window refuses gpu by name and leaves no picture). The other launch is that offscreen"
        " window, whose startup line and session cell are the reading of 'this host cannot honour it and says"
        " so'. 2 is what the worker's own counter reads: the camera the nine pictures are measured against is"
        " the command line program's viewport reading, and every counter-proof is arithmetic over readings the"
        " criterion builds",
    "test_184_the_window_takes_input_and_acts": "[window-run] the object under test is the window's own"
        " input and its own actions: a row of the structure view is clicked, a pointer event is handed to the viewport, a key is"
        " typed at it, a menu item is triggered, code is run in that window's console, the timeline is ticked"
        " and the window is closed - none of those exists in a host with no widget. Its counter-proofs are"
        " arithmetic over that same run's readings; a host with no window serves none of it",
    "test_185_the_window_readings_and_the_catch_up_seam": "[window-run] what it judges is the window's"
        " own live widgets and its own upload ledger: the properties panel's fields,"
        " the timeline cursor, the batch the viewport holds and the batches the GPU really took exist only"
        " where that widget tree is attached - a host with no window holds none of those and uploads nothing at all"
        " (the ledger is refused by name there). The beat_viewport arm needs a **real display**: an offscreen shell"
        " gets no RHI, so nothing is ever uploaded and 'the picture caught up' has nothing to be judged"
        " against. The declarations arm is that program's machine-readable exit (which of these names exist"
        " is a link-time fact), and the 'no accounting line' arm is one offscreen window of the same program"
        " (that is where the one call point sits)",
    "test_194_the_time_view": "[window-run] what it judges is that window's own time view: which rows it"
        " shows and in which order, where it draws each diamond and the cursor line, which key a click selects,"
        " whether the delete key deletes exactly that one key in one undo step, what the frame box does with a"
        " text that is not a frame number, and which widgets that panel holds. None of those exists in a host"
        " with no widget (it has no grid to draw into and no box to type at), and the two project files are"
        " written by that same run's own session, so the 'the window's own cells do not travel with the"
        " project' arm is a byte comparison over that run's products",
    "test_191_the_structure_view_selects_only": "[window-run] what it judges is that window's own structure"
        " view: which row the widget has selected, which groups it has folded, whether the rows it shows are the"
        " row model's rows in the row model's order, and what happened when the delete key was typed at it. None of"
        " those exists in a host with no widget - a host with no window has no tree to fold and no key to take -"
        " and every counter-proof of the module is arithmetic over that one run's own readings",
    "test_186_the_probe_takes_a_script": "[window-run] what it judges is that program's probe entry: one"
        " window per launch, the fact lines that entry prints (each step's own cells and the seven families read"
        " off that window's live widgets, its viewport batch, its timeline cursor and its status line), and that"
        " window's own exit code. A host with no window serves none of it: it has no probe entry, no widget tree"
        " to read the seven families from, and no python exit bound to a window. The refusals (no input, the"
        " retired input) are that entry's own parameter face, which exists only there",
    "test_192_a_drag_is_a_beat_per_displayed_frame": "[window-run] what starts a window here is the"
        " drag itself: the upload ledger only exists where a real window really receives a batch, the resident"
        " beat only runs in a window that is on screen, and a physics-driven bone's pose comes from a world that"
        " a window's session has to run. A host with no window has no ledger to read, no beat to count and no"
        " picture that follows a pointer",
    "test_337_the_overlay_is_a_template_and_an_instance": "[window-run] what it judges is the gpu renderer's own beat:"
        " the layer's cells (how many times it drew, how many times it expanded its stream, how many vertices that cost"
        " and how big its dynamic vertex buffer is) and the pictures it wrote. gpu exists only in the program that links"
        " the interface layer, and only a real display gives it an RHI, so a host with no window has neither those cells"
        " nor that picture. TWO launches, because the injection is read once when that process starts",
    "test_338_the_ledger_carries_the_overlay_cells": "[window-run] what it judges is a window that really drew: the"
        " upload ledger's own answer carries the overlay's three cells, and the ledger is refused by name where no RHI"
        " ever receives a batch. The beats that separate 'it rebuilt nothing' from 'it drew nothing' are that same"
        " window's own draw count in the same answer",
    "test_213_the_structure_view_shows_the_whole_selection": "[window-run] what it judges is a live widget's"
        " own drawing state: how many rows the structure tree marks as selected and which they are, which single"
        " row carries the main selection's own mark (the widget's font on that row), and how many pixels one level"
        " of the tree indents a row - none of that exists where no window is attached, and the rows the reading is"
        " compared against come from the row model, a session reading. Every counter-proof of this module is"
        " arithmetic over readings the criterion builds itself",
    "test_214_the_time_view_draws_the_whole_selection": "[window-run] what it judges is a live grid's own"
        " drawing state: how many of the rows the grid holds it marks as selected and which they are, and which"
        " single row carries the main selection's own mark - none of that exists where no window is attached,"
        " and the rows it is compared against come from the row model plus the session's own state answer."
        " Every counter-proof of this module is arithmetic over readings the criterion builds itself",
    "test_202_the_selection_is_a_set": "[window-run] what it judges is a live window's own cells: the"
        " selection's identity array and its main selection are that session's own state, the structure view's"
        " reading is that live widget's row identities, the properties panel's bone is a widget cell, and the"
        " pointer entry really presses the viewport widget at a pixel the probe projected - none of that exists"
        " on a host with no window, and the steps are one session's history (a second launch would be a different"
        " session's selection)",
    "test_201_the_candidate_waits_for_the_return": "[window-run] what it judges is a live window's own cells:"
        " the status bar sentence that says a candidate pose waits (a QLabel only a window has), the machine"
        " state read off that window's session after every step, and the row model's key frames the Return"
        " writes. A host with no widget has no status bar to read the sentence from, and the steps are one"
        " session's history (the undo stack, the world, the frame the candidate belongs to) - a second launch"
        " would be a different session",
    "test_203_a_drag_moves_the_selected_group": "[window-run] what it judges is a live window's own cells: the"
        " selection's identity array and the candidate group read off that session's own state after every"
        " step, the status bar sentence that says how many bones this drag moved (a QLabel only a window has),"
        " the row model's key frames the Return writes, and the world positions the probe projects on the"
        " viewport widget's own pixels. The steps are one session's history (the undo stack, the world, the"
        " keys the earlier gestures wrote), so a second launch would be a different session; the physics arm"
        " has to be its own launch because the profile is chosen when the session is created. Every key number"
        " is read from the VMD bytes the window itself bakes, which is the command line program's operator and"
        " costs this row no window",
    "test_195_the_keymap_and_the_window_key": "[window-run] what it judges is this window's own key entry:"
        " which widget holds the keyboard (the focus widget's own name, and how many characters the console's"
        " input line holds before and after a key), which menu item a combination lands on, whether that menu"
        " item is grey right now, and what the window does with a key that is not in its keymap - none of that"
        " exists on a host with no widget. The same two undo / redo steps are read a second time on a"
        " background host (mmdm.exe), which costs this row no window",
    "test_197_the_properties_follow_the_number": "[window-run] the object under test is a live number field of"
        " the window's properties panel: the text really goes into that field's own line edit, its own signals"
        " drive the preview and the transaction, and the readings are that window's own cells (the upload ledger"
        " with its skin count, the state block, the edit-data digest, the live widget values). A host with no"
        " widget has no field to type at. ONE more launch is a control-port window, which is the only host that"
        " answers the phase account (op=phases) the replay half is read from",
    "test_196_the_menu_opens_the_bone_overlay": "[window-run] what it judges is a **menu** row and the"
        " pixels that row opens: the check mark is a live widget's own cell (read from the session it"
        " follows) and the overlay is counted in the frame that same run renders through the session's gpu"
        " renderer - a host with no widget has neither a row to tick nor a frame to draw, because the gpu"
        " renderer needs a real display and an RHI. FOUR launches, one per state of that switch"
        " (untouched / after one click / after one press of the key that names that row / after that key's"
        " second press): the probe prints the menu's check mark before and after the ops once per process, so"
        " four states are four runs",
    "test_189_the_bone_line_is_a_cone_between_two_markers": "[window-run] what it judges is pixels:"
        " the two lines of a bone line, their separation at the parent marker's rim, the point where they"
        " meet, and the length a cone of a bone with no child hangs at. Those pixels exist only where the gpu"
        " renderer drew a frame, so this host is the one with a real display and an RHI; a host with no"
        " widget draws no frame at all. ONE launch carries all three arms",
    "test_220_the_marker_measures_what_it_picks": "[window-run] what it judges is pixels: the marker's"
        " stroke, gap and solid as run lengths, the reach the product picks with at the marker it drew, and"
        " the pixels a filtered bone does not paint. A host with no widget has no viewport to draw into and"
        " no gpu renderer, so it has neither the picture nor the pick about that picture. ONE launch",
    "test_221_the_marker_is_a_circle_or_a_square": "[window-run] what it judges is pixels: whether a"
        " marker fills its corners and how far it reaches along a diagonal. The gpu renderer is the only one"
        " that draws this layer, and it needs a real display and an RHI; a host with no widget paints"
        " nothing. ONE launch reads both copies of the skeleton",
    "test_278_the_typed_rotation_follows_the_fixed_axis": "[window-run] what it judges is a live panel's own"
        " numbers: the four cells a typed rotation lands in, read back after the refresh that follows the Enter,"
        " and the window's own ledger line for that op (which axis the rotation was projected onto and how much"
        " swing was dropped) - a host with no widget has no cell to type into and no refresh to read. ONE launch"
        " carries the whole string, and the child bone's world position it compares is that same session's own"
        " evaluated pose",
    "test_275_the_panel_closes_the_cells": "[window-run] what it judges is a live panel's own per-cell"
        " reading: which of the seven number cells a bone's own bits leave open, read from the widgets answer"
        " after each selection, and what the window's own field answers when a closed cell is driven - a host"
        " with no widget has no cells to open or close. ONE launch carries the whole string; the undo cells, the"
        " edit-data digest and the key frames it compares are that same session's own cells",
    "test_270_the_fixed_axis_bone_draws_a_cross": "[window-run] what it judges is pixels: where a cross's"
        " two strokes sit, how wide they are, how far they reach, and what the middle run of a row through"
        " the centre measures. The gpu renderer is the only one that draws this layer, and it needs a real"
        " display and an RHI; a host with no widget paints nothing. ONE launch: the four tiers and the"
        " fixed-axis-only copy in it, and the counter-arm is arithmetic over that same run's reading",
    "test_231_the_marker_wears_the_colours_of_its_bone": "[window-run] what it judges is pixels: the exact"
        " colour of a marker's stroke band, gap band and solid, and every pixel of a selected bone's line."
        " Those colours exist only where the gpu renderer drew the layer, on the host with a real display and"
        " an RHI; a host with no widget draws no frame. ONE launch carries the five arms",
    "test_250_the_gesture_keeps_its_keys_wherever_the_focus_is": "[window-run] what it judges is the key"
        " route of one live widget with the keyboard NOT on the viewport: whether the Return / Esc / the three"
        " axis keys reach the window's own key table and the one gesture entry they name, and what the session"
        " does with them. A host with no window has no focus widget and no key route at all. ONE launch carries"
        " the table reading and every press",
    "test_251_the_window_hands_the_keyboard_to_a_widget": "[window-run] the object under test is the window's"
        " own focus cell: which widget really holds the keyboard after the hand-over (read back from the widget"
        " tree), what a name it does not know or a widget that cannot take it answers, and what a window started"
        " afterwards reads. A host with no widget has no focus to hand anywhere and no input line to type into."
        " TWO launches: the string, and the fresh window",
    "test_257_the_morph_weight_becomes_something_you_can_write": "[window-run] the one arm that needs the window"
        " is the playback refusal: the beat is started by the time view's own play switch (play_pause), so the"
        " session cell that refuses the Return while it runs exists only where that widget exists. Everything else"
        " the module reads is a windowless host's run_operator answers (the state cells, the row model's key"
        " frames, the content digest's vertex stream) or the bytes of the products those runs write (the project"
        " file and the exported VMD), which start no window",
    "test_247_the_keymap_owns_g_and_r": "[window-run] what it judges is the key route of one live widget:"
        " whether a pressed key reaches the window's own key table or is swallowed by the focused view."
        " A host with no window has no focus widget and no key route. ONE launch carries the table reading"
        " and every press",
    "test_188_the_probe_is_the_python_entry": "[window-run] the object under test is that program's one"
        " window-driving entry and the name that is no longer an entry: the four process-level readings it prints"
        " (key widgets, the menu state, i18n, the i18n tips) are that window's own cells, the 'no such entry' arm"
        " is that program's argv gate, and the --shot / --profile arms are that entry's own parameter face. A host"
        " with no window serves none of it: it has no entry table, no live widgets to read those four lines from"
        " and no python exit bound to a window. 5 launches: one by the removed entry name, one --help (the entry"
        " list), the two refusal arms, and the one run the four reading criteria read",
    "test_170_the_standard_asset_through_both_renderers": "[window-run] what it judges is the pixels the gpu"
        " renderer writes for the standard asset against the pixels the cpu renderer writes for the same frame:"
        " gpu only exists in the program that links the interface layer (mmdm.exe has none of it, which is a"
        " link-time fact), and only a real-display window can build a graphics backend to draw with - an offscreen"
        " window refuses gpu by name and leaves no picture. ONE launch runs the whole module: one session, the"
        " standard asset opened again between the arms, eleven render_frame requests. The missing-asset criterion"
        " reads the shared channel of tests/ground_truth.py (no process at all), and every counter-proof is"
        " arithmetic over readings the criterion builds",
    "test_155_the_window_run_draws_with_the_gpu": "[window-run] the object under test is which renderer this"
        " program draws a frame with, and that cell belongs to the host: a **real-display** window reports gpu"
        " and writes a frame with it (the pixels are that window's own session's), while its offscreen twin"
        " reports that gpu cannot be honoured here and refuses it by name - the two arms need the two kinds of"
        " window, and no host that has no window can answer either of them. The command line host's cell"
        " (still cpu) is read on a background host (mmdm.exe), which costs this row no window",
    "test_177_the_viewport_rebuilds_only_what_changed": "[window-run] what it judges is the upload ledger of a"
        " window that really drew: the cells that say what this beat rebuilt (how many buffers were created, how"
        " many bytes were transferred, why something was skipped) only exist where a graphics device came up, so"
        " the headless half of this family answers nothing at all (the ledger is refused by name there). A host"
        " with no window serves neither arm of this reading",
    "test_178_the_camera_move_does_not_skin": "[window-run] what it judges is the upload ledger of a window"
        " that really drew: the cells that say how many vertex bytes this beat transferred and how many times"
        " the assembly skinned only exist where a graphics device came up, and the camera digest that shows the"
        " picture really was redrawn is a live widget's own cell. A host with no window serves neither arm of"
        " this reading",
    "test_174_the_beat_hands_over_and_draws_in_two_cells": "[window-run] what it judges is the phase ledger's"
        " own shape inside a window that really beats: the two halves of one beat (the hand-over to the window and"
        " the upload-and-draw that follows it) are two cells, and each holds one thing. The offscreen half needs the"
        " offscreen window (that platform gets no RHI, so the viewport draws nothing and the upload-and-draw cell is"
        " empty while every beat is still handed over), and the drawing half needs a real display (only there does the"
        " viewport really draw, so the upload-and-draw cell moves and the hand-over cell is still charged once per"
        " beat) - a host with no window serves neither. The phase names themselves are read from the machine-readable"
        " exit of the command line program, which costs this row no window",
    "test_198_frame_stepping": "[window-run] the keyboard half is this window's own key entry: which widget"
        " holds the keyboard, which menu item a combination lands on and whether the keymap was consulted, and"
        " the time view's own cursor / frame text after each press - none of that exists on a host with no"
        " widget. The script half (the relative step, the clamping and the world cell) is the same session"
        " operator read on a host with no window, which costs this row no window",
    "test_210_the_status_line_and_the_star": "[window-run] what it judges is the two cells a window wears: the"
        " status bar's own message (the widget's currentMessage, read after every call) and the window's own"
        " title (QWidget::windowTitle, the only place the star can be). A host with no window has neither a"
        " status bar to print into nor a title to set, and the star's whole point is that a person looking at"
        " that window does not close an unsaved project",
    "test_276_a_curve_can_be_written": "[window-run] what stays on a window is ONE fact: the resident beat"
        " is running (the time view's own playing state), and the session only ever hears it at the Return on"
        " the viewport - there is no other hand-over in the product, and a host with no window has no beat to"
        " run. Everything else this module judges (the sampled value at a middle frame, the exported bytes'"
        " sha256, the raw block the undo puts back, the saved project's bytes) is read on a host with no"
        " interface layer, which costs this row no window",
    "test_269_a_key_can_extend_the_span": "[window-run] what stays on a window is the time view's own"
        " visible interval end (the time_view reading's end_frame): that cell is a live panel's copy of the"
        " session's end and exists nowhere a widget is not attached. Everything else this module judges (the"
        " session's end_frame, the four entry points, the two refusals, the saved project's largest key frame)"
        " is read on a host with no interface layer, which costs this row no window",
    "test_283_the_camera_track_has_its_own_door": "[window-run] the pick's own camera exists only in the"
        " window: the [NAV] line pairs the assembly's camera with the picking session's, and the picking session"
        " is the live widget's own (its pointer path, its viewport size, its projection). A host with no window"
        " prints no such line and its pick path has no viewport to project into, so the arm that judges 'the"
        " viewport and the pick sample the same track' has to be a window run. The rest of the module reads the"
        " session's own cells, the pictures render_frame writes and the project file the product saves, none of"
        " which needs a widget",
    "test_286_a_session_with_no_model_reads_the_same": "[window-run] what it judges is what three live panels"
        " show in a window whose scene holds no model: the properties panel's own state label (how many cells it"
        " has and whether one of them leaves its value empty), the time view's attached-and-has-a-frame cells, the"
        " structure tree's rows against the row model, and the pose cell the session hands the panel. All of that"
        " is a widget's own reading - a host with no window has no panel to read and answers no such cell - and"
        " the two worlds are one window's own two readings (the same command before and after the model arrived),"
        " so a second session would answer about a different history",
    "test_293_the_offscreen_pictures_keep_their_device": "[window-run] what it judges is a graphics device and"
        " the pictures it drew: the offscreen render path builds one only where a real display gave it an RHI"
        " (gpu exists only in the program that links the interface layer, and an offscreen window refuses it by"
        " name), and the four counts are that one host's own account. A host with no window draws no picture and"
        " has no such account, so this reading exists nowhere else",
    "test_294_a_new_size_rebuilds_the_target_and_keeps_the_geometry": "[window-run] the resize is a live layout's"
        " own act: the viewport's height comes from the window's splitter, and 'the size changed' is read off the"
        " pictures that same window then draws - a host with no window has neither a layout to resize nor a"
        " device to draw with. The release line it reads is that process's own ending",
    "test_331_the_writes_are_in_the_key": "[window-run] its counter-proof is a product-level injection read"
        " from the environment once per process, so the arm that runs under it has to be a window process of its"
        " own - and the line that says the injection is on is that process's own stderr, which a host with no"
        " window does not hand to anybody (the session runs in a detached process there). The second launch is"
        " the same string of commands without the injection: the control arm the reds are measured against",
    "test_295_the_offscreen_device_is_built_inside_the_gate": "[window-run] two of its arms are window"
        " processes: one real display draws the injected run (the four counts of a device that is rebuilt for"
        " every picture) and one offscreen window is the host whose gate refuses gpu, whose own release line then"
        " says nothing was ever built. The third arm is a background host (mmdm.exe), which costs this row no"
        " window",
    "test_370_the_two_blues_and_the_indicator": "[window-run] what it judges is a live widget's own geometry and"
        " its own painting: where the style puts the expander's cell, where the name starts, which of the two"
        " selection colours each row is painted with, plus a press on that cell going through the control's own hit"
        " path. A host with no window has no style, no layout, no painting and no press, so neither box, no painted"
        " row nor either counter exists there",
    "test_371_the_forged_paints_go_red": "[window-run] its control arm is a real window's own reading (the boxes,"
        " the painted rows and the counters test_370 reads), because a forged control would prove nothing about"
        " what test_370 measures: the one launch is that reading, and every doctored arm is arithmetic over a copy"
        " of it",
    "test_383_the_kill_reaches_a_stuck_host": "[window-run] the modal gate is this module's window arm:"
        " a dialog in front of the session exists only in the window program, so the reading that a request"
        " sent while it is up waits in the queue (and runs after it closes) can be taken nowhere else. The"
        " other arms are one background host's session: an endless loop on its thread, the kill that answers"
        " through it, the requests it drops out of the queue and the answer when nothing is running - that"
        " host has no window at all",
    "test_382_the_phase_table_is_a_reading_operator": "[window-run] what one arm judges is that the module"
        " entry answers one and the same ledger on both hosts, so the window program is one of those two and"
        " the only place that host's ledger exists. The other host is a background host. The second family"
        " (the help, the machine-readable exit, the internal list and the public document rendered from it)"
        " is the command line program's own and starts no window",
    "test_381_the_wire_runs_one_request": "[window-run] one arm reads the two requests on the window"
        " program's own control port (both hosts serve the same two, and only one of them is a window);"
        " the background host of the other arm costs this row no window",
    "test_92_the_preference_switch": "[window-run] the preference switch is judged on the window"
        " program's own command line and its own report line (a fresh install / the file saying off / a"
        " value it does not recognize / --no-port) - a host with no window prints none of that",
    "test_387_the_outline_switches_the_model": "[window-run] what it judges is that window's own structure"
        " view against the session behind it: which row the widget has selected and draws as selected after a"
        " click on another model's bone or on a model row, whether that row is the one the session's state answer"
        " stands on (both readings exist together only where the widget is attached), and the session's own undo"
        " depth / unsaved marker around those clicks. A host with no window has no tree to click and no selection"
        " to read, so neither half of 'the two readings agree' exists there. Every counter-proof is arithmetic"
        " over that one run's readings doctored in memory and starts no window",
    "test_391_the_camera_key_can_be_deleted": "[window-run] what it judges is that window's own time view"
        " against the session's track: which rows its default filter lays out once the camera is the selection,"
        " which diamond a click lands on, what the Delete key at that widget deletes, and the undo stack around"
        " those two presses - a host with no window has no grid to lay rows out in and no key to type at. The"
        " named operator's own face and the project bytes the session saves are read on a background host, which"
        " costs this row no window; every counter-proof is that one run's readings doctored on disk",
    "test_398_the_overlay_switch_owns_both_layers": "[window-run] what it judges is pixels the gpu renderer drew"
        " in a real window (the bone markers' four colours, the scene camera's gaze dot and frustum), the switch's"
        " own reading, the camera_gizmo reading, and the pick's answer at the gaze dot - a host with no window has"
        " none of those, and the viewport exists only in the program that links the interface layer. Every"
        " counter-proof is arithmetic over that one run's readings and pictures doctored in memory and starts no"
        " window",
    "test_388_the_camera_is_in_the_viewport": "[window-run] what it judges is pixels the gpu renderer drew in a"
        " real window (the camera gizmo's two colours, the dot's diameter, the frustum's lines), the pick's answer"
        " at those pixels, and the properties panel's own camera page - a host with no window has none of those,"
        " and the panel and the viewport only exist in the program that links the interface layer",
    "test_386_the_beat_owns_the_picture": "[window-run] what it judges is the clock the host keeps, the picture"
        " handed to a viewport widget and the frames that reach a screen (and do not reach one while the"
        " window is hidden): a host with no window has neither a widget to hand a batch to nor frames that"
        " reach a screen, and the counter the beat's hand-overs are read by is the host's own",
    "test_393_the_camera_page_is_writable": "[window-run] what it judges is the properties panel's own camera"
        " page: the cells it holds while a number is being typed into them (their values in the units a person"
        " reads), the perspective switch being clicked, and the picture the window's beat_viewport hands over - a host with"
        " no window has no property panel and no beat_viewport, so neither half of 'the panel drove the framing' exists"
        " there. Every counter-proof is arithmetic over that one run's readings or over the bytes on disk and starts"
        " no window",
    "test_390_the_camera_drag_holds_a_candidate": "[window-run] what it judges is the grab-a-camera gesture on"
        " a live viewport widget: g and a pointer move reaching the viewport's own gesture path, the candidate it"
        " holds (the camera_gizmo reading's source, look-at and gaze pixel - the same geometry the frustum is"
        " drawn from), and the two keys that end it (Esc, Return). window_key / gizmo_mouse / camera_gizmo exist"
        " only in the program that links the interface layer, and a host with no window has no viewport widget to"
        " hand a pointer to. Every counter-proof is arithmetic over that one run's readings doctored in memory and"
        " starts no window",
    "test_396_the_outline_has_a_context_menu": "[window-run] what it judges is that window's own structure-view"
        " menu: the items it holds and their enabled / checked state, which row a right click lands on, the"
        " selection the widget draws after a model was deleted, and the View menu row's tick next to the session"
        " cell - a host with no window has no tree, no menu and no selection to read. Every counter-proof is"
        " arithmetic over that one run's readings doctored in memory and starts no window",
    "test_394_the_view_attaches_to_the_scene_camera": "[window-run] what it judges is the attach cell through the"
        " window that carries it: the View menu row's own tick after a click, the batch the viewport widget really"
        " holds (upload / assembly / picking / scene), whether the camera gizmo is drawn and whether a click on its"
        " gaze dot selects it, and the three mouse gestures delivered as real pointer events to that widget. The"
        " menu, the widget and window_key / view_mouse / camera_gizmo exist only in the program that links the"
        " interface layer, and a host with no window has no viewport widget to hand a pointer to. Every"
        " counter-proof is arithmetic over that one run's readings doctored in memory and starts no window",
    "test_397_the_panel_shows_only_the_page_that_applies": "[window-run] what it judges is which page of that"
        " window's properties panel is on the panel, which the panel answers about its own widgets, and what happens"
        " when a script types into a cell of a page that is not there - a host with no window has no properties"
        " panel and no widgets to hide. Every counter-proof is arithmetic over that one run's readings doctored in"
        " memory and starts no window",
    "test_420_the_beat_is_one_call": "[window-run] what it judges is that window's own clock: the beat count it"
        " reports next to the cells one beat charges (the advance, the hand-over, the drawing and the widget"
        " refresh), and the world diagnostics of that same session across a switch back to the live preview. The"
        " clock lives in the window (a host with no window has no beat to report), the viewport ledger refuses"
        " without a real window, and the two arrival paths are that one session's own history. Every counter-proof"
        " is arithmetic over that one run's readings doctored in memory and starts no window",
    "test_422_a_render_frame_is_the_reproducible_picture": "[window-run] what it judges is a picture the window's"
        " own viewport pixels are drawn for, the live preview's own beats (beat_viewport is that window's, and a host"
        " with no window has no beat to walk the world with), and the world account around them: the two arms have to"
        " be one session's own history at one pixel pair, and the screenshot refusal this module reads is a"
        " LINK-TIME fact of the host that has no interface layer (an mmdm.exe run, which costs this row no window)."
        " Every counter-proof is arithmetic over that one run's readings",
    "test_428_the_range_shrinks_and_the_cursor_stays": "[window-run] what it judges is that window's own beat:"
        " after an edit that shrinks the live range, the batch the beat hands over (its frame, its instance count"
        " and its identity), the picture in hand, and that the window process prints no out-of-range sentence -"
        " beat_viewport and the viewport widget exist only in the program that links the interface layer, so a"
        " host with no window has no beat to judge. The byte products of that same edit are read on a host with"
        " no window (an mmdm.exe run, which costs this row no window). Every counter-proof is arithmetic over"
        " those two runs' readings doctored in memory and starts no window",
    "test_430_the_three_paths_leave_one_value": "[window-run] what it judges is what that window's own row and"
        " widget-level operators leave in the session: the menu row's landing and the structure view's row click"
        " exist only in the program that links the interface layer, and the playback switch's own reading is a cell"
        " that programs without that layer do not carry. The command line's arms are mmdm.exe runs; every"
        " counter-proof is arithmetic over those readings doctored in memory and starts no window",
    "test_399_the_two_drags_do_not_fork": "[window-run] what it judges is that program's own probe rows: the"
        " [PIXEL-OF] line is the only place the two bones' pixels, the world positions they were projected from"
        " and the view matrix come together, and the [NAV] line is the only place the assembly camera and the"
        " distance are printed for a gesture. pixel_of exists only in the program that links the interface layer,"
        " so a host with no window has neither that projection nor that navigation answer; and the comparison"
        " needs one session's own history (the same framing, the same drag, then the other view), which a second"
        " launch would not be. Every counter-proof is arithmetic over that one run's readings",
}

# 数窗口冷启的钩子按可执行文件名认，不依赖 PATH 与环境变量，任何机器上数的是同一件事
WINDOW_BINARY_NAME = "mmdm_gui.exe"

COLD_START_COMMAND_SAMPLE = 12

WINDOW_MODULE_MARK = "WINDOW-MODULE:"


def host_distribution_problems(windowless, reasons, budgets):
    problems = []
    for name in sorted(windowless):
        if not os.path.isfile(os.path.join(HERE, name + ".py")):
            problems.append("%s: tests/%s.py does not exist (every module in the host-distribution table has to really exist)"
                            % (name, name))
        if not str(windowless[name] or "").strip():
            problems.append("%s: the reason is empty (a module that moved to the host with no window has to say why its criteria read the same there)"
                            % name)
        if name in budgets:
            problems.append("%s: it is registered as running on the host with no window **and** as having a window cold-start budget (one module, one host)"
                            % name)
    for name in sorted(reasons):
        if not os.path.isfile(os.path.join(HERE, name + ".py")):
            problems.append("%s: tests/%s.py does not exist (every module in the host-distribution table has to really exist)"
                            % (name, name))
        reason = str(reasons[name] or "").strip()
        if not reason:
            problems.append("%s: the reason is empty (a module that stays on the host with a window has to name what it needs there and the host with no window does not serve)"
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
            with open(os.path.join(HERE, name + ".py"), "r", encoding="utf-8") as handle:
                text = handle.read()
        except OSError:
            continue
        if WINDOW_MODULE_MARK in text:
            found.append(name)
    return found
