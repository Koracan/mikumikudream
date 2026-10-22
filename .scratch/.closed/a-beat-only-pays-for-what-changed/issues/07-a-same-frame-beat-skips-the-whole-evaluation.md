# 07: 同帧续走不再重做整趟求值

**What to build:** 求值器的运行时与上一拍姿态常驻；同一帧续走时只走物理写回之后那一趟。适用条件是三条同时成立：同一帧、编辑版本未变、世界就站在游标上。见证那条内部算子（两格 digest 与相等与否）与它那条逐位相同的判据由 11 落地，这一票把快路接进生产路径。

**为什么它是真事：** 同帧续走时，动画姿态与上一拍逐位相同，整趟求值的产物也逐位相同，却每拍重跑一遍全骨头 FK 与 IK，还要重新采样同一帧的动作。这是"物理 17–20 ms"里与物理无关的那一半。

**Blocked by:** 06（先把没人读的重建停掉，快路才是一条干净的形状）、11（见证那条算子与它的判据先落地）

**Status:** done

- [x] 同帧续走时那一拍只走物理写回之后那一趟；判据能答出"这一拍有没有重跑整趟求值"（用 11 那条见证算子与产品的计数，不读墙钟）。
- [x] 不在同一帧、或编辑版本变了时明确不走快路，画面正确；姿态一变立刻回到整趟。
- [x] 用户面没有新开关。
- [x] 反证：把快路故意算错一处（例如漏掉物理写回之后那一趟），11 那条逐位相同的判据必须红并点名是哪一格 digest 不等。（票面举的那一处 11 号票实测过是见证抓不到的洞：仓内没有一份带"物理后变形 IK 骨"的资产。本票用**计数**那条判据覆盖它，见下面「覆盖缺口」；见证抓得住的那一处改坏——快路不写回物理姿态——红的那一句点名两格 digest 里哪一格不等。）

## Report

分支 `feat/07-same-frame-fast-path`，一张功能提交（sha 见本分支的 git log；这一票的落地记录就在这一段里）。

### 改了什么（逐文件）

**产品**

1. `src/eval/skeleton_evaluator.h` / `src/eval/skeleton_evaluator.cpp`
   - 求值器现在自己记着三样事实：常驻状态属于哪一帧（`resident_frame()`）、整趟求值的 FK 那一趟跑过几次（`fk_passes()`）、物理写回与物理写回之后那一趟各跑过几次（`write_backs()` / `after_physics_passes()`）。这三个数是产品自报的读数，判据读的就是它们。
   - 常驻状态被丢掉时（采样器换了，也就是编辑数据动过）它属于的那一帧一起作废（`resident_frame_ = -1`）。
   - 那两个计数记在「物理写回 + 物理写回之后那一趟」那一段里（`apply_physics_write_back_and_collect`）：哪一段没跑，对应那一格就不动。FK 那一趟的计数记在两处求值里（`evaluate()` 与 `republish_after_physics()`），整趟求值重跑一次它就多一次。
   - 快路那条路（`republish_the_physics_pass`）本身一个字没改：它跑在常驻状态上，不重新采样动作、不跑 FK、不推进物理，状态不属于这份场景时它仍然按名字拒绝。
2. `src/session/timeline.h` / `src/session/timeline_world.cpp`
   - 新增 `TimelineSession::same_frame_conditions(FrameIndex)`：快路的三条条件，一格一条，帧是参数（所以"另一帧呢"这个问题也答得出来）。另有 `TimelineSession::SameFrameConditions`（三个布尔与一个 `all_hold()`）。
   - 新增私有的 `resident_edit_version_`：常驻状态是哪个编辑版本做的。
   - 那一拍（`continue_the_world_one_beat`）：三条条件同时成立就走快路（只走物理写回之后那一趟）；否则走整趟（重新采样动作 + 重跑 FK + 物理写回之后那一趟），并把编辑版本记成当前的。快路被求值器按名字拒绝时（常驻状态不属于这份场景）也退回整趟。
   - 每一处建常驻状态的地方都记下当时的编辑版本：`seek_world` 里那一趟求值、`reset_physics` 里那一趟求值、那一拍走整趟时。
3. `src/session/CMakeLists.txt` —— **不在派单给我的文件清单里**（见下面「越界的文件」）：新增一支器械 `same_frame_beat_test`（判据要跑的那一支；它不进包，也不进任何一档的产品面）。

**判据**

4. `tests/test_176_the_same_frame_beat.cpp`（新）—— 器械：驱动产品自己的会话（窗口驱动的那一个 class）走实时预览的每一拍，自报六段：同帧一拍、编辑版本变了之后一拍、游标挪走之后一拍、另一帧的条件、连走三拍（快路）、连走三拍（整趟）。收尾时改了号：同批的 06 号票已用 172、11 号票已用 173、08 号票已用 174、03 号票已用 175。下面引用的原始输出里那个模块名是改号之前印出来的，那是当时的记录，不改。
5. `tests/test_176_the_same_frame_beat.py`（新，8 条）—— 本票的判据。
6. `tests/instrument_self_report.py` —— 器械行形多了一个 tag（`BEAT`），读者跟上（多一格或多一个 tag 都要读者跟上：`docs/agents/instrument-self-report.md` 自己写着这条）。
7. `docs/agents/instrument-self-report.md` —— 行形表里加上 `BEAT` 那一行（同一份文档自己要求：多一个 tag 就要同一次改动里把这张表改掉）。**不在派单给我的文件清单里**（见下面「越界的文件」）。

### 三条条件各在哪里定下来的

1. **同一帧** —— `same_frame_conditions` 里那一格：`evaluator_->resident_frame() == frame`。求值器在 `evaluate()` 与 `republish_after_physics()` 结束时把常驻状态属于哪一帧记下来（`src/eval/skeleton_evaluator.cpp`）；采样器被换掉时（编辑数据动过）常驻状态连同那一帧一起作废。
2. **编辑版本未变** —— `resident_edit_version_ == edit_version_`。会话在每一处建常驻状态的地方记下当时的编辑版本；`note_edit_data_may_have_changed()` 是产品自己那条"编辑数据可能动了"的信号（撤销、重做、编辑落笔都经过它）。
3. **世界就站在游标上** —— `world_stands_on_the_cursor()`：世界帧 == 游标帧，且世界结果不是陈旧的。那一拍一开始就用它挡着（世界不在游标上时那一拍根本不发生）。

### 判据判什么

`tests/test_176_the_same_frame_beat.py` 只判产品自报的那几行（它不读 `src/` 下的任何文本，不读墙钟，不给任何时长型读数设上界）：

1. **同帧那一拍**：整趟求值的 FK 那一趟跑 **0** 次（整趟求值没有重跑），物理写回 **1** 次，物理写回之后那一趟 **1** 次（快路跑的就是它），三条条件产品自己说全成立。
2. **编辑版本变了之后那一拍**：FK 那一趟跑 **1** 次（整趟求值重跑了），产品自己说"编辑版本未变"不成立。
3. **两条路给出同一幅画面**：快路那一拍与整趟那一拍走完之后姿态摘要逐字相同（同一个状态，两条路）。
4. **世界不站在游标上时那一拍根本没有发生**：没有推进，什么也没有重发，画面还是原来那一幅。
5. **快路只对世界所在的那一帧合法**：产品自己对另一帧的回答是"不成立"。
6. **连走三拍**：快路那一臂的 FK 那一趟仍然是 0 次；两臂推进的拍数一样；两臂走完之后姿态摘要逐字相同（快路不随拍数漂）。

反证在判据这一层也有一条：把读数改坏（整趟求值在同帧那一拍重跑了 / 物理写回之后那一趟没有跑 / 两条路的画面不同 / 那一拍在游标不在时推进了 / 快路对另一帧也合法 / 快路随拍数漂了），判决必须红并点名它读到的那几个数。

### 反证（红 → 修好 → 绿）

**反证 A：快路漏掉物理写回之后那一趟**（票面举的那一处）。改坏：`republish_the_physics_pass` 里只做物理写回，不做物理写回之后那一趟。

红（判据那一层，点名它读到的那几个数）：

```
[FAIL] test_174_the_same_frame_beat.TheSameFrameBeatRunsOnlyTheTripAfterTheWriteBack.test_the_same_frame_beat_runs_only_the_trip_after_the_write_back (state='deform-after-physics'): -  '(expected 1): that pass is the whole of the fast path'] : the same-frame beat ran the pass after the physics write-back 0 time(s) (expected 1): that pass is the whole of the fast path
[FAIL] test_174_the_same_frame_beat.TheSameFrameBeatRunsOnlyTheTripAfterTheWriteBack.test_the_same_frame_beat_runs_only_the_trip_after_the_write_back (state='chain-mode2-hang'): -  '(expected 1): that pass is the whole of the fast path'] : the same-frame beat ran the pass after the physics write-back 0 time(s) (expected 1): that pass is the whole of the fast path
[RESULT] passed 14, failed 1, errored 0, skipped 0, unknown 0
counts: cases=15 passed=14 failed=1 errored=0 skipped=0 unknown=0 => not green
```

同时 11 那条见证**仍然是绿的**（这就是 11 号票量出来的那个洞，本票不拿它冒充覆盖）：

```
[OK] physics_fast_path_probe: the two arms agree on one state (frame 30 of assets/fixtures/deform-after-physics.pmx with assets/fixtures/deform-after-physics.vmd): whole=b89f6d64d728e8299a2ff4bbdf7d1f913324348cb0441cb628ed2f4d5889f472 fast=b89f6d64d728e8299a2ff4bbdf7d1f913324348cb0441cb628ed2f4d5889f472 equal=yes (the whole evaluation trip and the trip after the physics write-back produced the same bytes)
counts: cases=8 passed=8 failed=0 errored=0 skipped=0 unknown=0 => green
```

修好（那一趟放回去）后绿：`test_174*|test_173*` ⇒ `counts: cases=15 passed=15 failed=0 errored=0 skipped=0 unknown=0 => green`。

**反证 B：快路不写回物理姿态**（见证抓得住的那一处）。改坏：`republish_the_physics_pass` 里既不写回也不走那一趟。

红（产品自己开口，点了名是哪一格 digest 不等）：

```
[FAIL] physics_fast_path_probe: the two arms differ on one state (frame 30 of assets/fixtures/deform-after-physics.pmx with assets/fixtures/deform-after-physics.vmd): the fast arm's digest 77e8fc61753f71456c882a1be4be571251427392612aad230974313f1bf85556 is not the whole evaluation trip's digest b89f6d64d728e8299a2ff4bbdf7d1f913324348cb0441cb628ed2f4d5889f472 equal=no (the trip after the physics write-back produced other bytes than the whole evaluation trip)
```

红（判据那一层，两条判据同时红）：

```
[FAIL] test_174_the_same_frame_beat...test_the_same_frame_beat_runs_only_the_trip_after_the_write_back (state='deform-after-physics'): the same-frame beat applied the physics write-back 0 time(s) (expected 1) | the same-frame beat ran the pass after the physics write-back 0 time(s) (expected 1): that pass is the whole of the fast path | the two paths do not give the same picture: the fast path's pose digest is 4dedcca73828ec93e7266036d43755468e8db214a61f3c96918de8a70456de80 and the whole trip's is ffd707987a29933804d607776f86b2127a7c198aae30585b75ab907a548fd004 (the same state, two paths, one picture)
[RESULT] passed 10, failed 5, errored 0, skipped 0, unknown 0
counts: cases=15 passed=10 failed=5 errored=0 skipped=0 unknown=0 => not green
```

修好后绿：`test_174*|test_173*|test_30*` ⇒ `counts: cases=38 passed=38 failed=0 errored=0 skipped=0 unknown=0 => green`。

**反证 C：那一拍不看条件**（编辑版本变了也走快路）。改坏：那一拍无条件走快路。

红：

```
[FAIL] test_174_the_same_frame_beat...test_the_same_frame_beat_runs_only_the_trip_after_the_write_back (state='deform-after-physics'): the beat after the edit version changed ran the whole evaluation's FK pass 0 time(s) (expected 1: the whole trip has to be redone there)
[FAIL] test_174_the_same_frame_beat...test_the_same_frame_beat_runs_only_the_trip_after_the_write_back (state='chain-mode2-hang'): the beat after the edit version changed ran the whole evaluation's FK pass 0 time(s) (expected 1: the whole trip has to be redone there)
counts: cases=7 passed=6 failed=1 errored=0 skipped=0 unknown=0 => not green
```

修好后绿。

### 覆盖缺口（11 号票量出来的那一处，本票怎么补的）

11 号票量过：只漏掉「物理写回之后那一趟」而保留物理写回的快路，**见证抓不住**（两个状态都绿，已实测；本票的反证 A 又实测了一遍）。原因在产品里：那一趟唯一能改产物的地方是"重解物理后变形 IK 骨的 IK"，而仓内没有任何一份资产有这样的骨头。

本票用**计数**那条判据覆盖这一处：`after_physics_passes` 那一格记的就是"物理写回之后那一趟跑了没有"，而它记在那一段里（`apply_physics_write_back_and_collect`），所以快路少走那一趟时那一格就不动（反证 A：读到 0，期望 1，红）。

两条形状不同的判据各管一段：

- 快路少走那一趟（票面举的那一处）⇒ **计数**判据红（点名的就是那个数）。
- 快路整体算错（写回错了、捕获了另一份局部）⇒ **见证**红（点名两格 digest 里哪一格不等）。
- 那一段自己坏掉（整趟求值也不走那一趟）⇒ 既有判据 `test_30_deform_after_physics_frame_order` 判物理后变形的次序（那一段坏掉时它红）。

### 验收

- 窄跑（本票的判据 + 11 那条见证 + 被撞到的那条既有判据）：`mise run test -j 4 --pattern "test_85*|test_174*|test_173*"` ⇒ `counts: cases=22 passed=22 failed=0 errored=0 skipped=0 unknown=0 => green`，结果文件 `build/test-results/20261021T181251Z-pattern-j4.txt`。
- 快档整跑：`mise run test -j 4` ⇒ `counts: cases=3106 passed=3106 failed=0 errored=0 skipped=0 unknown=0 => green`（333.9 s），结果文件 `build/test-results/20261021T183335Z-fast-j4.txt`（机读孪生同名 `.jsonl`）。
- 自检档（动了 `tests/` 那一半：器械行形多了一个 tag，读者跟上；两处登记表各加一条）：`mise run test --tier self-test -j 4` ⇒ `counts: cases=442 passed=442 failed=0 errored=0 skipped=0 unknown=0 => green`（209.9 s），结果文件 `build/test-results/20261021T183749Z-self-test-j4.txt`。
- 全量档没有跑（按派单，全量档由 tech lead 串行跑认证）。

### 撞到的既有判据（在本票里改期望 + 补反证）

**`tests/test_85_link_determinism_flag.py`（链接边的那份名单）**：新器械多了一条链接边，那张表没跟上 ⇒ 红。

红（原始输出，点了名那条边）：

```
[FAIL] test_85_link_determinism_flag.EveryLinkEdgeIsDeterministicTest.test_i_the_real_graph_is_green_and_the_exes_are_there: one extra link edge same_frame_beat_test.exe (rule CXX_EXECUTABLE_LINKER__same_frame_beat_test_Release): it is neither a shipped product nor on the EXTRA_LINKED_EXES exception list -- either write it in and say why, or it should not exist
[RESULT] passed 3105, failed 1, errored 0, skipped 0, unknown 0
counts: cases=3106 passed=3105 failed=1 errored=0 skipped=0 unknown=0 => not green
```

修好（把那一支写进名单并说清它是什么）后绿：`test_85*|test_174*|test_173*` ⇒ `counts: cases=22 passed=22 failed=0 errored=0 skipped=0 unknown=0 => green`。

**`tests/run_all_graph.py` 的 `SOURCE_DIR_OWNERS`（自检档那份目录归属表）**：新器械的构建图落在八个目录下（core / cpu_render / eval / io / operators / physics / report / session），那张表没有它 ⇒ 红。

红（原始输出，点了名图与表）：

```
[FAIL] test_run_all_stale_guard.RealBuildGraphTest.test_directory_census_forces_a_decision: 'session' : the build graph of same_frame_beat_test.exe does not line up with SOURCE_DIR_OWNERS (graph=['core', 'cpu_render', 'eval', 'io', 'operators', 'physics', 'report', 'session'] registry=[])
[RESULT] passed 441, failed 1, errored 0, skipped 0, unknown=0
counts: cases=442 passed=441 failed=1 errored=0 skipped=0 unknown=0 => not green
```

修好（那八个目录各加一条）后绿：`mise run test -j 4 --pattern "test_run_all_stale_guard*"` ⇒ `counts: cases=29 passed=29 failed=0 errored=0 skipped=0 unknown=0 => green`（结果文件 `build/test-results/20261021T182622Z-pattern-j4.txt`），自检档整跑也绿（442/442）。

### 越界的文件（派单清单之外，如实报）

1. `src/session/CMakeLists.txt` —— 新增一支器械 `same_frame_beat_test`（本票的判据要跑它；不新增目标就没有那一支 exe，判据无从跑起）。这棵树里没有 `tests/CMakeLists.txt`，器械目标按仓里既有的做法写在它所属模块的那一份里（`src/operators/CMakeLists.txt` 里的 `session_state_shape_test` 就是这么来的）。
2. `docs/agents/instrument-self-report.md` —— 器械行形多了一个 tag `BEAT`，那份文档自己写着"多一个 tag 就要在同一次改动里把读者跟上，并把上面那段行形改掉"，所以它跟着改。
3. `tests/instrument_self_report.py` —— 同一个 tag 的读者（在派单给我的 `tests/` 里面）。

除此之外没有碰别人的文件：`src/eval/ik_takeover_probe_operator.cpp`、`src/session/app_session_view.cpp`、`src/session/viewport_scene.*`、`src/session/phase_ledger.*`、`src/gui/` 一个字节没动。

### 如实说明

1. **「同一帧」这一条现在没有一条产品路径能让它单独不成立**：世界帧与常驻状态那一帧总是一起动（`seek_world` 求值到目标帧才换世界帧），所以这一条今天是一道保险，不是今天就在拦什么。判据问产品"另一帧呢"，产品答"不成立"（`same_frame=0`）。哪一条产品路径将来让世界帧与常驻状态分开走，这一格立刻开始拦。
2. **计数记的是"跑了没有"，不是"跑了什么"**：`write_backs` 与 `after_physics_passes` 记在「物理写回 + 物理写回之后那一趟」那一段的入口与出口，所以那一段整体没被调用时两格都不动；那一段内部自己算错（产物不同）由见证与既有判据管。
3. **快路那一臂与整趟那一臂的"逐位相同"是两次跑之间的比较**（两个会话，同一份输入、同一帧、同样多的拍），不是"同一次状态上两条臂"。同一次状态上的那份是 11 号票的见证（`physics_fast_path_probe`），它管的是求值器那两条路；本票的判据管的是生产路径上那一拍与整趟给出同一幅画面。
4. **世界面没有新开关**：没有新增算子、没有新增用户面入口、没有新增环境变量。快路的条件是产品内部的三格，判据读的是求值器自己数的三格与产品自己答的三格。
