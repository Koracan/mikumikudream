# 10: 读着机器负载的那条臂，删掉

**Status:** claimed

`tests/test_114_the_world_keeps_running.py` 里有一条判据它自己写明了“几格是这台机器的负载，不是产品，折扣 `HIDDEN_START_SHARE` 就是给它的”（第 142 行附近）。
按 `docs/agents/test-disciplines.md` 第 3 条与 `PHILOSOPHY` 的“我们讨厌测试”，**判据不许读负载**：一条靠阈值吸收机器忙闲的判据，在更忙的机器上会无辜变红，在更快的机器上又什么都不判。

## 要删的那一条

`hidden_start_problems(...)`（以及它的两条臂：`test_the_world_starts_again_only_after_the_window_is_back`、`test_a_world_that_ran_from_the_first_poll_turns_that_criterion_red`）：
它把“世界什么时候开始走”折算成“轮询格数不得少于名义跨度的 0.4”——**那个格数就是负载**（它自己量到名义 300 格在重活时只走到 240）。

## 要留的那一条

`hidden_beats_problems(...)`（`test_the_world_holds_still_while_the_window_is_out_of_sight`）：它判的是“看不见的时候常驻推进**一次都没动**”——那是一个精确的 0，与机器忙闲无关；它带着自己那条从外面改读数的红臂。

## 要做的

1. 删 `hidden_start_problems` 与它的两条臂、`HIDDEN_START_SHARE`、`nominal` 那些专为它存在的计算与读数（若另有读者就留着并说明）。
2. Report 里写清：原来判什么（“世界在窗口回来之后才开始走”）、为什么删（它靠轮询格数吸收负载）、什么条件下该重立（产品自己能报出“世界从第几拍开始走”这样一个不随负载变化的格子时）、删掉之后没人拦什么。
3. 不许把阈值改小/改大了事（那是把一条负载判据调得看不出来）。`test_110`、`366`、`367`、`379` 不许动。

## 验收

`test_114*` 绿（整个模块）；整档 `mise run test --tier fast --no-build -j 4` 绿（`unknown` 也不许有）；`mise run lint` 绿。

## Report

状态：完成（整档的 5 个 `unknown` 是票面预先说明的 `test_122`，见第四节）。分支 `hook-loadarm`，基于 `0ab5ca91`
（开工时 main 的最新提交），**没有 merge**。只动了 `tests/test_114_the_world_keeps_running.py` 与本票这一页；
产品一行没改。一次提交。

### 一、删掉的（逐样点名）

| 删掉的 | 它是什么 |
| --- | --- |
| `hidden_start_problems(...)` | 判「世界在窗口回来之后才开始走」的那条判词：`polls_at_start >= int(nominal * HIDDEN_START_SHARE)` 才算绿 |
| `HIDDEN_START_SHARE = 0.4`（连同它上面那三行注释） | 那个折扣：把这一跑的名义隐藏跨度折成格数再乘 0.4 |
| `hidden_span_polls(poll_ms)` | `ceil(HIDDEN_MS / poll_ms)`，那条判词的尺子。另外两个读者（`until_the_world_starts` 的预算、`setUpClass` 那行 print）也只服务它，一并删。`HIDDEN_MS` 留着：它还是喂给端口的那一格（`$MMDM_WINDOW_HIDDEN_MS`） |
| `test_the_world_starts_again_only_after_the_window_is_back` | 那条判据的正控 |
| `test_a_world_that_ran_from_the_first_poll_turns_that_criterion_red` | 它的红臂（「第 3 格就走」「窗口从没回来」「开门已经超过整段跨度」三种从外面改读数） |
| `TheWindowThatKeepsRunningTest.until_the_world_starts(...)`、`cls.polls_at_open`、`cls.polls_after_the_bracket`、`cls.beats_after_the_bracket`、`cls.started_polls`、`cls.started_beats` | 轮询等「常驻那一格自己动」的那一段与它的起点、结果；读者只有上面那条判据与那行 print |
| `setUpClass` 那行 print 里「名义跨度折成几格 / 世界在第几格开始走 / 最少几格算整段停着」三段 | 同上。`hidden_span` 留着：留下的那条判据的红臂要印它 |

留着没动：`hidden_beats_problems` 与它的两条臂；`SPAN_S` / `polls_for` / `wait_for_polls` / `poll_ms` /
`beats_in_polls` / `NOMINAL_BEATS_PER_S`（隐藏跨度与其余几次等待仍读它们，`no_catch_up_problems` 读 `beats_in_polls`）；
`math`（`polls_for` 还要 `ceil`）。`test_110` / `test_366` / `test_367` / `test_379` 一个字没动。

### 二、原来判什么 / 为什么删 / 什么条件下重立 / 删掉之后没人拦什么

原来判什么：「窗口被藏起来的那一段里世界不走，窗口回来之后它才开始走」。它的读数不是产品自报的一格，而是
这一跑里轮询了多少格才看见常驻那一格第一次动：世界开始走的那一刻（`started_polls`）不得早于
`int(ceil(15000 / poll_ms) * 0.4)`。这台机器 `poll_interval_ms = 50`，即名义 300 格、门槛 120 格。

为什么删：那个「格数」读的是机器忙闲，不是产品。轮询格是端口自己的心跳：开门那几下重活里少走几格、系统负载一高
一轮就长出几格，都直接搬进判据。写它的那个人自己就量到「名义 300 格，重活时只走到 240 格」，于是拿 0.4 这个
折扣去吸收它。这正是 `docs/agents/test-disciplines.md` 第 3 条（不把一个时长交给阈值）与第 0 条第 2 条（负载相关的
判据不留）明令不留的形状：更忙的机器上它无辜变红，更快的机器上它什么也不判 —— 门槛是 120 格，而世界本来就要等
窗口回来才动，落在 120 格与整整 300 格之间都算绿，那一段里它判的不是「世界什么时候开始走」，是「这一跑轮询了多快」。
把那个 0.4 改小或改大只是把一条负载判据调到看不出来，本票不做，直接删。

什么条件下重立：当产品自己报得出「世界从第几拍开始走」这样一格不随负载变化的读数时 —— 比如常驻推进自报它第一次
推进时的拍号，判据拿两个自报的格子相减即可，不必数端口的轮询。今天产品没有这一格：`real_time_world_advance` 只报
`calls` 与 `ms`，时间视图只报 `beat_count`，两者配不出「世界从哪一拍开始走」（这一跑里时间视图的钟一步没走，
见第四节）。

删掉之后没人拦什么：没有人再拦「窗口回来之后世界迟迟不走」与「世界在窗口还没回来之前就走了半步」里开始时刻的
那一半 —— 特别是「窗口明明在屏幕上，常驻推进从一开门就跟着走」。「窗口一直没回来」这件事也一起没人拦了（原来由
`polls_at_start < 0` 那一条说）。藏起来那一段的停还有人看着（留下的那条），回来之后的起步今天没人看着。

### 三、留下的那条现在判什么

`hidden_beats_problems(label, held)`：`held = 常驻推进的 calls（隐藏那一段的末尾 − 开头）`，`held != 0` 即红，
点名 `ran N time(s)`。它判的是一个精确的 0：窗口被藏起来的那十几秒里 `real_time_world_advance` 的计数不许动。
这与机器忙闲无关 —— 忙的机器只是让那一段里轮询得少一些，而「那几格轮询里涨了没有」仍然是 0 或非 0，没有阈值。
红臂是 `test_a_world_that_ran_out_of_sight_turns_that_criterion_red`：先判正控（`hidden_beats_held()` 为 0），再把同一格
改读成 7 → 必红并点名 `ran 7 time(s)`；改的是判据这一侧的读数，产品里没有一个只为此存在的开关。
这一跑的原样读数：`[T114] hidden: 18 of the window's own poll ticks ...; resident beats 0 while out of sight (0 at the
opening)` 与 `[T114] while out of sight the resident advancement moved 0 time(s) over 18 of the window's own poll ticks`。

### 四、跑过的命令与原样读数

`mise run build`（本工作树第一次构建，ccache 486 请求：485 命中）：`[OK] D:\Koracan\source\cpp\mikumikudream\.dsh\wt\hook-loadarm\build\mmdm.exe`。

`test_114*` 整模块（`cd tests && python -m unittest test_114_the_world_keeps_running -v`）：

    Ran 6 tests in 20.478s

    OK

整档：

    $ mise run test --tier fast --no-build -j 4
    counts: cases=2460 passed=2455 failed=0 errored=0 skipped=0 unknown=5 => not green

`mise run lint`（`python scripts/lint/source_hygiene.py --all`）：退出码 0，无输出。

那 5 个 `unknown` 全是 `test_122_the_beat_clock_keeps_its_schedule` 同一个块被停滞检测收走
（`no new block has started for 360.3s`），与票面预先说明的那条道（`src/gui` 的实时预览接缝）同源：本工作树的产品在
实时预览下的常驻推进一直是 0（本票跑出来的 `[T114] export: ...; back to the real-time preview: ... resident calls 0`
与 `the clock itself walked 0` 就是它），`test_122` 的前提 `phases.real_time_world_advance.calls > 0` 不成立，重试循环
不退出。`failed=0 errored=0`：本票射程内没有一条红，`test_114*` 6 条全绿；整档里那 2 行以 `[FAIL]` 开头的字是
`test_40_ik_derive_fold` 那个模块自己打印的 `collapse.fold_boundary` 诊断（后面紧跟 `ok`，该模块 `Ran 3 tests ...
OK`），不是判据的红。

### 五、判不了什么

1. 「世界在窗口回来之后才开始走」今天没有任何判据。产品不自报那一格，而唯一能从外面读到的替代（轮询格数）就是
   负载。今天还剩的保证只有结构那一条：藏起来那一段里窗口的执行被挡住 —— 由 `hidden_beats_problems` 判那是一个 0。
2. 「窗口一直没回来」也没有判据了：原来由 `hidden_start_problems` 的 `polls_at_start < 0` 那一条说。
3. 「藏起来的时长够不够长」不再有任何判据读者：`HIDDEN_MS` 仍是喂给端口的那一格（15000 ms），但没有任何判据拿它和
   读数相比。留下那条判据的绿只说明「那一段里没涨」，不说明那一段真的长达 15 s。这一点原来也只是按「不短于一大截」
   近似判的，如今连那个近似也不在断言里（只出现在 print 里）。
4. 留下的这条判 0 判不了「读数倒退」：`held` 为负时它同样会红（`ran -3 time(s)`），那说的是另一件事，不是它声明
   要拦的东西。
5. 本票没有把其余的 `wait_for_polls`（`hidden` / `grow` / `export` / …）连同 `poll_ms` 一起拿掉：它们等的是「已经过了
   一个跨度」这个事实，判的仍然是读数，不是负载。与删掉的那条的区别是：那条把「过了多少格」当成了「世界该在这一格
   起步」的证据，而这些等待只用它决定「什么时候读第二次」。
