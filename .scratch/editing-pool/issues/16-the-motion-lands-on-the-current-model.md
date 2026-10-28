# 16: 导入动作是给当前模型换一份动作，不是重开会话

**What to build:** 窗口 File 菜单"导入 VMD 动作"那一行把动作装进**当前模型那一份**，不再用"模型路径 + 动作路径"把整个会话重开一遍。换 profile 也不再靠"从两条路径重开"来落地。于是两份模型的场景在导入动作、换 profile 之后仍然是两份模型，另一份的动作一个字节不动。

**Blocked by:** 03（身份与当前模型那一格）, 04（0 份模型合法）

**Status:** resolved

- [x] 两份模型的会话里导入一份动作：模型数仍是 2，当前模型那一份的动作换成导入的（键数、摘要、帧域由读数点名），另一份的动作逐字节不变
- [x] 从工程文件打开的会话里导入动作：落在会话站着的那一份模型上（不是第一份），其它模型与它们的动作不变；0 份模型工程的具名拒绝仍在第四条
- [x] 换 profile 不塌场景：两份模型的会话换 profile 之后两份模型都在、两份动作都在、身份不变（今天换 profile 走 `load(model_path_, motion_path_)`，只剩一份，编辑过的动作也没了）
- [x] 0 份模型的空工程里导入动作：按名拒绝，并且说的是"这个场景里没有可挂动作的模型"，不是"还没有会话"
- [x] 导入动作之后当前模型仍是同一份实例（按身份认，不按位置认），撤销栈不因为导入动作而增长（今天也不增长，本票不改这条）
- [x] 反证：把 `do_open_motion` 改回 `load(model_path_, resolved)`，第一条必红

## 今天的样子

动作本身**已经是每份模型自己持一份**（`src/core/scene.h:471` 的 `ModelInstance::motion`；工程文件里每段模型各带自己的 `motion`；求值、装配、物理、撤销记录都按模型一份）。坏的不是所有权，是**装载入口**：

- `AppSession::do_open_motion`（`src/session/app_session_load.cpp:408-433`）把整个会话按"模型路径 + 动作路径"重开：`load(model_path_, resolved)`。会话里有两份模型时，这一下把场景换成一份；在工程里编辑过的东西一起没。工程文件打开的会话并不走 "there is no model yet" 那条拒绝——`load_project` 把 `model_path_` 填成第一份模型解析后的路径；真正的坏法是：站在第二份模型上导入动作时，它按第一份模型的路径 + 新动作重开，动作落在第一份上，第二份消失。0 份模型的工程里 `model_path_` 才是空的，那一条拒绝（"这里没有可挂动作的模型"）是对的。
- `AppSession::reload_with_profile`（`src/session/app_session_readings.cpp:344-355`）对"不是从工程来的"会话同样走 `load(model_path_, motion_path_)`：换一次 profile 就塌成一份。
- `open_model` 是同一族的第三处，票 15 只改窗口那一行的落点，`open_model` 算子本身的去留记在 `debt.md`。

装一份动作进一份模型的路早就存在：`load_motion_file(path, model, camera_motion, …)`（各处算子都这么用）。本票要的是把它接到**当前模型那一份实例**上，并且让相机键按今天的规矩跟着场景走（VMD 里的相机轨道仍然是会话的，不是模型的）。

## 判不了什么

- 动作的撤销：今天导入动作不进撤销栈，本票不改这条（要改是另一票，得先定"导入动作算不算一次编辑"）。
- 两份模型各挂不同动作时的物理与渲染差别：那是既有装配/物理判据的地盘，本票只判"另一份的动作逐字节不变"。

## Comments

### 做了什么

窗口 File -> 导入 VMD 动作走的仍是 `AppSession::do_open_motion`，但它不再重开会话：

- 拒绝那一格改问"这个场景有没有当前模型"（`current_model().present`），不再问只对模型路径会话有意义的 `model_path_`。0 份模型的工程仍然在这里按名拒绝，句子里说的是没有可挂动作的模型。
- 动作装进当前模型那一份：新增 `TimelineSession::load_motion_into(model, path, error)`，内部用现成的 `load_motion_file` 先读到一份 staging `ModelInstance`，成功之后才写回那一份实例的 `motion`；VMD 的相机轨写进 `scene_.camera_keyframes`（仍然是场景的，不是模型的），其余模型实例一个字节不碰。失败时场景不变。
- 读数的路径格跟着这次装载走：`meta_.motion_path`、`meta_.camera_track_source`、`meta_.camera_keyframes`、`meta_.end_frame`（load record）都换成导入的这一份；工程会话里把当前模型那一段的 `motion_source` 改成导入路径（仍然只在 `timeline` 的装载路径里，不碰 `project_file.cpp`）。carrier 复现自检按当前模型重算，动作范围经 `refresh_after_edit(current_model)` 重算。
- 导入不是编辑：不进撤销栈（与今天一致），并把存盘点落到导入之后（与从前"重开会话"同读法；test_130 的存盘提示因此仍绿）。窗口靠 `session_generation_` 重读那一份挂着的会话。
- 换 profile（`reload_with_profile`）：工程会话仍走 `load_project`、0 份模型仍重开空工程；其余会话走新增的 `TimelineSession::switch_profile`，就地换求值器与步进器、保留场景里的模型 / 动作 / 身份 / 当前模型，按旧语义清掉撤销栈与选择、游标回到起始帧。

### 判据在哪

新模块 `tests/test_282_the_motion_lands_on_the_current_model.py`（5 例）。无窗口宿主；两模型工程由产品自己的存盘 + test_248 的 `with_second_model` 造出，第二份动作再由产品写下的字节接长几帧（与第一份不同）；期望值来自 `tests/fixture_bytes.py` 读的 VMD 字节、产品自己写下的工程字节，以及 `state` 那几格读数。

1. 两份模型、两份不同动作，站在 model 1 上导入：`state.instances=2`、`model_index=1`、`model_reference` 是第二份、`model_identity` 与导入前相同；`undo_depth/undo_cursor` 不变；`end_frame` 是被导入 VMD 的最大键帧。存盘后 `scene.models[0]` 逐字节不变；`scene.models[1]` 的键数按骨 / 形态 / IK / controller 四类等于 VMD 的键数，最大键帧相等，整份 `motion` 等于产品自己从同一份 VMD 装出来的一模型工程里的那一份。
2. 从工程文件打开的会话（站在 model 1）同样落在 model 1，不落回 model 0，模型数仍是 2。
3. 非工程的两模型会话（`open_model` + `open_motion` + `add_model` + 在 model 1 写一个键）换 profile（`toggle_physics`）：`instances=2`、profile 真的换了、当前模型身份不变；存盘后两段模型字节与换之前逐字节相同，身份仍是 [1, 2]。
4. 0 份模型的新工程导入动作：按名拒绝，文本里有 model、没有 "no session"，`instances/has_model` 仍是 0/false。
5. 导入 `camera-only.vmd`：场景的 `scene.camera_keys` 帧序列等于 VMD 的相机键帧序列，model 1 的骨键为 0，model 0 的段不变。

### 先红后绿

红（改动之前的同一份新模块）：

```
mise run test --no-build --pattern test_282_the_motion_lands_on_the_current_model -j 4
[RESULT] passed 1, failed 4, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file)
[FAIL] test_282_the_motion_lands_on_the_current_model.TheMotionLandsOnTheCurrentModel.test_a_project_opened_session_imports_onto_the_model_it_stands_on: AssertionError: 1 != 2 : the session reports instances=1 after standing on model 1
[FAIL] test_282_the_motion_lands_on_the_current_model.TheMotionLandsOnTheCurrentModel.test_an_import_replaces_the_current_models_motion_and_leaves_the_other_segment_alone: AssertionError: 1 != 2 : the session reports instances=1 after standing on model 1
[FAIL] test_282_the_motion_lands_on_the_current_model.TheMotionLandsOnTheCurrentModel.test_switching_profile_keeps_both_models_and_both_motions: AssertionError: 1 != 2 : switching the profile collapsed the scene to 1 model instance(s)
[FAIL] test_282_the_motion_lands_on_the_current_model.TheMotionLandsOnTheCurrentModel.test_the_imported_camera_keys_replace_the_scene_camera_keys: AssertionError: 1 != 2 : importing a camera-only motion collapsed the scene to 1 model instance(s)
```

反证（只把 `do_open_motion` 里的 `session_->load_motion_into(...)` 换回 `load(model_path_, resolved)`，重 build 后跑同一条）：

```
[RESULT] passed 2, failed 3, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file)
[FAIL] test_282_the_motion_lands_on_the_current_model.TheMotionLandsOnTheCurrentModel.test_a_project_opened_session_imports_onto_the_model_it_stands_on: AssertionError: 1 != 2 : the session reports instances=1 after standing on model 1
[FAIL] test_282_the_motion_lands_on_the_current_model.TheMotionLandsOnTheCurrentModel.test_an_import_replaces_the_current_models_motion_and_leaves_the_other_segment_alone: AssertionError: 1 != 2 : the session reports instances=1 after standing on model 1
[FAIL] test_282_the_motion_lands_on_the_current_model.TheMotionLandsOnTheCurrentModel.test_the_imported_camera_keys_replace_the_scene_camera_keys: AssertionError: 1 != 2 : importing a camera-only motion collapsed the scene to 1 model instance(s)
```

绿（还原之后）：

```
mise run test --no-build --pattern test_282_the_motion_lands_on_the_current_model -j 4
[RESULT] passed 5, failed 0, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file)
counts: cases=5 passed=5 failed=0 errored=0 skipped=0 unknown=0 => green
```

窄跑（`--no-build`，`-j 4`）：

```
mise run test --no-build --pattern "test_282_the_motion_lands_on_the_current_model|test_248_a_multi_model_project_survives_the_round_trip|test_253_the_current_model_is_a_cell_that_already_exists|test_258_one_more_model_can_be_added|test_259_the_timeline_derived_quantities_follow_the_current_model|test_268_the_project_carries_model_identity|test_273_the_pool_hands_out_identities|test_277_an_empty_scene_is_a_project|test_20_project_file|test_34_session_camera|test_190_the_row_model_reads_the_disk|test_33_write_back|test_115_switching_and_resetting|test_105_evidence_leaves_the_ordinary_answer|test_102_command_phases|test_125_the_readings_are_their_own_operators|test_123_session_state_shape|test_130_quit_with_save_prompt" -j 4
[RESULT] passed 145, failed 0, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file)
counts: cases=145 passed=145 failed=0 errored=0 skipped=0 unknown=0 => green

mise run test --no-build --pattern "test_03_motion|test_04c_camera|test_10_whole_motion_fold|test_104_edit_digest_once|test_106_the_appearance_leaves_the_ordinary_answer|test_107_nothing_replays_unless_someone_names_it|test_108_the_packaged_texts_say_what_an_ordinary_answer_carries|test_109_the_cost_stops_growing_with_the_project_size|test_110_first_press_shows_the_session|test_112_the_mode_is_a_session_cell|test_114_the_world_keeps_running|test_117_the_real_time_criteria_and_their_anchors|test_118_the_packaged_texts_say_which_copy|test_119_nothing_replays_unless_named_in_real_time|test_121_the_digest_operator|test_122_the_beat_clock_keeps_its_schedule|test_124_session_actions_are_operators|test_126_the_account_and_the_front_end_record|test_127_the_answer_says_it_refused|test_129_one_name_two_paths|test_132_typed_operator_parameters|test_153_the_session_frame_and_its_device|test_24_camera_interp_byte_order" -j 4
[RESULT] passed 148, failed 0, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file)
counts: cases=148 passed=148 failed=0 errored=0 skipped=0 unknown=0 => green

mise run test --no-build --pattern "test_65_physics_in_the_window|test_60_file_actions" -j 4
[RESULT] passed 28, failed 0, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file)
counts: cases=28 passed=28 failed=0 errored=0 skipped=0 unknown=0 => green
```

`mise run lint` 也通过（无输出）。

### 判不了什么

- 两份模型各挂不同动作时的物理与渲染差别不在本模块：装配 / 物理 / 像素各自的既有判据看着它；本模块只判另一份模型的段字节与读数格子。
- 拖拽导入、多选导入不在本票。
- `test_61` 是 full-tier 的窗口 / 渲染探针，本票按约定没有跑 `--tier full`，这里没有它的结论。
- `test_59_window_wiring` 仍有 3 条红，红的原因是基线里"启动时没有会话（`has_session=0`）"这条旧预期，而票 04 之后启动就是一份 0 模型空工程（`has_session=1`）：`FailurePathsTest.test_a_request_that_cannot_run_is_refused_by_name_and_moves_nothing`、`FileDialogInjectionTest.test_the_dialog_only_ever_runs_off_an_injected_answer`、`TheRowLandsOnTheOperatorAndNotOnTheSessionItselfTest.test_the_verdict_is_the_operators_own_refusal`。同一模块的导入 / `load_end` / 注入的 load-time edit 几条已经跟着本票变绿；不动空场景规则（本票边界）。

### 越界与跨票

- 本票在 `src/session/timeline.h` / `timeline.cpp` 新增了两个会话方法：`load_motion_into` 是"把一份动作装进一份模型"的落点（边界允许的那一处）；`switch_profile` 是换 profile 的就地重建。后者超出了"只在装动作那一处碰 timeline"的字面边界，理由是没有别的公开缝能在不重开场景的前提下换求值器与步进器，而重开场景正是本票要消灭的坏法；`app_session_readings.cpp` 仍然只有 `reload_with_profile` 这一处调用它。
- `app_session.h` 没有改：路径格子只更新 `motion_path_`；`model_path_` 仍是会话打开时的模型路径，不再被导入动作读取。
- `project_.models[model].motion_source` 在工程会话导入时更新成导入路径（diagnostic 参考），没有碰 `project_file.cpp`；工程文件里每段仍然带自己的整份 `motion`。
- 没有碰 `open_model` 的动作表 / 导入 PMX 那行（票 15）、删除与重排（05/06）、身份分配器、空场景规则、marker/gizmo/panel 代码。
- `test_130` 一开始因为"导入后算脏"红（导入改成装载后存盘点跟到导入之后），修正后绿；这条与本票"导入不涨撤销栈"的旧语义一致，没有改它的判据。
