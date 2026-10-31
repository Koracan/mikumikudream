#!/usr/bin/env python3
import os

HERE = os.path.dirname(os.path.abspath(__file__))


# 一次窗口调用 = 一次 mmdm_gui.exe 的进程启动，worker 在 spawn 那条缝上数真的 launch 次数，超预算即作废该模块结论
WINDOW_COLD_START_BUDGETS = {
    "test_13_gui_shell": (7, "smoke plus five entry points, one each: version / smoke / screenshot / python script; byte-identical command lines share one launch"),
    "test_14_viewport": (13, "the viewport family's **window** half: the pixel and RHI readings (viewport_render draws a frame and writes a PNG, rhi_probe asks this machine's backend, --screenshot, --smoke-test) and those two entries' own --help renders. 12 is what the worker's own counter reads: the data-path reading (viewport_dump) is an operator of the command line program, so it assembles the same bytes with no widget attached and costs no window at all (mmdm.exe does not link Qt)"),
    "test_15_timeline": (14, "the timeline's **window** half: the panel probe rows and the real-window runs, and byte-identical commands share one window. 14 is what the worker's own counter reads: the timeline reading (timeline_dump) and its named refusals answer on the command line program as an operator there, so they cost no window at all"),
    "test_16_selection": (32, "the selection / gizmo family: one window per family runs that family's whole string of ops, read back op by op; the gizmo export does not share. 32 is what the worker's own counter reads: what is left is the live-widget arms of the two mouse entries, those two entries' own --help renders, the duplicate-parameter family loop and the smoke arm; the gizmo reading itself (gizmo_dump: the pick family, the op grammar, the refusals) is an operator of the command line program and costs no window at all"),
    "test_18_keyframing_loop": (7, "the keyframing loop: the same op string shares one window. 7 is what the worker's own counter reads: what is left really draws (the gizmo_window arms and their PNGs, the two refusals of the real-window entry and the smoke arm); the gizmo reading and the viewport bytes are read from the command line program's operators, which cost no window at all"),
    "test_28_gui_screenshot": (28, "the screenshot family: one window each for size / font catalogue / written product (each run needs a **new** image), plus the screenshot operator that writes the window: one real-window run (the window geometry and the pixels are read together) and one headless run (the refusal); the operator is called from that run's own script, and its answer's data half is what the script prints"),
    "test_33_write_back": (1, "the write-back family: ONE window, and it is the probe entry's own contract"
        " (gizmo_probe refuses a data-path op by name and names gizmo_dump). 1 is what the worker's own counter"
        " reads: the same family's gizmo_dump runs are an operator of the command line program, which costs"
        " no window at all"),
    "test_34_session_camera": (1, "session camera: one window reads a string of ops (the smoke arm). 1 is what the worker's own counter reads: the timeline, viewport and gizmo halves of this family are operators of the command line program, which cost no window at all"),
    "test_36_session_honesty": (2, "session self-report: the probe arms with real fixtures get one each, and what is left is the live panel (the two timeline_probe runs). 2 is what the worker's own counter reads: the timeline and gizmo readings of this family are operators of the command line program, which cost no window at all"),
    "test_59_window_wiring": (26, "the window-wiring family: one window per family drives a string of ops and reads them op by op (the runs with real fixtures do not share); 'the row really lands on the operator' is read on a window with NO session (the operator's own refusal, versus the silent fall-through a direct session call would give). The project file the open-project action needs is built by the command line program's reading, which costs no window. 26 is what the worker's own counter reads after ticket 12: the same launches, plus ONE machine-readable exit of the window program (--api-json) that lists the operator face; whether a call is a reading or a doing is no longer judged here (ticket 07: the product's own verdict refuses a violation before it lands)"),
    "test_64_window_input_parity": (18, "input parity: one window per family drives a string of ops (what a live window does with mouse and keyboard input). The pixel each family picks on comes from the command line program's gizmo reading (an operator there: the same hit geometry, no window). 18 is what the worker's own counter reads after ticket 10: the same launches, plus ONE machine-readable exit of the window program (--api-json) that says whether a call is a reading or a doing - how many accounting lines it owes is read off that declaration, not off a verb list"),
    "test_67_help_is_visible": (15, "help visibility: byte-identical commands share one window"),
    "test_77_world_advance": (2, "the world-advance readings: two python-entry runs, one per profile (stable / none); the rest of that family is read off those two runs"),
    "test_82_i18n_catalog": (19, "the text catalog: one window per language reads a string of ops"),
    "test_87_gui_entries": (107, "the entry face of that window program: its entry list, the parameter table each of"
        " those 12 entries renders, the visibility partition, whether the internal entries stay callable, whether an"
        " entry refuses a name it does not declare, and whether the names its help starts a line with are the ones"
        " it declares -- every reading is one run of that program. 107 is what the worker's own counter reads for"
        " the module's four declared blocks (block by block, with the launch counter on: refusals 24 +"
        " declared-runs 10 + real-window-no-products 2 + everything-else 71). Ticket 02 changed the shape of the two"
        " costliest families (a criterion change, not a refactor): the refusals family used to start one process per"
        " (entry x name any entry declares) -- 433 launches, quadratic in the size of the product -- and is now two"
        " probes per entry (one name another entry or one of the old spellings owns, one invented name), 12 x 2 = 24;"
        " and the --help <entry> renders are memoised per stage inside the process: 13 renders (one first stage + one"
        " per entry) instead of one process per call site. Ticket 07 merged the help-vs-binary module into this one"
        " -- the two judged the same subject (what that program declares and what it prints) -- and in ONE"
        " block the 13 stage renders the help half needs are the same command lines the entry half renders. What"
        " ticket 07 changed in the criteria themselves: the help-vs-declaration difference is read off the names the"
        " help starts a line with (both directions, extra and missing both named) with a constructed non-zero site as"
        " its counter-proof; 'every declared name is really taken' is one probe per entry carrying every declared"
        " name plus a control name; and 'does this parameter take a value' comes from the declaration's own"
        " takes_value cell instead of a hand-copied list of flags. The three readings that left this program"
        " (timeline_dump / viewport_dump / gizmo_dump) are operators of the command line program now: they cost this"
        " row no window at all, and their own parameter tables are read there"),
    "test_88_viewport_entries": (17, "the entry points of the viewport family: the pixel and RHI readings (viewport_render's PNG, rhi_probe's backend) and those two entries' own --help renders. 17 is what the worker's own counter reads: the data-path reading (viewport_dump) is an operator of the command line program, so its parameter table, its named refusals and the bytes it writes are all read there and cost no window"),
    "test_150_the_view_state_names_are_operators": (3, "the view state as operators: THREE launches of"
        " that program, and no two of them can share one - one machine-readable exit (the operator tables,"
        " which is the only place set_language can be read from) and TWO offscreen windows. ONE carries the"
        " arms that are refused: the same request answered on the port path and on the python export path"
        " inside that one process, because 'the same code and the same sentence' needs both paths of the"
        " same session. ONE carries the three things really done (a camera move, a panel toggle twice, a"
        " language switch) together with the undo stack / save point / project file readings around them:" 
        " that session has to be loaded and saved first, and the readings are that session's own cells"
        " before and after"),
    "test_200_the_drag_produces_key_space_numbers": (2, "the key-space drag: TWO launches, and neither can share"
        " the other's window. ONE reads the pixel the bone sits on (pixel_of): that pixel is the pivot a drag has to"
        " start at, and a script cannot compute it, so the run that presses must be a run of its own. The other drives"
        " press / move / pixel_of / release / pixel_of at that pixel and reads the bone's world position twice - after"
        " the move and after the release - because 'the candidate pose the drag holds is the pose the key lands on' is"
        " a fact about two evaluations inside one live process. Everything else that module judges (the key-space"
        " numbers handed to the write-back, the world step, the rotation quaternion) is read from gizmo_dump, an"
        " operator of the command line program, which costs no window at all"),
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
    "test_254_the_row_identity_knows_its_model": (1, "the row identity's model dimension: ONE launch of the"
        " window program carries the whole string on one session (a two-model project opened, a structure row"
        " clicked by identity, the time view's three row levels read, the current model switched to the second"
        " one, and both views read again after the switch). What is judged on that launch is two live widgets'"
        " own row readings - which rows a tree holds and which rows a grid shows - so it cannot be read off a"
        " host that has no widget: the row model half of this module (the identity spelling, the two models'"
        " disjoint rows, the parent chain) is an operator of the command line program and costs this row no"
        " window at all, and it is read on hosts with no window"),
    "test_199_the_capability_table_lands": (2, "the capability table: TWO launches of the window program,"
        " and neither can share the other. ONE is a real window whose script reads the table's own reading and"
        " then clicks every menu cell once: what a menu row really lands on and whether the input entries answer"
        " as themselves is only readable inside a process that built that window. The other ONE is that same"
        " exe's machine-readable exit (--api-json): the operator table is a link-time fact, so the two exits"
        " have to be read in their own processes, and the names that live in the interface layer (set_language,"
        " the input operators) are only in the table of the program that links that layer"),
    "test_124_session_actions_are_operators": (3, "the session actions as operators: one window for the script entry (the mmdm module builds the interaction context out of that session binding), one offscreen control port that answers run_operator for a session action, refuses the two window actions by name, and answers the execute path, and one machine-readable exit of that same window program: which operators that version has is a link-time fact, so the window version's own operator table is only readable inside it, and this criterion compares it with the command line one operator by operator (ticket 02 moved the window actions out of the session declaration table and into that layer's own list)"),
    "test_126_the_account_and_the_front_end_record": (4, "the two accounts: three windows, no machine-readable exit (ticket 07 removed the --api-json launch: whether a call is a reading or a doing is the product's own verdict, not this module's). ONE window probe drives one script of"
        " calls (the session-semantic triggers, the window's own ones, and one refused one) and reads each call's"
        " account/record deltas, the summary counts and the status bar cell off that single run; ONE offscreen"
        " control port answers run_script (the account's slice in the run answer, and the count cell read through"
        " the state operator) and one run_operator for that count; and ONE window probe drives the host face's own"
        " fifteen calls (the six view-state ones and the nine bookkeeping ones, ticket 06) - a different script"
        " cannot share the first probe's window (that run has to stay the green string of triggers, and its"
        " counter is one line per call), so it is one launch of its own. Every counter-proof of this module is"
        " arithmetic over those readings and starts no window at all"),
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
        " window at all -- mmdm.exe does not link Qt -- and they have moved to"
        " tests/test_141_the_command_line_declares_its_answers.py"),
    "test_134_the_port_declares_what_this_host_serves": (2, "what a host serves is declared by that host's"
        " own side: two launches, and neither can share the other's window. ONE is the window program's"
        " machine-readable exit (mmdm_gui --api-json) -- it builds no window, but it is one start of that"
        " exe, and it is the only place the second table (the interface layer's half) can be read from."
        " The other ONE is an offscreen window with its control port: the status answer of a host that has"
        " that layer, the three on-demand requests answering with their own blocks, and an ordinary answer"
        " carrying none of them. Those two launches are the whole module now: the arm that ran on the other"
        " host (a background host built by mmdm.exe, which does not link Qt) and the command line's own exit"
        " have moved to tests/test_141_a_run_keeps_no_window.py"),
    "test_135_the_windowless_host_edits": (1, "the named refusal on a host that has no window is worded"
        " word for word the same on a host that has one: ONE offscreen window with its control port is the"
        " whole module now -- that one launch reads the same refusal on the port path and on the python"
        " export path, and that the row which only needs the session still runs on both hosts. The arm that"
        " ran the whole chain (load, scrub, edit, undo, export) on ONE background host is mmdm.exe, which"
        " does not link Qt and cost no window cold start at all; it has moved to"
        " tests/test_141_a_run_keeps_no_window.py, and what is read there is that the very same"
        " refusal is worded word for word the same on the host that does have a window layer (through the"
        " port path and through the python export path inside that one process), and that the row which"
        " only needs the session still runs on both hosts"),
    "test_138_run_script_really_runs_on_a_windowless_host": (1, "one script, two hosts: the whole point is"
        " that the SAME script request answers on a host that has no window layer and on one that has it."
        " The first host is a background host (mmdm.exe --session start), which costs no window cold start"
        " at all -- and it is where this ticket's own readings live (the script really running and driving"
        " that host's session, the one capability refusing by name while the request itself runs, and the"
        " kill that ends a run-away script). The ONE launch is an offscreen window with its control port,"
        " and it cannot share anything with the background host: 'the two answers are the same byte for"
        " byte outside the process cells' has to be read from two processes, so a second host is the"
        " minimum (a fresh launch would be yet another host, not the same one)"),
    "test_129_one_name_two_paths": (3, "one name with two paths: the three launches cannot share a window."
        " ONE script entry runs both faces of that name in the same session (the bytes they write, the"
        " refused switches of the other path, the shape switch's two values, the pin's three values, and"
        " one answer per path so the data half of each can be read), which is why the window is where the"
        " whole string lives. ONE window probe drives the console front end's own invoke. ONE offscreen"
        " control port answers run_operator on both paths. The headless path's readings (the recorded"
        " sha256 and the six refusals) start no window at all: mmdm.exe does not link Qt"),
    "test_132_typed_operator_parameters": (2, "the parameter type grid: ONE offscreen control port"
        " (the same ill-shaped value answered on both execution paths, the same value through the window's"
        " own script entry on that session, and the 'nothing was done' cells read before and after),"
        " plus ONE script entry whose refusal escapes (that entry is a process of its own: the escaped"
        " refusal's code is the process code and cannot be read off the port's window). Those two launches"
        " are the whole module now. Everything else this module used to read (the machine-readable exit,"
        " every operator's help, both command-line fronts, the Python face's own refusals and the one"
        " product all three faces have to agree on) started no window at all -- mmdm.exe does not link Qt --"
        " and has moved to tests/test_141_the_command_line_declares_its_answers.py"),
    "test_144_the_cursor_parks_on_the_old_frame_or_the_named_one": (1, "ONE window probe (one --script) drives the whole"
        " string on ONE session (the real fixtures opened, the cursor moved away from the frame the handle"
        " request was pinned to at load time, the read-only path taken, the cursor moved again, the read-only"
        " path taken again) and every reading is that one run's own cells: the cursor after an op comes off"
        " the [STEP] row the probe prints once that op has returned, and the frame the answer named comes off"
        " the [PIXEL-OF] row printed right after it. The two reads are not two windows: they are two steps of"
        " one session's own history, and a second launch would be another session's cursor. Every"
        " counter-proof of this module is the same judging function fed doctored frame numbers (a third"
        " landing place, an unread cell, an empty set of readings) and starts no window at all"),
    "test_89_session_source_group": (35, "the session source parameter group on the window side: byte-identical commands share one window; the probes with real fixtures get one each. The three readings' own parameter tables (and their no---model verdicts) are read on the command line program's operators, which cost no window"),
    "test_130_quit_with_save_prompt": (8, "the quit prompt and the one built-in script both entrances use:"
        " eight mmdm_gui.exe launches, and no two of them can share a window. ONE window probe drives the whole"
        " menu path -- a clean quit (asked about nothing, with an answer queue that cannot answer anything),"
        " then the edit that makes the session dirty, then the three branches one after another (save: the script"
        " it lands on asks a path because the session has no landing place yet; discard; cancel), then the menu"
        " row of that same script (it asks for no path any more: the session has one), then a closing op that"
        " takes the last answer of the queue -- and every criterion of this module reads that ONE session's own"
        " readings (the save point moves forward on the load / on the successful save / on the edit, and the"
        " answer indices show which click asked and which did not; every one of them has to be the same session"
        " one step after another). TWO more launches are the window's close route: one window takes the cancel"
        " branch and then the discard branch (both go through a real Qt close event, and 'the window really"
        " closed' is a LIVE widget reading, so each close needs its own event), and one window has nothing"
        " unsaved at all ($MMDM_FILE_DIALOG_ANSWERS is not armed there: asking would be a named refusal, so 'it"
        " asked nothing' is read as 'this run is still green'). ONE more launch is the save branch that fails"
        " (the fed path sits in a directory that does not exist): that run is a NAMED refusal and the reading"
        " has to hold the window open. ONE more is the question that CANNOT BE ASKED (nothing unsaved -> no:"
        " unsaved changes plus an unarmed answer queue under the offscreen shell): that run is a NAMED refusal"
        " AND it has to finish at all (a modal exec() under a headless platform never returns, so 'this run"
        " ended' is the reading for 'not one modal was built offscreen'). The last THREE used to be the"
        " counter-proofs, one launch each (the question dropped, the save point folded to always-clean, folded to"
        " always-dirty); those runs are gone with the switches that carried them, so every counter-proof of this"
        " module today is the same judging functions fed doctored readings and starts no window at all. (There"
        " were four: the one that sent the save branch round the script is gone with"
        " ticket 07 -- an interface-layer call of the session's own save does not compile any more.)"
        " The reachability reading of the modal branch -- which read the guard and the"
        " one source of truth in the sources, with four counter-proof arms patching a copy and starting no"
        " window at all -- has moved to tests/test_141_the_sources_say_it.py"),
    "test_128_two_python_exports": (5, "the two Python exits are read off five mmdm_gui.exe launches: (1) the machine-readable exit (mmdm_gui --api-json), (2) the script entry (mmdm_gui python --script -- that one process imports both modules, asks one question with a closed set of answers, asks for one path and takes the three refusal arms; the answer queue is read once per process, so every arm has to run in that one process), (3) the same exit again in an EMPTY working directory (what it leaves on disk is only readable there) and, for the pure-read reading to have a control group, (4) the same exit again under a platform name Qt cannot initialise (it has to stay green and byte-identical) plus (5) the entry that really does build a window under that same name (it has to fail -- otherwise \"no window was built\" cannot be told from \"the platform happened to work\"). Five is the minimum: the exit starts no interpreter at all, so the module surface can never be read from it, and none of launches 1-3 can carry a different working directory or platform name. The command line side (its own --api-json, and the import probe that has to fail by name) is plain processes"),
    "test_91_console_and_executor": (31, "the console: one window per family reads a string of ops; the console output is fed one line at a time. 31 is what the worker's own counter reads for this module after ticket 08 (the counter is the judge: one launch more and this module's verdict is void). The launches that cannot share a window with anything else: the interpreter captures what the script prints (one window drives the whole string of ops: print, echo, crash, no-stdout, restore) and the script entry prints into its own text (the entry is a process of its own: two launches, one that prints and one that prints then crashes). Ticket 02's two injected runs are gone with the acceptance switch ticket 08 removed (each one fed one broken text, and that switch was read from the environment once per launch, so the two texts could never share a window either)"),
    "test_60_file_actions": (20, "the file-action family: ONE window per family drives that family's whole string"
        " of calls (one script per family), and every criterion reads its own call's readings off it ([STEP] /"
        " [STATUS] carry the call index; the [DIALOG] rows are read by call index through the module's dialogs_of,"
        " which makes the caller name the calls that ask one, so a missing or an extra row is red). The families: the two import entries (one string -"
        " the two 'wrong kind of file' refusals run on the same two entries, and the four triggers that read the"
        " same answer queue), the four 'no session yet' refusals in one string, the two 'the project file is"
        " broken / the motion is missing' refusals in one string, the two 'save into a directory that does not"
        " exist' refusals in one string, the project-open string (three criteria read its op 0 / op 1), and the"
        " two contract criteria that read the very same trigger command line. 20 is what the worker's own counter"
        " reads for this module after that rewrite (it read 34 while every assertion started its own window, and"
        " the budget then was 31 - the number was not the criterion, the shape was). The launches that cannot"
        " share: the two runs that WRITE A NEW PRODUCT, one each (the built-in save script and the op that writes"
        " the other copy of the same product - a byte-for-byte comparison needs two new products), the"
        " save/load/save byte-identical run, the real-asset round trip (two: it saves once and then reads that"
        " file back and saves again), the timeline_dump that is compared against a window load, the answer queue"
        " that is EMPTY (a different injection), the three headless clicks with no injection at all, the one-off"
        " probes (--smoke-test and the parse-time refusal), and the single open-model run whose status bar is read"
        " while the process is still green (a family that carries a refusal cannot be that arm: its rc is not 0)"),
    "test_61_the_structure_view_and_properties": (22, "the structure view and the properties panel: one window per family drives a string of ops and reads them op by op, plus one --smoke-test launch whose viewport size the pixel derivation needs. The gizmo reading the picked pixel comes from and the --api-json exit that names edit_pose's declared component values are the command line program's, which costs no window. 22 is the ceiling the worker's counter enforces on those launches; the render of that entry's own help is gone (ticket 13), so no help page is launched here any more"),
    "test_62_viewport_timeline_binding": (25, "the viewport/timeline binding: one window per family drives a string of ops. 25 is what the worker's own counter reads: the two arms that reconcile a probe's pixels against the viewport bytes read that reading from the command line program's viewport_dump operator, which starts no window. Ticket 03 removed the --api-json launch, the accounting-line read and the help-versus-declaration render; the window families are what this count covers"),
    "test_63_export_baked_vmd": (21, "per-frame export of the bake: one window per frame (that is precisely what this family judges), the rest share; 21 is what the worker's own counter reads now that the materialise step runs the command line program (22 before that)"),
    "test_65_physics_in_the_window": (35, "physics in a real window: one window per family drives a string of ops and reads them op by op"),
    "test_66_viewport_navigation": (23, "viewport navigation: one window per family drives a string of calls (one script shares one launch), and the real-window arm adds one launch that draws that string and writes one PNG. The pixel an arm clicks comes from the command line program's gizmo reading, which costs no window. 23 is the ceiling the worker's counter enforces on those launches; no help page is launched here any more (ticket 13 removed the renders, and with them the help's parameter set read against the declaration)"),
    "test_68_export_progress": (6, "export progress: one window per family drives a string of calls (one script); the point-by-point progress sampling shares that one launch. 6 is what the worker's own counter reads for this module (ticket 08's full-tier reading: measured 6, the table said 7 - the number is the counter's, not a hand-copied constant; one launch more and this module's verdict is void)"),
    "test_69_strings_point_at_real_things": (1, "the things the box names: 1 is what the worker's own counter reads -- the walkthrough rows are the command line program's timeline reading (an operator there: no window), and what is left of this program is one window run"),
    "test_70_atomic_bake_products": (3, "atomic write of bake products: one window per family drives a string of calls (one script). 3 is what the worker's own counter reads: the motion bytes the command line bake needs are materialized by that program's timeline reading (an operator there: no window)"),
    "test_92_control_port": (4, "the port's own contract, one window per family: the three reporting places (the stdout line / the file in the portable data directory / the status-bar cell) and the field set of an ordinary answer are read on one window; the three refusals that have to have done nothing share one; the misspelled-field refusal is one; the loopback-only binding is one. The client-shape arm (the fake server that only reads) starts no window at all, so it buys nothing here"),
    "test_92_kill_and_the_control_class": (4, "the control-class answers and the two kill families. One window each: the control-class arm (a window whose session really had readings first, so 'that answer carries none' is judged and not accidental); the kill that ends a run-away script while the window's thread is wedged; the kill that stops a cancellable long export **held open on the product's own hold seam** ($MMDM_EXPORT_HOLD: that export parks at its first frame progress boundary and the criterion releases it, so nothing here races a short bake); and the send-fault arm - that one pays its own launch because the window has to be started with $MMDM_CONTROL_PORT_SEND_FAULT=error,zero (a switch the wire thread reads before it starts), so that a send() that fails with a Win32 code and a send() that returns 0 bytes each happen exactly once there"),
    "test_92_limits_and_preferences": (7, "the three limits, the preference switch, the long task's status bits and the large response. The three-limits arm is one window (the three limits it reports, the timeout refusal that has to reach the client, the four levels of concurrent connections and the partial-send continuation all share it). The preference switch is four launches that cannot share, because each is a different answer about the same one line: a fresh install with no preference file, the preference file saying off, a value the file does not recognize, and the command line switch --no-port. The long-task status arm is one and the large-response arm is one"),
    "test_92_what_the_port_runs": (3, "what the port runs, one window per family. The operator arm (the same operator and the same parameters on the command line and through the port, compared word for word and byte for byte) is one; the script arm (the inline form and the file-path form on one window, so the two answers are compared against each other) is one; the port's invoke-edit arm (its own session with its own undo stack) is one. Those three are the whole module now: the executor arm that only read the sources and started no window was deleted with the rest of the source-reading judgements, and what it used to stop (the executor and the stepper being named once) is a link-time shape today"),
    "test_92_window_follows_the_port": (4, "the window and the port, one window per scenario. The window-follows-the-port arm is one window that runs the whole string of nine requests (load / set_frame / status / a misspelled field / kill / an invoke edit / a status / an undo) with a live widget reading before and after every one of them; the idle arm (two on-demand window readings on one window) is one; the modal arm (a dialog the window itself puts up while three requests are on the wire) is one; and the arm whose window thread is held is one: it parks an export on the product's own hold seam ($MMDM_EXPORT_HOLD, load ticket 08) so that 'that thread is busy right now' is constructed and the port is judged while it is, instead of racing a window of wall clock"),
    "test_98_mcp_can_act": (4, "the mcp verbs that can act: one offscreen window serves the operator / script / undo / refusal families, one real-display window carries the two pictures the wrapper writes of that same window (their pixels have to differ after an edit made through the wrapper), and two headless script-entry runs print the two named refusal sentences the wrapper has to pass through (missing window and missing session - the non-Qt front end speaks a third one, because it holds no session at all, and that one is judged too, as a different sentence),"),
    "test_99_mcp_kill": (1, "the wrapper's kill verb: one window process for the whole module - the run-away script that wedges its thread, the kill that is answered anyway, and the status readings before and after all happen on that one window; the wire shape and the byte-for-byte pass-through (no window at all: the criterion builds its own stub port) has moved to tests/test_141_a_run_keeps_no_window.py, so that one window is the whole module"),
    "test_103_world_start_points": (3, "the world's two starting points: THREE launches, and they are the script entry's"
        " three edit arms (real-time / export / real-time-with-start-at-that-frame, which are each other's control group)."
        " Everything else this module judges is either a pair of timeline_dump arms -- which are an operator of the command"
        " line program since ticket 04 and start no window at all (the two --preview arms, the deterministic rerun, the"
        " default run, the refusal of a --preview name that is not one of the two, the project-file pair, and the two"
        " 'walked forward to that frame' controls) -- or a text criterion that starts no process. 3 is what the worker's"
        " own counter reads"),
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
    "test_111_one_world_machinery_two_policies": (4, "one world-advancement machinery with two policies: FOUR launches -- the "
        "4 script-entry arms (real-time / export / export-started-at-that-frame / the weakened counter-proof), one window "
        "each because each injection is read from the environment once per process. The eight timeline_dump arms of the "
        "same family (frame-rewound: export backwards / the direct scrub that is its control / real-time / the weakened "
        "counter-proof; world-inputs: the control without a seam / injected / injected-none / the weakened counter-proof) "
        "are an operator of the command line program since ticket 04: they read the same facts and start no window at all. "
        "The continue-on-the-same-frame criterion and both text criteria (physics_probe is a plain process, "
        "no window at all) have moved to tests/test_141_a_run_keeps_no_window.py and"
        " tests/test_141_the_sources_say_it.py"),
    "test_112_the_mode_is_a_session_cell": (5, "the preview mode is a cell of session state: ONE offscreen control port runs the whole string of requests (the default cell, the set-value switch, the refused unknown name, the undo stack over a switch, the project file and the three faces that read the same cell), ONE **real-display** control port proves a real window defaults to the real-time preview, ONE offscreen python-entry run triggers the GUI menu action and prints the state line and the status bar, and TWO script-entry runs judge the entry parameter --preview (one that names the mode, one that names a bad one). Five launches is the minimum: each of them answers a question the other four cannot (the port surface, the real-window default, the menu and the status bar, the entry parameter's good arm, its refusal arm)"),
    "test_110_first_press_shows_the_session": (1, "the first press of the shutter after a port-driven cursor move: ONE **real-display** window"
        " runs the whole string of requests -- it opens the pendulum fixture, moves the cursor twice, and presses the shutter twice on each of those"
        " two frames, reading the on-demand widget reading before and after every press -- and every criterion reads that one window's own answers"
        " plus the PNGs it wrote. One window is the point: the reading is that all four presses (and the unhanded reading taken before them) happen"
        " on ONE session, and the second press of a frame can only be the same bytes as the first if nobody handed the window the session in between."
        " A second launch would only buy the same reading twice. It has to be a real display: offscreen is a shell with no pixels, so that command"
        " refuses by name there and there is no picture to compare (that half is judged elsewhere)"),
    "test_366_the_window_paints_nothing_until_the_appearance_is_named": (3, "the batch a window holds before it is"
        " named, and the batch a real-time window draws with nobody naming it: THREE **real-display** windows, and"
        " they cannot share one - ONE opens the fixture in the export preview and only then names the appearance"
        " (the reading before the naming is the subject: that window holds no instance of the fixture, and nothing"
        " moves over 400 readings while nobody names it), ONE names the appearance in the same request as the"
        " opening (the batch it holds is the reference the other arm's batch is compared against, byte for byte),"
        " and ONE stays in the real-time preview it started in, opens the fixture and reads what the resident beat"
        " painted by itself, then moves a frame through its own frame box and reads again (no appearance request,"
        " no click). Three processes is the point: 'the same bytes whether or not the window sat empty first' is a"
        " fact about two windows of the same session state, and 'the real-time preview paints itself' is a fact"
        " that only holds in a process that runs the resident beat - a second request on one window would only be"
        " the same window twice"),
    "test_367_the_answer_that_says_it_painted": (2, "the counter-proof of the window that paints before the"
        " appearance is named: TWO **real-display** windows, and they cannot share one - ONE opens the fixture and"
        " only then names the appearance (its two readings bracket the naming: the pre-naming one is the control"
        " the doctored one is built from, the post-naming one is what a batch of this session is), and ONE names"
        " the appearance in the same request as the opening (the picture it draws is what the other arm's picture"
        " is compared against). Two processes is the point of the second arm, exactly as in test_366: 'the"
        " counter-proof changes when the picture is drawn, not what the picture is' is a fact about two windows of"
        " the same session state"),
    "test_377_the_deleted_names_move_no_answer": (1, "the five switches this program no longer reads: ONE"
        " offscreen window of that program (its python entry) carries the whole script - five calls, and the"
        " readings after every one of them are that window's own (the properties state cell, the time view cursor,"
        " the pose fields and the pixel pair the assembly was built for). It is one launch because the five names"
        " are set in that one process's environment: the subject is 'the answers do not move when those names are"
        " there', and every counter-proof is that run's own readings doctored in memory, so none of them starts a"
        " window"),
    "test_113_the_viewport_entries_take_the_preview": (3, "the viewport (gizmo) entries take the same preview"
        " parameter as the timeline family: THREE --help renders -- one per entry whose parameter table is compared"
        " word for word (the timeline family's reference entry and the two viewport entries left in that program),"
        " because that criterion reads what each entry really prints. 3 is what the worker's own counter reads. The"
        " two gizmo_dump runs of one and the same viewport script (one per preview name) and the refused --preview"
        " name are an operator of the command line program, which costs no window at all"),
    "test_116_edits_read_the_pose_before_physics": (2, "the viewport's mouse edits read the pose from BEFORE physics"
        " writes back: TWO launches, and they are the same panel edit through the script entry, one per preview name"
        " (that entry is a process of its own and each arm's own readings are the comparison's two sides). 2 is what"
        " the worker's own counter reads: the three geometry arms (two --profile stable, one per preview name, plus"
        " the no-world reference) and the two gesture arms are gizmo_dump runs, an operator of the command line"
        " program, which costs no window at all"),
    "test_114_the_world_keeps_running": (3, "in the real-time preview the world keeps running on its own beats: ONE"
        " **real-display** control port carries the whole family of readings -- it is built hidden for the first seconds"
        " (the named injection $MMDM_WINDOW_HIDDEN_MS), so 'it stops while the window is not visible' and 'it carries on"
        " once it is visible again, without making up the time it was stopped' are read on the SAME window, together with"
        " the standing window that keeps the world running while the cursor does not move, the export preview that keeps"
        " it still, the scrub / edit / undo / redo that never reset the world, the session that is not there at all, and"
        " the resident beat's own phase name -- every one of them from that one window's own answers -- plus ONE offscreen"
        " python-entry run (one --script) that pushes frames with the play operator and prints, op by op, that the frame moved and that each frame"
        " carried its own physics, plus a SECOND offscreen python-entry run (its own --script) that pushes the same frames one by one instead"
        " of playing them. Three launches is the minimum: the phase block is only answered by the control port and"
        " playback is only driven by the probe's play op, and the third one buys the reading that catches the resident"
        " beat running inside the playing half -- the world the ticks walked to must be the world pushing the same"
        " frames gives (world / bone / pose / vertex identity, all four equal); with that beat also running the clocked"
        " arm carries one frame's physics too many and the two arms part"),
    "test_117_the_real_time_criteria_and_their_anchors": (3, "the criteria of this family and their anchors: every"
        " criterion reads on-demand READINGS (the viewport identity, the hand-over count, the phase names, the world"
        " frame, the session state, and the two things a request can name -- appearance() and evidence()); not one of"
        " them reads pixels, so the fast tier never has to wait for a window's pixels (the pixel one is in the full"
        " tier, in the packaged acceptance, and pixels lag one event-loop round). Three launches is the minimum: ONE"
        " **real-display** control port (the real-time preview's own beats: the named appearance and the hand-over"
        " count move while the cursor, the viewport's frame and the world frame do not, the world frame stays ON the"
        " cursor's frame, and after switching to the export preview a cursor move leaves the two cells apart -- all of"
        " them from that one window's own on-demand readings) plus TWO script-entry arms of ONE and the same script"
        " (--preview real-time, then switching to export halfway / --preview export all the way): each arm's own"
        " evidence is that comparison's two sides, so no two of them can share a launch. Those three launches are"
        " the whole module now: the two text criteria and the three counter-proofs of the product path started no"
        " window at all and have moved to tests/test_141_the_sources_say_it.py"),
    "test_115_menu_face": (1, "the menu face of those same two commands: ONE python-entry run clicks the menu item --"
        " it has to carry the same command name, really run it, and refuse by name outside the real-time preview --"
        " and that face is only readable through the probe"),
    "test_115_seed_transient": (2, "the seed transient: TWO launches -- the two arms of that family which name a"
        " frame: the real-time world seeded at the start frame, and the reset whose world lagged its cursor (it reads"
        " the bytes of the frame the reset seeded). Both are script entries; the two timeline dumps of the same"
        " family are an operator of the command line program and start no window at all"),
    "test_115_start_frame_hint": (3, "the start-frame hint: THREE script entries, each a different opening"
        " declaration and therefore a different session -- all-export (the reference), real-time + --start N (the"
        " arm whose answer has to carry the named hint, and the twin of a world seeded on that frame), export +"
        " --start N (the arm that must not)"),
    "test_115_switching_and_resetting": (2, "switching and resetting the physics: TWO launches -- ONE offscreen"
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
    "test_121_the_digest_operator": (2, "the digest operator (the one place that computes a content digest on"
        " request): one offscreen window runs the whole string of requests -- the three scopes against the values"
        " today's producers hand over (read from that same session), the two phase brackets (a command that"
        " changed nothing, and the digest request), the two pin refusals, the unknown scope, and the before / after"
        " of one real edit -- the 64 digits of that frame's digest are read from one timeline_dump run, which"
        " is an operator of the command line program since ticket 04 (the port has no reading for it, and that"
        " operator starts no window at all), and one"
        " python-entry launch runs the third face (the console entry, i.e. the very same operator execution, on its"
        " own session). Two launches is the minimum: the port's fixtures and the console's own session cannot be the"
        " same process (the frame digest no longer needs a launch of its own), and every criterion reads those runs'"
        " own numbers"),
    "test_152_one_command_one_png": (1, "the two-arm reading: ONE window writes the whole window as a PNG"
        " (the python entry, one script of three calls), and that single picture is the second arm the model's own size is compared"
        " against. Every other criterion of this module - the one command's own picture, the same command"
        " twice, the two refusals, the grid, the background's commonest colour and the assembly's own report"
        " (viewport_dump) - is an operator of the command line program, which starts no window at all"),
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
        " them can share a window: one picture is one run (--shot writes the window once, at the end of that"
        " run), so every arm of every difference is a launch of its own. THREE arms read the grid and the axes"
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
    "test_165_the_gpu_culls_the_back_face": (1, "ONE real-display window with its control port carries the"
        " whole module: the two fixtures' three blocks are opened on that one session, and the four pictures"
        " (two views x the gpu arm / the cpu arm) are four render_frame requests on it - the second view is one"
        " camera orbit of that same session, so a second launch would be a different camera and a different"
        " session. 1 is what the worker's own counter reads. The expected colours and the normals that decide"
        " which block belongs in a view are read out of the fixture's PMX bytes by the criterion itself, and the"
        " camera's eye / look_at is the command line program's viewport reading (that program links no Qt, so it"
        " starts no window at all); every counter-proof is arithmetic over readings it builds"),
    "test_167_the_blend_and_the_draw_order": (1, "ONE real-display window with its control port carries"
        " the whole module: the two samples are opened one after the other on that one session, and the four"
        " pictures (two samples x the gpu arm / the cpu arm) are four render_frame requests on it - the two"
        " samples have to be drawn by the same session's camera and their overlap colours are each other's"
        " control arm, so a second launch would only buy another camera. 1 is what the worker's own counter"
        " reads. The camera those readings are measured against is the command line program's viewport"
        " reading (mmdm.exe links no Qt, so it starts no window at all), and every counter-proof is arithmetic"
        " over readings the criterion builds itself"),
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
    "test_168_the_toon_ramp_and_the_specular": (1, "ONE real-display window with its control port carries the"
        " whole module: two copies of the sample are opened one after the other on that one session, and the two"
        " pictures (the sample as authored / the same sample with one more built-in toon slot) are two"
        " render_frame requests on it - the second copy's log count has to be read against the first one's on"
        " the SAME session, so a second launch would only buy another camera. 1 is what the worker's own counter"
        " reads. The camera the pictures are measured against is the command line program's viewport reading"
        " (mmdm.exe links no Qt, so it starts no window at all), and every counter-proof is arithmetic over"
        " readings the criterion builds itself"),
    "test_171_the_ambient_and_the_substitute_ramp": (1, "ONE real-display window with its control port carries"
        " the whole module: the sample is opened once on that one session and the single picture is one"
        " render_frame request on it - both blocks (the one that declares an ambient colour and the one that"
        " takes the substitute ramp) are read out of that one picture, so there is nothing to launch twice for."),
    "test_169_the_sphere_maps": (1, "ONE real-display window with its control port carries the whole"
        " module: the sample and one copy of it are opened on that one session and the three pictures (before"
        " the camera orbits / the copy that declares one more subtexture / after the orbit) are three"
        " render_frame requests on it - 'the same block samples somewhere else once the camera moved' and 'the"
        " count in the line follows the frame' are one session's own history, so a second launch would be"
        " another camera and another session."
        " 1 is what the worker's own counter reads. The camera the pictures are measured against is the command"
        " line program's viewport reading (mmdm.exe links no Qt, so it starts no window at all), and every"
        " counter-proof is arithmetic over readings the criterion builds itself"),
    "test_175_the_batch_shares_the_asset_geometry": (2, "TWO offscreen windows carry the whole module,"
        " and neither of them can share the other's: ONE with its control port carries the session that holds a"
        " loaded model (the appearance reading's own asset geometry cells, the batch identity, the handover"
        " count all come off that one session), and ONE window probe carries the string of ops that really hands"
        " the scene over (the vertex buffer pool's own readings - how many blocks it ever had to ask for, and"
        " how many times it wrote into a block somebody else was holding - can only be read where the viewport"
        " really holds a block, and the probe is the one path that hands the scene over). 2 is what the worker's"
        " own counter reads: the accounting arm (the viewport dump and its whole-stream bytes) is an operator of"
        " the command line program, which links no Qt and starts no window at all, and every counter-proof is"
        " arithmetic over readings the criterion builds itself"),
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
    "test_181_the_shot_entry_draws_the_frame": (4, "FOUR launches, and no two of them can share one:"
        " TWO real-display runs of the render entry (the shot itself, and the same shot with the model moved"
        " behind the camera - the model pixels are the difference between those two pictures, so both are"
        " needed), ONE real-display window probe (the whole-window picture the second arm compares against),"
        " and ONE offscreen run of the same entry (the headless platform has to keep refusing it by name and"
        " leave no PNG behind). 4 is what the worker's own counter reads: every counter-proof of this module is"
        " arithmetic over readings the criterion builds itself"),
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
        " state side after every step of one string of actions) together with the flush arm against the real"
        " upload ledger. THREE is what the worker's own counter reads: every counter-proof of this module is"
        " arithmetic over readings the criterion builds itself (the widget side left on the step before, a"
        " stale flush, a lying ledger), so none of them starts a window"),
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
    "test_183_a_call_is_a_reading_or_a_doing": (2, "TWO launches of the window program, and they cannot share"
        " another: ONE machine-readable exit (the per-operator reading cell is a link-time fact, so it is only"
        " readable inside the program that has the interface layer's operators), and ONE offscreen python entry"
        " that calls every parameterless invoke operator once and prints each call's own conclusion together with"
        " the session account's own count before and after it. The third launch carried the two counter-proof"
        " injections; both of those injections are gone from the product (ticket 02/03), so the launch went with"
        " them. 2 is what the worker's own counter reads: every counter-proof of that module is arithmetic over"
        " readings the worker builds itself"),
    "test_193_the_ik_graph_comes_from_the_model": (1, "ONE launch of the window program, and it cannot be"
        " shared with anything: the whole window route is one offscreen python entry that presses the menu row,"
        " grabs an IK handle on the viewport's own pixels and saves project files between the steps, so every"
        " reading of that route comes off one session's own script. 1 is what the worker's own counter reads:"
        " the other route of that module is the host with no window (one mmdm.exe, which links no Qt), and every"
        " counter-proof is arithmetic over those two runs' own readings"),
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
    "test_252_the_line_a_call_lands_is_its_own": (1, "the books: ONE offscreen window carries the whole string"
        " (the two steps that settle a held number and the three plain steps after them); what it judges is which"
        " accounting book grew when one call ran another one inside itself, and a host without a window has neither"
        " a session account nor a front-end record"),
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
    "test_262_the_fixed_axis_bone_only_turns_around_its_axis": (1, "the fixed axis: ONE offscreen window"
        " carries the whole string, because the gesture under test is one session's steps one after another (press"
        " r, move the pointer, press an axis key, re-select a row to read the other bone's panel, drop it, open the"
        " next model). Every step's premise is the candidate the step before it holds, so a second launch would"
        " be a second session. The rest of the module is gizmo_dump runs and one export pair -- operators of the"
        " command line program, which cost no window at all -- and they are where the per-bone candidate"
        " quaternions, the drag entry's own skipped list, the frame pose digests and the delivery bytes live"),
    "test_257_the_morph_weight_becomes_something_you_can_write": (1, "the morph weight's own slice: ONE offscreen"
        " window, and it carries only the arm that needs one - the Return refused while the resident beat runs"
        " (play_pause is the time view's own switch, so a host with no time view cannot start the beat, and the"
        " refusal is one session's own cell). Every other arm of that module is one windowless host's run_operator"
        " answers and the VMD / project bytes those runs leave behind, which cost no window at all"),
    "test_263_the_time_view_stops_rebuilding_its_cells_every_beat": (1, "the cells: ONE window carries the whole"
        " string (the paused beat wait, the row filter switch, the three pixel round trips, the two key-count arms"
        " and the current model switch), because every reading is that one widget's own two counters, the beat"
        " count of its own clock and the pixels of that one window. The sample motions and the two-model project"
        " come from the command line program, which costs no window at all"),
    "test_266_the_counts_take_over_from_the_stopwatch": (1, "the counts: ONE real-display window carries the"
        " whole string (ten paused beats read one by one, one row filter switch, then two key-count arms with"
        " three beats each), because the two cells they judge are that one widget's own rebuild counter and that"
        " one session's own upload ledger - a host with no window has neither a time view nor an RHI to upload"
        " through. The third count (the per-beat skin count) and its control arm are read from"
        " beat_keeps_its_state_test.exe, which drives the product's own session and costs no window at all;"
        " the sample motions and the bone names come from the command line program"),
    "test_272_the_ledger_keeps_the_skin_count": (2, "the ledger's skin count: TWO real-display windows, and"
        " neither can share the other's. ONE is a python script on the window program: it walks one model's beats,"
        " then opens a two-instance project and walks that project's beats, and every cell it reads is that"
        " window's own upload ledger and state (how many times the assembly skinned the batch the window holds,"
        " how many times it uploaded, how many instances the scene holds). ONE is a control-port window whose"
        " composition backend is not the one the viewport declares, so the viewport refuses to pretend success"
        " on another backend and the widget uploaded NOT ONCE - that is the state 'a beat with no upload record',"
        " and it exists only where a real window came up and no RHI batch ever arrived. The two-instance project"
        " is written by the command line program, which costs no window at all; 2 is what the worker's own"
        " counter reads"),
    "test_277_an_empty_scene_is_a_project": (2, "an empty scene is a project: TWO offscreen control-port"
        " windows, and the second one cannot share the first: the pad arm puts \"if it is empty, add one\" back"
        " into the save path, and that switch ($MMDM_PROJECT_PAD_AN_EMPTY_SCENE) is read when the process starts."
        " The first window carries everything else (the state the startup window opens on, new project after a"
        " model, the 0-model save and the reopen, the appearance of an empty frame, the timeline end, the structure"
        " view's one row, the constraint-graph refusal) - every reading is that one session's own cells. The"
        " round trip and the beat's empty result set are timeline_dump runs of the command line program, which"
        " starts no window at all"),
    "test_264_the_morph_rows_can_be_selected_and_their_keys_deleted": (2, "the morph rows and their keys: TWO"
        " offscreen windows, and neither shares the other. ONE carries the whole string (a morph row clicked, the"
        " properties panel's weight typed and then committed, the time view's diamond clicked and deleted, the"
        " undo, and the bone key beside the morph key), because every step's premise is the selection and the"
        " candidate the step before it left and a second launch would be a second session. ONE is the bypass"
        " arm: the write-back seam is only bypassed by an environment variable read when that process starts,"
        " so 'a write that bypassed the seam is named' cannot be judged in the window that runs without it"),
    "test_249_the_bone_decides_whether_the_gesture_applies": (1, "the bone's own bits: ONE offscreen window"
        " carries the whole string, because a key press, a pointer move, a Return, the properties panel's field"
        " and the export are one session's steps one after another (the candidate a step holds is the next"
        " step's premise, and a second launch would be a second session's candidate). Every one of them is that"
        " window's own answer (the state block's candidate names and undo cells, the row model's key frames, the"
        " panel's values, the VMD bytes it exports). The rest of the module is gizmo_dump runs -- an operator of"
        " the command line program, which costs no window at all -- and they are where the pick reading's marker"
        " shapes, the drag entry's own skipped list and the one-bit counter-proof live"),
    "test_247_the_keymap_owns_g_and_r": (1, "the key: ONE offscreen window carries the whole string (the table"
        " reading and every press after it); what it judges is one live widget's key route, and a host without"
        " a window has no key route at all"),
    "test_246_the_menu_row_builds_controllers": (1, "ONE launch of the window program for the whole module: the"
        " menu block is printed before the ops and after them once per process, and the row that is pressed"
        " lives in that process's own menu. A second launch would be a second menu, so the row's landing and"
        " the hint line it carries are read in the same one"),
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
    "test_274_the_handles_follow_the_selection": (2, "the handle families: TWO real-display windows, and"
        " neither can share the other's picture. ONE is the three-bone group and the bone both bits allow (the"
        " cells on that live run, the same-run pixels of a selection that can do both, the g key starting a drag);"
        " the other is the bone whose own bits allow neither (the g and r refusals by name, and the same-run"
        " pixels of a selection that draws no family at all). Two pictures of two different selections cannot be"
        " one launch. 2 is what the worker's own counter reads: the eight cells of the whole reading are also"
        " asked of gizmo_dump, an operator of the command line program, which costs this row no window at all"),
    "test_281_the_import_appends_a_model": (3, "the File menu's import-PMX row: THREE launches of the"
        " window program, and no two of them can share one - every reading is what pressing that live row did to"
        " one session. ONE opens a model and a motion, presses the row, saves, undoes and saves again (the scene"
        " that already held one model); ONE presses it on the empty project the program starts on (0 models, no"
        " session to share with anything else); ONE presses it twice on the same PMX (the same asset twice is two"
        " same-label calls, so they cannot ride on another launch's steps). The two names this module's setup"
        " needs (the two assets' own model names) come from gizmo_dump, an operator of the command line program,"
        " which costs this row no window at all. 3 is what the worker's own counter reads"),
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
    "test_329_the_transfer_grows_only_for_the_moved_one": (1, "the per-beat half's transfer: ONE real-display window"
        " runs one script (the product's own two-model project opened, a frame change that moves both instances, the"
        " same frame again, one edit that names only model 1) and every cell it judges is that window's own upload"
        " ledger, which is refused by name where no RHI ever receives a batch - a host with no window has no such"
        " cell. The two-model project itself is written by the command line program, which starts no window at all"),
    "test_356_the_two_views_share_one_row_model": (1, "the two views' row model: ONE launch, and it is the whole"
        " module. One real-display window drags a bone handle with real pointer events (the pixel comes from that"
        " window's own pick) and reads both panels' own build cell before and after it - a drag and the two live"
        " widgets it runs under exist nowhere on a host with no window. The other two launches this row used to"
        " carry were the product's two row-model injections"
        " ($MMDM_ROW_MODEL_EVERY_ASK_BUILDS / $MMDM_ROW_MODEL_KEY_IS_THE_MERGED_VERSION); both are gone from the"
        " product (ticket 02), so their launches went with them. The two-model project is written by the command"
        " line program, which costs this row no window"),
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
        " launch, because the second host of 'the same table through the module entry' is that window"
        " program with its control port, and the two entries are then read in one process (the port's own"
        " phases request, the module entry inside a script, the port's request again): the bracket those"
        " three readings make is one process's own ledger and cannot be assembled out of two. The other"
        " host is a background host (mmdm.exe --session start), which costs this row no window at all. The"
        " second family starts no window: the help, the machine-readable exit and the two documents it"
        " renders are all the command line program's"),
    "test_383_the_kill_reaches_a_stuck_host": (1, "the modal gate is the ONE launch here: the dialog the"
        " product puts up itself exists only in the window program, and what is read is that a request sent"
        " while it is up waits in the queue and runs once it closes. Everything else this module judges (the"
        " kill answering through an endless loop, the requests it drops out of the queue, the answer when"
        " nothing is running) is one background host's own session (mmdm.exe --session start), which costs"
        " this row no window at all"),
}

WINDOWLESS_HOST_MODULES = {
    "test_355_one_row_model_per_version": "the operator half of the row model sharing: every reading is one"
        " string of **run_operator** requests on ONE session of a host with no interface layer (open the"
        " fixtures, ask the row model twice, open the product's own two-model project, stand on model 1, write"
        " one key on it, stand back on model 0), and the two cells it brackets are the phase account's own"
        " row_model calls (op=phases), read before and after each ask. A host with no window serves every one of"
        " those requests and really runs them on its own session (the launch is one mmdm.exe, which does not link"
        " Qt), and the row model is derived from the scene, not from any widget. One session is the point: two"
        " asks of one version are two steps of the same session's history, and a second launch would be another"
        " session. The two product-level injections of this family stay on the window module (test_356) because a"
        " host with no window runs its session in a detached process whose stderr nobody reads",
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
        " tests/fixture_bytes.py; the 'a reading writes not one accounting line' arm reads the session's own"
        " account_lines before and after those reads. A host with no window serves run_operator on its own"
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
    "test_259_the_timeline_derived_quantities_follow_the_current_model": "the range: every reading is one string of"
        " **run_operator** requests on ONE session of a host with no interface layer (open_project, select_bone,"
        " state, set_controller_value, motion_delete_key, undo, save_project), and each criterion reads that session's"
        " own cells (the timeline end, which model the answer acted on, the model count) plus the project bytes those"
        " calls left on disk - the two-model document itself is built from the product's own one-model save plus the"
        " embedded motion segment. A host with no window serves exactly those requests and really runs them on its own"
        " session (the launch is one mmdm.exe, which does not link Qt); one session is the point - switching the"
        " current model and editing that model is one history, and a second launch would be another document",
    "test_258_one_more_model_can_be_added": "the append: every reading is one string of **run_operator** requests on"
        " ONE session of a host with no interface layer (new_project, add_model, state, select_bone,"
        " save_project, undo), and each criterion reads that session's own cells (the model count, which model is"
        " current, the"
        " reference it names) plus the project file those calls left on disk. The one arm that leaves that session is a"
        " timeline_dump run of the command line program (open the saved document again, save it back, compare the"
        " bytes), which starts no window at all. A host with no window serves exactly those requests and really runs"
        " them on its own session (the launch is one mmdm.exe, which does not link Qt); one session is the point -"
        " appending a model and undoing that append is one history, and a second launch would be another document",
    "test_268_the_project_carries_model_identity": "the project format carries a model identity and one graph per"
        " model: every reading but one is a timeline_dump run of the command line program (the model count, the"
        " project's own bytes, the refusal of a version 2 file, the refusal of two models sharing an identity), which"
        " starts no window at all. The one windowless host launch is the append arm: it opens the one-model project,"
        " adds a second model and saves, and the project file it leaves behind is what says the appended model got an"
        " identity of its own - that host is one mmdm.exe --session start (which does not link Qt), and a window"
        " would only be a second session to reconcile",
    "test_248_a_multi_model_project_survives_the_round_trip": "the multi-model project: every reading but one is a"
        " timeline_dump run of the command line program (the model count, both references, the assembly's rigid body"
        " count, the refused references and the project's own bytes), which starts no window at all. The one windowless"
        " host launch is the edit arm: it opens the two-model project, writes one key on the current model and saves,"
        " and the project file it leaves behind is what says the second model's motion did not move - that host is one"
        " mmdm.exe --session start (which does not link Qt), and a window would only be a second session to reconcile",
    "test_273_the_pool_hands_out_identities": "the pool's identity: every reading is a string of **run_operator**"
        " requests on ONE session of a host with no interface layer (open_project, add_model, select_bone, state,"
        " row_model, undo, redo, save_project), and each criterion reads that session's own cells (the current"
        " model's identity and name, the row model's model row, the model count) plus the project bytes those calls"
        " leave on disk; the one-model document every arm starts from is a timeline_dump run of the command line"
        " program, which starts no window at all. A host with no window serves exactly those requests and really runs"
        " them on its own session (the launch is one mmdm.exe, which does not link Qt); one session is the point -"
        " appending, undoing and appending again is one history of numbers, and a second launch would be another",
}

WINDOW_HOST_CLASSES = {
    "window-run": "what it judges is a window, a live widget, pixels, a screenshot, a menu, a modal, geometry or RHI - or the object under test is the window program itself",
    "packaged-artifact": "the evidence is the packaged artifact, not a running session",
}

WINDOW_HOST_REASONS = {
    "test_13_gui_shell": "[window-run] the object under test is the window program itself: its --smoke-test report (platform name + the key widgets and their sizes), its version and screenshot entry points and its python script entry - none of those exists in a program that has no Qt",
    "test_14_viewport": "[window-run] what still starts a window here is the **pixel and RHI** half: viewport_render really draws a frame and writes a PNG, rhi_probe asks this machine's backend, --screenshot writes the window, --smoke-test builds the widget tree, and the entries' own --help renders are that program's. 13 is what the worker's own counter reads. The data-path half is the command line program's operator (the assembly is a library function; no widget has to be attached), so it costs this row no window",
    "test_15_timeline": "[window-run] what still starts a window here is the timeline_probe / timeline_window pair: the probe's live panel rows and the real-window run. What it judges is a live panel and a picture a real window has to draw - a host with no widget has no panel row to read and no picture to write. The timeline reading itself is an operator of the command line program and costs this row no window",
    "test_16_selection": "[window-run] what still starts a window here is the live-widget half of the two mouse entries: gizmo_probe really drives the viewport's own controls and compares them with a headless twin, gizmo_window really draws, those two entries' own --help renders and the duplicate-parameter family loop are those entries' declaration face, and the smoke arm reads the window's key widgets. Those readings exist only where the widget is attached (the object under test is a live widget and, in the smoke arm, the window program itself). The gizmo reading (the pick family, the op grammar, the refusals) is an operator of the command line program and starts no window at all",
    "test_18_keyframing_loop": "[window-run] what still starts a window here really draws: the gizmo_window arms write PNGs of that window and re-upload after every edit, two arms are refusals of that real-window entry, and one is the smoke arm - pixels and a live viewport exist nowhere else. The viewport bytes those arms are reconciled against, and the gizmo reading itself, are operators of the command line program: neither starts a window",
    "test_28_gui_screenshot": "[window-run] the readings are pixels and the window itself: the three screenshot products (size / font catalogue / written PNG), the geometry-and-pixels run and the headless refusal - a host with no window has no picture to write",
    "test_33_write_back": "[window-run] the ONE window left here is the window program's own probe entry: it refuses a data-path operator by name and names the command line reading that serves it - that refusal is that program's entry face and of nothing else. The gizmo reading of the same family is an operator of the command line program and costs this row no window",
    "test_34_session_camera": "[window-run] what still starts a window here is the smoke arm: it reads the window's key widgets and its camera menu rows, and a live widget is what the reading is about. 1 is what the worker's own counter reads. The timeline, viewport and gizmo halves of the same family are operators of the command line program and cost this row no window",
    "test_36_session_honesty": "[window-run] the self-report is read off that program's probe with real fixtures: what the arm judges is the live panel the probe prints (the widgets, the model and the camera it reports). The timeline and gizmo readings of the same family are operators of the command line program and cost this row no window",
    "test_59_window_wiring": "[window-run] the object under test **is** the wiring between a session and its widgets: every reading is a live widget row or the probe's op-by-op lines, and the refusal arm needs a window with no session",
    "test_64_window_input_parity": "[window-run] input parity: the readings are what a live window does with mouse and keyboard input, per family",
    "test_67_help_is_visible": "[window-run] the readings are the window program's help text and its menu rows (what a user can see and reach in that program)",
    "test_77_world_advance": "[window-run] the two arms are two window probe runs, one per profile: the probe prints that program's op-by-op readings while a window really advances the world, and every other reading of this family comes off those two runs",
    "test_82_i18n_catalog": "[window-run] the text catalog is read as the **window program** renders it: one window per language plus the menu rows and a python-entry run",
    "test_87_gui_entries": "[window-run] the object under test is the window program's own entry face: the parameter table each of those 12 entries renders, the visibility partition, whether the internal entries stay callable, whether an entry refuses a name it does not declare, and the names its help starts a line with against that program's declaration table - every reading is a run of that program (one render per entry, one probe per entry, two refusal probes per entry). The help half judges the same subject from the other side: the help that program prints and the parameter parser it really runs. Both halves are about that exe and about no host that has no window: there is no request on that host that answers either of them",
    "test_88_viewport_entries": "[window-run] what still starts a window here is the pixel and RHI half (the entry that really draws a frame and writes a PNG, the one that asks this machine's backend) together with those two entries' own --help renders: pixels, RHI, and what that program prints about its own declarations and refuses by name. The data-path reading is an operator of the command line program - its parameter table, its named refusals and the bytes it writes are read there - so it costs this row no window",
    "test_89_session_source_group": "[window-run] the session's source parameter group is judged on the window program's own entry face: what each of those entries renders and takes, read off byte-identical command lines that share one window, plus the probes with real fixtures. The three readings' own parameter tables (and their no---model verdicts) are read on the command line program's operators, which cost no window",
    "test_212_the_divider_between_the_viewport_and_the_time_view": "[window-run] the object under test is the"
        " live layout of the window: the two heights are read out of that program's own window reading, which is"
        " refused by name on the offscreen platform (no real window), so the two data arms start real-display"
        " windows and read the widgets' own geometry - a host with no interface layer has neither that reading nor"
        " those widgets; the seventh arm reads that program's own machine-readable exit",
    "test_91_console_and_executor": "[window-run] the console front end lives in the window (its text is what that window captured), and the ConsoleDrivesTheSessionInFrontOfTheUserTest family is read through python-entry rows: what is left here is that live front end",
    "test_92_control_port": "[window-run] the readings are the live window's own: the port number is read out of the status-bar cell, and an ordinary answer's field set is judged on the two on-demand blocks (widgets / window) - a host with no window has neither the cell nor those blocks",
    "test_92_kill_and_the_control_class": "[window-run] the window is what several arms turn on: the window block's own counter of answers that could not be written (the send-fault window) and the kill that ends a run-away script while the window's thread is wedged; and one arm has to be started with the send-fault switch, which no other host launch carries",
    "test_92_limits_and_preferences": "[window-run] the preference switch is judged on the window program's own command line and its own report line (a fresh install / the file saying off / a value it does not recognize / --no-port), and the large-response arm reads the window block's poll counter - a host with no window prints none of that",
    "test_92_what_the_port_runs": "[window-run] the session readings the invoke-edit arms judge come from the on-demand widgets block (a live widget reading), and the same arm drives the port's invoke path: a host with no window has no widgets block to read",
    "test_92_window_follows_the_port": "[window-run] the whole family is the window following the port: live viewport / timeline-panel readings before and after every request, the on-demand window block, and a modal dialog that the window itself puts up",
    "test_193_the_ik_graph_comes_from_the_model": "[window-run] one half of that module is the window's own:"
        " it presses the menu row (the action list and the window tree are that program's), and it grabs an IK"
        " bone by driving the viewport widget's own pointer path at real pixels (pixel_of projects the bone, then"
        " press / move / release at that pixel) - a host with no widget has no pixel to project and no pointer to"
        " drive. The other half is that same sequence on the host with no window, which is the point: the two"
        " routes have to save the same bytes",
    "test_98_mcp_can_act": "[window-run] the wrapper's acting verbs put run_script on the wire (op=py is the surviving verb), and what keeps this module on the window host is its **real-display** arm: the two screenshots the wrapper takes of that window have to differ in their pixels after a change made through the wrapper - a host with no window has no picture to write. The other three launches are that same program as well (one offscreen window serves the operator / script / undo / refusal families, two are its script entry)",
    "test_99_mcp_kill": "[window-run] two of the things it judges are the **window's own**, and neither exists on a host with no window: tests/test_99_mcp_kill.py:113 sends op=window (WINDOW_REQUEST) and :633 window_reading() reads that answer, because the event_polls / statusbar_port cells only come back in the on-demand window block (:634); and the class ties the kill to that one live counter - tests/test_99_mcp_kill.py:742-747 asserts after_polls > before_polls, i.e. the window's own poll counter really moved across the wedging. The point of the whole family is the other one: tests/test_99_mcp_kill.py:771 test_the_kill_was_answered_while_the_window_thread_was_stuck() - the command still gets through and answers within 5 s **while** that window's thread really is wedged in an endless loop (:777-779). A host with no window has neither that block nor that thread",
    "test_102_command_phases": "[window-run] what it judges is the shape of the answer itself: a command here **is** one script request (a read command is several ops in one request), so the request boundary the phase account is read over is the script's own - and that answer is only obtainable in the window run, where the same session also answers the **widgets** block",
    "test_103_world_start_points": "[window-run] what starts a window here is the window program's script entry: three edit arms (real-time / export / real-time-with-start-at-that-frame) that are each other's control group, and only that entry builds the session those arms are read on. 3 is what the worker's own counter reads; the timeline reading pairs that make up the rest of this module are an operator of the command line program and cost this row no window",
    "test_105_evidence_leaves_the_ordinary_answer": "[window-run] what it judges is the shape of the answer itself: the set of top-level keys of an ordinary answer against the answer to the named request - and that answer is only obtainable in the window run",
    "test_106_the_appearance_leaves_the_ordinary_answer": "[window-run] ONE offscreen window of that program runs the whole string of requests and every criterion reads that session's own answers: the key set of an ordinary answer against the answer to the named request, the **widgets** block (which a host with no window does not have at all), the phase bracket that shows who pays for the assembly, and the product the named request's cells point at. 1 is what the worker's own counter reads",
    "test_107_nothing_replays_unless_someone_names_it": "[window-run] the phase brackets are taken around run_script commands **and one arm is a window probe launch** on the window path (one --script: set_frame 5 and two select_bone calls compared op by op): the probe is that program's own process, and the frame and world readings it prints are the other side of that comparison. The command line bake that judges the delivery path is a plain process, not a window",
    "test_108_the_packaged_texts_say_what_an_ordinary_answer_carries": "[packaged-artifact] the three texts it judges are the ones the packager renders from the **window program's** machine-readable exit (tools/pack_portable.py's packaged_api_exit), and the readings are those rendered bytes against that exit -- so the launch behind them is the program whose exit ships with the package. The behaviour half (the examples, the named-request readings) runs on a background host (mmdm.exe) and costs this row no window",
    "test_110_first_press_shows_the_session": "[window-run] the reading is four shutter presses on ONE session plus the PNGs they wrote: it has to be a real display (an offscreen shell refuses by name and there is no picture to compare)",
    "test_366_the_window_paints_nothing_until_the_appearance_is_named": "[window-run] what it judges is whether a"
        " window holds a batch of the session before anybody named the appearance, which bytes it holds after, and"
        " whether a real-time window paints itself with nobody naming anything - all three are the viewport's own"
        " reading (and the window's own beat counter) in a process that built the widget tree and runs its timer (a"
        " host with no window has neither). It has to be a real display: the batch the window holds is the one a"
        " real widget draws, the export arm's silence is only meaningful where the resident beat could have run,"
        " and the real-time arm reads the beat that a real display installs",
    "test_367_the_answer_that_says_it_painted": "[window-run] what it judges is whether the naming criterion"
        " goes red on a reading that says the window painted before the appearance was named, and whether the two"
        " arms draw the same bytes - both are facts about a window that holds a batch of the session, and only a"
        " real display draws a picture to compare. The doctored reading is built in memory from that window's own"
        " two answers (the pre-naming one and the post-naming one), so the counter-proof needs no product switch;"
        " the premise that goes red is judged by test_366's own helper, so the two modules cannot drift apart",
    "test_377_the_deleted_names_move_no_answer": "[window-run] what it judges is a window's own readings against"
        " the session behind it: the properties panel's state cell, the time view's cursor, the pose fields and the"
        " pixel pair the assembly and the picking were built for - none of those exists in a host with no widget."
        " Offscreen is enough (no pixel is compared here), and the five switches are set in that one process's"
        " environment, so one launch carries the whole subject",
    "test_111_one_world_machinery_two_policies": "[window-run] four of its arms are the window program's script entry (real-time / export / export-started-at-that-frame / the weakened counter-proof), one launch each because each injection is read from the environment once per process: the object under test is that entry's own process. The eight timeline reading arms of the same family are an operator of the command line program and cost this row no window",
    "test_112_the_mode_is_a_session_cell": "[window-run] five launches: a real-display port (a real window defaults to the real-time preview), a python-entry run that clicks the menu action and reads the status bar, two script-entry runs for the entry parameter, and one offscreen port",
    "test_113_the_viewport_entries_take_the_preview": "[window-run] the three launches are --help renders of the window program's entries (the timeline family's reference entry and the two viewport entries left in that program): the criterion reads what each of those entries really prints about the parameters it takes. The two gizmo reading runs of the same viewport script and the refused --preview name are an operator of the command line program, which costs this row no window",
    "test_114_the_world_keeps_running": "[window-run] a **real-display** control port carries the family (the hidden-window injection and the resident beat) and two offscreen python-entry launches drive frames -- one plays them, one pushes the same frames one by one, and the two arms' world identities are the reading of 'one beat, two mutually exclusive branches': the widgets block and a real display are exactly what a host with no window does not have",
    "test_115_menu_face": "[window-run] the reading is a python-entry click on the menu item (that face is only readable through the probe)",
    "test_115_seed_transient": "[window-run] the two arms are the window program's script entry (the real-time world seeded at the start frame, and the reset whose world lagged its cursor): that entry is the process under test, and each arm's cells are read off the session and the world it builds. The two timeline reading runs of the same family are an operator of the command line program and cost this row no window",
    "test_115_start_frame_hint": "[window-run] the three arms are the window program's script entry with three different opening declarations (all-export / real-time + --start N / export + --start N): each arm's answer is read off the process that entry starts, the named hint is what that run prints, and no two arms are the same session",
    "test_115_switching_and_resetting": "[window-run] its reference arm is a launch of the window program's script entry: tests/switch_reset_support.py:302 the_from_the_start_arm() starts that process (its argv is built at :328-336), and its two printed cells and its bone-dump sha256 are the reference in tests/test_115_switching_and_resetting.py:551 and :570. The other arm is that same program's control port on its own window; what is judged is one window's session switching previews and resetting the world in place",
    "test_116_edits_read_the_pose_before_physics": "[window-run] what starts a window here is the panel arm: the same panel edit through the window program's script entry, one per preview name (that entry is a process of its own, and each arm's readings are the comparison's two sides). 2 is what the worker's own counter reads; the three pose arms and the two gesture arms are the command line program's gizmo reading and cost this row no window",
    "test_117_the_real_time_criteria_and_their_anchors": "[window-run] a real-display control port carries the real-time beats and two arms are script-entry runs of one and the same script: the on-demand readings include the widgets block",
    "test_118_the_packaged_texts_say_which_copy": "[packaged-artifact] the three texts it judges are the ones the packager renders from the **window program's** machine-readable exit (tools/pack_portable.py's packaged_api_exit); every reading is those rendered bytes against that exit and against the closed set it declares -- so the launch behind them is the program whose exit ships with the package. The examples and the control host of this module are mmdm.exe runs and cost this row no window",
    "test_119_nothing_replays_unless_named_in_real_time": "[window-run] what it judges is the shape of the answer itself: every command of the small script is one request and the phase bracket is taken around exactly that request (ONE REQUEST PER COMMAND) - and that answer is only obtainable in the window run",
    "test_121_the_digest_operator": "[window-run] two launches: one offscreen window of that program whose whole string is run_script requests, and one window probe that runs the console face on its own session - the two faces cannot be one process, and each criterion reads its own launch's answers. The frame digest's own reading is an operator of the command line program and costs this row no window",
    "test_152_one_command_one_png": "[window-run] what needs a window is one of the two arms of a"
        " difference: the window program's probe writes the whole window as a PNG, and that picture is where"
        " the model's own size is read to compare it with the same model in the one command's frame (a host"
        " with no window writes no picture at all). The other arm and every other criterion of this module are"
        " the command line program's own runs - the operator and the assembly's report - and cost this row no"
        " window",
    "test_122_the_beat_clock_keeps_its_schedule": "[window-run] the whole reading is one **real-display** control port whose window thread is held by a run_script (two tiers on one and the same clock), and the widgets block carries the clock's own two numbers",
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
    "test_254_the_row_identity_knows_its_model": "[window-run] what it judges on its one launch is which rows"
        " two live widgets hold: the identities a structure tree lays out and the identities a time grid shows"
        " under each of its three levels, read before and after the current model is switched - a host with no"
        " widget has no tree to lay a row out in and no grid to filter, so the 'the views show only the current"
        " model's rows' half has no reading there. The module's other half (the identity spelling, the two"
        " models' disjoint rows, the parent chain, the refusals) is a named operator of the command line program"
        " and is read on hosts with no window, which is where that half runs",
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
    "test_126_the_account_and_the_front_end_record": "[window-run] three launches: one window probe drives the script and reads the live status-bar cell (the account and record deltas, the summary counts), one offscreen window of that same program whose port answers run_script (the account's slice in the run answer) and one run_operator for the count, and one more window probe drives the host face's own fifteen calls (the six view-state ones and the nine bookkeeping ones, ticket 06) - those columns are read off the probe's own call-by-call cells, which only that program prints, and that script cannot be folded into the first probe (it has to stay the green string whose counter is one line per call). Every counter-proof of this module is arithmetic over those readings and starts no window at all",
    "test_127_the_answer_says_it_refused": "[window-run] four launches and no two of them can share a window: one offscreen window of that program runs the whole string as scripts, two arms are the same program started with $MMDM_OPERATOR_ANSWER_REFUSAL (read once when the process starts, so each value needs a launch of its own), and the fourth is its script entry, whose refusal escapes as the process code - a process code is only readable from an entry of its own",
    "test_128_two_python_exports": "[window-run] five mmdm_gui.exe launches (the machine-readable exit, the script entry in a working directory, the same exit again under a platform name Qt cannot initialise, and one that really does build a window): the object under test is the window program's python export",
    "test_129_one_name_two_paths": "[window-run] three launches: one is the window program's script entry (it runs both faces of that name in one session), one is a window probe that drives the console front end's own invoke, and one is an offscreen window of that program whose port answers run_operator on both paths",
    "test_130_quit_with_save_prompt": "[window-run] the quit prompt is a modal inside a real window and the menu row is what triggers the built-in script: each of the eight launches reads one step of that one session's own history",
    "test_144_the_cursor_parks_on_the_old_frame_or_the_named_one": "[window-run] the reading is the window program's own probe rows: the cursor after an op comes off the [STEP] line the probe prints once that op has returned, and the frame the answer named comes off the [PIXEL-OF] line printed right after it - the object under test is that string of ops as that program runs it (a host with no window answers an operator face, not this string), and every counter-proof of the module is arithmetic over those readings",
    "test_132_typed_operator_parameters": "[window-run] two launches: one offscreen window of that program answers the ill-shaped value on both execution paths, and its script entry carries a refusal that escapes as the process code - that entry is a process of its own, and its code cannot be read off the port's window",
    "test_134_the_port_declares_what_this_host_serves": "[window-run] two launches: the window program's machine-readable exit (the interface layer's half of the two tables is only readable there) and one offscreen window with its control port that answers the three on-demand requests - the half that is missing is read from a host that **has** that layer",
    "test_135_the_windowless_host_edits": "[window-run] one launch is an offscreen window with its control port: it is the reading that the very same refusal is worded word for word on the host that does have a window layer (through the port path and through the python export path inside that one process)",
    "test_138_run_script_really_runs_on_a_windowless_host": "[window-run] one launch is an offscreen window with its control port: it is the **second** host of 'the same script gives the same conclusion on both hosts' -- the host that has the interface layer. The other host, where this module's own readings come from (the script running, that one capability refusing by name, the kill), is a background host (mmdm.exe), which is not a window process at all. Nothing can be shared between the two: the comparison is between two processes, and the block of window readings is not read here at all",
    "test_60_file_actions": "[window-run] the file-action family runs through the window's own menu rows and dialogs (the [DIALOG] rows are read by op index): menus and dialogs are widgets of a live window",
    "test_61_the_structure_view_and_properties": "[window-run] the structure view and the properties panel are widgets: every reading is a live row of those panels plus a screenshot",
    "test_62_viewport_timeline_binding": "[window-run] the binding between the viewport and the timeline is a widget-level fact (cursor moves, timeline row, viewport repaint) plus a screenshot",
    "test_63_export_baked_vmd": "[window-run] the export is driven and read through the window's menu rows and probes, one window per frame of the bake: the per-frame-ness is what that family judges",
    "test_65_physics_in_the_window": "[window-run] physics in the window is read off the window's own rows and probes (every reading is what that live window shows after a string of ops)",
    "test_66_viewport_navigation": "[window-run] viewport navigation is mouse and keyboard input into a live viewport plus its screenshot",
    "test_68_export_progress": "[window-run] the progress the export reports is the window's own progress row sampled point by point while a live window really exports",
    "test_69_strings_point_at_real_things": "[packaged-artifact] the readings are the strings a real window names and the package's contents: the box is the window program and its menus",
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
    "test_165_the_gpu_culls_the_back_face": "[window-run] what it judges is the pixels the gpu renderer"
        " writes when a material segment's triangle faces away from the camera: gpu only exists in the program"
        " that links the interface layer (mmdm.exe has none of it, which is a link-time fact), and only a"
        " real-display window can build a graphics backend to draw with - an offscreen window refuses gpu by"
        " name and leaves no picture. ONE launch runs the whole module: one session, two views of it (the"
        " second one is a camera orbit), four render_frame requests",
    "test_167_the_blend_and_the_draw_order": "[window-run] what it judges is the pixels the gpu renderer"
        " writes where two blocks overlap in depth: one of them is translucent, and the drawing order is the"
        " order the materials sit in the asset - gpu only exists in the program that links the interface"
        " layer (mmdm.exe has none of it, which is a link-time fact), and only a real-display window can"
        " build a graphics backend to draw with (an offscreen window refuses gpu by name and leaves no"
        " picture). ONE launch runs the whole module: one session, two samples, four render_frame requests."
        " 1 is what the worker's own counter reads: the camera the pictures are measured against is the"
        " command line program's viewport reading, and every counter-proof is arithmetic over readings the"
        " criterion builds",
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
    "test_168_the_toon_ramp_and_the_specular": "[window-run] what it judges is the pixels the gpu renderer"
        " writes when a material carries a toon ramp and a highlight: the ramp is sampled at 0.5 - 0.5 N.L, a"
        " built-in toon slot (a number, not a file) falls back to a generated ramp, and the highlight is the"
        " Blinn-Phong term of the one world-space light - gpu only exists in the program that links the"
        " interface layer (mmdm.exe has none of it, which is a link-time fact), and only a real-display window"
        " can build a graphics backend to draw with (an offscreen window refuses gpu by name and leaves no"
        " picture). ONE launch runs the whole module: one session, two copies, two render_frame requests."
        " 1 is what the worker's own counter reads: the camera the pictures are measured against is the"
        " command line program's viewport reading, and every counter-proof is arithmetic over readings the"
        " criterion builds",
    "test_171_the_ambient_and_the_substitute_ramp": "[window-run] what it judges is the pixels the gpu renderer"
        " writes for a material that declares an ambient colour and for one that has no toon slot: whether the"
        " ambient arrives as white on top of the texture, and whether the substitute ramp's dark end stays in the"
        " band the standard asset's own ramps live in - gpu only exists in the program that links the interface"
        " layer (mmdm.exe has none of it, which is a link-time fact), and only a real display gives it a backend.",
    "test_169_the_sphere_maps": "[window-run] what it judges is the pixels the gpu renderer writes when a"
        " material carries a sphere map: the map is sampled with the view-space normal's xy, the two modes act on"
        " the base colour's RGB only, and the subtexture mode is drawn without a map - gpu only exists in the"
        " program that links the interface layer (mmdm.exe has none of it, which is a link-time fact), and only a"
        " real-display window can build a graphics backend to draw with (an offscreen window refuses gpu by name"
        " and leaves no picture). ONE launch runs the whole module: one session, two render_frame requests around"
        " one camera orbit. 1 is what the worker's own counter reads: the camera the pictures are measured"
        " against is the command line program's viewport reading, and every counter-proof is arithmetic over"
        " readings the criterion builds",
    "test_175_the_batch_shares_the_asset_geometry": "[window-run] what it judges is which asset"
        " geometry the assembled batch points at, and whether the session ever writes a vertex buffer that"
        " somebody else is holding: those are facts about a session that holds a loaded model, and the session"
        " operators (add_model, open_motion, edit_pose, undo, appearance) refuse by name on a host with no"
        " interactive context, so only the host with a window can answer them. TWO launches run the whole module"
        " and neither of them can share the other's: ONE control port carries the session (the model opened, a"
        " motion opened, an edit, an undo, another motion, another model), and ONE window probe carries the"
        " string of ops that really hands the scene over - the pool's own readings only mean something where the"
        " viewport really holds a block. The accounting arm (the viewport dump: the whole-stream bytes, the"
        " material segments, the identity text) is an operator of the command line program and costs this row"
        " no window",
    "test_184_the_window_takes_input_and_acts": "[window-run] the object under test is the window's own"
        " input and its own actions: a row of the structure view is clicked, a pointer event is handed to the viewport, a key is"
        " typed at it, a menu item is triggered, code is run in that window's console, the timeline is ticked"
        " and the window is closed - none of those exists in a host with no widget. Its counter-proofs are"
        " arithmetic over that same run's readings; a host with no window serves none of it",
    "test_185_the_window_readings_and_the_catch_up_seam": "[window-run] what it judges is the window's"
        " own live widgets and its own upload ledger: the properties panel's fields,"
        " the timeline cursor, the batch the viewport holds and the batches the GPU really took exist only"
        " where that widget tree is attached - a host with no window holds none of those and uploads nothing at all"
        " (the ledger is refused by name there). The flush arm needs a **real display**: an offscreen shell"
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
    "test_329_the_transfer_grows_only_for_the_moved_one": "[window-run] what it judges is the upload ledger of a"
        " window that really drew: how many bone matrix rows and how many morph weight bytes this beat transferred"
        " to the device. Those cells exist only where a graphics device came up (the ledger is refused by name on a"
        " host with no window), and 'the instance that did not move was not transferred again' is exactly one of"
        " them. The two-model project it opens is written by the command line program, which costs this row no"
        " window",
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
    "test_252_the_line_a_call_lands_is_its_own": "[window-run] the object under test is the window's two books"
        " (the session's account and the front-end record) and which of them a call's own line lands in: the"
        " 'outermost call' and 'how many lines its inner calls landed' are cells of one live window. A host with no"
        " window keeps no such books. ONE launch carries the two settling steps and the three plain ones",
    "test_251_the_window_hands_the_keyboard_to_a_widget": "[window-run] the object under test is the window's"
        " own focus cell: which widget really holds the keyboard after the hand-over (read back from the widget"
        " tree), what a name it does not know or a widget that cannot take it answers, and what a window started"
        " afterwards reads. A host with no widget has no focus to hand anywhere and no input line to type into."
        " TWO launches: the string, and the fresh window",
    "test_264_the_morph_rows_can_be_selected_and_their_keys_deleted": "[window-run] what it judges is two live"
        " widgets' own answers: which row the structure view holds as the selection and as the main one, what the"
        " properties panel's morph field holds and takes, and whether the time view draws a diamond where a morph"
        " key is - then deletes exactly that key. The undo stack and the content digests are the session's cells"
        " around those clicks, and the two exports are the products the same session writes. The second launch is"
        " the bypass arm, whose environment variable is fixed when that process starts",
    "test_257_the_morph_weight_becomes_something_you_can_write": "[window-run] the one arm that needs the window"
        " is the playback refusal: the beat is started by the time view's own play switch (play_pause), so the"
        " session cell that refuses the Return while it runs exists only where that widget exists. Everything else"
        " the module reads is a windowless host's run_operator answers (the state cells, the row model's key"
        " frames, the content digest's vertex stream) or the bytes of the products those runs write (the project"
        " file and the exported VMD), which start no window",
    "test_263_the_time_view_stops_rebuilding_its_cells_every_beat": "[window-run] what it judges is one live"
        " widget's own accounting and one window's own pixels: how many times that grid rebuilt its cells over a"
        " paused beat, a row filter switch, a current model switch and two key-count arms, plus the grid block cut"
        " out of a real screenshot before and after an edit. A host with no window has no widget, no beat clock and"
        " no pixels to grab, so every one of those readings is missing there",
    "test_266_the_counts_take_over_from_the_stopwatch": "[window-run] what it judges on its window is two live"
        " facts that exist nowhere else: how many times the time view rebuilt its cell list over ten paused beats"
        " on one frame (and that the same counter still moves on a row filter switch), and how many vertex bytes"
        " the render core really took on one beat of two arms whose key totals differ by a factor of two - the"
        " ledger is refused by name on the offscreen platform, because there no RHI ever receives a batch. The"
        " per-beat skin count and its control arm are read from beat_keeps_its_state_test.exe, a console"
        " instrument that drives the product's own session and starts no window",
    "test_272_the_ledger_keeps_the_skin_count": "[window-run] what it judges is the window's own upload ledger:"
        " how many times the assembly skinned the batch the window holds, read off the ledger's own answer after"
        " one model's beats and after a two-instance project's beats, together with that window's record count"
        " and the scene's instance count. The arm that matters most reads a real window that uploaded NOT ONCE"
        " (the composition backend it was given is not the one the viewport declares, so the viewport refuses to"
        " pretend success elsewhere): there is no RHI batch on such a host, and no ledger at all on the offscreen"
        " platform, so neither reading exists without a real window",
    "test_249_the_bone_decides_whether_the_gesture_applies": "[window-run] the half that needs the window is"
        " the key route: G is a key event into mmdm_viewport and the pointer move that follows it is the same"
        " widget's own event, so the modal gesture this module judges exists only where that widget is attached."
        " Everything else it reads is that one run's session cells (the state block, the row model, the panel,"
        " the VMD bytes it exported) or the command line program's gizmo reading, which starts no window",
    "test_262_the_fixed_axis_bone_only_turns_around_its_axis": "[window-run] the half that needs the window is"
        " the key route of the gesture: r is a key event into mmdm_viewport, and the two axis keys (x and z) are"
        " the window's own table's rows landing on that same gesture entry, so 'which axis did this drag turn"
        " around' and 'was this axis key refused' exist only where that widget is attached. Everything else it"
        " reads is that one run's session cells (the state block, the panel, the row model, the VMD bytes it"
        " exported) or the command line program's gizmo reading and export pair, which start no window",
    "test_247_the_keymap_owns_g_and_r": "[window-run] what it judges is the key route of one live widget:"
        " whether a pressed key reaches the window's own key table or is swallowed by the focused view."
        " A host with no window has no focus widget and no key route. ONE launch carries the table reading"
        " and every press",
    "test_246_the_menu_row_builds_controllers": "[window-run] what it judges is the window's own menu: the"
        " row named for the controllers, the hint line it carries, and what pressing it once lands on. The"
        " menu exists only where the shell built one; the command line program has no menu. ONE launch carries"
        " the press and both readings",
    "test_188_the_probe_is_the_python_entry": "[window-run] the object under test is that program's one"
        " window-driving entry and the name that is no longer an entry: the four process-level readings it prints"
        " (key widgets, the menu state, i18n, the i18n tips) are that window's own cells, the 'no such entry' arm"
        " is that program's argv gate, and the --shot / --profile arms are that entry's own parameter face. A host"
        " with no window serves none of it: it has no entry table, no live widgets to read those four lines from"
        " and no python exit bound to a window. 5 launches: one by the removed entry name, one --help (the entry"
        " list), the two refusal arms, and the one run the four reading criteria read",
    "test_183_a_call_is_a_reading_or_a_doing": "[window-run] the object under test is the window program's"
        " one operator call point: a call is judged there (a reading writes not one accounting line, a doing"
        " writes exactly one), and that point sits in the program that has the interface layer. The reading"
        " cell itself is also that program's own: mmdm.exe cannot report the three interface-layer operators,"
        " so its exit is not the superset being judged. A host with no window has no call point and no"
        " interface layer, so it serves neither arm",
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
    "test_181_the_shot_entry_draws_the_frame": "[window-run] what it judges is the picture a real window"
        " wrote: the frame the render entry drew has to hold the model, and that model has to take the same"
        " share of the viewport height as in the whole-window picture the probe writes - pixels of a window that"
        " really drew are what that reading is, and the headless platform gets no RHI at all, so it cannot"
        " answer it (it answers its own named refusal instead)",
    "test_174_the_beat_hands_over_and_draws_in_two_cells": "[window-run] what it judges is the phase ledger's"
        " own shape inside a window that really beats: the two halves of one beat (the hand-over to the window and"
        " the upload-and-draw that follows it) are two cells, and each holds one thing. The offscreen half needs the"
        " offscreen window (that platform gets no RHI, so the viewport draws nothing and the upload-and-draw cell is"
        " empty while every beat is still handed over), and the drawing half needs a real display (only there does the"
        " viewport really draw, so the upload-and-draw cell moves and the hand-over cell is still charged once per"
        " beat) - a host with no window serves neither. The phase names themselves are read from the machine-readable"
        " exit of the command line program, which costs this row no window",
    "test_200_the_drag_produces_key_space_numbers": "[window-run] what starts this window is the picture a drag"
        " really shows: the module hands press / move / release to the mmdm_viewport widget and reads one bone's"
        " world position after the move and after the release, because 'the candidate pose the drag holds is the"
        " pose the key lands on' is a fact about two evaluations inside one live process - a host with no widget"
        " has no pointer to drive and no evaluated picture to read. The key-space numbers themselves (the"
        " conversion, the two handles, the modal path, the rotation quaternion) are read from gizmo_dump, an"
        " operator of the command line program, which costs this row no window",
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
    "test_356_the_two_views_share_one_row_model": "[window-run] what it judges is one live drag and two live"
        " panels: the pointer events land on a viewport widget and the pixel they start at is that widget's own"
        " projection (a host with no window has no viewport to press and no pixel to project), and the two cells"
        " it reads are the structure tree's and the time grid's own readings. THREE launches, because the two"
        " injections are each read from the environment once when the process starts and the line that says which"
        " one is on is that process's own stderr - a host with no window runs its session in a detached process"
        " whose stderr nobody reads, which is why the operator half of this family (tests/test_355) carries no"
        " injection arm at all",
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
    "test_277_an_empty_scene_is_a_project": "[window-run] what it judges is the window's own readings of a"
        " scene that holds no model: the session state the startup window opens on (has_session with instances 0"
        " and the current-model cell absent), new project, the 0-model save, the appearance of an empty frame, the"
        " structure view's one row and the constraint-graph refusal - every one of them is an operator of the"
        " window program (kNeedsWindow), so a host with no widget has no reading to give. TWO launches: the pad arm"
        " switches the save path back to \"if it is empty, add one\", and that variable is read when the process"
        " starts, so it cannot ride along with the control arm's launch. The round trip and the beat's empty result"
        " set are timeline_dump runs of the command line program, which costs this row no window",
    "test_274_the_handles_follow_the_selection": "[window-run] what it judges is the picture a window draws: the"
        " handles over the selected bone are pixels only a real display produces (the offscreen platform gets no"
        " RHI, and the headless frame does not draw them at all), and the reading it compares them with is that"
        " same run's own [GIZMO] cells. Two arms, because two different selections have to leave two different"
        " pictures - one that draws both families and one that draws none - and one launch is one selection's"
        " picture. The eight cells of the reading are also asked of gizmo_dump (an operator of the command line"
        " program) on six arms, which costs this row no window",
    "test_281_the_import_appends_a_model": "[window-run] what it judges is the File menu's import-PMX row:"
        " the row is a live QAction the shell built, the press goes through that row (trigger_action), and the"
        " path it imports comes out of the window's own file-dialog queue - a host with no window has no menu and"
        " no dialog, so there is nothing there that could press it. Every arm reads that same launch's own"
        " [STEP] cells (command / landed / the step's state) plus the project file the product wrote, so three"
        " sessions mean three launches; the two asset names the setup needs come from gizmo_dump, an operator of"
        " the command line program, which costs this row no window",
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
        " entry and the port's own phases request answer one ledger, and that bracket is one process's own"
        " readings (the port's request, a script's call of the operator, the port's request again), so the"
        " window program is one of the two hosts it has to be read on and the only place that host's ledger"
        " exists. The other host is a background host. The second family (the help, the machine-readable"
        " exit, the internal list and the public document rendered from it) is the command line program's own"
        " and starts no window",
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
