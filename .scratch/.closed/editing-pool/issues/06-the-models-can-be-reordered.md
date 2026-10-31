# 06: 重排与交换模型的顺序

**What to build:** 一个算子把某一份模型挪到另一个位置（交换是它的特例），顺序是编辑数据：可撤销、可存盘；身份不随位置变，动作跟着模型走。

**Blocked by:** 03

**Status:** resolved

- [x] 把第 1 份挪到第 3 位：三份的身份各自不变，动作各自不变，读数报出的顺序变了
- [x] 交换两份与"挪两次"得到同一个顺序与同一份读数
- [x] 撤销回到原顺序，逐字节相同
- [x] 存盘再开，顺序与身份都与存盘前一致
- [x] 被挪动的那一份若正是当前模型，当前模型仍是它（按身份认，不按位置认）
- [x] 装配与物理的每模型顺序跟着变，读数点名
- [x] 反证：把"身份按位置算"那种写法留下，最后两条必红

## 交换是哪一个算子

只有**一个**算子：`move_model(identity, to)` —— 把身份是 `#3` 的那一份挪到第 `to` 位。交换是它的特例，两种说法在同一条判据里对得上：

- 相邻两份的交换**就是这一次挪**：`[#1,#2,#3]` 上 `move_model(#1, 1)` 与 `move_model(#2, 0)` 是同一个交换 —— 两条路给出同一个顺序、同一份读数、盘上同一份字节。
- 隔开的两份互换是**两次挪**：`move_model(#1, 2)` 再 `move_model(#3, 0)`，两次挪的先后换过来结论不变（同样是那份文档）。

## 判不了什么

窗口上的上移、下移与拖拽排序不在本票（见 spec 的"不在这一批"）。

## Comments

### 做了什么

算子那一侧（`src/session/session_decls.cpp` / `session_rows.cpp`，实现在 `app_session_load.cpp`）：

- 新算子 `move_model(identity, to)`：`identity` 是读数报的那个身份（`#3` 这种形式），`to` 是场景顺序里的位置。按名拒绝的四档：不是身份（没有 `#`、`#0`）、场景里没有那个号（边界里点名它手上那几个号）、位置越界（点名场景里有几份、合法位置到哪儿）、以及"已经站在那个位置上"（一次不改动什么的手势不是手势：不写记录、不动字节）。
- 一次调用 = 一个 `EditGesture`（`move-model`）+ 一条 `ModelMoveDelta`：记录里是身份与 `from`/`to` 两个位置，所以撤销不必回到当时的场景去问它原来在哪儿 —— 把这一份从 `to` 挪回 `from` 就是原来那一个顺序。零 delta 的事务照样不压栈。
- 答案里那几格（脚本不开窗口就能验）：`move_model: identity #1 moved from 0 to 2; the order before: #1,#2,#3; the order after: #2,#3,#1; the current model is #1 at position 2 (…)`，后面再说"一条撤销把顺序放回去，别的东西一样没跟着挪"。答案自带的 `data` 那一半是状态文档，里面有 `model_order`。

顺序那一侧（`src/session/timeline.h` / `timeline_edit.cpp`）：

- `TimelineSession::move_the_model(identity, to)` 是做这件事的唯一落点，`move_the_model_slot(from, to)` 一处同时挪三样东西：场景的 `models` 向量、逐模型那一格约束图（`ik_graphs_`）、工程文件里按位置写的那一段（`project_.models` 的来源引用与动作来源）。前两样不跟着走就是"身份换了人"或"图留在了旧位置"；第三样不动的话，存盘会按位置把别人的 reference 写给这一份（这一段在没有工程的会话上不铺开，否则 `from_project()` 会说谎）。
- 顺序是编辑数据：挪完 `note_edit_data_may_have_changed()`，帧缓存与驻留帧清掉，导出预览把世界退到"下一次读要重建"，实时预览把那几帧标成过期。一份模型的刚体属于它**当时站的那个位置**，所以旧世界不能再按旧位置把刚体写回模型：新顺序是新的世界输入（`physics_instance_identity_digest` 本来就按位置混顺序），下一次要世界的读把世界重建出来。
- 撤销/重做那一条 `ModelMove` delta：按身份认这一份现在站在 `to`（撤销）或 `from`（重做），对不上就按名拒绝并说清记下来的位置与它现在的位置；对上了就挪回去，并把"这一步之后当前模型该按哪一份回答"落回调用者站着的那一份实例上。
- 当前模型按身份认（`app_session*.cpp`）：`identity_of_the_current_model()` 记下这一步之前站着的是哪一份实例，`follow_the_current_model_identity(identity, fallback)` 在重排之后按身份找回它的新下标（找不到那一份时才落到 `fallback` 上并清空选择，撤销一次追加走的是这一支）。`GizmoSession::the_current_model_moved_to` 只换下标、不动骨选择 —— 选择属于那一份模型，不属于那个位置。

读数那一侧：

- 状态文档新增一格 `model_order`：场景里每一份的身份，按位置序（0 份模型时是空数组）。顺序是编辑数据，所以在读数里它自己是一格，不由下标反推；`model_identity` 与它读同一个拼法（`TimelineSession::model_identity_cell` 是这两格的唯一出处）。
- 反证缝 `$MMDM_MODEL_IDENTITY_FROM_POSITION=1`：那一处改成按位置算号，于是"身份不随位置变"的那几条判据必红。

### 判据在哪

新模块 `tests/test_280_the_models_can_be_reordered.py`（14 例，全绿）。期望值来自盘上的字节（产品自己写下的工程文件那几段）、资产的字节（PMX 头里的顶点数/刚体数，由 `tests/fixture_bytes.py` 解析）与产品自己的读数；七条票面读数对应如下：

1. 第一条 → `TheFirstModelGoesToTheThirdPositionTest`：三份模型（`arms-without-ik` / `single-leg-ik` / `arms-without-ik`，身份 1/2/3）上 `move_model(#1, 2)`；答案里 identity/from/to 与顺序前后两格逐格判；读数 `model_order` 与"逐个站上去读 `model_identity`"都说 `#2,#3,#1`；存盘后盘上三段就是原来那三段按新顺序排（逐字节相同 —— 身份、动作、变换一起跟着实例走），这一挪恰好涨一条撤销记录。另有一例专门判"每份模型自己那张约束图也跟着它走"（站两轮把每份的图派生出来，存盘前后按身份对图文本）。
2. 第二条 → `ASwapIsTheSameOperatorTest`：相邻两份的交换从两头各做一次（`#1→1` 与 `#2→0`），顺序、当前模型那一格、盘上的字节三者都相等；隔开的两份互换走两次挪，两次挪的先后次序换过来，顺序与字节仍然相等。哪一个是交换、哪两个是两次挪，写在票面"交换是哪一个算子"那一节。
3. 第三条 → `UndoTakesTheOrderBackTest.test_one_undo_puts_the_order_back_byte_for_byte`：存一份、挪一次、存出来的两份已经不同（"顺序真的进了文件"），撤销一次之后存出来的字节与挪之前逐字节相同，栈深只涨一条、游标走回一格；票面第四条（作废的那一挪）由同类的 `test_a_move_that_changes_nothing_is_refused_by_name_and_writes_no_entry` 判：按名拒绝、名里带 `#2` 与 `1`、栈深不动、盘上字节一个不差、顺序没变。还有一例判"场景里没有的号 / 不是身份的那个数 / 越界的位置"都按名拒绝且不写记录。
4. 第五条 → `TheOrderSurvivesTheRoundTripTest`：挪完存盘，另开一台宿主打开它，`model_order` 还是 `#2,#3,#1`，再存回与第一份逐字节相同。
5. 第六条（当前模型）→ `TheCurrentModelIsAnInstanceTest`：站到 `#1` 上再把它挪到第 3 位，读数仍是 `#1`（下标变成 2、名字不变）；站到 `#2` 上再挪 `#1`，读到 `#2` 而且下标跟着变成 0。第三例判"顺序那一格自己说得出新顺序"。
6. 第七条（装配与物理）→ `TheAssemblyAndThePhysicsFollowTheOrderTest`：装配那一半读 `appearance`：第一份是 4 个顶点的资产，把第二份挪到前面之后第一份的顶点数换成 24、两份资产几何对象跟着自己的模型换了位置，读数里 `model_order` 同时点名新顺序。物理那一半读 `reset_physics` 自报的 `requests_total`：两条重定种之间什么都不做是 +1（控制臂）；中间挪一次是 +2 —— 多出来的那一次是"顺序变了，世界按新顺序重建"；再把挪完存下的那份文档打开，物理世界的刚体总数仍是两份资产各自刚体数之和（每份模型的刚体没有跟着位置换人）。
7. 第八条（反证）→ `AnIdentityComputedFromAPositionIsCaughtTest`：同一台宿主上以 `$MMDM_MODEL_IDENTITY_FROM_POSITION=1` 再走一遍"站到 #1 上、把 #1 挪到第 3 位"，`the_current_model_criterion`（第六条）与 `the_order_criterion`（第七条）这两条判据各自 `assertRaises`；不注入时它们绿。

### 先红后绿

先红（同一份模块打基地产品 `7a258487`，`build/base` 那份构建；模块自己认 `MMDM_EXE`）：

```
$ cd tests && MMDM_EXE=…/build/base/build/mmdm.exe python -m unittest test_280_the_models_can_be_reordered
FAIL: test_a_swap_of_two_models_far_apart_is_two_moves_and_the_order_agrees (…ASwapIsTheSameOperatorTest…)
FAIL: test_a_swap_of_two_neighbouring_models_is_one_move_and_the_two_sides_agree (…ASwapIsTheSameOperatorTest…)
FAIL: test_a_position_derived_identity_makes_the_last_two_criteria_red (…AnIdentityComputedFromAPositionIsCaughtTest…)
FAIL: test_the_assembly_draws_the_new_first_model_first (…TheAssemblyAndThePhysicsFollowTheOrderTest…)
FAIL: test_the_physics_world_is_rebuilt_when_the_order_changes (…TheAssemblyAndThePhysicsFollowTheOrderTest…)
FAIL: test_a_model_that_was_not_moved_keeps_its_identity_and_follows_its_position (…TheCurrentModelIsAnInstanceTest…)
FAIL: test_the_model_that_moved_stays_the_current_model (…TheCurrentModelIsAnInstanceTest…)
FAIL: test_the_readings_name_the_order_in_one_cell (…TheCurrentModelIsAnInstanceTest…)
FAIL: test_the_constraint_graph_of_each_model_travels_with_its_model (…TheFirstModelGoesToTheThirdPositionTest…)
FAIL: test_the_three_identities_and_their_motions_come_back_at_their_own_model (…TheFirstModelGoesToTheThirdPositionTest…)
FAIL: test_the_saved_order_opens_in_the_order_it_was_saved_in (…TheOrderSurvivesTheRoundTripTest…)
FAIL: test_a_move_that_changes_nothing_is_refused_by_name_and_writes_no_entry (…UndoTakesTheOrderBackTest…)
FAIL: test_an_identity_or_a_position_the_scene_does_not_hold_is_refused_by_name (…UndoTakesTheOrderBackTest…)
FAIL: test_one_undo_puts_the_order_back_byte_for_byte (…UndoTakesTheOrderBackTest…)
Ran 14 tests in 39.500s
FAILED (failures=14)
```

模块第一次跑（只写了判据、产品一个字没改，那时模块 12 例，`mise run test --no-build --pattern test_280_the_models_can_be_reordered -j 4`）的红因是同一句：

```
[RESULT] passed 0, failed 12, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file)
[FAIL] …ASwapIsTheSameOperatorTest…: AssertionError: False is not true : moving the model #1 to position 2 was refused: 'unknown operator: move_model'
[FAIL] …TheFirstModelGoesToTheThirdPositionTest…: AssertionError: the state reading carries no model_order cell: the order of the scene is one cell the readings have to name, and it is not there: {…}
```

反证（把"身份按位置算"那种写法留下，整份模块一起跑，注入走环境变量交给产品）：

```
$ export MMDM_MODEL_IDENTITY_FROM_POSITION=1 && mise run test --no-build --pattern test_280_the_models_can_be_reordered -j 4
[RESULT] passed 5, failed 9, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file)
[FAIL] …TheCurrentModelIsAnInstanceTest.test_the_model_that_moved_stays_the_current_model: … + #1
[FAIL] …TheCurrentModelIsAnInstanceTest.test_a_model_that_was_not_moved_keeps_its_identity_and_follows_its_position: … + #2
[FAIL] …TheCurrentModelIsAnInstanceTest.test_the_readings_name_the_order_in_one_cell: … + ['#3', '#1', '#2'] : the order cell does not name the order after the move: ['#1', '#2', '#3'] -> ['#1', '#2', '#3']
[FAIL] …TheAssemblyAndThePhysicsFollowTheOrderTest.test_the_assembly_draws_the_new_first_model_first: … + ['#2', '#1'] : the reading does not name the order the assembly was built in
counts: cases=14 passed=5 failed=9 errored=0 skipped=0 unknown=0 => not green
```

（那一跑里另有四条顺带红：顺序那一格在那种写法下永远是 `#1,#2,#3`，于是"顺序变了"那几条也判红；撤销、"挪一下什么都没变"与"没有那个号 / 越界的位置"那五条不读身份格，照样绿。）

绿（改动之后，同一份模块）：

```
$ mise run test --no-build --pattern test_280_the_models_can_be_reordered -j 4
[RESULT] passed 14, failed 0, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file)
counts: cases=14 passed=14 failed=0 errored=0 skipped=0 unknown=0 => green
```

窄跑"判顺序 / 当前模型 / 装配的每模型格 / 物理刚体 / 工程往返"的那一批：

```
$ mise run test --no-build --pattern "test_248_…|test_253_…|test_254_…|test_256_…|test_258_…|test_259_…|test_260_…|test_261_…|test_268_…|test_273_…|test_277_…|test_280_the_models_can_be_reordered|test_20_project_file|test_123_session_state_shape|test_125_the_readings_are_their_own_operators|test_17_undo|test_05_physics|test_05_instance_transform|test_106_the_appearance_leaves_the_ordinary_answer" -j 4
[RESULT] passed 154, failed 1, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file)
[FAIL] test_261_the_assembly_keeps_one_geometry_slot_per_model.TheAssemblyKeepsOneGeometrySlotPerModel.test_a_session_without_a_model_refuses_instead_of_crashing: AssertionError: True is not false : a session with no model answered an assembly: '[OK] appearance: frame 0, 0 vertices + 0 indices, …'
counts: cases=155 passed=154 failed=1 errored=0 skipped=0 unknown=0 => not green
```

那一条红不是本票的：在基地 `7a258487` 自己那份构建上跑同一批，红的还是它（04 让"0 份模型的会话"成立、装配照样出一帧，而 test_261 写的还是"没有模型的会话按名拒绝"）：

```
$ cd build/base && mise run test --no-build --pattern "test_261_the_assembly_keeps_one_geometry_slot_per_model|test_135_the_windowless_host_edits" -j 4
[RESULT] passed 7, failed 2, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file)
[FAIL] test_135_the_windowless_host_edits.TheTwoSentencesTest.test_the_refusals_did_nothing_to_the_session: AssertionError: True is not false : a refused action opened a session: {… "has_session": true …}
[FAIL] test_261_…test_a_session_without_a_model_refuses_instead_of_crashing: AssertionError: True is not false : a session with no model answered an assembly: '[OK] appearance: frame 0, …'
```

其余两批窄跑（会话声明 / 算子表 / 读数族 / 端口那几个出口 / undo / 项目文件 / 计数那几个）：

```
$ mise run test --no-build --pattern "test_05_physics|…|test_142_operators_install|test_71_comments_carry_no_ticket_or_doc_pointer|test_69_strings_point_at_real_things|test_no_machine_local_paths_in_tests|test_scratch_files_have_one_root|test_84_api_json_documents|test_83_operator_declarations" -j 4
[RESULT] passed 83, failed 0, errored 0, skipped 3, unknown 0 (per-item reasons are in the result file)
counts: cases=86 passed=83 failed=0 errored=0 skipped=3 unknown=0 => green

$ mise run test --no-build --pattern "test_87_gui_entries|test_60_file_actions|test_88_viewport_entries|test_124_session_actions_are_operators|test_129_one_name_two_paths|test_134_the_port_declares_what_this_host_serves|test_135_the_windowless_host_edits|test_92_window_follows_the_port" -j 4
[RESULT] passed 86, failed 1, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file)
[FAIL] test_135_the_windowless_host_edits.TheTwoSentencesTest.test_the_refusals_did_nothing_to_the_session: …（同上，基地上也红）
counts: cases=87 passed=86 failed=1 errored=0 skipped=0 unknown=0 => not green

$ mise run test --no-build --pattern "test_141_the_flag_matrix_of_the_plain_commands|test_141_the_command_line_declares_its_answers|test_106_the_appearance_leaves_the_ordinary_answer|test_107_nothing_replays_unless_someone_names_it|test_263_the_time_view_stops_rebuilding_its_cells_every_beat|test_266_the_counts_take_over_from_the_stopwatch|test_36_session_honesty|test_121_the_digest_operator" -j 4
[RESULT] passed 60, failed 0, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file)
counts: cases=60 passed=60 failed=0 errored=0 skipped=0 unknown=0 => green
```

（`test_61` 那份全量档才跑的窗口/渲染探针没有在这里跑：本票没有碰它判的那条路，按纪律留给编排那一趟。）

### 判不了什么

- 窗口上的上移、下移与拖拽排序不在这一批（spec 的"不在这一批"）：本票只给算子、读数与它们判的服务端行为；窗口里今天没有模型列表，所以"窗口的搬动"这一半没有产品面可判。
- "每份模型的动作是它自己那一份"只按盘上的字节判：一整段（身份、动作、变换、约束图）跟着实例走、挪完逐字节不变。本模块不另造三份互不相同的动作来逐个点名（多模型动作归属由 01 / 03 那几份判）。
- 物理那一条判的是"顺序变了 ⇒ 世界按新顺序重建（产品自己数的重建请求多一格）"与"每份模型带进世界的刚体数不变（总数 = 两份资产之和）"。产品今天**不报**"每一份模型有几个刚体"这一格（只有总数），所以"世界里的第一批刚体属于谁"这一件读不出来：判的是世界被重建这件事与刚体归属不变，不是刚体在 Bullet 里的排列。
- 反证只覆盖读数那一半：算子自己的答案（identity / from / to / 顺序前后）不随那个注入改变，注入改的是状态文档里那两格。于是"把身份按位置算"那种写法在算子答案上仍说得过去 —— 它本来就按实例的身份回答。
- 撤销一次重排之后"世界被重建"没有单独判：撤销走的是同一条`recompute_the_range` 作废路径，物理那一半只在挪那一条上看。

### 越界与跨票

- `src/session/gizmo_session.h` 加了一行 `the_current_model_moved_to(model)`（只换 `selection_.model`，不动骨选择）。这一步在"当前模型按身份认"那条线里，但那一格住在拾取会话里：没有它，重排之后要么当前模型跑到别人身上，要么为了换个下标把骨选择清掉（`stand_on_the_model` 会清空）。删除那一半（05）大概也需要同一个动作，合并时这一行可能是两边的交接点。
- `project_.models` 跟着一起挪：工程文件里那一段是**按位置**写的，不挪的话存盘会把别人的 `reference` / `motion_source` 写给这一份（0 份工程的会话不铺开这一格，否则 `from_project()` 会从假变真）。这一处只改会话侧那一份文档的顺序，`project_file.cpp/.h` 一个字节没动。
- 反证缝 `$MMDM_MODEL_IDENTITY_FROM_POSITION` 是新立的一条环境注入（与 04 的 `$MMDM_PROJECT_PAD_AN_EMPTY_SCENE` 同形）：它只在状态文档那两格上生效，默认不在。
- `tests/test_280_…py` 认 `$MMDM_EXE`（与 test_05 / test_133 同形），所以"同一份模块打基地产品必红"这一条可以就地复验。
- 与另一边（删除 / 05）的边界：`remove_the_model`、`ModelAppendDelta` 与撤销栈"只认末位"那条假设一个字节没动；本票只在 `EditDeltaKind` 末尾加了 `ModelMove`（05 若也加一个 kind，合并时是一处枚举的顺序对齐）。
- 顺手留下的两条票外红（`test_261` 的"没有模型的会话按名拒绝"、`test_135` 的"被拒的动作没有开会话"）是 04 之后基地上就红的，本票不修也不判。
