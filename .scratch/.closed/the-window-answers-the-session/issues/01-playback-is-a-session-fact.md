# 01: 播放归会话，播放中拒绝起手势

**What to build:** 播放成为会话里的一格，由播放那条算子写，菜单、空格、控制端口与脚本都走它。播放中在视口里起手势被一条点名判词拒绝；转视角、平移、缩放照旧可用。开播到末帧停住、不绕回。

**Blocked by:** None (can start immediately)

**Status:** claimed

- [x] 从菜单按播放之后，播放中落笔与播放中起手势都被拒绝，判词点名"正在播放"，不是悄悄不动
- [x] 空格开播与菜单开播之后会话那一格读数相同（不再有一处只在空格键那条路上刷新）
- [x] 播放中视口的转视角、平移、缩放照常可用
- [x] 开播到末帧停住、不绕回、不越界（既有行为不变）
- [x] 报告里写清：被拒绝的两种动作各自从哪条路进来（窗口、脚本、控制端口），拒绝发生在起手势那一刻而不是落笔那一刻

## Report

### 现在是什么规则

播放是会话的一格（`AppSession::playing()`），写它的只有 `AppSession::note_the_playback(bool)` 一个函数。今天有两个调用者：播放那条算子（`play_pause`：菜单那一行、P 键、时间视图的播放键、脚本、控制端口都落在这一条）与 `play`（脚本驱动 n 拍：开播、走完、停播）。走到末帧那一下是**会话自己**落下的：钟在窗口手里，走哪一拍由窗口问 `AppSession::the_playback_walks_a_beat()`，会话把游标往前一格；到末帧它把这一格写成 false 并答"这一拍没有帧"，窗口只关钟。于是"播放到末帧停住、不绕回"与"这一格不许假"是同一处算的。

窗口那一侧不再有第二份：`TimeView::playing()` 挂着会话时读的就是会话那一格（手里没有 AppSession 的探针读控件自己那一格，那一格只由 `TimeView::set_playing` 写，只有探针会用）。时间视图的钟在 `refresh()` 里跟这一格（窗口原先"最外层算子收尾同步控件"那一处），所以"开播之后钟真的跑起来"不需要算子认识控件。

两条点名拒绝：

- 落笔（`keypose` / `set_key_curve`）读 `playing_`，判词是 "the PLAYBACK is RUNNING ..."，撤销栈一个字节都不动。
- 起手势读同一格，但位置在**手势开始那一刻**：`GizmoSession::the_gesture_may_begin()` 在 `begin_drag()` 与 `begin_controller_drag()` 各判一次，而这两处是拖拽真正开始的地方（鼠标按到手柄、G / R 的模态抓取、脚本先把拖拽备好的那一路都从这里开始）。拒绝时`dragging_` 没有打开、`gesture_override` 没有握上、选择没有改，判词与一行账走的是视口原有的那条落账路（`note_gizmo_outcome`）。

### 两种被拒绝的动作各自从哪条路进来

落笔那一格：

- 窗口：`window_key return`（视口的确认键 -> 键位表 -> `mmdm_action_keypose` -> `keypose`）、菜单 Edit 那一行、以及指针确认那一下（空格）——三条都读到同一格。
- 脚本：`mmdm.invoke_operator('keypose' / 'set_key_curve')`。
- 控制端口：`run_script` 里的同一句 `mmdm.invoke_operator(...)`（端口只讲两个请求，跑代码那一条就是这条路）。

起手势那一格：

- 窗口：视口里的鼠标左键按到手柄（`gizmo_mouse phase=press` 走的就是这条控件的路），以及 G / R 键那一下（`window_key key=g` -> `the_gesture_key_arrived` -> `start_modal_gizmo` -> `begin_modal`）。
- 脚本 / 控制端口：同样的两个输入算子（`gizmo_mouse` / `viewport_key`）在窗口上合成那两下；它们最终也落在 `begin_drag` 那道门口。

**拒绝发生在起手势那一刻，不是落笔那一刻**：读数里 `GESTURE_WHILE_PLAYING` / `PRESS_WHILE_PLAYING` 的答案本身就是那一次按下/G 的回话（ok=false、判词点名 PLAYBACK is RUNNING），它后面 `candidate_after=[]`、`undo_after` 与按下之前相同——拖拽根本没开、一个候选姿态都没握上。落笔那条拒绝是另一道门（按下之后真的要走键才遇到），两次读数分开。

### 改了什么（逐个文件）

- `src/session/app_session.h`：`beat_runs_`（驻留节拍在不在跑的窗口读数）换成 `playing_`；删 `note_the_beat_runs`；加 `playing()`、`note_the_playback(bool)`（唯一写者）、`the_playback_walks_a_beat()`。
- `src/session/app_session.cpp`：构造里把 `[this]{ return playing_; }` 交给拾取会话（起手势那道门读的是这一格，它不另存一份）。
- `src/session/app_session_view.cpp`：`the_playback_walks_a_beat()` 的实现（末帧把这一格落下并答 nullptr）。
- `src/session/app_session_load.cpp`：换一份会话（打开 / 新建 / 装载）时把这一格落回 false（原来控件 detach 时清自己那一份，现在那一份在会话里）。
- `src/session/app_session_keys.cpp`、`src/session/app_session_edit.cpp`：两条落笔拒绝改成读 `playing_`，判词点名 "the PLAYBACK is RUNNING"（"RUNNING" 保留：test_201 / test_276 读这个词）。
- `src/session/gizmo_session.h`、`src/session/gizmo_session_ops.cpp`、`src/session/gizmo_session_controllers.cpp`：`set_the_playback_runs(std::function<bool()>)` 与 `the_gesture_may_begin()`，在 `begin_drag` / `begin_controller_drag` 门口各判一次。
- `src/gui/time_view.h`、`src/gui/time_view.cpp`：`play()/pause()/toggle_play()` 三合一成"读会话那一格"（`playing()` + 只给探针的 `set_playing`）；播放键不再自己改那一格，改叫窗口（`set_play_pause_callback`）；`tick()` 有会话时走会话那一拍、没有会话（探针）时照旧自己走；`refresh()` 里让钟跟这一格。
- `src/gui/interface_action_operators.cpp`：`play_pause` 写会话那一格并读回来答（不再碰控件，除非没有时间视图——那一条具名拒绝保留）；`play`（驱动 n 拍）在开头/结尾写这一格，不再直接 play()/pause()。
- `src/gui/shell.cpp`：删掉空格那条路上"把驻留节拍在不在跑交给会话"的那一句（落笔算子自己读）；装上播放键的回调。
- `src/gui/timeline_cli.cpp`：探针那两步改成 `set_playing(1/0)`（它手里没有 AppSession）。
- `src/gui/keymap.cpp`：P 键那一行自报文本原来把"播放"说成"常驻拍"，改成一句话说一件事（"光标每拍走一格，播放中落笔被点名拒绝；空格仍是视口自己的键"）。
- 留在原地的一处：`src/gui/capability_table.cpp` 里 `time_view.play_pause` 那一行还写着 "starts or stops the resident beat of the real-time preview"。这句今天不真（它一直是播放，不是常驻拍），但那个文件一动，clang-format 就把整张表重排（实测：改一句 → 全表重排；而"只含重排、不含这一句"的字节不是 clang-format 的不动点，提交上去会成空提交——所以"重排单独一提交"在这个文件上做不到）。这句留给这一批"自报文本"那一张票一起改，这一票不把整表重排塞进功能差异里。

我写的注释（每条的理由）：`app_session.h` 那三行说明"这一格只有一个写者"与"末帧为什么在这一处算"（这两件事从代码里看不出必须这样排）；`app_session.cpp` 那一行说明拾取会话为什么拿到的是读者而不是一份拷贝（否则下一步就会有人加第二个来源）；`time_view.h/.cpp` 那几行说明"挂会话时读会话、没会话时读自己"这一分为二分与播放键为什么交给窗口（不这样读的人会以为控件该自己留一份）；`shell.cpp` 两行说明那一句为什么可以删、播放键落在哪个名字上；`gizmo_session.h` 两行说明这道门在门口（不在落笔）以及它读的是会话那一格。没有一条注释指向文档。

### 读数（产品自报）

取读数的两条缝都在我这棵树里，脚本与日志留在 `.scratch/readings/`（不进提交）：

- 窗口那条缝：`build/mmdm_gui.exe python --script .scratch/readings/01-window-path.py`（`QT_QPA_PLATFORM=offscreen`，模型 `assets/fixtures/single-leg-ik.pmx` + `single-leg-ik.vmd`，0..30 帧）。日志 `.scratch/readings/01-window-path.log`，20 行 `T01`。
- 控制端口那条缝：`build/mmdm_gui.exe --port 0`（自己挑端口，`[PORT] listening=1 address=127.0.0.1 port=<n> protocol=mmdm.control/8 ... source=command-line`），一个 `run_script` 跑完整串。日志 `.scratch/readings/01-control-port.log`。

窗口那条缝（`T01` 行，节选原文）：

```
T01 DOOR {"end": 30, "marks": {"account_lines": 4, "candidate": [], "frame": 0, "playing": false, "undo_depth": 1}, "model": "左脚ＩＫ", "start": 0}
T01 GESTURE_TARGET {"bone": 0, "name": "全ての親"}
T01 ROUTE menu {"frame": 0, "playing_after_start": true, "playing_after_stop": false, "start_ok": true, "stop_ok": true}
T01 ROUTE key {"frame": 0, "playing_after_start": true, "playing_after_stop": false, "start_ok": true, "stop_ok": true}
T01 ROUTE script {"frame": 0, "playing_after_start": true, "playing_after_stop": false, "start_ok": true, "stop_ok": true}
T01 SPACE_WHILE_PLAYING {"account_delta": 0, "ok": false, "playing_after": true, "playing_before": true, "said": "[FAIL] key pose: the PLAYBACK is RUNNING ... NOTHING was written and the undo stack did not move"}
T01 WRITE_WINDOW {"ok": false, "undo_before": 1, "undo_after": 1, "said": "[FAIL] return: key pose: the PLAYBACK is RUNNING ..."}
T01 WRITE_SCRIPT_KEYPOSE {"ok": false, "undo_before": 1, "undo_after": 1, "... the PLAYBACK is RUNNING ..."}
T01 WRITE_SCRIPT_CURVE {"ok": false, "undo_after": 1, "said": "[FAIL] write curve (translation_y = 20,20,107,107) of bone 'センター' frame 0: the PLAYBACK is RUNNING ..."}
T01 GESTURE_WHILE_PLAYING {"ok": false, "candidate_after": [], "undo_after": 1, "said": "[FAIL] g: viewport pointer_grab at pixel (0, 0) was refused:[FAIL] gizmo: the PLAYBACK is RUNNING ... nothing was grabbed and no candidate pose is held"}
T01 PRESS_WHILE_PLAYING {"ok": false, "said": "[FAIL] viewport pointer_press at pixel (378, 496.667114) was refused:[FAIL] gizmo: the PLAYBACK is RUNNING ..."}
T01 LOOK_WHILE_PLAYING {"orbit": [true, true, true, "orbit"], "pan": [true, true, true, "pan"], "zoom": [true, "zoom"], "playing": true, "camera_before": "051f71c3...", "camera_after": "3b2ea659..."}
T01 STOPPED {"marks": {"account_lines": 6, "candidate": [], "frame": 0, "playing": false, "undo_depth": 1}, "ok": true}
T01 WRITE_WHEN_STOPPED {"ok": true, "undo_after": 2}
T01 GESTURE_WHEN_STOPPED {"ok": true, "candidate_after": []}
T01 PLAY_TO_THE_END {"end": 30, "data": {"widget_frame": 30, "session_frame": 30, "cursor_is_the_session_frame": true, "ticks": 5}, "marks": {"frame": 30, "playing": false, ...}}
T01 WRITE_AFTER_THE_END {"ok": true, "undo_after": 3}
T01 FINAL {"marks": {"account_lines": 10, "frame": 30, "playing": false, "undo_depth": 3}}
```

控制端口那条缝（原文）：

```
HOST [PORT] listening=1 address=127.0.0.1 port=<n> protocol=mmdm.control/8 pid=<pid> authentication=none limits=max_request_bytes=1048576 client_timeout_ms=1000 send_timeout_ms=10000 source=command-line reason="--port 0 (asked for on the command line)"
T01 PORT_START {"ok": true, "playing": true, "data": {"surface": "mmdm_time_view", "has_window": true, "playing": true, "was_playing": false, "frame": 0}}
T01 PORT_WRITE_WHILE_PLAYING {"ok": false, "said": "[FAIL] key pose: the PLAYBACK is RUNNING ..."}
T01 PORT_GESTURE_WHILE_PLAYING {"ok": false, "candidate": [], "said": "[FAIL] g: viewport pointer_grab at pixel (0, 0) was refused:[FAIL] gizmo: the PLAYBACK is RUNNING ..."}
T01 PORT_STOP {"ok": true, "playing": false}
T01 PORT_WRITE_WHEN_STOPPED {"ok": true, "undo": 2, "said": "[OK] key pose: frame 0 wrote 1 bone key in one transaction ..."}
```

读法：三条开播路（菜单行 `trigger_action mmdm_action_play_pause`、P 键 `window_key key=p ctrl=on`、脚本/端口 `play_pause`）之后时间视图报的都是 `playing=true`，停播之后都是 `false`；空格那一下（视口的确认键）在播放中落在同一条落笔拒绝上，而且它前后这一格的读数相同（`playing_before=true`、`playing_after=true`）——这一格不再由空格那条路刷新。播放中转视角/平移/缩放三样都 ok，而且相机矩阵的摘要真的变了（051f71c3 -> 3b2ea659）。走到末帧那一拍之后 `playing=false`，紧接着的落笔被接受——这一格没有停在"还在播"上。

### 反证（手动弄坏）

把唯一那个写者弄坏：`note_the_playback(bool)` 改成什么都不存（`(void)playing;`），重编（`mise run build`），跑同一条读数脚本：

```
T01 ROUTE menu {"playing_after_start": false, ...}
T01 WRITE_WINDOW {"ok": true, "account_delta": 1, "said": "[OK] key pose: frame 0 wrote 1 bone key in one transaction ..."}
T01 GESTURE_WHILE_PLAYING {"ok": true, "said": "[OK] viewport pointer_grab at pixel (0, 0): a modal drag was started on bone #0 '全ての親' ..."}
T01 STOPPED {"marks": {"account_lines": 8, "undo_depth": 2, ...}}
```

两件被拒绝的事都变成真的发生了（键写下去了、拖拽开起来了），这一格也不再报 true —— 两条拒绝挂在这一格上，不是挂在别的巧合上。改回来之后重编走的是 ccache 100% 命中（48/48 hit），读数回到上面那一份，再跑整层。

（另有一条更小的读数顺带证明"控件读的是会话那一格"：把 `AppSession::playing()` 弄成恒答 false 时，三条开播路的 `playing_after_start` 立刻变成 `false`，而两条拒绝照旧（它们读的是成员）。）

### 票面五条逐条

- 从菜单按播放之后，播放中落笔与播放中起手势都被拒绝、判词点名"正在播放"：`ROUTE menu` + `WRITE_WINDOW` / `WRITE_SCRIPT_KEYPOSE` / `WRITE_SCRIPT_CURVE` / `GESTURE_WHILE_PLAYING` / `PRESS_WHILE_PLAYING`（`T01` 行与两份日志）。两条判词都带 "the PLAYBACK is RUNNING"。
- 空格开播与菜单开播之后会话那一格读数相同：这一棵树上空格不是开播键（它是视口的确认键，test_250 守着它不进键位表），今天"只有空格那条路会刷新这一格"的那一句已经删掉；菜单行、P 键、脚本/端口三条路开播之后这一格读的都是 `true`，停播都是 `false`，而且空格那一下前后这一格不变（`SPACE_WHILE_PLAYING`）。等价的那一条读数在这里成立。
- 播放中视口的转视角、平移、缩放照常可用：`LOOK_WHILE_PLAYING`（orbit / pan / zoom 三样 ok=true，相机矩阵摘要变了）。
- 开播到末帧停住、不绕回、不越界：`PLAY_TO_THE_END`（widget_frame=session_frame=30=end，5 拍里后面几拍不再前进），以及既有的 test_15_timeline.`test_probe_pauses_at_the_last_frame` 在整层里照旧绿。
- 报告写清两种动作各自从哪条路进来、拒绝发生在起手势那一刻：见上面两节。

### 判不了什么

- 播放键（`mmdm_time_view_play`）的"点一下"没有算子能按，我只把它的回调接到同一个名字上（`set_play_pause_callback` -> `mmdm_action_play_pause`）；它的行为读数没取到，接管它的是算子那一层（菜单/键/脚本/端口四条路都读到了）。
- 空格在视口里那一下走的是"确认 -> 落笔"，所以它证明的是落笔拒绝，不是开播。
- 一句真窗口的话没做：这一票的读数全在 `QT_QPA_PLATFORM=offscreen` 的窗口树上取（这一批的像素/真窗口那条缝属于"跟上"那一票的自证），我没有截图，也没有在真显示上驱动过。
- 手里没有 AppSession 的那条臂（探针把自己的会话挂上时间视图）仍旧自己算末帧停住：那是第二个宿主，不是第二份事实（它连这一格都没有）。这一条的代价是 widget 里 `tick()` 有两个分支，写在 `time_view.cpp` 的那两行注释里。
- `TimeView::refresh()` 现在会让钟跟这一格。这一处正是"跟上"那一票要收拢的地方；这一票没有把它搬到别处，也没有加第二个同步点。

### 机器状态

14 核，同机另有一个代理在兄弟工作树里构建与跑测试；我这一跑固定 `-j 7`。没有跑 `--tier full`。构建走 ccache（Qt 与 .dsh 资产解析到主检出）。可移植那一次（`mise run portable-build`，不吃缓存）是为了让 test_379 的三份产物都在场（它缺 `build/portable-build/mmdm.exe` 时会把 6 个用例记成 skipped）。

### 整层读数

- 结果文件：`D:\Koracan\source\cpp\mikumikudream\.dsh\wt\01-playback\build\test-results\20261101T051112Z-fast-j7.txt`
- 头行：`#20261101T051112Z-fast-j7 fast D:\Koracan\source\cpp\mikumikudream\.dsh\wt\01-playback@f95ca586 D:\Koracan\source\cpp\mikumikudream\.dsh\wt\01-playback\build\mmdm.exe (dirty=yes, branch=t01-playback, exe-sha256=0e67fa8a0b086cc753896d87e77bbfe37f2a698bc2a8e4ba08b694ba386d27fb, cpus=14, stale=no)`
- counts 行：`counts: cases=2405 passed=2405 failed=0 errored=0 skipped=0 unknown=0 => green`
- 同一份 exe（sha256 0e67fa8a…）既是被弄坏之前那一跑读的那一份，也是弄回来之后那一份：改回来重编时 ccache 100% 命中（48/48 hit），逐字节回到原来的产物。
- 这一跑之前补跑过一次 `mise run portable-build`：没有它 test_379 会把 6 个用例记成 skipped（它判的是三份交付产物的字节，第 3 份在 `build/portable-build/mmdm.exe`）。补上之后这一层四个计数里 skipped=0。
