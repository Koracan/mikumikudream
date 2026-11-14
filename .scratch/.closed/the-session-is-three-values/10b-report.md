# 10b 报告：status 删掉（39 条与画布停在这里，理由在第三节）

分支 `stageii/10b-the-interface-layer-moves`，基线 `9ae1cdae`。一个提交 + 这份报告：

| 提交 | 内容 |
| --- | --- |
| `c5bd9d01` | `status` 删掉；界面层的状态行改读它自己收到的上一条答案（产品 73 → 72） |

**这张票没有做完：39 条界面算子改指新层、`render_frame` 的无窗口画布两项都没交。** 停下来的理由逐条写在第三节，不是"没时间"，是这两件事都要求把界面层手上那份会话从 `AppSession` 换成 `session::Session`，而那条路的每一段都落在本票之外（且与票面的硬约束直接冲突）。第四节给出我建议的拆法。

## 一、交了什么

`status` 是一条只答宿主那格"上一句判词"的读数：它的答案就是 `finish()` 写进 `AppVerdict` 的两格（`status` 与 `message`）。而每一条调用的答案自己已经带着这两格（`OperatorResult::record` 是那一次调用的 `AppOutcome`），窗口又是口上的监听者（`MainWindow::note_the_call`），于是那一格不需要一条算子，也不需要 `AppVerdict` 的读者。

- `src/operators/reading_operators.cpp`：`run_status` 与它那一行注册删掉（-22 行）。
- `src/operators/operator_call.h`：答案类型里 status 那一格跟着删掉 —— `AnswerShape::Status`、`of_status`、`status()`、`status_` 成员，其余九个工厂各少一格 `nullptr`（-27 / +20，行数 241 → 234）。
- `src/session/app_session.h`：`AppStatus` 与 `AppSession::the_last_verdict()` 删掉（它们的唯一读者就是那一条读数）。`AppVerdict` 那一格本身留着：写它的是 `finish()`，读它的是宿主那一侧，随宿主面在 10c 搬走。
- `src/session/reading_json.{h,cpp}`：`status_json` 删掉。
- `src/gui`：`kStatusReadingName` 删掉；`MainWindow` 记下它收到的最后一条答案的 `status` 与 `message`（两格，`the_last_answer_status_` / `the_last_answer_message_`，在 `note_the_call` 里从 `answer.record` 取），状态行读这两格。

总数：10 个文件，+38 / -81（净 -43）。

## 二、六条读数

| # | 命令 | 读数 |
| --- | --- | --- |
| 1 | `./build/mmdm.exe --api-json` | **72 条**（基线 73）；缺席的只有 `status`；其余 **71 条的整条 JSON 逐字相同**（名字、摘要、visible、writes、params 都比了 —— 比票面要求的"名字、参数、写面"更严）。比对方法：基线那一份留在 `build/tmp/probe/cli.json`，改后那一份 `cli_final.json`，按名字取对象、`json.dumps(sort_keys=True)` 逐条比 |
| 2 | `mmdm_gui.exe --api-json` | **111 条 = 72 + 39**（基线 112 = 73 + 39）。"39 条"的定义照票面：gui 的表减 cli 的表，集合差为 39；这 39 条**逐条仍在且整条 JSON 逐字相同**（`['ask_choice','ask_path','beat_viewport','camera_gizmo','capability_table','close_window','console','display_switches','divider','gizmo_mouse','help_about','help_usage','keymap','panel_switches','pixel_of','play','playback','properties_field','refresh_widgets','screenshot','set_language','structure_display','structure_key','structure_menu','structure_row','structure_view','time_cell','time_display','time_frame','time_key','time_view','trigger_action','view_mouse','viewport_key','viewport_ledger','widgets','window','window_focus','window_key']`） |
| 3 | 命令行真跑 | `./build/mmdm.exe python build/tmp/probe/run.py`（脚本里 `open_session(start=0,end=30)` → `add_model(path=assets/fixtures/chain-hang.pmx)` → `set_frame(frame=15)` → `render_frame(output=build/tmp/probe/frame.png)`）：四步全 `ok`，盘上 `build/tmp/probe/frame.png` **3,073,098 bytes**（1280×800，无窗口那一跑的画布）。`status` 那一侧：`mmdm.invoke_operator("status")` → `[FAIL] unknown operator: status` |
| 3 | 界面层真跑 | 这台机器有桌面会话但窗口程序只能在离屏平台上跑（`QT_QPA_PLATFORM` 空着时它自己落 `offscreen`，见 `gui/platform_plugin.cpp`）。三次真跑：<br>`mmdm_gui.exe --self-test` → `[OK] gui self-test: Qt build 6.11.2 / runtime 6.11.2, platform=offscreen, window=320x200, label(visible=1)=302x182, top-level widgets=1`<br>`mmdm_gui.exe --smoke-test` → `[OK] gui smoke: ... window=1338x800, key widgets=18/18 (size + visibility checked on 11 of them), menus=文件,编辑,视图,帮助, top-level widgets=6`<br>`mmdm_gui.exe python --script ... --model assets/fixtures/chain-hang.pmx --start 0 --end 30` → 真窗口里跑脚本：`[STEP] window op 0 state ok=1 status=ok`、`[STEP] window op 1 set_frame frame=7 ok=1 status=ok`（`state=...frame=7...`）、`[STATUS] window op 1 ... statusbar=session:undo_depth=1 undo_cursor=1 physics=on preview=export candidate_poses=0`；第三条 `status` 得 `[STEP] window op 2 status ok=0 status=refused ... message=unknown operator: status`；另跑一条被拒的 `set_frame(99)` 拿到 `statusbar=failed: set_frame(99) was refused:[FAIL] timeline: frame 99 is not in [start, end] = [0, 30] ...`，说明状态行两句话都还在（成功那一句读的是"会话现在是什么样"，失败那一句读的是这一条答案自己的话） |
| 4 | `./build/shadow_tree_runs.exe` | `instrument done steps=442 failures=0`，逐字不变（改前改后各跑一次，两次同一行） |
| 5 | `mise run test --tier fast --no-build -j 4` | `counts: cases=134 passed=134 failed=0 errored=0 skipped=0 unknown=0 => green`，exit 0，`@c5bd9d01` |
| 6 | `mise run test --tier full --no-build -j 6`（先 `mise run portable-build`） | `counts: cases=196 passed=196 failed=0 errored=0 skipped=0 unknown=0 => green`，exit 0，`dirty=no`、`stale=no`、`exe-sha256=c5a9e6c5…`；结果文件 `build/test-results/20261113T000141Z-full-j6.txt` |

## 三、没交的两件事，为什么

### 3.1 39 条改指新层：缺的不是签名，是界面层手上那份会话

39 条的签名换成"三份值 + 这一次的参数"是机械的。卡住的是**实现体拿三份值之后干不成它们今天干的事**，而票面禁止把它们干的事留成第二个来源。

要把 39 条注册进新算子层，就得用新那扇口：`operators::OperatorDoor::call(name, params, session::Session &the_session, out)`。也就是说**界面层必须自己持有一份 `session::Session`**。今天界面层手上是 `AppSession`（`src/session/app_session.h`，759 行），三份值只是它里面的一格（`TimelineSession`）。两条出路都不在票面允许的范围里：

1. **界面层再持一份 `session::Session`**，每次调用前后与 `AppSession` 对齐 —— 这是票面点名禁止的"为过渡造第二套宿主 / 临时打包结构"。而且它连语义都对不上（见 3.1.2）。
2. **界面层改持新宿主**（`host_next/session_host.h` 的 `SessionHost`），`AppSession` 离开界面层 —— 那么 `AppSession` 今天替界面层做的那几件事必须先有新家，而它们都还没有：

#### 3.1.1 视口装配没有新家（`beat_viewport`、`camera_gizmo`、`pixel_of` 这一族）

`beat_viewport` 是 39 条里的一条，它"走一拍、装配、把那一批交给控件"。装配的实现在旧层：`AppSession::assemble_the_view`（`app_session_view.cpp`）+`session/viewport_scene.{h,cpp}`（348 + 1,153 行）+`session/derived_store`（228 + 359 行）+`session/app_picture.h`。新层的派生存储（`operators_next/derived_store.h`，647 行）**没有装配那一格**：它的槽是 profile / timeline_end / row_model / rig / world / gesture / graphs / product_evidence，产物里没有一批顶点。`operators_next/reading_text.h` 自己写着这一格归谁："Which batch the widget holds and whether that batch is this version are the interface layer's own cells: this reading answers no batch."

于是"界面层持有装配"这句话今天由 `AppSession` 兑现；把它从 `AppSession` 里搬出来是另一张 09x 的票，票面（与 11 的清单）都没有它。

#### 3.1.2 写编辑数据要一笔 `EditDelta`，新层的落地交不出它

三条写"编辑数据 + 视图"的算子（`gizmo_mouse`、`properties_field`、`viewport_key`，写面 `{document, view}`，票面锁死）今天经旧宿主的落地点写：`LandTheEdit::take_the_edit(EditData edit, const EditDelta &delta)`（`core/__TO_REMOVE_operator_call.h`）。新层的落地是 `session::land(Session onto, Written)`：它只搬值，没有 delta 那一格。所以

- 走新口：答案写编辑数据 → 落地点是 `session::Session`，没有 delta 可记，旧会话那一侧的账就断在半路；
- 走旧宿主：答案声明它写 document+view，可实际写发生在宿主那一侧，答案交回去的是调用前的那一份 —— 落地会把刚写下的值覆盖掉（或者答案只能撒谎说它写了）。

这两件事都不是"多写几行"，是"编辑史与落地点那一套要连值一起搬到新层"（票 08/13 的地界）。

#### 3.1.3 界面层其余的行为依赖：23 个文件、8,750 行、约五十个方法调用点

`grep -rl 'AppSession\|app_session' src/gui/*.{h,cpp}` = **23 个文件 / 8,750 行**；它们调的旧会话方法（去重计数）：`note_refusal` 21、`playing` 4、`timeline_session` 3、`note_what_this_call_did` 3、`gizmo` 3、`the_playback_walks_a_beat` 2、`selected_key` 2、`note_the_playback` 2、`note_gizmo_outcome` 2、`display_options` 2、`assemble_the_view`、`the_picture_in_hand`、`the_picture_is_the_one_in_hand`、`note_help_usage/about`、`note_console`、`note_quit`、`note_playback`、`the_world_goes_on_one_beat` 各 1。票面点名的三条新接缝（读一个函数 / 跑行两个函数 / 写经宿主）今天**都落在旧宿主上**，而旧宿主唯一的会话就是 `AppSession` —— 这不是"改走接缝"能解决的，接缝的那一头还没有新会话。

#### 3.1.4 结论

39 条改指新层的前置是"界面层在新宿主上跑起来"，而那一件事包含：视口装配与它的派生存储、编辑史与落地点（带 delta）、判词/状态、手柄会话的现场、属性面板的写回、控制台与退出流程、Python 宿主的绑定。这不是"一族改不完"，是**界面层整层搬家**，量级与 09 那几张票同级（旧层被界面层依赖的那一片今天仍有 7,584 行：`app_session*` + `gizmo_session*` + `viewport_scene.*` + `derived_store.*` + `app_picture.h`）。

票面允许我停下来点名，于是我停在这里，而不是把签名换了、把那三份值当装饰、把写面留成谎。

### 3.2 `render_frame` 的无窗口画布

这条我也没有动，三个理由：

1. **判据在 10b 行使不了**。票面写的判据是"命令行跑 `render_frame` 不按名拒绝"。`mmdm.exe` 今天把 `render_frame` 解析到旧层那一条（`src/render/render_frame_session_operator.cpp`），它读的是借条上的 `ctx.viewport`，无窗口那一跑由 `SessionHost::the_canvas_is(1280, 800)` 填上 —— 实测就是上面那条 3,073,098 bytes 的 PNG，今天就不按名拒绝。让**新层**那一条（`operators_next/picture.cpp`，读 `view.gesture().site`）从命令行够得到，是 10c 的事。
2. **"同一格"要求两个前端一起改**。把画布落进 `view.gesture().site` 意味着窗口那一侧也必须把它控件的那一对像素写进同一格（今天窗口的像素对由 `HostView::the_viewport_site()` 现答，借条上 `ReadingContext::viewport` 是它的读者）。只改命令行那一侧，那一格就有两个家 —— 正是本票要消掉的东西。
3. **它会改画面身份**。手势那一格在 `View::picture_key` 里（`session_next/view.cpp`），画布进视图就进 picture_key；每次改尺寸/开跑都会换一份"画面是哪一版"。这是产品面的决定（谁该让画面版本动），不该在自己都验证不了的票里顺手改。

## 四、建议怎么拆

| 票 | 内容 |
| --- | --- |
| 10b（本票，收） | `status` 删掉 + 状态行改读自己的答案 —— 已交，读数见第二节 |
| 10b1 | 视口装配与它那份派生存储搬进新层（`viewport_scene`、`AppSession::assemble_the_view`、装配那一槽进 `operators_next/derived_store`），`beat_viewport`/`camera_gizmo`/`pixel_of` 才有新家 |
| 10b2 | 编辑史与落地点连 delta 一起搬（或让 `session::land` 带 delta 那一格），三条"写编辑数据 + 视图"的界面算子才写得成 |
| 10b3 | 界面层改持新宿主：`AppSession` 从 `src/gui` 退场（23 个文件 / 8,750 行的调用点换到接缝上） |
| 10b4 | 39 条换签名、注册进新算子层、`interface_layer_operators()` 的声明搬进 `src/operators_next/`（命令行仍空表）；此后第二节第 2 条那份表由新表拼出来 |
| 10c | 命令行与控制端口搬过去；`render_frame` 的画布落进 `view.gesture().site` 与它一起做（两个前端同时改，判据在那里才行使得了） |

如果用户/技负责认为顺序该是"先 39 再装配"，那 39 里 `beat_viewport`、`camera_gizmo`、`pixel_of`、`gizmo_mouse`、`view_mouse`、`viewport_key`、`properties_field`、`play`、`close_window`、`console`、`help_usage`、`help_about` 这 12 条必须留在旧层或整条搬走别的形状 —— 请先裁决，我再动。

## 五、卫生

- 触过的 10 个文件都在 1500 行以内（最大 `app_session.h` 751，改前 759）。
- `mise run lint` exit 0；`clang-format --dry-run --Werror` 对这 10 个文件 0 处。
- 构建 warning：整份 `build/tmp/probe/build.log` 只有 1 条，是本仓既有的 `src/core/persistent_key_map.h:91`；新改的行 0 条。
- 新增注释 2 条：`shell.h` 那两格成员的一句（它们为什么在窗口上），`the_catch_up_seam.cpp` 的 `note_the_call` 里那一句（状态行读的就是这一份）。都只说"为什么在这里"，没有票号、没有文档指针。
- 没有为迁移留兼容口：`status` 那一格的所有读者、写者与它的载荷类型一起删掉（`AppStatus` / `status_json` / `of_status` / `status()` / `AnswerShape::Status` / `the_last_verdict()`），没有别名、没有转发、没有"留一条旧签名并存"。
- 旧层没有长大：`src/operators` 与 `src/session` 一共净 -56（-22 / -7 / -8 / -9，剩下的是 include 与注释以外的空行），没有一行是新增的能力。
