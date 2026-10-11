# Census facts: real windows, blocks, wall-clock judgments, runner mechanics

Fact-finding only; no design decisions, no builds, no tests run, no tracked file touched.
Everything below is read from the working tree at D:\Koracan\source\cpp\mikumikudream (state as of this census).
Uncertainty is marked explicitly.

---

## (1) REAL DISPLAY / WINDOW CLASS

### 1a. `WINDOW_COLD_START_BUDGETS` — exact table, values, comments

Defined in `tests/run_all_collect.py:397-583` (dict literal opens at 397, closes at 583).
Its comment block is `tests/run_all_collect.py:387-396` (verbatim):

> `#: 窗口冷启**预算**：模块名 -> (这个模块允许起几次窗口进程, 为什么是这个数)。`
> `#:`
> `#: 一次「窗口调用」= 一次窗口二进制（mmdm_gui.exe）的进程启动。它不是按耗时估的：worker 进程`
> `#: 里数的是**真的** launch 次数（数 launch 的那个钩子就在窗口二进制被 spawn 的那条缝上），`
> `#: 父进程拿这个数与这里的预算比。超过 ⇒ **这个模块的结论作废**（记未判定，点名模块与两个数）。`
> `#: 名单的完整性由 registry_problems() 钉住（模块真实存在 + 预算与理由都非空）。`
> `#:`
> `#: 为什么要有预算：争用来自反复起**短命窗口进程**（进程创建 + 映像加载），不是 CPU 核数。`
> `#: 「一次窗口调用跑一串 op，断言读那一串的逐 op 读数」是省掉它的办法，而判据就是这张表 —— `
> `#: 把某个模块改回「每条断言起一次窗口」，它自己的那笔账立刻超过预算 ⇒ 整跑红并点名它。`

Shape: module name -> (int budget, non-empty reason string). Keys in file order, with values (57 entries):

| module | budget |
|---|---|
| `test_13_gui_shell` | 7 |
| `test_14_viewport` | 32 |
| `test_15_timeline` | 71 |
| `test_16_selection` | 79 |
| `test_17_undo` | 28 |
| `test_18_keyframing_loop` | 26 |
| `test_19_ik_grab_key_space` | 3 |
| `test_20_project_file` | 62 |
| `test_28_gui_screenshot` | 28 |
| `test_29_silent_flags` | 6 |
| `test_33_write_back` | 22 |
| `test_34_session_camera` | 17 |
| `test_36_session_honesty` | 11 |
| `test_38_append_translation_key_space` | 4 |
| `test_40_ik_grab_gui` | 23 |
| `test_59_window_wiring` | 25 |
| `test_64_window_input_parity` | 19 |
| `test_67_help_is_visible` | 15 |
| `test_77_physics_invariants` | 7 |
| `test_82_i18n_catalog` | 19 |
| `test_87_gui_entries` | 532 |
| `test_88_viewport_entries` | 28 |
| `test_89_session_source_group` | 52 |
| `test_90_help_matches_the_binary` | 196 |
| `test_91_console_and_executor` | 34 |
| `test_60_file_actions` | 31 |
| `test_61_outliner_and_properties` | 22 |
| `test_62_viewport_timeline_binding` | 27 |
| `test_63_export_baked_vmd` | 22 |
| `test_65_physics_in_the_window` | 35 |
| `test_66_viewport_navigation` | 26 |
| `test_68_export_progress` | 7 |
| `test_69_strings_point_at_real_things` | 7 |
| `test_70_atomic_bake_products` | 4 |
| `test_92_control_port` | 22 |
| `test_97_mcp_skeleton` | 1 |
| `test_98_mcp_can_act` | 3 |
| `test_99_mcp_kill` | 1 |
| `test_103_world_start_points` | 13 |
| `test_101_the_queued_request_gets_its_answer` | 1 |
| `test_102_command_phases` | 1 |
| `test_104_edit_digest_once` | 1 |
| `test_105_evidence_leaves_the_ordinary_answer` | 1 |
| `test_106_the_appearance_leaves_the_ordinary_answer` | 2 |
| `test_107_nothing_replays_unless_someone_names_it` | 2 |
| `test_108_the_packaged_texts_say_what_an_ordinary_answer_carries` | 1 |
| `test_118_the_packaged_texts_say_which_copy` | 1 |
| `test_109_the_cost_stops_growing_with_the_project_size` | 1 |
| `test_111_one_world_machinery_two_policies` | 12 |
| `test_112_the_mode_is_a_session_cell` | 5 |
| `test_110_first_press_shows_the_session` | 1 |
| `test_113_the_viewport_entries_take_the_preview` | 7 |
| `test_114_the_world_keeps_running` | 2 |
| `test_116_edits_read_the_pose_before_physics` | 7 |
| `test_117_the_real_time_criteria_and_their_anchors` | 3 |
| `test_115_switching_and_resetting` | 8 |
| `test_119_nothing_replays_unless_named_in_real_time` | 2 |

Two representative reason strings (verbatim):

- `test_87_gui_entries` (budget 532), `run_all_collect.py:418`:
  `"...18 entries x one run per parameter, and every single one is an **independent** reading. 532 = 516 (what this module really starts as one process, measured by running all 35 cases in one process with the launch counter on) + 16..."`
- `test_90_help_matches_the_binary` (budget 196), `run_all_collect.py:421`:
  `"every long name that starts a line in the help has to **really run the binary once**; per-name verdicts cannot be shared (that per-name-ness is exactly what is being judged). 192 -> 196 with ticket 03..."`

Neighbouring constants: `WINDOW_BINARY_NAME = "mmdm_gui.exe"` (`run_all_collect.py:587`), `COLD_START_COMMAND_SAMPLE = 12` (`:590`), `WINDOW_MODULE_MARK = "WINDOW-MODULE:"` (`:595`).

### 1b. `WINDOW-MODULE:` declaration syntax and where it is parsed

Syntax (what the source really has): a plain comment line whose text contains the literal `WINDOW-MODULE:`:

- `tests/test_90_help_matches_the_binary.py:24` → `# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。`
- the sentence may continue on the following comment lines, e.g. `tests/test_109_the_cost_stops_growing_with_the_project_size.py:3-5`.

Parsed **not** in tests/run_all_plan.py but in tests/run_all_collect.py:

- `tests/run_all_collect.py:595` — `WINDOW_MODULE_MARK = "WINDOW-MODULE:"`
- `tests/run_all_collect.py:624-639` — `def declared_window_modules()`: reads each test_*.py's whole text and does `if WINDOW_MODULE_MARK in text` (a **substring** test, not a tokenize/AST scan).
- Sole consumer: `tests/run_all.py:345-366` (`cold_start_budget_problems()`) — table shape check at `:352-359`, then the one-way link at `:362-365`:
  `for name in declared_window_modules(): if name not in WINDOW_COLD_START_BUDGETS: problems.append("%s: its source declares %s but it registers no window cold-start budget (however many windows it starts now, it will not go red)" % (name, WINDOW_MODULE_MARK))`

So the *reason string* inside a `WINDOW-MODULE:` line is **never parsed by anything** (the enforced reason lives in the budget table). Contrast `BLOCK-MODULE:`, which *is* parsed: `tests/run_all_plan.py:112-129` (`marker_comment_line`, COMMENT tokens only), `:150-164` (`declared_function_line`, `ast.parse` for `def block_partition(...)`), wired in `declaration_scan()` `:131-147`.

### 1c. Every module that declares `WINDOW-MODULE:` (57) and the declared reason

grep over tests/test_*.py gives 57 modules carrying the marker; the budget table's keys are the same 57 (set equality verified: no module in one set and not the other).

Group A — 35 modules share this exact sentence (older spelling of the same statement, pointing at tests/run_all.py):

> `WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。 冷启的数是 worker 里真的数出来的（数在 subprocess.Popen 那条缝上），不是按耗时估的。`

`test_13_gui_shell, test_14_viewport, test_15_timeline, test_16_selection, test_17_undo, test_18_keyframing_loop, test_19_ik_grab_key_space, test_20_project_file, test_28_gui_screenshot, test_29_silent_flags, test_33_write_back, test_34_session_camera, test_36_session_honesty, test_38_append_translation_key_space, test_40_ik_grab_gui, test_59_window_wiring, test_60_file_actions, test_61_outliner_and_properties, test_62_viewport_timeline_binding, test_63_export_baked_vmd, test_64_window_input_parity, test_65_physics_in_the_window, test_66_viewport_navigation, test_67_help_is_visible, test_68_export_progress, test_69_strings_point_at_real_things, test_70_atomic_bake_products, test_77_physics_invariants, test_82_i18n_catalog, test_87_gui_entries, test_88_viewport_entries, test_89_session_source_group, test_90_help_matches_the_binary, test_91_console_and_executor, test_92_control_port`

Group B — 22 modules carry a bespoke reason (quotes are the text after the marker, continuation comment lines joined):

- `tests/test_101_the_queued_request_gets_its_answer.py:3` — `"本模块起窗口进程（一次：那条跑 220 s 的活与排在它后面的那条请求共用它），所以它在 tests/run_all_collect.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算：那次冷启数是 worker 数出来的 （数在 subprocess.Popen 那条缝上），不是按耗时估的。"`
- `tests/test_102_command_phases.py:3` and `tests/test_104_edit_digest_once.py:3` — `"本模块起窗口进程（**一次**：整串 op 都跑在同一台窗口上），所以它在 tests/run_all_collect.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算 —— 那次冷启数是 worker 数出来的 （数在 subprocess.Popen 那条缝上），不是按耗时估的。一台窗口跑完整串 op 是这笔预算小的原因。"`
- `tests/test_103_world_start_points.py:19` — `"本模块起窗口进程，所以它在 tests/run_all_collect.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。 冷启的数是 worker 里真的数出来的（数在 subprocess.Popen 那条缝上），不是按耗时估的。"`
- `tests/test_105_evidence_leaves_the_ordinary_answer.py:3` — `"本模块起窗口进程（**一次**：整串请求都跑在同一台窗口上）…"`
- `tests/test_106_the_appearance_leaves_the_ordinary_answer.py:3` — `"本模块起窗口进程（**两次**：一台离屏窗口跑完整串请求，另一次是进程内计时那一跑 —— python 入口本身也是一个窗口进程）…"`
- `tests/test_107_nothing_replays_unless_someone_names_it.py:3` — `"本模块起窗口进程（**两次**：一次 window_probe 的窗口、一次控制端口的离屏窗口）…交付那条路（mmdm bake）是命令行进程，不进这笔预算。"`
- `tests/test_108_the_packaged_texts_say_what_an_ordinary_answer_carries.py:3` — `"本模块起窗口进程（一台离屏窗口：文档里那段示例要在一个**真的会话**上跑一遍）…三份文本自己是 --api-json 渲染出来的，那是命令行进程，不进这笔预算。"`
- `tests/test_109_the_cost_stops_growing_with_the_project_size.py:3` — `"本模块起窗口进程（**一次**：三档规模都跑在同一台窗口上）…一台窗口跑完三档是这笔预算小的原因。"`
- `tests/test_110_first_press_shows_the_session.py:3` — `"…（**一次**：一台**真显示**的窗口串行地跑完整串请求）…截图必须是 一台真窗口（offscreen 的空壳一个像素都没有，那条命令按缺窗口具名拒绝）。"`
- `tests/test_111_one_world_machinery_two_policies.py:23` — `"本模块起窗口进程（timeline_dump 与 python 两个入口都起 mmdm_gui.exe）…逐字一样的命令行共享一次启动。"`
- `tests/test_112_the_mode_is_a_session_cell.py:3` — `"…（**五**次）…一次离屏控制端口…一次**真显示**控制端口（真窗口缺省实时预览）、一次离屏窗口探针…以及两次 脚本入口…"`
- `tests/test_113_the_viewport_entries_take_the_preview.py:3` — `"…（**七**次）…两次 gizmo_dump…一次点名拒绝（--preview 给一个谁都不是的名字），以及四次 --help…"`
- `tests/test_114_the_world_keeps_running.py:3` — `"…（**两次**）…一台**真显示**的控制端口…加一台**离屏**窗口探针（play 推帧那一半真的把那一帧的物理量带上了）。"`
- `tests/test_115_switching_and_resetting.py:3` — `"…（**八**次）…一台**离屏**控制端口窗口…**四次**脚本入口…加一次**窗口探针**…再加**两次 timeline_dump**…八次是这几件事的最小值"`
- `tests/test_116_edits_read_the_pose_before_physics.py:3` — `"…（**七**次）…三台是手柄几何那一条路（**同一串** op，两次 --profile stable 的两种预览 + 一次 --profile none …）， 两台是**同一个抓取手势**的两种预览，两台是脚本入口那条属性面板编辑的两种预览。七次都是真的起进程…"`
- `tests/test_117_the_real_time_criteria_and_their_anchors.py:3` — `"…（**三次**）…一台**真显示**的控制端口…加**两次**脚本入口（同一份脚本、只差 --preview 一个字…）。"`
- `tests/test_118_the_packaged_texts_say_which_copy.py:3` — `"…（**一次**离屏控制端口）…所以在 tests/run_all_collect.py 的 WINDOW_COLD_START_BUDGETS 里有一笔 1。"`
- `tests/test_119_nothing_replays_unless_named_in_real_time.py:3` — `"…（**两次**）…这一票的两条臂各自是一台**离屏**控制端口…**分钟级的那两条 268 臂不在这里**（它们是票面读数，见 .scratch/real-time-preview/issues/09-*.md）。"`
- `tests/test_97_mcp_skeleton.py:3` — `"本模块起窗口进程（一次，真窗口那一组共用它）…那次冷启数是 worker 数出来的（数在 subprocess.Popen 那条缝上）。"`
- `tests/test_98_mcp_can_act.py:3` — `"本模块起窗口进程（一台离屏的、一台真显示的），另跑一次窗口的**脚本入口**当「命令行打印 的那一句」的出处…"`
- `tests/test_99_mcp_kill.py:3` — `"本模块起窗口进程（一次：窗口线程真的被一段不合作的脚本卡住的那一段）…"`

This listing is 57 modules: 35 in group A + 22 in group B (test_102 / test_104 share one identical sentence).

### 1d. Module that needs a real window but does NOT declare it

**Read this as a bounded answer.** What I can prove from this tree:

1. Table and declarations agree **both ways** today (57 == 57, identical sets), and in the newest fast run every one of the 47 window-touching modules reported a budget; there were **0** rows with window_cold_starts>0 and window_cold_start_budget=-.
2. The counter's identity test is the **executable basename**: `tests/run_all_worker.py:75` `if os.path.basename(argv[0]) != WINDOW_BINARY_NAME: return` inside `WindowColdStartCounter` (`:60-90`; its docstring: `"认的是**可执行文件名**，因此不依赖跑它那台机器的 PATH / 环境变量 —— 这条判据在任何机器上数的是同一件事。"`).
3. The packaged GUI is **renamed**: `tools/portable_common.py:42-46` — `#: 包内的名字：CLI 保持 mmdm.exe；GUI 改成**一个显而易见的入口** MikuMikuDream.exe（用户故事 2）` / `GUI_PACKAGE_NAME = "MikuMikuDream.exe"` / `EXE_MAP = ((CLI_BUILD_NAME, CLI_PACKAGE_NAME), (GUI_BUILD_NAME, GUI_PACKAGE_NAME))`; used at `tools/check_portable.py:448` `exe = os.path.join(os.path.abspath(root), common.GUI_PACKAGE_NAME)`.

Therefore modules that **do** start a real GUI process but sit outside both the marker set and the budget table (invisible to the counter, because the process is MikuMikuDream.exe):

- `tests/test_15_packaged_acceptance_extended.py` — starts the packaged GUI repeatedly: `:122` `with check_portable.PackagedPort(copy, work) as session`, `:140` `check_portable.check_window_path_entry_name(self.stage)`, `:153` `check_portable.check_window_path(self.stage)`, `:172-174` `check_portable.run_window_probe(... entry=check_portable.WINDOW_PATH_LEGACY_FLAG)`.
- `tests/test_06_portable_package.py` — "run the exe inside the package" (per its registry reason at `run_all_collect.py:175`); it also asserts the package's GUI name at `:84`.
- `tests/test_03_qt_whitelist.py:25,37,62,87` — `exe = os.path.join(support.PORTABLE_EXE_DIR, common.GUI_BUILD_NAME)` (that one *is* named mmdm_gui.exe, but it feeds windeployqt / file reconciliation, not a window run).
- `tests/test_85_link_determinism_flag.py:308,356` — names mmdm_gui.exe only as a link edge in the build graph; starts nothing.
- `tests/test_86_deterministic_relink.py:48` — `JUDGED_EXES = (common.CLI_BUILD_NAME, common.GUI_BUILD_NAME)`; relinks, does not run a window.

No **fast-tier** module started an uncounted window as far as the run's own numbers go (141 blocks, 1443 counted launches, none over budget). I did not find a fast-tier module that runs a window yet declares nothing — "not found" is the honest result for that half.

---

## (2) BLOCK-LEVEL REALITY

Source: the newest result file, `build/test-results/20261011T011828Z-fast-j12.txt` (68 *.txt files under build/test-results/; this is the newest, and it is a **fast-tier** run).

### 2a. The `[BLOCK]` line: fields

Emitter — `tests/run_all_report.py:327-331`:
`return ("[BLOCK] module=%s block=%s pid=%s rc=%s elapsed=%.1fs cases=%d" % (row["module"], row["block"], row["pid"], row["rc"], row["elapsed"], row["cases"]))`
Its docstring (`:328-329`): `"每块一行：模块 / 块名 / pid / rc / 耗时 / 用例数。**取代**今天的 [WORKER] 行（一个进程就是一个块，[WORKER] 的信息是它的子集）。"`

Exactly **six** fields — module, block, pid, rc, elapsed=Ns, cases=N. Verified against the file: the distinct tokens across all 141 [BLOCK] lines are `[BLOCK] module block pid rc elapsed cases` — **no** jobs= and **no** load= on the [BLOCK] line.

- `jobs=` lives on `[RUN]` (`run_all_report.py:304-307`) and in the `[HEADER]` (`:576-577`, the tuple `("jobs", "%d (planned concurrency %d)" % (jobs, actual_jobs))`).
- `load=` lives **only** in the `[HEADER]` (`run_all_report.py:54-59` `load_premise()`, header key at `:583`). In this run: `load = not declared (cpu_count=14; whoever ran this should use $MMDM_TEST_LOAD to state whether there was other load at the time, otherwise this number cannot be compared with another machine or another moment)`.
- The companion per-block row `[PERF]` (`run_all_report.py:334-345`) is emitted only when `block["elapsed"] > target` (`:498-502`) and is explicitly `"(a hint, not a verdict)"`.

### 2b. Counts and elapsed sums (this run)

- Total blocks: **141** ([BLOCK] lines), over **138** modules. Only one module declares more than one block: `test_87_gui_entries` → `refusals | declared-runs | real-window-no-products | everything-else`.
- Blocks whose module declares `WINDOW-MODULE:`: **50** (from 47 modules — the 47 modules reporting window_cold_starts>0).
- Non-window blocks: **91**.
- Sum of `elapsed` over window blocks: **1057.2 s**; max: **62.5 s** (`test_92_control_port / whole-module`).
- Sum of `elapsed` over the rest: **905.5 s**; max: **67.3 s** (`test_02_vendor_verify / whole-module`).
- Block elapsed values overlap in time; their sum 1962.7 s is *not* the run's wall time.
- Window launches counted this run (sum of `[MODULE] window_cold_starts`): **1443**; no module over budget.
- Top window blocks: `test_92_control_port 62.5s`, `test_97_mcp_skeleton 61.1s`, `test_87_gui_entries/refusals 55.9s`, `test_98_mcp_can_act 45.5s`, `test_91_console_and_executor 37.5s`, `test_82_i18n_catalog 36.3s`, `test_87_gui_entries/everything-else 35.6s`, `test_28_gui_screenshot 30.9s`, `test_90_help_matches_the_binary 30.4s`.

Representative lines (verbatim):

```text
[BLOCK] module=test_01_cli block=whole-module pid=235824 rc=0 elapsed=7.6s cases=19
[BLOCK] module=test_87_gui_entries block=refusals pid=208644 rc=0 elapsed=55.9s cases=1
[BLOCK] module=test_02_vendor_verify block=whole-module pid=238448 rc=0 elapsed=67.3s cases=12
```

### 2c. Newest fast-tier run: wall time and -j

File line 17: `[RUN] tier=fast jobs=12 elapsed=189.4s cases=2365 pass=2363 fail=2 error=0 skip=0 unknown=0`.
`[HEADER]` line 3: `jobs = 12 (planned concurrency 12)`; line 13: `collected = 2365 cases (tier=fast; 138 modules)`.
So: wall time **189.4 s** with `-j` = **12** (above `DEFAULT_JOBS_CAP = 8` at `run_all_collect.py:350`, so explicitly requested; `default_jobs() = max(1, min(cpu_count(), 8))`).
`[STAGE]` line 18: `name=package ran=0 rc=None elapsed=0.0s command=(none) why=this run has no module that needs packaged artifacts`.

### 2d. Both failures in that run are the wall-clock criterion

```text
[FAIL] test_109_the_cost_stops_growing_with_the_project_size...test_the_edit_command_pays_the_digest_and_no_other_size_term: the edit command: an edit pays 44.5 ms more than the edit-data digest between 1x (15038 keys: duration 327 ms, digest 189.0058 ms) and 4x (60152 keys: duration 513 ms, digest 330.5415 ms) - that is 0.986 us/key of work that is NOT the digest, over the 0.25 x the digest's own growth (141.5 ms) this criterion allows
[FAIL] ...test_the_edit_criterion_is_red_when_a_second_size_term_rides_along: the control arm is red to begin with: [ ...the same problem... ]
```

---

## (3) WALL-CLOCK-JUDGED TESTS

Method: greps for `duration_ms`, `elapsed_ms`, `wall_ms`, `perf_counter`, `process_time`, `thread_time`, `monotonic`, `time.time()`, `"must finish within"`, `EXCESS_FRACTION`, plus a sweep of every `[A-Z_]*SECONDS|_MS|TIMEOUT =` constant in tests/test_*.py.

### 3a. Does any test judge on `time.process_time()` / `thread_time()` / CPU time today?

**No.** `process_time` → 0 hits; `thread_time` → 0 hits; `os.times` / `getrusage` / `resource` → 0 hits in tests/.
`os.cpu_count()` appears only in **premise strings** (test output and headers): `tests/run_all_collect.py:605-610`, `tests/run_all_report.py:59`, `tests/test_104_edit_digest_once.py:220`, `test_105...:290`, `test_106...:94,338`, `test_107...:435`, `test_109...:317`, `test_110...:285`.
Every wall-clock verdict below is either a product reading (`duration_ms`, the phase ledger, `queue.waited_ms`, `running_ms`, progress `op_ms`) or the test's own `time.time()` / `time.monotonic()` / `time.perf_counter()`.

### 3b. Criterion by criterion

**1. `tests/test_109_the_cost_stops_growing_with_the_project_size.py`** — `:90` `MAX_READ_SLOPE_US_PER_KEY = 0.5`, `:95` `EDIT_EXCESS_FRACTION = 0.25`; gate functions `:120-138` (`read_slope_problems`, uses `(later[1] - earlier[1]) * 1000.0 / float(later[0] - earlier[0])`) and `:159-186` (`edit_excess_problems`, `excess_growth = (last[2] - last[3]) - (first[2] - first[3])`, `allowed = fraction * digest_growth`).
Reading: the **control port's own** `duration_ms` (`:262` `record = {"label": label, "code": code, "duration_ms": answer.get("duration_ms"), ...}`) plus the phase ledger's `ms` (`:189-197` `delta_of`, "按**名字**减").
Decides: a read-only command's cost per key ≤ 0.5 µs across 1×/2×/4×; an edit's non-digest excess growth ≤ 0.25 × the digest's own growth. Counter-proof arms `:415-460`. **It went red in the newest fast run (2d).**

**2. `tests/test_102_command_phases.py`** — `:59` `SHORTEST_USEFUL_DURATION_MS = 5`, `:62` `MAGNITUDE_FACTOR = 5.0`, `:63` `MAGNITUDE_SLACK_MS = 50.0`; gate `:115-140`; used `:293-299`.
Reading: control port's `duration_ms` vs the sum of the seven ledger phases' `ms` (`:110-112` `phase_sum_ms`). Decides: the phase sum is the same order of magnitude as the command's own `duration_ms` (lower = duration/5, upper = duration*5 + 50 ms).

**3. `tests/test_106_the_appearance_leaves_the_ordinary_answer.py`** — `:83` `SINGLE_DIGIT_MS = 10.0`; gate `:188-195` (`per_call_problems(label, milliseconds)`).
Reading: **its own** `time.perf_counter()` measured in-process by the `python` entry (`:99-101` `began = time.perf_counter()` / `print("TIME %s %.3f" % (label, (time.perf_counter() - began) * 1000.0))`); the port's `duration_ms` is used as the counter-proof input (`:451-457`). Decides: an ordinary command is single-digit ms in-process. Docstring (`:23-24`): the port's `duration_ms` cannot reach single digits because it carries `"每次调用 100-300 ms 的地板"`.

**4. `tests/test_119_nothing_replays_unless_named_in_real_time.py`** — `:90-93` `FLAT_RATIO = 2.5`, `GROWTH_RATIO = 4.0`, `APART_RATIO = 4.0`, `GROWTH_SHARE = 0.25` (with the measured margins documented at `:82-89`); gates `:183-274`; used `:581-663`.
Reading: phase-ledger `ms` deltas per bracket (`:111-165` `reading_of` / `phase_delta` / `sum_deltas`, by name, "读不到就交回 None"). Decides: in the real-time preview the `evaluation_replay` phase does not grow with frame depth (deep/shallow ≤ 2.5), in the export preview it does (≥ 4), the two arms are ≥ 4× apart at the deep frame, and the real-time arm's growth is ≤ ¼ of the export arm's.

**5. `tests/test_107_nothing_replays_unless_someone_names_it.py`** — `:70` `SEGMENT_RATIO = 3.0`; gate `:183-...`; used `:466-478`.
Reading: control port's `duration_ms` per bracket (`:338`). Decides: catching up to a far frame costs only the segment it walks (first visit vs second visit). Its other `replay` judgments are call counts (e.g. `:462` `assertEqual(self.settled["replay"], 0, ...)`).

**6. `tests/test_92_control_port.py`** (the harness + the control-port family):
- `:312-331` `answer_problems(body, want_context, min_duration_ms)` → `if int(response.get("duration_ms", -1)) < min_duration_ms: problems.append("the answer's duration_ms is %r (expected at least %d)")` — reading: the port's own `duration_ms`.
- `:2130` `SLEEP_SECONDS = 2.0`; `:2232-2234` `assertGreaterEqual(int(self.long["duration_ms"]), int(self.SLEEP_SECONDS * 1000), ...)` — reading: the port's `duration_ms`.
- `:2202` `assertGreaterEqual(int(queue["waited_ms"]), 1000, ...)` — reading: `queue.waited_ms`.
- `:2455` `MARK_AFTER_SECONDS = 1.0`; `:2751-2755` `assertGreaterEqual(int(killed["running_ms"]), int(self.MARK_AFTER_SECONDS * 1000), ...)` — reading: product's `running_ms`.
- `:2461` `STATUS_WITHIN_SECONDS = 5.0`; `:2600-2601` `assertLess(self.wedged_status_seconds, self.STATUS_WITHIN_SECONDS, ...)` — reading: **its own** clock (`:2529-2537`).
- `:3128-3129` `assertLess(elapsed, 30.0, "the disconnect took %.1fs (the limit is %s ms)")` — reading: **its own** `time.time()` (`:3119-3121`).
- `:3386-3390` `assertGreaterEqual(self.elapsed, self.SLEEP_SECONDS, ...)` and `test_the_status_bits_are_there_and_agree_with_the_measured_time` — reading: **its own** `time.time()` (`:3358-3360`, `:3422-3425`).

**7. `tests/test_101_the_queued_request_gets_its_answer.py`** — `:132` `SPIN_SECONDS = 220.0`, `:135` `WAITING_FLOOR_MS = 120000`, `:137` `SHORTEST_LONG_TASK_SECONDS = 200.0`, `:140` `FIRST_REQUEST_WAIT_CEILING_MS = 20000`.
- `:268-273` `assertGreater(waited, self.WAITING_FLOOR_MS, ...)` — reading: the port's own `queue.waited_ms`; decides the queued request really waited longer than the 120.0 s at which the environment tears down a half-closed idle connection (ADR-0034).
- `:279-282` `assertLessEqual(first.get("waited_ms"), self.FIRST_REQUEST_WAIT_CEILING_MS, ...)`.
- `:231-232` `assertGreaterEqual(self.long_result.get("seconds", 0.0), self.SHORTEST_LONG_TASK_SECONDS, ...)` — reading: **its own** `time.monotonic()` (`:161-166`).

**8. `tests/test_79_physics_long_range.py`** — `:76` `TIME_BUDGET_SECONDS = 120.0`; `:95-98` `started = time.time()` / `seconds = time.time() - started`; `:180-182` prints the wall clock then `assertLessEqual(self.seconds, TIME_BUDGET_SECONDS, "the 3000 frames took %.2f seconds, over the budget of %.0f seconds")` — reading: **its own** `time.time()`; decides a 3000-frame bake finishes within 120 s. (A genuine elapsed-time budget, load-sensitive.)

**9. `tests/test_114_the_world_keeps_running.py`** — `:83` `HIDDEN_MS = 9000` (`:81-84` injection `MMDM_WINDOW_HIDDEN_MS`); `:589-592` `assertLess(self.hidden_seen_at, HIDDEN_MS / 1000.0, ...)` — reading: **its own** `time.time()` (`:417-447`); decides the world stopped while the window was hidden.

**10. `tests/test_99_mcp_kill.py`** — `:473` `CONTROL_WITHIN_SECONDS = 5.0`, `:690` and `:706` `assertLess(..., self.CONTROL_WITHIN_SECONDS, ...)`, `:775` `assertLess(self.kill_seconds, 5.0, ...)` — reading: **its own** `time.monotonic()` (`:518-545`, `:563-565`).

**11. `tests/test_98_mcp_can_act.py`** — `:835` `delay = 4.0`; `:847` `assertGreaterEqual(waited, delay - 0.5, ...)`; `:852-859` `slept = 3.0` and `assertGreaterEqual(waited, slept - 0.5, ...)` — reading: **its own** `time.monotonic()` (`:842`, `:856`).

**12. `tests/test_68_export_progress.py`** — `:167-178` `assert_responsive(test, proc, min_op_ms, note="")` → `test.assertGreaterEqual(op_ms, min_op_ms, ...)`; the number comes from the product's own [PROGRESS] line (`:46` regex `op_ms=(?P<op_ms>-?d+)`). Used at `:604-612` with the recorded range ("op_ms was between 6850 and ...").

**13. `tests/test_70_atomic_bake_products.py`** — `:562` `assertGreater(watcher.samples, 200, ...)` with `time.time()`-stamped observations (`:160-164`, `:295-302`) — reading: its own sampling clock.

**14. Test-system-level timing judgments** (self-test tier):
- `tests/test_run_all_blocks.py:388-404` — `elapsed = sorted(float(row["elapsed"].rstrip("s")) for row in block_rows(body))` then `assertLessEqual(elapsed[-1] - elapsed[0], 2.0, "at -j 2 no block should wait for more than a couple of seconds")`; reading = the runner's own `[BLOCK] elapsed=`; the comment at `:398-400` explicitly says total wall clock is not measured ("机器有别的负载").
- `tests/test_run_all_perf.py` — `:36-37` `OVER_ENV = {run_all.PERF_TARGET_ENV: "0.1"}` / `BELOW_ENV = {run_all.PERF_TARGET_ENV: "0.001"}`; `:164` `assertGreaterEqual(seconds(row["elapsed"]), 0.5, rows)`; decides the [PERF] channel fires only when a block really exceeds the target.
- The producer itself: `tests/run_all_report.py:498-502` `if block["elapsed"] > target`, target `PERF_TARGET_SECONDS = 30.0` (`run_all_collect.py:365`, override `$MMDM_TEST_PERF_TARGET`, effective value echoed in the header). It is a hint: "不改退出码、不改判决、不改冷启预算" (`run_all_collect.py:356-360`), and `tests/run_all_harness.py:354-358` strips [PERF] lines (and every elapsed field) when normalising.

### 3c. Readings that measure time but do not judge it

- `tests/test_97_mcp_skeleton.py:933-939` — `elapsed_ms = int((time.monotonic() - began) * 1000)` is recorded, but the criterion at `:1019-1025` is `assertFalse(saw_eof, ...)`; the ms appears only inside the failure text.
- `tests/test_06_bake.py:542-553` and `tests/test_45_append_source_written_back.py:211-220` — `baked_seconds` / `replayed_seconds` via `time.perf_counter()`, only printed (`test_06...:576`, `test_45...:246`); no assertion on them.
- `tests/test_104_edit_digest_once.py` and `tests/test_105_evidence_leaves_the_ordinary_answer.py` — print `duration_ms` / `queue.waited_ms`, but their criteria are **call counts** (`test_105:149-159` `encode_count_problems(label, wanted, delta)`; `test_104:237` `assertGreaterEqual(calls_of(bracket["delta"], REPLAY_PHASE) or 0, 1, ...)`).
- Poll/deadline loops: `test_92...:439-440,571-572,698-699,743-744,2485-2486,3204-3205,3234-3236`; `test_99...:80-81,552-557`.

### 3d. Explicitly: test_90* and test_87*

**Neither judges elapsed time.** Their judgments are about acceptance of names, help text, exit codes and products; the only time-shaped thing attached is the runner's **launch count** (cold starts) — a count, not a duration. Both files have **zero** hits for `duration_ms` / `elapsed` / `time.`.

- `tests/test_90_help_matches_the_binary.py` — `:192-195` `test_every_name_the_help_starts_a_line_is_one_the_binary_takes` (`"the binary does not take it"`); `:197-203` the control name itself reads as not accepted; `:238-250` every declared parameter starts a line and is taken; `:252-258` the declared visible set is exactly the first-stage list; `:295-315` a fake entry is nowhere in the product; `:206-216` the counter-proof ("putting --gizmo-dump back into the help ... this verdict is still green => it is vacuous"); `:218-227` the non-vacuity floor `assertGreaterEqual(len(heads), 20, ...)` and `assertGreaterEqual(len(VERDICT_CACHE), len(heads), "only %d names were really run but there are %d candidates")`. `VERDICT_CACHE` is a per-name **launch ledger** — exactly what the 196 budget counts.
- `tests/test_87_gui_entries.py` — `:473-474` the help run itself is green; `:498-504` one line per entry with a ≤160-byte sentence; `:603-611` the rendered set equals the declared set per entry; `:613-620` both spellings of the second stage render the same text; `:623-646` an undeclared parameter is refused by name (rc=2, empty stdout, no product file); `:649-686` the declared parameters really run the entry and write the expected products; `:686-711` an entry that needs a real window writes nothing when it refuses. The 532 budget is the count of independent launches its four blocks need.

---

## (4) RUNNER MECHANICS RELEVANT TO SCHEDULING

### 4a. `schedule()` and `run_one_block()` (`tests/run_all.py`)

`run_all.py:273-287`, verbatim:

```python
def schedule(items, plans, args, mmdm, tmp_dir, foreign, jobs, handoff):
    """块是同一个工作池里的任务：峰值并发仍然 <= -j，而块数由**声明**固定、不跟随 -j。

    动态领取（谁空谁领下一个）：提交次序 = 模块名 + 块序，结果按提交次序收，
    所以「完成次序」不会漏进任何产物。
    """
    if not items:
        return []
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        futures = []
        for index, item in enumerate(items, start=1):
            report_path = os.path.join(tmp_dir, "%03d.json" % index)
            futures.append((pool.submit(run_one_block, index, item, index, len(items), plans, args,
                                        mmdm, report_path, foreign, handoff), item))
        return [future.result() for future, _item in futures]
```

`run_all.py:237-270` (`run_one_block`), key lines verbatim:

```python
def run_one_block(slot, item, index, total, plans, args, mmdm, report_path, foreign, handoff):
    """派发**一个块**：一个块 = 一个进程（未声明的模块 = 一块，所以执行行为逐字不变）。"""
    name = item["module"]
    argv = [sys.executable, os.path.join(HERE, "run_all.py"),
            "--mmdm", mmdm, "--pattern", args.pattern or DEFAULT_PATTERN, "--tier", args.tier,
            "--_shard", "%d/%d" % (index, total),
            "--_block", item["block"],
            "--_fp", (plans.get(name) or {}).get("fingerprint") or "",
            "--_report", report_path]
    ...
    proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT, env=env, timeout=timeout)
    ...
    return {"module": name, "block": item["block"], "slot": slot, "rc": rc, "timed_out": timed_out,
            "tail": tail, "report": report, "elapsed": time.time() - started, "pid": report.get("pid"),
            "planned_cases": list(item["cases"]) if item["cases"] is not None else None}
```

Facts relevant to scheduling:

- What is parallelized: **work items = (module, block)** (`tests/run_all_worker.py:123-139` `plan_items`; `WHOLE_MODULE_BLOCK = "whole-module"` at `:120`). Each item is one whole child process; the block count is fixed by the **declaration**, not by `-j` (`run_all_worker.py:126-127`: `"块数由**声明**固定，不跟随 -j：-j 只决定工作池有多大，而块是同一个池子里的任务。"`).
- The **only** concurrency cap today is `ThreadPoolExecutor(max_workers=jobs)` at `run_all.py:281`, called from `run_all.py:478-479` with `actual_jobs`.
- `actual_jobs`: `run_all.py:463-464` — `jobs = default_jobs() if args.jobs is None else args.jobs` then `actual_jobs = max(1, min(jobs, len(items) or 1))`.
- `default_jobs()`: `tests/run_all_collect.py:609-610` — `return max(1, min(cpu_count(), DEFAULT_JOBS_CAP))` with `DEFAULT_JOBS_CAP = 8` (`:350`); CLI flag `run_all.py:331-332` with help text `"number of concurrent processes (default min(cpu_count, %d)); -j 1 is the serial escape hatch"`.
- **No semaphore of any kind exists in the runner.** grep for Semaphore/BoundedSemaphore over tests/*.py → 0 hits; the runner's only lock is `RunLock()` at `run_all.py:384`, and every threading hit is inside an individual test module. The single place where concurrency is expressed is the pool at `run_all.py:281-286`; nothing else schedules work.
- Child environment handoff: `env.update(handoff or {})` (`:253`) carries the pre-stage package paths; `env["MMDM_EXE"] = mmdm` (`:251`); foreign binaries via `FOREIGN_ENV` (`:254-255`). Worker timeout: `WORKER_TIMEOUT_ENV = "MMDM_TEST_WORKER_TIMEOUT"`, `WORKER_TIMEOUT_SECONDS = 1800` (`run_all_collect.py:351-352`).

### 4b. How results / [BLOCK] lines are emitted

All of it lives in `tests/run_all_report.py`; one recorder produces both the human text and the JSONL twin (`:192-301` `ResultRecorder`; documented shape at `:199-209`, including `"[BLOCK] … **逐块一行**：模块 / 块名 / pid / rc / 耗时 / 用例数"`).

- Row formats: `format_run_row` `:304-307`; `format_stage_row` `:310-314`; `format_module_row` `:317-324` (**no elapsed on the module row** — comment at `:320-321`: `"模块行**不带耗时**：块并发之后「模块耗时」不再是一个时长（是 max？是 span？是求和？都没有意义）。耗时归到每块那一行"`); `format_block_row` `:327-331`; `format_perf_row` `:334-345`; `format_case_row` `:348-355`.
- Filling the recorder: `record_into()` `:506-532` (`record_module` carries `window_cold_starts` and `cold_start_budget`; `record_block` carries module, block, pid, rc, elapsed, cases, status). Layout: `text_lines()` `:252-283` — per module: [MODULE], then its [BLOCK] rows, then its [PERF] rows, then its [CASE] rows; transcripts appended last.
- File paths: `result_path(tier, jobs)` `:40-43` → build/test-results/<UTC>-<tier>-j<jobs>.txt; machine-readable twin `jsonl_path()` `:46-51` (same stamp/tier/jobs, extension swapped).
- Block → module aggregation: `classify()` `:81-168` (statuses drift / mismatch / unknown / foreign / ran, plus "undeclared" when the declaration has problems); `"elapsed": max(entry["elapsed"] for entry in entries)` at `:145`; cold starts are **summed across a module's blocks**: `:155` `merged["cold_starts"] += entry["cold_starts"]` (comment at `:144`: `"冷启预算按**模块跨块求和**"`).
- Cold-start verdict: `cold_start_budget()` `:447-450` (None if the module has no entry) and `cold_start_over_budget()` `:453-465` → printed as `[OVER-BUDGET]` with the module, the count and the budget (`:421-430`).
- stdout summary: `stdout_summary()` `:598-627` — `[INFO] tier=%s jobs=%d pattern=%s elapsed=%.1fs perf=%d` and `[RESULT] passed %d, failed %d, ...`; the perf count must not enter [RESULT] (`:605` comment).

### 4c. `tests/run_all_lock.py` — what RunLock protects

Scope = **one checkout** (hence one build tree), enforced with one file.

- Docstring `:68-72` (verbatim): `"同一 checkout 里一份整跑一把锁：锁文件是（checkout 下）build/test-tmp/run-all.lock。 为什么要有它：两份整跑共用 build/test-tmp/<module>/，实测第二份会把第一份的产物删掉…跨 worktree 各自的 build 目录互不影响，所以这把锁只管「同一个 checkout 里的并发」。"`
- Path constant: `RUN_LOCK_PATH = os.path.join(tmp_root.TEST_TMP, "run-all.lock")` (`run_all_collect.py:373-379`).
- Four cases → three actions (`:74-81`): lock absent ⇒ take it (`create_exclusive` uses `O_CREAT|O_EXCL|O_WRONLY`, `:123-136`); holder pid **dead** ⇒ take over (`overwrite` writes a temp file then `os.replace`, `:138-149`); holder alive and **I am its descendant** ⇒ pass through *without* taking it (`:163-164`; the token lives in `RUN_LOCK_ENV`, set in `claim()` `:184-187` and inherited through `run_one_block`'s env); holder alive and unrelated ⇒ named refusal, rc=2 (`refuse()` `:189-198`), raised before any module runs (`run_all.py:382-390`).
- It does **not** lock the binaries, the build/*.exe artifacts or the package stage, and it does not throttle parallelism inside one run (only max_workers does).
- The liveness test is Windows-specific: `process_alive()` `:19-64` uses `OpenProcess` + `GetExitCodeProcess` against STILL_ACTIVE(259); `"Windows 上不能用 os.kill(pid, 0)：那里的 os.kill 是 TerminateProcess，会**把那个进程杀掉**"`. Unreadable/unresolvable ⇒ treated as not alive (`"宁可接管一把陈旧锁，也不把整个 checkout 永久卡住"`).
- Its self-test is `tests/test_run_all_lock.py` (`HOLD_SECONDS = 90.0` at `:49`).

### 4d. `declaration_scan` / `block()`, and the cost of a new declaration kind

- `block()` — `tests/run_all_plan.py:100-109`: `return {"name": name, "why": why, "members": list(members)}` — short name, non-empty reason, and **method objects** (not string rosters: `DeclaredMember` `:53-90`, `"a hand-written roster rots silently"`).
- `declaration_scan(name)` — `:131-147`: reads **source text only, importing nothing**, and returns `{"marker": marker is not None, "function": function is not None, "where": marker or function}`, where the marker is a COMMENT token containing `BLOCK-MODULE:` (`:112-129`) and the function is a module-level `def block_partition(...)` found via `ast.parse` (`:150-164`). Its docstring (`:132-137`): `"* BLOCK-MODULE: 这句 marker 说「该问谁」； * 约定的函数名 block_partition() 是那份声明。 返回两半各自在不在：两半都能被判，才谈得上「有 marker 没函数」与「有函数没 marker」。"`
- Downstream chain: `declared_block_modules()` `:453-463` → `plan_worker()` `:430-450` (child process; the parent reads its `[PLAN]` JSON line; timeout `PLAN_TIMEOUT_ENV = "MMDM_TEST_PLAN_TIMEOUT"`, `PLAN_TIMEOUT_SECONDS = 300` at `:39-40`) → `plan_main()` `:416-427` → `declaration_of()` `:173-233` (wrapped in `DeclarationWatch` `:343-413`, which notes process starts and file writes) → `normalise_block()` `:236-267` → `partition_problems()` `:284-327` → `partition_fingerprint()` `:330-340` → `plan_blocks()` `:466-493`.
- Cost of adding a **new declaration kind** (facts, not a proposal): the machinery is per-marker and per-scanner, and the two existing kinds already use **two different scanners** —
  - `BLOCK-MODULE:` ⇒ constant `run_all_plan.py:31`, `marker_comment_line()` (tokenize), `declared_function_line()` (ast), a two-way registry check against module sources;
  - `WINDOW-MODULE:` ⇒ constant `run_all_collect.py:595`, a single substring test in `declared_window_modules()` (`:624-639`), a one-way check at `run_all.py:362-365`, with the numbers living in a separate table.
  There is no generic declaration registry: nothing in run_all.py enumerates kinds. The only generic-looking spots are hardcoded tuples in three self-test modules — `tests/run_all_harness.py:105`, `tests/test_run_all_stale_guard.py:34`, `tests/test_tools_mise_test.py:116` all do `for name in ("FULL_TIER_ONLY", "SELF_TEST_ONLY", "PACKAGE_STAGE_CONSUMERS", "WINDOW_COLD_START_BUDGETS"):`.

## (5) TIERING & ENTRY POINTS

### 5a. `mise.toml` task definitions

`mise.toml` declares only two `[tasks.*]` entries plus the environment; the branching entry points are mise **file tasks** in mise-tasks/ (`mise.toml:1-2`: `"任务入口、环境默认值、宿主工具都声明在这一个文件里；入口自己的逻辑在 mise-tasks/（file task）。"`).

`mise.toml:8-15` (the orchestration table, in prose):

> `# mise run test（mise-tasks/test.py，file task）只接 runner 参数；构建参数到这里一律点名拒绝`
> `#   不带参数 / --tier fast -> mise run build（快档没有一条判据消费便携包，那份构建是白付的）`
> `#   --tier full            -> mise run build 之后 mise run portable-build（两份都要：全量档 测的是 build 下那个 mmdm.exe，打包前置阶段喂的是便携那份）`
> `#   --tier self-test       -> mise run build（自检档的判据测的是测试/构建入口机器本身，没有一条消费便携包，那份构建是白付的）`
> `#   --no-build             -> 一次 configure 都不跑（--mmdm <exe> 隐含它）`

`mise.toml:57-65` — the only two declarative tasks, verbatim:

```toml
[tasks.portable-build]
description = "便携版构建（只由全量档追加的第二份构建；快档与自检档都不建）：MMDM_BUILD_DIR=${MMDM_PACK_EXE_DIR} + MMDM_PORTABLE_BUILD=ON"
env = { MMDM_BUILD_DIR = "{{ env.MMDM_PACK_EXE_DIR }}", MMDM_PORTABLE_BUILD = "ON" }
run = "mise run build"

[tasks.pack]
description = "便携构建 + 判据 + 打 zip -> build/portable-build/ 与 build/dist/"
depends = ["portable-build"]
run = "python tools/pack_portable.py"
```

`build` and `clean` are file tasks carrying only a `#MISE description` line:

- `mise-tasks/build.py:2` — `#MISE description="配置 + 构建开发版 -> build/mmdm.exe（vcvars64 + VS 自带的 cmake/ninja；别的平台用 PATH 上的）"`
- `mise-tasks/clean.py:2` — `#MISE description="清理 .dsh/ 与 build/ 下的临时文件（白名单之外全删；默认只打印计划，--apply 才真的删）"`
- `mise-tasks/test.py:2` — `#MISE description="按档构建 + 跑测试：快档与自检档只建开发版；--tier full 在它之后加一份便携版；--no-build 一次 configure 都不跑（--mmdm 隐含它）"`

### 5b. How --tier / --no-build are wired, and where the exit-code logic lives

All of it is `mise-tasks/test.py` (279 lines); none of it is in mise.toml.

- Argument split: `TASK_FLAGS = ("--no-build",)` (`:52`); `RUNNER_FLAGS_WITH_VALUE = ("--tier", "--jobs", "-j", "--pattern", "--mmdm")` (`:53`); `RUNNER_FLAGS = ("--verbose", "--allow-stale-binary", "--list")` (`:54`); `HELP_FLAGS = ("-h", "--help", "/?")` (`:55`); assembled by `parse_arguments()` `:135-162`; unknown tokens are refused by name, with `-D…` classified as a build argument (`:123-132`).
- Tier decision table: `build_plan(task_flags, runner_args)` `:191-216` returns the self-report lines plus the mise tasks to run — `--mmdm` ⇒ `[]` (`:195-199`), `--no-build` ⇒ `[]` (`:200-203`), full ⇒ `["build", "portable-build"]` (`:204-209`), self-test ⇒ `["build"]` (`:210-213`), otherwise ⇒ `["build"]` (`:214-216`). Its docstring says: `"这一份表就是本入口的编排。-> (自报行, 要 mise run 的任务名列表)。"`
- Order of operations in `main()` `:224-275`: pinned-CPython check first (`:226-230`), then argument classification, then tier validity (`:242-246`), then the default-pattern refusal (`:250-254`), then the builds (`:256-263`), then the runner (`:265-270`): `rc = subprocess.run([python, os.path.join(ROOT, "tests", "run_all.py"), *runner_args], cwd=ROOT).returncode`.
- Exit codes, declared at `:22-25` and `:68-74`: `0 绿 / 1 pinned CPython 不在 / 2 构建失败 / 3 测试失败 / 4 pin 不符 / 5 pin 校验器不在 / 6 参数被点名拒绝（构建参数、不认识的名字、档位取值不合法、默认 pattern、flag 缺值）。` plus `"runner 的拒绝（守卫 rc=2）也记 3：这个入口的 2 是"构建失败"，不许两件事共用一个码。"` — implemented at `:271-273` (`if rc != 0: fail("tests failed (exit %d)" % rc); return EXIT_TESTS_FAILED`).
- The default-pattern refusal shares one implementation with the runner: `from run_all_collect import default_pattern_verdict, normalize_pattern` (`:43`), called at `:250-254`; the runner's own copy of that check is `tests/run_all.py:399-401` (rc=2, "before any module runs").

### 5c. Any existing top-level directory like benchmarks/?

**No.** Root entries: `AGENTS.md, CMakeLists.txt, CONTEXT.md, LICENSE, THIRD_PARTY_NOTICES, assets, build, cmake, docs, i18n, licenses, mcp, mise-tasks, mise.toml, profiles, scripts, src, tests, third_party, tools`. No benchmarks/, no perf/.

### 5d. What lives in tools/ (files)

`api_doc.py, blender_dump_bones.py, check_cjk_literals.py, check_determinism.py, check_portable.py, check_recorded_bytes_eol.py, check_sha256_implementations.py, cmake_driver.py, compare_bake_blender.py, control_port_doc.py, control_port_prose.md, deploy_crt.py, deploy_qt.py, dsh_root.py, fk_ik_edit_pipeline.py, gui_cache_guard.py, hashing.py, pack_portable.py, per_command_baseline.py, pinned_python.py, pmx_candidate_variants.py, pmx_field_diff.py, pmx_limits.py, pmx_strict_parser.py, portable_common.py, python_embed.py, skill_doc.py, skill_prose.md, vendor_refs.py, verify_alembic_vendor.py, verify_bullet_vendor.py, verify_manifest_e2e.py, verify_nanoem_vendor.py, verify_python_pin.py, verify_qt.py, verify_saba_harness.py, cjk_literal_allowlist.jsonl, .gitattributes` — plus the subdirectories `tools/mmd_harness/` and `tools/saba_harness/` (each with a README).

### 5e. tools/per_command_baseline.py — docstring, and what it writes

Docstring, `tools/per_command_baseline.py:1-26` (verbatim):

> `"""每条会话命令的耗时与相位分布：一份可复跑的基准（取证工具，不是判据）。`
> `这里跑的是**真资产**与一份与那次试用**同形状**的 268 条命令脚本（同帧、同骨、同算式）。它做四件事：`
> `1. 把那份脚本写到 --out（--script-name 决定文件名，--script-path 指向一份已经在那儿的）， --script-only 只做这一步就退：不起窗口、不出读数 —— 验收就是这样把新 API 那一份留在真资产旁边、 与那次试用那份并存的；`
> `2. **一条会话命令一条控制端口请求**地跑完，每条命令前后各读一次那条按需的相位读数（op=phases）， 记下 duration_ms / queue.waited_ms 与两次读的差；`
> `3. 把全部读数写成一份 JSON，并按 kind 打一张汇总表（条数 / 和 / 均值 / 最大，以及每一相的毫秒和）；`
> `4. --once：整个脚本作为**一条** run_script 请求跑一遍（那次试用与验收的那个形状），量它的总墙钟， 请求前后各读一次相位累计，答案里那一份 state 说明这 268 条真的跑完了。`
> `为什么读数只取自这条缝：duration_ms 是**产品自己**在窗口线程上记的那一段，queue.waited_ms 是端口 线程记的等的那一段，而相位累计是产品在旁边自己数的 —— 三者都出自**一次真跑**，这里一个都不自己算。`
> `相位读数的口径是**两次读的差**（本仓既有的成对读数形状）：读数只按**名字**取，不按位置；所以这里 不假设那六个相位的顺序，也不假设一共只有六个键…`
> `它**不进测试**：tests/ 里没有任何一条用例调它，它也不住在 tests/ 下。跑在验收与开发时。`
> `机器前提：数字都在**醒着的机器**上量；同一份 JSON 里记着跑它的这台机器（平台 / 核数），换机器 读到的差异首先应当读成前提差异。`
> `"""`

**Yes, it writes to disk**, under the required `--out` directory (`:378`: `parser.add_argument("--out", required=True, help="the directory the script and the readings land in")`), with fixed names `SCRIPT_NAME = "complex_edits.py"` (`:50`), `READINGS_NAME = "per-command-baseline.json"` (`:52`), `ONCE_READINGS_NAME = "one-request-baseline.json"` (`:54`); all written UTF-8 with newline="LF".

- the script: `:525-526`; `--script-only` exits right after (`:530-537`).
- per-command readings JSON (`json.dump(document, handle, indent=1)` at `:623-625`), shape built at `:554-570` and `:592-621`: top level `tool, mode: "per-command", started_utc, premise, gui, model, motion, script, script_sha256, script_lines, plan_commands, ran_from, ran_to, setup[], commands[]`; each `commands[]` row is `{"index", "kind", "frame", "code", "duration_ms", "waited_ms", "wall_ms", "ok", "refused", "phases"}`; then `window_lines_at_start / window_lines_at_end / elapsed_s / sum_duration_ms / sum_waited_ms / phase_sums_ms / by_kind / failed_commands`.
- `--once` readings JSON (`:480-483`): `document["answer"] = {"ok", "refused", "exit_code", "duration_ms", "waited_ms", "wall_s", "state", "text", "traceback", "refusal"}` (`:461-472`), plus `phases_before / phases_after / phases_delta / window_lines_at_end / elapsed_s`.
- Return code: `return 0 if answer.get("ok") else 1` (`:504`).

---

## (6) EXISTING DISCIPLINE DOCS

### 6a. docs/agents/test-disciplines.md (65 lines) — the rules, quoted

Scope line (`:3`): `"本文件只讲**写用例、跑用例时该怎么做**。测试机器自身的形状（结果文件、块调度、窗口冷启预算、三档的收集语义）住在 ADR-0018 / 0020 / 0027 / 0028 与 tests/ 的源码里，这里不复述。"`

§1 "每条守护检查都要有一条会失败的路径" (`:5-9`):
- `"成对交付：**正控**（正常输入绿）+ **反证**（故意弄坏 ⇒ 必须红，红里点名判什么 / 期望什么 / 实际拿到什么）。"`
- `"报告贴三次原始输出：先红 → 修好 → 转绿。"`
- `"期望值来自资产 / 规范 / 上游；不许被测实现自己造。"`

§1.1 反证三问 (`:11-15`): `"1. 这个改动真的会让被测的那个数变吗？（在判据上不变的改动 = 空反证） 2. 它只动了被测的那一样吗？（对照臂跟着变 ⇒ 作废） 3. 不写这段代码，这条判据会红吗？（撞不红 ⇒ 没覆盖）"`

§1.2 盲区 (`:17-19`): `"问「有没有一种坏法能让这一条不红、而产品确实坏了？」答得出就再立一条形状不同的判据。本仓三对：位置 + 内角；数值逐位 + 写回是不是 no-op；摘要 + 产品字节。"`

§1.3 红了先排除四个候选，再怪产品 (`:21-26`) — the control-group rule (`:23`): `"判据在控制组上也红 ⇒ 那是仪器的性质。换成相对基线（差分）的判据；不许放宽容差，不许排除出问题的对象。"`
The **timing** rule, verbatim (`:26`):
> `"- **环境**：wall-clock 超时在机器睡眠时会凭空触发；复现不出来的「超时红」不当产品缺陷修（三条一起看：手工跑秒级通过 + 整跑 wall-clock 膨胀 + 超时那步是重活）。性能数字在醒着的机器上量并写明前提。"`

§1.4 守卫会变空洞 (`:28-31`): `"- 判「某件事没发生」的守卫，在它监视的东西真的出现之后，重新问：这次它还能失败吗？"` and `"- 跨文档搬运的数字在使用点重新测；每个数带生产者（命令 / 脚本 / file:line）；转记不许合并同类项；票面说 X=N 先自己量，不同以实测为准并报上去。"`

§2 skip 必须打印原因与它找过的所有路径 (`:37-43`): the reason must name the missing file/dir, every candidate path searched (marked exist / not), and the fetch-back command; per-case reasons land in build/test-results/ and only `--verbose` puts them back on stdout; `"**该 skip 的场景不许抛异常**"`; only two boundary implementations (`tests/ground_truth.py` red / `tools/vendor_refs.py` skip); `"skip 基线 0 条（带 Qt 构建时：设了 MMDM_QT_ROOT 才有 mmdm_gui.exe，否则 GUI 的 9 条响亮跳过，不是回归）。"`

§3 判据之外的规矩 (`:45-55`), nine numbered rules; the judgment-shaped ones:
- `"1. 判状态用 git 自己的产物（git ls-files -u 行数、git diff --name-only --diff-filter=U、退出码），不 grep 人或机器写的文本；不拿自己打印的话当判据；宣布「在跑」前先确认进程存在。"`
- `"2. 清单型判据双向判（白名单 ⊆ 候选 + 候选 ⊆ 白名单），多出来的每一条都写理由。"`
- `"3. 每个非零返回都要有理由行，且理由行与返回条件看同一份数据。"`
- `"4. 探测「能不能做某件事」要真做一次（建探针文件再删），不看属性（FILE_ATTRIBUTE_READONLY 不可信）。"`
- `"5. 被「配方」钉住字节的文件：改一边必须把另一边跟上（重新部署 / 重新钉，或定格成历史并写明，或登记例外），并把核对跑绿。"`
- `"7. 要放行用声明式开关（--allow-stale-binary）并写理由；不改元数据 / 时间戳 / 环境变量让检查「恰好通过」。"`
- `"9. 用例的 scratch 只有一个落点：build/test-tmp/<模块>/，那个根的唯一实现是 tests/tmp_root.py…"`

§4 跑测试 (`:57-61`):
- `"日常验证 = 构建 + **快档**（mise run test）；发布与收尾 = 构建 + **全量档**（--tier full），回报里必须贴一次本次的结果文件路径（build/test-results/ 下按 UTC 命名的那个）；**改动涉及测试机器或构建入口时再跑一次自检档**（mise run test --tier self-test）。"`
- `"**「快档绿」只对它收集到的用例成立**，读成「全绿」就是错的；「跑一切」没有单条命令，是全量档 + 自检档两条连跑。"`
- `"新用例要挂进测试机器时（模块重 / 起窗口 / 被测对象是入口机器本身），按 ADR-0020 / 0027 / 0028 登记并写非空理由；机制、判据与名单住在那些 ADR 与 tests/ 里。"`

§5 性能 (`:63-65`) — the whole paragraph, verbatim:
> `"测试结果中的 perf=n 表示测试中有 n 个块耗时超过阈值。此时应考虑拆分相应的块。详细信息在结果文件中以 [PERF] 开头的行。"`

### 6b. docs/adr/summary.md — entries touching tests / tiers / acceptance / benchmark / timing / real window / preview

`docs/adr/summary.md` is 40 lines: one line per ADR, 0001-0036; it is an index only (`:3`: `"本文件只是索引：定论、理由与适用域以各 ADR 原文为准。"`). Relevant entries:

- **0018** `docs/adr/0018-docs-are-build-guides-not-design-notes.md` — `"docs 只讲环境与构建：实现的标准是代码、历史住 .scratch、指导思想住 ADR，且不许任何判据去读 docs 的文本。"`
- **0020** `docs/adr/0020-the-default-tier-is-the-fast-one.md` — `"默认档是快档，全量档是显式声明：不在快档的模块**不被收集**（不是 skip，0-skip 基线语义不变），快档必须自报「未跑多少条 + 怎么跑到」，名单住在 runner 的代码里且每条理由非空。"`
- **0027** `docs/adr/0027-a-module-is-the-blocks-it-declares.md` — `"a module is the blocks it declares; the runner schedules them：调度单位从模块下沉到**块**；模块只声明**独立性**（哪些用例可以重叠、哪些必须同块），调度策略仍然归 runner —— 所以块数不随 -j 变、峰值并发仍然由 -j 封顶；未声明的模块仍然恰好一块，执行行为逐字不变。"`
- **0028** `docs/adr/0028-the-third-tier-is-the-self-test-one.md` — `"第三条档 self-test 与 pattern 覆盖档位：判测试机器的那批模块有自己的档（既不进快档也不进全量档、只建开发版），full 从此不含自检族；self-test 与 pattern 是显式窄跑不报射程，显式 pattern 覆盖档位、默认 pattern 串建之前被拒，「跑一切」= 两条命令连跑。"`
- **0035** `docs/adr/0035-two-previews-one-to-look-at-the-other-to-deliver.md` — `"两份预览：一份用来看，一份用来交付：编辑时看的**实时预览**（常驻、按现实时间推进、不可复现）与交付读的**导出预览**（从起始帧重放、逐位可复现）分开命名；默认按"有没有真窗口"分（无真窗口默认导出预览，让既有判据零改动），控制端口与截图服从当前模式，所以那条路上的读数不总等价于交付结果。"`
- **0036** `docs/adr/0036-both-previews-stand-on-one-world-machinery.md` — `"两条预览平等地站在同一套世界推进结构上：世界怎么推进（建世界 / 重置 / 走子步 / 预滚 / 报告 + 世界帧号那一格）是**公共结构**，什么时候推进、推进多少、什么时候重建归各自的**策略**，模式判断不许出现在公共结构里…实时预览不上预滚（所以从第一帧就与导出不同）、按节拍走不按挂钟走（落后丢掉），编辑读物理写回**之前**那一遍姿态。"`
- **0034** `docs/adr/0034-the-request-ends-at-nul-so-the-client-does-not-half-close.md` — the timing fact behind `WAITING_FLOOR_MS = 120000`: `"半关之后的空闲连接会被环境在 120.0 s 拆掉（实测：不半关空等 700 s 无事、真端口上排队 212.3 s 拿到答案）…"`
- **0021** `docs/adr/0021-physics-purpose-and-criteria.md` — `"物理的目的与判据：物理的目的是还原 PMX 作者的意图…判据是与 MMD 采集对比但 H2 只覆盖稳态，预滚的正当性归 H1…"` (criteria-shaped).
- **0031** `docs/adr/0031-the-control-port-has-its-own-thread-and-a-serial-queue.md` and **0030** `docs/adr/0030-agent-first-and-interruption-is-its-counterpart.md` — the queueing / interruption readings the control-port criteria judge on; `kill`'s contract `"只住在这一条"` (0031).

No ADR in docs/adr/ is about benchmarks or per-command cost measurement as such; the `[PERF]` / `perf=n` channel is defined in code (`run_all_collect.py:354-365`, `run_all_report.py:334-345` and `:486-503`) and appears in docs only in test-disciplines.md §5.

### 6c. CONTEXT.md (repo root) — terms about test tiers / acceptance / benchmark

`CONTEXT.md` is a 299-line vocabulary file (`:3`: `"本文件是本项目的词汇表，不是规格、不是设计文档。"`). It defines **no** term for test tiers, for acceptance as a discipline, or for benchmarks. The closest entries:

- `**Oracle（基准）**` (`:231-234`): `"用真实 MikuMikuDance 与 MMDBridge 采集的参考数据，用于离线标定与人工比对。 它不是 CI 的验收门槛，也不是我们要复刻的目标。 _Avoid_: 真值、参考解"`
- `**净化环境 (Purified Environment)**` (`:289-291`): `"验收便携包时用的那一套环境：剥掉 PATH 上的 Qt 与 Python、清空所有 MMDM_* 变量、cwd 不在仓库里。"`
- `**窗口路径 (Window Path)**` (`:293-299`): `"便携包验收里"真的点一遍窗口"的那条路：解压出来的那个 exe 在**净化环境**里跑 window_probe 入口，**真的**触发菜单项…"`
- `**固定开销 (Fixed Overhead)**` (`:85-89`) and `**可变开销 (Variable Cost)**` (`:91-94`) — the two cost terms the test_109 criterion is written against; the contract sentence is `"它不随工程规模增长是**契约**——涨了就是缺陷，不是"工程大本来就慢"。"`
- `**测试样机 (Test Fixture)**` (`:236-238`) — fixtures only.

### 6d. CONTEXT-MAP.md?

**Not found.** `glob CONTEXT-MAP.md` (basename match at any depth) returns nothing. AGENTS.md says: `"Single-context: CONTEXT.md + docs/adr/ at the repo root. See docs/agents/domain.md."`

---

## (7) SELF-TESTS OF THE TEST SYSTEM

Eleven modules (tests/test_run_all_*.py), all registered in `SELF_TEST_ONLY` (`run_all_collect.py:204-244`) and all carrying a `# SELF-TEST-MODULE:` marker:

| file | what it judges (one line) |
|---|---|
| `tests/test_run_all_blocks.py` | the block mechanism of ADR-0027 end-to-end on fake repos: declaration shape, parent-side validation, per-block scheduling, the [BLOCK] ledger, "one block = one process", block count not following -j, crash/timeout confined to one block, cross-block cold-start sum, plus its counter-proofs (marker: `SELF-TEST-MODULE: tests/run_all.py -- the block mechanism (ADR-0027) and its adversarial half`) |
| `tests/test_run_all_cold_start_budget.py` | the window cold-start budget: the count really arrives from `subprocess.Popen` and is compared with the table; over-budget voids the module and names it; the table itself is judged two-way (`:122-123`: `table = set(run_all.WINDOW_COLD_START_BUDGETS)` / `declared = set(run_all.declared_window_modules())`) |
| `tests/test_run_all_foreign_binary.py` | the foreign-binary watch: a module that executes a binary which is not a target of this configuration has its verdict voided |
| `tests/test_run_all_lock.py` | the whole-run lock: a second whole run in one checkout is refused by name before any module runs, while the holder's own nested run passes (the evidence is on-disk products, not printed text) |
| `tests/test_run_all_parallel.py` | parity: the same batch of cases at -j 1 and -j N must agree case by case and on the normalised result file |
| `tests/test_run_all_perf.py` | the [PERF] channel: one row per over-target block, the effective target echoed in the header, perf=N on stdout only, and that it never touches a verdict |
| `tests/test_run_all_prestage.py` | the shared packaging pre-stage: the package is built exactly once and consumers only read it |
| `tests/test_run_all_result_file.py` | the result-file shape: one line per case with a stable prefix and a really measured elapsed, plus the JSONL twin from the same recorder |
| `tests/test_run_all_skip_path.py` | the skip contract: a missing thing skips loudly with every path searched and the fetch-back command (and starts a nested whole run in the same checkout) |
| `tests/test_run_all_stale_guard.py` | the stale-binary guard: it really walks the build graph (ninja -t inputs + -t deps) before judging |
| `tests/test_run_all_tiers.py` | the tier registry and the scope it reports: really runs the runner on fake repos and on the real one (--list), with the registry judged two-way against the markers in module sources |

Four further modules in the same tier judge the test / build machine itself (`SELF_TEST_ONLY`, `run_all_collect.py:234-243`): `test_tools_mise_build.py`, `test_tools_mise_test.py`, `test_scratch_files_have_one_root.py`, `test_71_environment_boundary.py`.

---

## Uncertainty list

- "A module that needs a real window but does not declare it": no fast-tier case found. The packaged-acceptance modules (`test_15`, `test_06`) do start GUI processes and are invisible to the counter because the packaged GUI is renamed MikuMikuDream.exe (`tools/portable_common.py:44`). I did not audit every module that could spawn a window indirectly through a tools/ helper.
- test_90 / test_87: I confirmed no time-based assertion exists in either file and that the attached budgets are counts, but I did not read all of their combined lines end to end.
- ADR index: docs/adr/summary.md stops at 0036; I did not check whether ADR files numbered after 0036 exist but are missing from the index.
- `tests/test_79_physics_long_range.py` (`TIME_BUDGET_SECONDS = 120.0`) and `tests/test_114` (`HIDDEN_MS = 9000`) are the two clearest elapsed-time thresholds in the product test tree; whether they are load-sensitive on this machine was not measured (no test was run).
- The window blocks / non-window blocks split in (2) uses the `WINDOW-MODULE:` declaration as the classifier; a module that starts a window without declaring it would be counted on the "rest" side (which is exactly the failure mode 1d looks for).

