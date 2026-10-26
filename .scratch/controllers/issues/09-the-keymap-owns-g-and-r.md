# 09: g 与 r 落进键位表（搭便车）

**What to build:** 键位表收下 g 与 r，落点是「当前的手势目标」（视口里选中的东西，骨或控制器）；
焦点在文本输入框时按键仍归输入框。于是焦点停在结构视图里也能起手势，不必先点一下视口。

**Blocked by:** 06

**Status:** resolved

- [x] 在结构视图里点一行之后按 g，手势起得来（读数报出它起了）
- [x] 焦点在属性面板的数值格里按 g，按键归输入框，手势不起来
- [x] 焦点回到视口时行为与今天逐格相同（既有判据不红）
- [x] g 与 r 只在键位表里出现一次：一个键一件事一处声明

## Comments

### 做了什么

键位表（`src/gui/keymap.cpp`）多了两行：`g` 指向 `mmdm_action_gizmo_translate`、`r` 指向
`mmdm_action_gizmo_rotate`。这两行**不是菜单项**（没有菜单行），所以表里另有一处回答"这一行是不是手势行、
是哪一种"：`the_row_starts_a_gesture(row, &rotate)`，两个读者（窗口那条按键入口与它的过滤器）都读它。
一个键一件事一处声明：g 与 r 在表里各只有一行。

视口（`src/gui/viewport.cpp`）：那一处 `if (key == Qt::Key_G || key == Qt::Key_R)` 整段搬走，视口里不再有
`Qt::Key_G` / `Qt::Key_R` 字面量。起手势只剩一个入口 `Viewport::start_the_gesture(rotate)`（把原来
`keyPressEvent` 里"取消在跑的拖拽 + 清掉轴"那三行并了进来），处理者去问会话"当前的手势目标是谁"：
`GizmoSession::begin_modal` 读 `selection_.controller`（名字即身份）与骨，起的是同一门手势。
视口自己的键只剩回车（确认）、Esc（丢候选）、x / y / z（换轴）。

窗口（`src/gui/shell.cpp`）：`the_key_arrived` 多一条分支——表里命中的那一行是手势行时，这一下交给
`viewport_->start_the_gesture(...)`，答案那几格（action / command / landed / keymap_consulted）照旧由它写。
"焦点停在结构视图里也能起"要多一件事：`QAbstractItemView::keyPressEvent` 会把不带修饰键的可打印字符吃掉
（键盘搜索），所以只靠冒上来的按键，焦点在那棵树上时 g 到不了窗口。于是窗口自己当过滤器
（`MainWindow::eventFilter` 挂在 `QCoreApplication::installEventFilter(this)` 上，只认落在本窗口控件上的
KeyPress 与表里这两行），把这一下提前交给同一个 `the_key_arrived`。表里其余各行一个字节没动，仍旧由冒上来的
按键派发。焦点是文本输入框时那处既有判定（`the_focus_is_a_text_input`）不派发，过滤器随即把键让回去：
打字与输入框自己的撤销照旧。

### 判据在哪

新模块 `tests/test_247_the_keymap_owns_g_and_r.py`（9 例，全绿）。一次离屏窗口走完整串，每条断言读的都是
产品自报的那几格（键位表读数、每次按键的答案、`state` 的 candidate_poses / gesture_bones / undo 两格、
`widgets` 里属性面板读到的那几个数、`row_model` 的控制器行、`controller_value`）：

1. 四 → `test_g_and_r_are_one_row_each`：表里 g 与 r 各恰一行、各行点名一个动作、两个动作不同。
   反证 `test_a_doctored_keymap_reading_is_caught`：那一行复制一份 / 抽掉 r / 抹掉动作，判据红。
2. 一 → `test_the_g_key_starts_the_gesture_on_the_bone_row_it_was_clicked_on`：`structure_row bone:0` 之后
   `window_key g` 的答案说这一下问了表（`keymap_consulted=true`）、`action` 正是表里 g 那一行、焦点控件
   没把键收走（`taken_by_the_focus_widget=false`）；`gizmo_mouse move` 被接住，会话报 `candidate_poses=1`
   与 `gesture_bones=['センター']`（点的那一行那根骨）。
3. → `test_the_g_gesture_moves_the_bone_it_says_and_the_escape_writes_nothing`：同一个手势之后属性面板读到
   px/py 动了、rx/ry/rz/rw 没动（平移那一门的形状）；Esc 之后候选 0、撤销栈两格一格不动。
4. → `test_the_r_key_starts_the_other_gesture_of_the_table`：同一行上 r 落到表里另一行（旋转那一行）、
   握着同一根骨的候选；Esc 之后候选 0。
5. 五 → `test_the_g_key_starts_the_gesture_on_the_controller_row_it_was_clicked_on`：`row_model` 报的控制器行
   里点第一行、那个控制器这一帧还没有键；g + 移动 + 回车之后它 `controller_key=true` 且值从 [0,0,0] 变了，
   另外三个控制器前后都没键（手势落在它站着的那一个目标上）。
6. 二 → `test_a_text_input_keeps_the_key_and_no_gesture_starts`：开控制台（焦点进它的输入行）之后
   `window_key g` 的答案说键归输入框（`focus_is_a_text_input=true`、`keymap_consulted=false`、写进了 1 个字、
   没有 action / landed），同一个 `gizmo_mouse move` 被判"没有手势在进行"。
7. 三 → `test_the_same_key_starts_the_gesture_again_once_the_input_is_gone`：关掉控制台、焦点回视口，
   同一个键又起得来（与第 2 条同一个形状）。
8. 反证 `test_a_doctored_gesture_answer_is_caught`：把"走了表 / action / 焦点控件收走 / 移动被拒"各改一处，
   第 2 条那台判据必须红。

既有判据改了一条：`tests/test_195_the_keymap_and_the_window_key.py` 的第六条。它原来判的是"窗口那条入口
不去问表，g 由视口控件自己收下"——那正是这张票要反过来的一件事，所以改判同一件事的正面：焦点在视口时 g
仍旧起得来，而这一下走的是表里那一行（`keymap_consulted` 与 `action`）；Esc 不在表里，仍旧由视口控件收下。
判的形状没有变松：两条路各判一次，还多了一格"action 与表里那一行一致"。

先红后绿（都是真跑，产品从副本还原，仓里最后没有留下注入的字节）：

- 坏法「表里还没有这两行 / 视口里还留着第二处按键处理」：
  - 先把那五份产品文件还原成 HEAD，跑这一份新判据：`test_g_and_r_are_one_row_each` 红
    `the keymap holds 0 row(s) for the key 'r' ([]): one key is one thing declared once`。
  - 再只把键位表那两行装回去、视口与窗口留着 HEAD 的写法（视口里那段 `Qt::Key_G || Qt::Key_R` 还在）：
    `test_the_g_key_starts_the_gesture_on_the_bone_row_it_was_clicked_on` 红
    `g on the bone row: the widget that has the focus says it took the key itself ({'action': '', ...
    'keymap_consulted': False, 'taken_by_the_focus_widget': True}): the gesture was not started by the table`；
    r 那一条与控制器那一条同红。
- 坏法「文本输入框里按键被抢」：`the_key_arrived` 里 `if (!delivery.focus_is_a_text_input)` 改成 `if (true)` →
  第 6 条红，四处点名：`the keymap was consulted while a text input had the focus (... 'keymap_consulted': True
  ...): the key was taken away from the input`、`the key still landed on 'mmdm_action_gizmo_translate' /
  'pointer_grab' while the input had the focus`、`a gesture was in progress after a key that belongs to the
  input (the pointer move went through): the input did not keep its key`，以及最后那一格候选数。
- 还原之后同一条命令绿：`passed 9, failed 0, errored 0, skipped 0, unknown 0`。

一次真跑的整档快档（干净工作树 `dirty=no`、`-j 7`）：`build/test-results/20261026T231956Z-fast-j7.txt`，
tier = fast，jobs = 7，`cases=1822 passed=1822 failed=0 errored=0 skipped=0 unknown=0`，runner 退出码 0。
（同一个数的两趟在它之前：`...T230623Z` 与 `...T231236Z`——前两趟跑的是还没被 pre-commit 重排过的那一份
`shell.cpp`，重排只折了一行参数，之后这一趟是提交之后的树。）

### 判不了什么

- 焦点真的停在结构视图那一行上：产品面里没有一条算子能把键盘交给那棵树（`properties_field` 自己写着
  "这条路不碰焦点"），所以第 2 条的焦点落在视口。判的是"这一下由窗口按键位表派发、焦点控件没把它收走"，
  与"焦点在结构视图"走同一条路（`MainWindow::eventFilter` 在焦点控件之前收下这两行）。要真判它，先得有一条
  "把键盘交给某个控件"的窗口接缝，那是新的一格，不在这张票。
- 焦点在属性面板的数值格里：同一个理由（没有入口能把焦点放进那一格）。判的是同一条焦点判定
  （`the_focus_is_a_text_input` 一处，覆盖 `QAbstractSpinBox`）在文本输入框上的那一半。
- "按 r 写的是旋转"这个效应：本模块只判 r 落到表里旋转那一行并握着同一根骨的候选；写出来的旋转由
  test_160 在姿态 / 摘要那一层判（那一族一个字节没动、全绿）。
- `MainWindow::eventFilter` 只有真窗口里那一条路在判（test_247 与 test_195 都在离屏窗口里按键）；它不看
  "别的窗口自己的对话框"那一格 —— 过滤器只接落在本窗口控件上的事件，文件对话框里的键不经过它。

### 越界与跨票

- `src/gui/viewport.h` 只多一行公有声明（`start_the_gesture`）；`src/gui/shell.h` 只多一行
  `bool eventFilter(QObject *, QEvent *) override` 的声明。两份头文件都没有第二份行为。
- `i18n/catalog.tsv` 一个字节没动：g / r 没有菜单行，所以没有新文案。`src/gui/capability_table.cpp` 也没动：
  那张表装的是"一格触发 → 一条算子"，而这两个键落在视口那条手势入口上、不是算子（给它立一格等于指着
  一个不在那儿的东西）。
- `tests/window_ledger.py` 没有动（它在边界之外）：test_247 起一扇离屏窗口（一次进程、一串调用）。
  按规矩它该在那张预算表里有一行、源码顶上该有 `# WINDOW-MODULE:`；我没加预算行，于是也**没有**声明
  （声明了却没有预算行，runner 的自检会拒跑整趟）。合并的人补一行即可：
  `"test_247_the_keymap_owns_g_and_r": (1, "the key: ONE offscreen window carries the whole string (the table
  reading and every press after it); what it judges is one live widget's key route, and a host without a window
  has no key route at all")`，同时在那份模块顶上加 `# WINDOW-MODULE:` 那一行。
- 给后面的契约：手势行在键位表里没有菜单行（`find_app_action` 找不到它们），所以键位表读数里那两行的
  `menu` / `menu_target` / `menu_shortcut` / `same_combination` 都是空的，`menu_row_enabled` 是 false。
  谁的判据按"表里每一行都有菜单读者"去数，会数到这两个例外（今天没有这样的判据）。
  另外 `viewport_key key=g` 这条入口照旧能起手势，但它现在是"这一下冒到窗口、由表派发"，不是控件自己认键。
