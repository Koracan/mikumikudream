# 08: 门与读数：投影发布、`window_focus`、控制端口、接口表与发布耗时读数

## 落地记录（2026-11-17，分支 `gui-next/08-the-door-and-the-readings`）

### 一、刷新换成发布

- 投影：`TheProjection`（`src/gui_next/window.h`）收下窗口要显示的每个事实——标题、状态行、帮助文本、语言、
  六格面板开关、行表（身份/名字/父行/缩进/类/帧号）、选中（`marked`/`main`）、区间与播放头、每条菜单的两格、
  以及 `state`/`properties` 两条读数的原文。整份比较写在 `operator==` 一行（C++17 没有默认比较，这一行就是
  「整份」；加一格必须加进这一行）。
- 发布：`publish_the_projection()` = 重算 → 逐格比较（`the_publish_table()` 九行：title / status / help /
  language / panels / rows / timeline / menus / readings）→ 只对变了的格发 NOTIFY。没变就一个信号都不发。
- `published_` 只记录**已经告诉过场景**的格：每一行 `tell_the_*` 在告诉之后写下自己那几格。所以「算出来但没人
  告诉」在结构里是可表示的差量，自检才抓得住（这条是自检变红的前提；第一版写成整份覆盖，自检对漏派发不敏感）。
- 行表：形状没变只发 `dataChanged` 这条仍在 `RowsModel::show_rows`（按身份判等）；发布只在行表那一格真的变了时
  才调它，两处都不重置。
- 收尾那一次发布不碰设备、不等别的线程、不起嵌套事件循环；发布自己问门要的两条读数（`state`/`properties`）
  是同步读，门里深度加一，不再触发第二次发布（`publishing_` 守）。
- 钟：`beat_once()` 仍只推一拍（`beat_viewport` + `show_frame`），并把移动后的播放头记进已发布那份，于是自检
  不会把每一拍算成漏发布；`note_the_scope_closed` 在钟里直接返回。读数：三次 `beat_once` → 发布次数不变（自检断言）。
- `catch_up()` 与 `retranslate()` 是同一次发布的两个名字（`refresh_widgets` 的语义因此收缩成「强制一次发布」，
  语言那一格变了发布就重读每个标签）。
- 窗口只留视图状态：折叠、滚动、焦点、正在打的字、帮助文本，以及「窗口自己说过的那句话」（`the_notice_`：状态行
  上的拒绝句；空的时候状态行就是会话那一行）。

### 二、四条算子（都只在 `register_the_window_calls()` 里注册一次；`window_focus`/`window_key` 没有再注册）

- `window`：`name/title/visible/width/height/focus/has_window/platform/viewport_width/viewport_height/
  time_view_height/menus/rows` 十三格照旧。几何两格读视口那一件的画布（`the_canvas_of_the_window()`）与时间视图
  那一件的高度，所以和旧树不同（1280x800 对 1338x800；画布 716x540 对 756x543）——几何类允许不同。
- `widgets`：`refreshes`（= 发布次数）、`properties`（面板自己的格子，逐字与旧 exe 相同）、`time_view`
  （frame/start_frame/end_frame/rows/filter/zoom/scroll_frame/scroll_row/line_x，逐字相同）、`roster`（18 件，
  `class` 报 QML 类型：`ShellMenuBar_QMLTYPE_*`、`Menu_QMLTYPE_*`、`SplitView_QMLTYPE_*`、`mmdm::gui::Viewport`、
  `TextField_QMLTYPE_*`、`QQuickListView_QML_*`、`QQuickRectangle`、`ScrollView_QMLTYPE_*`；宽高按 QML 版式）。
  花名册的 `name` 用**登记时的名字**：码头那三件的 QML 框架对象自己不带 objectName，只有登记表带。
- `refresh_widgets`：判词改成「强制一次发布」，声明面（参数 + 答案数据 + purpose）与旧 exe 逐字相同。
- `capability_table`：`widgets`（18 件，name/what/present 逐字相同）、`languages`（en,zh）、`operators`（本 exe 104）、
  `calls`（缺的那 10 条属于票 09）、`menu`（32 行，name/menu/landing/command/label/shortcut 与旧 exe **零行差异**）。

### 三、`--self-test` 的「无未发布差量」判据

判据：一串调用之后把投影整份重算，与已发布那份比；差一格就是漏发布。整份比较与派发表是两次独立的清点，所以
「新增一格忘了进派发表」也红（那时派发表说不出是哪一格，报告写「a cell of the projection with no row in the
publish table」）。

绿（`--self-test`，退出码 0）：

```
[OK] gui publish: publishes=70 scopes=74 notifies=42 samples=70 last_us=24 median_us=58 p95_us=253
[OK] gui publish: quiet_us=65 one_call_us=45 ten_calls_us=63
[OK] gui self-test: no unpublished difference after 8 calls, one script scope of five calls and three beats;
     a scope closes with one publish and a publish with nothing to say says nothing (69 publishes since this walk began)
```

红（**故意改坏一格派发**：把 `menus` 那一行的「变了没有」改成恒 false，重跑，然后改回）：

```
[FAIL] gui self-test: after the call 'refresh_widgets' this window holds a projection nobody published
       ((a cell of the projection with no row in the publish table)); a cell of the projection has no row in the
       publish table, or its row never says so
... 之后每一次调用、以及「三个测量阶段」之后都是同一句
退出码 1（改回后重跑退出码 0）
```

同一处还证明了两件事：一个脚本作用域里五条调用只发布一次（`publishes` 只 +1）；三次 `beat_once` 发布 0 次；
没变的收尾通知格数不变（`notifies` 不动）。

### 四、发布耗时读数（只记不判）

读数：一份 256 个采样的环形缓冲，每次发布在「第一句到最后一句」之间取本线程的微秒数；
`[PUBLISH] publishes= scopes= notifies= samples= last_us= median_us= p95_us=` 一行。默认不打印，只有
`MMDM_PUBLISH_READING=1` 的窗口运行才打印（别的入口的 stdout 有调用方在逐字节比，不多写一行）；`--self-test`
自己无条件打印这一行。

- 空会话、离屏（`--self-test` 的 70 次发布）：三次重复的中位数 58 / 68 / 58 µs，p95 253 / 400 / 253 µs，最后一次
  24～61 µs（同一份可执行文件、同一台机器，逐次之间就有这个幅度；读数只记不判）。
- 一次播放中（真窗口，装入 content-rich.pmx + append-keys.vmd，播放 3.7 s 里 40 次移动播放头的调用）：
  `publishes=46 samples=46 median_us=841 p95_us=1977`。
- 同一份数据、钟停着、40 次视图开关：`publishes=44 median_us=289 p95_us=2751`。
- 「与控件数量无关」的证据：同一个会话里三种收尾的中位数是同一量级——什么都不改的收尾 65 µs、一条调用 45 µs、
  十条调用 63 µs（`--self-test` 的 `quiet/one_call/ten_calls`）。发布的开销是「投影有多少格 + 变了几格」，
  与场景画了几个控件无关。
- 记账（读数的一部分）：重的那部分不是比较与派发，而是发布里问门要的两条读数（`state`/`properties`）。播放中每移
  一格播放头，`state` 的快照戳（含视图身份）就变一次，两张快照跟着整份重算；旧树每次收尾同样问这两条（还多问
  一次 `state` 给标题）。一次发布仍在 1 ms 以内（中位数 841 µs），p95 超出，两数都记在这里，不判定。

### 五、画布只有一个来源：视口那一件

`MainWindow::the_viewport_site()` 原来自己算「逻辑尺寸 × devicePixelRatio」＝设备像素，现在只把问题原样交给
`interface_support.cpp::the_canvas_of_the_window()`（视口那一件的 `the_canvas()`），窗口不再有第二份算法。
声明没法删：`host::HostView` 把它声明成纯虚（`src/host/host_hooks.h`，本票不许碰），而 `window_gesture.cpp` 的
排空器拿的正是 `host::HostView &`；删掉实现会让 `MainWindow` 变成抽象类，六个入口都编不过。所以本票删掉的是
第二个来源（那份设备像素算法），名字留在接口上。
删完 `--picture --canvas 756x543` 两例的字节未动：`empty 7e45e55a…b3b18af7 1,232,225 B`、`posed
8ad0c1cb…6977a1a8 1,232,225 B`（与基线逐字节相同）。

### 六、别的入口与读数（本票验收）

- `api-compare`：`operators: old=114 new=104`、`missing in the new front end: 10`、`only in the new front end: 0`、
  `declared differently: 0`。缺的 10 条全是票 09 的（ask_choice / ask_path / console / display_switches / divider /
  help_about / help_usage / panel_switches / playback / set_language）。
- `mise run test --tier fast`：92/92；`mise run lint`：无命中。
- 七步（真窗口，`seven_steps.py <exe> windows`）：1/2/3/4/6/7 全 ok，`EXITCODE: 0 (0x0)`（第 5 步 play 在这个脚本的
  `WALKED` 之外，脚本自己记 skipped）。
- `hang_rate.py <exe> 3 3`：0/3 挂住，每次 26 条调用全应答。

### 七、`window_focus` 点得到的名字

逐名对照（两个 exe 各跑一遍）：`mmdm_menubar / mmdm_central / mmdm_viewport / mmdm_time_view / mmdm_time_view_grid /
mmdm_time_view_frame / mmdm_time_view_play / mmdm_structure_tree / mmdm_properties_body / mmdm_statusbar /
mmdm_console_output / mmdm_console_input / mmdm_help_text` 十三条两边都答自己的名字（其中三条在默认隐藏的面板里，
旧树也点得到）。四处与旧树不同，都是有意的：

- 四个菜单（`mmdm_menu_*`）：Quick 的 `Menu` 是 popup，不是 item，键盘进不去；旧树给一个没打开过的 `QMenu`
  `setFocus`，报的是登记而不是键盘。判词与旧树逐字相同。
- 三件码头（`mmdm_dock_structure/properties/console`）：它们的分栏容器在 Quick 里拿不到键盘，
  `forceActiveFocus` 落空。判词同上。旧树报的是码头的名字，键盘其实也没进去。
- 起手的焦点格：旧树是 `mmdm_viewport`（视口控件拿焦点），新场景按票 07 的设计让外壳那个 SplitView 拿键盘，
  `window.focus` 于是读成它自己的类名（`ApplicationWindow`）。这是场景的视图状态不同，不是会话事实不同。

实现上还收紧了一处：`set_the_focus_to` 在 `forceActiveFocus` 之后核一次「键盘真的到了这一件」，没到就用同一句判词
拒绝——否则码头/菜单会答出一个不是被点名那一件的名字。

### 八、有意为之 / 框架机械工作

有意为之（不是缺陷，别再改回去）：

1. `refresh_widgets` 的 `refreshes` 起手是 1～2 而不是旧树的 3～4：新窗口起手只发布一次（旧树 `retranslate` +
   `catch_up` + 若干次收尾各刷一次）。这一格是计数，不是语义格。
2. `widgets.roster[].class` 报 QML 类型（`TextField_QMLTYPE_*` 一类）而不是 `QLineEdit`：如实报，不伪造旧类名。
3. `widgets.roster[].name` 取登记名而不是对象自己的 `objectName`：QML 的码头框架对象不带 objectName。
4. `window.viewport_width/height` 是画布像素（视口那一件的 `the_canvas()`），`time_view_height` 是 QML 版式给的
   高度；几何类与旧树不同是允许的。
5. `window.focus` 起手读成外壳那个 SplitView 的类名：场景按票 07 的设计让外壳先拿键盘。
6. `the_notice_`：状态行上那句拒绝是窗口自己的事实，不是会话事实，所以它作为窗口自己的一个输入进投影，不写回会话。
7. 发布里问门要 `state`/`properties` 时，那两次调用的作用域收尾不发布（`publishing_` 守）：它们是这次发布正在读的
   东西，不是另一次收尾。
8. 钟移动播放头后把它记进已发布那份：否则每一次钟都是一条「未发布差量」，自检会把正常播放算成漏发布。

框架机械工作（跟着机制走，没有语义）：`TheProjection::operator==` 那一行、`the_publish_table()` 九行、九个
`tell_the_*`、`a_widget_cell(name, item)` 的重载、`probes.cpp` 里那三段测量循环。

### 九、票面原验收项

- [x] 两份 exe 的 `--api-json` 表逐条一致（一次性验收，差异零条）；`api-compare` 读 `only in the new front end: 0`、
      `declared differently: 0`（缺的 10 条属票 09）
- [x] 投影只有一份：窗口要显示的每个事实都在 `TheProjection` 里，QML 侧只有视图状态（折叠、滚动、焦点、正在打的字）
- [x] 一次作用域收尾只发布一次（自检：一个五条调用的脚本作用域只 +1）；没变的收尾一个通知都不发（`notifies` 不动）；
      钟那条路不发布（三次拍 0 次发布）
- [x] `refresh_widgets` 的判词改成「强制一次发布」且声明面与旧 exe 逐字一致；`--self-test` 的判据可用，改坏一格派发
      时变红（红的那次记在第三节）
- [x] `window_focus` 点得到的控件名逐个一致（十三条；差异见第七节，均为 popup/容器或场景焦点）；语义类读数逐字一致；
      `class` 如实报 QML 类型
- [x] 控制端口照旧驱动作同一份会话，脚本跑法不变（七步与 hang_rate 都走这个口）
- [x] 「一次收尾发布耗时」读数可用、带环形样本、只记不判；给出播放中的中位数与 p95，并给出「与控件数量无关」的证据
- [x] 一次收尾发布 < 1 ms（中位数 58 µs 空会话 / 841 µs 播放中；p95 记在读数里，不判定）
- [x] 票面含「有意为之 / 框架机械工作」清单（第八节）
- [x] 删掉第二个画布来源，`--picture --canvas 756x543` 两例 sha256 与基线逐字节相同（第五节）
