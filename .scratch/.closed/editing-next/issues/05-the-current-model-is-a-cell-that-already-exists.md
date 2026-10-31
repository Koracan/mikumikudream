# 05: 当前模型是一格早就存在的格子

**What to build:** 借会话时不再把 `active_model` 与 `selection.model` 钉成 0，让它们由选择回答；编辑写回那一处按它走（撤销那条 seam 已经是这样写的，照它对齐）。散落在各处的 `= 0` 全部改成读这一格。读数报出当前模型的身份（下标与 reference）。

**Blocked by:** 01

**Status:** resolved

- [x] 在一份两模型工程里把选择落到第二个模型：读数报当前模型是它（下标与路径都对）
- [x] 落一个键：键写在第二个模型的 motion 里，第一个模型一个字节没变
- [x] 撤销一次：只回到第二个模型的那一步，第一个模型不动
- [x] 属性面板、姿态读数、拾取、拖拽、叠加层全部跟着当前模型走（它们的答案点名当前模型的骨）
- [x] 只有一个模型时行为与今天逐格相同
- [x] 当前模型的下标越界时具名拒绝，不读成 0

## 今天的样子

`src/session/session_borrow.cpp:38,40` 每次借会话都写 0；`src/session/edit_seam.cpp:291` 编辑写回也钉 0（对比 `:361` 撤销 seam 已按 `restore.model`）。另有十几处显式 `= 0`，全是照抄这一个值。

## 判不了什么

- 本票不判"怎么让用户切换当前模型"（点视口选骨与点行选骨都算，但面板上的模型列表不在这一批）。

## Comments

### 做了什么

这一格就是 `GizmoSelection::model`（没有新加任何一格）。它的唯一读法是 `GizmoSession::model_index()`，
同一个头文件里另有两个读者替每一处点名越界：`the_model()` / `the_model_pose()` 在越界时返回空，
`model_out_of_range_text()` 说清"当前是第几号、场景里有几个实例"——读者拿不到那一份就整条拒绝，不读成 0。

- 借会话（`session_borrow.cpp`）：`ctx_.active_model` 与 `selection_.model` 都读 `state().model_index`。
- 编辑写回（`edit_seam.cpp`）：`EditRequest` 多一格 `model`（与 `BoneKeyRestore::model` 同一个形状），
  `apply_edit_request` 的 `ctx.active_model = request.model`；注入那条 `bypass_direct_write` 也按它写。
  撤销 seam 一个字节没动（它早就按 `restore.model`）。所有调用点都填了 `model`：gizmo 的
  `setkey` / `delkey` / `keypose` / `panel_edit` 四处填 `model_index()`，`ik_takeover` 请求带上选择的那一格，
  会话侧的 `delete_key` 与 `set_controller_value` 填 `current_model()`。
- 选择落点：`select_bone` 多一个可选 `--model`（gizmo op 的拼法是 `select:<model>:<bone>`，老拼法
  `select:<bone>` 仍是"落在当前模型"）。越界按名拒绝并点名下标与实例数。pick / keypose / panel / controller
  的落点不再把 `selection_.model` 钉回 0——它们本来就落在自己读的那一个模型上。
- 跟着当前模型走的读者：`set_controller_value` / `controller_value` / `dump_bones`（姿态读数）/ `edit_pose` /
  `selected_bone_name(s)` / `state().bones` / gizmo 的拾取、手柄命中、拖拽起点、控制器位置、叠加层事实、
  视口的 `selected_model`（它原来在越界时静默读成 0，现在具名拒绝）/ 视口与拖拽的骨名 / `project_bone_pixel`。
- 读数：`state` 多两格 `model_index` / `model_reference`；`model_name` / `bones` / `selected_bone_name(s)`
  是当前模型的。reference 只有一个读法 `TimelineSession::model_reference(index)`（工程里写下的那一段，
  没有工程时是读进来的那个文件），装载注记、存盘答案与这两格都读它。`app_session_load` 那三处
  `model_references.front()` 换成"打开之后站的那一格"（新选择的 `GizmoSelection{}.model`）与当前模型的 reference。
- `content_digest` 那条路上的两处 `ctx.active_model = 0` 删了：摘要是整份会话的字节（每个模型都在里面），
  那个算子不读这一格，写一个模型号是给它造一个不存在的输入。码里留了一句说明。

### 判据在哪

新模块 `tests/test_253_the_current_model_is_a_cell_that_already_exists.py`（9 例，全绿）。一次无窗口宿主
（`PortOnAHostWithNoWindow`）跑完整串，每条断言只读产品自报的那几格与盘上的字节：

1. 一 → `test_the_reading_names_the_model_the_selection_landed_on`：两模型工程打开时 `state` 报
   `model_index=0` / `model_reference=<文件里第一条>` / `model_name=<第一份资产的名字>`；`select_bone index=1 model=1`
   之后三格换成第二个模型的，答案自己点名"of model 1 (<第二条 reference>)"，`selected_bone=1`。
2. 五 → `test_one_model_project_still_reads_the_only_model`：单模型工程里 `select_bone index=1`（不给 `--model`）
   落 0，三格是唯一那一条 reference 与那份资产的名字。
3. 二 → `test_a_key_written_on_the_second_model_leaves_the_first_byte_for_byte`：选择在第二个模型上落一个号
   （`edit_pose px=1.5`，帧 5）再存盘，`scene.models[1]` 变了、`scene.models[0]` 逐字节没变。
4. 二的反臂 → `test_a_key_written_on_the_first_model_leaves_the_second_byte_for_byte`：同一串、选择在第一个模型上，
   恰好相反。这两条合起来说明判据分得清"写进了哪一个"。
5. 三 → `test_undo_returns_both_models_to_the_bytes_before_the_edit`：一次编辑进一格撤销（depth/cursor 各 +1），
   撤销之后两段与编辑前那一份逐字节相同、游标回到原处。
6. 四 → `test_the_pose_reading_is_the_current_models_pose`：`dump_bones` 在第二臂上整份平移了工程里第二模型写下的
   那个实例平移（每根骨的世界的 x 差 `-0.85`，y/z 不动；期望值来自工程文件里那一段字节）。
7. 四 → `test_the_pick_reads_the_current_models_skeleton`：像素取自产品自己的 `gizmo_dump` 读数
   （同一份资产、同一帧、1280x800 下 bone #1 的 marker）。第一臂在该像素上点中 bone #1；把选择落到第二个模型之后
   同一个像素点不中（`no bone was hit`），而在同一行扫到的第二个模型的 marker 离它至少 10 px 并且点得中。
8. 六 → `test_a_model_index_the_scene_does_not_have_is_refused_by_name`：`select_bone index=0 model=2` 被拒，
   答案点名 `model 2` 与 `2 model instance`；前后 `state` 整份相同（越界不许落成 0，也不许动选择）。
9. 反证 → `test_a_doctored_answer_is_caught`：把第 1 条那台判据喂三份改坏的读数（下标 / reference / 名字），
   再把第 3、4 条那台判据喂"什么都没变"与"两段都变了"，每份都必须红。

### 先红后绿

三份原始输出（都是真跑：产品那一行改一行、重编、跑整份模块，跑完把文件还原并重编；仓里最后没有留下注入的字节）。
这三趟是在改名之前跑的（模块当时叫 `test_252_...`，那个号后来被 04 占了）；产品与判据一字未改，
只改了文件名、`tmp_root` 前缀与宿主的 label，绿的那一趟是改完之后跑的。

一、坏法「选择不再回答当前模型」（`select` 把那一格钉回 0）：

    $ mise run build && python -m unittest -v tests.test_253_...
    FAIL: ...test_a_doctored_answer_is_caught
    FAIL: ...test_a_key_written_on_the_second_model_leaves_the_first_byte_for_byte
    FAIL: ...test_the_pick_reads_the_current_models_skeleton
    FAIL: ...test_the_pose_reading_is_the_current_models_pose
    FAIL: ...test_the_reading_names_the_model_the_selection_landed_on
    Ran 9 tests in 26.545s
    FAILED (failures=5)

  - 判什么：选择落到第二个模型之后，读数报的当前模型是谁。期望 `model_index=1` 与第二条 reference；
    实际 `AssertionError: 0 != 1 : the state reading reports model_index=0, and the selection is on model 1`。
  - 判什么：同一个像素按当前模型拾取。期望"选择在模型 1 时那个像素不再点中"；实际
    `AssertionError: 'no bone was hit' not found in "[OK] selected bone #1 'アンカー' of model 0
    ('../../../assets/fixtures/collision-pair.pmx') ... pixel (386, 411): candidates 2 bones / hit 1 bones"`。
  - 判什么：姿态读数是当前模型的姿态。期望第二臂的每根骨比第一臂多 `-0.85`（工程里那一段的实例平移）；
    实际 `AssertionError: 0 != -0.85 within 4 places (0.85 difference)`。

二、坏法「编辑写回钉 0」（`panel_edit` 的 `edit.model` 改回 0）：

    $ mise run build && python -m unittest -v tests.test_253_...
    FAIL: ...test_a_doctored_answer_is_caught
    FAIL: ...test_a_key_written_on_the_second_model_leaves_the_first_byte_for_byte
    Ran 9 tests in 30.971s
    FAILED (failures=2)

  - 判什么：选择在第二个模型上落的那个键写进了谁。期望 `scene.models[1]` 变、`scene.models[0]` 一个字节没变；
    实际 `AssertionError: '{"reference": "../../../assets/fixtures/collision-pair.b.pmx" ...' != '...' :
    model 1's segment did not change: the edit did not land on the current model`（`one_key_landed_on` 的第一格）。

三、坏法「越界读成 0」（`select_index` 把越界的号夹成 0、不拒绝）：

    $ mise run build && python -m unittest -v tests.test_253_...
    FAIL: ...test_a_model_index_the_scene_does_not_have_is_refused_by_name
    Ran 9 tests in 30.172s
    FAILED (failures=1)

  - 判什么：场景里没有的模型号按名拒绝。期望 `ok=False` 且答案点名下标与实例数；
    实际 `AssertionError: True is not false : a model index the scene does not have was accepted:
    "[OK] selected bone #1 'アンカー' of model 0 ('../../../assets/fixtures/collision-pair.pmx') with mode replace ..."`。

四、绿（产品 = 本提交）。先直接跑整份模块 `Ran 9 tests ... OK`，再走 runner：

    $ mise run test --no-build --pattern test_253_the_current_model_is_a_cell_that_already_exists -j 4
    [RESULT] passed 9, failed 0, errored 0, skipped 0, unknown 0
    counts: cases=9 passed=9 failed=0 errored=0 skipped=0 unknown=0 => green

  同一次的读数文件：`build/test-results/20261027T122006Z-pattern-j4.txt`。

配套窄跑（`--no-build -j 4`，同一棵树）：`test_16_selection` / `test_17_undo` /
`test_116_edits_read_the_pose_before_physics` / `test_195_the_keymap_and_the_window_key` /
`test_248_a_multi_model_project_survives_the_round_trip` / `test_251_the_window_hands_the_keyboard_to_a_widget`
合计 `passed 56, failed 0, errored 0, skipped 0, unknown 0`。整档与全量档由调度者收尾。

### 判不了什么

- 指针拖拽那一条链（`gizmo_mouse`）要窗口，本模块用的是无窗口宿主。它写键那一处与 `edit_pose` / `keypose`
  走同一条回缝（`apply_edit_request`），由第二条与既有的姿态判据看着；候选姿态带不带模型维度是 07。
- 叠加层画出来的像素不在本模块（`test_154` 那一族判像素）。本模块判的是它的输入：当前模型的那一份求值结果
  与选中骨，也就是姿态读数与拾取那两条。
- 属性面板的窗口控件本身（`widgets` 读数）不在本模块：判的是面板读的那几格 `state`
  （`model_index` / `model_reference` / `model_name` / `bones` / `selected_bone_name`）与它落笔的那一条
  （`edit_pose` 写进哪一个模型）。
- "两个模型是同一份资产、同一个 reference"那种工程：reference 与名字都分不开，只有 `model_index` 可分。
  这不是本票的判据（本票用 `collision-pair.pmx` / `collision-pair.b.pmx` 这一对不同资产）。
- 本模块的像素那一条依赖产品自己的 `gizmo_dump` 读数（同一份资产、同一帧、1280x800）与宿主手里那块画布
  是同一对像素；这不是判据要判的东西，是读数的来源。若哪天两条路的像素不一致，它会红在这里而不是在"当前模型"上。

### 越界与跨票

碰过的既有文件（都在我的边界内）：`src/session/gizmo_session.h` / `gizmo_session.cpp` /
`gizmo_session_ops.cpp` / `gizmo_session_controllers.cpp` / `gizmo_session_panel.cpp`（02 搬出去的那份，读当前模型）/
`app_session.h` / `app_session.cpp` / `app_session_edit.cpp` / `app_session_keys.cpp` /
`app_session_readings.cpp` / `app_session_load.cpp` / `session_borrow.cpp` / `edit_seam.h` / `edit_seam.cpp` /
`selection.h` / `selection.cpp` / `session_state.h` / `session_state.cpp` / `session_state_json.cpp` /
`session_decls.cpp` / `session_rows.cpp` / `session_action_door_internal.h` / `digest_sources.cpp` /
`timeline.h` / `timeline_edit.cpp` / `viewport_scene.cpp`。没有新文件（判据那一条除外）。

仍然是模型 0 的地方，各有理由，**都不是"当前模型"**：

- `timeline_collapse.cpp` 的 `scene_.models[0]` 与 `ctx.active_model = 0`：折叠的受事模型是它自己那一份
  （今天恒等于图那一份），跟着当前模型的账在 10。
- `timeline_controllers.cpp` 的 `scene_.models[0]` 与 `image.model = 0`：生成控制器的模型 = 约束图那一份（10）。
- `timeline_edit.cpp` 的 `refresh_after_edit` / `true_max_key_frame` / `shrink_last_frame_keys`（注入那条）
  与 `motion_end()`：09。
- `ik_takeover_operator.cpp` / `motion_edit_operator.cpp` / `ik_takeover_probe_operator.cpp` 里那几处
  `ctx.active_model = 0`：那几处自己造一份单模型 Scene，0 是那份 Scene 的唯一模型，不是会话的当前模型。

跨票与需要你拍板的形状：

- `export_baked_vmd` 仍按 `meta`（模型 0 的文件）导出：一次一个模型的交付口径没变，但"该导出哪一个"是口径问题，
  本票没动它。要不要改成当前模型，请你定。
- `state.model_path` 仍是"会话是从哪个文件打开的"（`dump_bones --model` 那个钉读它），没有跟着当前模型；
  当前模型的身份走新加的两格。要合成一格的话是另一次改动。
- 票 06 要给行身份加模型维度：本票把"按模型落选择"这条产品路径放在 `select_bone --model`
  与 `select:<model>:<bone>` 上。06 可以照它给行身份编号（`bone:<model>:<index>` 之类的拼法本票没有定）。
- `test_249`（02 的窗口判据）在 e05 上红一条：
  `test_the_panels_numbers_read_the_same_bit_as_the_gesture`。原因不在本票：面板那一格的落笔走的是 `keypose`，
  而 `run_keypose_op` 里没有 `the_gesture_applies_to` 那处判定（main 的 `62665472` 与 `68e52511` 里
  `the_gesture_applies_to` 只有 `begin_drag` 一处）。02 自己的分支上这条是绿的，所以是合 02 的时候少了这一处。
  本票只改了 keypose 读哪一个模型，没有删过判定。
