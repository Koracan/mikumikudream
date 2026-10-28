# 04: 一次拖动动全部选中的骨，回车写整组

**What to build:** 选择成为"写的目标"。一次拖拽对**全部**选中的骨生效：平移是同一个世界增量，每根各按自己的父骨换算成键空间的数；旋转是同一世界轴上的同一个角，每根绕**自己**的关节转。回车把选中的那一组整体写成键——在候选里的用候选取值，不在候选里的按这一帧求值出的姿态写——一次事务、一条撤销项。三种情形**整条**拒绝并点名，绝不半写：一根骨都没选中、组里夹着物理骨骼、IK 链头被旋转手势写键。状态行点名这一次动了几根。

**Blocked by:** 01, 02, 03

**Status:** resolved

- [x] 选中三根骨拖一次：三根都动，方向与手柄一致（模型转 180° 时也一致），三根键里的数各不相同（各自的父骨换算不同）
- [x] 旋转：每根绕自己的关节，没有整体绕着一个远处的点转
- [x] 选中三根、只挪了其中一根、按回车：三根都落键；挪过的那根用候选值，另两根等于这一帧求值出的姿态
- [x] 这三根的那一次落笔恰好一条撤销项，一次撤销全撤干净
- [x] 一根骨都没选中时回车具名拒绝，撤销栈不动
- [x] 组里夹着一根物理骨骼时整条拒绝并点名是它，一条键都不写
- [x] IK 链头被旋转手势写键时整条拒绝并点名，与今天那条拒绝话术同源
- [x] 状态行说出这一次动了几根骨

## Comments

一次拖拽对选中的全部骨生效：按下那一刻每根骨各记下自己的键空间起点与父骨世界旋转（整条手势不变），
每一显示帧的世界增量仍只经 `gizmo_key_space` 这一处换算成键空间的数（平移是同一个世界增量，旋转是同一世界轴
同一个角）。候选姿态从一根骨变成一组（`GestureOverride { bones[] }`），求值在动作之后、IK 与付与之前逐根叠上；
同一根骨再拖一次从它的候选继续挪。会话状态那格 `gesture_bones` 现在报整组身份（数组本来就够宽，名字没改）。

回车写的是选择：`keypose` 的骨名是老的单骨入口，它已经在这组里时写整组、不在时只写那一根（脚本那几条老 op
的形状不变）；动作那条入口取 `None`，于是写的永远是选中的那一组。在候选里的用候选取值，不在候选里的按这一帧
求值出来的姿态写；整组包在同一个 `EditGesture` 里，一次事务、一条撤销项。三种整条拒绝都在**写之前**判：
没选中任何骨、组里夹着物理驱动的骨、IK 链头带着旋转候选。状态行那一句挂在 `AppOutcome.product_summary` 上
（`this drag moved N bones`），`describe_state` 一个字没动。

先红后绿（产品级的坏法：改产品一处、重建、跑，再还原、重建、跑）：

1. 注入"一次拖拽只动主选中"（`begin_drag` 那一圈只喂 `selection_.main()`）：`test_202*|test_203*` ->
   `passed 10, failed 7, errored 0`。红里点名：`the drag did not hold a candidate pose on the whole selected group:
   ['頭']`、`the G gesture did not move the whole selected group (gesture_bones ['先端'])`、`this arm did not hold a
   candidate pose on the whole selected group before the blank click: ['先端']`、`not one status line says 'this drag
   moved 3 bones'`、`the rotation gesture did not hold a candidate on the IK head: ['左足ＩＫ']`。
2. 注入"回车只写主选中"（`targets.assign(1, selection_.main())`）：`test_203*` -> `passed 3, failed 6`。红里点名：
   `the Return did not key 'neck' at this frame: []`、`the group Return did not land exactly one undo entry (cursor
   0 -> 0)`、`the Return was not refused: True`（物理那一臂）、`the group drag moved the upper bone nowhere`。
3. 还原之后：`test_202*|test_203*` -> `passed 17, failed 0, errored 0, skipped 0`；同一份绿在两次注入之前也跑过
   （8 + 9），所以红不是判据自己的形状造成的。

"整组拒绝"三条各自的读数（同一次窗口串）：没选中 -> 答案原文 `NO BONE IS SELECTED YET ... NOTHING was written and
the undo stack did not move`，`undo_depth` 0 -> 0；夹物理骨（`支点/棒/先端`，第 5 帧、profile stable）-> 点名
`'棒' (index 2)` 与 `NOTHING was written: no key, no undo entry`，深度 0 -> 0、三根键帧数组前后相同；把 `棒` 移出
组后同一下写得下去，深度 0 -> 1。IK 链头（`左つま先/左足ＩＫ`，第 20 帧）-> 点名 `'左足ＩＫ' (index 5)`、
`ROTATE handle`、`NOTHING was written`，深度 0 -> 0，导出字节前后相同；把链头移出组后旋转键写得下去，深度 0 -> 1。

状态行那一臂单独起一个窗口并关掉 `MMDM_WINDOW_SYNC_HALF`：脚本入口在每一条"做一次"的调用之后会按会话状态把
状态行重写一遍，那一写会把释放那一下写下的产物摘要盖掉（真实鼠标那条路上没有这第二写）。注入只关掉第二个写者，
判据读的仍是产品自己写出的那一行：`this drag moved 1 bone` / `this drag moved 3 bones` 都在 `[STATUS]` 里。

按设计变红、就地改新期望的既有判据：`tests/test_202_the_selection_is_a_set.py` 的 `test_D` 与 `test_E` 原来期望
`gesture_bones == ['先端']`（G 手势只握着主选中）；候选是一组之后，那两次期望改成 `['支点', '先端']`。形状没退：
一次手势仍然是"拖 + 回车"两条 op。

窄跑（`mise run build` 绿之后）：

- `python tests/run_all.py --pattern "test_202*|test_201*|test_192*|test_200*|test_16_*|test_17_*|test_18_*|test_19_*|test_33_*|test_40_*|test_193_*|test_160_*|test_203*" -j 14`
  -> `passed 138, failed 0, errored 0, skipped 0, unknown 0`。
- `test_71_*|test_129_*|test_130_*|test_113_*|test_38_*|test_126_*|test_210_*` -> `passed 57, failed 0`。

判不了：模型实例被转过 180° 那一臂（这条路上没有产品面能摆出非恒等的实例变换，换算本身由 test_200 用父骨旋转
判）；"每根绕自己的关节"在子骨上的世界轨迹（FK 下父骨一转，子骨当然绕着父骨走；判的是它自己的平移键没变、
每根自己贡献的世界旋转增量相同）；物理那一臂键里的数值（它被整条拒绝，没有键可读）。
