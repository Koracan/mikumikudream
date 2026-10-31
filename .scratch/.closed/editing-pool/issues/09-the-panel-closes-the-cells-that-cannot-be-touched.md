# 09: 属性面板关掉不成立的那几格

**What to build:** 属性面板每一格的开关读"这一门手势成不成立"：位置三格读**能平移**、旋转四格读**能旋转**。关掉的格子不发那句 `change number ...`，那句话整个删掉；会话侧那条拒绝仍留给无头驱动与脚本。

**Blocked by:** 无

**Status:** resolved

- [x] 不能平移的骨：位置三格是灰的、点不动，也不再出现那句 `change number ... was refused`
- [x] 不能旋转的骨：旋转四格同样关掉
- [x] 既能平移又能旋转的骨：七格全开（正控）
- [x] 写了固定轴的骨：旋转四格仍然开着（投影那一票接管，不在这里关）
- [x] 那句话整个删掉：窗口侧不再拼它，读数里也不出现
- [x] 无头驱动仍可发一次落笔，会话按名拒绝并说明是哪一位说的不成立
- [x] 反证：让开关一直为真，第一条必红

## 判不了什么

不做提示文案与 tooltip：关掉就是关掉，解释写在读数的答案里，不写在格子上。

## Comments

### 做了什么

开关读的是手势那一处判定。`AppPose` 多两格 `can_translate` / `can_rotate`（`src/session/app_session_edit.cpp` 的 `name_the_cells_this_bone_can_hold`，两个读数出口 `read_pose` 与 `pose_if_computed` 都填），两格都由 `the_gesture_applies_to(bone, false/true)` 算——与按 g / r 那条手势、与面板落笔那条会话拒绝是同一处判定，没有第二份位拷贝。`properties_panel.cpp` 的 refresh 逐格读它：`pose.ok && (rotation ? pose.can_rotate : pose.can_translate)`；面板读数 `widgets.properties.values[]` 每格多一个 `enabled`，于是"灰不灰"是产品自报的一格，不是截图。

关掉的格子由面板自己按名拒绝（type / commit / blur / step 四个入口都走 `the_cell_is_closed`），这一下不再交给会话，于是那句 `change number ... was refused` 不会为了一个本来就点不动的格子被拼出来。答案点名这一格、骨与那一位：`the properties field 'px' of bone #1 'turns': this bone's own bits say it cannot be moved - this cell is closed, so NOTHING was written`。只在这根骨自己说"做不到"时这样拒绝；面板还没拿到这一帧的数（灰但还没算）时仍旧把这一下交给会话，免得一次刷新把无头驱动挡掉。

窗口侧那句拼法删掉了：`PropertiesPanel::parse` 不再以 `change number (component = 'text')` 开头，改成 `the properties field 'px' with the text '2x'`；字段、那串字与 NOTHING 都还在。会话侧 `edit_pose` 的 `what`（`app_session_edit.cpp`）一个字节没动，它仍是无头驱动与脚本的答案。

`has_bone` 不再读第一格的开关（第一格是 px，一根只能转的骨会让它误答没有数），改读姿势那一格 `pose_ok_`：有没有一根骨、这一帧算过没有。形态那一格不在这七格里，没动。i18n 没有新增文案：关掉就是关掉，票面判不了什么那一节说的就是这个。

改动的文件：`src/gui/properties_panel.cpp`、`src/gui/properties_panel.h`、`src/gui/live_widgets_json.cpp`、`src/session/app_session.h`（`AppPose` 两格）、`src/session/app_session_edit.cpp`（那两格怎么填）、`tests/window_ledger.py`（新模块的一笔窗口预算与它为什么留在有窗口的宿主上）、新模块 `tests/test_275_the_panel_closes_the_cells.py`。gizmo / 手柄、project_file*、动作写入、身份前缀都没碰。

### 判据在哪

新模块 `tests/test_275_the_panel_closes_the_cells.py`（8 例，一次 offscreen 窗口跑完整串）。样机由 `tests/bone_overlay_models.py` 写：五根骨除"能平移 / 能旋转 / 固定轴"那几位以外同形（同一高度、同一父骨）——`whole` 两位都为真、`turns` 只能转、`still` 两位都为假、`fixed` 两位都为真且写了 (0,1,0) 的固定轴、`moves` 只能平移。期望值来自写进 PMX 的那几位，不读 src/ 下的文本。

一、二、三、四、五（开关）→ `enabled_of` 读 `PANEL <骨>` 的 `widgets.properties.values[].enabled`：`turns` 恰是 `rx ry rz rw`、`moves` 恰是 `px py pz`、`still` 一格不剩、`fixed` 七格全开、`whole` 七格全开。`enabled` 缺失或不是布尔时判词点名"a cell's enabled state has to be a product-reported cell, not a screenshot"。

一（续）、三（续）→ `turns` 的 px 与 `moves` 的 rx 各打一次字、各落一次笔：两下都拒绝、答案点名骨与"cannot be moved / cannot be rotated"与 NOTHING，`change number` 一次都不出现；撤销栈两格、候选姿势数、编辑数据摘要、行模型键帧一格不动。`still` 的 px 与 rx 同样试一次。

六（那句话）→ 开着的 `whole` 的 px 上先打 `2` 再打 `2x`、落笔：答案点名 px / 2x / NOTHING 且不含 `change number`；这一次跑里每一条 `ok=0` 的 `properties_field` `[STEP]` 读数都不含它；`PANEL after_broken` 与 `PANEL after_turns_px` 两份读数整份 dump 出来也不含它。成功的落笔仍由会话说成 `change number (...) written into the motion`（见"判不了什么"）。

七（无头）→ 在 `turns` 上直接 `edit_pose(component='px', value=1.0)`：会话拒绝并点名 `turns`、`cannot be moved`、NOTHING；撤销栈、候选与键帧不动。

正控：`whole` 的位置与旋转各落一笔、撤销栈 0→1→2；`fixed` 的 rx 落一笔、撤销栈 +1 且键帧里有 0。反证（跑过的注入，跑完改回去）：把 refresh 里那个 `open` 改成 `pose.ok`（永远为真），第一条与第二、三、四条立刻红，见下。

### 先红后绿

先红（最终版模块，产品侧改动 stash 掉、基线 `d0ee0555` 的 `mmdm_gui.exe`）：

```
mise run test --no-build --pattern test_275_the_panel_closes_the_cells -j 3
[RESULT] passed 1, failed 7, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file)
#20261028T113109Z-pattern-j3 pattern D:\Koracan\source\cpp\mikumikudream\.dsh\wt\p09@d0ee0555 D:\Koracan\source\cpp\mikumikudream\.dsh\wt\p09\build\mmdm.exe (dirty=yes, branch=p09-panel-cells, exe-sha256=1c3b290ee14889157021650b9d348adc33de3e6df804d74691547b2d93e27227, cpus=14, stale=no)
counts: cases=8 passed=1 failed=7 errored=0 skipped=0 unknown=0 => not green
[CASE] ...test_a_bone_that_cannot_move_closes_the_three_position_cells status=fail reason=AssertionError: the panel's reading 'PANEL turns' carries no enabled flag for ['px', 'py', 'pz', 'rx', 'ry', 'rz', 'rw'] (it says ['px', 'py', 'pz', 'rw', 'rx', 'ry', 'rz']): a cell's enabled state has to be a product-reported cell, not a screenshot
[CASE] ...test_a_closed_position_cell_refuses_a_hand_drive_without_the_sentence status=fail reason=AssertionError: 1 != 0 : the closed cell still answers with the sentence the window used to assemble: "ContextRefusedError: [FAIL] change number (px = 0) was refused:[FAIL] gizmo: refusing to write the translation component px of bone #1 'turns': this bone's own bits say it cannot be moved, so the panel's number does not apply to it; NOTHING was written and the undo stack did not move"
[CASE] ...test_the_window_no_longer_assembles_the_change_number_sentence status=fail reason=AssertionError: 'change number' unexpectedly found in "ContextRefusedError: [FAIL] change number (px = '2x'): that is not a number - NOTHING was written (no key, no undo entry), and the picture is back on the number this frame has" : the window still assembles the sentence it is supposed to drop: ...
[CASE] ...test_a_headless_drive_is_refused_by_the_session_naming_the_bit status=pass
这一跑唯一绿的是无头那一臂：会话侧那条拒绝今天就是对的（本票不删它）。
```

反证（只把 refresh 的开关改成永远为真，重新构建）：

```
mise run test --no-build --pattern test_275_the_panel_closes_the_cells -j 3
[RESULT] passed 3, failed 5, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file)
#20261028T113423Z-pattern-j3 pattern ...@d0ee0555 ... build\mmdm.exe (dirty=yes, branch=p09-panel-cells, ...)
counts: cases=8 passed=3 failed=5 errored=0 skipped=0 unknown=0 => not green
[CASE] ...test_a_bone_that_cannot_move_closes_the_three_position_cells status=fail reason=+ ('rx', 'ry', 'rz', 'rw') : a bone that cannot be moved does not have exactly the four rotation cells open: {'px': True, 'py': True, 'pz': True, 'rw': True, 'rx': True, 'ry': True, 'rz': True}
[CASE] ...test_a_bone_that_cannot_rotate_closes_the_four_rotation_cells status=fail reason=+ ('px', 'py', 'pz') : a bone that cannot be rotated does not have exactly the three position cells open: {'px': True, 'py': True, 'pz': True, 'rw': True, 'rx': True, 'ry': True, 'rz': True}
[CASE] ...test_a_bone_with_neither_bit_closes_all_seven_cells status=fail reason=+ () : a bone with both bits false still has cells open: {'px': True, 'py': True, 'pz': True, 'rw': True, 'rx': True, 'ry': True, 'rz': True}
[CASE] ...test_a_closed_position_cell_refuses_a_hand_drive_without_the_sentence status=fail reason=AssertionError: 1 != 0 : the closed cell still answers with the sentence the window used to assemble: "ContextRefusedError: [FAIL] change number (px = 0) was refused:..."
[CASE] ...test_the_window_no_longer_assembles_the_change_number_sentence status=fail reason=... these refused properties_field readings still carry the sentence: {16: "change number (px = 0) was refused:...", 26: "change number (rx = 0) was refused:...", 36: "...", 46: "..."}
仍然绿的三条是正控与固定轴那一条（七格本来就该全开）与无头那一臂。
```

还原之后（`git diff` 回到注入前那一份，`grep 'TEST INJECTION' src/gui/properties_panel.cpp` 无命中），这次的提交是 `ffddbf58`（提交前的 pre-commit 只按 clang-format 重排了两份 src 的空白，之后重新构建再跑，`dirty=no`）：

```
mise run test --no-build --pattern test_275_the_panel_closes_the_cells -j 3
[RESULT] passed 8, failed 0, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file)
#20261028T113812Z-pattern-j3 pattern D:\Koracan\source\cpp\mikumikudream\.dsh\wt\p09@ffddbf58 D:\Koracan\source\cpp\mikumikudream\.dsh\wt\p09\build\mmdm.exe (dirty=no, branch=p09-panel-cells, exe-sha256=10b02835a4e9e5c1ae2120cef24cdf402138d0a5ef426053052f71fab7f73db2, cpus=14, stale=no)
counts: cases=8 passed=8 failed=0 errored=0 skipped=0 unknown=0 => green
```

既有判据的窄跑（同一个提交 `ffddbf58`，`-j 3`，一次跑：属性面板、数值输入、拒绝答案那几族）：

```
mise run test --no-build --pattern 'test_13_gui_shell|test_59_window_wiring|test_61_the_structure_view_and_properties|test_64_window_input_parity|test_82_i18n_catalog|test_185_the_window_readings_and_the_catch_up_seam|test_197_the_properties_follow_the_number|test_202_the_selection_is_a_set|test_247_the_keymap_owns_g_and_r|test_249_the_bone_decides_whether_the_gesture_applies|test_252_the_line_a_call_lands_is_its_own|test_262_the_fixed_axis_bone_only_turns_around_its_axis|test_264_the_morph_rows_can_be_selected_and_their_keys_deleted|test_275_the_panel_closes_the_cells' -j 3
[RESULT] passed 112, failed 0, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file)
#20261028T113744Z-pattern-j3 pattern D:\Koracan\source\cpp\mikumikudream\.dsh\wt\p09@ffddbf58 D:\Koracan\source\cpp\mikumikudream\.dsh\wt\p09\build\mmdm.exe (dirty=no, branch=p09-panel-cells, exe-sha256=10b02835a4e9e5c1ae2120cef24cdf402138d0a5ef426053052f71fab7f73db2, cpus=14, stale=no)
counts: cases=112 passed=112 failed=0 errored=0 skipped=0 unknown=0 => green
[MODULE] module=test_275_the_panel_closes_the_cells cases=8 blocks=1 window_cold_starts=1 window_cold_start_budget=1
```

整档快档与全量档没有跑：那是收尾那一步（调度者做）。

### 判不了什么

- 灰成什么像素、鼠标点不点得动：Qt 把 disabled 的控件画灰并吞掉点击，这是控件自己的行为；本模块判的是产品自报的每格 `enabled`，不是截图。像素那一面由既有面板模块与截图判据回答。
- 固定轴骨那四格里"投影到哪一根轴、丢掉多少 swing"：那是投影那一票（spec 四·二）；本票只判那四格还开着、落一笔写得进去。
- 那句 `change number ...` 在会话那里仍有两处：`edit_pose` 的拒绝（`change number (px = 1) was refused: ...`，无头驱动与脚本的答案，本票按 spec 保留）与 `edit_pose` 的成功（`change number (px = 1.5): ... written into the motion`）。它们会出现在那次 `edit_pose` 自己的 `[STEP]` 读数里；不再是窗口为面板格子拼的那句，面板读数 `widgets` 里也没有。判据因此把"读数里没有它"收在 `ok=0` 的 `properties_field` 读数与面板读数上，收不到会话自己那条 `edit_pose` 答案上——那是另一条缝的答案，删了它就是删会话侧那条拒绝。
- 无窗口的宿主没有面板：`properties_field` 与 `widgets.properties` 那几格在那边不存在；无头驱动那一条走 `edit_pose`，同一个判定的会话侧。
- 面板还没拿到这一帧的数时那几格也是灰的（"还没算"），本票不让它冒充"做不到"：那一下仍交给会话，所以无头驱动不会被一次刷新挡掉。这条不是"开关读手势"，是开关与驱动之间那道闸的边界。
