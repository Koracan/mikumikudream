# 36: 会话的诚实 —— 装载时载体自检 + 播放范围跟随活范围

**What to build:** 会话不能对两件事保持沉默：(i) 它装载的动作**能不能逐字节复现**；
(ii) 编辑让动作变短之后，**播放范围**必须跟着变。

**Status:** ready-for-agent

**Blocked by:** None（票 33 已并入 master）

**发现于**：票 33 的三条待裁决 → tech lead 2026-09-29 裁决。

## (i) 装载时跑载体自检，结论留在会话里；写回路径**不许静默**

今天**只有 CLI 的 `execute`** 有载体自检（"未编辑的动作重编码 == 源文件字节"，票 32 交付，16 行实测表）。
GUI 缝遇到"内部表示装不下这份动作"的输入时，会**静默产出一份与源文件不同的字节** ——
用户会拿到一份**他没碰过的字节被改掉**的文件。这正是本仓库一路拒绝的那一格。

要求：
- [ ] **装载（打开动作）时**跑一次自检，把结论**留在会话里**（并在 `--timeline-dump` 的 JSON 里可见）。
- [ ] 写回路径在"不可复现"时**不许静默**：必须**响亮地点名首差偏移 + 两个长度**（照 CLI `motion_edit.source_not_reproducible` 那句话的形状）。
- [ ] **不要求拒绝保存**（与 CLI 的 `execute` **不同**）：在 GUI 里把用户的活弄没，比"改了几个字节但说清楚"更糟。
      这条口径差异**是有意的**，请写进 `docs/build/qt-gui.md` 并说明理由。
- [ ] 判据（要有牙）：拿一份**不可复现**的动作（`cam-authored.vmd` 那一类）⇒ 会话结论非空、写回时打出点名行；
      把这段去掉 ⇒ 用例**必须红**。

## (ii) 播放/暂停范围必须跟随**活**范围

票 33 让 `Scene::timeline.end` 活了，但 `TimelineRun::end_frame` 仍是**装载记录**。
**删掉末帧的键之后，播放还跑到那些已经没有键的帧上** —— 用户可见的错。

要求：
- [ ] GUI 的播放/暂停（**控件那条路**）按**活范围**停；`end_frame`（装载记录）可以留作诊断。
- [ ] **这条会动票 15 锁过的一条边界语义** ⇒ 必须**显式**：把票 15 的记录与 `docs/build/qt-gui.md` 的相关段一并更新，
      **写明"由谁取代、为什么"**，不许静默改。
- [ ] 判据 + 反证：让播放仍按装载记录停 ⇒ 用例**必须红**。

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
