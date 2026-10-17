# 06: 换哈希实现（后备：先重量，再决定做不做）

**What to build:** 在懒算落地之后**重量一次**点名路径上的哈希代价（一条 ≥600 s 的读数、一条编辑命令点名求摘要的耗时、一次装载），把数写进票面，据此决定做不做"换实现"（SHA-NI 或系统实现）。做的话，**值逐位不变**（记录字节一条都不动）是它的正控。

**Blocked by:** 03

**Status:** landed（决定：不做 —— 读数与依据见下；bench 那格字面量修复也落在这一票）

- [x] 重量读数落在票面（带前提：哪一份二进制、什么负载、机器当时在干什么）。
- [x] 决定写清楚：做 / 不做，依据是哪个数。
- [ ] 若做：同输入的值逐位不变（拿落地前的值当参照），记录字节一条不动；至少一条反证（换回去值也要一样）。—— **不适用：决定是不做**；那一支要的正控与反证形状仍写在「"若做"那一支的形状」一节里，给将来重启这一票的人。
- [x] 若不做：把"为什么不值得"记在这里，并写清将来什么信号会重启这一票。

## 前提（下面三条读数共用；2026-10-11，工作树 `.dsh/wt/dod-06`）

* **被量的二进制**（一份开发版；跑完复核 sha 未变）：`build/mmdm_gui.exe` sha256 = `b624e8a46f0d4fb7e3c5b5cebc23cdceb686da6d42e1e54c0a5c6d230d4553fa`（三条读数里的窗口进程都是它）；`build/mmdm.exe` sha256 = `3b45b24fae6d1f8726905010806da2e4c06b23d53217ed44c94c4b592bc59687`。
* **负载**：`MMDM_TEST_LOAD="one bench run alone in the dod-06 worktree: no build, no test, no other measurement lane ran beside it; the desktop session stays live (the DSH node.exe + browsers are resident) and bench opens its own Qt windows"`（bench 文件头 `load` 那一格逐字如此）。机器当时在干什么：这三条读数**由这一次跑独占**（父车道声明在此期间不跑重活，也没有并行的构建 / 测试 / 别的测量车道）；常驻的是 DSH 会话自己的 `node.exe` 与浏览器进程；第一条读数真的开了一台 `QT_QPA_PLATFORM=windows` 的真窗口。
* **机器**（bench 文件头的机器面，同一台机器同一天量的）：`Windows-11-10.0.29683-SP0 (AMD64)` / `Intel(R) Core(TM) Ultra 5 225H` / `14 (os.cpu_count)` / `3686 MHz`（注册表标称）/ `powercfg /getactivescheme: … 381b4222-f694-41f0-9685-ff5bb260df2e (平衡)` / `machine-awake = yes`（0.25 s 探针里墙钟与单调钟差 0.000001 s）。
* **资产**：`miku.pmx` 1 799 172 B + `lamb-long.vmd` 1 718 144 B（会话 `state`：206 根骨 / 25 164 顶点 / 15 037 键）。
* **读数怎么取的**：相位账 = 控制端口 `{"op": "phases"}` 两次读之差（按名字取 `calls` / `ms`）；handovers = `{"op": "widgets"}`；点名 = 会话命令 `mmdm.session.digest('edit_data', 'None', 'None', 'None')`；每条请求自己等的那一段 = 端口答案里的 `duration_ms`。
* **逐字命令**：
  * 第一条：`python .dsh/tmp/dod06-named-digest-cost.py --seconds 600 --period 10 --quiet 30 --out .dsh/tmp/dod06-named-digest-readings.json`（17:48:34Z → 17:59:08Z）
  * 第二条：`python .dsh/tmp/dod06-edit-bracket.py --repeats 3 --out .dsh/tmp/dod06-edit-bracket-readings.json`
  * 第三条（bench）：`MMDM_TEST_LOAD="…（上面那一句）" mise run bench --label dod-06-decide`
  * 前两条用的两个脚本是这一次跑的临时器具（住在 `.dsh/tmp/`，未入库；它们只发产品自己的会话命令，不 import 产品、不改产品）；原始读数各自落在那两个 `.json` 里。

## 1 一条 ≥600 s 的读数（真窗口 + 实时预览，括号里按周期点名）

脚本 stdout 的原始行（逐字）：

    [DOD06] assets: model=…\.dsh\tda\miku.pmx (1799172 B) motion=…\.dsh\lamb\lamb-long.vmd (1718144 B)
    [DOD06] exe mmdm.exe sha256=3b45b24fae6d1f8726905010806da2e4c06b23d53217ed44c94c4b592bc59687
    [DOD06] exe mmdm_gui.exe sha256=b624e8a46f0d4fb7e3c5b5cebc23cdceb686da6d42e1e54c0a5c6d230d4553fa
    [DOD06] quiet stretch 30.00s: edit_digest={"calls": 0, "ms": 0.0} resident={"calls": 638, "ms": 960.0001} assembly={"calls": 638, "ms": 1827.9629}
    [DOD06] long stretch 600.0s: 60 named request(s), edit_digest={"calls": 60, "ms": 6279.6129}, resident={"calls": 12521, "ms": 19283.1759}, assembly={"calls": 12521, "ms": 34684.4007}, handovers 684 -> 13205

静置那一段（30.00 s，括号里**一条请求都没有**）：`edit_digest` **0 次 / 0.0 ms**，而世界走了 638 拍（960.0001 ms）、装配 638 次（1827.9629 ms）、handovers 43 → 680。

长那一段（600.0 s，每 10 s 点名一次 ⇒ 点名 60 次）：

* **那条请求自己等的那一段**（端口答案的 `duration_ms`，含点名之外的会话命令开销）：min 154 / 中位 163 / max 229 ms，60 次合计 10 055 ms。
* **点名那一下**（相位账 `edit_digest` 那一格，每一次恰好 1 次调用）：min 100.0178 / 中位 104.7414 / max 107.7534 / 均 104.6602 ms；60 次合计 **6 279.6129 ms** ⇒ **104.660 ms/次**（普查给的参照 76–107 ms/次，今天落在上沿）。
* 那 60 次交回的 64 位**全部是同一个值**：`922f2b9c775455baf916d59bb03cfd7d1e3403bca2543fee8f009cc9df41e418`。
* **默认路径一条都不算**：这一段里 `edit_digest` 的 `calls` **恰好等于我点名的次数**（60 = 60），没有第二次；那 6.28 s 占这一段墙钟的 **1.05%**。
* 世界那边（与摘要无关，但同一括号里读到的）：`real_time_world_advance` 12 521 拍 / 19 283.1759 ms = **20.87 拍/s、1.5401 ms/拍**；`viewport_assembly` 12 521 次 / 34 684.4007 ms = **2.7701 ms/次**；handovers 684 → 13 205（+12 521，与拍数一致）。
* 那一段里每 60 s 的一次相位读数（`calls` / `ms` 都是**从长那一段起算**的累计差）：

        tick at 60.05s:  resident={"calls": 1924, "ms": 2943.1652}  assembly={"calls": 1926, "ms": 5502.6525}  edit_digest={"calls": 9,  "ms": 941.5096}   handovers=1941
        tick at 120.10s: resident={"calls": 3177, "ms": 4882.1157}  assembly={"calls": 3179, "ms": 9001.8494}  edit_digest={"calls": 15, "ms": 1570.4335}  handovers=3194
        tick at 180.13s: resident={"calls": 4430, "ms": 6817.0093}  assembly={"calls": 4432, "ms": 12476.8249} edit_digest={"calls": 21, "ms": 2197.0028}  handovers=4449
        tick at 240.15s: resident={"calls": 5683, "ms": 8748.6865}  assembly={"calls": 5685, "ms": 15958.8917} edit_digest={"calls": 27, "ms": 2827.1838}  handovers=5700
        tick at 300.18s: resident={"calls": 6933, "ms": 10694.5974} assembly={"calls": 6935, "ms": 19422.5637} edit_digest={"calls": 33, "ms": 3453.5855}  handovers=6952
        tick at 360.23s: resident={"calls": 8187, "ms": 12618.3006} assembly={"calls": 8189, "ms": 22877.784}  edit_digest={"calls": 39, "ms": 4085.1935}  handovers=8204
        tick at 420.25s: resident={"calls": 9437, "ms": 14523.5479} assembly={"calls": 9439, "ms": 26318.1762} edit_digest={"calls": 45, "ms": 4713.5}     handovers=9455
        tick at 480.27s: resident={"calls": 10690, "ms": 16415.2489} assembly={"calls": 10692, "ms": 29738.1824} edit_digest={"calls": 51, "ms": 5344.7288} handovers=10709
        tick at 540.28s: resident={"calls": 11943, "ms": 18361.495} assembly={"calls": 11945, "ms": 33196.7958} edit_digest={"calls": 57, "ms": 5969.2344} handovers=11960

## 2 一条编辑命令点名求摘要的耗时（编辑前后各一次，那个括号）

脚本 stdout 的原始行（逐字，`--repeats 3`）：

    round 0: wrote 12.3456789 | name#1 run=181 ms phase={"calls": 1, "ms": 102.7237} value=922f2b9c775455ba | edit run=157 ms phase={"calls": 0, "ms": 0.0} ok=True | name#2 run=182 ms phase={"calls": 1, "ms": 103.8088} value=d7269bb323e14e88
    round 1: wrote 12.3457789 | name#1 run=156 ms phase={"calls": 1, "ms": 104.9197} value=d7269bb323e14e88 | edit run=101 ms phase={"calls": 0, "ms": 0.0} ok=True | name#2 run=178 ms phase={"calls": 1, "ms": 104.7394} value=a2b9c15f1b13ae3b
    round 2: wrote 12.345878899999999 | name#1 run=161 ms phase={"calls": 1, "ms": 103.6061} value=a2b9c15f1b13ae3b | edit run=97 ms phase={"calls": 0, "ms": 0.0} ok=True | name#2 run=163 ms phase={"calls": 1, "ms": 104.2842} value=bc309977c5554042

* **每次点名**（相位账那一格）：102.7237 / 103.8088 / 104.9197 / 104.7394 / 103.6061 / 104.2842 ms ⇒ **min 102.72 / max 104.92 / 均 104.01 ms**（普查给的参照是 ~76–107 ms/次）。
* 那两条点名请求自己等的那一段（端口 `duration_ms`）：156–182 ms（多出来的是会话命令与答案序列化的固定开销，不是哈希）。
* **编辑命令自己 0 次**：括号里 `edit_digest` 的 calls 差在三次编辑上都是 **0**（0.0 ms）——一条常规编辑命令一遍摘要都不算。
* 前后两个 64 位**不同**（`922f2b9c…e418` → `d7269bb3…` → `a2b9c15f…` → `bc309977…`）：这个括号仍然是"数据变了没有"的有效见证。

## 3 一次装载（open_model / open_motion）

    [DOD06] bracket open_model/alone       run=99 ms  wall=210.17 ms  edit_digest={"calls": 0, "ms": 0.0}
    [DOD06] bracket open_motion/alone      run=219 ms wall=346.585 ms edit_digest={"calls": 0, "ms": 0.0}
    [DOD06] bracket open_motion/with-name  run=327 ms wall=398.72 ms  edit_digest={"calls": 1, "ms": 104.8129}

* **不含点名**：`open_model` **99 ms**、`open_motion` **219 ms**，两个括号里 `edit_digest` 都是 **0 次 / 0.0 ms**（普查里"每次装载 107 ms"那一笔今天不再付）。
* **含点名**（同一条请求里再点一次名）：**327 ms**，其中点名那一下 **104.8129 ms**。

## 4 一次 `mise run bench`

结果文件（本工作树）：

* `build/bench-results/20261011T180441Z-dod-06-decide.txt`（人读 169 行）
* `build/bench-results/20261011T180441Z-dod-06-decide.jsonl`（机读孪生 128 行，同一记录器）

结论：**绿**。`[RUN] items=7 measured=7 void=0 invalid=0 elapsed=65.481s`；文件头 `premises = complete: every machine premise was measured for this run`；`load` 那一格逐字见上；`exe-sha256` / `window-exe-sha256` 与上面两个 sha 逐字相同；**没有条目没读数、没有控制臂红、没有前提缺一格拒绝跑**。

**第一次跑（未改一行之前）是 exit 13**：`benchmarks/cost_vs_project_size.py` 里 `edit_excess_over_digest_growth` 的 `command` 那一格今天**不是字面量**（`" | ".join(edit_script(i)… for i in range(EDIT_REPEATS))`，票 02 那一笔改出来的），而收集器读的是 AST、不 import 模块 ⇒ 整跑被拒、一条都没量、也没写结果文件。原始判词：

    [FAIL] the declaration registry is broken: cost_vs_project_size: BENCH_ITEMS entry 2: argument 3 (command) is not a string literal: it has to be spelled out in the source, because the collection reads the declaration without importing this module
    [FAIL] the declaration registry is broken: cost_vs_project_size: edit_excess_over_digest_growth: its command line is empty (every item carries the verbatim command line it ran)
    [FAIL] bench failed (exit 13: the bench segment; see the [FAIL] lines above)

本票把它改成**字面量**（内容与 `edit_command_line()` 今天交回的那一行逐字相同，`identity_problems()` 当场与它对该行），于是第二次跑绿；改的只有那一格，量到的命令一条没动。

改完之后那条"身份"检查仍有牙（反证：把两边喂成不同的字符串，逐字跑一次 `identity_problems()`）：

    declared == the ran line : True
    counter-proof (one value changed in the ran line): edit_excess_over_digest_growth: the product commands this item really ran are not the ones its declaration spells: ran "…edit_pose('py', 1.0)…", declared "…edit_pose('py', 12.3456789)…"
    counter-proof (the ran line as it was BEFORE ticket 02 named the digest): … ran "mmdm.session.edit_pose('py', 12.3456789)", declared "mmdm.session.digest('edit_data', …"

这一改落在**读数机器**上，所以按纪律跑了自检档（`mise run test --tier self-test`，同一棵树）：

    [INFO] tier=self-test jobs=8 pattern=test_*.py elapsed=108.4s perf=7
    [RESULT] passed 256, failed 0, errored 0, skipped 0, unknown 0
    [FILE] build/test-results/20261011T180744Z-self-test-j8.txt

**票 02 改了、当时没能实测的那一条待测项这次量到了**（`[READING]` 原始行，min-of-4 每档）：

    [READING] item=edit_excess_over_digest_growth key=duration_ms_scale_1x value=320
    [READING] item=edit_excess_over_digest_growth key=duration_ms_scale_2x value=381
    [READING] item=edit_excess_over_digest_growth key=duration_ms_scale_4x value=500
    [READING] item=edit_excess_over_digest_growth key=edit_digest_ms_scale_1x value=168.8003
    [READING] item=edit_excess_over_digest_growth key=edit_digest_ms_scale_2x value=227.9121
    [READING] item=edit_excess_over_digest_growth key=edit_digest_ms_scale_4x value=344.2459
    [READING] item=edit_excess_over_digest_growth key=excess_ms_scale_1x value=151.2
    [READING] item=edit_excess_over_digest_growth key=excess_ms_scale_2x value=153.088
    [READING] item=edit_excess_over_digest_growth key=excess_ms_scale_4x value=155.754
    [READING] item=edit_excess_over_digest_growth key=digest_growth_ms value=175.446
    [READING] item=edit_excess_over_digest_growth key=excess_growth_ms value=4.554
    [READING] item=edit_excess_over_digest_growth key=allowed_excess_growth_ms value=43.861
    [READING] item=edit_excess_over_digest_growth key=reported_edit_call value=mmdm.session.edit_pose('py', 12.3456789)
    [READING] item=edit_excess_over_digest_growth key=reported_edit_scale value=4x

每一档那个括号里有**两次点名**：168.8003 / 227.9121 / 344.2459 ms 各是两次之和 ⇒ **84.4 / 114.0 / 172.1 ms 每次**（1x = 15 038 键 / 2x = 30 076 / 4x = 60 152，每档 `calls` 都是 2）。控制臂 0 条问题、反证臂 1 条（"改动前那个形状"必须红）——见结果文件里那两行 `control arm` / `red arm`。

同一跑里其余几条与本票相关的读数（`[READING]` 原始值）：

    read_only_command_slope: duration_ms=23（4x）; 1x=20 / 2x=23 / 4x=23; slope_us_per_key_1x_to_2x=0.199495; slope_us_per_key_2x_to_4x=0.0（闸 0.5）; control arm 0 problems; red arm 2 problems
    command_phase_magnitude: duration_ms=637; phase_sum_ms=1196.3134; phase_sum_over_duration=1.878; phase.edit_digest.calls=0; phase.edit_digest.ms=0.0; phase.viewport_assembly.calls=2 / ms=599.7081; phase.evaluation_replay.calls=2 / ms=594.1982
    segment_ratio_of_the_catch_up: first_visit_ms=1186 / second_visit_ms=168 / segment_ratio=0.142（闸 3.0）; control pass; counter-proof red as it must be
    read_only_appearance: duration_ms=20    read_only_evidence: duration_ms=24
    the_replay_account_in_the_two_previews: real-time replay ms [13.1948, 13.1297, 12.3715] / export [103.0929, 439.0448, 834.8915]; growth 0.9376（≤2.5）/ 8.0984（≥4.0）; apart=67.4851; share=-0.0011; 五条反证臂全红

## 决定：不做（不换 SHA-NI / 系统实现）

**依据的数（三格）**：

1. **热路径上一条摘要都不算，今天量得到**：30 s 静置 0 次；600 s 里 `edit_digest` 的 `calls` **恰好等于我点名的次数**（60 = 60）；一条编辑命令自己 **0 次**；一次装载 **0 次**。换实现只动"点名那几次"。
2. **点名那几次的量级**：一次 **104.660 ms**（编辑数据 11.0 MB，60 次读数 min 100.02 / max 107.75）；那 600 s 里点名 60 次共 **6.28 s = 1.05%**；一次装载 99 / 219 ms 里摘要占 **0 ms**；bench 的 4x 档一次点名 172.1 ms，而那条待测项的判据量的是"除摘要之外的账"：**151.2 → 155.8 ms（涨幅 4.6 ms）**，摘要自己是 **168.8 → 344.2 ms** —— 这条路径上唯一还贵的东西就是那几次点名本身，而它已经不被任何热路径复用。
3. **代价落在被记账字节那一族的唯一实现上**：这份 sha256（`src/report/sha256.cpp`，标量一份、无 CPU 分发）同时是 manifest 每一格、产物与它的证据、夹具、截图对账那一族用的**同一个**实现；换它要带"值逐位不变 + 记录字节一条不动"的正控，还要给 C++ 面立一条"全仓只有一份实现"的口径（今天那条守卫只扫 Python 面；票 10 正在收第二份）。**买到的**：每次点名省 ~70 ms（乐观上限，按硬件 SHA 的吞吐量级把 104.7 ms 压到 ~20–30 ms 估的，未实测）——消费者是探针 / dump / 打包验收 / agent 脚本，一次跑几次到几十次 ⇒ 一次交付级跑动省下 **<1 s**，用户看不见。

**为什么不值得（一句话）**：这条票的收益只可能出现在"有人点名"那几次上，而那几次已经不决定任何热路径；花在这上面的每一分复杂度都落在被记账字节那一族的唯一实现上，而那一族的值必须逐位不动 —— 风险与收益不在一个量级。

**将来什么信号会重启这一票**（出现任一条就回来重量一次）：

* **点名那一族重新接进热路径**：相位账里 `edit_digest` 的 `calls` 在**默认路径**（任意只读命令 / 常驻那一拍）上非零，或面板 / 窗口开始按拍读它。
* **被记账字节那一族成为交付瓶颈**：bake / export / manifest 的墙钟里 sha256 占到一个可观份额（大产物），或 `mise run pack` 的对账成为一次交付的主成本。
* **单次点名的输入规模涨一个量级**：多模型 / 整工程级动作（100 MB 级）让一次点名从 ~0.1 s 进到秒级，或某条验收跑动因为点名从 <1 s 变成 >10 s。
* **瓶颈落在"喂法"而不是"算法"**：11.0 MB 走 ~1.1×10⁶ 次 `update()`（均 9.7 B/次）——如果将来贵的是这些调用开销，那要改的是**喂法（记录值的定义）**，不是换算法（ADR-0038 第 5 条：改喂法属于重钉记录字节那一类，另立一票）。
* 反向信号（会**取消**重启）：点名的消费者继续减少（例如打包验收改成只按身份对账）⇒ 这条票的价值进一步趋近于 0。

### "若做"那一支的形状（本票不做，写在这里给重启它的那一票）

* **正控 1：同输入的值逐位不变。** 参照值（本票今天在这台机器上读了 60 + 6 次，全是这一个）：`miku.pmx + lamb-long.vmd` 的 `edit_data` = `922f2b9c775455baf916d59bb03cfd7d1e3403bca2543fee8f009cc9df41e418`（三个作用域各自的参照值见票 01 的复核）。硬件 / 系统实现给出的是同一个 64 位（SHA-256 是函数），所以这条正控应当是"逐位相同"而不是"近似"。
* **正控 2：记录字节一条不动。** 写出那一族（manifest 每一格 / 产物与证据 / 夹具 / 截图）的字节与它们的 sha 一格不许动：`mise run pack` 的 zip 与 `manifest.json` 每一格 sha 逐条对账，字节墙 0 条不同。
* **反证：喂坏一位必须红。** 把实现的某一轮常数 / 某一处置换改坏 ⇒ "值与参照逐位相同"那条判据必须红并点名（期望的 64 位、拿到的那一个）；两个实现（标量与 SIMD）在同一次跑里对同一批字节交回的值必须逐位相同。
* **口径**：C++ 面"唯一一份 sha256 实现"那句话要么在那一票里变成可判的（像 Python 面 `tools/check_sha256_implementations.py` 那样），要么显式登记这次是特例。

## Comments

- 落地：分支 `feat/dod-06-faster-hash-implementation`（`5a5634d` + `a1b9887`），已 fast-forward 进 main。
- 两个提交：`5a5634d` = `benchmarks/cost_vs_project_size.py` 里 `edit_excess_over_digest_growth` 的 `command` 那格改回**字面量**（票 02 改过它、当时没能实测；改前收集器读 AST 拒绝整跑，**exit 13、一条没量、不写结果文件**；改后与 `edit_command_line()` 逐字相同、`identity_problems()` 当场对账，只有那一格）；`a1b9887` = 票面读数 + 决定。
- **范围裁决（tech lead）**：那格字面量修复**算本票**（它是"把 bench 跑出来"的前置，也是票 02 欠下的账），不另立票。
- 复核（tech lead）：`--tier self-test` 在合并后的 main 上 `256 passed / 0 failed`（`build/test-results/20261011T181152Z-self-test-j8.txt`，这一档就是读数机器那半边）；值逐位不变的正控在最终 main 上再跑一遍：`edit_data 922f2b9c…e418`、`viewport_batch 30f4e0d2…4d54`、帧 5 `84586212…5c43` 与未改动的基逐字相同。
