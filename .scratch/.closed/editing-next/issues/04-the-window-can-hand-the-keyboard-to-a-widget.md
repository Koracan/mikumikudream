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

### 补记：一次调用落的那一行账是它自己的（这一票的接缝上发现的一处自相矛盾）

合并之后（`68e52511`）02 的代理在写判据时撞到一处：`window_key` 紧跟一条 `window_focus` 时，
`window_focus` 的答案被换成一句违规判词 —— "this call wrote 2 accounting line(s) (1 in the session's
account, 1 in the front-end record, 2 of them this call's own), so it does not say it ran; nothing this call
did is reported as done" —— 而它其实做了它说的那件事。下面把它判成产品缺陷、修掉，并为它立一条判据。

#### 复现与判定

离屏窗口里三条臂（一次进程一条）：

- 甲：`properties_field component=px phase=typing text=1.5`（那一格握着一个没落笔的数）→
  `window_focus widget=mmdm_prop_px`（键盘停在那一格上）→ `window_focus widget=mmdm_viewport`。
  第三条被换成了上面那句判词；它那一步真的落了两行：会话账一行 `[OK] edit_pose: change number (px = 1.5)
  ... written into the motion`（那一格失焦落笔），前台账一行（接缝自己那一行）。
- 乙：同样的前提，把第三步换成 `window_key key=return`（回车落在那一格上）→ 同样被换掉、同样两行。
- 丙（上报里点名的那一对，会话干净时）：`window_key key=g` → `window_focus widget=mmdm_viewport` →
  **两条都是它们自己的答案**，各落一行。

所以触发点不是"上一步是 `window_key`"，而是"这一步在自己内部把那一格握着的数落成了笔"（内层一次
`edit_pose` 调用 + 自己那一行）。上报里"只有前面那一步是 `window_key` 时复现"是那一段脚本的形状碰巧：
把它写成 `properties_field` 那一条（不打键）一样复现，而把 `window_key` 放在干净会话上就不复现。
判定：**产品缺陷**，不是读法问题 —— 产品自己声明"做一次恰好一行"，而这里它落了两个"自己"的行，
于是把自己的答案换成"什么都没做"；同时 `window_key` 那一面也一样中招（缺陷不在 04 这一处接缝，
04 只是最容易看见它的那张脸）。为此没有给 `window_focus` 开任何特例。

#### 分界错在哪

"最外层是哪一个"按窗口算（`MainWindow::call_depth_`），而"内层落了几行"按 `WindowSessionAccess` 实例算
（`lines_landed_by_the_calls_it_made_`，只在同一个实例自己身上 `calls_in_flight_ == 2` 时累加）。
一扇窗口里不止一个实例：面板落笔那一次 `edit_pose` 走的是窗口的 `console_binding_`，于是它那一行
**没有任何人认领**，被最外层当成自己落的 —— `own_lines` 记成 2。同一个事实两个来源，一处按窗口、一处
按实例，这就是那句"两行"的来源。

#### 修了什么

两格搬到一起（`src/gui/shell.h` 的 `inner_call_lines_` 紧挨着 `call_depth_`）：最外层那一次调用开始时
清零，**直接内层**（进这一层之前窗口深度是 1）那几次调用落的那几行累加进来，最外层判词用
`落下的行数 - 内层落的行数` 算"自己的"。没有窗口的宿主仍旧退回自己的计数器（那里没有窗口可当那一处）。
一处事实一处来源：谁是最外层、它自己落了几行，两格住在同一个对象上。

#### 判据在哪

新模块 `tests/test_252_the_line_a_call_lands_is_its_own.py`（4 例，全绿），`tests/window_ledger.py` 一行预算（1）。
一次离屏窗口走完整串，读的都是产品自报的那几格：每一步的 `[STEP]` 行（`account_delta` / `record_delta`）、
每次调用的答案、`state` 的撤销两格、`widgets` 里属性面板读到的那几个数。

1. 一 → `test_a_hand_over_that_settles_a_pending_number_answers_as_itself`：甲那一步的答案是它自己的
   （`focus` 是交到的那个控件），这一步 `account_delta=1`（那一格的落笔）且 `record_delta=1`（接缝自己
   那一行），撤销栈从"交之前"涨一格，面板读回 1.5。
2. 二 → `test_the_same_boundary_under_the_window_key`：乙那一步同样（回车落在那一格上，答案照旧是它自己的）。
3. 三 → `test_a_call_with_nothing_held_lands_its_own_line_only`：反面（没有待落笔的东西）：四步各自
   `account_delta=0` / `record_delta=1`，答案都是自己的 —— 所以"干脆不落那一行"的修法在这里就红。
4. 反证 `test_a_doctored_step_is_caught`：把甲那一步的读数改一处（会话那一行不算 / 自己那一行不算 /
   没做成 / 会话那一行算成两行 / 撤销栈没动 / 撤销栈动两次 / 那个数没落 / 落了别的数 / 答案是拒绝 /
   答案读回另一个控件），判据红。

#### 先红后绿

坏法一「分界还是按实例算」（把两格搬回原处，重建）：`passed 2, failed 2`
（`build/test-results/20261027T120441Z-pattern-j4.txt`）：

```
[FAIL] test_252_...test_a_hand_over_that_settles_a_pending_number_answers_as_itself: the window's own step row says ok=0 status='ok': this step is not reported as done
（同一条用例的 traceback 里那第一句是产品自己说的话：the step was answered with a refusal
("ContextRefusedError: [FAIL] operator 'window_focus' is declared a doing: it changes something and writes
exactly one accounting line, and this call wrote 2 accounting line(s) (1 in the session's account,
1 in the front-end record, 2 of them this call's own), so it does not say it ran; nothing this call did is
reported as done"): what it did is reported as not done）
[FAIL] test_252_...test_the_same_boundary_under_the_window_key: the window's own step row says ok=0 status='ok': this step is not reported as done
```

坏法二「让数字好看、把接缝自己那一行悄悄省掉」（分界已修，只在 `window_focus` 里加一句"会话账这一趟
长了就不落自己那一行"，重建）：`passed 3, failed 1`（`build/test-results/20261027T120530Z-pattern-j4.txt`）：

```
[FAIL] test_252_...test_a_hand_over_that_settles_a_pending_number_answers_as_itself: the front-end record grew by 0 line(s) at this step, and this step's own line is one
```

装回正解、重建之后同一条命令绿：`passed 4, failed 0, errored 0, skipped 0, unknown 0`
（`build/test-results/20261027T121400Z-pattern-j4.txt`）。同树既有的 195 / 247 / 249 / 250 / 251 / 183 /
126 / 184 / 160 / 192 / 185 / 188 / 186 / 127 / 132 / 150 / 64 / 16 / 66 / 61 / 191 / 193 / 194 / 202 / 203 /
204 / 211 / 212 / 59 / 87 全是 0 failed。

#### 判不了什么

- 一条把判词放松成"最多两行"的"修法"会穿过本模块：它读的是这两条臂上真的发生了什么，读不到"别的调用
  违规时不拦"。规则的另一头（一次都不落必须拒）由 `test_183` 的两条注入判着。
- 三层以上的嵌套每层各归谁：本模块只覆盖"最外层 + 它的直接内层"。
- 账本里那一行的行文：只判"哪一册多了几行"，行文本身是措辞。
- 别的前台（控制台、控制端口）当最外层时的分界：它们走同一个判定，但本模块只从脚本这一条路进去。

#### 越界与跨票

- `src/gui/session_executor.cpp` 与 `src/gui/shell.h`：判词的分界动了；`interface_input_operators.cpp`
  与 `keyboard_seam.cpp` 一个字节没动（坏法二那两句注入已从副本还原）。这一处属于 03/04 之外的第四张
  小票的位置，但它是这两条票合并之后才暴露出来的，所以补记在这张票下面。
