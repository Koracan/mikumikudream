# 05a0 报告：手势现场成为视图的一格

分支 `stageii/05a0-the-gesture-joins-the-view`，基线 `5b0c8291`。

这一票之后，`mmdm::session::GizmoGesture` 只有一个家：视图那一格。宿主不再握它，借条不再带它，
界面层不再改它；机器读它读视图那一格，写它走视图那道写门。

## 一、View 多了哪一格

`src/session/view.h`：

- 加一格 `GizmoGesture gesture_`，访问器 `const GizmoGesture &gesture() const`。
- 名字冲突的处置：`gesture_` 原来是候选姿态那一格（`GestureOverride`）。那一格改叫 `candidate_`，
  访问器 `candidate()`，按帧 / 模型取候选的那个函数从 `the_gesture_at` 改叫 `the_candidate_at`；
  它的写门从 `write_the_gesture` 改叫 `write_the_candidate`。于是"手势"这个词在视图上只指一件事，
  票面写的那句 `view().gesture()` 就是字面。
- 构造多一个末位形参 `GizmoGesture gesture = GizmoGesture()`；`view_write.cpp` 里每一道门都把它显式带过去
  （`write_the_ways_of_looking` 取新视图那一格：新文档的手势是空的）。
- 新写门 `write_the_gesture(const View &old, const GizmoGesture &gesture)`，样式与其余门一致：
  旧视图 + 一次改动 = 新视图。
- `GizmoGesture::the_value_sequence` 那一格删掉（"这条手势还属于这份值吗"由结构回答：新值就是新视图），
  跟着删掉的是唯一读它的 `GizmoSession::renew_the_gesture` 与它的十四处调用。

## 二、三把键各读了什么

`src/session/view.cpp` 的三段原文：

```cpp
Identity View::compute() const {
    CanonicalBytes payload;
    payload.i64(cursor_);
    write_the_selection(payload, selection_);
    write_the_candidate(payload, candidate_);
    payload.text(preview_);
    payload.flag(attached_);
    write_the_editor_camera(payload, editor_camera_);
    write_the_panels(payload, panels_);
    write_the_display(payload, display_, overlay_);
    write_the_playback(payload, playing_);
    return merkle_identity("view.root", nullptr, 0, payload.value());
}

Identity View::compute_frame_key() const {
    CanonicalBytes payload;
    write_the_candidate(payload, candidate_);
    payload.text(preview_);
    return merkle_identity("view.frame", nullptr, 0, payload.value());
}

Identity View::compute_picture_key() const {
    CanonicalBytes payload;
    payload.i64(cursor_);
    write_the_selection(payload, selection_);
    write_the_candidate(payload, candidate_);
    write_the_gesture(payload, gesture_);
    payload.flag(attached_);
    write_the_editor_camera(payload, editor_camera_);
    write_the_display(payload, display_, overlay_);
    return merkle_identity("view.picture", nullptr, 0, payload.value());
}
```

逐格：

| 键 | 读的格 | 手势在不在里面 |
| --- | --- | --- |
| `identity`（状态快照的键） | 游标、选择、候选姿态、预览、附着、编辑器相机、面板、显示开关、播放 | 不在 |
| `frame_key`（帧求值的键） | 候选姿态、预览 | 不在（它不改变这一帧求值出来的东西） |
| `picture_key`（画面的键） | 游标、选择、候选姿态、**手势**、附着、编辑器相机、显示开关 | 在（视口拖动时画的就是它） |

两条实现口径，写在这里好让评审判它：

1. `picture_key` 读的是手势**整格**，不是一份"画它读了哪几格"的清单。理由：那份清单会是"画面依赖什么"的
   第二个来源，而它一定会过期（加一格就忘）。整格没有这个风险，代价也量得出来——三个键都是**值的函数**，
   写一次同样的值算出来的键不变，所以一次没有改动的手势写入（每拍的 `handles` 读数会写 `site`）不会让
   画面变旧；真的改了值（拖动、换帧、落笔）本来也就换了画面。
2. 写手势是"读那一格、改掉、交回去"（`GizmoSession::the_gesture_moves`）。不是"一次调用攒一个局部副本、
   收尾交一次"：机器的方法互相调用（`run_op_inner` → `press` → `begin_drag` → `move`），
   局部副本会在内层交回之后被外层盖掉；每一步都落回去，读的一律是视图里那一格，嵌套就自然是对的。

## 三、宿主那一格怎么死的

一路删掉的持有者与转发：

| 东西 | 原处 | 处置 |
| --- | --- | --- |
| `SessionHost::gesture_` 与 `gesture()` | `src/control/host.h:78,134` | 删（含文件里那条"手势由宿主握着"的注释与 `gizmo_gesture.h` 这条 include） |
| `HostSessionLender::gesture_` 与构造形参 | `src/control/host_session_lender.h:17,39` | 删；构造只剩 `(session, surface)` |
| `SessionBorrow::borrow(operator_name, site, gesture)` | `src/session/session_borrow.h:24`、`.cpp:31` | 形参删；借条上那一格 `read.gesture` 一起删 |
| `ReadingContext::gesture` 指针 | `src/core/__TO_REMOVE_operator_call.h:62` | 删（前向声明也删） |
| `AppSession::borrow_writing_context(..., gesture)` | `src/session/app_session.h:492`、`.cpp:520` | 形参删 |
| `temporary_session` 栈上那一份手势 | `src/cli/temporary_session.cpp:50` | 删（没有窗口的那一跑不再自己造一份） |
| `TheHostCells::gesture`（新树宿主面那一格） | `src/operators_next/the_host_cells.h:54` | 删（它在新树里是第二批要死的东西，这一票顺手剪掉，否则它是第二个持有者） |

`gizmo_actions.cpp` 里那条 `ctx.read.gesture = &gesture;`（为 `set_controller_value` 铺借条）一并删掉：
借条上不再有手势这一格。

## 四、机器与算子怎么读手势

`GizmoSession` 的 56 个带手势形参的方法全部去掉形参，改成两句话：

```cpp
//   手势住在视图里：它是视图的一格，读它读那一格，写它走视图那道门。
const GizmoGesture &the_gesture() const { return timeline().view().gesture(); }
//   手势的一步：那一格取出来、改掉、交回去。
template <class Change> void the_gesture_moves(Change change) {
    GizmoGesture gesture = timeline().view().gesture();
    change(gesture);
    timeline().take_the_view(write_the_gesture(timeline().view(), gesture));
}
```

读的点变成 `the_gesture().site` 之类，写的点变成 `the_gesture_moves([&](GizmoGesture &gesture) { ... });`
（一次同一条写路的连续几步合成一次交回；`forget_the_gesture` 那十二格是一次）。
`renew_the_gesture` 与它读的那一格一起删。

`AppSession::mouse_op / pick / select_index / select_bone / keypose / select_row / undo / redo /
discard_candidate_pose / undo_or_redo / note_bone_pixel` 与 `edit_pose` 都去掉了手势形参：
它们调的机器自己读视图。

读数那一族：

```cpp
AppCameraGizmo the_camera_gizmo(const AppSession &session, ViewportSite site);
AppGizmoReading the_handles(AppSession &session, ViewportSite site);
AppProperties the_properties(AppSession &session);
```

## 五、界面层两处写者改成什么

`src/gui/interface_viewport_input_operators.cpp` 的两处（`run_the_gizmo_mouse` 与 `run_the_viewport_key`）
原先各有一行 `session::GizmoGesture &gesture = window.host().gesture();`，然后自己改它。现在这一行没有了：
两处只调机器（`press_pointer / press_grab / move / release / cancel_drag / begin_modal`），机器读视图那一格、
写视图那一格；界面层要读"手上有没有拖拽"就读机器的读数（`gizmo.dragging()`、`gizmo.grab_armed()`）。
答案里带的是这一步自己的那几格（哪条内层命令落了、成没成、轴与增量），手势的现场不在答案里，也不在窗口手里。
五个小助手（`the_pointer_presses / the_pointer_drags / the_pointer_lets_go / the_drag_is_dropped /
the_modal_drag_begins`）也一并去掉了手势形参。

## 六、05a3 的 properties / handles 现在能怎么写

两句话：

- 签名里不再有手势：`the_properties(session)`、`the_handles(session, site)`（`the_camera_gizmo(session, site)`、
  `the_view_camera(session, site)`、`the_pose(session)`、`the_pose_if_computed(session)`、
  `the_morph_weight(session, selected)` 同理）。
- 要手势就在实现里读三份值那一份：`session.timeline_session().view().gesture()`。
  新树上更直白：`the_properties(const EditData &, const View &, const DerivedStore &)` 收 `const View &`，
  手势是 `view.gesture()` —— 它已经是三份值的一部分，读数不需要任何人递它进来。

顺带一条给 05a3 的提醒：`pose_fields` 与 `drawn_handles` 会写手势的两格（`evaluated_frame`、`site`）。
写走的是视图那道门，所以读数算完视图会换一份新的（`identity` 与 `frame_key` 不变，`picture_key` 只在
值真变了时才变）。新树的读数不落地，那两格应该跟着"求值器算过哪一帧"与"交接带来的像素"走，而不是写进视图。

## 七、验收读数（六条）

### 1. `mise run build` 与 `mise run lint`

```
$ mise run build ; echo exit=$?
[OK] ...\build\mmdm.exe
exit=0
（同一棵树里 mmdm_gui.exe 也在：build/mmdm_gui.exe，9383936 字节）

$ mise run lint ; echo lint_exit=$?
[lint] $ python scripts/lint/source_hygiene.py --all
lint_exit=0
```

### 2. 手势只有一处家

```
$ git grep -n "gesture_" -- src/control
（零行）

$ git grep -n "GizmoGesture" -- src
src/operators/gizmo_actions.cpp:95:    the_gesture_moves([&](GizmoGesture &gesture) { gesture.site = site; });
src/operators/gizmo_actions.cpp:172:        the_gesture_moves([&](GizmoGesture &gesture) { gesture.dragging = false; });
src/operators/gizmo_actions.cpp:266:    the_gesture_moves([&](GizmoGesture &gesture) { gesture.dragging = false; });
src/session/gizmo_gesture.h:49:struct GizmoGesture {
src/session/gizmo_session.cpp:185:    the_gesture_moves([&](GizmoGesture &gesture) { gesture.evaluated_frame = frame; });
src/session/gizmo_session.cpp:190:    the_gesture_moves([&](GizmoGesture &gesture) {
src/session/gizmo_session.cpp:220:        the_gesture_moves([&](GizmoGesture &gesture) { gesture.frame = timeline().display_frame(); });
src/session/gizmo_session.cpp:227:        the_gesture_moves([&](GizmoGesture &gesture) { gesture.frame = the_frame_of(); });
src/session/gizmo_session.cpp:238:    the_gesture_moves([&](GizmoGesture &gesture) { gesture.site = site; });
src/session/gizmo_session.cpp:386:    the_gesture_moves([&](GizmoGesture &gesture) { gesture.evaluated_frame = -1; });
src/session/gizmo_session.cpp:451:    the_gesture_moves([&](GizmoGesture &gesture) { gesture.site = site; });
src/session/gizmo_session.h:222:    const GizmoGesture &the_gesture() const { return timeline().view().gesture(); }
src/session/gizmo_session.h:226:        GizmoGesture gesture = timeline().view().gesture();
src/session/gizmo_session.h:307:        the_gesture_moves([&](GizmoGesture &gesture) {
src/session/gizmo_session.h:313:        the_gesture_moves([](GizmoGesture &gesture) { gesture.drag_armed = false; });
src/session/gizmo_session.h:324:        the_gesture_moves([&](GizmoGesture &gesture) {
src/session/gizmo_session.h:331:        the_gesture_moves([](GizmoGesture &gesture) { gesture.grab_armed = false; });
src/session/gizmo_session_camera.cpp:35:    the_gesture_moves([&](GizmoGesture &gesture) {
src/session/gizmo_session_camera.cpp:60:    the_gesture_moves([&](GizmoGesture &gesture) { gesture.dragging = true; });
src/session/gizmo_session_camera.cpp:86:    the_gesture_moves([&](GizmoGesture &gesture) {
src/session/gizmo_session_camera.cpp:107:    the_gesture_moves([&](GizmoGesture &gesture) {
src/session/gizmo_session_controllers.cpp:51:    the_gesture_moves([&](GizmoGesture &gesture) {
... (其余同一个形状：the_gesture_moves 的形参)
src/session/view.cpp:74:void write_the_gesture(CanonicalBytes &out, const GizmoGesture &gesture) {
src/session/view.cpp:177:           bool playing, GizmoGesture gesture)
src/session/view.h:67:         GizmoGesture gesture = GizmoGesture());
src/session/view.h:77:    const GizmoGesture &gesture() const { return gesture_; }
src/session/view.h:111:    GizmoGesture gesture_;
src/session/view_write.cpp:25:View write_the_gesture(const View &old, const GizmoGesture &gesture) {
src/session/view_write.h:21:View write_the_gesture(const View &old, const GizmoGesture &gesture);
```

（完整 65 行都不是"第二个持有者"，逐类说清：一类是类型本身与它的载荷写入器；一类是
`the_gesture_moves` 那一个形参（一次写路的局部副本，不是任何对象的格）；一类是视图那一格与它两道门。）

### 3. 三把键的归属

见第二节（`compute` / `compute_frame_key` / `compute_picture_key` 三段原文与那张表）。

### 4. 算子条数

```
$ ./build/mmdm.exe --api-json | py -c "import json,sys;print(len(json.load(sys.stdin)['operators']))"
73
$ PATH=<qt bin>:$PATH ./build/mmdm_gui.exe --api-json | py -c "..."
112
```

### 5. `mise run test --tier fast --no-build -j 8`

```
[INFO] tier=fast jobs=8 pattern=test_*.py elapsed=12.3s perf=0
[RESULT] passed 134, failed 0, errored 0, skipped 0, unknown 0
counts: cases=134 passed=134 failed=0 errored=0 skipped=0 unknown=0 => green
[OK] tests
```

（全量档没跑：它一开头就要 `build/portable-build/mmdm.exe`，那是另一份构建，不在这一票的验收里。）

### 6. 这一票的一处与票面字面的出入

票面写"View 加一格 `GizmoGesture gesture_`"，而这个名字当时属于候选姿态那一格。取舍是：把"手势"这个名字
让给 `GizmoGesture`（票面与 05a3 都按 `view().gesture()` 说事），候选姿态改叫 `candidate`——它本来在注释与
判词里就一直叫"候选姿态"。改动范围：`view.h/.cpp`、`view_write.h/.cpp`、`timeline.h/.cpp`、
`timeline_gesture.cpp`、`timeline_world.cpp`、`operators_next/the_values.cpp`。
