# 06: 控制器进得了行模型、点得中、拖得动、撤销得掉

**What to build:** 非骨控制器在结构视图里各占一行（独立的「控制器」组），在视口里以一族独立的标记形状画出来
（骨两档、控制器一档），拾取与画出来的是同一件事。g 与 r 落在控制器上时动的是它；一次拖拽一个事务，
落笔在回车、Esc 丢掉候选（沿用候选姿态那一套）。骨型控制器不镜像进控制器组——它仍然只是一行骨。

**Blocked by:** 04, 05

**Status:** resolved

- [x] 读数报出「控制器有几行、分别是谁」，与生成出来的数量一致
- [x] 视口里点控制器画出来的那一块，选中的就是它；点骨选中的是骨
- [x] 拖动控制器后末端残差 ≤ 1e-4 m（从视口这条路走一遍，与 03 是同一条读数）
- [x] 拖过之后回车落一个键，「这一帧由 IK 驱动」为真；Esc 丢掉候选，动作不变
- [x] 一次拖拽一次撤销，撤销之后姿态与键都回到拖之前
- [x] 骨型控制器在控制器组里不出现第二行

## Comments

### 做了什么

行模型：`RowKind::Controller`（"controller"）加一个独立的「控制器」组（组身份 `group:controller`，组标签
`controller`）。非骨控制器各占一行（`controller:<轨道下标>`，level 2，父是那个组），行名的唯一来源是
`locate_controller(...) == Controller`，所以名字同时是一根骨的那几条不进这一组（它仍然只是骨那一行）。
`row_model` 多一格 `controller_rows`，读数里每一行带自己的名字，于是"有几行、分别是谁"一次读完。
在结构视图里点那一行会选中那个控制器（`select_row` 的 `RowKind::Controller` 那一格），再敲一次回车就落键。

视口标记与拾取：`BoneMarkerShape` 多一档 `Diamond`（`kControllerMarkerShape`，转了 45 度的方），
`BoneOverlayFacts` 多一份 `controllers`（名字加世界位置）与 `diamonds` 计数、`selected_controller`。
画（`render_core.cpp` 的 `push_diamond_*`）与点（`selection.cpp` 的候选与 `marker_shape_of`）读的是同一处定义、
同一个半径（`kOuterRadiusLogicalPixels`），于是"画多大、画成什么样"与"点多大、点到什么"是同一个数。
控制器的世界位置只有一处算法：`eval/ik_apply.h` 的 `controller_world_position`（手势候选压过键）。
叠加层那一句读数在末尾追加了 `diamonds N, controller markers N, selected controller <名字|none>`（前面几格一字未动，
它前面那批判据按原样读这一行）。

求值期解算（决定一）：新文件 `src/eval/ik_apply.{h,cpp}`。`TimelineSession::run_the_ik_half(frame)` 在
每一次 `evaluator_->evaluate` / `republish_after_physics` 之后、蒙皮之前调用它；它只解
`source=kController` 且这一帧目标控制器有值（`read_controller_value(...).has_key`，或者手上握着这一帧的手势
候选值）的那几条约束，极向量由 `pole_controller` 解析，`ik_switch_on` 关掉的那一帧不解（而且只在这条链的末端
本来就是一根 IK 骨时才为那一份开关采样，合成的链不为它付一次整份动作的采样），解出来的链上骨世界变换写回这一帧
的姿态（`evaluator_->pose_for_the_ik_half()`）。模型自带的那条链一个字节没动：同一帧不许解两遍。

拖拽（决定二）：`g`/`r` 落在控制器上时，支点是它这一帧的世界位置，世界增量按它捕获在其中的父骨换算成
它自己的值（`gizmo_key_space` 那一处换算），链上的骨一个键都没有。候选姿态装法：`GestureOverride` 多一份
`GestureOverrideController`（名字加偏移加旋转）——`GestureOverrideBone` 装的是骨下标，控制器不在骨架里，
硬塞会把它变成一根影子骨；所以控制器的候选值不进求值器的 FK 通道，读它的是求值之后那一半（`ik_apply`）。
这条机制仍然成立，因为"手上那一份值"与"键上的那一份值"在 `ik_apply` 里走同一条读取路，拖动期间与落键之后
画出来的姿态逐字节相同（判据四读的就是这件事）。

回车：一次 `set_controller_value`（非骨写的是控制器自己那条轨道，撤销档 `EditDeltaKind::ControllerKeys`
直接复用）加一个 `EditGesture`，所以一次拖拽一次撤销。Esc：`cancel` 丢掉候选，`clear_gesture_override` 之后
这一帧回到键（没有键就是 FK）那一份。

### 判据在哪

新模块 `tests/test_243_controllers_are_grabbable.py`（17 例，全绿）：

1. 一、六 → `TheRowsSayWhichControllersThereAreTest`：生成前 `controller_rows=0`、生成后 4 行且名字正是
   `left_arm_ik / left_elbow_pole / right_arm_ik / right_elbow_pole`；正控是同一份工程里多一条非骨轨道（5 行）；
   反证是同一份工程里多一条名字是骨的轨道（仍然 4 行，`controller_value` 报 kind=bone / shadowed=true）。
   同一族还判了"从那一行选中控制器，再敲一次回车 → `ik_graph_driven_frames` 0 到 1"。
2. 二 → `TheMarkerThatIsPickedIsTheMarkerThatIsDrawnTest`：画出来的控制器标记数等于可点中的控制器候选数，
   两者的圆心、半径、形状一致；在控制器标记的圆心按下选中的是它（`bone=-1`），在骨标记的圆心按下选中的是那根骨，
   离圆心 `10.5` 像素按下什么都不选中；反证是注入 `$MMDM_OVERLAY_SKIP_CONTROLLERS=1`（画那一侧丢掉控制器，
   拾取那一侧不动）——判据红，红里点名"画了 0 个、点得到 4 个"。
3. 三 → `TheChainEndLandsOnTheControllerTest.test_the_drag_solves_the_chain_onto_the_controller`：视口那条路
   （`gizmo_dump` 推 pick/drag 的像素）自报 residual = 1.96605e-06 m，链末端到目标 4.7e-07 m，outcome converged。
4. 四 → `...test_the_return_keys_the_controller_and_this_frame_becomes_ik_driven`：`driven_frames` 0 到 1；
   落键之后姿态水印与拖动时的那一份逐字节相同（键复现的是拖动给的那张画）。
   反证：把 `driven_frames` 改成 0 的读数拷贝 → 判据红。
5. 五 → `...test_one_drag_is_one_undo_and_the_pose_comes_back`：一次撤销 1 个 delta、`driven_frames` 回 0、
   姿态水印回到拖之前那一份。反证：把 `apply_controller_key_restore` 改成空操作（临时）→ 判据红，红里点名
   "撤销之后这一帧仍由控制器键驱动"与两个水印。Esc 那一条 →
   `...test_the_escape_drops_the_candidate_and_the_action_stays`。
6. 六 → 见 1 的骨型那两条。

先红后绿的三份原始输出（都是临时改产品、跑完从副本还原，仓里的字节没动）：

- 拾取与画出来的不是同一件事：`$MMDM_OVERLAY_SKIP_CONTROLLERS=1` →
  `['0 controller marker(s) are drawn and 4 controller candidate(s) can be picked: what is painted and what is
  picked are not the same thing']`
- 拖完不落键：把回车那条控制器分支关掉 →
  `[FAIL] gizmo: the bone named by keypose 'left_arm_ik' is not in the model`（driven_frames 停在 0）
- 撤销不回到拖之前：把 `apply_controller_key_restore` 改成空操作 →
  `after the undo this frame is still driven by a controller key` 与
  `the pose after the undo is not the pose before the drag (a52f2fee... vs 1e400860...)`

一次真跑的整档快档（干净工作树，`-j 7`）：
`build/test-results/20261026T214514Z-fast-j7.txt`，`tier = fast, jobs = 7`，
`passed 1771, failed 0, errored 0, skipped 0, unknown 0`，runner 退出码 0。

### 判不了什么

- 菱形标记的像素没有判：那一层只在 gpu 渲染器里落笔，判像素要一次窗口模块的离屏帧（先例 test_220/221），
  本票判的是"画出来的那一份事实"与"点得中的那一份候选"是同一处定义、同一个数。
- 撤销之后"键回到拖之前"读的是 `driven_frames`（它就是「这一帧有没有那个控制器的键」）；键的字节住在工程
  文件里，视口这条路没有第二个出口。
- 折叠成 FK 是票 07 的；本票只判预览这一半真的把链解出来了。
- 会话读数里没有"选中的是哪个控制器"这一格（`state` 只有 selected_bone / selected_bones）；要加它得动
  `session_decls` 与 `session_state`，那是票 08 的地界，本票用"从那一行选中再回车能落键"间接判它。

### 越界与跨票

- `src/eval/skeleton_evaluator.h` 加了一个访问器 `pose_for_the_ik_half()`：会话要在"求值之后、蒙皮之前"
  写这一帧的姿态，而姿态住在求值器里，两者之间只能有这一格（票面把钩子放在 `src/session/timeline*.{h,cpp}`）。
- `src/eval/gesture_override.h` 加了 `GestureOverrideController`（见上，票面允许换一种装法并写清理由）。
- `src/session/app_session_edit.cpp` 的 `AppSession::keypose` 加了两行：没有选中骨时退回
  `gizmo_.selection().controller`，于是窗口里的回车在控制器上也落键（动作表 `app_session.cpp` 没有动）。
- `src/session/app_session_rows.cpp` 的 `select_row` 加了 `RowKind::Controller` 那一格（不加就会掉进
  "这是相机行"那句拒词里）：结构视图点一行控制器选中的是它自己。
- `src/session/gizmo.cpp` 的 `gizmo_op_syntax_text` 把两个新 op 写进帮助文本。
- 两个新 op：`cancel`（Esc）与 `controllers`（在这一次会话里按骨名与层级生成控制器，与菜单那一行同一个动作）。
  后者是因为磁盘上的动作装不下控制器轨道，而视口这条路（`gizmo_dump`）只能开一份模型加一份动作。
- 三个新文件：`src/eval/ik_apply.{h,cpp}`、`src/session/gizmo_session_controllers.cpp`（控制器那一半从
  `gizmo_session_ops.cpp` 里拆出来，它本来就快顶到 1500 行的上限）。
- `timeline.h` 碰过的三处（只加、不重排）：`#include "eval/ik_apply.h"`、公有
  `const IkApplyReadings &ik_half() const`、私有 `void run_the_ik_half(FrameIndex)` 与成员
  `IkApplyReadings ik_half_`；`timeline_gesture.cpp`（本轮那一半的实现）与 `timeline_world.cpp`（三个求值点各一行
  调用）。`undo.*` 一个字节没动（`ControllerKeys` 与 `apply_controller_key_restore` 直接复用）。
- 给票 07 的契约：求值之后那一半只解 `source=kController` 的约束，折叠要把两种来源都解；
  `ik_apply.h` 的 `controller_world_position` 是"控制器这一帧在哪"的唯一解（候选压过键），折叠不用它
  （折叠只看键）。
- 给票 08/09 的契约：控制器的选中项住在 `GizmoSelection::controller`（名字即身份），不在 `bones` 里；
  `GizmoOp::Kind` 多了 `Cancel` 与 `Controllers`；`GizmoOpResult` 多了 `controller / selected_controller /
  controller_markers / ik.*` 这几格（`ik` 里是 `ran / controller_sourced / solved / without_a_value /
  switched_off / residual / worst / driven_frames / graph_constraints / pose_sha256 / chains`）。
