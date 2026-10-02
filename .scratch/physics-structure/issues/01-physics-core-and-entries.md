# T01 物理本体与它的全部入口（合并 10 项）

**分类：** A（不改任何字节：`bytewall --check` 必须全绿）
**档位：** 必须做
**合并了什么：** 原 T01 世界输入值对象与单一时间权威、T02 子步真的推进了、T03 NaN/Inf 门、T04 mode-2 漂移的见证者、T10 驱动收敛、T11 失效由世界输入决定、T12 报告接口、T13 rewind 握手、T14 只读查询不许推进世界、T15 批量整洁。
**合并的理由：** 这 10 项全都要读同一份物理实现、改同一批文件、用同一套验收；分成 10 张票只会让 10 个 agent 依次读一遍同样的 1224 行，并且互相踩同一个文件。

## 文件所有权（并行时的边界）

**归本票**：`src/physics/*`（`bullet_physics_stepper.cpp`、`physics_stepper_impl.h`、`physics_profile.*`、`physics_feasibility.*`、`physics_probe_operator.cpp`、`physics_driver.h`）、`src/core/physics_stepper.h`、`src/eval/skeleton_evaluator.{h,cpp}`、`src/eval/dump_bones_operator.cpp`、`src/eval/eval_probe_operator.cpp`、`src/export/export_abc_operator.cpp`、`src/bake/bake_operator.cpp`、`src/operators/physics_selftest_operator.cpp`、`src/gui/timeline.{h,cpp}`、`src/gui/app_session.cpp`、`src/gui/timeline_cli.cpp`、`src/gui/viewport_scene.cpp`、**新建** `tests/test_77_physics_invariants.py`。

**不碰**：`tests/` 里已有的模块（除非某条判据必须重锚——那时把理由写进用例）、`assets/fixtures/`（归 T02）、`CONTEXT.md` 与 `docs/adr/`（归 T03）。

## 内部顺序与检查点

- **S1 墙**（已完成，见 `../bytewall/`）：开工前 `--check` 一次，收尾时再 `--check` 一次。
- **S2 报告接口（原 T12）+ rewind 标志（原 T13）** —— **这里交一次给判官**：后面三项都挂在这个接口上。
- **S3 三条不变量**：子步真的推进（原 T02）、NaN 门（原 T03）、mode-2 漂移的见证者（原 T04）。
- **S4 世界输入值对象与单一时间权威（原 T01）**。
- **S5 驱动收敛（原 T10）+ 失效由世界输入决定（原 T11）+ 只读查询不许推进世界（原 T14）**。
- **S6 整洁批量（原 T15）**。

## 逐项：症状与证据（`path:line`）

### 报告接口与两份真相（原 T12）
- `src/core/physics_stepper.h:16-29` 只暴露 `set_substeps/begin_frame/substep/end_frame`；`report/steps/last_frame_advanced/contacts` 在具体类上（`src/physics/physics_stepper_impl.h:121-132`）。
- 于是每个消费方各写一遍 downcast：GUI 直接 `#include` impl 并 `static_cast`（`src/gui/timeline.cpp:11`、`:951-952`；`src/gui/timeline.h:348-349` 还留着一个裸指针）、`src/bake/bake_operator.cpp:261`、`src/eval/eval_probe_operator.cpp:469`/`:563`。
- "物理关"那条路**根本没有报告对象**。
- `PhysicsRunReport.bones` 一个字段三种语义（`src/physics/bullet_physics_stepper.cpp:1157-1172`：mode 1 = 刚体世界姿态、mode 2 = 通道里的 FK 姿态 + 刚体旋转、标记骨宿主 = `begin_frame` 时的通道值）；`physics_position`（`src/core/scene.h:424`）**没有**被带进报告。
- 探针的 `--output` JSON 没有 schema/version 字段（`src/physics/physics_probe_operator.cpp:851-980`）。

### rewind 握手（原 T13）
- GUI 判断"世界重建了没有"是对物理层的**英文散文做子串匹配**：`src/gui/timeline.cpp:1113-1126` 找 `"physics world rewound"`（散文产生在 `src/physics/bullet_physics_stepper.cpp:1048-1055`）；改一个英文句子就会静默改变 GUI 的结论（`sample.rewound` 是测试可见字段，`src/gui/timeline.h:94`）。

### 子步真的推进了（原 T02）
- `src/physics/bullet_physics_stepper.cpp:1097-1101` 无条件 `stepSimulation(dt,1,dt)` 然后 `steps++`、`advanced_this_frame=true`；Bullet 只在累加器到固定步时积分并夹取 `maxSubSteps=1`（`third_party/bullet-2.76/src/BulletDynamics/Dynamics/btDiscreteDynamicsWorld.cpp:236-244`、`:267-283`）⇒ `dt==0` 或差最后一位时**一步没走**却照样写回姿态（`:1104-1146`）。
- `tests/test_05_profile.py` 的 `steps==frames*N` 是调用方的账本自洽，不是世界真的走了。

### NaN/Inf 门（原 T03）
- 唯一有限性检查在 `src/physics/physics_probe_operator.cpp:728-739`（只查刚体位置、只在那一个算子）；bake 的求值范围没有门（`src/bake/bake_operator.cpp:238-272`）。
- `src/physics/physics_feasibility.cpp:110-116` 把 NaN 当"在范围内"；`max_of`（`bullet_physics_stepper.cpp:19-22`）遇 NaN 返回另一个操作数；damping/friction 的 NaN 逃过所有分支（`:717-719` 的 `!=`、`:755-760` 的 `==0.0f`/`>=`）。

### mode-2 漂移的见证者（原 T04）
- mode-2 刚体建为自由积分的动态体（`:618-645`），原点只在建世界时与骨绑一次（`:613`），此后只有 `end_frame` 的体→骨（`:1116`）；`place_kinematic_bodies` 只管 mode 0（`:359-368`）。
- 「刚体原点 == 骨推出的原点」既不被强制也不被测量（可行性只量 body-vs-body：`src/physics/physics_feasibility.cpp:140-229`）；ADR-0023 已按实测拒绝逐帧重锚（`docs/adr/0023-mode2-writeback.md:52-54`，相对位置误差最大 **0.746 单位**）。

### 世界输入值对象与单一时间权威（原 T01）
- 求值器自己算 dt：`1.0/(kTimelineFPS*substeps)`（`src/eval/skeleton_evaluator.cpp:514-516`，`kTimelineFPS=30` 在 `src/core/scene.h:25`）；probe 走 `1/(profile.frame_rate*substeps)`（`src/physics/physics_driver.h:28`）。
- stepper 只在 `bullet_physics_stepper.cpp:1080-1088` 发一条 warn，然后照收调用方的 `step_seconds`（`:1090-1097`）；它自己的预滚却用 profile 的 dt（`:402`）。
- 参数在 6 个入口用 5 种方式拼：bake `profile.substeps`（`src/bake/bake_operator.cpp:537`）、dump_bones 硬编码 1（`src/eval/dump_bones_operator.cpp:132`）、GUI 硬编码 `kAppSessionSubsteps=2`（`src/gui/app_session.cpp:37`）、probe/eval_probe/export_abc 用 profile 默认；起始帧只有 bake 与 GUI 显式给（`bake_operator.cpp:245`、`src/gui/timeline.cpp:974`），其余靠"第一次求值的那一帧"隐式规则（`skeleton_evaluator.cpp:507-512`）。
- **本票不改 N 的默认值**（那是 T04/B1，会改字节）；本票只把"谁来解析"统一，并**只**把 dt 的来源统一（射程：`frame_rate≠30` 的 profile，今天不存在、也不在墙里）。

### 驱动收敛（原 T10）
- `physics_probe` 走第二条循环 `src/physics/physics_driver.h:25-48`：没有姿态通道 ⇒ `capture_blend_target` 让 `blend_target = rest_pose`（`bullet_physics_stepper.cpp:370-381`），预滚退化成"只保持"；而 bake/GUI 是 rest → **起始帧动画姿态**（`:319-324`）⇒ 同一组输入两个世界种子。探针却用**它自己那个世界**报起始帧可行性（`physics_probe_operator.cpp:709-720`）。
- `physics_selftest` 是第三个世界 + 第二套常量（`src/operators/physics_selftest_operator.cpp:22-29`、`:103`、`:116-120`），`--profile` 被接受并被忽略（`src/core/flag_scope.cpp:227-245`）。
- CLI `viewport` 拿着 nullptr 步进器（`src/gui/viewport_scene.cpp:317-320`）。

### 失效由世界输入决定（原 T11）
- 失效集是手写三件套 `cache_`/`frames_`/`world_frame_=-1`（`src/gui/timeline.cpp:1414-1419`），只从 `refresh_after_edit` 可达（undo/redo `:533`、收缩注入 `:1627`/`:1658`、gizmo `src/gui/gizmo_session.cpp:722`）；别的 `Scene` 写者留下陈旧世界，而会话**按引用**交出 `Scene&`（`src/gui/timeline.h:289`）。
- stepper 只在 `frame <= last_frame` 时重建（`bullet_physics_stepper.cpp:1037-1056`）⇒ 对**同一帧号**换 profile/子步/动作/实例变换完全无感；`reset_world` 手列 15 个成员并依赖声明顺序（`:211-237`），`warnings`/`warned` 不在其中。

### 只读查询不许推进世界（原 T14）
- `AppSession::physics()` 会 `session_->go_to(display_frame_)`（`src/gui/app_session.cpp:1983-2005`），它被 `physics_state_text()`（`:2493-2503`）调用，而后者进"关于"框与帮助输出（`:2512`、`:2530`）以及窗口探针打印（`src/gui/main.cpp:792-806`）⇒ **打开帮助/关于就会推进世界**。

### 整洁批量（原 T15）
- 空 if/else-if 头：`bullet_physics_stepper.cpp:622-623`（mode-0 且质量>0 的刚体被**静默丢弃**，无警告无报告字段）。
- 不可达分支：`Unknown` 模式（`:634`）与 `Unknown` 形状（`:584`），生产读侧拒绝它们（`src/io/pmx_reader.cpp:626-633`）。
- 休眠阈值在 `disable_deactivation=true`（`:675-680`）时是死的，于是 `body_active`（`physics_stepper_impl.h:69`，读于 `:1187`）在所有出厂 profile 里是常量。
- 未用：`world_built()`（`:1013`）；探针死局部（`physics_probe_operator.cpp:975-976`、`:826`/`:847`、`:543-545`）。
- 与代码矛盾的注释：`bullet_physics_stepper.cpp:483-485`（说 deform-after-physics 骨跳过第一遍，`src/eval/skeleton_evaluator.cpp:313-317` 已不如此）、`src/physics/physics_profile.cpp:190-191`（截断碎片）、`src/bake/bake_operator.cpp:511-515`（重设内置已设的字段）。
- 审计文本被静默截断：`format_text` 用 `char buffer[768]` 且忽略 `vsnprintf` 返回值（`bullet_physics_stepper.cpp:28-35`），而警告正文按设计有 600-700 字符（`:732-753`）；同类 `char message[360]`（`:1048`）、探针 512/320/1024（`physics_probe_operator.cpp:611`、`:697-708`、`:774`）。
- 三份重复的引擎数学：`physics_feasibility.cpp:127-138`/`:56-74`/`:78-96` 对 `bullet_physics_stepper.cpp:53-59` 与 Bullet 的 `btMatrixToEulerXYZ`（含转置访问）。

## 不变量与主人（三件套定义）

| 不变量 | 产生者 | 判据（红臂） | 说法 |
|---|---|---|---|
| 物理开/关共用同一接口与同一空报告对象 | `core/physics_stepper.h` | 编译期（不再能 include impl）+ "物理关也有报告" | 接口头注释 |
| 帧内推进量由世界证明 | `substep()` | `dt=0` 与 `dt=固定步+1ulp` 各一条 | `physics_stepper.h:1-2` 升级成词条 |
| 产物与报告里不出现非有限数 | `end_frame` 写回前 | 注入 NaN 的输入必须可见；feasibility 把 NaN 计为越界 | 「崩坏」的边界（T03） |
| mode-2 偏差可测且不许变坏 | stepper 的 report | 打印当前偏差 + 一条"不许变坏"（阈值取 0.746 量级） | ADR-0023 登记段补"谁看着它" |
| 一次模拟恰有一个 dt 来源 | `ResolvedPhysicsInputs` | `frame_rate=60` 副本喂三个入口，报同一个 step_seconds | ADR-0021 通道登记 + ADR 修订 |
| 只有一个世界驱动器；探针与烘焙同一个种子 | 合并后的 driver | 探针 × `bake --ground-truth` 逐行相同 | ADR-0022 种子段 |
| 重建由世界输入决定，不由帧号决定 | `ResolvedPhysicsInputs` | 同一帧号换输入**必须**重建 | ADR-0022 + ADR-0017 |
| 只读查询不改世界 | `AppSession` 状态查询 | 调用状态文本前后 `world_sha256`/帧号不变 | ADR-0017 |
| 跨层只传标志不传散文 | stepper 的报告 | 现有 GUI 判据继续绿 + "改散文不影响结论" | ADR-0017 |
| 同一套引擎数学只有一处实现 | 合并后的实现 | 墙（浮点等价）+ "警告文本不被截断" | ADR-0019 |

## 验收（统一）

1. `python .scratch/physics-structure/bytewall/record.py --exe build/mmdm.exe --check .scratch/physics-structure/bytewall/baseline-post-fix.txt --with-real` **全绿**（17 条产物 0 条不同）。
2. 上表每条判据的红臂都落地，且**真的会红**（判官会自己验）。
3. `mise run test --tier full` 0 fail / 0 skip（真资产与环境齐备时）。
4. 每条不变量三件套齐（产生者 + 判据 + 说法）。

## 备注

- 这是本批最大的一张票（10 项、20+ 文件）。S2 之后有一个强制检查点。
- **不做**：合并「报告 vs 姿态」两份真相（ADR-0023 已裁决）；N 的默认值统一（归 T04/B1）；求解器参数扫描（spec 不做表第 4 条）。

## Comments

- **S2（报告接口 + rewind 标志 + 探针注入缝）已交付并通过检查点**：`23b8ef5`（报告类型搬到 `src/core/physics_report.h`、`PhysicsStepper` 暴露 `report()/steps()/last_frame_advanced()/contacts()`、空步进器有稳定空报告、GUI 与 eval_probe 改读 `world_rewound`、不再匹配 `"physics world rewound"`）、`b151661`（`physics_probe --inject_substep` 缝）。判官独立复验：干净树从零构建、墙 17/0、把标志写死后 test_77 真的红、`--inject_substep` 四个取值逐条点到它那条警戒且 `--output` 无新字段。`3b9312d` 是收口（删掉两个没有主人的重建帧号字段）。
- **S3/1、S3/2 已交付**：`0156f59`（帧内推进量按 `stepSimulation` 的返回值记账，世界没走就不回写姿态通道）、`aed3b82`+`07435dc`（零容差的盒子里非有限值算越界；`--corrupt_nan` 缝给红臂）。
- **`chain-hang.pmx` 的 `translation 4/5`**：判官用修前那份历史 exe（`.dsh/tmp/hang/bin/mmdm-pre-fix-9ea0933.exe`）与 `a9ed97f`/`18da2ac` 三个 exe 各跑一次，读数都是 `4/5（worst スプリング2 0.037359）` ⇒ **不是 S3/2 造成的行为变化**，不用改。
- **S3/3（mode-2 偏差的见证者）改口径**：位置那一半今天已经可读（`eval_probe` 的 writeback detail，`src/eval/eval_probe_operator.cpp:686-705`：mode-1 是判据、mode-2 只报不判），角度那一半由 `tests/test_79_physics_long_range.py` 的长程围栏看着；缺的那条"位置偏差不许变坏"围栏补在 `tests/test_77_physics_invariants.py`（见 T01b 票）。
- **S4 / S5 / S6 的余下部分**：另立票 `09-t01b-remaining.md`（T01b）续做；**S5 的"驱动收敛"（原 T10 的探针世界种子）押后为 B 类**（会让 probe 产物随动作改变），**"重建由世界输入决定"（原 T11）未落地**并登记理由（造不出会红的反证）。

