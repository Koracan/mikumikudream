# 10: 写回缝不再拿派生量当写入门槛

**What to build:** 写回只拒两类帧——负帧，与超过荒唐值上界的帧（本票点名：1000000 帧，30fps 约九小时，没有真实动作碰得到；单一定义是 `src/eval/motion_edit.cpp` 的 `kTheAbsurdFrameBound`，四条写回路径读同一处）；动作的末尾仍是派生量，写回之后由会话重算，四个写回入口（骨、形态、控制器值、IK 开关）的行为一致。

**Blocked by:** 无

**Status:** resolved

- [x] 在一个末尾为 60 的动作上落到帧 100 的键：写入成功，读数的末尾从 60 变成 100
- [x] 时间视图的刻度跟着长到 100（读数报出可见区间的末尾）
- [x] 负帧仍按名拒绝（正控）
- [x] 超过荒唐值上界的帧按名拒绝，并说清"是这个模型坏了，不是动作太长"
- [x] 四个入口行为一致：骨、形态、控制器值、IK 开关都能把末尾撑长（骨 / 形态 / 控制器值三条从外面判了；IK 开关没有产品入口，见 Comments 与"判不了什么"）
- [x] 反证：把"帧不许超过末尾"那一句加回去，第一条必红

## 今天的样子

四处写回都用动作的末尾当上限，而同一个文件里另一处写着末尾是派生量、要由会话重算——于是"写一个更远的键让末尾跟着长"在定义上不可达。

## Comments

### 做了什么

写回缝（`src/eval/motion_edit.cpp`）：新增一处常量与一段拒绝文字 `refused_frame_text(op, frame)`，只拒两类帧——负帧（"frame -1 is negative: the timeline has no position below zero -- nothing was written"）与超过 `kTheAbsurdFrameBound` = 1000000 的帧（"frame 2000000000 is beyond the ABSURD frame bound (1000000), which no real motion reaches: the model is broken, this number is nonsense -- the motion's end is a consequence of its keys, not the thing that refused this frame; nothing was written"）。四条写回路径 `apply_bone_key_edit` / `apply_morph_key_edit` / `set_controller_value` / `set_ik_switch` 都改成读这一处：不再各自读 `motion.max_frame`，也没有第二份上界。骨头是同一处（`src/eval/motion_edit.cpp` 的匿名命名空间），没有另立文件。

末尾仍是派生量，一处都没换：会话的 `recompute_the_numbers` / `recompute_the_range`（`src/session/timeline_edit.cpp`）一个字节没动，写回之后照旧由它重算 `scene_.timeline.end` 与 `motion.max_frame`（控制口那条 `declares_edit_writes` 的收尾、`AppSession` 的几个写回方法本来就调它）。没有为"扩跨度"新立算子；场景时间轴末尾没有被拿来做第二处上限。

一处必要的补：`max_motion_key_frame`（`src/session/timeline.cpp`，末尾这个派生量的唯一定义）原先只数骨 / 形态 / IK 三种键。控制器键也是这份动作的键（时间视图给控制器画菱形），所以它现在也数进去——不补这一处，"往 100 落一个控制器值"的末尾会留在 60，第四条入口就成了空话。`stale_max_frame_warning`（`motion_edit.cpp`）按同一条口径补上控制器键，并且把"after a deletion"改成"after an edit that moves the end"，否则它会把一个刚被会话算对的末尾说成"落后于自己的键"。

公开承诺：`motion_set_key` / `motion_delete_key` / `motion_set_morph_key` 的 `frame` 参数说明从"0 up to the motion's last frame（making a motion longer is a separate operation）"改成"任何非负、未过荒唐上界的帧；越过最后一个键就在那里延长，会话在写回之后重算末尾"；`motion_edit.h` 里那两条"不把帧推到动作区间之外"的注释同步改。

### 判据在哪

新模块 `tests/test_269_a_key_can_extend_the_span.py`（8 例，全绿）。样机 `content-rich.pmx` + `chain-hang.vmd`（它的最大键帧是 60，由 `tests/fixture_bytes.py` 自己从 VMD 字节算出来，不抄产品的读数）；期望值来自资产与票面，不来自被测实现。

1. 第一格 → `TheEndFollowsTheKeyTest.test_a_key_beyond_the_end_grows_the_end`：无窗口宿主上 `open_model` + `open_motion`，`state` 的 `end_frame` 先是 60（资产的最大键帧），`motion_set_key` 在帧 100 落一个平移键之后是 100；存盘之后盘上工程里这段动作的最大键帧是 100，并且 `全ての親` 在 100 上的那一个键的平移就是写下去的 `1,2,3`。反证：把成功之后读到的 `end_frame` 换回 60，`TheCriterionCanGoRedTest.test_a_doctored_end_is_caught` 必红（同一份读数，判词分得开 60 与 100）。
2. 第二格 → `TheTimeViewFollowsTheEndTest.test_the_time_views_visible_interval_ends_at_100`：一扇 offscreen 窗口（`mmdm_gui.exe python --script`）开同样的样机，`time_view` 读数的 `end_frame` 写前是 60，经 `set_controller_value` 在 100 落键（它自己会重算末尾）之后是 100，`start_frame` 仍是 0，会话自己的 `state.end_frame` 同时是 100。
3. 第三格 → `TheRefusedFramesTest.test_a_negative_frame_is_refused_by_name`：`set_controller_value` 在 -1 上被拒，答案点名 -1，末尾仍是 60，存盘之后盘上这段动作的最大键帧仍是 60（一次被拒的写入不多出一个键）。这一臂在基线那一跑里就是绿的那一条（正控）。
4. 第四格 → `TheRefusedFramesTest.test_an_absurd_frame_is_refused_and_blames_the_model`：帧 2000000000（比票面那个上界远得多，故意不把常数钉在判据里）被 `motion_set_key` 按名拒绝，答案点名那一帧、说这是模型坏了（`model` + `broken`）、并且不含"too long"这种把责任推给动作长度的说法；末尾与盘上的最大键帧都不动。
5. 第五格 → `TheFourEntryPointsTest` 三条：骨键（`motion_set_key`）、形态键（`motion_set_morph_key` 落 `テスト押上`）、控制器值（一条产品自己存下来的工程里加一条非骨控制器轨道 `arm.ik.target`，`set_controller_value` 落 100）各自把末尾 60 → 100，并且盘上工程里那条轨道在 100 上真的有一个键。IK 开关没有产品入口，见"判不了什么"。
6. 第六格（反证）→ 产品级：把"帧不许超过末尾"那句加回骨头键那条路，第一条与第四格、以及窗口那一格必红（原始输出见下）。模块里另有一条 `test_a_doctored_end_is_caught`。

### 先红后绿

先红：产品一个字节没改（基线那一份树，只加了本模块）时跑同一条命令：

```
mise run test --no-build --pattern test_269_a_key_can_extend_the_span -j 3
[RESULT] passed 1, failed 7, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file)
build/test-results/20261028T102743Z-pattern-j3.txt
[MODULE] module=test_269_a_key_can_extend_the_span cases=8 blocks=1 window_cold_starts=1 window_cold_start_budget=1
[CASE] ...TheEndFollowsTheKeyTest.test_a_key_beyond_the_end_grows_the_end status=fail reason=AssertionError: the key at frame 100 was refused (exit_code=1): [FAIL] motion_set_key: frame 100 is outside [0, 60] (the motion's max frame): extending a motion's span is a separate operation, not this one -- nothing was written
[CASE] ...TheFourEntryPointsTest.test_the_bone_key_grows_the_end status=fail reason=AssertionError: the bone key at frame 100 was refused (exit_code=1): [FAIL] motion_set_key: frame 100 is outside [0, 60] (the motion's max frame): extending a motion's span is a separate operation, not this one -- nothing was written
[CASE] ...TheFourEntryPointsTest.test_the_morph_key_grows_the_end status=fail reason=AssertionError: the morph key at frame 100 was refused (exit_code=1): [FAIL] motion_set_morph_key: frame 100 is outside [0, 60] (the motion's max frame): extending a motion's span is a separate operation, not this one -- nothing was written
[CASE] ...TheFourEntryPointsTest.test_the_controller_value_grows_the_end status=fail reason=AssertionError: the controller value at frame 100 was refused (exit_code=2): set_controller_value: frame 100 is outside [0, 60] (the motion's max frame): extending a motion's span is a separate operation, not this one -- nothing was written
[CASE] ...TheRefusedFramesTest.test_an_absurd_frame_is_refused_and_blames_the_model status=fail reason=AssertionError: 'model' not found in "[fail] motion_set_key: frame 2000000000 is outside [0, 60] (the motion's max frame): extending a motion's span is a separate operation, not this one -- nothing was written"
[CASE] ...TheTimeViewFollowsTheEndTest.test_the_time_views_visible_interval_ends_at_100 status=fail reason=AssertionError: 2 != 0 : 窗口那一跑的 Python 退出了 rc=2（帧 100 那一次调用被同一句拒了；输出很长，这里只留判词前半）
[RUN] tier=pattern jobs=1 elapsed=24.0s cases=8 pass=1 fail=7 error=0 skip=0 unknown=0
```

那一跑里唯一绿的是负帧那条正控（`test_a_negative_frame_is_refused_by_name`）：它今天就该绿。

产品级反证（把"帧不许超过末尾"那一句临时加回骨头键那条路，别的都留着）：

```
mise run test --no-build --pattern test_269_a_key_can_extend_the_span -j 3
[RESULT] passed 3, failed 5, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file)
build/test-results/20261028T103605Z-pattern-j3.txt
[CASE] ...TheEndFollowsTheKeyTest.test_a_key_beyond_the_end_grows_the_end status=fail reason=AssertionError: the key at frame 100 was refused (exit_code=1): [FAIL] motion_set_key: frame 100 is outside [0, 60] (the motion's max frame): extending a motion's span is a separate operation, not this one -- nothing was written
[CASE] ...TheFourEntryPointsTest.test_the_bone_key_grows_the_end status=fail reason=AssertionError: the bone key at frame 100 was refused (exit_code=1): [FAIL] motion_set_key: frame 100 is outside [0, 60] (the motion's max frame): extending a motion's span is a separate operation, not this one -- nothing was written
[CASE] ...TheRefusedFramesTest.test_an_absurd_frame_is_refused_and_blames_the_model status=fail reason=AssertionError: 'model' not found in "[fail] motion_set_key: frame 2000000000 is outside [0, 60] (the motion's max frame): extending a motion's span is a separate operation, not this one -- nothing was written"
[CASE] ...TheTimeViewFollowsTheEndTest.test_the_time_views_visible_interval_ends_at_100 status=fail reason=AssertionError: 2 != 0 : 窗口那一跑的 Python 退出了 rc=2
[RUN] tier=pattern jobs=1 elapsed=24.2s cases=8 pass=3 fail=5 error=0 skip=0 unknown=0
```

这一跑里绿的三条是负帧正控与形态 / 控制器值那两条（这一刀只加回骨头键那条路），说明判据咬的是被改坏的那一处，不是整块。

还原之后同一条命令（`build/mmdm.exe` sha256 = `3f782e64c31d504789c338d1eda1ebb6c16e845b1a2964b963b433867d8d0754`）：

```
mise run test --no-build --pattern test_269_a_key_can_extend_the_span -j 3
[RESULT] passed 8, failed 0, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file)
build/test-results/20261028T105418Z-pattern-j3.txt
[RUN] tier=pattern jobs=1 elapsed=25.2s cases=8 pass=8 fail=0 error=0 skip=0 unknown=0
```

既有判据的窄跑（同一个 `build/mmdm.exe`，一次跑三批）：

```
mise run test --no-build --pattern 'test_269_a_key_can_extend_the_span|test_259_the_timeline_derived_quantities_follow_the_current_model|test_33_write_back|test_32_motion_edit|test_18_keyframing_loop|test_16_selection|test_35_inserted_curve_rule|test_37_refuse_ik_solved_keys|test_41_fold_agrees_with_the_session|test_19_fold_integration|test_20_project_file|test_17_undo|test_10_whole_motion_fold|test_15_timeline' -j 3
[RESULT] passed 117, failed 0, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file)
build/test-results/20261028T105522Z-pattern-j3.txt
[RUN] tier=pattern jobs=3 elapsed=38.4s cases=117 pass=117 fail=0 error=0 skip=0 unknown=0

mise run test --no-build --pattern 'test_241_controller_value_lives_in_one_place|test_242_generate_controllers_from_names_and_hierarchy|test_244_collapse_turns_controllers_into_fk|test_245_the_fold_writes_the_models_own_ik_switch|test_246_the_menu_row_builds_controllers|test_264_the_morph_rows_can_be_selected_and_their_keys_deleted|test_200_the_drag_produces_key_space_numbers|test_127_the_answer_says_it_refused|test_129_one_name_two_paths|test_92_|test_98_mcp_can_act|test_83_operator_declarations|test_141_|test_105_evidence_leaves_the_ordinary_answer|test_61_the_structure_view_and_the_properties|test_260_the_constraint_graph_follows_the_current_model|test_261_the_assembly_keeps_one_geometry_slot_per_model' -j 3
[RESULT] passed 189, failed 0, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file)
build/test-results/20261028T105707Z-pattern-j3.txt
[RUN] tier=pattern jobs=3 elapsed=91.4s cases=189 pass=189 fail=0 error=0 skip=0 unknown=0

mise run test --no-build --pattern 'test_194_the_time_view|test_185_the_window_readings_and_the_catch_up_seam|test_263_the_time_view_stops_rebuilding_its_cells_every_beat|test_198_frame_stepping|test_204_the_time_view_shows_the_selected_rows|test_114_the_world_keeps_running' -j 3
[RESULT] passed 71, failed 0, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file)
build/test-results/20261028T105746Z-pattern-j3.txt
[RUN] tier=pattern jobs=3 elapsed=25.3s cases=71 pass=71 fail=0 error=0 skip=0 unknown=0
```

改到测试机器那一半（`tests/window_ledger.py` 多了本模块的两笔）时的自检档：

```
mise run test --no-build --tier self-test --pattern 'test_run_all_cold_start_budget|test_140_the_criteria_take_no_time|test_run_all_tiers' -j 2
[RESULT] passed 31, failed 0, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file)
build/test-results/20261028T103458Z-pattern-j2.txt
[T140] the verdict: 0 violation(s), 339 module(s) scanned, 0 registry problem(s)
```

整档快档没有跑：那是收尾那一步（调度者做）。

### 判不了什么

- IK 开关（`set_ik_switch`）没有算子，所以"用一个 IK 开关把末尾撑长"从产品外面问不到：它唯一的调用者是会话的 `collapse_controllers`，而那条路只在动作区间之内问它（恢复记录落在末尾之外时它自己跳过不写）。本票把它改成与另外三条读同一处常量与同一段文字（源码事实），但这一格本模块判不了；要判它得先有一个写 IK 开关的产品入口。
- 荒唐值上界那个具体数字本身判不了：本模块用一个远到没有真实动作碰得到的帧（2000000000）判"按名拒绝"，不把 1000000 钉死在判据里；数字本身在票面与 `kTheAbsurdFrameBound` 那一处。
- `ik_takeover` 自己那条 `[0, motion.max_frame]` 前置判定不是写回缝（它是一条算子的前置判断，落在缝之前），本票没有动它：在末尾之外抓 IK 手柄仍会被它按名拒绝。它不在本票的四个入口里。
- 一次写入之后求值出来的姿态 / 像素：本模块判末尾与盘上的键，不判姿态（既有模块判那一条）。
- 时长：本模块不取钟、不判快慢。

### 越界与跨票

- `src/session/timeline.cpp` 的 `max_motion_key_frame` 多走一遍 `controller_tracks`：它是"动作末尾"这个派生量的唯一定义，控制器键算不算键只有这一处说了算。票面写的是"timeline_edit.cpp 与 timeline.h 只动派生量那一处"，真正的那一处定义住在 `timeline.cpp`，按票面那句"如果真正的一处缝是第五个文件，写进票里"记在这里。
- `src/eval/motion_edit_operator.cpp` 三条 `frame` 参数说明跟着改：参数表是产品对外的承诺，留着"up to the last frame / making a motion longer is a separate operation"就是在 `--help` 里说假话。只改这三段文字，没有动算子行为。
- `tests/window_ledger.py`：本模块的第二格要读 `time_view` 读数，它只在真窗口里存在，所以 `WINDOW_COLD_START_BUDGETS`（1）与 `WINDOW_HOST_REASONS`（`[window-run]`）各多一笔本模块自己的条目；别的条目一个字节没动。
- `tests/test_259_the_timeline_derived_quantities_follow_the_current_model.py` 的"判不了什么"里那段"本产品里没有可走的路让末尾变长"在本次之后不再成立，改成指向本票（那一格的判据本身没有动）。
- 窗口的通用算子调用点（`mmdm.invoke_operator("motion_set_key")` 在窗口 Python 里）不会自己重算末尾：那条路上没有 `refresh_after_edit`。本票的窗口那一格因此走 `set_controller_value`（会话行自己会重算）；那条通用调用点的收尾不在本票的边界里。
