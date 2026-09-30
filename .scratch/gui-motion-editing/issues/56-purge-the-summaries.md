# 56: ★ 清掉那两份第三方见证的"摘要"（测量与描述），只留结论 ★

**Status:** implemented（验收判据 = `tools/check_purged_summaries.py`，它自己带反证）
**决定人**：用户（2026-09-29）「**不保留那两份第三方见证的任何依赖或摘要**」。依赖面在票 51 / 55b 清完；
本票清**摘要**：受版本控制文件里对那两份见证的 **摘要值 / 字节数 / 样本数 / 统计 / 消费清单 / 许可正文 /
"我们量过它们"的转记** ⇒ **0 处**。

## §0 判据（★ 这一票的验收就是它自己 ★）

`tools/check_purged_summaries.py`（真解释器跑；PATH 上的 python 是坏的 mise shim）：

* **A 未登记的幸存者**：任何受版本控制文件里出现那两份见证的名字（`tok` 排除 `token` 族）的行，
  必须逐条对上 `DECLARED_SURVIVORS` 的登记（每条带 reason）。没登记 ⇒ 红 + 点名 `文件:行号: 行内容`。
* **B 测量**：在**扫描面**上不许出现摘要值 / 字节数 / 样本数 / 统计（数量词）/ 小数 / 比率 / 角度 /
  4 位以上数字 / 统计表单元格 / 消费清单 / 许可正文。扫描面 = ① 名字命中行**正负 2 行**；
  ② **讲那两份见证的行**（"第三方…见证 / 已移除…见证"）；③ 带历史标注的行。命中 ⇒ 红 + 点名那一行。
* **例外**：`DECLARED_MEASUREMENTS` 逐条登记（每条带 reason）—— 允许依赖的第三方通报、
  对照工具里的基线常量、被 provenance 钉死字节的采集脚本、**入库真值（我们自己的见证）**的读数。

★ **为什么清单里没有"具体测量值"** ★：那种清单**本身就是摘要** —— 写进判据脚本等于让最后一份见证测量
留在仓库里，与本票指令自相矛盾。所以判据 B 用**类别**（十六进制串 / 数字+量纲 / 比率 / 小数 / 长数字）。
已知盲区：一句**完全中性化**、连"第三方…见证 / 历史触发点"字样都不带的句子里的数字抓不到 ——
要抓它就得在仓里留一张见证测量清单。这条盲区由**人工复核 diff** 兜。

## §1 证据表（逐文件命中数，前/后）

`git grep -I -i -c -P "hutao|tok(?!en)"`（工作树 / master）—— 名字命中：

| | 命中处数 | 文件数 |
|---|---|---|
| 前（`master`） | **553** | **120** |
| 后（本支，**不含判据本体与本票面**） | **35** | **4** |
| 后（本支，**含**判据本体与本票面 —— 它们必须写下被判的东西与那条命令行） | **52** | **6** |

后那 4 个文件**全部**是登记在案的**功能性引用**（逐条见 §2）；测量类命中 **0 处**（判据 B）。
前 10 名的前/后（其余逐文件表见实现轮回报）：

| 文件 | 前 → 后 |
|---|---|
| `.scratch/gui-motion-editing/issues/51-*.md` | 10 → 0 |
| `.scratch/cli-bake-pipeline/issues/07-abc-export.md` | 18 → 0 |
| `.scratch/cli-bake-pipeline/plan.md` | 16 → 0 |
| `tools/blender_abc_check.bat` | 16 → 16（功能性 .bat 命令行） |
| `tools/saba_harness/selftest.py` | 16 → 14（功能性路径/参数） |
| `docs/build/qt-gui.md` | 11 → 0 |
| `src/io/README.md` | 9 → 0 |
| `tests/test_31_fold_boundary.py` | 8 → 0 |
| `assets/oracle/README.md` | 8 → 0 |
| `src/io/vmd_file.cpp` | 7 → 0 |

**结论标注**（"历史触发点；见证已按政策移除，数字不可再生、不再作为判据"）散布在改过的结论里，
判据会逐条列出来（`--list-markers`，本期 25 处）。ADR 的**结论语义一个字没改**：
补记 2 / 补记 3 的两层适用域、theta 悬崖、控制组"差在答案不在输入"全部保留，只删了数字与点名。

## §2 允许幸存的清单（逐条，全部是"改了就会改行为"的功能性引用）

| 文件 | 处数 | 为什么它不是摘要 |
|---|---|---|
| `tools/blender_abc_check.bat` | 16 | **.bat 的命令行**（不是注释）：探测操作者本机那两份见证在不在，不在就响亮 SKIP；改它 = 改行为，超出本票边界 |
| `tools/saba_harness/selftest.py` | 14 | 对照工具**按真名打开**仓库外那两份见证才能跑；路径/参数是功能，不是测量 |
| `tools/saba_harness/fidelity.py` | 4 | 同一工具的**基线常量**（代码）；要销掉它得改 harness 的用法 ⇒ 上报 tech lead |
| `scripts/mmd_oracle_collect.py` | 1 | ★ **字节被钉死** ★：它是入库 provenance 的 `collector_sha256`（`test_58` 直接钉住它的摘要值）⇒ 改一个字就断链 ⇒ 上报 tech lead |
| `tools/check_purged_summaries.py` | 5（票面：它必须写下判据的命令行与前后计数表 ⇒ 证据，不是描述） |
| `tools/check_purged_summaries.py` | 12 | ★ 判据本体 ★：它必须点名它要挡的东西（与 `test_io_docs_pins.py` 的 `FORBIDDEN_DOC_CLAIMS` 同一先例）；它**不带任何见证测量值**（清单是类别，不是具体值） |

## §3 反证（★ 判据必须能红 ★，原始输出）

往 `docs/gui-motion-editing-fixtures-near-reach.md` 末尾塞一行
`第三方模型见证的 sha256 = <64 位十六进制串>，<样本数> 样本。` ⇒ `rc=1`：

```
[RED] B 测量（sha256/摘要 / 这一行自己在讲见证）docs/gui-motion-editing-fixtures-near-reach.md:104: （反证用）第三方模型见证的 sha256 = <64 位十六进制串>
[RED] B 测量（样本数 / 这一行自己在讲见证）docs/gui-motion-editing-fixtures-near-reach.md:104: …＜该串的后半＞，<样本数> 样本。
[RED] B 测量（长数字（4 位以上） / 这一行自己在讲见证）docs/gui-motion-editing-fixtures-near-reach.md:104: （反证用）第三方模型见证的 sha256 = <64 位十六进制串>
[SUMMARY] 名字命中 34 处 / 允许幸存 34 处 / 测量 3 处 / 结论标注 26 处
[RED] 判据不成立：3 处（见上）
```

还原后 `rc=0`：`[OK] 判据成立：无未登记的名字、无测量`。另有一条**登记表自检**：
把任一条 `DECLARED_SURVIVORS / DECLARED_MEASUREMENTS` 的 `reason` 删掉 ⇒ 立刻红。

## §4 窄跑 + 换机器模拟

窄跑（`tests/run_all.py`，本树真构建的 exe；工作树里 `build/mmdm.exe` 是
`MSYS_NO_PATHCONV=1 cmd /c tools\build.bat` 带显式 `MMDM_QT_ROOT` 现构建的，**没用**
`--allow-stale-binary`、**没刷 mtime**）：

| 模块 | 结果 |
|---|---|
| `test_02_discipline_docs` | 14 绿 / skip 0 |
| `test_io_docs_pins` | 6 绿 / skip 0 |
| `test_02_fixtures` | 19 绿 / skip 0 |
| `test_ground_truth_location` | 16 绿 / skip 0 |
| `test_03_motion` | 12 绿 / skip 0 |
| `test_18_interp_curve_attribution` | 2 绿 / skip 0 |
| `test_58_real_mmd_attribution` | 7 绿 / skip 0 |

★ **换机器模拟** ★（把 `tests/ assets/ docs/ tools/ scripts/ profiles/ third_party/*/README.md` +
`build/mmdm.exe` 拷到仓库外 `D:\t56-sim`，那里**没有** `.dsh`）：
`test_58` 7 绿、`test_02_fixtures` 19 绿、`test_02_discipline_docs` 14 绿 —— 三个模块 `[SKIP-CENSUS] 0 条`。

## §5 改判据的地方（逐条 old → new + 为什么）

★ **判据/阈值一个都没改** ★。非判据的改动逐条如下（全在注释 / docstring / notes / 文档文本）：

| 文件 | 旧 → 新 | 为什么 |
|---|---|---|
| `tests/test_08_manifest.py` | `"model": "hutao.pmx"` → `"model": "witness-model.pmx"` | 一个**只被回显**的假路径（用例判的是"文件不在 ⇒ rc≠0"），与判据无关 |
| `tests/test_ground_truth_location.py` | 临时目录里的占位文件 `tok.vmd` → `sample.vmd` | 那是一条**反证**里的占位符（判的是"钉住的位置与定位器冲突 ⇒ 红"），文件名叫什么都不影响判据 |
| `tests/test_io_vmd_curve_semantics.py` | 内部 helper `real_tok_blocks` → `real_witness_blocks` | 纯重命名（不带任何期望值） |
| `src/report/h1.cpp` | `penetration_not_persistent` 的人读说明删掉"在某份见证上量到的"那半句 | **报告文本**（notes 文本），不是判据；没有用例钉这段文字 |
| `src/fixtures/fixture_specs.cpp` | 两份海图样的 notes 里"那两份见证"的表述与"0 帧 IK 段"的说法 | notes 文本；生成物随之重新生成（见 §6） |
| `assets/fixtures/{README.md,manifest.json}` | 重新生成后才更新（**不许手改**） | `src/fixtures/fixture_specs.cpp` 的 notes 是唯一来源 |

## §6 `assets/fixtures` 重新生成的前后变化

`build/mmdm.exe generate_fixtures --output-dir build/fxgen` ⇒ 与提交版逐文件比对：

* **只有 `README.md` 与 `manifest.json` 有实质差异**（就是我改过的三段 notes：43 的两份的 "IK 段" 说法、
  43b 的"A-theta10"排程那句）；两份文件按**生成器的输出**原样拷回（不是手改）。
* 其余差异是**票 26 登记在案的 9 份冻结样机**（生成器再也重现不出它们当年的字节；锚是
  `manifest.pollution.frozen_sha256`）—— 与本票无关、**未动**。
* `test_02_fixtures` 19 绿（"提交 == 生成"，除冻结名单）⇒ 生成物与来源一致。

## §7 没做到的 / 上报裁决

1. ★ **一处测量留下了，因为它被 provenance 钉死字节** ★：`scripts/mmd_oracle_collect.py` 的体积警告
   （那份模型的顶点数与行数）。它是入库 provenance 的 `collector_sha256`（`test_58` 钉住），
   改一个字就断掉"真值 ↔ 它当时的采集器"这条链 ⇒ 本票边界（不许削弱判据）**不许我单方面动它**。
   ⇒ 两条路：**(a)** 就留着它（判据已登记 + 本表点名）；**(b)** 另开一票重钉 provenance 的 `collector_sha256`。
2. **`tools/saba_harness/fidelity.py` 里的 4 行基线常量**（对照工具用来自查 Peru 的期望值）同上：
   本票边界是"tools/** 只许动注释/文档文本" ⇒ 登记保留 + 上报；要销掉得改 harness 的用法。
3. **历史票面与文档里"我们的**求值器/管线**在某一输入上的实测值"**：本票的规则是
   —— 见证**自身**的测量（体量 / 结构 / 内容 / 身份）与用户点名过的转记数字**一律删**；
   而"我们的解算器/管线"的读数**只在它同时点名见证时改写措辞**（把见证降成"一份真实动作/模型"），
   数值保留（那是我们的工程数据）。这条口径写在这里，供复核时对照。
4. ★ **生成物不参与行级扫描** ★：`assets/fixtures/{README.md,manifest.json}` 是确定性输出，
   它把一份样机的 notes 用 `"; "` 拼成**一行** ⇒ 我们的样机参数与历史标注必然同处一行，行级判据在那里
   只会制造假红。它的**来源**（`src/fixtures/fixture_specs.cpp` 的 notes）在扫描面上被判，
   生成物与来源的一致性由 `test_02_fixtures` 钉住。这条边界写在判据脚本里。
5. 本支**没有** merge / push；`.dsh/ground/`（共享）**只读**、没有写入；全量由 tech lead 跑。

## Comments（实现轮；分支 `impl/purge-the-summaries`；worktree `.dsh/wt/t56`）

**做法**（可复核）：① 名字替换（只动注释 / docstring / 字符串，**不碰代码标识符与功能性字面量**）；
② 逐条清测量（判据 B 驱动：先红 → 改 → 转绿，每轮的红行都点名）；③ 生成物只经生成器更新；
④ 本树真构建后窄跑 + 仓库外模拟。★ 过程中发现并修掉的一处真实冲突 ★：
先改了 `scripts/mmd_oracle_collect.py` 的注释 ⇒ `test_58` 立刻红（`collector_sha256` 对不上）
⇒ 还原该文件并把那条路登记成例外（§7.1）。这就是"判据自己会红"的价值。

**补记（退役，后一轮）**：`tools/check_purged_summaries.py` 已**退役并删除**（它是那份第三方见证的一次性清理判据）。
本票面把它当**形状先例 / 判据面**引用的地方，请看 `.scratch/verify-suite/issues/01-retire-the-purge-judge.md`
（那里有退役前的最后一次输出与名字清点）；本票自己的结论不受影响。
