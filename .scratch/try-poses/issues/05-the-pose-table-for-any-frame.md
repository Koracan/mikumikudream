# 05: 任意帧：导出预览的逐帧姿态表

**What to build:** 第一次需要它的调用懒建一张表：导出预览在请求范围内每一帧的模拟后骨姿态。键是编辑数据身份加导出预览加帧范围，住派生存储一格，带预算、可丢，丢了重建只是变慢。表里的帧从"具名拒绝"变成"有答案"，表外的帧仍然拒绝。字节、命中与淘汰进现有那条派生存储读数。

**为什么它是真事：** 脚本要扫一千帧就得逐帧问。没有这张表，每一次调用都在为同一趟世界的行走重复付钱，而那是整件事里唯一贵的东西。

**Blocked by:** 04

**Status:** done

- [x] 请求范围内的任意一帧都答得出来，数与"先停到那一帧再问"逐位相同。
- [x] 删掉表再问同一帧，答案逐字节相同（这条判据不需要时钟）。
- [x] 表外请求仍具名拒绝；写入键之后同一帧的答案与写之前不同（表作废）。
- [x] 字节与淘汰数由现有那条派生存储读数报出来，不新开一份账。

## Pinned by the tech lead（实现前已定，不要重新讨论）

### 帧范围就是“一张表覆盖到哪儿”

仓库里今天**没有**“导出预览的帧范围”这一格（只有 `edit.start_frame()` 与从键算出来的 `max_key_frame`）。不要为此发明一格会话状态。这一票定的范围是：

    [ edit.start_frame() , max_key_frame ]

`max_key_frame` 取这一场景里每个模型的最后键帧与相机轨道的最后键帧的最大值（派生存储里已有 `max_key_frame_of_model` / `max_key_frame_of_camera` 两条读取，不要再算一遍）。没有键、或最后键帧早于起始帧时，范围就是起始帧这一帧。范围外的帧保持具名拒绝，拒绝的名字里说得出范围的两个端点。

这条范围是“这张表覆盖到哪儿”，不是新的会话事实：它由既有的两格推导出来，没有第二处存储。

### 这张表的形状

- 独立**一格**，与 `rig`、`world` 并列，不并进既有的 `frames` 那一格。注意 `DerivedStore::frames` 今天是个死格子（有人读、有人计数、能被淘汰，但没有人往里写）——**不要照抄它当模板**。
- 键是 `编辑数据身份 + 导出预览 + 帧范围`；装的是范围内每帧、每个模型的**模拟后**骨姿态（写回之后的 world 矩阵），一行一帧。
- 可丢、带预算：加进淘汰顺序表时要排在 `rig` 之前还是之后，由你按“重建一次是一趟世界走动”这句判，并在报告里说明理由。
- 加一格要一起动的六处：slot 结构与 `bytes()`/`let_it_go()`、成员、`DroppedCells` 一栏、`account()` 一行（顺序要与淘汰顺序表一致）、`order_a_cap_drops_them()` 一行、`kDroppableCellCount`/`kDerivedCellCount` 两个常量，再加 `ledger_family.cpp` 的 `kTheLedgerVersion` 与（需要时）`write_ledger_data` 的新键。`Account::cells` 是定长数组，两个常量与初始化列表必须一致，否则编不过（这是好事：靠编译器而不是靠记得）。
- 记账必须落在**现有**那条读数（`derived_store` 算子）上，不新开一份账。验收第 4 条说的就是这个。

### 表里的姿态是“模拟后”的那一份

`publish_pose` 每一拍都会把 `physics_driven` 清掉，所以“求值器算出来的姿态”是**动画姿态**；表里要的是**走过世界之后**的那一份（`PhysicsStepper::end_frame` 的写回落到通道上、再经过物理后那一趟 FK 的那个结果）。造表的正确做法是照着既有那条导出规则逐帧走：导出规则下 `world_starts_over` 为真，世界从起始帧重放。把每一帧 settle 完的姿态抄进表里，然后继续走下一帧——一趟走完，不是每帧重建一次世界。

### 判据 2 的意思

“删掉表再问同一帧，答案逐字节相同”——把表那一格清空（可以调既有的 `derived_store_budget` 把预算压到很小，或者用任何不改产品的门路），再问同一帧，答案逐位相同。这条不需要时钟，也是“表只是变慢、不改语义”的唯一可判形状。

## Report

### 建了什么

- 新一格 `PoseTableSlot`，住在 src/operators/pose_table.h（与 rig、world 并列的成员 `DerivedStore::pose_table`，不并进 `frames` 那个死格子）。键是 `编辑数据身份 + 预览名 + 范围两端`：`answers()` 一次比完，`row_at(frame)` 是减法加一次越界判。
- 一行一帧，一行装的是那一帧 `PhysicsStepper::end_frame` 写回通道的那几行（`WorldWrittenRow`），外加 `bytes()`/`let_it_go()`。**与票面那半句的偏差点在下面「做偏了的地方」里说清楚。**
- 范围是推出来的，没有第二处存储：`the_frames_a_pose_table_covers()` = `edit.start_frame()` 与 `max_key_frame(edit)`（后者就是既有那两条 `max_key_frame_of_model` / `max_key_frame_of_camera` 的折叠，票面点名的那两条读取，没有另算一份）。
- 造表是**一趟走动**：新门 `world_walked_over_a_run(edit, view, first, last, settled)`（src/operators/world.{h,cpp}）先把世界带到 `first` 并在那儿 settle，再一口气走到 `last`，每个 settle 完的帧交给回调。世界的行走就是既有那条导出规则的那一趟（能接着走就接着走，只有走不动才从起始帧重来），因为交出来的一行必须与"站到那一帧再问"逐字节同源。
- 回答任意一帧：`the_settled_pose_of_a_frame(edit, view, frame)`（src/operators/pose_table.cpp）。先让姿态那一格不成立（`the_pose_no_longer_stands()`），再由求值器从动作算出这一帧的姿态，然后把表里那些行折进姿态（新门 `write_back_folded_into_the_pose()`，world.cpp 里那一段原本是静态的 `write_back_folds_into_pose` 拆出来的），最后再读一次姿态让控制器那一半在折叠后的姿态上跑——与走过世界的读者读到的顺序一模一样。
- `try_poses` 因此在范围内任意一帧都答得出来：旧的"帧不是当前帧就拒绝"整条删掉，换成范围判断（拒绝在 pose_table.cpp 里拼）。算子摘要与 `frame` 参数的说明跟着改。
- 记账进现有那一条：`derived_store` 读数的 `held.pose_table` / `dropped.pose_table`，没有新开一份账；`ledger_family.cpp` 的 `kTheLedgerVersion` 12 → 13。

### 表那一格的形状与键

    PoseTableSlot:
      edit_version : Identity        # 编辑数据的身份
      preview      : string          # 这一格属于哪一份预览（永远是 export：试算在别的预览上具名拒绝）
      first, last  : FrameIndex      # 范围两端，就是 edit.start_frame() 与 max_key_frame
      holds, builds                  # 有没有答案、走过几趟
      frames       : vector<PoseTableRow>   # 一行一帧；PoseTableRow 装那一帧写回的那几行

键 = `(edit_version, preview, first, last)`，四个都要对上才算命中；写一次键编辑数据身份就变，表随之作废，下一趟重新走世界。

### 成本

一次量的是 CLI 里 `mmdm.exe python`（单作用域，镜头一次都没动）：

| 样机 | 帧数 | 表字节 | 整表那一趟 | 一帧 | 表在手上之后再问同一帧 |
| --- | --- | --- | --- | --- | --- |
| leg-through-skirt（6 骨、3 刚体、8 顶点） | 25（0..24） | 4718 B | 4.83 ms | 0.19 ms | min 0.024 / p50 0.043 / max 0.139 ms（20 次） |
| deform-after-physics（5 骨、3 刚体、24 顶点） | 31（0..30） | 5822 B | 4.26 ms | 0.14 ms | min 0.009 / p50 0.036 / max 0.102 ms（20 次） |

一趟走动就是一趟：skirt 那一趟一次读了 48 个 substep（24 帧 × 2），三次"站到那一帧再问"加起来最长的那个读是 24 个 substep；`world_builds` 在造表那一趟是 1。表在手上之后每一问只付一次求值（这一帧的 FK 与物理后那一趟），不付世界走动——世界走动就是票面说的"整件事里唯一贵的东西"。

### 淘汰顺序表里我把它排在哪一步、为什么

排在**最后一步**，`rig` 之后、`state`/`world` 之前（那两个永远不进这张表）。理由就是票面那一句：把表重建一次是一趟世界走动，而这店里除世界本身之外没有比它更贵的重建；`rig` 的重建是一次求值，所以先丢它。于是 settle 的顺序是：先丢一次求值能补的那些（gesture → profile → max_key_frame → chain_plans → penetration → row_model → frames → product_evidence → assembly → rig），最后才丢这张表。

### 判据（原始输出）

判据 1（范围内任意一帧，与"先 set_frame 到那一帧再问"逐位相同；三帧，其中一帧是最后一帧）：

    [T05] #1 skirt: 表里那一趟（镜头一次都没动）
    [T05]   frame 0   table sha=d68105ffaf8aea53  cursor sha=d68105ffaf8aea53  same=True
    [T05]   frame 12  table sha=8d4bff84a54b49d4  cursor sha=8d4bff84a54b49d4  same=True
    [T05]   frame 24  table sha=0501a184a8a815a3  cursor sha=0501a184a8a815a3  same=True
    [T05]   three answers byte-identical: True
    [T05]   table walk: builds=1 substeps=48  |  three cursor reads: builds=2 substeps=24
    [T05]   store: pose_table=4718 bytes, held_bytes=17693
    [T05] #1 deform: 表里那一趟（镜头一次都没动）
    [T05]   frame 7   table sha=5f526a9f08439d43  cursor sha=5f526a9f08439d43  same=True
    [T05]   frame 23  table sha=f62d99acd614ca2f  cursor sha=f62d99acd614ca2f  same=True
    [T05]   frame 30  table sha=d2fd723834d251a9  cursor sha=d2fd723834d251a9  same=True
    [T05]   three answers byte-identical: True
    [T05]   table walk: builds=3 substeps=60  |  three cursor reads: builds=3 substeps=14
    [T05]   store: pose_table=5822 bytes, held_bytes=25188

数在表里与站到那一帧再问之间比较还不够——裙腿那两份样机的刚体骨没有顶点，答案里的数看不见物理。所以另有一份逐字节的姿态比较：同一帧、`dump_bones` 出来的骨世界矩阵，一次由世界那一趟 settle 直接给出，一次由表折出来：

    [T05] #1 pose at frame 7: walk sha=42d83860274ee29c fold sha=42d83860274ee29c same=True (721 bytes)
    [T05] #1 pose at frame 23: walk sha=9d7a7ac8a28fd9a8 fold sha=9d7a7ac8a28fd9a8 same=True (727 bytes)
    [T05] #1 pose at frame 30: walk sha=7fa1fae3805c4461 fold sha=7fa1fae3805c4461 same=True (709 bytes)

（`deform-after-physics` 是物理真的把带顶点的骨推走的那一份样机；722/727/709 字节里含三根刚体驱动骨的十六个数。）

判据 2（把表压掉再问同一帧，答案逐字节相同）：

    [T05] #5 held: pose_table=4718 dropped.pose_table=0 held_bytes=20100
    [T05]    cap=1 leaves: pose_table=4718 dropped.pose_table=0 (rig dropped 0, chain_plans 0, profile 0)
    [T05]    after the drop: pose_table=0 dropped.pose_table=1 held_bytes=9782
    [T05] #2 same frame after the drop: sha before=8d4bff84a54b49d4 after=8d4bff84a54b49d4 same=True

判据 3（范围外两个端点各一次具名拒绝）：

    [T05] #3 range: {'camera_end': -1, 'camera_keys': 0, 'fps': 30, 'max_key_frame': 24, 'start_frame': 0}
    [T05]   inside(12) ok=True
    [T05]   below: try_poses: refusing: the frame this call names (-1) is outside the range the poses of this value cover (0 to 24); nothing was done
    [T05]   above: try_poses: refusing: the frame this call names (25) is outside the range the poses of this value cover (0 to 24); nothing was done

判据 4（写一次键之后同一帧的答案与写之前不同）：

    [T05] #4 key written: ok=True  same answer=False  moves 276 -> 327
    [T05]   before: {... "hard_to_hard": {"deepest": 0.75, "depth_squared_sum": 2.25, "vertices": 4} ... "worst": {"a": "脚", "b": "スカート地", "depth": 0.75, "vertex": 4} ...}
    [T05]   after:  {... "hard_to_hard": {"deepest": 0.0, "depth_squared_sum": 0.0, "vertices": 0} ... "worst": null ...}
    [T05]   answer: {"approximation": {"bones_kept_at_truth": 6, "physics_stepped": false, "rigidly_followed_bones": 0, "skipped_part_pairs": []}, "candidates": [{"index": 0, "tiers": {"hard_to_hard": {"deepest": 0.75, "depth_squared_sum": 2.25, "vertices": 4}, "hard_to_soft": {"deepest": 0.0, "depth_squared_sum": 0.0, "vertices": 0}, "soft_to_soft": {"deepest": 0.0, "depth_squared_sum": 0.0, "vertices": 0}}, "worst": {"a": "脚", "b": "スカート地", "depth": 0.75, "vertex": 4}}], "frame": 12, "model": "#1", "parts": {"bone_groups": 4, "vertex_groups": 2}, "preview": "export"}

`moves` 276 → 327 = 重建那一趟又一次走了 24 帧（表随键作废、下一趟重新走世界）；把第 12 帧左足那根骨从 0.75 的位移改成 0.25，四个顶点各 0.75 的穿透降到零。

判据 5（现有那条读数里看得到那一格的字节，压掉之后 dropped 动）：见判据 2 上面那三行——`held.pose_table` 4718 → 0，`dropped.pose_table` 0 → 1，同一份读数里 `rig`/`profile`/`chain_plans` 也各被丢了一次。

判据 6（快档整档）：

    [INFO] tier=fast jobs=7 pattern=test_*.py elapsed=39.1s perf=0
    [RESULT] passed 684, failed 0, errored 0, skipped 0, unknown 0 ... not run full tier 69 cases ...
    counts: cases=684 passed=684 failed=0 errored=0 skipped=0 unknown=0 => green
    [FILE] build/test-results/20261128T165852Z-fast-j7.txt

（最后一次整跑是反证改回来重编之后：684 passed，读数文件 `build/test-results/20261128T170707Z-fast-j7.txt`；之前两次整跑各 684 passed。）

合并 main（票 03 的 `render_frame` 新参数）之后又整跑一遍，`-j 10`：

    [INFO] tier=fast jobs=10 pattern=test_*.py elapsed=31.3s perf=0
    counts: cases=691 passed=691 failed=0 errored=0 skipped=0 unknown=0 => green
    [FILE] build/test-results/20261128T171034Z-fast-j10.txt

691 比 684 多出来的 7 个 case 是票 03 带进来的模块。合并之后同一份证据脚本再跑一遍，本条与判据 1-5 的每一行读数与合之前逐字节相同（裙腿 0/12/24 仍是全零 / 4 个顶点 0.75 / 全零）。

判据 7：这一节。

### 判据落在哪

新模块 tests/test_172_the_pose_table_answers_any_frame.py（8 个 case，绿；票 03 落地时占了 171 这个号，合进来之后这一份顺到 172）。它只走一条既有接缝：无窗口宿主的一条请求一段脚本（于是每段脚本是自己那一层最外层作用域，表被淘汰这件事看得见）。它判四件事：两趟问出来的答案逐位相同（裙腿 0/12/24 与后物理形变 7/23/30，最后那一帧都在）、两个端点各一次具名拒绝且拒绝里点得出那两个端点、写一次键之后同一帧的答案变了、表那一格在读数里有字节而压掉之后字节归零且淘汰数动了。四件各有一条反证（把这一侧手里的读数改坏，判据必须红并点名）。

既有那一条 tests/test_170 改了两处：帧的拒绝那一句换主语之后 `--frame` 这个钉子跟着换成 `frame`；"表外"那一帧原来按用例自己列的帧号 +1 算，现在按产品自己 `timeline` 读出来的 `max_key_frame` +1 算（`fold-within-one-part` 的动作到第 8 帧还有键，旧算法会把表内的帧当成表外）。tests/test_101 的 `c_version` 跟着账的版本号 12 → 13。

### 反证：把折叠那一趟拿掉

把 `the_settled_pose_of_a_frame` 里那句 `write_back_folded_into_pose(...)` 换成 `(void)row;`、重编，跑同一份读数：

    [T05]   frame 12  table sha=8d4bff84a54b49d4  cursor sha=8d4bff84a54b49d4  same=True
    [T05]   three answers byte-identical: True
    [T05] #1 pose at frame 7: walk sha=42d83860274ee29c fold sha=129612661adf3c24 same=False (721 bytes)
    [T05] #1 pose at frame 23: walk sha=9d7a7ac8a28fd9a8 fold sha=a485e7e860d3741b same=False (727 bytes)
    [T05] #1 pose at frame 30: walk sha=7fa1fae3805c4461 fold sha=6230f6ac598c91de same=False (709 bytes)

三帧的姿态全红——表里那一份必须是走过世界之后的那一份，不是求值器自己算出来的动画姿态。同一趟里 `try_poses` 那三个答案仍然逐位相同：这恰好说明裙腿那两份样机的答案里的数看不见物理（刚体驱动的骨没有顶点），所以那条逐字节的姿态比较不是多余的，它是这条判据唯一能红的一头。改回来重编，三帧全绿（见判据 1）。

### 做偏了的地方

1. **一行装的是"写回的那几行"，不是整份骨矩阵。** 票面 Pin 写的是"装的是范围内每帧、每个模型的模拟后骨姿态（写回之后的 world 矩阵），一行一帧"。我存的是**决定那一帧姿态的那几行写回**（每根刚体驱动的骨一格 `BonePoseSample`），回答时用它们把这一帧的姿态折出来。理由：整份 `ModelEvaluation::bones` 是每骨 256 字节（300 骨的模型 × 1000 帧 ≈ 77 MB），而那是**同一个答案**的另一种存法——今天没有任何一扇门能把一整份姿态塞回求值器（`results_` 与每模型运行时的 state、通道、皮肤编号是一份东西），硬塞就是给求值器开后门；存写回那几行是这份求值器唯一认的输入形状，折出来的姿态与走一趟世界逐字节相同（上面那三行 sha 就是这条）。同一份样机上表小两个数量级，一帧的代价是一次求值而不是一趟走动。**这是唯一一处与票面字面不同的地方，要改就改这一处。**
2. **造表那一趟不强行"从起始帧重放"。** 我最初按字面让世界无条件从 `edit.start_frame()` 重建再走，结果它与"站到那一帧再问"差到小数点后第五位（`deform-after-physics` 第 7 帧刚体骨的世界矩阵）：那一趟在重建的那一帧上多走了一步、预滚也从另一帧的姿态起算。导出规则本身"能接着走就接着走"是对的，所以现在那一趟是导出规则自己的那一趟（世界没建过、或走不动，才从起始帧重来），于是每一帧交出来的一行与读者读到的同源。判据 1 与上面那三行 sha 就是这条的证据。
3. **表用"没有手势候选"的导出预览来造与读**（`write_candidate(view, GestureOverride{})`）。候选是一次拖动对指针站着那一帧的答案，而这一格的键里没有候选——一个在拖动里造的表在松手之后还在答（那是静默答错），所以造与读都先把候选摘掉，与 `ik_chains` / `ik_snapshot` 两条既有读法同一条路。代价：拖动进行中问一帧，答案里不含那个候选（试算本来也不是手势覆盖）。
4. **每次回答都先让姿态那一格作废再重算。** 那张表里的一行折过一次之后，姿态那一格里那一份就可能已经是折过的；再折一次等于把同一份写回叠两遍。判据是"同一帧问两遍答案逐字节相同"，而这条靠"总是从动作重新算一次再折"成立，不靠记着上一次折没折。

### 新写的注释（每处都要一句话理由）

- `PoseTableRange` / `PoseTableRow` / `PoseTableSlot` / `the_settled_pose_of_a_frame` 上的 docstring：这一层每个单元格都有这样一段（为什么这一格是这样、键是什么），它们讲的是"为什么"，代码说不出。
- `the_export_rule`（pose_table.cpp）：为什么要把手势候选摘掉——这条从代码里看不出来（读的人会以为只是换预览名）。
- `take_the_write_back`：为什么"没走步"与"走了没写回"都记空行——两件事在 walk 的回调里长得一样，而答案也不同。
- `walk_the_table`：这一趟是"一趟"，不是每帧一趟；以及世界被留在哪儿。
- `the_settled_pose_of_a_frame` 里"先让姿态作废"与"折叠之后那一半再跑一次"两处：两处都是顺序敏感、从代码看不出理由的（上面第 4 条）。
- `derived_store.h` 里 `pose_table` 成员那一行：说明它为什么不并进 rig 或 world（一个答一段帧、一个答一帧、丢了不带走机器）。
- `derived_store.h` 淘汰顺序那一段的改写：原来那段把 rig 叫"the pose table"；现在真的有一格叫 pose table，两处同名会读错，所以把那一段改成"the pose of one frame"，并补上表为什么排最后。
- `world.h` 的 `FrameSettlement` / `world_walked_over_a_run` / `write_back_folded_into_pose` 三段：回调两个参数各自的含义、这一趟为什么必须与读者的那一趟同源（否则交出来的字节不是读者拿到的字节）、折叠之后姿态"未解"这件事交给谁。

### 新写的英文串（面）

- 拒绝（两句都是 `try_poses: refusing: ` 加上这一段再加上 `; nothing was done`）：
  - `the frame this call names (` + N + `) is outside the range the poses of this value cover (` + first + ` to ` + last + `)`
- 算子摘要（改）：
  - `the trial: one frame of the export preview, judged against itself - every vertex that stays inside another part's surface once the depth its own rest pose already had there is taken off, kept apart by the three tiers its two ends add up to, with the deepest single crossing named. It reads the pose the export preview has already simulated at that frame - any frame of the range this value's keys cover - and steps no physics, and it writes nothing; try_poses(frame, model, candidates)`
- `frame` 参数说明（改）：
  - `the frame this call answers: any frame from the one this value's timeline starts on to the last frame a key of it stands on, and a frame outside that range is refused by name. A trial answers the pose the export preview has already simulated there, and the layer walks that preview's world once for the whole range and keeps every frame of it`
- 账那一格的名字：`pose_table`（`held` 与 `dropped` 各一栏，沿用既有那一条读数的键）。

### 提交

分支 try-poses/05-pose-table，基于 main 的 a1124042（之后把 main 的 1cb506b5 合进来，票 03 的 `render_frame` 新参数；冲突零处），未 merge 回 main、未 push。合并之后快档整档 691 passed（`20261128T171034Z-fast-j10.txt`）、自检档 413 passed（`20261128T171213Z-self-test-j10.txt`）。
