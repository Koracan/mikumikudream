# 05: 键位表与带修饰键的按键入口

**What to build:** 一份键位表，两个读者：菜单项据此设置快捷键，另有一条可被脚本调用的按键入口（带 ctrl / shift / alt）把按键交给窗口。第一批就三行：撤销、重做、播放/暂停。撤销与重做在栈空时按键得到一句点名的话；菜单项的可按状态读撤销栈深度。焦点在文本输入框时按键归输入框。

**Blocked by:** 01 词汇表与决定

**Status:** done（实现 commit `8460c469`，合入 main 时 rebase）

- [x] 一份键位表同时喂菜单快捷键与按键入口；两处不各写一份
- [x] Ctrl+Z 撤销一步、Ctrl+Shift+Z 重做一步；窗口与无窗口两条路都成立
- [x] 撤销栈空时按键得到点名的话，而不是静默无事发生
- [x] 撤销/重做菜单项在栈空时可见地不可用，栈非空时可用
- [x] 焦点在文本输入框时按键归输入框：打字不会触发快捷键
- [x] 既有视口专用的按键入口保持原样（只管视口里的手势键）

## Comments

**表住在界面层**（`src/gui/keymap.{h,cpp}`）：它的两个读者都在界面层（菜单项与窗口那条按键入口），表里那一列
点的是 `app_actions()` 的稳定名。算子层不读它 —— 没有窗口的前端照样撤销 / 重做（`undo` / `redo` 两条会话
算子），所以键位表是窗口的输入，不是会话的事实。

三行：`ctrl+z` → `mmdm_action_undo`、`ctrl+shift+z` → `mmdm_action_redo`、`ctrl+p` → `mmdm_action_play_pause`。
播放 / 暂停那一行顺带补了一条菜单行（View 菜单末尾，新算子 `play_pause`：开合窗口那一拍；它不改编辑数据）——
不补它，那张表就有一行只有一个读者。`Space` 没有拿来做播放 / 暂停：它是视口那条按键入口的（模态拖拽确认），
这一票不许动它。

两个读者怎么分工：菜单项 `setShortcut` 只把组合**显示**在菜单里（快捷键上下文 `Qt::WidgetShortcut`，
只有菜单自己有焦点时才派发）；激活只有窗口那一条按键入口（`MainWindow::keyPressEvent` / `deliver_the_key`）。
理由是第 3 与第 4 条同时成立只有这一种形状：栈空时撤销那一行是灰的，而 Qt 不派发灰项的快捷键 —— 若快捷键
也是激活路径，栈空那一下就会静默，与"按键得到点名的一句话"直接冲突。一处事实仍然只有一处：两处都读那张表，
`keymap` 读数把"表说要按什么"与"菜单项此刻真的带着什么"并排交出来。

按键怎么走（`MainWindow::deliver_the_key`）：先交给焦点控件；它收下了（打字、它自己的 Ctrl+Z），这个键就归它，
窗口一个字不问；它不收下才冒上来，窗口才按键位表问一次 —— 与真的按一下走的是同一条路。焦点在文本输入框时
窗口不查表（`the_focus_is_a_text_input`：QLineEdit / QPlainTextEdit / QTextEdit / QAbstractSpinBox），这就是词汇表
里"不进这张表"那句。

控制台的焦点是窗口自己管的：打开控制台把键盘接到它的输入行，关掉它还给视口（只在开合那一下做，不是每次结论 ——
否则用户正打字的那一格会被一次重画抢走焦点）。

"一次调用一行账"怎么满足：键位表那一行落的、与焦点控件自己收下的那一下落的，都是内层那一行；两者都没落时
这一条落它自己一行台账（`note_what_this_call_did` / `note_refusal`）。

**验收**：判据全在 `tests/test_195_the_keymap_and_the_window_key.py`，一次真窗口（offscreen，1 次冷启）加一台
没有窗口的宿主（`mmdm --session start` 的控制端口）。读的都是产品自报的格子：`keymap` 读数、每次按键的答案、
会话状态文档的 `undo_depth` / `undo_cursor`、探针的 `[MENU]` 行，以及那句点名的拒绝。

- 第 1 条：`keymap` 三行、每行都点名一个菜单行（`menu` / `menu_target` 非空）且那个菜单项真的带着同一个组合
  （`same_combination` 全真；`Ctrl+Z` / `Ctrl+Shift+Z` 逐字）；再按那三个键，答案里的 `landed` 与表里那一行的
  `menu_target` 逐行相同 —— 两个读者说的是同一件事。
- 第 2 条：窗口那条路：一次编辑后 `1/1`，`ctrl+z` 之后 `1/0`，`ctrl+shift+z` 之后 `1/1`（深度 / 游标）。
  没有窗口那条路：同一串会话算子（`open_model` / `open_motion` / `select_bone` / `keypose` / `undo` / `redo`）
  在那台宿主上得到同一组游标。
- 第 3 条：栈空时按 `ctrl+z` / `ctrl+shift+z` 是一次拒绝，那句话点名了按的键（`ctrl+z`）与没做成的事（`undo`），
  游标与深度一个不动。
- 第 4 条：`keymap` 读数里撤销 / 重做两行的 `menu_row_enabled` 在三个栈状态上分别是空 0/0、有一条在上面 1/0、
  撤销之后 0/1；探针 `[MENU]` 行在跑完时读到同一格。
- 第 5 条：打开控制台把键盘接到 `mmdm_console_input`：打两个字符进得去（`focus_input_chars` 1 → 2）且那两个键
  `keymap_consulted=false`；在输入行上按 `ctrl+z` 是**输入框自己的**撤销（它自己那几个字回到 0），会话的栈一格不动；
  关掉控制台之后同一个键又落到 `undo`（同一个键、同一份会话，焦点换了结论就换）。
- 第 6 条：`viewport_key` 的 g / escape 照旧（`pointer_grab` / `pointer_cancel`）；窗口那条入口把 g / escape 原样
  交给视口（`keymap_consulted=false`、`taken_by_the_focus_widget=true`），一个字都没往键位表里塞。

**动了别人的判据（点名）**：
- `tests/test_59_window_wiring.py`：`ACTIONS` 与 `ACCOUNT_LINE` 是那张菜单表的手抄件 —— 合法新增一行**要**跟着改
  这份表（它判的正是"菜单里每一行都接上了、各落一行"，新行不进表就没人看着它）。新增 `mmdm_action_play_pause`
  （0 行会话账、1 行前台账）。同一支里"每一行都按得动"那一条把撤销 / 重做排开：它们的可按状态现在读撤销栈
  （栈空时本来就该是灰的），那一格由 test_195 从三个栈状态上判。`registry_operators()` 从 `mmdm.exe --api-json`
  改成读窗口那个程序的表（`account_declaration_support.the_operator_face()`，那一跑本来就在读它）：菜单是窗口的菜单，
  它落的算子要在有这个菜单的那个程序里存在，而命令行那一份没有界面层。
- `tests/window_ledger.py`：新模块登记一笔预算（1 次窗口冷启动）与它为什么留在有窗口那一档。
- `AppAction` 没加字段（只是表尾多一行），所以 `test_32` 那类表形状判据没有牵动：它那张"哪些算子回答上下文够不够"
  的表是从 `interface_layer_operators()` 长出来的，新算子自动在里面。

**判不了 / 偏离**：
- "按住 Ctrl 敲 Z 时菜单项自己被 Qt 派发"那一拍判不了：脚本驱动不出 Qt 的快捷键表（`sendEvent` 到控件不经过它），
  而这一票的激活本来就只走窗口按键入口。判到的是"菜单项带着那个组合"（读数）与"那个键落在那一行上"（行为）。
  重新立的条件：产品有一个真按键投进窗口的入口。
- `Space` 归视口（模态确认）这一条没有本票的判据 —— 它在手势那一族里；这一票只判"窗口入口不抢视口的键"。
- 一次并行快档（`-j 8`）里 `test_156` 的 axes-off 那一臂崩过一次（0xC0000005、输出为空、真窗口/`--shot`）。
  这一票新增的任何一行都不在该臂的路径上（它只调 `render_display`，不碰控制台、不碰按键，也没有一次
  `apply_view_flags` 的跳变）：同一臂单跑是绿的，第二次整跑 1473/1473 全绿。记在这里而不是当成绿。
