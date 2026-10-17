# T07 [B] gravity 成为真正的工程输入

**类：** B（会改字节）　**状态：** 押后（等 T01–T03 全绿后开工）
**B 类三件套（每条都要交）：** ① 按 `../bytewall/` 的规矩重新 `--record` 一次基线；② 重锚受影响的仓库内 recorded bytes（逐条写理由）；③ 回答"是否改变已有产物语义"——若是，配一条 ADR 修订。

**档位：** 建议做，B 类第四条　**依赖：** T01（世界输入值对象）、T05（身份不漂）　**裁决：** **已定 (a) 真工程输入**

## 症状与证据
- `build_world` 把 `scene.physics.gravity` 覆写成 profile 的重力（`src/physics/bullet_physics_stepper.cpp:284-285`）。
- 而 GUI 把它当**工程状态**：存盘 `src/gui/timeline.cpp:1461`（字段定义 `src/core/scene.h:512-516`，工程文件 `src/gui/project_file.cpp:1251-1253`），装载 `:744` 读回。
- ⇒ 工程文件里那个字段记录的是"最后一次 profile 的重力"，不是用户输入；只要求值一帧就会被改写。

## 它挡住未来哪种改动
"重力是一个可编辑的工程输入"这件事——它今天既不可信也不可编辑。

## 不变量与主人
- **不变量**：工程文件里的每个字段都对应一个用户输入，或者干脆不存。
- **产生者**：`ResolvedPhysicsInputs`（T01 的 S4）持有有效重力；`Scene` 不再被求值覆写。
- **判据**：一条"载入工程 → 跑过物理 → 写出的工程文件里重力等于载入时的值"的判据。
- **说法**：ADR-0021 通道登记表（重力属 Profile）+ ADR-0006（自研工程格式）。

## 裁决理由
用户能改的东西应当存得住；今天这个字段既不可信也不可编辑。代价是工程文件往返的判据要重锚。

## 验收与三件套
- 今天默认值相同 ⇒ 现有产物多半不变，但必须逐例 `--check`。
- **受影响的仓库内 recorded bytes**：工程文件往返的判据（`tests/test_20_project_file.py` 一类）+ `tests/test_65` 的工程装载臂。
- **是否改变已有产物语义**：可能（用户改过重力时），要 ADR 修订。

## Comments

- **已交付并并进 master**：`2fb3aa9`（merge `c08f5a6`）。有效重力住在 `ResolvedPhysicsInputs`（+ `gravity_source`）；`build_world` 不再写 `scene.physics.gravity`（那一格是工程状态）；装载过工程 ⇒ 工程那一格是输入、Profile 只是默认值；会话把有效重力作为 `--gravity` 交给 `bake`，manifest 记有效值与来源；`--gravity` 与 `--physics off` 同给由 flag_scope 拒绝；非有限重力在任何物理之前拒绝。
- 墙 17/0（默认值相同 ⇒ 默认那几条产物不动）；**语义是变的**（用户改过重力时），说法写进 ADR-0021 通道登记新增第 6 条 + ADR-0006 修订（T08 第 3 部分）。
- **判官做了两次活体反证，结论都写进了 ADR**：① 把 `scene.physics.gravity = profile.gravity` 加回 `build_world` ⇒ `test_20`/`test_65` **今天不会红**（会话已把有效重力放进交给步进器的那一份 Profile，那行写回行为等价）⇒ "求值不写回 Scene"这半条是**结构性正控**；② 把 `resolve_physics_inputs()` 的重力覆写删掉（工程那一格不再进世界）⇒ `test_65` 当场红两条（窗口与"用工程重力烘焙"不再逐字节相同；导出交接参数是 `0,-98,0`）⇒ 会红的那一半可达。
- 执行者自报未做：GUI 里没有"改重力"的命令（本票判据不要求）；`report --write-manifest` 的 `--gravity` 未动；python API 未加臂。

