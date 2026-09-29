# 36: 会话的诚实 —— 装载时载体自检 + 播放范围跟随活范围

**What to build:** 会话不能对两件事保持沉默：(i) 它装载的动作**能不能逐字节复现**；
(ii) 编辑让动作变短之后，**播放范围**必须跟着变。

**Status:** 已实施（(i)/(ii) 两条都做了，各带一条**会失败的路**；源码级反证 6 条先红 -> 还原 + 重建 -> 绿；全量（带 Qt）Ran 1018 tests / OK / [SKIP-CENSUS] 0 条；原始输出见下面的「落地」一节与 docs/build/qt-gui.md §19）

**Blocked by:** None（票 33 已并入 master）

**发现于**：票 33 的三条待裁决 → tech lead 2026-09-29 裁决。

## (i) 装载时跑载体自检，结论留在会话里；写回路径**不许静默**

今天**只有 CLI 的 `execute`** 有载体自检（"未编辑的动作重编码 == 源文件字节"，票 32 交付，16 行实测表）。
GUI 缝遇到"内部表示装不下这份动作"的输入时，会**静默产出一份与源文件不同的字节** ——
用户会拿到一份**他没碰过的字节被改掉**的文件。这正是本仓库一路拒绝的那一格。

要求：
- [x] **装载（打开动作）时**跑一次自检，把结论**留在会话里**（并在 `--timeline-dump` 的 JSON 里可见）。
- [x] 写回路径在"不可复现"时**不许静默**：必须**响亮地点名首差偏移 + 两个长度**（照 CLI `motion_edit.source_not_reproducible` 那句话的形状）。
- [x] **不要求拒绝保存**（与 CLI 的 `execute` **不同**）：在 GUI 里把用户的活弄没，比"改了几个字节但说清楚"更糟。
      这条口径差异**是有意的**，请写进 `docs/build/qt-gui.md` 并说明理由。
- [x] 判据（要有牙）：拿一份**不可复现**的动作（`cam-authored.vmd` 那一类）⇒ 会话结论非空、写回时打出点名行；
      把这段去掉 ⇒ 用例**必须红**。

## (ii) 播放/暂停范围必须跟随**活**范围

票 33 让 `Scene::timeline.end` 活了，但 `TimelineRun::end_frame` 仍是**装载记录**。
**删掉末帧的键之后，播放还跑到那些已经没有键的帧上** —— 用户可见的错。

要求：
- [x] GUI 的播放/暂停（**控件那条路**）按**活范围**停；`end_frame`（装载记录）可以留作诊断。
- [x] **这条会动票 15 锁过的一条边界语义** ⇒ 必须**显式**：把票 15 的记录与 `docs/build/qt-gui.md` 的相关段一并更新，
      **写明"由谁取代、为什么"**，不许静默改。
- [x] 判据 + 反证：让播放仍按装载记录停 ⇒ 用例**必须红**。

## 边界
**拥有**：`src/gui/**`、`tests/test_36_*.py`（新）、`tests/test_33_write_back.py` 与 `tests/test_15_timeline.py`
（**只许**加/改与上面两条直接相关的判据，并**说清理由**；其余断言一字不许放宽）、
`docs/build/qt-gui.md`（只许追加 + 上面 (ii) 那处显式更新）、本票面。
**不许碰**：`src/eval/**`、`src/io/**`、`src/cli/**`、`src/operators/**`、`src/core/**`、`cmake/**`、顶层 `CMakeLists.txt`、
`tools/**`、`tests/run_all.py`、`tests/test_run_all_stale_guard.py`、`tests/ground_truth.py`、`tests/oracle_common.py`、
**`assets/**`（一个字节都不许改）**、`profiles/**`、`docs/adr/**`、`docs/agents/**`、`AGENTS.md`、
`THIRD_PARTY_NOTICES`、`licenses/**`、别人的用例与票面。

## 顺序
与**票 18** 都动 `src/gui/**` ⇒ **一次只能一个**。票 18 先跑（它是规格里的闭环），本票紧随其后。


## 落地（票 36，impl/t36-session-honesty；上面两条要求逐条对应）

**状态**：两条都做了，(i)/(ii) 各有一条**会失败的路**（先红 -> 还原 + 重建 -> 绿，原始输出见
`build/logs/t36-counterproofs.txt` 与 `docs/build/qt-gui.md` §19.6）。

### (i) 装载时跑载体自检 + 写回不许静默

**判据唯一一份实现**：`eval/vmd_draft.h` 的 `reproduce_motion(..., UnkeyedPlacement::Anchored)`
（与 CLI 的 `execute` 同一个函数、同一个枚举值），**没有**第二条实现、也**没有**碰 `src/eval/**`。

| 做什么 | 落在哪 |
|---|---|
| 结论的形状（checked/ok/matches_source/两个长度/首差偏移/not_reproducible()） | `src/gui/edit_seam.h` 的 `CarrierVerdict` |
| 那段点名的文本（唯一一份） | `src/gui/edit_seam.h/.cpp` 的 `carrier_not_reproducible_text()` / `carrier_identical_text()` |
| 装载时算一次 + 结论留在会话里 | `src/gui/timeline.cpp` 的 `TimelineSession::open()`；会话用 `carrier()` 交出来（`timeline.h`） |
| 结论可见（`--timeline-dump` 的 JSON） | `timeline_run_json()` 的 `carrier` 对象（新增 `live_end_frame` 也在那里 —— 见 (ii)） |
| 写回时**照念**（不许静默）+ 结果 JSON 里三个字段 | `apply_edit_request(scene, request, selection, carrier)`（第四个参数）；`EditOutcome.carrier_checked/carrier_not_reproducible/carrier_problem` |
| 三个入口都把结论传给缝 | `gizmo_session.cpp`（`run_edit_op` / 释放 / `run_keypose_op` × 3 处） |

**与 CLI 的**有意**差别**（票面要求写明理由）：CLI 的 `motion_set_key` 不可复现时**拒绝**；
GUI **不拒绝保存**（`status=ok`、`wrote_edit=true`、产品字节照编），只**响亮地点名**。
理由（写在 `docs/build/qt-gui.md` §19.2）：在 GUI 里把用户刚做完的活弄没，比「几个字节变了、
而且说清楚了哪几个字节、为什么」更糟；那条硬纪律的落点从**拒绝**移到**点名 + 记账**。

**实测数字**（`collect2/cam-authored.vmd`，与票 32 的实测表同一个常数）：
`re-encoding the source motion WITHOUT any edit gives 379 bytes against the source file's 416,
and the first difference is at byte （数字按政策移除）`。可复现那一侧（`那份第三方动作见证`）：`（数字按政策移除） == （数字按政策移除） identical=true`。

**反证**（先红 -> 还原 + 重建 -> 绿）：A1 缝静默 ⇒ 用例红；A2 缝改成拒绝保存 ⇒ 用例红；
A3 装载时不给结论 ⇒ 用例红。

### (ii) 播放/擦洗范围跟随**活**范围（并**显式**更新票 15 的记录）

落点四处（都在 `src/gui/**`）：`TimelineSession::advance()` 的上界、`TimelineSession::go_to()`
的范围守卫、`TimelinePanel::tick()` 的末帧、`TimelinePanel::sync_range_from_session()`
（每次 `refresh()` 现读 `Scene::timeline`；`attach_session()` 的 `end_frame` 参数只落到
`load_end_frame_`，**诊断**）。**装载记录没有被删掉**：`--timeline-dump` 的 `end_frame`、
探针每一步的 `load_end=`、点名文本里的「装载记录是 N」都还在。

**票 15 的记录已显式更新**：`.scratch/gui-motion-editing/issues/15-timeline-and-scrubbing.md`
末尾新增「★ 票 36 的更新：这条边界语义被**显式取代**」一节（写明：被取代的是「末帧 = 装载记录」，
由票 36 的「末帧 = `Scene::timeline.end`」取代，落点四处 + 为什么 + 哪些字没变 + 原始输出）；
`docs/build/qt-gui.md` §14.9 那段也加了同一件事的更新段（指向 §19.3）。
`tests/test_15_timeline.py` **一字未改**（32 个用例原样绿）。

**判据 + 反证**：新用例在 `tests/test_36_session_honesty.py` 的 `LiveEndBoundaryTest`（4 条）；
反证三条：B1 控件按装载记录停 ⇒ 红（而且暴露成「永远不暂停」：帧被夹在 515、`playing` 一直是 1）、
B2 `advance()` 换回记录 ⇒ 红、B3 `go_to()` 换回记录 ⇒ 红。

### 新用例清单（`tests/test_36_session_honesty.py`，8 条）

`CarrierSelfCheckTest`：可复现正控 / 不可复现点名（三个数字 + 源长度对账）/ **写回响亮点名但照样保存** /
可复现时写回不喊；`LiveEndBoundaryTest`：数据路径播放 / 数据路径擦洗 / 控件播放 /
不注入时的正控。逐条钉什么见 `docs/build/qt-gui.md` §19.5。

### 命令（复核用）

```text
# (i) 不可复现的载体：装载时的结论 + 点名的三个数字
build\mmdm_gui.exe --timeline-dump build\tmp\carrier.json --model .dsh\tda\miku.pmx -->
    --motion .dsh\ground\collect2\cam-authored.vmd --timeline-scrub 0

# (i) 写回路径：同一次编辑（rc 必须是 0 —— 不拒绝保存），但点名行必须在 stdout 上
build\mmdm_gui.exe --gizmo-dump build\tmp\write.json --model .dsh\tda\miku.pmx -->
    --motion .dsh\ground\collect2\cam-authored.vmd --frame 0 --gizmo-op "setkey:センター:0:1,2,3:0,0,0,1"

# (ii) 活范围 < 装载记录（测试注入）：播放/擦洗按活范围停或判越界
set MMDM_TIMELINE_SHRINK_LAST_FRAME=1
build\mmdm_gui.exe --timeline-dump build\tmp\live.json --model .dsh\tda\miku.pmx -->
    --motion （已移除的本机第三方见证现场） --timeline-play （数字按政策移除）
build\mmdm_gui.exe --timeline-probe --model .dsh\tda\miku.pmx --motion （已移除的本机第三方见证现场） -->
    --timeline-scrub 514
```

（上面三行的 `-->>` 只是排版折行，实际命令一行到底。）

### 验收（原始输出）

全量（带 Qt，`MMDM_QT_ROOT=<Qt 根> cmd //c "tools\test.bat"`，日志
`build/logs/t36-full-suite-final.txt`）：

```text
Ran 1018 tests in 380.558s

OK
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
[SKIP-CENSUS]   0 条：本机所有用例都真的跑了
[OK] 1018 个用例全部通过
[OK] tests
```

逐文件（票面点名 8 个 + 新文件，全部绿）：test_13 = 9、test_14 = 25、test_15 = 32、test_16 = 23、
test_18 = 22、test_28 = 19、test_33 = 22、test_34 = 22、**test_36 = 8（新）**
（基线 = 票 18 之后的 1010 + 8 = 1018；`test_15_timeline.py` 与 `test_33_write_back.py` 一字未改）。

`tests/test_36_session_honesty.py` 单跑：`Ran 8 tests ... OK`（本机 skip 0 条：`miku.pmx`、
`那份第三方动作见证`、`collect2/cam-authored.vmd` 都在）。

反证 6 条的原始输出（逐条：改 -> 构建 -> 跑一条 -> 还原 + 重建 -> 绿）：
`build/logs/t36-counterproofs.txt`（A1/A2/A3/B1 是批量跑的；B2/B3 在批量驱动被杀之后用同一套流程
单独跑，日志末尾照抄）。

`git status --short`（本票的 11 个文件 + 新用例；日志在 `build/logs/`、临时脚本在 `build/tmp/`，
两者都在 .gitignore 里；工作树根目录没有任何多余文件）：

```text
 M .scratch/gui-motion-editing/issues/15-timeline-and-scrubbing.md
 M .scratch/gui-motion-editing/issues/36-session-honesty.md
 M docs/build/qt-gui.md
 M src/gui/edit_seam.cpp
 M src/gui/edit_seam.h
 M src/gui/gizmo_session.cpp
 M src/gui/timeline.cpp
 M src/gui/timeline.h
 M src/gui/timeline_panel.cpp
 M src/gui/timeline_panel.h
?? tests/test_36_session_honesty.py
```

`git diff --numstat`：

```text
57	0	.scratch/gui-motion-editing/issues/15-timeline-and-scrubbing.md
147	8	.scratch/gui-motion-editing/issues/36-session-honesty.md
219	0	docs/build/qt-gui.md
48	2	src/gui/edit_seam.cpp
36	1	src/gui/edit_seam.h
9	3	src/gui/gizmo_session.cpp
167	7	src/gui/timeline.cpp
30	0	src/gui/timeline.h
38	5	src/gui/timeline_panel.cpp
12	2	src/gui/timeline_panel.h
1	0	tests/test_36_session_honesty.py（新文件，?? 没有 numstat）
```

（`src/gui/timeline_cli.cpp` 最终**不在**改动清单里：那次改动是中途为了让探针调注入而加的，
搬进 `TimelineSession::open()` 之后整段撤掉了 —— 只留下过 `"反证 B1"` 那类临时破口，
最终源码与 master 逐字节相同。）

### 没做成 / 没证到（照实说）

* 没有给 `CarrierVerdict.ok == false`（重编码本身失败）造真实反例（本机两份真值都能编码）；
  那条路只有"点名 + 声明没有结论"，用例里没有假装覆盖它。
* 没有给"不可复现时把差异修掉"做任何事（那是改用户数据）；也没给 GUI 加导出前再自检的关卡
  （GUI 目前不写文件 —— 写回盘那条路落地时要把这份结论带过去）。
* 没有测 `MMDM_TIMELINE_SHRINK_LAST_FRAME` 与别的注入同时开的组合（票面没有要求）。
* 票 19（IK 上的骨打键，ADR-0011 的懒接管）仍然没做 —— 与本票无关，登记在那里。
