# 07: 键位、动作与视口手势：界线 b

**What to build:** 键位表与动作表照旧（哪个按键做哪件事由一份声明回答，焦点在文本输入时不进这张表，动作的勾选态与禁用态读同一格）。视口手势照界线 b：`g` 平移拖动、`r` 旋转拖动、`x`/`y`/`z` 锁住正在进行的拖动那一条轴、固定轴骨在 `r` 下静默不动、拾取、标记拖动、相机图形拖动、`enter` 在格子与视口各按各的。

**Blocked by:** 02

**Status:** resolved

- [x] 界线 b 的每一条都成立（同一批手势脚本在两套 GUI 上跑出同一组读数与画面）
- [x] 轴锁的锁定与放弃时机、固定轴骨的静默行为逐条一致
- [x] `enter` 的两种语义各就各位（格子只持有覆盖，写键的是选中的所有行）
- [x] 焦点在文本输入时按键不进键位表
- [x] 票面含「有意为之 / 框架机械工作」清单

分支 `gui-next/07-the-keys-and-the-gestures`。代码 `b749e1b7`、复核后的修正（`bound`/`lands_on` 接表 + `window_key` 送窗口 +
删掉键名副本）与票面见回报里的 sha。

## 做法

- `src/gui_next/keymap.{h,cpp}`（新）：旧树 `keymap.cpp` 的十八行表与它的六个帮手逐字搬过来（键名表、`find_a_key_row`、
  `find_a_key_row_of_a_menu_row`、`key_combination_text`、`key_named` / `key_names_text` / `keymap_text`），再加上两半
  按键入口与 `keymap` 这一条算子。表仍然是唯一那处声明：窗口的按键入口、`keymap` 读数、`window_key` 的两格、菜单行的
  快捷键提示都问它。
- 两半入口，位置与旧树的两处一一对应：
  - **焦点之前**：`MainWindow` 装一个应用级事件过滤器（旧树 `QCoreApplication::installEventFilter` 同处），只接「聚焦的件会
    吃掉的那几行」（字母数字、`space`、`escape`、`return`）——旧树 `the_row_is_taken_from_the_focus` 逐字。
  - **焦点之后**：QML 的根 `SplitView` 上一条 `Keys.onPressed`（`focus: true`），交给 `MainWindow::key_pressed`，答「表接住了」
    才 `event.accepted = true`。对应旧树 `QMainWindow::keyPressEvent` 只在聚焦件没用掉这颗键时到场。
- 两半共用的门（旧树 `eventFilter` 的前三行）：焦点在文本输入里、本窗口的对话框起着、本窗口的菜单开着 → 一颗键都不进表。
- `run_the_key_row` 逐字照旧：`MenuRow` → `trigger(name)`；`ViewportKey` → `call("viewport_key", {key})`；`Call` → `call(target)`。
  视口手势本身一行没碰（票 03 的 `viewport_key`/`viewport_pointer`/`gizmo_mouse`/`view_mouse` 照旧），本票只决定「哪颗键送到那里去」。
- `trigger_action` 落在 `action_table.cpp`（它触发的就是那张表的一行），`keymap` 落在 `keymap.cpp`，两条的声明面都与旧树逐字相同。
- `window_key`（`interface_window.cpp`）三处修正，复核裁决后落地：
  - `bound` / `lands_on` 两格改成 `find_a_key_row(key, ctrl, shift, alt)` 与 `the_landing_name(*row)` 的答案（原来是写死的
    `false`/`""`）——这两格答的是「这张表有没有这个组合」，与这颗键落到哪里无关。
  - 投递改成 `QCoreApplication::sendEvent(the_window, &press)`：送**窗口**，不送聚焦的那一件。于是合成键走 `QQuickWindow`
    自己的投递（先给聚焦件，再沿 item 链上浮），与平台真键同一条路。
  - 那个 include 让文件里原有的 `NamedKey / kNamedKeys / key_of_name / key_named / key_names_text` 副本与本票的头歧义，
    副本删掉（`the_typed_text_of` 保留，它不属于表）。
- `src/gui_next/window_gesture.{h,cpp}`（新）：`the_window_runs` 连同端口小件从 `window.cpp` 搬出来，落回旧树里「产品自己的
  手势」的家。`window.cpp` 由 1327 行降到 1106 行；它这一票新增的只有入口接线。
- 菜单行的快捷键提示：`MenuModel::build_from_the_table()` 用 `find_a_key_row_of_a_menu_row` 把 `shortcut_text` 填上
  （D4：只进模型那一格作文本提示，不设 Quick 的真快捷键）。

**不变式（本票之后成立）：`window_key` 与真键盘走同一条投递路；它不提供任何真键盘没有的捷径。**

## 界线 b 的读数（同一段脚本，两套 GUI 并排）

脚本 `.dsh/scratch/gui-next/round2/g07-keys.py <旧 exe> <新 exe> <目录>`，真窗口、控制端口驱动、不用桌面指针：

```
python .dsh/scratch/gui-next/round2/with_window_lock.py -- \
  python .dsh/scratch/gui-next/round2/g07-keys.py build/mmdm_gui.exe \
  .dsh/wt/r2/g07/build/mmdm_gui_next.exe .dsh/scratch/gui-next/round2/g07-out
```

每个 exe 开三扇窗（按键入口 / 视口自己的键 / 换一扇带固定轴骨的窗），六扇窗全部退出码 0；末行：

```
summary: {"entry_landings_awaiting": [], "entry_landings_same": 26, "entry_landings_total": 26,
          "gesture_cells_same": 30, "gesture_cells_total": 30,
          "states_same": 5, "states_total": 5,
          "keymap_same": true, "unknown_key_refusal_same": true, "picture_same": true,
          "exit_codes": {"old": {"entry": 0, "fixed": 0, "gesture": 0},
                         "new": {"entry": 0, "fixed": 0, "gesture": 0}}}
```

### 1. 哪个按键做哪件事，由一份声明回答

`--call keymap` 的整个输出两套 exe 逐字节相同（3970 字节，`sha256=68217e72686769c84cccc24402ceed30c488e1ef0bafc227a7a9cb43bf12d0f1`），
十八行，每行 `{combination, key, ctrl, shift, alt, landing, lands_on, what}`。

一颗连名字都不认识的键，判词也逐字节相同（那句清单就是 `key_names_text()` 的产物）：

```
old/new: window_key: refusing: 'nope' is not a key this call can press (a single letter, a digit, or one of
         backspace, comma, delete, down, end, enter, escape, home, left, minus, pagedown, pageup, period, return,
         right, space, tab, up); nothing was done
```

**`bound` / `lands_on`（修正后，两套 exe 同一读数）**——这两格答的是表，不是这次的落点：

| 焦点 | 键 | bound | lands_on | landed |
| --- | --- | --- | --- | --- |
| `mmdm_prop_px` | `return` | `true` | `mmdm_action_keypose` | `properties_field` |
| `mmdm_viewport` | `g` | `true` | `viewport_key` | `viewport_key` |
| `mmdm_prop_px` | `g` | `true` | `viewport_key` | `properties_field` |
| `mmdm_prop_px` | `5` / `q` / `tab` | `false` | `""` | `properties_field` |
| `mmdm_prop_px` | `left` | `true` | `mmdm_action_step_back_one` | `""`（格子里什么也没触发） |

**焦点决定进不进表**（读 `window_key` 的 `landed`）：

| 焦点 | 键 | 旧 exe landed | 新 exe landed |
| --- | --- | --- | --- |
| `mmdm_viewport` | `g` / `x` / `z` / `r` / `escape` / `space` | `viewport_key` | `viewport_key` |
| `mmdm_viewport` | `c` | `render_display` | `render_display` |
| `mmdm_viewport` | `return` | `keypose` | `keypose` |
| `mmdm_viewport` | `left` / `right` | `step_frame` | `step_frame` |
| `mmdm_viewport` | `ctrl+z` | `undo` | `undo` |
| `mmdm_viewport` | `delete` | `delete_key`（时间视图没选键，于是什么也没删） | 同左 |
| `mmdm_prop_px` | `5` / `g` / `c` / `q` / `tab` | `properties_field` | `properties_field` |
| `mmdm_prop_px` | `left` | `""`（进格子，没触发调用） | `""` |
| `mmdm_prop_px` | `return` | `properties_field` | `properties_field` |

二十六行全部相同。焦点在格子里时按 `g`/`c`：`viewport_key` 与 `render_display` 一条都没被调用，视口的拖动与 overlay
一个都没动——这就是「不进这张表」的读数。

### 2. 勾选态与禁用态读同一格

`refresh_the_menus()` 一趟读会话的格子（`set_preview` / `switch_physics` / `attach_view` / `switch_panel` /
`render_display`）填 `checked`，同一趟用 `the_row_can_act`（`undo`/`redo` 读历史游标，其余读算子表）填 `enabled`，
一次 `set_the_cells(name, checked, enabled)` 交出去；菜单的 QML 只读这一份模型。动作本身走 `trigger_action`，两套 exe
的判词逐字相同：

| 行 | 旧 exe | 新 exe |
| --- | --- | --- |
| `mmdm_action_view_bones` | `display: gizmo=on grid=on axes=on overlay=off …` | 同左 |
| `mmdm_action_view_grid` | `display: gizmo=on grid=off axes=on overlay=off …` | 同左 |
| `mmdm_action_redo`（无可重做） | `undo stack: there is nothing to redo (depth=2, cursor=2)` | 同左 |
| `mmdm_action_nope` | 拒绝并列出全部三十二个名字 | 同左 |
| `mmdm_action_build_controllers` | `{"model":"#1",…,"constraints":2,"derived":1,…}` | 同左 |

勾/灰的那两格在屏幕上：`ShellMenuBar.qml` 的 `MenuItem` 只绑 `model.checked` / `model.enabled`；行旁的快捷键文字已进
模型的 `shortcut_text` 一格，**画出来**那一行按裁决归票 09。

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

锁定与放弃的时机：`x`/`y`/`z` 落下时把正在跑的拖动连同它手里的候选一起放掉、在同一点像素上按那一条轴重开
（`locked:true, axis:<letter>`）；`escape` 放下拖动（`cancelled:true, candidate:false`）；再按一次 `escape` 仍然什么都没发生。

### 4. 固定轴骨：`r` 下锁轴静默，不拒绝

同一段脚本换一扇窗，模型是给 `content-rich.pmx` 的 bone 1 补一条轴 `(0, 0.6, 0.8)` 的那份（`g06-make-fixed-axis.py`
生成，落在 scratch 里）：

```
old r then x: {"locked": false}      new r then x: {"locked": false}
old r then z: {"locked": false}      new r then z: {"locked": false}
```

——没有判词、没有改动，拖动原样站着（同一个 exe 里换到无固定轴的骨，同样的 `x`/`z` 答 `locked:true`，见上表）。
自由旋转拖动 `r` 两套 exe 一样地转动这根骨（数值见第 5 条的定尺寸对照）。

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

`accepted` 这一格作答的是「按键有没有被接收方接受」，**不是**「有没有触发调用」：格子里那颗回车的 `accepted` 是 `true`
（格子的 `Keys` 处理器确实接住了它），而 `landed` 说明它落在格子自己的确认上、没有落到 `keypose`。旧树同一颗键报
`accepted=false`（`QLineEdit` 让引擎看见它没被接受），那是控件层谁接住这颗键的差别，语义（哪个调用、有没有写键）
两套一致——按「有意为之」记。

同一张画面：同一段手势脚本（`window_focus` → `g` → 拖动 → `x` → 拖动 → `escape` → `r` → 拖动 → `z` → 拖动）在两套
exe 上各画一张 `--picture`，画布取旧树自己那一对（新树 `--canvas 756x543`）：

```
old 756x543 bytes=1232225 sha256=43401b55428dd1d15ca2f16f0ab8ff8245b6af64948c4fd199d7f846d22f1e04
new 756x543 bytes=1232225 sha256=43401b55428dd1d15ca2f16f0ab8ff8245b6af64948c4fd199d7f846d22f1e04
```

逐字节相同：到手的手势姿态也一样。活窗口里同一个像素的射线不同，是因为两套壳的视口像素对由版式决定（旧 702×529，
新的由 QML 版式决定）——这一条按裁决「活画布由 QML 版式决定」，判据是这个定尺寸对照。

## 验收读数

**快档**（`mise run test --tier fast`，两处修正之后重跑）：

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

剩下十四条属于票 08 的窗口表面（`ask_choice` `ask_path` `capability_table` `console` `display_switches` `divider`
`help_about` `help_usage` `panel_switches` `playback` `refresh_widgets` `set_language` `widgets` `window`）。

**真窗口七步**（`python .dsh/scratch/gui-next/round2/seven_steps.py build/mmdm_gui_next.exe windows --shots
.../g07-seven-final`）：

```
STEP1 open          1.8s   pid/port/data root
STEP2 import_pmx    0.1s   add_model content-rich.pmx
STEP3 select_bone   0.1s   bone #1 '左足'
STEP4 scrub_frame   0.1s   open_motion append-keys.vmd 然后 set_frame 12
STEP5 play          0.0s   skipped（票 05 的那一步还没进 WALKED，不是这一票的）
STEP6 type_in_cell  0.6s   window_focus mmdm_prop_px → key 5 → properties → key return → properties
STEP7 close         0.5s   0
EXITCODE: 0 (0x0)
```

截图 `.dsh/scratch/gui-next/round2/g07-seven-shot/step6.png`（窗口自己的 `screenshot` 算子，2560×1600）：px 格是
`5.000000`，状态行 `session: undo_depth=2 undo_cursor=2 physics=on preview=real-time candidate_poses=1`——回车把数写回
格子、没有写键。`mise run lint` 绿。

## 有意为之 / 框架机械工作

### 有意为之（产品语义，必须留着；逐条搬到新树）

1. **一张表**：十八行、行序、每行那句 `what`、三种落点、`viewport_key` 这个名字、按 key+三个修饰位查行、菜单提示走同一张
   表的 `find_a_key_row_of_a_menu_row`、`window_key` 的 `bound`/`lands_on` 两格——逐字搬。
2. **`keymap` 读数**：`combination` 用 `QKeySequence::PortableText` 拼，`landing` 的三种拼法、`lands_on`、`what` 全照旧；
   两套 exe 的整行输出逐字节相同。
3. **两个到场位置**：聚焦的件会吃掉的键（字母数字、`space`、`escape`、`return`）由入口在它之前接住，其余等它让出来。
   理由同旧树：列表的键盘搜索、按钮的空格会吃掉一颗用户想给命令的键。
4. **三道门**：文本输入里不查表；对话框起着不查表；本窗口的菜单开着不查表（旧树的 `activePopupWidget`）。
5. **`run_a_key_row`**：三种落点各自的调用形状逐字照旧，返回的判词照旧不用。
6. **`trigger_action`**：声明面与实现逐字照旧，含「拒绝时列出全部名字」和 `action`/`command`/`landed` 三格。
7. **勾/灰读同一格**：一趟 `refresh_the_menus` 读会话格填 `checked`、读历史游标与算子表填 `enabled`，没有第二处判断。
8. **指针入口**（票 03 已落地，本票只核对）：左/右 = 图形（拾取、手柄、两种结束方式），中键与滚轮 = 视口导航，无键的移动
   = `g`/`r` 拖动的跟随；没有这种拖动时什么都不发。手势的语义仍旧全在 `viewport_key`/`viewport_pointer`/`gizmo_mouse`/
   `view_mouse` 里，这一票没有第二份。
9. **格子里那颗回车的 `accepted` 是 `true`**：它答的是「按键有没有被接收方接受」，新树里格子的 `Keys` 处理器确实接住了
   它；把它写成 `false` 是让读数说谎。

### 框架机械工作（不复刻，理由）

1. `QAction::setShortcut` + `Qt::WidgetShortcut`：旧树里它只是行旁的提示。新树把同一张表的组合写进模型的 `shortcutText`
   一格；真快捷键不复刻——那会变成同一件事的第二条路（D4）。
2. `QApplication::focusWidget()` / `QMainWindow::keyPressEvent` / `isAncestorOf`：那是控件库的焦点链。新树用
   `QQuickWindow::activeFocusItem()`、一个装在应用上的 `QObject` 过滤器，和场景根上的一条 `Keys.onPressed`；
   「这颗键是不是本窗口的」改成问 `QQuickItem::window()`。
3. `QApplication::notify` 对 KeyPress 的「沿父控件重投」：Quick 里对应的是 `QQuickWindow` 的投递沿 item 链上浮。所以
   `window_key` 的合成键送窗口，与真键同一条路。
4. `qobject_cast<QLineEdit/QPlainTextEdit/QTextEdit/QAbstractSpinBox>`：控件类没有了。文本输入改认「带光标与选择的那一件」
   （`cursorPosition` 与 `selectionStart` 两个属性，别的件都没有），从聚焦件沿 `parentItem()` 往上找。
5. `QApplication::activePopupWidget()`：Quick 的弹出层不是另一个窗口。门改成问本窗口自己登记的那四个菜单此刻是否 `visible`。
6. `QShortcut`/`QAction` 的生命周期与菜单行数：新树是模型的四份过滤视图，行数照旧由 `rows_in_the_menu` 报（`mmdm_menu_view`
   22 条不变）。
7. `the_typed_text_of`（一颗键携带的字）留在 `interface_window.cpp` 的 `window_key` 里，没搬：它属于那条调用，不属于表。
8. `the_window_runs` 从 `window.cpp` 搬到 `window_gesture.cpp`：旧树里「产品自己的手势」就在那一份里，而且 `window.cpp`
   已到 1300 行上下——这一票之后 1106 行，票 08/09 有地方长。
9. `print_the_qt_message` 变成 `MainWindow` 的静态成员：入口（`QGuiApplication` 之前）与场景加载两处都要装同一个处理
   函数，一处一份实现。

## 复核裁决的落点

1. `bound`/`lands_on` 写死 → **已修**（见「做法」与第 1 节两张表）。`api-compare` 的 `declared differently` 仍是 0。
2. 菜单行旁的快捷键文字画出来 → **归票 09**，本票只把它填进模型。
3. 结构视图 `left`/`right` 落到退/进一帧 → **交回票 04** 的树（旧 `QTreeWidget` 自己吃掉这两颗键做折叠/展开）。
4. 格子光标与选择（新格子全选、旧不全选，打 `5` 旧得 `50`、新得 `5`）→ **接受为不进 1:1**：语义（哪个调用、有没有写键）
   两边一致。
5. 格子回车的 `accepted` 旧 `false`、新 `true` → **保留 `true`**，按「有意为之」记（第 9 条）。
6. 同一像素两条射线不同 → **接受为「活画布由 QML 版式决定」**，判据是 `--picture --canvas 756x543` 的两份逐字节相同。
7. `window_key` 的合成键直投聚焦件（`left` 死在那里）→ **已修**：送窗口，与真键同一条投递路；票面那句不变式成文于「做法」末尾。
