# 01: 删掉被完全覆盖的算子

**What to build:** 表的 visible 部分里，八个"同一件事的第二个名字"消失：`content_digest`、`motion_set_camera_key`、`camera_gizmo`、`viewport_picture_shot`、`time_display`、`play`、`view_mouse`、`gizmo_mouse`。用户改用留下的那一条：`digest`、`camera_set_key`、`handles`、`screenshot`、`time_view`、`step_frame`、`viewport_pointer`。`viewport_key` 经核没有被覆盖，留在表里（internal，名字、参数、答复都不动，理由见 Comments）。

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] `--api-json` 里不再有这八个名字；调其中一个与调一个从不存在的名字分不开（同一个 UnknownOperator 拒绝、同一个退出码），不是旧答复。
- [x] `digest`、`camera_set_key`、`handles`、`screenshot`、`time_view`、`step_frame`、`viewport_pointer`、`window_key` 的答复与参数一字未变。一处例外：`viewport_pointer` 的 `writes` 从空变成 `view`、summary 改写（它现在自己落这一格），`data` 的五格与 `params` 的八条一个字节没动。
- [x] 镜头键写入只剩一份算子门：`camera_set_key` 的答复形状（frame / look_at / angle / distance / fov / perspective / written / action / max_key_frame / no_op）与今天一致；`motion_set_camera_key` 的注册与它的规则函数消失。`camera_key_written` 仍被 edit_camera 与 keypose 调用，拒绝语改成报调用者自己的名字，不再是死名字。
- [x] 仓库内引用这八个名字的地方全部改掉（src/、src/python_scripts/、tools/、tests/）。
- [ ] 算子表版本号已加一；包内 PYTHON-API 重新渲染。没做：版本号由主线在合并时加一（两条链并行，避免撞号），包内文档由主线用 `--api-json` 渲染。

## Comments

### 做了什么

- `src/operators/digest_family.cpp`：删 `content_digest` 的实现、静态断言与注册；`digest_of_a_call` 的拒绝语从写死 `content_digest` 改成 `digest`（一句话只有一个来源），三处说"两个名字"的注释跟着改。
- `src/operators/edit_writes.cpp`：删 `motion_set_camera_key` 的注册与 `motion_set_camera_key_rules`。镜头键的实现只有 `camera_set_key` 那一道门，motion_set_camera_key 是同一笔写的第二个名字。
- `src/operators/record_writes.cpp`、`src/operators/edit_writes_internal.h`、`src/operators/gesture_writes.cpp`、`src/operators/key_writes.cpp`：`camera_key_written` 不再是一个算子的实现，签名去掉没人读的 `session::View`、加一个调用者名字；`framing_as_a_key` 改为对着 `camera_set_key` 的声明拼参数。于是 edit_camera 与 keypose 的拒绝语报自己的名字，而"镜头键写入"在算子层只剩一份。
- `src/gui/interface_viewport.cpp`：`camera_gizmo` 与 `viewport_picture_shot` 的注册、以及只服务于它们的 `write_camera_gizmo_data`、`picture_of_viewport` 删掉（`handles` 已含 camera gizmo 那几格，`screenshot` 抓整窗自行裁）。`view_mouse` 与 `gizmo_mouse` 的两段处理代码搬进 `viewport_pointer`：它成为"处理一次指针"的门（中键拖动导航相机，左/右键走 gizmo 状态机），答复五格（phase / button / pointer_x / pointer_y / pointer_events）逐字节同形，参数表一条不动。相机导航的四个 data 写入器与 `navigation_answered` 没有调用者，一并删。
- `src/gui/viewport.cpp`、`src/gui/viewport.h`：`hand_over` 拆成"记两格"的 `note_pointer`；控件自己的事件入口把事件交给 `MainWindow::pointer_arrived`，不再按名字调算子。
- `src/gui/window.cpp`：`pointer_arrived` 不再按名字分派三个算子：滚轮落 `move_view(gesture=zoom, steps, width, height)`（它是同一次相机导航），其余按 `viewport_pointer` 落。没有任何门要处置的事件由窗口记在控件上。
- `src/gui/interface_time.cpp`：删 `time_display` 与 `play` 的注册与 `write_play_data`。`time_view` 的读数覆盖 time_display 的读那一半；四个 setter 写的是控件自己的显示格（见下）。
- `src/python_scripts/timeline_probe.py`：`play(ticks=2)` 改 `step_frame(frames=2)`；`play_pause` 仍是无参调用（它的语义变更不是这一票的事）。
- `src/python_scripts/gizmo_probe.py`、`src/python_scripts/gizmo_window.py`：`gizmo_mouse` 改 `viewport_pointer`（移动那一相带 `button=left, held=True`，与今天"按下才拖动"的语义一致）。
- `tools/portable_common.py`：timeline_probe 的那句说明跟着脚本改成"steps two frames on"。
- `tests/window_ledger.py`：新判据模块占一行窗口冷启动预算（2 次）与一条 `[window-run]` 理由。
- `tests/test_52_the_readings_the_door_answers.py`：digest 那一臂不再问 `content_digest`（主语已不存在）；镜头写入那一臂改问 `camera_set_key`。
- `tests/test_91_the_covered_operator_names_are_gone.py`：新判据。

### 判据在哪

`tests/test_91_the_covered_operator_names_are_gone.py`，四个用例：

1. `test_no_gone_name_is_in_the_table`：窗口程序 `--api-json` 的算子表里没有那八个名字。
2. `test_a_gone_name_is_indistinguishable_from_a_name_that_never_existed`：脚本里逐个调它们，结果（异常类、退出码、状态）与调一个从不存在的名字完全相同。
3. `test_the_unknown_name_refusal_is_the_one_the_table_declares`：那个拒绝就是表里 `python_module.refusals` 声明的 UnknownOperator 那一条（异常名与退出码都取自表，不写死数）。
4. `test_the_kept_names_are_still_there_with_their_declaration`：八条留下的算子每条都在表里恰好一次，参数表（名字:类型:必填）与答复字段名逐条与今天相同。

跑过的命令与读数：

```
mise run test --tier fast --pattern 'test_91*' -j 7
counts: cases=4 passed=4 failed=0 errored=0 skipped=0 unknown=0 => green

mise run test --tier fast -j 7
counts: cases=172 passed=172 failed=0 errored=0 skipped=0 unknown=0 => green

mise run test --tier self-test -j 7
counts: cases=385 passed=385 failed=0 errored=0 skipped=0 unknown=0 => green

mise run lint
[lint] 65 backend call(s) under src/gui/qml, all of them callable
```

产品侧另跑了几段一次性脚本（不进仓库）：`viewport_pointer` 的一次按下-拖动-放开把骨头从像素 358 拖到 398，答复五格与计数器照旧；中键拖动把 yaw 从 0 转到 0.2；`window_pointer` 的一格滚轮把 distance 从 -45 推到 -30；`window_key("space")` 仍落在 `viewport_key` 并把播放翻过来。`--api-json` 前后：119 条 → 111 条。

### 越界与跨票

- `viewport_key` 没删，留 internal，名字、参数、答复、keymap 的八个键与 `gesture_begins_a_modal_drag` 都不动。原因是"window_key 覆盖 viewport_key"不成立：window_key 是投递门（把真 QKeyEvent 送进窗口，落到 keymap 那一行），viewport_key 是那个落点门。删掉落点门，脚本 `window_key("g")` 会"投递成功但什么也没发生"，而键表里 g 仍写着已绑定——这正是用户以为被保住、实际被拿走的那件事。所以这一票是八个名字，不是九个。
- `time_display` 删掉后少了什么，写明：它的读数由 `time_view` 覆盖；四个 setter（zoom / scroll / scroll_row / filter）写的是控件自己的显示格，不是会话值，控件自己的滚轮与捏合本来就直调 `set_display`。zoom 与 scroll 仍可由脚本经 `window_pointer(phase="wheel")` 送一个真滚轮到达；**scroll_row 与 filter 从此没有脚本门，也没有新增替代**。
- `viewport_pointer` 的 `writes` 从空变成 `["view"]`：它的实现现在自己落这一格（以前是把事件递进控件，由 view_mouse / gizmo_mouse 两次嵌套调用落）。这是表上唯一一处被本票改动的声明，`data` 与 `params` 没动。
- `camera_key_written` 与 `framing_as_a_key` 还活着，因为 edit_camera 的 commit 与 keypose 仍调它们；05 票把它们与那条路径一起删。它们的拒绝语现在报调用者（edit_camera / keypose）的名字。
- 别的票会删 `open_session`、`motion_restore_record` 等，本票没碰；`tests/test_52` 里 `open_session` 那一处仍按原样走。
- 观察到但没处理：一次性脚本在 time view 的坐标上连续触发内置手势脚本时，内嵌 CPython 报 `PyImport_AppendInittab() may not be called after Py_Initialize()` 并中止；单独复现（只发 press/release）跑不出来，且这条路不经过本票改动的任何代码（时间视图的手势脚本由控件直接跑，不经 pointer_arrived）。留给主线判断是否需要单独一张票。
