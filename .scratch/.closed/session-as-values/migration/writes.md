# 算子的可写面：迁移账本

这份表是票 06 的账本，也是票 07 的分组依据：注册表里每一条算子占一行，写清它今天带哪一半、新的可写面是几份、这一面在哪一批落地，以及上下文从哪一处进到实现里。

行取自产品自己，不手抄。注册表在这一棵树上报两个数：有窗口那一跑 111 条（`build/mmdm_gui.exe --api-json`），无窗口那一跑 71 条（`build/mmdm.exe --api-json`）；111 是 71 的父集。这一版这一行比 06 写这一份账时的 110 / 69 多了两行（17 那一票装进来的 `derived_store` 与 `derived_store_budget`），少了一行（10 删掉的 `flush`），并把 `beat` 换成它在 08 落地后的名字 `beat_viewport`：三处都记在文末。

差的 41 条全在界面层：`src/cli/interface_layer_operators.cpp:5` 交空表，那 41 个名字在无窗口那一跑里根本不存在。本表按 111 行写，并在那 40 行的名字后标一个 `†`。一条算子的可写面在两个宿主上相同（它写的是编辑数据与视图，不是屏幕），不同的是谁调它：带 `†` 的行只在有窗口那一跑里说得通，迁移与判据都按这个分辨。三个数（111 行、两条注册表的 71 与 111、40 个 `†`）各有文末一条命令核。

## 这一行的四格

- 今天带哪一半。`读上下文` = 实现收 `ReadingContext &`（`src/operators/registry.h:304 set_reads`）；`借条` = 实现收 `InteractionContext &`（`registry.h:307 set_does`），借条上只多一格 `writable_session`（`src/operators/interaction_context.h:131`）。今天这两半收到的是同一张借条的同一批字段（`src/session/session_borrow.cpp:11` 那一句注），`readonly`（`registry.h:311`）只决定实现收哪种签名，于是它说不清「写游标算不算写」。
- 新可写面。只取五值：`{}` 空集（两份输入一个字节不写）、`{view}` 只写视图、`{document}` 写编辑数据、`{document, view}` 一次调用两样都写、`删除`（这一条不再存在）。这一格说的只是「能不能写、写哪一份」，与它写不写文件、写不写窗口无关。
- 归属批次。02 两份输入与写门、撤销史、存盘点；03 算子层与前端；04 派生键与作用域收尾；05 世界成为资源；07 声明那一格换成 writes；08 实时预览拍化；09 渲染帧与诊断；10 删旧路。
- 上下文调用点。这一次调用的上下文进到实现里的那一处。会话声明行给两个位置（声明那一行、实现那一个函数）；界面层与别的模块给装它的那一次工厂调用。同一个工厂装的一批，只写工厂那一处。

分组按它读写的输入分，不按它住在哪个文件：读写同一份编辑数据、同一份视图、同一份派生存取的算子住在一组；住同一个文件却读写不同输入的算子分开记。

界面上那 41 条今天都从这五个工厂进来，读上下文与借条由工厂选：`make_the_windows_own_operator`（`src/gui/interface_layer_operators.cpp:290`，读上下文）、`make_a_window_operator`（`:334`，借条）、`make_a_window_reading`（`:343`，读上下文）、`make_the_reading`（`src/gui/interface_reading_operators.cpp:779`，读上下文）、`make_the_writing_reading`（`:789`，借条）。

## 本表不收什么

- 不收「等下一轮再收」。每一行都有批次；「还没轮到」不是一种面，是一条没写完的行。
- 不收按文件分的组。`src/gui/interface_input_operators.cpp` 里十六个入口，落点是视图、编辑数据与窗口三处，于是它们住在三组里。
- 不收把借条当可写面。借条是今天实现的签名，不是它写什么：`pixel_of`（`interface_reading_operators.cpp:819`）带着借条却只读一个像素，`structure_key`（`interface_input_operators.cpp:893`）带着读上下文却只把一次按键交给控件，一个字节都不写。
- 不收「写文件」当写输入。出口那五条读输入、写外部字节，可写面是 `{}`。
- 不收「写窗口」当写视图。面板、栏宽、焦点、语言属于窗口（宿主的事实），不因为宿主是会话就占视图一格。
- 不收「都没有」那一格当作一条真行。注册表拒绝一条没有实现的名字（`src/registration/registration.cpp:29`），今天没有一行落在那里；`log`（`src/session/session_decls.cpp:53`）因为 `face_note` 非空而不装成算子，于是它不在注册表里，也不在本表里。
- 沿用第一份账本不收的五种中间形态：镜像、临时 accessor、`using` 别名、转发函数、写完再重算哈希。它们在行上表现为「一次调用写两次同一格」，本表没有这样一行。

## 一、读输入、一份都不写

### G1 编辑数据与视图的读数（空集，07）

读的是同一份 `EditData`、同一份视图与派生存取；写一份都不写。

| 算子 | 今天带哪一半 | 新可写面 | 归属批次 | 上下文调用点 |
| --- | --- | --- | --- | --- |
| appearance | 读上下文 | {} | 07 | `src/session/session_decls.cpp:74` / `src/session/session_rows.cpp:92` |
| camera_gizmo † | 读上下文 | {} | 07 | `src/gui/interface_reading_operators.cpp:825` |
| content_digest | 读上下文 | {} | 07 | `src/session/content_digest_operator.cpp:173` |
| controller_value | 读上下文 | {} | 07 | `src/session/session_decls.cpp:134` / `src/session/session_rows.cpp:157` |
| digest | 读上下文 | {} | 07 | `src/session/session_decls.cpp:95` / `src/session/session_rows.cpp:129` |
| display_switches † | 读上下文 | {} | 07 | `src/gui/interface_reading_operators.cpp:891` |
| evidence | 读上下文 | {} | 07 | `src/session/session_decls.cpp:61` / `src/session/session_rows.cpp:85` |
| handles | 读上下文 | {} | 07 | `src/session/reading_operators.cpp:152` |
| ik_graph | 读上下文 | {} | 07 | `src/session/session_decls.cpp:123` / `src/session/session_rows.cpp:143` |
| model_usage | 读上下文 | {} | 07 | `src/session/session_decls.cpp:84` / `src/session/session_rows.cpp:107` |
| panel_switches † | 读上下文 | {} | 07 | `src/gui/interface_reading_operators.cpp:896` |
| pixel_of † | 借条 | {} | 07 | `src/gui/interface_reading_operators.cpp:819` |
| playback † | 读上下文 | {} | 07 | `src/gui/interface_reading_operators.cpp:900` |
| properties | 读上下文 | {} | 07 | `src/session/reading_operators.cpp:161` |
| row_model | 读上下文 | {} | 07 | `src/session/row_model_operator.cpp:59` |
| state | 读上下文 | {} | 07 | `src/session/session_decls.cpp:44` / `src/session/session_rows.cpp:69` |
| timeline | 读上下文 | {} | 07 | `src/session/reading_operators.cpp:138` |

17 行。`pixel_of` 是这一组里唯一带借条的：它读画面上的一个像素，投影那一步推一次世界，于是它今天必须拿写那一半（`pixel_of` 的声明改成空集是 07，投影改吃一次姿态查询是 09）。

### G2 一次跑的诊断账（空集，09）

读的是宿主与窗口自己的账：导出了几帧、世界重建了几次、控件比会话旧不旧；写一份都不写。

| 算子 | 今天带哪一半 | 新可写面 | 归属批次 | 上下文调用点 |
| --- | --- | --- | --- | --- |
| cancel_export | 借条 | {} | 09 | `src/session/session_decls.cpp:795` / `src/session/session_rows.cpp:691` |
| capability_table † | 读上下文 | {} | 09 | `src/gui/interface_reading_operators.cpp:879` |
| export_progress | 读上下文 | {} | 09 | `src/session/reading_operators.cpp:144` |
| keymap † | 读上下文 | {} | 09 | `src/gui/interface_reading_operators.cpp:886` |
| phases | 读上下文 | {} | 09 | `src/session/phases_operator.cpp:14` |
| status | 读上下文 | {} | 09 | `src/session/reading_operators.cpp:167` |
| structure_view † | 读上下文 | {} | 09 | `src/gui/interface_reading_operators.cpp:872` |
| time_view † | 读上下文 | {} | 09 | `src/gui/interface_reading_operators.cpp:865` |
| viewport_ledger † | 读上下文 | {} | 09 | `src/gui/interface_reading_operators.cpp:831` |
| widgets † | 读上下文 | {} | 09 | `src/gui/interface_reading_operators.cpp:839` |
| world_diagnostics | 读上下文 | {} | 09 | `src/session/world_diagnostics_operator.cpp:26` |
| derived_store | 读上下文 | {} | 09 | `src/session/derived_store_operator.cpp:25` |
| derived_store_budget | 借条 | {} | 09 | `src/session/derived_store_operator.cpp:48` |

13 行（其中 `derived_store` 与 `derived_store_budget` 是 17 那一票装进来的两格存储自己的账：一条读它、一条点它的上限；两条都不写输入）。`cancel_export` 是这一组里唯一带借条的：它拍一次导出作业；作业成为宿主的事实之后，它一条输入都不写。

### G3 窗口自己的格子与问答（空集，07）

读与写都落在窗口与宿主身上：面板、焦点、语言、一次文件对话框；两份输入一份都不碰。

| 算子 | 今天带哪一半 | 新可写面 | 归属批次 | 上下文调用点 |
| --- | --- | --- | --- | --- |
| ask_choice † | 读上下文 | {} | 07 | `src/gui/interface_layer_operators.cpp:398` |
| ask_path † | 读上下文 | {} | 07 | `src/gui/interface_layer_operators.cpp:382` |
| close_window † | 借条 | {} | 07 | `src/gui/interface_action_operators.cpp:275` |
| console † | 借条 | {} | 07 | `src/gui/interface_action_operators.cpp:262` |
| divider † | 读上下文 | {} | 07 | `src/gui/interface_input_operators.cpp:1054` |
| help_about † | 借条 | {} | 07 | `src/gui/interface_action_operators.cpp:251` |
| help_usage † | 借条 | {} | 07 | `src/gui/interface_action_operators.cpp:240` |
| set_language † | 读上下文 | {} | 07 | `src/gui/interface_layer_operators.cpp:423` |
| set_render_device | 借条 | {} | 07 | `src/session/session_decls.cpp:582` / `src/session/session_rows.cpp:661` |
| structure_display † | 读上下文 | {} | 07 | `src/gui/interface_input_operators.cpp:906` |
| switch_panel | 借条 | {} | 07 | `src/session/session_decls.cpp:677` / `src/session/session_rows.cpp:814` |
| time_display † | 读上下文 | {} | 07 | `src/gui/interface_input_operators.cpp:1030` |
| window † | 读上下文 | {} | 07 | `src/gui/interface_layer_operators.cpp:375` |
| window_focus † | 读上下文 | {} | 07 | `src/gui/interface_input_operators.cpp:964` |

14 行。`divider`、`window_focus`、`structure_display`、`time_display` 四条今天只用上下文上的 `surface` 与窗口；`console`、`help_usage`、`help_about`、`close_window` 还各写会话的一句账（那一句由答案的 `record` 带回，10 收掉）。

### G8 出口：读输入、写外部字节（空集，07）

读同一份 `EditData`（或这一帧的姿态），写的是文件。写文件不是写输入。

| 算子 | 今天带哪一半 | 新可写面 | 归属批次 | 上下文调用点 |
| --- | --- | --- | --- | --- |
| dump_bones | 读上下文 | {} | 07 | `src/session/session_decls.cpp:314` / `src/session/session_rows.cpp:265` |
| export_baked_vmd | 读上下文 | {} | 07 | `src/session/session_decls.cpp:293` / `src/session/session_rows.cpp:233` |
| export_camera | 读上下文 | {} | 07 | `src/session/session_decls.cpp:304` / `src/session/session_rows.cpp:248` |
| generate_fixtures | 读上下文 | {} | 07 | `src/fixtures/fixtures_operator.cpp:20` |
| save_project | 借条 | {} | 07 | `src/session/session_decls.cpp:285` / `src/session/session_rows.cpp:227` |

5 行。`save_project` 带借条却只读那份值、写一串字节；它进这一组，与 `export_baked_vmd` 是同一件事（读输入、写文件）。

### G9 可复现的图（空集，09）

读输入与这一帧的姿态，写屏幕（截图）或一份可复现的图（渲染帧）。两份输入一份都不写。

| 算子 | 今天带哪一半 | 新可写面 | 归属批次 | 上下文调用点 |
| --- | --- | --- | --- | --- |
| render_frame | 读上下文 | {} | 09 | `src/render/render_frame_session_operator.cpp:35` |
| screenshot † | 读上下文 | {} | 09 | `src/gui/interface_layer_operators.cpp:378` |

2 行。`screenshot` 是屏幕上那张图的唯一来源，只在有窗口时成立。

## 二、写视图

### G4 视图的写（{view}，07）

写的是同一批格子：游标、选择、候选姿态、编辑器相机、预览起点、视角附着、显示开关。

| 算子 | 今天带哪一半 | 新可写面 | 归属批次 | 上下文调用点 |
| --- | --- | --- | --- | --- |
| attach_view | 借条 | {view} | 07 | `src/session/session_decls.cpp:657` / `src/session/session_rows.cpp:786` |
| discard_candidate_pose | 借条 | {view} | 07 | `src/session/session_decls.cpp:806` / `src/session/session_rows.cpp:696` |
| move_view | 借条 | {view} | 07 | `src/session/session_decls.cpp:623` / `src/session/session_rows.cpp:755` |
| pick | 借条 | {view} | 07 | `src/session/session_decls.cpp:354` / `src/session/session_rows.cpp:326` |
| render_display | 借条 | {view} | 07 | `src/session/session_decls.cpp:695` / `src/session/session_rows.cpp:904` |
| select_bone | 借条 | {view} | 07 | `src/session/session_decls.cpp:342` / `src/session/session_rows.cpp:302` |
| select_key | 借条 | {view} | 07 | `src/session/session_decls.cpp:751` / `src/session/session_rows.cpp:976` |
| select_model | 借条 | {view} | 07 | `src/session/session_decls.cpp:372` / `src/session/session_rows.cpp:337` |
| select_row | 借条 | {view} | 07 | `src/session/session_decls.cpp:729` / `src/session/session_rows.cpp:940` |
| set_frame | 借条 | {view} | 07 | `src/session/session_decls.cpp:334` / `src/session/session_rows.cpp:280` |
| set_preview | 借条 | {view} | 07 | `src/session/session_decls.cpp:568` / `src/session/session_rows.cpp:653` |
| step_frame | 借条 | {view} | 07 | `src/session/session_decls.cpp:782` / `src/session/session_rows.cpp:1004` |

12 行。

### G11 输入算子：一次点击或一次按键（07）

它们把一次点击、一次按键、一次滚轮交给控件或写门。写哪一份由落点说，不由「它带着写那一半」说。

| 算子 | 今天带哪一半 | 新可写面 | 归属批次 | 上下文调用点 |
| --- | --- | --- | --- | --- |
| gizmo_mouse † | 借条 | {document, view} | 07 | `src/gui/interface_input_operators.cpp:803` |
| properties_field † | 借条 | {document, view} | 07 | `src/gui/interface_input_operators.cpp:923` |
| structure_key † | 读上下文 | {} | 07 | `src/gui/interface_input_operators.cpp:893` |
| structure_menu † | 借条 | {} | 07 | `src/gui/interface_input_operators.cpp:870` |
| structure_row † | 借条 | {view} | 07 | `src/gui/interface_input_operators.cpp:848` |
| time_cell † | 借条 | {view} | 07 | `src/gui/interface_input_operators.cpp:981` |
| time_frame † | 借条 | {view} | 07 | `src/gui/interface_input_operators.cpp:1016` |
| time_key † | 借条 | {} | 07 | `src/gui/interface_input_operators.cpp:1001` |
| trigger_action † | 借条 | {} | 07 | `src/gui/interface_input_operators.cpp:834` |
| view_mouse † | 借条 | {view} | 07 | `src/gui/interface_input_operators.cpp:779` |
| viewport_key † | 借条 | {document, view} | 07 | `src/gui/interface_input_operators.cpp:822` |
| window_key † | 借条 | {} | 07 | `src/gui/interface_input_operators.cpp:948` |

12 行。`structure_key`、`time_key`、`window_key`、`structure_menu`、`trigger_action` 五条自己一份输入不写：它们把这次输入交给控件或按名字交给内层算子，写哪一份由内层那一条的声明说。

### G10 一拍一次（08）

走的是一拍：推一次实时预览、把游标往前带一格、把几份投影写进控件。

| 算子 | 今天带哪一半 | 新可写面 | 归属批次 | 上下文调用点 |
| --- | --- | --- | --- | --- |
| beat_viewport † | 借条 | {view} | 08 | `src/gui/interface_reading_operators.cpp:787` |
| play † | 借条 | {view} | 08 | `src/gui/interface_action_operators.cpp:286` |
| play_pause † | 借条 | {view} | 08 | `src/gui/interface_action_operators.cpp:300` |
| refresh_widgets † | 读上下文 | {} | 08 | `src/gui/interface_reading_operators.cpp:860` |

4 行。`beat` 在 08 这一批里落成了 `beat_viewport`（ADR 0056）：它是钟里唯一能改游标的那一处（`src/control/resident_beat.cpp:13` 那个名字常量换成了新的名字）。`refresh_widgets` 只写控件，不装配、不画、不泵事件、不推进游标。

### G12 删旧路（0 行）

`flush` 曾是这一组唯一一条：它泵一拍再把画面交出去，无窗口那一跑里没有屏幕可画，于是它没有替代。10 已把它删掉（`kFlushOperatorName` 那个常量与那四个读者一起），于是这一组今天一行都没有。

## 三、写编辑数据

### G5 写编辑数据：动作叶、形态叶、镜头轨、控制器轨、顺序与身份（{document}，07）

写的是同一份 `EditData` 的叶子；会话声明行与 eval 那一批写门算子读写的是同一批叶子，于是它们是一组，尽管一个从 `SessionLibraryDoor` 进、一个直接收写那一半。

| 算子 | 今天带哪一半 | 新可写面 | 归属批次 | 上下文调用点 |
| --- | --- | --- | --- | --- |
| add_model | 借条 | {document} | 07 | `src/session/session_decls.cpp:217` / `src/session/session_rows.cpp:174` |
| build_controllers | 借条 | {document} | 07 | `src/session/session_decls.cpp:182` / `src/session/session_rows.cpp:860` |
| build_ik_graph | 借条 | {document} | 07 | `src/session/session_decls.cpp:164` / `src/session/session_rows.cpp:836` |
| camera_set_key | 借条 | {document} | 07 | `src/session/session_decls.cpp:431` / `src/session/session_rows.cpp:489` |
| collapse_controllers | 借条 | {document} | 07 | `src/session/session_decls.cpp:202` / `src/session/session_rows.cpp:876` |
| delete_key | 借条 | {document} | 07 | `src/session/session_decls.cpp:770` / `src/session/session_rows.cpp:987` |
| delete_model | 借条 | {document} | 07 | `src/session/session_decls.cpp:381` / `src/session/session_rows.cpp:955` |
| edit_camera | 借条 | {document, view} | 07 | `src/session/session_decls.cpp:453` / `src/session/session_rows.cpp:400` |
| edit_morph | 借条 | {document, view} | 07 | `src/session/session_decls.cpp:412` / `src/session/session_rows.cpp:378` |
| edit_pose | 借条 | {document, view} | 07 | `src/session/session_decls.cpp:397` / `src/session/session_rows.cpp:350` |
| ik_takeover | 借条 | {document} | 07 | `src/eval/ik_takeover_operator.cpp:237` |
| keypose | 借条 | {document} | 07 | `src/session/session_decls.cpp:478` / `src/session/session_rows.cpp:421` |
| motion_delete_camera_key | 借条 | {document} | 07 | `src/eval/camera_key_edit.cpp:148` |
| motion_delete_key | 借条 | {document} | 07 | `src/eval/motion_edit_operator.cpp:274` |
| motion_restore_morph_record | 借条 | {document} | 07 | `src/eval/motion_edit_operator.cpp:440` |
| motion_restore_record | 借条 | {document} | 07 | `src/eval/motion_edit_operator.cpp:458` |
| motion_set_camera_key | 借条 | {document} | 07 | `src/eval/camera_edit.cpp:287` |
| motion_set_key | 借条 | {document} | 07 | `src/eval/motion_edit_operator.cpp:258` |
| motion_set_morph_key | 借条 | {document} | 07 | `src/eval/motion_edit_operator.cpp:421` |
| move_model | 借条 | {document} | 07 | `src/session/session_decls.cpp:223` / `src/session/session_rows.cpp:186` |
| new_project | 借条 | {document} | 07 | `src/session/session_decls.cpp:156` / `src/session/session_rows.cpp:169` |
| open_camera | 借条 | {document} | 07 | `src/session/session_decls.cpp:261` / `src/session/session_rows.cpp:212` |
| open_motion | 借条 | {document} | 07 | `src/session/session_decls.cpp:247` / `src/session/session_rows.cpp:198` |
| open_project | 借条 | {document} | 07 | `src/session/session_decls.cpp:277` / `src/session/session_rows.cpp:221` |
| set_controller_value | 借条 | {document} | 07 | `src/session/session_decls.cpp:495` / `src/session/session_rows.cpp:629` |
| set_key_curve | 借条 | {document} | 07 | `src/session/session_decls.cpp:522` / `src/session/session_rows.cpp:554` |
| switch_physics | 借条 | {document} | 07 | `src/session/session_decls.cpp:606` / `src/session/session_rows.cpp:680` |

27 行。`edit_pose`、`edit_morph`、`edit_camera` 三条的面随 `phase` 变：`preview` 那一臂写视图里的候选，`commit` 那一臂写编辑数据，于是取并集。`new_project` 与 `open_project` 还换视图里的游标与选择，那一格由宿主重置，不进这一行的声明。

### G6 撤销与重做（{document, view}，07）

| 算子 | 今天带哪一半 | 新可写面 | 归属批次 | 上下文调用点 |
| --- | --- | --- | --- | --- |
| redo | 借条 | {document, view} | 07 | `src/session/session_decls.cpp:560` / `src/session/session_rows.cpp:648` |
| undo | 借条 | {document, view} | 07 | `src/session/session_decls.cpp:552` / `src/session/session_rows.cpp:643` |

2 行。撤销把编辑数据换成旧值，落点是那份旧值说的帧与选择：两半是同一次调用的两样，拆成两个名字会多出一次只写视图的调用。

### G7 会话那一份值本身（{document}，07）

| 算子 | 今天带哪一半 | 新可写面 | 归属批次 | 上下文调用点 |
| --- | --- | --- | --- | --- |
| open_session | 借条 | {document} | 07 | `src/session/session_open_operator.cpp:127` |
| set_profile | 借条 | {document} | 07 | `src/session/session_open_operator.cpp:141` |

2 行。`open_session` 造一份空工程（起止帧、profile、子步、图、宽高比、帧缓存、时间基），`set_profile` 记住这一跑用哪个物理档；两者都落在编辑数据的那几片叶上。

### G13 世界成为资源（空集，05）

| 算子 | 今天带哪一半 | 新可写面 | 归属批次 | 上下文调用点 |
| --- | --- | --- | --- | --- |
| reset_physics | 借条 | {} | 05 | `src/session/session_decls.cpp:595` / `src/session/session_rows.cpp:667` |

1 行。它重建的是世界资源（`owned_stepper_` 与求值器），两份输入一个字节不动。

## 迁移期内必须保持旧上下文类型的那几组

下面每一组在它自己那一批落地之前都继续收旧上下文（`ReadingContext &` 或 `InteractionContext &`），逐组说清为什么不能先迁。

- G1 编辑数据与视图的读数（17 条）。它们今天都从会话取：会话声明行走 `session_rows.cpp:35 the_session` 那一格下转，读数走 `reading_operators.cpp:19 the_session_read` 的 `const_cast`。`EditData` 与视图已经在树里（`ctx.edit`、`src/session/view.h`），可这几条答案的另一半是派生存取（装配、帧记号、摘要、行模型），今天只住在会话的 `cache_`、`frame_cache_`、`evaluator_` 上。派生存储由宿主随调用交进来（04）之前，把它们改成「只收两份 const 值」会让几条读数失去出处。
- G2 一次跑的诊断账（11 条）。它们的账一半住会话（`meta_`、`log_`、`carried_`、导出作业那一格），一半住宿主与窗口。09 把诊断读数立成一格之前，它们的空集说得清「写哪一份」、说不清「读哪一份」，于是继续收旧上下文；`cancel_export` 还要等导出作业从会话搬出去。
- G3 窗口自己的格子与问答（14 条）。其中 `console`、`help_usage`、`help_about`、`close_window` 今天各写会话的一句账（`note_console`、`note_help_usage`、`close_window_now`），那一句变成答案的 `record` 要等 03 与 10。其余四条（`divider`、`window_focus`、`structure_display`、`time_display`）只看窗口，可以按 07 先迁。
- G4 视图的写（12 条）。游标、选择、候选今天分住 `src/session/timeline.h:942 display_frame_`、`view.h` 的 `Selection`、`timeline.h:966 gesture_`，`pick` 与 `select_bone` 还要一份装配出来的画面。视图作为一份值随调用传（02 的视图那一半）之前，这一组写的是会话的三格。
- G5 写编辑数据（27 条）。写门已经是一条（`interaction_context.h:99 take_the_edit`），但这 27 条里的装载、存盘、撤销、报告仍要一份 `AppSession &`：`open_project`/`new_project`/`open_motion`/`open_camera` 走 `SessionLibraryDoor`（`src/session/session_action_door_internal.h:15`），`set_key_curve` 还要判「播放那一拍正在跑」。这些动作各自变成值到值的一条路（02）之前，它们的可写面只能写成「会话改了一格」，写不出 `{document}`。
- G6 撤销与重做（2 条）。撤销史还是会话成员（`timeline.h:934 undo_stack_`），游标是 `EditStack::cursor_`。撤销史成为宿主手上那一串旧值之前，这两条只能收借条，`{view}` 那一半也没有落点。
- G7 会话那一份值本身（2 条）。`open_session` 装的是整份会话，`set_profile` 记的是会话的 `request_` 那一格。03/02 把 `request_` 拆成编辑数据与视图之前，这两条没有别的落点。
- G8 出口（5 条）。`dump_bones` 与 `export_baked_vmd` 要这一帧的姿态，那一条今天只从会话的求值器来（`timeline.h:937 evaluator_`）；姿态成为按键取的值（09）之前，它们继续收借条。`generate_fixtures` 只写文件，可以按 07 先迁。
- G9 可复现的图（2 条）。`render_frame` 从会话拿装配、设备与显示开关（`src/render/render_frame_session_operator.cpp:35`），`screenshot` 抓的是窗口。画面搬出会话之前，这两条只能继续向会话要一份画面。
- G10 一拍一次（4 条）。`beat`/`play` 今天靠 `resident_gesture_version_` 与 `republish_the_frame` 把候选、世界与画面三者对齐；`refresh_widgets` 的触发挂在口上的监听者（`src/gui/the_catch_up_seam.cpp:69` 读 `readonly`）。ADR 0056 定的两条算子要的是「世界推一拍、姿态按帧取」，那是 05 与 08 的事；在那之前这一组继续收借条，否则「这一拍走完了没有」说不清。
- G11 输入算子（12 条）。它们今天把控件与手势直接改在会话上（`run_the_view_mouse` 调 `navigate_view`，`run_the_gizmo_mouse` 调 `gizmo().press/drag/release`），手势现场那几组还在会话里。03 把现场从会话搬走之前，这一组必须继续收借条。
- G12 flush（0 条）。它曾把一批字节泵给窗口；10 删掉了这条名字与它那四个读者（`kFlushOperatorName`），这一组今天一行都没有。
- G13 世界（1 条）。`reset_physics` 重建的就是 `owned_stepper_` 与求值器；世界成为资源（05）之前，「重建」只在会话上说得通。

## 合并裁定

两张表在同一批名字上重合时，按这一节并。可写面这一列以本表为准（行 = 一条算子，一格 = 这一条调用写哪一份）；`inputs.md` 那一半（位置、派生键、旧写法）不动。

- `session_decls.*` 的行两份账本都记：`inputs.md` 07 批按行区间分组，本表按算子逐行。`inputs.md` 已经裁过的六处照收：`switch_physics` 写编辑数据、`reset_physics` 空集、`switch_panel` 空集、`render_display` 写视图、`set_render_device` 空集、`log` 不是一条算子（本表因此没有它这一行）。
- `save_project` 判 `{}`，与 `inputs.md` 07 批那一句（把它算进写编辑数据）不一致，与同一份账本会话层那一条（「存盘读那份值并组合出文本；写文件是外部效果，不写任何输入」）一致。以会话层那一条为准：可写面说的是输入，文件不是输入。
- `undo`/`redo` 判 `{document, view}`：`inputs.md` 会话层记 `{document}`、算子层记 `{document, view}`，取并集，理由是旧值自带落点（帧与选择），同一次调用的两半不拆。
- `edit_pose`/`edit_morph`/`edit_camera` 的 `phase`：`inputs.md` 说「要么拆成两个名字，要么把 phase 提进声明」。本表不拆，声明取并集 `{document, view}`：两臂是同一个字段的同一次输入，拆开会把参数表写成两份而拒绝条件仍是一套。
- `pixel_of`：`inputs.md` 前端 07 批记「声明换成空集」、09 批记「投影改吃一次姿态查询」。本表两处都收：可写面 `{}` 是 07，投影那一半是 09。
- `beat`/`flush`/`refresh_widgets`：`inputs.md` 把三条都写成「名字换成 `beat_viewport`」。本表分开记：`beat` 的可写面是 `{view}`（08，名字在那一条落成 `beat_viewport`），`refresh_widgets` 是 `{}`（08），`flush` 是 `删除`（10）——它是唯一没有替代的那一条，ADR 0056 明写无窗口那一跑里没有屏幕可画。
- `cancel_export` 的可写面两处都是空集，批次不同：`inputs.md` 记 07，本表记 09，因为它的空集要等导出作业成为宿主那一份值才成立。
- `switch_panel`、`set_render_device` 在 `inputs.md` 一处记「删除」一处记「空集」：本表记空集并给 07。可写面这一列只答「写不写输入」，一条算子删不删由 07/10 的票说，不由这一列说。
- `inputs.md` 07 批是逐个点名的一批，`delete_key`、`open_session`、`set_profile`、`motion_set_camera_key` 不在那张点名表里（`delete_key` 只在前端的调用点那一行出现）。本表补上这四行：`delete_key` 与 `motion_set_camera_key` 写编辑数据（07），`open_session`/`set_profile` 写编辑数据（07）。
- `content_digest`、`row_model`、`phases`、`world_diagnostics` 在 `inputs.md` 里按「派生值」归类（04/09），本表按「读输入、写空集」记，批次取它们各自落地的那一批；两处说的是同一件事的两个角度，不冲突。

## 核对

下面几条都在这一棵树的 mise 环境里跑（`python` 也由 mise 给；放进 `mise exec -- sh -c '...'` 一样跑得通）。有窗口那一跑要 Qt 的 bin 在 `PATH` 上，否则 Windows 起不来那个进程（缺 DLL 时退出码 127、stdout 空）。下面第一条就是这一条环境变量加那一次调用，原样可复现（`mise run build` 的日志里报过这台机器上 Qt 在 6.11.2/msvc2022_64）：

    PATH="/d/Koracan/source/cpp/mikumikudream/.dsh/qt/6.11.2/msvc2022_64/bin:$PATH" build/mmdm_gui.exe --api-json | python -c "import json,sys; print(len(json.load(sys.stdin)['operators']))"

它印 110。无窗口那一跑不需要那一段环境变量，印 69：

    build/mmdm.exe --api-json | python -c "import json,sys; print(len(json.load(sys.stdin)['operators']))"

然后是三条判据：行数与名字对得上有窗口那一跑、每一行四格都不空且可写面只取那五个值、`†` 恰好是那 41 条只在有窗口那一跑里存在的。

    PATH="/d/Koracan/source/cpp/mikumikudream/.dsh/qt/6.11.2/msvc2022_64/bin:$PATH" build/mmdm_gui.exe --api-json | python -c "import json,sys; g=json.load(sys.stdin); rows=[l.split('|')[1].strip().rstrip(' †') for l in open('.scratch/session-as-values/migration/writes.md',encoding='utf-8') if l.startswith('| ') and l[2].islower()]; names=[o['name'] for o in g['operators']]; print('rows',len(rows),'registry',len(names),'same',sorted(rows)==sorted(names))"

    python -c "import re; cells=[l.split('|')[1:6] for l in open('.scratch/session-as-values/migration/writes.md',encoding='utf-8') if l.startswith('| ') and l[2].islower()]; print('rows',len(cells),'complete',all(all(c.strip() for c in row) and row[2].strip() in ('{}','{view}','{document}','{document, view}','删除') and re.fullmatch(r'02|03|04|05|07|08|09|10',row[3].strip()) for row in cells))"

    mkdir -p .scratch/tmp && PATH="/d/Koracan/source/cpp/mikumikudream/.dsh/qt/6.11.2/msvc2022_64/bin:$PATH" build/mmdm_gui.exe --api-json > .scratch/tmp/gui.json && build/mmdm.exe --api-json > .scratch/tmp/headless.json && python -c "import json; g=json.load(open('.scratch/tmp/gui.json',encoding='utf-8'))['operators']; h=json.load(open('.scratch/tmp/headless.json',encoding='utf-8'))['operators']; want=sorted(set(o['name'] for o in g)-set(o['name'] for o in h)); got=sorted(l.split('|')[1].strip().rstrip(' †') for l in open('.scratch/session-as-values/migration/writes.md',encoding='utf-8') if l.startswith('| ') and l[2].islower() and '†' in l.split('|')[1]); print('marked',len(got),'only_in_the_windowed_run',len(want),'same',got==want)"

三条判据都改坏过一次，红过再改回：

    # 把一行算子的名字写错（add_model 写成 add_modek）
    rows 110 registry 110 same False
    # 删掉 keymap 那一行
    rows 109 registry 110 same False
    # 把 pick 的新可写面留空
    rows 110 complete False
    # 给一条两跑都有的算子加 †
    marked 42 only_in_the_windowed_run 41 same False
    # 全部改回
    rows 110 registry 110 same True
    rows 110 complete True
    marked 41 only_in_the_windowed_run 41 same True

## 总计

| 组 | 行数 | 可写面 | 批次 |
| --- | --- | --- | --- |
| G1 编辑数据与视图的读数 | 17 | {} | 07 |
| G2 一次跑的诊断账 | 13 | {} | 09 |
| G3 窗口自己的格子与问答 | 14 | {} | 07 |
| G8 出口：读输入、写外部字节 | 5 | {} | 07 |
| G9 可复现的图 | 2 | {} | 09 |
| G4 视图的写 | 12 | {view} | 07 |
| G11 输入算子 | 12 | {} / {view} / {document, view} | 07 |
| G10 一拍一次 | 4 | {view} / {} | 08 |
| G12 删旧路 | 0 | 删除 | 10 |
| G5 写编辑数据 | 27 | {document} / {document, view} | 07 |
| G6 撤销与重做 | 2 | {document, view} | 07 |
| G7 会话那一份值本身 | 2 | {document} | 07 |
| G13 世界成为资源 | 1 | {} | 05 |
| 全文 | 111 | | |
