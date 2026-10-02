# 05 mode-2（物理演算 + ボーン位置合わせ）的刚体没有位置对齐，髪/ネクタイ 的角限位守不住

Status: ready-for-agent
Type: task
Blocked by: —

## 事实（票 03 第二轮 + tech lead 独立复现，都在修好的二进制上）

- 真资产 + `.dsh/lamb/lamb-long.vmd` 0..120 帧，判**含 mode-2 刚体的 35 个关节**的角限位盒：
  **354/4235 个样本越界**（余量 15 度），最坏 **75.053 度 @ `左髪４`（刚体 `左髪３` → `左髪４`，模式 (2,2)）第 92 帧**；
  资产给的盒是 `[-80, -5, -80] .. [80, 10, 80]` 度，实测相对旋转 `(44.46, 85.05, 52.94)` 度 ——
  **扭转轴（Y）稳定在 80~85 度**，而那个轴只允许 −5..+10 度。修前同一条是 178.344 度（所以这不是回归，是修复后仍然存在的问题）。
- tech lead 用与欧拉分解无关的量独立确认：两体的相对旋转角，lamb 起始最差 **107 度 @ `左髪４`**（左髪６ 93.9、左髪７ 83.9）；
  **等价静置起始**的对照最坏只有 **28.4 度**，且 `左髪４` 不在前列。
- 同一口径在已知好的那一跑上是 5.464 度，余量 15 度 = 它的 2.7 倍；换成起始帧当零点也是 94.647 度（一样红）。

## 候根因（票 03 提出，**未验**；tech lead 读代码后认为方向对）

`src/physics/bullet_physics_stepper.cpp` 的 `build_body` 里：

    const bool kinematic = rb.mode == RigidBodyMode::FollowBone || rb.mode == RigidBodyMode::Unknown;

于是 **mode 2 的刚体是普通动力学体**。而 MMD/saba 的 mode 2 是「物理演算 + ボーン位置合わせ」：
刚体是动力学体，但**位置**每帧帖回该骨求值发布的位置（saba 的 `DynamicAndBoneMergeMotionState`，
就是 `btGlobal[3] = global[3]`），**旋转**仍由物理决定。本实现里：

- `end_frame` 对 mode 2 只写 `channel.bones[bone].rotation`，**不写 position**（骨保住 FK 位置）；
- 而刚体自己的位置**没有任何东西把它拉回骨**——所以刚体与骨逐帧分道扬镳，关节（作用在刚体上）
  与看得见的骨不再对应，角动量与重力在这些关节上累积。

仓里没有那种 motion state（只有 `end_frame` 附近一句注释点名了 `DynamicAndBoneMergeMotionState`）。
**这条是候选，不是结论**：本票要先用测量把它证实或推翻，再决定改哪里。

## 边界

- 允许改 `src/physics/**`、`src/eval/**`、`src/core/**`、`profiles/**`（后者只在不改既有 profile 数值的前提下）。
- **不许**改 `tests/**`、`assets/fixtures/**`、`src/fixtures/**`、`tools/**`、`.scratch/**`。
- 判据（`tests/test_73_mode2_angular_guard.py`）住在 `impl/physics-collapse-guard` 的**第二个 commit** 上，
  由另一条分支拥有；你可以**只读**地把它取到工作树里跑，但**不许**提交它。

## 验收

1. **先证实或推翻候根因**：给出「改哪一处 ⇒ 哪个数从多少变到多少」的测量。
2. `tests/test_73_mode2_angular_guard.py`（真资产 + lamb 0..120，35 个 mode-2 关节的角限位盒，余量 15 度）
   在**修好的二进制上红、在你的修复上绿**；贴出两次原始输出。
3. 对照臂：等价静置起始那一跑不许变坏（现在的上限是 5.464 度）。
4. **不许把另外那些逐位承诺弄坏**：`physics_probe --model .dsh/tda/miku.pmx --frames 240 --bones 0` 的 sha256
   目前是 `06cb9135bc0a795f164e9cd48978f83f50fe492ce52dae8d1f175ec417ce7cf4`；6 个 `--synthetic` 场景与
   `physics_selftest` 也各有摘要。凡是会变的，逐条点名「变了、为什么必须变、是不是有判据钉住它」。
   （注意：本票的修复**极可能**会改掉「姿态通道 + 物理开」的产物，甚至改掉 `physics_probe`；
   如果改到了，把每一条都摊开说，别用 `--allow-stale-binary` 之类糊。）
5. ADR：本票会改变 mode 2 的语义。如果它与现有 ADR 或 `CONTEXT.md` 的词条冲突，**先报上来**再动，
   不要顺手改文档。

## 交付

在自己的验收绿了之后提交（分支与 sha 回报），并列出你没做干净的地方。

## Comments

### 2026-10-02 验收判据的位置

本票的验收判据 = `tests/test_73_mode2_angular_guard.py`，住在分支 `impl/physics-collapse-guard` 的
**第二个 commit `ddc8653`** 上（在可合并的 `930e4c9` 之上）。它**没有并入 master**，因为它在
修好关节 frame 的引擎上仍然是红的，而 master 的基线是 0 失败。

今天（修好的引擎）的红：真资产 + lamb-long 0..120，判 35 个含 mode-2 的关节，**354/4235 个样本越界**
（余量 15 度），最坏 **75.053 度 @`左髪４`（刚体 左髪３ → 左髪４）第 92 帧**，
实测相对旋转 (44.46, 85.05, 52.94) 度，而资产给的盒是 `[-80,-5,-80]..[80,10,80]` 度
（**扭转轴只许 −5..+10**）。控制臂（起点 = 静置）5.580 度；修前同一条是 178.344 度。

判据的 ownership 仍属那条分支的 agent；修的另一条分支（`impl/mode2-bone-alignment`）可以**只读**地把它
取来跑，但不许提交它。

### 为什么这条判据没有 `.dsh/`-free 的那条路

样机 `chain-pinned` 里没有 mode-2 的刚体；要给 B 一条不依赖 `.dsh/` 的路就必须先改样机
（`assets/fixtures/**` 会跟着变）。这是本票的取舍，记在这里而不是悄悄带过。
