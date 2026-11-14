# 24: 算子写视图只经 Session 上的门，口不自己造上下文

**What to build:** 参写视图的算子（帧、选择、候选、撤销、播放、指针与按键那几族）只经 `Session` 上那一道写视图的门落到 `take_the_view`，不许再经 `SessionRows` 这样的 `friend` 直接调会话；口也不再自己造上下文（`SessionBorrow::borrow` 那一处），上下文由宿主在借出时落一次。

**Blocked by:** 03

**Status:** open

- [ ] 票 03 表里这 17 行归零：S2 `run_set_frame`、S3 `run_select_bone/run_pick/run_select_model`、S4 `run_undo/run_redo`、S6 `run_discard_candidate_pose/run_step_frame`、S19 `the_operator_session_/playback_runs_`、O4 `begin/end_an_edit_gesture`、O11 `OperatorDoor::call`、O12 `run_the_call`、O19 `SessionBorrow::borrow`、O21 `SessionBorrow`、F7 `the_session_of`（22 行）、F26 `a_gesture_is_in_the_way`、F30 `run_the_view_mouse`、F31 `run_the_gizmo_mouse`、F32 `run_the_viewport_key`、F40 `SessionHost::SessionHost`、F44 `clear_the_running_one_and_the_queue`；另加 F42 的 `use_the_session/use_the_session_lender/session_for_cancel`
- [x] 原第二点作废（见 Comments 的裁定）：只读算子拿 `const AppSession &` 是合理的，`const_cast` 才是要禁的那一句
- [ ] 可写那一半直接拿 `AppSession &`（借条构造时就是它），于是 `src/` 里那 6 处非 const 的 `static_cast<AppSession &>` 全部删掉
- [ ] `const_cast` 在 `src/` 里只剩白名单：Python C API 两处、Bullet 两处、Qt `sendEvent` 一处、`argv` 的 `c_str()` 一处；我们自己的 `the_panel_cell` 与 `view.cpp` 那处要改掉，判据扫全树
- [ ] 借出一次上下文不分配：今天 `read.assets = model_assets_of(...)` 每次调用筑一个 `std::vector<const ModelAsset *>`（按值返回，必分配）；改由派生存储按编辑数据身份加资产身份作答，借条只持一个视图
- [ ] 判据：拖动/播放/撤销的行为与今天逐条相同（192/197/278/413 原样绿），且 `the_session_of` 归零

## Comments

来源：票 03 第三遍，17+1 行。这一票同时收掉票 07 留下的两框（类型级拒绝的洞与 6 处 `static_cast<AppSession &>`）。

### 第一遍 24a（`mig/c24`，开工 main `589a060c`，收尾 rebase 到 `dd71ac22`）

只落不受票 23/25 阻碍的那一组；第 1–3 框与 24b 的判据不勾。三处落地：

- O19/O21：`SessionBorrow` 在宿主借出时把借条构造一次（`src/session/session_borrow.cpp:24`），不再持 `std::optional<WritingContext>`、不再每次调用 `emplace`；每次调用只落这一次的现场（前台名、像素对、手势）与两份输入的指针（`:30`）。摘要那一个成员还在（`AppSessionDigests digests_`）：它是 `DigestSources` 六格虚函数那一行，等 04/09。
- F40/F42/F44：宿主不再把会话交给端口（`src/control/host.cpp:17-22`）；`ControlPort` 不再存 `AppSession *` 与 `session_for_cancel`，只存借条源（`src/control/control_port_internal.h:416`）；取消走 `cancel_export` 的一条按名调用（`src/control/control_port_dispatch.cpp:56-65`）。为了让一个不持会话的前端也能开一段脚本作用域，`OperatorDoor::ScriptScope` 改成只收借条源（`src/operators/registry.h:439-445`、`registry.cpp:573-575`），`OperatorScopeReport` 的 `session_generation_before/after` 两格随之删除（本来没有读者；`OperatorCallEvent` 的两格不动）。`tests/test_384_every_call_reaches_the_door.cpp:305` 跟着改一处：那一段作用域不再收会话。
- 控制端口的 `note_console` 那一次写删除了（原 `src/control/control_port_dispatch.cpp:184`）：端口不再有会话可写。这是 F43 的目标形状；行为上 `run_script` 之后 `status` 那一格不再带 "python console" 那行判词，快档 1485 条没有一条读它。改这一格要在票 10/25 的账上记一笔。

读数（收尾 rebase 到 `dd71ac22` 之后重跑）：build 绿；快档 1485 passed / 0 skipped（`20261110T055533Z-fast-j8`；上一跑有一条 `test_197` 的 typing 相位在 8 路并行下判红，单跑该模块 7/7、整档重跑全绿，判词是「打字那一拍没装配」的拍钟竞态，不是这一票的行）；自检 402 passed / 0 skipped（`20261110T060314Z-self-test-j8`）；`mise run lint` 绿；`--api-json` 两跑仍是 111（窗口程序）/ 71（命令行）。

### 17+1 行逐行：落点与还差什么

行号是收尾时的树。等 25 = 一次调用的记录替代 `carried_`/`write_back_` 与 `the_answer(AppSession&, AppOutcome)` 那条答案路；等 12 = 写算子成为纯函数、写文档/手柄/撤销史的门；等 23 = 读数由 `EditData + View + DerivedStore` 三者算出；等 24b = 本票第二半：`Session::take_the_view` 那道门与 `ReadingContext` 去掉会话。

| 行 | 今天的落点 | 还差什么 |
| --- | --- | --- |
| S2 `run_set_frame` | `src/session/session_rows.cpp:673` 转 `AppSession::set_frame`（`app_session_edit.cpp:39`），答案 `:679` 读 `the_answer(AppSession&, AppOutcome)` | 24b 的视图门；25 的答案记录 |
| S3 `run_select_bone` / `run_pick` / `run_select_model` | `session_rows.cpp:682`、`:694`、`:704`；三条都进 `GizmoSession`（选择 / 拾取），答案同上 | 12（选择与拾取成为写视图的值）；24b；25 |
| S4 `run_undo` / `run_redo` | `session_rows.cpp:801`、`:805` 转 `AppSession::undo/redo`（`app_session_edit.cpp:314`），撤销栈在会话里 | 12（撤销历史随调用进来）；24b（视图那一半）；25 |
| S6 `run_discard_candidate_pose` / `run_step_frame` | `session_rows.cpp:835`、`:972`；候选清理在 `app_session_edit.cpp:576`，走帧在 `:54`（夹到 `timeline_end()`） | 24b（候选是视图的一格）；23（末尾是派生值）；25 |
| S19 `the_operator_session_` / `playback_runs_` | `src/session/gizmo_session.h:285-286`、`:346`、`:504`、`:507`；`playback_runs_` 的读者在 `gizmo_session_ops.cpp:152` | 08（播放那一格成为值）；12（算子会话面） |
| O4 `begin/end_an_edit_gesture` | `src/operators/interaction_context.h:93-94`；口在 `registry.cpp:655/660/664` 开合；实现在 `app_session.cpp:751/765` | 12（写门自己记 delta，一次调用一条撤销项，不必由口开合手势） |
| O11 `OperatorDoor::call` | `registry.cpp:671` 收调用者先借好的 `WritingContext&`；口不造上下文 | 25（口按名字从借条源落上下文，要等记录的形状定下来）。票 03 的 O11 目标与本票"口不自己造上下文"是同一件事的两种说法，今天落的是后者 |
| O12 `run_the_call` | `registry.cpp:633`；实现已一条，撤销手势那两句在 `:655-666` | 12 |
| O19 `SessionBorrow::borrow` | `session_borrow.cpp:30` | 落 |
| O21 `SessionBorrow` | `session_borrow.h:19-40`；可选票已删 | 04/09（`digests_` 那一格） |
| F7 `the_session_of` | 22 行：定义 `src/gui/interface_reading_operators.cpp:35`；6（action）+ 10（input）+ 2（executor）+ 1（声明）+ 定义 1 + 内部 2 | 25（答案记录）；12（help/console/close/play/gizmo 那些写）；24b |
| F26 `a_gesture_is_in_the_way` | `src/gui/interface_action_operators.cpp:101`，读 `state().gesture_bones/morphs` 与 `gizmo().dragging` | 23（候选已在视图里，读者仍从会话取）；25 |
| F30 `run_the_view_mouse` | `src/gui/interface_viewport_input_operators.cpp:310`，转 `AppSession::navigate_view`（`app_session_view.cpp:396`）与 `note_refusal` | 12（导航手势成为写视图的值）；25 |
| F31 `run_the_gizmo_mouse` | `interface_viewport_input_operators.cpp:357`，直接拿 `session.gizmo()` 与 `note_gizmo_outcome` | 12（press/move/release 的现场与状态）；25 |
| F32 `run_the_viewport_key` | `interface_viewport_input_operators.cpp:422`，同上另加 `run_named_action` | 12；25 |
| F40 `SessionHost::SessionHost` | `host.cpp:17-22` 只把借条源交给端口 | 落 |
| F42 `use_the_session` / `use_the_session_lender` / `session_for_cancel` | `use_the_session` 与 `session_for_cancel` 已删；`use_the_session_lender` 留着（`control_port.h:27`） | 按"端口只认识口与那一份借条源"这一读法落；要把借条源也拿掉，得先有 25 的记录 |
| F44 `clear_the_running_one_and_the_queue` | `control_port_dispatch.cpp:40`，取消是 `cancel_export` 的一次按名调用（`:56-65`） | 落；线程那一条见下 |

### 锁死关系（按要动的那一刀分组）

- 等 25（一次调用的记录）：S2、S3、S4、S6、F7、F26、F30、F31、F32、O11。这十行的答案都由 `session_rows.cpp:32` 的 `the_answer(AppSession&, AppOutcome)` 或 GUI 的 `the_answer_of_the_inner_command(AppOutcome)` 拼 `data_json`；`AppOutcome` 是 `AppSession` 的私有动作返回值，没有它这十行拿不到 `AppSession`。
- 等 12（写算子成为纯函数；写文档 / 手柄 / 撤销史的门）：S3、S4、S6、S19、O4、O12、F30、F31、F32、O11。`take_the_edit` 只收 delta，写文档、写撤销史、开手柄拖拽都还没有门；`begin/end_an_edit_gesture` 是撤销项分组的唯一处。
- 等 23（读数由值算出）：S6（`timeline_end()`）、F26（`state` 的候选两格），以及 24b 本身：`ReadingContext` 的 11 处会话读者（`session_rows.cpp:518`、`:534`；`reading_operators.cpp:18`、`:61`、`:87`；`derived_store_operator.cpp:26`；`row_model_operator.cpp:23`；`render/render_frame_session_operator.cpp:38`；`gui/interface_reading_operators.cpp:40` 及其三处用）都还没有值可读。
- 等 08：S19（播放那一格）。等 04/09：O21 的 `digests_`。
- 等 24b（本票第二半）：上表 17 行的最终形状都要求它；它自己等 23（把 11 处会话读者变成值）与 25（答案不再要 `AppSession`）。

### 编译期判据的读数（还不是判据）

三个探针在 `build/c24_probe/{direct,const_cast,two_step}.cpp`（不进仓库），用 `build/compile_commands.json` 里 `interface_reading_operators.cpp` 那一份 flags 加 `-fsyntax-only` 编：

- 直写 `read.session.take_the_edit(...)`：rc=1
  ```
  error: 'this' argument to member function 'take_the_edit' has type 'const Session', but function is not marked const
  ```
- `const_cast<mmdm::session::AppSession &>(read.session)`：rc=1
  ```
  error: const_cast from 'const Session' to 'mmdm::session::AppSession &' is not allowed
  ```
- 两步 `static_cast<mmdm::session::AppSession &>(const_cast<mmdm::Session &>(read.session))`：rc=0（今天编得过，洞还在）

第三种今天编得过，因为 `ReadingContext` 还带 `const Session &`（`src/operators/interaction_context.h:106-109`）而 `AppSession` 派生自 `Session`。它关死要等 24b 把那一格删掉；删掉之后三种都编不过，判据在 24b 立。

### 验收读数

- `grep -rn "the_session_of|const_cast<AppSession|static_cast<AppSession &>(const_cast" src/`：22 行（全是 `the_session_of`；后两条 0）。另：非 const 的 `static_cast<AppSession &>` 6 处（`derived_store_operator.cpp:49`、`reading_operators.cpp:61`、`:87`、`session_open_operator.cpp:69`、`:75`、`session_operator_list.cpp:49`）——票 07 的两个框因此仍不能勾，它们等 12/23/25。
- `--api-json`：窗口程序 111 / 命令行 71，与今天相同。

### 最可能被推翻的一条

F44：取消在控制端口的 wire 线程上直接进口（`OperatorDoor::instance().call("cancel_export", …)`），而口的作用域、深度与借条源都不是线程安全的。今天的 `test_383` 绿，是因为宿主线程卡在 Python 里、不在口里；如果一次 kill 落在宿主线程正跑另一条算子时，两层作用域会同时改 `depth_`/`surfaces_`。要么这条取消走一张端口到宿主线程的队列（宿主线程下一拍取走），要么等 12 给一个线程安全的取消门。

## Comments（领队裁定，推翻本票原来的第二点）

原来的第二点要求读上下文里没有会话、两步 `static_cast<AppSession &>(const_cast<Session &>(...)` 编不过。这条被推翻，理由是它把墙修在了错的地方：

1. `const_cast` 拦不拦得住，与上下文里有没有会话无关。今天拦住它的只有 `const` 这一层，而 `const_cast` 本来就是用来翻这一层的。拿能不能翻回去反推该不该给算子读会话，是把纪律问题当成类型问题。
2. 只读算子要读的东西绝大部分就在会话上（状态快照、末尾帧、导出作业、gizmo 驻留态、手柄与属性）。为了不给会话而一格一格搬进上下文是本末倒置：上下文该有的只有会话答不出的那几格（这一次调用的现场、手势、指挥名、恢复记录）。
3. 正确的规矩是一句话：`src/` 里不许出现 `const_cast`，白名单只有跨出去的那几处（Python C API、Bullet、Qt `sendEvent`、`argv` 的 `c_str()`）。这条能扫、能红、能长期守着；而上下文里没有会话既拦不住 `const_cast`，还让每次调用多搬东西。

于是 24b 改成三项，且都能量：

- `ReadingContext` 持 `const AppSession &`，其余只留这一次调用自己的事实；
- 可写那一半持 `AppSession &`（不是 `Session &`），6 处下转随之消失；
- 借出一次上下文零分配：今天 `read.assets = model_assets_of(...)` 每次调用筑一个向量（按值返回必分配），改由派生存储按编辑数据身份加资产身份作答，借条只持视图。

票 07 那两框、票 03 第三遍那条最可能被推翻的口径一并作废：编辑顺手挪游标那类约束与读上下文不带会话不是同一件事，别混着用。
