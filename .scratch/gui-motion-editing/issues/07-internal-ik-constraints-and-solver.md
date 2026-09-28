# 07: 内部 IK 约束的数据模型与求解器

**What to build:** 一套只活在工程内的 IK 约束——任何一条链都能被挂上目标与限位，初值可注入。

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [x] 约束包括：目标骨、有序链、逐节限位盒与限位开关、迭代数；结构按**任意链**设计（第一刀只做腿）
- [x] 求解器可被以**任意初值**调用，并**返回残差**（不是只返回姿势）
- [x] 模型自带的 IK 路径与内部约束路径分开，行为可分别断言
- [x] 失败模式可测：目标不可达（腿长 0.67 对目标 0.90）⇒ 残差恰好 0.230000；奇异共线（正下方 0.60）⇒ 恰好 0.070000
- [x] 限位盒只在解算里生效：FK 姿势落在盒外时可播放但不可达，这条被如实记录而不是静默改姿势

## Comments

**实现（分支 `impl/t07b-internal-ik-v2`，基线 = master @ ec568d0，已含票 01/04/05）**

交付物与票 07 的第一版相同（`src/eval/internal_ik.{h,cpp}`、`src/eval/internal_ik_operator.cpp`、
`tests/test_30_internal_ik.py`），但**限位盒的语义按 tech lead 的裁决 1 改成 (c)**：

* **盒是解算的约束，不是输入的合法性前提**：调用方注入的初值**逐位不被改写**；夹取只发生在**迭代里**
  （每节的总局部旋转，saba/MMD 的逐轴语义），夹取量逐节累加进 `clamp_radians` 并打进 JSON 与日志；
* 初值本来就在盒外 ⇒ **照实记录**（`internal_ik.initial_outside_limit` 警告 + `initial_outside_limit`
  字段 + 逐节标志）**但照样解** —— 不再是「拒绝解算」；
* 为什么必须这样：PMX 的膝限位典型是 `[-180,-0.5]` 度、**不含 0 度**，而**静置姿态的膝角就是 0 度**；
  旧语义 (a) 之下「每一份刚导入、还没摆过的模型」都零位移、拖不动（实测：直腿 + 该盒 + 可达目标
  ⇒ `moved=false outcome=initial_outside_limit residual=0.476340204`）。新语义下同一命令
  ⇒ `outcome=converged moved=true residual=9.41984399e-06`，解出来的膝角落在盒内、`clamped=true`。

票面点名的数字（改语义之后仍然成立，而且给盒/不给盒都成立）：
* 目标 0.90（> 链长 0.67）⇒ 零位移 + 残差 **0.230000019**（`%.6f` = 0.230000）；
* 目标 0.60 正下方 ⇒ 零位移 + 残差 **0.0699999928**（`%.6f` = 0.070000）；
  四条命令（每种目标 × 给盒/不给盒）的残差与整份姿势**逐位相同** —— 盒不参与这两条几何事实。

rc 语义（裁决 2）：不可达 / 共线奇异 / 停滞 = **有信息的结果** ⇒ rc=0；只有参数/骨架非法才 rc=1。
代价付清：JSON 的 `result` 带 `outcome` / `converged` / `zero_displacement` / `residual` /
`iterations_used` / `initial_outside_limit`，逐节带 `angle_*` / `clamped` / `clamp_*` /
`final_euler_degrees` / `final_local_rotation`（票 09 写回 FK 要用）。

world 侧（票 05 之后要钉的一件事）：内部 IK 不吃 `BonePose`，它的输入是**调用方注入的世界姿态**；
本算子用 `Bone::origin` + 局部旋转建出它（模型空间），在**单实例、实例变换为单位变换**时与求值器的
`BonePose::world` 同一侧 —— 这条用 dump_bones 的逐骨世界矩阵直接对账（位置 2.2e-08、四元数分量
9.7e-08；角度那条不做判据：`acos` 会把末位误差放大成 sqrt(2δ)）。

反证（先红 → 改回 → 绿，报告里有原始输出）：
① 解算前把初始欧拉角夹进盒内 ⇒ ⑧ 条用例红，日志里 `initial_euler=-0.500000`（调用方的 +20 被改掉），
  连「目标 0.90 + 盒」的 0.23 都塌成 0.230006367；
② 把「初值在盒外」的记账吞掉 ⇒ 4 条用例红（守「事实要被记录」）。
