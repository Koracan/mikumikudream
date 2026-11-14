# 10i 探针逐族审计

二十族逐族落类。结论先说：七族删掉（141 步，器械 483 → 342 步），十三族留下；留下的每一族在下面都有一句
"门为什么够不到"。其中三族（graphs、loaders、motion-loaders）是"门够得到、但这一票没删"——它们的 python
后继用例还没写，删了就会把没人看着的不变量丢掉，所以留给下一手（第 6 节写清各自缺哪一条）。

分类的口径：

- 类一：`mmdm python` / 算子调用口 / 控制端口够得到 → 删探针，换成 python 用例。控制端口的一次请求就是一段脚本、一层最外层作用域，所以"一层最外层作用域"这件事在门这一侧也是可判的。
- 类二：只有进程内能判 → 留。理由是门没有那一格读数，不是"暂时没写"。
- 类三：与已有 python 用例重复 → 删，贴用例名。

## 1. 逐族表

| 族 | 步（前） | 类 | 证据 |
| --- | --- | --- | --- |
| state | 2 | 三 | 与 test_427 `test_the_save_moved_nothing` / `test_the_content_came_back` 重复：保存点、脏位、工程路径已是那两条读的格（这一票在它们里补了三行）。 |
| digest | 6 | 一 | `digest` / `content_digest` / `timeline` 都是算子，答案里就有 scope、value、start/end/fps/pinned/camera_keys；换成 test_432 `test_the_digest_names_the_scope_it_was_asked_for`。 |
| ledger | 3 | 一 | `derived_store` 与 `derived_store_budget` 的答案就是那本账；换成 test_432 `test_the_store_account_names_the_store`。 |
| account | 23 | 一 | `push_checkpoint` 的答案带着 deltas/checkpoint/label/undo_depth，`undo` 的答案带着 label/deltas；换成 test_432 `test_the_checkpoint_carries_the_deltas_it_wrote`。 |
| world | 40 | 一 | `world_diagnostics` 的七个计数、`reset_physics` 的两句拒绝、`set_frame`/`step_frame`/`set_preview` 都在门上；换成 test_432 `test_the_world_is_walked_rewound_and_reset`。 |
| edit-writes | 51 | 一 | 十三个写算子都在表里，落地之后 state 的 edit_identity / history_cell_identity 与 appearance 的 view_key 就是那三格；换成 test_432 `test_every_edit_write_door_lands_its_value`。 |
| history | 16 | 三 | 与 test_431 `test_the_checkpoint_is_the_only_writer_of_a_cell`（一层一段、净变化为零不是一步、脚本里撤销按名拒绝）重复；撤销/重做那半这一票补进了同一条用例。 |
| rows | 6 | 二 | 门没有"这一格被拼过几次"：账只报每格的字节与丢弃次数（`held`/`dropped`），没有 row_model 的建设次数；而"从外面改坏那把键"要拿到 `the_derived_store()`，门只给读数。 |
| rig | 15 | 二 | 同上：`rig.changes`（这一份姿态被算过几次）不在账里；把 `store.rig.frame` 改成 999 更是进程内的手。 |
| writes | 10 | 二 | 收尾丢的那本 notebook（`frames`）只有存储自己会往里记；门没有"往 notebook 里记一条"的调用，于是"最外层收尾把它丢掉"在门上没有前提。 |
| scene | 28 | 二 | 资产缓存的 parse/hit 计数不在 `derived_store` 的账里——那本账自己的 log 说得很清楚：parsed assets 是资产缓存自己的账，站在它外面。 |
| gizmo | 20 | 二 | 指针按下/移动/松开这三支只有器械门（`instrument_begin/move/end_the_gesture`），产品没有接收指针的算子；`store.gesture` 的 builds/hits 也不在账里。 |
| gesture-writes | 43 | 二 | 一次写要落在候选上，而候选只有指针机器会造；产品没有收指针的算子，候选也就无从造起。 |
| picture | 23 | 二 | `pick` 与 `render_frame` 用的是视图里那一对像素（视口尺寸）；门没有写那一对的调用（探针用的是 `instrument_set_the_viewport_pixels`）。 |
| fold | 54 | 二 | 折那一半靠 `pick` 落在 256×256 画布的某个像素上；同一对像素的理由。图片字节那一半是门够得到的（记在这里，未删）。 |
| batch | 16 | 二 | 装好的那批的身份与 sha256 是会话上传账里的两格（`upload_identity`/`upload_batch_sha256`），而没有任何算子印它：`appearance` 的答案只有四格，没有一格是批。 |
| view-writes | 31 | 二 | 门唯一的视图读数是 `appearance.view_key`（画面那把键，不是根身份）；十个调用里 `set_preview`、`play_pause`、`switch_panel`、`discard_candidate_pose` 四个连这把键都不动，而 `playing`/`panels`/根身份没有 state 那一格。 |
| graphs | 48 | 一（未删） | 门够得到（`build_ik_graph`/`build_controllers` 的 hit/constraints/generated/chains、`camera_set_key`、state 的 end_frame、存盘再打开的身份）；后继用例没写。 |
| loaders | 24 | 一（未删） | 门够得到（`open_session` 的几格落在 state/timeline 上、存盘再打开的身份与内容、坏文件的拒绝）；后继用例没写。 |
| motion-loaders | 24 | 一（未删） | 门够得到（`open_motion`/`open_camera`、row_model 的键、state 的 has_motion/end_frame、存盘再打开的身份、拒绝）；后继用例没写。 |

二十族合计：删七族 141 步；留十三族 342 步。

## 2. 删掉的族，各自留下了谁

- state → test_427 `test_the_save_moved_nothing`（保存之后：dirty 假、save_point 就是这一份值的身份、project_path 就是这次存下的那份文件）与 `test_the_content_came_back`（打开之后同样三格）。
- history → test_431 `test_the_checkpoint_is_the_only_writer_of_a_cell`（这一票补了撤销/重做那一臂：深度一格不动、游标回来又回去、帧不动、顶上再重做按名拒绝）。
- digest、ledger、account、world、edit-writes → tests/test_432_the_readings_the_door_answers.py 的五条用例（第 1 节的表里逐族点名）。

三条边界记在这里，免得以后有人以为它们被"顺手"丢掉了：

1. "视图那一格的根身份没动"这类句子，产品由答案类型保证（写面在编译期），门只看得见 view_key；这一类句子不另立判据，删掉。这是测试准则第一节"从外面伪造不出来的那一条，它说明这件行为由结构保证了"的那一类。
2. test_432 的 account 一例不判"被删空的 morph 轨真的离开了动作"：`motion_tracks().size()` 是进程内的格。门这一侧看到的是产品自己说"这一笔写了两次"（deltas=2）与那条轨道上的键已空；两次写这件事仍是产品的读数。
3. digest 一例里 `viewport_batch` 的拒绝保留了下来（"这一层拼不出那批"按名拒绝），所以它没有随探针一起消失。

## 3. 留下的族：门为什么够不到（一句话一条）

- rows：账里没有"拼了几次"，只有字节与丢弃次数，而改坏那把键要拿到存储本身。
- rig：`rig.changes` 不在账里，改坏 `frame` 也是进程内的手。
- writes：notebook 只有存储自己往里记，门没有"记一条"的调用。
- scene：资产缓存的 parse/hit 站在这本账外面。
- gizmo：指针按下/移动/松开三支只有器械门，产品没有接收指针的算子。
- gesture-writes：候选只有指针机器会造。
- picture：视口那一对像素没有产品调用去写。
- fold：折的像素那一半要那一对像素。
- batch：装好的那批的 identity/sha256 没有算子印。
- view-writes：`playing`、`panels` 与视图根身份没有门上的读数，而 view_key 有四格不动。

## 4. 门够得到、这一票没删的三族

graphs、loaders、motion-loaders。它们不是类二：每一格都在答案里。它们没删，是因为后继 python 用例还
没写；现在删就是把 96 步的不变量（graphs 48、loaders 24、motion-loaders 24）从"有人在看"变成"没人看"。
写它们需要的材料已经在门上验证过（这一票的 test_432 就是拿同一套门写的），下一手照着
`build_ik_graph`/`build_controllers` 的 hit 格、`open_session`/`open_motion`/`open_camera` 落在
state/timeline/row_model 上的格、以及存盘再打开的身份，就能一族一条把这三族接走。

## 5. 读数

| # | 读数 | 值 |
| --- | --- | --- |
| 1 | 逐族表 | 第 1 节，二十族逐族一行 |
| 2 | 删掉的族 | `tests/probes/` 少 14 份文件（七族的 .h/.cpp）、`tests/the_shadow_tree_runs.cpp` 的探针表 20 → 13、`instrument done steps=342 failures=0`（基线 483） |
| 3 | 留下的族 | 第 3 节，十条各一句"门为什么够不到"；第 4 节三族写清缺哪条后继 |
| 4 | 三档 + 包 + 接口面 | fast 139/139、self-test 383/383、full 201/201 绿（新增 test_432 五条用例，故 fast/full 各 +5；self-test 不变）；`mise run pack` 绿（77 entries，29467228 bytes，sha256 `748223a1…`；同一棵树上跑两次的 zip 字节差一个（包里那份 build-info 每次写自己的时间），判据只要它绿；`--api-json` 72 / 111 不变 |
| 5 | 同一枚 exe 同输入两次 | `build/shadow_tree_runs.exe` 连跑两次，遮掉产品自己的 `elapsed_ms` 那一格后逐字节相同（945 行） |

`elapsed_ms` 说明：它是 `world_diagnostics` 答案里的计时那一格（产品自报），按测试准则第三节不取钟、不判钟，
所以比对时遮掉；其余每一行逐字节相同。

## 6. 改动清单

- 新增 `tests/test_432_the_readings_the_door_answers.py`：五条用例（存储的账、检查点带几笔、世界、摘要与它的作用域、十三个写算子）。新增用例让 fast 与 full 的用例数各 +5（134 → 139、196 → 201）；self-test 383 不变。三个数都是用例数，不是模块数：删探针不动它们，补 python 用例才动它们。
- `tests/test_427_a_saved_project_opens_on_its_own_identity.py`：`look()` 多记 save_point/dirty/project_path；保存与打开两条用例各多一条断言与一条反证。
- `tests/test_431_the_checkpoint_writes_the_history.py`：多一条撤销/重做的臂与它的反证。
- 删 `tests/probes/probe_the_{state,history,digest,ledger,account,world,edit_writes}.{h,cpp}`。
- `tests/the_shadow_tree_runs.cpp`：探针表 20 → 13，`instrument_rewrite_the_camera_source` 那支器械写者随 history 一起去掉，`instrument_stand_on_the_first_model` 那支（graphs / motion-loaders 还要用）搬进主文件。
- `tests/probes/probe.h`：无删（loaders 仍读 `check_the_state_cells`，`the_count_cell` 仍被四族用）。
- `tests/probes/probe_the_writes.cpp`：量完的 cap 放回默认值（否则后面的族每收一次尾就被小 cap 丢格）。
- `tests/probes/probe_the_scene.cpp`：拒绝那条路径的目录先建出来（否则系统那一句在第一次跑与第二次跑上不同）。

## 7. 判不了什么

- 判不了"探针之间互不影响"：这一票恰好抓到两处（cap 没放回、目录没建出来），两处都修了；但器械仍是一串共用一个进程的探针，先后顺序还会决定别的格。这是器械这种形状的欠账，不是这一票能清掉的。
- 判不了三族（graphs、loaders、motion-loaders）的门后继：见第 4 节。

## 8. 提交

- `7835b99d` tests: a probe puts the store's cap and its scratch directory back where it found them
- `9c033903` tests: the door answers what seven probe families were judging in process（python 用例）
- `4337c598` tests: seven probe families the door already answers are gone（删探针 + 探针表 20 → 13）
- 这份报告单独一条提交。

三条档与器械的读数取自 `4337c598` 那一枚 exe（`build/mmdm.exe` sha256 `49f3035a…`）；`--api-json` 与 pack 取自同一棵树。
