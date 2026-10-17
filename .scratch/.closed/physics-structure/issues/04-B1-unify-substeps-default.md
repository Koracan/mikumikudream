# T04 [B] 子步默认值统一

**类：** B（会改字节）　**状态：** 押后（等 T01–T03 全绿后开工）
**B 类三件套（每条都要交）：** ① 按 `../bytewall/` 的规矩重新 `--record` 一次基线；② 重锚受影响的仓库内 recorded bytes（逐条写理由）；③ 回答"是否改变已有产物语义"——若是，配一条 ADR 修订。

**档位：** 建议做，B 类第一条　**依赖：** T01（世界输入值对象）、`bytewall`

## 症状与证据
- `dump_bones` 默认 `substeps=1`（`src/eval/dump_bones_operator.cpp:132`），**加载 profile 之后也不采纳** `profile.substeps`（只在 `:211-216` 校验"1 在允许集合里"——而 1 恰好被允许）。
- `bake` 用 `profile.substeps`（`src/bake/bake_operator.cpp:537`）；`export_abc` 同病（`src/export/export_abc_operator.cpp:292`、`:328`）；GUI 用硬编码 2（`src/gui/app_session.cpp:37`）。
- **实测**（`../evidence/substeps-default-divergence.md`）：`dump_bones --profile stable` 与 `--substeps 2` 在 miku + bow.vmd 0..120 上，**24926 条 (帧,骨) 矩阵里有 8591 条不同，世界位置最坏差 0.986421 单位 @(f27, idx21)**；而 `profiles/stable.json` 自己写着"换了 N 就不要指望结果一致"。

## 它挡住未来哪种改动
"用 `dump_bones` 当烘焙的真值来对账"这条工作方式——今天它是错的。

## 不变量与主人
- **不变量**：同一个 named profile 在所有入口给出同一个离散化；越权的 N 在所有入口同一个结论。
- **产生者**：`ResolvedPhysicsInputs`（T01 的 S4）。
- **判据**：一条钉住"四个入口在同一 profile 下报同一个 N"的判据（放进 T01 新建的 `tests/test_77_physics_invariants.py` 或本票自己的模块）。
- **说法**：ADR-0022 的 Profile 字段段 + 一条 ADR 修订。

## 验收与三件套
- **重新生成**字节墙（新标签）。
- **受影响的仓库内 recorded bytes**：`tests/test_11_cli_closure.py:33`（先核实它跑的是 `--physics off`）、`tests/test_21_eval_probe_selfchecks.py` 的写回自检、任何依赖 `dump_bones` 默认 N 的判据；逐条重锚并**把理由写进用例**。
- **是否改变已有产物语义**：**是**（对"不给 `--substeps` 的 dump_bones/export_abc"），必须配 ADR 修订。

## Comments

- **已交付并并进 master**：`ecfdddd`（merge `8ba535d`）。不给 `--substeps` 时 N 取 Profile 自己的默认：`dump_bones` 用 `loaded.profile.substeps`、GUI（窗口/时间轴/gizmo）用 `TimelineRequest.substeps <= 0` 表示"没点名"、会话记**有效 N**。
- **预测与实测一致**：执行者预测 0 条产物会动（墙里每条带 Profile 的用例都显式给 `--substeps`），实测 0 条 —— 语义变化只落在"有 Profile + 不给 `--substeps`"这条路，**墙天生看不见**（覆盖缺口，已在收尾给 `record.py` 补一条走这条路的用例）。
- **票面一处过时、已核实**：`export_abc`「同病」不成立（它出生那版就走 `profile.substeps`；那个 `int substeps = 1` 是没有 Profile 那一路）⇒ 一行未动。`report --write-manifest` 自己的 `--substeps` 有意未动（它不解析 Profile，只记调用方的声明）。
- 被重锚的既有断言：**0 条**（`test_11` 跑的是 collapse、`test_21` 走 eval_probe 且显式给 N；全仓扫过 `dump_bones` 的 argv 窗口，只有新判据是"带 Profile 不给 N"）。
- 判官独立复验：干净树从零构建、墙 17/0、`test_77`(26) 与相关模块全绿；**活体反证**见 T06 的 Comments（同一次改动）。
- 判据：`tests/test_77_physics_invariants.py` 的 `OneProfileOneSubstepCountAtEveryEntryTest`（探针 Profile 默认 4，六个入口必须报同一个 4；正控：显式 `--substeps 2` 仍然赢；红臂：`{'dump_bones': 1, 'gui-timeline': 2} != 4`）。

