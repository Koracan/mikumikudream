# 56g: ★ `assets/**` 进入判据 E 的面，并把两条"面外"残留清干净 ★

**Status:** implemented（判据 = `tools/check_purged_summaries.py` 的**五**条路；E 的作用面从**三**张长到**四**张
（+ `assets/**`），★ 判法**一字不放宽** ★；`tests/test_56b_purged_summaries_guard.py` 23 条 → **27 条**，原 23 条一条没删）
**分支:** `impl/56g-assets-surface`（工作树 `.dsh/wt/t56g`，主检出 HEAD 没动）
**来由:** 票 56f 把它**改动面之外**的两条同类残留在票面 §5 里逐个判完、**没动**：
① `assets/oracle/README.md:50`（那条被更正过的 **Blender 对照**的采样数与读数）—— 它落在**两条判据面之外**
（E 只扫 `tests/**` + `.scratch/**` + `src/**`，D 只扫 `docs/**` 与仓库根 `*.md`）⇒ ★「面外」=「没人判」★；
② `.scratch/cli-bake-pipeline/issues/19-*.md:25` 的一串计数（**归属未定**）。本票处置这两条，并把面补齐。

## §0 纪律（逐条）

| 纪律 | 状态 |
|---|---|
| 不许把见证测量值写进脚本 / 登记表 / 票面 | ✅ 判据脚本与两张登记表只加**类别 + 主题词**；本票面每一处只写**位置 + 类别**，证据写**怎么复算**、不写数值 |
| ★ 字节被钉住的文件改一边必须跟上另一边 ★ | ✅ 本支**一个被钉住的字节都没动**：`assets/oracle/*/provenance.json`、`assets/oracle/*/oracle.jsonl`、`assets/fixtures/**`、`scripts/mmd_oracle_collect.py` 改动数为 **0**；窄跑里 `test_13_oracle_samples` / `test_28_clean_ik_truth_ingest` / `test_58_real_mmd_attribution` / `test_02_fixtures` 全绿 ⇒ 那些 sha256 钉子原样成立 |
| 本支不碰 `src/**` | ✅ `git diff --name-only` 里没有 `src/` |
| 不许 `--allow-stale-binary`、不许刷 mtime | ✅ 窄跑前跑的是 `tools\build.bat` 的**真构建**（rc=0） |
| 只读 `.dsh/ground/` | ✅ 只读（复核归属时读过它的 provenance 与 oracle）；**没有**把任何见证数值写进受版本控制的文件 |
| 不 merge / push；全量由 tech lead 跑 | ✅ |
| 反证：每条判据都要有会失败的路径 | ✅ 本票新增 4 条（§4），全在**临时 git 仓库**上做（不动真树、不改期望值） |

## §1 逐处处置（**位置 + 类别**，不复述任何见证数值）

| # | 位置 | 类别（谁的数） | 处理 |
|---|---|---|---|
| ① | `assets/oracle/README.md:50-53` | 被更正过一次的 **Blender 对照**的三个量：排除的**骨数** / **超差样本比** / **worst 读数**（票 12 那张表里被**转记到 saba 名下**的那一对） | 整句换成**票 12 自己已经用过的占位式**（`0/（样本数按政策移除） 超差 / worst （读数按政策移除）`）+ 标准历史标注；★ **结论一字不改** ★（那个数是 Blender 对照、当时被转记到 saba 名下、saba 在那份**已移除**的稠密烘焙产物上能对齐只因为**每帧都有键**） |
| ② | `assets/oracle/synthetic/provenance.json:10` | **同一对读数的第二份副本**（56f 的清单里没有；我扫 `assets/**` 面时找到） | 同法处置，并把"它是 **Blender 对照**、不是 saba 对照"这条**更正**一起写进那一句 |
| ③ | `.scratch/cli-bake-pipeline/issues/19-*.md:25` | 前置那**一个**计数 = **被移除的那份见证模型的骨数**（证据见 §2）；同串的**四个**计数 = **我们自己**四份入库样机的骨数 | 前置数 → 删 + 标准历史标注；四个**留**，并在票面写明证据（对得上 `assets/fixtures/manifest.json` 的 `counts.bones` 与该票自己那张表的「骨」列） |
| ④ | `.scratch/cli-bake-pipeline/issues/06-*.md:123,124,131,132,133,146,251` 与 `12-*.md:37,112,114` | **同一个数**的第二批副本：Blender 对照里"**排除的那批对照组骨**"的 **2 位骨数**（= 见证模型骨数的一个**子集**），外加同一句里的一个**派生占比**与两处**偏差读数** | 全部 → 占位式（`那批骨` / `（数量按政策移除）` / `（占比按政策移除）` / 标准历史标注）；★ **结论与关系一个字没动** ★（"排除清单是量出来的"、"烘焙几乎是恒等变换"、"Blender 侧的对照组骨"） |

★ **为什么第 ④ 条也做（它不在 56f 的登记清单里）** ★：它与我这一轮从 `assets/oracle/README.md` 删掉的是
**同一个数、同一句话** ⇒ 留着就与本轮自相矛盾。★ 它也正是 E 文件头写明的「**按值复核**」那一层 ★：
2 位数、又没有形状词，**E 的值形状看不见它**（B 也看不见：那几行里一个"第三方/见证"字都没有、也没有名字命中）
⇒ 只能靠**按值**逐个判"这个数是谁的"。
（tech lead 2026-09-30 复核：**那 10 行不回退**。）

## §2 ★ 两条证据："归属未定" → "见证的"（写清**怎么复算**，不写数值）★

1. **那个 oracle 就是被移除的那份见证**：`.dsh/ground/oracle/provenance.json` 的 `model.0.sha256`
   与 `.dsh/ground/` 下那份**被移除的模型见证**的 `*.pmx` **逐字节相同**（两份各 `sha256sum` 一次即可复算）；
   它的 `motion.path` 指向**那份动作见证**。
2. **前置那个计数 = 见证模型的骨数**（★ **算出来的**，不是"看着像" ★）：
   `provenance.json` 的 `samples` ÷ （`frames.end − frames.start + 1`）
   = 该目录 `oracle.jsonl` 里 **distinct 骨名数**
   （每行 `json.loads` 取 `bone` 去重；也可与 `provenance` 里 `bones.0` 那个下标列表的**长度**互相对一下）
   ⇒ 它**不可能**是我们入库样机的计数（我们那四份的骨数在 `assets/fixtures/manifest.json` 的 `counts.bones`，
   与**后四个**计数逐份相同）⇒ 前置那个是**见证派生的** ⇒ 清。
> ★ 口径更正 ★ 56f 票面 §5 第 4 条把这一串读成"每份的样本数与对照数"；本票**按值复核**后的口径是：
> **前置 = 见证模型的骨数**（证据如上），**后四个 = 我们四份样机的骨数**（证据在 manifest 与该票自己的表）。
> ★ **复算命令与中间量只活在复核现场** ★（纪律：指纹 / 见证测量值不进仓库）。

## §3 (b) 判据 E 的**第四张面**：`assets/**`（★ 本轮核心 ★）

### §3.1 实现（只加面，不放宽）
* `WITNESS_SURFACE_RE`：`^(?:tests/|[.]scratch/|src/|assets/)`。
* 值形状仍是**四类**：长十六进制摘要 / 数字+字节(bytes) / 数字+样本(samples) / **数字+形状词**（结构统计）；
  锚仍是**两类**：名字词 ∪ 形状词；窗口仍是锚的 **±2 行**。★ 判法**一字不放宽** ★。
* 文件头补了"为什么连 `assets/**` 也要判（票 56g）"与"为什么**不**搬 D 的'一律登记'"，并把它写进
  "★ 会失败的路径 ★"第 10 / 11 条。

### §3.2 ★ 不许误伤我们自己的资产 ★
* `assets/fixtures/{README.md,manifest.json}` **照旧**在 `SKIP_FILES`（生成物；生成物与来源的一致性由
  `test_02_fixtures` 钉住）。
* `assets/oracle/*/provenance.json` / `assets/oracle/*/oracle.jsonl` 里成百上千条**我们自己**的摘要与体量
  **没有见证语境** ⇒ **不进扫描面**（反证 (ii) 把这一条钉住）★ ⇒ 在那一面上搬"一律登记"只会让 `assets/**` 一律红 ★。
* 扩面后**整个 `assets/**` 只点亮 1 行** ⇒ 走**逐条类别登记**（§3.3）。

### §3.3 新增的**类别**登记（逐条；**一个数值都没写**）

| id | kind | glob | line（主题词） | 它豁免的是 |
|---|---|---|---|---|
| `our-ingested-sample-counts-in-status` | `samples` | `assets/oracle/status[.]json` | `sdef-skin|append-translate` | 我们自己**入库**的两份采集的**样本数**：它们进窗口，只是因为同一份 `status.json` 上面那几行是"见证的样本不得入库"这条政策的**中性措辞引用**；那两个数就在**同一份文件**的 `collected_vertex_samples` / `collected_samples` 里，**当场可复算**（`assets/oracle/README.md` 的记账表也逐份列着） |

★ **豁免数 10 → 11** ★（`assets/**` 只新增这**一条**）。★ 它**承重** ★：抽掉 ⇒ 它豁免的那一行**立刻红并点名**（反证 (iii)）。

## §4 ★ 三条反证（原始输出；注入值全是当场编的；本票面按最严口径写成占位符）★

**前提**：临时 git 仓库 = 三份**真文件**的拷贝（`assets/oracle/README.md` + `assets/oracle/single-body-drop/provenance.json`
+ `assets/oracle/status.json`）。

**(0) 干净副本**：`rc=0`

```text
[SUMMARY] 扫描 3 个受版本控制的文本文件 / … / E tests+.scratch+src+assets 见证语境里的测量 0 处（类别登记豁免 1 处）
[OK] 判据成立：…
```

**反证 (i)：往 `assets/**` 的**真 markdown** 里塞一条见证**结构统计** ⇒ 必须红并点名 文件:行**

★ 注入行**故意不带**"第三方 / 见证 / 历史触发点"那些词 ★ —— B 的语境词表里**没有形状词**，所以它看不见这一行
⇒ 红的那一条**只可能**是 E（这证明"这张面 + E 的形状锚"是**承重**的，不是"顺手也会红"）。

```text
rc=1
[RED] E 见证语境里的测量（结构统计）assets/oracle/README.md:569: （反证用）该类资源的形状统计 <当场编的计数> 非规范插值块
[SUMMARY] … 测量 0 处 … / E tests+.scratch+src+assets 见证语境里的测量 1 处（类别登记豁免 1 处）
[RED] 判据不成立：1 处（见上）
```

⇒ **删掉注入的那一行** ⇒ 回到 (0) 的 `[OK]`（rc=0）。

**反证 (ii)：★ 不许假红 ★ 我们自己的摘要 + 我们自己资产的体量（旁边没有任何见证语境）⇒ 必须绿**

```text
（注入：一行「我们自己的入库资产 assets/oracle/single-body-drop/oracle.jsonl 的摘要 <当场编的 64 位十六进制串>、体量 <当场编的字节数>」）
rc=0
[SUMMARY] … E tests+.scratch+src+assets 见证语境里的测量 0 处（类别登记豁免 1 处）
[OK] 判据成立：…
```

**反证 (iii)：把 `assets/` 那条**类别**登记抽掉 ⇒ 它豁免的那一行立刻红并点名**（登记是承重的）

```text
（带那条登记）  rc=0  [OK] 判据成立：…
（抽掉那条登记）rc=1
[RED] E 见证语境里的测量（样本数）assets/oracle/status.json:36: …t48_ingest_note": "… sdef-skin（顶点级 <我们自己那份的样本数> 样本 …）与 append-translate（骨骼级 <同上> …
[SUMMARY] … E tests+.scratch+src+assets 见证语境里的测量 1 处（类别登记豁免 0 处）
[RED] 判据不成立：1 处（见上）
```

★ 这三条都**进了闸门** ★：`tests/test_56b_purged_summaries_guard.py` 新增 `TheWitnessContextSurfaceCoversAssetsTest`
（**4 条**用例：干净副本绿 / (i) 红并点名**并**删掉转绿 / (ii) 绿 / (iii) 登记承重）。既有 **23 条**一条没删。

## §5 ★ 边界裁定（tech lead 2026-09-30，写进票面）★

★ **miku 与 lamb 的读数不在"被移除见证"这一类里，一律不动。** ★

* 它们是**保留下来的第三类依赖**（`docs/agents/dsh-layout.md` §0.1 的 (b) 类里**"判产品所需"**那一条）：
  `miku` = **完整人物模型**的用例（`require_miku()`：缺 ⇒ **红 + 取回命令**，**不许 skip**）；
  `lamb` = **动作文件级**的标准件（`require_lamb()`：同一个形状，同一个 `RequiredAssetMissing`）。
* ⇒ `docs/adr/0011-*.md` 的 miku θ6.40 / θ3.75、票 44 / 45 的 121 帧对比那一批**都留**：
  那是**我们自己的**测量，而且是 ADR-0011 那条线的**核心证据**。
* ⇒ ★「按外部资产派生的读数**再清一轮**」**不做** ★ —— 除非 tech lead 另开票。
* （56c 那一轮把"miku 帧（数字按政策移除）"改掉的地方：那是**见证当输入**的那种读数 ⇒ **口径不变** ✓。）

## §6 窄跑（全带 `[SKIP-CENSUS]`，**0 条**）

本树**真构建**（`cmd //c tools\build.bat`）：**rc=0**；**没有** `--allow-stale-binary`、**没有**刷 mtime；
**没有碰 `src/**`**（"不必重建"是"没改代码"的意思，不是"拿旧 exe 跑"）。

| 模块 | 结果 |
|---|---|
| `test_56b_purged_summaries_guard` | **27 绿 / skip 0**（原 23 条 + 新增 4 条） |
| `test_02_discipline_docs` | **14 绿 / skip 0** |
| `test_io_docs_pins` | **6 绿 / skip 0** |
| `test_02_fixtures` / `test_13_oracle_samples` / `test_28_clean_ik_truth_ingest` / `test_58_real_mmd_attribution` | **19 / 8 / 13 / 7 绿**，各自 **skip 0** |
| 上面每一跑都带 `[SKIP-CENSUS]` | 全部 **0 条** |
| 判据本体（工作树，含本票面） | `[SUMMARY] 扫描 486 个受版本控制的文本文件 / 名字命中 12 处 / 允许幸存 12 处 / 测量 0 处 / 结论标注 … 处 / D 文档面长十六进制 49 处（未登记 0）/ D 外部来源字节数 8 处（未登记 0）/ E tests+.scratch+src+assets 见证语境里的测量 0 处（类别登记豁免 11 处）` ⇒ `[OK] 判据成立` |

★ 计入本票面之后 `[SUMMARY]` 的**结论标注**数会随本文件里出现的标准标注条数变化（面不变、判定不变）★。

## §7 没做到的 / 上报裁决（★ 逐条，位置 + 类别 ★）

1. **全量没跑**（tech lead 跑）；**没有** merge / push。
2. ★ **`scripts/mmd_oracle_collect.py:79`** ★ ⇒ 按 tech lead 2026-09-30 的裁决**保持不动**：它的字节被入库
   provenance 的 `collector_sha256` 钉死（`tests/test_58_real_mmd_attribution.py` 直接钉）⇒ 改一个字就断链。
   ★ 它在**新面上也不红**（登记为例外 + 形状那一档的类别阈值）★ —— 原样。
3. **`assets/oracle/README.md:49` 的 saba 偏差读数**（在**我们自己**的样机上量的）⇒ 判为**我们自己的**测量 ⇒ **留**
   （与票 12 的处置同口径：那对读数用的是 `append-chain` / `chain-hang` 样机）。
4. **`assets/oracle/README.md` 记账表里那几百条 sha256 / 样本数 / 体量** ⇒ 全是**我们自己**入库资产的记账
   （`assets/fixtures/**` + 入库 oracle），**没有见证语境** ⇒ 面扩进来之后**照样绿**（这是 (ii) 想钉住的那件事的
   真实体量：不是我挑了几个样例，而是那一面本来就长这样）。
5. **`assets/mmd-authored/README.md`**（我们自己手工导出的相机动作见证）⇒ ★ **是我们自己的** ★
   （票 48：`cam-authored.vmd` / `cam-authored-2.vmd` 的体量与 sha256 由 `test_48_ingest_witnesses` 钉着），
   与那两份**被移除**的见证无关 ⇒ **留**；它在 `assets/**` 上新面里**没有触发任何一条**。
6. 本票**没有**新开"按外部资产派生读数"的清理线（见 §5 的边界裁定）。
