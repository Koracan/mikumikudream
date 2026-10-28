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

- `src/session/session_decls.cpp` 里还有"接管账"的措辞：那是票 08 的地盘，没有动（只影响文案，不影响行为）。
- 折叠流水线的形状（`collapse` 折哪些帧）是票 07 的主体，本票只把它从账上改读到动作的键上；
  为了让"控制器"这件事立得住，本票在 `fk_to_ik` 上加了一处**产品改变**：
  `--goal_bone` 不给时，目标从"末端骨"改成"模型自带的那根 IK 骨"（末端骨找不到驱动它的 IK 时才回落到末端骨）。
  不这么改，fk_to_ik 建出来的图里那个"控制器"是脚踝而不是 IK 骨，动作里给控制器写键就永远换不来一帧驱动。

### 折叠流水线那一批用例怎么改的（票面要求：逐条记「它现在判什么 / 为什么不算弱化 / 删了的话判不了什么」）

共同前提：一次"抓取"就是**控制器上的一个键**（`motion_set_key --bone <控制器> --frame <n> --translation …`），
`ik_takeover --frames all --output …` 只是把"整段都由它驱动"补齐。骨目标的折叠是**快照**（求值器已经解好了），
我们自己的求解器不上场；因此凡是"折叠解得动一个目标"的判据，现在都改判"折叠照抄求值器的答案"，
而"求解器真的解了"只由控制器目标的约束判（`test_41::ExplicitGoalDomainTest` 保住了这一条）。

`test_08b_fk_to_ik_snapshot`（18 例，13 例曾红）

| 用例 | 现在判什么 | 为什么不算弱化 | 判不了什么 |
| --- | --- | --- | --- |
| `ConversionIsConstraintOnlyTest::…leaves_the_motion_bytes_alone` | 动作 sha 不变；图文本 magic `/2`、`source=model`、`goal.bone.name=左足ＩＫ`（控制器就是这根 IK 骨）、`pole.controller=` 空、"takeover" 一个字都没有；两次转换逐字节相同 | 原来判的 `takeover.count=0` 换成三格 v2 的实义 + "图里没有账"，比原来多 | `takeover.count=0` 这一格（账不存在了）；"转换不写键"由 sha 与下面那条往返判 |
| `RoundTripByteIdentityTest::test_a_motion_with_no_controller_key_round_trips_byte_for_byte` | `arms-without-ik.pmx/.vmd`：派生 → 折叠 = 源动作逐字节相同（680 = 680），driven=0 | 判据原样，只换输入（这份动作的骨键是 センター/左腕/左ひじ/左手首，两根腿 IK 一根键都没有） | 在 `single-leg-ik.vmd` 上"派生 → 折叠"仍成立 —— 那条**本来就不成立**，见下一行 |
| `RoundTripByteIdentityTest::test_the_leg_fixtures_own_controller_keys_make_it_driven`（新正控） | driven=[0,30]（这份动作自己在 0/30 带着 左足ＩＫ 的键）、solves=0（骨目标=快照）、产物 ≠ 源、两条链骨被密集写满、morph/camera 段逐字节相同、selfcheck < 1e-4 | 新立的判据：资产自带的键就是控制器的值这件事，从此有正控守着 | 资产自带的键与用户后来写的键的区别 —— 那正是 0029 不许有的第二份记录 |
| `ControllerKeyBoundaryTest::test_a_keyed_frame_is_folded_and_the_goal_is_reached` | 被写键的那一帧是驱动帧（[12]）；产物的末端 = 求值器给的姿态（<1e-6）、离键里的目标点 <1e-3（残差是求值器自己的，膝盖限位盒夹的）；IK 段在被驱动的那一帧关掉、morph/camera 不动；只有两条链骨被重写（0..30 密集）；没有任何一帧的位姿越界 | 原来判"第 12 帧的字节变、别的帧不变 + 到达命令行给的目标点"；现在判"到达控制器键给的那个点 + 没有一帧画面变" | "只有第 12 帧的字节变"（一次驱动会让折叠把整段链骨重写密集键）；"我们的求解器朝命令行给的点解"（没有这个参数了） |
| `ControllerKeyBoundaryTest::test_the_repo_fixture_gains_one_driven_frame_and_keeps_every_other_record` | driven=[0,22,30]；0..30 密集；非链骨记录逐字节相同；没有一帧位姿越界；selfcheck < 1e-4 | 原判"只有被抓的那一帧位姿越界"，新判"没有一帧越界"(更强) | "被抓的那一帧画面动过" —— 快照折叠照抄那一帧自己的姿态，画面本来就不该动；那条期望是账时代的 |
| `TwistAmbiguityTest::test_the_twist_the_evaluator_produced_survives_the_fold` | driven=[12]；求值器解出来的那个 35° 扭转在产物里还在（没有任何一帧位姿越界）；selfcheck | 同一件事实的另一半（"求值器解的扭转不丢"），由读数判 | `--initial source\|cleared` 对初值的作用：骨目标不求解。这一条由 `test_41::ExplicitGoalDomainTest` 在**控制器目标**上保住（121 次求解） |
| `ControllerKeysAreWhatDrivesTest::test_keying_every_frame_of_the_motion_is_not_a_verbatim_copy` | 控制臂：`arms-without-ik` 派生 → 折叠 = 逐字节相同、driven=0；`ik_takeover --frames all` 之后 driven=31、产物 ≠ 那份动作、>20 帧被重写 | "有没有账"换成"有没有键"，控制臂与实验臂都在 | "图里那一行账是承重的"（没有那一行了） |
| `ModelOwnIkTest::test_without_the_ik_off_key_the_consumers_replay_would_land_elsewhere` | 产物末端在控制器键给的点上（<1e-3）；把产物的 IK 段丢掉、让消费者自己重解的落点差 2.8e-4（>1e-5） | 判据形状不变（关掉 IK 段 → 消费者落点变） | 原来的 1e-2 量级：那时求解器要从一个够不到的目标点把链掰过去，现在目标点就是求值器自己解到的地方，重解的差只剩求解器实现差异（2.8e-4）。**这一条比原来弱**，量级写在这里 |
| `ModelOwnIkTest::test_a_controller_key_on_a_frame_that_is_already_ik_off_leaves_the_ik_section_alone` | 源在整段说"关"时，IK 段与 camera 段逐字节不动 | 判据原样，只换输入构造 | 无 |
| `CollapseGuardsTest::test_a_dropped_or_misspelled_line_is_refused` | 删掉 `goal.kind` / 拼错成 `goal.knd` / 多一行 `bogus` 三种都按名拒绝、盘上没有产物 | 从"账那一行丢了"换成"v2 的每一格都必须写"，覆盖面更大 | 重复的账计数被拒（没有账） |
| `DeterminismTest::test_collapse_twice_is_byte_identical` | 同一份被驱动的动作折叠两次逐字节相同 | 判据原样（真折叠，不再是无操作） | 无 |
| `ClearedInitialIsChainScopedTest::test_cleared_clears_only_the_chain…` | 控制器在 10/11/12 有键时，链外的 IK 骨保持源姿态、链上照解 | 判据原样，只换输入构造 | 无 |
| `ClearedInitialIsChainScopedTest::test_the_goal_is_the_controller_key_and_does_not_move_with_the_initial` | `--initial source` 与 `cleared` 产物逐字节相同；末端在控制器键给的点上、离静止姿态 >0.1 | 原判"目标来自源姿态而不是清空后的初值"，新判同一件事的读数版 | `--initial` 会改变解 —— 骨目标不求解 |
| `RefusalLeavesNoProductTest::test_a_refused_run_leaves_no_product_and_no_partial_file` | 拒绝时盘上既没有产物也没有 `.partial`；这次的拒绝是 `source_not_reproducible`（append-chain 的末端骨名 20 字节 > VMD 的 15 字节名字段） | "拒绝不留产物"这条产品级承诺仍在 | **"附与父骨在链上 → 自检拒绝"这条产品行为在 CLI 上造不出来了**：骨目标=快照，快照的产物就是求值器的答案，自检会放行。这是产品的真实后果，不是测试的损失（主控需要知道） |

`test_10_whole_motion_fold`（8 例）

| 用例 | 现在判什么 | 为什么不算弱化 | 判不了什么 |
| --- | --- | --- | --- |
| `WholeMotionConversionTest::test_frames_all_needs_a_motion` | 拒绝 + 图逐字节不动 | 原来判"盘上没有一个 `takeover.N.frame=`"，现在判"图一个字节都没动"，更硬 | 无 |
| `WholeMotionFoldTest::test_collapsing_twice_with_the_fold_is_byte_identical` | 输入是"控制器在 22 有键 + 整段补键"的动作；两次折叠逐字节相同 | 判据原样 | 无 |
| `PureFkDisclosureTest::…load_bearing_and_the_fold_is_a_fixed_point` | IK 醒着的帧 丢弃 IK 段后差 <1e-3；IK 关着的帧差 >0.05 | 判据原样 | 无 |
| `CounterProofTest::test_without_the_fold_the_untouched_frames_drift` | 抓在 22（IK 醒着）；自检数 3 = 驱动帧数；未折叠时未驱动帧最坏漂移 0.379 单位 / 43.6°（闸门 0.2 / 20°），最坏骨 `左つま先`、最坏旋转骨 `左ひざ` | "没折叠就跑偏"原样，闸门按链长 0.67 取 | "从被抓的那一帧把画面掰开"（没有命令行目标点；漂移来自控制器自己那条轨道的插值） |
| `PmxStaysUntouchedTest::…read_only_pmx_byte_identical` | 整条流水线（转换 / 写键 / 整段补键 / 折叠）走过之后 PMX 的 sha 不变，只读打开仍 PermissionError | 判据原样 | 无 |
| `BaselineNotRelaxedTest::test_a_takeover_does_not_let_a_non_reproducible_source_through` | 抓取与折叠**都**按名拒绝同一份不可复现的源（`source_not_reproducible`），两次都不留产物 | 原来判"抓过之后折叠仍然拒绝"，现在判"抓这一步本身就拒绝"，同一条承诺、更早 | "先抓后折"这条路径：抓取不再对任何源都成功 |
| `InsertedLinkKeyCurvesTest`（两条） | 折叠插进来的键取右邻的曲线块；没有源键的骨用默认曲线块 | 曲线判据一个字没改；只把控制器换成短名字的 `移動付与子`（末端骨名字装不进 VMD 名字段） | 无 |

`test_11_cli_closure`（4 例）

| 用例 | 现在判什么 | 为什么不算弱化 | 判不了什么 |
| --- | --- | --- | --- |
| `OperatorDualPathTest::test_collapse_writes_the_same_vmd_on_both_fronts` | 抓取写自己的文件，折叠那份；CLI 与 Python 前端写出的字节相同 | 判据原样 | 无 |
| `ExampleScriptTest::test_the_task_entry_runs_the_same_script` | 四步示例跑通、退出码即步号、产物存在且非空；第 2 步现在是 `motion_set_key`（CLI）+ `ik_takeover --frames all --output`（Python 前端） | 判据形状不变；示例跟着产品的形状走 | 无 |

`test_19_fold_integration`（6 例）

| 用例 | 现在判什么 | 为什么不算弱化 | 判不了什么 |
| --- | --- | --- | --- |
| `ByteLevelTest::test_the_link_tracks_are_dense_over_the_whole_motion` | 两条链骨 0..30 密集；控制器自己那条轨（0/22/30 三个键）原样交还，折叠一个键都没加 | 原来判"IK 骨只有 2 个键（折叠不许给它写）"，现在判"一个键都没加"，同一条承诺按输入判 | 无 |
| `ByteLevelTest::test_collapse_carries_the_camera_section_but_bake_does_not` | 同前 | 无变化 | 无 |
| `ReplayTest::test_untouched_frames_match_the_source_and_the_edited_frame_lands_on_the_goal` | 未驱动帧与**自己那份输入**的重放逐值相同（<1e-6）；第 22 帧末端在控制器键给的点上（<1e-3）；相对未编辑的源动作确实动了（>1e-3） | 判据原样，只是"源"改成"产物自己的输入"（原来拿 pristine 源比，产物用的是加过键的动作） | 无 |
| `ReplayTest::test_outside_the_edited_frame_the_product_is_bit_identical_to_the_no_edit_pipeline` | 与"没有这次编辑"的产物的差异**恰好落在模型自带 IK 醒着的窗口 15..29**；0..14 逐位相同 | 换了个说法：控制器那条轨的插值从 0 铺到 30，但 IK 关着的帧画面不该动 —— 这比"只有第 12 帧变"更贴近 0029 | "只有被抓的那一帧变"（键在一条轨道上，插值会铺开） |
| `CounterProofTest::test_the_sparse_recipe_without_the_fold_drifts` | `--pmx_ik_fold off` 时未驱动帧漂移 >0.1、链骨轨道不密集 | 判据原样 | 无 |
| `BaselineEligibilityTest::…instrument_baseline…` | 同前 | 无变化 | 无 |

`test_35_inserted_curve_rule`（2 例）：抓取改成写自己的文件、折叠那一份；两条"两个调用点写出的曲线块逐字节相同"的判据一个字没改。

`test_37_refuse_ik_solved_keys`：本票**没有红**（它判的是 `motion_set_key` 拒绝写 IK 骨上的解算键，与账无关），一行没动。

`test_41_fold_agrees_with_the_session`（6 例）

| 用例 | 现在判什么 | 为什么不算弱化 | 判不了什么 |
| --- | --- | --- | --- |
| `FoldAgreesWithTheSessionTest::test_the_floor_is_measured_on_the_unedited_control_and_is_tight` | 控制组 = 会话自己的动作；同一张图上产物的落点与"用户看到的那一帧"差 ≤1e-4 | 原来那条 `ik_takeover --frame 100` 只是在账上标一帧；现在那一帧的键由 `edit_key` 写在控制器上，控制组与实验组都由同一份键区分 | "账上有一帧"这件事 |
| `FoldAgreesWithTheSessionTest::test_the_edited_product_is_no_worse_than_the_control_floor` | 编辑帧上产物与用户看到的那一帧的差 ≤ 上界 | 判据原样 | 无 |
| `GoalArrivalIsComparedBothWaysTest::test_the_products_goal_arrival_equals_the_sessions` | 产物与会的"末端到控制器的距离"差 ≤ 上界；两侧都得有判别力 | 判据原样 | 无 |
| `FoldDoesNotSolveTest::test_a_snapshot_takeover_never_reaches_a_solver` | 没有一行 `collapse.solve:`；要么 driven=0，要么 solves=0 | 判据原样（措辞从"没有 --goal"改成"骨目标是快照"） | 无 |
| `AppendClosureFollowsTest::…append_closure_moves_with_the_edit…` | 编辑帧上链与附与闭包都动了、产物跟着它们 | 判据原样 | 无 |
| `ExplicitGoalDomainTest::test_a_controller_goal_still_solves_and_its_out_of_scope_drift_is_named` | 把那条腿约束的目标改写成**控制器目标**（手写的 v2 图，骨下标 -1、骨名空）：被驱动的每一帧各一个解（121 个）、越界偏差按名点名 `左足D`/`左ひざD`/`左足首D` 且 >1e-3 | 原来靠 `--goal` 走求解器，现在靠"目标是一根控制器"走求解器 —— 而且这是今天**唯一**还能让求解器上场的形状，所以它把 `--initial`/求解器那一族判据一起保住了 | 命令行直接给目标点（参数已删） |

顺手修掉的（因本票的 v2 键表而红的、不属于上面七个模块的）

- `test_236_a_model_whose_arms_carry_no_ik`：注入的那条手臂约束改成 v2 键表（`goal.*`/`pole.*`/`source`），
  判据（红词点名手臂骨）不变。
- `test_27_invalid_params_exit_code`：`ik_takeover_probe` 的两个目录参数改名（`invoke_motion` / `execute_motion`）。
- `test_83_operator_declarations` 的单元二进制（`tests/test_32_invoke_identity.cpp`）：`--goal` 只在 execute 入口
  **声明**、两个入口都**拒绝**（invoke 由 flag-scope 规则拒，execute 在运行里按名拒），于是那条
  "被拒的参数不许在那一头被声明"的声明纪律仍然是 60/60。

整档绿的真实证据（一次真跑，不挑模块）

- `mise run build` 之后 `mise run test --no-build -j 9`（整档快档）：
  `[RESULT] passed 1680, failed 0, errored 0, skipped 0, unknown 0`，
  判定行 `counts: cases=1680 passed=1680 failed=0 errored=0 skipped=0 unknown=0 => green`。
