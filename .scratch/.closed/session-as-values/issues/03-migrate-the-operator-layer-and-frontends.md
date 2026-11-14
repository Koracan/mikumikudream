# 03: 按表迁移：算子层与前端

**What to build:** 算子层、命令行、界面、脚本口与控制端口按表迁完，一切读写都走了两个值。

**Blocked by:** 02

**Status:** claimed

- [ ] 表里属于本批的行数打到 0
- [x] 控制端口、脚本口、命令行与界面对同一件事读写的是同一份值
- [ ] 不留转发函数、不留别名
- [ ] 迁完之后会话只持有两份输入

## Comments

- 第二遍（票 16/17 落地之后重测）：03 批 101 行 = 已迁 44 / 未迁 54 / 表已过期 3（旧格已不存在：`EditJournal`、`BoneSelection`、`context_copy_at_frame`）。上一遍 35 / 65 / 1。
- 票 16 让 S3/S6 的选择与候选、F31 的手势覆盖变成视图里的值；票 17 没有解锁本批任何一行（它解的是 04/09 的键与预算）。S19 的叠加读者是本遍搬的。
- 这一遍把 AppSession 上最后五个"看法"格子搬走：`views_`、`display_`、`overlay_` 进 `View`（面板、显示开关、叠加层），`preview_` 读 `View::preview()`，`nav_drag_` 改成随 `ViewNavigationEvent` 进来（上一个像素 + 按下没有）。落地点仍只有 `take_the_view`；写门是 `view_write` 里两个纯函数与一个换文档搬运函数。
- 与票 16 的注释相反的一条：面板与显示开关进了 `View`，没有留在窗口/机器层。理由是本票的目标"会话只有视图那一个值"与 03 账本 S8/S9 两行；代价是面板开关也进了视图身份。最可能被推翻的就是这一条。
- 仍未迁：S12–S18（手势机器：`transform_`、drag/grab 现场、候选种子、`site_`、`request_`、`evaluated_frame_`）不是"读视图"一类，要换 press/move/release 的契约（窗口持手势值、随调用传回），等一张新票；O1/O19/O21/O22/O23 等的是 07/12 的写门与 const 上下文；F1/F2/F7/F8/F11/F30/F32 等的是 07/10；S10/S20/S21 是账本与诊断，按本遍约定不动（04/09）。

## Comments

第一遍（`789bb0dd`）：先测量再动手——101 行给出 已迁 35 / 未迁 65 / 表已过期 1，并说明那 65 行几乎全卡在票 16 与票 07 上。落地：借条上两个死格（`frame` 与 `selection`，48+5 处下转只写不读）删除；`SessionBorrow` 不再每次调用抄一份 `AppState` 快照；`BoneSelection` 与两个转发删除；新判据 `test_421`（不带 `model` 的 `motion_set_key` 落在选中的那一份上）。

第二遍（`9d36cd4e`，已并入 main）：已迁 44 / 未迁 54 / 表已过期 3。亲手迁 S5/S8/S9/S11，`AppSession` 上五个看法的格子（`views_`、`display_`、`overlay_`、`preview_`、`nav_drag_`）清零。

裁定（领队）：面板与显示开关住视图。票 16 的注释与 spec 的视图清单都不含面板、账本 S8/S9 写的是删除，但 `switch_panel` 是一条算子、在无窗口宿主上也存在（`test_150` 判它），而算子层不许知道窗口——所以它必须是一条经口可写的值，今天只有视图这一处。因此：面板的状态属视图，面板的绘制属窗口；「面板属窗口」这句话按这一条改写，票据与词汇表里的相反说法作废。显示开关同理（它是怎么看，不是跑在哪台机器上）。

还差的行与它们等的票：S12–S15（手势机器，要把 press/move/release 换成「窗口持手势值、随调用传回」的契约，今天没有这张票，是最大一块）；S16–S18 同票（S18 另等 04）；S19 剩两格等 07/08；O1/O19/O21/O22/O23 等 07/12；F1/F2/F7/F8/F11/F30/F32 等 07/10；S10/S20/S21 等 04/09。

## Comments

第三遍（收官，`mig/c03`，开工时 main = `c7ef8834`、收尾 rebase 到 `401290de`）：03 批 101 行 = 已迁 59 / 未迁 38 / 表已过期 4。上一遍记的 44 / 54 / 3 与它自己点名的行对不上（它只点了 23 行 + 3 个旧格），这一遍逐行重数，数字以本遍为准。

101 行的三处来源：会话层 21（`inputs.md:136-156`）、算子层 24（`:809-832`）、前端 56（`:920-975`）。判法：已迁 = 新写法在位、旧写法已不在；未迁 = 旧写法还在；表已过期 = 旧格与旧函数都不在了，这一行该退场。

已迁（59）

- 会话层 11：S5、S8、S9、S11（预览、面板、显示开关、导航现场；第二遍），S12–S18（手势现场进 `GizmoGesture`；票 18）。
- 算子层 12：O1（本遍给读上下文补上视图）、O2、O6、O8、O9、O10、O15、O16、O17、O18、O22、O24（票 07 第二遍）。
- 前端 36：F1、F2、F5、F6、F10、F12–F22、F33–F39、F41、F45–F56（借条入口、读数答案、按名调用、脚本与工具；票 07/08/10 已落地）。

未迁（38，逐行还差什么、等谁）

- S1 `run_state`：仍 `static_cast<const AppSession &>` 后调 `state()`；等 04（`AppStateStamp` / 状态缓存）。
- S2 `run_set_frame`：仍转 `AppSession::set_frame`；等 07/12（Session 面上没有写视图的门）。
- S3 `run_select_bone` / `run_pick` / `run_select_model`：仍转会话动作；等 07/12。
- S4 `run_undo` / `run_redo`：仍转 `session.undo/redo`；等 07/12（还要写文档那一半）。
- S6 `run_discard_candidate_pose` / `run_step_frame`：仍转会话动作；等 07/12。
- S7 `run_timeline`：仍下转读 `session_generation()` 与 `timeline_end()`；等 04。
- S10 `render_device_` / `the_device_was_asked_` / `the_render_device`：两格还在；宿主事实今天没有宿主侧的落点，等 07/09。
- S19 `the_operator_session_` / `playback_runs_`：两格还在（`overlay_on_` 已随视图走掉）；等 07/08。
- S20 `begin` / `finish`：`finish` 仍往 `carried_` 落十五格；等 10（里面那句 `state()` 另等 04）。
- S21 `GizmoRun` / `gizmo_run_json`：一次跑的账仍攒成结构再序列化；等 09。
- O3 `note_what_this_call_did`：仍在 `Session` 上并有读者（`carried_`）；等 10。
- O4 `begin_an_edit_gesture` / `end_an_edit_gesture`：仍在 `Session` 上，口在实现两头开合；等 07/12。
- O11 `OperatorDoor::call`：仍收调用者先借好的 `WritingContext`，口不自己造上下文；等 07/12。
- O12 `run_the_call`：一条实现已到位，但撤销手势那两句还在（同 O4）；等 07/12。
- O14 `AnswerShape` / `OperatorAnswer`：形状对，`State` 那一份仍来自 `session.state()`；等 04。
- O19 `SessionBorrow::borrow`：仍把 assets / poses / ik_graph / active_model / site 抄进借条（本遍多抄了一格 view）；等 07/12。
- O21 `SessionBorrow`：仍持 `digests_` 与一张可选的票；等 07/12。
- O23 `the_session_read`：仍在（`run_timeline` / `run_export_progress` / `run_status` 三处）；等 04/10。
- F3 `run_the_operator_call`：仍读 `last_write_back()` 六格与 `carried_evidence()` 九格；等 10。
- F4 `run_the_script_row`：仍读 `carried_evidence()` 与 `state()`；等 10（`state()` 另等 04）。
- F7 `the_session_of`：仍在，22 行（1 定义 + 1 声明 + 20 处用）；等 07/12。
- F8 `the_session_this_call_reads`：仍在，5 行（1 声明 + 1 定义 + 3 处用：`camera_gizmo`、`time_view`、`playback`）；等 04/07。
- F9 三条答案：显示开关与面板开关本遍已改吃 `const View &`；播放那一条仍读会话（`playing()`），等 08。
- F11 `the_time_view`：仍读 `session.state()`、`the_row_model()`、`selected_key()`、`playing()`；等 04/08。
- F23 `close_the_window_now`：仍收 `AppSession &` 并 `note_quit`；等 10。
- F24 `land_the_refusal` / `note_what_this_call_did`：`land_the_refusal_without_the_session` 已在，但 `note_what_this_call_did` 仍写会话；等 10。
- F25 `run_the_close_window` / `run_the_help` / `run_a_console_scrap`：仍收 `AppSession &`、`note_quit` / `note_help_*` / `note_console` 写会话；等 10。
- F26 `a_gesture_is_in_the_way`：仍收 `AppSession &`，读 `state` 与 `gizmo()` 两处；等 07。
- F27 `run_the_window_key`：仍按 `carried_evidence().generation` 判落地、`note_refusal` / `note_what_this_call_did` 写账；等 10。
- F28 五处（`structure_row` / `time_cell` / `time_key` / `time_frame` / `properties_field`）：同上；等 10。
- F29 `structure_menu`：仍收 `AppSession &`、拒绝与账写会话；等 10。
- F30 `run_the_view_mouse`：仍 `session.navigate_view(...)` 直接写；等 07/12。
- F31 `run_the_gizmo_mouse`：仍直接拿 `session.gizmo()` 与 `note_gizmo_outcome`；等 07/12。
- F32 `run_the_viewport_key`：同上；等 07/12。
- F40 `SessionHost::SessionHost`：仍 `port_->use_the_session(session_)`；等 07。
- F42 `use_the_session` / `use_the_session_lender` / `session_for_cancel`：端口仍存 `AppSession *`；等 07/10。
- F43 `run_the_code_request`：仍 `*session` 开作用域并 `note_console`；等 10。
- F44 `clear_the_running_one_and_the_queue`：仍 `session_for_cancel` 拍会话；等 07。

表已过期（4）：O5（`EditJournal` 已删，`EditDelta` 成了写门的返回值）、O7（`BoneSelection` 已进视图）、O13（`context_copy_at_frame` / `context_copy_with_selection` 已删）、O20（那一行只是指向会话层账本的重复记账）。

本遍落地

- `ReadingContext` 多一格 `const session::View *view`，由 `borrow_session_for_operator` 从 `session.view()` 落；读的那一半因此是 const 编辑数据 + const 视图 + 派生引用（会话那一格按票 07 的裁定留着，它是门，不是数据）。
- `the_display_switches_answer` / `the_panel_switches_answer` 改吃 `const session::View &`；两条读数算子的实现不再下转 `AppSession`（`the_session_this_call_reads` 从 9 行降到 5 行）。
- 行为没有改，所以没有新判据（新编号从 426 起，留给改行为的那一遍）。

四个框的读数

- [ ] 行数 → 0：59 / 38 / 4，不是 0；38 行逐行等谁见上。
- [x] 同一份值：脚本口与控制口同一串调用给出同一份读数（`{"end_frame":40,"frame":5,"instances":1,"physics":true,"view_attached":true}`）；`test_150` 13/13（端口与窗口两条路同码同句）、`test_161` 3/3（菜单勾选态与算子那句话同一格）、`test_394` 16/16（窗口指针路与脚本 `move_view` 的五个数逐格相同）。
- [ ] 不留转发函数 / 别名：`grep -rn 'the_session_of' src/` 22 行、`the_session_this_call_reads` 5 行、`the_session_read` 4 行。
- [ ] 会话只持两份输入：两份输入是 `TimelineSession::edit_` 与 `view_`；`AppSession` 上其余格子见下：`host_`（宿主事实）、`derived_`（宿主持有的派生存储）、`borrow_`（07/12）、`write_back_` 与 `carried_`（10）、`edit_gestures_` 与 `the_gesture_is_ours_`（02 按决定保留，07/12 收）、`profile_choice_` 与 `physics_profile_`（05 的物理档叶 / 这一跑的形状）、`render_device_` 与 `the_device_was_asked_`（07/09）、`export_mutex_` / `export_last_` / `export_jobs_` / `export_hold_taken_`（09 的导出作业）、`last_error_`（09）、`picture_version_` 与 `the_picture_version_is_held_`（10）。

最可能被推翻的一条：`ReadingContext::view` 指向会话自己的 `view_`，不是一个由宿主随调用递进来的视图值。真正“两份输入随调用进来”的写法里，视图该和派生存储一样由调用者交，读的那一半不该从会话里取。这一条留给 07/12 裁定。

第三遍（`mig/c03`，并入 main `1e5a7c79`）：逐行重数得 **已迁 59 / 未迁 38 / 表已过期 4**（上一遍的 44/54/3 复不出来，以逐行为准；101 = 会话层 21 + 算子层 24 + 前端 56）。本遍落地：`ReadingContext` 多一格 `const session::View *view`，显示与面板两条读数改吃 `const View &`，不再下转 `AppSession`。

验收四框现状：**同一份值**已勾（脚本口与控制口同一串调用后读出同一份 `state`；test_150 13/13、test_161 3/3、test_394 16/16）；**行数归零**未到（59/38/4）；**不留转发/别名**未到（`the_session_of` 22 行、`the_session_this_call_reads` 5 行、`the_session_read` 4 行）；**会话只持两份输入**未到（`AppSession` 上还有宿主事实、导出作业、`carried_`、`write_back_` 等，逐条列在票面）。

那 38 行不再挂在本票上等"某一张票落完"，而是按**要动的那一刀**拆成三张：**票 23**（读数不再下转 `AppSession`，7+1 行）、**票 24**（写视图只经 `Session` 上的门、口不自己造上下文，17+1 行）、**票 25**（一次调用的记录替代 `carried_`/`write_back_`，10+2 行）。三张落完之后本票的第 1、3、4 框自然归零，届时再结本票。

