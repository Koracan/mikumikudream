# 02: 一条约束能说「目标是控制器」、能带极向量、能自报来源

**What to build:** 约束从「目标恒为一根骨」扩成「目标是骨 或 控制器」，多一档极向量，并多一格「来源」
（从模型派生 / 由控制器生成）。图与工程文件都升版；旧版读入要么升级、要么按名拒绝，二者选一条并在票里写明选了哪一条。
对账规则不变：图记着自己为哪一份模型建（名字 + 骨数），换一份模型来读按名拒绝，不猜。

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] 一份同时含「骨目标」与「控制器目标」、其中一条带极向量的图，写得出去、读得回来，往返逐字节稳定
- [x] 读数分得清这张图里几条来自模型、几条来自控制器
- [x] 换一份模型的图来读时按名拒绝，拒词点名是哪一个模型对不上（名字或骨数）
- [x] 旧版子格式的图：升级或拒绝，二者之一是明写的，并且判据就守着那一条（选**按名拒绝**，见下）
- [x] 读入一份拼错的图（例如缺一条约束的极向量）按名拒绝，不静默补默认值

## Comments

做了什么

- 约束的数据形状（`src/eval/internal_ik.h`）：`IkConstraint` 多三样。
  - `IkGoalKind goal_kind`（`kBone` / `kController` / `kPoint`，默认 `kBone`）+ `goal_bone` + `goal_bone_name`
    + `goal_controller`（按名字寻址；骨型控制器与骨同名）+ `goal_position`（点目标的世界坐标）。
  - `std::string pole_controller`：极向量是一个控制器（按名字引用），空串 = 没有。**03 用它做解析解**。
  - `IkConstraintSource source`（`kModel` = 从模型派生 / `kController` = 由控制器生成，默认 `kModel`）。
  - `has_goal_bone()` 改成"kind 是 bone 且下标 >= 0"；`has_pole()` 是本票加的。
- 图文本升到 v2：magic `mmdm.ik.constraint-graph/2`，每条约束的键表见下（每一格都必须写出来，缺一格按名拒绝）。
- 接管账整块删掉：`IkTakeoverFrame` / `IkConstraintGraph::takeover` / `covered()` / `takeover_of()` / `mark()`
  从类型与文本里消失；`IkTakeoverDelta` / `IkTakeoverRestore` / `EditDeltaKind::IkTakeover` /
  `InteractionContext::takeover_restore` / `apply_takeover_restore_request` / `$MMDM_TAKEOVER_BYPASS` 一起删掉。
  理由：0029 说「这一帧由 IK 驱动」=「这一帧有没有那个控制器的键」，账是第三份记录。
- 「这一帧由 IK 驱动」的**新家**是动作里那个控制器自己的键。`ik_takeover` 因此从"往图里记一个标记"改成
  "确保这些帧上这个控制器有键"：invoke 入口给抓取的那一帧补一个快照键（键已经在就什么都不写），
  execute 入口把补出来的键写进 `--output` 那一份动作（源动作从不就地改写，也不需要写时就不需要 `--output`）。
  `--goal` 两个入口都按名拒绝：目标点就是控制器自己的键，命令行再给一份就是第二个来源。
- 派生（`build_ik_graph_from_model`）的拒绝条件从「接管账非空」换成 0027 说的「手上这份与此刻派生出来的那一份
  不是同一份文本」；`force` 才覆盖，整体一次事务、撤销得掉。报告里那一格 `takeover_before` 换成
  `replaced_a_different_graph`。
- 读数（`ik_graph` 那条阅读）从三格变五格：`ik_graph_constraints` / `ik_graph_derived` /
  `ik_graph_generated` / `ik_graph_driven_frames` / `ik_graph_source`。`taken_over` 那一格消失，
  由「本动作里几帧由这张图的控制器驱动」（= 那一帧有没有那个控制器的键）取代；gizmo/timeline dump 的摘要格
  `ik_graph_taken_over` 同样换成 `ik_graph_driven_frames`。
- 工程文件升到 `mmdm.project/2`，图 blob 的格式串升到 `mmdm.project.ikgraph/2`。
  **旧版读入选"按名拒绝"**：一份 `mmdm.project/1`（或图文本是 `.../1`）的输入被拒绝，拒词点名它读到哪个版本、
  本版本读哪个、以及为什么（版本 1 的账在新的图里没有去处，静默丢掉它等于悄悄改用户哪些帧被折叠）。
- 对账规则不变（名字 + 骨数），并扩到新格：骨目标按"下标 + 名字"对，控制器目标与极向量按名字解析，
  解析不到（这一版还没有控制器自己的那一份值，那张票是 04）就点名拒绝。
- collapse 的驱动帧从「账」改成「动作里那个控制器的键」（`ik_constraint_graph_driven_frame_list`）；
  `--pmx_ik_fold on` 仍然是整段动作都折，允许帧集合跟着它走。

图文本 v2 的键表（每条约束，全部必需）

```
name / end.bone / end.name
goal.kind=bone|controller|point
goal.bone=<i>             (kind=bone 时 >= 0，其余 -1)
goal.bone.name=<name>     (kind=bone 时非空，其余空)
goal.controller=<name>    (kind=controller 时非空，其余空)
goal.position=x,y,z       (kind=point 时有意义)
pole.controller=<name>    (空 = 没有极向量)
source=model|controller
iterations=<n> / link.count=<n> / link.<k>.{bone,name,limit,lower.degrees,upper.degrees}
```

在哪被判

- 新模块 `tests/test_237_constraint_shape.py`（快档，不起窗口）：
  - `AWellFormedGraphTest::test_the_product_reads_a_bone_goal_and_a_controller_goal` 与
    `::test_the_round_trip_is_byte_for_byte_stable`（骨目标 + 控制器目标 + 极向量，读进来再写出去逐字节相同）；
  - `TheReadingCountsBothSourcesTest::test_the_cells_split_the_graph_by_its_source`（会话读数：2 = 1 + 1）；
  - `AMisspelledGraphIsRefusedByNameTest`（缺极向量那一格 / 未知键 / 重复键 / 坏 goal.kind / 坏 source 五条）；
  - `AVersionOneGraphIsRefusedByNameTest`（v1 按名拒绝，拒词带两个版本号与"账没有去处"）；
  - `AnotherModelsGraphIsRefusedByNameTest`（骨数不同 / 名字不同 / 控制器名字解析不到）。
- 改判过的既有模块：`test_193_the_ik_graph_comes_from_the_model`（五格读数；"抓一帧"改成 driven 帧计数；
  "派生被拒"改成"手上这份不是派生的那一份"）、`test_40_ik_grab_gui`（抓取写键不写图；一次手势一条 delta；
  两条 `MMDM_TAKEOVER_BYPASS` 注入随图写入那一半删掉，理由写在模块 docstring 里）、
  `test_40_ik_takeover_invoke`（两条入口写出的**动作**逐字节相同；图的两条入口都不写）、
  `test_40_ik_graph_from_model`（v2 格与"派生不改动作"）、`test_20_project_file`（`/2`）。

先红后绿

- 红（未改的产品 + 本模块）：`mise run test --pattern test_237_constraint_shape` → 12 例 0 过，
  读数那一条红在"这份手写 v2 图打不开"（旧产品只认 v1、找不到 `ik_graph_derived` 那一格），
  反证那几条红在"拼错的图被当成'没有图'"（旧产品把加载失败吞成 no graph）。
- 绿（改后）：同一条命令 12/12 通过；`test_193` 16/16、`test_40_ik_grab_gui` 8/8、
  `test_40_ik_takeover_invoke` 1/1、`test_40_ik_graph_from_model` 5/5、`test_40_ik_derive_fold` 3/3、
  `test_20_project_file` 全绿。

判不了什么

- 解算仍然只认骨目标：`kController` 目标的约束**能被写、被读、被对账**，但这一版没有控制器自己的那一份值
  （票 04），所以 collapse 只对"控制器是骨"的那一种解算；真正的极向量解算与两节链解析解是票 03。
- 「几帧由控制器驱动」读的是**动作里那个控制器的骨键**：非骨控制器（票 05 生成的那种）还没有值store，
  它们的键这一版数不到。

留了什么旧账（主控需要知道的）

- `src/session/session_decls.cpp` 与 `tools/fk_ik_edit_pipeline.py` 里还有"接管账"的措辞：前者是票 08 的地盘，
  后者是 CLI 流水线的说明，都没有动（只影响文案，不影响行为）。
- 折叠流水线上还有一批模块按旧语义写：`test_08b_fk_to_ik_snapshot`（14 例红：它判的是"每帧一份账"的那些格）、
  `test_10_whole_motion_fold`、`test_11_cli_closure`、`test_19_fold_integration`、`test_35_inserted_curve_rule`、
  `test_37_refuse_ik_solved_keys`、`test_41_fold_agrees_with_the_session` 里凡是用 `ik_takeover --goal` 或
  "标记某几帧"的用例：新的形状把它们换成"用 motion_set_key 给控制器写键"，或者换成 collapse 自己的参数。
  那一条流水线的形状（`collapse` 折哪些帧、`--goal` 躺哪）是票 07 的主体，本票只把它从账上改读到动作的键上。

### 最后一趟（本票收尾时的真实状态）

- 绿：`test_237_constraint_shape` 12/12、`test_193_the_ik_graph_comes_from_the_model` 16/16、
  `test_40_ik_grab_gui` 8/8、`test_40_ik_graph_from_model` 5/5、`test_40_ik_takeover_invoke` 1/1、
  `test_40_ik_derive_fold` 3/3、`test_20_project_file` 9/9（一条一条跑：`--pattern` 给多次只认最后一次）。
- 红（**没修完的旧账，主控接手前必须知道**）：`test_08b_fk_to_ik_snapshot` 13 例。
  原因分三类，全是"每帧一份账"这个语义的残留：
  1. `--goal` 在 `ik_takeover` 上按名拒绝了（目标点就是控制器自己的键）→ 用 `--goal` 造输入的用例要改成
     `motion_set_key --bone <控制器>`；
  2. 判 `takeover.\d+.frame=` / `takeover.count=` 这些文本格的用例：那几格不存在了；
  3. `convert -> collapse 立刻 = 源动作逐字节相同` 在这份夹具上不再成立：`single-leg-ik.vmd` 自己在 0 与 30
     两帧带着 `左足ＩＫ` 的键，按 0029 那两帧就是"由控制器驱动"，于是折叠会真的做活（7451 字节 vs 569）。
     **这是跨票冲突**：票 05 那条"生成完立刻折叠 = 与源动作逐字节相同"必须换一份控制器不带键的动作，
     或者由 05/07 决定"资产自带的键算不算编辑"。本票不改这条语义（0029 明写了它就是键）。
- 同一族里还需要 07 接手重接的模块（本票没动它们）：`test_10_whole_motion_fold`、`test_11_cli_closure`、
  `test_19_fold_integration`、`test_35_inserted_curve_rule`、`test_37_refuse_ik_solved_keys`、
  `test_41_fold_agrees_with_the_session`（凡是用 `ik_takeover --goal` 或"标记某几帧"的地方）。
