# 10c3 报告：界面层的能力补齐

分支 `stageii/10c3-the-interface-parity`，基线 `da8dab65`。

| 提交 | 内容 |
| --- | --- |
| `1e0cc997` | 上下文是路径的那些菜单行真的问人（一张对话框表、一个把框挂上屏幕的函数、一次可用性判定） |
| `12c34f91` | 按键成为一张表，菜单行 / 键盘 / 读数 / 键名四个读者读它 |
| `71600b03` | `g` 与 `r` 说出它们起的是哪一条拖拽（`r` 此前起的是平移） |
| `c3af5d7c` | 结构视图的右键菜单真的张开（此前只把菜单搭出来，从不挂上屏幕） |
| `70d98999` | 菜单行的可点性只有一处判定，行的右键菜单也读它 |
| `7fb8c467` | 窗口这一版把自带图形栈交给贴图解码器 |

## 一、逐条能力表（判据 1）

### 1.1 票面点名的六个文件

| 旧文件 | 行 | 旧层的用户可见能力 | 新层在哪 |
| --- | --- | --- | --- |
| `file_dialogs.cpp/.h` | 302 | 导入 PMX / 导入 VMD / 打开工程 / 保存工程 四行点下去弹真对话框；离屏按名拒绝；选回来的路径判一次可用 | 新写 `src/gui/file_dialogs.{h,cpp}`（146 行）：种类表（名、目录里的标题键与过滤器键、glob、读还是写）、一个把对话框挂上屏幕的函数、一次可用性判定。读者两个：菜单行的 `ArgFrom::Path` 分支（`MainWindow::the_path_asked_for`）与 `ask_path` 那条调用。 |
| `keymap.cpp/.h` | 265 | 一张"哪个键做哪件事"的表，两个读者：菜单行的快捷键与窗口那条按键入口 | 新写 `src/gui/keymap.{h,cpp}`（197 行，18 行）；四个读者：`MainWindow::keyPressEvent`、菜单行旁边的组合（`setShortcut`）、`keymap` 那条读数、`window_key` 认的键名（`key_named`/`key_names_text`）。窗口里原先那份 9 行的表与它的查找函数删掉。 |
| `structure_menu.cpp/.h` | 237 | 骨树上右键出现的那张菜单，项与菜单栏同名行落同一条算子 | `structure_menu` 那条调用 10c2 之后已在（`src/gui/interface_structure.cpp`）；缺的是**把菜单挂上屏幕**那一步。现在 `StructureView::show_the_menu_at` 由右键触发：落到鼠标下那一行、让它成为当前行、搭菜单、`popup`；项按行身份闭包，落点仍是 `run_the_row_menu_item` → `trigger`（菜单栏同一条入口）。 |
| `capability_table.cpp/.h` | 161 | 每个能力 → 算子 → 触发方式，并判它此刻在不在 | `capability_table` 那条读数（`widgets`/`languages`/`operators`/`calls`/`menu`）。旧表里"菜单项何时可点"那一半的对应物是 `MainWindow::the_row_can_act`：菜单栏刷新与行的右键菜单读同一个答案。 |
| `live_widgets_json.cpp` | 92 | 把控件私有格 dump 成 JSON（刷新计数、时间视图自己的 report、属性面板的 live fields、控制台文本 sha256、帮助面板可见性） | **不做**。那是旧探针协议的调试出口；新层每一族已有具名读数（`widgets`、`refresh_widgets`、`time_view`、`properties`、`console`），再 dump 一次就是同一批格的第二个来源。写进 `spec.md` 的"产品在这一轮变了什么"。 |
| `interface_layer_image_decoder.cpp` | 43 | 贴图解码：宿主自带的图形栈（PNG / JPEG） | 新写 `src/gui/image_decoder.{h,cpp}`（58 行），在 `install_the_renderers()` 里与渲染器表同一处装。此前新层没有任何一处调用 `set_host_image_decoder`，于是 PNG/JPEG 贴图在这一版被拒成"这一份构建没注册解码器"。 |

### 1.2 旧 `capability_table` 的 46 条，逐条在新层的落点

旧表的 46 条每一行是"一个用户可见能力 → 一条算子 → 一种触发"。下表左三列取自历史里的
`git show 67ab4c3c:src/gui/capability_table.cpp`，右两列是这一跑的产品自己答的
（`mmdm_gui.exe --api-json` 的算子表 + `--call capability_table` 的菜单行 / 控件名单）。

| 旧能力 | 旧算子 | 旧触发 | 新层的门 | 那条调用在表里 |
| --- | --- | --- | --- | --- |
1	| file.new_project | new_project | MenuRow | menu row mmdm_action_new_project -> new_project | yes |
2	| file.import_pmx | add_model | MenuRow | menu row mmdm_action_import_pmx -> add_model | yes |
3	| file.import_vmd | open_motion | MenuRow | menu row mmdm_action_import_vmd -> open_motion | yes |
4	| file.open_project | open_project | MenuRow | menu row mmdm_action_open_project -> open_project | yes |
5	| file.save_project | save_project | MenuRow | menu row mmdm_action_save_project -> python_scripts/save_project.py | yes |
6	| file.export_baked_vmd | export_baked_vmd | MenuRow | menu row mmdm_action_export_baked_vmd -> export_baked_vmd | yes |
7	| edit.keypose | keypose | MenuRow | menu row mmdm_action_keypose -> keypose | yes |
8	| edit.undo | undo | MenuRow | menu row mmdm_action_undo -> undo | yes |
9	| edit.redo | redo | MenuRow | menu row mmdm_action_redo -> redo | yes |
10	| edit.undo_keys | undo | InputOperator | call window_key | yes |
11	| edit.build_controllers | build_controllers | MenuRow | menu row mmdm_action_build_controllers -> build_controllers | yes |
12	| structure.row | select_row | InputOperator | call structure_row | yes |
13	| structure.menu_delete_model | delete_model | InputOperator | call structure_menu | yes |
14	| structure.menu_attach_view | attach_view | InputOperator | call structure_menu | yes |
15	| structure.group_row | structure_row | InputOperator | call structure_row | yes |
16	| structure.delete_key | structure_key | InputOperator | call structure_key | yes |
17	| time_view.scrub | set_frame | InputOperator | call time_frame | yes |
18	| time_view.key_click | select_key | InputOperator | call time_cell | yes |
19	| time_view.key_delete | delete_key | InputOperator | call time_key | yes |
20	| time_view.zoom_scroll_filter | time_display | InputOperator | call time_display | yes |
21	| time_view.step | step_frame | MenuRow | menu row mmdm_action_step_forward_one -> step_frame | yes |
22	| time_view.step_keys | step_frame | InputOperator | call window_key | yes |
23	| time_view.play_pause | play_pause | MenuRow | menu row mmdm_action_play_pause -> play_pause | yes |
24	| viewport.click | pick | InputOperator | call view_mouse | yes |
25	| viewport.drag_handle | motion_set_key | InputOperator | call gizmo_mouse | yes |
26	| viewport.grab_handle | ik_takeover | InputOperator | call gizmo_mouse | yes |
27	| properties.pose_field | edit_pose | InputOperator | call properties_field | yes |
28	| properties.camera_field | edit_camera | InputOperator | call properties_field | yes |
29	| properties.camera_perspective | edit_camera | InputOperator | call properties_field | yes |
30	| view.orbit_camera | move_view | InputOperator | call view_mouse | yes |
31	| view.pan_camera | move_view | InputOperator | call view_mouse | yes |
32	| view.zoom_camera | move_view | InputOperator | call view_mouse | yes |
33	| view.attach_view | attach_view | MenuRow | menu row mmdm_action_view_attach -> attach_view | yes |
34	| view.switch_viewport | switch_panel | MenuRow | menu row mmdm_action_view_viewport -> switch_panel | yes |
35	| view.switch_time_view | switch_panel | MenuRow | menu row mmdm_action_view_timeline -> switch_panel | yes |
36	| view.switch_panels | switch_panel | MenuRow | menu row mmdm_action_view_panels -> switch_panel | yes |
37	| view.switch_console | switch_panel | MenuRow | NO MENU ROW | yes |
38	| view.export_preview | set_preview | MenuRow | menu row mmdm_action_view_preview_export -> set_preview | yes |
39	| view.real_time_preview | set_preview | MenuRow | menu row mmdm_action_view_preview_real_time -> set_preview | yes |
40	| view.switch_physics | switch_physics | MenuRow | menu row mmdm_action_view_physics -> switch_physics | yes |
41	| view.reset_physics | reset_physics | MenuRow | menu row mmdm_action_view_reset_physics -> reset_physics | yes |
42	| view.gizmo_switch | render_display | MenuRow | menu row mmdm_action_view_gizmo -> render_display | yes |
43	| view.grid_switch | render_display | MenuRow | menu row mmdm_action_view_grid -> render_display | yes |
44	| view.axes_switch | render_display | MenuRow | menu row mmdm_action_view_axes -> render_display | yes |
45	| view.overlay | render_display | MenuRow | menu row mmdm_action_view_bones -> render_display | yes |
46	| ui.switch_language | set_language | WindowCell | NO WIDGET | yes |
(End of file - total 46 lines)
两处需要读第二眼的地方，都不是缺口：

- `view.switch_console`：那一行（`mmdm_action_view_console`）由窗口在表外搭（它是一只随时开关的 dock，不是会话上的一条调用），
  落点 `switch_panel` 在表里。菜单读数（`capability_table` 的 `menu`）只列表里的 30 行，而 View 菜单有 21 项
  （表内 17 + 3 条分隔线 + 这一行），于是"这个窗口搭的菜单，一行一行"这句话少了一行。补它试过，包的验收挡住两次：
  验收按"每个菜单行都有自己的 `action.<后缀>` 文案"与"每个菜单行都有自己的 README 注解键"判，而这一行的文案住在
  `view.console` 上（表外的行守着表外的键，是 10c2 的形状）。补齐它要么多一份同文文案，要么把这一行的文案搬到
  `action.view_console` 并删掉 `view.console`——那是目录的一次决定，不属于这一票，所以这一行留着，见第九节。
- `ui.switch_language`：语言格在状态栏，不是菜单行，读数是 `set_language`；窗口里它是 `mmdm_statusbar_language`（不在 `the_key_widgets()` 的 18 个名字里，所以上表右列写的是"NO WIDGET"），
  而它确实存在且可点（`--call set_language code=zh` 那条路与它同一条调用）。

## 二、文件对话框（判据 2）

旧层：`ask_file()` 一张 `FileDialogKind` 表 + `QFileDialog::getOpenFileName`/`getSaveFileName`，离屏时按名拒绝，
另有一条 `$MMDM_FILE_DIALOG_ANSWERS` 的注入队列给无人值守的判据用。

新层这一票做的：

- 一张种类表（`open-model`/`open-motion`/`open-project`/`save-project`/`export-baked-vmd`），每行带目录里的标题键与过滤器键
  （`dialog.open-model.caption` 等九条键 10c2 之后一直在目录里，此前没有读者）、过滤器的 glob、以及这一种是读还是写。
  过滤器同时给"全部文件"，与旧层同形。
- 一个把对话框挂上屏幕的函数，与一个判"选回来的路径能不能用"的函数：读的要有那个文件、且是普通文件；写的要有一头能写的目录、
  且那个名字不是目录。这一层既不给谁建目录，也不留半份文件（旧层同一条规矩）。
- 两个读者：菜单行的 `ArgFrom::Path` 分支与 `ask_path` 调用。两者走同一对函数，所以"哪一种对话框"只有一份说法。
  旧的注入队列不搬：这一票没有一条判据要在离屏上驱动真对话框，需要有那一天再加，加在一处。
- 保存工程那一行仍然是脚本（`python_scripts/save_project.py`）：它先读 `state` 的 `project_path`，没有才问，
  问不到就按名拒绝（脚本里那条拒绝是 `ask_path` 自己抛的 `ContextRefusedError`，它带着那句 `[FAIL]` 与退出码）。

### 离屏时那两句的区别

改前（`src/gui/window.cpp` 的 `trigger`，`ArgFrom::Path` 落到 else）：

```
the menu row 'mmdm_action_import_pmx' asks for a file, and this front end asks no dialogs yet
```

- 只进了状态行与 stderr，**不在答案里**：`trigger_action` 答 `ok=yes`、`command=""`、`landed=""`，调用方看不出这一下什么都没做。

改后，菜单行那一句（`ok=no`、`refused=yes`、rc=1）：

```
mmdm_action_import_pmx: refusing: the 'open-model' dialog cannot be put on the display: this run draws on the
offscreen platform, where a modal file dialog is never shown and nobody could answer it (it would wait forever
instead of coming back with a verdict); nothing was done
```

`ask_path` 那一句（同一条拒绝，换一个主语）：

```
ask_path: refusing: the 'save-project' dialog cannot be put on the display: this run draws on the offscreen
platform, where a modal file dialog is never shown and nobody could answer it (it would wait forever instead of
coming back with a verdict); nothing was done
```

区别有三条：点名了**是哪一种对话框**、点名了**平台**、并且这一句在**答案**里（`refused=yes`），不再是一句只写进状态行的旁白。
保存工程那一行由脚本落地，答的是 `[FAIL] ask_path: refusing: …`（内层那条拒绝原样交出来），同样是 `ok=no`。

## 三、键位（判据 3）

一处来源：`src/gui/keymap.cpp` 的 `the_keymap()`，18 行。一行的四列是组合（键名 + 三个修饰位）、落点、落点名字、一句人话。
落点只有三种：菜单行（**与手点那一行同一个入口**，`trigger`）、视口自己的按键入口（`viewport_key`，把键名当 `key` 参数交过去）、
一条不带参数的调用（`delete_key`）。读者四个：窗口那一条按键入口、菜单行旁边的组合、`keymap` 那条读数、`window_key` 认的键名。

焦点在文本输入框（`QLineEdit`/`QPlainTextEdit`/`QTextEdit`/`QAbstractSpinBox`）时按键归输入框，不进这张表——glossary 里
"键位表"那一条写的就是这一句；旧层有同样的判定（`the_focus_is_a_text_input`），新层此前没有。

逐条对照（旧层 15 行 → 新层 18 行）：

| 旧行 | 旧落点 | 新行 | 新落点 | 判 |
| --- | --- | --- | --- | --- |
| `control+z` | `mmdm_action_undo` | `Ctrl+Z` | `mmdm_action_undo` | 同 |
| `control+shift+z` | `mmdm_action_redo` | `Ctrl+Shift+Z` | `mmdm_action_redo` | 同 |
| `return` | `mmdm_action_keypose` | `Return` | `mmdm_action_keypose` | 同（顺带说：旧层回车还兼"结束这一条拖拽"） |
| `escape` | `mmdm_action_gizmo_cancel`（不在菜单里的动作，直接交给视口手势入口） | `Esc` | `viewport_key key=escape` | 同一条路：丢掉候选姿态 |
| `control+p` | `mmdm_action_play_pause` | `Ctrl+P` | `mmdm_action_play_pause` | 同 |
| `left`/`right`/`pageup`/`pagedown` | 四条帧行 | `Left`/`Right`/`PgUp`/`PgDown` | 四条帧行 | 同 |
| `c` | `mmdm_action_view_bones`（叠加层） | `C` | `mmdm_action_view_bones` | 同 |
| `g` | `mmdm_action_gizmo_translate` | `G` | `viewport_key key=g` | 同（起平移） |
| `r` | `mmdm_action_gizmo_rotate` | `R` | `viewport_key key=r` | 同（起旋转；见第四节，此前新层两条都是平移） |
| `x`/`y`/`z` | `mmdm_action_gizmo_axis`（把正在拖的那一条换轴） | `X`/`Y`/`Z` | `viewport_key key=x/y/z`（三个显示开关：坐标轴/网格/手柄） | **不同**，见下 |
| —（旧层空格在视口里是"确认这一条拖拽"） | 视口自己的键，不进表 | `Space` | `viewport_key key=space`（播放开关） | **不同** |
| —（旧层没有） | — | `Ctrl+Y` | `mmdm_action_redo` | 新层此前那份 9 行表里就有，保留 |
| —（旧层删除键在时间视图自己手里） | `TimeGrid::keyPressEvent` | `Del` | `delete_key` | 新层此前那份表里就有，保留，现在进了这张表 |

两条"不同"都写进 `spec.md` 的"产品在这一轮变了什么"，不记成欠账：

- **空格**：旧层在视口里是"确认这一条拖拽"（写完那一笔的是它接着跑的 `keypose`）。新层把确认那一半留在 `return`／`keypose` 上，
  空格是播放开关（视口那条按键入口已经这么写，票面也点名要"空格播放/暂停"）。`control+p` 仍在表里，两条通向同一个 `play_pause` 行。
- **`x`/`y`/`z` 的换轴不做**：旧层是"把这条拖拽丢掉、在同一个指针位置重开一条轴约束的拖拽"（`interface_viewport_input_operators.cpp` 里
  那一格先 `the_drag_is_dropped` 再 `the_modal_drag_begins(rotate, key_name[0], px, py, site)`，`px`/`py` 来自视口记着的最后指针）。
  新层的手势不存指针位置（`GizmoGesture` 里没有像素格），重开一条只有两种写法：重锚到 (0,0)（候选姿态会跳），或者改手势机器让它存指针、
  再住进"换轴"这一步。两者都超出界面层，所以这一条是裁决：`x`/`y`/`z` 在新层是视口的三个显示开关。

## 四、右键菜单与可点性（判据 4、判据 5 的"可点性"那一半）

旧层：`StructureTree::contextMenuEvent` → `open_the_menu_at(at)` → `show_the_menu(identity, at)`（搭项 + `popup`）；
项的处理者 `menu_chosen_(name, identity)` 走窗口那一处，删除走 `delete_model`、相机行读 `mmdm_action_view_attach`。

新层这一票之前：`StructureView::open_the_menu` 搭项、把名字挂在 `QAction::objectName` 上，然后**什么都不做**——菜单从不挂上屏幕；
右键唯一的反应是把那一行设成当前行。`structure_menu` 那条调用（探针那一扇门）早就在，所以"读得出来、点不到"。

现在：

- `StructureView::show_the_menu_at(const QPoint &)`：`itemAt` 取鼠标下那一行 → 让它成为当前行（控件的默认，不是第二次点选）→
  问窗口要项 → 一行都没有就**不开菜单、也不改这一行**（ADR 0045）→ 有就搭项、每项按 `(name, identity)` 闭包、`popup` 到那一点。
- 项与菜单栏同名行同一条算子：项的落点是 `MainWindow::run_the_row_menu_item` → `trigger(name)`，与手点菜单栏那一行同一个入口。
  没有第二张"右键菜单命令表"。
- 可点性与勾选态读同一个答案：相机行的那一项 `enabled` 读 `the_row_can_act(attach)`（此前写死 `true`）、`checkable` 读
  `the_row_holds_a_cell(attach)`、`checked` 读视图的 `attached()`——与菜单栏那一行读的是同一批格。
- `the_row_can_act`：撤销/重做看编辑史有没有那一步，别的看这个名字在不在这张表里、脚本行看这一跑带不带那份文件。
  菜单栏刷新与行的右键菜单都只问它。

读数（脚本驱动，同一扇门）：

```
model row   {"row": "model:0", "opened": true, "items": [{"name": "delete_model", "label": "删除模型", "enabled": true, …}]}
bone row    {"row": "bone:1", "opened": false, "items": [], "chosen": -1, "landed": ""}
delete item {"chosen": 0, "landed": "delete_model"}   → model_order 从 ["#1"] 变成 []
camera row  {"row": "camera:0", "opened": true, "items": [{"name": "mmdm_action_view_attach", "label": "附着视角",
             "enabled": true, "checkable": true, "checked": false}]}
```

（骨行没有可用项，所以不开菜单——旧层同一条规矩；删除不弹确认框，它是一条撤销。）

## 五、贴图与控件 JSON（判据 5）

- **贴图**：做了。`src/gui/image_decoder.cpp` 是一次 `QImage::load` + `convertToFormat(Format_RGBA8888)`，解不开时点名文件与
  "这是 PNG 或 JPEG、这份宿主的图形栈读不出里面的图"。窗口这一版在 `install_the_renderers()` 里把它装进 `cpu_render::set_host_image_decoder`
  ——与渲染器表同一处装，是"这一版程序有什么"的同一件事。命令行那一版仍然不装，于是 PNG/JPEG 对它仍是一句具名拒绝
  （那句话里"the window build hands one in"从这一票起是真的）。
- **控件 JSON**：不做，理由写进 `spec.md`（见 1.1 那一行）。旧 `live_widgets` 的五格在新层各有具名读数；它是探针协议的调试出口，
  不是一个用户看得见的能力。

## 六、八条读数

| # | 判据 | 读数 |
| --- | --- | --- |
| 1 | 逐条能力表 | 本报告第一、二、三节；不做的三条（控件 JSON、`x/y/z` 换轴、空格的含义）写进 `spec.md` |
| 2 | 文件对话框 | 四行都问人：`mmdm_action_import_pmx`/`_import_vmd`/`_open_project` 走 `the_path_asked_for`，`_save_project` 走脚本里的 `ask_path`；离屏四行都 `ok=no refused=yes rc=1` 并按名拒绝（第二节那三句） |
| 3 | 键位 | `keymap` 读数 18 行；旧层 15 行逐条对上（两处含义不同明写）；`window_key key=g/space/x/c` 答 `bound=true` 且 `lands_on=viewport_key`/`mmdm_action_view_bones` |
| 4 | 右键菜单 | `structure_menu row=model:0 item=0` 落 `delete_model`，与菜单栏同名行同一条路；右键 `popup` 见第四节 |
| 5 | 贴图 / 控件 JSON | 贴图做了（第五节）；控件 JSON 不做并记 `spec.md` |
| 6 | `--smoke-test` / `--self-test` | smoke：`key widgets=18/18`、`menus=4`（File 8 / Edit 5 / View 21 / Help 2）、`top-level widgets=6`、`i18n catalog: menu.*=4 action.*=30 gaps=0`；self-test：`window=320x200 label=302x182 top-level widgets=1` |
| 7 | 同一枚 exe、同一输入两次 | `--api-json` 两次 `a99f81af…`；`--smoke-test` 两次 `edc1d431…`；`--call keymap` 两次 `f30399b0…`；`--call capability_table` 两次 `63fd57ec…`；exe `fa0f4960…` |
| 8 | 器械与档位 | `instrument done steps=483 failures=0`（`18acfb3d` 的树上）；fast `cases=134 passed=134`（`18acfb3d`）；full `cases=196 passed=196`（`7fb8c467`，`20261113T173921Z-full-j8`——HEAD 之后只多了一份 `spec.md` 与这份报告，代码与那一次同）；`mise run pack` 绿：`build/dist/MikuMikuDream-0.1.0-win64-portable.zip`（77 entries, 29482301 bytes, sha256 `2929a9b6…`） |

## 七、面变了的地方（产品脸，不是内部结构）

- `ask_path` 的 `values` 那一格仍是五个名字，但工程的过滤器从 `*.mmdm` 改回 `*.project.json *.json`（旧层与这一仓的工程文件都是那个后缀；
  `*.mmdm` 是 10c2 之后新层自己写的，盘上没有一份这样的文件）。
- `window_key` 的答案里 `action` 那一格改名为 `lands_on`：一行的落点可以是菜单行、视口的按键入口、或一条按名字的调用，
  叫 `action` 是把三种说成一种。
- `keymap` 的答案从 `[{combination, action}]` 变成 `[{combination, key, ctrl, shift, alt, landing, lands_on, what}]`：
  它现在答的是那张表自己，而不是"表与菜单两处对不对得上"（一处来源之后，没有第二个来源可比）。
- 没有新增算子名：`--api-json` 仍是 命令行 72 / 界面层 111，schema 仍是 `mmdm.api.next/2`。

## 八、这一票没做的（已记在 `spec.md`）

1. 旧层把控件私有格 dump 成 JSON 的 `live_widgets` 读数（新层每族已有具名读数）。
2. `x`/`y`/`z` 的"拖动中换轴"（新层手势不存指针位置；换轴要么重锚、要么改手势机器）。
3. 空格的含义：旧层在视口里是"确认这条拖拽"，新层是播放开关；确认那一半在 `return`/`keypose` 上。

## 九、留给下一位的四处观察

- 菜单读数少一行：`mmdm_action_view_console` 由窗口在表外搭，`capability_table` 的 `menu` 因此数 30 行而 View 菜单有 21 项。
  补它要同时定下那一行的文案键（今天住在 `view.console`），而包的验收对每个菜单行另有 `action.<后缀>` 与 README 注解键两条判据。
- `GizmoMachine::the_gesture_begins_a_modal_drag` 收的 `ModalDrag::mode` 至今没有人读：一条拖拽是平移还是旋转由
  `spec.handle` 说（`gizmo_handle_is_rotate`）。`71600b03` 之后这一格要么删掉，要么让某处读它，别留着当第二份说法。
- `the_key_widgets()` 的 18 个名字里不含状态栏的语言格（`mmdm_statusbar_language`）：它存在、可点、读数是 `set_language`，
  但 `--smoke-test` 的结构自检看不见它。想让它进自检，就往那份名单里加一行（同时要 `capability_table` 的 `widgets` 那一半跟上）。
- `ask_choice` 的按钮角色仍是 `static_cast<QMessageBox::ButtonRole>(index)`：三个答案时第三个落到 `DestructiveRole`。
  这是 10c2 带进来的，与这一票无关，但它是一个按钮语义的错。
