# 35: 把「插入键的曲线继承」收成一份实现（右邻 → 左邻 → 默认）

**What to build:** 「新插入的键，它的 4 条插值曲线从哪来」这条规则今天有**两份实现**，收成一份。

**Status:** ready-for-agent

**Blocked by:** None（票 32 已并入 master）

**发现于**：票 32 交货时**主动登记**的残余重复（它按边界只许"搬 + include"、没有顺手合并）。
两个实现点：
* `src/eval/collapse_operator.cpp` 的 `write_link_key`（整段折叠时给链节骨插键）；
* `src/eval/motion_edit.cpp` 的 `fill_inserted_curves`（`motion_set_key` 插键时）。
两处都在实现同一条规则（取**右邻**的曲线，没有右邻取**左邻**，都没有用 MMD 默认 `20,20,107,107`），
而且**两处各有测试盯着** —— 所以它不是"坏掉的代码"，是**ADR-0010『一份实现』的一个缺口**。

**为什么值得单独一张票**：这条规则决定**导出的字节**。将来有人改默认曲线（或改"取哪一侧邻居"），
只改一处就会让"折叠出来的动作"与"编辑出来的动作"对同一个键写出**不同的曲线** ——
而那种漂移在**两边各自的测试里都是绿的**。这正是 ADR-0010 要防的形状。

## 要做的事
- [ ] 把这条规则提成一个**唯一**函数（放 `src/eval/vmd_draft.{h,cpp}` 或 `motion_edit.{h,cpp}` 里，
      由你判断哪个是它的家；**理由写进票面**）。
- [ ] `write_link_key` 与 `fill_inserted_curves` **都只调它**，两处都不再各写一遍。
- [ ] ★ **判据（要有牙）** ★：**改那个唯一函数里的一条规则**（例如把默认曲线换成别的值，或把"右邻优先"改成"左邻优先"）
      ⇒ **两个调用点的用例都必须红**（折叠那条 + 编辑那条）。这才是"一份实现"的证据：
      如果只有一边红，说明另一边还在自己算。
- [ ] **搬迁不许改行为**（与票 32 的 D1 同一把尺子）：`collapse` 的产物与拒绝文本**逐字节相同** ——
      tok.vmd 产物 `cmp` 源文件（228034，sha256 `7f3ccf050cb376c1917261d32bb003b282fb3b73f3488e857e8e681ede28a184`）；
      臂链产物 **331375 字节 / sha256 `ef16001155ae2dcf48ef0cc7ba237b5b21fadc40fe951df4b7b18f4c7c83b011` /
      自检 `4.82171754e-06` 与 `9.35337255e-07`**；腿链拒绝 rc=1、日志**逐字节相同**（4869 字节）、**不留产物**。
- [ ] **不许弄红**：全量（带 Qt）`Ran ≥934 + 你新增` / `OK` / `[SKIP-CENSUS] 0 条`；
      `test_10`（整段折叠）、`test_23`、`test_25`、`test_31`、`test_32_motion_edit` 全绿。

## 反证
1. 让两个调用点里的**一个**绕开那个唯一函数（自己再算一遍）⇒ 上面那条"两边都必须红"的判据**必须红**；
2. 让唯一函数把"右邻优先"写成"左邻优先"⇒ 折叠与编辑的**用例都必须红**（这是正控，证明它有牙）；
3. （可选）让新插入键的曲线取**自己**而不是邻居 ⇒ 也必须红。

## 边界
**拥有**：`src/eval/vmd_draft.{h,cpp}`、`src/eval/motion_edit.{h,cpp}`、`src/eval/collapse_operator.cpp`
（**只许把那条规则改成调用**，折叠的判据与日志一字不动）、`tests/test_35_*.py`（新）、
`tests/test_10_whole_motion_fold.py` 与 `tests/test_32_motion_edit.py`（**只许**加"两边都必须红"的判据）、
`.scratch/gui-motion-editing/issues/35-*.md`。
**不许碰**：`src/gui/**`（票 34 在改）、`src/operators/**`、`src/io/**`、`src/cli/**`、`src/core/**`、`src/bake/**`、
`cmake/**`、`tools/**`、`tests/run_all.py`、`tests/ground_truth.py`、别人的票面与用例、
**`assets/**`（一个字节都不许改）**、`docs/adr/**`、`docs/agents/**`、`AGENTS.md`。
