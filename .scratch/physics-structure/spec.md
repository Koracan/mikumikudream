# 物理结构理清（physics-structure）

一次**前瞻性**的整理：物理在 miku+lamp 上"人眼已经不错"（一次 H3 抽查，登记在 T03），但长期积累下来的结构问题会让**下一次动物理**变得贵而危险。本目录是这次整理的工作产物（ADR-0018：历史住 `.scratch`）。

## 一句话目标

**让每条物理不变量都有「主人」和一条会红的判据**；清单里的每一项要么做完，要么被**显式登记为不做并给出理由**。

## 排序货币（Q5）

风险 > 摩擦 > 概念债 > 性能。三档：**必须做** / **建议做** / **登记不做**。

- **风险** = 会静默失败的路径（子步可能一步没走 / NaN 无门 / 没有见证者的不变量）。
- **摩擦** = 一处改动要碰几处（三个驱动器、两个时间权威、四处 downcast、两份真相）。
- **概念债** = 词表与代码说法不一致。
- **性能** = 运行时的重建成本（预滚 220 步 × 每次重建）。

## 已核事实

1. **子步默认值在入口之间不一致**（我实测）：`dump_bones --profile stable`（N=1）与 `--substeps 2`（bake/GUI 用的 N=2）在 miku + `bow.vmd` 0..120 上，**24926 条 (帧,骨) 矩阵里有 8591 条不同，世界位置最坏差 0.986421 单位 @(f27, idx21)**。配方与读数：`evidence/substeps-default-divergence.md`。
2. **profile 身份会漂**（我实测复现）：窗口用 `--profile <路径>` 时用那份文件（重力 −50），导出的 bake 重新按**名字**解析到了仓库那份（`gravity 0/-98/0`），没有一步报错。配方与完整日志：`evidence/profile-identity-hole.md`。这违反 ADR-0021 通道登记第 4 条与 ADR-0017。
3. **字节墙对含刚体的产物不存在**：全树唯一被记账的 physics-on 产物摘要在 `tests/test_11_cli_closure.py:33`，挂在 `single-leg-ik.pmx`（0 刚体 0 关节）上；其余字节级断言都是"同一次构建的两条路互比"。
4. **三条只读审计**（本轮派出的三个 agent，各带 `path:line`）：物理核心结构 18 条、集成接缝 16 条、测试围栏 16 类缺口。它们的结论先按 22 项组织、再按 Q18 合并成 `issues/` 里的 3 张 A 类票 + 1 个 B 类文件。
5. **快档的时间构成**（我自己量 `build/test-results/20261002T160327Z-fast-j8.txt`）：118 个模块、模块时间合计 1033s、墙钟约 217s（-j8）+ 34s 打包阶段；最贵的是 `test_01_python_home` 80.5s、`test_06_portable_package` 63.0s、`test_04_crt_app_local` 49.5s、`test_60_file_actions` 47.4s、`test_62_viewport_timeline_binding` 45.2s、`test_65_physics_in_the_window` 44.8s。⇒ 省时间省不到物理头上（我的解析漏了 `test_72/73/76` 的归属，物理那一族是 8–20% 的下界）。

## 分类（Q6/Q13）

- **[A] 不改字节**：做完之后同一 exe + 同一输入仍逐位相同（由 `bytewall` 的 `--check` 证明）。可以立刻开工。
- **[B] 会改行为**：只有改行为才修得掉。**必须同时交三件套**：① 重新生成字节墙；② 重锚受影响的仓库内 recorded bytes（逐条写理由）；③ 回答"是否改变已有产物语义"——若是，配一条 ADR 修订。

## 票单（索引，**合并后**）

Q18 的决定：可并行的 A 类票**尽量合并**——agent 总要读一遍物理实现，验收标准也是统一的。于是 16 张 A 类票并成 **3 张**，B 类并成 **1 个文件**（押后）。

| 票 | 类 | 档 | 覆盖的原项 | 并行性 |
|---|---|---|---|---|
| **T01** 物理本体与它的全部入口 | A | 必须做 | 原 T01/T02/T03/T04/T10/T11/T12/T13/T14/T15（10 项） | 与 T03 并行；与 T02 只共享 `tests/` 的新文件 |
| **T02** 围栏与样机 | A | 必须做 | 原 T06/T07/T08 的长程判据/T22（4 项） | 与 T01/T03 并行（文件所有权已切清） |
| **T03** 词表与判据登记 | A | 必须做 | 原 T09 | 完全独立，随时可做 |
| **T04** [B] 子步默认值统一 | B | **押后** | 原 T16 | 等 T01–T03 全绿 |
| **T05** [B] profile 身份不漂 | B | **押后** | 原 T17 | 等 T01–T03 全绿 |
| **T06** [B] 越权子步数：统一拒绝（**已裁决 (a)**） | B | **押后** | 原 T18 | 等 T01–T03 全绿 |
| **T07** [B] gravity 成为真正的工程输入（**已裁决 (a)**） | B | **押后** | 原 T19 | 等 T01–T03 全绿 |

**执行顺序**：T03（文档，最便宜）→ T02 与 T01 **并行**（文件所有权已切开：T01 归 `src/` + 新建 `tests/test_77_physics_invariants.py`；T02 归 `tests/` 已有模块 + `assets/fixtures/`）→ T01 的 **S2 检查点**先判一次 → T01 收尾 → 全量档 → 再谈 B 类四张（T04–T07）。

**T01 内部的六个步骤**（S1 墙 / S2 报告接口+rewind 标志 / S3 三条不变量 / S4 世界输入值对象 / S5 驱动收敛+失效+只读查询 / S6 整洁批量）见票内；S2 之后强制交判。

**切分备选**（如果你看到合并结果后觉得一张太大）：按"文件所有权"再切成两张——**(i) 物理核心**（原 T02/T03/T04/T12/T13/T15：`src/physics/*` + `src/core/physics_stepper.h` + 新建测试模块）与 **(ii) 入口与 GUI**（原 T01/T10/T11/T14：`src/eval/*` 入口、`src/export/`、`src/bake/`、`src/gui/`、`src/operators/`）。代价是 `src/bake/bake_operator.cpp` 与 `src/physics/physics_probe_operator.cpp` 两个文件两边都要碰 ⇒ 必须串行，或者由我先落一次"接口占位"提交。

## 登记不做（每条都要有理由）

| # | 不做的事 | 理由 |
|---|---|---|
| 1 | 快档重分层（把重物理模块移出快档） | 省时间省不到物理头上（见已核事实 5）；移出等于**当天看不见它们红**。要救快档时间应另立一张票对付打包/GUI 那几块。 |
| 2 | mode-2 **刚体侧位置对齐**（修漂移本身） | ADR-0023 已按实测裁决：相对位置误差最大 0.746 单位，逐帧重锚的代价与往返误差都不划算。本轮只加见证者（T01 的 S3）。 |
| 3 | 合并「报告 vs 姿态」两份真相 | 同上，代价写在 `docs/adr/0023-mode2-writeback.md:52-54`；本轮只让偏差可读（T01 的 S2/S3）。 |
| 4 | 求解器参数扫描 / 为更像 MMD 而调参 | ADR-0001 已放弃逐位忠实；且实测迭代 200 与预滚 2000 步都不改变那条链（`.scratch/physics-hang/spec.md:104-115`）。 |
| 5 | PMX soft body 模拟 | 今天读、不模拟（`grep soft src/physics` 0 命中）。**但**"读了却什么都不做"必须有说法：归 T02 要求它在报告里点名。 |
| 6 | ~~隐式地面 body~~ | **用户裁决翻过来做，已完成**（2026-10-03，`537375a`…`9f70e05` → merge `bed45e2`）：真 MMD 有它、落地体掉不下去，属行为保真度。墙 17 条里 14 条不同（这轮唯一动产物的票）；说法见 T08 第 4 部分。 |
| 7 | 窗口的 `--preroll` 覆写 | 覆写是诊断工具，窗口不需要；`tests/test_65_physics_in_the_window.py:586` 已记录这条路没有它。 |
| 8 | 让 `physics_selftest` 真的用 profile | 改它会改它的数，而它的价值恰在"另一个独立世界"；只要求它在常量与 profile 不一致时报红（T01 的 S5）。 |
| 9 | 真资产在 **120..7191** 帧的逐帧判据 | 逐帧对比在这个长度上没有意义；长程只做稀疏采样 + 余量 + 时间上限（T02）。（原文写 120..15000 是把 VMD 头部那个 uint32 读成了帧数——它是**骨键条数** 15037；直接解析键表得到的帧范围是 **0..7191**，判官 2026-10-03 复验。） |
| 10 | 探针 `--output` JSON 加 schema/version 字段 | 原 T12 点名的项，但加字段会动字节墙里 6 条 `probe/synthetic:*` 产物 ⇒ 与 T01 的 A 类定义（一个字节都不改）直接冲突。**押后**：要做就得配 B 类三件套（重新记墙 + 重锚受影响的判据 + 回答是否改变产物语义）。判官 2026-10-03 裁决。 |

## 字节墙怎么用（Q10）

字节墙住在 `.scratch/physics-structure/bytewall/`（不进仓库——它只在这次重构期间用）。

```
python .scratch/physics-structure/bytewall/record.py --exe build/mmdm.exe --record  .scratch/physics-structure/bytewall/baseline-<标签>.txt
python .scratch/physics-structure/bytewall/record.py --exe build/mmdm.exe --check   .scratch/physics-structure/bytewall/baseline-<标签>.txt
```

- `--record` 记下每个用例的产物/输出摘要；`--check` 逐条比较并列出**哪一条变了**（而不是只说"变了"）。
- **A 类票**：开工前 `--check` 全绿，收尾时仍全绿。
- **B 类票**：收尾时**重新 `--record`**（新标签），并在票里写清哪些仓库内 recorded bytes 跟着重锚。
- 真资产用例是可选臂（`--with-real`），因为它们要 `.dsh`；缺资产时**跳过并说明**，不静默。
- 脚本自己设 `MMDM_PROFILES_DIR=<repo>/profiles`（**仪器契约**）：否则被测 exe 换个目录就会因 `../profiles/` 找不到而回退内置默认，产物里的 profile 身份字段会与物理无关地变红。
- **已测**：整轮约 2 秒（含真资产）；同一 exe 全绿（17 条产物 0 条不同）；修前 exe 恰好红在 4 条产物上，全部是含 mode-2 链的真资产用例。

## 覆盖声明（这次扫了什么、没扫什么）

**扫了**：`src/physics/*`（含 stepper 1224 行、probe 1015 行、profile 503 行、feasibility 231 行）、它的接缝（`src/eval/skeleton_evaluator.cpp`、`src/eval/eval_probe_operator.cpp`、`src/gui/timeline.cpp`、`src/gui/app_session.cpp`、`src/bake/bake_operator.cpp`、`src/export/export_abc_operator.cpp`、`src/operators/physics_selftest_operator.cpp`）、以及物理相关的测试围栏（`tests/test_05_*`、`test_11`、`test_21`、`test_29`、`test_30`、`test_65`、`test_72`、`test_73`、`test_74`、`test_75`、`test_76`）。

**没扫（明确排除）**：Python API 表面（`-b --python`）与它的绑定层；`src/io` 的 PMX/VMD 语义细节（只在物理接缝处看）；渲染/视口本身；打包与便携包；控制骨架/IK/塌陷（它们与物理的交叉只在"牛顿法之外的求值顺序"这一点，已在 T01 的 S5 与 ADR-0022 的种子段登记）。

**为什么排除**：这次的目标是"物理 + 它的接缝"；上面那些是另外的子系统，把它们一起扫会让清单失去可执行性（Q6 的决定）。

## 验收（这轮"理清"的结束条件）

1. 每条 **A 类**票：字节墙 `--check` 全绿，且新判据（含红臂）落地。
2. 每条 **B 类**票：三件套齐（重新生成字节墙 / 重锚仓库内 recorded bytes 并写理由 / 回答是否改变已有产物语义，若是配 ADR 修订）。
3. 全量档 `mise run test --tier full` 保持 **0 fail / 0 skip**（真资产与环境齐备时）。
4. 每条不变量满足**三件套定义**（Q15）：产生者 + 判据 + 说法；允许"主人已经存在"，此时票只补缺的那一样。
## 本轮收口（2026-10-03，判官 = tech lead 会话）

**并进 master 的（都在 A 类定义下验过：每一步一次字节墙，17 条产物 0 条不同）**

| 票 | 交付 | commit |
|---|---|---|
| T03 | `CONTEXT.md` 的「崩坏」词条、ADR-0021 的 H3 抽查登记段、`.scratch/.../evidence/h3-observation.md` 配方 | `80f8cf1` |
| T01 S2 | 报告接口上移到 core（`src/core/physics_report.h`）、rewind 走 `world_rewound` 标志不再匹配散文、探针 `--inject_substep` 注入缝 | `23b8ef5` `b151661`（merge `a9ed97f`） |
| T01 S2 收口 | 删掉两个没有主人的重建帧号字段、空报告的射程写进注释 | `3b9312d` |
| T01 S3/1 | 帧内推进量由世界证明（`stepSimulation` 的返回值记账、走了才回写） | `0156f59` |
| T01 S3/2 | 零容差的盒子里非有限值算越界（`--corrupt_nan` 注入缝给红臂） | `aed3b82` `07435dc` |
| T02 | `test_78`（围栏 38 条）/ `test_79`（0..3000 长程围栏）/ `test_80`（缺失资产策略）、`test_75` `test_76` 重锚、`--preroll` 实用上限 | `b289ef6`…`0c55123`（merge `19be200`） |
| T01b | S5(b) 只读状态查询不推进世界；S6 审计正文不截断 + 三处注释/一段死代码；S4 `ResolvedPhysicsInputs` 与单一 dt 来源 | `a995e72` `c89fd94` `b8f8f79`（merge `3cbf6bd`） |
| T08 第 1 部分 | ADR-0021 的 120 帧那句原地更正；ADR-0023 补「谁看着这条偏差」 | `2f76ad8`（merge `804435e`） |
| T08 第 2 部分 | CONTEXT 补两句（请求一步≠走一步 / 非有限测量算越界）、ADR-0021 加「一次模拟恰有一个 dt 来源」、ADR-0017 加两条跨层纪律 | `523524a` `0c755a3`（merge `e87c1f7`） |
| T01b 补判据 | mode-2 **位置**偏差「不许变坏」的围栏（读 `eval_probe` 已有的 writeback detail，纯加判据） | `2a81947`（merge `c566594`） |

**判官独立复验过的**（不是读执行者的报告）：在干净工作树上按各步 commit 从零构建；
每一步 `bytewall --check --with-real` 全绿；自己做过三次活体反证（S2 的 `world_rewound` 写死 ⇒
test_77 红；T02 的"模型缺"在**仓库外的干净克隆**里从 `OK (skipped=1)` 变成
`RequiredAssetMissing`；S4 把求值器的 dt 改回自算 30fps ⇒ test_78 红）；
`chain-hang.pmx` 那条 `translation 4/5` 用**修前那份历史 exe** 复现过，证明它不是本轮造成的。

**收尾验收（最终树 `c566594`）**：`mise run test --tier full` ⇒ `build/test-results/20261002T195757Z-full-j8.txt`
= **1814 通过 / 0 失败 / 0 出错 / 0 跳过 / 0 未判定**（基线 1741 ⇒ 本轮新增 73 条判据）；
字节墙 `--check --with-real` ⇒ **17 条产物 0 条不同**（exe `41bba33791f5`）。
中途还有一次中间集成跑：`20261002T191417Z-full-j8.txt` = 1799 / 0 / 0 / 0（那是 T01b 之前的树）。

## 这一轮**没有**落地的（登记，不假装）

| # | 没落地的东西 | 为什么 / 下一轮怎么走 |
|---|---|---|
| 1 | ~~重建由世界输入决定，不由帧号决定~~（原 T11） | **收尾时已补**：立 T12 给它一条注入缝（`physics_probe --inject_input_change`），世界输入水印成为重建判据、帧号只判严格回溯 ⇒ 判据有真的会红的反证（`539c39a`）。当时那条理由（三条失效路径在入口集合里都不可达）在「没有缝」这个前提下仍然成立 —— 那正是为什么要造一条缝。 |
| 2 | **探针与烘焙的"同一个世界种子"**（原 T10 的驱动收敛） | 会让 `physics_probe` 的产物随动作改变 ⇒ 与 A 类定义冲突。**押后为 B 类**。 |
| 3 | **三份重复的引擎数学合并** | S6 只做了截断/注释/死代码那几条；合并三处欧拉分解要逐位等价的证据，留给下一轮（墙是判据）。 |
| 4 | **`end_frame` 写回前的非有限闸门** | 注入的 NaN 到不了写回那一端 ⇒ 没有可达的反证就不交付（同 #1 的形状）。 |
| 5 | **bake 求值范围的 NaN 门** | 会动产物 ⇒ B 类。 |
| 6 | **探针 `--output` 的 schema/version 字段** | 见上表第 10 条（会动 6 条 probe 产物）。 |
| 7 | ~~mode-2 位置偏差的"不许变坏"围栏~~ | **收尾时已补**（`2a81947`，`tests/test_77_physics_invariants.py` 的 `Mode2WritebackPositionFenceTest`：基线 3.66832726、预算 7.0 单位，`--substeps 1` 必须更大、迭代 1 必须越界）。 |


## B 类轮（2026-10-03 开工，判官 = tech lead 会话）

用户指令：**T04–T09 全做**（含 T09 未交付的 S5(a)），外加把「登记不做」第 6 条**翻过来做**，并先把 CPython 的 pin 从 patch 放宽到系列。

| 票 | 内容 | 类 | 状态 |
|---|---|---|---|
| T04 | 子步默认值统一（不给 `--substeps` 时取 Profile 自己的默认） | B | **已完成** `ecfdddd`（merge `8ba535d`）；墙 17/0，语义变在「有 Profile + 不给 N」那条路 |
| T06 | 越权子步数统一拒绝（裁决 (a)） | B（不改字节） | **已完成** `2198ca6`（merge `8ba535d`）；退出码仍有两族，已如实写进 ADR-0007 补记 |
| T05 | profile 身份不漂（会话把路径+sha256 交给导出；名字查不到就拒绝） | B | **已完成** `78cb961`（merge `c08f5a6`）；墙 17/0 |
| T07 | gravity 成为真正的工程输入（`build_world` 不再覆写 `Scene`） | B | **已完成** `2fb3aa9`（merge `c08f5a6`）；墙 17/0；「求值不写回 Scene」那半条今天是结构性正控（已写进 ADR-0021） |
| T11 | 隐式地面 body（`btStaticPlaneShape` y=0，见 `issues/11-B5-implicit-ground-body.md`） | B | **已完成** `537375a`…`9f70e05`（merge `bed45e2`）；墙 17 条里 **14 条不同**（这轮唯一动产物的票），差异集见 `evidence/bytewall-b-round.md` |
| T12 | 重建由世界输入决定（T09 的 S5(a)，带注入缝） | A | **已完成** `d824a49`…`8171ea2`（merge `539c39a`）；墙每一步 17/0；合并时判官把水印里混的那一格改成**有效重力** |
| — | CPython pin 从 3.14.6 放宽到 3.14 系列 | 工具链 | **已完成** `da60ebb`…`07b10d7`（merge `b9f12c8`）；判官复验：两种解释器都绿，`mise run test` 1760/0/0/**0** |

**B 类的三件套怎么分工**：①②（重新记基线 + 逐条列出哪些产物动了、逐条重锚受影响的 recorded bytes）由各执行者交；
③"是否改变已有产物语义"的**说法**由本轮收尾的 **T08 第 3 部分**统一写进 ADR（避免三个执行者同时改同一份 ADR）；
最终的 `bytewall/baseline-post-fix.txt` 由判官在合并后的树上**重记一次**，并附一份"哪些产物动了、为什么"的逐条说明。

