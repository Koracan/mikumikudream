# 04: 0 份模型的场景是一份工程

**What to build:** 启动窗口与新建工程都开一份**空工程**（有会话、有工程、没有模型）；装载一份 0 份模型的工程成立；存盘照写 0 份、不再补一份；0 份时读数、视口、时间轴、求值与结构视图各自交出一个诚实的空答案。

**Blocked by:** 02

**Status:** resolved

- [x] 启动窗口之后读数立刻是"有会话、模型数 0"，当前模型那一格**缺席**（不是 0）
- [x] 新建工程得到同一份空工程
- [x] 存一份 0 模型工程，文件里模型数组是空的；打开它成功，读数模型数 0
- [x] 0 模型工程打开再存回，逐字节相同（今天必红：装载拒、存盘补一份）
- [x] 0 份时求值不拒绝：一拍跑完，结果集为空；视口照出一帧（空场景）
- [x] 0 份时时间轴末尾为 0，结构视图只剩工程那一行
- [x] 0 份时不再有"哪个模型的约束图"这类假绿：图那一格缺席而不是报 ok 加空身份
- [x] 反证：把"空就补一份"那一句塞回存盘，往返这一条必红

## 今天的样子

装载在模型数组为空时直接拒；存盘在数组为空时凭空补一份（存 0 份读回 1 份）；"当前模型"那一格是 0，0 份时它是一个越界的 0；装配与求值侧那一条隐含取首个结果的写法在空场景上是未定义行为。

## 判不了什么

物理与碰撞在 0 份时无意义，不判；空工程要不要给一句欢迎语不在本票。

## Comments

### 做了什么

会话那一侧：

- `AppSession` 构造与 `new_project` 都走新增的 `open_an_empty_project()`：一份真的 `TimelineSession`，`TimelineRequest::empty_project = true`，模型数组为空，拾取会话整个松开（`gizmo_.release_session()`）。`load_project` 的 0 份分支不再要求视口尺寸与拾取会话。
- `TimelineSession::open` 在 `empty_project` 下不再取 `models[0]`：引用日志、live 末尾、`meta_.model_name` 各走空场景那一条，装载那一行日志改成"0 份模型"的说法；`sample.results` 记下这一次求值的结果个数（缓存命中与 seek 之后都有）。
- `project_read` 不再因为模型数组为空而拒；存盘那一侧 `fill_project_document` 不再补一份，空源路径也不再拿它去算相对引用。
- 读数：`instances`、`has_model`、以 `WhenTheCurrentModelIsNamed` 为档的 `model_index` / `model_identity`（0 份时整格缺席）；`ik_graph` 在 0 份时按名字拒（"this session holds 0 model instance(s)"），不再给一个空的约束图。`reload_with_profile` 在 0 份时重开一份空工程。
- 视口：`assemble_viewport` 去掉 `nothing_to_draw` 的提前返回，0 份也照装配一帧（空场景、camera 矩阵、`upload_identity` 里 `instances:0/vertices:0/indices:0`）；`view_gesture_ready` 只要求有会话。
- 结构视图 / 行模型：新增 `RowKind::Project` 与 `project_only`，空场景的行模型只有 `project:0` 一行，名字是 `suggested_project_name()`（还没有文件时是存盘会建议的那个名字）；点它像点组一样被按名字拒。
- 面板文案：`read_pose` / `pose_if_computed` 在"有会话、0 份模型"时报 "no model yet: this session holds 0 model instance(s) …"，不再说"没有会话"。
- 顺手接住两处只有 0 份才会踩到的崩：`view_camera()` 在拾取会话松开时不再解引用空会话；空的源路径不再进 `project_relative_reference`。

判据那一侧（新模块 `tests/test_277_an_empty_scene_is_a_project.py`，8 条）只读产品自己报的格子与盘上的字节。

### 判据在哪

- 有会话 / 0 份：`state` 那几格 `has_session=1 instances=0 has_model=0`，`model_index` / `model_identity` **不在**答案里（缺席，不是 0）。
- 空工程：`row_model` 报 `project_only=1`，唯一一行 `{"identity":"project:0","kind":"project","name":"untitled.project.json"}`；`structure_view` 报 `rows=1 identities=["project:0"] identities_match_the_row_model=1`。
- 存盘：盘上 `models` 数组长度为 0（读回来数过）；打开它 `ok`，读数同上；存档再存回逐字节相同。
- 求值：一拍跑完不拒，`results=0`；视口 `appearance` 报 `upload_identity=frame:0/…/instances:0/vertices:0/indices:0`，`upload_batch_sha256` 是空批次那个常数。
- 时间轴：`timeline_dump` 报 `end_frame=0`、`live_end_frame=0`。
- 约束图：`ik_graph` 按名字拒，答案里 `data` 与 `state` 都没有 `ik_graph_*` 那几格（不是"ok 加空身份"）。

### 先红后绿

改动之前的红（同一份新模块打基地产品，`build/p04-red-run.log`）：

```
[RESULT] passed 1, failed 7, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file)
[FAIL] test_277_an_empty_scene_is_a_project.AnEmptySceneIsAProject.test_1_the_window_starts_on_a_session_that_holds_no_model: AssertionError: False is not true : the startup window
[FAIL] test_277_an_empty_scene_is_a_project.AnEmptySceneIsAProject.test_2_the_new_project_row_opens_the_same_empty_project: AssertionError: False is not true : new project: there i
[FAIL] test_277_an_empty_scene_is_a_project.AnEmptySceneIsAProject.test_3_a_zero_model_project_is_written_empty_and_opens: AssertionError: False is not true : saving a 0-model proj
[FAIL] test_277_an_empty_scene_is_a_project.AnEmptySceneIsAProject.test_4_a_zero_model_project_round_trips_byte_for_byte: AssertionError: False is not true : the first save of the
[FAIL] test_277_an_empty_scene_is_a_project.AnEmptySceneIsAProject.test_5_one_beat_evaluates_with_an_empty_result_set_and_the_viewport_shows_a_frame: AssertionError: False is not t
[FAIL] test_277_an_empty_scene_is_a_project.AnEmptySceneIsAProject.test_6_the_timeline_ends_at_zero_and_the_structure_view_holds_the_project_row: AssertionError: 0 != 1 : the row m
[FAIL] test_277_an_empty_scene_is_a_project.AnEmptySceneIsAProject.test_8_putting_the_pad_back_makes_the_round_trip_red: AssertionError: False is not true : the padded run wrote no
```

（第 7 条在基地上就已经绿：没有会话时 `ik_graph` 本来就拒——这一条在这里只是把"拒"钉在"0 份也拒、而且拒得按名字"上。）

反证（第 8 条，同一趟绿跑里）：把 `MMDM_PROJECT_PAD_AN_EMPTY_SCENE=1` 交给产品，产品走回"空就补一份"那一句——盘上那份文件多出 1 份模型，同一条往返判据随即判红；判据自己先断言"补上了"，再说"往返红了"，两步都成立这条才算绿。

绿（改动之后，同一份模块）：

```
[RESULT] passed 8, failed 0, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file)
counts: cases=8 passed=8 failed=0 errored=0 skipped=0 unknown=0 => green
```

判工程装载 / 存盘 / 会话启动 / 结构视图 / 状态读数的那几份模块（窄跑，`--no-build`）：

```
$ mise run test --no-build --pattern "test_20_project_file|test_123_session_state_shape|test_125_the_readings_are_their_own_operators|test_248_a_multi_model_project_survives_the_round_trip|test_268_the_project_carries_model_identity|test_273_the_pool_hands_out_identities|test_277_an_empty_scene_is_a_project|test_256_…|test_258_…|test_259_…|test_191_…|test_213_…|test_254_…" -j 4
[RESULT] passed 112, failed 0, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file)
counts: cases=112 passed=112 failed=0 errored=0 skipped=0 unknown=0 => green

$ mise run test --no-build --pattern "test_36_session_honesty|test_60_file_actions|test_61_the_structure_view_and_properties|test_110_first_press_shows_the_session|test_114_the_world_keeps_running|test_126_the_account_and_the_front_end_record|test_194_the_time_view|test_204_the_time_view_shows_the_selected_rows|test_211_the_structure_columns_can_be_dragged|test_272_the_ledger_keeps_the_skin_count|test_63_export_baked_vmd|test_82_i18n_catalog|test_62_…|test_64_…|test_66_…|test_87_…|test_98_…|test_15_…|test_59_…|test_269_…" -j 4
[RESULT] passed 109, failed 5, errored 3, skipped 0, unknown 0 (per-item reasons are in the result file)
[FAIL] test_272_…test_a_beat_whose_pose_did_not_move_does_not_re_skin: … the ledger says the assembly ski…
[FAIL] test_272_…test_the_assembly_zeroes_the_count_each_beat_and_adds_one_per_skinned_model: two models at 'two-models-beat-3': …
[FAIL] test_61_…KeyposeTest.test_undo_and_redo_walk_the_existing_stack / StructureViewTest.test_the_real_character_addresses_every_bone / StructureViewTest.test_a_row_that_does_not_exist_is_refused_by_name
[ERROR] test_61_…KeyposeTest.test_the_menu_item_writes_the_visible_pose_at_frame_zero: KeyError: 3 / PropertiesPanelTest.test_undo_brings_the_number_and_the_bytes_back: KeyError: 2 / …test_redo_puts_the_number_back: KeyError: 2
```

这 8 条红不是我带出来的：在基地提交（`14170f73`，产品与那两份测试都是原样）上跑同一批，红的还是这 8 条：

```
$ mise run test --no-build --pattern "test_60_file_actions|test_61_the_structure_view_and_properties" -j 4   # 基地产品
[RESULT] passed 17, failed 3, errored 3, skipped 0, unknown 0 (per-item reasons are in the result file)
$ mise run test --no-build --pattern "test_36_session_honesty|test_272_the_ledger_keeps_the_skin_count" -j 4  # 基地产品
[RESULT] passed 7, failed 2, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file)
```

同一次对基地的核对还找出一份我顺手修掉的票外红：`test_125` 在基地上是 `passed 7, failed 3`（`set_frame` / `edit_data` 的答案里带着上一票留下的 `model_index` 那一格），这一票把 `WhenTheCurrentModelIsNamed` 那一档登记进 `timing_owners` 之后变成 `passed 10, failed 0 => green`。

### 判不了什么

- 视口那一条判的是产品自己报的 `appearance`（`instances:0/vertices:0/indices:0`、空批次 sha256），不是像素：网格与坐标轴照画，像素分不开"没有模型"与"模型没画"。这一点写在模块 docstring 里。
- 物理与碰撞在 0 份时无意义，不判（本票原文如此）。
- `test_61` 的 6 条与 `test_272` 的 2 条在基地上就红，与本票无关，不在本票里判也不在本票里修。
- 属性面板的"状态"那一格在 0 份时读 `model '' / frame 0 …`：不撒谎（没有当前模型，名字就是空的），但也没写"0 份模型"——那一格要不要显式报模型数是另一票的事。

### 越界与跨票

- 为了让"程序一起来就有会话"不把面板抢走，动了一处界面机器：`AppSession::session_generation()` 在每次装载 / 打开工程 / 新建工程时加一，`TimeView` 记下自己挂的是哪一代（`attached_to(session, generation)` / `holds_generation()`），`the_catch_up_seam` 与 `refresh` 只在代数换掉时才重挂。原因：窗口现在永远有一份会话，而 `timeline_probe` 那一类探针把自己的会话挂到同一个面板上，窗口的 catch-up 原来靠"窗口没有会话"才不抢——不补这一处，`test_36` / `test_194` / `test_204` 会在中途读到被换掉的面板。探针那两个 `attach_session` 因此要交上窗口那一刻的代数（`src/gui/timeline_cli.cpp`）。
- `i18n/catalog.tsv` 多一行 `structure.kind.project`（`Project` / `工程`）。
- `tests/test_82_i18n_catalog.py`：时间视图那一格现在念 `time_view.data`（带值），属性面板那一格念 `prop.state.model`，所以那两处判据改成"目录那一行把占位符填上之后一字不差"。
- 合并时补了一处判据：便携包那条窗口判据的第 ④ 项原来钉的是"新建工程之后会话都没有"（`has_session=0`）。本票把新建工程变成"开一份空工程"，于是那一项自己红了（`mise run pack` 里的 `[FAIL] (4) new project`）——它判的是旧行为，不是产品坏了。改成 `has_session=1 has_model=0 has_motion=0`（会话还在、模型没了），成功那一句也照着说。
- 票 05 / 06 可以直接接着用：`RowKind::Project`、`project_only`、`project:0` 这一行身份、`AppSession::suggested_project_name()`（现在是公开的）、`TimelineRequest::empty_project`、`TimelineFrameSample::results`。
- 本票换掉的那个次序把十四份写在"起跑线上没有会话"上的判据弄红了（另有一条只在全量档里）。逐条怎么重立的、
  以及本票带出来的三处产品回归（交出去的那一批、`--shot` 的拒绝、状态行那一格）见 `17-the-criteria-follow-the-empty-project.md`。
