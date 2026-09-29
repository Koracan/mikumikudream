# 49: 清场前必须先修的两个坑（真值现场 marker + 一条不带候选的 skip）

**Status:** in progress（分支 `impl/cleanup-traps`，worktree `.dsh/wt/trap`）

**由来**：t47 评估 §7 独立复现（干净克隆只有 `test_03_inspect`(2) + `test_03_motion`(6) 红，其余 28 个模块**响亮 skip**）。

## 坑 1（**清场必踩**）：`tests/test_ground_truth_location.py:190-207` `RequiredTruthFilesTest`

它的 marker 现在是"**祖先里有一个 `.dsh`**"⇒ 一旦"**删 `.dsh/ground` 但留 `.dsh/`**"（miku / Qt / vendor 还在，这是**常态**）就**变红**，看到的人会以为清场弄坏了东西。
★ 改成判"**真值现场本身在不在**（或 `$MMDM_GROUND_DIR` 是否显式给出）**" ★，并**保留**：`$MMDM_GROUND_DIR` 显式指向**空目录** ⇒ 仍**红**（那是"环境坏了"档，不许退化成 skip）。

## 坑 2（违反 `AGENTS.md` ②）：`tests/test_06_bake.py:590-591` 有一条**不带候选**的 skip

② 要求 skip 必须打印**原因 + 找过的全部路径 + 取回命令**。补上（照 `tools/vendor_refs.py` / `ground_truth.py` 的消息形状），并让文档纪律守卫（`tests/test_02_discipline_docs.py`）**盖住这条路径**。

## 判据（每条都要有会失败的路）

* 坑 1：**模拟"`.dsh/` 在而 `.dsh/ground` 不在"** ⇒ 该用例必须**绿**（改前红）；`$MMDM_GROUND_DIR=<空目录>` ⇒ 必须**红**；两条都贴原始输出；
* 坑 2：把候选文本删掉 ⇒ 守卫**必须红**（贴输出）；恢复 ⇒ 绿；
* 窄跑：`test_ground_truth_location`、`test_06_bake`、`test_02_discipline_docs`，全带 `[SKIP-CENSUS]`；
* 若必须改守卫的期望文本 ⇒ **逐条报我 旧→新 + 为什么**，不许为绿放宽。

## 边界

只许动 `tests/test_ground_truth_location.py`、`tests/test_06_bake.py`（+ 若必须，`tests/test_02_discipline_docs.py` 的守卫文本 ⇒ 报我）。
不许碰 `src/**`、`assets/**`、`docs/adr/**`、`AGENTS.md`、`tests/run_all.py`、`tests/ground_truth.py` 的**行为**、`tests/test_run_all_stale_guard.py`、别人的票面。**不要 merge/push。**