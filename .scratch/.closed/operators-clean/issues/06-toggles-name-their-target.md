# 06: 两个开关说目标，不翻转

**What to build:** `play_pause` 与 `attach_view` 的参数变成必填，语义是"要到的状态"而不是"翻过去"。界面上三处（View 菜单的播放行、时间视图的播放按钮、View 菜单的附着行）改为先读当前状态、再传相反值：播放状态用新转 visible 的 `playback` 读，附着状态由窗口画菜单勾选时本来就在读的那一格读。

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] `play_pause(playing=true)` 在停止时开始播放、在播放时答复 `no_op`；`play_pause()` 无参被拒
- [x] `attach_view(attached=true)` 在已附着时答复 `no_op`；无参被拒
- [x] 按 P、点时间视图的播放按钮、点 View 菜单的播放行，三者行为一致且仍然一次调用
- [x] 点 View 菜单的附着行仍然一点就切，菜单勾选跟着变
- [x] 剧本跑完不会因为菜单行而多出撤销项
- [ ] 算子表版本号已加一；包内 PYTHON-API 重新渲染。没做：由主线在合并时处理。
- [x] 注：这里的实现选择与表格注记（"用内置脚本先读再写"）不同，理由见 spec 的第四节；若否决，本票改为两条脚本落地

## Comments

### 做了什么

- `src/operators/view_writes.cpp`：`play_pause` 收必填的 `playing`，`attach_view` 的 `attached` 由可选改必填，两条都只说目标：要到的状态与当下相同就写 `no_op`、不碰视图；不同才写。`play_pause` 的答复在没动的那一支只写 `playing` 与 `no_op`，动的那一支才写 `frame` 与 `written`（`write_playback_data` 多一个 `changed`）。"手里还举着手势时不许起播"那条拒绝原样留着，只挂在"要起播"那一支上。
- `src/gui/action_table.{h,cpp}`：`ArgFrom` 多两格 `PlaybackSwitch`、`AttachmentSwitch`，与已有的 `DisplaySwitch` / `PanelSwitch` / `PhysicsSwitch` 同形；`mmdm_action_play_pause` 的 args 变成 `{playing, PlaybackSwitch}`，`mmdm_action_view_attach` 变成 `{attached, AttachmentSwitch}`（这一行原来一个实参都不带，靠 `attach_view` 自己翻转）。
- `src/gui/window.cpp`：`trigger` 里加这两格——`PlaybackSwitch` 读 `view.playing()`、`AttachmentSwitch` 读 `view.attached()`，都传相反值；"读当前状态"仍然只有这两格视图单元一个来源（与菜单勾选、与 `playback` 读数同一格）。`row_holds_a_cell` 收进 `play_pause`，`one_row_of_table` 给播放行一个勾选（`view.playing()`）。
- `tests/test_99_the_two_switches_name_their_target.py`：新判据（6 个用例，一扇窗口）。

没有动 `viewport_key` 的 space 那一支：它本来就是 `session::write_playback(view, !view.playing())`，不借道 `play_pause`（已核）。时间视图的播放按钮与 `ctrl+P` 都 `trigger` 同一条菜单行，本票没有新增调用点。

### 判据在哪

`tests/test_99_the_two_switches_name_their_target.py`，一扇真窗口、一份脚本（`run_code` 一次请求），六个用例：

1. `test_both_doors_refuse_a_call_that_names_no_target`：`play_pause()` 与 `attach_view()` 都被拒，拒绝语里点名缺的那个参数。
2. `test_play_pause_writes_the_state_it_is_given`：停止时 `playing=true` → `written`；再来一次 → `no_op` 且 `playing` 仍为真；`playing=false` → `written` 且为假。
3. `test_attach_view_writes_the_state_it_is_given`：`attached=true` → `written`；再来一次 → `no_op`；`attached=false` → `written`。
4. `test_the_key_the_button_and_the_row_are_the_same_one_call`：三条路各自从"停止"起步——`window_key(p, ctrl)` 的答复说 `lands_on: mmdm_action_play_pause`、`landed: play_pause`，起播了；时间视图播放按钮那一格（`widgets` 名册里的 `mmdm_time_view_play`，按它的几何点下去）的按下答复 `item` 就是它，起播了；`trigger_action(mmdm_action_play_pause)` 的答复 `command: play_pause`，起播了，再点一次又停下。
5. `test_the_attachment_row_turns_the_cell_and_the_tick_follows_it`：同一条附着行点三次，`state.view_attached` 依次为真、假、真——那一行的勾选格就是这一格（`one_row_of_table` 读的同一处），窗口菜单没有第二个读数。
6. `test_no_row_of_this_adds_an_undo_entry`：整串跑完 `state.undo_depth` 与开头相同。

```
mise run test --tier fast --pattern 'test_99*' -j 7 --no-build
counts: cases=6 passed=6 failed=0 errored=0 skipped=0 unknown=0 => green

mise run test --tier fast -j 7
counts: cases=218 passed=218 failed=0 errored=0 skipped=0 unknown=0 => green

mise run test --tier self-test -j 7
counts: cases=385 passed=385 failed=0 errored=0 skipped=0 unknown=0 => green

mise run lint
[lint] 65 backend call(s) under src/gui/qml, all of them callable
```

两份读数都跑在重新构建过的 `build/` 上（这台 worktree 的 configure 缓存完好，`mise run build` 走的是"configure skipped"，没有碰 Qt 那一份安装）；`--api-json` 里 `play_pause` 的参数是 `(playing, required)`、`attach_view` 是 `(attached, required)`，两条 `writes` 都还是 `["view"]`。

`tests/test_81_the_max_key_frame_is_the_last_key.py` 里那一处 `play_pause()` 改成 `play_pause(playing=True)`（它要的是"起播"，不是翻转）。

### 越界与跨票

- 判据 4 的"菜单勾选"没有第二个读数可用：窗口菜单的 `checked` 只在窗口自己的 `one_row_of_table` 里算，读它的是 QML 的 `Menu`，没有一个算子把这一格报出来。所以判据读那一格的**来源**（`state.view_attached`），并在票里说明这一点；若将来要直接判勾选，得先有一条读菜单格的读数，那是另一张票。
- 播放行现在带勾选（`row_holds_a_cell` 收进 `play_pause`）：一个"正在播放"的勾。这一格与 `playback` 读数、与触发时读的那一格是同一处，没有新增来源。
- 环境：收尾时主干上报着一个与本批票无关的 Qt 打包问题（`tools/verify_qt.py` 钉三个 archives，那份 Qt 只有两个），那边在处置。按 lead 的交代没有碰 Qt 相关的任何东西；这台 worktree 的 configure 缓存完好（`mise run build` 打印 "configure skipped"），所以本票的编译与整跑都照常做完了。主干那边修好之后，合并时正常走一次构建即可。
- 包内 PYTHON-API 与版本号由主线渲染/加一。
