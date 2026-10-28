# 02: 松手不再落笔，回车才落笔（单骨）

**What to build:** 指针拖拽松手**不再**写键：松手只结束这次拖拽，候选姿态留在会话里，按回车才把它写成键（一次事务、一条撤销项），Esc 丢掉。回车接到已有的"把这一帧的姿态写成键"那条动作上（键位表加一行），不新立一个动作。候选的清空口变成切帧、切模型、撤销（与 MMD 在切帧时清空候选一致），**切换选择不清空**——点空白取消选择、点另一根骨都不再动它。候选不是一次编辑：工程不变脏、撤销栈不涨、导出面看不见。状态行用一句话点名"几根骨的候选姿态待落笔：回车写入 / Esc 丢弃"。会话状态那格"候选握着的那根骨"从单值改成一格身份数组（旧名不留别名），候选的帧不进这一格。播放（驻留节拍在跑）中回车给出具名拒绝。修订视口输入与拖动那两条决定，并更新词汇表里手势覆盖那一条。

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] 拖一根骨、松手：零条键、零条撤销项、工程不变脏
- [x] 松手后按回车：恰好一条撤销项，键值等于用户摆出来的姿态
- [x] Esc：候选丢弃，画面回到键上的姿态，撤销栈深度不变
- [x] 切帧清空候选；切模型清空候选；撤销清空候选
- [x] 点空白取消选择、点另一根骨：候选都还在，之前挪好的值没丢
- [x] 同一根骨再拖一次是接着候选继续挪，不是回到上一次松手前的值
- [x] G / R 模态同样只有回车确认，左键点击不再是确认
- [x] 播放中按回车被具名拒绝，撤销栈不动
- [x] 状态行点名候选姿态的骨数；候选在机读状态那格数组里看得见（切换选择之后仍然看得见）
- [x] 视口输入与拖动那两条决定各有一段修订，词汇表的手势覆盖那一条跟着改，索引摘要各加一句

## Comments

### 命令与读数（先红后绿）

- 红（产品还没改，判据已改成新期望）：`mise run test --pattern "test_192*|test_160*" --no-build -j 4` → 8 条 / 4 红，原样：
  `[FAIL] test_160 … test_A_a_drag_on_a_handle_writes_one_translation_key…: + 1`、
  `the release replayed nothing at all (evaluation_replay=0): the edit never reached the world`、
  `the reading 'gesture_bone' carries no integer in ['child','dragged','frame','gesture_bone','keys',…]`、
  `the release did not hand over exactly one batch (uploads [5, 6, 7, 7]): the written pose never reached the picture`、
  `the release did not land exactly one undo entry (depth 0)`。读数文件 `build/test-results/20261025T065332Z-pattern-j4.txt`。
- 红（新票面判据第一版，控制端口那条路）：`--pattern "test_201*"` → 8 条 / 1 红 1 错（状态行那句话在控制端口那条路上根本没被刷新；`profile=stable` 把物理驱动的子骨冻住）。读数 `20261025T070606Z-pattern-j4.txt`。改成窗口 `python --script` 探针 + `--profile none` 之后绿。
- 绿（本票全部判据 + 受影响的邻居）：`mise run test --pattern "test_16*|test_18*|test_19*|test_40*|test_193*|test_200*|test_192*|test_201*|test_160*|test_33*|test_17_*|test_195*|test_197*" --no-build -j 4` → `[RESULT] passed 297, failed 0, errored 0, skipped 0, unknown 0`，读数 `build/test-results/20261025T073549Z-pattern-j4.txt`（297 cases / 43 modules）。
- 绿（邻居一圈）：`--pattern "test_156*|test_184*|test_198*|test_61_*|test_113*|test_66_*|test_38*|test_01_*|test_82*"` → `passed 94, failed 0`，读数 `20261025T073703Z-pattern-j4.txt`。
- `mise run build` 绿（`[OK] …\build\mmdm.exe`）。提交之后（pre-commit 的 clang-format 重排过三个源文件）又重建一次并原样重跑上面那一条窄跑：`passed 297, failed 0`，读数 `build/test-results/20261025T074954Z-pattern-j14.txt`；整条快速档 `mise run test --no-build -j 8` → `cases=1567 passed=1567 failed=0`，读数 `20261025T074759Z-fast-j8.txt`。

### 产品改了什么

- `GizmoSession::release()` 只结束拖拽：不再 `apply_edit_request`、不再写键、不再涨撤销栈；它仍然落帧、仍然收尾装配（`fill_range_after_edit`），否则松手之后下一次拾取没有蒙皮结果可读。
- `run_keypose_op()` 成为唯一的写路径：读的是求值出来、候选压在上面的那一份姿态，两个分量一起写；`commits_a_candidate = candidate.holds() && candidate.bone == bone`。
- 键位表加一行 `return → mmdm_action_keypose`（不新立动作）。`AppSession::keypose` 在驻留节拍跑着时整条具名拒绝（"…the resident playback beat is RUNNING… NOTHING was written and the undo stack did not move"），撤销栈不动。
- 清空口：切帧（`stand_on` 那一处本来就丢）、切模型（`adopt`）、Esc（`cancel_drag` 与视口那条）、撤销（`AppSession::undo_or_redo` 与 `GizmoSession::run_undo_op` 两个入口）；**选择变化不再清空**（`press`/`SelectBone`/`clear_selection` 里那三处 `clear_gesture_override()` 删掉）。
- 机读状态那格：`SessionCell::GestureBone`（int）→ `GestureBones`（名字数组，`gesture_bones`），旧名不留别名；候选的帧不进这一格。
- 状态行：`AppOutcome.product_summary` 上追加一句 `<N> bone(s) hold(s) a candidate pose that waits to be keyed: Return writes it, Esc drops it`；`describe_state()` / `session_state_text()` 的意思一个字不动。
- `src/gui/viewport.cpp` + `viewport.h`（**超出"可以改"的清单，已向技术负责人报备并获批**）：回车 / Enter / 空格是视口自己的手势键（与 G / R / Esc 同一处）——结束这条拖拽、调那一条确认动作、收下这个键；Esc 在没有拖拽但握着候选时也丢掉它。左键那一条没动（`confirm_modal_gizmo()` 调 `release()`，已经不写）。
- `src/gui/shell.cpp`（两处）：`set_confirm_callback` 接线（先 `note_the_beat_runs(time_view_ && time_view_->playing())` 再 `run_named_action("mmdm_action_keypose")`）；`the_key_arrived` 不再把回车那一行从窗口那一层派发（回车归视口，见下）。
- 为什么回车不从窗口键位表派发：`PropertiesPanel::commit` 把一次 Return 交给 `QDoubleSpinBox` 的输入框，spinbox 按 Qt 的规矩 `ignore()` 它，事件冒到窗口，窗口把它当成一次落笔——`test_197` 的三条红就是这么来的（`the script drove no two successful Enters at all: [… 'command': 'keypose']`）。所以回车与 G / R / Esc 一样归视口：视口收下它、调动作，焦点不在视口时它不落笔。
- 播放那格读数只有一处来源：`beat_runs_` 是会话里唯一答"节拍在跑吗"的那一格，窗口在交键时说一次（没有第二份播放态；时间视图自己的 `playing()` 是窗口私有那一档）。

### 具名拒绝与接管标记的落点：从 release 移到回车

松手不再写之后，原来住在写回缝里的三件事随写键一起搬到了回车那一条路上，没有消失：物理驱动的骨（`the_pose_is_physics_driven` + `physics_driven_refusal_text`）、摆着旋转的 IK 骨（`rotate_handle_refusal_text`）、IK 关掉的那一帧（`subject.ik_off_message`）各有一句具名拒绝，graph 链的 `ik_takeover` 标记仍是写键那次事务的一部分（`run_takeover_for`）。三条拒绝都发生在 `apply_edit_request` 之前，所以"拒绝 ⇒ 一条键都不写、撤销栈不动"照旧。判据读的就是这个形状：drag / grab + 回车 ⇒ 要么具名拒绝、要么写下键 + 接管标记（图文本 sha 变化、接管帧数 +1）。

### 六个白名单之外的模块：旧期望 → 新期望（都不算弱化）

- `test_16_selection`（WriteBackSeamTest 两条）：旧：一次 drag 直接进写回缝、`edit_attempted`、摘要变化；新：drag 那几格断言 `edit.attempted=False`、`undo_depth=0`，接一条 `keypose:<拾到的骨>:0` 之后按原来的每一条断言写回缝（算子名、`interactive entry`、产物字节与 sha、重算范围、不 stale）。注入那条（`MMDM_EDIT_BYPASS`）同形：drag 不写、keypose 那一下被抓住。弱化没有：断言的一条没删，只是落点从松手换成回车。
- `test_18_keyframing_loop`（LoopClosedTest 一条）：旧：grab 之后 `upload_before/after` 与 `edit_request` 都在 grab 那一格；新：`upload_before` 读 grab（按下去那一刻的字节），`upload_after` 与 `edit_request` 读 keypose，并多断言一条"回车写下去的那一份键没有改变要传的字节"（键复现你看见的那一份）。"上传字节 == 独立生产者重算的同一帧"原样保留，而且现在连平移分量一起走 CLI `motion_set_key`。
- `test_19_ik_grab_key_space`（DragSeedEntranceTest 一条）：旧：grab 那一格带 `edit_request`；新：grab 那一格仍判"拖拽的种子是键空间的数"，`edit_request` 读接在后面的 keypose，并加一条"松手没进写回缝"。
- `test_40_ik_grab_gui`（J1 接管 / J2 旋转拒绝两条）：旧：grab 自己写键、自己接管；新：grab + `keypose:左足ＩＫ:20`，`takeover_*`、`graph_sha_*`、`pose_changed` 读 keypose，`amount`/`axis_vector`/`drag` 仍读 grab，"骨世界位移沿轴 == amount"原样判，并加"松手没进写回缝、撤销栈没动"与"回车没有改变要传的字节"。J2 读的那一格从 `results[1]` 换成 `results[2]`，拒绝的四条断言（没进写回缝、字节没变、图没变、账没动）一条不少。
- `test_193_the_ik_graph_comes_from_the_model`（窗口那一臂 + 两路逐字节相同的三条）：旧：像素上 press/move/release 三下之后接管账就有 `frame=0`；新：那串像素动作后面接一次 `viewport_key return`（一次手势 = 按 / 拖 / 松 / 回车），`GRAB` 那行同时报 `released`。两路同形的判据（三格相同、保存出来的图逐字节相同）原样判，且现在两路真的在同一步上接管。
- `test_200_the_drag_produces_key_space_numbers`（票 01 的判据，A/B/C/E/F 五条）：旧：drag 那一格报 `bone_world_before/after` 与写下去的 `transform`；新：一次手势的两次读数各读各的——`drag.start` / `amount` / `axis_vector` 读松手那一格，`bone_world_before/after`、`transform`、`edit_*` 读回车那一格（`one_gesture()` 只做这一件事）。"键里的数是世界步长换算回父骨那一帧"的每条断言原样保留。
- 一处产品侧的修补是这几条逼出来的：写键那一下的 `before` 必须是"候选压上去之前"的那一份（候选在按下与回车之间一直压在求值上，回车时再读就已经是候选了）。所以按下那一刻把那一份姿态记在会话里（`candidate_seed_*`），回车写键时用它当 `pose_before` / `bone_world_before`。没有它，test_40 的"沿轴位移 == amount"与 test_200 的 A/B/F 都会读到 `0`。

### 已知的疤（留给下一票）

- 候选仍是单骨（票面就是单骨）。候选在 A、选择换到 B 之后回车，写的是 B 这一帧的姿态，A 的候选留着——"一次拖动动全部选中的骨、回车写整组"是 04 的射程。
- `--gizmo-dump` 那条脚本路上，"一次手势"现在也要写成 drag + `keypose` 两步；判据里凡是判"手势的结果"的地方都读两步各报各的格。

### 没做

- 没跑全量档、没跑自检档、没打包、没动别的票与 ADR-0051/0054/0055/0060。
### 合进 main 之后的两条跨票红（票 10 / 票 09 先落地造成的交互，收尾时改判据）

- 票 10 落地后这条臂的像素必须换：`test_16_selection.HeadlessEqualsGuiTest` 的 `OPS` 原来按 (740,161) 按下，票 10 让物理骨不再可拾取之后那个像素一个可拾取的骨都没有（`[FAIL] gizmo: pixel (740, 161) has no pickable bone (101 candidates, 0 hits): a drag must pick the skeleton bone first.`）。现在那两串像素从产品自己的读数读出来：一次 `gizmo_dump` 的 `pick:640,300` + `hit:rotate:640,300`，那根骨的枢轴投影（`handle_hit.pivot_screen`）就是后面两串拖拽按下的像素（`(640, 343)`），没有手填新的常量。判的还是"独立 gizmo_dump 与 GUI 探针逐 op 的 `transform_sha256` 相同"，一条断言没改。读数：红 `passed 65, failed 1`（20261025T075958Z-pattern-j14.txt），绿 `passed 66, failed 0`。
- 候选那一格改名之后，票 09 的判据跟着改读：`test_210_the_status_line_and_the_star` 原来读机读状态的 `gesture_bone`（整数），票 02 把那一格改成 `gesture_bones`（身份数组，旧名不留别名），所以它红在 `nothing is held after the drag frames (gesture_bone reads None, expected 1)`。现在读 `gesture_bones`，并要求这个数组恰好就是会话说它选中的那根骨（`selected_bone_name`）——"谁握着候选"这件事仍被点名，而"标题没有星、撤销栈与存盘点一动不动、候选不是一次编辑"那几句判词一个字没改。读数：红 `passed 7, failed 1`（20261025T080039Z-pattern-j14.txt），绿 `passed 8, failed 0`；两条一起 `passed 74, failed 0`。
