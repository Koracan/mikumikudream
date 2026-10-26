# 07: 折叠把控制器塌成纯 FK，且不留控制器键

**What to build:** 折叠在一次事务里做两件事：把控制器的值解成链上的 FK 骨键，并删掉这一段里那些控制器的键。
折叠幂等。塌完之后交给烘焙，交付面里一个控制器名都没有。

**Blocked by:** 04, 05

**Status:** resolved

- [x] 生成后立刻折叠，与源动作逐字节相同
- [x] 拖过控制器再折叠：产物里没有控制器名，链上的骨有 FK 键，那一段重放等于折叠前所见
- [x] 折叠两次的产物逐字节等于折叠一次
- [x] 折叠之后交出去的 VMD 里控制器名出现 0 次（按字节数）
- [x] 折叠是一次事务，撤销之后控制器键与骨键一起回来

## Comments

做了什么。会话动作 `collapse_controllers`：一次事务里把控制器这一帧的值解成链上的 FK 骨键，并删掉这一段里
那些控制器的键。声明那一行在 `src/session/session_decls.cpp`，实现是新的 `src/session/timeline_collapse.cpp`，
薄胶水在 `app_session_edit.cpp`（`AppSession::collapse_controllers`）、`session_rows.{h,cpp}`、
`session_action_door_internal.h`、`timeline.h`（`ControllerFoldReport` 与一条方法声明）。

解算只有一条路：每条被驱动的约束都走 `solve_internal_ik`，目标位置由 `goal_kind` 决定——控制器 →
`read_controller_value` + `controller_in_world`（骨型控制器按 MMD 语义取那根骨这一帧的世界位置），骨 → 那根骨的
世界位置，点 → `goal_position`；极向量从 `pole_controller` 解析成 `IkPole`。两种来源（kModel 与 kController）
走同一段代码，没有第二条路。模型自带 IK 关着的那一帧不解（`ik_switch_on`），原地不动并把理由写进动作自己的
读数。折叠幂等：折过的帧不再被驱动，第二次一个字节都不改、也不落撤销项。

写入面是原样的那一条：骨键走 `apply_edit_request`（`motion_set_key`，一次事务一个 `EditGesture`），控制器键的
删除复用 `EditDeltaKind::ControllerKeys` 与 `apply_controller_key_restore`，于是撤销一次两边一起回来。
落笔之前先在影子场景上把这一遍真的写一遍：模型自带 IK 驱动着链上的骨时，写入者当场按名拒绝，会话里一处改动
都还没发生（不留半份折叠）。

CLI 那条腿（票 05 点名的缺陷）：`src/eval/collapse_operator.cpp` 里控制器目标不再用 `skeleton.find(goal_controller)`
取骨位置，改成读控制器自己的值（`read_controller_value` + `controller_in_world`），极向量接进 `IkPole`
（03 在那一处留的 `IkPole{}`）。VMD 没有控制器轨道的位置，所以非骨控制器的名字在 CLI 那条路上仍然按名拒绝——
现在的拒词说的是真原因（这份动作里没有那条控制器轨道），不是「这个模型里找不到它」。

在哪被判。`tests/test_244_collapse_turns_controllers_into_fk.py`（18 个用例，全绿）：
一、生成后立刻折叠 = 源动作字节（产品自报的 `evidence` 两格对源文件字节）；
二、写一帧控制器再折：`ik_graph_driven_frames` 1→0、`controller_value` 的 `controller_key` true→false、工程里两条
链上有 frame 30 的 FK 键、`dump_bones` 写出的链末端落在「父骨这一帧的世界矩阵 * (rest + 值)」那个点上
（误差 4e-7，几何由判据自己算），交付的 VMD 里四个控制器名各 0 次；
三、折两次：工程字节、自报的动作字节、交付字节三处逐字节相同，第二次不落撤销项；
四、交付字节里控制器名 0 次；
五、撤销一次：工程字节回到折叠之前逐字节相同、`ik_graph_driven_frames` 回到 1、控制器键与骨键一起回来。
每条判据都带一个动盘上字节或答案格子的反证（改一条骨轨、把肘的键换成静置、只让控制器那一半回来），红里点名
判什么、期望什么、实际拿到什么。

先红后绿（三种坏法各一次，原始读数）：

1. 折叠不删控制器键（把删键那一支关掉）：
   `FAIL: test_the_controller_key_of_that_segment_is_gone ... AssertionError: 1 != 0 : a controller of this graph
   still carries a key after the fold, so the frame is still driven: {'ik_graph_driven_frames': 1, ...} (the fold must
   drop the controller keys of the segment it folded)`；连带 `test_the_second_fold_changes_no_byte ... folding twice
   is not folding once: the project is 9180 bytes after one fold and 9180 after two`。四个用例红。
2. 折两次得到两份答案（把「已经有链键的帧」也算成驱动帧，于是折叠过的帧被再折一次）：
   `FAIL: test_the_second_fold_changes_no_byte`、`FAIL: test_the_second_fold_says_it_had_nothing_to_do ...
   AssertionError: 4 != 3 : the second fold landed an undo step`，另加「生成后立刻折叠 = 源动作」那一条也红（它把
   0 帧的那一份也折了）。四个用例红。
3. 撤销只回来一半（删键那一笔不进撤销栈）：
   `FAIL: test_one_undo_puts_the_controller_key_and_the_bone_keys_back ... AssertionError: ... undoing the fold did not
   put the project back byte for byte (8203 -> 8027 bytes): the controller key and the bone keys are one transaction`。
   只有这一个用例红。

收尾读数：`mise run test -j 7`（整档快档，真跑一次）= 1772 passed / 0 failed / 0 errored / 0 skipped /
0 unknown（`build/test-results/20261026T211026Z-fast-j7.txt`，exe-sha256 79c8d3b3…，stale=no）；相关模块
`--pattern 'test_244*|test_242*|test_10_*|test_40_*|test_41_*|test_19_*|test_37_*|test_08b*|test_25_*|test_35_*'`
= 122 passed / 0 failed。

判不了什么。

- 第四条今天按构造成立：`export_baked_vmd` 走的 bake 只写模型里有的骨名，控制器轨道本来就没有地方可以落进 VMD。
  这一条拦的是「把控制器轨道当成骨轨道交出去」的那条路；反证只能证明数名字这件器械在这份字节上看得见名字
  （同一份交付里骨名数得到 33/2/1 次），真让它红要有一条把控制器轨道原样交出去的入口——今天没有。
- 派生那一半（kModel 的约束）今天折不了：模型自带 IK 开着时在链上写 FK 旋转键，`motion_edit` 的 IK 守卫按名拒绝
  （守卫是对的：消费者会重解）。会话里没有写「IK 开关记录」的写入者，所以要先有那条算子，派生那几条才能真正折。
  干跑把那条拒词原样带出来，且一处改动都不落（红过一次，见上面第 2 条那份读数：`the fold would have to write a key
  on '左ひざ' ... and the one write point refuses it`）。
- 撤销把控制器键放回轨道的末尾（`apply_controller_key_restore` 只 append）。一帧的中间还有别的键时，撤销之后工程
  的字节顺序可能变（值不变）。本模块的现场（那条控制器轨道只有那一帧的键）不受影响；要按帧序插回去得改 04 的
  `apply_controller_key_restore`，不在本票边界内。

留了什么旧账 / 给后面票的契约。

- 折叠写三根骨而不是两根：链上相邻两节之间的捩り骨（`左腕捩`）也要一份键。不写它的键，链上两节之间的几何在纯
  FK 重放里不是刚体（它由付与跟着链根转），写下去的那一帧回不到解算的答案（本票第一次真跑时残差 5.0 MMD
  units）。所以「链上的骨有 FK 键」判的是链节 + 它们之间那些骨；捩り骨仍然不在链里（图文本一个字符都不提它，
  票 05 那条判据照旧）。
- 折叠不动骨型控制器的骨键：那根骨这一帧的键也是作者的动画。骨型控制器驱动的帧要么被 IK 开关跳过，要么被 IK
  守卫拒绝，两条都不会删掉它。
- 给 06 的契约：「拖过控制器」最后落下的就是一次 `set_controller_value`（一次事务，一笔 delta）。本模块用那一笔
  造现场，不去驱动窗口；06 的拖动不需要另立写入路径。
- 给 08 的契约：本票在 `session_decls.cpp` 里只加了 `collapse_controllers` 一行（可见性那一格是
  `Visible`/交互面），没有重排任何既有声明；`session_action_door_internal.h` 与 `session_rows.h` 各加一行。
