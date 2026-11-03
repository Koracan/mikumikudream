# 07: 常驻拍只问预览与可见；自报文本；两处取消收成算子

**What to build:** 常驻拍的条件只剩"实时预览与窗口可见"，不再替会话预判世界站在哪一格。已经变成假话的自报文本（一步步只移动游标、能力表里对应那几行）改成事实。进度条取消与属性面板取消各收成一条内部算子，控制端口 kill 保持直写并在声明里写明理由。

**Blocked by:** 05

**Status:** claimed

- [x] 常驻拍的条件里不再出现"世界站在游标上"
- [x] 移动一步那两条算子的判词与能力表不再声称"世界没跑"
- [x] 按进度条取消、按属性面板取消之后窗口自己跟上；两处都不再直写会话
- [x] 控制端口 kill 仍能在宿主线程卡住时作答（既有行为不变），声明里写明它为什么是例外
- [x] 报告里列出仍能绕过算子的窗口侧写入口：应当为零

## Report

### 落地

分支 `t07-the-beat`。提交：

- `231fa277` `session: the resident beat asks the preview and the window, and nothing else`
- `42010c40` `gui: the capability table says what the playback and a frame move do`（含 clang-format 对整张表的重排，见下）
- `b1b9a639` `session: the two cancels the window wrote are internal operators`（产品 + 两处自报 + 判据口径）
- 再一个：把这份 Report 与勾选写进票面。

构建：`mise run build`、`mise run portable-build` 都做过。

票 06 在我交出之前合进了 main（"the frame gestures run the frame-move operators"）；`git merge main` 一带就过（它改的 `src/gui/shell.cpp` 与 `src/gui/interface_input_operators.cpp` 与我那几处不在同一段），两边的话都留着：它拿走 `sync_viewport_to_session()`、把 `TimeView` 的手势收成移动帧那两条算子、让播放拒绝压住按住的手势；本票的常驻拍条件、两处取消、自报文本一字未改。合进来之后 `time_cell` 那一句也在同一趟里改掉（见第二节第五处），合完重编、重跑整档 —— 第十节那一行是合并之后的树上的读数。

### 一、常驻拍只问它自己那一格

`AppSession::resident_loop_wanted()` 原来是"实时预览 + 有会话 + 世界站在游标上"；今天只是"实时预览 + 有会话"。窗口那一侧一个字也没动，仍旧只乘上它自己的"可见且没最小化"（`MainWindow::resident_beat_wanted()`）。`session_ != nullptr` 留着：没有会话时"实时预览"这件事本身不成立，而 `resident_world_beat()` 也是这么答的。

世界能不能真的接一拍仍是会话自己的答案：`TimelineSession::continue_the_world_one_beat()` 在世界不站在游标上时自己拒（`world_stands_on_the_cursor()` 在那一处仍是门），窗口不再替它预判，也没有多出第二个同步点。`world_stands_on_the_cursor()` 仍然是两条读者：那一处门，与 `same_frame_conditions()` 的第三格（test_176 读它）。

读数（一扇真窗口，`--profile none`：没有物理步进器 ⇒ 世界不站在游标上；实时预览；`widgets` / `state` / `phases` 都是产品自己的格子；合并票 06 之后重取过一遍，逐字相同）：

| 那一段 | beat_count | beat_handovers | real_time_world_advance | viewport_assembly |
| --- | --- | --- | --- | --- |
| 开门（实时预览，profile=none） | 0 | 0 | 0 | 2 |
| 泵五次（每次一次 `flush`） | **5** | 0 | **0** | **2** |
| 之后 | 5 | 0 | 0 | 2 |

读法：钟跑起来了（这一格从前在同一个现场一格都不动，因为"世界不站在游标上"让窗口连钟都不装），而世界一次都没被推、一次也没交画面 —— 世界说"这一拍我不接"仍是它自己的话。

反证（同一份产品、只把那一句放回去，重编）：同一条脚本 `from 0 to 0 pumps 400`（四百次泵，钟一格都不动）。改回来重编（ccache 1/1 hit），`from 0 to 5 pumps 5`。

### 二、自报文本

`src/gui/capability_table.cpp` 四行改成事实：

- `time_view.play_pause`：原来是"starts or stops the resident beat of the real-time preview" —— 它一直是播放（票 01），现在是"starts or stops the playback: 光标每拍走一格，播放中落笔按名拒绝"。
- `time_view.scrub`（set_frame）：删掉"the panel additionally runs the world so it can draw, which is the panel's own business"（票 03 之后移动帧就把世界带过去，面板没有第二件事要做），改成"moves that same cursor and brings the world to that frame（缓存答得了那一帧时世界留在原处）"。
- `time_view.step`：补上"brings the world to the frame they land on"。
- `time_view.key_click`（select_key）："an aggregate row … only moves the cursor" → "selects no key: it moves the cursor and brings the world with it"。

"世界没跑"那句话在 `src/` 里现在零命中（`grep 'world is not|not run|only moves'`：剩下的都是别的事 —— 物理步进器缺席、ABC 导出没有 --profile、identity 表自己那一句）。

第五处（票 06 合进来之后）：`src/gui/interface_input_operators.cpp` 的 `time_cell` 那一行原来还写着 aggregate row "only moves the cursor"。它落在票 06 的文件里（点时间轴那一条要重写落点），所以先留着；06 落地没有改它，合进来之后这一句仍在"任何一处自报不许说这一步不跑世界"的射程里，于是同一次收尾里一并改掉：aggregate row "selects no key: it moves the cursor and brings the world with it"。`grep -rn 'only moves the cursor' src/` 现在零命中。

重排：这个文件一动，clang-format 就把整张表重排（`git diff --numstat`：174 行，其中四句是本票的，其余是重排；重排后的文件是 fixpoint，再跑 `clang-format` 零改动）。重排与那四句在同一个提交里 —— 拆成第二个提交它就不是 fixpoint 了，而 `src/` 必须整棵是 formatted（test_159 判 HEAD 里每一个 `src/` 下的源文件）。

### 三、两处取消收成内部算子

两条新算子（`OperatorVisibility::Internal`：不在可见清单与随包文档里，仍按名可调），都住在会话那张声明表（`src/session/session_decls.cpp`），实现走 `SessionLibraryDoor`：

- `cancel_export`：请求停下正在跑的那一次烘焙导出。有导出在跑 → 落在下一个帧边界上，不装任何产物；没有导出在跑 → 按名拒绝（"the export is not under way in this session"）。
- `discard_candidate_pose`：丢掉拖拽或数值输入握着的候选姿态（`TimelineSession::clear_gesture_override()` 的唯一调用点），一个键不写、撤销栈不动、画面回到编辑数据那一份；没有候选姿态时说"什么都没变"。

窗口那两处不再直写会话：

- `src/gui/shell.cpp`：进度条旁边那颗取消键从 `session_.request_export_cancel()` 改成 `run_the_session_operator("cancel_export", …)`。
- `src/gui/properties_dock.cpp`：面板的取消回调从 `live->clear_gesture_override(); hand_over_the_beat(); refresh_panels();` 改成同一条算子调用 —— 面板与画面都交给那一次调用的收尾（跟上），窗口这一侧不再有顺手同步。

"一次动作一行账"照旧：这两条都是 Action（一条会话账）。属性面板那一条还有个形状要修：格子里那串字不是数时，面板自己拒绝、同时把候选姿态丢掉（会话那一条是成功的）—— 这时判词说的是这一格的拒绝（`properties_field` 自己那一行），丢掉候选姿态那一行仍归那一次调用。`interface_input_operators.cpp` 的 `run_the_properties_field` 因此有一条：会话拒了就搬会话那一份，会话照做而这一格自己拒了才说这一格的话。

读数二（进度条取消；`MMDM_EXPORT_CANCEL_AFTER=5` 是既有的模拟外部输入那一个旋钮，本票没用新旋钮）：

- 先按名调一次 `cancel_export`（没有导出在跑）：`[STEP] ok=0 status=refused account_delta=0 record_delta=1`，判词 "the export is not under way in this session (no bake is running), so there is nothing to cancel"。
- 再跑一次导出（取消键在第 5 个进度事件被按下）：`[STEP] export_baked_vmd ok=0 status=cancelled account_delta=1 record_delta=1`。会话账 `account_lines` 4 → 5（取消那一下自己那一行），台账 `record_lines` 0 → 1（被取消的导出自己那一行）；状态行随后是 `failed: export baked VMD …: CANCELLED at frame 5 of 41 (the cancel control in the window's progress cell was pressed) - NOTHING WAS INSTALLED …`；`driven_handovers` 3 → 4（这一次调用的收尾交过一次画面）；目标文件不存在。窗口自己跟上了：状态行、进度条显隐、画面都在那一次收尾里收敛。

读数三（属性面板取消；一扇真窗口，导出预览，帧 10，骨 0；合并之后重取，逐字相同）：

| 那一步 | candidate_poses | 面板 py | 窗口手里那一批（sha256 前 8） | driven |
| --- | --- | --- | --- | --- |
| 开门 | 0 | 0 | `727448ac` | 4 |
| `properties_field phase=typing text=3.5` | **1** | **3.5** | `428d12b1` | 5 |
| `properties_field phase=cancel` | **0** | **0** | **`727448ac`** | **6** |

那一次取消的 `[STEP]`：`phase=cancel ok=1 status=ok action=mmdm_properties_body command=discard_candidate_pose account_delta=1 record_delta=0`，答案是 "discard candidate pose: the candidate pose of 1 bone(s) and 0 morph weight(s) was thrown away - nothing was written, the undo stack did not move, and the picture is back on the pose the keys put there"。画面那一批的摘要与"还没有候选姿态时"逐位相同（同一个 `727448ac`），撤销栈 1/1 一格没动。

同一跑里那一段坏字（`text=2x` 之后回车）：`phase=commit ok=0 status=refused command=properties_field account_delta=1 record_delta=1`，答案是 "the properties field 'py' with the text '2x': that is not a number - NOTHING was written … and the picture is back on the number this frame has"；候选姿态 0、面板 0、画面回到 `727448ac`。这一格自己拒绝、会话把候选姿态丢掉了，两句话各自属于各自那次调用。

### 四、控制端口 kill：仍直写，声明里写明理由

代码一行没改（`clear_the_running_one_and_the_queue` 仍旧在那条线自己的线程上直接调 `request_export_cancel()`）。声明（`src/control/control_port_declaration.cpp` 的 `kill` 那一格）从"它必须在宿主那条线程卡在自己要停的那件事里的时候作答，所以在端口线程上答、不排队"续上一句：**它也是算子层之外唯一一处伸进会话的写** —— 让一个可取消的长活自己停下这件事不能再排队，因为排进去就会排在自己要停的那件活后面（其余每一处会话写都是算子）。

既有行为不变的读数：test_138 的 `TheKillTakesDownARunAwayScriptTest.test_the_kill_round_trip_answers_while_that_thread_is_wedged` 在这一跑的整档里 pass（这一条判的正是"宿主线程被那段死循环占住时 kill 的往返仍然作答"）。

### 五、仍能绕过算子的窗口侧写入口：零

`src/gui/` 里改会话的调用现在只剩两条，两条都不是"窗口自己发起的第二次写"：

- `MainWindow::navigate_view`（`session_.navigate_view`）与 `MainWindow::the_pointer_outcome_arrived`（`session_.note_gizmo_outcome`）：它们是视口那条输入路的落点 —— 鼠标那一下与 `view_mouse` / `gizmo_mouse` 两条输入算子喂给控件的同一份事件，最终进的是同一个函数。控件交出去的是"一个指针事件"，窗口照着交给会话；这不是第二条写入口。
  - 顺带一条不属于本票的既有形状：`the_pointer_outcome_arrived` 在拖动的每个显示帧里还自己刷面板、写状态行、交画面（三处响应），不是跟上那一处。它是拖动那条路的现状，本票没碰它。
- 真正被本票收掉的两处（进度条取消、属性面板取消）原来都在这里；现在为零。

控制端口那条 `request_export_cancel()` 是上面第四节那个具名例外（端口线程，不经过界面层）。

### 六、判据：改了两条，各给反证

这一批不新增判据。我的改动让两句判据的句子变假，逐条改口径：

1. `tests/test_68_export_progress.py` 的 `cancel_verdict` 记账那一臂。原句："this op wrote %d accounting line(s) (expected exactly 1)"、"this export wrote %d session-account line(s)（被取消的那一跑期望 0）"。**原来拦的是**"进度不是命令"与"被取消的导出对会话一件事都没做"。**现在拦的是**同两件事，按册分开说：被取消的那一跑，导出自己那一行在前台账本（`record_delta == 1`，它对会话一件事都没做），取消控件那一下是另一次调用、自己那一行在会话账本（`account_delta == 1`）；写成了的那一跑仍旧是会话账本一行（1 / 0）。反证（`build/t07-t68-cancel.py`，喂的是真跑出来的那一份读数）：真的被取消的那一份绿；把 `account_delta` 改成 0（取消那一下没有名字）→ 红并点名 "0 session-account line(s) and 1 front-end line(s) (expected 1 and 1…)"；`record_delta` 改成 2（导出自己多写一行）→ 红；`account_delta` 改成 2 → 红；写成了的那一份仍按原来那条红（"ok=1" 被点名）。
2. `tests/test_246_the_menu_row_builds_controllers.py` 的"声明成 internal 的就是那一条"那一臂，连同它背后的单元检查 `tests/test_32_invoke_identity.cpp` 的 `want_internal`。原句："the declarations that say internal are ['build_ik_graph']（只有填会话的那一半是）"。**原来拦的是**"可见性那一格只有一处读者、internal 不被滥用"。**现在拦的是**同一件事，名单是三条：填会话的那一半 + 窗口自己的控件按名跑的两条取消（它们不占可见面，脚本仍可按名调）。反证（`build/t07-t246-internal.py`）：真的那三行绿；把 `cancel_export` 翻成 visible → 红并点名两份名单的差；凭空加一行 internal → 红。这条臂在我改的时候真的红过一次（就是它拦下的），所以它不空转。
   - 同一件事还有一处读数：`tests/test_32_invoke_identity.cpp` 那一条检查在整档里把 59/60 报红，改名单后 60/60。

### 七、test_293 的"同尺寸五张图"那一条：前提没变，位置仍旧诚实

票 03 把那一臂放到导出预览，理由是"实时预览里常驻拍每一拍都推一次世界，所以那几张图之间就有东西会动"。本票之后这条理由仍成立、而且更成立：常驻拍的钟现在在实时预览里只要窗口可见就走（连世界不站在游标上也在走），而世界站在游标上时它每一拍仍旧推一格 —— 实时预览依旧不是"同一个请求画出同一个文件"能成立的地方。导出预览里变化之间谁也不走，那一臂判的仍是设备那件事。所以那把 arm 的位置依旧诚实，我没有动它。

### 八、写的注释（每条的理由）

产品代码：

- `src/session/app_session_view.cpp` 的两行：说清这一格为什么只剩预览模式 —— 不写的话下一个读的人会把"世界站在游标上"加回来（它原来就在那里）。
- `src/session/app_session.h` 两条声明各一行：名字里看不出"落到下一个帧边界、不装产物"与"一个键都不写、撤销栈不动"，这两件事是这两条算子唯一的判据。
- `src/gui/shell.cpp` 那一行：说取消键为什么现在是一条算子调用（否则下一个人会把它改回直写，那正是这一票要收掉的东西）。
- `src/gui/properties_dock.cpp` 那一行：同上，且说明面板与画面都由那一次调用的收尾负责。
- `src/gui/interface_input_operators.cpp` 两处：新加那一条（为什么这一格自己拒绝时由它说、而会话那一行账不重复）+ 改了一行既有的说明（它原来断言"这一次调用不再落第二行"，现在有例外）。

判据/测试：`tests/test_68` 的四行（为什么两本账各一行 —— 不写那两个期望数字看起来是随手写的）、`tests/test_32` 的族注释续了一族、`tests/test_246` 的 `INTERNAL` 那一行。

### 九、判不了什么

- 真鼠标点那颗取消键：两处取消的读数都是把产品自己的入口按下去取的（`MMDM_EXPORT_CANCEL_AFTER` 按的就是那一颗键的 `clicked`；属性面板那条走的是 `properties_field`，它进的是面板同一个回调）。真鼠标按下去之后"窗口跟上"这一条没有单独量过 —— 与按下同一条信号，但没有判据驱动真鼠标。
- 导出取消的"停在哪一格"仍由导出自己那条判词说（本票没动那段），我只证明了取消那一下现在是一次有名字、有一行账的调用。
- 常驻拍钟在"世界不站在游标上"时照走这件事，除了读数一之外没有判据看着；它也不是新判据该管的事（这一批不加判据）。


### 十、机器状态与交付那一跑

14 逻辑核；这一批同时有另一个 agent 在另一棵 worktree 上构建与测试，我这半边一律 `-j 7`，构建与测试从不同时跑。所有读数都是同一扇窗口里的前后差，不报速率；没有一条判据读钟、睡眠或时长上界（我自己那几个读数脚本在 `build/`，不进树、不进判据）。

第一跑整档（`dirty=yes`，改动还没提交）：`cases=2405 passed=2400 failed=5` —— 五条全是我这一票的：`test_197` 两条与 `test_275` 一条（坏字那一下被我搬成了"会话照做"那句，格子的拒绝就没人说了）、`test_246` 一条与 `test_83` 一条（internal 名单被钉着）。修完（产品一处 + 两处名单）单独重跑那十个模块：`cases=92 passed=92 failed=0 skipped=0 unknown=0`。

合并票 06 之前那一跑也是绿的（`084b3bcd`，`dirty=no`，2405/2405）；合进来之后这一跑才是交付的那一跑：

```
#20261101T105012Z-fast-j7 fast D:\Koracan\source\cpp\mikumikudream\.dsh\wt\07-the-beat@632571e7 D:\Koracan\source\cpp\mikumikudream\.dsh\wt\07-the-beat\build\mmdm.exe (dirty=no, branch=t07-the-beat, exe-sha256=646bf78587b928fe38e142f206662861e4d2487a25f7a10832870b4d110bd474, cpus=14, stale=no)
counts: cases=2405 passed=2405 failed=0 errored=0 skipped=0 unknown=0 => green
```

这一跑量的 `build/mmdm.exe` 是命令行那一支（窗口那一份代码不在它里面，所以它的 sha256 从第一跑到交付那一跑一格没动）；窗口那一路的读数用的是同一份工作树里的 `build/mmdm_gui.exe`（`9c1341d3…bbeaa8d`），三份读数在合并前后逐字相同。`mise run portable-build` 在合并之后的树上重跑过（`build/portable-build/mmdm.exe` `edcf4b14…db5e0b`）。带这份 Report 的那一笔只改票面：`git diff --stat 632571e7 HEAD -- src/ tests/` 是空的，所以那一条绿仍是这份代码的绿。
