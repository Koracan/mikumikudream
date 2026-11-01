# 05: 跟上：一处调度

**What to build:** 窗口对会话状态的变化只有一处响应，由最外层算子调用收尾开火、且开火点在判词之后。它接管控件格子、面板、时间视图、标题星、菜单勾选、视图标志、进度条显隐、状态行、装配并交一次画面、重算常驻拍条件；失败判词到 stderr 与帮助正文留在调用路径。守卫是调用深度加一条"跟上自己在跑"。控制端口与脚本第一次也有状态行与标题星。

**Blocked by:** 04

**Status:** claimed

- [x] 方向键、帧号回车、菜单那两行之后，不再输入任何东西，画面自己换成新的一帧（两种预览都成立）
- [x] 从控制端口跑一次移动帧（不碰任何控件）之后，窗口的格子与画面都跟上
- [x] 一次调用恰好一次交画面（常驻拍关着的窗口上是结构事实）
- [x] 一次被判为假绿的调用不会先画一笔再被告知
- [x] 脚本里连调五次算子只跟上一次；导出烘焙期间不跟上，烘完收敛一次
- [x] 报告里给出一次纯会话侧调用前后的窗口格读数，以及一次脚本连调的前后读数

## Report

### 落地

分支 `t05-catch-up`。提交：

- `4a8ce174` `session: the window catches up to the session in one place, after the verdict`（产品 + 判据口径）
- `50bcce16` `tests: the two helpers say today's sentences`
- `40dbcce1` `session: a script run is one outermost scope, like one operator call`（作用域抬到"一段脚本"）
- 再一个：把这份 Report 与勾选写进票面。

构建：`mise run build`、`mise run portable-build` 都做过。交付那一跑：

```
#20261101T084823Z-fast-j12 fast D:\Koracan\source\cpp\mikumikudream\.dsh\wt\05-catch-up@40dbcce1 D:\Koracan\source\cpp\mikumikudream\.dsh\wt\05-catch-up\build\mmdm.exe (dirty=no, branch=t05-catch-up, exe-sha256=e3f66c70b4ef4da451c4514b988b5b1751389ee8589fff35e597663da9cc1842, cpus=14, stale=no)
counts: cases=2405 passed=2405 failed=0 errored=0 skipped=0 unknown=0 => green
```

### 现在是什么形状：一处跟上

窗口对"会话状态变了"的全部响应只剩一个函数：`MainWindow::catch_up_to_the_session()`（`src/gui/the_catch_up_seam.cpp`）。它做的是：

- `sync_viewport_size()`（把视口真实像素交给会话与拾取）；
- `attach_the_time_view(false)`（时间视图挂上这一份会话 / 游标跟上）；
- `the_title_follows_the_save_point()`（标题那一颗存盘星）；
- `write_the_session_status_line()`（状态行；判词取自会话携带的证据，见下）；
- `sync_menu_states()`、`apply_view_flags(session_.views())`（菜单勾选、视图标志）；
- 进度条与它旁边那颗取消按钮的显隐（导出在跑时不动它们）；
- `session_.assemble_the_view()` 之后 `hand_over_session_scene(..., HandOverBy::Driven)`：装配一次、交一次画面；
- `refresh_panels()`（面板在装配之后刷：它读的是会话算过的那一份）；
- `sync_resident_beat()`（重算常驻拍的条件）。

留在调用路径上（`MainWindow::apply_outcome`）的只有说话：失败判词到 stderr、帮助正文到面板（连带它挂在状态行末尾的那一段），以及答案里那一格 `pose`。它不碰任何格子，所以"被判为假绿的一次调用先画了一笔"在结构上不存在。

### 最外层作用域：一条算子调用，或者一段脚本

开火的那一对函数只有一处实现（`WindowSessionAccess::begin_a_scope` / `end_a_scope`），决定只有一句：**深度回到零、而且这一段里真的做了事**，窗口就跟着上。谁都不知道"窗口"长什么样 —— 跑算子的人与跑脚本的人只报"这一段开始了 / 这一段结束了"。

- 一条算子调用就是一层；`it_did_something` 由它自己的声明说（`status == Ran && !a_reading`），判词落定之后才兑现。
- 一段脚本是最外层作用域的一种，三条路都走同一对函数：控制台那一行（`ConsolePanel::run`）、控制端口的 `run_script` 请求（`run_the_code_request`）、菜单行落回一条内置脚本（`run_builtin_script`）。脚本自己不说它干了什么 —— 它跑在里面的那些调用会说：内层报"我做了事"记在窗口那一格 `a_doing_call_ran_inside_` 上，最外层收尾时一次性兑现。只读的脚本一格都不动，窗口不为它装配。
- 一段脚本跑在别人那一层里时它是透明的：不另借一层，里面的调用仍旧算那一次调用自己的（所以"一次调用一行账"那条判词照旧数得清内层落的行）。它自己是最外层时才借一层，把里面那几条算子压在同一层里 —— 这就是"脚本里连调五次算子只跟上一次"。
- 探针那条 lane（`mmdm_gui python --script`）**不**在这一对里：它是仪表，每一步都要读窗口那一格，所以它的每一步仍旧各自是一个作用域。产品的三条用户面脚本路（控制台、控制端口、菜单里的内置脚本）才是"一段脚本一次收敛"。这一条写在提交说明里，也写在这里，因为它是一个选择。

守卫另有一格：`MainWindow::the_catch_up_is_running_`。跟上自己在跑的时候不重入 —— 跟上这一跑里刷面板、挂时间视图、`processEvents` 都可能让一扇内层调用进来（`the_call_depth()` 这时已经归零），第二次跟上会把这次要交的那一幅顶掉。

04 交下来的那一处隐患（常驻拍装配时把"这一幅属于这一次调用"那一格立起来）：跟上不读那一格，它每次都问 `assemble_the_view()`（会话此刻这一张），所以一次调用里哪怕内层泵让常驻拍先交过一幅，这一次调用收尾交出去的仍是会话现在的这一幅。

### 点名这一整套删掉（逐文件）

- `src/gui/session_executor.{h,cpp}`：`names_the_appearance`、`the_script_named`、`take_the_naming`、`the_naming_is_paid`、`named_the_appearance_` 删掉；调用前那句"点名就让控件跟上"的 `sync_viewport_size` 一并删掉。
- `src/cli/embedded_python.h`、`src/cli/embedded_python_module.cpp`：`SessionAccess::the_script_named` 与它在 `invoke_operator` 里那一次调用删掉。
- `src/control/host.h`、`src/control/host_session_access.{h,cpp}`：`HostView::the_script_named`、`take_the_naming`、`show_the_session_now` 删掉。
- `src/control/control_port_dispatch.cpp`：跑完一段代码之后"点名了就交画面"那一段删掉。
- `src/gui/control_port.cpp`：那两个 override 删掉。
- `src/gui/shell.cpp`：`outcome.command.empty()` 那条"窗口刚起来"的分支删掉；`write_the_status_line` 与 `the_status_text_of` 一起删掉（状态行只有一处写法）。

### 交画面只剩一处：flush 与截屏

`MainWindow::flush_the_picture_now()` 是"确保这一批字节已经上了 GPU"那一条：`viewport_->update()` + `QCoreApplication::processEvents(AllEvents)`，答 `!viewport_->scene_dirty()`。具名 `flush` 算子与 `screenshot` 算子都调它。`flush` 于是也成了读数：它一格驱动交画面都不涨。

### 读数一：一次纯会话侧调用（控制端口，不碰任何控件）

夹具 `single-joint-pendulum`，一扇离屏的端口窗口（导出预览）。每一次读数都是单独一次只读请求（它自己不装配、不交画面），所以读到的就是上一次请求收尾时窗口的样子：

| 那一次请求 | driven | 会话帧 | 视口那一帧 | 时间视图那一帧 |
| --- | --- | --- | --- | --- |
| 开门（`add_model` + `open_motion`）之后 | 1 | 0 | 0（identity `frame:0/…/instances:1`） | 0 |
| 一次 `set_frame(5)` | 2 | 5 | 5 | 5 |
| 一次只读请求（`appearance`） | 2 | 5 | 5 | 5 |
| 一段脚本里连调五次 `set_frame`（6…10） | 3 | 10 | 10 | 10 |
| 一段只读脚本 | 3 | 10 | 10 | 10 |
| 一段脚本里点两次菜单行（前进一帧 ×2） | 4 | 12 | 12 | 12 |
| 一段脚本里 `select_bone` + `edit_pose` | 5 | 12 | 12 | 12 |

三句话：一、换帧之后视口那一帧、时间视图那一帧、会话那一帧三处同涨（格子与画面都跟上，不碰任何控件）；二、读数一格都不涨；三、**五条算子写在一段脚本里只交一次**，而窗口手里那一批是最后那一帧的（`frame:10`，batch `f83765b2…`）。

### 读数二：控制台那一路

控制台一行里连调五次 `set_frame`：driven 1 → 2（**+1**），窗口手里 {`view_frame` 10}，会话站在第 10 帧。与端口那一路逐格相同 —— 两条路走的是同一对函数。

### 读数三：导出烘焙

一扇真窗口（实时预览，常驻拍开着）+ 控制端口。`export_baked_vmd` 是那一次请求里唯一一条算子：

- 烘之前 `{beat 4, driven 2}`，烘完 `{beat 10, driven 5}`：三格 driven 里一格是这次烘焙自己的收尾，另外两格是烘焙结束之后才被跑的两次排队请求（`set_frame(13)`、`set_frame(14)`，各一格）。
- 同一个窗口里 beat 从 4 涨到 10：烘焙期间事件循环确实在转、常驻拍照旧交它自己那一格的画面 —— 跟上一格没动。

一句要写清的：这一版里控制端口的排队请求不会在烘焙的嵌套泵里被抽出来跑（实测两次请求都是烘完之后才被作答），所以"烘焙期间有内层算子调用"这件事这一版没有被造出来；就算被造出来，一个请求就是一个作用域，那两次会并进烘焙那一次里一兑现 —— 深度那一层已经这么写了，只是没有一跑能把它压出来。深度守卫能收拢内层调用这一点由 "两行菜单写在一段脚本里 +1" 与 "组合算子 `trigger_action` +1" 证到。

### 读数四：跟上自己付的那几笔账（相位账本）

同一扇端口窗口（导出预览，常驻拍关着），每次请求只做一件事，读 `phases` 那一条读数的前后差：

| 那一次调用 | viewport_assembly | evaluation_replay | state_and_log | viewport_beat_hand_over |
| --- | --- | --- | --- | --- |
| 一次换帧 `set_frame(20)` | +1 次 / +0.02 ms | +2 次 / +0.46 ms | +1 次 | +0 |
| 一次拖动帧（`edit_pose` 一次写） | +1 次 / +0.02 ms | +2 次 / +1.64 ms | +1 次 | +0 |
| `flush` | +0 | +0 | +0 | +0 |
| 一次只读请求（`appearance`） | +1 次 / +0.04 ms | +0 | +0 | +0 |

怎么读：跟上的装配就是 `viewport_assembly` 那一格（一次调用一次）；读外观那一条自己也要装配一份（它读的就是那一份），所以只读请求也会有那一格 —— 那一格不是跟上付的。相位账本里**没有**面板刷新那一行，也**没有**被驱动的交画面那一行（`viewport_beat_hand_over` 只记常驻拍自己那一拍，所以这一列恒为 +0）：这两件事跟着上一起发生，但账本不为它们记账。这是账本的现状，不是这一票改的。

### 自证：真窗口，六种走法 + 一次纯会话侧移动帧

一扇真窗口（`QT_QPA_PLATFORM=windows`），探针驱动，每次走一步之后不再输入任何东西（只读 `widgets` / `state`），给两格交画面与拍数的前后读数，再隔三次读数取两张截图的摘要。两种预览各跑一遍。

导出预览（常驻拍关着）：

| 走法 | driven | beat | 会话帧 | 视口帧 | 时间视图帧 | 两张截图 |
| --- | --- | --- | --- | --- | --- | --- |
| 点时间轴（模型行的菱形，帧 40） | 5 → 7 | 1 → 1 | 0 → 40 | 0 → 40 | 0 → 40 | `42a13817…` = `42a13817…` |
| 输入帧号（`time_frame 12`） | 7 → 9 | 1 → 1 | 40 → 12 | 40 → 12 | 40 → 12 | `5d15ce07…` = `5d15ce07…` |
| 键盘右（`window_key right`） | 9 → 10 | 1 → 1 | 12 → 13 | 12 → 13 | 12 → 13 | `9abc80f0…` = `9abc80f0…` |
| 键盘左（`window_key left`） | 10 → 11 | 1 → 1 | 13 → 12 | 13 → 12 | 13 → 12 | `5d15ce07…` = `5d15ce07…` |
| 菜单 → 前进一帧 | 11 → 12 | 1 → 1 | 12 → 13 | 12 → 13 | 12 → 13 | `9abc80f0…` = `9abc80f0…` |
| 菜单 → 后退一帧 | 12 → 13 | 1 → 1 | 13 → 12 | 13 → 12 | 13 → 12 | `5d15ce07…` = `5d15ce07…` |
| 脚本（窗口自己的 python 出口，`set_frame(20)`） | 13 → 14 | 1 → 1 | 12 → 20 | 12 → 20 | 12 → 20 | `74241fa0…` = `74241fa0…` |

实时预览（常驻拍开着）：

| 走法 | driven | beat | 会话帧 | 视口帧 | 时间视图帧 | 两张截图 |
| --- | --- | --- | --- | --- | --- | --- |
| 点时间轴 | 5 → 7 | 3 → 4 | 0 → 40 | 0 → 40 | 0 → 40 | `31920d04…` ≠ |
| 输入帧号 | 7 → 9 | 6 → 7 | 40 → 12 | 40 → 12 | 40 → 12 | `df9e406d…` ≠ |
| 键盘右 | 9 → 10 | 9 → 10 | 12 → 13 | 12 → 13 | 12 → 13 | `02c46c14…` ≠ |
| 键盘左 | 10 → 11 | 12 → 13 | 13 → 12 | 13 → 12 | 13 → 12 | `90c1229e…` ≠ |
| 菜单 → 前进一帧 | 11 → 12 | 15 → 16 | 12 → 13 | 12 → 13 | 12 → 13 | `7f0eafd6…` ≠ |
| 菜单 → 后退一帧 | 12 → 13 | 18 → 19 | 13 → 12 | 13 → 12 | 13 → 12 | `9c1013ae…` ≠ |
| 脚本 `set_frame(20)` | 13 → 14 | 21 → 22 | 12 → 20 | 12 → 20 | 12 → 20 | `b0790ef7…` ≠ |

怎么读这两张表：

- 每一行都是"只走这一步、之后一个输入都不给"，画面与三处帧号自己到了新的一帧（两种预览都成立）。
- 两张截图相隔三次读数：导出预览里逐位相同 —— 窗口收敛到会话此刻那一份之后停在那里，没有在追；实时预览里不同 —— 那几拍是常驻拍把世界推着走。
- driven 那一格：键盘 / 菜单 / 脚本各 +1。点时间轴与输入帧号是 +2：这两条今天还走控件自己那条"叫窗口装配"的线（`TimeView::land_a_frame` → `MainWindow::sync_viewport_to_session`），于是这一次调用交了两幅（控件那一幅 + 跟上那一幅）。那是票 06 的活，这一票没有提前删它。
- 实时预览里 driven 只涨一格而 beat 涨了若干：两条交画面的来路名字分开了，谁也不冒充谁。

顺带（同一扇真窗口、同一个探针）：脚本这条路现在也有状态行与标题星。`edit_pose` 那一步之后 `[TITLE] window op 4 title='MikuMikuDream *'`，`add_model` 拿一个不存在的路径那一步之后 `[STATUS] window op 5 … statusbar=failed: adding model 'Z:/no/such/model.pmx' failed:cannot read model …`，其余每一条 `[STATUS]` 行都是 `session:undo_depth=… undo_cursor=… physics=… preview=… candidate_poses=…`。这两句话都取自会话携带的证据（`AppCarriedEvidence::status` 与这一票新加的那一格 `message`），不从这一条调用的答案拿。

### 自证：手动弄坏

把 `end_a_scope` 里开火那一句注掉（连同它上面那一行条件），重编，同一条端口读数（每一步一个请求，读在下一个只读请求里）：

```
after the door                         {"driven": 0, "frame": 0,  "view_frame": 0, "timeline_frame": 0}
  one doing call: 0 hand-over(s)
after five set_frame in one script     {"driven": 0, "frame": 10, "view_frame": 0, "timeline_frame": 0, "batch": "7e753d71"}
  five in one script: 0 hand-over(s) | the window holds frame 0 the session stands at 10
after two menu rows in one script      {"driven": 0, "frame": 12, "view_frame": 0, "timeline_frame": 0}
after an edit inside one script        {"driven": 0, "frame": 12, "view_frame": 0, "timeline_frame": 0}
```

读数停在原地：driven 一格不动、视口手里还是开门之前那一份空批（identity 空，batch `7e753d71…`）、时间视图那一帧一直在 0，而会话确实走到了第 10、12 帧。改回来、重编，同一条读数：

```
after the door                         {"driven": 1, "frame": 0,  "view_frame": 0,  "timeline_frame": 0}
  one doing call: 1 hand-over(s)
after five set_frame in one script     {"driven": 3, "frame": 10, "view_frame": 10, "timeline_frame": 10}
  five in one script: 1 hand-over(s) | the window holds frame 10 the session stands at 10, batch f83765b2
after two menu rows in one script      {"driven": 4, "frame": 12, "view_frame": 12, "timeline_frame": 12}
after an edit inside one script        {"driven": 5, "frame": 12, "view_frame": 12, "timeline_frame": 12}
```

### 判据改动逐条（原来拦什么 / 现在拦什么 / 反证）

五条臂的句子被这一票改成了假话，逐条改口径（没有一条是删掉；ticket 08 要删的那五个模块照旧在原地）：

1. `test_110` `test_the_window_holds_nothing_until_a_request_names_the_appearance` → `test_the_window_holds_the_sessions_own_batch_and_nothing_moves_it`。原来拦：没人点名外观之前窗口手里实例数是 0。现在拦：开完夹具之后窗口手里就是这一份会话的那一批（实例至少一份、批次身份合规、批次那一帧就是会话站的那一帧），而且隔着 400 次读数那几格逐位相同。反证：instances 写成 0 → 红并点名 instances；批次那一帧写成会话帧 +1 → 红并点名那个帧。
2. `test_110` `test_the_window_is_handed_the_session_once_per_press` → `test_a_cursor_move_hands_the_session_over_once_and_a_press_never`。原来拦：一次点名请求恰好交一次画面。现在拦：换帧那条算子交一次、两次快门（读数）一次都不交。反证：换帧之后那一格 +1（= 两次）→ 红；快门的格子写成 +1 → 红。
3. `test_366` `test_the_window_holds_nothing_until_a_request_names_the_appearance` → `test_the_window_holds_the_sessions_own_batch_and_nothing_moves_it`；`the_fixture_is_not_in_the_viewport_problems` → `the_session_is_in_the_viewport_problems`。原来拦：点名之前 instances 是 0。现在拦：instances 至少一份。反证：instances 0 的读数 → 红并点名 instances。
4. `test_366` `test_the_naming_hands_the_sessions_own_batch_over_once` → `test_a_reading_hands_nothing_over_and_names_the_batch_the_window_holds`。原来拦：一次点名请求把被驱动那一格恰好 +1。现在拦：一次读数请求把两格一格都不动，读完之后窗口手里仍是这一份会话的那一批。反证：那一格写成 +1 → 红并点名那个数。
5. `test_367` `test_a_reading_that_painted_before_the_naming_turns_the_naming_criterion_red` → `test_a_reading_of_another_frame_turns_the_naming_criterion_red`。原来拦：把"点名之后那一份真读数"换进"点名之前"那一格，判定必须红。现在拦：把同一扇窗口在另一帧上的那一份真读数换进"没人动它"那一格，判定必须红并点名那个批次身份；再把 instances 0 的读数交给同一条判定，也红。
6. `test_175` `test_one_named_request_hands_the_scene_over_exactly_once` → `test_one_calling_operator_hands_the_scene_over_exactly_once`。原来拦：一次读外观的请求交一次画面。现在拦（只在这一条臂上，且先切到导出预览 —— 常驻拍关着，所以那是结构事实）：做一次的那条算子交一次、一次读数一次都不交。反证：两条互为正反（+1 / 0），谁偏一格都红。
7. `test_175` `test_another_model_is_another_asset_geometry`：原来还判"第二份资产那一份几何不是复用的"。那句话现在取决于两次读数之间有没有人装配过它，改判同一件事的唯一来源：第一份模型那份几何仍是原来那一个对象、而且是命中。
8. `test_192` `test_one_full_mesh_skin_per_beat_and_never_two`：原来判"每个拖动帧恰好蒙一次皮、松手也是 0"。一次拖动帧那条调用里现在有两处装配（常驻拍那一拍 + 这次调用收尾的跟上），蒙皮按姿态算、第二处装的又是同一份姿态，于是交出去那一幅的 skin_count 是 0。改判同一件事留下的两格：从来没有一拍蒙两次，以及每个拖动帧在账本上恰好加一条上传记录、松手一条都不加。
9. `test_278` `test_the_next_refresh_shows_the_projected_value_and_not_the_typed_one`：原来要求落笔那条算子答案里那一格的字等于面板下一次刷新的数。落笔那条算子的答案写在窗口跟上之前，所以两格说的是两个时刻。改判：面板下一次刷新是投影后的值（原样保留），而答案带的是那一刻控件里真实的那串字。

### 清掉的旧形状与留在原地的东西

- 清掉：`sync_the_widgets_now`、`show_the_session_now`（两个重载）、`write_the_status_line`、`the_status_text_of`、"窗口刚起来"那条分支、点名整套。
- 留在原地（不是这一票的活）：`sync_viewport_to_session` —— 时间视图的 scrub 回调还牵着它（点时间轴、拖时间轴、帧号回车都走这条线），票 06 删；`the_pointer_outcome_arrived` 与 `navigate_view` 是窗口自己直写会话的两处；控制端口的 kill 照旧直写。

### 写的注释（每一条的理由）

- `shell.h`：跟上那一处声明两行 —— 名字里看不出"什么时候开火"；`flush_the_picture_now` 一行 —— 它与 `flush` 那个名字是同一件事。
- `shell.h`：守卫那一行、以及新加的两格（`a_doing_call_ran_inside` 的读/写/清）—— 这两格是行为，不写会被当成多余的缓存删掉。
- `shell.h`：状态行那一行 —— 判词从会话携带的证据来，签名上完全看不出来。
- `session_executor.h`：`begin_a_scope` / `end_a_scope` 那两行 —— 它们把"谁算一层、什么时候算最外层"钉在这一处，不写就会被下一个人各写一份。
- `session_executor.cpp`：`begin_a_scope` 里那两行 —— 一段脚本在最外层借一层、在别人那一层里透明，这件事读代码看不出来。
- `session_executor.cpp`：`end_a_scope` 里"内层只报、外面兑现"那一行 —— 否则会被改成内层自己就开火。
- `session_executor.cpp`：三条脚本路的括号各一行 —— 它们说明"这一段是一个作用域"，且脚本自己不说自己干了什么。
- `session_executor.cpp`：开火那一处两行 —— 全仓唯一一处开火。
- `the_catch_up_seam.cpp`：守卫那个早退一行；面板放在交画面之后那一行（顺序有原因）。
- `shell.cpp`：`apply_outcome` 那两行（它现在只说话）、状态行两行（两句话各取哪一份证据、"还没有判词时不写成失败"）、帮助载荷那一段与状态行末尾同寿那一行。
- `app_session.h`：新加的那一格 `message` 一行（它与 `log_line` 容易混）。
- `interface_reading_operators.cpp`：`flush` 那一行（改写）—— 与旧注释说的相反。
- `control/host.h`、`host_session_access.cpp`、`console_panel.cpp`、`control_port_dispatch.cpp`：那一对转发与括号各一行 —— 端口/控制台的这一段跑的是窗口那一份绑定，转发链看不出来。
- `time_view.cpp`：把旧注释里 `show_the_session_now` 那个名字换成"跟上"。

### 判不了什么 / 没做的

- 时间轴拖动这一步没有在真窗口里驱动出来：网格的拖动是一串鼠标事件，产品这一版没有把"拖到某一帧"开成算子；我跑的是点时间轴一格（同一条 `scrub` 回调）与帧号回车（同一个 `land_a_frame`）。"拖动 = N 次同一回调"是读代码得出的。
- 点时间轴 / 帧号回车那两条 +2 是票 06 的活（删掉控件叫窗口装配那条线），这一票没有提前删。
- 真鼠标：指针按下与转视角这一票之后不再自己重画，但没有判据驱动过真鼠标，"它们之后画面靠谁更新"没被量到（票 07 的射程）。
- 相位账本里没有"面板刷新"与"被驱动的交画面"这两行，所以那两笔账只在读数一里以"交了几次"的身份出现，没有毫秒。
- 探针 lane 每一小步各自一个作用域（见上）—— 那是给仪表留的读法，不是产品的用户面。

### 机器状态

14 逻辑核，这一批只我一个人在跑（构建 + 一轮快档 `-j 12`）。真窗口那几跑在 `QT_QPA_PLATFORM=windows` 上，同一时刻只有一扇窗口；离屏那几跑是 `build/mmdm.exe` 与控制端口的离屏窗口。所有读数都是同一扇窗口里的前后差，不报速率；没有一条判据读钟、睡眠或时长上界（我自己那几个读数脚本里为等 `held` 文件用了 `sleep`，它们不在 tests/ 里，也不进判据）。

这一跑一次就绿；它之前的两跑（同一支更早的二进制）各红过一条 GPU/截图用例 —— test_141 的 --screenshot rc=1 与 test_300 的 5 个像素差 —— 单独跑那两个模块 31/31 绿，两条路都不经过算子层，按忙闲下的老毛病记在这里。
