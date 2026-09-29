# 48: 把"可入库的见证"入库（sdef-skin / append-translate 采集 + 我们自己 MMD 手工产出的相机 VMD）

**Status:** in progress（分支 `impl/ingest-witnesses`，worktree `.dsh/wt/t48`）

**由来**：t47 评估（`.dsh/wt/t47/build/legacy-asset-replacement.md`，248 行）的结论 = ★ **判据几乎都能替（仓内多数已有等价判据），见证替不了** ★ ——
"真 MMD / 真第三方作者写出的字节长这样"这一层只有**真 MMD 采集**或**人手在 MMD 里产出的文件**能给。本票把其中**可入库的那一半**入库。

## ★ tech lead 的裁决（ADR-0005 第 11 行的适用范围）★

「不入库」针对的是**第三方资产**（第三方模型、第三方作者的动作、以及**从它们派生**的真值）。
★ **我们自己在 MMD 里手工产出的文件（如 `cam-authored*.vmd`，416 B、只有相机段、不含任何第三方模型/动作内容）不是第三方资产 ⇒ 可以入库** ★，
入库时要在 `assets/fixtures/README.md` 写明"这是**我们自己**在 MMD 9.32 里手工导出的一次见证"（作者/日期/工具版本/摘要值），
免得后人看到"MMD 产出的文件在仓库里"以为是违反了资产政策。
（对照：`那份第三方动作见证` 是**第三方作者**的动作 ⇒ **永不可入库**；从 miku/那份第三方模型见证 派生的真值 ⇒ 依 ADR-（数字按政策移除） 留在仓库外。）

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

---

## 实现轮记账（2026-09-29，分支 `impl/ingest-witnesses` / worktree `.dsh/wt/t48`）

**代码 head sha**：`b70f7b4380c87b72b52bfa7ba0def4cd4f29ed97`（入库的资产 + 用例 + 文档 + README 全在那个提交里；
本节这段记账自身的提交紧随其后）。`git cat-file blob b70f7b4:<入库路径>` 的 sha256 与下表逐项相同
⇒ 入库字节就是换机器 checkout 出来的字节。

### ★ 三处票面与实际不符，已按 tech lead 的裁决改（实测为准）★

1. ★ **落点从 `assets/fixtures/` 改成 `assets/mmd-authored/`（批）** ★：票面写错了 —— `assets/fixtures/` 是
   **生成物目录**（`tests/test_02_fixtures.py::test_committed_assets_match_the_current_code` 断言**整树相等 +
   非冻结文件逐字节相等**；`manifest.json` / `README.md` 也由 `src/fixtures/fixtures_operator.cpp:847` 生成）
   ⇒ 一份**手工**文件放进去会让那条判据变红，而"为了放一份见证去放宽判据"是本末倒置（票面也禁止碰 `src/**`）。
   改为入库到**非生成**目录 `assets/mmd-authored/`（该目录 README 记 作者/日期/工具与版本/sha256/核验方式）。
2. `cam-authored-2.vmd` = **233 B**（不是"各 416 B"）：t47 报告 §5-⑤ 转记有误；票 24 的实现轮
   （`.scratch/gui-motion-editing/issues/24-camera-rewrite-through-file-level-read.md:71-72`）早就记对了。
   实测：`cam-authored.vmd` **416 B** / `63d71f84…`、`cam-authored-2.vmd` **233 B** / `f060b2e3…`。
3. `sdef-skin` 的**顶点级**文件 `oracle.vertices.jsonl` 一并入库（票面只列了 `oracle.jsonl` + `provenance.json`）：
   `test_14` 读的**就是**顶点级那份 ⇒ 缺它这一票达不到"摆脱 (c)"的目的。

### 入库清单（全部逐字节复制；`cmp` 无声）

| 入库路径 | 来源（采集现场） | sha256 | 改了什么 |
|---|---|---|---|
| `assets/oracle/append-translate/oracle.jsonl` | `.dsh/ground/collect/append-translate/out/oracle.jsonl` | `153e17559b262b6364415844b76914bed14c17428899875a48343e9edf9dd792`（155 样本） | **零改动** |
| `assets/oracle/append-translate/provenance.json` | 同上 | `5a48108224bb0e49cfceaec52ea0c6b5a75b002b86885d089850d969ed0e4fc0` | **零改动** |
| `assets/oracle/sdef-skin/oracle.vertices.jsonl` | `.dsh/ground/collect/sdef-skin/out/oracle.vertices.jsonl` | `7f5247a7c21f0d5fb4f9d49cf2a13972e6571ab09713543bc152b7b6344065aa`（984 样本） | **零改动** |
| `assets/oracle/sdef-skin/oracle.jsonl` | 同上 | `67468c2e7c76d617b01ba5b05d434d0e7ceb614aa8927306e1405fb913f54fe0`（123 样本，骨骼级伴生流） | **零改动** |
| `assets/oracle/sdef-skin/provenance.json` | 同上 | `8d801e7b005fab0cdee39fce589a580c8597d135708f2417b8857293877fbdf7` | **零改动** |
| `assets/mmd-authored/cam-authored.vmd` | `.dsh/ground/collect2/cam-authored.vmd` | `63d71f8498328b3601057d551db55a716c6eb653d8195310dc7aaad67419b063` | **零改动** |
| `assets/mmd-authored/cam-authored-2.vmd` | `.dsh/ground/collect2/cam-authored-2.vmd` | `f060b2e3195af399212295158be020c6507275100e3a91eac175db9344afbc55` | **零改动** |

★ **入库改动可以为零（先例）** ★：两份 provenance 的 `model` / `motion` 路径**本来就写着**
`assets/fixtures/<name>.{pmx,vmd}`（sha256 也本来就命中）⇒ **没有 `ingest` 块、没有旧→新**
（对照票 28 的"只改一处"）。核验：`git hash-object -w --path <path> <file>` 出来的 **入库 blob 的 sha256
== 上表的记账值** ⇒ 换机器 checkout 出来的字节就是被钉的那些字节（不是"只在本地对不对"）。
两份 provenance 都是 `/1`（没有 `switches` / `vertex_stream`）⇒ 读侧 **UNKNOWN**，**不许**升成 `/2`。

### cam-authored 的入库依据（★ 唯一依据：用我们自己的读取器逐段核 ★）

`mmdm camera_dump --rewrite` 对两份都 **rc=0**，自报 `1 light / 1 self shadow / 0 IK / 0 bone / 0 morph`，
读→写**逐字节相同**；同一把尺子对带骨段的 `assets/fixtures/single-leg-ik.vmd` 是**点名拒绝**
（rc=1、`an MMD camera action is camera-only`、不留产物）⇒ 这条判据有失败的一侧。
另有独立段走查（`tests/test_48_ingest_witnesses.py` 里的 Python 实现）：**走到 EOF 精确**
（416 / 233 字节全部被某一段认领），相机键在**文件里的顺序**就是 `0,15,7,26,30` / `0,20`（不是升序），
模型名字段 = `"カメラ・照明" + 0x00 + "on Data"` ⇒ 没有任何第三方内容。

### 普查前后数 + 计数钉子（逐条 旧→新）

* **普查**：骨骼级 6 份 / 1242 样本 → **7 份 / 1397 样本**（+ `append-translate` 155）；顶点级 7 次 → **8 次**
  （+ `sdef-skin` 984）；`assets/oracle/` 下带 provenance 的记账目录 14 → **16**。

| 用例 | 旧 | 新 | 为什么 |
|---|---|---|---|
| `tests/test_28_clean_ik_truth_ingest.py` | `BONE_SAMPLES_AFTER_T28 = 6`、`BONE_SAMPLE_ROWS_AFTER_T28 = 1242` | `BONE_SAMPLES_AFTER_T48 = 7`、`BONE_SAMPLE_ROWS_AFTER_T48 = 1397` | 往 `collected_samples` 加了 `append-translate`（骨骼级 155）⇒ 6→7 份、1242+155=1397 行。**仍是"恰好相等"**；常量同时改名（旧名里的 T28 会误导） |
| `tests/test_19_vertex_oracle_samples.py` | `assertEqual(set(recorded), set(RUNS))`（7 次） | `assertEqual(set(recorded), set(RUNS) \| set(EXTRA_VERTEX_RUNS))`（8 次；新条目的三个 sha256 / 样本数 / 帧号逐条断言） | 往 `collected_vertex_samples` 加了 `sdef-skin`（984 顶点样本、帧 0..40）。**没有**放宽成"至少包含"；`sdef-skin` 不进 `RUNS`（那张表按"只采帧 0"的结构逐条断言，硬塞会把断言写成错的） |
| `tests/test_13_oracle_samples.py` | `expected = SAMPLES ∪ NOCAM_SAMPLES`（6 份） | `expected = SAMPLES ∪ NOCAM_SAMPLES ∪ APPEND_TRANSLATE_SAMPLES`（7 份） | 同第一条；**仍是"恰好相等"** |
| `tests/test_ground_truth_location.py` | `REQUIRED_TRUTH_FILES` 含 `("collect","append-translate","out","oracle.jsonl")` 与 `("collect","sdef-skin","out","oracle.vertices.jsonl")` | 删掉这两条（**就地留注释说明不是漏登记**） | 这两份已入库、消费者已改读库内 ⇒ 它们不再是"本机有现场却少了文件"的入口（现场被清掉也不该红） |
| `tests/test_14_sdef_real_spherical_deform.py` / `tests/test_c3_append_translate.py` | 真值走 `gt.require(...)` 去**仓库外**现场 | 读 `assets/oracle/{sdef-skin/oracle.vertices.jsonl, append-translate/oracle.jsonl}` | 票面第 1 条的目的（让这两条"摆脱 (c)"）。**判据（sha256 钉 + 数值断言 + 反证）一个字都没改**，只换了"真值从哪来"；两条也因此**不再 import ground_truth** |

### `RequiredTruthFilesTest` 的 marker（本票第 3 条）

`site_marker()` 从"祖先链上有一个 `.dsh` 目录"改成"**真值现场本身**（`<p>/.dsh/ground`）在不在，
或 `$MMDM_GROUND_DIR` 是否**显式给出**"。实测（仓库外模拟树 `D:\t48-sim`，全部原始输出在实现轮回报里）：

| 臂 | 改前（旧 marker） | 改后（新 marker） |
|---|---|---|
| `.dsh/` **在**而 `.dsh/ground` **不在** | ★ **红**（`RequiredTruthFilesTest` 报 11 条"本机有 `D:\t48-sim\.dsh` 却解析不到真值现场"）★ | ★ **绿**（该用例 skip：`真值现场**本身**不在本机…⇒ 干净克隆 / 已清场`）★ |
| `$MMDM_GROUND_DIR=<空目录>` | 红（本来就该红） | ★ **红**（`真值现场在（D:\t48-empty-ground），但这次要用的文件不在`；**0 skip** ⇒ 没退化成 skip）★ |

新增一条反证 `test_the_marker_is_the_site_itself_not_the_dot_dsh_directory`：`.dsh/` 在而 `.dsh/ground` 不在 ⇒
标记必须**消失**；`.dsh/ground` 一在 ⇒ 标记必须回来；`$MMDM_GROUND_DIR` 显式给出（哪怕指到不存在的目录）⇒
标记**照样成立**，红由 `require()` 判。

### 换机器（票 28 的验收 c 同款）

把 `tests/` + `assets/` + `tools/` + `scripts/` + `profiles/` + `src/` + `build/*.exe` 拷到**仓库外**
`D:\t48-sim`（那里**没有** `.dsh`）后跑相关模块：**test_48 13/13、test_14 3/3、test_c3 12/12、
test_13 8/8、test_19 7/7、test_28 13/13、test_27 23/23 —— 全绿、`[SKIP-CENSUS]` 0 条**。

### 没做到的 / 留给下一步

* `cam-authored` 的**原始消费者没有改路径**（`test_04c` / `test_24` / `test_34` / `test_23` / `test_36` /
  `test_32` / `test_17` 仍走 `ground_truth.require("collect2","cam-authored.vmd")`）—— 票面给 `tests/**` 的边界是
  "新增用例 + 计数钉子"，改 7 个既有模块的读取路径超出它；t47 §5-⑤ 把这一步列为"落地后能删"的下一步。
  ★ 因此 `.dsh/ground/collect2/cam-authored{, -2}.vmd` **暂时不能删**（删了那 7 个模块会因"现场在而文件缺"变红）★；
* `tests/oracle_common.py` **一个字节都没动**（票 28 的裁决："下一份真值入库时只改记账面与计数钉子，读侧不许动"）——
  它注释里"截至票 28 共 14 份"那句说明性计数现在**已过期**（实际 18 份）；要更新它得由 tech lead 再裁一次
  （改这一句不影响行为，但那是"动读侧"）。
* `.dsh/ground/collect/{sdef-skin,append-translate}/**` **本轮没有删**（清场是另一票的事；删它们已经安全，
  因为消费者改读库内了 —— 见 `docs/agents/dsh-layout.md` §1/§2）。
