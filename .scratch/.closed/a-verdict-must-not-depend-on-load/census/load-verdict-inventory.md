# 判据 × 负载：全量清单（load recon）

**口径（用户 2026-10-16，两份原文都读过）**

- `.dsh/load-family-verdicts.md`（现场清单 / 不变量 / 两条修法 / 查现场手法，全文 77 行）
- `%TEMP%\handoff-test-load-independence.md` = `C:\Users\korac\AppData\Local\Temp\handoff-test-load-independence.md`（交接，全文 69 行）

一句话口径：**一条判据的结论不许取决于这台机器当时有多忙。负载属于测量（`mise run bench`，那句「跑前声明 `MMDM_TEST_LOAD`」本族已改掉：声明退场、bench 的前提改成测出来的，见 `../spec.md`），不属于判定。这一族红不许登记成 flaky。**

**这份清单干什么用的**：把「判行为」与「判当时有多忙」逐条分开，给「找齐 → 复现 → 修法二选一」的第一步交账。逐条都给「它判的是行为还是忙」的一句话判断；判不了的写「含糊」。

**落点与状态**（2026-10-16，用户裁定后收编）：本文件是这一族的**清点表**，住在 feature 目录里；裁定与逐条处置见 `../spec.md` 与 `../issues/`。

- **口径两条**：①一条判据的结论**不许**取决于这台机器当时有多忙 —— 负载属于**测量**，不属于**判定**；②这类红**不许登记成 flaky**，它是**测试系统的缺陷**。
- **用户进一步裁定**：`test_*.py` 里**一律不许取时间**（含 `sleep`、含把时长交给超时参数），也**不许给时长型读数设上界**；防卡死只在 runner 里做**一道停滞检测**；负载红**不要求复现**（造负载的工具不能当可靠判据）⇒ 原来那段「复现靶子」（J）**整段作废并已删除**，原来 I 段的含糊之处已由 spec 裁定。
- 本文件只交「现场与形状」那一半：**哪一处判的是行为、哪一处判的是忙**。
- **口径的定论**（含它落地后的形状：码表 0/1/2/3 与入口 7、逐用例的「这一次判不了」出口、两条具名产品缝、双向的具名豁免账）住在 **ADR-0043** 与 `../spec.md`；本文件只交现场与形状，**不复述定论**。

---

**范围与方法**：`tests/` 下 226 个 `.py`（209 个 `test_*.py` + 17 个机器侧模块/支持模块），加 `tests/run_all*.py` 六个入口/记账模块。做法：按模式系统扫（时间常量、`time.sleep`、`deadline`、`timeout=`、`wait_for`、`assertLess/Greater`、`Port(` 标签、`tmp_dir`、`rmtree`、`retry/attempts`、`SkipTest`、`lock`、`free_port`），然后把每处命中读原文取字面量与失败语义。**没有跑任何档位**（同机纪律：全量档使用权只有一份），只读源码 + 只读 import 两张表。

---

## 0. 套件形状（先认清"计数"与"档"）

| 事实 | 数 | 出处 |
| --- | --- | --- |
| `tests/*.py` | 226 | `ls tests/*.py` |
| `tests/test_*.py`（判据模块） | 209 | 同上 |
| 机器侧/支持模块（无用例、不进档） | 17 | `run_all*.py` 8 个 + `api_json_support`/`control_port_support`/`fixture_bytes`/`ground_truth`/`oracle_common`/`physics_invariants_support`/`portable_support`/`switch_reset_support`/`tmp_root` |
| 快档（`mise run test`） | **175**（= 全部 209 − 全量档专属 17 − 自检档 17） | `tests/run_all_collect.py:274-278` `TIER_SCOPE`：fast = `REST_GROUP` |
| 全量档（`--tier full`） | **192**（rest + 17） | 同上；`FULL_TIER_ONLY` 有 **17** 键（`run_all_collect.py:162-192`） |
| 自检档（`--tier self-test`） | **17**（只收这一张表，**不收 rest**） | `run_all_collect.py:201-243` `SELF_TEST_ONLY` 有 **17** 键 |
| 三档并集 | = 全部 `test_*.py`（双向判，`registry_problems`/`self_test_registry_problems`） | `run_all_collect.py:1002-1020` |
| 窗口冷启预算表 | **79** 个模块，预算之和 **1655** 次窗口启动 | `run_all_collect.py:396` `WINDOW_COLD_START_BUDGETS`（只读 import 数出来的） |
| 声明了块的模块（一块 = 一进程，可并行） | 6 个真模块：`test_133`/`test_136`/`test_87_gui_entries`/`test_run_all_blocks`/`test_tools_mise_build`/`test_tools_mise_test` | `# BLOCK-MODULE: block_partition` |
| 整跑锁 | 一 checkout 一把：`build/test-tmp/run-all.lock` | `run_all_collect.py:375`、`tests/run_all_lock.py:2` |
| `time.sleep(` 出现次数 | 63（24 个文件） | 扫出来的 |
| `timeout=<数字>` 出现次数 | 343（其中 `read_timeout=900` 16 次/14 模块、`read_timeout=300` 3 次、默认 180/600） | 扫出来的 |
| `deadline = time...` 轮询点 | 21（10 个文件） | 扫出来的 |

档的判读要诀（照抄交接）：**快档 ⊂ 全量档**（整跑自己印 `not run full tier N cases`）；**自检档不在全量档里**。下面每条命中都标了它在哪一档。

---

## A. 墙钟**上界**（"必须在 X 秒内完成"）

按"最容易被忙翻"排序。**B = 判忙（BUSYNESS）**，**H = 判行为（BEHAVIOUR）**，**? = 含糊**。

| # | 位置 | 字面量 | 超了会怎样 | 判的是 | 档 |
| --- | --- | --- | --- | --- | --- |
| A1 | `tests/test_106_the_appearance_leaves_the_ordinary_answer.py:91` | `SINGLE_DIGIT_MS = 10.0`，闸在 `:200 if milliseconds >= SINGLE_DIGIT_MS:` → `per_call_problems` 出判词 | 红（断言） | **B**：一条普通命令的**进程内**耗时必须 <10 ms。同机 8 路 + 别的树在构建时，一个 1~2 ms 的命令被顶到 10 ms 毫无难度 | 快档 |
| A2 | `tests/test_92_kill_and_the_control_class.py:655` | `self.assertLess(self.kill_seconds, 5.0, ...)` | 红 | **B**：kill 必须在 5 s 内答出来（窗口线程被死循环占住时） | 快档 |
| A3 | `tests/test_99_mcp_kill.py:777` | `self.assertLess(self.kill_seconds, 5.0, ...)` | 红 | **B**：同上（同一口径 5 s，`CONTROL_WITHIN_SECONDS = 5.0` 在 `:474`） | 快档 |
| A4 | `tests/test_92_kill_and_the_control_class.py:386,527` | `STATUS_WITHIN_SECONDS = 5.0` + `assertLess(self.wedged_status_seconds, self.STATUS_WITHIN_SECONDS, ...)` | 红 | **B**：死循环占住窗口线程时一条 status 要 <5 s 答出。5 s 是**这条判据自己的口径**，不是产品声明的限额（产品那三条限额里没有它） | 快档 |
| A5 | `tests/test_99_mcp_kill.py:474,691,707` | `CONTROL_WITHIN_SECONDS = 5.0` + 两条 `assertLess(..., self.CONTROL_WITHIN_SECONDS, ...)` | 红 | **B**：一条 status 在一条 2.5 s 的活/死循环飞着时要 <5 s 答出。余量 = 5 − 2.5 = 2.5 s，纯粹的"这台机器还转不转" | 快档 |
| A6 | `tests/test_99_mcp_kill.py:735` | `self.assertLess(int(after["waited_ms"]), 1000, ...)` | 红 | **B（偏）?**：判的是**产品自报**的 `queue.waited_ms`（杀完之后一条普通 status 不许等 1 s）。读的是产品的计数器（好形状），但那个数就是"当时忙不忙"的镜像 | 快档 |
| A7 | `tests/test_138_run_script_really_runs_on_a_windowless_host.py:141-145,627,665,332` | `MARK_AFTER_SECONDS = 1.0` / `CONTROL_WITHIN_SECONDS = 5.0` / `KILL_WITHIN_SECONDS = CONTROL_WITHIN_SECONDS`；`assertLess(self.wedged_status_seconds, KILL_WITHIN_SECONDS, ...)`；`kill_problems(self.kill, self.spun, KILL_WITHIN_SECONDS + 4.0)` | 红 | **B**：kill 与 status 各 5 s / 9 s 上界 | 快档 |
| A8 | `tests/test_79_physics_long_range.py:76,181` | `TIME_BUDGET_SECONDS = 120.0` + `assertLessEqual(self.seconds, TIME_BUDGET_SECONDS, ...)` | 红 | **B（大余量）**：3000 帧烘焙 <120 s；今天实测 ~10.4 s（文件头自己写着），余量 ~11×。刻意留的"量级回归"闸，但它仍然把"今天这台机器慢一倍"算进结论 | 快档 |
| A9 | `tests/test_136_the_host_lives_once_per_data_root.py:666` | `self.assertLess(time.time() - began, 60.0, "stop hung on a stale port file (it must not wait out a client)")` | 红 | **B**：`--session stop`（陈旧端口文件那一档）<60 s。实测是百毫秒级 | 快档 |
| A10 | `tests/test_92_limits_and_preferences.py:302` | `self.assertLess(elapsed, 30.0, "the disconnect took %.1fs (the limit is %s ms): %s" ...)` | 红 | **B（余量 30×）**：客户端不送请求时被具名拒绝 + 断开 <30 s，而产品那条 `client_timeout_ms` 是**秒级以下**（判词里现读）。30 s 是判据自己加的宽限 | 快档 |
| A11 | `tests/test_92_limits_and_preferences.py:273`（配 `:89 CONCURRENCY_LEVELS = (64, 100, 200, 400)`、`:91 BURST_READ_SECONDS = 6.0`） | `self.assertEqual(problems, [], ...)`，其中 `problems` 收 `connect_failures` / `unreadable` / `bad_refusals` | 红 | **B（最硬的一条之一）**：**同时** 400 条裸连接里**一条都不许连不上**、一条都不许拿不到整条答案。每条连接读答案的**上界是 6 s**（`BURST_READ_SECONDS`）。忙的时候 connect/读到答案变慢 ⇒ 红 | 快档 |
| A12 | `tests/test_70_atomic_bake_products.py:564` | `self.assertGreater(watcher.samples, 200, "%s: too few polls (%d), this criterion has no power" % ...)` | 红 | **B（反向：太**少**就红）**：探针线程 `POLL_INTERVAL = 0.01`（`:49`）在真烘焙期间要采到 >200 次。机器一忙，探针被调度得少 ⇒ **样本不够 ⇒ 判词"这条判据没有牙" ⇒ 红**。判词自己承认它判的是"探针跑得够不够勤" | 全量档 |
| A13 | `tests/test_run_all_blocks.py:402` | `self.assertLessEqual(elapsed[-1] - elapsed[0], 2.0, "at -j 2 no block should wait for more than a couple of seconds: %s" % elapsed)` | 红 | **B（这一条最讽刺）**：注释 `:399-400` 明写"这里不掐总墙钟（机器有别的负载），改掐**并发度**" —— 换成掐**两块墙钟之差**，而那个差正是"当时忙不忙" | 自检档 |
| A14 | `tests/test_101_the_queued_request_gets_its_answer.py:140,279` | `FIRST_REQUEST_WAIT_CEILING_MS = 20000` + `self.assertLessEqual(first.get("waited_ms"), self.FIRST_REQUEST_WAIT_CEILING_MS, ...)` | 红 | **B?**：读的是产品自报的队内等待（第一条请求几乎不该等），20 s 上界。它配着 `:135 WAITING_FLOOR_MS = 120000` 的下界用（那一半是行为） | 全量档 |
| A15 | `tests/run_all_collect.py:351` + `tests/run_all.py:263,271` | `WORKER_TIMEOUT_SECONDS = 1800`（`$MMDM_TEST_WORKER_TIMEOUT` 可覆盖）；块超时 ⇒ `[UNKNOWN] ... timed out (limit 1800 seconds)` ⇒ unknown ⇒ 整跑 rc=3 | 未判定（红） | **B（余量 30 分钟）**：整跑**唯一**的机器级墙钟闸。`test_87_gui_entries` 那一块自己就有 433 次进程启动（每次 ~143 ms），机器一忙这条闸就是"整块作废"的那条路 | 三档都有 |
| A16 | `tests/run_all_plan.py:40,433-439` | `PLAN_TIMEOUT_SECONDS = 300`；超时 ⇒ 声明问不到 ⇒ 该模块记未判定（红） | 红 | **H（偏）**：声明被要求"纯且廉价"，300 s 是荒谬的余量 | 三档都有 |
| A17 | `tests/run_all_graph.py:65,122,154` | `GRAPH_TIMEOUT_SECONDS = 120`，`subprocess.run(..., timeout=self.timeout)`；超时被 `:155-157` **吞掉**（`cannot run it: ...` → 图不可用） | **静默降级**（不是红） | **B（反向：忙 ⇒ 判据失去牙）**：`ninja -t deps/-t inputs` 走不动 ⇒ 陈旧二进制守卫"证不出" ⇒ 变成"图不可用"，判据自己变弱（可能假绿） | 自检档 |
| A18 | `tests/run_all_collect.py:364` | `PERF_TARGET_SECONDS = 30.0`（`[PERF] ... (a hint, not a verdict)`，`run_all_report.py:399-404`） | **不参与判决**（`[PERF]` 通道，`normalise()` 剔除，`test_run_all_perf` 判它"不许接到判决上"） | **H（这是这套件里"负载属于测量"的正面样板）** | 三档都有 |

### 上界的**安全方向**（下界，负载只会让它更容易过）—— 列出来是为了别把它们当成同步的对象

- `tests/test_92_limits_and_preferences.py:560` `assertGreaterEqual(self.elapsed, self.SLEEP_SECONDS, ...)`（客户端量到的时间不许**短于**那段 1.2 s 的睡）
- `tests/test_92_window_follows_the_port.py:747` `assertGreaterEqual(int(self.long["duration_ms"]), int(self.SLEEP_SECONDS * 1000), ...)`
- `tests/test_99_mcp_kill.py:735` 反向配对见 A6；`test_92_kill...:794` `assertGreaterEqual(self.long_seconds, 1.5, ...)`
- `tests/test_68_export_progress.py:176` `test.assertGreaterEqual(op_ms, min_op_ms, ...)`
- `tests/test_run_all_perf.py:164` `assertGreaterEqual(seconds(row["elapsed"]), 0.5, ...)`
- `tests/test_92_window_follows_the_port.py:565` `assertGreaterEqual(self.ran_elapsed, self.MODAL_MS / 1000.0, ...)`
- `tests/test_101...:268` `assertGreater(waited, self.WAITING_FLOOR_MS, ...)`（下界 120000 ms，**行为**：那条请求真的排在后面）
- `tests/test_97_mcp_skeleton.py:901` / `tests/test_98_mcp_can_act.py:1114,1126` `assertGreaterEqual(waited, delay - 0.5, ...)`

### 不是墙钟、长得像墙钟的（别误收）

- `tests/test_78_physics_fences.py:723,1014,1025` `step_seconds`：**仿真时间**，不是墙钟。
- `tests/test_75_preroll.py:581` `assertIn("no recorded use here exceeds 250", over_text, ...)`：判词/产品文本里那个数在不在，不判机器。
- `tests/test_133_the_first_windowless_host.py:98` `START_WAIT_MS = 5000`：**产品自己的**有界等待常数，判据只在 `:711` 判"那句拒绝里有没有这个数"，不当墙钟用。

---

## B. 两次测量**互相比较**（最坏的一类）

| # | 位置 | 字面量 | 判的是 | 档 |
| --- | --- | --- | --- | --- |
| B1 | `tests/test_run_all_blocks.py:402` | `assertLessEqual(elapsed[-1] - elapsed[0], 2.0, ...)` | **B**：**两块墙钟之差** ≤2 s。同一条进程池里两块，一个被别的活顶一下，差就过 2 s ⇒ 红。（同类里最该改的那一条：判"并发度"应当读 **同时活着的块数** `[`…`]` 或 pid 重合，而不是读两块耗时之差） | 自检档 |
| B2 | `tests/test_70_atomic_bake_products.py:543-546` | `self.assertGreaterEqual(self.watcher.scratch_simultaneous_max, 2, "every single sample saw only one scratch directory ...")` | **B（"同时几个"被判）**：判据要求**至少有一次采样**同时看见两个临时目录（两个导出在跑）。探针采样节奏（`POLL_INTERVAL=0.01`）与两个进程的重叠窗一比，就是"当时并行得怎么样"。配合 `:539-542 len(fresh) >= 2` | 全量档 |
| B3 | `tests/test_run_all_result_file.py:642` | `self.assertGreaterEqual(slowest[0]["elapsed"], slowest[-1]["elapsed"])` | **H（弱）**：判"最慢表是排好序的"，同一个表自己比自己；顺序稳定 ⇒ 不受负载影响。列在这里只为穷尽 | 自检档 |
| B4 | `tests/test_92_window_follows_the_port.py:708` | `self.assertEqual(int(self.queued["queue"]["started"]) - int(queue["started"]), 1, ...)` | **H（偏）**：判"一次一条"（两条请求的启动计数差恰好 1）；若有第三条请求挤进来就是红 —— 那是**顺序/并发**判据，不是快慢。但它靠"第二条真的落在第一条跑的那 2 s 里"这个前提，见 C5 | 快档 |
| B5 | `tests/test_122_the_beat_clock_keeps_its_schedule.py:99-122,370-416` | `HOLD_BAND_MS = 300.0` / `ONE_GRID_MS = 33`（`:69`）/ `MAX_RATE_PER_S = 40.0`（`:71`）；`the_hold_band_ms()` 把"这一段自己的服务时间 + 同档基线外推 + 绝对 300 ms"加起来当带宽 | **B（有补偿）**：判"世界落后 = 占住时长"与"放行后不追补"。它**量了这台机器自己在这一档里偷了多少拍**（`:124 BASELINE_S = 4.0` 的差分基线）来抵掉抖动 —— 这是全套件里唯一一处**主动把负载量进去**的判据。但 `HOLD_BAND_MS` 那一半是绝对的（300 ms），忙到基线外推盖不住时仍会红 | 快档（真窗口档） |

---

## C. 轮询 / 等待超时（等一个外部事件），以及超时之后的结局

| # | 位置 | 字面量（等待的上界） | 超时之后 | 判的是 | 档 |
| --- | --- | --- | --- | --- | --- |
| C1 | `tests/control_port_support.py:357,385-394` | `def __init__(self, ..., label="port", timeout=120)`；`deadline = time.time() + timeout` 轮询 stdout 里那行 `[PORT]` | `self.port` 留 `None` ⇒ 各家用例自己 `raise AssertionError("the window opened no control port at all")` | **H（余量 ~1000×；但仍是墙钟上界）**：等的**是**一个可判事件（那行报出），只是给 120 s。冷启一次窗口实测 ~1.0 s | 快档（家族共用） |
| C2 | `tests/control_port_support.py:339-347` | `def await_port_warns(port, want, seconds=5.0)` | 返回**已经到手的几行**，由调用方断言 | **B?**：等"端口自己写的那几行警告顺着 stderr 到判据手里"，5 s。是"等一个事件"，但 5 s 与机器忙闲直接挂钩 | 快档 |
| C3 | `tests/control_port_support.py:291,425,430,437,462,478` | 一条请求的答案：`read_timeout=180` 默认；`ask_slow(..., read_timeout=300)`；`silent_client(..., read_timeout=60)`；`read_one_answer(sock, within)` | `socket.timeout`/空答案 ⇒ 用例外抛 ⇒ **红**（不 skip、不重试）；`exchange` 拿到 0 字节直接 `raise AssertionError("the port ... closed without answering")`（`test_133:196` 同形） | **H（偏）**：等的是"一条答案到没到"（行为）。但"到没到"在重载下确实会翻：**这正是 `test_98` 那一族（答案丢了就响）的成因形状** | 快档 |
| C4 | 30+ 个模块里的 `port.ask_json(request, read_timeout=900)`（`test_102:250`、`test_104:232`、`test_105:250`、`test_106:267`、`test_107:379`、`test_108:477`、`test_109:180`、`test_110:238`、`test_114:618`、`test_117:505`、`test_118:657`、`test_121:239`、`test_122:154,225,501`、`test_125:359`、`test_127:125`、`switch_reset_support:197` …）与 `test_112:332,519` `read_timeout=300` | 900 s / 300 s 的答案上界 | 同上：抛 ⇒ **红** | **H（余量极大）**：等一条答案到达（行为），900 s ≈ 冷启窗口的 900 倍 | 快档 |
| C5 | `tests/test_92_window_follows_the_port.py:640-644,663,682` | `SLEEP_SECONDS = 2.0` / `QUEUE_AFTER_SECONDS = 0.35`（`EXPORT_AFTER_SECONDS = 0.4`）：先起一条睡 2 s 的脚本占住窗口线程，**0.35 s 后**从另一条连接发第二条请求 | 由 `:714 assertGreaterEqual(queue["waited_ms"], 1000)` 与 `:724 waited_polls >= 10` 判 —— 前提没满足就红 | **B（判行为、靠抢时间窗）**：它判的是"端口线程在窗口线程被占住时还在走"（行为），但**前提**是第二条请求必须在 2 s 内到达 ⇒ 忙的时候这条前提先没 | 快档 |
| C6 | `tests/test_92_kill_and_the_control_class.py:412-415,416,427,440-450` | `deadline = time.time() + 90` 等标记文件；`time.sleep(cls.MARK_AFTER_SECONDS)`(=1.0)；`time.sleep(1.0)  # 端口线程每 50 ms 一格：这一段足够把两条读完、放进队伍里`；`deadline = time.time() + 30` 等 `queue.depth >= 2` | 标记等待写进 `cls.marker_appeared`（`:415`）由用例断言；**后两个循环到点就往下走**（不等了，不报"没等到"），于是后面的断言在没有前提的情况下判 | **B（混合）**：`:427` 那个固定 1 s 与 `:440` 那个 30 s 是"等队伍排满"；忙 ⇒ 排不满 ⇒ 判词变成下游那几条红。**这是"red 里看不出前提没满足"的形状** | 快档 |
| C7 | `tests/test_92_kill_and_the_control_class.py:820-825,855-858`（可协作取消那条） | `MARKER_POLL_SECONDS = 0.005`：等那段脚本写下"导出刚起步"的标记就**立刻** kill；注释自报"实测这条 kill 落在导出跑了约 85 ms 时，离那次烘焙结束还有两倍多的余量"（烘焙约 0.28 s） | 判词在 `:899 assertFalse(self.product_after_the_kill, "the target holds a product: the export was NOT stopped ...")` | **B（最典型的一条抢时间窗）**：判"取消真的在执行中途生效"（行为），但**能不能落在 0.28 s 的窗里**由机器忙闲决定。忙 ⇒ 导出先跑完 ⇒ 目标文件在 ⇒ 红，而判词说的是"那条取消的路没生效"（**把负载判成产品缺陷**） | 快档 |
| C8 | `tests/test_99_mcp_kill.py:78-85,517-535,553-560` | `_wait_for(path, timeout)` 两处 90 s；`time.sleep(cls.MARK_AFTER_SECONDS)`(=1.0)；`time.sleep(cls.QUEUE_SETTLE_SECONDS)`(=1.0)；探 `queue.depth >= 1` 的 30 s 循环 | marker `assertTrue(...)`（`:704-706` "已经答完 ⇒ 这条判据判了个空"）；探针循环到点继续 | **B**：同 C6 形状 | 快档 |
| C9 | `tests/test_136_the_host_lives_once_per_data_root.py:78-79,261-289` | `QUEUE_SETTLE_SECONDS = 20.0`；`wait_until_the_long_one_runs_with_two_waiting()` 轮询**宿主自报的** `control.running`/`queue.depth` | 到点 `raise AssertionError("the long request never left %d request(s) waiting in the queue; ...")` | **B（现场 1 的机制）**：判"退出/kill 会清队列"（行为），但那一步要先满足"那条 20 万帧 bake 还在飞、后面真排着两条"。pake 实测 ~2.1 s（`:75-77` 自报），20 s 的窗要在这 2.1 s 里抓到那一刻 | 快档 |
| C10 | `tests/test_136...:447-456`（`<round="as they come">` 那一臂） | `procs = [subprocess.Popen([MMDM, "--session", "start"], ...) for _ in range(2)]`；另一臂 `{"MMDM_SESSION_HOST_CLAIM_HOLD": "800"}` | `:489-492 self.assertEqual(stopped.returncode, 0, "--session stop after that race is not green: rc=%d stdout=%r stderr=%r")` | **B（现场 1 的原话就在这一行）**：判"同一数据根上恰好一台"（行为），但第一臂"撞不撞得上要看两个进程启动的时间差"（注释自己的话）——**由负载决定**；两臂跑在同一份 checkout 里、与另一条树的窄 pattern 跑同时进行时就是那条 `rc=1` | 快档 |
| C11 | `tests/test_101...:111-118,170,177` | `wait_for(path, timeout)`；`cls.marker_appeared = wait_for(MARKER, 120)`；`cls.long_thread.join(timeout=600)` | `:227 assertTrue(self.marker_appeared, ...)` ⇒ 红 | **H（偏）**：等"那段 220 s 的自旋真的起来了"（事件），120 s 上界对一条已在飞的活是够的 | 全量档 |
| C12 | `tests/test_131_the_old_face_is_deleted.py:158-169` | `deadline = time.time() + 180`；到点 `raise RuntimeError("the control port never reported a port: %r")` | **红（ERROR，不是 skip）** | **H（余量 ~1800×）** | 快档 |
| C13 | `tests/test_133_the_first_windowless_host.py:255-262,662-668,842-848,97-100` | `await_gone(pid, seconds=10.0)`；`deadline = time.time() + 30` 等端口开始答应；`PROBE_TIMEOUT_S = 10.0`（连一个没人听的端口） | `assertTrue(port_answers(port), ...)` ⇒ 红；`assertIsNone(proc.poll(), "the host process exited before its port answered")` ⇒ 红 | **H（10 s 对 0.1 s 的启动，~100×）**；但 `:99` 注释自报"连一个没人听的端口，这台机器上要 ~2 s 才回一个拒绝" ⇒ `port_answers` 的 10 s 已经是"这台机器上要 2 s"的余量，机器更忙时那 2 s 会变 | 快档 |
| C14 | `tests/test_run_all_lock.py:49,67-69,143-149` | `HOLD_SECONDS = 90.0`（假模块持锁上限）；`wait_for(path, timeout=180.0, what=None)` 到点 `raise AssertionError("%s never showed up within %.0fs" )` | 红 | **B**：判"锁真的挡住了第二份整跑"（行为），但**前提**是持锁那份 90 s 内没放锁、而 `wait_for` 180 s 内等到了假模块的产物。整跑在忙机器上变慢 ⇒ 前提消失 | 自检档 |
| C15 | `tests/test_97_mcp_skeleton.py:934-943`、`tests/test_92_control_port.py:135-144,188` | `OBSERVE_SECONDS = 2.0` / `OBSERVE_SECONDS = 1.0`："先收全请求，等一段再看对端有没有送 EOF，然后把答案写出去" | 观测窗里没看到 EOF ⇒ 判"客户端没半关"（= **绿**） | **H（方向**反**了）**：判的是客户端的形状（行为），但窗越短越容易被忙闲放过 —— 忙 ⇒ 假绿（判据失去牙），不会假红 | 快档 |
| C16 | 各模块里的 `subprocess.run(..., timeout=300/600)`：`test_98_mcp_can_act.py:185,192,325,351,368,393,717`（300/600）、`test_87_gui_entries.py:387,799`（600）、`test_92_window_follows_the_port.py`、`test_133:143` 等 | 子进程整体上界 300/600 s | `TimeoutExpired` 未捕获 ⇒ **ERROR（红）**；不是 skip | **H（余量极大）**：等的是一次真跑的结束 | 视模块 |
| C17 | `tests/test_136...:95-97,424,466,488` 等 | `run_mmdm(..., timeout=300)` / `proc.communicate(timeout=300)` / `stop_the_host(data, timeout=120)` | 红 | **H（余量极大）** | 快档 |

---

## D. 共享资源上的竞争（两条臂会撞）

| # | 资源 | 位置 / 字面量 | 谁与谁撞 | 判的是 | 档 |
| --- | --- | --- | --- | --- | --- |
| D1 | **整跑锁**（一 checkout 一把） | `tests/run_all_collect.py:375` `RUN_LOCK_PATH = os.path.join(tmp_root.TEST_TMP, "run-all.lock")`；`:378 RUN_LOCK_ENV = "MMDM_TEST_RUN_LOCK"`；`tests/run_all.py:404-412`（`lock.acquire()` → 失败 `return 2`）；`tests/run_all_lock.py:2,68` | 同一 checkout 里第二份整跑 | **H（按设计，守卫在干活）**：第二份在**跑第一个模块之前**被具名拒（rc=2）。**注意它按 checkout 分** ⇒ **两个 worktree 的两份整跑互相不挡**，这正是交接里"同机多树并行"撞出墙钟红的根 | 三档 |
| D2 | **`build/test-tmp/<module>/`** | `tests/tmp_root.py:21,24-30`（唯一落点 + 每模块一个子目录） | 一个模块的**所有块**（一块一进程，**块之间可并行**，峰值 ≤ `-j`）共用这个目录；跨两趟整跑也共用（交接记着"第二份会把第一份的产物删掉：一条判据假红 + 冷启计数少一次"） | **H（锁按设计关掉跨趟那一半）**；**块间共享是真风险**：任何一处 `shutil.rmtree(TMP)` 会删掉同模块另一块的文件 | 三档 |
| D3 | **`build/test-tmp/t11-control-port/`**（~30 个模块共用的那一层） | `tests/control_port_support.py:45` `TMP = tmp_root.tmp_dir("t11-control-port")`；`:357-359` `self.data = os.path.join(TMP, label)`（`$MMDM_DATA_DIR`） | **所有用这份支持的模块**（`test_92*`、`test_101/102/104…/138` 等） | **H（当前干净）**：每个 Port 的数据根 = `TMP/<label>`，而实测标签逐个都带自己的模块前缀（`t102-phases`、`t104-digest-once`、…；无前缀的只有 `declares`/`injected`，各自唯一）⇒ 没发现重名。但**结构上是一个跨模块共享目录**（父目录 + `setUpModule` 只会 `makedirs`），任何一处 `rmtree` 这个目录就会打穿别人 | 快档 |
| D4 | **固定端口** | 好的一半：`tests/control_port_support.py:354,374`（`"--port", "0"`，注释"判据从不假定某个固定端口是空的"）、`test_92_control_port.py:70`、`test_131:151`、`test_97:149`（假端口 `bind(("127.0.0.1", 0))` + 端口文件） | —— | **H** | —— |
| D5 | **固定端口（TOCTOU）** | `tests/test_133_the_first_windowless_host.py:170-176` `def free_port(): sock.bind(("127.0.0.1", 0)); port = ...; sock.close(); return port`；调用点 `test_133:654,699,826`、`test_136:633,662,676` | "先占住再放掉、然后把号交给子进程去 bind" —— **放掉与子进程 bind 之间，这台机器上任何人都能把这个号拿走**（同机 8 路 + 别的树时概率显著上升） | **B**：判的是"这一台宿主在这个端口上答不答应"（行为），但号可能已经归别人 ⇒ `port_answers(port)` 答的是**另一个进程**（`:666-668`、`:846-848` 那两条都会红或假绿）。`test_136:633,662,676` 用的是"一个没人听的死号"，同理会假红 | 快档 |
| D6 | **一份数据根上恰好一台宿主** | `tests/test_136...:100-105` `def a_data_root(label)`（每臂自己的根，好）；`:447-462` 那一臂**故意**让两个进程同时抢同一份根 | 两个 `--session start` | **B（这是一条**故意**的竞争臂）**：结果由"两个进程启动的时间差"决定（见 C10）。另一臂（`CLAIM_HOLD=800`）是"按构造开出来"的确定性版本 ⇒ **修法样板就在同一个循环里**：`(("as they come", {}), ("with the claim held open", {...}))` | 快档 |
| D7 | **一份仓里的产物目录被两条臂共用** | `tests/test_87_gui_entries.py:1027`（产物名 `refused-<入口>-<参数>.png`）、`:1035`/`:1045`：每块的理由都写"与另外三块**互不相交**、不共享可变状态" | 同模块四块（四进程） | **H（声明式隔离 + 父进程两两校验）**：块之间靠"产物路径不相交"这条契约隔开，声明由 runner 校验（并集 = 全部用例、两两不相交、理由非空） | 快档 |
| D8 | **一份按进程的启动台账（全局单例）** | `tests/test_13_gui_shell.py:143-150` `_ENVIRONMENT`（模块级缓存）、`:153-` 那句"逐字一样的请求只起一次进程，这本账只在模块内共享" | 同模块内的用例（同进程）；**块之间不共享** | **H**：缓存是每进程一份 ⇒ 冷启计数随"哪些用例落在同一块"变，而块划分固定（ADR-0027）⇒ 计数与负载无关 | 快档 |
| D9 | **400 条同时连接（内核 accept 队列）** | `tests/test_92_limits_and_preferences.py:89,230-274` | 判据自己的 400 条裸连接 vs 端口的 32 条在挂上限 | **B**：见 A11 —— "一条都不许连不上"这条在忙机器上就是一条负载判据（文件头自己写着 backlog 的由来是"400 条那一档丢掉 98 条"） | 快档 |
| D10 | **一份缓存/临时目录被两条臂共用**（`test_70` 的 scratch 名） | `tests/test_70_atomic_bake_products.py:48 SCRATCH_PREFIX = "mmdm-export-baked-vmd-"`；`test_the_two_runs_do_not_share_a_scratch_directory`（`:537-549`） | 两个导出进程各自的工作目录名 | **H（**判**的就是"不许撞"）**：这条判据是"两个进程不许互相删对方的场景"，读的是"同时出现过几个 scratch 目录"（见 B2 —— 读法本身带采样运气） | 全量档 |

---

## E. 显式重试 / 把红当成"大概是负载" / skip / xfail

**先给一句总结：全套件里没有任何一条判据会重试一次**失败的断言；**没有 xfail / expectedFailure**（`grep expectedFailure|flaky` = 0 命中）；**没有一条 SkipTest 的判词提到 load / slow / busy / timeout**（`grep SkipTest\([^)]*(load|slow|busy|timeout|time)` = 0 命中）——skip 全是"那件东西不在机器上 / 平台不对"。所以这一族红在套件里**没有**"登记成 flaky"的机制，全靠人重跑。

| # | 位置 | 字面量 | 判的是 |
| --- | --- | --- | --- |
| E1 | `tests/test_122_the_beat_clock_keeps_its_schedule.py:530-543` | `def one_bracket(cls, hold_ms, attempts=2):` / `for attempt in range(1, attempts + 1):` / `if not problems: return reading` / `cls.revive_the_resident_beat()` / `time.sleep(1.0)`；日志 `:538 "[T122] %s attempt %d measured no walking clock: %s"` | **重试判的是"前提"（这一档的墙钟到底是不是钟在走），不是判词**：`the_premise_problems`（`:88-96`，`MIN_BASELINE_BEATS_PER_S = 10.0`）非空就再量一档。**这是全套件唯一一处重试**；方向是诚实的（不把"没量到"判成红），但"重试一次"这件事本身就是"看机器当时给不给面子" |
| E2 | `tests/test_70_atomic_bake_products.py:156-179` | `read_back()`：`while (observations[-1][1][0] == OBSERVED_UNREADABLE and len(observations) <= UNREADABLE_LIMIT + 1): time.sleep(READ_BACK_PAUSE)`；`:65 UNREADABLE_LIMIT = 20`、`:66 UNREADABLE_RUN_LIMIT = 5`、`:67 READ_BACK_PAUSE = 0.05`；重试过就印出来 `"[T70] reading it back right after the write: ... was unreadable %d times ..."` | **H（命名诚实的一条重试）**：Windows 改名瞬间的"读不到"是**环境给的**，它被数出来、有上界、超界**红**（`unreadable_excuse`，中文判词"产物长时间读不回来"）。机器忙 ⇒ 连续读不到更容易到 5 ⇒ 红，但那条红说的是"产物长时间读不回来"（= 把负载报成产品缺陷） |
| E3 | `tests/test_92_kill_and_the_control_class.py:427`、`tests/test_99_mcp_kill.py:476,540`、`tests/test_92_control_port.py:407`、`tests/test_114_the_world_keeps_running.py:482,508,525,535` | `time.sleep(1.0)   # 端口线程每 50 ms 一格：这一段足够把两条读完、放进队伍里`；`QUEUE_SETTLE_SECONDS = 1.0`；`time.sleep(0.2)  # 让 stdout/stderr 那根管子把它该收的收完`；`time.sleep(0.8/0.9/1.5/0.7)` | **B**：用固定睡替"等一个可判事件"。忙 ⇒ 那一段睡不够 ⇒ 下游断言红（而判词会说别的事） |
| E4 | 反例（**政策**，不是负载） | `tests/test_97_mcp_skeleton.py:611-615` `"the single connect sits inside a loop => that is a retry"`；`:622-623` `"one call made %d connections to the port => something retries"` | 把"重试"本身判成**缺陷**（包装程序一条命令只许连一次）。所以这一族真要修"重跑即绿"时，**重试**不是可选项 |
| E5 | skip 的真实形状（都不是负载） | `tests/test_133...`/`test_13_gui_shell.py:131-138`（`$MMDM_QT_ROOT` 明确指空 = 红，不是 skip）、`tests/physics_invariants_support.py:91`（`mmdm.exe` 不在 ⇒ skip + 指路）、`tests/test_29_silent_flags.py:336`（**显式指空是红**）、`tests/test_02_vendor_verify.py:233`、`tests/test_03_inspect.py:183` | **H**：skip 的理由永远是"被测物/夹具/平台不在"，**没有**一条写着"机器忙" |

---

## F. 每模块冷启预算表（`WINDOW_COLD_START_BUDGETS`）：它数什么、那个数**会不会因为机器忙而变大**

- **表**：`tests/run_all_collect.py:396-...` `WINDOW_COLD_START_BUDGETS = {` … **79 个键**、预算之和 **1655** 次；每项 `(次数, 为什么是这个数)`。样板：`"test_87_gui_entries": (532, ...)`、`"test_90_help_matches_the_binary": (197, ...)`、`"test_15_timeline": (71, ...)`。
- **数在哪**：`tests/run_all_worker.py:61-91` `WindowColdStartCounter`，钩在 `subprocess.Popen` 那条缝上，按**可执行文件名**（`WINDOW_BINARY_NAME`）认；`note()` 在真正的 `Popen.__init__` **之前**加 1。行里报 `"window_cold_starts": cold.count`（`:266`）。
- **比在哪**：`tests/run_all_report.py:507-525` `cold_start_budget()` / `cold_start_over_budget()`；超了 ⇒ `module_void_note()`（`:536-538`）⇒ 整个模块的结论**作废**，逐条用例记未判定，结果文件印 `[OVER-BUDGET] ... this module's verdict is void: the window cold-start count grew from writing one window launch per assertion ...`（`:481-490`）⇒ unknown ⇒ 整跑 rc≠0。
- **表自己也被判**：`tests/run_all.py:353-377` `cold_start_budget_problems()`（模块真实存在、预算是非负整数、理由非空、**源码里写了 `WINDOW-MODULE:` 却没登记预算 ⇒ 红**）+ `host_distribution_problems()`（两张名单逐键对账）。
- **它判的是行为还是忙？—— 判的是"源码形状"（H）**：一次窗口调用 = 一次真进程启动，计数在 spawn 那条缝上，是**真数出来的**而不是按耗时估的（文件头 `:386-395` 自己写着"它不是按耗时估的"）。**这个数不会因为机器忙而变大**：
  1. 增量只发生在真的去 spawn 的那一刻，**没有任何一处重试 launch**（我扫了 `retry`/`attempts`/launch 助手的 `except`，没有；而 `test_97:611-623` 甚至**要求**不许重试）；
  2. 块划分固定（ADR-0027：块数不跟随 `-j`），所以"哪些用例落在同一个进程"固定 ⇒ 那 16 条跨块重复命令的账（`test_87` 里 `532 = 516 + 16` 的算术）也是固定的；
  3. 一个字面量必须多起一次窗口时，**表和理由都得同时改**（`test_run_all_cold_start_budget.py` 判两向）。
- **机器忙唯一能碰到它的路**：块整体跑超 `WORKER_TIMEOUT_SECONDS = 1800`（A15）⇒ 记未判定 —— 那条路**不经过**这张表，走的是 `[UNKNOWN] timed out (limit 1800 seconds)`。**所以：这张表不是负载判据；真要改的话别把它当成负载问题**（它是"冷启次数必须是被判出来的"这条不变量）。
- 对照：**`[PERF]` 通道**（`run_all_collect.py:363-364` `PERF_TARGET_SECONDS = 30.0` + `$MMDM_TEST_PERF_TARGET`；`run_all_report.py:399-404`）——"超目标时长的块"只记一行、**不参与判决**、也不进 `normalise()`，`tests/test_run_all_perf.py` 反过来判"它不许接到判决上"。**"负载属于测量"在这套件里已经有现成的样板。**

---

## G. 顺带找齐的"可抄的正面形状"（修法 ① 的样板就在仓里）

1. **算账搬进 bench**：`tests/test_109_the_cost_stops_growing_with_the_project_size.py:134-137` 类 docstring 明写"只读命令的斜率与编辑那笔账的涨幅是**计时判据**，它们的主人是 `benchmarks/cost_vs_project_size.py`"；在套件里留下的判据只读 **`calls` 计数**（`SIZE_PHASES` 那四相必须恰好 0 次，`:105-120 size_phase_problems`，`:294-304`）。
2. **负载相关量只进读数、不进判决**：`[PERF]` 通道（F 末尾）。
3. **等可判事件而不是等墙钟**：`tests/test_136...:261-289 wait_until_the_long_one_runs_with_two_waiting()` 等的是**宿主自报的** `control.running`/`queue.depth`（注释："不是'睡一会儿大概就好了'"）；`tests/test_92_window_follows_the_port.py:712-729` 读端口自己的 `waited_ms`/`waited_polls`。
4. **把"谁先谁后"换成"两种结局各判各的"**：`tests/test_136...:455-456` 两臂并列（`as they come` 撞时间差 / `CLAIM_HOLD=800` 按构造开出来）—— 但**这一臂还留着**，见 C10。
5. **共享资源每臂独占**：`tests/test_136...:100-105 a_data_root(label)`（每次从空目录开始）、`test_87` 四块各自产物名单"互不相交"、`control_port_support` 每个 Port 一份 `$MMDM_DATA_DIR`、所有 `gui_environment()/run_cli()` 都**剥掉继承来的 `MMDM_*`**（`control_port_support.py:364-371,588-593`、`test_133:103-110`、`test_136:82-92`、`test_98:_judge_env`）。
6. **把机器自己的抖动先量出来再判**：`test_122` 的 `BASELINE_S = 4.0` 差分基线 + `the_premise_problems`（前提不满足时**说"这一档没量到"**，并明写 `它不判机器`，`:111-115`）。
7. **端口永不假定固定**：`--port 0`（D4）。

---

## H. bench 那一侧（"负载属于测量"的家）

- `mise run bench` 与 `test` 同级、**不进任何一档**（`AGENTS.md:20`；`docs/agents/test-disciplines.md:60`）。
- 读数：`build/bench-results/<UTC>-<label>.txt` + 同名 `.jsonl`（`benchmarks/report.py:30`、`benchmarks/run_bench.py:22`）。
- 负载声明复用**同一个变量名**：`benchmarks/premises.py:24,172`（"复用既有的那一个变量名 `tests/run_all_collect.py` 的 `LOAD_ENV`"）。
- 已经搬过去的计时判据：`benchmarks/cost_vs_project_size.py`、`benchmarks/beat_clock_three_hundred_frames.py`、`benchmarks/session_action_cost.py`、`benchmarks/nothing_replays_unless_named_in_real_time.py`、`benchmarks/read_only_session_actions.py`。
- **判据侧对 `MMDM_TEST_LOAD` 的唯一用法**是**头部那一行字**：`tests/run_all_report.py:63-68 load_premise()` —— 没声明就印 "not declared (cpu_count=N; whoever ran this should use $MMDM_TEST_LOAD to state whether there was other load at the time, ...)"。**没有任何一条判据读它**（`grep MMDM_TEST_LOAD` 全仓 7 处：AGENTS/docs 各一处、collect 一处、report 一处、test_79 的注释一处、bench 两侧）。⇒ 今天"声明了负载"**不会**改变任何结论：读数是"声明了就更可解释"，不是"声明了就更宽松"。

---

## I. 含糊处（不装作能判）

1. **"等一个事件"与"等一个上界"在代码里常常是同一条 `while time.time() < deadline`**：C1/C4/C11/C13 等的是可判事件（那行报出、那条答案到达、那个标记出现），但它仍然写成了墙钟上界。这些我按"**H，但余量 N×**"记 —— 它们翻红的门槛是"这台机器慢 N 倍"，而"慢 N 倍"本身就可能发生（同机 8 路 + 便携构建 + 别的树）。**判不了的是：多大的余量才算"行为判据"** —— 这条得用户/lead 定（我的意见：余量 ≥100× 且余量本身**在结果文件里印出来**的，算"等一个事件"；余量 <10× 的算判忙）。
2. **读的是产品自报的计数器，算不算"判负载"**：A6（`waited_ms < 1000`）、A14（第一条请求 `waited_ms ≤ 20000`）、A9（`>` 120000 那一半是行为）。这些数**就是**"当时排了多久"，忙闲直接写进那个读数里；但它们**没有别的判法**（判"它真的排在后面"只能读这个数）。我标成 `B?`。
3. **A8（`test_79` 的 120 s）**：写它的人明说目的是"量级回归"（10.4 s vs 120 s），这是**该有的**性能护栏，只是它住在判据里、住在快档里、没声明负载 —— 按用户口径它属于 bench。
4. **C14（`test_run_all_lock`）**：它判的是守卫本身（行为），但两个前提（持锁那份 90 s 不放、`wait_for` 180 s 内等到）都是时间。
5. **D5（`free_port` 的 TOCTOU）**：我没法从源码说"今天这台机器上一天撞几次"；形状上它就是一个真实的竞争窗口，且同一份代码在 `test_133`/`test_136` 里共 6 处。

---

---

## 附：我读过的原文（行号引用都落在这些文件里）

`tests/run_all.py` · `tests/run_all_collect.py` · `tests/run_all_report.py` · `tests/run_all_worker.py` · `tests/run_all_plan.py` · `tests/run_all_graph.py` · `tests/run_all_lock.py` · `tests/run_all_harness.py` · `tests/tmp_root.py` · `tests/control_port_support.py` · `tests/test_92_control_port.py` · `tests/test_92_kill_and_the_control_class.py` · `tests/test_92_limits_and_preferences.py` · `tests/test_92_window_follows_the_port.py` · `tests/test_97_mcp_skeleton.py` · `tests/test_98_mcp_can_act.py` · `tests/test_99_mcp_kill.py` · `tests/test_101_the_queued_request_gets_its_answer.py` · `tests/test_106_the_appearance_leaves_the_ordinary_answer.py` · `tests/test_109_the_cost_stops_growing_with_the_project_size.py` · `tests/test_114_the_world_keeps_running.py` · `tests/test_117_the_real_time_criteria_and_their_anchors.py` · `tests/test_122_the_beat_clock_keeps_its_schedule.py` · `tests/test_131_the_old_face_is_deleted.py` · `tests/test_133_the_first_windowless_host.py` · `tests/test_136_the_host_lives_once_per_data_root.py` · `tests/test_138_run_script_really_runs_on_a_windowless_host.py` · `tests/test_70_atomic_bake_products.py` · `tests/test_79_physics_long_range.py` · `tests/test_87_gui_entries.py` · `tests/physics_invariants_support.py` · `tests/test_run_all_blocks.py` · `tests/test_run_all_lock.py` · `tests/test_run_all_perf.py` · `tests/test_run_all_parallel.py` · `benchmarks/premises.py` · `benchmarks/report.py` · `benchmarks/run_bench.py`

### 补记（2026-10-16，集成时抓到的一条 E/D 类）：进程号本身是一件**借来的**资源

`tests/test_133_the_first_windowless_host.py:798-805`（`TheCollectionIsBoundToTheProcessTest.test_the_collection_collects_the_host_it_recorded`）的第二半：它先等那个宿主从进程表里消失（`await_gone(..., 15)` 过了），再对**同一份凭据**收第二次，断言答案是 `GONE`。

快档（-j 8，同机另外几棵树在跑）实测：`AssertionError: 'unknown' != 'gone'`，理由逐字是 `pid 190716 could not be terminated (Win32 error 5), so nothing was collected`。

机制：`tools/process_identity.collect` 用 `OpenProcess(PROCESS_TERMINATE|QUERY_LIMITED_INFORMATION)` 打开那个号 —— 进程**退出之后**只要还有别人握着它的句柄（跑档位那份 `Popen`、作业对象、同机别的读者），那个号仍然开得动、创建时间仍然对得上，于是走到 `TerminateProcess` 那一格 ⇒ WinError 5 ⇒ 结局是 **UNKNOWN**（它确实什么都没动）。机器空闲时那具「尸体」很快消失 ⇒ 那时答案是 `GONE`。

⇒ **一条判据的判定由「内核里那具尸体还有没有句柄」决定**，而那是同机的别人在决定的。这与 A/B/D 同族：前提是**借来的**（进程号的回收时机、尸体的存活时长）。

归属：**票 09**（共享资源每臂独占）。修法方向：判的是**承诺**（「第二次收许不许动手」＋「那三种『什么都没做』的结局各自被点名」），不是那具尸体当时在不在；不许把期望放宽成「随便一个非 COLLECTED」，也不许 skip。
### 补记（2026-10-17）：两条一次性的 help 页短读（**含糊处**，不装作能判）

两趟集成读数里各出现**一条、只出现一次、复现不出来**的红，形状是同一个：**判据拿到的 help 页少了一截**。

| 读数 | 判据 | 原文 |
| --- | --- | --- |
| `build/test-results/20261016T173554Z-fast-j8.txt` | `test_84_api_json_exit.TheDeclaredSetsAreTwoWayTest.test_every_operator_documents_exactly_the_parameters_it_declares` | `mmdm --help ik_takeover_probe -> rc=0 (stdout 0 characters in all; stderr: (empty))` |
| `build/test-results/20261016T174502Z-fast-j8.txt` | `test_132_typed_operator_parameters.TheHelpRendersTheTypeTheExitDeclaresTest.test_every_operator_help_renders_the_type_the_exit_declares` | `the help of collapse does not render the parameter pmx_ik_fold at all`（该例 elapsed **0.003 s** ⇒ 那份读数是在 `setUpClass` 里一次读完的，比较这一步只是查表） |

**我排除掉的**（原文都在上面的读数里）：

- 不是那个算子本身：`build/mmdm.exe --help ik_takeover_probe | wc -c` = 1269；`--help collapse | grep -c pmx_ik_fold` = 2。
- 不是负载下的截断：**96 次** `--help`（4 个算子 × 24，16 路并发 + 8 个 CPU 烧机）逐次哈希**全同**；24 路并发 24/24 全同。
- 不是判据那边的缓存/共享状态：`help_param_table()` 是纯函数（`tests/test_27…:227`），无缓存、无模块级可变状态。
- 不是环境串味：每个块是**独立进程**，跑档位设的 `MMDM_EXE`（`tests/run_all.py:662`）指的就是本树那份 `build/mmdm.exe`；`test_71` 改的那个 `MMDM_EXE` 只在它自己那个块里。
- 不是二进制被重链：两条读数前后 `build/mmdm.exe` 的 mtime 都没变（14:08Z 那一份）。

⇒ **命名而不断言**：形状是「一次 `--help` 子调用回来的输出短了一截（甚至 0 字符）而 rc=0」，机制**没能复现**。处置：

1. 记在这里（含糊处），**不当成绿、也不当成产品坏**；
2. 两条判据所属的那一族要**先验证读数自己的形状**再让读数决定判决：拿到的 help 页少了该有的行 / 是空的 ⇒ 判词说「**这次读回来的 help 页短了一截**（点名算子、拿到多少字符、期望哪些行）」，而不是说「产品没渲染那个参数」；
3. **新票 14** 做第 2 条（见 `issues/14-…`）；票 12 的全量档那一趟会再多一次观测机会。