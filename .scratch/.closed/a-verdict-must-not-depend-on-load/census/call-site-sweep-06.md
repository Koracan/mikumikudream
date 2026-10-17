# 票 06 调用点跟随 —— 清点的落档（census 附卷）

来源：票 06 的 sweep（分支 `load/06`，提交 `c99d8102` ＋ 后续那一笔）。口径一句话：
**一条判据的判决不许取决于这台机器有多忙。**

这份附卷把三样东西留在仓库里（第 1~7 节是 `c99d8102` 那一刻的原表，第 8 节按后续那一笔改写）：

1. **Class 1** —— 「把时长交给超时参数」的 451 处 / 136 文件（全部改写，逐文件行号见附卷末）；
2. **Class 2/3/4** —— 给时长型读数的上界 / 给产品时间的 sleep / 判据自己掐的地板，各自改成了什么；
3. **Class 5 的具名豁免名单**、假阳性、以及**还没做的余项**（今天只剩 `test_70` 一处）。

分类口径同 `load-verdict-inventory.md` 的 A/B/C/D/E：1 = 把时长交给超时参数；2 = 给时长型读数设上界；
3 = sleep「给产品时间」；4 = 判据自己掐表的地板；5 = 定义型（留，具名豁免）；6 = 假阳性。

---
# 06 调用点跟随 —— 分类表（一行一类一个决定）

pre-change 行号 = 改动前文件里的行号（git show HEAD:tests/<file>）。
Class 口径照 spec：1 = 把一个时长交给超时参数 / 2 = 给时长型读数设上界 / 3 = sleep 给产品时间 /
4 = 判据自己掐表的地板 / 5 = 定义型上界（留，具名豁免）；6 = 假阳性。

## 1. Class 1：把时长交给任何超时参数（已改写 451 处，136 个文件）

每一处的新语义是同一句：**等那个事件本身、不设界**（进程真的退出 / 答案的最后那个 NUL / 对端把写的那一半
关掉 / 那条线程真的结束 / 那条连接真的读干）；唯一的界是 runner 那道停滞检测（票 01：没有任何新块启动满
360 s 就整块记未判定）。逐文件的 pre-change 行号见 table_part1.md（136 行，一行一个文件）。

调用点形状（票面上的原始扫描 + 我的 AST 清点）：subprocess.run 225 / def run_mmdm(*argv, timeout=…) 39 /
socket.create_connection 13 / run_mmdm 12 / run_probe 12 / run_gui 10 / stop_the_host 6 / proc.wait 4 /
run_mcp 4 / mcp_call 4 / 以及 join / communicate / gate.wait / kwargs.pop(timeout, …) 转发那一族（43 处，
那些 helper 的 timeout 形参与它们的调用点一起删了）。

## 2. Class 2：给时长型读数设上界（删上界，留判决/计数）

| file:line（pre-change） | 上界是什么 | 现在等什么 / 留什么 |
| --- | --- | --- |
| test_92_kill…:443,655,758 | STATUS_WITHIN_SECONDS / kill_seconds < 5 s | 删；留产品自报的 waited_ms==0 / waited_polls==0（bypass）加上"答出来的时候窗口线程还在死循环里" |
| test_92_kill…:161-179,406-414 | --session stop < 5 s | 删；留 rc=2 加那句具名拒绝（"跑了但判定为否"那一档是 rc=1，反证改成喂 rc=1） |
| test_99…:474,691,707,735,777 | CONTROL_WITHIN 5 s x3；after.queue.waited_ms < 1000 | 删；留 bypass 那两格与 running==null / depth==0 / started==answers |
| test_92_limits…:302-304 | 一条没人送请求的连接 <30 s 被具名拒（census A10） | 删；等的是那句具名拒绝到达（阻塞读）；留"它点名 client_timeout_ms" |
| test_92_limits…:92,119 | BURST_READ_SECONDS=6 那条读答案上界 | 删（票 09 那一臂的删上界在这里一起落地）；等那条答案的 NUL |
| test_138…:143-148,332-334,626-628 | 5 s x2（status / kill） | 删；留 bypass_problems（产品自报两格）加"答出来时它还卡着"；反证臂改成喂 waited_polls=7 |
| test_92_window…:577-579 | modal 那一档 ran_elapsed >= MODAL_MS | 删；留 queueing_problems 的 waited_ms>=500 / waited_polls>=5 地板 |
| test_101…:140,280-283 | 第一条请求 waited_ms <= 20000 | 删；换成计数形状的次序事实：两条 queue.started 之差恰好 1 |
| test_136…:753-756 | --session stop < 60 s（census A9） | 删；等那条手势自己的退出，留 stale_problems 的具名判定 |

## 3. Class 3：sleep 给产品时间（改成等产品自报的事件）

| file:line（pre-change） | 原来睡多久 | 现在等的事件 |
| --- | --- | --- |
| test_92_window…:486 | 0.6 s | 窗口自报的 window.event_polls 真的动了 |
| test_99…:535,540,553-560 | 1 s / 1 s / 0.25 s 探测 | 产品自报的 running_ms 地板；queue.depth >= 1；被拒的 kill 探测直到 depth>=1 |
| test_99…:512-523 | 一段 2.5 s 有界长活 | 脚本按住不放（等判据写下 release），判据等产品自报的 running_ms 地板才放行 |
| test_92_kill…:549-555,1119 | 一段 1.5 s 自旋 / 0.5 s stderr 收尾 | 同上（release 文件 + running_ms 地板）；0.5 s 那处改成"又走了两次来回之后读" |
| test_92_limits…:371,373,379-388 | gap / limit+1 s / 0.02 s | 那句具名拒绝到达（阻塞读）加端口自己的 tick 计数走满那条钟该走的拍数 |
| test_92_control_port…:534 | 0.2 s | 读数取在又一条请求/答案来回之后 |
| test_97…:303-304 / test_98…:303-304 | StubPort delay=4 s | 假端口按住不答直到判据 release()；判据等 received 事件、并判"这一刻包装程序还在等" |
| test_110…:334 | 0.25 s | 窗口自报的 handovers 计数真的动了 |
| test_117…:473-475 | 0.9 s | 产品自报的常驻相位真的走了 IDLE_BEATS=27 拍 |
| test_138…:590 | 1 s | 产品自报的 running_ms 地板 |
| test_101…:112-119 | 等标记文件（120 s 界） | 产品自报的 control.running 点名那条长活（标记文件仍然判，只是不再掐表等） |
| test_131…:158-169 | 180 s 等 [PORT] | 产品自己那一行 [PORT] |
| test_133…:256-263（6 个调用点） | 10/15/20 s 等进程走 | 那个号真的不在进程表里 |
| test_133…:663,843 | 30 s 等端口答应 | 那个端口真的开始答应 |
| test_99…:78-85、test_138…:586-589 | 90 s 等标记文件 | 那段脚本自己写下的标记文件出现 |

## 4. Class 4：判据自己掐表的地板（改成产品自报）

| file:line（pre-change） | 原来的地板 | 现在读的产品自报 |
| --- | --- | --- |
| test_92_kill…:549-555,898 | long_seconds >= 1.5 | control.running.running_ms（LONG_RUNNING_FLOOR_MS=1500，先等出来再放行） |
| test_138…:341 | killed.running_ms >= 1000 | 同一个数（RUNNING_FLOOR_MS，kill 之前等到） |
| test_99…:788 | victim min_running_ms | RUNNING_FLOOR_MS |
| test_98…:1119-1126 | waited >= slept-0.5 | control.running.running_ms >= 2000（并且那一刻答案还没回来） |
| test_97…:905-907 | waited >= delay-0.5 | 按住缝构造 + "那一刻包装程序还在等" |
| test_92_limits…:533-535,627-630 | elapsed 地板 | 按住缝的长度（判据等到 running_ms 地板才放行） |
| test_92_window…:577 | ran_elapsed 地板 | 产品自报的 queue 两格地板 |
| test_101…:232-235 | SHORTEST_LONG_TASK_SECONDS=200 | 排队那条的 waited_ms > 120000（产品自报） |
| test_06_bake…:545-556、test_45…:211-220 | 只进诊断 print 的耗时 | 整段删掉（不判任何东西） |
| test_92_limits…:630、test_99…:521,546,566 | inflight / wedged / kill seconds | 整段删掉（判词改读产品自报的计数） |

## 5. Class 5：具名豁免（留；理由写在现场注释里，票 11 收录）

| site | 那个定义型的上界/读数 | 为什么不是负载断言 |
| --- | --- | --- |
| tests/test_122…:149-157 asked() 的 time.perf_counter | 判据自己的采样时刻 | 产品今天不报绝对时间线；这一刻再减去产品自报的 duration_ms。它只当采样刻度，判决读的是产品自报的 beat_count / schedule_lag_ms；机器忙 ⇒ 采样间隔更长 ⇒ 算出的拍/秒更小（偏宽，不偏红）。接产品自报的时间线是产品侧另开一票的事。 |
| tests/test_122…:69-71,99-132,209-221 | ONE_GRID_MS=33 / MAX_RATE_PER_S=40 / BASELINE_S / 各段格边 / holding script 的 hold_ms | 节拍钟的定义（一拍 1/30 s、最多 40 拍/秒、落后至多一格）与实验的自变量（占住 1.5/3/6 s）。负载相关的那条带宽上限已随票 10 搬去 benchmarks/beat_clock_hold_band.py。 |
| tests/test_97…:909-932（test_98 同形） | connect() 不许带 timeout、settimeout 必须是字面 None | 判的是产品的**承诺**（真正的出口是 kill，不是超时），不是判据交给任何 API 的时长；两个读数都写在读源码那一条判据里。 |
| tests/test_133…:98 START_WAIT_MS = 5000 | 产品自己那条有界等待的常数 | 判据只判"那句拒绝里有没有这个数"，不当墙钟用。 |
| tests/test_78_physics_fences… 的 step_seconds | 仿真时间 | 不是墙钟（census 的"不是墙钟、长得像墙钟"那一节）。 |

## 6. 假阳性（不改）

- 散文：注释/docstring 里出现 time / sleep / timeout / deadline 的行（test_92_kill:18,431,434,485、
  test_122:14、各模块文件头那种"以前这里睡 N 秒"的记录）。
- 载荷脚本（发给产品、由产品跑的代码）：test_101:88-90 那段自旋（题面就是一条要等两分钟以上的请求）、
  test_98:1155 的 __import__('time').sleep(3.0)（题面就是一段真的会睡的脚本）、test_08_manifest:532 的
  time.time_ns()（夹具自己写下的时间戳，判据读的是那个文件）。
- 产品自己的限额被当文本判：test_92_limits:260,300,302,424 里的 client_timeout_ms / send_timeout_ms
  （判"那句拒绝有没有点名那条限额"，不是判据的超时）。
- 机器那半（tests/run_all*.py、test_run_all_*.py、test_readings_report.py）：不在射程。我唯一的改动是
  tests/run_all_collect.py 里那两句冷启理由串（见第 7 节）。
- 下界（安全方向）：census 那 8 条 assertGreater* 地板里，量到产品自报计数的留（test_101 的
  WAITING_FLOOR_MS、test_122 的 polls 地板、test_122 的 beats 地板）。

## 7. 冷启理由串（票面加厚的那一条）

- tests/run_all_collect.py:724（test_92_kill_and_the_control_class）：把 "the kill that stops a cancellable
  long export before it installs anything" 改成今天那一条臂的样子（TheKillCancelsTheCancellableLongWorkTest：
  那次导出停在 $MMDM_EXPORT_HOLD 那条缝上、由判据放行 —— 不再赌那次短烘焙）。
- tests/run_all_collect.py:727（test_92_window_follows_the_port）：把 "(a sleeping script, and an export that
  pumps the nested event loop)" 改成 TheBusyWindowDoesNotFreezeThePortTest 今天的样子（把一次导出按在
  $MMDM_EXPORT_HOLD 上，"那条线程此刻真的忙"是按构造开出来的）。
- 票面点名的第三条（test_136 那一段）**在那张表里不存在**：grep -n 136 tests/run_all_collect.py 无命中
  （test_136 是零窗口冷启的模块，本来就不进预算表），所以没有第三处可改。

## 8. 这一票没做完的（不偷偷变薄）

- tests/test_114_the_world_keeps_running.py：24 处 time.* 与 8 处 time.sleep 仍在。这个模块每一段的**跨度**
  都是判据自己的墙钟（hidden/grow/export/resume 四个括号，加上 no_catch_up_problems 把秒数换算成"本该走
  几拍"）。按票 06 转换 = 把每一段跨度改成产品自报的计数（窗口 event_polls / 端口 queue.polls 的差值），
  并把 no_catch_up_problems 的尺子换成"钟自己走的拍数 vs 常驻相位记的拍数"。这是模块级改形，我没做完，
  **也没有半改**（它的 timeout 那一类已经跟全仓一起清掉了）。
- tests/test_70_atomic_bake_products.py（全量档）：read_back() 那条 Windows 改名之后读不回来的重试
  （census E2）、探针的 POLL_INTERVAL 睡、watcher.samples > 200 那条地板仍在。票 08/spec 给的方向是
  "读产品自报的路径与摘要"，那要产品侧先报出来。
- tests/test_122… 的 asked() 那一处 perf_counter：按第 5 节具名豁免处理（产品侧没有绝对时间线可读），
  等 lead / 票 11 拍。

---


---

（勘误：本节是**后续那一笔之后**的样子；原表第 8 节写的是写完 `c99d8102` 那一刻的状态，两处不一致时以本节为准。）
## 8. 这一票没做完的（后续那一笔之后的今天）

- **tests/test_114_the_world_keeps_running.py：已转换完**（后续那一笔）。四段跨度的证人换成**产品自报的计数**：
  窗口自己那一格 `window.event_polls`（走一格多久由产品自己声明：`--api-json` 的 `control_port.poll_interval_ms`），
  判据不掐表、也不睡。每一段跨度是什么、为什么它是**独立证人**：
  * **hidden 0.8 s → 16 格**：隐藏那一段里那一格照旧在走（实测），而节拍一拍都不响 —— 一个「不可见却在跑」
    的实现改不了它。判的是这一段里 handovers / 视口身份 / 常驻相位三样都不动。
  * **grow 0.9 s → 18 格**：这一段是「静置一个括号」（会话账一格不长）。判的是常驻那一拍在自己的名下真的走了
    （相位 calls / ms 在动、与装配那一格一格不差、不与 evaluation_replay 混账），而游标与视口不动。
  * **export 1.5 s → 30 格**：判的是导出预览下世界真的停着（同样是那三样不动）；这一段折算出的拍数
    （格数 × 产品声明的一格多久 × 「一拍 1/30 s」这条定义）用来判**不追补**。
  * **resume 0.7 s → 14 格**：判的是切回实时之后接着走 —— 而「该走几拍」这把尺子换成**钟自己走的拍数**
    （`beat_count` 之差，产品自报；这一段里它单调）：常驻相位记的拍数必须落在它那个量级上，而且必须明显
    小于「钟走的 + 停着那一段本该走的」—— 把落后的现实时间补回来的实现落在后者上。
  * 两个「等」换成产品自报的事件：等窗口重新可见 = 等**常驻那一拍自己的名字**（`real_time_world_advance.calls`）
    又动了（`handovers` 不算：按需读一次读数也会把它顶一下）；那件事要是没发生，等的**上界是格数**
    （`ceil(HIDDEN_MS / 一格) + 2 段跨度 + 20`），所以整块不会挂在那儿，而「静置时世界在走」那一条会红。
  * 两条新前提判据（**器械的前提**，破了要点名前提、不赖产品）：①那一段跨度必须落在那条注入的窗口里
    （定义 vs 定义，留一倍余量）；②那条注入了的窗口真的把窗口显示回来过。
  * 反证：注入 `SPAN_S["hidden"] = 20.0` / `HIDDEN_MS = 30000` ⇒ 上面那两条前提判据红并点名前提。
  * 今天那一处**没有**判据自己的钟了：全模块 `time.*` / `sleep` / `perf_counter` 一个不剩。
- **tests/test_70_atomic_bake_products.py（全量档）—— 今天唯一还没转换的**：
  * `read_back()`（:156-166）：带 `time.time()` 打点与 `time.sleep(READ_BACK_PAUSE)` 的**读回重试**，用来判
    「产品那条最终路径从来没有出现过半份文件」。它靠重试把竞态磨掉 —— 诚实的做法要产品自己报出**它正在写哪条
    路径、提交那一刻是哪个事件、写出来的摘要是什么**（提交事件 = 一次 rename 的产品自报），一次读完就能下结论。
    这是产品侧的一票，不是判据侧的改写。
  * 采样器（:296-314）与 `watcher.samples > 200`（:563）：那 200 是**判据数自己睡了几个 10 ms** 得出的
    「我看了多少眼」，机器忙时会变少 —— 也就是说它今天**会**因为负载而红。诚实的证人是产品自报的**进度事件**
    （`[PROGRESS] … events=<count>` / 窗口那一块的 `export_feedback`）：判据按「那些事件我一眼不落地看着」
    说话，而不是数自己的睡。
  * 结论：留成**具名余项**（验收第一条「全仓判据模块里不再有待时长的调用，也不再有 sleep」就差这一处），
    **没有用看起来像修好的代理顶替**。
- tests/test_122_the_beat_clock_keeps_its_schedule.py 的 `asked()`：按第 5 节的具名豁免带着（lead 已收录，
  票 11 带名字；产品报出绝对时间线之后它退休 —— 那是产品侧另一票）。
- 13 个全量档专属模块（test_03_qt_whitelist / test_04_crt_app_local / test_06_portable_package / test_101 /
  test_15_packaged_acceptance_extended / test_61 / test_62 / test_63 / test_65 / test_66 / test_68 / test_70 /
  test_86_deterministic_relink）：Class 1 全部做完。按 2026-10-17 的扫描，除 `test_70` 之外它们身上已经没有
  `time.` / `sleep` 了（`test_101…:88-90` 那两处是**载荷脚本**，见第 6 节）。它们没在这个会话里跑
  （全量档由集成那一棒分配）。

---

## 附：Class 1 的 451 处逐文件行号（pre-change 行号）

| file | class | sites (line numbers in the pre-change file) | what it waits for now / exemption |
| --- | --- | --- | --- |
| tests/api_json_support.py | 1 (a duration handed to a timeout parameter) | 58, 61 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/portable_support.py | 1 (a duration handed to a timeout parameter) | 117, 124, 156, 163, 219, 223 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_01_cli.py | 1 (a duration handed to a timeout parameter) | 14, 21 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_01_python_home.py | 1 (a duration handed to a timeout parameter) | 31, 33 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_02_python_embed.py | 1 (a duration handed to a timeout parameter) | 25, 27 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_02_python_pin.py | 1 (a duration handed to a timeout parameter) | 60, 99 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_02_vendor_verify.py | 1 (a duration handed to a timeout parameter) | 31, 151, 172 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_03_h2_window.py | 1 (a duration handed to a timeout parameter) | 22, 24, 27, 29 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_03_inspect.py | 1 (a duration handed to a timeout parameter) | 31, 33 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_03_motion.py | 1 (a duration handed to a timeout parameter) | 26, 28 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_03_qt_whitelist.py | 1 (a duration handed to a timeout parameter) | 107 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_03_start_frame_semantics.py | 1 (a duration handed to a timeout parameter) | 54, 56 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_04_crt_app_local.py | 1 (a duration handed to a timeout parameter) | 38 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_04_eval.py | 1 (a duration handed to a timeout parameter) | 87, 89, 1203, 1214 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_04c_camera.py | 1 (a duration handed to a timeout parameter) | 58, 60 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_05_instance_transform.py | 1 (a duration handed to a timeout parameter) | 30 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_05_portable_data.py | 1 (a duration handed to a timeout parameter) | 36, 111 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_06_portable_package.py | 1 (a duration handed to a timeout parameter) | 95, 101, 527 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_07_abc.py | 1 (a duration handed to a timeout parameter) | 37, 39 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_07_export_abc.py | 1 (a duration handed to a timeout parameter) | 44, 46, 72, 289 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_08_e2e.py | 1 (a duration handed to a timeout parameter) | 21, 23, 203 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_08_h1.py | 1 (a duration handed to a timeout parameter) | 24, 26, 45, 401 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_08_h2.py | 1 (a duration handed to a timeout parameter) | 22, 24, 27, 29, 35 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_08_manifest.py | 1 (a duration handed to a timeout parameter) | 23, 25, 28, 30 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_08b_fk_to_ik_snapshot.py | 1 (a duration handed to a timeout parameter) | 59, 61 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_09_oracle.py | 1 (a duration handed to a timeout parameter) | 57, 62 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_09_oracle_vertices.py | 1 (a duration handed to a timeout parameter) | 254 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_101_the_queued_request_gets_its_answer.py | 1 (a duration handed to a timeout parameter) | 100, 109, 178 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_102_command_phases.py | 1 (a duration handed to a timeout parameter) | 136 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_103_world_start_points.py | 1 (a duration handed to a timeout parameter) | 84, 97, 129, 177 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_107_nothing_replays_unless_someone_names_it.py | 1 (a duration handed to a timeout parameter) | 464, 497 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_108_the_packaged_texts_say_what_an_ordinary_answer_carries.py | 1 (a duration handed to a timeout parameter) | 217, 298, 307 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_10_whole_motion_fold.py | 1 (a duration handed to a timeout parameter) | 56, 58, 634 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_111_one_world_machinery_two_policies.py | 1 (a duration handed to a timeout parameter) | 91, 97, 119, 434, 530 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_112_the_mode_is_a_session_cell.py | 1 (a duration handed to a timeout parameter) | 264, 273, 278 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_113_the_viewport_entries_take_the_preview.py | 1 (a duration handed to a timeout parameter) | 100, 110 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_114_the_world_keeps_running.py | 1 (a duration handed to a timeout parameter) | 440, 452 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_115_menu_face.py | 1 (a duration handed to a timeout parameter) | 61, 70 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_116_edits_read_the_pose_before_physics.py | 1 (a duration handed to a timeout parameter) | 171, 181 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_117_the_real_time_criteria_and_their_anchors.py | 1 (a duration handed to a timeout parameter) | 665 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_118_the_packaged_texts_say_which_copy.py | 1 (a duration handed to a timeout parameter) | 213, 297, 306 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_11_cli_closure.py | 1 (a duration handed to a timeout parameter) | 53, 55, 361 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_121_the_digest_operator.py | 1 (a duration handed to a timeout parameter) | 303, 332 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_122_operator_answer_carries_data.py | 1 (a duration handed to a timeout parameter) | 104, 280 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_122_the_beat_clock_keeps_its_schedule.py | 1 (a duration handed to a timeout parameter) | 196 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_123_session_state_shape.py | 1 (a duration handed to a timeout parameter) | 102 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_124_session_actions_are_operators.py | 1 (a duration handed to a timeout parameter) | 417, 637, 658, 673, 805 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_125_the_readings_are_their_own_operators.py | 1 (a duration handed to a timeout parameter) | 248 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_126_the_account_and_the_front_end_record.py | 1 (a duration handed to a timeout parameter) | 142 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_127_the_answer_says_it_refused.py | 1 (a duration handed to a timeout parameter) | 324, 508, 556 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_128_two_python_exports.py | 1 (a duration handed to a timeout parameter) | 210, 226, 230, 233 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_129_one_name_two_paths.py | 1 (a duration handed to a timeout parameter) | 160, 164, 169, 182, 229 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_12_key_order.py | 1 (a duration handed to a timeout parameter) | 15 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_131_the_old_face_is_deleted.py | 1 (a duration handed to a timeout parameter) | 137, 143, 177, 193, 380 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_132_typed_operator_parameters.py | 1 (a duration handed to a timeout parameter) | 118, 120, 123, 129 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_133_the_first_windowless_host.py | 1 (a duration handed to a timeout parameter) | 117, 119, 180, 182, 205, 208, 217, 293, 295, 312, 678, 685, 703, 724, 739, 826, 855, 861, 1084, 1122, 1138 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_135_the_windowless_host_edits.py | 1 (a duration handed to a timeout parameter) | 123, 136, 138, 161 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_136_the_host_lives_once_per_data_root.py | 1 (a duration handed to a timeout parameter) | 102, 104, 147, 197, 221, 224, 233, 235, 246, 477, 494, 526, 548, 561, 576, 725, 748, 781, 849, 994 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_137_the_interface_layer_is_absent.py | 1 (a duration handed to a timeout parameter) | 129, 131 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_138_run_script_really_runs_on_a_windowless_host.py | 1 (a duration handed to a timeout parameter) | 582, 596, 600, 602 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_13_gui_shell.py | 1 (a duration handed to a timeout parameter) | 177, 188 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_14_viewport.py | 1 (a duration handed to a timeout parameter) | 71, 91, 95, 102 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_15_packaged_acceptance_extended.py | 1 (a duration handed to a timeout parameter) | 85, 610, 628, 633, 638 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_15_timeline.py | 1 (a duration handed to a timeout parameter) | 98, 118, 122, 129, 139 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_16_selection.py | 1 (a duration handed to a timeout parameter) | 54, 74, 78, 85 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_17_undo.py | 1 (a duration handed to a timeout parameter) | 61, 74, 78, 89 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_18_interp_curve_attribution.py | 1 (a duration handed to a timeout parameter) | 87 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_18_keyframing_loop.py | 1 (a duration handed to a timeout parameter) | 47, 62, 66, 78 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_19_fold_integration.py | 1 (a duration handed to a timeout parameter) | 108 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_19_ik_grab_key_space.py | 1 (a duration handed to a timeout parameter) | 96, 110, 117 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_20_project_file.py | 1 (a duration handed to a timeout parameter) | 154, 168, 172, 181 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_23_report_flag_scope.py | 1 (a duration handed to a timeout parameter) | 19, 21 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_23_vmd_key_order.py | 1 (a duration handed to a timeout parameter) | 85, 87, 209, 255, 340 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_24_camera_interp_byte_order.py | 1 (a duration handed to a timeout parameter) | 171, 228 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_25_interleaved_tracks.py | 1 (a duration handed to a timeout parameter) | 117, 119, 122, 126 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_27_collect_semantics.py | 1 (a duration handed to a timeout parameter) | 130, 416 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_27_invalid_params_exit_code.py | 1 (a duration handed to a timeout parameter) | 45, 48 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_28_gui_screenshot.py | 1 (a duration handed to a timeout parameter) | 192, 200, 206, 213, 288, 294 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_29_silent_flags.py | 1 (a duration handed to a timeout parameter) | 26, 29, 387 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_29_tda_miku_full_character.py | 1 (a duration handed to a timeout parameter) | 34, 36, 47 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_30_internal_ik.py | 1 (a duration handed to a timeout parameter) | 35, 37 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_31_fold_boundary.py | 1 (a duration handed to a timeout parameter) | 47, 49 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_33_write_back.py | 1 (a duration handed to a timeout parameter) | 47, 60, 64, 77 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_34_session_camera.py | 1 (a duration handed to a timeout parameter) | 84, 104, 108, 114 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_36_session_honesty.py | 1 (a duration handed to a timeout parameter) | 64, 80, 98, 115 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_39_append_fixture_shape.py | 1 (a duration handed to a timeout parameter) | 433 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_40_ik_derive_fold.py | 1 (a duration handed to a timeout parameter) | 40, 42 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_40_ik_grab_gui.py | 1 (a duration handed to a timeout parameter) | 47, 54, 57, 67 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_40_ik_graph_from_model.py | 1 (a duration handed to a timeout parameter) | 35, 37 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_40_ik_takeover_invoke.py | 1 (a duration handed to a timeout parameter) | 44, 46 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_41_fold_agrees_with_the_session.py | 1 (a duration handed to a timeout parameter) | 47, 54 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_42_ik_chain_matches_real_mmd.py | 1 (a duration handed to a timeout parameter) | 127 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_50_lamb_witness.py | 1 (a duration handed to a timeout parameter) | 90, 100, 105, 115, 322 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_58_real_mmd_attribution.py | 1 (a duration handed to a timeout parameter) | 87 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_59_window_wiring.py | 1 (a duration handed to a timeout parameter) | 171, 181, 192, 208, 355 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_61_outliner_and_properties.py | 1 (a duration handed to a timeout parameter) | 161, 180, 195, 325 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_62_viewport_timeline_binding.py | 1 (a duration handed to a timeout parameter) | 124, 147, 170, 643, 679 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_63_export_baked_vmd.py | 1 (a duration handed to a timeout parameter) | 122, 131 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_64_window_input_parity.py | 1 (a duration handed to a timeout parameter) | 122, 141, 161, 278, 482, 515, 544, 565 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_65_physics_in_the_window.py | 1 (a duration handed to a timeout parameter) | 149, 157, 373, 374, 1031 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_66_viewport_navigation.py | 1 (a duration handed to a timeout parameter) | 100, 124, 128, 139, 815 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_68_export_progress.py | 1 (a duration handed to a timeout parameter) | 607, 828 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_70_atomic_bake_products.py | 1 (a duration handed to a timeout parameter) | 252, 256, 469, 497, 499, 502 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_71_environment_boundary.py | 1 (a duration handed to a timeout parameter) | 211 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_72_joint_limit_guard.py | 1 (a duration handed to a timeout parameter) | 120 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_73_mode2_angular_guard.py | 1 (a duration handed to a timeout parameter) | 144 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_73_vmd_physics_byte.py | 1 (a duration handed to a timeout parameter) | 44, 122 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_74_mmd_tools_replay.py | 1 (a duration handed to a timeout parameter) | 380, 546, 621 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_75_preroll.py | 1 (a duration handed to a timeout parameter) | 69, 71 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_76_physics_hang.py | 1 (a duration handed to a timeout parameter) | 311 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_77_audit_text.py | 1 (a duration handed to a timeout parameter) | 86 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_77_implicit_ground.py | 1 (a duration handed to a timeout parameter) | 78 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_77_mode2_writeback.py | 1 (a duration handed to a timeout parameter) | 68 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_77_non_finite_adjacent_holes.py | 1 (a duration handed to a timeout parameter) | 69, 90 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_77_non_finite_readings.py | 1 (a duration handed to a timeout parameter) | 135, 266 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_77_probe_world_and_identity.py | 1 (a duration handed to a timeout parameter) | 76, 100, 259, 353 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_77_step_inputs_one_source.py | 1 (a duration handed to a timeout parameter) | 127 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_77_world_advance.py | 1 (a duration handed to a timeout parameter) | 58, 249 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_78_physics_fences.py | 1 (a duration handed to a timeout parameter) | 125, 127 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_80_asset_policy.py | 1 (a duration handed to a timeout parameter) | 110, 113 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_82_i18n_catalog.py | 1 (a duration handed to a timeout parameter) | 463 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_83_operator_declarations.py | 1 (a duration handed to a timeout parameter) | 74, 108, 111 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_86_deterministic_relink.py | 1 (a duration handed to a timeout parameter) | 119 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_87_gui_entries.py | 1 (a duration handed to a timeout parameter) | 387, 799 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_89_session_source_group.py | 1 (a duration handed to a timeout parameter) | 613, 638 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_91_console_and_executor.py | 1 (a duration handed to a timeout parameter) | 93, 109 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_92_kill_and_the_control_class.py | 1 (a duration handed to a timeout parameter) | 537, 539 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_92_limits_and_preferences.py | 1 (a duration handed to a timeout parameter) | 95, 109, 111, 160, 162, 366, 404, 448 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_97_mcp_skeleton.py | 1 (a duration handed to a timeout parameter) | 169, 183, 186, 205, 211, 215, 278, 325, 406, 591, 650, 682, 793, 794, 926, 927, 932 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_98_mcp_can_act.py | 1 (a duration handed to a timeout parameter) | 181, 185, 192, 226, 272, 325, 351, 368, 393, 445, 447, 517, 716, 918, 927, 933, 1001, 1004, 1011, 1122, 1239 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_99_mcp_kill.py | 1 (a duration handed to a timeout parameter) | 127, 136, 172, 217, 523, 533, 539, 556, 565, 569, 570, 595, 609, 617, 623 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_flag_scope_sinks_into_operators.py | 1 (a duration handed to a timeout parameter) | 44, 47 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_io_vmd_curve_semantics.py | 1 (a duration handed to a timeout parameter) | 58 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_tools_mise_build.py | 1 (a duration handed to a timeout parameter) | 123 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_tools_mise_clean.py | 1 (a duration handed to a timeout parameter) | 161, 168, 181 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |
| tests/test_tools_mise_test.py | 1 (a duration handed to a timeout parameter) | 214, 222 | the event itself, unbounded: the process really exits / the answer's final NUL / the peer shutting its half / that thread finishing. The only bound is the runner's stall detector (ticket 01). |