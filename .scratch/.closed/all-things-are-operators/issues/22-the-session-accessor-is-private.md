# 22: 会话的实例只由宿主与借条给出

**What to build:** 绕过算子碰会话编译不过。会话的实例只出现在两处：宿主自己，和一次调用开着时的借条。界面层、控制口、命令行都不再有第二处拿到它；算子实现取会话只剩借条那一条路；算子外的每一次读都是一次算子调用；四个登记（事件泵、进度回调、工程变了、前台名）都不存在。

**Blocked by:** 18, 19, 20, 21

**Status:** landed（main `4576f3cb`）。

**技术 lead 的独立复核**：
- `SessionHost::session()` 收私有，从 `src/gui` 写它编译不过（原文：`'session' is a private member of 'mmdm::SessionHost'`）；`grep host_.session() src/gui` = 0，全仓 `.session()` = 0。
- 四个登记全不存在（`use_the_surface`、`listen_for_the_project_changed`、`set_drag_under_way_provider`，加上 19 已删的两个）；`AppSession` 的 `surface_` 与 `the_project_changed_` 一起删；宿主的重锚进 `ResidentBeat::the_beat_arrived()`（每拍比 `session_generation()`）。
- 借条按次借：`session_executor.cpp` 里只剩两处 `AppSession&`（脚本那一段、一次调用那一段），各焊在一次开着的作用域里；`params_of_the_row` 读窗口手里已经持有的答案，**零新调用**（`test_160` 一字未改）。
- 我退回了它第一版的 `the_session_this_call_writes(ReadingContext&)`（把只读借条 `static_cast` 回可写那一半，等于把 13 号的类型保证降成纪律）：删掉后六条只读算子一条会话引用都不带，只读调用**不留账**；没有判据因此变红。
- 快档整档 1360/1354/6 绿 + 八条窄跑绿 + lint 绿；`--api-json` 声明源一处未动（`mmdm.exe` 68 / `mmdm_gui.exe` 109）。

- [ ] 取会话的那一处收成私有；从界面层写它编译不过（贴编译器原文）
- [ ] 界面层除算子实现外，搜不到会话、时间线、手柄会话的类型引用（前后对照）
- [ ] 算子实现里取会话只剩借条那一条（`the_session_of`）
- [ ] 四个登记都不存在；宿主自己的管道（常驻拍的钟、收尾）走它自己的接口
- [ ] 快档整档 + 全量档绿；机读清单里已有算子的名字、参数、可见性一个没变

**不做的事**：不把"界面层拿不到会话"当目标（算子实现要它，从借条拿）；不加"宿主代做"这一类转接；不新增判据。
