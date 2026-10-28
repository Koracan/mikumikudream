# 08: 把"导出时事件循环还在转"那条判据稳住，稳不住就删

**What to build:** `tests/test_68_export_progress.py` 里 `ProgressIsRealTest.test_the_event_loop_turned_during_the_fixture_export` 在满载的全量档（`-j 14` / `-j 8`）里偶发红：`ticks=19` 而 `frames=41`（判据要的是"每一帧之间事件循环都转过"）。隔离跑 3/3 绿（本批之前之后都一样），所以它红的是"导出线程在满载时把泵饿住"这一类抖动。

**Status:** resolved

- [x] 先说清根因：那 19 次 tick 与 41 帧之间发生了什么（读产品自报的那份导出账与泵的次数，别猜）
- [x] 把"界面没被冻住"这件真事换成一条不抖的判法（例如"每一帧之后至少转过一次"能不能由产品自己报出来、或按事件与帧的配对判），**不许**用固定睡眠或放宽成一个总量阈值来冒充 —— 试过，换不出来（见 Comments「配对形状」）
- [ ] 稳定判据的证明：隔离跑 **20 次全绿**，带负载再跑 5 次全绿（`--pattern 'test_101*|test_68*' -j 14`）—— 按 §0.2「测试负载相关：这种测试不留」撤销，不再凑这条；改为「删掉 + 剩下的模块跑 20 趟」
- [ ] 判据仍然能为它存在的那个理由变红：一条产品级反证 —— 随这一条一起撤销（判据已删）
- [x] 若做不到，就删掉那一条，并写清删掉的是哪一面覆盖、为什么稳不住
- [x] 别动同模块里其它用例的判法

## Comments

### 删的是哪一条

`tests/test_68_export_progress.py`：`ProgressIsRealTest.test_the_event_loop_turned_during_the_fixture_export`，连同只给它用的 `assert_responsive()`、`DoctoredReading` 与 `TheResponsivenessCriterionCanGoRedTest`。模块里其余 11 条一字未动。
窗口那份预算不受影响（`: [MODULE] module=test_68_export_progress cases=11 blocks=1 window_cold_starts=4 window_cold_start_budget=6`；删的这条不接管 `setUpClass` 的任何一次启动）。

### 根因：红的是两个比值，不是 ticks

它读四格墙钟读数（`op_ms` / `first_event_ms` / `last_event_ms`，外加探针自己的 `ticks`）与产品自报的 `session_pumps`，落的判是两条：

1. `first_event_ms * 2 <= op_ms` —— 第一条进度来得不晚于这次调用的后半段；
2. `(last_event_ms - first_event_ms) * 4 >= op_ms` —— 帧进度铺开在整件事的四分之一以上。

`op_ms` 是整次调用的墙钟。分母里装着泵**看不见**的那一段：导出前编码会话动作、建临时目录、把会话动作写进临时目录、起工作线程 —— 这一段在 UI 线程上同步跑、一次也不泵事件循环，实测 8..435 ms，**不随导出长短走**；而夹具那 41 帧的烘焙只有几十毫秒。于是两个比值都由"这次导出比它自己的前置动作慢多少"决定，机器忙不忙直接改这个比值。

同一份夹具导出、每跑一个独立产物路径（为了多取样，绕过 harness 直接驱动那一条 window probe；读数与判据函数都是模块里那一份）：

- 空载 6 跑：`op_ms` 37..152、`ticks` 2..15、`pumps` 1..3，head 15..43%、span 50..85%，0 红。
- 带负载（7 个 CPU 忙循环）90 跑：`op_ms` 45..745、`ticks` 1..81、`pumps` 1..17，head 3..87%、span 7..85%，**6 跑越线**。

把越线那份读数原样喂给模块里的 `assert_responsive`（与用例同一条路径），红原话（截头）：

- `the first frame progress only came at 435 ms of a 496 ms bake: the progress was not streamed while the frames were baked, it was dumped at the end:` —— `op_ms=496 first_event_ms=435 last_event_ms=472 ticks=55 session_pumps=11`
- `the frame progress spans only 83 ms of a 745 ms bake: the events arrived in one lump instead of spread over the bake (that is what a frozen window looks like):` —— `op_ms=745 first_event_ms=24 last_event_ms=107 ticks=9 session_pumps=2`
- `the frame progress spans only 52 ms of a 387 ms bake: …` —— `ticks=81 session_pumps=17`
- 另两跑同上两种形状（`head=51% op_ms=45`、`head=63% op_ms=88 span=22%`）。

每一跑红里的产品都是齐的：`events=42 frames=41 frame_first=1 frame_last=41 per_frame=1 monotone=1`、widget 1..41、`feedback_widget_writes=42`、`session_callback_errors=0`、产物字节 == CLI 那份。**`ticks` 那一臂（>0）90 跑里一次也没红过。** 票面"ticks=19 而 frames=41"是同一份红的旁证：两格都印在出错那一行的读数里，红的是它上面那两条比值。

所以这不是产品的真 bug，产品在每一次红里都做对了；红的是判据把"导出比前置动作慢一倍以上"当成了"界面没被冻住"。

### 换过一个形状，换不出来：配对

试的是"每一批帧之前事件循环转过一次"（泵的轮数与帧的批次配对，不看钟）。同一份读数上实测泵的轮数 `session_pumps` = 1..7，**单轮**的跑法在带负载 40 跑里见过 6 跑（`pumps=1`，41 帧全落进同一批），空载 6 跑里也见过 2 跑。也就是说配对形状在健康的机器上也有约 15% 的跑会红 —— 比原来更抖，不是换形。

宽成一个总数（`ticks > 0` / `session_pumps > 0`）不算换形：它是把判据放宽到总能过，正是票面禁掉的那一种。

### §8 主问：哪一种**合法的**产品改动会让它红

- **把导出做快**：会话动作的编码改成增量、临时动作不再整份重写、或干脆省掉那次临时落盘 —— `op_ms` 变小而前置动作那一段不变，head 占比就越过 50%，第 1 条红。一个更快的导出被判成"进度是最后倒出来的"。
- **把泵的间隔从 5 ms 调大**（产品有权这么调）或把送达改成一次收齐 —— span 那一条红。
- **什么都不改，只是机器忙**：同一份产品在满载时红（本票量到的 6/90）。

### 少了哪一面覆盖

少了**唯一**一条由产品改不动的外部证据：探针自己那只 1 ms `QTimer` 的滴答 —— 界面线程在导出期间真的回到过 Qt 事件循环。它拦的是"烘焙又回到 UI 线程同步跑"或"泵变成空调用"这一类，那时窗口在烘焙期间是冻的、而进度账、产物字节、取消全都照旧。

少了的是这一面，不是"进度是流出来的"那一面：后者仍由 `CancelStopsTheExportTest.test_the_progress_stopped_at_the_boundary_the_cancel_landed_on` 判着（取消落在第 5 条事件上，烘焙就停在第 5 帧、41 帧里剩下的没送出来），它不看钟也不看负载；"产品说要泵"这一面仍由同一条的 `session_pumps > 0` 判着。丢的只是"泵真的转了"。

再立的条件：产品能自报一件不看钟的配对（每一批帧带着它被送达时事件循环已经转过的次数，且这件事不被两个线程的调度先后吃掉），或者出现一件只有这条看得见、`ticks` 与 `session_pumps` 都看不见的坏法。

### 按设计变红的既有判据，就地改了

`tests/test_140_the_criteria_take_no_time.py`：`TheCriteriaHalfTest.RATIO_SHAPED` 的前提就是被删的这一行（真树里唯一一处"一个时长读数压另一个时长读数"的界）。只删那一条判据、不动 test_140 时它按设计红，原话：

```
FAIL: test_a_ratio_between_two_readings_is_not_reported
AssertionError: 'test.assertLessEqual(first_ms * 2, op_ms,' not found in [...]
: tests/test_68_export_progress.py no longer carries 'test.assertLessEqual(first_ms * 2, op_ms,': this premise has to move with it
FAILED (failures=1)   Ran 16 tests
```

就地做的两处：
1. 删掉那条 arm 与 `RATIO_SHAPED` 表，前提没了就没有可判的东西。同一形状仍由 `DoctoredCopyTest.DOCTORED` 里那段 `two_readings_of_one_run` 样本钉着（`test_a_criterion_that_takes_time_is_red_and_names_every_site` 断言这份样本逐行不被报），所以不少覆盖。
2. 规则本身没动（两侧都是本次运行的时长读数之比就不判），只把印出来的理由从"负载把两边一起抬"改成"两个读数之比不是上界" —— 本票量到的正是两边**不**一起抬（head 3..87%），旧理由已经不真。

改完：`python tests/test_140_the_criteria_take_no_time.py` -> `Ran 15 tests ... OK`，`the verdict: 0 violation(s), 303 module(s) scanned, 0 registry problem(s)`（这一条是自检档的模块，本票按规矩没有跑 `--tier self-test`，用模块自身的入口跑同一份断言）。

### 原始计数

删之前（12 例）：`mise run test --pattern 'test_68*' --no-build -j 5` 1 趟绿；`--pattern 'test_101*|test_68*' --no-build -j 5` 1 趟绿（`elapsed=223.5s`，读数 `op_ms=46 ticks=13 pumps=3`）；带 7 个 CPU 忙循环的模块跑 8 趟 `8/8 green`（harness 那一层没撞上那两条比值；撞上的是探针级 90 跑里的 6 次）。

删之后（11 例）：`mise run test --pattern 'test_68*' --no-build -j 5` 连跑 20 趟，`20/20 green`，每趟都是 `cases=11 passed=11 failed=0 errored=0 skipped=0 unknown=0`：

```
RUN 01..20 rc=0 counts: cases=11 passed=11 failed=0 errored=0 skipped=0 unknown=0 => green
GREEN=20 of 20
```

这一趟射程里没找到"断言某个读数有几格"那种形状（`tests/test_68_export_progress.py` 与 `tests/test_140_the_criteria_take_no_time.py` 都没有按格数判的地方；被删的 `assert_responsive` 也没有）。
