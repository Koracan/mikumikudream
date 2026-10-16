# 06: 调用点跟随

**What to build:** 30+ 个判据模块跟着改：删掉读答案的时长与子进程的时长；那一批「必须在 X 秒内」改成**等事件**（等那条答案到、等那条取消真的生效、等产物完整）；判据**自己掐表**的地板改成读产品自报的计数。

**Blocked by:** 05

**Status:** landed（48877874）

- [ ] 全仓判据模块里不再有待时长的调用，也不再有 `sleep`。
- [ ] 那批上界每一条的改写都写清「它现在等的是哪个事件」；覆盖不因此变薄（写清留下什么证明同一条性质）。
- [ ] 留下的地板一律读**产品自报**（判据自己不再掐表）。
- [ ] 每一条改写带会红的反证；快档与自检档照着跑绿（全量档按档位纪律另排一次）。

### 集成时补的射程（2026-10-16，lead 加）

- [ ] **`tests/run_all_collect.py` 里描述已删臂的冷启理由串**：`test_92_kill_and_the_control_class`、`test_92_window_follows_the_port`（「a sleeping script, and an export that pumps the nested event loop」）、`test_136_the_host_lives_once_per_data_root` 那一段 —— 票 08 把那些臂按构造改写了，理由串要跟着改成**今天**的臂（先读模块自己的臂名，别照抄我这行）。这些串只挂在冷启预算的数字旁边，不影响判决，但它们是一份**在撒谎的现场描述**。
- [ ] **票 08 报上来的残留时长型形状**：`tests/test_92_kill_and_the_control_class.py` 的 `STATUS_WITHIN_SECONDS` / `kill_seconds` 与那条长跑臂、`tests/test_92_limits_and_preferences.py` 的几处 `sleep`/deadline、`tests/test_92_window_follows_the_port.py` 空闲臂的 `time.sleep(0.6)` 与 modal 耗时下界、`tests/test_92_control_port.py` 的 `time.sleep(0.2)`、`tests/test_97_mcp_skeleton.py` 的 `run_bash_shim(timeout=300)` 与 StubPort 延迟。真属于「共用资源」的那几条按票 09 处理，其余按本票口径改。
- [ ] **票 10 报上来的**：`tests/test_122_the_beat_clock_keeps_its_schedule.py` 里剩下的取时间处（`asked()` 的 `perf_counter`、`setUpClass` 那条 5 s 暖机 deadline + `time.sleep(0.1)`、`machine_state()` 的 `timeout=300`）；`benchmarks/` 那八处 `read_timeout` 是**票 05 漂移的调用点**（票 10 顺手删了，往后这类扫面要含 `benchmarks/`）。
## tech lead 复核与收账（第一笔 landed；后续一笔在飞）

**Status: landed（第一笔）** —— main 上一笔 `c99d8102`（142 个文件、+954/−853）。**后续一笔在飞**：`test_114` 与 `test_70` 的转换（票面的第一条勾选框是**全仓**性质，所以归本票、不另开票）。

- **我独立复核的**：
  1. **残余扫描**（我自己跑的）：判据那一半（跳过 `run_all*` / `test_run_all_*` / `test_readings_report`）里还剩 6 个文件带 `timeout=` / `read_timeout=` / `time.sleep` —— 逐处看过去：`test_92_kill:434,485`、`test_97:253`、`test_98:257`、`test_122:14,490` 全是**散文**（注释里提到「以前这里是 …」）；`test_122:226` 是发给产品跑的**载荷脚本**；真正剩下的代码只有 `test_114`（8 处）与 `test_70`（2 处）—— 与它自报的未完成清单**逐条对上，没有偷偷变薄**。
  2. **没有把时钟换个形状带回来**：diff 里新增的 `while True` 只有两处 —— 一处在 `SPIN_SCRIPT`（发给产品跑的夹具脚本，它就该自旋）、一处在 `burst_once` 的 `while True: sock.recv(...)`（那正是「等答案读干」这个事件本身）。新增行里没有 `for attempt` / `retry` / `backoff` / `deadline` / `perf_counter`（唯一一处 `perf_counter` 是 `test_122` 那条具名豁免）。
  3. **合并后的整档读数（我跑的）**：自检档 `330/0/0/0/0`（`build/test-results/20261016T165008Z-self-test-j8.txt`）+ 快档 `2778/0/0/0/0`（`build/test-results/20261016T165507Z-fast-j8.txt`）—— 142 个文件、451 处超时改动全在盘上，两个档位各一遍全绿。这也是对那次 `git checkout --` 事故的独立复核：若重贴丢了 hunk，这两个模块在快档里会露出来。
- **我拍的**：
  1. **`test_122` 的 `asked()` 豁免：认**（详见下面记进票 11 的那条）。理由：方向说清了而且是真的 —— 机器越忙采样间隔越长 ⇒ 算出来的**拍/秒更小** ⇒ 它只可能**漏**掉一次连发，不可能凭空造一个。同时记下它的代价：一条负载下会漏的判据比一条不会漏的弱，那是**分辨率上限**，必须写在人看得见的地方（它写了）；要退休它得让产品报一条绝对时间线，那是产品侧另开一票。
  2. **`test_136` 那条理由串**：我的 dispatch 点错了 —— 那个模块买不到窗口、本来就不进预算表。它按「找不到就不编」处理了，对。
  3. **`git checkout --` 事故**：它主动报备、按同一批 old/new 重贴、重跑 76/0，我又用整档复核过。**报备是对的**（藏着才是问题）；教训记在这里：回滚注入用 `git stash` 或先把文件拷一份，不要 `checkout --`。
- **清点表留档**：它 `.dsh/recon06/` 下那两份表（451 处逐文件行号 + 分类表）我挪进了 `census/call-site-sweep-06.md`（253 行）—— `.dsh/` 会被 `mise run clean` 清掉，而票 11 与 ADR 都要读它。
- **还差的**：①`test_114`（24 处 `time.*` + 8 处 `time.sleep`，四个括号的跨度都是判据自己的墙钟）与 `test_70`（全量档：`read_back()` 的重试、探针 `POLL_INTERVAL`、`watcher.samples > 200` 地板）—— 后续一笔；②13 个全量档专属模块只做了 Class 1，它们的 Class 2–4 站点在清点表的余项里，全量档由我在收尾（票 12）跑一遍。
### 后续那一笔（landed）

**`48877874`**（rebase 到 `09dd8af9` 后快进；冲突只有 census 那份文件一处，取它那份 —— 它是**超集**，把 451 处逐文件行号写成了一张表，我那两份原始拼接被它取代）。

- **`test_114` 转换完**：四段跨度的证人全换成**窗口自己那一格 `window.event_polls`**（一格 = 产品声明的 `poll_interval_ms` = 50 ms），判据自己不掐表、不睡，两个 `perf_counter` 也删了：hidden 16 格 / grow 18 格 / export 30 格 / resume 14 格；「该走几拍」那把尺子换成**钟自己走的拍数**（`beat_count` 之差）。
  - **我为什么认这个证人**：`event_polls` 在窗口那条线程**自己的定时器**上走，节拍响不响、窗口可见不可见都不影响它（它的实测：注入的隐藏段里 4 s 内 5→83，而 `handovers`/`beat_count` 冻在 1/0）。所以「不可见却在跑」的实现**改不了跨度**，只能让 `handovers`/相位在这 16 格里动 —— 而那正是判据要红的理由。它自己写第一版时拿 `handovers` 当「又可见了」的证人，被「按需读一次读数也会顶它」坑了 5 条红，改掉了。
  - 两条**器械前提**判据（跨度必须落在注入窗口里、那条注入了的窗口真的显示回来过）红了都点名**前提**：`… the instrument's own premise, not the product's behaviour`。
- **`test_70` 取具名余项**（不做代理）：`read_back()` 的重试与 `watcher.samples > 200` 都只能靠**产品自报**（正在写哪条路径 / 提交是哪个事件 / 摘要 / 进度事件计数）才写得诚实 ⇒ **我开了票 13**（`issues/13-test-70-needs-the-product-to-say-it.md`，`Blocked by: 06`）并已派出去。它今天**会因负载而红**（那 200 是判据自己睡了几个 10 ms 数出来的），所以这一处必须在收尾的全量档之前收掉。
- **集成读数（landed 的 main 上，我跑的）**：自检档 `330/0/0/0/0`（`build/test-results/20261016T170135Z-self-test-j8.txt`）+ 快档 `2780/0/0/0/0`（`build/test-results/20261016T170635Z-fast-j8.txt`，比上一趟多 2 条 —— `test_114` 那两条器械前提判据）。