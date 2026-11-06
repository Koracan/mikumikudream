# 20: 移动游标只有一条路（结构）

**Status:** claimed

用户实测：**鼠标点时间轴，画面会刷新；键盘左右方向键，画面冻结。** 他的判断是对的，这是结构问题——每一种移动游标的方法都应该走同一条路。

## 我查到的结构（这是要拆的东西）

今天有**两个移动游标的东西**，语义不同：

| 谁 | 走的是 | 会不会推世界 | 结果 |
|---|---|---|---|
| 鼠标点时间轴 / 输入帧号回车 / 拖动 | `TimelineSession::go_to(frame, CursorMove::TheUserNamedIt)`（`time_view.cpp` 的 `apply_frame` → 窗口的 `sync_viewport_to_session()` 装配并交画面） | **会** | 画面刷新 |
| 键盘左右（`keymap.cpp:105-111` → `mmdm_action_step_*` → 算子 `step_frame`） | `AppSession::step_frame()` → `TimelineSession::move_cursor(frame)`（`timeline.cpp:1039`） | **不会**（它自己那句日志就写着 "a step moves the cursor only: it is not a play beat"） | **冻结** |

冻结的链条：

1. `move_cursor` 只 `stand_on(frame)`，世界留在原处；
2. `AppSession::resident_loop_wanted()`（`app_session_view.cpp:68`）要求 `session_->world_stands_on_the_cursor()`；世界不在游标上 ⇒ **它把常驻拍关掉**；
3. 关掉之后没有任何东西再把世界推到游标上，也没有常驻拍交画面 ⇒ 整个画面停住，直到一次点击（走 `go_to`，世界被推、拍子重新装上）。

**结构性错误在这里：那个唯一的、把世界带到游标上的东西（常驻拍），被一个"世界不在游标上"的条件关掉了。** 于是总有第二条移动游标的路能把画面饿死。

## 要做（结构，不是补丁）

1. **一个移动游标的东西**：`move_cursor(frame)` 与 `go_to(frame)` 不许再有两种行为。让 `move_cursor(frame)` 就是 `go_to(frame, CursorMove::TheUserNamedIt)`（或反过来，只留一个名字、其余是别名），于是**任何**移动游标的路都把世界带到那一帧、都交出画面。`CursorMove` 那个枚举可以留，它只决定日志与缓存口径，**不许再决定行为**。
2. **常驻拍的条件里删掉 `world_stands_on_the_cursor()`**：`resident_loop_wanted()` 只该问"这是不是实时预览"（与窗口可见），不该问世界在哪一帧——把世界带到游标上正是它的差事，用"世界不在游标上"去关掉它，就是这一整场冻结的成因。
3. 那条已经变成假话的自报文本要改：`step_frame` 的 `"a step moves the cursor only: it is not a play beat"` 与 `capability_table.cpp:56-58` 里对应的话，改成今天的事实。
4. 不许在每个手势上加特判（那是补丁）：窗口那一侧**只留一个**"游标动了"的出口（今天它是 `sync_viewport_to_session()`，由时间视图的 scrub 回调叫到），不许再给键盘/菜单/算子各写一条。哪些地方需要显式交画面、哪些靠常驻拍，选一种写清理由。
5. 判据（这是这一票的重点）：新增一条判据，**把每一种移动游标的方法逐条走一遍**——鼠标点击、键盘左/右、输入帧号回车、算子 `time_frame`、算子 `step_frame`、菜单那两行——每一种之后都判"**不再有任何输入，画面继续刷新**"（产品自己的 `handovers` / `viewport_beat_present` / `beat_count` 计数格 + 有界轮询，不取钟、不 sleep、不看机器忙闲）；反证从外面把读数改坏（把 `handovers` 写成不动）必红并点名是哪一种走法。
6. 原来那条判"一步只动游标、不跑世界"的判据（如果存在）随这条结构一起删或改写，并在 Report 写清原来拦什么、现在谁保证。

## 边界

- 工作目录 `.dsh/wt/one-cursor`（分支 `one-cursor`，基于最新 main）。开工前不要 merge；主检出只读；不要 `worktree`/`push`/`rebase`/`amend`/`stash`。
- 可动：`src/session/timeline.{h,cpp}`、`src/session/timeline_*.cpp`、`src/session/app_session_edit.cpp`、`src/session/app_session_view.cpp`、`src/session/app_session_readings.cpp`、`src/gui/time_view.{h,cpp}`、`src/gui/the_catch_up_seam.cpp`、`src/gui/capability_table.cpp`、以及相关判据与新判据。**别删别的产品的门。**
- 产品里不许加任何 `$MMDM_*` 开关或 `TEST INJECTION` 字面量（三份交付产物由 `test_379` 的 A2 守着）。
- 判据不读 `src/` 文本、不取钟、不 sleep；`mise run lint` 绿；`-j 4`。
- 一次提交（产品改动 + 判据 + 票面 Report；Report 只追加，不改 Status）。

## 验收

`mise run build` 绿；`mise run portable-build` 绿；新判据绿；整档 `mise run test --tier fast --no-build -j 4` 绿且 `skipped=0 unknown=0`；`mise run lint` 绿。
**真窗口自证**：起一扇实时预览窗口，用**每一种**移动游标的方法各走一次（键盘左右、点击、输入帧号、`time_frame`、`step_frame`、菜单两行），每次之后不做任何输入，把 `handovers`/`beat_count` 前后读数与两张相隔若干拍的 `screenshot` sha256 报上来。

## 判不了什么

写清："只有一条移动游标的路"靠什么保证（代码结构 / grep / 判据各占多少）；`world` 与游标之间的其余不一致今天还有哪些路能造出来；以及常驻拍关掉的条件现在还剩什么。

## 主控更正的约束（用户原话）

> 错误的，做同一件事的动作就应该调同一个函数，别名也不要有

所以第 1 条按这个执行：**只留一个函数**，另一个名字**删掉**，所有调用点改成调那一个；**不许留别名、不许留转发包装、不许用默认参数造出第二个入口**。`go_to(frame)` 那个省掉 `CursorMove` 的一行重载也是别名，一并删，每个调用点自己写清 `CursorMove::...`。

验收要给出：`grep -n` 证明那个名字只剩一处定义，以及每个原调用点现在都指向它。

