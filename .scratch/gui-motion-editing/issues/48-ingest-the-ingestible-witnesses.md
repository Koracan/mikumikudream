# 48: 把"可入库的见证"入库（sdef-skin / append-translate 采集 + 我们自己 MMD 手工产出的相机 VMD）

**Status:** in progress（分支 `impl/ingest-witnesses`，worktree `.dsh/wt/t48`）

**由来**：t47 评估（`.dsh/wt/t47/build/legacy-asset-replacement.md`，248 行）的结论 = ★ **判据几乎都能替（仓内多数已有等价判据），见证替不了** ★ ——
"真 MMD / 真第三方作者写出的字节长这样"这一层只有**真 MMD 采集**或**人手在 MMD 里产出的文件**能给。本票把其中**可入库的那一半**入库。

## ★ tech lead 的裁决（ADR-0005 第 11 行的适用范围）★

「不入库」针对的是**第三方资产**（第三方模型、第三方作者的动作、以及**从它们派生**的真值）。
★ **我们自己在 MMD 里手工产出的文件（如 `cam-authored*.vmd`，416 B、只有相机段、不含任何第三方模型/动作内容）不是第三方资产 ⇒ 可以入库** ★，
入库时要在 `assets/fixtures/README.md` 写明"这是**我们自己**在 MMD 9.32 里手工导出的一次见证"（作者/日期/工具版本/sha256），
免得后人看到"MMD 产出的文件在仓库里"以为是违反了资产政策。
（对照：`tok.vmd` 是**第三方作者**的动作 ⇒ **永不可入库**；从 miku/hutao 派生的真值 ⇒ 依 ADR-0005 留在仓库外。）

## 要做的（**照票 28 的先例**：`assets/oracle/{ikon-nocam,ikoff-nocam}` + `tests/test_28_clean_ik_truth_ingest.py`）

1. **入库两份采集**（模型与动作都是**库内样机**、provenance 已 pin ⇒ 可入库）：
   * `.dsh/ground/collect/sdef-skin/out/{oracle.jsonl,provenance.json}` ⇒ `assets/oracle/sdef-skin/`（让 `test_14` 摆脱 (c)）；
   * `.dsh/ground/collect/append-translate/out/{oracle.jsonl,provenance.json}` ⇒ `assets/oracle/append-translate/`；
   * 形状照既有 14 份；**`/1` 与 `/2` 不许混读**（`/1` ⇒ UNKNOWN，不是 null、"当时是关的"）；`status.json` 普查数同步；README 记账表 +N 行；
2. ★ **入库我们自己 MMD 手工产出的相机 VMD** ★（t47 报告 §5-⑤ 提到的 `cam-authored*.vmd`，各 416 B）：
   先**定位**它们（grep t47 报告与 `.dsh/ground/`），核对"只有相机段、无第三方内容"（**用我们的读取器逐段核**，贴输出），再入库到 `assets/fixtures/`；
   manifest/README 记 **作者/日期/工具与版本/sha256**；
3. **清场前必须先修的那两个坑之一**（另一个见票 49）：`tests/test_ground_truth_location.py:190-207` 的 `RequiredTruthFilesTest` ——
   它的 marker 现在是"**祖先里有 `.dsh`**"⇒ 一旦"删 `.dsh/ground` 但留 `.dsh/`（miku/Qt/vendor 还在）"就**变红**。★ 改成"**真值现场本身在不在**（或 `$MMDM_GROUND_DIR` 是否显式给出）**" ★，
   并保留它的既有语义（`$MMDM_GROUND_DIR=<空目录>` ⇒ 仍**红** —— 那是"环境坏了"档，不许变成 skip）。

## 判据

* **普查一致性**：`status.json` 的数 == 目录实际内容（一条**会失败**的普查断言）；改某个数 ⇒ 必须红；
* **样本数 == `oracle.jsonl` 行数**（独立解析）；入库的 oracle **逐字节复制**；provenance 的改动（若有）**逐条报我 旧→新 + 为什么**；
* ★ **"换机器"证明** ★：把 `tests/`+`assets/` 拷到**仓库外**（那里没有 `.dsh`）跑 ⇒ 相关用例**全绿、0 skip**（票 28 的验收 c 同款）；
* **`[SKIP-CENSUS]` 0 条**；若改了任何既有用例的计数钉子 ⇒ **逐条报我 旧值→新值 + 为什么**（**不许**为绿放宽）；
* **反证**：把入库的 provenance 改一字节 ⇒ 必须红（票 28 那条消息模板可复用）。

## 边界

拥有：`assets/oracle/**`、`assets/fixtures/**`（**往库里加**）、`tests/**`（新增用例 + 计数钉子，**逐条报我**）、`docs/`、本票面。
不许碰：`src/**`、`docs/adr/**`、`AGENTS.md`、`tests/run_all.py`、`tests/ground_truth.py` 的**行为**（票 49 另有安排）、`tests/test_run_all_stale_guard.py`、别人的票面。**不要 merge/push。**