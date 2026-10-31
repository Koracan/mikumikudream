# 03: 焦点在哪儿，手势的键都到得了

**What to build:** 键位表收下回车、Esc 与三个换轴键，落点仍是那一处手势入口；窗口在焦点控件之前把它们收下。回车那一行今天已经在表里，只是窗口故意把它退还给视口——收回来时顺序不变：先结束这一条拖拽，再落键。空格不搬，仍旧是控件自己的键。

**Blocked by:** 无

**Status:** resolved

- [x] 焦点停在结构视图、选中一行之后按回车：这一帧的键写成了，答案点名走了键位表那一行
- [x] 同一个焦点下按 Esc：候选姿态丢掉，撤销栈两格不动
- [x] 同一个焦点下按 x / y / z：轴换了，且答案点名换成了哪一根
- [x] 焦点在文本输入框时这几个键仍归输入框：什么都没起
- [x] 焦点在视口时行为与今天逐格相同（既有判据不红）
- [x] 空格没有进表：在结构视图里按空格不写键（树自己的行为照旧）
- [x] 回车那一下的顺序：拖拽先结束、键后写——答案里那两格能分别读到

## 今天的样子

回车、空格、Esc、x/y/z 都在 `Viewport::keyPressEvent` 里（`src/gui/viewport.cpp:844-883`）；`src/gui/shell.cpp:779` 明写 return 归视口、窗口这条入口不派发。焦点在结构视图时 `QTreeWidget` 会吃掉回车与可打印字符，于是手势起得来、收不了。

## 判不了什么

- "焦点真的停在结构视图那一行"要等 04 那一格；本票与 04 联测才是完整形状，单跑时焦点经 04 的接缝交过去，没有接缝时按代理焦点判并在票里写明。

## Comments

### 做了什么

键位表（`src/gui/keymap.cpp`）多了四行：`escape` 指向 `mmdm_action_gizmo_cancel`，`x` / `y` / `z` 三行
指向同一个 `mmdm_action_gizmo_axis`（按的是哪个键由按键自己说）。回车那一行没动，它的动作仍是
`mmdm_action_keypose`。表里另有一处回答"这一行是不是手势行、是哪一种"：`the_row_is_a_gesture_key(row, &which)`
（`GestureKey` 五档），窗口那条按键入口与它的过滤器都读它，答案里那一格由 `gesture_key_name` 说。

视口（`src/gui/viewport.cpp` / `.h`）：手势入口收拢成一处 `the_gesture_key_arrived(GestureKey, axis_key)` ——
起手势（g / r，原来的 `start_the_gesture` 变成它的私有帮手）、结束拖拽后落键（回车）、丢候选（Esc）、
换轴（三行一个动作，换成哪一根由按下的那个键说）都从这一处走。它回两格：这一下之后这条手势沿着哪一根轴
（空 = 视平面）与这一下有没有把手上那条拖拽结束。`Viewport::keyPressEvent` 只剩空格那一支（"空格不搬"）。

窗口（`src/gui/shell.cpp`）：`the_key_arrived` 里"回车还给视口"那一条（`the_viewport_took_the_key`）
删掉——手势行一律交给那一处手势入口，答案多三格 `gesture` / `gesture_axis` / `gesture_drag_ended`
（`MainWindow::KeyDelivery` 多三格）。回车的顺序在入口里：先 `gizmo_->release()`（`drag_ended=true`），
再走窗口那条 `mmdm_action_keypose` 动作，所以答案里"这一下结束了一条拖拽"与"落的是写键那一条命令"
两格能分别读到。`MainWindow::eventFilter` 认的仍是手势行（原来的 `the_row_starts_a_gesture` 换成
`the_row_is_a_gesture_key`），文本输入框那一格不派发。

### 判据在哪

新模块 `tests/test_250_the_gesture_keeps_its_keys_wherever_the_focus_is.py`（10 例，全绿），`tests/window_ledger.py`
里有一行预算（1）。一次离屏窗口走完整串：先把键盘交给结构视图（04 的 `window_focus`），于是**每一下都发生在
"焦点不在视口"这件事上**。每条断言读的都是产品自报的那几格（键位表读数、每次按键的答案、`state` 的
frame / candidate_poses / gesture_bones / 选中 / undo 两格、`row_model` 那一行的 key_frames）：

1. 一 → `test_the_table_carries_the_return_the_escape_and_the_three_axis_keys`：回车 / Esc / x / y / z 各恰一行
   （都按不带修饰键的那一种按法数，`ctrl+z` 与 `ctrl+shift+z` 是另外两个键）；三个换轴键指向同一个动作，
   而它与 g / r 的动作不是同一个；Esc 与回车不是同一行。反证 `test_a_doctored_keymap_reading_is_caught`：
   复制一行 / 抽掉 Esc / 三个换轴键各指一处 / Esc 落到写键那一行，判据红。
2. 二 → `test_the_return_writes_the_key_while_the_structure_view_holds_the_keyboard`：答案说走了表、落到表里
   回车那一行、这一下是 `confirm`、它结束了一条拖拽、`landed` 是 `keypose`（不是松手那一步）、焦点控件
   没把键收走、焦点是结构视图；行模型里骨 0 这一帧有了键（帧号是会话自己报的 `frame` 那一格），撤销栈
   从"点完那一行"那里涨一格、候选归零。
3. → `test_the_drag_held_a_candidate_and_the_return_did_not_leave_it_behind`：按之前那一条拖拽握着 1 个候选
   （骨 0 的名字来自资产），拖拽本身没动撤销栈。
4. 三 → `test_the_escape_drops_the_candidate_and_writes_nothing`：答案说走了表、落到 Esc 那一行、这一下是
   `cancel`；候选归零、撤销栈两格不动、行模型那一行的键一个没多。
5. 四 → `test_the_three_axis_keys_name_the_axis_that_was_pressed`：三次按下的答案点名 `x` / `y` / `z`、
   三个名字互不相同、动作都是表里那一格；按完再挪一下仍被接住（这条手势还活着），最后 Esc 收干净。
   反证 `test_a_doctored_axis_answer_is_caught`：答案抹掉轴 / 换成另一根 / 没问表 / 手势名不对，判据红。
6. 五 → `test_the_space_key_is_not_in_the_table_and_writes_nothing`：表里没有 `space` 那一行；在结构视图里
   按空格：没问表、没有动作 / 没有落地 / 没有手势、会话那几格与按之前一样、行模型没有多出键。
7. 五之二 → `test_a_text_input_keeps_these_keys_and_nothing_starts`：焦点在控制台输入行时回车 / Esc / x
   都归输入框（`keymap_consulted` 假、没有动作 / 落地 / 手势、x 打出 1 个字、候选 0、那一行没有多出键）。
   反证 `test_a_doctored_input_answer_is_caught`。
8. 六（票面第五条）→ 焦点在视口时逐格相同：由既有的那几个模块判（`test_195` / `test_247` / `test_160`，
   那里焦点一直在视口、全绿），本模块不重复一遍。

期望值来自资产（骨 0 是 センター）与票面（"各占一行"、"换轴三行指向同一个动作"、"先结束这一条拖拽、
再落键"），帧号与会话那几格来自产品自己的读数。

既有判据改了一条：`tests/test_195_the_keymap_and_the_window_key.py` 的第六条。它原来判"Esc 不在表里、由
视口控件自己收下（`keymap_consulted` 假、`taken_by_the_focus_widget` 真）"——那正是这张票要反过来的一件事，
按 test-disciplines 第 0 节第 4 条改判同一件事的正面：g 与 Esc 各判一次"走了表、落到表里那一行、答案是
哪一种手势（`translate` / `cancel`）、焦点控件没有把键收走"。没有变松：两条路各判一次，每条都多了一格
`gesture` 与一格"焦点控件没收走"。

### 先红后绿

坏法一「这一票之前：表里没有这几行，焦点也不在视口时按不下去」——把九份 `src/gui/` 文件还原成基线提交
那一份（从副本还原，跑完从副本装回），重建后跑同一份判据：`passed 0, failed 0, errored 10`
（`build/test-results/20261027T103424Z-pattern-j4.txt`），十条都停在同一处：

```
[ERROR] test_250_...TheGestureKeepsItsKeysTest.test_the_return_writes_the_key_while_the_structure_view_holds_the_keyboard: AssertionError: the keyboard could not be handed to the structure view ({'ok': False, 'refused': True, 'said': 'UnknownOperatorError: [FAIL] unknown operator: window_focus'}): every criterion of this module is about that focus
```

坏法二「回车还给视口 + 表里没有 Esc 与换轴那三行」（只动产品，不动判据）：在 `the_key_arrived` 里把
`the_viewport_took_the_key` 那一条装回去（回车不再交给手势入口），并从 `keymap.cpp` 抽掉 Esc 与 x / y / z
四行，重建后同一份判据（`build/test-results/20261027T103546Z-pattern-j4.txt`）：

```
[RESULT] passed 3, failed 6, errored 1, skipped 0, unknown 0
[FAIL] test_250_...test_the_return_writes_the_key_while_the_structure_view_holds_the_keyboard: the answer says this Return did not end the drag it was in ({'action': 'mmdm_action_keypose', 'command': 'return', 'focus': 'mmdm_structure_tree', 'focus_input_chars': -1, 'focus_is_a_text_input': False, 'gesture': '', 'gesture_axis': '', 'gesture_drag_ended': False, 'has_window': True, 'key': 'return', 'keymap_consulted': True, 'landed': 'keypose', 'surface': 'window_key', 'taken_by_the_focus_widget': False}): a drag only holds a candidate pose, the Return is what ends it
[FAIL] test_250_...test_the_table_carries_the_return_the_escape_and_the_three_axis_keys: the keymap holds 0 row(s) for the key 'z' ([]): one key is one thing declared once
[FAIL] test_250_...test_the_escape_drops_the_candidate_and_writes_nothing: the keymap holds 0 row(s) for the key 'escape' ([]): this criterion needs exactly one, and a key is one thing declared once
[FAIL] test_250_...test_the_three_axis_keys_name_the_axis_that_was_pressed: the keymap holds 0 row(s) for the key 'x' ([]): this criterion needs exactly one, and a key is one thing declared once
[FAIL] test_250_...test_a_text_input_keeps_these_keys_and_nothing_starts: the session holds 1 candidate pose(s) on ['センター'] after the 'x' key that belongs to the input
```

（第三条值得读一遍：那个坏法下这一帧的键**照样写成了**（`landed` 仍是 `keypose`），写出来的字节与正解
一样——两件事的先后只剩答案里那两格说得清，这正是票面要那两格的理由。）

装回副本、重建之后同一条命令绿：`passed 10, failed 0, errored 0, skipped 0, unknown 0`
（`build/test-results/20261027T104530Z-pattern-j4.txt`，这一趟就是本提交的树）；`test_195` 同树
`passed 14, failed 0`，`test_247` `passed 9, failed 0`，`test_160` / `test_201` / `test_198` /
`test_196` / `test_192` / `test_193` / `test_202` / `test_203` / `test_191` / `test_213` /
`test_214` / `test_194` / `test_204` / `test_211` / `test_212` / `test_59` / `test_61` /
`test_62` / `test_64` / `test_66` / `test_16` / `test_18` / `test_87` / `test_124` /
`test_126` / `test_134` / `test_183` / `test_199` 全是 0 failed。

### 判不了什么

- **"回车那一下两件事谁先谁后"**：答案里那两格（`gesture_drag_ended` 与 `landed`）能分别读到，但两格的先后
  不由读数分别出来——松手那一步不落自己的账（一次调用只落一行，产品自己那条判词会拒绝两行的调用），所以
  把顺序倒过来写，答案里同样是这两格。判的是"同一份答案里两件事都发生过"。
- **空格那一下是不是真的被结构视图吃掉了**：按键交给焦点控件之后它怎么处置没有读数（`window_key` 的
  `taken_by_the_focus_widget` 那一格只说明"这一下没冒到窗口"）。判的是"表里没有这一行、按下去这一帧
  没有多出任何键"。空格不搬的理由也在票面：它在树与表格上是通用键，抢它的代价大于收益，回车已经覆盖了
  同一件事。
- **树的键盘搜索会不会挪当前行**：那是树自己的行为（`structure_view.cpp` 的 `currentItemChanged`），
  不在这张票的判据里。
- **焦点在属性面板的数值格里**：04 的接缝能交到任何接得住的控件，但 `properties_field` 那一格不吃
  `QAbstractSpinBox` 的键盘面（它由控件自己的 `lineEdit` 接），本模块没判它。
- **"空手按回车"**：没有候选时按回车，答案仍是 `confirm` 且 `landed` 是写键那条命令（写的是当前姿态）。

### 越界与跨票

- `src/gui/viewport.h` 多一个 `GestureKeyAnswer` 与一行入口声明、`start_the_gesture` 从公有挪到私有；
  `src/gui/shell.h` 的 `KeyDelivery` 多三格。两份头文件都没有第二份行为。
- 与 04 联测：本模块先把键盘交给结构视图，靠的是 04 那一格 `window_focus`。04 先提交，本票在它上面。
- `tests/window_ledger.py` 加了两行（本模块一行预算 + 一行宿主理由）——那份表在边界之外，但一个起窗口的
  模块不登记预算，runner 会拒跑整趟。04 那一行也在同一份文件里，两条票各加自己那一行。
- `i18n/catalog.tsv` 一个字节没动：这几行都不是菜单项，没有新文案；`src/gui/capability_table.cpp` 也没动：
  这张表装的是"一格触发 → 一条算子"，而这几个键落在视口那条手势入口上、不是算子。
- 给后面的契约：手势行在键位表读数里 `menu` / `menu_target` / `menu_shortcut` / `same_combination` 都是空的，
  `menu_row_enabled` 是 false（`return` 那一行例外：它同时是 `edit.keypose` 那条菜单动作）。谁的判据按
  "表里每一行都有菜单读者"去数，会数到这几个例外。
- `Viewport::keyPressEvent` 现在只剩空格那一支：`viewport_key key=return/escape/x/y/z` 这一条入口照旧能按，
  但它是"这一下冒到窗口、由表派发"，不是控件自己认键。
