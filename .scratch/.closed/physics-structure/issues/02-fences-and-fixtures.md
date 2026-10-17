# T02 围栏与样机（合并 4 项）

**分类：** A（不改任何产物字节；新增样机属输入面）
**档位：** 必须做
**合并了什么：** 原 T06 引擎映射与拒绝路径、T07 守卫与校验（含 preroll 实用上限）、T08 的长程稀疏判据、T22 缺失资产策略统一。
**合并的理由：** 四项全在测试侧、全都要读同一份实现、验收标准统一（每条新判据都要有一条会红的红臂）。

## 文件所有权

**归本票**：`tests/**`、`assets/fixtures/**`、`src/fixtures/fixture_specs.cpp`、`assets/fixtures/manifest.json`、`assets/fixtures/README.md`。
**唯一例外**：`--preroll` 的实用上限那一行在 `src/physics/physics_profile.cpp:463-473`。**若 T01 已经做了这一行，本票就不碰**；否则它是本票唯一一处 `src/physics` 编辑。
**不碰**：`src/physics/` 的其它文件、`CONTEXT.md`、`docs/adr/`。

## 逐项：症状与证据

### 引擎映射与拒绝路径（原 T06）
- PMX 关节类型 1/3/4 的映射（`src/physics/bullet_physics_stepper.cpp:915-929` 6DOF、`:941-955` cone-twist、`:956-969` slider）在 tests 里 **0 命中**；只有类型 0/2/5 被断言（`tests/test_05_physics.py:201-218`）。`collision-pair.pmx` / `collision-pair.b.pmx` 的字节里**已经有** 6DOF/slider 与 cone-twist（`src/fixtures/fixture_specs.cpp:910-935`）。
- 类型字节不可用时的回退（`:874-886`）与"字节与语义不符"的警告（`:861-868`）没有样机覆盖。
- 形状校验与跳过：sphere 半径<=0（`:543-548`）、box 负（`:553-559`）、capsule（`:575-581`）、unknown（`:584-588`）、退化盒（`:563-568`）——capsule/unknown 在 tests 里 0 命中，capsule 成功分支只经 `pendulum-tilt`/`pendulum-free` 可达而**没有任何物理测试加载它们**。
- 碰撞组 >15（`:683-688`）与 `collision_mask==0`（`:690-695`）：0 命中。
- 宿主骨越界（`:596-603`、`:1117-1119`）无判据；质量<=0（`:623-628`）只有一条子串断言。
- **交换任何两条映射，今天没有任何东西会红。**

### 守卫与校验（原 T07）
- `substep()` 三个守卫 0 命中：坏 step_seconds（`bullet_physics_stepper.cpp:1081-1088`）、坏子步范围（`:1073-1079`）、未 begin_frame（`:1066-1071`）。
- profile 四个校验分支无判据：空的 allowed_substeps（`src/physics/physics_profile.cpp:205-207`）、默认子步不在允许集合（`:213-221`）、additional_damping factor 越界（`:222-224`）、负 threshold_sqr（`:225-234`）。
- 探针自己的 `--corrupt_rest` 红路（`src/physics/physics_probe_operator.cpp:504-507`、`:597-609`、`:776-786`）只有 `eval_probe` 那一份被走。
- `--sample_every` / `--bones 0` 的输出形状从未被断言（`:489-497`、`:657`、`:669`）。
- `src/physics/json_value.cpp` 没有直接判据。
- `--preroll` 接受每段 1e9 步、只有溢出守卫（`physics_profile.cpp:463-473`）——唯一能挂住 CI 的旋钮没有实用上限。

### 长程稀疏判据（原 T08 后半）
- 真资产自动化只覆盖 **0..120**（`tests/test_73_mode2_angular_guard.py`、`tests/test_76_physics_hang.py`）；`.dsh/lamb/lamb-long.vmd` 有 **15037 帧**，而 H3 观察的范围是 **0..3000**，这一段今天**没有任何自动化**。
- 口径沿用现成的：越界样本数 + 最坏值（`tests/test_72_joint_limit_guard.py:75`、`tests/test_73_mode2_angular_guard.py:91`），再加一条**时间上限**（"跑 3000 帧不许超过 N 秒"本身是该被守住的不变量）。

### 缺失资产策略（原 T22）
- `test_76` 的真资产臂在**两份都缺**时 skip（`tests/test_76_physics_hang.py:444-470`，理由里给出全部候选与取回命令），显式覆写缺失或 sha256 不符时**报红**。
- 其余模块在资产缺失时**直接红**（`tests/ground_truth.py:209-211` 的 `RequiredAssetMissing`）⇒ 快档"0 skip 基线"到底成不成立，取决于模块当时选了哪种语义。

## 不变量与主人

| 不变量 | 产生者 | 判据（红臂） | 说法 |
|---|---|---|---|
| 每条映射/跳过路径都被点名 | `build_body`/`build_joint` | 交换两条映射必须红；坏形状/坏组/坏掩码各有样机 | 各条 warn 文本 |
| 每个守卫都有一条红臂 | 各守卫函数 | 逐条注入非法输入 | 已有 warn 文本 |
| 每个可被误用的旋钮都有实用上限 | `physics_profile.cpp` | preroll 上限判据 | 已有校验文本 |
| 长程不许缓慢变坏 | 物理本身 | 每 30 帧采样 + 余量口径 + 时间上限 | T03 的 H3 观察段 |
| 缺失资产只有一种语义 | `tests/ground_truth.py` | 用环境变量模拟缺失，七个模块同一结论 | `docs/agents/test-disciplines.md` |

## 验收

1. 每条新判据都有一条**真的会红**的红臂（判官自己验）。
2. 墙 `--check` 全绿（证明新增样机与判据没有误伤产物）。
3. `mise run test --tier full` 0 fail / 0 skip。

## Comments

- **交付完成并通过判官复验**：`b289ef6`（`test_78` 围栏、fixture_bytes 只增）、`5fb8058`（`--preroll` 实用上限 100000 步 + 两条臂）、`6277147`（`test_79` 长程稀疏围栏）、`cf9fb49`（缺失资产策略统一）、`970c6af` `4f68e77` `2866d6c` `0c55123`（三条注入红臂与两处文案），merge `19be200`。
- 判官独立复验：干净树从零构建、墙 17/0、`test_78`(38)/`test_79`(4)/`test_80`(7)/`test_75`(19)/`test_76`(13) 全绿 0 skip；**`test_76` 那处 skip→红 由判官在仓库外的干净克隆里重做**（改动前 `OK (skipped=1)`，改动后 `RequiredAssetMissing` 带全部候选与取回入口）；`assets/fixtures/**` 与 `fixture_specs.cpp` 一个字节未动（`git diff --name-only` 空）。
- **没有新增样机**是执行者按"更低风险"改的做法（坏输入全部走已提交样机的字节补丁副本，点名用了哪一份、打了什么补丁），判官批准。
- 成本如实记：`test_79` 单跑 39–43 s、8 并发下 64 s；`test_80` 约 32 s（其中约 20 s 是"不设覆写必须真跑绿"的控制臂）。按 spec 的"登记不做"第 1 条**留在快档**。
- `test_78` 里 2 条依赖 `bad-step-seconds` 生产路径的用例，已在 T01b 的 S4 里**重锚**（理由写进用例）。

