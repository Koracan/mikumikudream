# 04: test_87 声明四块，并做一次整跑前后对账

**What to build:** 把 `test_87_gui_entries`（今天快档唯一的尾巴）划成四块 —— 拒绝臂 / 照着声明真跑 / 要真窗口不留产物 / 其余 —— 每块写出理由；然后做一次快档整跑前后对账，把这次的收益落到数字上。

**Blocked by:** 01、02、03

**Status:** done（分支 `ftl04-test87-blocks`；四块已落地、两次整跑已对账；**整跑墙钟没有变**，原因与读数逐条写在下面）

- [x] 四块的声明与理由：`tests/test_87_gui_entries.py` 末尾一句 `# BLOCK-MODULE: block_partition` + 一个返回**四块**的 `block_partition()`（成员全是**方法对象引用**，没有一条手打的用例名字符串）。四条理由非空，每条都含「这些用例的产物路径不相交、不共享可变状态」这一句。父进程校验 `problems: []`：并集 = 该模块全部 **35** 条用例、两两不相交、块名非空且唯一。
- [x] 拒绝臂那条写**例外**：`refusals` 那块的理由里写清它是 425 次**彼此独立**的解析期拒绝 = 单次不可再分的固定成本（来源：每次 ~143ms 的真进程启动），实测再拆多片对整跑墙钟零到负收益且多付 worker 开销（spec Out of Scope 记着），所以它允许超单块目标。
- [x] 快档整跑前后各一次（j=8，负载前提与结果文件路径见 Comments）：**前 180.4s / 后 181.6s** —— 与票面预估的「~168s」不同：**整跑墙钟没有变**。划块真正买到的是这个模块的**最长工作项 55.9s → 38.4s**（逐块耗时与可数的启动次数见 Comments），而整跑现在的约束项已经不是它。
- [x] 结论与收集名单不变：两侧都 **1911 passed / 0 failed / 0 errored / 0 skipped / 0 unknown**；`--list` 两侧**逐字相同**（`diff` rc=0）；逐用例点名两侧 1911 行逐条相同。
- [x] 冷启计数与预算同步：实测 **524**（= 508 + 16），写进预算表并重写了理由（那 16 的来历逐条写进理由 —— **不是**票面预估的「每个块自己的 setup 重复」）。两次整跑与两次单模块都没有 `[OVER-BUDGET]`。
- [x] 反证（两条都**先红并点名**，原始输出见 Comments）：摘空一块的理由 ⇒ 点名 `block 'declared-runs'`；把一条用例从所有块里漏掉 ⇒ 点名 `no block holds test_87_gui_entries.TheOldFormsKeepWorkingTest.test_the_short_spellings_still_run`。
- [x] 票面记两件事（见 Comments 末尾「两条工具事实」）：`--pattern "test_87*.py"` 把并发夹到**块数**（未声明的模块是 1，本模块声明四块 ⇒ 4），所以量墙钟仍然必须整跑；同一 checkout 跑两份整跑会互踩 scratch（票 05 的由来）。

## 为什么

机制本身不产生收益：收益全在"票 01 把那两笔白等削掉之后，票 03 让这个模块不再一个人占着整台机器"这句话上 —— 那句话只有整跑能证。避开的两条已知的错路也记在票面：把拒绝臂拆成多片（更慢）、把这四条命令的产物路径做成共享（会互踩）。

## Comments

### 实现（分支 `ftl04-test87-blocks`；文件：`tests/test_87_gui_entries.py`、`tests/run_all.py`（只改预算表里 `test_87_gui_entries` 那一笔的数字与理由））

* **声明形状**：文件末尾一句 `# BLOCK-MODULE: block_partition` + 一个模块层 `block_partition()` 返回
  `block(短名, 理由, 方法对象…)` 的元组；`block()` 由 runner 导出（模块写 `from run_all import block`）。
  成员全是 `类名.方法名` 的方法对象引用 —— 改名 / 删用例会在声明这一处当场炸（父进程点名
  `does not resolve`），不是静默腐烂。**没有手打的用例名字符串**。
* **四块**（并集 = 全部 35 条，父进程校验 `problems: []`）：

  | 块名 | 用例数 | 这一块是什么 |
  |---|---:|---|
  | `refusals` | 1 | 425 次解析期拒绝（那条**例外**） |
  | `declared-runs` | 1 | 照着声明真跑（票 02 之后剩下的那 13 个入口） |
  | `real-window-no-products` | 1 | 要真窗口不留产物（`EXPECTED_RUN_EXIT` 那张分工表） |
  | `everything-else` | 32 | 帮助两段式 / 可见性 / 内部入口 / 新旧拼写 / 默认值 / 三条反证 / 协议注入动词 |

  三块各一条用例是**这个模块自己的形状**决定的：那三条正是 55.9s 里的大头，别的用例加起来只有十几秒，
  再切碎只会白付 worker 开销。
* **「产物路径不相交」不是靠人记得 —— 是靠路径长成那样**：本模块原来有几条样本值是**写死的**产物
  路径（`declared-graph.ikgraph` / `declared-session.project.json` / `declared-session.vmd` /
  `declared-graph-echo.ikgraph`），而 `test_the_declared_parameters_really_run_the_entry`（块 2）与
  `test_each_internal_entry_still_runs_and_refuses_what_it_does_not_declare`（块 4）都会写它们 ——
  **两块写同一条路径就是 spec 记着的那个反例（会互踩）**。所以改成：每个**吃文件的**样本值按
  **吃它的那条用例的 tag** 取一份（`FILE_SAMPLE_PARAMS` + `sample_value(param, tag)`，tag 就是
  `internal-<入口>` / `declared-run-<入口>` / `real-window-<入口>` / `real-window-param-<入口>-<参数>`，
  产物路径也从同一串 tag 长出来）。资产夹具（`model` / `motion` / `camera`）与「不是文件」的那几项
  原样共用 —— 它们是只读输入，两块读同一个文件不构成互踩。**没有删任何断言、没有放宽任何容差。**
* **`setUpModule` 跟着改**：原来它在模块层造**一份**共享的约束图（四个进程并行 `rm` + 写同一条路径
  = 又一个互踩点）。现在它只 `os.makedirs`，造图由 `derived_graph_for(tag)` 在**真正要吃它的那条
  命令行**上按 tag 触发、一个进程里造一次。副作用：约束图从 1 份变成 3 份（tag 各一份），都是
  `mmdm.exe`（**不是**窗口二进制，所以不进冷启账）。

### 实测读数（两棵树，同一台机器，同一前提）

负载前提（写进两次整跑的环境）：
`MMDM_TEST_LOAD="14 logical cores, j=8; nothing else of this repo running (checked: no mmdm_gui/mmdm/python test process before starting); background: clash-verge proxy + HnCloud + OfficeClickToRun services"`。
两次整跑都先 `mise run build`（`[OK] …/build/mmdm.exe`，Qt 自动找到 `D:/Koracan/source/cpp/mikumikudream/.dsh/qt/6.11.2/msvc2022_64`），
两次都 `mise run test --no-build -j 8`（`--no-build` 是因为两次之间只动 `tests/`、不动 `src/`，二进制逐字节同一份；陈旧守卫照旧在位）。

| | 前（master = 票 01+02+03） | 后（四块落地） |
|---|---|---|
| 结果文件 | `build/test-results/20261005T203843Z-fast-j8.txt` / `.jsonl` | `build/test-results/20261005T205510Z-fast-j8.txt` / `.jsonl` |
| `[RUN]` | `[RUN] tier=fast jobs=8 elapsed=180.4s cases=1911 pass=1911 fail=0 error=0 skip=0 unknown=0` | `[RUN] tier=fast jobs=8 elapsed=181.6s cases=1911 pass=1911 fail=0 error=0 skip=0 unknown=0` |
| 该模块 `[MODULE]` | `[MODULE] module=test_87_gui_entries cases=35 blocks=1 window_cold_starts=508 window_cold_start_budget=510` | `[MODULE] module=test_87_gui_entries cases=35 blocks=4 window_cold_starts=524 window_cold_start_budget=524` |
| 该模块最长工作项 | **55.9s**（一块） | **38.4s**（四块里最长的那块） |
| 逐块耗时（后） | —— | `refusals` 38.4s / `declared-runs` 10.0s / `real-window-no-products` 4.0s / `everything-else` 19.1s |
| 逐用例（后） | 拒绝臂 32.5s / 真跑 5.2s / 真窗口 1.4s | 拒绝臂 36.3s / 真跑 7.7s / 真窗口 1.8s（争用下的数） |

**后侧那四行 `[BLOCK]`（原样，来自上面那个结果文件）**：

```
[BLOCK] module=test_87_gui_entries block=refusals pid=70732 rc=0 elapsed=38.4s cases=1
[BLOCK] module=test_87_gui_entries block=declared-runs pid=64040 rc=0 elapsed=10.0s cases=1
[BLOCK] module=test_87_gui_entries block=real-window-no-products pid=54596 rc=0 elapsed=4.0s cases=1
[BLOCK] module=test_87_gui_entries block=everything-else pid=66476 rc=0 elapsed=19.1s cases=32
```

四个 pid 互不相同；`[MODULE]` 行有 `blocks=4` 且**不带** elapsed；整份文件里 `[OVER-BUDGET]` 出现 **0** 次。

单模块（`python tests/run_all.py --pattern "test_87_gui_entries.py"`）：`[RESULT] passed 35, failed 0, errored 0, skipped 0, unknown 0`，
`[RUN] tier=fast jobs=4 elapsed=30.0s …`（结果文件 `20261005T205943Z-fast-j8.txt`，四行 `[BLOCK]` 的 pid 是 61476 / 68588 / 53952 / 19628）。
**结论与收集名单不变**：两侧 `--list` 逐字相同（`diff build/ftl04-evidence/list-before.txt list-after.txt` rc=0，
都是 1911 cases / 122 modules）；逐用例点名两侧各 1911 行、逐条相同、全是 `pass`。

### 墙钟为什么没动（这一条是本票最重要的结论，如实记）

* **180.4s → 181.6s（+1.2s，在两次整跑自身的抖动范围内）。整跑墙钟没有买到。**
* 原因不是「块没生效」（四行 `[BLOCK]` 在、四块并发、`-j 8` 下真的同时在跑），而是**票面预估的前提已经过期**：
  spec 估的 ~168s 是从 282s 那次基线算的，而**票 01 与票 02 已经各自把这 170.2s 削掉了大半**。
  削完之后 `test_87` 不再是整跑的尾巴 —— 两侧的最长工作项排序（从 JSONL 的逐块耗时读出来）：

  | 前：工作项 | 后：工作项 |
  |---|---|---|
  | `test_run_all_blocks` **67.7s** | `test_01_python_home` **74.3s** |
  | `test_01_python_home` **65.0s** | `test_run_all_blocks` **60.2s** |
  | `test_79_physics_long_range` 57.8s | `test_79_physics_long_range` 59.4s |
  | `test_87_gui_entries` 55.9s | `test_87_gui_entries` **38.4s（不再是第四名）** |

  整跑的总工作量：前 1100.2s / 后 1127.5s，8 个工位的打包地板 137.5s / 140.9s —— 两次都离地板 ~40s，
  也就是说**现在的约束是那几个 60-75s 的大模块 + 打包效率**，不是 `test_87`。
  （后侧总工作量 +27.3s 里，16 次多付的窗口启动按 ~143ms 只值 ~2.3s，其余是争用噪声；单模块无争用时四块
  的冷启合计仍精确是 524，与整跑读数一致。）
* **按纪律，划块的收益只用可数的东西说**：这个模块的最长工作项 **55.9s → 38.4s**，它不再能与
  `test_79` / `test_02_vendor_verify` 争「谁是新尾巴」；四块各自的启动次数 425 / 13 / 2 / 84（合计 524），
  逐块耗时 38.4 / 10.0 / 4.0 / 19.1s。**下一步的整跑收益在 `test_01_python_home` 与 `test_run_all_blocks` 那一侧，
  不在这里** —— 这条留给 tech lead 排 05/06。

### 冷启 508 → 524 的来历（逐条，不是「setup 重复」）

票面预估那笔「加上每个块自己的 setup 重复」**不是**这 +16 的来源：每个块的 `setUpModule` 只
`os.makedirs`，`setUpClass` 里也不起窗口 ⇒ **setup 重复对窗口冷启账的贡献是 0**。真来源是
**「逐字一样的命令只起一次窗口」那本记忆账是按进程记的**（`test_13_gui_shell.SAME_COMMAND`），而四块是四个进程。
实测（throwaway 探针，把每一条窗口启动的 argv 记下来）：

* 一个进程跑整个模块：**508**（与整跑里 `[MODULE]` 那一行逐字相同 —— 两把尺子对上了）；
* 四个进程各跑自己那块：`refusals` 425 + `declared-runs` 13 + `real-window-no-products` 2 + `everything-else` 84 = **524**；
* 两个集合里**逐字相同的命令行有 17 条**（`version` / `self_test` / `smoke_test` / `rhi_probe --backend d3d11`
  这 4 条被「真跑」与「其余」各起一次；12 条 `--no_such_parameter 1` / `--another-one 1` 被「拒绝臂」与
  「内部入口仍可调用」各起一次；第 17 条 `window_probe --op … --profile stable` 带着 `--op`，
  **本来就进不了记忆**，所以拆开不多付）⇒ 多付 **17 − 1 = 16**。

于是预算表那一笔改成 **524**，理由写清了「508 从哪来 / +16 从哪来 / 每块各多少次」。
（反证：**超预算会怎样**，本轮被动见过一次 —— 改完模块还没改预算时那次跑就是
`[UNKNOWN] test_87_gui_entries (whole module): test_87_gui_entries started 524 windows (budget 510) => this module's verdict is void`，
35 条全记 unknown；把预算改成 524 之后同一棵树转绿。）

### 反证（两条：先红 → 修好 → 转绿，原始输出）

取法：备份 `tests/test_87_gui_entries.py` → 只改声明那一处 → 跑 → 原样还原（脚本末尾打印 `restored == pristine: True`）。
两条都先红并点名，红在**结论**上（整片作废、35 条 unknown），而**用例照跑一条不少**（声明坏了 = 照旧整块跑）。

**(1) 把 `declared-runs` 那块的理由摘空** ⇒ 点名**那一块**：

```
[UNKNOWN] test_87_gui_entries (whole module): test_87_gui_entries: block 'declared-runs': its reason is empty (every block has to say why its cases may overlap: their product paths do not intersect and they share no mutable state)
[UNDECLARED] 35 cases unknown in this module: its block declaration is not usable
[UNDECLARED]   test_87_gui_entries: block 'declared-runs': its reason is empty (every block has to say why its cases may overlap: their product paths do not intersect and they share no mutable state)
[UNDECLARED]   it ran as ONE block, exactly like a module that declares nothing; the verdict is void, not the run
[RUN] tier=fast jobs=1 elapsed=48.8s cases=35 pass=0 fail=0 error=0 skip=0 unknown=35
```

**(2) 把一条用例（`TheOldFormsKeepWorkingTest.test_the_short_spellings_still_run`）从所有块里漏掉** ⇒ 点名**那一条**：

```
[UNKNOWN] test_87_gui_entries (whole module): test_87_gui_entries: no block holds test_87_gui_entries.TheOldFormsKeepWorkingTest.test_the_short_spellings_still_run (the declared partition is not the complete one: every case has to be in exactly one block)
[UNDECLARED] 35 cases unknown in this module: its block declaration is not usable
[UNDECLARED]   test_87_gui_entries: no block holds test_87_gui_entries.TheOldFormsKeepWorkingTest.test_the_short_spellings_still_run (the declared partition is not the complete one: every case has to be in exactly one block)
[UNDECLARED]   it ran as ONE block, exactly like a module that declares nothing; the verdict is void, not the run
[RUN] tier=fast jobs=1 elapsed=48.5s cases=35 pass=0 fail=0 error=0 skip=0 unknown=35
```

还原后转绿：`[RESULT] passed 35, failed 0, errored 0, skipped 0, unknown 0`（`20261005T205943Z-fast-j8.txt`）。
★ 顺带：**两条坏法下 `window_cold_starts` 回到 508**（整块跑 = 一个进程 = 一本记忆账），这是第 524 那节
的第二个独立读数。

### 途中撞到的三件事（前两件登记给 tech lead，第三件是我按契约改的）

1. **块内用例的顺序是契约的一部分（机制缺口，登记）**：runner 把「worker 交回的用例名单」与「父进程
   计划里这一块的名单」**逐字比**（`classify()` 里的 `entry["cases"] != result["planned_cases"]`，比的是
   **列表**），而 worker 那一份是 **unittest 的收集顺序**。所以一份完全正确的声明只要块内顺序与收集顺序
   不同，就会被误判成「跑错了块」，红并写 `worker N did not run the block it was supposed to`（而括号里
   「asked for … / handed back …」两个名字**一模一样**）。我这四块初版就是这么红的（`unknown 35`）。
   本轮按契约把 `everything-else` 的 32 条**按收集顺序**写（类名字母序、类内方法名字母序），并在声明里
   写明为什么；但这条耦合（顺序 = unittest 的排序）**没写进 ADR-0027 / 测试准则**，且判定侧把它当成
   「跑错块」的证据。**建议 tech lead 把它当成 03 的一个缺口**：要么比集合（顺序无关），要么把「块内顺序
   必须与收集顺序一致」写进契约并在规划阶段就判它。`run_all.py` 是 03/05 的地盘，本票一行没动。
2. **`--pattern` 的并发夹子现在数的是块，那句自报还写着 modules（登记）**：`actual_jobs = min(jobs, len(items))`，
   `items` 是**计划项 = 块**。所以 `--pattern "test_87*.py"` 现在给的是 `jobs=4` 而不是 1：
   `[INFO] tier=fast jobs=4 (asked for 8, there are only 4 modules) pattern=test_87*.py elapsed=31.5s` ——
   一个模块、四个块，括号里那句「there are only 4 modules」数错了对象。**建议 tech lead 把那句自报改成
   「items / blocks」**（纯措辞，但它会误导人读「pattern 会把并发降到 1」这条结论）。
3. **按进程记的那本冷启记忆账，是划块的**真实**代价（已写进预算理由）**：不是 setup 重复，是四本
   记忆账。拆得越细、跨块相同的命令行越多，这个数涨得越快 —— 它仍然是刹车（涨过预算整模块作废），
   只是落点与票面原先的猜测不同。

### 两条工具事实（票面要求记的那两条）

1. **`--pattern "test_87*.py"` 不给墙钟**：它把并发夹到**计划项个数**，本模块声明四块 ⇒ `jobs=4`（未声明的
   模块仍然是 1）。四块并发时那次整跑的读数（38.4s 那一块）是 8 个工位在跑别的模块的**争用**下的数；
   **量墙钟必须整跑**（本票的墙钟结论就是这么量的）。单模块 pattern run 只给形状与逐块的可数读数。
2. **同一 checkout 跑两份整跑会互踩 `build/test-tmp/<module>/`**（票 05 的由来）：第二次会把第一次的产物
   删掉 ⇒ 一条判据判红、该模块冷启计数从 510 变 509。本轮所有整跑都是串起来的（同一 checkout 里前后脚跑，
   不重叠），跨 worktree 不受影响（各自的 build 目录）。

### 没做的 / 边界

* `tests/run_all.py` 只改了 `WINDOW_COLD_START_BUDGETS` 里 `test_87_gui_entries` 那一笔的**数字与理由**，
  别的行一字未动；`src/**`、`docs/**`、`mise-tasks/**`、别的票文件、别的测试模块一律没碰。
* **没有动 `-j` 的默认值、没有 skip、没有删断言、没有放宽容差**：两侧 1911 条全 `pass`，0 skip。
* **没有改 runner 的任何一行**，包括上面登记的那两个缺口 —— 那是 03/05 的地盘。
* 没量全量档（本 spec 不声称也不测量它）；没做「每块都不超过某个秒数」的普查（spec Out of Scope）。
* 四块的划分是按这个模块自己的形状定的，没有为了好看把秒级用例单独划块（那正是 spec 说「更差」的做法）。
