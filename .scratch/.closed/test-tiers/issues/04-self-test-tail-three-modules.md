# 自检档的尾巴：三个模块声明它们的块

Status: resolved（三个模块的块声明已落地并跑绿；待提交）

## 症状

`mise run test --tier self-test`（j=8，198 条）的结果文件
`build/test-results/20261006T105424Z-self-test-j8.txt` 里三条 `[PERF]`：

```
[PERF] module=test_run_all_blocks block=whole-module elapsed=50.5s target=30.0s rc=0 cases=31 (a hint, not a verdict)
[PERF] module=test_tools_mise_build block=whole-module elapsed=45.1s target=30.0s rc=0 cases=22 (a hint, not a verdict)
[PERF] module=test_tools_mise_test block=whole-module elapsed=72.1s target=30.0s rc=0 cases=32 (a hint, not a verdict)
```

三条全是 `block=whole-module` ⇒ 这三个模块**没有声明块**（缺 `BLOCK-MODULE:` marker = 不拆，
ADR-0027 的安全方向）。而整档的**地板**（总工作量 / 8）只有 36.0s、墙钟 80.6s、最长工作项
72.1s ⇒ 这条档不是被工作量限制的，是被**那一个尾巴**限制的：从某个时刻起只有一两个工位在干活。

## 改法

三个模块各写一句 `# BLOCK-MODULE: block_partition` + 一个 `block_partition()`，合计 **15 块**；
块成员全是**方法对象引用**（改名 / 删用例会在这里当场炸，不是手打的用例名名册）。

| 模块 | 块（用例数） | 每块自己的假仓库（块与块不重名） |
|---|---|---|
| `tests/test_run_all_blocks.py` | `declaration-shape`(4) / `partition-rules`(13) / `scheduling`(4) / `one-block-dies`(2) / `cross-block-budget`(2) / `agreement-and-order`(6) | `build/test-tmp/run-all-harness/<用例自己的名字>` |
| `tests/test_tools_mise_build.py` | `exit-codes`(10) / `gui-switch`(5) / `auto-qt`(7) | `%TEMP%/mmdm-mise-build/<用例自己的名字>` |
| `tests/test_tools_mise_test.py` | `failure-contract`(6) / `refusals`(8) / `entry-runs`(6) / `full-tier-composition`(3) / `fast-and-self-test-composition`(2) / `no-build`(7) | `%TEMP%/mmdm-mise-test/<用例自己的名字>` |

每条理由都写出了**独立性**（哪些用例可以重叠）：这一族每条用例都造**自己那个**假仓库再在里面起
一次真 runner / 真 mise 入口，块与块用的仓库名两两不同 ⇒ 产物路径不相交；跨用例共享的只有只读的
fixture（mise.toml / mise-tasks/ / tools/ 那几份真实现），它们可读不可改。拒绝臂那一块的理由还写明
「这一臂判的是一个字节都没建，所以它自己那份 build/ 里不该出现 configure-args.txt」。

## 判据

这一票**没有新增判据**：它只写声明，判定全由既有机制做（ADR-0027 的父进程校验 + worker 自己再算
一遍的漂移指纹）。判定真的在位 —— 两条反证都拿本票自己的 `exit-codes` / `gui-switch` / `auto-qt` 声明实测过
（先红 → 还原 → 转绿）：

**反证 ①（把 `gui-switch` 那一块的理由摘成纯空白）** ⇒ 整模块记未判定、用例一条不少地照跑：

```
[INFO] tier=pattern jobs=1 (asked for 3, there are only 1 blocks to hand out, in 1 modules) pattern=test_tools_mise_build.py elapsed=72.9s perf=1
[RESULT] passed 0, failed 0, errored 0, skipped 0, unknown 22 (per-item reasons are in the result file)
[UNKNOWN] test_tools_mise_build (whole module): test_tools_mise_build: block 'gui-switch': its reason is empty (every block has to say why its cases may overlap: their product paths do not intersect and they share no mutable state)
```

**反证 ②（从 `auto-qt` 那一块里漏掉一条用例）** ⇒ 点名**那一条**：

```
[UNKNOWN] test_tools_mise_build (whole module): test_tools_mise_build: no block holds test_tools_mise_build.BuildEntryPointAutoQtTest.test_a_missing_resolver_is_refused_by_name (the declared partition is not the complete one: every case has to be in exactly one block)
```

两条都 rc=1、unknown 22（用例照跑，作废的是**结论**）；还原后 `[RESULT] passed 22`。

## 证据（墙钟：同负载窗口背靠背 A/B）

同一 checkout、同一条命令（`python tests/run_all.py --tier self-test -j 8`）、同一个负载窗口（两臂
背靠背，中间只隔一次还原）、都 198 条全绿：

| | 前（三个模块未声明） | 后（15 块） |
|---|---|---|
| 结果文件 | `20261006T112150Z-self-test-j8.txt` | `20261006T112317Z-self-test-j8.txt` |
| `[RUN]` | `elapsed=148.7s` | `elapsed=83.8s`（**-44%**） |
| `[RESULT]` | passed 198, failed 0, skipped 0, unknown 0 | 同上 |
| 工作项数 | 14 | 26 |
| 总工作量（逐块求和） | 456.9s | 506.4s（**+10.8%**） |
| 地板（总工作量 / 8） | 57.1s | 63.3s |
| **最长工作项** | `test_tools_mise_test/whole-module` **139.1s** | `test_tools_mise_build/exit-codes` **41.8s** |
| `[PERF]` 行 | 4 | 6 |

**负载前提**：这一对数字的绝对值比 10:54 那次（80.6s）慢 —— 同一个会话里两臂都是这样，所以读法
是**两臂之比**，不是与 10:54 比。10:54 那次（未声明）的地板是 36.0s、最长工作项 72.1s，同样示出
「尾巴限制」这个形状。

**落定后的自检档再跑一次**（英文理由的最终版）：`20261006T113706Z-self-test-j8.txt`，`[RUN] elapsed=81.2s`、
198 全绿、`perf=4`；逐块（原行还有 `pid=` / `rc=` 两格，这里只留模块 / 块 / 耗时 / 条数）：

```
[BLOCK] module=test_tools_mise_build block=exit-codes   elapsed=41.7s cases=10
[BLOCK] module=test_tools_mise_test  block=full-tier-composition elapsed=38.3s cases=3
[BLOCK] module=test_tools_mise_test  block=entry-runs    elapsed=32.7s cases=6
[BLOCK] module=test_run_all_blocks   block=partition-rules elapsed=29.6s cases=13
[BLOCK] module=test_tools_mise_build block=auto-qt       elapsed=27.3s cases=7
[BLOCK] module=test_run_all_blocks   block=scheduling    elapsed=26.9s cases=4
[BLOCK] module=test_tools_mise_build block=gui-switch    elapsed=22.6s cases=5
[BLOCK] module=test_tools_mise_test  block=failure-contract elapsed=20.8s cases=6
[BLOCK] module=test_tools_mise_test  block=no-build      elapsed=19.8s cases=7
[BLOCK] module=test_tools_mise_test  block=refusals      elapsed=19.6s cases=8
[BLOCK] module=test_run_all_blocks   block=agreement-and-order elapsed=15.6s cases=6
[BLOCK] module=test_tools_mise_test  block=fast-and-self-test-composition elapsed=14.3s cases=2
[BLOCK] module=test_run_all_blocks   block=one-block-dies elapsed=8.3s cases=2
[BLOCK] module=test_run_all_blocks   block=declaration-shape elapsed=7.2s cases=4
[BLOCK] module=test_run_all_blocks   block=cross-block-budget elapsed=6.0s cases=2
```

单模块各跑一次（`--pattern`，-j = 块数）也全绿：三个模块 `[RESULT] passed 31 / 22 / 32`。

**结论**：拆完之后这一档**不再是尾巴限制的** —— after 那份的地板 63.3s > 最长工作项 41.8s，剩下的
成本是**总工作量**，不是某一块。所以拆到这里为止：再切只会把 +10.8% 的总工作量推得更高（after
那份的墙钟 83.8s 已经贴着地板 63.3s 跑），换不到墙钟。

## 代价与边界

* **如实记代价**：块数 3 → 15（整档 14 → 26 个工作项），总工作量 +10.8% —— 多付的是 12 个 worker
  进程与它们之间的争用（每个块自己的 interpreter 启动 + 与别的块抢 CPU / 磁盘）。换到的是同负载
  窗口下墙钟 -44%。
* **`[PERF]` 条数在忙的机器上反而变多（4 → 6）**，这是通道的本性不是回归：PERF 是**提示不是判据**
  （票 ftl06），它随负载浮动 —— after 那份里超 30s 的还有 `test_run_all_result_file`(33.4s) /
  `test_run_all_tiers`(30.4s) / `test_run_all_stale_guard`(28.5s)，这三个是**没改过的单块模块**，
  机器一忙它们也超。所以「拆到 30s 以下」不该被读成这个数能稳定成立；能稳定成立的是**最长工作项
  从 139.1s 掉到 41.8s** 与**墙钟腰斩**。
* 没有动 `tests/run_all.py` 一行；没有动别的模块；没有 skip；没有放宽任何容差；没有动 `-j` 默认值。
* 块名与理由都是字符串字面量，按 AGENTS.md 的新一句（除必要情况外代码里的字符串字面量用英文）写成
  英文；docstring 仍是中文（那一句明文豁免）。
