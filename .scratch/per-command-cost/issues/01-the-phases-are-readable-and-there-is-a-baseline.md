# 01: 分相读数与基准

**What to build:** 一条命令花在哪几相上，能从**一次真跑**里读出来（而不是靠"关掉某一步再量"的外部差分）；并且有一条可复跑的基准，把"这台机器上、这份真资产上、这 268 条命令的脚本"的逐条耗时记下来。这是本族其余每张票取证的地方。

**Blocked by:** None（可以立刻开始）

**Status:** done（实现 `ddfce90`，验收证据见文末 ## Comments）

- [x] 一台**无真窗口**的会话上能读到**按相累计**的耗时：编辑数据摘要 / 整份动作编码 / 视口装配 / 求值重放 / 状态与日志 / 大纲与活范围
- [x] 它**只在被点名时出现**：常规答案里一格都不带（照 `widgets` 那条"按需块"的既有口径；塞进每一条答案就是把"读一次"变成"每一条都在读"）
- [x] 一次真跑里，相位累计之和与同一条命令答案上的 `duration_ms` 同量级（成对上下界，只判行为与集合，不判措辞）
- [x] 基准可复跑：真资产 + 一份与那次试用**同形状**的 268 条脚本（同帧、同骨、同算式），逐条记 `duration_ms` 与相位分布
- [x] 基准与它的读数**不进测试**（它是取证工具，跑在验收与开发时）
- [x] 反证：把相位累计摘掉，那条读数的判据必须红
- [x] 不做：给每条命令的答案加一个常驻耗时字段

## Comments

**收账（分支 `pcc/01-phases`，实现 `ddfce90`；下面每一个数都带生产者）。**

形状：六个相位名（`edit_digest` / `motion_encode` / `viewport_assembly` / `evaluation_replay` /
`state_and_log` / `outline_and_live_range`）各记**两条**读数（`calls` / `ms`）。累加器只有一处实现
（`src/gui/phase_ledger.{h,cpp}`：一个文件内私有的累加器 + 一个 RAII 计时器 + 读 / 清 / 出 JSON 三处），
计时点各只声明一个局部对象；会话被换上来（`load_request` / `load_project`）或被清掉（`new_project`）时
清零。读数经一条**按需**的只读请求（op=`phases`）报出：逐 op 表一行、`control_port_phase_fields()` 一张表、
答案里只有问它的那条才带那一块（照 `widgets` 的先例；控制类那一封与其余普通答案里一格都不带）。

### 基准：一次真跑（醒着的机器）

生产者（原样跑的那条命令，工作树 `pcc-01`，2026-10-09T10:52Z 起、耗时 310.6 s）：

```
python tools/per_command_baseline.py --out C:/Users/korac/.playground/per-command-cost-out
```

它写的两份：`complex_edits.py`（279 行、268 条会话命令，与那次试用同帧 / 同骨 / 同算式；
sha256 前 16 位 `3fa16fac31cb43c1`）与 `per-command-baseline.json`（逐条读数 + 汇总 + 机器前提）。
268 条全部 `ok`，`sum_duration_ms=240818`、`sum_waited_ms=5464`、`failed_commands=[]`：

| kind | count | sum_ms | mean_ms | max_ms |
| --- | --- | --- | --- | --- |
| edit_pose | 111 | 141278 | 1272.78 | 2079 |
| keypose | 72 | 58214 | 808.53 | 3384 |
| set_frame | 68 | 33577 | 493.78 | 1369 |
| select_bone | 17 | 7749 | 455.82 | 481 |

相位和（同一份 JSON 的 `phase_sums_ms`）：`edit_digest` 110411.4 / `evaluation_replay` 95210.7 /
`viewport_assembly` 18010.9 / `motion_encode` 3816.3 / `outline_and_live_range` 547.0 /
`state_and_log` 14.4 —— 六相合 228.0 s，是那 240.8 s 的 **94.7%**。

一个括号的原始数字（同一次跑，命令 #40，`mmdm.session.edit_pose('py', 4.191232472983888)`）：
`duration_ms=808`、`queue.waited_ms=0`、`ok=true`，六相差 = `edit_digest` 5 次 488.95 ms /
`evaluation_replay` 2 次 168.19 ms / `viewport_assembly` 5 次 72.74 ms / `motion_encode` 1 次 29.48 ms /
`outline_and_live_range` 2 次 2.19 ms / `state_and_log` 15 次 0.05 ms ⇒ 和 **761.6 ms**（0.94 × duration_ms）。

机器前提（JSON 的 `premise` 那一格，原文）：`measured on an awake machine: Windows-11-10.0.29683-SP0, AMD64,
14 cpus (numbers move with the machine and with load - read a difference across two runs, not an absolute)`。

### 判据：`tests/test_102_command_phases.py`（快档，一台窗口跑完整串 op）

`mise run test --no-build --pattern "test_102_command_phases.py" -j 4` ⇒ 6/6 绿。模块自己打出来的原始读数
（先 print 后 assert，两处都是成对的上下界：相位和 ≥ duration_ms/5 且 ≤ duration_ms×5 + 50 ms）：

```
[T102] bracket set_frame: mmdm.session.set_frame(5)
[T102]   duration_ms=352 queue.waited_ms=62 ok=True refused=False
[T102]   edit_digest              calls=3    ms=251.1665
[T102]   motion_encode            calls=0    ms=0.0
[T102]   viewport_assembly        calls=3    ms=42.601
[T102]   evaluation_replay        calls=2    ms=6.0615
[T102]   state_and_log            calls=15   ms=0.0787
[T102]   outline_and_live_range   calls=1    ms=1.9097
[T102]   sum_ms=301.817 duration_ms=352 (sum over duration = 0.857)
[T102] bracket edit_pose: mmdm.session.edit_pose('py', 1.5)
[T102]   duration_ms=658 queue.waited_ms=62 ok=True refused=False
[T102]   edit_digest              calls=5    ms=407.2015
[T102]   motion_encode            calls=1    ms=22.8244
[T102]   viewport_assembly        calls=5    ms=61.8815
[T102]   evaluation_replay        calls=2    ms=101.6746
[T102]   state_and_log            calls=15   ms=0.0561
[T102]   outline_and_live_range   calls=2    ms=1.6913
[T102]   sum_ms=595.329 duration_ms=658 (sum over duration = 0.905)
Ran 6 tests in 4.784s
OK
```

一条 `run_script` 答案与一条 `phases` 答案的**顶层键集**：差恰好是 `[phases]`（少一格 / 多一格都点名；
`status` 与 `widgets` 的答案里都没有它）。六个名字在**没有会话**的时候也读得到（同一个形状）。
两条读数在**一个会话之内**的每一次读取之间只增不减。

**反证（真做：把计时器的析构改成什么都不记 ⇒ 重建 ⇒ 跑）**：

```
[RESULT] passed 3, failed 3, errored 0, skipped 0, unknown 0
[FAIL] …test_the_phase_sum_is_the_same_order_of_magnitude_as_the_command: read: the phases account for
       0.000 ms of a command whose own duration_ms is 399 (under a fifth of it: either the accumulation is
       not there any more, or the command's time is spent somewhere no phase counts)
[FAIL] …test_a_bracket_moved_at_least_one_of_the_two_readings: the edit bracket moved not one call count:
       {"edit_digest": {"calls": 0, "ms": 0.0}, … "viewport_assembly": {"calls": 0, "ms": 0.0}}
[FAIL] …test_a_phase_block_with_no_accumulation_turns_that_criterion_red: the control arm is red to begin
       with: ["set_frame: the phases account for 0.000 ms of a command whose own duration_ms is 399 …"]
```

还原（累计回到那一个析构里）⇒ 上面那一条 6/6 绿。永久的那条反证臂也在模块里
（`test_a_phase_block_with_no_accumulation_turns_that_criterion_red`：同一个判据函数喂给"六相全零"的那一份
必须红并点名它判的是哪个括号与哪两个数；控制臂先自证是绿的）。

### 三条档的复跑

```
mise run build                                   -> [OK] build/mmdm.exe（增量，19 个文件）
mise run test                                    -> passed 2133, failed 0, errored 0, skipped 0, unknown 0
                                                    tier=fast jobs=8 elapsed=173.9s
                                                    build/test-results/20261009T110101Z-fast-j8.txt
mise run test --tier self-test                    -> passed 217, failed 0, errored 0, skipped 0, unknown 0
                                                    build/test-results/20261009T110259Z-self-test-j8.txt
```

（自检档是因为这一票动了 `tests/run_all_collect.py` 的冷启预算表。`[MODULE] module=test_102_command_phases
cases=6 blocks=1 window_cold_starts=1 window_cold_start_budget=1`；`test_92_control_port` 仍是 22/22。）

### 边界 / 没做

* **相位读数不进常规答案**：它只出现在问它的那条答案里，一格都不进别处；也没有给每条会话命令加常驻耗时字段。
* **与派工单的一条出入（如实记）**：派工单说"在 `control_port_response_fields()` 里加一格 `phases`"。
  没照做，因为那与"照 `widgets` 先例**一模一样**"和"常规答案里一格都不带"直接冲突：`widgets` 那一块
  **本来就不在** `control_port_response_fields()` 里（判据 `tests/test_92_control_port.py` 把
  "普通答案的键集 == 响应字段表"**双向**判），把 `phases` 写进那张表 ⇒ 每条普通答案都得带上它，
  或者那条既有判据必须放宽。所以走的是 `widgets` 那条路：逐 op 表一行 + 自己那张块表
  （`control_port_phase_fields()`，同时进 `--api-json` 与包内文档渲染），块名只在"问它的那条答案"里出现。
* **清零没有被判据覆盖**：会话被换上来时累计清零是实现的契约（`load_request` / `load_project` /
  `new_project` 三处调同一个 `phase_totals_reset()`），但**没有**写成一条判据 —— 窗口启动期的那些计数是
  偶然量，拿它比大小会变成一条易碎的用例。判据里的单调那一条因此只判**一个会话之内**的读取。
* **没跑的档**：全量档（`--tier full`，含打包产物那几条）没跑；包内 `docs/CONTROL-PORT.md` 的渲染与
  `--api-json` 已由 `test_84_api_json_exit.py`（103 条）在仓库这一侧双向对账，包内那一份要等 `mise run pack`。
* **不动产品字节**：本票不改任何产物字节（PMX / VMD / ABC / manifest 一个都没动），也不改任何既有答案的语义。
