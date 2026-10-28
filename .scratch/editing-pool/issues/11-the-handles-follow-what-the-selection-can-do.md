# 11: 轴手柄跟着操作约束收

**What to build:** 视口里的轴手柄只画选择里真正做得到的那几族：有一根骨能平移就画平移族，一根都不能就不画；旋转同理。读数报"画了几族手柄"与"选择里能动、能转各几根"。

**Blocked by:** 无

**Status:** resolved

- [x] 选择里一根都不能平移：平移族不画（读数族数 0），旋转族照画
- [x] 选择里一根能动、一根不能：平移族照画，读数报能动 1、不能 2
- [x] 选择里两样都行：两族都画（正控）
- [x] 读数与窗口那一帧的像素一致（用既有的像素工具量手柄数）
- [x] 手柄不画的时候，那一门手势仍能被键起手并给出"整条拒绝并点名"的答案（上一批的行为不变）
- [x] 反证：让手柄永远画两族，第一条必红

## 判不了什么

不判断"手柄该不该长得更小"这类外观问题：本票只判画与不画。

## Comments

### 做了什么

那一处决定只有一处：`GizmoSession::drawn_handles()`（`src/session/gizmo_session.cpp`，几何仍在 `src/session/gizmo_session_ops.cpp` 的 `handle_geometry()` 里按族算）。它读的是 `the_bone_can_be_translated` / `the_bone_can_be_rotated`——与手势判定（`the_gesture_scope_of`）读的同一对函数，所以"画不画"与"这一门手势成不成立"不可能各说各的。选择里至少一根骨能做到这一族才画，一根都不能就不画；控制器不是骨（它自己不带这两个位，两个手势对它都成立），选中它时两族都画——上一批点得中的那一份不变。

画那一处（`src/gui/viewport.cpp` 的 `handle_wires`）不再读 `grab_mode()`：上一批是按 G / R 那一族轮着画，现在两族各自按上面那一处决定画，所以"两样都行"时两族同时在场。控件那一侧的 provider 从 `handle_geometry(grab_mode())` 换成 `drawn_handles()`（`src/gui/viewport.h`、`src/gui/shell.cpp`）。

读数与画同源：`gizmo_dump` 的 JSON 多一段 `handles`（selected / can_translate / can_rotate / families_drawn / translate_drawn / rotate_drawn / translate_count / rotate_count），窗口探针的 [GIZMO] 行印同一组八格（带 `handles_` 前缀，`src/gui/window_probe.cpp`）。两处都调 `drawn_handles()`，没有第二份判断。

反证缝 `$MMDM_GIZMO_DRAW_ALL_HANDLES=1`（`src/session/gizmo.cpp`，与既有几条注入同一形状：只记一句 WARN、声称是测试注入）让两族永远都画。

测试机器：`tests/window_ledger.py` 的 `WINDOW_COLD_START_BUDGETS` 与 `WINDOW_HOST_REASONS` 各加一条（本模块 2 个真窗口）。没有别的登记表要动。

### 判据在哪

新模块 `tests/test_274_the_handles_follow_the_selection.py`（7 例）。样机由 `tests/bone_overlay_models.py` 写：四根骨除"能平移 / 能旋转"这两个位以外逐字段相同，位置各不相同，模型只画一个退化三角形（视口里带彩的像素只可能来自手柄；骨骼叠加层默认关着）。期望值来自样机自己的 PMX 字节（那两个位）、同一跑里产品自己投出来的骨骼像素（[PIXEL-OF]）与手柄的定长 90 像素，没有一条读 `src/` 下的文本。

无窗口那一半是 5 臂 `gizmo_dump`（both / turns / moves / still / still+注入），窗口那一半是 2 臂真窗口（一条脚本 + 一张整窗 PNG），像素用既有的 `test_156` 那一套工具（`hues_of` / `handles_near` / `pixels_in`）读。

1. 第一格 → `TheHandleFamiliesComeFromTheSelectionTest.test_a_selection_that_can_do_nothing_draws_no_family`：两样都不行那一根上 `families_drawn` 0、两族 drawn 都是 false、每族 0 根；窗口那一臂的画面上同一选择在手柄长度（定长 + 容差 98 像素）之内 0 个带彩像素、0 个圆环像素。
2. 第二格 → `TheWindowArmsReadTheSameDecisionAndTheirPixelsTest.test_one_bone_can_translate_and_the_other_two_cannot`：三根一组（both / turns / still）在同一真窗口那一跑里读到 `can_translate` 1、"不能"= 3 - 1 = 2、`can_rotate` 2、`families_drawn` 2（平移族照画）。
3. 第三格 → `test_a_selection_that_can_do_both_draws_both_families`：两样都行那一根两族都画（正控，两族各 3 / 4 根）；同一个判定函数在"只能转"与"只能平移"那两根上也各说对（前者平移族 0 根、后者旋转族 0 根）。
4. 第四格 → `test_the_picture_holds_exactly_the_families_the_reading_names`：同一个真窗口那一跑的 [GIZMO] 八格与它自己那一张整窗 PNG 互相点名——读数 0 族的那一帧 0 个带彩像素、0 个圆环像素；读数 2 族的那一帧 263 个带彩像素、400 个圆环像素，且圆环落在 88.8..90.9 像素那一圈（手柄定长 90）。
5. 第五格 → `test_the_gesture_still_starts_and_is_refused_by_name_where_no_family_is_drawn`：同一个窗口里 g 与 r 两个键在"两样都不行"那一根上都给出整条拒绝并点名（答案里有 `'still'`、"refusing to start a ... gesture"、"NOTHING was written"），候选姿势 0、撤销栈 depth / cursor 0/0、`gesture_bones` 空；同一个 g 键在"两样都行"那一根上起手成功（"a modal drag was started on bone #0 'both'"）——上一批的行为一格没改。
6. 第六格 → `test_the_counter_arm_that_always_draws_both_turns_the_first_criterion_red`：注入那一臂的八格喂进第一条的同一个判定函数，红且点名 `families_drawn`（读数说 2，骨的位说 0）。

### 先红后绿

基线 `0897c5f6` 的产品（模块一字不改，源里只有本票那几处改动被换回基线）跑同一条命令：

```
mise run test --no-build --pattern test_274_the_handles_follow_the_selection -j 4
[RESULT] passed 2, failed 5, errored 0, skipped 0, unknown 0
counts: cases=7 passed=2 failed=5 errored=0 skipped=0 unknown=0 => not green
[CASE] ...TheHandleFamiliesComeFromTheSelectionTest.test_a_selection_that_can_do_both_draws_both_families status=fail reason=the 'moves' bone: the reading does not report the rotate family's drawn flag and count (it reports [])
[CASE] ...TheHandleFamiliesComeFromTheSelectionTest.test_a_selection_that_can_do_nothing_draws_no_family status=fail reason=the 'still' bone: the reading does not report the rotate family's drawn flag and count (it reports [])
[CASE] ...TheWindowArmsReadTheSameDecisionAndTheirPixelsTest.test_one_bone_can_translate_and_the_other_two_cannot status=fail reason=the three-bone group reads None can translate out of None selected and the bits say one of three can (two cannot): the cells are {}
[CASE] ...TheWindowArmsReadTheSameDecisionAndTheirPixelsTest.test_the_cells_on_the_same_run_agree_about_what_is_drawn status=fail reason=the window arm, the 'still' bone: the reading does not report the rotate family's drawn flag and count (it reports [])
[CASE] ...TheWindowArmsReadTheSameDecisionAndTheirPixelsTest.test_the_picture_holds_exactly_the_families_the_reading_names status=fail reason=the 'still' arm: this run's reading carries no families_drawn cell (it reports []), so whether the picture agrees with it cannot be read; the frame holds 269 coloured pixel(s) within 98 pixels of the bone's pixel and 0 ring pixel(s)
# ... verdict = product-red (build/test-results/20261028T111759Z-pattern-j4.txt)
```

红的最后一行就是今天的样子：选择里一根都做不到，视口里仍然有 269 个手柄像素（上一批按 G / R 那一族轮着画，默认那一族是平移）。两条绿的是"手柄不画时那一门手势仍被整条拒绝并点名"（上一批的行为，本票不改它）与反证那一臂（它比的是读数，读数还不存在时它没有可判的东西）。

产品级反证（`$MMDM_GIZMO_DRAW_ALL_HANDLES=1`，同一条命令里由 `test_the_counter_arm_...` 判）：

```
MMDM_GIZMO_DRAW_ALL_HANDLES=1 build/mmdm.exe gizmo_dump --output build/scratch-t274/injected.json --model <样机>.pmx --viewport-size 1280x800 --op select:3
[WARN] gizmo handles: $MMDM_GIZMO_DRAW_ALL_HANDLES=1 is injected: both handle families are drawn even when not one of the selected bones can do them (counter-proof: always drawing the two families must turn the reading 'a selection that can do nothing draws no family' red). This is a TEST INJECTION, not a normal path.
{'selected': 1, 'can_translate': 0, 'can_rotate': 0, 'families_drawn': 2, 'translate_drawn': True, 'rotate_drawn': True, 'translate_count': 3, 'rotate_count': 4}
```

同一组格进第一条的判定函数就是红（`[CASE] ...test_the_counter_arm_that_always_draws_both_turns_the_first_criterion_red status=pass`：它自己断言那份红非空且点名 `families_drawn`）。

改好之后，同一条命令（提交 `1612d6d4` 的产品；之后只把那一处决定从 gizmo_session_ops.cpp 挪进 gizmo_session.cpp，重跑仍绿）：

```
mise run test --no-build --pattern test_274_the_handles_follow_the_selection -j 4
[RESULT] passed 7, failed 0, errored 0, skipped 0, unknown 0
counts: cases=7 passed=7 failed=0 errored=0 skipped=0 unknown=0 => green
# build/test-results/20261028T112644Z-pattern-j4.txt: verdict = green, collected = 7 cases
```

既有判据的窄跑（同一个提交，`-j 4`，两次跑；每一跑里都带本模块）：

```
mise run test --no-build --pattern 'test_156_the_window_shows_the_grid_the_axes_and_the_handles|test_160_the_viewport_takes_the_pointer_and_the_gizmo_keys|test_249_the_bone_decides_whether_the_gesture_applies|test_262_the_fixed_axis_bone_only_turns_around_its_axis|test_243_controllers_are_grabbable|test_16_selection|test_200_the_drag_produces_key_space_numbers|test_201_the_candidate_waits_for_the_return|test_202_the_selection_is_a_set|test_203_a_drag_moves_the_selected_group|test_247_the_keymap_owns_g_and_r|test_250_the_gesture_keeps_its_keys_wherever_the_focus_is|test_192_a_drag_is_a_beat_per_displayed_frame|test_64_window_input_parity|test_274_the_handles_follow_the_selection' -j 4
[RESULT] passed 136, failed 0, errored 0, skipped 0, unknown 0
counts: cases=136 passed=136 failed=0 errored=0 skipped=0 unknown=0 => green
# build/test-results/20261028T112736Z-pattern-j4.txt: verdict = green, collected = 136 cases (tier=pattern; 15 modules)

mise run test --no-build --pattern 'test_17_undo|test_18_keyframing_loop|test_19_ik_grab_key_space|test_21_the_pose_cell|test_40_ik_grab_gui|test_113_the_viewport_entries_take_the_preview|test_116_edits_read_the_pose_before_physics|test_148_the_session_actions_are_the_library_private|test_152_one_command_one_png|test_153_the_session_frame_and_its_device|test_154_the_display_switches_are_operators|test_155_the_window_run_draws_with_the_gpu|test_161_the_menu_turns_the_display_switches|test_177_the_viewport_rebuilds_only_what_changed|test_178_the_camera_move_does_not_skin|test_181_the_shot_entry_draws_the_frame|test_184_the_window_takes_input_and_acts|test_193_the_ik_graph_comes_from_the_model|test_196_the_menu_opens_the_bone_overlay' -j 4
[RESULT] passed 126, failed 0, errored 0, skipped 0, unknown 0
counts: cases=126 passed=126 failed=0 errored=0 skipped=0 unknown=0 => green
# build/test-results/20261028T112152Z-pattern-j4.txt: verdict = green, collected = 126 cases (tier=pattern; 18 modules)
```

改了测试机器那一半（`tests/window_ledger.py` 两张表），所以加跑一次自检档里判那两张表的三条：

```
mise run test --no-build --tier self-test --pattern 'test_run_all_cold_start_budget|test_tools_mise_test|test_run_all_stale_guard' -j 4
[RESULT] passed 43, failed 0, errored 0, skipped 0, unknown 0
counts: cases=43 passed=43 failed=0 errored=0 skipped=0 unknown=0 => green
# build/test-results/20261028T112245Z-pattern-j4.txt: verdict = green, collected = 43 cases (tier=pattern; 3 modules)
```

快档整档与全量档没有跑：那是收尾那一步（调度者做）。

### 判不了什么

- 像素分不出"平移族没画、旋转族画了"：两族的三条轴是同样那三个颜色（红 / 绿 / 蓝），画面上只有旋转族那只圆环是暖色（`kHandleViewColour`），所以"圆环在"只证明旋转族在。一族与两族的分别只有读数说得清；第一条与第二条判的是格，第四条判的是"说 0 族就没有手柄像素、说 2 族就有像素加圆环"。
- 读数不另立"不能"那一格：`can_translate` 1 与 `selected` 3 一起说"能动 1、不能 2"，第二格判的就是这两个格加一次减法。
- 控制器（不是骨的那一种）不带这两个位，选中它时两族都画；本模块不判它（它的手势归上一批那几条判据）。
- 手柄该不该更小、谁挡住谁、抗锯齿边缘那几个像素：本票只判画与不画。
- 真窗口那两个臂的画面是这台机器上 D3D11 出的图；换一台画不出 RHI 的机器时那一臂按既有规矩红（`test_156` 同一处口径），不是本票的判据变了。
