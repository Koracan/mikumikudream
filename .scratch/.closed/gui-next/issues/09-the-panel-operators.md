# 09: 面板与视图的界面算子接线

**What to build:** 把结构视图、时间视图、属性视图、外壳各自的界面算子接到新控件上：写面（选中、游标、帧、格子、面板开合、视图标志）与读数照旧，参数名与判词逐字不变；这些算子仍只住在界面层。

**Blocked by:** 04, 05, 06, 08

**Status:** resolved

- [x] 每条界面算子的名字、参数与写面与旧 exe 一致（行为一致，不只是表一致）
- [x] 写一条算子之后，该动的格子与控件真的动了（读数可复现）
- [x] 界面算子仍只住在界面层，算子层不知道界面加了什么
- [x] 票面含「有意为之 / 框架机械工作」清单
- [ ] 两个对话框的整窗截图（见「未决」：机制上拿不到，需要 lead 裁决）

## 从 07 与 06 交过来的三件（tech lead 记的账，2026-11-16 深夜）

- [x] 菜单行旁的快捷键：已由 07/09b 收掉——ShellMenuBar.qml 的 delegate 画 model.shortcut（第 76 行）。本票没动这一份文件。
- [x] 选中的筛选按钮配色（界线 c）：09b 已收进 the_check_paint()。本票没动配色。
- [x] 勾选按钮之外的同一处来源：本票要动控件颜色时一律走那个角色；实际上一行颜色都没写。

## 交付

分支 gui-next/09-the-panel-operators，工作树 .dsh/wt/r2/g09（父 ed9ba6d8）。

十条算子：panel_switches、display_switches、divider、playback、set_language、console、help_about、help_usage、ask_choice、ask_path。声明面（参数名、参数说明、values 格、AnswerData 的格与说明、summary、visible）逐字照旧树，一个字节没改。

| 文件 | 性质 |
|---|---|
| src/gui_next/interface_panels.h / .cpp | 新建：panel_switches、display_switches、playback、set_language、divider，以及六格面板声明与开关文本（旧树里 dock_close 与这一条共用的那一份） |
| src/gui_next/interface_help.h / .cpp | 新建：console、help_about、help_usage 与两页帮助文本 |
| src/gui_next/interface_dialogs.h / .cpp | 新建：ask_choice、ask_path 与那份「几个答案」的对话框对象（ChoiceDialog） |
| src/gui_next/interface_operators.cpp | 只加三行注册 + 三个 include |
| src/gui_next/interface_window.cpp | 删掉本票搬走的十六行（六格文本与声明），改用 interface_panels.h 那一份；dock_close 一字未动 |
| src/gui_next/window.h / window.cpp | 最小接线：ChoiceDialog 一格；the_pane_extent / the_pane_pixels 收成一张取值表；put_the_pane_at 让那一格当场换手；tell_* 先写记录再通知 |
| src/gui_next/console_panel.h | prompt / hint 两个 READ 的 NOTIFY：原来声明成 CONSTANT，set_language 之后这两格停在旧语言 |
| src/gui_next/qml/Main.qml | 三处：对话框（答案由算子的答案填）、分隔条按算子给的像素当场换手、外壳三个 lane 的高度归中栏（SplitView.fillHeight），面板开关才不再把画面挤掉 |

## 验收读数（每条都亲手跑过）

    api-compare.py build/mmdm_gui.exe build/mmdm_gui_next.exe
      operators: old=114 new=114
      missing in the new front end: 0
      only in the new front end: 0
      declared differently: 0

    mise run test --tier fast      counts: cases=92 passed=92 failed=0 errored=0 skipped=0 => green
    mise run lint                  rc=0
    --self-test                    rc=0，[OK] gui self-test: no unpublished difference ...
    pictures.py ... 756x543        empty 7e45e55a…  1,232,225 B
                                   posed 8ad0c1cb…  1,232,225 B（与基线逐字节相同）
    seven_steps.py ... windows     七步全 ok、EXITCODE: 0 (0x0)

发布读数（MMDM_PUBLISH_READING=1，--self-test 那次）：publishes=70 scopes=74 notifies=42 samples=70 last_us=58 median_us=63 p95_us=222。十条里只有 set_language 会移动投影的一格（language），其余都是读数或窗口自己的几何，一次发布都不额外付。没有发现哪条写让发布变慢。

## 逐条行为对等（旧 exe / 新 exe 并排）

同一段脚本（21 次调用，含每条算子的拒绝路径）在旧 exe 与新 exe 上各跑一遍，答案逐条比：18 条逐字相同（含 console 的三行输出、set_language 两种语言与那条拒绝、help_about / help_usage 的 payload 字节数、ask_choice 两条拒绝、ask_path 未知 kind 的拒绝、divider 的坏 panel / help / 非整数三条拒绝）。offscreen 与真窗口（windows）两轮结论相同。

不同的四条，全是几何数，没有一条动到判词或形状：

| 调用 | 旧 exe | 新 exe | 为什么必然不同 |
|---|---|---|---|
| divider console 200（控制台隐藏） | 拒绝，范围 118..600，holds 30 | 拒绝，范围 0..750，holds 0 | 旧树读 QDockWidget 的 minimumSizeHint（118）；新树的面板是一格 SplitView，隐藏时高 0，外壳那条长度是全窗口 750 |
| divider viewport 300000 | 拒绝，范围 64..614 | 拒绝，范围 0..746 | 两套版式的每条边都不同（旧 1280x800 里画布 702x529，新 716x542） |
| divider timeline 200 | before 205 → after 200 | before 204 → after 200 | before 是版式；after 两边都等于请求的像素 |
| window | viewport 702x529、focus mmdm_viewport | viewport 716x542、focus ApplicationWindow | 版式与焦点名（window 是 08 那一条，focus 那一格不在本票范围） |

divider 的「动了没有」有两条独立读数：widgets 花名册里 mmdm_dock_structure 240→400、mmdm_dock_properties 320→200、mmdm_viewport 540→300、mmdm_time_view 206→300（每次一条 divider 调用之后，同一个回合就读到），以及 window.time_view_height 跟着走。

面板开合：switch_panel console on 之后 mmdm_dock_console 当场 1280x200 且可见，dock_close console 之后回到 0x0 不可见；panel_switches 的六格与 switch_panel / dock_close 的 before/after 逐字相同。

## 截图（只用窗口自己的 screenshot 算子）

真窗口 2560x1600（200% 屏），落在 .dsh/scratch/gui-next/round2/09/real-new/：

| 文件 | 是什么 | sha256 |
|---|---|---|
| panel-default.png | 六格面板默认（控制台、帮助隐藏） | 033c39a7e8027fed5e9ac94e48193098e198b5098973341d7d0bd87cc8b0ca25 |
| console-panel.png | switch_panel console on 之后（面板开） | 6850432d71c330ea6afe69043cf0e1aa7a3b66ecd73882c9698224999efa6190 |
| console-with-line.png | 同一面板里跑过三行 Python（console 算子写的） | ec02d7b44a0ecdfcc681e3f7f0d33e45d034d76ab4a45e67b94d00d3bf615bb1 |
| help-panel.png | help_about 之后（帮助面板打开并显示这一页） | 5fac382a07f2ef891ac13beae270c2a1657c0ee7d6ce762908e18aa1704d594b |
| panel-closed.png | dock_close console 之后（面板关） | 2e7dbbb25c6cc727243873dbc96fe10e7e5f3b8afa018939b2b47d20b304b051 |

五张互不相同（同一个 exe 两轮的字节会差几格：状态行里的 preview 那一段随运行走，所以这五张只作证据，不当基线）。console-with-line 与 console-panel 不同，因为三行输出真的画进了面板（>>> 6*7 / 42、>>> print("hi") / hi、>>> print("panel line", 6*7) / panel line 42）。

## 未决：两个对话框的整窗截图

拿不到，原因是机制而不是懒。读数脚本 .dsh/scratch/gui-next/round2/09/g09-dialog-hold.py，读数落在 09/hold-new/：

1. ask_choice 由脚本发起时，那个调用自己就是控制端口唯一在跑的那条请求（run_the_code_request 用 BusyFlag 把 busy 置真，drain_once 见 busy 直接返回）。此后 window、screenshot、window_key 三条请求各 6.0 s 超时，一条都没被应答——窗口自己的那台相机在问句开着的时候根本拿不到门。
2. 由菜单行发起的对话框（File > Open Model… 走 trigger → the_path_asked_for）不在请求里，门是空的；但 a_dialog_is_up_ 为真，modal_is_up() 让端口排它的队（CONTRACT §6 的决定）。我实测把 modal_is_up() 临时改成恒假，也仍然拿不到第 1 条那种对话框，因为它的唯一入口是脚本。

两个可选处置，都要 lead 拍：

- 甲：认下「对话框由脚本驱动时门是忙的」，这两张图不要。其余交付不受影响。
- 乙：把 modal_is_up() 改成恒假（端口在对话框开着时照常应答），键盘那一层用窗口自己的 eventFilter 挡。代价是 CONTRACT §6 的「打开期间端口排队」被放弃；而且 ask_choice 的图仍然拿不到（唯一入口是脚本），只有 ask_path 能靠菜单点击加端口截图拿到。

我倾向甲。旧 exe 也是同一个门、同一个 busy，所以这不是新树独有的缺口。

## 有意为之 / 框架机械工作

### 一、形状变了的地方，等价在哪里

1. 面板六格的写法收成一处（interface_panels.cpp）：dock_close 的 before/after 与 panel_switches 的读数、以及三条答案的 AnswerData 用同一份 the_panel_cell_declaration()。旧树也这么写（写在 interface_window.cpp 里），本票只把家搬到「面板」那个文件。
2. set_language 走发布：旧树 retranslate() 把每个控件覆写一遍；新树 MainWindow::retranslate() 就是一次发布，语言是投影的一格（ADR 0065）。答案里的 menus 直接读目录（the_menu_titles()），所以答案仍然当场是新的。
3. help_about / help_usage 的写面：show_the_help 把文本放进窗口那一格、并把 help 面板那一格写成开；写面照旧是 view。
4. divider 的窗口几何是窗口自己的格：它不写会话，所以没有发布可等。旧树 setSizes / resizeDocks 是同步的；新树的 SplitView 只在「第一次显示或尺寸变了」那一帧分栏，所以 QML 把那一格它本来就会写的两个尺寸一起写了（一个 pane 拿像素，对面让出同样的差；中栏上下两格共享一条长度，按共享长度重分）。数只有一个来源：算子给的 pixels。
5. divider 的 minimum 那一格报 0：新树每条 lane 的下限写在 QML 声明里（SplitView.minimumHeight），C++ 不再是它的家；所以下界报 0，而 QML 会把低于下限的请求夹到下限上，答案的 after 报的是真落到控件上的像素。旧树的 64/120/118 是 QWidget 的 minimumSizeHint，属于旧版式。
6. ask_choice 的对话框是 QML 的（旧树是 QMessageBox）：问题与答案格由 ChoiceDialog 的属性驱动，QEventLoop 等它被点。丢弃（Esc/关闭）时答案是一格空字符串且不算拒绝——与旧树 box.clickedButton() == nullptr 那一条逐字相同；offscreen 的拒绝句也逐字相同。
7. ask_path 原样走 02 那套：the_path_asked_for 一字未改（offscreen 拒绝、取消、路径不可用三种句子都是它的）。

### 二、框架机械工作（不值得看，但都在）

- ChoiceDialog（interface_dialogs.h/.cpp）：一问若干答案的一格状态加一支 QEventLoop；三个 Q_PROPERTY（question / options / up）与两个 Q_INVOKABLE（choose / dismiss）。
- window.h：一个 Q_PROPERTY(ChoiceDialog *choiceDialog …) 与一个成员。
- Main.qml 的对话框：Dialog 加 Repeater 出一排按钮，第一个拿焦点（回车选第一条）。
- the_pane_extent / the_pane_pixels / put_the_pane_at：一张「面板 → 控件名与竖横」的取值表（原来两个函数各抄一遍）加一次弹洗（polish / ensurePolished 沿链走一遍），于是同一条调用里读回来的像素就是刚写下去的那一对。
- tell_* 九处的顺序：先写 published_，再发信号。原来先发信号，绑定回读的是移动之前的那一格——panel_switches 之后控制台面板要等下一次发布才出现，就是这一处。
- 外壳三个 lane 的高度：theColumns 显式 SplitView.fillHeight: true（SplitView 默认把最后一个 visible 的子项当 fill，帮助面板一开就把画面吃掉）。
- console_panel.h 的两个 NOTIFY。

## 裁决：两个对话框的截图（tech lead，2026-11-17）

**甲。这两张整窗截图不要。**

理由：这不是新树的缺口，是**门**的性质——一次调用里打开的模态对话框把控制端口的 `busy` 占着，而 `screenshot`/`window`/`window_key` 都是别的请求，它们只能排队或超时；旧 exe 是同一扇门、同一个 busy，所以旧树也拍不到。把它记成「机制」而不是「缺失」，是对的说法。

**乙被否掉。** 让 `modal_is_up()` 恒假（再用 `eventFilter` 挡键盘）是为了拍一张图让产品事实说谎：CONTRACT §6「模态在的时候端口排队」正是这条门的承诺，改成恒假等于把一条产品规则拆掉换一张截图。脚本能看见的东西和人的手能看见的东西，在这里本来就该不一样。

两条对话算子的验收因此**只到读数为止**：
- 拒绝/许可路径的判词与旧 exe 逐字相同（已验：`ask_choice` 缺参、`ask_path` 缺参、offscreen 平台上的拒绝句，我另跑了一遍 `lead_compare.py`，六条调用 6/6 相同）；
- **但「两个对话框长什么样」没有机器证据，需要人眼看一次**。这一条不在本票里假装解决：写进最终交付报告，作为唯一一处必须由人过目的地方。

> 号码注记（2026-11-18）：ADR 目录被重编成 0001–0034 一段连续号。本文里旧的 `0064`（两层各自怎么够到窗口）与 `0065`（窗口是投影不是副本）现在在 `docs/adr/0020-the-window-is-a-projection.md`；旧的 `0063`（批的名字）在 `0032`；旧的 `0066`（身份是 XXH3）在 `0014`。以 `docs/adr/summary.md` 为准。
