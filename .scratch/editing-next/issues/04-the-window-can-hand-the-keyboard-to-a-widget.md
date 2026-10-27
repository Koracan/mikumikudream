# 04: 窗口能把键盘交给某个控件

**What to build:** 一条窗口侧的接缝：把键盘交给点名的那个控件（形如 `window_focus <widget>`，读一次自己的答案）。它归窗口私有那一档，不进会话、不进工程、不进撤销栈；点名的控件名不认识时具名拒绝。

**Blocked by:** 无

**Status:** resolved

- [x] 交给结构视图之后，读回的焦点控件正是它
- [x] 交给视口之后，读回的焦点控件正是它
- [x] 不认识的控件名：具名拒绝，焦点一个字节没动
- [x] 它不进会话状态：交过之后再读会话状态，格数与值一个不变
- [x] 关窗重开一场新窗口，焦点回默认（它不跨窗口）

## 今天的样子

产品面里没有任何入口能把键盘交给某个控件——`properties_field` 自己写着"这条路不碰焦点"。所以上一批 `09-the-keymap-owns-g-and-r` 的"判不了什么"里写着焦点一直在视口。本票是补上那一格。

## 判不了什么

- 谁该在什么时候拿到焦点不由本票回答；它只提供"能交过去"这一件事。

## Comments

### 做了什么

一条算子 `window_focus`（一个必填参数 `widget`）与它落到的那一处窗口侧的接缝
`MainWindow::hand_the_keyboard_to`（`src/gui/keyboard_seam.cpp`，与 `the_catch_up_seam.cpp` 同形：只有
`MainWindow` 的成员定义，不另立头文件）。接缝按名字在窗口的控件树里找那个控件，判断它此刻接不接得住键盘
（有名字、看得见、使得上、`focusPolicy` 不是 `NoFocus`——这四处与拒绝时列出的那份名单是同一处判定），
`setFocus` 之后**把焦点读回来**：答案里 `focus` 那一格读的是 `focusWidget()`，不是请求原样抄回来；
读回来的不是点名的那个时按名字拒绝。认不出的名字与接不住的控件都具名拒绝，拒绝时读的那一次焦点也写进同一格。

答案 `{"surface":"window_focus","has_window":true,"widget":<点名的>,"focus":<接完读回来的>}`，一次调用落
一行账（窗口私有那一档，落的是前台账本，与 `structure_display` / `time_display` / `divider` 同一条路）。
它不进会话状态、不进工程、不进撤销栈：答案与那一行账都在窗口这一侧。

一处事实一处来源：焦点只有 `QWidget::focusWidget()` 这一处，接缝、窗口那条按键入口（`focus` 那一格）
与 `the_focus_is_a_text_input` 三处读者读的都是它；接缝自己不记第二份"上一次交给了谁"。

### 判据在哪

新模块 `tests/test_251_the_window_hands_the_keyboard_to_a_widget.py`（7 例，全绿），`tests/window_ledger.py`
里有一行预算（2：这一串 + 一扇新窗口）。两条都是离屏窗口、一次进程一串调用，每条断言读的都是产品自报的那几格：

1. 一 → `test_the_keyboard_lands_on_the_structure_view`：`window_focus mmdm_structure_tree` 的答案
   `widget` 与 `focus` 都是它；紧接那一下 `window_key g` 的答案里 `focus` 也是它——同一个事实的第二个读者
   在另一个时刻读，接缝自己报的那一格抄请求也编得出来，而按键那一格读的是按键那一刻真的握着键盘的控件。
2. 二 → `test_the_keyboard_lands_on_the_viewport_and_the_two_readings_differ`：交给视口之后 `focus` 是
   `mmdm_viewport`，而且与第 1 条那次读回**不是同一个名字**（那一格跟着真的焦点走）。
3. 三 → `test_an_unknown_name_is_refused_by_name_and_the_focus_does_not_move`：`mmdm_no_such_widget` 具名
   拒绝；焦点没动由同一个输入框在拒绝前后各接住一个字读出来（`focus_input_chars` 1 → 2，`focus` 都是
   `mmdm_console_input`，`focus_is_a_text_input` 都是真）。两次拒绝各读一次。
4. 四 → `test_a_widget_that_cannot_take_the_keyboard_is_refused_by_name`：`mmdm_console_output`（默认藏着的
   控制台输出）具名拒绝。这一条是"读回的那一格不是把请求抄回来"的反证：抄回来的写法会把它答成成功。
5. 五 → `test_the_hand_over_leaves_the_session_state_alone`：交出去之前与之后各读一次 `state` 的整份文档，
   键与值逐格比（那一段里只有四次交接与两次拒绝）。
6. 六 → `test_a_window_started_afterwards_is_back_on_its_default_focus`：第二扇窗口（第二个进程）第一次读到
   的焦点与第一扇窗口自己那个默认焦点是同一个名字，且不是结构视图。
7. 反证 `test_a_doctored_hand_over_answer_is_caught`：把交接那一下的答案改四处（读回另一个名字 / 读回空 /
   点名的那个不是它 / 拒绝被写成成功），第 1 条那台判据必须红。

### 先红后绿

坏法一「这一票之前：产品面里没有这条接缝」——把九份 `src/gui/` 文件还原成基线提交那一份（从副本还原，
跑完从副本装回），重建后跑同一份判据：`passed 3, failed 4, errored 0`（`build/test-results/20261027T103432Z-pattern-j4.txt`）。
四条红的原文：

```
[FAIL] test_251_...test_the_keyboard_lands_on_the_structure_view: the key pressed right after the hand-over reads the keyboard on 'mmdm_viewport' (None), and it was handed to 'mmdm_structure_tree': the answer of the hand-over alone can say anything
[FAIL] test_251_...test_the_keyboard_lands_on_the_viewport_and_the_two_readings_differ: both hand-overs read the focus back on the same name: the cell does not follow what really holds the keyboard
[FAIL] test_251_...test_an_unknown_name_is_refused_by_name_and_the_focus_does_not_move: the refusal does not name the widget it was asked for ('mmdm_no_such_widget'): 'UnknownOperatorError: [FAIL] unknown operator: window_focus'
[FAIL] test_251_...test_a_widget_that_cannot_take_the_keyboard_is_refused_by_name: the refusal does not name the widget it was asked for ('mmdm_console_output'): 'UnknownOperatorError: [FAIL] unknown operator: window_focus'
```

坏法二「接缝把请求抄回来、键盘一个字节没交出去」——把 `hand_the_keyboard_to` 里那四处判定与 `setFocus`
整段换成 `const std::string landed = widget;`（答案照旧说交给了它）。同一份判据：

```
[RESULT] passed 5, failed 2, errored 0, skipped 0, unknown 0
[FAIL] test_251_...test_the_keyboard_lands_on_the_structure_view: the key pressed right after the hand-over reads the keyboard on 'mmdm_viewport' (None), and it was handed to 'mmdm_structure_tree': the answer of the hand-over alone can say anything
[FAIL] test_251_...test_a_widget_that_cannot_take_the_keyboard_is_refused_by_name: -  'cannot be handed there'] : handing the keyboard to 'mmdm_console_output' was accepted ({'data': {'focus': 'mmdm_console_output', 'has_window': True, 'surface': 'window_focus', 'widget': 'mmdm_console_output'}, 'ok': True}), and it cannot be handed there
```

装回那一份副本、重建之后同一条命令绿：`passed 7, failed 0, errored 0, skipped 0, unknown 0`
（`build/test-results/20261027T104355Z-pattern-j4.txt`，这一趟就是本提交的树）。

### 判不了什么

- 一个能接焦点的控件被交给之后，用户接下来按的键是不是真落在它身上：那是 03 那一支的事（焦点在结构视图
  时回车 / Esc / 换轴到不到得了手势入口），本模块判的是"交得过去、读得回来"。
- "默认焦点"是谁定的：判的是第二扇窗口与第一扇窗口各一次读数**相同**、且不是被交出去的那个；产品换一种
  同样正确的方式选默认控件，这一条仍绿。
- 一条能把请求抄回来的接缝只靠第 1 条判不出来：所以第 1 条多读了一个另一个时刻的读者（`window_key` 的
  `focus` 那一格），第 4 条用"接不住的控件必须拒绝"再判一次。三条合起来才拦得住上面那个坏法。
- 拒绝那句话的措辞只判"点名了那个控件"（票面要求具名拒绝），不判句子其余部分。

### 越界与跨票

- `src/gui/shell.h` 多一行公有声明；`src/gui/interface_layer_operators.{h,cpp}` 多一个算子名；
  `src/gui/interface_input_operators.cpp` 多一条参数面、一条实现与一格注册。`src/gui/shell.cpp` 一个字节
  没动（接缝与它用到的两处判定都在新文件 `src/gui/keyboard_seam.cpp` 里：那一份本来要落进
  `shell.cpp`，但它已经 1482 行、再加 60 行就越过源文件 1500 行的上限）。
- `tests/window_ledger.py` 加了两行（预算与宿主理由各一行）——那份表在边界之外，但一个起窗口的模块不登记
  预算，runner 会拒跑整趟；03 那一行也在同一份文件里，两条票各加自己那一行。
- `i18n/catalog.tsv` 一个字节没动：这条接缝没有出现在任何菜单或标题上，它的参数面与拒绝都只在算子面。
- `src/gui/capability_table.cpp` 没动：那张表装的是"用户能点到的一格 → 一条算子"，而这条接缝不挂任何
  控件；与它同档的 `divider` / `structure_display` / `time_display` 也都不在那张表里。
- 给后面的契约：`window_focus` 声明成"做"（不是读数），所以它必须落恰好一行账；它不在
  `tests/test_183` 那一族"无参数 invoke 算子"里（它有一个必填参数）。
