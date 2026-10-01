# 04: 打包提成一次共享的前置阶段

**What to build:** 整跑开始时打一次包，之后所有需要打包产物的模块只读它；打包失败就短路整跑并点名。

**Blocked by:** 03

**Status:** done（已合入 master；打包提成一次共享前置：两个结果文件里各恰好 1 行 `[STAGE] 打包只发生在这一次` + `prestage=` 头；失败短路 + 点名）

- [x] runner 有一个前置阶段：一次打包，产物落在共享位置
- [x] 判据：一次快档整跑里打包**只发生一次**（数阶段日志行或打包进程）
- [x] 前置阶段失败 ⇒ 短路整跑，在 stdout 与结果文件里点名失败原因与该阶段的命令，rc=1——不是让每个模块各自失败一遍
- [x] 不再出现"N 个 worker 各打一份"（这条就是它存在的理由，必须有会失败的路径）
- [x] 打包产物与今天逐字节相同（同一份 zip 的 sha256 与既有产物一致）

## 为什么

打包产物现在是每个进程各缓存一次的：串行时看不出来，N 个 worker 就会各打一份 28 MB 的 stage（超时上限 1800 秒）。这是并行化唯一还会反噬墙钟的地方，所以它排在并行之后、收尾计量之前。

## Comments

### 实现（提交 `45c5993`，合并 master 后由 `dc2e922` 带进来）

* `pre_stage(plan)` 在整跑开始前跑一次：只在本轮真的收集到"需要包"的模块时才跑；命令来自 `portable_support.pack_argv()`（`python tools/pack_portable.py --exe-dir … --stage-root … --dist …`），产物路径经 `support.package_paths()` 以 `MMDM_TEST_PACKAGE_ZIP` / `MMDM_TEST_PACKAGE_STAGE` 交给每个 worker，worker 只**读**它。
* `PACKAGE_STAGE_CONSUMERS` 是 runner 里的一张代码表（模块 → 为什么需要包），由 `registry_problems()` 钉"模块真实存在 + 理由非空"；另有一条判据 `test_the_consumer_list_matches_the_real_call_sites` 在真 tests/ 里扫 `support.package(_once)(` 的调用点，**名单与真正的调用点必须相等**（多一个少一个都红）。
* 前置阶段失败（非零退出、起不来）⇒ `short_circuit()`：stdout 点名 rc + **命令** + 输出的最后 5 行，结果文件写头 + `[STAGE] 前置阶段失败 ⇒ 整跑短路…`，**一个模块都不跑**，rc=1。

### 判据与原始输出（`--pattern` 逐模块，本轮在合并后的树上重跑）

```text
$ "…python.exe" tests/run_all.py --pattern "test_run_all_*.py" -j 2     # .dsh/evidence/criteria-run-all.txt
[RESULT] 通过 58，失败 0，出错 0，跳过 0，未判定 0…        # 含 test_run_all_prestage 的 4 条
RC=0
```

* 只发生一次：`test_the_pack_runs_once_for_the_whole_run` —— 假打包脚本每被调一次就往 `pack-invocations.txt` 追加一行 pid；`-j 4` 跑完 **1 行**、结果文件里 `[STAGE] 打包只发生在这一次` **出现 1 次**、四个消费者模块各自都真的跑了（`ran.txt` 4 行）、`通过 4`。
* 失败即短路：`test_a_failing_prestage_short_circuits_the_whole_run_and_names_itself` —— 假打包 `sys.exit(7)` ⇒ rc=1、stderr 有 `rc=7` 与**那条命令**、`ran.txt` **不存在/空**（一个模块都没跑）、结果文件里没有模块小节、`[STAGE] 前置阶段失败 ⇒ 整跑短路：rc=7 命令=…`、汇总行 `未跑 全部（打包前置阶段失败：rc=7）`。
* 没人要包就不打包：`test_no_consumer_means_no_pack` —— `pack-invocations.txt` 不存在、文件头 `prestage = 未跑（本次没有需要打包产物的模块）`。
* 反证 ④（真做）：把 `if prestage.get("fatal"):` 摘成 `if False:` ⇒ `FAIL: …test_a_failing_prestage_short_circuits_the_whole_run_and_names_itself`、`AssertionError: 0 != 1`；还原 ⇒ `OK`（`.dsh/evidence/counter-proof-merged.log`）。
* 打包产物：`[STAGE] 打包只发生在这一次` 在两个结果文件里各出现 **1 次**；一次整跑里的打包进程数因此是 1（快档 114 个子进程里 1 个是它，全量档 116 里 1 个）。
* ★ **"逐字节相同"这条要说清楚**（本轮实测）：`zip` 的 sha256 由**被测二进制 + 那棵树的 HEAD** 决定 —— 两次整跑之间我提交了票面，于是两次的 sha 不同，而唯一不同的条目是 zip 里的 `manifest.json`（它记当次 `commit` / `commit_time`），其余 62 个条目的 CRC 与大小**逐条相同**；**固定 HEAD 下连续两次打包 sha256 相同**。原始输出：`.dsh/evidence/zip-AB-sha.txt`、`zip-compare.txt`、`manifest-diff.txt`、`zip-same-head.txt`；账在 06 页。

### 没做成的 / 边界

* 前置阶段**只在有消费者模块时**才跑（快档 / 全量档都含消费者，所以真整跑里它总是跑；`--pattern` 挑单模块时通常不跑）。
* `MMDM_TEST_PACK` 是判据用的**替身**通道（假打包脚本），真整跑不走它。
