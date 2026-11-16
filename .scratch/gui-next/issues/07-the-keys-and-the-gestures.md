# 07: 键位、动作与视口手势：界线 b

**What to build:** 键位表与动作表照旧（哪个按键做哪件事由一份声明回答，焦点在文本输入时不进这张表，动作的勾选态与禁用态读同一格）。视口手势照界线 b：`g` 平移拖动、`r` 旋转拖动、`x`/`y`/`z` 锁住正在进行的拖动那一条轴、固定轴骨在 `r` 下静默不动、拾取、标记拖动、相机图形拖动、`enter` 在格子与视口各按各的。

**Blocked by:** 02

**Status:** resolved

- [x] 界线 b 的每一条都成立（同一批手势脚本在两套 GUI 上跑出同一组读数与画面）
- [x] 轴锁的锁定与放弃时机、固定轴骨的静默行为逐条一致
- [x] `enter` 的两种语义各就各位（格子只持有覆盖，写键的是选中的所有行）
- [x] 焦点在文本输入时按键不进键位表
- [x] 票面含「有意为之 / 框架机械工作」清单

分支 `gui-next/07-the-keys-and-the-gestures`，两个提交：代码 `b749e1b7`、票面（本文件）。

## 做法

- `src/gui_next/keymap.{h,cpp}`（新）：旧树 `keymap.cpp` 的十八行表与它的六个帮手逐字搬过来（键名表、`find_a_key_row`、`find_a_key_row_of_a_menu_row`、`key_combination_text`、`key_named` / `key_names_text` / `keymap_text`），再加上两半按键入口与 `keymap` 这一条算子。表仍然是唯一那处声明：窗口的按键入口、`keymap` 读数、菜单行的快捷键提示都问它。
- 两半入口，位置与旧树的两处一一对应：
  - **焦点之前**：`MainWindow` 装一个应用级事件过滤器（旧树 `QCoreApplication::installEventFilter` 同处），只接「聚焦的件会吃掉的那几行」（字母数字、`space`、`escape`、`return`）——旧树 `the_row_is_taken_from_the_focus` 逐字。
  - **焦点之后**：QML 的根 `SplitView` 上一条 `Keys.onPressed`（`focus: true`，没有别的件持键盘时它就是持键盘的那件），交给 `MainWindow::key_pressed`，答「表接住了」才 `event.accepted = true`。对应旧树 `QMainWindow::keyPressEvent` 只在聚焦件没用掉这颗键时到场。
- 两半共用的门（旧树 `eventFilter` 的前三行）：焦点在文本输入里、本窗口的对话框起着、本窗口的菜单开着 → 一颗键都不进表。
- `run_the_key_row` 逐字照旧：`MenuRow` → `trigger(name)`；`ViewportKey` → `call("viewport_key", {key})`；`Call` → `call(target)`。视口手势本身一行没碰（票 03 的 `viewport_key`/`viewport_pointer`/`gizmo_mouse`/`view_mouse` 照旧），本票只决定「哪颗键送到那里去」。
- `trigger_action` 落在 `action_table.cpp`（它触发的就是那张表的一行），声明面与旧树逐字相同；`keymap` 落在 `keymap.cpp`，同样逐字。
- `src/gui_next/window_gesture.{h,cpp}`（新）：`the_window_runs` 连同它的端口小件（`PortWish` / `TheWindowErrands` / `TheDrain` / 端口开关与发布文件）从 `window.cpp` 搬出来，落回旧树里这份「产品自己的手势」的家。`window.cpp` 由 1327 行降到 1106 行，给票 08/09 留出余量；它这一票新增的只有入口接线（装过滤器、`eventFilter`、`key_pressed`）。
- 菜单行的快捷键提示：`MenuModel::build_from_the_table()` 用 `find_a_key_row_of_a_menu_row` 把 `shortcut_text` 填上（D4：只进模型那一格作文本提示，不设 Quick 的真快捷键）。

## 界线 b 的读数（同一段脚本，两套 GUI 并排）

脚本 `.dsh/scratch/gui-next/round2/g07-keys.py <旧 exe> <新 exe> <目录>`，真窗口、控制端口驱动、不用桌面指针：

```
python .dsh/scratch/gui-next/round2/with_window_lock.py -- \
  python .dsh/scratch/gui-next/round2/g07-keys.py build/mmdm_gui.exe \
  .dsh/wt/r2/g07/build/mmdm_gui_next.exe .dsh/scratch/gui-next/round2/g07-out
```

每个 exe 开三扇窗（按键入口 / 视口自己的键 / 换一扇带固定轴骨的窗），全部退出码 0；末行：

```
summary: {"entry_landings_same": 21, "entry_landings_total": 21,
          "gesture_cells_same": 30, "gesture_cells_total": 30,
          "states_same": 5, "states_total": 5,
          "keymap_same": true, "picture_same": true,
          "exit_codes": {"old": {"entry": 0, "fixed": 0, "gesture": 0},
                         "new": {"entry": 0, "fixed": 0, "gesture": 0}}}
```

### 1. 哪个按键做哪件事，由一份声明回答

`--call keymap` 的判词两套 exe 逐字节相同：十八行，每行 `{combination, key, ctrl, shift, alt, landing, lands_on, what}`；
两边都是 3836 字节，`sha256=8219ff7cffa20f87b03c735e26c36016d8540946b759bc9bf0c8d968bf1e10d4`。
焦点的位置决定这一颗键进不进表，读的是 `window_key` 的 `landed`（这次按键最后跑的是哪条算子）：

| 焦点 | 按的键 | 旧 exe landed | 新 exe landed |
| --- | --- | --- | --- |
| `mmdm_viewport` | `g` | `viewport_key` | `viewport_key` |
| `mmdm_viewport` | `x` / `z` / `r` / `escape` | `viewport_key` | `viewport_key` |
| `mmdm_viewport` | `c` | `render_display` | `render_display` |
| `mmdm_viewport` | `return` | `keypose` | `keypose` |
| `mmdm_prop_px`（文本输入） | `g` | `properties_field` | `properties_field` |
| `mmdm_prop_px`（文本输入） | `c` | `properties_field` | `properties_field` |
| `mmdm_prop_px`（文本输入） | `5` | `properties_field` | `properties_field` |
| `mmdm_prop_px`（文本输入） | `return` | `properties_field` | `properties_field` |

二十一对全部相同。焦点在格子里时按 `g`/`c`：`viewport_key` 与 `render_display` 一条都没被调用（`landed` 是格子自己的那条），视口的拖动与 overlay 也一个都没动——这就是「不进这张表」的读数。

### 2. 勾选态与禁用态读同一格

`refresh_the_menus()` 一趟读会话的格子（`set_preview` / `switch_physics` / `attach_view` / `switch_panel` / `render_display`）填 `checked`，同一趟用 `the_row_can_act`（`undo`/`redo` 读历史游标，其余读算子表）填 `enabled`，一次 `set_the_cells(name, checked, enabled)` 交出去；菜单的 QML 只读这一份模型。动作本身走 `trigger_action`，两套 exe 的判词逐字相同：

| 行 | 旧 exe | 新 exe |
| --- | --- | --- |
| `mmdm_action_view_bones` | `display: gizmo=on grid=on axes=on overlay=off …` | 同左 |
| `mmdm_action_view_grid` | `display: gizmo=on grid=off axes=on overlay=off …` | 同左 |
| `mmdm_action_redo`（无可重做） | `undo stack: there is nothing to redo (depth=2, cursor=2)` | 同左 |
| `mmdm_action_nope` | 拒绝并列出全部三十二个名字 | 同左 |
| `mmdm_action_build_controllers` | `{"model":"#1",…,"constraints":2,"derived":1,…}` | 同左 |

勾/灰的那两格在屏幕上：菜单的 `MenuItem` 只绑 `model.checked` / `model.enabled`（`ShellMenuBar.qml`），模型这头一票只补了 `shortcut_text`；格子本身的读数要等票 08 的 `capability_table`（它以 `shortcut` 与标签报同一张表），见「剩下的」。

### 3. `g` / `r` / `x` / `y` / `z`、拾取、视口导航：读数逐格相同

`viewport_key` 与 `viewport_pointer` 直接驱动（十五格 × 两扇窗 = 三十格，全部相同）：

```
press_r            old={"gesture": "rotate", "ok": true}                     new=same
lock_x             old={"axis": "x", "gesture": "rotate", "locked": true}    new=same
lock_z             old={"axis": "z", "gesture": "rotate", "locked": true}    new=same
escape             old={"cancelled": true, "candidate": false}               new=same
escape_again       old={"cancelled": true, "candidate": false}               new=same   （没有拖动时再说一次，什么也不做）
space / space_again old={"playing": true} / false                            new=same
return             old={} （viewport_key 拒绝：写键的是 keypose）            new=same
press_g            old={"gesture": "translate", "ok": true}                  new=same
lock_y             old={"axis": "y", "gesture": "translate", "locked": true} new=same
pick               old={"axis": "translate_y", "ok": true}                   new=same
pick_release       old={} （没有拖动时的 release，什么也不做）               new=same
navigate           old={"gesture": "none"} → move {"gesture": "orbit"} → release {"gesture": "none"}
```

锁定与放弃的时机：`x`/`y`/`z` 落下时把正在跑的拖动连同它手里的候选一起放掉、在同一点像素上按那一条轴重开（`locked:true, axis:<letter>`）；`escape` 放下拖动（`cancelled:true, candidate:false`）；再按一次 `escape` 仍然什么都没发生。两次 `x`/`z` 之间没有「已经锁过就不锁」的分支，读数两次都是 `locked:true`。

### 4. 固定轴骨：`r` 下锁轴静默，不拒绝

同一段脚本换一扇窗，模型是给 `content-rich.pmx` 的 bone 1 补一条轴 `(0, 0.6, 0.8)` 的那份（`g06-make-fixed-axis.py` 生成，落在 scratch 里）：

```
old r then x: {"locked": false}      new r then x: {"locked": false}
old r then z: {"locked": false}      new r then z: {"locked": false}
```

——没有判词、没有改动，拖动原样站着（同一个 exe 里换到无固定轴的骨，同样的 `x`/`z` 答 `locked:true`，见上表）。自由旋转拖动 `r` 两套 exe 一样地转动这根骨（旧 `[0, -0.141272634, -0.188363522, 0.971885502]`，新 `[0, -0.135840297, -0.181120381, 0.974034309]`——同一个像素在两种版式下是不同的射线，数值见第 5 条的定尺寸对照）。

### 5. `enter` 两种语义，与同一张画面

格子里的回车（骨 `左足`，第 12 帧，两次都是 `landed=properties_field`）：

```
state_after_cell2   old={"candidate_poses": 2, "frame": 12, "undo_depth": 2, "undo_cursor": 2}
                    new=同左                       （覆盖在手里，一次撤销都没产生 = 没写键）
```

视口的回车（`landed=keypose`，选中的骨换成一棵不靠 IK 的 `全ての親`）：

```
state_after_enter2  old={"candidate_poses": 0, "frame": 12, "undo_depth": 3, "undo_cursor": 3}
                    new=同左                       （键写下去了：覆盖被消费，撤销 2→3）
```

同一颗回车在 `左足` 上被 IK 挡住，两套 exe 的判词逐字相同：`keypose: refusing to write a key on '左足' at frame
12: its local rotation at this frame is produced by the model's own IK '左足ＩＫ' (target '左足首'), which this motion
has switched on at this frame. …`

同一张画面：同一段手势脚本（`window_focus` → `g` → 拖动 → `x` → 拖动 → `escape` → `r` → 拖动 → `z` → 拖动）
在两套 exe 上各画一张 `--picture`，画布取旧树自己那一对：

```
old 756x543 bytes=1232225 sha256=43401b55428dd1d15ca2f16f0ab8ff8245b6af64948c4fd199d7f846d22f1e04
new 756x543 bytes=1232225 sha256=43401b55428dd1d15ca2f16f0ab8ff8245b6af64948c4fd199d7f846d22f1e04
```

逐字节相同：到手的手势姿态也一样（同一个画布上，同一个像素是同一条射线）。

## 验收读数

**快档**（`mise run test --tier fast`，提交后重跑）：

```
counts: cases=92 passed=92 failed=0 errored=0 skipped=0 unknown=0 => green
```

**算子表**（`python .dsh/scratch/gui-next/api-compare.py build/mmdm_gui.exe <新 exe>`）：

```
operators: old=114 new=100
missing in the new front end: 14        （keymap 与 trigger_action 已不在其中）
only in the new front end: 0
declared differently: 0
```

剩下十四条属于票 08 的窗口表面（`ask_choice` `ask_path` `capability_table` `console` `display_switches`
`divider` `help_about` `help_usage` `panel_switches` `playback` `refresh_widgets` `set_language`
`widgets` `window`）。

**真窗口七步**（`python .dsh/scratch/gui-next/round2/seven_steps.py build/mmdm_gui_next.exe windows --shots
.../g07-seven-tip`）：

```
STEP1 open          1.5s   pid/port/data root
STEP2 import_pmx    0.2s   add_model content-rich.pmx
STEP3 select_bone   0.1s   bone #1 '左足'
STEP4 scrub_frame   0.2s   open_motion append-keys.vmd 然后 set_frame 12
STEP5 play          0.0s   skipped（票 05 的那一步还没进 WALKED，不是这一票的）
STEP6 type_in_cell  0.4s   window_focus mmdm_prop_px → key 5 → properties → key return → properties
STEP7 close         0.5s   0
EXITCODE: 0 (0x0)
```

截图 `.dsh/scratch/gui-next/round2/g07-seven-shot/step6.png`（窗口自己的 `screenshot` 算子，2560×1600）：px 格是
`5.000000`，状态行 `session: undo_depth=2 undo_cursor=2 physics=on preview=real-time candidate_poses=1`——回车把数
写回格子、没有写键。`mise run lint` 绿。

## 有意为之 / 框架机械工作

### 有意为之（产品语义，必须留着；逐条搬到新树）

1. **一张表**：十八行、行序、每行那句 `what`、三种落点、`viewport_key` 这个名字、按 key+三个修饰位查行、菜单提示走同一张表的 `find_a_key_row_of_a_menu_row`——逐字搬。等价处：一处没改。
2. **`keymap` 读数**：`combination` 用 `QKeySequence::PortableText` 拼（`Ctrl+Shift+Z` 这类写法），`landing` 的三种拼法、`lands_on`、`what` 全照旧；两套 exe 的这行文字逐字节相同。
3. **两个到场位置**：聚焦的件会吃掉的键（字母数字、`space`、`escape`、`return`）由入口在它之前接住，其余等它让出来。理由同旧树：列表的键盘搜索、按钮的空格会吃掉一颗用户想给命令的键。
4. **三道门**：文本输入里不查表；对话框起着不查表；本窗口的菜单开着不查表（旧树的 `activePopupWidget`）。
5. **`run_a_key_row`**：三种落点各自的调用形状（`trigger` 一行菜单、`viewport_key` 带 `key`、裸名字一条调用）逐字照旧，返回的判词照旧不用。
6. **`trigger_action`**：声明面与实现逐字照旧，含「拒绝时列出全部名字」和 `action`/`command`/`landed` 三格。
7. **勾/灰读同一格**：一趟 `refresh_the_menus` 读会话格填 `checked`、读历史游标与算子表填 `enabled`，没有第二处判断。
8. **指针入口**（票 03 已落地，本票只核对）：左/右 = 图形（拾取、手柄、两种结束方式），中键与滚轮 = 视口导航，无键的移动 = `g`/`r` 拖动的跟随；没有这种拖动时什么都不发。手势的语义仍旧全在 `viewport_key`/`viewport_pointer`/`gizmo_mouse`/`view_mouse` 里，这一票没有第二份。

### 框架机械工作（不复刻，理由）

1. `QAction::setShortcut` + `Qt::WidgetShortcut`：旧树里它只是行旁的提示，键盘另有一条路（注释里写着「不是第二条进同一个调用的路」）。新树把同一张表的组合写进模型的 `shortcutText` 一格；真快捷键不复刻——那会变成同一件事的第二条路（D4）。
2. `QApplication::focusWidget()` / `QMainWindow::keyPressEvent` / `isAncestorOf`：那是控件库的焦点链。新树用 `QQuickWindow::activeFocusItem()`、一个装在应用上的 `QObject` 过滤器，和场景根上的一条 `Keys.onPressed`；「这颗键是不是本窗口的」改成问 `QQuickItem::window()`。
3. `qobject_cast<QLineEdit/QPlainTextEdit/QTextEdit/QAbstractSpinBox>`：控件类没有了。文本输入改认「带光标与选择的那一件」（`cursorPosition` 与 `selectionStart` 两个属性，别的件都没有），从聚焦件沿 `parentItem()` 往上找。
4. `QApplication::activePopupWidget()`：Quick 的弹出层不是另一个窗口。门改成问本窗口自己登记的那四个菜单此刻是否 `visible`。
5. `QShortcut`/`QAction` 的生命周期与菜单行数：新树是模型的四份过滤视图，行数照旧由 `rows_in_the_menu` 报（`mmdm_menu_view` 22 条不变）。
6. `the_typed_text_of`（一颗键携带的字）留在 `interface_window.cpp` 的 `window_key` 里，没搬：它属于那条调用，不属于表。
7. `the_window_runs` 从 `window.cpp` 搬到 `window_gesture.cpp`：旧树里「产品自己的手势」就在那一份里，而且 `window.cpp` 已到 1300 行上下——这一票之后 1106 行，票 08/09 有地方长。
8. `print_the_qt_message` 变成 `MainWindow` 的静态成员：入口（`QGuiApplication` 之前）与场景加载两处都要装同一个处理函数，一处一份实现。

## 剩下的（都不在这一票的文件边界里，需要裁决）

1. `window_key` 的 `bound` 与 `lands_on` 两格在 `interface_window.cpp` 里写死成 `false`/`""`；旧树这两格是 `find_a_key_row` + `the_landing_name` 的答案。读数对照：格子聚焦时按 `return`，旧答 `bound=true, lands_on=mmdm_action_keypose`，新答 `bound=false, lands_on=""`（两边的 `landed` 都是 `properties_field`）。声明面没差，所以 `api-compare` 不会红。修法是把那两格接到本票的两个函数上，两行，在那个文件里。
2. 菜单行旁的快捷键提示已经在模型里，`ShellMenuBar.qml` 的四个 delegate 还只画 `model.label`。要让它在屏幕上出现，每个 delegate 一行：`text: model.shortcut.length ? model.label + "\\t" + model.shortcut : model.label`。那份 QML 不在这一票的文件边界里。
3. 结构视图的左右方向键：旧 `QTreeWidget` 自己吃掉它们（折叠/展开），新的 QML 树只自己答 `Up/Down/PageUp/PageDown/Home/End/Delete`，于是 `left`/`right` 落到表上变成「退/进一帧」。这是票 04/05 的树该不该答这两颗键的事。
4. 格子的光标与选择：`window_focus` 让新格子全选、旧格子不全选，所以往 px 里打 `5`，旧得 `50`、新得 `5`；旧格子的校验器把字母挡在门外（候选随之落下），新格子不设校验器（按界线 d「打进去什么就是什么」）于是保住候选。数值差来自这两处，语义（哪个调用、有没有写键）两套一致；规格里光标与选择明说不进 1:1。
5. 格子里那颗回车的 `accepted`：旧 `false`（`QLineEdit` 让引擎看见它没被接受），新 `true`（格子的 `Keys` 处理器接了）。两边都落在格子自己的确认上。
6. 真窗口里同一像素的两条射线不同（两套壳的视口像素对不一样：旧 702×529，新的由 QML 版式决定），所以自由拖动的数值并排时不同；定尺寸的对照（`--picture --canvas`）逐字节相同，见第 5 条。
