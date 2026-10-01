# 21: skip 的那条路**自己会炸**：缺便携构建时便携用例不是 skip 而是 `TypeError`

**What to build:** 让"该 skip"的场景**真的 skip**（rc 0、理由齐全、`[SKIP-CENSUS]` 逐条列出它找过的路径与取回命令），而不是抛 `TypeError` 变成 errors。

**Blocked by:** 15（都在动 build/test 周边；谁先都行，但别并行）

**Status:** ready-for-agent（**登记件**；两个 agent 各自撞到，都如实记了）

## 为什么

票 17-B 作废的那次基线跑留下一句话：`Ran 1540 / FAILED (failures=1, errors=10, skipped=3)`，其中 **errors 来自便携用例在 Python 3.14 上 `skipTest()` 的调用签名**；票 16 的回报里也把同一个东西写成"the pre-existing skipTest TypeError aside"。
也就是说：**在一个"该 skip"的场景里（缺便携构建 / 没有 Qt / 没有真资产），测试不是 skip 而是 error**。

这与 `docs/agents/test-disciplines.md` §2 直接冲突（"skip 必须打印原因与它找过的所有路径"）—— 那条纪律存在的**唯一场景**就是"东西没装好"，而那条路现在会炸。
而且它对**新克隆的人**最不友好：按 README 走之前跑一次，看到的是一堆 errors，看不出"其实是缺哪个构建"。

## 交付物 / 验收

- [x] 修好那条 skip 路（Python 3.14 的 `unittest` 签名 / 调用方式对齐），让"缺便携构建"这一场景**逐条 skip 并打全理由**（缺哪个文件、按顺序找过的候选路径、取回命令）。
- [x] **会红的判据**：在"便携构建不存在"的场景下（可临时改名 `build/portable-build` 或用测试自己的夹具）跑那几条便携用例 ⇒ 断言 **rc=0 + 它们被记为 skip + 理由里含取回命令**；把 skip 路弄回"会抛异常"⇒ 红。
- [x] **同类普查**：全仓 `skipTest(` / `unittest.SkipTest` 的用法逐处核一遍**在缺件场景下是否真的 skip**（不是只在"已装好"的机器上绿）。
- [x] 不许改产品代码；不许新增"永远会 skip"的用例；全量（正常场景）⇒ OK + `[SKIP-CENSUS]` 跳过 0 条、用例数不变。

## 纪律

1. **skip 是产品的一部分**：它要在"东西没装好"时**说清楚缺什么、去哪拿**，而不是把责任推成 error。
2. 判据要在**缺件场景**下也能跑（这正是 anti-flake 的做法：不依赖这台机器装了什么）。### 更新（tech lead）：本票**并入** `.scratch/test-suite-runtime/` 那一轮，不单独派

**理由（两条，都是事实）**：

1. 用户刚提交的 `.scratch/test-suite-runtime/spec.md` 里，issue **04「打包提成一次共享的前置阶段」** 正是本票最大触发场景（"缺便携构建"）的根治：整跑开始**打一次包**、之后各模块只读它、前置失败就短路点名 ⇒ "便携用例进不去"这件事在新 runner 里**基本不再发生**。
2. 同一份 spec 的 issue **02「两档」** 明确写了**0-skip 基线语义**与"汇总必须报未跑 M 条属于全量档 + 怎么跑到它们"，issue 03 又要求 worker 崩/超时必须**逐条记 UNKNOWN 并点名、不许静默漏跑** —— 也就是说 **skip / 未跑 / 不收集这三件事在新 runner 里是同一份契约**，本票那条 `TypeError` 只是旧 runner 在这份契约上的一个洞。

**所以要求改成（写进那一轮的派工）**：

- [x] 修掉那条 skip 路（`skipTest()` 在 Python 3.14 上的调用签名），**任何"该 skip"的场景都不许抛异常变 error**；
- [x] 新 runner 里的三种"没跑"必须**各自可点名**：① 不在快档的（报条数 + 怎么跑到）；② 该 skip 的（逐条理由 + 找过的路径 + 取回命令）；③ worker 崩/超时的（逐条 UNKNOWN + 点名，整跑红）；
- [x] **会红的判据**：在"缺便携构建/缺真资产"这类场景下跑 ⇒ 断言 rc=0 且那些用例被记为 **skip（带理由与取回命令）**，而不是 error；把 skip 路弄回会抛 ⇒ 红。
- [x] 全仓 `skipTest(` / `unittest.SkipTest` 逐处核一遍"在缺件场景下是否真的 skip"（不是只在装好的机器上绿）。

**保留的纪律**：skip 是产品的一部分 —— 它要在"东西没装好"时说清**缺什么、去哪拿**，而不是把责任推成 error。

## Comments

### 本轮（master 已并入的树上）的重跑证据

* 判据模块 `tests/test_run_all_skip_path.py`（5 条）在合并后的树上跑绿：`[RESULT] 通过 58，失败 0，出错 0，跳过 0，未判定 0`（含在 `--pattern "test_run_all_*.py" -j 2` 那 58 条里；`.dsh/evidence/criteria-run-all.txt`）。
* 缺件场景**真的 skip**：`MissingThingStillSkipsTest.test_a_missing_portable_build_skips_with_a_reason_and_a_retrieve_command` —— 在"便携构建不在"的夹具目录下跑**真** runner ⇒ `rc=0`、`跳过 4`、`出错 0`、结果文件里 `[SKIP-CENSUS] 跳过 4 条` + "找过的地方" + `cmd //c "tools\pack.bat" --build-only`，**且没有 `TypeError`**。
* 同类普查：`SkipCallSiteCensusTest` 逐行扫 `tests/` 与 `tools/` 里的 `skipTest(` 接收者，**不许是类或夹具**（只有绑在实例上才存在），合并后的树上命中 0 条。
* 反证（红 → 还原 → 绿，原始输出 `.dsh/evidence/counter-proof-merged.log`）：
  * 把 `tests/test_25_interleaved_tracks.py` 的 `raise unittest.SkipTest(` 改回 `_case.skipTest(` ⇒ `FAIL: test_no_skip_call_site_targets_a_class_or_a_foreign_receiver`、`Lists differ: ['…skipTest('] != []`；还原 ⇒ `OK`。
  * 把 `tests/portable_support.py` 的 `_skip(portable_build_reason(missing))` 改回 `_testcase.skipTest(…)` ⇒ `ERROR: test_the_helper_style_skip_calls_accept_a_class`（**缺件场景变成 error**，正是本票要修的那条）；还原 ⇒ `OK`。
* 正常场景：快档 1585 条 / 全量档 1644 条两次整跑都是 `跳过 0`（详见 06 页），用例数只增不减（计数账在 01 页）。