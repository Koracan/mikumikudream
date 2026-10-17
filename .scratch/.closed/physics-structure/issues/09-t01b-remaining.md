# T01b T01 的余下四项（S3/3、S4、S5、S6）—— 换人续做

**分类：** A（不改任何字节：字节墙 `--check` 必须全绿）
**档位：** 必须做
**为什么另立一票：** T01 的原始合并票是一张 10 项大票，执行到 **S2 + S3 的前两步**时执行者的预算到头（S2 检查点之后又做了 S3/1、S3/2、S3/2 收口，快档 1683/0/0/13-skip）。剩下的四项由新执行者在**同一分支、同一工作树**上续做，一步一个 commit，墙每一步都要绿。原票与它的 invariant 表仍然有效（`.scratch/physics-structure/issues/01-physics-core-and-entries.md`）。

**基线：** 分支 `t01-physics-core`，起点 `18da2ac`（= master `19be200` + S2 + S3/1 + S3/2 + 收口）。S2/S3 已由判官独立复验并接受。

## 文件边界（与原票相同）

归本票：`src/physics/*`、`src/core/physics_stepper.h`、`src/core/physics_report.h`、`src/eval/skeleton_evaluator.{h,cpp}`、`src/eval/dump_bones_operator.cpp`、`src/eval/eval_probe_operator.cpp`、`src/export/export_abc_operator.cpp`、`src/bake/bake_operator.cpp`、`src/operators/physics_selftest_operator.cpp`、`src/gui/timeline.{h,cpp}`、`src/gui/app_session.cpp`、`src/gui/timeline_cli.cpp`、`src/gui/viewport_scene.cpp`、`tests/test_77_physics_invariants.py`。
**不碰**：`tests/` 里**已有**的模块（**一个例外**见 S4）、`assets/**`、`src/fixtures/**`、`CONTEXT.md`、`docs/**`、`.scratch/**`。

## 要做的四件事（按**价值**排序，前一件做完提交再动下一件；每件都是"做完就交"的一步）

### 1. S5(b) 只读查询不许推进世界（原 T14）
症状：`AppSession::physics()` 会 `go_to(display_frame_)`（`src/gui/app_session.cpp:1983-2005`），而它被 `physics_state_text()`（`:2493-2503`）调用，后者进"关于"框、帮助输出与窗口探针打印 ⇒ **打开帮助/关于就会推进世界**。
要求：状态查询**只读**（不改世界、不改帧号）。判据：调用状态文本前后 `world_sha256` 与帧号不变（走窗口探针那类缝）。红臂：把 `go_to` 放回去必须红。

### 2. S6 整洁批量（原 T15）—— 只做**真风险**那几条，其余只在回报里点名
按风险从高到低，只做你能给出反证的：
- **审计文本被静默截断**：`format_text` 用 `char buffer[768]` 且忽略 `vsnprintf` 的返回值（`src/physics/bullet_physics_stepper.cpp:28-35`），而警告正文按设计有 600-700 字符；同类还有 `char message[360]`（`:1048`）与探针的 512/320/1024。**做成不截断**（动态长度），并给一条"超长正文不再被砍"的判据（红臂：把上限压小必须红）。
- **与代码矛盾的注释**：`bullet_physics_stepper.cpp:483-485`（说 deform-after-physics 骨跳过第一遍，`src/eval/skeleton_evaluator.cpp:313-317` 已不如此）、`src/physics/physics_profile.cpp:190-191`（截断碎片）、`src/bake/bake_operator.cpp:511-515`（重设内置已设的字段）。
- **未用/死代码**：`world_built()`（`:1013`）、探针死局部（`physics_probe_operator.cpp:975-976`、`:826`/`:847`、`:543-545`）、空 if/else-if 头（`:622-623`：mode-0 且质量>0 的刚体被**静默丢弃**——要么点名警告、要么删掉那个空头并写清为什么不可能是错误）。
- **三份重复的引擎数学**（`physics_feasibility.cpp:127-138`/`:56-74`/`:78-96` 对 `bullet_physics_stepper.cpp:53-59` 与 Bullet 的 `btMatrixToEulerXYZ`）：合并成一处**浮点等价**的实现（墙是判据）。
- 其余（`Unknown` 模式/形状的不可达分支、休眠阈值在 `disable_deactivation=true` 下是死的）：**只回报**，别删——删它们要另说。
**每一步都要墙绿**：截断那条会改警告正文（可能进探针 stdout / selftest stdout），先跑墙再提交。

### 3. S4 世界输入值对象与单一时间权威（原 T01）
症状：求值器自己算 dt（`1.0/(kTimelineFPS*substeps)`，`src/eval/skeleton_evaluator.cpp:514-516`），probe 走 `1/(profile.frame_rate*substeps)`（`src/physics/physics_driver.h:28`）；参数在 6 个入口用 5 种方式拼（bake `profile.substeps`、dump_bones 硬编码 1、GUI 硬编码 2、probe/eval_probe/export_abc 用 profile 默认；起始帧只有 bake 与 GUI 显式给）。
要求：一个 `ResolvedPhysicsInputs` 值对象（physic/dt 的唯一来源），各入口把"谁来解析"统一到它；**只**把 dt 的来源统一（射程：`frame_rate≠30` 的 profile，今天不存在、也不在墙里）。**不改 N 的默认值**（那是 T04/B）。
**唯一被允许改的已有测试模块**：`tests/test_78_physics_fences.py` 里那条"用 frame_rate=60 的 profile 走**生产路径**触发 `bad-step-seconds`"的用例 —— S4 之后这条警戒在生产路径上不可达（dt 恒由 profile 算），必须**重锚**成"该警戒现在只有注入缝一条红臂"、把理由写进用例、并在回报里点名。除此之外不许改已有模块。

### 4. S5(a) 失效由世界输入决定，不由帧号决定（原 T11）
症状：失效集是手写三件套 `cache_/frames_/world_frame_=-1`（`src/gui/timeline.cpp:1414-1419`），只从 `refresh_after_edit` 可达；stepper 只在 `frame <= last_frame` 时重建（`bullet_physics_stepper.cpp:1037-1056`）⇒ 对**同一帧号**换 profile/子步/动作/实例变换完全无感。
要求：重建由**世界输入**决定（同一帧号换输入**必须**重建）。判据放在 `tests/test_77_physics_invariants.py`。**注意**：这会增加重建次数，可能改到 GUI 探针的 `rewinds`/`evaluations` 计数 —— 相关模块（`test_15`、`test_62`、`test_65`）必须全绿，红了就停下回报。

## 明确不做（本票射程外，别做，只在回报里点名）

- **探针与烘焙的"同一个世界种子"（原 T10 的驱动收敛）**：会让 `physics_probe` 的产物随动作改变 ⇒ 与 A 类定义冲突。**押后为 B 类**（判官会另立票）。
- **bake 求值范围加 NaN 门**（会动产物）⇒ B 类。
- **探针 `--output` 的 schema/version 字段** ⇒ 已登记"不做"（`spec.md` 第 10 条）。

## 判官已经查清、不要重开的两件事

1. **`chain-hang.pmx` 的 `translation 4/5 out of range` 不是 S3/2 造成的**：判官用**修前那份历史 exe**（`.dsh/tmp/hang/bin/mmdm-pre-fix-9ea0933.exe`）与 `a9ed97f`、`18da2ac` 三个 exe 各跑一次 `physics_probe --model assets/fixtures/chain-hang.pmx --frames 3`，读数都是 `4/5（worst スプリング2 0.037359）`；`--corrupt_nan 1` 才把它推到 `5/5`（因此那条判据是可重放的红臂）。**没有行为变化，不用改。**
2. **S3/3（mode-2 漂移的见证者）改成"用今天已有的读数写一条'不许变坏'"**：位置那一半今天已经可读（`eval_probe` 的 `writeback` detail，`src/eval/eval_probe_operator.cpp:686-705`：mode-1 是判据、mode-2 只报不判），角度那一半已由 `tests/test_79_physics_long_range.py` 的长程围栏看着（预算 400/125 度）。所以**不要**给 `physics_probe` 加 `--motion`、不要动 JSON：在 `tests/test_77_physics_invariants.py` 里加一条 **mode-2 位置偏差"不许变坏"** 的判据（真资产 miku + `.dsh/tmp/bow.vmd`，读 `eval_probe` 已经打出来的那个数，阈值以 ADR-0023 的量级为锚：稳态最大 2.908 单位那一档），正控 + 真的会红的反证（预算类判据的红臂按 `test_79` 的先例：一次性实验 + 原始读数，或用阈值下调的负控）。

## 环境事实

- 构建：`cd D:/Koracan/source/cpp/mikumikudream/.dsh/wt/t01 && export MMDM_QT_ROOT="D:/Koracan/source/cpp/mikumikudream/.dsh/qt/6.11.2/msvc2022_64" && mise run build`
- 跑测试**必须用 pin 的解释器**：`C:/Users/korac/AppData/Local/Programs/Python/Python314/python.exe`（3.14.6）。用 mise 的 3.14.7 会让 30 条 pin/ABI/打包用例红（实测）。
- 字节墙（从主检出跑、指向你的 exe）：`python .scratch/physics-structure/bytewall/record.py --exe .dsh/wt/t01/build/mmdm.exe --check .scratch/physics-structure/bytewall/baseline-post-fix.txt --with-real --work .dsh/tmp/bytewall-t01`
- 收尾快档要 0 skip 得先有便携包：`cmd //c "tools\pack.bat" --build-only`（约 +34 s）。
- `tests/test_78_physics_fences.py` 锚了 `--inject_substep` 那几个取值的名字与顺序：**别改它们**。

## 验收

1. 每一步都有：墙绿（贴 `[CHECK]` 行）+ 该步的定向模块绿（贴 `[RESULT]`）。
2. 每条新判据都有正控 + 真的会红的反证（先红 → 修好 → 转绿，原始输出）。
3. 收尾：快档 `[RESULT]` 0 fail / 0 skip（先打便携包），并贴结果文件路径。
4. `git status --porcelain` 干净；改动都在边界内（重锚 `test_78` 那一处要在回报里逐条点名并写清理由）。

## Comments

- **四件里三件完成**：`a995e72`（S5(b) 只读状态查询不推进世界：`AppSession::physics()` 改读新的只读 `TimelineSession::frame_state()`，"这一帧推进过没有"跟着指纹记账）、`c89fd94`（S6 真风险那几条：新增 `src/physics/physics_text.h`，审计正文不再被定长栈数组静默截断——旧上限 768、今天最长正文 739 字符；三处与代码矛盾的注释改对；一处空 if 头删掉并写清理由）、`b8f8f79`（S4：`src/physics/physics_inputs.h` 的 `ResolvedPhysicsInputs` 是 dt 的唯一来源，六个入口先 resolve 一次；N 的默认值一个都没改）。
- **S5(a)（重建由世界输入决定）未做，理由成立**：今天三条失效路径在入口集合里都不可达 ⇒ 造不出会红的反证，按 test-disciplines 1.1 不交付（与 `end_frame` 那道非有限闸门同形）。下一轮二选一：一条专门的注入缝，或"说法 + 形状判据"。已登记在 `spec.md`。
- 判官独立复验：干净树按 `b8f8f79` 从零构建、墙 17/0、`test_77`(20)/`test_78`(38)/`test_15`(33)/`test_65`(27)/`test_62`(23)/`test_05_physics`(30) 全绿；**把求值器的 dt 改回自算 30fps 常量后 `test_78` 当场红在那条重锚的用例上**（37/1），还原后 38/38。
- 重锚了 `tests/test_78_physics_fences.py` 的 **2** 条断言（票面只点名一条；另一条 `test_a_duplicate_key_keeps_the_first_occurrence` 依赖同一条警戒当证据，不重锚必红）——判官认可，理由已写进用例。
- **收尾补一件**：mode-2 **位置**偏差的"不许变坏"围栏（读 `eval_probe` 已有的 writeback detail，纯加判据、不动 `src/`）—— 见 §"没有落地的"第 7 条。

