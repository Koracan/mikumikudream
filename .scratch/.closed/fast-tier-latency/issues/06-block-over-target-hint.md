# 06: PERF 通道与它的第一个生产者：超目标的块

**What to build:** 结果文件里有一条**能 grep 的 PERF 通道**（`[PERF] ` 开头的行，非致命、永不计较）；**第一个生产者**是"这个块超过了目标时长"。stdout **不打印明细，但打印数量**。PERF 不改退出码、不改判决、不改冷启预算。

**Blocked by:** None（票 03 已合入；本票加一条行种类 + 一个头部键 + 一个 stdout 计数 + 判据）

**Status:** done（PERF 通道与它的第一个生产者"超目标的块"落地：明细在结果文件一行、stdout 只报数量、它进不了任何判决）

- [x] 结果文件：每个超目标的块一行 `[PERF] …`，自带足够上下文（模块 / 块名 / 本块耗时 / 目标值），一行就能定位 ⇒ **实测**：正控那次假仓库的结果文件里是
  `[PERF] module=test_aaa_slow block=whole-module elapsed=0.7s target=0.1s rc=0 cases=1 (a hint, not a verdict)`
  —— 模块 / 块名 / 本块耗时 / 生效目标四样都在一行上，判据里那条正则少一格就匹配不上。**它落在自己模块那一段里、紧跟自己那块 `[BLOCK]` 行之后**（那一行说"花了多久"，这一行说"超了没有"）。
- [x] **stdout 打印数量、不打印明细**：数量折进**既有的 `[INFO]` 行**（`… perf=N`），**不新增行**（判据钉着"除汇总行外只允许 `[FAIL] ` / `[ERROR] ` / `[UNKNOWN] `"）。注意 `[INFO]` 有**两个变体**（正常那条与"请求的并发比实际工作项多"那条），两个都要带上这个后缀 —— 既有的断言是子串式的，漏一个不会被判据抓到，只能靠这条验收项 ⇒ **实测**：正控 stdout 的头一行就是 `[INFO] tier=fast jobs=1 pattern=test_*.py elapsed=0.7s perf=1`，**没有新增行**（`[PERF]` 一个字都不上 stdout）；两个变体各被一条判据钉住（`BothInfoVariantsCarryTheCountTest`，每个变体先自证"这一行确实是那个变体"，免得这一条变成空转）。前置阶段失败那次短路的 `[INFO]` 也带同一个后缀（`perf=0`）。
- [x] **`[RESULT]` 行一个字都不改**：它必须与并行度无关（`-j 1` 与 `-j N` 的结果行逐字相同那条判据钉着），而 PERF 的条数随负载浮动 ⇒ 计数不能进 `[RESULT]`，只能进 `[INFO]`（那一行本来就带 `jobs=`，属于运行元数据） ⇒ **实测**：[RESULT] 那行只读不改。判据 `test_a_perf_row_is_a_hint_and_touches_no_verdict` 断言出 PERF 的那次与不出 PERF 的那次这一行**逐字相同**，且里面没有 `perf` 字样。
- [x] 目标时长是 runner 里一个**具名常量**；**生效值**回显在结果文件头（头部键判据是存在性检查，加键不破坏它） ⇒ **实测**：`run_all.PERF_TARGET_SECONDS = 30.0` 与 `run_all.PERF_TARGET_ENV = "MMDM_TEST_PERF_TARGET"`（与 `WORKER_TIMEOUT_ENV` 同族）；头部键 `perf-target` 回显**生效值**：默认那次 `perf-target = 30s`，被口子改过的那次 `perf-target = 0.1s (overridden by $MMDM_TEST_PERF_TARGET)`。写坏的值（空串 / 非数 / 0 / 负）回落到常量，有判据钉着。
- [x] 机器可读那份对称：JSONL 新增 `kind:"perf"` 记录，并把"记录种类集合"那条判据同步（它今天钉的是精确集合） ⇒ **实测**：JSONL 那条是 `{"kind": "perf", "module": …, "block": …, "elapsed": 0.681…, "target": 0.1, "rc": 0, "cases": 1}`；人读那份与它由**同一个记录器**的同一次 `record_perf()` 渲染，判据逐字段比对（文本行把耗时取整到 0.1s，JSONL 留真数，所以两个数按 0.05s 容差比）。"记录种类集合"那条判据已同步：它把这一次运行的目标压到 1ms，于是**精确**集合 = header / run / stage / module / block / **perf** / case —— 拼错一个 kind 就红。
- [x] `[PERF] ` 行进"并行度不计较"的名单：归一化时与 `[BLOCK] ` / `[STAGE] ` 同等待遇（它的**有无**随负载浮动），并写上为什么 ⇒ **实测**：`run_all_harness.normalise()` 的剔除条件里加了 `line.startswith("[PERF] ")`，理由写在它自己的 docstring 里：**有无随负载浮动**（离目标只有几毫秒的块，一次有一次没有，那不是结论变了）。
- [x] 它是提示：整跑退出码不变、判决不变、冷启预算不变；**不给任何模块开静音口子**（已知例外照旧出 PERF，理由写在块的声明里） ⇒ **实测**：`perf_rows()` 的返回值只喂给记录器与 stdout 计数，**不进** `summarise()`、不进 `counts`、不进 `whole_run()` 的退出码分支。判据钉住 rc=0 与五个计数原样（冷启超预算是记 unknown，所以"判决没动"在那一格上读得到）。没有静音口子：崩了 / 超时 / 未判定的块照它们真的那笔耗时算，已知例外也照样出这一行。
- [x] 正控：假仓库里一个块睡过目标 ⇒ `[PERF] ` 行出现、`[INFO]` 的计数为 1、rc=0、判决全绿 ⇒ **实测**（`$MMDM_TEST_PERF_TARGET=0.1`，假模块一条用例睡 0.5s）：rc=0、`[PERF]` 一行、`perf=1`、`passed 1, failed 0, errored 0, skipped 0, unknown 0`。原始输出见下面 Comments。
- [x] 反证 ①：把块睡短（或把目标调大）⇒ `[PERF] ` 行**不**出现、计数为 0（证明它不是恒亮） ⇒ **实测**：同一份模块源码、同一条命令行，目标放回默认（30s）⇒ 文件里 `[PERF]` 行 **0 条**、`perf=0`、rc=0、判决不变。两边的原始输出都贴在 Comments。
- [x] 反证 ②：把 PERF 接到判决上（有 PERF 就判红 / 或把计数塞进 `[RESULT]`）⇒ 正控与"并行度不进结论"两条必须红 ⇒ **实测**：两种接法都跑了 —— (a) 有 PERF 就 `counts["unknown"] += 1`：8 条判据红 **5** 条（正控 rc 0 → 1）；(b) 把计数塞进 `[RESULT]`：正控那条与"结论不随浮动变"那条红。**诚实的缺口**：既有那条 `-j 1` vs `-j N` 判据（tests/test_run_all_parallel.py）在这两种接法下**都还是绿的** —— 它那份夹具的块都是 0.4s 级，默认目标下两臂都是 0 条，计数在两臂里相同。所以"并行度不进结论"那一半我是用**负载差**（一次出、一次不出）造出来的对照钉的，见 Comments。
- [x] 反证 ③：把 `[PERF] ` 行从归一化名单里去掉 ⇒ 用负载差异造出的两次运行对比必须红（证明这条豁免是承重的，不是顺手加的） ⇒ **实测**：把那一项从 normalise() 里去掉 ⇒ `TheConclusionDoesNotDependOnItTest` 红（归一化后两份文件差一条 `[PERF]` 行）；恢复后转绿。同样诚实地记一句：既有那条 `-j` 判据在这次突变下**仍是绿的**（它那两臂都没出 PERF），因为它比的是并行度，不是负载。
- [x] 判据落在**快档**、代价在秒级：测试用 runner 自己的目标覆盖口子（与 `MMDM_TEST_WORKER_TIMEOUT` 同类）把目标调到 0.1s，**不许**为了测它真睡 30 秒 ⇒ **实测**：新判据 `tests/test_run_all_perf.py` 共 8 条、**7.0s 墙钟**（4 份假仓库整跑，每份一秒级），没有一条真睡 30 秒（最长的一处睡 0.5s）。
- [x] 目标值与选它的依据写进票面；docs 只加一句"块有目标时长、超了在结果文件里出 PERF、stdout 只报数量、它是提示不是判据"，**不写秒数** ⇒ **实测**：docs/agents/test-disciplines.md §2 只加了**一句**（块那条清单里），含"提示不是判据 / 明细在结果文件 / stdout 只报数量 / 计数不进 `[RESULT]`"，**没有秒数**；秒数落在票面与结果文件头。
- [x] 票面记实测分布与选值理由（见下） ⇒ **实测**：目标取 **30s**（票面推荐的数），复核过的分布见 Comments（自己重算了一遍：快档 125 块 ≥20s 11 条 / ≥30s 4 条 / ≥60s 1 条；全量 147 块 31 / 23 / 12，与票面那张表逐格相同）。

## 为什么这一票存在（补一个漏掉的交付）

粒度政策当初定了三件：块的定义、块的理由、以及"数字不进 docs"。**"超了给个提示"这一件在 spec 里被漏掉了**：它本来在第 1 轮的对齐里（"写新测试时估不准耗时，跑一遍就能确认"），落 spec 时被并进"不做阈值判据"那一句里，于是没有任何票负责它。本票补上，并且把**提示与判据的边界**写死。

## 为什么叫 PERF 而不是 WARN

`[WARN]` 在本仓**已经是一个承重的词**：它是产品自己铺开的"点名但不致命"通道，30 多处判据在读它（物理没推进、回退到内建默认、静默开关、测试注入、夹具通道纪律……）。runner 自己也在 stderr 上用同一个名字打那条最要紧的启动期警示：**"二进制陈旧 ⇒ 下面的判决不是当前源码的判决"**（`tests/test_run_all_stale_guard.py` 正断言它）。

把一条**随负载浮动、永远不参与判决**的性能提示塞进这个名字里，会污染一个正在承重的词；而且它天生"名不副实"——它进不了 `[RESULT]`，因为那行必须与并行度逐字相同。

所以：**PERF 只装与判定无关的性能提示**（随负载浮动、永不计较、可以被归一化整行剔除）；**WARN 这个名字留着**，给将来真该进汇总的那一类非致命通知 —— 第一个候选就是上面那条"二进制陈旧"（本票不做，只是把名字留出来）。

## 通道的形状（为什么是这三条约束）

1. **stdout 关着**：判据要求除汇总行（`[INFO] ` / `[RESULT] ` / `[FILE] `）外只允许 `[FAIL] ` / `[ERROR] ` / `[UNKNOWN] ` 行 ⇒ 明细不能上 stdout，数量只能**折进既有行**。
2. **`[RESULT]` 不能碰**：`-j 1` 与 `-j N` 的汇总行必须逐字相同（既有判据）；PERF 条数随负载浮动 ⇒ 计数进 `[INFO]`（它本来就随 `jobs=` 变，不参与那条比较）。
3. **`[PERF] ` 行必须能被归一化剔除**：它的**有无**取决于负载（阈值附近的块会在两种并行度下一次超一次不超）。既有做法是 `[BLOCK] ` / `[STAGE] ` 整行剔除，PERF 同等对待，并在归一化那里写明理由（反证 ③ 钉住这条豁免是承重的）。

命名沿革：本票初稿把这条通道写作 `[WARN]`，后按"WARN 留给影响判决可信度的非致命通知、PERF 只装性能提示"的分工改名。**要改回 WARN 之前先读这一节。**

## 这个数怎么选（合并后的实测，数字只进票面）

| 阈值 | 快档 125 块里 | 全量 147 块里 |
|---|---:|---:|
| ≥ 20s | 11 | 31 |
| ≥ 30s | **4** | 23 |
| ≥ 60s | 1 | 12 |

快档那 4 块是：`test_01_python_home` 72.9s、`test_79_physics_long_range` 57.8s、`test_02_vendor_verify` 38.4s、`test_87_gui_entries/refusals` 37.0s —— 正好是当前最大的四个工作项，其中前两个就是尾巴候选。

**推荐 30s**：快档点成 4 行真信号；20s 会点 11 行。全量档的 23 行不算噪声（逐帧导出族本来就是已知重块，而且 PERF 只是多几行、不影响任何判决）。这个数只是提示门槛，改动代价是一个常量加本票的理由；你倾向 20s 的话改一行即可。

## Comments

### 交付形状（就是票面那三条约束的实现）

| 东西 | 落在哪 |
|---|---|
| 具名常量 + 覆盖口子 | `run_all.PERF_TARGET_SECONDS = 30.0` / `run_all.PERF_TARGET_ENV = "MMDM_TEST_PERF_TARGET"`（与 `MMDM_TEST_WORKER_TIMEOUT` 同族），生效值由 `perf_target()` 算、由 `perf_target_text()` 回显 |
| 头部键 | `perf-target = <生效值>`，被口子改过时值后面写着 `(overridden by $MMDM_TEST_PERF_TARGET)` |
| 明细 | `[PERF] module=… block=… elapsed=… target=… rc=… cases=… (a hint, not a verdict)`，紧跟该块自己的 `[BLOCK]` 行；JSONL 里是 `kind:"perf"`，同一个记录器 `record_perf()` 的两种渲染 |
| 数量 | 只折进既有的 `[INFO]` 行尾（`… elapsed=0.7s perf=1`），**两个变体都带**；`[RESULT]` 一个字都没改 |
| 归一化豁免 | `run_all_harness.normalise()` 里 `[PERF] ` 与 `[BLOCK] ` / `[STAGE] ` 同等剔除，理由写在它的 docstring 里 |
| 判据 | 新增 `tests/test_run_all_perf.py`（8 条，7.0s）；有意同步：`tests/test_run_all_result_file.py` 的「记录种类集合」精确集合加 `perf`（并把那次运行的目标压到 1ms，让新种类真的出现过）；`tests/test_run_all_parallel.py` **没有**要改的判据 —— 它钉的东西逐字没动（见下面「诚实的缺口」） |

判据怎么用那个口子：`$MMDM_TEST_PERF_TARGET`（不是 `--pattern`，不是别的口子）。写坏的值（空串 / 非数 / 0 / 负）回落到常量，有一条判据钉着 —— 提示门槛坏掉不许把整跑带崩，也不许悄悄变成「永不超」。

### 目标值：取 30s，我复核过的依据

票面那张分布表我**自己重算了一遍**（不在本工作树上跑整跑 —— 另一张票正在并行取墙钟，跑整跑会互相污染；改成直接读主检出 `build/test-results/` 里已经落下的结果文件，逐条 `[BLOCK]` 的 elapsed 统计）：

| 阈值 | 快档 `-j8`（`20261005T220812Z`，125 块） | 全量 `-j8`（`20261005T220524Z`，147 块） |
|---|---:|---:|
| ≥ 20s | 11 | 31 |
| ≥ 30s | **4** | 23 |
| ≥ 60s | 1 | 12 |

与票面那张表**逐格相同**。快档 ≥30s 的 4 块是 `test_01_python_home/whole-module` 72.9s、`test_79_physics_long_range/whole-module` 57.8s、`test_02_vendor_verify/whole-module` 38.4s、`test_87_gui_entries/refusals` 37.0s —— 正好是当前最大的四个工作项，前两个就是尾巴候选。**取 30s**（票面推荐的数）：快档点成 4 行真信号，20s 会点 11 行；全量档 23 行不算噪声（逐帧导出族本来就是已知重块，而 PERF 只是多几行、不影响任何判决）。没改成别的数。

### 正控（原始输出）

`$MMDM_TEST_PERF_TARGET=0.1`，假仓库里一个块、一条用例睡 0.5s：

```
rc = 0
[INFO] tier=fast jobs=1 pattern=test_*.py elapsed=0.7s perf=1
[RESULT] passed 1, failed 0, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file); not run full tier 0 cases (run them with: mise run test --tier full); foreign build 0 cases; prestage not run (this run has no module that needs packaged artifacts)
--- result file: ...\evidence-over\build\test-results\20261006T014047Z-fast-j1.txt
perf-target = 0.1s (overridden by $MMDM_TEST_PERF_TARGET)
[RUN] tier=fast jobs=1 elapsed=0.7s cases=1 pass=1 fail=0 error=0 skip=0 unknown=0
[MODULE] module=test_aaa_slow cases=1 blocks=1 window_cold_starts=0 window_cold_start_budget=-
[BLOCK] module=test_aaa_slow block=whole-module pid=63492 rc=0 elapsed=0.7s cases=1
[PERF] module=test_aaa_slow block=whole-module elapsed=0.7s target=0.1s rc=0 cases=1 (a hint, not a verdict)
--- jsonl perf records:
{"kind": "perf", "module": "test_aaa_slow", "block": "whole-module", "elapsed": 0.681434154510498, "target": 0.1, "rc": 0, "cases": 1}
```

### 反证 ①（原始输出）

同一份模块源码、同一条命令行，目标放回默认：

```
rc = 0
[INFO] tier=fast jobs=1 pattern=test_*.py elapsed=0.7s perf=0
[RESULT] passed 1, failed 0, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file); …
--- result file: ...\evidence-under\build\test-results\20261006T014049Z-fast-j1.txt
perf-target = 30s
[RUN] tier=fast jobs=1 elapsed=0.7s cases=1 pass=1 fail=0 error=0 skip=0 unknown=0
[MODULE] module=test_aaa_slow cases=1 blocks=1 window_cold_starts=0 window_cold_start_budget=-
[BLOCK] module=test_aaa_slow block=whole-module pid=61952 rc=0 elapsed=0.7s cases=1
--- [PERF] lines in that file: 0
```

### 反证 ②（原始输出，两种接法）

(a) 把 PERF 接到判决上（在 `whole_run` 里 `if perf: counts["unknown"] += 1`）：

```
criteria rc=1
FAIL: test_the_count_survives_on_both_info_variants
FAIL: test_two_blocks_two_rows_and_a_count_of_two
FAIL: test_a_perf_row_is_a_hint_and_touches_no_verdict
FAIL: test_the_block_gets_one_row_and_stdout_only_reports_the_count
FAIL: test_two_loads_of_the_same_cases_reach_the_same_conclusion
Ran 8 tests in 7.187s
FAILED (failures=5)
（正控那条的原文：AssertionError: 1 != 0 : [INFO] tier=fast jobs=1 pattern=test_*.py elapsed=0.9s perf=1
[RESULT] passed 1, failed 0, errored 0, skipped 0, unknown 1 (…)）
--- revert 2a ---
reverted 2a
Ran 8 tests in 7.211s
OK
```

(b) 把计数塞进 `[RESULT]`：

```
=== the new PERF criteria under 2b'
rc=1
FAIL: test_a_perf_row_is_a_hint_and_touches_no_verdict
FAIL: test_two_loads_of_the_same_cases_reach_the_same_conclusion
AssertionError: '[RESULT] passed 1, … unknown 0 perf=1 …' != '[RESULT] passed 1, … unknown 0 perf=0 …'
 : the summary line must not carry anything that floats with the load
Ran 8 tests in 6.785s
FAILED (failures=2)
```

### 反证 ③（原始输出）

把 `[PERF] ` 从 `normalise()` 的剔除名单里去掉：

```
mutation 3 applied
--- the new PERF criteria under mutation 3
rc=1
FAIL: test_two_loads_of_the_same_cases_reach_the_same_conclusion
AssertionError: Lists differ: ['[RU…', '[PERF] module=test_aaa_slow block=whole-mo…(a hint, not a verdict)'] != ['[RU…', '[CASE] module=test_aaa_slow case=test_aaa_…elapsed>']
First list contains 1 additional elements.
Ran 8 tests in 7.028s
FAILED (failures=1)
--- revert ---
reverted mutation 3
Ran 8 tests in 7.146s
OK
```

### 诚实的缺口：既有那条 `-j` 判据在 ②(b) 与 ③ 下**仍是绿的**

`tests/test_run_all_parallel.py` 那条 `test_one_job_and_many_jobs_reach_the_same_conclusion` 在下面两次突变里都保持绿（两次都实测过）：

```
=== the existing -j criterion under 2b'        rc=0  Ran 11 tests in 17.794s  OK
--- the existing -j criterion under mutation 3 rc=0  Ran 11 tests in 17.603s  OK
```

原因不是它没在钉，而是它**造不出差别**：那份夹具的四个模块都是 0.4s 级，默认目标（30s）下 `-j 1` 与 `-j N` 两臂**都是 0 条** —— 计数在两臂里相同，把计数塞进 `[RESULT]` 也就不会让两行分叉；同理它的两次运行都没出 `[PERF]`，剔不剔都一样。按准则 §1.1 反证三问第 1 条（「这个改动真的会让被测的那个数变吗」），在那个夹具上它确实是空反证。

所以「并行度不进结论」这一半我另立了一条**用负载造差别**的同形判据：`TheConclusionDoesNotDependOnItTest`（同一份模块源码，一次出 `[PERF]`、一次不出，比 `result_line` 与 `normalise()` 后的整份文件）。差别来自哪里不要紧 —— 票面要的是「结论与那个会浮动的量无关」，而这条是**真能红**的那条（②(b) 与 ③ 各自把它打红，见上）。既有那条继续钉它原来钉的东西（`-j` 本身不改变判决），两者不重叠也不冲突。

### 既有判据族回归（逐个原始输出，rc 全 0）

```
########## test_run_all_result_file       rc=0 wall=19s   Ran 13 tests in 18.643s  OK
########## test_run_all_parallel          rc=0 wall=15s   Ran 11 tests in 15.284s  OK
########## test_run_all_cold_start_budget rc=0 wall=6s    Ran 9 tests in 5.012s    OK
########## test_run_all_skip_path         rc=0 wall=4s    Ran 5 tests in 3.350s    OK
########## test_run_all_prestage          rc=0 wall=3s    Ran 4 tests in 3.273s    OK
########## test_run_all_foreign_binary    rc=0 wall=5s    Ran 3 tests in 5.196s    OK
########## test_run_all_tiers             rc=0 wall=13s   Ran 8 tests in 12.455s   OK
########## test_run_all_lock              rc=0 wall=5s    Ran 4 tests in 5.295s    OK
########## test_run_all_blocks            rc=0 wall=71s   Ran 31 tests in 71.277s  OK
########## test_run_all_perf（新）         rc=0 wall=7s    Ran 8 tests in 6.878s    OK
```

### 没做的事

- **没跑整跑快档**（父代理的纪律：合入后的整合检查是他的事，另一张票正在并行取墙钟）。
- `test_87_gui_entries` / `test_01_python_home` 这两块的 PERF 行要等**整跑**才看得到（快档实测它们正是 72.9s / 57.8s 那两个尾巴候选）；本工作树里只有假仓库的读数。
- 没有给任何模块加静音口子：runner 里**没有** PERF 名单表（要静音就得往 runner 里塞名单，而 `tests/test_run_all_blocks.py` 那条「runner 不带名单表」会红）。
