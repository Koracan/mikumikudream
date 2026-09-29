# 56f: ★ 历轮票面与 `docs/**` 上**最后一类残留**（见证的结构统计 / 体量 / 帧域 / 采样数 / 派生读数）离场 ★

**Status:** implemented（判据 = `tools/check_purged_summaries.py` 的**五**条路；`tests/test_56b_purged_summaries_guard.py` 从 **19 条长到 23 条**：新增 4 条都真跑 E/D，其中一条是「不许假红」）
**分支:** `impl/56f-historical-faces`（工作树 `.dsh/wt/t56f`，主检出 HEAD 没动）
**来由:** 票 56e 把 `tests/**` + `tools/**` 清干净后，把它**改动面之外**的同类残留在票面 §4.2 里逐个判完、**没动**：`.scratch/**` 历轮票面（它登记 **26 行 / 9 个文件**）+ `docs/adr/0011-*.md:31`（1 行，判为**见证派生**）。本票清掉它们。

## §0 纪律（逐条）

| 纪律 | 状态 |
|---|---|
| 不许把见证测量值写进脚本 / 登记表 / 票面 | ✅ 本票面的每一处只写**位置 + 类别**；判据脚本与两张登记表**一个值都没加** |
| 本支不碰 `src/**` | ✅ `git diff --name-only` 里没有 `src/`（所以是"不必重建"，不是"跳过重建"）；为了窄跑还是**真构建了一次**（见 §4） |
| 不许 `--allow-stale-binary`、不许刷 mtime | ✅ 窄跑前跑的是 `tools\build.bat` 的**真构建**（rc=0） |
| 只读 `.dsh/ground/` | ✅ 没动共享真值现场 |
| 不 merge / push；全量由 tech lead 跑 | ✅ |

## §1 我扫到的总数 vs 56e 登记的 26 行

**两种扫法都自己重跑了一遍**（不只看 56e 那张表）：

1. **指纹扫**：拿 `25c8f17^`（票 56 之前的树）里**名字命中行**（含正负 2 行邻域）的数值 token 当指纹集，回到当前树逐个找。
   指纹集只活在复核现场（纪律：不进仓库）。结果：当前树上仍有指纹命中的**行**里，属于那两份被移除见证（及其派生读数）的**是下面 §2 的表**；其余命中全是**我们自己的**数（我们样机的帧域与键数、nanoem 源码行号、上游 commit 计数、票据号、VMD 版本签名等），不动。
2. **形状词扫**：按「形状词（非规范(插值)块 / 非法 CP932（名字段）/ 交错(记录)段 / 扁平(记录)段 / 记录数 / 帧域 / 逐帧 oracle）+ 数字」逐行人工过一遍 `.scratch/**` 与 `docs/**`。

★ **我扫到的总数 = 56e 票面**表里列的 **27 行 / 9 个文件**（它的正文写「26 行」—— 与它**自己的表**差 1；我按表逐条对过，那 27 行都真的命中）**+ `docs/adr/0011-*.md:31`（1 行）**，另有 **50 行**是同一类、那张表没列（它的指纹集只枚举得到它算得出的那几个，其中一行还是人眼看到的）★

⇒ 本票实际改动 **78 行 / 16 个文件**（`git diff --stat`：78 insertions / 78 deletions），其中：
* **56e 登记的 27 行**：全部命中并处置（§2 表前 9 行文件 + `docs/adr/0011-*.md`）；
* **我扫出来的另外 50 行**：分布在 12 个文件里（§2 表里标 ✚ 的那几行）—— 同一类（见证的体量 / 结构统计 / 帧域 / 采样数 / 比率 / 派生读数），56e 的票面说"要逐行清干净得按形状词+数字人工过一遍，那是另一票的量"，本票就是那一票。

## §2 逐行处置（**位置 + 类别**；不复述任何见证数值）

**统一口径**：数值 ⇒ 类别占位符（`（数量按政策移除）` / `（体量按政策移除）` / `（帧域按政策移除）` / `（样本数按政策移除）` / `（比率按政策移除）` / `（读数按政策移除）` / `（骨数按政策移除）` / `（顶点数按政策移除）` / `（面数按政策移除）`）；**结论与关系一字不动**（"绝大多数面同向"、"两个比例正好互补"、"逐位相同"、"等于源动作里属于它们的键数"、"只有左腿 IK 链的骨偏离"这类）。

| 文件 | 行 | 类别 | 来源 |
|---|---|---|---|
| `docs/adr/0011-fk-ik-round-trip-is-bit-exact.md` | 31 | 设计轮在 miku 腿链上量的两个自检读数（内部 CCD 停点 / 会话姿态差）⇒ 删数字、留结论 | 56e 登记 |
| `docs/build/fk-ik-edit-pipeline.md` | 199, 200 | 派生读数（产物**体量**、「产物 vs 会话」的差）—— 输入里含那份动作见证 | ✚ 我扫到 |
| `.scratch/cli-bake-pipeline/issues/07-abc-export.md` | 95, 104, 105, 107, 156, 157, 158, 200, 201, 220 | 见证**模型**的面数 / 顶点数 / 绕向比率 | 56e 登记 |
| 同上 | 203, 222, 223, 224 | 同一模型的**派生读数**（最坏顶点的偏移、链节数、逐骨偏差） | ✚ 我扫到 |
| `.scratch/cli-bake-pipeline/plan.md` | 273, 276, 280, 346, 369, 475 | 见证模型的面数 / 顶点数 / 绕向比率 / 模型体量；那份动作见证的**骨轨与形态轨数** | 56e 登记 |
| 同上 | 455, 462, 477 | 同一份见证的**采样数与读数**（被转记的那一对 + 口径不同那一条） | ✚ 我扫到 |
| `.scratch/cli-bake-pipeline/issues/06-bake-collapse-to-vmd.md` | 151 | 那份动作见证的**骨轨数与形态轨数** | 56e 登记 |
| 同上 | 145, 156, 158, 160, 181, 182, 183, 184, 217, 238, 239, 254 | 同一份见证的**采样数 / 体量 / 骨数 / 键数 / 逐类骨数 / 派生读数** | ✚ 我扫到 |
| `.scratch/cli-bake-pipeline/issues/12-vmd-key-order.md` | 77 | 那份动作见证的**骨轨数与形态轨数** | 56e 登记 |
| 同上 | 88, 89, 90, 117, 150, 152, 160, 162, 181, 183 | 同一份见证的**采样数 / 角度读数 / 拟合曲线参数** | ✚ 我扫到 |
| `.scratch/cli-bake-pipeline/recon/blender-recon.md` | 218 | 那份烘焙见证的**匹配骨名数与键数** | 56e 登记 |
| 同上 | 215 | 那份动作见证的**匹配 / 未匹配骨数与帧数** | ✚ 我扫到 |
| `.scratch/cli-bake-pipeline/issues/04-skeleton-evaluation.md` | 39 | 被转记的**采样数 + 读数**（Blender 对照） | ✚ 我扫到 |
| `.scratch/cli-bake-pipeline/issues/09-oracle-and-h2.md` | 326 | 同上（更正被转记的那一对） | ✚ 我扫到 |
| `.scratch/cli-bake-pipeline/issues/16-ik-single-axis-solveplane.md` | 39 | 那份见证上的**超差计数 / 比率 / 最大偏差** | ✚ 我扫到 |
| `.scratch/cli-bake-pipeline/issues/03-io-boundary-and-scene-model.md` | 44, 45, 46, 59 | 见证**模型**的材质 / 纹理 / 显示枠 / 骨 / 刚体 / 关节**结构计数** | ✚ 我扫到 |
| `.scratch/cli-bake-pipeline/issues/15-pmx-movable-rotateable-gating.md` | 19, 20, 21, 63 | 同一模型的**骨标志分布计数与比例** | ✚ 我扫到 |
| `.scratch/gui-motion-editing/issues/17-undo-stack.md` | 32 | 那份动作见证的**扁平记录下标 + 首差字节** | 56e 登记 |
| `.scratch/gui-motion-editing/issues/26-*.md` | 65 | 骨轨匹配比（含见证的骨轨数、烘焙见证的骨名数） | 56e 登记 |
| 同上 | 63, 64, 69, 70, 71 | 比较器在见证产物上的**采样数** | ✚ 我扫到 |
| `.scratch/gui-motion-editing/issues/32-invoke-half-and-edit-operators.md` | 251 | 那份烘焙见证产物的**体量** | 56e 登记 |
| `.scratch/gui-motion-editing/issues/55b-repoint-the-last-eight-modules.md` | 105, 106, 107, 129, 348 | 旧→新表**旧**列的见证结构统计（非规范块数 / 非法名数 / 形态键数）与扁平下标 | 56e 登记 |

★ **"旧→新"登记表的处置口径（按票面指令）** ★：`.scratch/gui-motion-editing/issues/55b-*.md` 那几张表**整张留着**（"谁→谁"的结构是要留的证据），只把**旧列**（见证派生的体量 / 统计）换成类别占位符；**新列**（我们自己实测：样机的骨键数 / 帧域 / 非规范块数 / IK 帧 / 非法名字段）**一个数没动**。

## §3 反证（★ 原始输出；注入值全是当场编的 —— 类别版，票面不复述数字 ★）

**前提（干净副本：一份临时票面 + 一份真 ADR）**：`rc=0`，`[SUMMARY] … E tests+.scratch+src 见证语境里的测量 0 处`。

**反证 (i)：往 `.scratch/**` 的**票面**里塞一条见证**结构统计****

```text
rc=1
[RED] B 测量（统计（数量） / ?）.scratch/proof/face.md:2: （反证用）历史触发点：这类资源的形状统计 <当场编的计数> 条非规范插值块
[RED] B 测量（长数字（4 位以上） / ?）.scratch/proof/face.md:2: （反证用）历史触发点：这类资源的形状统计 <当场编的计数> 条非规范插值块
[RED] E 见证语境里的测量（结构统计）.scratch/proof/face.md:2: （反证用）历史触发点：这类资源的形状统计 <当场编的计数> 条非规范插值块
[SUMMARY] … E tests+.scratch+src 见证语境里的测量 1 处（类别登记豁免 0 处）
[RED] 判据不成立：3 处（见上）
```

⇒ **红，且点名 `.scratch/proof/face.md:2`**（票面这一面由 E 判；B 也同时红）。

**反证 (ii)：往 `docs/adr/**` 的**真 ADR** 里塞一条长十六进制摘要（连「见证」字样都不带）**

```text
rc=1
[RED] D 未登记的长十六进制摘要 docs/adr/0011-fk-ik-round-trip-is-bit-exact.md:258: （反证用）某份外来资源的摘要 = <64 位十六进制串>
[SUMMARY] … D 文档面长十六进制 1 处（未登记 1）…
[RED] 判据不成立：1 处（见上）
```

⇒ **红，且点名那一行**；★ 只有 **D1** 红 —— A/B/C 一条都没动（这正是 D 存在的理由：名字清干净之后"只剩值"的行）。

**★ 不许假红 ★：我们自己的结构计数写在同一份票面上**

```text
（登记前）rc=1
[RED] E 见证语境里的测量（结构统计）.scratch/proof/face.md:2: （反证用）我们自己的入库样机 content-rich.vmd：<当场编的计数> 条非规范插值块
[SUMMARY] … E tests+.scratch+src 见证语境里的测量 1 处（类别登记豁免 0 处）

（把 <类别登记> 加进 DECLARED_WITNESS_CATEGORIES 之后）rc=0
[SUMMARY] … E tests+.scratch+src 见证语境里的测量 0 处（类别登记豁免 1 处）
[OK] 判据成立：…

（再把那条登记抽掉）rc=1
[RED] E 见证语境里的测量（结构统计）.scratch/proof/face.md:2: （反证用）我们自己的入库样机 content-rich.vmd：<当场编的计数> 条非规范插值块
```

⇒ 三件事同时成立：① 样机名**不是**通行证（不登记就红）；② **类别登记**是承重的（登记了就绿、抽掉立刻红）；③ 我们自己的计数不是"一律红"的证据被钉住了。**注入的原始数值（当场编的）见实现轮的回报，不在票面上复述**（票面纪律：不复述任何见证数值 —— 这一档虽然是我当场编的，也照最严的那一档写）。

★ 这三条都**进了闸门** ★：`tests/test_56b_purged_summaries_guard.py` 新增 `TheScratchFaceAndTheAdrAreJudgedTest`（4 条用例：干净副本绿 / (i) 红并点名 / (ii) 红并点名 / (iii) 先红 → 登记 → 绿）。既有 19 条**一条没删**。

## §4 窄跑（全带 `[SKIP-CENSUS]`，**0 条**）

本树**真构建**（`cmd //c tools\build.bat`，显式 `MMDM_QT_ROOT=<repo>/.dsh/qt/6.11.2/msvc2022_64`）：**rc=0**，`build/*.exe` 刷新；**没有** `--allow-stale-binary`、**没有**刷 mtime；**没有碰 `src/**`**（所以"不必重建"是**没改代码**的意思，不是"拿旧 exe 跑"）。

| 模块 | 结果 |
|---|---|
| `test_56b_purged_summaries_guard` | **23 绿 / skip 0**（原 19 条 + 新增 4 条） |
| `test_02_discipline_docs` | **14 绿 / skip 0** |
| `test_io_docs_pins` | **6 绿 / skip 0** |
| `test_58_real_mmd_attribution` | **7 绿 / skip 0** |
| `test_26_saba_harness_recipe` | **8 绿 / skip 0** |
| `test_28_gui_screenshot` | **19 绿 / skip 0** |
| 上面每一跑都带 `[SKIP-CENSUS]` | 全部 **0 条** |
| 判据本体（工作树，含本票面） | `[SUMMARY] 扫描 485 个受版本控制的文本文件 / 名字命中 12 处 / 允许幸存 12 处 / 测量 0 处 / 结论标注 … 处 / D 文档面长十六进制 49 处（未登记 0）/ D 外部来源字节数 8 处（未登记 0）/ E tests+.scratch+src 见证语境里的测量 0 处（类别登记豁免 10 处）` ⇒ `[OK] 判据成立` |

## §5 没做到的 / 上报裁决（★ 逐条，位置 + 类别 ★）

1. ★ **`assets/oracle/README.md:50`** ★ —— 那里还留着**那条被更正过的 Blender 对照的采样数与读数**（就是票 12 那张表里被转记的那个数）。
   它**落在两条判据面之外**：E 只扫 `tests/**` + `.scratch/**` + `src/**`，D 只扫 `docs/**` + 仓库根 `*.md` ⇒ 两边都看不见它。**本支没动**（不在票面给的面上）；要不要清、要不要把面扩到 `assets/**`，请裁。
2. ★ **`assets/oracle/README.md:101` / `.scratch/cli-bake-pipeline/plan.md:407`** 的 `−1721 单位/s` ★ —— 判为**我们自己的**样机（`single-joint-pendulum`）读数 ⇒ **留**（不是那两份见证的测量）。
3. **`.scratch/cli-bake-pipeline/plan.md:342`**（schema 示例里的 `"end": 518 / "frames": 519`）⇒ 判为**输入参数 / 示例**（一条帧域**引用**，不是"我们量过它"的转记）⇒ **留**；与票 56c §5.4 记的"命令行/输出里的帧号是输入，不清"同一先例。要一起清请裁。
4. **`.scratch/cli-bake-pipeline/issues/19-oracle-samples-ingestion-and-ik-reconciliation.md:25`**（那里的一串四个计数：每份的样本数与对照数）⇒ ★ **归属未定** ★：那几个数是我们**入库 oracle**（`assets/oracle/synthetic/**`，票 19 入库的那 4 份）的样本数与对照计数，而其中最前面那一个看着像**见证模型**的骨数（同一文件里其它行已经类别化）。没有硬证据分清 ⇒ **没动**，登记在此。
5. **`.scratch/cli-bake-pipeline/issues/02-test-fixtures.md:292, 295`**（`巡音ルカ.pmx` 的体量）⇒ 那是**另一份**外部资产（不是被移除的那两份见证）⇒ 不在本票的类别里，**留**。
6. ★ **`scripts/mmd_oracle_collect.py:79`** ★ ⇒ 按 tech lead 2026-09-30 的裁决**保持不动**：它的字节被入库 provenance 的 `collector_sha256` 钉死（`tests/test_58_real_mmd_attribution.py` 直接钉）⇒ 改一个字就断链。**本支没动**。
7. 本支**没有** merge / push；全量由 tech lead 跑。临时改写脚本全在 `build/tmp/`（被 `.gitignore` 挡掉），跑完即删；没有把任何见证测量值写进**受版本控制的**脚本 / 登记表 / 票面。

