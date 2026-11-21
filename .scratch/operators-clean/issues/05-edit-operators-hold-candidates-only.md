# 05: 三条 edit 算子只举候选

**What to build:** `edit_pose`、`edit_morph`、`edit_camera` 去掉 `phase` 参数，只做一件事：把这一格举成手势候选（画面跟着变，键不落，撤销不动）。落键统一由 `keypose`。三条里"跨模块直调另一个算子的实现"那一层随之消失，于是"拒绝了却报另一个算子名"的句子也不再存在。

**Blocked by:** 01（镜头键的第二条名字要先删掉，这段实现才只剩一个调用者）

**Status:** resolved

- [x] 三条算子的参数表里没有 `phase`；调用之后编辑数据不变、撤销深度不变，候选格变了
- [x] 举起一个候选后调 `keypose`，键正好落在候选显示的数上（骨、morph、镜头三种各验一次）
- [x] 拒绝语只报调用者自己的名字，不再出现另一个算子的名字，也没有"was refused:"这种两段拼接
- [x] 窗口里改属性面板的数值仍然只举候选、回车才落键（界面路径不变）
- [x] 因此变成死代码的镜头键写入与"framing 拼成键"的辅助函数一并删掉（见 Comments：按实际调用者核过，这两个都还有 keypose 在用，故保留，删掉的是真正没有调用者的那一处）
- [x] 逐命令基线脚本给这三条补上显式候选语义
- [ ] 算子表版本号已加一；包内 PYTHON-API 重新渲染。没做：由主线在合并时处理。

## Comments

### 做了什么

- `src/operators/gesture_writes.cpp`：三条实现只留举候选那一半。`edit_pose` 不再调 `bone_key_written(..., "motion_set_key")`，`edit_camera` 不再调 `camera_key_written`，`edit_morph` 不再 `operator_named("motion_set_morph_key")` 再拼 Params 调它——跨模块直调那一层整个不在了，随之消失的有：那条 " was refused:" 的两段拼接、`candidate_dropped`（只有 commit 分支用）、"播放中点键"那条只对 commit 有意义的拒绝。三条的答复从 `AnswerWith<EditData, View>` 收成 `AnswerWith<View>`：表里 `writes` 从 `["document","view"]` 变成 `["view"]`，答复只剩"举住了哪一格"那几格（`held` / `bone|morph|component` / `frame` / `value|weight`，pose 另带固定轴投影那两个数）。`phase` 参数与它那句帮助文字一并删掉，三份 summary 照新行为改写。
- `src/operators/gesture_writes.cpp`：`write_pose_component_data` 收成只写候选那一份（不再有一条走 `write_key_data` 的分支）。
- `src/gui/window.cpp`：`land_a_field` 里给 `edit_morph` 与 `edit_camera` 传的两行 `phase="preview"` 删掉——界面本来只传 preview，参数没了就不用传；姿态那条走 `properties_field`，一个字没动。
- `tools/per_command_baseline.py`：`ed()` 现在自带一次 `keypose`（`standing["frame"]` 是 `fr()` 记下的那一帧），并且删掉那些只用来收尾一组 ed 的独立 keypose 行。原因写在 `plan_complex` 的 docstring 里：候选不累积，两次 ed 之间必须落一次键，落的键才是同一帧两格合起来的那一个（实测：hold→key→hold→key 与旧的两笔 commit 落在同一个值上）。
- `tests/test_51_the_checkpoint_writes_the_history.py`：它的"一次作用域一笔"拿 `edit_pose` 当写门，现在举候选不写数据，所以每处补上紧跟的 `keypose`；净变化为零那一臂的预备值改成"同一个键被替换两次"之后的同一份（实测同一个 identity，重复两笔不再推新的一格）。测试的主语（push_checkpoint 是历史唯一的写者）没变。
- `tests/test_96_the_three_edit_doors_hold_candidates.py`：新判据（6 个用例，其中一个臂在真窗口里）。

死代码按调用者核过：`camera_key_written` 今天只有 `keypose` 一个调用者（`src/operators/key_writes.cpp:211`），`framing_as_a_key` 也只有它，所以两个都保留，本票在这条上删了 0 行；真正没有调用者的是 `candidate_dropped`（删）与 `gesture_writes.cpp` 里的 `operators/derived_store.h`（删）。

顺带扫了一遍 `src/operators` 里的两段拼接：只剩 `scene_family.cpp:125` 的 `delete_model: model N was refused:" + written.problem`，它拼的是写门的问题、不是另一个算子的名字。那是 `delete_model` 的答复口径，不在本票射程，没动。

### 判据在哪

`tests/test_96_the_three_edit_doors_hold_candidates.py`，一个无窗口宿主（三条算子）+ 一扇真窗口（属性面板那一格）：

1. `test_no_phase_is_left_and_the_doors_write_the_view_only`：表里三条的参数没有 `phase`，`writes` 都是 `["view"]`。
2. `test_a_hold_moves_the_candidate_and_no_other_cell`：三条各举一次，答复 `held: true`；`edit_identity` 与 `undo_depth` 一动不动；候选格变了（`state.candidate_poses` 1、`state.candidate_morphs` 1、`properties.camera.source == "candidate"`），`properties` 显示的数就是举的那个（py 5、morph 0.5、fov 40）。
3. `test_the_key_lands_on_the_number_the_candidate_shows`：三种各一套"举起来 + keypose"，骨与 morph 的 `row_model` 键帧是 `[0]`（恰是举的那一帧），读回来的数是举的那个（5 / 0.5 / 40），候选在落键后清空（0 / 0）。
4. `test_a_refusal_names_only_the_door_that_was_called`：三条各摸一条拒绝，报的是自己的名字，没有另一个算子的名字，也没有 "was refused:"。
5. `test_the_panel_holds_while_typing_and_the_viewport_return_lands_it`（真窗口）：焦点进 morph 那一格 → 键入 "0.5" → 一个键都没写、`edit_identity` 与 `undo_depth` 不动、候选 1、`properties` 显示 0.5；格子里回车 → 仍然没有键、`edit_identity` 不动；焦点到视口回车 → 这一帧长出一条 morph 键、显示 0.5、候选清零。
6. `test_the_window_arm_is_what_the_operator_arm_says`：窗口落的键与算子臂落在同一帧、同一个数上。

```
mise run test --tier fast --pattern 'test_96*' -j 7
counts: cases=6 passed=6 failed=0 errored=0 skipped=0 unknown=0 => green

mise run test --tier fast -j 7
counts: cases=201 passed=201 failed=0 errored=0 skipped=0 unknown=0 => green

mise run test --tier self-test -j 7
counts: cases=385 passed=385 failed=0 errored=0 skipped=0 unknown=0 => green

mise run lint
[lint] 65 backend call(s) under src/gui/qml, all of them callable
```

逐命令基线脚本：`--script-only` 写出 307 条命令 / 318 行；拿 fixture 真跑了一小段（`--from 0 --to 5`），`plan_commands 307`、`failed_commands []`，编辑键与 keypose 成对落地。

表：`mmdm_gui.exe --api-json` = `schema mmdm.api/13`，111 条算子 / 62 visible；三条 edit 门 visible、`writes ["view"]`；`properties_field` 仍是 `["document","view"]` 且仍带 `phase`（面板六个相位没动）。

### 越界与跨票

- 候选**不累积**：同一帧上先举 py 再举 rz，第二笔按求值后的姿态重新举，py 会丢。这是原本就有的行为（preview 相位一直是这形状），本票只是把 commit 拿掉之后它变成唯一的路。界面不受影响：姿态七格走的是 `properties_field`（它自己握着七格，能累积），morph 与镜头本来就一格一值。逐命令基线脚本正是因此改成"每举一次就落一次"。
- 工具的读数会随这次改动变一份：命令从 268 条变成 307 条（111 条 edit_pose 各带一条 keypose，原来只有 12 条独立 keypose），每条的 `edit_pose` 答复从"写键的结果"变成"举住的候选"。落在编辑数据上的最终键与旧的一样（hold→key→hold→key 与旧的 commit→commit 逐字节相同，已实测）。
- `edit_camera` 原来的"播放中不落键"拒绝随 commit 分支一起消失：举候选与播放无关。`keypose` 那一侧的同类顾虑没动。
- `gesture_writes.cpp` 的门计数注释、`edit_writes_internal.h` 都没碰（本票没有增减门）。
- 包内 PYTHON-API 与版本号由主线渲染/加一。
