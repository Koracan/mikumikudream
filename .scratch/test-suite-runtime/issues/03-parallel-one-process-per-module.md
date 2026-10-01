# 03: 并行：一个模块一个进程，动态领取，崩了要点名

**What to build:** `--jobs N` 让整跑用 N 个进程，其中每个模块跑在自己的进程里；并行不改变结论，也不允许"少跑一片却依然绿"。

**Blocked by:** 01

**Status:** done（已合入 master；一模块一进程 + 动态领取 + `--jobs`/`-j 1` 逃生门；等价性：`-j 2` 与 `-j 1` 两份结果文件归一化后 3796 行 vs 3796 行逐行相同、112 个模块小节逐名相同）

- [x] `--jobs N`（默认 `min(cpu_count, 8)`）与 `-j 1` 串行逃生门；结果文件头记 jobs 与负载前提
- [x] **一个模块一个进程**：假模块打印自己的进程 id，同一结果文件里不同模块的进程 id 互不相同
- [x] 动态领取（谁空谁领下一个模块），**不拆模块**
- [x] 父进程独占全局动作：陈旧检查、被测 exe 路径与 mtime、结果文件的开与关、最终汇总与退出码；子进程参数是未文档化的 `--_shard i/n`，不出现在 `--help`
- [x] worker 崩或超时 ⇒ 它那一片用例逐条 UNKNOWN，stdout 与结果文件都点名"worker i 死于 rc=X，M 条未判定"，整跑 rc=1
- [x] 同一用例集合在 `-j 1` 与 `-j N` 下结论一致；两份结果文件除头与耗时外，按模块名排序后等价
- [x] 反证 ①：假仓库里放一个故意崩掉的模块 ⇒ 红 + 点名 + rc=1
- [x] 反证 ②：`--jobs` 为 0、负数、非数字、大于模块数，各有确定的报法与退出码

## 为什么

墙钟的主项是进程启动与串行排队，而"可疑的共享现场"已经在别处被消灭到只剩打包一种（另立票）。一个模块一个进程让跨模块的环境泄漏结构性消失、崩溃被限制在一个模块里、结论与模块序无关——代价只有约 5 秒的解释器冷启。

## Comments

### 实现（提交 `45c5993`，合并 master 后由 `dc2e922` 带进来）

* 父进程 `schedule()` 用 `ThreadPoolExecutor(max_workers=jobs)` **按提交次序**收 future，每个模块一条 `python tests/run_all.py --_shard i/N --_report <tmp>/NNN.json`（`--_shard` / `--_report` / `--_count` 都 `argparse.SUPPRESS`，不在 `--help` 里）；领取是动态的（谁空谁领下一个），**模块不拆**。
* 子进程只跑自己那一个模块，把该模块的 verbosity=2 转录 + 逐用例 verdict + skip 逐条写进 report JSON 交回；父进程独占陈旧检查、exe 路径与 mtime、结果文件的开与关、汇总与退出码。
* 结论只由父进程下：`classify()` 逐模块判 `ran` / `foreign`（执行了异配置产物）/ `unknown`（worker 崩、超时、或子进程交出的模块名与父进程点的不一致）。

### 判据与原始输出（`--pattern` 逐模块，本轮在合并后的树上重跑）

```text
$ "…python.exe" tests/run_all.py --pattern "test_run_all_*.py" -j 2    # .dsh/evidence/criteria-run-all.txt
[RESULT] 通过 58，失败 0，出错 0，跳过 0，未判定 0…       # 含 test_run_all_parallel 的 9 条
RC=0
```

* 一个模块一个进程：`test_every_module_gets_its_own_process_and_the_pids_differ` —— 三个假模块各打印自己的 pid，三个 pid **互不相同**，且 `[WORKER] pid=` 与模块自己打印的那个一致。
* 崩溃点名：`test_a_crashed_worker_is_unknown_named_and_makes_the_run_red` —— 假仓库里一个 `os._exit(3)` 的模块，stdout 两条 `[UNKNOWN] test_aaa_crash…：worker N 死于 rc=3`、`未判定 2`、另一个模块照样 `通过 1`、**rc=1**。
* 超时点名：`test_a_hung_worker_times_out_and_is_unknown_named`（`MMDM_TEST_WORKER_TIMEOUT=3`）—— `[UNKNOWN] …超时…`、`未判定 1`、rc=1。
* 不许静默少跑：`test_a_dead_worker_does_not_silently_shrink_the_run`。
* `--jobs` 的报法：`0` / `-3` ⇒ rc=2 + `[FAIL] --jobs 至少要 1（-j 1 是串行逃生门）`；`many` ⇒ rc=2（argparse 报错）；`99`（大于模块数）⇒ 被夹到模块数（文件头 `jobs = 99（计划并发 2）`、stdout `jobs=2`）且仍然绿。
* 反证 ①（真做）：把 `elif report.get("status") != "done" or result["rc"] != 0:` 摘成 `elif False:` ⇒ `FAILED (failures=3)`、`AssertionError: 0 != 1`；`git checkout -- tests/` 还原 ⇒ `OK`（`.dsh/evidence/counter-proof-merged.log`）。

### 等价性：`-j 1` 与 `-j 2`（本轮在合并后的树上补量，**整份快档**）

同一用例集合（快档全集：1585 条 / 112 个模块）在 `-j 1` 与 `-j 2` 下各跑一次，结论一致：

```text
-j 2：20261001T211813Z-fast-j2.txt   [INFO] tier=fast jobs=2 耗时=426.1s   [RESULT] 通过 1585，失败 0，出错 0，跳过 0，未判定 0   RC=0
-j 1：20261001T213229Z-fast-j1.txt   [INFO] tier=fast jobs=1 耗时=800.6s   [RESULT] 通过 1585，失败 0，出错 0，跳过 0，未判定 0   RC=0
```

`.dsh/evidence/equivalence-merged.txt`（`compare_results.py` 按 runner 自己在结果文件头里写的 `compare` 规则归一化：去掉 `[HEADER]` 段、每模块的 `[WORKER]` / `[STAGE]` 行、以及转录里的 `Ran N tests in …s`）：

```text
lines: 3796 vs 3796
EQUIVALENT: 归一化后逐行相同
sections A: 112
--- 模块小节名（应逐名相同且有序）---
sections IDENTICAL
--- 每个模块的 [WORKER] rc 与结论行 ---
verdict lines IDENTICAL (both empty = no failure/skip/unknown lines)
```

⇒ ① 汇总行**逐字节相同**（并行度不进汇总）；② 两份文件的模块小节**逐名相同**（都是按模块名排序，不是完成次序）；③ 归一化后 **3796 行逐行相同**。

★ **如实记预算**：本轮为了这一节多跑了一次**快档整跑**（`-j 1`，800.6s）。规则本来是"快档整跑最多一次"（用来出 06 的数字）——那一次是 `-j 2`（426.1s）；这一节要的是**同一集合的串行侧**，所以它是本轮唯一一次额外的整跑，全量档仍然只跑一次。

### 没做成的 / 边界

* 并行度**不做自适应调优**（spec 明确 out of scope）；本轮的整跑一律显式 `-j 2`（这台机器上还有别的 agent），默认 `min(cpu,8)` 没有被本轮整跑用过。
* 假红纪律：本轮没有出现测试纪律 §1.3 那种"wall-clock 膨胀导致的假红"，所以没有把默认并行度降到 4；这一点记在 06 页。
