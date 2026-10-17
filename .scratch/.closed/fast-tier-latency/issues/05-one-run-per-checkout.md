# 05: 同一 checkout 只允许一份整跑

**What to build:** runner 启动时在临时目录放一把 pid 锁：同一 checkout 里第二份整跑被**点名拒绝**，第一份不受影响；持锁进程已死（陈旧锁）时接管。

**Blocked by:** None（可立即开始）

**Status:** done（`ftl05-one-run-lock`；判据 `tests/test_run_all_lock.py`）

- [x] 第二份整跑启动即被拒绝：rc=2、点名锁文件与持锁 pid；第一份照常跑完 —— 实测第二份 rc=**2**、stderr 点名 `…/build/test-tmp/run-all.lock` 与第一份的 pid **64276**，第一份 rc=**0**、`passed 2, failed 0, errored 0, skipped 0, unknown 0`，跑完锁文件已不在。
- [x] 陈旧锁（pid 已不在）被接管；正常结束释放 —— 手动放 pid=**59320**（真的不在）⇒ 整跑 rc=**0**；模块跑的时候从盘上读到的那把锁是 `{"pid": 62456, "token": "62456-…"}`（= 这一次的 pid，新 token），跑完锁文件已不在。
- [x] 反证：手动放一把"活着的 pid"锁 ⇒ 拒绝；放一把死 pid ⇒ 接管；两者各贴一次原始输出 —— 活 pid=**66972** ⇒ rc=**2**，stderr 点名那把锁与 66972；死 pid=**59320** ⇒ rc=**0**（原始输出见下面 Comments）。
- [x] 拒绝发生在"跑任何模块之前"（不许跑了一半才停）—— 证据是**盘上**的：第一份写的 `build/test-tmp/lock-holder/stamp`（那个假模块开头就把这个目录整个删掉）在第二份被拒前后逐字不变（`69516` → `69516`），`build/test-results/` 在第二份被拒前后都是 `[]`，第二份 stdout 一行模块行都没有（`(empty)`）。

## 为什么

同一 checkout 里两份整跑共用一个 `build/test-tmp/<module>/`：实测第二次把第一次的产物删了 ⇒ 一条判据判红、该模块冷启计数从 510 变 509（假红 + 假计数）。跨 worktree 不受影响（各自 build 目录），所以这把锁只针对"同一个 checkout 里的并发"。

**明确不做**：按 worker 隔离临时目录（要动每个模块自己的临时目录常量，太大）；本票不碰 scratch 路径本身。
## Comments

### 做了什么

`tests/run_all.py` 启动时（**任何模块都没跑之前**，也就是 `main()` 刚过 `--_shard/--_count/--_plan`
那三个子进程入口之后）放一把 pid 锁：

* 锁文件 `<checkout>/build/test-tmp/run-all.lock`（临时目录里 ⇒ 每个 checkout 一把，跨 worktree 互不影响），
  内容一份 JSON：`pid` / `token` / `started` / `argv`。
* 拿锁用 `O_CREAT|O_EXCL`（唯一的原子动作）；接管走"写临时文件 + `os.replace`"（发布是原子的），
  接完再读一次确认最后写进去的是自己（有人同时接管就按现在那一把重新判）。
* `main()` 拆成 `main()`（三个子进程入口 + 拿锁 + try/finally 释放）与 `whole_run(args)`（原来那整个函数体，
  一字未改）。所有退出路径（含 `short_circuit`、stale 守卫的 rc=2、Ctrl-C 的 `KeyboardInterrupt`）都从 `finally` 释放；
  释放前先确认锁里那把 token 还是自己的（被别人接管了就不动它）。
* 判"那个 pid 还活着"：Windows 上**不能**用 `os.kill(pid, 0)`（那里的 `os.kill` 是 `TerminateProcess`，
  会把正要问的那个进程杀掉）⇒ `OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION)` + `GetExitCodeProcess`，
  退出码不是 `STILL_ACTIVE(259)` 就是不在；ctypes 的 `restype/argtypes` 显式写全（句柄在 64 位上 64 位宽，
  默认 `c_int` 会截断）。非 Windows 走 `os.kill(pid, 0)`。查不到一律当**不在**（宁可接管陈旧锁，
  也不把 checkout 永久卡住）。

### 「第二份」有两种，所以锁认的是 token 而不是 pid

`tests/test_run_all_skip_path.py:46` 在**同一个 checkout** 里起第二份真 `run_all.py`（既有行为，
实测产物落在真 checkout 的 `build/test-results/`）。所以「第二份整跑」必须分成两种：

* **别的 shell / 别的 agent 起的整跑** ⇒ 点名拒绝；
* **持锁者的后代进程起的嵌套整跑**（判据在跑）⇒ 放行。

判法：持锁者把**它那把锁的 token** 写进自己进程的环境变量 `MMDM_TEST_RUN_LOCK`，子进程按例继承
（`run_one_block` 传下去的 env 就是 `dict(os.environ)`）⇒ 它的所有后代都带着同一把 token，
而 token 只对得上**它自己那把**锁的锁文件。

**为什么选它（两条）**：

1. **不查进程拓扑。** Windows 上没有不额外依赖（WMI / psutil）就能一节一节问的 ppid 链，`os.getppid()`
   只给直接父亲；从"我"往上问到"持锁者"要自己一节节问，而中间那一节可能已经退出 ⇒ 那条链断了就认不出后代。
2. **pid 不是身份。** pid 会被回收复用；判据里那几把**手动放的**锁就是这件事的证据（那张 pid 牌本身就是会腐烂的）。
   token 每次运行都是新的（`pid-毫秒时间戳`），复用的 pid 认不出"上次那次整跑"。

四情形落成三动作：锁不存在 ⇒ 放；持锁 pid 已不在 ⇒ 接管；持锁 pid 还活着且我带对 token ⇒ 放行但**不拿**锁
（结束时不删它）；持锁 pid 还活着且我不是后代 ⇒ **rc=2 + 点名锁文件与那个 pid**。

`--list` 也算一次整跑入口（同样拿锁）。既有的四处真 runner 嵌套调用点
（`test_run_all_skip_path`、`test_run_all_tiers`×2、`test_run_all_stale_guard`）都是持锁者的后代 ⇒ 放行，实测全绿。

### 判据（`tests/test_run_all_lock.py`，4 条，全在假仓库夹具里）

| 判据 | 判的是外部行为 |
|---|---|
| `test_a_second_independent_whole_run_is_refused_before_it_runs_a_single_module` | 第二份 rc=2、stderr 点名锁文件与第一份 pid；第一份 rc=0 跑完；结束时不留锁 |
| `test_a_nested_whole_run_from_a_block_worker_is_not_refused` | 同一份夹具里两半：带标记的嵌套整跑 rc=0，摘掉标记的**同一条命令** rc=2（argv 逐字相同，只有标记不同，判据自己断言这一点） |
| `test_a_lock_whose_pid_is_gone_is_taken_over_and_the_run_is_green` | 死 pid 锁被接管（模块跑的时候从**盘上**读到的锁里 pid = 这一次的 pid、token 已换新），整跑绿，跑完释放 |
| `test_a_lock_held_by_a_live_pid_is_refused_by_name` | 活 pid 锁 ⇒ rc=2 + 点名；那个会删自己产物目录的模块**没跑**（目录压根不存在）、没有结果文件 |

"拒绝发生在跑任何模块之前"这一条拿**盘上**的东西当判据（准则 §3.1）：那个假模块开头就把
`build/test-tmp/<module>/` 整个删掉再写自己的 pid，所以第一份的 `stamp` 一旦变了就说明第二份真的跑进了模块；
再配一条 `build/test-results/` 的文件清单在第二份前后逐项相同。

`tests/run_all_harness.py` 只加了两个夹具 helper：`start()`（起一份**还没结束**的整跑，判据要的是撞上那一刻）
与 `finish()`（等它结束，返回与 `run()) 同形状的三元组）。

### 原始输出（验收 1 / 2 / 反证 3）

```
== 验收 1：第二份独立整跑启动即被点名拒绝；第一份照常跑完；结束后锁已释放
first run pid = 64276
lock file     = …\run-all-harness\evidence-second\build\test-tmp\run-all.lock
lock content  = {"pid": 64276, "token": "64276-1791233142262", "started": "2026-10-05T20:45:42Z", "argv": […]}
first run's products stamp = 69516
second run pid = 72728
--- second run: rc=2
--- second run stdout:
(empty)
--- second run stderr:
[FAIL] another whole run already holds this checkout: pid 64276 holds …\build\test-tmp\run-all.lock (since 2026-10-05T20:45:42Z).
[FAIL] this run is pid 72728 and it ran not one module: two whole runs in one checkout share build/test-tmp/<module>/, so the second one deletes the first one's products
[INFO] wait for pid 64276 to finish. A lock whose pid is not running is taken over automatically; if that pid was recycled after its run died, delete …\build\test-tmp\run-all.lock by hand.
--- 盘上：第一份的产物 stamp 现在 = 69516（拒绝前是 69516）
--- 盘上：build/test-results 列表 拒绝前=[] 拒绝后=[]
--- first run: rc=0
--- first run stdout:
[INFO] tier=fast jobs=2 pattern=test_*.py elapsed=0.4s
[RESULT] passed 2, failed 0, errored 0, skipped 0, unknown 0 (…); not run full tier 0 cases (…); foreign build 0 cases; prestage not run (…)
--- first run stderr:
(empty)
--- 盘上：锁文件是否已释放（应为 False）= False

== 验收 2 + 反证 3a：陈旧锁（pid 已经不在）被接管，跑完释放
手动放的陈旧锁：…\evidence-stale\build\test-tmp\run-all.lock
  pid=59320（真的不在：判据起过一个进程、等它退出，并攥着它的句柄）
  内容={"pid": 59320, "token": "hand-placed-stale", …}
这一次的整跑 pid = 62456
--- 模块在跑的时候读到的锁（模块自己落下的 lock-seen.json）= {"pid": 62456, "token": "62456-1791233143700", "started": "2026-10-05T20:45:43Z", …}
--- run over a stale lock: rc=0
[RESULT] passed 2, failed 0, errored 0, skipped 0, unknown 0 …
--- 盘上：锁文件是否已释放（应为 False）= False

== 反证 3b：手动放一把**活着的 pid** 锁 ⇒ 点名拒绝
手动放的活锁：…\evidence-live\build\test-tmp\run-all.lock
  pid=66972（一个真的在睡着的 python 进程）
  内容={"pid": 66972, "token": "hand-placed-live", …}
--- run over a live lock: rc=2
--- run over a live lock stdout:
(empty)
--- run over a live lock stderr:
[FAIL] another whole run already holds this checkout: pid 66972 holds …\evidence-live\build\test-tmp\run-all.lock (since 2026-10-05T00:00:00Z).
[FAIL] this run is pid 69544 and it ran not one module: …
--- 盘上：那个会删自己产物目录的模块跑过没有（应为 False）= False
--- 盘上：build/test-results 之前=[] 之后=[]
```

"先红 → 转绿"：把 `tests/run_all.py` 换回 master 那份再跑同一个判据 ⇒
`Ran 4 tests in 247.926s / FAILED (failures=4)`（4 条全红：第一条红在"第一份整跑没有放锁"，
嵌套那一半红在 `independent rc=0`），换回本票的实现 ⇒ `Ran 4 tests in 4.948s / OK`。

### 硬约束：`test_run_all_skip_path.py` 仍然绿

`python tests/run_all.py --pattern 'test_run_all_skip_path.py'` ⇒
`[RESULT] passed 5, failed 0, errored 0, skipped 0, unknown 0`。
那次嵌套整跑照样落在**真 checkout** 里（`build/test-results/20261005T204629Z-full-j1.txt`：
`exe = …\wt-ftl05\build\mmdm.exe`、`prestage` 指向 `build/test-tmp/skip-path/no-portable-build`）——
即那条既有行为一个字没变，持锁者的后代被放行了。

### 判据家族实测（全部走真 runner；`--tier full` 的那几条是因为它们在 `FULL_TIER_ONLY` 里）

| 模块 | 档 | 读数 |
|---|---|---|
| `test_run_all_lock` | fast | `passed 4, failed 0, errored 0, skipped 0, unknown 0`（elapsed 5.6s / 直接 python 跑 4.948s / 6.084s） |
| `test_run_all_blocks` | fast | `passed 28 …`（59.4s） |
| `test_run_all_parallel` | full | `passed 9 …`（12.7s） |
| `test_run_all_result_file` | fast | `passed 13 …`（20.1s） |
| `test_run_all_cold_start_budget` | fast | `passed 9 …`（5.2s） |
| `test_run_all_skip_path` | fast | `passed 5 …`（3.4s / 3.6s） |
| `test_run_all_prestage` | fast | `passed 4 …`（3.9s） |
| `test_run_all_foreign_binary` | fast | `passed 3 …`（5.1s） |
| `test_run_all_tiers` | full | `passed 8 …`（10.2s） |
| `test_run_all_stale_guard`（不在验收清单，附带） | full | `passed 23 …`（19.2s） |

**没有跑整跑快档**（票 04 正在并行做墙钟对账），按纪律整跑由 tech lead 在合入后跑。
构建：`mise run build` ⇒ `[OK] …\wt-ftl05\build\mmdm.exe`（skip_path 与 stale_guard 需要它）。

### 明确不做 / 留口子

* **不做**按 worker 隔离临时目录（要动每个模块自己的临时目录常量）；本票不碰 scratch 路径本身。
* 没有加"绕过锁"的命令行开关：逃逸口是拒绝消息里那一句（陈旧锁自动接管；pid 被回收复用时手工删那把锁）。
* pid 被回收复用会让锁看起来还活着 ⇒ 那种情况下要手工删 `build/test-tmp/run-all.lock`（消息里写清楚了）。
* `--list` 也拿锁（"整跑入口"的规则只有一条，不给 `--list` 开特例）；既有的真 runner 嵌套调用点都是后代，不受影响。

## Comments

### 父 agent 交接时的 flag（2026-10-06）

* **`--list` 也拿锁：同意保持。** 唯一的代价是"某次整跑在跑时不能顺手 `--list`"——`--list` 既不跑用例也不落 scratch，从"不许踩现场"的角度它本可以豁免。哪天真被绊住，最小改动就是给它开豁免；在那之前"一条规则不开特例"更值。
* **留给后人的一条**：**将来**新增的判据若要在一次整跑**内部**去调**本 checkout** 的 runner（不是假仓库那种副本），都会撞上这把锁。今天的安全来自"嵌套调用点都是后代 + 夹具副本剥 token"这两条，而它们不在锁本身里；再写这类判据时记得同一件事。
* **没有 `--allow-concurrent-run` 是对的**：一个需要人判断"这次并发安全"的开关，会被顺手用来把一个真问题盖住；手工删锁已经把逃逸口留得足够窄。

