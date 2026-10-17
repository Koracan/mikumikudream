# 08: 代价不再随工程规模长

**What to build:** 同一份小脚本在 1× / 2× / 4× 规模上跑，逐条耗时的**斜率**落在噪声内——这条判据进**快档**（用合成的放大样本），不靠真资产的分钟级跑法。

**Blocked by:** 01

**Status:** done（实现 `tools/mmd_harness/scale_motion.py` + `tests/test_109_the_cost_stops_growing_with_the_project_size.py`；验收证据见文末 ## Comments）

- [x] 动作侧生成器能造任意轨道 × 帧数（既有那个可用的倍数旋钮之上包一层），且样本里**每次真的改值**（避开"键值没变会短路"那个坑）
- [x] **斜率判据**（快档、秒级）：只读命令与编辑命令的耗时斜率都落在噪声内（今天的线性是 2.2 µs/键；改完必须变平）
      ⇒ 只读命令**平了**（实测 ±0.17 µs/键 以内）；编辑命令**不能**平（它必须把改前 / 改后两份数据各摘要一遍，
      那是值契约）—— 见下面那条**上报**，落在判据里的那一半是"除摘要之外没有第二笔随键数长的账"。
- [x] **成对读数**：同一份脚本在两个规模上各跑一次、比两次读数（照既有的"同一格两次读数相减"先例）
- [x] 几何轴用**真资产**（206 骨 / 25164 顶点）当固定点，用 01 的分相读数证它不再随规模长；**不造**模型侧倍数样本
- [x] 反证：在改之前的状态上跑，斜率判据必须红
- [x] 写明机器前提；墙钟上限型读数**先 print 原始秒数再 assert**

## Comments

**裁决（tech lead，2026-10-09）：上报的那一条照提案落地。** 编辑命令的耗时**不能**平，因为「编辑数据摘要」的值与算法是契约（本族只把**遍数**从 4 降到成对），改前/改后各一遍是写回缝与篡改探测的入口；要让它平只能换掉那份摘要本身，那是另一张票、动的是值契约，已登记进规格 §六。所以落在本票判据里的那一半是「**除摘要之外没有第二笔随键数长的账**」（`duration_ms − edit_digest.ms` 的涨幅 ≤ 0.25 × 摘要自己的涨幅）—— 这是这条契约在那个层上能judge的最强形状，不是放宽。

**收账（分支 `pcc/08-slope`；下面每一个数都带生产者，机器前提写在前面）。**

### 0. 上报一件（派工单要求：不悄悄放闸）：**编辑命令的斜率不能平**

一条真的改了值的编辑命令**必须**把改前 / 改后两份数据各摘要一遍（写回缝的 `before_sha256` / `after_sha256`，
它同时是"数据变了、算子一次都没跑"那条篡改探测的入口）——那份摘要要走整份 Scene（源字节 1.8 MB +
25164 顶点 + 100233 索引 + 全部键），所以它**随键数线性**；编辑命令的耗时因此不可能落在噪声内。
本跑实测（一台离屏窗口、同一个真模型、三档样本，取重复里最小的那一次）：

| 档 | 键数 | duration_ms | `edit_digest` | 减掉那两遍摘要之后 |
| --- | --- | --- | --- | --- |
| 1x | 15038 | 310 | 2 次 152.2 ms | **157.8 ms** |
| 2x | 30076 | 342 | 2 次 188.7 ms | **153.3 ms** |
| 4x | 60152 | 404 | 2 次 291.0 ms | **113.0 ms** |

（验收那一跑；隔离跑的那一跑同量级：duration 298 / 340 / 444 ms、摘要 133.8 / 187.6 / 318.9 ms、
最后一列 164.2 / 152.4 / 125.1 ms —— 两跑的结论一样。）

两档之间的斜率：**duration ≈ 2.1 µs/键**，而它里面那两遍摘要自己 ≈ 3.1 µs/键 —— 摘要的涨幅比整条命令的涨幅
还大，所以**除摘要之外那一半是平的**（最后一列 4x 比 1x 还**小** 44.8 ms）。改动前那个形状是 **9.9 µs/键**
（notes-scale §6 的同一份 `edit_pose@0`：616.4 / 728.1 / 1064.6 ms）。

**落在判据里的编辑那一半**：`excess_ms = duration_ms − edit_digest.ms` 的涨幅 ≤ 0.25 × 那份摘要自己的涨幅
（实测 4x−1x = **−44.8 ms**，允许 34.7 ms；隔离跑 −39.1 ms / 允许 46.3 ms）。**没有为了好看放宽任何一个数**：编辑命令的总斜率仍然是正的，
判据自己把那一半点名成摘要、也点名了它随键数长。

**提案（等拍板）**：如果要把"编辑命令也平"变成一条真的判据，唯一的路是让那份摘要不再走整份数据
（例如只摘要"这次改了哪些轨 / 哪些键"并另立一条能红的篡改探测），那是**另一张票** —— 它动的是值契约，
不是这条斜率。

### 1. 形状：动作侧生成器 + 三档样本

* 生成器 `tools/mmd_harness/scale_motion.py`：`build_sample()` 造**任意轨道 × 任意帧数**，
  `build_scales()` 把每轨键数乘 1× / 2× / 4×、**帧域与轨道数不动**。它是 `tools/mmd_harness/vmd.py`
  （111 字节骨记录的唯一写侧）之上的一层，不新写第二份字节布局。
* **每次真的改值**：每个键的平移值由（轨道，键）算出、落在 [0, 1)；判据脚本写进去的是生成器给的
  `PROBE_VALUE = 12.3456789`（在 [0, 1) 之外，结构上撞不上）。**同一次运行里的两次编辑写的不是同一个数**
  （12.3456789 / 12.3457789）—— "把同一个值再写一遍"是写回缝的短路（`wrote_edit=false`，这一段一个字节
  都不重算），第一版判据就是踩在这上面红的（`undo_depth 1 -> 1`），改完才成为真的编辑。
  真跑那一半也判：每个编辑括号撤销深度真的涨一格、`edit_digest` 真的算两遍。
* **样本落在哪**：判据**自己的临时根**（`tests/tmp_root.py` 那唯一一个根）：
  `build/test-tmp/test_109_the_cost_stops_growing_with_the_project_size/samples/`。
  它们是**生成的证据**，不进 `assets/fixtures`（那棵树被 `tests/test_02_fixtures.py` 整棵逐字节对死）。

| 样本 | 轨道 | 每轨键数 | 键数 | 字节 | 帧域 |
| --- | --- | --- | --- | --- | --- |
| `scale-1x.vmd` | 206 | 73 | 15038 | 1669280 | 0..7191 |
| `scale-2x.vmd` | 206 | 146 | 30076 | 3338498 | 0..7191 |
| `scale-4x.vmd` | 206 | 292 | 60152 | 6676934 | 0..7191 |

轨道 = 真模型（`mmdm.exe inspect` 读出来的 206 条骨名，去重后 206 条），几何那一轴因此三档同值；
**模型侧的倍数样本一份都没造**（本票不做）。

### 2. 判据：`tests/test_109_the_cost_stops_growing_with_the_project_size.py`（快档，7 条）

跑法：`mise run test --no-build --pattern "test_108*.py" -j 4` ⇒ **7/7 绿**，整跑里
`[MODULE] module=test_108_... cases=7 blocks=1 window_cold_starts=1 window_cold_start_budget=1`（**一次**窗口冷启）。

机器前提（模块自己打出来的那一行）：`Windows-11-10.0.29683-SP0` / 14 cpu / 离屏窗口（没有真窗口）/
**醒着的机器**；真资产 `.dsh/tda/miku.pmx`（206 骨 / 25164 顶点）。
读数都是**成对的**：一个括号 = 读一次 `op=phases` → 跑那段脚本 → 再读一次；每档取重复里最小的那一次
（干扰最少的那一份），**每一次原始读数都打出来**。

**(a) 只读命令那一段**（三档上逐字相同的 `mmdm.session.select_bone(0)` + `mmdm.session.set_frame(0)`，
3 次重复）：

| 档 | 键数 | 三次 duration_ms | 取最小 |
| --- | --- | --- | --- |
| 1x | 15038 | 32 / 30 / 29 | **29** |
| 2x | 30076 | 30 / 32 / 30 | **30** |
| 4x | 60152 | 28 / 45 / 38 | **28** |

斜率：1x→2x **+0.0665 µs/键**、2x→4x **−0.0665 µs/键**（闸 0.5）。隔离跑（`20261009T152038Z`）与
整跑里的另两跑同量级：24 / 24 / 23 ms ⇒ 0.0000 / −0.0332 µs/键、35 / 34 / 29 ⇒ −0.0665 / −0.1662。
**三档之间的差就是那个每次调用的地板本身的抖动**（±1–2 ms）；**被换掉的那个形状是 2.2 µs/键**
（notes-scale §6），四倍规模 ⇒ 差 ~100 ms。

**(b) 那四相在常规命令里一个都不动**：9 个只读括号（3 档 × 3 次）里
`edit_digest` / `motion_encode` / `viewport_assembly` / `outline_and_live_range` 的 `calls` 差**全是 0**。
（一条常规只读命令整条只有 `state_and_log` 在动：14 次、0.03 ms。）

**(c) 编辑那一段**（见 §0）：`duration_ms − edit_digest.ms` 的涨幅 −44.8 ms，允许 34.7 ms（0.25 × 摘要的 138.8 ms）。

### 3. 反证（**真做两遍**：改源码 ⇒ 重建 ⇒ 跑 ⇒ 贴红 ⇒ 还原 ⇒ 重建；另有三条常驻臂）

**(1) 把"每条命令的尾巴都算一遍编辑数据摘要"放回去**（`TimelineSession::edit_digest()` 的版本记忆摘掉 +
`AppSession::finish()` 加回 `(void)session_->edit_digest();`）⇒ `20261009T150910Z-pattern-j4.txt`、
**2 绿 5 红**：

```
[CASE] ... test_the_read_only_command_no_longer_grows_with_the_size status=fail
       reason=the read-only command: 2x -> 4x costs 5.852 us per key (30076 keys: 343.0 ms -> 60152 keys:
       519.0 ms), over the 0.500 us/key ceiling: this command's cost still grows with the project's size
[CASE] ... test_the_phases_that_used_to_grow_do_not_move_on_an_ordinary_command status=fail
       reason=4x read[2]: edit_digest ran 3 time(s) inside an ordinary command; this phase is supposed to
       run exactly 0 ...: {"calls": 3, "ms": 461.8177}
[CASE] ... test_the_readings_come_from_one_real_run_on_the_real_fixtures status=fail
       reason=AssertionError: 5 != 2 : an edit in 1x digested the edit data 5 time(s), not the pair
       (before / after) the value contract asks for: {"edit_digest": {"calls": 5, "ms": 430.2335},
       "evaluation_replay": {"calls": 2, ...}, "motion_encode": {"calls": 1, "ms": 24.9148}, ...}
```

三档的只读读数那一跑是 **276 / 343 / 519 ms ⇒ 4.454 / 5.852 µs/键** —— 与 notes-scale §6 量到的那条
2.2 µs/键 的线性同一个形状（这一臂把每个括号的两条命令都算了一遍，所以是它的两倍）。

**(2) 把"每条真的改了值的编辑都重新编码整份动作为产物"放回去**
（`apply_edit_request` 里加回 `if (outcome.wrote_edit) fill_product_evidence(outcome, session);`）
⇒ `20261009T151150Z-pattern-j4.txt`、**5 绿 2 红**：

```
[CASE] ... test_the_edit_command_pays_the_digest_and_no_other_size_term status=fail
       reason=the edit command: an edit pays 73.2 ms more than the edit-data digest between 1x (15038 keys:
       duration 367.0 ms, digest 176.6952 ms) and 4x (60152 keys: duration 617.0 ms, digest 353.4466 ms)
       - that is 1.624 us/key of work that is NOT the digest, over the 0.25 x the digest's own growth
       (176.8 ms) this criterion allows
```

（两次都还原了源码并重建；本条报告里的绿是**还原之后**那一跑，见 §4。工作树里没有留下任何
`RED-RUN` 标记：`grep -rl RED-RUN src/` 是空的。）

**(3) 三条常驻反证臂**（不改产品也能红，跟着模块留在快档里）：判据函数分别喂给
"2.2 µs/键 的只读形状"、"四相都在动的形状"、"编辑里多一笔产物编码的形状"必须红并点名它判的是
哪两档 / 哪一相 / 期望多少；三条的控制组都先自证本次真跑的读数本来是绿的。

### 4. 复跑（构建 + 快档 + 自检档）

```
mise run build                 -> [OK] build/mmdm.exe
mise run test                  -> passed 2181, failed 0, errored 0, skipped 0, unknown 0
                                  tier=fast jobs=8 elapsed=168.6s perf=6
                                  build/test-results/20261009T153433Z-fast-j8.txt
mise run test --tier self-test -> passed 217, failed 0, errored 0, skipped 0, unknown 0
                                  tier=self-test jobs=8 elapsed=80.9s perf=4
                                  build/test-results/20261009T152914Z-self-test-j8.txt
```

（提交之后又原样跑了一遍快档（那一跑的 `tests/` / `tools/` / `src/` 与本提交逐字节相同）：`build/test-results/20261009T154322Z-fast-j8.txt`，
`[RUN] tier=fast jobs=8 elapsed=170.2s cases=2181 pass=2181 fail=0 error=0 skip=0 unknown=0`；
本模块那一跑 25 / 28 / 28 ms ⇒ 0.1995 / 0.0000 µs/键、编辑那一半 +14.2 ms（允许 32.9 ms）。
这之后只改了本文件 —— `tests/` / `tools/` / `src/` 一个字节都没动。）

（自检档：这一票往窗口冷启预算表里加了一格，而那张表自己由自检档双向判 —— 217 条绿说明
"每个声明起窗口的模块都有预算"与"临时目录只有一个落点"两边都还在。模块那一行：
`[MODULE] module=test_108_... cases=7 blocks=1 window_cold_starts=1 window_cold_start_budget=1`，
`[BLOCK] ... elapsed=14.6s`。）

### 5. 边界 / 没做

* **不是墙钟上限**：这条判据判的是**两档之间的比较**（斜率），没有任何绝对秒数闸；样本本身是秒级的
  （三份样本生成 0.4 s，整模块 ~14 s，其中一次窗口冷启）。
* **不造模型侧倍数样本**（本票明说不做）；几何那一轴靠"三档用同一个真模型"固定，由 (b) 那四相读数兜着。
* **没跑全量档**（`--tier full`）：这一票不碰打包产物，全量档那 397 条与它无关。

