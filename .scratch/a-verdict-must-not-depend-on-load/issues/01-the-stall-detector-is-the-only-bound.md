# 01: 停滞检测成为唯一那道界

**What to build:** 整跑只剩**一道**防卡死的界，而且它判的是「整跑有没有在推进」，不是「这一块花了多久」：计时器只有一个，**任何一次新块启动都把它清零**；没有任何新块启动已经满 360 s ⇒ 杀掉**当时所有还在运行的块**，整块用例记**未判定**（不是判定为否）。

今天那两条块级界（每块 1800 s、把声明问回来的那条 300 s）删掉，不留第二道界。那个 360 s 是一条**扁平常数 + 登记理由**（按实测锚：最重的一块按冷启表算是 ~80 次窗口启动，360 s ≈ 4.5×），**不按模块做第二张墙钟表**；它像既有的两个环境覆盖口子那样可以被覆盖 —— 自检档那条反证不许真等 360 s。

**Blocked by:** None (can start immediately)

**Status:** landed（bc8af9fe）

- [ ] 计时器只有一个，复位条件**只有**「新块启动」：不向块询问、不读块写的产物、不到块级分计时器。
- [ ] 达界时杀掉当时所有还在运行的块，整块记未判定（判词点名「没有任何新块启动」这件事与那个数）。
- [ ] 那两条块级界删掉；全仓不再有第二条机器级墙钟界。
- [ ] 常数有登记理由（实测锚 + 余量）与可覆盖的环境口子。
- [ ] 反证：一条**故意卡死**的假模块（阻塞在一个没有对端的读上，不取时间）被杀 ⇒ 整块未判定并点名它；反证本身不真等 360 s。

## tech lead 复核与收账（landed）

**Status: landed** —— main 上一笔 `bc8af9fe`（开工先 rebase 到 `ef9b3463`；原分支尖 `1f3dd51a`；rebase 时 `tests/run_all_report.py` 的 import 撞了一处冲突，我按两边意图合并：删 `WORKER_TIMEOUT_ENV/SECONDS` 与 `LOAD_ENV`、留 01 加的 `stall_timeout_text`）。工作树 `../mmdm-wt-load-01` 退休。

- **我独立复核的**：①`StallWatch` 与 `run_one_block`/`schedule` 逐行读过 —— 计时器只有一个、复位点只有 `block_started` 一处（不向块询问、不读块产物、无块级计时）、不到界或"没有还在跑的块"都不判、被杀块的判词在 `[CASE]` 行 / 转录 / stdout 三处同源（`block_note` 先念它）、"赶在刀落下之前交了账"的那一块把已被证伪的判词丢掉；②`WORKER_TIMEOUT` / `PLAN_TIMEOUT` 全仓 0 处；③新版判据模块（`test_run_all_stall` 等）**一处都不取时间**（连 `import time` 都没有）；④**我自己的现场**（真 runner + 假仓库里一条卡死在 `conn.recv(1)` 上的用例，`$MMDM_TEST_STALL_TIMEOUT=2`）：`RUNNER_RC=1`、`[BLOCK] module=test_aaa_blocks block=beta rc=1 elapsed=2.0s cases=1`、`[CASE] … test_case_2 status=unknown reason=no new block has started for 2.0s (the limit is 2s; $MMDM_TEST_STALL_TIMEOUT can override it) …`、已经交账的 alpha 那一块 `rc=0` 不受影响、文件头 `stall-timeout = 2s (overridden by $MMDM_TEST_STALL_TIMEOUT)`。
- **集成读数（landed 的 main 上）**：快档 `2772/0/0/0/0`（`build/test-results/20261016T141325Z-fast-j8.txt`，260.7 s）；自检档 `270/0/0/0/0`（`build/test-results/20261016T141656Z-self-test-j8.txt`，198.5 s）。
- **我拍的**：
  1. **口子改名 `MMDM_TEST_STALL_TIMEOUT`：认**（票面要的是"同族"= 同形状；旧名随那条界一起消失）。
  2. **"第一个块启动之前没有界"：按票面执行，我认，并记进 `plan.md` 的边界一节** —— 前置打包阶段 / 规划子进程 / 数桶子进程现在都没有界，挂了就是一直等（那时还没有块可判）。这是"只剩一道界"的必然代价；要收它就得再立一道界，那是另一件事，等用户发话。
  3. **"块不断启动 ⇒ 不误伤"那一半只做进程内、判据自己给钟那一臂 + 一条真进程控制组：认** —— 真进程上要有辨别力就得把界压到接近单块耗时，而那正是控制组假红的地方；它把理由与实测余量写在模块 docstring 里了。
  4. `tests/run_all_harness.py` 的 `timeout=900`：不在它清单里，我判给**票 02**（那个文件本来就是 02 要改的 harness）。
  5. `tests/test_run_all_perf.py` 里那一处 docstring 的旧口子名：**算这一票的**（改的是被删掉的名字，留着就是指向不存在的口子）。
