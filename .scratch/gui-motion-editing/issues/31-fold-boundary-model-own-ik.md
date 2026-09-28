# 31: 折叠的正确性边界 —— 模型自带的 IK 把影响链**之外的骨**转起来时，纯 FK 产物复现不出源姿态

**What to build:** 把「整段折叠成纯 FK」的**前置条件**变成**点名说出来的拒绝**（或按结论把折叠范围放宽），
不许让它以"自检数字"的形式留成一条难懂的失败。

**Status:** ready-for-agent

**Blocked by:** None

**发现于**：票 25。**以前不可达**（真资产在 collapse 的基线那一步就被拒），票 25 让真采集
（`tok.vmd`）能整段进塌陷之后，这一条第一次露出来。

## 现象（原始证据）

用**腿链**（`--chain 左足,左ひざ --end 左足首`）在 hutao（250 骨）+ `.dsh/ground/tok.vmd` 上跑 collapse：

```
collapse 的**自检**拒绝：max_position_error = 0.875 MMD 单位 / rotation 0.574 rad
全部落在：左足首 / 左つま先 / 左足首D / 左足先EX
```

臂链（`左腕,左ひじ / end 左手首`）没有这条 —— **hutao 没有手臂 IK**。

## 机理（票 25 给出的解释，判据本身没放宽）

hutao 自带的 `左つま先ＩＫ` 会旋转**我们这条链之外**的骨；而整段折叠只写我们链上的**链节骨**，
于是消费者重放纯 FK 产物时**复现不出源姿态**。

⇒ **折叠正确性的前提是**：「与影响集相交的**模型自带 IK** 的关节集 ⊆ 我们的链节集」。

## 要做的事

- [ ] 先**说清**：把这条前提写成代码里的**可判定条件**（哪些骨会被模型自带 IK 转到、是否 ⊆ 链节集），
      并在不满足时给出**点名的拒绝**：哪几个 IK 骨、各自转到哪些链外的骨、为什么折叠复现不出源姿态、
      以及**用户能怎么办**（换链 / 把那些骨并进链 / 明确接受差异）。
      **现在只有一个数字（0.875 / 0.574）**，那不足以让人知道该怎么做 —— 这是本票的核心。
- [ ] 然后**裁决级的选择**（两条都做，或选一条并说明）：
      (a) **点名拒绝**（保守、诚实；推荐作为最低要求）；
      (b) **放宽折叠范围**（把那些 IK 的链节并进折叠、或对它们做同样的接管处理）——
          这会让产物体积变大，且要重新论证"纯 FK 等价"，属于产品决定，**先报我**再动手。
- [ ] **不许**把判据放宽（折叠的自检阈值、collapse 的基线检查都不许动）。
- [ ] **反证**：把 (a) 的条件判定去掉 ⇒ 那条用例必须红；把 (b)（若做了）的范围改回窄的 ⇒ 也必须红。
      先红 → 还原 → 绿，三次原始输出。⚠️ 源码级反证记得 `touch` 再重建。
- [ ] 真资产那条腿链路径要能从命令行走到（像票 25 那样给命令与 rc）；`tok.vmd` / hutao 走 `tests/ground_truth.py` 定位。
- [ ] 不许弄红：全量（带 Qt）`Ran ≥816 + 你新增` / `OK` / `[SKIP-CENSUS] 0 条`；
      `test_25_interleaved_tracks.py`、`test_08b_*`、`test_10_whole_motion_fold.py`、`test_23_vmd_key_order.py` 全绿。

## 边界

- **拥有**：`src/eval/collapse_operator.cpp`、`src/eval/internal_ik.*`（若判定条件要用它的图）、
  `tests/**`（优先新建）、`.scratch/gui-motion-editing/issues/31-*.md`。
- **不许碰**：`src/io/**`（票 23/25 刚交付）、`src/cli/**`、`src/operators/**`、`src/bake/**`、
  `src/physics/**`、`src/report/**`、`src/gui/**`、`src/core/scene.h`、
  `src/eval/` 里上面没列的文件、`cmake/**`、顶层 `CMakeLists.txt`、`tools/**`、`scripts/**`、
  `assets/**`（**一个字节都不许改**）、`profiles/**`、`docs/adr/**`、`docs/agents/**`、`AGENTS.md`、
  `tests/run_all.py`、`tests/test_run_all_stale_guard.py`、`tests/ground_truth.py`、`tests/oracle_common.py`、
  `THIRD_PARTY_NOTICES`、`licenses/**`、别人的票面。

## 为什么不能烂在票 25 里

票 25 的交付是"交错轨道能逐字节往返"，它把这条**顺手**抓出来了 —— 但它**不是**票 25 的主题，
而且它是 **`collapse`（ADR-0004/0010 那条主线功能）的正确性边界**：用户拿真实模型 + 真实动作
做整段折叠时会撞上它，而现在的反馈只有一个数字。这类边界要么被**说清楚**，要么被**修掉**，
不能以"自检失败"的形式留在那里。
