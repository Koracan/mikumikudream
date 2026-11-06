# 21: 会话变了，窗口统一响应（架构）

**Status:** claimed

用户把 GUI 的整体预期说清了：

> 移动帧应该直接调 `set_frame` 算子，造成会话状态改变 -> 窗口响应式刷新。窗口要能响应式地对会话状态改变做出反应，这是我对 GUI 设计的整体预期。对于"语义上只对会话负责"的操作（例如改帧位置就是这种），"操作调算子 -> 算子改会话 -> 窗口响应会话" 这条路上，前两者根本不用知道窗口的存在。窗口对会话状态的响应要有一个统一的调度。

今天这套是**反着的**：手势知道窗口，算子不知道会话变了会怎样。

## 今天的事实（我读的）

- 时间视图的手势（点击 / 拖动 / 帧号回车）走 `TimeView::land_a_frame()` → `apply_frame()` → 然后**直接调**窗口的 `scrub_callback_`（`time_view.cpp:676,773`），那个回调在 `shell.cpp:309` 接成 `MainWindow::sync_viewport_to_session()`——**控件知道窗口**。
- 键盘左右走 `keymap` → 算子 `step_frame`（`app_session_edit.cpp:73`）→ `TimelineSession::move_cursor()`（**只动游标、不推世界**），窗口完全不知道，画面就冻住。
- 算子 `set_frame`（`app_session_edit.cpp:40`）也走 `move_cursor`，同样是"只动游标"。
- 窗口唯一"算子之后跟一下"的地方在 `session_executor.cpp:670`（`window_->sync_the_widgets_now()`），而它**不装配也不交画面**（`the_catch_up_seam.cpp:37` 的注释自己写着装配不在这里）。
- `AppSession::finish()`（`app_session.cpp:781`）是**每一个算子**共用的尾巴：状态在那里重算、日志在那里落。这是天然的"会话变了"那一处。
- `resident_loop_wanted()`（`app_session_view.cpp:68`）用 `world_stands_on_the_cursor()` 决定常驻拍开不开——**把"世界没跟上"当成关掉那个唯一能把世界带上去的东西的理由**。

## 要做

1. **会话广播一处**：`AppSession` 在 `finish()` 里把"状态变了"记一笔（一个自增的版本号），并**只**调用一个观察者槽（`std::function<void()>`，由窗口设置）。会话**不知道窗口是谁**，它只是叫一下这个槽。
2. **窗口一个调度**：`MainWindow` 把那个槽设成**唯一**的 `the_session_changed()`——会话变了之后窗口要做的全部事情都在它一处：控件格子同步、装配并交一次画面、把常驻拍的条件重新算。**别处不许**再"算子之后顺手 sync 一下"（`session_executor.cpp:670` 那一句删）。
3. **手势只调算子**：时间视图的点击 / 拖动 / 帧号回车 / 键盘左右**一律**调算子（`set_frame` / `step_frame`），**不再调窗口**：`TimeView` 的 `scrub_callback_` 与 `MainWindow::sync_viewport_to_session()` 这条控件→窗口的线**删掉**。
4. **一个移动游标的函数（没有别名、没有重载、没有转发）**：`move_cursor` 与 `go_to` 合成一个名字，另一个**删掉**；`timeline.h:618` 那个省掉 `CursorMove` 的一行重载一并删（每个调用点自己写清 `CursorMove::…`）。`CursorMove` 枚举可以留（只决定日志与缓存口径），但它不许决定行为、不许被省略。
5. **移动帧就要把世界带到那一帧**：`set_frame` / `step_frame` 走的那条路不再"只动游标"；`resident_loop_wanted()` 里**删掉 `world_stands_on_the_cursor()`**（常驻拍只问"是不是实时预览 + 窗口可见"）。已经被这两条弄成假话的自报文本（`step_frame` 的 "a cursor-only step, not a play beat"、`capability_table.cpp:56-58`）改成事实。
6. **判据**（重点，不许用"读数差不多"糊弄）：
   - 新判据：**每一种**移动游标的方法（鼠标点击、键盘左/右、帧号回车、算子 `time_frame`(或 `set_frame`)、算子 `step_frame`、菜单那两行）各走一次；每种之后**不再有任何输入**，判画面继续刷新（产品自己的 `handovers` / `viewport_beat_present` / `beat_count` + 有界轮询，不取钟、不 sleep、不看机器忙闲）。
   - 新判据：**从会话那一侧改帧**（`run_script` 直接 `invoke_operator('set_frame', ...)`，一次都不碰窗口）之后，窗口的画面同样跟着变——这是"算子不知道窗口、窗口响应会话"的可判形态。
   - 两条都要有从外面把读数改坏的反证（把 `handovers` 写成不动 / 把 `state.frame` 写成不动），必红并点名。

## 边界

- 工作目录 `.dsh/wt/session-bus`（分支 `session-bus`，基于最新 main）。开工前不要 merge；主检出只读；不要 `worktree`/`push`/`rebase`/`amend`/`stash`。
- 可动：`src/session/app_session*.{h,cpp}`、`src/session/timeline*.{h,cpp}`、`src/gui/time_view.{h,cpp}`、`src/gui/the_catch_up_seam.cpp`、`src/gui/shell.{h,cpp}`、`src/gui/session_executor.cpp`、`src/gui/capability_table.cpp`、`tests/window_ledger.py`、相关判据与新判据。
- 产品里不许加任何 `$MMDM_*` 开关或 `TEST INJECTION` 字面量（三份交付产物由 `test_379` 的 A2 守着）。
- 判据不读 `src/` 文本、不取钟、不 sleep；`mise run lint` 绿；`-j 4`。
- 一次提交（产品改动 + 判据 + 票面 Report；Report 只追加，不改 Status）。

## 验收

`mise run build` 绿；`mise run portable-build` 绿；新判据绿；整档 `mise run test --tier fast --no-build -j 4` 绿且 `skipped=0 unknown=0`；`mise run lint` 绿。
**真窗口自证**：六种走法各走一次 + 一次纯会话侧 `set_frame`（不碰窗口），每次之后不做任何输入，给 `handovers`/`beat_count`/`state.frame` 前后读数与两张相隔若干拍的 `screenshot` sha256（两张不同才算在动）。
**结构证据**（写进 Report）：`scrub_callback_` 与 `sync_viewport_to_session()` 零命中；`window_->sync_the_widgets_now()` 在 `session_executor.cpp` 零命中；被删掉的那个游标函数名零命中、活下来的那个只有一处定义；`on_state_changed` 的槽在整个 `src/` 只有一处被设。

## 判不了什么

写清："会话不知道窗口"靠什么保证（一个槽 + 会话侧零 include 窗口头，还是靠报告）；"窗口只有一个调度"靠什么保证；以及还有哪些操作今天仍然不经过算子（如果有，列出来）。
