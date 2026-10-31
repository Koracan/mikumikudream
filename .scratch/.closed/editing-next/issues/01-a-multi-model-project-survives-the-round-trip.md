# 01: 多模型工程打开再存回，一个模型都不丢

**What to build:** 会话装载读全部模型，不再按名字拒绝多于一个；存盘写全部模型，不再把它截到一个。这一票只解决"装得下、存得住"：除当前模型以外的模型能装、能求值、能进物理、能画出来、能被存回，但选不中、改不动（那是 05 之后的事）。

**Blocked by:** 无

**Status:** resolved

- [x] 一份两模型工程打开成功，读数报出模型数 2，两份 reference 都点名
- [x] 打开再存回，工程文件的 `scene.models` 两段逐字节相同（含 `reference`、`motion_source`、`transform`、整份 `motion`）
- [x] 第二个模型在装配里出现、在物理里被推：它的刚体进的是同一个世界
- [x] 编辑仍只落在当前模型：在第一个模型上落一个键之后，第二个模型的 motion 一个字节没变
- [x] 只有一份模型时行为与今天逐格相同（既有判据一条都不红）
- [x] 装载时两份 reference 都对不上时按名拒绝，不静默跳过其中一份

## 今天的样子

`src/session/timeline.cpp:215-220` 直接按名拒绝，理由写死 "the session is single-instance, ctx.active_model is always 0"；`src/session/timeline_edit.cpp:332-342` 存盘 `doc->models.resize(1)`，第二个模型以后整段消失。两处都没有判据看着（`tests/` 里 `single-instance` 零命中），所以这一条是全批唯一的数据丢失。

## 判不了什么

- "两个模型真的互相碰撞"这一条物理结论不在本票：本票只判第二个模型的刚体进了世界（读数报出刚体数），碰撞由物理那一族既有的样机与读数回答。
- 本票不判"选中第二个模型"：那要等 05。

## Comments

### 做了什么

装载（`src/session/timeline.cpp`）：删掉"多于一个模型就按名拒绝"那道闸；按 `project_.models` 的顺序逐个读 reference，每个实例拿到自己的 `transform` 与整份 `motion`；每一份的 `motion.max_frame` 由它自己的骨 / 形态 / IK 键重算（`timeline_detail::max_motion_key_frame`，`true_max_key_frame` 也改读这一处，一处事实一处来源）。任何一份读不出来时，把所有读不出来的 reference 连同 `scene.models[i]` 与解析后的路径一起点名拒绝；不静默只装能读的那几份。每个模型的 warnings 都进日志，装载日志点名模型数与每一份 reference。

存盘（`src/session/timeline_edit.cpp`）：`fill_project_document` 不再 `resize(1)`，按 `scene_.models` 逐份写回 `transform` 与 `motion`；`reference` / `motion_source` 只在文件里没有时（`--model` 那条来路）现算。`ProjectEvidence` 的单个 `model_reference` 改成 `model_references` 列表（打开证据与存盘证据都填全），`src/session/app_session_load.cpp` 三处读列表的第一份。

读数（`src/session/timeline.h` / `timeline_run.cpp`）：`TimelineRun.instances` 从 JSON 里写死的 1 改成场景里的模型数；新增 `physics_bodies` = 步进器报告里装配进去的刚体数（`TimelineSession::physics_report()`，没有步进器时是空报告）；`project.model_references` 是整份文档的 reference 列表，`model_reference` 保留为列表的第一项（同一个事实的读者，不是第二份状态）。

### 判据在哪

新模块 `tests/test_248_a_multi_model_project_survives_the_round_trip.py`（10 例，全绿）。无窗口：除编辑那一臂用一台 `mmdm.exe --session start`（不链 Qt，`tests/windowless_host_support.py`）之外，全部是 `timeline_dump` 的跑；样机是现成的 `collision-pair.pmx` / `collision-pair.b.pmx` / `collision-pair.vmd`，两模型工程由产品自己的存盘再文本复制 `scene.models` 那一段造出来（没有第二套"把模型塞进场景"的机制）。期望值来自资产（`tests/fixture_bytes.py` 自己解析 PMX 的 `rigid_bodies` 数）与产品自己写下的字节。

1. 第一格 → `TheSceneHoldsEveryModelTest.test_two_models_open_and_the_reading_names_both_references`：`instances=2`，`project.model_references` 逐个等于文件里的两份 reference。单模型那一臂是 `test_one_model_still_reads_as_one`（`instances=1`，一份 reference）。
2. 第二格 → `TheRoundTripKeepsEveryModelTest.test_save_load_save_keeps_both_model_segments_byte_for_byte`：产品把两模型工程打开写回一次，再打开写回一次，两次 `scene.models[i]` 的字节逐段相同，且每段都还有 `reference` / `motion_source` / `transform` / `motion`；`test_the_whole_document_is_a_fixed_point` 是整份文件的同一条。比的不是手工拼的那一份：两次都是产品的输出。
3. 第三格 → `TheSecondModelJoinsTheWorldTest.test_the_world_holds_the_bodies_of_both_models`：`physics_bodies` 等于两份资产各自的 `rigid_bodies` 数之和（2 + 2 = 4，数字由 PMX 字节自己解析）；单模型臂是 `test_one_model_world_holds_only_its_own_bodies`（2）。`profile=stable`、`physics_advanced=true` 是这条判据的前提。
4. 第四格 → `TheEditLandsOnTheCurrentModelOnlyTest.test_a_key_on_the_first_model_leaves_the_second_model_byte_for_byte`：没有窗口的宿主上 `open_project`、`set_frame 5`、`select_bone 0`、`edit_pose px=1.5`（撤销栈 +1）、`save_project`；第一段变了（编辑真的落下了），第二段逐字节没变。
5. 第五格：单模型臂（上面两条）与既有判据的窄跑（见下）。
6. 第六格 → `TheUnreadableReferenceIsRefusedByNameTest` 三条：两份 reference 都对不上（点名两份）、只有第二份对不上（点名它、不静默只装第一份）、只有第一份对不上（点名它，不拿第二份顶上）。

### 先红后绿

坏法「装载按名拒绝多模型 / 存盘截到 1」（= 基线 `cdb0bc30` 的两处），跑同一条命令：

```
mise run test --no-build --pattern test_248_a_multi_model_project_survives_the_round_trip -j 4
[RESULT] passed 2, failed 8, errored 0, skipped 0, unknown 0
#20261027T102819Z-pattern-j4 ... counts: cases=10 passed=2 failed=8 ... => not green [header verdict=product-red: the product was judged red (there is a failure or an error)]
[CASE] ...TheEditLandsOnTheCurrentModelOnlyTest.test_a_key_on_the_first_model_leaves_the_second_model_byte_for_byte status=fail reason=[FAIL] the project file has 2 model instances: multiple instances are out of scope here (the session is single-instance, ctx.active_model is always 0)- loading is refused rather than silently using only the first one
[CASE] ...TheRoundTripKeepsEveryModelTest.test_save_load_save_keeps_both_model_segments_byte_for_byte status=fail reason=[FAIL] the project file has 2 model instances: ... loading is refused rather than silently using only the first one
[CASE] ...TheRoundTripKeepsEveryModelTest.test_the_whole_document_is_a_fixed_point status=fail reason=[FAIL] the project file has 2 model instances: ... loading is refused rather than silently using only the first one
[CASE] ...TheSceneHoldsEveryModelTest.test_two_models_open_and_the_reading_names_both_references status=fail reason=[FAIL] the project file has 2 model instances: ... loading is refused rather than silently using only the first one
[CASE] ...TheSecondModelJoinsTheWorldTest.test_the_world_holds_the_bodies_of_both_models status=fail reason=[FAIL] the project file has 2 model instances: ... loading is refused rather than silently using only the first one
[CASE] ...TheUnreadableReferenceIsRefusedByNameTest.test_both_references_that_cannot_be_read_are_refused_by_name status=fail reason=[FAIL] the project file has 2 model instances: ... loading is refused rather than silently using only the first one
[CASE] ...TheUnreadableReferenceIsRefusedByNameTest.test_one_unreadable_reference_is_not_silently_skipped status=fail reason=[FAIL] the project file has 2 model instances: ... loading is refused rather than silently using only the first one
[CASE] ...TheUnreadableReferenceIsRefusedByNameTest.test_a_missing_first_reference_is_not_swapped_for_the_second status=fail reason=[FAIL] the project file has 2 model instances: ... loading is refused rather than silently using only the first one
通过的两条是单模型臂：test_one_model_still_reads_as_one / test_one_model_world_holds_only_its_own_bodies
```

产品级反证「装载读全部，存盘只写第一份」（只把 `fill_project_document` 的 `resize` 改回 1，装载保留改好的）：

```
mise run test --no-build --pattern test_248_a_multi_model_project_survives_the_round_trip -j 4
[RESULT] passed 7, failed 3, errored 0, skipped 0, unknown 0
#20261027T102734Z-pattern-j4 ... counts: cases=10 passed=7 failed=3 ... => not green
[CASE] ...TheEditLandsOnTheCurrentModelOnlyTest.test_a_key_on_the_first_model_leaves_the_second_model_byte_for_byte status=fail reason=AssertionError: 1 != 2 : the project the edit starts from already lost a model
[CASE] ...TheRoundTripKeepsEveryModelTest.test_save_load_save_keeps_both_model_segments_byte_for_byte status=fail reason=AssertionError: 1 != 2 : the project that was opened holds 1 model object(s): opening it lost one
[CASE] ...TheRoundTripKeepsEveryModelTest.test_the_whole_document_is_a_fixed_point status=fail reason=AssertionError: 1 != 2 : the first save already lost a model
这一臂里装载、物理、拒绝、单模型那几组仍绿：这一次坏的只有存盘那一半，判据点名的是它
```

还原之后同一条命令（提交 `28c87d88`，`dirty=no`）：

```
mise run test --no-build --pattern test_248_a_multi_model_project_survives_the_round_trip -j 4
[RESULT] passed 10, failed 0, errored 0, skipped 0, unknown 0
#20261027T103116Z-pattern-j4 ... counts: cases=10 passed=10 failed=0 errored=0 skipped=0 unknown=0 => green [header verdict=green: the run judged and nothing is red]
```

既有判据的窄跑（同一个提交，`-j 4`，一次跑）：

```
mise run test --no-build --pattern 'test_248_a_multi_model_project_survives_the_round_trip|test_20_project_file|test_15_timeline|test_103_world_start_points|test_111_one_world_machinery_two_policies|test_121_the_digest_operator|test_59_window_wiring|test_60_file_actions|test_34_session_camera|test_36_session_honesty|test_89_session_source_group' -j 4
#20261027T103652Z-pattern-j4 @4df620da ... counts: cases=120 passed=120 failed=0 errored=0 skipped=0 unknown=0 => green
```

整档快档没有跑：那是收尾那一步（调度者做）。

### 判不了什么

- 两个模型真的互相碰撞：本票只判第二个模型的刚体进了同一个世界（装配读数 `physics_bodies`）；碰撞由物理那一族既有的样机与读数回答。
- 选中 / 编辑第二个模型：当前模型仍是 0，那是 05。
- 第二个模型的时间轴末尾：`scene_.timeline.end` 仍按当前模型（0）的键加相机键算。第二份动作比第一份长时，超出的帧这一段仍到不了；"派生量跟着当前模型走"是 09。
- 第二个模型画不画得出来（像素、上传）：那是 11 与既有渲染判据的地盘；本票只保证它装进了场景与物理世界。
- `scene.models[i].transform` 里的未知成员：工程格式里 `transform_unknown` 只有全文档一份（`project_read` 每个模型覆盖同一格），这是既有形状，本票不动；本票判的是已知字段（reference / motion_source / transform / motion）逐字节往返。

### 越界与跨票

- `src/session/app_session_load.cpp` 3 处（模型路径解析、`project_reference_note_`、存盘那句话说哪个 reference）从 `model_reference` 改成读 `model_references` 的第一份：那格已不存在，是这次改名的必要一路。05 会碰这个文件（当前模型），合并时以 05 的当前模型格为准。
- `src/session/timeline.h` / `timeline_run.cpp` 多出 `instances` / `physics_bodies` / `model_references` 三格读数：`instances` 原先是 JSON 里写死的 1，现在是场景的模型数。09/11 若给派生量加模型维度，读的是同一格（不要另立一格）。
- `tests/window_ledger.py` 的 `WINDOWLESS_HOST_MODULES` 加了一条（本模块没有窗口，只有一台不链 Qt 的宿主）；`WINDOW_COLD_START_BUDGETS` 与 `WINDOW_HOST_REASONS` 一个字节没动（那两个表是 03/04 的地盘）。
- 第二份模型的 `motion.max_frame` 在装载时按它自己的键算（一处派生），模型 0 仍旧被 `true_max_key_frame()` 覆盖成"键 + 相机键"的 live 值——这一条与今天逐格相同；把两者统一是 09。
- `timeline_run.cpp` 的 JSON 里 `project.model_reference` 留着（= `model_references` 的第一项，序列化时现读），这样已有的读者不因为多模型而少一格；它不持第二份状态。
