# 03: 块声明与分块调度（机制）

**What to build:** 模块能用一份声明把自己的用例划成若干块（`[[用例1], [用例2, 用例3], …]`），runner 按块派发；**未声明的模块仍然是一整块，行为一字不改**。模块只声明**独立性**（哪些用例允许重叠、哪些必须同块），调度策略（何时、几个进程、怎么填满 `-j`）仍然只归 runner。结果文件按块记账，冷启预算按模块跨块求和。

**Blocked by:** None（可立即开始）

**Status:** done（机制已在假仓库夹具里端到端证明；不转换任何真实模块，票 04 做 test_87）

- [x] 声明形状：模块源码里一句结构化 marker + 一个返回**完整划分**的函数；块成员用**方法对象引用**写、由共享 helper 翻成用例名，不手打字符串名册；runner 里**不新增名单表**
- [x] 父进程校验并点名：每个引用都解析得到 / 并集 = 该模块的全部用例 / 两两不相交 / 每块理由非空 / 块名非空且唯一；任一条不满足 ⇒ 该模块记未判定
- [x] 声明函数必须**纯且廉价**（不起进程、不写文件、不依赖运行顺序）：父进程调一次、每条块的 worker 各调一次，三处逐字一致；漂移或"不纯" ⇒ 红并点名
- [x] 调度：计划项 = (模块, 块)；未声明 = 一块；块数由声明固定、**不随 `-j` 变**；块是同一个工作池里的任务 ⇒ 峰值并发仍 ≤ `-j`
- [x] worker 只跑自己那一块的用例，并自己再算一遍分块与父进程核对
- [x] 账：冷启预算按模块**跨块求和**，超预算 ⇒ 整模块记未判定（沿用今天的语义与"整片作废"的形状）
- [x] 失败粒度：崩溃 / 超时只毁掉**一个块**，块内用例逐条点名 unknown，其它块照常跑完
- [x] 结果文件：每块一行（模块 / 块名 / pid / rc / 耗时 / 用例数），**取代**今天的 `[WORKER]` 行；模块行**去掉耗时**、加上块数；`[CASE]` 仍一条用例一行；文本与 JSONL 仍由**同一个记录器**产出、字段对称
- [x] 既有判据同步（有意改动，逐条点名）："一模块一个进程"那条的语义放宽成"未声明的模块仍然恰好一个进程，声明过的模块 = 声明的块、每块自己的 pid"；`-j 1` 与 `-j N` 归一化等价那条保持；结果文件形状那条跟着改模块行与块行
- [x] ADR：记下新契约（一个模块 = 它声明的块；模块只声明独立性、调度归 runner），并**明确写出它修正了** `.scratch/test-suite-runtime/spec.md` 第 3 条"不拆模块"与 `issues/03-parallel-one-process-per-module.md` 的同一条，以及修正的理由
- [x] 测试准则：给"块"下定义（与"冷启预算"并列）——什么算一块、跨块求和、块的声明理由必须写清"这些用例的产物路径不相交、不共享可变状态"、单次不可再分的固定成本可以超目标但要写清来源。**不写任何秒数**（数字只进票面与结果文件）
- [x] 反证（每条都要红并点名）：划分漂移 / 漏掉一条用例 / 同一条出现在两块 / 块里写了不存在的用例 / 有 marker 没有声明函数 / 有声明函数没有 marker / 一块跑了别人块的用例 / 声明函数里起进程或写文件 / 跨块求和超过预算
- [x] 不转换任何真实模块：整套机制在假仓库夹具里端到端证明（假模块声明块、块跑在各自进程里、崩溃与超时按块点名）

## 为什么

runner 今天的调度单位是模块，所以"这个模块里这些用例互不相干"没有任何表达方式 —— 一个模块只能整块排队。实测：`test_87` 一个模块独占快档 282s 里的 170.2s，而且它是唯一的尾巴（t≈166s 起整台机器只剩它一个）。

代价与纪律：这一票**不改任何真实模块**，机制先在假仓库里被证明；"划得太细"的代价由冷启预算继续当刹车（块多了启动次数就涨，涨过预算整模块作废）。峰值并发仍由 `-j` 封顶，块数不跟随 `-j`，所以 `-j 1` 与 `-j N` 的结论仍然逐行等价。

## 明确不做

用例内部再分单元（L2）；给块加权、按 `-j` 算块数、round-robin 之类的分配策略；加"打印并校验分块计划"的新工具面；按 worker 隔离临时目录；改 `-j` 默认值。

## Comments

### 实现（分支 `ftl03-blocks`，文件：`tests/run_all.py` / `tests/run_all_harness.py` / `tests/test_run_all_blocks.py`）

* **声明形状**：`# BLOCK-MODULE: block_partition` marker + 模块层一个 `block_partition()` 返回
  `block(name, why, *members)` 的元组；`block()` 与 `block_partition()` 由 runner 导出
  （测试模块写 `from run_all import block`）。块成员是**方法对象** `ATests.test_x`，
  `DeclaredMember` 按 `模块名 + "." + 方法的 __qualname__` 翻成用例 id —— 与 unittest 自己给
  一条用例的 id 是**同一件事的同一处拼法**，所以「并集 = 全部用例」是同一个事实的两次读数。
* **runner 不带名单表**：`grep -c 'DECLARED_BLOCK_MODULES\|BLOCK_PARTITIONS\|BLOCKS_BY_MODULE'`
  = 0（`test_the_runner_holds_no_roster_of_declaring_modules` 判这条，并把「塞一张进去」作为反证）。
* **父进程校验**：`partition_problems()` 逐条点名五条规则；引用解析不到由 `normalise_block()` 在规划
  子进程里点名。任何一条不满足 ⇒ 该模块 **`status="undeclared"`** ⇒ `[UNDECLARED]` 逐条点名 +
  汇总 `unknown` 涨 + rc=1，而**它的用例照跑成一整块**（一条不少）。
* **纯且廉价**：`DeclarationWatch` 装在两条真的缝上（`subprocess.Popen`；`builtins.open` 的写模式 /
  `os.remove` / `os.rename` / `os.mkdir` / `Path.write_text`），不是按约定相信。
  **「父进程不 import 任何测试模块」这条保住了**：规划发生在 `--_plan` 子进程（父进程只读它的
  `[PLAN]` 行），worker 侧再算一遍做漂移核对；声明崩了 / 挂住 / 不纯都只毁掉那一个子进程。
* **调度**：计划项 = `(模块, 块)`，块是同一个 `ThreadPoolExecutor` 里的任务 ⇒ 峰值并发仍 ≤ `-j`；
  块数由声明固定，`-j 1` / `-j 2` / `-j 8` 下 `blocks=` 逐字相同（判据：`test_the_block_count_is_fixed...`）。
* **漂移核对**：`partition_fingerprint()`（块名 + 理由 + 成员逐字进去的 sha256）父进程算一次、
  每条块的 worker 各算一次；不同 ⇒ `status="drift"` ⇒ `[DRIFT]` 逐条点名 + 该块全部 unknown。
* **账**：`classify()` 逐块聚合，`cold_starts` **跨块求和**；超预算 ⇒ 整模块 `[OVER-BUDGET]`
  整片作废（沿用今天的形状）。
* **结果文件**：`[BLOCK] module=… block=… pid=… rc=… elapsed=… cases=…` **取代** `[WORKER]`；
  `[MODULE]` **去掉 elapsed、加上 blocks=**；`[CASE]` 一条用例一行不变；文本与 JSONL 仍由**同一个**
  `ResultRecorder` 产出，JSONL 多一个 `"kind": "block"`，字段对称（判据逐条比）。
* **不转换任何真实模块**：`grep -rn 'BLOCK-MODULE\|block_partition' tests/test_[0-9]*` = 0
  —— 机制在假仓库夹具里端到端证明。

### 实测读数（本轮，本工作树；墙钟 = 假仓库夹具）

| 判据模块 | 结果 | 墙钟 |
|---|---|---|
| `tests/test_run_all_blocks.py`（新增，28 条） | `Ran 28 tests … OK` | 59.2s |
| `tests/test_run_all_parallel.py` | `Ran 9 tests … OK` | 12.1s |
| `tests/test_run_all_result_file.py` | `Ran 13 tests … OK` | 19.0s |
| `tests/test_run_all_cold_start_budget.py` | `Ran 9 tests … OK` | 4.8s |
| `tests/test_run_all_skip_path.py` | `Ran 5 tests … OK` | 3.1s |
| `tests/test_run_all_prestage.py` | `Ran 4 tests … OK` | 4.9s |
| `tests/test_run_all_foreign_binary.py` | `Ran 3 tests … OK` | 4.8s |
| `tests/test_run_all_tiers.py`（顺带） | `Ran 8 tests … OK` | 10.2s |
| **整族一起跑**（`--pattern "test_run_all_*.py" -j 2`） | `[RESULT] passed 62, failed 0, errored 0, skipped 0, unknown 0` | 57.2s |

★ `test_run_all_skip_path.py` 在本工作树**开跑前是红的**（`[FAIL] mmdm not found: build/mmdm.exe`），
因为这个工作树没建过二进制；本轮先 `mise run build`（`[OK] …/build/mmdm.exe`，`MMDM_QT_AUTO=1:
Qt found automatically = …/qt/6.11.2/msvc2022_64`）再跑，于是它绿了。它与本票无关（不碰产品代码）。

### 反证（九条：先红并点名 → 修好 → 转绿）

取证方式：把 runner 副本里**那一条**摘掉（`build/test-tmp/ftl03/cp_final.py <编号>`，跑完自动还原），
或（反证 8）造一份声明里起进程 / 写文件的夹具。九条**全部先红并点名**：

| # | 摘掉的那一条 | 红时的原始输出（截） | 转绿 |
|---|---|---|---|
| 1 | 漂移核对 `partition_drift` | `AssertionError: 0 != 1 : a drifting partition must make the run red` | 还原后 `Ran 28 … OK` |
| 2 | 「并集 = 全部用例」 | `AssertionError: 0 != 1 : a broken declaration has to make the run red` | 同上 |
| 3 | 「两两不相交」 | `AssertionError: 'blocks have to be pairwise disjoint' not found in '…'` | 同上 |
| 4 | 「每个引用都解析得到」 | `AssertionError: 'does not resolve' not found in "…"` | 同上 |
| 5 | 「有 marker 没函数」那一半 | `AssertionError: 'there is no block_partition() to ask' not found in 'test_aaa_blocks: it declares a block partition but block_partition is not a callable there'` | 同上 |
| 6 | 「有函数没 marker」那一半 | `AssertionError: 0 != 1 : a broken declaration has to make the run red` | 同上 |
| 7 | worker 按块选用例 | `AssertionError: "it also ran 1 case(s) that are not this block's: test_aaa_blocks.ProbeTest.test_case_0" not found in …` | 同上 |
| 8 | 纯度守卫 `watch.install()` | 摘掉后两臂 `rc=0`（**转绿**）⇒ 守卫是唯一抓住它的东西；守卫在位时两臂 `rc=1` 且点名：`[UNDECLARED]   test_aaa_blocks: its block_partition() started a process (…python.exe -c pass); a declaration has to be pure: it runs in the planning phase, before anything is measured` / `… opened '…/declared-here.txt' for writing; …` | 同上 |
| 9 | 冷启跨块求和（只取第一块） | `AssertionError: 0 != 1 : going over budget must make the whole run red` | 同上 |

★ 反证 8 的方向与其余八条相反：它是「摘掉守卫 ⇒ **转绿**」，这正是「这一条判据是在测守卫」的证据。

★ 反证 7 是本轮**判据自己抓出来的真缺口**：初版只比「块名」，worker 真的去跑别人块的用例时
块名仍然对得上 ⇒ 判据绿。补上「交回的用例名单必须与父进程计划里这一块的那一份逐字一致」
（`classify()` 里 `planned_cases` 比对 + `wrong_cases_note()` 点名多跑 / 漏跑的那几条）之后才红。

### 连带的有意改动（逐条点名）

1. `tests/test_run_all_parallel.py::OneProcessPerModuleTest` —— 方法改成
   `test_an_undeclared_module_is_still_exactly_one_process`：钉的是**放宽之后仍然成立的那一半**
   （未声明的模块仍然恰好一块、恰好一个 pid，块名 `whole-module`）。方向只有「更多进程」。
2. `tests/test_run_all_result_file.py` —— `MODULE_ROW` 去掉 `elapsed` 加上 `blocks`；
   新增 `BLOCK_ROW` / `block_rows()`；JSONL 的 kind 集合加 `"block"`，并**逐条比**两份产物的块行；
   「三问」第三条从**逐模块耗时**改成**逐块耗时**（`per_block[(module, block)]`）。
   `TimingsAreAllInTheFileTest` 的方法名与断言跟着改（模块行不带耗时、块行带）。
3. `tests/test_run_all_cold_start_budget.py` —— `MODULE_ROW` 正则去掉 `elapsed=` 加 `blocks=`。
4. `tests/run_all_harness.py::normalise()` —— 剔 `[WORKER]` 行改成剔 `[BLOCK]` 行；docstring 里写清
   **块名与块数不在剔除名单里**（它们由声明固定、不跟随 `-j`，必须留在归一化之后被比对）。
5. `COMPARE_NOTE` —— `[MODULE] / [WORKER]` 改成 `[BLOCK] / [WORKER]` 归一化名单。
6. `stdout_summary` 的 `[FILE]` 那一行 —— 「三个问题」第三条从 per-module elapsed 改成
   per-block elapsed，并加一句「模块行不再有耗时：它的块并发跑」。

### 途中自己抓到的三个缺口（如实记）

1. **父进程自己的校验崩了会带崩整跑**：`partition_problems()` 里一处 `%` 拼错（`TypeError:
   not all arguments converted`）在规划阶段直接把父进程带走。改成 `plan_blocks()` 把
   `partition_problems` 包在 try 里 —— **校验自己崩了也是一条被点名的结论**，不许带崩父进程。
   （顺带暴露：那个坏法当时让整跑 rc=1 且 `[UNDECLARED]` 只说了「could not be checked」。）
2. **两半声明的判据不能靠 grep**：初版 `declaration_scan()` 在源码里 grep `def block_partition(`
   与 `BLOCK-MODULE:`，于是**判据自己那份模块**（里面写着坏样子的字符串）被判成「声明了块却没有
   函数」，整族跑直接红。改成**解析**：marker 只认 `#` 注释（`tokenize` 的 COMMENT token），
   声明函数只认**模块层真的**有那个 `FunctionDef`（`ast`）。这条是整族跑替我抓出来的。
3. **`isinstance(member, DeclaredMember)` 永远为假**：测试模块 `from run_all import block`，
   而 runner 自己跑在 `__main__` 下 —— 同一个文件的两份副本，类对象不相同。改成
   `as_declared_member()` 按**形状**（有没有 `__qualname__` / `__module__`）认。

### 没做的 / 边界

* **没有转换任何真实模块**（本票明文不做；票 04 做 `test_87`）。
* **没有加任何新工具面**：`--_plan` / `--_block` / `--_fp` 全部 `argparse.SUPPRESS`，与
  `--_shard` / `--_report` / `--_count` 同族（`test_the_shard_arguments_stay_out_of_help` 仍在）。
* **没有跑整跑快档**（本票不碰产品代码，且整跑是 tech lead 合入后的动作）。整族
  `test_run_all_*.py` 在本工作树跑绿（62/62，57.2s），新模块单独 59.2s，在 ~60s 的预算内。
* 规划子进程的超时是 `$MMDM_TEST_PLAN_TIMEOUT`（默认 300s）；声明挂住时被点名
  「did not come back within N seconds」，**没有**为它单独写一条判据（这一族里没有挂住的夹具，
  它的形状由 `plan_worker()` 的 `TimeoutExpired` 分支保证）。

### 追补（票 04 在**真实模块**上撞出来的两个缺口，分支 `ftl03b-block-order`）

票 04 把 `test_87_gui_entries` 转成四块之后，两个缺口才在真实数据上显形。两处都在
`tests/run_all.py`，都是本票的地盘，已修。

#### 缺口 A：块内用例的**顺序**被当成了契约（真缺陷）

`classify()` 那一条比的是**列表**：`entry["cases"] != result["planned_cases"]`。前者是 worker
交回的 unittest **收集顺序**，后者是**声明顺序**。于是一份完全正确的声明只要块内顺序不同就被
判成「跑错了块」，而消息里两个名字一模一样、看不出所以然。

**先红**（master 的 runner，`--pattern "test_87*.py"` 实测；假仓库夹具上同形）：
```
$ python build/test-tmp/t03b/order_probe.py        # alpha 块写成 test_case_1, test_case_0
rc=1
[RESULT] passed 1, failed 0, errored 0, skipped 0, unknown 2
[UNKNOWN] test_aaa_blocks.ProbeTest.test_case_0: worker 1 did not run the block it was supposed to
  (the parent asked for test_aaa_blocks / alpha, the child handed back test_aaa_blocks / alpha; )
[UNKNOWN] test_aaa_blocks.ProbeTest.test_case_1: worker 1 did not run the block it was supposed to
  (the parent asked for test_aaa_blocks / alpha, the child handed back test_aaa_blocks / alpha; )
```
—— 两边印的是同一个块名 `alpha`，`extra` / `missing` 都是空的，而它判了 mismatch。

**修法**：抽出 `block_membership_diff(ran, planned)`，只比**集合**；契约 = 成员集合。
`extra`（跑了别人块的用例）/ `missing`（漏跑自己块的）仍然逐条点名，那两条才是判据。
顺带把 `partition_fingerprint()` 也改成**排序后**再哈希 —— 否则一份「同一批用例、返回顺序不同」
的声明（迭代一个 set 就会这样）会被误判成漂移，而顺序对「这一块跑哪些用例」没有任何影响。

**转绿**（同一条探针，修好之后）：
```
rc=0
[RESULT] passed 3, failed 0, errored 0, skipped 0, unknown 0
```

★ 途中自己抓到的一个真 bug：第一版写成
`elif result["planned_cases"] is not None and (diff := block_membership_diff(...))[0] or diff[1]:`
—— `and` 短路时（未声明的模块 `planned_cases is None`）`diff` 从未被绑定，
`classify()` 直接 `UnboundLocalError`，**12 条判据红**（那条分支正是「未声明的模块 = 一块」）。
改成先把 `extra, missing` 算出来再进 `elif`，不依赖赋值表达式的副作用。

#### 缺口 B：`--pattern` 的并发夹子数错了对象，而且那句话现在是错的

`actual_jobs = max(1, min(jobs, len(items) or 1))` 里 `items` 是**块**，而那句自报说的是
"modules" —— 计数与判词看的是两份不同的数据（准则 §3.3）。

**先红**（master 的 runner，真实模块）：
```
$ python tests/run_all.py --pattern "test_87*.py"
[INFO] tier=fast jobs=4 (asked for 8, there are only 4 modules) pattern=test_87*.py elapsed=30.2s
```
—— `jobs=4`，可那里只有**一个**模块（四个块）。

**修法**：**只改判词，不改夹子语义**（并发不许超过可派发的工作项数，这个语义是对的）。
那句自报现在把两个数都说出来：`there are only %d blocks to hand out, in %d modules`。

**转绿**（同一条命令，修好之后）：
```
$ python tests/run_all.py --pattern "test_87*.py"
[INFO] tier=fast jobs=4 (asked for 8, there are only 4 blocks to hand out, in 1 modules) pattern=test_87*.py elapsed=30.3s
[RESULT] passed 35, failed 0, errored 0, skipped 0, unknown 0
```

#### 真实模块上的一条（验收）

```
$ python tests/run_all.py --pattern "test_87_gui_entries.py"        # rc=0
[MODULE] module=test_87_gui_entries cases=35 blocks=4 window_cold_starts=524 window_cold_start_budget=524
[BLOCK] module=test_87_gui_entries block=refusals pid=62564 rc=0 elapsed=29.9s cases=1
[BLOCK] module=test_87_gui_entries block=declared-runs pid=71668 rc=0 elapsed=7.6s cases=1
[BLOCK] module=test_87_gui_entries block=real-window-no-products pid=6688 rc=0 elapsed=2.8s cases=1
[BLOCK] module=test_87_gui_entries block=everything-else pid=75384 rc=0 elapsed=14.2s cases=32
```
—— `blocks=4`、跨块求和的冷启 `524` 与票 04 的预算一致（**没碰**那张表）。

#### 判据（本轮新增 5 条，都是先红 → 转绿）

* `tests/test_run_all_blocks.py::BlockOrderIsNotTheContractTest`（3 条）：声明里把块成员按**与
  收集顺序相反**的顺序写 ⇒ 整跑仍然绿（`passed 3` / `passed 4`、`[UNKNOWN]` 不出现、
  "did not run the block" 不出现）；外加一条钉住 `[CASE]` 行仍按**收集顺序**出来 ——
  证明顺序确实不同，只是顺序不再是契约。
  **反证**：把缺口 A 的修法退回（换回按列表比）⇒ 这 3 条**全红**
  （`AssertionError: 1 != 0 : a correct declaration whose members are written in the other order must stay green`）。
* `tests/test_run_all_parallel.py::JobsArgumentTest`（2 条新增 + 1 条改名）：
  `test_the_clamp_self_report_counts_work_items_not_modules`（一个模块四块 ⇒ `jobs=4`，
  判词必须是 "4 blocks to hand out, in 1 modules"，且**不许**出现 "there are only 4 modules"）、
  `test_the_self_report_is_consistent_whatever_the_split_is`（3 块 2 模块 ⇒ "3 blocks …, in 2 modules"）。
  `test_more_jobs_than_modules_is_clamped_and_still_green` **改名** 为
  `test_more_jobs_than_work_items_is_clamped_and_still_green`：名字原来读着是错的（夹子数的是
  工作项）。它断言的读数（两个未声明模块 ⇒ `jobs = 99 (planned concurrency 2)`）**逐字不变**，仍绿。
  **反证**：把判词退回旧句 ⇒ 那 2 条**全红**
  （`AssertionError: 'there are only 4 modules' unexpectedly found in '[INFO] tier=fast jobs=4 (asked for 8, there are only 4 modules) …'`）。
* **放松顺序没有把真跑错块的那一条一起放松掉**：既有的
  `test_a_worker_that_really_runs_another_blocks_cases_is_named_case_by_case` 仍然红并**逐条点名**
  （`it also ran 1 case(s) that are not this block's: test_aaa_blocks.ProbeTest.test_case_0`）。

#### 本轮判据读数（本工作树；墙钟 = 假仓库夹具）

| 判据模块 | 结果 | 墙钟 |
|---|---|---|
| `tests/test_run_all_blocks.py` | `Ran 31 tests … OK`（28 + 新增 3） | 63.2s |
| `tests/test_run_all_parallel.py` | `Ran 11 tests … OK`（9 + 改名 1 + 新增 2） | 16.1s |
| `tests/test_run_all_result_file.py` | `Ran 13 tests … OK` | 19.1s |
| `tests/test_run_all_cold_start_budget.py` | `Ran 9 tests … OK` | 5.4s |
| `tests/test_run_all_skip_path.py` | `Ran 5 tests … OK` | 3.1s |
| `tests/test_run_all_prestage.py` | `Ran 4 tests … OK` | 3.6s |
| `tests/test_run_all_foreign_binary.py` | `Ran 3 tests … OK` | 5.0s |
| `tests/test_run_all_tiers.py`（顺带） | `Ran 8 tests … OK` | 8.8s |
| **整族一起跑**（`--pattern "test_run_all_*.py" -j 2`） | `[RESULT] passed 69, failed 0, errored 0, skipped 0, unknown 0` | 61.6s |
| **真实模块**（`--pattern "test_87_gui_entries.py"`） | `rc=0`，`blocks=4 window_cold_starts=524` | 29.9s |

★ **没有跑整跑快档**（同一台机器上有人在做权威墙钟对账）。
★ **没有碰**：`test_87_gui_entries.py`、`WINDOW_COLD_START_BUDGETS`（524 是票 04 的数字）、
`docs/agents/test-disciplines.md`、别的票文件、`src/**`。
★ **改了**：`docs/adr/0027-a-module-is-the-blocks-it-declares.md`（补「契约是成员集合，不是顺序」
一段，含「指纹按集合比」的理由）。

## Comments —— tech lead（合入后）

★ **档位决定（本轮唯一的档位改动）**：`test_run_all_blocks` 登记进了 `FULL_TIER_ONLY`。理由与实测数字写在
`tests/run_all.py` 那一笔里：它在 `-j 8` 下**正好压在关键路径上**（模块名把那 31 条判据排进最后一批提交），
放进快档 **188.2s / 189.6s**，挪到全量档 **152.2s / 150.9s**（同一天、同一台机器、两次采样各自相差 ≤1.4s；
离 8 工位打包地板的高出量 45s → 13s）。它与 `test_run_all_parallel` 同族（整天真跑真 runner 的假仓库夹具），
而那一条本来就在全量档。

★ **这个取舍的覆盖面**：快档**仍然**判这条机制的正路 —— `test_87_gui_entries` 是真正声明四块的模块，
它的四行 `[BLOCK]`、`blocks=4`、524 冷启预算都在快档里判；`[BLOCK]` / `[MODULE]` 的形状判据留在
`test_run_all_result_file.py`。挪出去的只是**对抗性那一半**（坏声明 / 漂移 / 块内崩溃与超时 / 跨块预算）。
若日后要让快档重新覆盖对抗性那一半，正确的做法是把那 31 条里最便宜的几条**单独拆成一个小模块**留在快档，
而不是把整个 66s 的模块搬回来。
