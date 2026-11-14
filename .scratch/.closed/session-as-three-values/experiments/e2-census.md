# E2 需求普查：51 行实现体各自要什么

工作树 `.dsh/wt/e2-census`，分支 `exp/e2-census`。本报告只读：`src/` 一个字节都没有改（`git status --porcelain` 在本报告写盘之前为空）。

## 0 0060 里「算子能看见的东西」的边界

原文（`docs/adr/0060-the-operators-take-three-values-not-the-session.md:48`）：

> 能看的东西有两样，都能被机制挡住：参数是 const 引用（类型里写着）；会话只能从参数来（代码里没有能按名字取到会话的全局或单例，于是「从环境里取会话」无处可写）。界面层算子可以从环境里取 Qt 对象，那是它与命令行算子的唯一区别，也是上一节那条边界。

前一句是边界本身（算子能看见的东西：const 参数；以及「会话只能从参数来」），后一句是这条边界的唯一豁口（界面层算子可以取 Qt 对象）。本报告普查的就是「会话只能从参数来」这一半今天在实际代码里是不是真的。

## 1 口径

### 1.1 这 51 行是哪 51 行

```
$ sed -n '1201,1251p' src/operators/session_rows.cpp | grep -c 'SessionDeclImpl k'
51
$ sed -n '1201,1251p' src/operators/session_rows.cpp | grep -c 'SessionRows::run_'
48
$ grep -c 'static OperatorResult run_' src/operators/session_rows.cpp
48
$ grep -c '^OperatorResult run_' src/operators/session_rows.cpp
3
$ grep -c 'AppSession &session' src/operators/session_decls.cpp
0
```

51 = 48 个 `SessionRows::run_*`（`src/operators/session_rows.cpp:626` 起那个 struct）加 3 个自由读数 `run_state`（:564）、`run_log`（:575）、`run_model_usage`（:600）。`src/operators/session_decls.cpp`（978 行）里没有实现体，只有声明表：名字、参数、doc、`writes`、`answer_shape`。所以「实现体」只有一处来源，本表的行号都指 `session_rows.cpp`。

### 1.2 分类词表

| 类 | 含义 |
| --- | --- |
| 值 | `EditData` / `View` / `EditStack` 里的 |
| 派生 | 派生存储（`DerivedStore`：状态缓存、行模型、装配、帧缓存）、画面（`the_picture_`）、判词（`the_verdict_`）、摘要、解析后的资产与求值器 |
| 宿主 | 工程路径、工程层（`the_project_`）、导出作业与线程表、渲染设备、物理档、这一跑的形状（`TimelineRun meta_`、`host_`） |
| 史 | `EditStack`：条目、游标、未认领的增量 |
| 别 | 上面四类都装不下的，逐条说明在 §5 |

题面把「画面、判词」归到派生，`spec.md:68` 把它们归到宿主（原文：「宿主事实（导出作业与线程表、渲染设备、这一跑的形状、上一句错、手里那张画面）搬宿主」）。本表按题面的词表走；这两种口径下行级判定完全一样（两处都要求「不是三份值能算出来的」），差别只在成员级标签，表里用 `派生(画面)` / `派生(判词)` 标出会在两种口径间翻面的那几格。

### 1.3 追踪法

每一行分两步取证：

1. 实现体里 `session.` 后面那个名字（直接写下的），以及整份会话被递给谁（`the_answer(session, …)`、`the_state(session)`、`edit_pose(session, …)` 之类）。这一步是逐行机器抽取的。
2. 那个名字自己那一处实现体里直接读写的格（一跳），记 `file:line`。

二跳及以下（`gizmo().run_op` 内部、`apply_edit_request` 内部、口那一条 `static_cast`）不在表里逐行展开，只在 §5、§6 点名。下面的计数因此是「一跳口径」的计数。

### 1.4 判定规则

`判定 = 动作所需 ∪ 信封所需`。信封 = `the_answer(session, …)` / `session_state_json(session, …)` / `state_answer(session, …)` / `note_what_this_call_did(...)`，它们的落点都是 `the_state(session)` 加 `the_verdict_`；带信封的行因此至少是 `派生+宿主+史`。

## 2 成员 → 类 → 一跳证据

### 2.1 实现体直接写下的成员

| 成员 | 类 | 一跳证据 |
| --- | --- | --- |
| `timeline_session()` | 值（读到求值器/资产/`meta()` 时兼派生、宿主） | `the_project_->timeline()`（`app_session.h:526`）；`.edit()`/`.view()` 是两份值；`.evaluator()`、`.asset_of()` 是派生；`.meta()` 是这一跑的形状 |
| `the_model_this_call_names(...)` | 值 | `resolve_model_address(timeline_session(), …)`（`app_session.cpp:551`），读 `edit` 与 `view().selection()` |
| `model_index_of(...)` | 值 | 同上（`app_session.cpp:539-544`） |
| `ik_graph_command(...)` | 派生 | `the_verdict_`（`app_session_readings.cpp:105`）、`ik_graph_of`/`model_identity_cell`（`:124`） |
| `controller_value_command(...)` | 值+派生+宿主 | `display_frame`（`:160`）、`meta().start_frame`（`:162`）、`the_verdict_`（`:159`） |
| `new_project()` | 宿主+派生+值+史+别 | `swap_the_project`（`derived_`/`the_picture_`/`the_project_`/`borrow_`，`app_session.cpp:483-493`）、`the_run_mode_of_this_host`（`host_`，`:444`）、`open_an_empty_project`（`profile_choice_`，`app_session_load.cpp:163`；`start_the_history_over`，`:176`；`keep_the_ways_of_looking` 读站着的 `View`，`:179`/`:137`） |
| `add_model(path)` | 宿主+值+史+派生 | `host_.ask_a_path`（`app_session_load.cpp:464`）、`bind_the_model_file`（`:242`）、写门 `take_the_edit`（`timeline_edit.cpp:227`） |
| `move_model(...)` | 值+史+派生 | `move_a_model` → `take_the_edit`（`timeline_edit.cpp:266`） |
| `open_motion(path)` | 宿主+值+史+派生 | `the_project_->note_the_generation_moved()`（`app_session_load.cpp:392`）、`take_the_edit`（`timeline.cpp:812`） |
| `open_camera(path)` | 宿主+值+史+派生 | `the_project_->note_the_generation_moved()`（`app_session_load.cpp:423`）、`load_camera_track` → `take_the_edit`（`timeline.cpp:897`） |
| `open_project(path)` | 宿主+派生+值+史+别 | `the_project_`（`:503`）、`derived_`（`:90`）、`profile_choice_`（`:85`）、`start_the_history_over`（`:123`） |
| `save_project(path)` | 宿主+值 | `host_.ask_a_path`（`:464`）、`the_project_->the_project_is`（`:543`） |
| `export_baked_vmd(model, path)` | 宿主+值+派生 | `export_in_progress()`（`app_export.cpp:332`）→ `export_jobs_`（`:258`）、`ask_for_a_path`（`:371`）、`do_export_baked_vmd` → `export_jobs_.push_back`（`:543`）、`model_cell`（`:415`） |
| `export_camera(path)` | 值 | `timeline_session().edit().camera_keys()`（`app_session_load.cpp:584`） |
| `dump_bones(path, …, model)` | 值+派生+宿主 | `go_to`（`app_session_readings.cpp:377`）、`evaluator()`（`:387`）、`meta().start_frame`（`:376`）、`asset_of`（`:398`） |
| `set_frame(frame)` | 值+派生 | `go_to`（`app_session_edit.cpp:41`）→ `derived_.world_ledger`（`timeline.cpp:1107`） |
| `select_bone(...)` | 值+派生 | `asset_of(target)`（`app_session_edit.cpp:359`）、`gizmo().run_op`（`:373`） |
| `pick(...)` | 值+派生 | `gizmo().run_op(Pick)`（`:440`）→ `evaluator().results()`（`gizmo_session_ops.cpp:92`） |
| `select_model(model)` | 值 | `models()`/`edit()`（`:409`,`:426`）、`stand_on_the_model`（`:421`） |
| `delete_model(model)` | 值+史+派生 | `remove_the_model`（`:239`）、`derived_.assembly.forget_the_model`（`:246`） |
| `build_ik_graph(...)` / `build_controllers(...)` / `collapse_controllers(...)` | 值+史+派生 | `build_ik_graph_from_model`（`:90`）/ `build_controllers_from_model`（`:119`）/ `collapse_controllers_into_plain_fk`（`:160`） |
| `discard_candidate_pose(...)` | 值 | `gesture_override()`/`clear_gesture_override()`（`:493-494`） |
| `hold_morph_weight(...)` | 值+史+派生 | `edit`/`asset_of`（`:530-534`）、`set_gesture_override`（`:598`）、`beat_the_gesture`（`:600`） |
| `keypose(...)` | 值+史+派生 | `gizmo().run_op(KeyPose)`（`:659`）→ 写门 |
| `set_key_curve(...)` | 值+史+派生+别 | `borrow_`（`app_session_keys.cpp:157`） |
| `set_controller_value(...)` | 值+史+派生+别 | `borrow_`（`app_session_keys.cpp:94`） |
| `push_the_checkpoint(label)` | 史 | `timeline_session().push_the_checkpoint`（`app_session.cpp:597`）→ `undo_stack_`（`timeline_digest.cpp:595`） |
| `undo(...)` / `redo(...)` | 史+值+派生 | `undo_or_redo`（`app_session_edit.cpp:310`）→ `land_the_value`（`timeline_edit.cpp:181`）+ `undo_stack_.set_cursor`（`:195`） |
| `set_preview(name)` | 值+派生 | `view().preview()`（`app_session_readings.cpp:267`）、`switch_preview`（`:270`） |
| `set_render_device(name)` | 宿主 | `render_device_ = name`（`app_session_readings.cpp:299`）、`the_device_was_asked_`（`:300`） |
| `reset_physics()` | 值+派生 | `view().preview()`（`:316`）、`reset_physics()`（`:326`） |
| `switch_physics(on)` | 宿主+派生 | `physics_profile_`（`:224`）、`profile_choice_`（`:233-237`）、`meta`（`:222`）、`derived_.assembly.forget_the_batch`（`:205`）、`the_project_->note_the_generation_moved`（`:203`） |
| `playing()` / `note_the_playback(...)` | 宿主（工程层） | `the_project_->playing()`（`app_session.h:516-517`）、`project_layer.h:53-54` |
| `note_what_this_call_did(...)` | 派生(判词) | `finish(…, the_state(*this), &the_verdict_)`（`app_session.cpp:606`） |
| `display_options()` / `overlay()` | 值 | `view().display()` / `view().overlay()`（`app_session.h:522-524`） |
| `move_view(...)` | 值 | `the_view_is_attached`/`set_editor_camera`（`app_session_view.cpp:253`,`:268`） |
| `attach_view(on, named)` | 值 | `set_the_view_attachment`/`hand_the_view_back_to_the_editor_camera`（`:385-387`） |
| `switch_panel(...)` | 值 | `take_the_view(write_the_panels(...))`（`:423`） |
| `render_display(...)` | 值 | `take_the_view(write_the_display(...))`（`:435`） |
| `select_row(...)` | 值+派生 | `the_row_model(*this)`（`app_session_rows.cpp:23`）→ `derived_.row_model`（`readings.cpp:25`） |
| `step_frame(frames)` | 值+派生+宿主 | `meta().start_frame`（`app_session_edit.cpp:55`）、`go_to`（`:66`） |
| `ik_graph(model)` | 派生 | `ik_graph_of`/`ik_graph_sha256`（`app_session_readings.cpp:85-93`） |

### 2.2 整份会话被递给谁

| 被递给 | 类 | 一跳证据 |
| --- | --- | --- |
| `the_answer(session, …)` | 派生+宿主+史 | `session_state_json(session, …)`（`session_rows.cpp:56`）→ `the_state(session)`（`session_state_json.cpp:122`），另写 `the_verdict_`（`the_answer.cpp:50-70`） |
| `session_state_json(session, …)` | 派生+宿主+史 | 同上 `session_state_json.cpp:122` |
| `the_state(session)` | 派生+宿主+史 | `derived_`（`readings.cpp:65`,`:68`,`:140`）、`the_project_->save_point()`（`:42`）、`the_render_device()`（`:51`）、`project_path()`（`:52`）、`undo_stack()`（`:60`,`:124`） |
| `state_answer(session, …)` | 派生+宿主+史 | `the_state(session)`（`app_session_readings.cpp:41`） |
| `the_evidence(session, model)` | 值+派生 | `edit()` / `asset_of` / `product_evidence_now`（`the_readings.cpp:303-314`） |
| `the_appearance(session, site)` | 派生(画面)+派生 | `the_picture_in_hand()`（`the_readings.cpp:257`）、`the_picture_is_the_session_version`（`:275`） |
| `vertex_buffer_cells(session)` | 派生 | `derived_.assembly.*`（`app_session.h:548-552`） |
| `model_cell(session.timeline_session(), i)` | 值+派生 | `asset_of`/`model_identity_cell`（`model_address.cpp:69-75`） |
| `the_current_model(...)` | 值 | `view().selection()` + `models()`（`readings.cpp:16-20`） |
| `edit_pose`/`preview_pose_component`/`edit_camera`/`preview_camera_component`/`camera_set_key`/`delete_key`(session, …) | 值+史+派生 | `edit_actions.cpp`：`the_row_model`（`:65`）、写门（`:110`）、`undo_depth`（`:136`） |
| `AppSessionDigests sources(&session)` | 值+派生 | `assemble_the_view`（`digest_sources.cpp:44`） |
| `WritingContext ctx(session)` / `borrow_session_for_operator(…, session.timeline_session(), ctx)` | 别 / 值 | `interaction_context.h:86-89`、`session_borrow.cpp:13-17` |
| `content_digests_computed()` | 别 | 进程级 static（`phase_ledger.cpp:15-18`,`:59`） |

## 3 51 行

动作列只算这一行自己的活（去掉信封）；信封列说它把答案拼在哪条路上；判定列是两者并起来。

| # | 行（算子 / 实现体） | 位置 | 直接写下的成员 | 整份会话递给 | 动作 | 信封 | 判定 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `state` / `run_state`（自由读数） | 564-573 | 无 | `state_answer(session, read.surface)` | 派生+宿主+史 | `state_answer` | 需要派生+宿主+史 |
| 2 | `log` / `run_log`（自由读数） | 575-578 | 无 | 无 | 无 | 无 | 能（这一行不读会话，直接按名拒绝） |
| 3 | `model_usage` / `run_model_usage`（自由读数） | 600-621 | `timeline_session()` | `session_state_json(session, …)` | 值+派生 | `session_state_json` | 需要派生+宿主+史 |
| 4 | `evidence` / `run_evidence` | 628-655 | `the_model_this_call_names` | `the_evidence`、`model_cell`、`the_state`、`the_answer` | 值+派生 | `the_answer` | 需要派生+宿主+史 |
| 5 | `appearance` / `run_appearance` | 657-713 | 无 | `the_appearance(session, read.viewport)`、`vertex_buffer_cells(session)`、`the_state`、`the_answer` | 派生(画面)+派生 | `the_answer` | 需要派生+宿主+史 |
| 6 | `digest` / `run_digest` | 715-765 | `timeline_session()` | `AppSessionDigests(&session)`、`WritingContext ctx(session)`、`borrow_session_for_operator`、`content_digests_computed()`、`the_current_model`、`the_state`、`the_answer` | 值+派生+别 | `the_answer` | 需要派生+宿主+史+别 |
| 7 | `ik_graph` / `run_ik_graph` | 767-771 | `ik_graph_command` | `the_answer` | 值+派生 | `the_answer` | 需要派生+宿主+史 |
| 8 | `controller_value` / `run_controller_value` | 773-783 | `controller_value_command` | `the_answer` | 值+派生+宿主 | `the_answer` | 需要派生+宿主+史 |
| 9 | `new_project` / `run_new_project` | 785-787 | `new_project` | `the_answer` | 值+史+派生+宿主+别 | `the_answer` | 需要派生+宿主+史+别 |
| 10 | `add_model` / `run_add_model` | 789-791 | `add_model` | `the_answer` | 值+史+派生+宿主 | `the_answer` | 需要派生+宿主+史 |
| 11 | `move_model` / `run_move_model` | 793-801 | `move_model` | `the_answer` | 值+史+派生 | `the_answer` | 需要派生+宿主+史 |
| 12 | `open_motion` / `run_open_motion` | 803-805 | `open_motion` | `the_answer` | 值+史+派生+宿主 | `the_answer` | 需要派生+宿主+史 |
| 13 | `open_camera` / `run_open_camera` | 807-812 | `open_camera` | `the_answer` | 值+史+派生+宿主 | `the_answer` | 需要派生+宿主+史 |
| 14 | `open_project` / `run_open_project` | 814-817 | `open_project` | `the_answer` | 值+史+派生+宿主+别 | `the_answer` | 需要派生+宿主+史+别 |
| 15 | `save_project` / `run_save_project` | 819-822 | `save_project` | `the_answer` | 值+宿主 | `the_answer` | 需要派生+宿主+史 |
| 16 | `export_baked_vmd` / `run_export_baked_vmd` | 824-828 | `export_baked_vmd` | `the_answer` | 值+派生+宿主 | `the_answer` | 需要派生+宿主+史 |
| 17 | `export_camera` / `run_export_camera` | 830-836 | `export_camera` | `the_answer` | 值 | `the_answer` | 需要派生+宿主+史 |
| 18 | `dump_bones` / `run_dump_bones` | 838-846 | `dump_bones` | `the_answer` | 值+派生+宿主 | `the_answer` | 需要派生+宿主+史 |
| 19 | `set_frame` / `run_set_frame` | 848-855 | `set_frame` | `the_answer` | 值+派生 | `the_answer` | 需要派生+宿主+史 |
| 20 | `select_bone` / `run_select_bone` | 857-867 | `select_bone` | `the_answer` | 值+派生 | `the_answer` | 需要派生+宿主+史 |
| 21 | `pick` / `run_pick` | 869-877 | `pick` | `the_answer` | 值+派生 | `the_answer` | 需要派生+宿主+史 |
| 22 | `select_model` / `run_select_model` | 879-881 | `select_model` | `the_answer` | 值 | `the_answer` | 需要派生+宿主+史 |
| 23 | `edit_pose` / `run_edit_pose` | 883-899 | 无 | `preview_pose_component` / `edit_pose`、`the_answer` | 值+史+派生 | `the_answer` | 需要派生+宿主+史 |
| 24 | `edit_morph` / `run_edit_morph` | 901-913 | `hold_morph_weight` | `the_answer` | 值+史+派生 | `the_answer` | 需要派生+宿主+史 |
| 25 | `edit_camera` / `run_edit_camera` | 915-931 | 无 | `preview_camera_component` / `edit_camera`、`the_answer` | 值+史+派生+宿主 | `the_answer` | 需要派生+宿主+史 |
| 26 | `keypose` / `run_keypose` | 933-942 | `keypose` | `the_answer` | 值+史+派生 | `the_answer` | 需要派生+宿主+史 |
| 27 | `camera_set_key` / `run_camera_set_key` | 944-954 | 无 | `camera_set_key(session, read.verdict, …)`、`the_answer` | 值+史+派生 | `the_answer` | 需要派生+宿主+史 |
| 28 | `set_key_curve` / `run_set_key_curve` | 956-966 | `set_key_curve` | `the_answer` | 值+史+派生+别 | `the_answer` | 需要派生+宿主+史+别 |
| 29 | `set_controller_value` / `run_set_controller_value` | 968-980 | `set_controller_value` | `the_answer` | 值+史+派生+别 | `the_answer` | 需要派生+宿主+史+别 |
| 30 | `push_checkpoint` / `run_push_checkpoint` | 984-995 | `push_the_checkpoint` | 无（自己拼 JSON） | 史 | 无 | 需要史 |
| 31 | `undo` / `run_undo` | 997-999 | `undo` | `the_answer` | 值+史+派生 | `the_answer` | 需要派生+宿主+史 |
| 32 | `redo` / `run_redo` | 1001-1003 | `redo` | `the_answer` | 值+史+派生 | `the_answer` | 需要派生+宿主+史 |
| 33 | `set_preview` / `run_set_preview` | 1005-1007 | `set_preview` | `the_answer` | 值+派生 | `the_answer` | 需要派生+宿主+史 |
| 34 | `set_render_device` / `run_set_render_device` | 1009-1012 | `set_render_device` | `the_answer` | 宿主 | `the_answer` | 需要派生+宿主+史 |
| 35 | `reset_physics` / `run_reset_physics` | 1014-1016 | `reset_physics` | `the_answer` | 值+派生 | `the_answer` | 需要派生+宿主+史 |
| 36 | `switch_physics` / `run_switch_physics` | 1018-1025 | `switch_physics` | `the_answer` | 派生+宿主 | `the_answer` | 需要派生+宿主+史 |
| 37 | `play_pause` / `run_play_pause` | 1029-1048 | `playing`、`note_the_playback`、`note_what_this_call_did` | `the_state(session)` | 派生+宿主+史 | 自己拼 JSON + `the_state` | 需要派生+宿主+史 |
| 38 | `cancel_export` / `run_cancel_export` | 1050-1052 | `cancel_export` | `the_answer` | 宿主 | `the_answer` | 需要派生+宿主+史 |
| 39 | `discard_candidate_pose` / `run_discard_candidate_pose` | 1054-1058 | `discard_candidate_pose` | `the_answer` | 值 | `the_answer` | 需要派生+宿主+史 |
| 40 | `move_view` / `run_move_view` | 1060-1076 | `move_view` | `the_answer` | 值 | `the_answer` | 需要派生+宿主+史 |
| 41 | `attach_view` / `run_attach_view` | 1078-1088 | `attach_view` | `the_answer` | 值 | `the_answer` | 需要派生+宿主+史 |
| 42 | `switch_panel` / `run_switch_panel` | 1090-1100 | `switch_panel` | `the_answer` | 值 | `the_answer` | 需要派生+宿主+史 |
| 43 | `build_ik_graph` / `run_build_ik_graph` | 1102-1113 | `build_ik_graph` | `the_answer` | 值+史+派生 | `the_answer` | 需要派生+宿主+史 |
| 44 | `build_controllers` / `run_build_controllers` | 1115-1128 | `build_controllers`、`model_index_of`、`ik_graph` | `the_answer` | 值+史+派生 | `the_answer` | 需要派生+宿主+史 |
| 45 | `collapse_controllers` / `run_collapse_controllers` | 1130-1137 | `collapse_controllers`、`model_index_of`、`ik_graph` | `the_answer` | 值+史+派生 | `the_answer` | 需要派生+宿主+史 |
| 46 | `render_display` / `run_render_display` | 1139-1155 | `display_options`、`overlay`、`render_display` | `the_answer` | 值 | `the_answer` | 需要派生+宿主+史 |
| 47 | `select_row` / `run_select_row` | 1157-1167 | `select_row` | `the_answer` | 值+派生 | `the_answer` | 需要派生+宿主+史 |
| 48 | `delete_model` / `run_delete_model` | 1169-1175 | `delete_model` | `the_answer` | 值+史+派生 | `the_answer` | 需要派生+宿主+史 |
| 49 | `select_key` / `run_select_key` | 1177-1185 | `select_key` | `the_answer` | 值+史+派生 | `the_answer` | 需要派生+宿主+史 |
| 50 | `delete_key` / `run_delete_key` | 1187-1189 | 无 | `delete_key(session, read.verdict, …)`、`the_answer` | 值+史+派生 | `the_answer` | 需要派生+宿主+史 |
| 51 | `step_frame` / `run_step_frame` | 1191-1198 | `step_frame` | `the_answer` | 值+派生+宿主 | `the_answer` | 需要派生+宿主+史 |

## 4 计数

### 4.1 判定（动作 ∪ 信封）

| 判定 | 行数 | 是哪几行 |
| --- | --- | --- |
| 能（三份值 + 参数就够） | 1 | `log` |
| 需要史 | 1 | `push_checkpoint` |
| 需要派生+宿主+史（不含值） | 6 | `state`、`appearance`、`set_render_device`、`switch_physics`、`play_pause`、`cancel_export` |
| 需要派生+宿主+史（含值） | 38 | 其余 |
| 需要派生+宿主+史+别（含值） | 5 | `digest`、`new_project`、`open_project`、`set_key_curve`、`set_controller_value` |

四类各行多少行（同一行可属多类，所以和不是 51）：

| 类 | 行数 |
| --- | --- |
| 派生 | 49 |
| 宿主 | 49 |
| 史 | 50 |
| 别 | 5 |
| （另：值 43、能 1） | |

`史` 50 行、`宿主` 49 行的原因不是这些行都在写史或在读宿主，而是信封：46 行的答案经 `the_answer(session, …)` 落到 `the_state(session)`，`the_state` 读 `derived_`、`the_project_->save_point()`、`the_render_device()`、`project_path()`、`undo_stack()`（`readings.cpp:42`,`:51`,`:52`,`:60`,`:65`,`:124`）。

### 4.2 只看动作（去掉信封）

| 动作所需 | 行数 | 哪几行 |
| --- | --- | --- |
| 无 | 1 | `log` |
| 值 | 7 | `export_camera`、`select_model`、`discard_candidate_pose`、`move_view`、`attach_view`、`switch_panel`、`render_display` |
| 值+派生 | 9 | `model_usage`、`evidence`、`ik_graph`、`set_frame`、`select_bone`、`pick`、`set_preview`、`reset_physics`、`select_row` |
| 值+宿主 | 1 | `save_project` |
| 值+宿主+派生 | 4 | `controller_value`、`export_baked_vmd`、`dump_bones`、`step_frame` |
| 值+史+派生 | 13 | `move_model`、`edit_pose`、`edit_morph`、`keypose`、`camera_set_key`、`undo`、`redo`、`build_ik_graph`、`build_controllers`、`collapse_controllers`、`delete_model`、`select_key`、`delete_key` |
| 值+史+宿主+派生 | 4 | `add_model`、`open_motion`、`open_camera`、`edit_camera` |
| 值+别+派生 | 1 | `digest` |
| 值+别+史+派生 | 2 | `set_key_curve`、`set_controller_value` |
| 值+别+史+宿主+派生 | 2 | `new_project`、`open_project` |
| 史 | 1 | `push_checkpoint` |
| 宿主 | 2 | `set_render_device`、`cancel_export` |
| 宿主+派生 | 2 | `switch_physics`、`appearance`（其中 `appearance` 的宿主是画面那一格：题面口径归派生，`spec.md:68` 归宿主） |
| 史+宿主+派生 | 2 | `state`、`play_pause` |

动作层里出现 `值` 的 43 行、`派生` 的 39 行、`宿主` 的 17 行、`史` 的 24 行、`别` 的 5 行。`appearance` 那一格按两种口径各算一次：按题面（画面归派生）宿主是 16 行、派生是 40 行；按 `spec.md:68`（画面归宿主）是上列那 17 / 39。

### 4.3 一句话读数

只按动作算，51 行里有 8 行（`log` 加 7 行纯值）不碰三份值以外的东西；一旦把答案信封算进去，只剩 2 行（`log`、`push_checkpoint`）不需要派生与宿主。判定里同时出现 `史` 与 `宿主` 的是 49 行（除 `log`、`push_checkpoint` 之外的全部），其中 46 行这一半是从 `the_answer` 那一句来的，两条路的落点都是同一个函数：`the_state(session)`。

## 5 别的：逐条原文

这一节只放四类都装不下的东西。每条给原文、给谁用到（行号）、以及我读到的它是什么。

### 5.1 借条：会话把自己装进一格，再递给算子

`src/operators/interaction_context.h:85-90`

```
struct WritingContext {
    explicit WritingContext(Session &the_session) : read(the_session), session(the_session) {}

    ReadingContext read;
    Session &session;
};
```

`src/session/session_borrow.h:33-38`

```
  private:
    AppSession &session_;
    std::string surface_;
    std::string operator_name_;
    AppSessionDigests digests_;
    mmdm::WritingContext ticket_;
```

`src/session/app_session.h:742`

```
    std::unique_ptr<SessionBorrow> borrow_;
```

用到它的行：`digest`（`session_rows.cpp:728` `WritingContext ctx(session);`）、`set_controller_value`（`app_session_keys.cpp:94`）、`set_key_curve`（`app_session_keys.cpp:157`）；`new_project` / `open_project` 在换层时经 `swap_the_project` 重新指向它（`app_session.cpp:490-491`）。

判读：借条不是三份值里的任何一份，也不是从三份值派生出来的东西；它是会话自身的引用（`Session &`，`AppSession &`）被装进结构体再当参数递回去。0060 否掉的第二种写法（收一个 Context）与它是同一件事；`0060:11` 说的是「有了它就等于把会话包一层再送进签名，包一层挡不住任何东西」。表里给 `digest`/`set_key_curve`/`set_controller_value`/`new_project`/`open_project` 打 `别` 就是这一格。

### 5.2 层指回会话

`src/session/gizmo_session.h:214-215`

```
    void set_the_operator_session(mmdm::Session &face) { the_operator_session_ = &face; }
    mmdm::Session &the_operator_session() const { return *the_operator_session_; }
```

`src/session/gizmo_session.h:431`

```
    mmdm::Session *the_operator_session_ = nullptr;
```

`src/session/app_session.cpp:478` 与 `src/session/project_layer.h:21-23`

```
ProjectLayer::Hosting AppSession::the_layer_hosting() { return ProjectLayer::Hosting{*this}; }
```

```
    struct Hosting {
        mmdm::Session &the_operator_session;
    };
```

调用点：`app_session_load.cpp:118`、`:175`（`new_project` 与 `open_project` 两行必经）。

判读：工程层（`the_project_`）与拾取会话（`gizmo()`）里各存着一个指回会话的引用。它们不是三份值，也不是宿主的格；它们是「会话被谁指着」这件事本身，而三份值的正交并里没有「指回自己」这一格。这两处不在这 51 行的 `session.` 名单里，但 `new_project` / `open_project` 的整个动作是经它们完成的。

### 5.3 写回缝的判词格

`src/session/timeline.h:795` 与 `:902`

```
    const CarrierVerdict &carrier() const { return carrier_; }
```

```
    CarrierVerdict carrier_;
```

写入点（二跳）：`edit_actions.cpp:98`、`:110`、`app_session_edit.cpp:563`、`gizmo_session_keypose.cpp:222`、`:239`、`gizmo_session_panel.cpp:101`，形如

```
    result.edit = apply_edit_request(timeline(), edit, &timeline().carrier());
```

判读：写回缝要把「这一次写回拿出来的是不是原来那一份字节」说给调用者，而它说的话落在会话自己的一格上（`carrier_`）。它不是三份值，也不是从三份值算出来的；它是写这一件事的答案，被留在了会话上。经写回缝写编辑数据的那几行都在第二跳摸到它，本表一跳口径没有把 `别` 记到它们头上；二跳能点名的至少四行是 `edit_pose`（`gizmo_session_panel.cpp:101`）、`edit_morph`（`app_session_edit.cpp:563`）、`keypose`（`gizmo_session_keypose.cpp:222`、`:239`）、`delete_key`（`edit_actions.cpp:98`、`:110`），把它们算进去，`别` 从 5 行变成 9 行。直接调 `take_the_edit` 的那些写行（`build_ik_graph`、`build_controllers`、`collapse_controllers`、`move_model`、`add_model`、`open_motion`、`open_camera`、`open_project`、`new_project`、`delete_model`）不经过这一格。

### 5.4 进程级计数器

`src/operators/session_rows.cpp:720` 与 `:753`

```
        const long long digests_before = content_digests_computed();
```

```
        digest.content_digests = content_digests_computed() - digests_before;
```

`src/session/phase_ledger.cpp:15-18` 与 `:59`

```
Accumulator &accumulator() {
    static Accumulator one;
    return one;
}
```

```
long long content_digests_computed() { return accumulator().content_digests; }
```

判读：`digest` 这一行的答案里有一格（`content_digests`）来自进程级 static，不来自三份值、不来自参数、也不来自派生存储。它不是「会话」，于是 0060 那条机制（会话只能从参数来）挡不住它；它也不是任何一份值。这是本普查里唯一一处「答案的输入既不是值也不是参数」的地方。

### 5.5 一处不算「别」但要说明的：`timeline_session().last_error()` 与 `log_`

`set_frame`、`step_frame`、`dump_bones`、`select_key` 读 `timeline_session().last_error()`（`app_session_edit.cpp:42`、`:67`、`app_session_readings.cpp:378`、`app_session_keys.cpp:47`）；帧缓存那条路还往 `log_` 里写（`timeline.cpp:1129`、`timeline_edit.cpp:200`）。我把它们归 `派生(判词)`：它们是会话自己的「上一句说了什么」，与 `the_verdict_` 是同一件事的第二处（`spec.md:68` 把「上一句错」归宿主）。表里没有单独列出这一格，是因为它已经落在 `timeline_session()` 这个名字下面。

## 6 三条横切读数（本表的三个空档）

### 6.1 信封是同一个函数，46 行共用

`session_rows.cpp:56`

```
    result.data_json = session_state_json(session, surface, (evidence != nullptr && outcome.ok) ? evidence : nullptr,
```

`session_state_json.cpp:119-124`

```
std::string session_state_json(const AppSession &session, const std::string &surface, const AppEvidence *evidence,
                               const AppAppearance *appearance, const AppDigest *digest, const AppIkGraph *ik_graph,
                               const AppControllerValue *controller, const SessionModelUsage *model_usage) {
    return session_state_json(the_state(session), surface, evidence, appearance, digest, ik_graph, controller,
                              model_usage);
}
```

写编辑数据的那些 AppSession 方法走的是另一条同源的收尾：`finish(std::move(outcome), the_state(*this), &the_verdict_)`（`the_answer.cpp:50`；46 行里绝大多数行的信封在它自己的实现体里就是这一句）。

### 6.2 一次写落在三处：值、史、派生

`timeline_digest.cpp:579-588`

```
void TimelineSession::take_the_edit(EditData edit, const EditDelta &delta) {
    undo_stack_.note_the_delta_of_this_scope(delta);
    land_the_value(std::move(edit), delta);
}

void TimelineSession::land_the_value(EditData edit, const EditDelta &delta) {
    edit_ = std::move(edit);
    derived_.row_model.the_value_moved_to(edit_.identity(), delta);
}
```

表里动作含 `值+史` 的共 21 行。其中 18 行是写编辑数据：`add_model`、`move_model`、`open_motion`、`open_camera`、`open_project`、`new_project`、`edit_pose`、`edit_morph`、`edit_camera`、`keypose`、`camera_set_key`、`set_key_curve`、`set_controller_value`、`build_ik_graph`、`build_controllers`、`collapse_controllers`、`delete_model`、`delete_key`；它们含 `史` 与 `派生` 的出处就是这两句——写编辑数据这一次动作本身就要写编辑史的那一格（未认领的增量）与派生存储的那一格（行模型）。另 3 行是 `undo`/`redo`（经 `land_the_value`，`timeline_edit.cpp:181`）与 `select_key`（写的是视图与游标，读史那两格只为写句子）。`push_checkpoint` 是唯一只写史的（`timeline_digest.cpp:590-601`）。

### 6.3 取会话的两条路：friend 与下转

`app_session.h:567-577`

```
  private:
    friend struct SessionRows;
    //  这三份读数的实现住在 session/readings.cpp：它们是关于这一份会话的三份值与宿主那一份派生存储的函数，
    //  于是它们读得到联合在外面看不见的那几格（派生存储、存盘点、渲染设备），而会话上不再有同名的方法。
    friend AppState the_state(const AppSession &session);
    friend AppStateStamp the_state_stamp(const AppSession &session);
    friend const RowModel &the_row_model(const AppSession &session);
```

`session_operator_list.cpp:48-50`

```
                op.set_the_implementation([&impl](const Params &params, WritingContext &context) {
                    return impl.run(static_cast<AppSession &>(context.session), context.read, params);
                });
```

`session_rows.cpp:457`、`:565`、`:601`

```
    const AppSession &session = static_cast<const AppSession &>(ticket.session);
```

```
    const AppSession &session = static_cast<const AppSession &>(read.session);
```

判读：48 个写行能拿到 `AppSession &` 的路，是口那一处对抽象面 `Session &` 的下转；3 个自由读数能读到会话私有格的路，是 `friend`。0060 要的机制是「会话只能从参数来」，而今天参数里来的是一张指向会话的引用（借条）再下转回具体类型——这正是本普查要量的那件事。`session_decls.h:44-49` 是这条路的另一端：

```
struct SessionWritingImpl {
    explicit SessionWritingImpl(OperatorResult (*the_run)(AppSession &, const ReadingContext &, const Params &))
        : run(the_run) {}

    OperatorResult (*run)(AppSession &, const ReadingContext &, const Params &);
};
```

## 7 复现命令

```
git -C . rev-parse --abbrev-ref HEAD            # exp/e2-census
wc -l src/operators/session_rows.cpp            # 1254
wc -l src/operators/session_decls.cpp           # 978（无实现体）
sed -n '1201,1251p' src/operators/session_rows.cpp | grep -c 'SessionDeclImpl k'   # 51
grep -c 'static OperatorResult run_' src/operators/session_rows.cpp                # 48
grep -c '^OperatorResult run_' src/operators/session_rows.cpp                      # 3
grep -c 'the_answer(session' src/operators/session_rows.cpp                        # 47 处调用（46 行）
grep -n 'friend struct SessionRows' src/session/app_session.h                      # 568
grep -n 'static_cast<AppSession &>(context.session)' src/operators/session_operator_list.cpp  # 49
```

逐行的成员抽取与逐成员的一跳格是用一次性脚本对 `session_rows.cpp` / `app_session*.cpp` / `app_export.cpp` / `readings.cpp` / `edit_actions.cpp` / `the_readings.cpp` 做的花括号配对扫描；脚本没有留在仓库里（它只是取证工具，不是产物）。
