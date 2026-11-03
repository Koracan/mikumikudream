# 06: 手势只调算子

**What to build:** 时间视图的点按、拖动、帧号回车与键盘左右一律调到移动帧那两条算子，每一步一次调用（一次拖动就是 N 次移动帧，账本每步一行）。控件那一侧持有的只是"跑一个算子"，不再有通往窗口的线；窗口那一侧"控件叫窗口装配"的那个出口删掉。

**Blocked by:** 05

**Status:** claimed

- [x] 点时间轴、拖时间轴、输入帧号、按方向键走的都是同一个算子名，账本上各留一行（拖动每格一行）
- [x] 窗口里没有"控件叫窗口"的回调，那个装配出口连同它的调用点一并消失
- [x] 拖动过程中画面逐格跟着走，松手之后停在松手那一帧
- [x] 报告里给出一次拖动在账本里留下的行数与首尾两行的样子

## Report

### 落地

分支 `t06-gestures`。提交：`95f751a8` 领票、`28a20233` 产品、`a0f4de35` 判据改口径，带这份 Report 的是第四个提交。

构建：`mise run build`、`mise run portable-build` 都做过（后者让 test_379 那六条不是 skip）。交付那一跑：

```
#20261101T103526Z-fast-j7 fast ...\06-gestures@a0f4de35 ...\build\mmdm.exe (dirty=no, branch=t06-gestures, exe-sha256=f71b2daed971da3f365ce924d5140e069e38d05fecaf4132fa170f88379b74f0, cpus=14, stale=no)
counts: cases=2405 passed=2405 failed=0 errored=0 skipped=0 unknown=0 => green

它后面那一笔（这份 Report）只改票面：```git diff --stat a0f4de35 HEAD -- src tests``` 是空的，所以那一条绿仍是这份代码的绿。
```

### 现在是什么形状：控件那一侧只剩"跑一个算子"

- `TimeView::set_frame_move_callback`（`src/gui/time_view.h`）是帧这一格唯一的后端：控件只交出去"要哪一帧"，
  `src/gui/shell.cpp` 把它接到 `set_frame` 上（`run_the_session_operator("set_frame", …)`）。控件里没有一条通往窗口的线。
- 点时间轴：`TimeGrid::mousePressEvent` 落在帧那一带（不是一颗菱形上）→ `frame_clicked_` → `TimeView::land_a_frame` →
  `set_frame`。菱形上那一下仍走 `select_key`（"点一格"与"选一支键"本来就是两件事）。
- 拖时间轴：`mousePressEvent` 起手、`mouseMoveEvent` 每换一帧一步、`mouseReleaseEvent` 落松手那一帧；
  三者共用 `TimeGrid::report_a_dragged_frame`（同一帧里挪来挪去不算一步）。一步就是一次 `set_frame`。
- 帧号回车：`submit_frame_text` → `land_a_frame` → `set_frame`；它的答案现在是内层那条算子的答案，盒子只补自己那一格读数。
  `FrameSubmission::frame` 改成"盒子收下的那一帧"（这两格在同一个作用域里，控件格子要等收尾的跟上才动）。
- 键盘左右：键位表那两行 → `step_frame`（本来就对，这一票在账本上把它读出来，见下表）。
- 菜单那两行：同一个 `step_frame`（05 已经收到跟上那一处，这一票只读它）。

删掉的：`MainWindow::sync_viewport_to_session`（`src/gui/shell.h`、`src/gui/the_catch_up_seam.cpp`）与
`TimeView::set_scrub_callback`/`scrub_callback_`。它剩的那一个调用点 `src/gui/viewport_cli.cpp`（渲染探针把一批字节交进会话
之后要那一张画面）改成 `window.catch_up_to_the_session()` —— 会话变了，窗口的响应就是跟上，不为探针另开一条。

### 播放那一拍：交画面走窄路，不走跟上

被拿掉的 `sync_viewport_to_session` 有两个调用者，第二个是被播放走了一拍的钟：`TimeView::land_the_beat` 原先叫它，
于是"播放中每拍都换画面"在两种预览里都成立。播放走一格是"时间往前走了一拍"，不是"会话被一条算子改过"，
所以它落到窄路：`TimeView::set_beat_handed_over` → `MainWindow::hand_over_the_beat()`（只装配、只交画面）。

这一笔的代价写在读数里：一次被播放走掉的拍，交画面那一格从 driven 记到 beat（两个桶的**总数**不变）。
这是两个名字该有的分工（票 02 定的那两格）；本票没有为它改任何判据，整档绿。

常驻拍的条件（`sync_resident_beat` / `resident_beat_wanted`）一个字节没动 —— 那是票 07 的句子。

### 读数：播放中每一拍自己交画面（真窗口，导出预览，常驻拍关着）

同一扇真窗口里 `set_frame(4)` 之后 `play_pause`，之后什么都不按，隔一秒读一次：

| 那一刻 | driven | beat | 会话帧 | 时间视图帧 | 视口帧 | playing |
| --- | --- | --- | --- | --- | --- | --- |
| 开播之前 | 1 | 0 | 4 | 4 | 4 | false |
| 刚开播 | 1 | 1 | 9 | 10 | 5 | true |
| 一秒之后 | 1 | 36 | 40 | 40 | 40 | false |
| 又过一秒 | 1 | 36 | 40 | 40 | 40 | false |

三句：一、被播放走掉的每一拍都交了一幅画面，数在 **beat** 那一格（0 -> 36），**driven** 一格没动（1 -> 1）——
两个名字分工就是如此；二、视口那一帧跟着游标走到末帧 40 并停在那里（会话自己在末帧停住，不绕回）；
三、账本一行没涨（播放不是编辑）。

（"刚开播"那一行的三个帧号不同，是因为它们是三条只读请求、播放一直在走：那是取读数的时刻不同，不是三处不同步。）

### 播放不许开在一条握着的手势上

`run_the_play_pause`（票 01 建的那唯一一条播放算子）在"停 -> 开"那一刻问 `a_gesture_is_in_the_way`：一条拖拽还开着，
或者候选姿态还握着，就具名拒绝，播放那一格一个字节都不写。判词点名挡在路上的东西（哪几根骨 / 哪几个形态、站哪一帧）：

```
[FAIL] play_pause: the playback cannot start: a gesture still holds a candidate pose that has not been written to a
key (bone(s) '支点' held on frame 0) - a beat walks the cursor off the frame the gesture was started on, so the gesture
would be taken away under the pointer; finish the drag (Return writes it, Esc drops it) or let go of the pointer
first; nothing was done and the playback is still stopped
```

没有第二条播放入口：`play`（脚本驱动 n 拍）是探针的仪表，它在一次调用里开播又停播，这一票不给它加门（写在"判不了什么"里）。

### 五个走法在账本上各留一行（真窗口，控制端口，导出预览）

一扇真窗口（`QT_QPA_PLATFORM=windows`，`--port 0`，DPI 200%，屏 3120x2080），每一步之后不再输入任何东西，只读`state` /
`time_view` / `widgets` 三条只读读数：

| 走法 | account_lines | 会话帧 | 时间视图帧 | 视口帧 | line_x |
| --- | --- | --- | --- | --- | --- |
| 开门之后 | 4 | 0 | 0 | 0 | 168 |
| 点时间轴一格（帧 10，那一格没有菱形） | 4 -> 5（**+1**） | 0 -> 10 | 0 -> 10 | 0 -> 10 | 248 |
| 拖时间轴（按下 12，拖到 13/14/15，松手 16） | 5 -> 10（**+5**） | 10 -> 16 | 10 -> 16 | 10 -> 16 | 296 |
| 帧号回车（`time_frame text=20`，就是那一格自己的 `submit_frame_text`） | 10 -> 11（**+1**） | 16 -> 20 | 16 -> 20 | 16 -> 20 | 328 |
| 键盘右（`window_key key=right`，键位表那两行） | 11 -> 12（**+1**） | 20 -> 21 | 20 -> 21 | 20 -> 21 | 336 |
| 菜单"前进一帧"（`trigger_action mmdm_action_step_forward_one`） | 12 -> 13（**+1**） | 21 -> 22 | 21 -> 22 | 21 -> 22 | 344 |

拖动那五步逐步的读数（每一步之后一个请求，什么都不按）：

| 那一步 | 会话帧 | 时间视图帧 | 视口帧 | line_x | account_lines |
| --- | --- | --- | --- | --- | --- |
| 拖到 13 | 13 | 13 | 13 | 272 | 7 |
| 拖到 14 | 14 | 14 | 14 | 280 | 8 |
| 拖到 15 | 15 | 15 | 15 | 288 | 9 |
| 松手在 16 | 16 | 16 | 16 | 296 | 10 |

按下那一步没有单独取读数（按下与第一次移动之间不插请求），它那两格是算出来的：账本 5 -> 7 是两步的，
而"拖到 13"那一刻会话已经站在 13、游标线在 272 —— 所以按下落在 12、落了 6 那一行。
两句：拖动的每一步画面都跟着走了（三个帧号同涨、游标线 8 px 一格地挪）；松手之后停在松手那一帧，不再动。

帧号与键位那两条的答案自己说出了账本上那一行是谁：

- `time_frame text=20` -> `[OK] set_frame(20): the cursor stands at frame 20 and the world stands at frame 20 …`
- `window_key key=right` -> `[OK] step_frame(1): … (the step went from frame 20 to frame 21)`，`landed=step_frame`，`action=mmdm_action_step_forward_one`
- `trigger_action mmdm_action_step_forward_one` -> 同一个 `step_frame(1)`，`landed=step_frame`

### 每一条路在账本上那一行的名字（探针自己的 [STEP] 字段）

同一扇离屏窗口里一条脚本走完这些路，读 `command=` / `account_delta=` / `account_lines=`：

| 那一步 | command | account_delta | account_lines |
| --- | --- | --- | --- |
| `set_frame` 12 / 13 / 14 / 15 / 16（连续五次） | set_frame ×5 | 1 / 1 / 1 / 1 / 1 | 5 / 6 / 7 / 8 / 9 |
| `time_frame text=20`（帧号那一格） | **set_frame** | 1 | 10 |
| `window_key key=right`（键位表） | **step_frame** | 1 | 11 |
| `time_cell row=model:0 frame=40`（合计行上那一下） | **set_frame** | 1 | 12 |

`time_frame` 与 `time_cell`（合计行）不再各写自己那一行：它们按的是控件，控件跑的是移动帧那条算子，
所以这一次调用落的**就是**那一条算子的行（答案也是它那一份）。两条探针的"不多不少一行"判词照旧过（自己的那行为 1，
或者自己一行不落、内层落了一行）。

### 一次拖动在账本里留下的行数与首尾两行

行数：按下 + 四次移动 = **5 行**（`account_lines` 5 -> 10，每步一行，不多不少）；松手落在 16，与最后一次移动同帧，所以它自己不多算一行。

账本那一行的拼法是 `AppSession::finish` 里唯一那一句：`"[OK] " + command + ": " + message + " | " + describe_state(state)`。
首尾两行（两半都取产品自己印的那条 [STEP]：`command` / `message` / `state`，同一扇窗口、账本同样的行数）：

- 第一行（帧 12，account_lines=5）：

```
[OK] set_frame: set_frame(12): the cursor stands at frame 12 and the world stands at frame 12 (this frame's readings
are the ones the world produced) | has_session=1 has_model=1 has_motion=1 frame=12 start=0 end=40 load_end=40
undo_depth=1 undo_cursor=1 selected_bone=-1 selected_name='' bones=4 account_lines=5 model='単関節振り子'
model_index=0 model_identity=#1 instances=1 from_project=0 project='' profile=none profile_origin=null-stepper
physics=off substeps=2 preview=export candidate_poses=0 candidate_morphs=0 dirty=0 upload_error=-
```

- 最后一行（帧 16，account_lines=9）：同一句话，把 12 换成 16、account_lines 换成 9。

一句要说清的：账本的**正文**今天没有读者（只有 `account_lines` 那一格是会话读数），所以上面这两行是"产品自己印的
那两半 + `finish` 那一句拼法"合起来的，不是我读出来的一份现成字符串。行数与位置是读出来的（`account_lines` 每步 +1，
首行落在 5、末行落在 9，与拖动逐步读数逐格对得上）。

### 判据改动逐条（原来拦什么 / 现在拦什么 / 反证）

三处，都是本票让原句变假的：

1. `test_201` 第八条 `test_H_the_return_is_refused_by_name_while_the_beat_runs` ->
   `test_H_a_held_gesture_refuses_the_playback_by_name`。原来拦：握着候选姿态时开播，播放中那一下回车被具名拒绝。
   现在拦：**握着的手势把播放拒之门外** —— `ok=false`、判词里有 "the playback cannot start" 与握着的那根骨的名字、
   候选姿态还在、撤销栈不动、Esc 之后才算完。原句的前提（握着候选又开着播）按新规则不存在了，播放中回车那一条留在
   `test_276`（它读 "RUNNING"，照旧红得起来）。反证：把门改成 `if (false && !was)` 重编，同一条读数脚本里
   `play.ok=true`（"the playback runs"），这一臂红；改回来重编，`play.ok=false`，判词点名 `支点`，绿。
2. `test_201` 第二条 `test_B_the_status_line_says_how_many_candidates_are_held_and_never_the_prose`：散文那一扫
   现在跳过 `failed: …` 那些行。原来拦：状态行里不出现候选 / 拖拽那几句散文。现在拦：状态**格**那一半只说数
   （05 之后失败判词本身就在状态行上，而判词要点名挡在路上的东西，本票这一条就是如此）。反证：给
   `the_status_cells_text` 末尾加 " candidate pose" 重编，只有这一臂红（8 条里 1 条），改回来重编绿。
3. `test_257` 的播放那一臂：在开播之前补一次 Esc（把形态候选丢掉），使其前提"节拍真的在跑"重新成立；句子不变
   （"播放中那一下回车被具名拒绝"）。反证：门被拿掉时 `test_201` 那一条红（见上），而这一臂在新规则下必须先丢手势。

没有新增任何判据；没有删任何模块（ticket 08 的活）。

### 判不了什么 / 没做的

- 真鼠标：这一屏被另一扇置顶的窗口（本机那一扇浏览器）盖着，从这个 shell 里 `SetWindowPos(HWND_TOPMOST)` 与
  `SetForegroundWindow` 都抬不起我们的窗口（`SetCursorPos` 动了，但 `WindowFromPoint` 落在别人的窗口上），
  所以真光标压不到格子上。拖动的那些事件是 `PostMessage(WM_LBUTTONDOWN / WM_MOUSEMOVE / WM_LBUTTONUP)` 送进那扇窗口的
  客户区（物理像素），Qt 按它自己那条"分给点上那个控件"的路交给格子 —— 走的是产品自己的鼠标处理，但它不是操作系统的
  输入队列。驱动脚本在 `build/readings/`（不进树）。
- 播放那一拍的交画面桶从 driven 挪到 beat：整档绿，但我没有单独为"一次被播放走掉的拍"取两个桶的前后读数（票 08 要删的
  那几条判据读它们，本票没有读）。
- 探针那一支时间视图（`mmdm_gui timeline`）仍旧自己写会话（`TimeView::set_frame` -> `apply_frame` -> `go_to`）：
  那一支手里没有 AppSession、也没有算子。产品用户面不经过它；它的读数（`report_line`）一字未变，test_15 绿。
- `time_cell`（合计行）原来自己那句"这是合计行、游标移过去、没有选键"的说明没有了：那一下现在就是移动帧，
  落的是它那一行。没有判据判过那句话。
- 拖动越出可视范围时的翻页：控件那一侧 `follow_the_cursor` 由收尾的跟上做（每步一次），我没有单独量"拖到屏幕外"。

### 写的注释（每一条的理由）

- `time_view.h`：帧那一格的回调两行 —— 签名上看不出"这就是移动帧那条算子"，也看不出"控件不再叫窗口"。
- `time_view.h`：`set_beat_handed_over` 一行 —— 它容易被当成常驻拍那一格（同一个"一拍"，两件事）。
- `time_view.h`：`scrubbing_` / `dragged_frame_` 两行 —— 为什么拖动的起点只在帧那一带、以及"同一帧不算一步"。
- `time_view.cpp`：`mouseMoveEvent` / `mouseReleaseEvent` / `report_a_dragged_frame` 三行 —— 一步是什么、松手落哪一帧。
- `time_view.cpp`：`land_a_frame` 一行 —— 这个函数名里看不出它现在只跑算子、不再自己写会话。
- `time_view.cpp`：`land_the_beat` 里那一句的替换没有新注释（原来那句就写在同一处）。
- `shell.cpp`：两处接线各一行 —— 为什么是算子、以及播放那一拍为什么走窄路。
- `interface_action_operators.cpp`：`a_gesture_is_in_the_way` 两行与门口那一段 —— 为什么拒绝在开播那一刻、为什么门在这里。
- `interface_input_operators.cpp`：两处"答案是内层那一份"各一行 —— 否则下一个人会以为这两条探针不再落自己那一行是缺陷。
- `viewport_cli.cpp`：一行 —— 它原来叫的那个出口没有了，为什么改叫跟上。

### 机器状态

14 逻辑核，这一批三个代理同机（06 / 07 并行），本票一律 `-j 7`，同一时刻只有一轮档。没有跑 `--tier full`。
`mise run portable-build` 跑过（test_379 那六条不是 skip，skipped=0）。真窗口那几跑同一时刻只有一扇窗口，全部
`--port 0`，跑完把窗口关掉、没有留下进程。

路上红过两次，都是这一票自己的改动逼出来的：`test_201` 八条（开播那一下被拒），`test_257` 一条（同一条前提）；
两处按新事实改口径，然后整档绿。
