# 03: 起始帧语义与 H2 判定窗

**What to build:** 让物理从「起始帧的动画姿态 + 零速度」开始、且起始帧内不推进物理；让 H2 只在稳态窗上判定。

**Blocked by:** None (can start immediately)

**Status:** done

- [x] Profile 里有显式的起始帧概念；刚体初值取自该帧动画姿态所驱动的骨骼位置，线速度与角速度为零（ADR-0009）
- [x] 起始帧内不推进物理：该帧的输出逐位等于该帧的 FK 姿态
- [x] 会失败的断言先红一次（现有行为是「刚体摆在建模姿态 + 起始帧内跑 2 个子步」），然后随实现转绿
- [x] 受影响的 golden 产物一次性更新并记账
- [x] H2 只在稳态窗上判定，报告里写明「帧 0 的绝对量不可比」
- [x] bake 的 manifest 记录起始帧

## Comments

**分支** `impl/t03-start-frame`（worktree `.dsh/wt/t03`，基线 master `211b0d4`）
**提交** `f1714a2715a5dfe2389e301b432428472322bd37`（实现 + 测试 + golden 记账；本文件的注释由紧随其后的一次提交补上）

### 1. 现状核实（票面前提，用**改造前**的二进制 `build/mmdm-before.exe` 跑出来的）

原始输出：`build/logs/evidence-before.txt`。三点都成立：

* **起始帧内跑 N 个子步**：`physics_probe --model single-body-drop.pmx --frames 1 --start 0|10` 的 `run` 段都是
  `{"start_frame":0|10,"frames":1,"substeps":2,"steps":2,...}` —— 只求值一帧、却跑了 2 个子步。
* **刚体摆在建模姿态**：同一个探针的 `initial_position` 在 `--start 0` 与 `--start 10` 下**逐位相同**
  （`地面 [0,-0.1,0]`、`落下物 [0,1,0]`），而 FK 姿态在这 10 帧里已经随动画走掉了 `0.23333549`。
  也就是说初值既不是该帧的姿态、也与"从哪一帧开始"无关 —— 它读的是**静置**（`Bone::origin`）。
* **起始帧的输出 ≠ FK 姿态**：`dump_bones --start 10 --end 10` 的 `落下物` y 在 FK 侧是 `1.23333549`、
  在物理侧（`--profile stable --substeps 2`）是 `0.918370008`，差 `0.31496548`
  （= 动画走掉的 0.23333549 + 一帧的两子步自由落体 0.08163011）。

### 2. 改了什么（文件清单）

* `src/eval/skeleton_evaluator.{h,cpp}`：`start_frame`（运行期上下文，注释点名 ADR-0009；`set_start_frame()` 显式设置，
  没显式设置时取"本次求值的第一帧"，求值到更小帧时跟着下调）；`evaluate()` 在起始帧上**一次 substep 都不调**。
* `src/physics/bullet_physics_stepper.cpp`、`src/physics/physics_stepper_impl.h`：建世界时把**所有**刚体摆到
  `bone_pose(起始帧动画姿态) * offset`（与模式 0 每帧的摆位**同一个公式**；没有姿态通道时退回实例变换 ∘ 建模摆放）；
  刚体建好后**显式清零**线/角速度并把读数写进刚体报告；本帧一个子步都没跑时 `end_frame` **不回写**姿态通道
  （起始帧因此逐位等于 FK 姿态）；新增 `last_frame_advanced()`。
* `src/physics/physics_driver.h`、`src/physics/physics_probe_operator.cpp`：自检路径用同一条语义
  （`skip_start_frame`、`start_frame_substeps_skipped`、`start_frame_advanced`；刚体报告多两个初速度字段；
  `--start` 帮助改写）。
* `src/report/manifest.{h,cpp}`、`src/bake/bake_operator.cpp`、`src/report/report_operator.cpp`：
  `manifest.physics.start_frame`（**可选**字段：只有认识这个概念的写入方写它，不写时 JSON 里不出现）；
  bake 的 `--start` 帮助写明新语义与"交付帧比 MMD 渲染路径少一步物理"这条代价；`report --manifest` 把起始帧
  与代价一起打出来。
* `src/report/h2.{h,cpp}`、`scripts/h2_compare.py`：H2 稳态窗（默认 `len(frames)//segments` = 丢 10 帧，
  `--window N` 覆盖、`--window 0` = 不丢暂态）、`h2.json` 的可选 `window` 段、报告里恒有
  「帧 0 的绝对量不可比」这句话（`h2.frame_zero_note` + `[INFO] H2 window: …`，**执行与否都在**）。
* `tests/test_03_start_frame_semantics.py`（11 例，新）、`tests/test_03_h2_window.py`（10 例，新）。
* golden 记账：`assets/oracle/synthetic/control-results.json`（第 4 代）、`assets/oracle/README.md`（表 A′ / 表 B / 记账段 / t09a4）。
* 受影响而重锚的既有测试：`test_05_profile.py`、`test_06_bake.py`、`test_07_export_abc.py`、`test_08_e2e.py`、
  `test_08_h1.py`、`test_09_oracle.py`、`test_cli_operator_help.py`（每一处都写了"为什么变、新数是多少"）。

### 3. 验收（命令 + 原始输出）

1. `cmd //c "tools\test.bat"` ⇒ `Ran 560 tests in 102.848s` / `OK (skipped=5)`（基线 539 ⇒ +21 例；skip 仍是 5）。
   全文：`build/logs/test-3.log`。
2. **先红**（改造前的二进制，`--mmdm build/mmdm-before.exe --allow-stale-binary`）⇒
   `Ran 11 tests / FAILED (failures=8)`：起始帧输出 `0.31496548199999996 != 0.0`（3 条）、
   零速度 `[0, -3.26501751, 0] != [0.0, 0.0, 0.0]` + `start_frame_substeps_skipped`/`initial_linear_velocity` 字段缺席、
   初值 `0.505374427 != 0.08163011`、manifest `start_frame` 缺席。全文：`build/logs/red-before-start-frame.log`。
3. **后绿** ⇒ `Ran 11 tests / OK`。全文：`build/logs/green-after-start-frame.log`；H2 窗那条模块 `Ran 10 tests / OK`。
4. **golden 记账**：8 个 `.jsonl` **一字节没变**（`chain-hang.dump_bones.jsonl` 仍是 `c927da2f…`，它是 FK 轨迹、
   物理语义碰不到它 ⇒ `BASELINE_SHA256` 不变）；变的是判定那一侧 —— `control-results.json` 由 `45119054…` 变成
   `a4cbe138d159ac3ac009bb23c07621c5acf37ad5ddfed79f1bef220fe25b6c51`（第 4 代），`assets/oracle/README.md` 里
   老的行一行未删、新增表 A′ 与表 B 的新行、并把"哪一代动了、哪一代没动"写成一段账。
5. **H2 窗**（同一个输入：真 FK dump 当 ours，`assets/oracle/synthetic/chain-hang.dump_bones.jsonl`）：
   默认窗（丢 10 帧）⇒ amplitude 1.10976 PASS / tau 10.9203 s 比值 0.188904 FAIL / 主频 1.6 **PASS**
   （2 PASS / 1 FAIL）；`--window 0` ⇒ amplitude 1.07912 PASS / tau **不可测**（b = 0.0916976 ≥ 0）FAIL /
   主频 2.125 FAIL（1 PASS / 2 FAIL）。总体结论都是 FAIL。报告里的原句：
   `frame_zero_note = 帧 0 的绝对量不可比：我们的起始帧按 ADR-0009 是作者写下的姿态 + 零速度，而 oracle 侧
   （MMD 预览态）的帧 0 是采集历史量（速度/位置取决于用户从哪里开始拖），所以 H2 只在稳态窗上判定（丢掉的帧数见 window）。`
   全文：`build/logs/evidence-h2-window.txt`。
6. **反证：起始帧内推进 N 个子步** ⇒ 6 条红（起始帧输出差 `0.08163011`、零速度 `[0,-3.26501751,0]`、
   `skipped 0 != 2`）。全文：`build/logs/red-reverse-2.log`；改回 ⇒ 绿：`build/logs/green-restore-1.log`。
7. **反证：初值从「该帧动画姿态」改回「建模姿态」** ⇒ 恰好 1 条红：`FK(10)-phys(11) = 0.31496548 != 0.08163011`
   （多出来的 0.23333537 正是"这根骨在这 10 帧里随动画走掉的位移"）。全文：`build/logs/red-reverse-3.log`；
   改回 ⇒ 绿（同 6 的 green 日志）。
8. `git status --short` 干净、`git diff --numstat`（相对 master）见报告。


### 3b. 额外证据（不在票面要求里）：**真实 MMD oracle + 物理轨迹**的 H2 首跑

仓库内有一份真实 MMD 采集的真值（`assets/oracle/single-joint-pendulum/oracle.jsonl`，0..40，4 骨，
MMDBridge + MMD v9.32）。把**物理轨迹**（`bake --ground-truth`，`--profile stable --substeps 2`，0..40）
当 ours 去对它，两种窗口口径：

    "$P" scripts/h2_compare.py --ours build/tmp/real-h2/gt.jsonl \
         --oracle assets/oracle/single-joint-pendulum/oracle.jsonl --bone 棒 --axis y --json h2.json

* 默认窗（丢 6 帧，判定 6..40）：amplitude 0.949098 PASS / `dominant_frequency` **0.820312 vs 0.820312**
  （比值 **1.000000**，同一个 FFT bin）PASS / _oracle 侧_ tau 不可测（包络不衰减，斜率 b = 0.342252 ≥ 0）FAIL；
* `--window 0`（不丢暂态）：amplitude 0.917747 PASS / 主频同样 1.000000 PASS / _oracle 侧_ tau 不可测
  （b = 0.469175 ≥ 0）FAIL。

两点值得记下来（都**不由本票裁决**）：① 这是第一次拿**物理轨迹对真实 MMD 数据**跑 H2，主频与真值
逐位落在同一个 bin、振幅差 5%；② H2 这次 FAIL 在 **oracle 侧**（MMD 预览态的包络在这 41 帧里不衰减），
不是我们这一侧 —— tau 判据的宽容差/窗口长度对真实数据是否合适，属于票 09 的口径问题。

### 4. 设计上的两个判断（请裁决）

* **起始帧字段落在求值器（运行期上下文），不在 `profiles/*.json`**：profile 是参数集（`profiles/README.md` 冻结、
  每个字段都必须出现、改动要连同 manifest 一起记），而起始帧随调用方的 `--start` 变。ticket 允许"或它等价的
  运行期上下文"，我取的是后者；字段名就是 `start_frame`。若要求写进 profile 文件，请回一句。
* **`--start` 的帮助文本现在 bake 与 dump_bones 不同**：bake 补上了 ADR-0009 那一段，dump_bones（`src/eval/dump_bones_operator.cpp`）
  不在本票的拥有清单里，没有同步。它那句仍然为真、只是不完整（没说"起始帧内不推进物理"）。
  `tests/test_cli_operator_help.py` 因此从"两处逐字相同"改成"各钉各的"，并留了注释。要不要派一张票统一，请裁决。
