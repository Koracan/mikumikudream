# 03: 两节链的解析解与极向量，静置时零位移

**What to build:** 两节链走解析解，极向量决定那个平面；多节链仍走既有迭代解。求解入口多一个极向量输入，
让编译器替我们看着所有调用点。控制器在生成时捕获的位置即为静置，静置解出来与源姿态零位移。
目标不可达与直腿奇异各自有具名结果，不许报「收敛了但没到」。

**Blocked by:** 02

**Status:** resolved

- [x] 静置时残差 ≤ 1e-4 m，零位移那一格为真
- [x] 把控制器挪到可达范围内任意一点，末端位置与控制器位置的差 ≤ 1e-4 m（产品自报这个数）
- [x] 把极向量挪到另一侧，中间那一节的朝向跟着换（读数报出那根骨的局部旋转变了）
- [x] 目标不可达、直腿奇异各自有具名结果，与「收敛」分得开
- [x] 多节链（模型自带的那条 12 节链）仍走迭代解，既有判据一条不红

## Comments

分支 `c03/two-bone-pole`：`f5bee200`（eval）、`ec7d97e6`（tests）。

做了什么：

- 求解入口多一档极向量：`solve_internal_ik(skeleton, constraint, initial, pole, result)`，
  `struct IkPole { bool has; Vec3 position; }`（`src/eval/internal_ik.h`）。**没有默认值**，所以四个既有调用点
  都被编译器看着改过（`collapse_operator.cpp`、`fk_to_ik_operator.cpp`、`ik_graph_from_model_operator.cpp`、
  `internal_ik_operator.cpp`）。这一票里除 `internal_ik` 算子外都传 `IkPole{}`。
- 两节链的闭式解（`solve_two_bone`）：余弦定理定中间那一节的位置，平面由极向量定（相对链根的方向里垂直于
  链线的那一截）；没有极向量时平面取自初值里中间那一节的去向。判平面退化用的是 side 与链线之间的**角**
  （`|perp| <= 1e-6 * |side|`），不是垂足长度：垂足只剩浮点噪声时规范化会把噪声放大成一个方向。
- 静置：目标落在当前末端上（且没有极向量）时答案就是当前姿态，一个字都不动；逐位零位移由「转角小于
  `kAngleEpsilon` 时不动那一节」这条兜底，不是事后把结果换回初值。
- 结果多一格 `analytic`（头文件、JSON 的 `result.analytic`、日志行尾 `analytic=`）；解析解 `iterations_used = 0`。
- 具名失败：超出可达环 `[|上节-下节|, 上节+下节]` 报 `unreachable`；链共线、极向量落在链线上、或目标落在
  链根上（方向不存在）报 `singular_collinear`。闭式解报 `converged` 而残差超容限时改判 `stalled` 并写
  `internal_ik.stalled`，所以解析这条路上不存在「收敛了但没到」。
- `internal_ik` 算子加 `--pole <x,y,z>`（`ParamType::Numbers`，与 `--goal` 同分法：声明里 `ways=["execute"]`），
  日志多一行 `internal_ik.pole: source=explicit|none ... analytic=...`，JSON 多 `pole` 与 `result.analytic`。

在哪被判：`tests/test_240_two_bone_ik_with_a_pole.py`（13 条全绿）。直接跑模块的读数（样机
`assets/fixtures/arms-without-ik.pmx`，链 `左腕,左ひじ -> 左手首`，期望值来自 `inspect` 报的静止原点）：

- 静置 `residual=0 zero_displacement=true analytic=true`，22 根骨 `bit_identical` 全真；
  反证：目标挪开 (0.4,0.3,0.2) 之后 `moved=True zero_displacement=False residual=4.77e-07`。
- 可达：`goal=(2.551846,10.876539,-1.402462) end=` 同一格，`residual=9.61e-07`。
- 极向量两侧：`residual=2.38e-07 / 1.19e-07`，中间那一节的 `final_local_rotation` 相差 85.52 度，
  两侧肘点各在自己那一侧（`elbow·pole = 0.9946 / 0.9946`），两肘在链线两侧（点积 < 0）。
- `UNREACHABLE outcome=unreachable residual=0.5 zero_displacement=True`；
  `SINGULAR outcome=singular_collinear residual=1.12`；极向量落在链线上同样 `singular_collinear`。
- 多节链：三节手臂链 `iterations_used=8 analytic=False residual=7.15e-06`；
  miku `しっぽＩＫ` 那条 12 节链 `iterations_used=61 analytic=False residual=9.89e-06`（206 骨）。

先红后绿（同一个模块，两次注入，还原后重跑全绿）：

1. 两节链不走闭式解（`links.size() == 2` 临时改成 `== 3`）：7 条红。例如
   `AssertionError: False is not true : this chain has two links and no limit box, so it takes the closed form`、
   `moving the pole to the other side changed the elbow rotation by only 0.002727 deg: the pole is not what
   decides the plane`、`the elbow of pole a is not on the side of pole a (dot -0.509373533)`。
2. 极向量被丢掉（平面恒取初值里中间那一节的去向）：3 条红。例如
   `AssertionError: 'converged' != 'singular_collinear'`、
   `changed the elbow rotation by only 0.031894 deg`。

既有判据：只改了一条（`tests/test_30_internal_ik.py` 的 `test_goal_bone_uses_that_bones_world_position_as_the_goal`：
`iterations_used` 的期望值从 1 改成 0，并多读一格 `analytic=true`）。理由写在模块 docstring 里：那一格原来钉的是
「迭代解在目标已经重合时停第一轮」，现在同一条事实由 `analytic` 与 `LimitBoxTest` 那条（盒在 → 走迭代解、
`iterations_used` 仍 > 0）判，不是放宽。其余既有模块一条没动。

判不了什么：

- 与真实 MikuMikuDance 的 IK 同不同答（那条挂在既有的真值议题下）。
- 极向量控制器的拖拽、名字解析与画出来：本票只有执行入口上的一档坐标（票 04/07 的事）。
- 有盒子的两节链：它退回迭代解，所以「盒 + 极向量」这一组在本票里没有解（见旧账）。

给后面票的契约（04/07 接极向量用）：

- 入口：`solve_internal_ik(skeleton, constraint, initial, pole, result)`，`IkPole{has=true, position}`，
  `position` 是**世界坐标点**；名字到位置属于调用方（约束里只有 `pole_controller` 这个名字）。
- 闭式解生效条件：`links.size() == 2` **且**链上没有任何启用的限位盒；否则走既有迭代解，
  `analytic == false`，并且**极向量不被使用**。界面上要说「极向量起作用了」，读 `analytic` 这一格，别猜。
- outcome 名：`converged` / `unreachable`（超出可达环）/ `singular_collinear`（链共线、极向量给不出平面、
  目标落在链根）/ `stalled`（迭代解自停，或闭式解残差超容限）/ `invalid`（约束本身不合法）。
- 静置的语义：目标就在当前末端上且没有极向量时一根骨都不动；极向量在场时它会按极向量翻肘（目标没动也翻）。

旧账（不在这一票里修）：

- 两节链一旦启用限位盒就退回迭代解：闭式解不模拟盒，而 `clamped` / `clamp_radians` 这两格是既有判据在用的读数。
  要让盒与极向量在同一节链上同时生效，得先定盒对闭式解的语义（夹哪一节、夹完之后残差怎么算）。
- `collapse_operator.cpp` 那处现在传 `IkPole{}`；票 07 要把约束的 `pole_controller` 解析成位置再传进来。

整档快档（真跑一次）：`mise run test --no-build -j 7` -> `counts: cases=1708 passed=1708 failed=0
errored=0 skipped=0 unknown=0 => green`（229.4 s，HEAD=ec7d97e6，读数落在
`build/test-results/20261026T190852Z-fast-j7.txt`）。`--tier full` 与自检档不在这一票的射程里（票面禁止 full）。
