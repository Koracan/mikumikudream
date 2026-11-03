D:\Koracan\source\cpp\mikumikudream\.dsh\wt\03-one-cursor\.scratch\the-window-answers-the-session\issues\03-one-cursor.md
1	# 03: 一处游标
2	
3	**What to build:** 移动游标只剩一个函数，没有别名、没有转发、没有默认参数造出的第二个入口。移动帧就是"把世界带到那一帧"：方向键、帧号、移动帧那两条算子之后，世界站在游标那一帧（缓存答得了那一帧时世界可以不动，由缓存那一格说）。"先确保这一帧算过"那个半吊子入口删掉，"谁点名了这一帧"这个枚举退休——游标一动就丢候选姿态。
4	
5	**Blocked by:** 01
6	
7	**Status:** claimed
8	
9	- [x] 移动帧的每一种走法之后，会话读数里世界与游标的关系是同一句话（不再有一句"这一步只移动游标、世界没跑"）
10	- [x] 那个半吊子入口与那个枚举在源里零命中，移动游标那件事只有一处定义
11	- [x] 一次拖动期间候选姿态不被清掉；换帧（任一种走法）就清掉
12	- [x] 播放那一路不再因为"游标走了"而保留候选姿态——但播放中根本起不了手势（01），所以这条在门口就成立
13	- [x] 报告里给出每个原调用点现在调的是哪一处，以及"世界在游标上"这条在每个预览模式下的读数
(End of file - total 13 lines)
## Report

落地：分支 `t03-one-cursor`；`88cc707d` 领票，`addeda2a` 是实现（测试与产品同一提交），带这份 Report 的是第三个提交。

### 现在是什么形状：一处游标

移动游标只剩一个函数：`TimelineSession::go_to(FrameIndex)` —— "把世界带到那一帧"。删掉的三样与理由：

- `ensure_evaluation_at(FrameIndex, std::string *)`：它就是 go_to 加两条早退（缓存答得了 → true、世界已经站在这一帧 → true），而这两条 go_to 自己都走。
- `move_cursor(FrameIndex)`：游标动、世界不动的那条路。它退出的原因不是"多余"，是它命名的那个状态不再存在。
- `go_to(FrameIndex)` 那个只为补默认 cause 的转发重载，以及 `enum class CursorMove { TheUserNamedIt, TheBeatWalked }`。枚举唯一的作用是 stand_on 里那句"只有用户点的那一帧才丢候选姿态"；现在游标一动就丢。

留下的 `stand_on(FrameIndex)` 是私有的，是游标唯一的落点：写 display_frame_，游标一动就丢掉候选姿态。它有两个调用者：go_to，与 follow_the_current_model（换当前模型把游标夹到新的末帧，那不是一次移动帧，所以它只要落点、不要世界）。

"世界与游标的关系"只有一处写法：`TimelineSession::the_world_and_the_cursor_text()`。两条移动帧的算子把它原样放进自己的判词：

- `set_frame(12): the cursor stands at frame 12 and the world stands at frame 12 (this frame's readings are the ones the world produced)`
- `step_frame(1): the cursor stands at frame 13 and the world stands at frame 13 (this frame's readings are the ones the world produced) (the step went from frame 12 to frame 13)`
- 缓存答得了那一帧时：`… the world stands at frame 3 (this frame is already computed: the frame cache answers it, and the world stays where it stands)`

源里零命中（`grep -rn` 过 `src` 与 `tests` 的 `.cpp/.h/.py`，各 0 行）：`ensure_evaluation_at`、`CursorMove`、`move_cursor`、`TheUserNamedIt`、`TheBeatWalked`。`go_to` 在头文件里只剩一处声明。`cursor_only` 只剩一处，是 test_17 里一条用例的名字（撤销/重做只挪游标），与删掉的那一格无关。

### 每个原调用点现在调的是哪一处

六个 `ensure_evaluation_at` 的调用点，现在全部是 `go_to` 本身（判失败看 `last_error()`，与 `GizmoSession::evaluate_at` 既有的写法同一条）：

| 原来 | 现在调的是 | 那一步在做什么 |
| --- | --- | --- |
| `app_session_edit.cpp` 数值预览（`preview_pose_component`） | `go_to(frame)`，frame = 游标那一帧 | 这一帧要能读 `poses_before_write_back()` 才放候选姿态 |
| `app_session_readings.cpp` 骨出口（`dump_bones` 交互那一路） | `go_to(frame)` | 交出的是"这条会话站的那一帧"的骨 |
| `digest_sources.cpp`（`AppSessionDigests::one_frame`） | `go_to(target)` | 点名一帧的内容摘要 |
| `digest_sources.cpp`（`TimelineSessionDigests::one_frame`，无窗口宿主那一路） | `go_to(target)` | 同上 |
| `viewport_scene.cpp` 装配（`assemble_viewport_scene`） | `go_to(request.frame)` | 装配"把世界带到那一帧"本来就是它已经在做的事 |
| `timeline_gesture.cpp` 拖动帧（`beat_the_gesture`） | `republish_the_frame` 不成时 `go_to(frame)` | 世界不站在这一帧时把世界带过去（场景照旧带着候选姿态求值） |

三个 `move_cursor` 的调用点：

| 原来 | 现在 | 谁从这里进来 |
| --- | --- | --- |
| `AppSession::set_frame` | `go_to(frame)` | 时间视图帧号那一格、脚本、控制端口、`mmdm_action_*` 里没有的帧号 |
| `AppSession::step_frame` | `go_to(target)`（夹到首末帧之后） | View 菜单那四行与 ←/→/PgUp/PgDn（键位表落到 `step_frame`）、脚本、控制端口 |
| `AppSession::select_key` | `go_to(frame)` | 时间视图里点一颗菱形（选中那一帧的键） |

剩下两个走法本来就只经过 go_to：`advance()`（播放那一格：算下一帧、调 go_to）、`time_view.refresh()`（探针那条臂的 `session_->go_to(frame_)`）。`app_session_load` / `app_session_readings`（换 profile）/ `timeline_world`（换预览）/ `gizmo_session` / `timeline_run` 的既有 `go_to` 调用点一行没动。

### "世界站在游标上"这条读数（每个预览模式）

无窗口宿主（`build/mmdm.exe --port 0`，夹具 `single-joint-pendulum`，0..40 帧，`state` 的 frame / world_frame 两格 + 判词）：

| 走法 | 预览 | frame | world | 判词 / state |
| --- | --- | --- | --- | --- |
| 开门（state） | export | 0 | 0 | — |
| `set_preview real-time` | real-time | 0 | 0 | 世界 KEPT（不重建） |
| `set_frame 12` | real-time | 12 | 12 | the ones the world produced |
| `step_frame +1` | real-time | 13 | 13 | 同上 |
| `step_frame -10` | real-time | 3 | 3 | 同上 |
| `set_frame 3`（回到算过的帧） | real-time | 3 | 3 | 同上（实时预览里缓存本来不作答，世界照跑） |
| `set_frame 12` | real-time | 12 | 12 | 同上 |
| `appearance`（装配） | real-time | 12 | 12 | — |
| `digest scope=frame` | real-time | 12 | 12 | — |
| `set_preview export` | export | 12 | 12 | 世界 REBUILT 同步跑到 12 |
| `set_frame 12` | export | 12 | 12 | the ones the world produced |
| `step_frame +1` | export | 13 | 13 | 同上 |
| `step_frame -10` | export | 3 | 3 | 同上 |
| `set_frame 3` | export | 3 | 3 | 同上 |
| `set_frame 12`（这一帧算过） | export | 12 | **3** | the frame cache answers it, and the world stays where it stands |
| `appearance` | export | 12 | 3 | 同上（装配没有推动世界：缓存答得了） |
| `digest scope=frame` | export | 12 | 3 | 同上 |

一扇离屏窗口（`build/mmdm_gui.exe python --script`，`QT_QPA_PLATFORM=offscreen`）：

| 走法 | 预览 | frame | world |
| --- | --- | --- | --- |
| `trigger_action mmdm_action_step_forward_ten`（菜单行） | real-time | 10 | 10 |
| `window_key right`（方向键） | real-time | 11 | 11 |
| `time_frame text=18`（帧号那一格） | real-time | 18 | 18 |
| `set_frame 24`（脚本） | real-time | 24 | 24 |
| `play ticks=4`（播放） | real-time | 28 | 28 |
| `trigger_action …forward_ten` | export | 38 | 38 |
| `window_key right` | export | 39 | 39 |
| `time_frame text=18` | export | 18 | 18 |
| `set_frame 24` | export | 24 | 24 |
| `play ticks=4` | export | 28 | 27 |

读法：两种预览、每一条走法之后，世界要么站在游标那一帧上，要么一步没动——而"一步没动"只出现在这一帧由帧缓存作答的那几格里（无窗口宿主最下面三行；窗口那一跑播放的最后一拍，落在换预览时重建世界顺手缓存过的那一帧上），判词自己说得出是哪一种。导出预览里"世界可能不站在游标上"这个状态没有了。

代价（`phases` 相位账的调用数，不取钟）：实时预览里一次移动帧 = `evaluation_replay` 2 次调用（一趟寻找 + 一趟判据），缓存答得了的那一次 = 0（那一趟只走了 `state_and_log`）。这一票之前移动帧一笔都不付，因为世界没跑。

### 改了什么（逐文件）

- `src/session/timeline.h`：删 `ensure_evaluation_at`、`move_cursor`、转发重载、`CursorMove`；`go_to` 只剩一个声明（公开）；`stand_on` 收成 `(FrameIndex)`；加 `the_world_and_the_cursor_text()`；顺手把 `standing_of` 那句注释里"那两句读它"改成"那一句"。
- `src/session/timeline.cpp`：删 `ensure_evaluation_at` 与 `move_cursor` 的函数体（41 行），`go_to`/`advance` 去参数。
- `src/session/timeline_gesture.cpp`：`stand_on` 去参数、无条件丢姿态；`beat_the_gesture` 的 `ensure_evaluation_at` 改 `go_to` + `last_error()`。
- `src/session/timeline_frame_cache.cpp`：`the_world_and_the_cursor_text()`（挨着 `standing_of`，它渲染的就是那一格）。
- `src/session/timeline_edit.cpp`：`follow_the_current_model` 里 `stand_on(end, TheUserNamedIt)` → `stand_on(end)`。
- `src/session/app_session_edit.cpp`：`set_frame`、`step_frame` 走 `go_to` 并共用那一句话；`step_frame` 那条"the world … was not run (a step moves the cursor only: it is not a play beat)"删掉；数值预览那一路走 `go_to`。`outcome.cursor_only = true` 删掉。
- `src/session/app_session_keys.cpp`、`app_session_readings.cpp`、`digest_sources.cpp`（两处）、`viewport_scene.cpp`：见上表。
- `src/session/app_session.h`、`app_session.cpp`、`src/gui/session_executor.cpp`、`src/gui/window_probe.cpp`：删 `cursor_only` 那一格与三处抄写。
- `src/gui/shell.cpp`：删 `apply_outcome` 里那条 `cursor_only` 早退分支（连同它那句"世界没有跑"）。窗口这一侧仍是最外层算子收尾那一处既有同步，跟上仍是 05 的活。
- `src/session/session_decls.cpp`、`src/gui/keymap.cpp`：`step_frame` 的声明正文与 ←/→/PgUp/PgDn 四行自报文本原来写"the world is not run"，改成事实。
- 测试：`test_107`、`test_117`、`test_176`（.cpp/.py）、`test_192`、`test_198`、`test_293`、`test_298`——每一臂见下一节；没有新增任何判据，没有动别的模块。

### 判据：每一臂原来拦什么、现在拦什么、反证

| 臂 | 原来拦什么 | 现在拦什么 | 反证（这一臂真的会红） |
| --- | --- | --- | --- |
| test_192 第八条（`test_the_beat_walks_the_cursor_and_takes_the_candidate_pose_with_it`） | 播放的节拍**不许**收走候选姿态（一边播一边拖） | 节拍就是移动帧，第一拍就把候选姿态收走；撤销栈不涨；回车恰一条、写在回车时站的那一帧 | 产品级：把 `stand_on` 里 `if (moved) drop_the_gesture();` 注掉重编，本臂红：`beat 1 kept the candidate pose (gesture_bones ['支点']): a beat walks the cursor, and a cursor move drops the candidate pose` |
| test_201 G | 换帧**要**收走候选姿态 | 不变（这一条本来就对） | 同一次弄坏里它一起红：`a frame change kept the candidate pose (gesture_bones ['支点'])` |
| test_107 `test_a_cursor_move_brings_the_world_to_that_frame` | 移动帧**不许**碰世界（world 不动、重放 0） | 世界跑到游标上；或者这一帧是这趟里早就算过的、重放 0（缓存作答） | 判据函数喂坏读数：世界留在 0 而缓存答不了 → 红；缓存答了却重放了 2 次 → 红；游标没落到 target → 红；`python .scratch/readings/03-counter-proofs.py` 的输出见下 |
| test_107 `test_a_command_that_changed_nothing_leaves_the_replay_phase_alone` | 一条什么都没改的命令之后重放账不许动 | 不变；那条"什么都没改"的命令改成"把游标移到它已经站着的起始帧上"（之前是 set_frame(5)，那现在会推世界） | 真跑：把那一条换成 `set_frame(200)`（没人算过的帧）→ 本臂红：`the command "set_frame(200)" left the evaluator replaying 2 time(s)`；同一跑里另两条也一起红（它们读同一趟走法） |
| test_117 `test_in_the_export_preview_the_world_stands_on_the_cursor_after_a_move` | 导出预览里移动帧之后两格**可以**不同（may-differ） | 导出预览里移动帧之后世界站在游标上 | 判据函数喂坏读数：`world_frame=6` 而 `frame=8` → 红；`frame=7` 而期望 8 → 红 |
| test_298 两条 replay 断言 | 点名外观那一趟重放 > 0（世界是被点名推过去的） | 那次调用之前（移动帧那一趟）或那一趟本身至少有一次重放 | 把两格都置 0 → `0 not greater than 0` 红；置 1 与 0 → 绿 |
| test_198 宿主臂三条（`relation_problems`） | 步进之后世界必须还停在起始帧 | 世界站在游标上，或者它一步没动（缓存答得了这一帧） | 判据函数喂坏读数：`frame=3 world=7`（之前世界在 2）→ 红；`frame=3 world=2`（世界没动）→ 绿；`frame=3 world=3` → 绿 |
| test_176 `world-off-the-cursor`（原 `cursor-moved`） | 游标离开那一帧之后常驻拍不许推进 | 一条够得着世界的编辑让世界那一份结果变旧之后，常驻拍不许推进 | 模块自带 `doctor`：把那一行的 `advanced` 改成 1 → 红（"the beat advanced the world although the world does not stand on the cursor"）；把 `on_cursor` 改成 1 → 红 |
| test_293 `test_the_pictures_of_one_size_are_one_and_the_same_file` | 五张同尺寸的图逐字节相同（设备留着不改画面） | 不变；那五张图改在导出预览里要 | 真跑：还没改这一臂之前，整档那一跑里它就是这么红的（五份不同的 sha256，`build/test-results/20261101T054300Z-fast-j10.txt`）——那一跑是实时预览，而移动帧现在让常驻拍照走 |

反证脚本（`build/` 之外不留，跑完删掉）的输出，逐行：

```
107 cursor: the move carried the world (good reading)      -> GREEN (no arm!)
107 cursor: world left behind, cache cannot answer         -> RED: moving to 5: the cursor stands on frame 5 while the world stands on frame 0 …
107 cursor: cache answered but the move also ran the world -> RED: …
107 cursor: cache answered and the world stood still       -> GREEN (no arm!)
107 cursor: the cursor did not land on the target          -> RED: … the cursor was supposed to stand on frame 5 and the answer says 4
107 quiet: a command that replayed the frame(s)            -> RED: the command 'set_frame(0)' left the evaluator replaying 1 time(s)
117 export: the world stands on the cursor                 -> GREEN (no arm!)
117 export: the world stayed on another frame              -> RED: …
117 export: the cursor did not land on the frame asked for -> RED: …
198 host: the world stands on the cursor                   -> GREEN (no arm!)
198 host: the world moved to a third frame                 -> RED: three_2: the cursor stands at 3 while the world stands at 7 …
198 host: the world stayed where it stood (cache)          -> GREEN (no arm!)
176 world-off: nothing advanced, nothing held             -> GREEN (no arm!)
176 world-off: the reading says the world stands on the cursor -> RED: …
176 world-off: the reading says the beat advanced the world     -> RED: …
298 first read: the move replayed 1                       -> GREEN (no arm!)
298 first read: neither the move nor the read replayed    -> RED: 0 not greater than 0
298 uncomputed frame: the move replayed 2                 -> GREEN (no arm!)
298 uncomputed frame: nothing replayed at all             -> RED: 0 not greater than 0
```

### 手动弄坏（产品级，改回来时逐字节回到同一份产物）

把 `stand_on` 里 `if (moved) drop_the_gesture();` 改成 `if (false && moved)`，`mise run build`，跑 `--pattern 'test_201_*.py|test_192_*.py'`：

```
[FAIL] test_192 … test_the_beat_walks_the_cursor_and_takes_the_candidate_pose_with_it: beat 1 kept the candidate pose (gesture_bones ['支点']) …
[FAIL] test_201 … test_G_the_frame_the_undo_and_the_model_each_take_the_candidate_away: a frame change kept the candidate pose (gesture_bones ['支点']): a candidate belongs to the frame it was made on
counts: cases=16 passed=14 failed=2 errored=0 skipped=0 unknown=0 => not green
```

改回来重编：ccache 1/1 命中（100%），`build/mmdm.exe` 的 sha256 逐位回到 `3d02f70b7297922644941a78a73107cc9393219ecf35b2e3101e409aff5d4828`——这一份既是弄坏之前那一跑读的那一份，也是整档绿的那一份。

### 一个缺陷（今天就在，不是本票射程，交给 06）

票面说"播放中根本起不了手势，所以那条组合在门口就成立"。那一半只在一个方向上成立：01 拒绝的是**在播放中起手势**。另一个方向今天没有门——**先按住一条拖拽（G 模态或鼠标按在手柄上），再开播**，产品收下这次开播，随后第一拍就把候选姿态收走，而指针还按着：下一个拖动帧被点名拒绝（`a drag frame asks to evaluate without a candidate pose held (the state machine that drives the drag is out of step…)`），拖拽在指针底下消失。读数就是 test_192 第八条那一串 cell（`walked.gesture_bones=[]`、`dragged=False`、撤销栈不涨）。这一票按票面实现"节拍也丢姿态"，把那一臂改成判新事实；门口那道拒绝（"播放不许开在一条握着的手势上，具名拒绝"）不在本票，父票已确认归 06。

### 判不了什么 / 没做的

- 真窗口那条缝没有截图、没有像素比对：本票的读数全在无窗口宿主与 `QT_QPA_PLATFORM=offscreen` 的窗口上取（这一批像素/真窗口那条缝是 05 的自证）。
- 跟随拖动的每一格一行账、控件到算子的那几条线是 06 的射程；常驻拍的条件仍是"实时预览 + 世界站在游标上"（`AppSession::resident_loop_wanted()`），那是 07 要拿掉的一句，本票没碰。
- 能力表里 `time_view.scrub` 那一行还写着"the panel additionally runs the world so it can draw, which is the panel's own business"，以及 `time_view.step` 那两行：这一票没改那个文件——它一动 clang-format 就整表重排（01 记过同一件事），那是 07 的自报文本那一趟。`session_decls` 与 `keymap` 那五句是假话且改动只用一行，所以在这里改了。
- 装配的代价只记了相位账的调用数，没有记时长；本票不判任何时长。
- 一次拖动仍然是 N 次调用、账本 N 行（票面的风险二），这一票没有为它另开路。

### 机器状态

14 逻辑核，同机另有代理在兄弟工作树里构建与跑测试；测试一律 `-j 10`。整档跑过四次（其中两次是为了找红：一次四个失败、一次一个失败，都不是本票改的那些模块；红过的那两个 `test_87` 与 `test_312` 单独重跑都绿：一个读的是被负载截断的探针行，一个与 `test_311` 抢同一个夹具临时目录）。没有跑 `--tier full`。`mise run portable-build` 跑过一次（`build/portable-build/mmdm.exe` 在场，于是 test_379 那六条不是 skip）。

### 整层读数

- 结果文件：`D:\Koracan\source\cpp\mikumikudream\.dsh\wt\03-one-cursor\build\test-results\20261101T060529Z-fast-j10.txt`
- 头行：`#20261101T060529Z-fast-j10 fast D:\Koracan\source\cpp\mikumikudream\.dsh\wt\03-one-cursor@addeda2a D:\Koracan\source\cpp\mikumikudream\.dsh\wt\03-one-cursor\build\mmdm.exe (dirty=no, branch=t03-one-cursor, exe-sha256=3d02f70b7297922644941a78a73107cc9393219ecf35b2e3101e409aff5d4828, cpus=14, stale=no)`
- counts 行：`counts: cases=2405 passed=2405 failed=0 errored=0 skipped=0 unknown=0 => green`

### 写的注释（每一条的理由）

产品代码六处：

- `timeline.h` 的 `go_to` 那三行：这个入口的名字里看不出"世界会跟着来"，失败也不在签名里（读 `last_error()`），所以要写清一件事与判据在哪。
- `timeline.h` 的 `the_world_and_the_cursor_text` 一行：两条算子渲染同一件事，读者要知道为什么只有这一处。
- `timeline.h` 的 `stand_on` 一行：丢候选姿态这件事为什么住在落点上而不是各调用点（换帧入口不止一个、候选姿态只有一条生命周期）。
- `timeline.h` 的 `standing_of` 那一句（改了一个词）：它原来指着"那两句"（move_cursor 的日志与 set_frame 的判词），其中一句随 move_cursor 走了，不写清就成了一处过期副本。
- `timeline.cpp` 的 `advance()` 两行：节拍现在也丢候选姿态，这是一条行为增量，不写就没人知道它是有意的。
- `timeline_gesture.cpp` 的 `stand_on` 三行（改写）：同上第一条理由的另一半——为什么判词在这一处。

测试侧写的注释/判词改动逐处都在上一节那张表里（每一处都说明"这一臂为什么换了口径"）。没有一条注释指向文档。
