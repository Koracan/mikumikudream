# 11: benchmarks 与便携包验收跟上两次调用

**What to build:** benchmark 模块与便携包验收脚本里，开场走新的两次调用；它们跑的还是发布出去的算子面，读数口径不变。

**Blocked by:** 00, 01

**Status:** resolved

- [x] benchmark 模块里的装载走新的两次调用，读数口径不变
- [x] 两条便携包验收与打包验收脚本照旧绿
- [x] 它们仍然只经由发布出去的算子面，不绕过它
- [x] 任何因此变慢的读数只记不判

## 今天的样子

benchmark 侧 18 个模块带引号点名那个装载入口；便携包那两条验收与打包验收脚本跑的是发布出去的算子面，所以算子面一换它们跟着换。它们记下的绝对读数只记不判，所以口径不变即可。

## 判不了什么

不改 benchmark 判的指标，不重置他们记下的基线。


## Comments

落地：main `7a1ea948`（分支提交 `3df3d117`），另加一条合并后的收账提交 `68bbc87d`。

### 改了什么

- `tools/door.py`（新）：`door(model, motion=None)` 给出那三步的顺序，`door_codes` / `door_script`（带 `['data']`，
  benchmark 记下的命令行是这一种）与 `door_lines`（只写调用，判据脚本是这一种）都从这一处长出来。
- 8 支今天还点名那个入口的 benchmark 走门：`read_only_session_actions`、`beat_clock_three_hundred_frames`、
  `drag_vs_play`、`one_beat_occupancy`、`beat_clock_hold_band`、`in_process_command_cost`、`session_action_cost`、
  `cost_vs_project_size`。指标定义、声明里的 command、记录的格子都没动。
- `tools/check_portable_host.py` 的脚本臂与直接 `run_operator` 的装载、`tools/per_command_baseline.py` 的两处 setup
  循环同样走门。`grep -rn --exclude=*.pyc open_model benchmarks tools` 无匹配。

### 合并后我做的一件事（同一处事实不许两份）

票 01 的 `tests/door_support.py` 与票 11 的 `tools/door.py` 各自写了一遍那三步顺序。合并之后我把它收成一份：
顺序只在 `tools/door.py`，`tests/door_support.py` 只把它换个名字递出去。收完再跑快档：
`counts: cases=2119 passed=2119 failed=0 errored=0 skipped=0 unknown=0 => green`。

### 原始读数

benchmark（逐条点名 item，`--mmdm build/mmdm.exe`）：

    read_only_appearance            duration_ms=27        bracket_ms=893.33
    read_only_evidence              duration_ms=21        bracket_ms=1082.958
    beat_clock_three_hundred_frames duration_ms=10004.662 (walks 10004.662/9988.505/10030.895, crossed 3 of 3,
                                    beats_per_s=29.986, nominal 10000, deviation_ppm=466.2, bracket 31853.687)
    command_phase_magnitude         duration_ms=673       phase_sum_ms=1241.7733 ratio=1.845（控制臂 pass，反证臂红）
    read_only_command_slope         1x 15038 键/28 ms，2x 30076/30，4x 60152/33；斜率 0.132996 / 0.099747 us/key
    drag_vs_play                    ms_per_beat_total=0.497259（31 拍）/ ms_per_frame_total=0.452367（30 帧）
    ordinary_command_in_process_cost select_bone 409.788 vs 30.0；same_frame_set_frame 405.464 vs 26.0；floor 11.0
    the_world_lag_equals_the_occupied_time 两档控制臂 green，反证臂按要求红
    one_beat_occupancy              duration_ms=3.360851（light 2.904707 / dense 3.360851，diff.keys=1466514）

便携包两条（`--tier full --pattern 'test_06_portable_package|test_15_packaged_acceptance_extended'`）：
`passed 23, failed 0, errored 0, skipped 0`，`dirty=no`，`stale=no`。`test_06` 那条走门之后的窗口宿主
（`test_the_unpacked_command_line_program_really_is_a_host`）也绿。

自检档窄跑（`test_179|test_267|test_run_all_bench_machine_face`）：26 passed。`mise run lint` 无判词。

### 一处跟着换的读数格

门之后会话级的 `state.model_path` 那一格不再是"这一跑带进来的文件"（只有 `open_model` 会填它），便携宿主因此读
`state.model_reference`（池填的那一格）。判的还是同一件事：这一跑带进来的是哪个文件。码之后的 `undo_depth`
是 1、编辑后 2..5：只记不判。

### 判不了什么

不改 benchmark 判的指标、不重置它们记下的基线；变慢的读数只记不判。票面说 18 个模块点名那个入口，这个基线上
只有 8 个（其余更早的票已经搬掉）。
