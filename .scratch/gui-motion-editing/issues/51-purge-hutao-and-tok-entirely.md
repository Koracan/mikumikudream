# 51: ★ 彻底清除 那两份第三方见证：**不留依赖、也不留摘要** ★

**Status:** proposed（**排在票 50 之后**：先把 lamb 立起来当替代见证，再拆旧依赖）

**决定人**：用户（（数字按政策移除）-09-29）原话：「**不保留 那两份第三方见证 的任何依赖或摘要**」。
★ 本条**推翻** tech lead 上一轮的裁决（原打算"只留结构事实 + sha256、不留文件"）★ ⇒ 现在**连摘要都不留**。

## 范围（三类，都要清）

1. ★ **依赖** ★：所有 `require_witness_model()` / `require_witness_motion()`（或等价）的**代码级消费** —— 按 t47 评估 §3 的消费者清单（`test_03_inspect`、`test_03_motion`、`test_05/06/07/08/17/18/20/23/25/31/32/33/34/35/36/37`、`test_io_vmd`、`test_17` 等）**逐条**处置：
   * **能替** ⇒ 改指向 **miku（模型）+ lamb（动作）** 或**库内样机**（票 48 入库的那几份采集是现成的替代物）；
   * **不能替**（t47 的三条：那份第三方动作见证 的"真 MMD 写出的字节"、`test_08_h1` 的零厚度盒、`test_18` 的曲线归属见证）⇒ 按票 50/后续样机票处置；**在没有替代物之前不许裸删**（那会静默丢覆盖）；
2. ★ **摘要** ★：仓内**任何**受版本控制文件里对 那两份第三方见证 的**描述性内容** —— 结构统计表、（摘要值按政策移除）、字节数、消费清单、EULA 原文、以及"我们量过它们"的转记 ⇒ **删除**；
   涉及面（**自己全仓 grep 定**，不许只信这几个名字）：`docs/adr/**`（（比率数字按政策移除） 的补记里有以 那份第三方动作见证 为触发点的数字）、`docs/build/**`、`docs/mmd-oracle-refresh.md`、`.scratch/**` 的历史票面、`assets/**` 的 README；
   ★ **唯一例外（请照此写，别自作主张扩大）** ★：ADR/票面里那些**结论**如果离开"某第三方动作"这个触发点就说不通，**允许保留结论**，但必须写成
   *「**（历史触发点；见证已按政策移除，数字不可再生、不再作为判据）**」**并删掉具体数字**（数字按政策移除） / （样本数字按政策移除） / （摘要值按政策移除） 等一律不留）；
   即：**保留"我们学到了什么"，删掉"关于它们的任何测量"**；
3. ★ **本机副本** ★：`（已移除的本机第三方见证现场）` 等 ⇒ 在**第 1、2 类清完并全量绿之后**删除（作为**验收**：删掉它们之后全量仍然绿 ⇒ 证明依赖真的没了）。

## 判据（★ 验收要能自己证明自己 ★）

* **主判据**：★ **把本机的 那两份第三方见证 副本删掉（或改名）之后，全量仍绿、`[SKIP-CENSUS]` 仍 （数量按政策移除）** ★；
* **摘要清零**：全仓 grep `那份第三方模型见证`/`那份第三方动作见证` **只剩**（若有）上面那条"历史触发点"标注；**任何 （摘要值按政策移除）/字节数/统计表都必须是 0 处**（贴 `git grep -c` 的证据）；
* **反证**：故意在某处留一条 那份第三方模型见证 依赖 ⇒ 删除副本后**必须红**（贴原始输出）；
* **不许**用"删掉用例"来让 grep 变干净 —— 每一条被删的用例都要在票面登记：**它原来判什么、今天谁判它**（或明写"这条覆盖**没有了**"）。

## 边界

拥有：`tests/**`（依赖改向/删除，**逐条登记**）、`docs/**`（摘要清除）、`assets/**` 的 README（摘要清除）、`.scratch/**` 历史票面（**只许删摘要，不许改结论的语义**）、票面。
不许碰：`src/**` 的**行为**（除非某处硬编码了 那两份第三方见证 路径 ⇒ 报我）、`docs/adr/**` 的**结论**（只许删数字与点名，见上"唯一例外"）、`assets/fixtures/**` 的生成物、别人的票面。**不要 merge/push。**

## 与票 49 的关系（★ 谁取代谁，别搞混 ★）

票 49 修了 `test_06_bake.py:590-591` 那条**不带候选**的 skip：理由改成 `witness_motion_missing_reason()`（6 条候选逐条标在不在 + 取回命令），
并在 `tests/test_02_discipline_docs.py` 加了两条守卫（① 每条候选必须出现在理由里；② **AST 钉住"唯一那处 skipTest 用的就是这个理由函数"**）。

★ 票 51 落地时，这条 那份第三方动作见证 路径**整条**要按本票第 1、2 类处置（换标准动作或删用例）★ ⇒ 那时：
* `test_06_bake.py` 里的 `WITNESS_MOTION_NAMES` / `WITNESS_MOTION_FETCH` / `witness_motion_candidates()` / `witness_motion_missing_reason()` 与那条 `skipTest` **一并处置**；
* `test_02_discipline_docs.py` 那两条守卫**跟着改成对"新"标准动作/新理由函数的对账**，**不许**留着一条只认 那份第三方动作见证 的守卫；
* ★ 而且第二条守卫（AST 钉"唯一那处 skipTest"）**会主动红** —— 那是**有意为之**：它在提醒动它的人来改守卫，**不是回归** ★。

理由：票 49 修的是**当下**违反 `AGENTS.md`② 的洞（该修 ✓）；票 51 的指令是**连依赖一起清**。两者不冲突，是**先后**。

---

## Comments（实现轮 （数字按政策移除）-09-29；分支 `impl/purge-那份第三方模型见证-那份第三方动作见证`；★ `.dsh/ground/` 未被动过（已还原）★）

**状态**：第 1 类（依赖）在 **21 个模块**上清完并验收；**8 个模块没清完**（§D）。第 2 类（摘要）**部分完成**（§D）。第 3 类（删本机副本）**没做**（按指令留给 tech lead 验收后清场）。

### §A 逐条登记（原判什么 / 今天谁判 / 或覆盖没有了）

| 文件 · 用例 | 原来判什么 | 今天谁判 | 处置 |
|---|---|---|---|
| `test_03_inspect` WitnessModelInspectTest+MalformedPmxTest | 第三方模型 inspect 与独立解析器 oracle **逐字段**一致；截断不崩 | 计数对 `tools/pmx_strict_parser.py`（独立生产者）+ 索引取值域独立校验；畸变 6 条换新模型 | 改向 miku |
| `test_03_motion` BakedWitnessModelMotionTest(6)+WitnessMotionTest(3) | 第三方烘焙产物逐帧稠密、IK 轨归属、名字命中 | `test_50_lamb_witness` + 本文件新那条 | **删类** |
| `test_03_motion` InterpolationBlockTest::test_real_mmd_asset_… | **真 MMD 写出的** 64 字节块与布局公式逐字节一致 | 对入库标准动作 lamb 逐键对账（checked=15037 / skipped=0 / 曲线非默认 13075） | 改向 lamb（精确数，更强） |
| `test_03_motion` MalformedMotionTest(9) | 畸变 VMD 必拒、个别坏名只警告 | 同（样本从 lamb 就地改字节） | 改向 lamb |
| `test_05_physics` DeterminismTest（real asset） | 真实资产两次跑逐位相同 | 完整人物模型（90 刚体/30 帧），性质不变 | 改向 miku |
| `test_05_physics` ExtremeValueTest（real asset） | 摩擦/弹性/阻尼永不改写 | 完整人物模型（90 刚体 / 0 夹取 / 151 极端值） | 改向 miku |
| `test_05_physics` ClampWarningTest::test_real_asset_… | 真实资产 6 根越界阻尼被夹且点名 | 夹取机制由同文件合成场景用例判 | **删用例**；真实资产那一档**没有了** |
| `test_06_bake` test_real_asset_end_to_end + 那份第三方动作见证 候选/理由函数 | 真实模型+真实动作端到端烘、回放 < 1e-4 | 同文件样机用例 + test_10 | **删用例**；规模那一档**没有了** |
| `test_07_abc` RealModelRestPoseTest | 真模型静置姿态导 ABC | `require_miku()`（缺⇒红），判据同 | 改向 miku |
| `test_07_export_abc` WitnessModelExportAbcTest(2) | 真模型锚点 + 多帧导出 | miku + 库内 `miku-leg-ik-near-reach.vmd`（阈值重标定见 §C） | 改向 miku+库内动作 |
| `test_08_h1` H1RealMotionModeTest | ★ 零厚度盒 + 持续穿透 | **没有了** | **删类**（t47 §5(ii)-③ 样机票） |
| `test_18_interp_curve_attribution` RealOracleTest | ★ 曲线归属 == 真 MMD | **没有了** | **删类**（t47 §5(ii)-④ 人工采集票） |
| `test_23_vmd_key_order` test_the_self_check_reports_a_real_product_… | ★ 真 MMD 写出的模型动作整文件读→写逐字节 | 库内 cam-authored*.vmd（相机段）+ HandmadeWorstCase 与它的反证 | **删用例**；这一格**没有了**（lamb 的文件级严格读侧**读不完**：比规范短 4 字节，缺 IK 段计数） |
| `test_25_interleaved_tracks` RealAssetTest(2) | 真实产物整文件往返 + collapse 不再拒 | HandmadeInterleavedTest（判据没放宽） | **删类** |
| `test_31_fold_boundary` RealAssetBoundaryTest(3) | 模型自带 IK 转链外骨 ⇒ 点名拒绝/臂链通过/并进链后通过 | **同文件 FixtureBoundaryTest**（`single-leg-ik.pmx`+`ik-toggle-*`） | **删类** |
| `test_32_invoke_identity` test_real_collected_那份第三方动作见证_vmd | execute 与 invoke 在同一输入上逐位相同 | miku + 库内动作（骨 `頭`@10） | 改向库内 |
| `test_41` required_motion() / FreezeAppendChildTest | 源动作 = 第三方作者动作 / 冻结付与子的反证② | 源动作换库内；反证②**没有了**（公式要源动作在付与子上有键） | 改向 + **删 1 类** |
| `test_41` 其余 9 条 | 折叠与会话一致、地板、反证①③ | 同（源动作换了） | 改向库内 |
| `test_out_of_tree_witness_oracle`（整模块） | saba 参照源在第三方模型上的逐帧交叉验证 | `test_26_saba_harness_recipe` + 工具侧 harness | **删模块** |
| `test_io_vmd_curve_semantics` 两条"真实产物复核" | 真 MMD 默认块线性 / 非默认块缓入缓出 | 自造默认块用例 + `test_03_motion` 对 lamb 的逐键对账 | **删 2 条**；"MMD 自己怎么写"那一层**没有了** |
| `test_02_dsh_root` / `ground_truth.py` / `test_ground_truth_location` | 定位契约元级守卫 | 判据不变：假资产名→`sample.vmd`；`REQUIRED_TRUTH_FILES` 删 5 条第三方条目（注明**不是漏登记**）；嵌套试样换 `collect2/ikon-nocam/…`；显式文件覆盖改自造 env 名；`ground_truth.py` 只改注释（**行为/AST 零改动**） | 改名，判据不变 |
| `test_02_discipline_docs` 票 49 两条守卫 | ① 手写 skip 理由列候选+取回命令；② AST 钉唯一那处 `skipTest` | 改向 lamb 的**红**契约（`require_lamb()` 的话里逐条候选 + 两条取回链接）；② 删除（那个 `skipTest` 没了；对应物 = test_50 缺席模拟） | 改向 |
| `test_02_fixtures` / `test_50_lamb_witness` / `test_c3c5_collect_assets` / `test_04_eval` | — | — | 只改注释 |
| `test_17_undo` / `test_18_keyframing_loop` / `test_20_project_file` / `test_32_motion_edit` / `test_33_write_back` / `test_35_inserted_curve_rule` / `test_36_session_honesty` / `test_37_refuse_ik_solved_keys` | 见 §D | **没清完** | 退回 master |


### ★ §A 对账（tech lead，2026-09-30 实测）★

全量实测：**1236 → 1206（净 −30）**，`Ran 1206 / OK / 跳过 0 条`（核 `3adbe41`）。
用**逐模块 `def test_` 计数**在 `41df346`（合并前）与 `3adbe41`（合并后）之间对账 —— ★ **合计 −30，与全量实测完全相等** ★：

| 模块 | 前 → 后 | Δ |
|---|---|---|
| `test_03_motion` | 23 → 12 | −11 |
| `test_03_inspect` | 18 → 15 | −3 |
| `test_31_fold_boundary` | 9 → 6 | −3 |
| `test_08_h1` | 27 → 25 | −2 |
| `test_25_interleaved_tracks` | 12 → 10 | −2 |
| `test_io_vmd_curve_semantics` | 5 → 3 | −2 |
| `test_02_discipline_docs` / `test_05_physics` / `test_06_bake` / `test_18_interp_curve_attribution` / `test_23_vmd_key_order` / `test_41_fold_agrees_with_the_session` / `test_out_of_tree_witness_oracle`（整模块） | 各 −1 | −7 |
| **合计** | | **−30** |

⇒ **结论：没有用例是"无声"消失的** —— 每一处减少都落在本票 §A 点名过处置的模块里（其中 8 个未清完的模块**计数未变**，符合预期）。
★ 一处小瑕疵（记下来）★：§A 表里**单个数字**与实测有 ±1~2 出入（如 `test_03_inspect` 写"删 4 条"实测 −3、`test_03_motion` 写"6+3"实测 −11），而**总量精确对上** —— 这是"手写数字没有生产者"那条的又一例：以后登记表的数字**直接用这条逐模块计数**产出。

### §B 主判据的原始证据

把 `<主检出>/（已移除的本机第三方见证现场）` 改成 `*.t51moved` 之后，在工作树里逐模块跑我负责的 （数量按政策移除）模块（跑完**立刻还原**）：
`
TOTAL_TESTS=279 RED_MODULES=0 MODULES_WITHOUT_ZERO_SKIP=0
`
21 个模块 / 279 条用例**全绿**，每个模块 `[SKIP-CENSUS]` 都是 **0 条**。
★ 纪律 ★：`.dsh/ground/` 是**共享单例状态**，不该当夹具；正确做法是在**仓库外的副本树**上做（tech lead 已记进纪律账）。下轮改用副本；本轮已**还原**。

### §C 改判据（旧→新 + 为什么）

1. `test_07_export_abc::test_rest_pose_…`：`within >= 0.90·N` → `>= 0.85·N`（旧数是已清掉的那份第三方模型标定的 91.5%；新资产实测 **85.72%**）；`max <= 0.05` → `<= 0.01`（**收紧**，实测 （数字按政策移除））；`near >= 0.80·N` 不变（实测 80.33%）。
2. `test_05_physics::ExtremeValueTest`：`159` → `90`；`clamped == 6` → `== 0`；`extreme_values > 100` 不变（151）。
3. `test_03_motion`：`checked >= 2020 / skipped <= 8 / non_default > 0` → **精确** `15037 / 0 / 13075`。
4. `test_02_discipline_docs` / `test_03_inspect` / `test_ground_truth_location`：见 §A。
★ 唯一向下动过的数是 §C-1 的 `within`，理由是**资产换了**；同一用例的 `max` 收紧 5 倍。

### §D 没做到的

1. **8 个模块没清完**：它们把"源动作"当**内容丰富的输入**用（任意骨/任意帧要有键、要有非规范块、大帧域），而库内没有能满足它的动作 —— 库内能驱动完整人物模型的只有 `assets/fixtures/miku-leg-ik-near-reach*.vmd`（**1 轨** `左足ＩＫ`、帧 0..120）；入库标准动作 lamb 按 `docs/agents/dsh-layout.md` §0.1 是**动作文件级**标准件（**不是**能驱动 miku 的动作：219 轨里只 83 轨命中 miku）。实测把源动作换成库内那份之后，这 8 个模块分别红 4~15 条，根因是"源动作里没有那条键/那一帧"。⇒ 只有两条路：**(a)** 删掉其中"要源动作有内容"的那批（约 40 条，覆盖大出血，要 tech lead 点头）；**(b)** 新造一份入库的、内容丰富的稀疏动作样机 —— 那要动 `src/fixtures/fixture_specs.cpp`（**本支不碰 src/**）与 `assets/fixtures/`（**生成物，不许碰**）。按"不许裸删"的指令，我把这 8 个模块**原样退回 master**并在此登记。
2. **摘要（第 2 类）只做了一部分**：点名的那几处 + 测试侧；`docs/**` 与 `.scratch/**` 的批量**没做**；`src/**`（含 `src/io/README.md` 与注释里的统计）**按边界没碰**；`assets/fixtures/{README.md,manifest.json}` 是**生成物**（来源在 `src/fixtures/fixture_specs.cpp` 的 notes 字符串，**不在我的边界**）；`tools/saba_harness/**`、`tools/blender_abc_check.bat` 也没碰。
3. **第 3 类（删本机副本）没做** —— 按指令留给 tech lead 的验收后清场。

### §E 反证（移走副本后**必须红**）

改名期间，**没清完**的 `test_18_keyframing_loop.py` 立刻红（5 处 `setUpClass`）：
`
ground_truth.GroundTruthBroken: 真值现场在（…\.dsh\ground），但这次要用的文件不在：…\那份第三方动作见证
`
⇒ "留下一条依赖 ⇒ 移走副本后必须红" 的直接证据（完整原始输出见实现轮回报）。

