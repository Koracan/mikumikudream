# 03: 同一次编辑里，同一份摘要只算一遍

**What to build:** 一条编辑命令里"这份编辑数据算过了没有"由**编辑版本号**回答，而不是靠两份全量摘要相减；于是同一次编辑里同一份摘要只算一遍（今天算 **4 遍**：写回前 / 写回后 / 重放未命中 / 收尾）。摘要是判据的**逐位通货**，也是"数据变了、算子一次都没跑"那条**篡改探测**的入口，所以值与算法一个字节都不许动。

**Blocked by:** 01（要读数才判得出"遍数降下来了"）

**Status:** done（实现 `d042397`，基于票 02 合入后的 `eb913b8`；验收证据见文末 ## Comments）

- [x] `wrote_edit` 的值**逐位不变**：真改动为真、无改动为假（既有那批判据全绿）
- [x] **篡改探测照样红**：那条 `MMDM_EDIT_BYPASS=direct-write` 的注入下，"数据变了而算子一次都没跑"仍然被点名
- [x] 摘要的**值与算法不动**（锚在它上面的既有判据一字不改）
- [x] 一条编辑命令的摘要遍数**从 4 降到成对**（用 01 的相位读数判），并且"什么都没改"的命令**一遍都不算**
- [x] 反证：把机制摘掉（回到"两份全量摘要相减"），遍数那一格与被点名的那条必须红
- [x] 读数从一次真跑里取

## Comments

**收账（分支 `pcc/03-digest-once`，实现 `d042397`（已 rebase 到票 02 合入后的 `eb913b8`）；下面每一个数都带生产者）。**

### 形状：一个版本号 + 一份记住的摘要

`TimelineSession` 上多了三格：`edit_version_`（只增不减的编辑版本号）、`digest_version_` / `digest_value_`
（记住的那一份属于哪个版本、值是什么 —— **一份值、一个版本**，不是一张按版本号存的表，也不是第二份真值）。
`edit_digest()` 版本没变就交回记住的那一份，变了才重算并记住；`Phase::EditDigest` 的计时点只在**真的重算**
那一条路上，所以读数里的 `calls` 就是"这份数据算了几遍"（交回记住的那一份不是一次重算，记进去会把读数弄脏）。
摘要的算法与值一个字节都没动：同一个 `Digest`、同一个 `kSceneEditDigestVersion` / `kSessionEditDigestVersion`、
同一个图那一格（`edit_graph_slot()`）。

**谁点这一笔**（`note_edit_data_may_have_changed()`，唯一一处实现；点多了只多算一遍，漏点就是拿旧数据的答案冒充这一份的）：

| # | 写的人 | 在哪一点 | 为什么它不会漏 |
| --- | --- | --- | --- |
| 1 | `scene_for_write_back()`（`src/` 四处调用） | **拿到**那份可变引用时 | 这扇门是"能改到 Scene / Motion / BoneTrack"的唯一入口，所以"能改到它的人都记过"是结构事实 |
| 2 | `ik_graph_for_write_back()` | 同上 | 图是摘要的**另一半**（同一形状的第二个入口） |
| 3 | 写回缝的**交还**那一刻（`edit_seam.cpp` 的 `digest_after_the_write_back`，三处调用） | 算子 / 注入跑完之后、算 `after` 之前 | 算 before 与算 after 之间那份引用一直在别人手里；不点这一下 `after` 会答回 `before`（`wrote_edit` 假绿 —— 反证见 §3(b)） |
| 4 | `set_ik_graph_text()` | 换完图之后 | 图那一半**唯一**的写点 |
| 5 | `open()`（装载 / 换会话） | 清状态时 | 这一步会把 `scene_` 与图整个换掉 |
| 6 | `refresh_after_edit()` | 只有重算出来的 `max_frame` / `timeline.end` **真的变了**时 | 它写的就是这两个被摘要的字段（`changed` 判的正是它们），没变就不作废 —— 同一次编辑里后面那几次读不该再算一遍 |
| 7 | `write_edit_record()`（注入，直接写 Scene） | 写完 | 唯一不走那扇门的写点 |

**搜过什么**（"有没有漏掉的写者"）：`scene_for_write_back`（`src/` 四处的全部调用点 + 头文件那一份定义）、
`ik_graph_for_write_back`（三处）、`Scene &` 的全部出现、`scene_` 的每一个非只读用法
（`scene_.models.push_back` / `scene_.timeline.*` / `scene_.camera_keyframes` / `scene_.objects` 的赋值点）、
`ik_graph_` / `has_ik_graph_` 的赋值点、`const_cast`。结论：能改到**被摘要**字节的只有上表那七处 ——
`shrink_last_frame_keys` 与 undo / redo 都**经写回缝**写（缝自己点第 1、3 两下），
`scene_.models[i].pose` 由求值器写但它**不在摘要里**（`digest_model` 不遍历它），`scene_.physics.gravity` 也不在。

### 1. 判据：`tests/test_104_edit_digest_once.py`（快档，一台离屏窗口跑完整串 op）

`mise run test --no-build --pattern "test_104_edit_digest_once.py" -j 4` ⇒ **4/4 绿**。
（编号来历：本模块原来叫 `test_103_edit_digest_once.py`，票 02 先合入、占了 103，所以按合入顺序改成 104 ——
下面那两段读数里 `[T103]` 那几个标签是当时那份模块自己打出来的，原样留着。）
括号 = 读一次 `op=phases` → 跑这条括号里的会话命令 → 再读一次，两次之差就是这条命令的账。

机器前提（模块自己打出来的那一行）：醒着的机器，`Windows-11-10.0.29683-SP0` / AMD64 / 14 cpu / 离屏窗口。

**改造前**（同一台窗口、同一串 op，那时还没有版本号；`build/test-results/20261009T111726Z-pattern-j4.txt`）：

```
[T103] bracket no change: mmdm.session.select_bone(1) | mmdm.session.set_frame(5)
[T103]   duration_ms=621 queue.waited_ms=1 ok=True refused=False
[T103]   edit_digest              calls=3    ms=345.6726
[T103]   motion_encode            calls=0    ms=0.0
[T103]   evaluation_replay        calls=4    ms=131.7333
[T103]   undo_depth 0 -> 0 state.frame=5
[T103] bracket one edit: mmdm.session.edit_pose('py', 12.3456789)
[T103]   duration_ms=836 queue.waited_ms=15 ok=True refused=False
[T103]   edit_digest              calls=5    ms=541.7668
[T103]   motion_encode            calls=1    ms=31.9756
[T103]   evaluation_replay        calls=2    ms=115.6589
[T103]   undo_depth 0 -> 1 state.frame=5
[T103] bracket the same value again: mmdm.session.edit_pose('py', 12.3456789)
[T103]   duration_ms=583 queue.waited_ms=16 ok=True refused=False
[T103]   edit_digest              calls=4    ms=437.0939
[T103]   motion_encode            calls=0    ms=0.0
[T103]   evaluation_replay        calls=0    ms=0.0
[T103]   undo_depth 1 -> 1 state.frame=5
```

**改造后**（`build/test-results/20261009T115415Z-fast-j8.txt`，票 02 合入、本票 rebase 之后快档里那一次真跑）：

```
[T104] bracket no change: mmdm.session.select_bone(1) | mmdm.session.set_frame(5)
[T104]   duration_ms=168 queue.waited_ms=61 ok=True refused=False
[T104]   edit_digest              calls=0    ms=0.0
[T104]   motion_encode            calls=0    ms=0.0
[T104]   evaluation_replay        calls=4    ms=64.2418
[T104]   undo_depth 0 -> 0 state.frame=5
[T104] bracket one edit: mmdm.session.edit_pose('py', 12.3456789)
[T104]   duration_ms=404 queue.waited_ms=61 ok=True refused=False
[T104]   edit_digest              calls=2    ms=171.9952
[T104]   motion_encode            calls=1    ms=24.5043
[T104]   evaluation_replay        calls=2    ms=82.0888
[T104]   undo_depth 0 -> 1 state.frame=5
[T104] bracket the same value again: mmdm.session.edit_pose('py', 12.3456789)
[T104]   duration_ms=324 queue.waited_ms=61 ok=True refused=False
[T104]   edit_digest              calls=2    ms=192.729
[T104]   motion_encode            calls=0    ms=0.0
[T104]   evaluation_replay        calls=0    ms=0.0
[T104]   undo_depth 1 -> 1 state.frame=5
```

- **什么都没改的命令一遍都不算**：两条纯读命令（选一根骨 + 擦到它已经站着的帧）的 `edit_digest.calls` 差
  **3 → 0**。
- **一条真的改了值的编辑命令成对的两遍**：`5 → 2`（写回前一遍、写回后一遍），同一个括号里
  `motion_encode` 真的跑过（只写了编辑数据才编产物）、世界真的重放过、`undo_depth` 0→1
  —— 所以这两遍不是靠"什么都没发生"凑出来的。
- **真的改了才叫改了**（`wrote_edit` 的另一半，从同一次真跑里读）：把同一个值再写一遍 ⇒
  `motion_encode` 0 次、`undo_depth` 不动（值没变 ⇒ 写回缝一次产物都不编）。`wrote_edit` 为真那一半
  由 `test_33_write_back`（`test_a_new_key_really_changes_the_data`）与 `test_16_selection` 判，
  为假那一半由 `test_33_write_back`（`test_a_second_identical_set_reports_no_change`）判 —— 都不改一字，快档里全绿。

### 2. 篡改探测照样红（真注入 `MMDM_EDIT_BYPASS=direct-write`）

既有那一家族判的（判据没动过）：`test_33_write_back.ByteExactReconciliationTest.test_the_bypass_injection_is_still_caught`
与 `test_16_selection.WriteBackSeamTest.test_bypass_injection_is_caught_and_named`，快档里 22/22 与 32/32 绿。
同一次真跑落盘的证据（`build/test-tmp/t33-write-back/bypass.json`，`wrote_edit: true` / `bypassed: true` / rc=1）：

```
the edit data CHANGED after the write-back (241bf5ac…ee8b -> 06ff26d4…a2f), yet the operator 'motion_set_key'
never ran once (it is in the registry, but this run never reached it) => someone bypassed the only write-back
seam and changed Motion/Scene directly. …
```

手工复跑那条注入（`PATH` 里放 Qt 的 bin、`QT_QPA_PLATFORM=offscreen`、真资产 + `assets/fixtures/shrinkable-tail.vmd`，
rc=1、两枚摘要与上一条逐位相同）：

```
[INFO] timeline: edit data (read-only digest) before=241bf5acecca04e738589e688a879134a9fb1a7a0dd085194f9b845f7b0cee8b (graph=absent)
[FAIL] gizmo dump: the edit data CHANGED after the write-back (241bf5ac…ee8b -> 06ff26d4…a2f), yet the operator 'motion_set_key' never ran once …
```

### 3. 反证（**真做**：改坏源码 → 重建 → 跑 → 贴红 → 还原 → 重建；还原后快档 2137/0 绿，rebase 后 2148/0 绿）

**(a) 摘掉记忆化**（回到"每次都全量重算"）：`test_104` **4/4 红**
（`20261009T113109Z-pattern-j4.txt`）—— 与改造前的数字逐位对上：
（**rebase 之后又原样重跑了一遍这一臂**，怕的就是解冲突时把某一边的意图解丢了却还全绿：
`20261009T115010Z-pattern-j4.txt` ⇒ 0 绿 4 红、同样是 3 / 5 / 4 遍；改回来之后快档 2148/0 绿。）

```
no change:              the edit-data digest was computed 3 time(s) inside this bracket; this edit shape has exactly 0
one edit:               the edit-data digest was computed 5 time(s) inside this bracket; this edit shape has exactly 2
the same value again:   the edit-data digest was computed 4 time(s) inside this bracket; this edit shape has exactly 2
```

**(b) 弄坏"交还"那一下**（`digest_after_the_write_back` 不再记一笔）：`after` 会答回 `before` 那一份 ——
**篡改探测整条失去红色**：`test_33_write_back` 8 条红、`test_16_selection` 4 条红（`20261009T113413Z-pattern-j4.txt`、
`20261009T113429Z-pattern-j4.txt`），点名的正是那两条探测：

```
[FAIL] test_33_write_back.…test_the_bypass_injection_is_still_caught: AssertionError: '' is not true
[FAIL] test_16_selection.…test_bypass_injection_is_caught_and_named: … status=bypassed wrote_edit=0 product 0 bytes …
```

（`'' is not true` 就是 `dump["violation"]` 空了 = 那条探测**没红**；日志里那一行是 `wrote_edit=0`。）

**(c) 弄坏"拿到"那一下**（`scene_for_write_back()` 不再记）：成对那两遍塌成一遍 ——
`test_103` 3/4 红（`20261009T113230Z-pattern-j4.txt`：`one edit: … computed 1 time(s) … exactly 2`、
`the same value again: … 1 time(s)`）；"什么都没改"那一臂照样绿（纯读命令根本不碰那扇门）。`test_33` 22/22 绿
（`20261009T113242Z-pattern-j4.txt`）—— 这一条只塌遍数，不塌值。

**(d) 弄坏注入那个写者**（`write_edit_record()` 不再记）：`test_15_timeline` 1 条红
（`20261009T113539Z-pattern-j4.txt`，32 绿）：

```
[FAIL] test_15_timeline.EditDataTest.test_write_edit_injection_is_caught: … the scrub WROTE EDIT DATA …
```

### 4. 复跑（三条档）

（票 02 合入后这一遍。本票的提交在 `eb913b8` 上 rebase 过：`src/gui/timeline.{h,cpp}` 两边都撞到了同一批函数，解的时候两边意图都留 ——
`open()` 里 02 的预览判定/回显与这一票在状态重置那一句上的记账互不相干；`refresh_after_edit()` 里
**世界留不留**看 `world_starts_over()`、**摘要作不作废**看 `range.changed`，两条同时生效。）

```
mise run build                                   -> [OK] build/mmdm.exe
mise run test                                    -> passed 2148, failed 0, errored 0, skipped 0, unknown 0
                                                    tier=fast jobs=8 elapsed=158.6s perf=5
                                                    build/test-results/20261009T115415Z-fast-j8.txt
```

（2148 = 本票合入前的 2133 + 本票新模块那 4 条 + 票 02 那 11 条
`[MODULE] module=test_103_world_start_points cases=11 blocks=1 window_cold_starts=11 window_cold_start_budget=11`）。
本票那一条的 `[MODULE]` 行：
`[MODULE] module=test_104_edit_digest_once cases=4 blocks=1 window_cold_starts=1 window_cold_start_budget=1`。
自检档（这一票动过 `tests/run_all_collect.py` 的冷启预算表，那一档要跑）rebase 前后各一遍、都 217/0：
`build/test-results/20261009T114215Z-self-test-j8.txt`（rebase 前）、
`build/test-results/20261009T115739Z-self-test-j8.txt`（rebase 后）。）

### 5. 账：01 那条相位判据的重锚（**如实记**）

同一份命令在`set_frame(5)`那种括号上，相位的覆盖率从 0.857 掉到 **0.193**
（`set_frame: duration_ms=301` 而六相合 `58.011 ms`）—— 这不是账坏了：一条什么都没改的命令不再重算整份摘要，
而它剩下的耗时是**每次调用**的地板（Python 层 / 端口 / 收尾），地板不进任何相。01 那条判据的下界
（`sum >= duration/5`）于是在那个括号上判的是地板，不是它要判的东西。所以把那个括号**擦到第 500 帧**
（相里那一步真的跑 500 帧重放）：`read: 628.746 / 690 = 0.911`、`edit: 903.115 / 958 = 0.943`
（票 02 合入后 `20261009T115415Z-fast-j8.txt` 那一次；rebase 前那一次是 0.932 / 0.946，两遍同量级），
`tests/test_102_command_phases.py` 6/6 绿，它那条反证臂（六相全零）照样红。判据函数与它的上下界一个字没改。

### 6. 红线

* **不动产品字节**：本票只改"这份数据算过了没有"的记账与观察时机，没有一处碰编码 / 写盘。写回产物那条
  既有的逐位对账（GUI 写回 == 算子产物、`product_sha256`）与 CLI 那一半在快档里全绿。
* **编辑语义不变**：同一串命令之后的会话状态 / 撤销深度与游标 / `log()` 逐字相同 —— 撤销、键空间、
  会话诚实那几族（`test_17_undo` / `test_18` / `test_36_session_honesty` / `test_91_console_and_executor`）一字未改、全绿。
* **可复现性不变**：同一条注入手工复跑的两枚摘要与判据那一次逐位相同（§2）。
* **摘要的值与算法不动**：锚在它上面的既有判据（`test_15_timeline` / `test_16_selection` / `test_17_undo` /
  `test_33_write_back` / `test_36_session_honesty`）**一字未改**、全绿。

### 7. 没做 / 边界

* 没有常驻耗时字段，没有动答案形状（`session state` / 证据那几格是别的票的）。
* `edit_digest()` 的"拿到"那一半（§表 1、2 两行）对**值**是中性的：它让 `before` 重算一遍，而 `before` 本来
  可以从上一次收尾记住的那一份里免费拿到。它留下是因为它把"能改到这份数据的人都记过"钉成结构事实，
  并且让同一次写回的两端各算一遍（成对）。**代价**是那条路上多一次全量摘要；**收益**是漏记不再是可能。
