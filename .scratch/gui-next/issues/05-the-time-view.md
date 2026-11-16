# 05: 时间视图：行级 ListView 与行内批量绘制

**What to build:** 时间视图用 `ListView` 行级 delegate：行内自己批量绘制键、标尺、活动区间与当前帧线（配色按界线 c：墨色 WindowText、分隔 Mid、活动区间 Link、当前帧线 Highlight）；拖帧、缩放、滚动、跟随与「点菱形选中并跳帧」照旧。节点数按行，不按键。

**Blocked by:** 02

**Status:** resolved

- [x] 行、键、标尺、活动区间、当前帧线都画对（首次启动即正确，不是滚一下才对）
- [x] 拖帧、缩放、滚动、跟随与点菱形跳帧的手感与旧界面一致（脚本 + 截图）
- [x] 活动区间与当前帧线的配色与旧界面一致（截图对截图）
- [x] 节点数按行不按键（同一行表下节点计数可证）
- [x] 票面含「有意为之 / 框架机械工作」清单

## 0. 这一票落下的文件

| 文件 | 是什么 |
| --- | --- |
| `src/gui_next/time_view.h` | `TimeRowsFilter`（一份过滤代理，行源仍是 `RowsModel`）与 `TimeView` 的完整表面：读、写、显示三格、命中几何、行委托计数 |
| `src/gui_next/time_view.cpp` | 旧 `time_view.cpp` 的语义逐条搬过来（见 §5 清单）；信号只在格子真的动了的时候发 |
| `src/gui_next/interface_time.cpp` | 六条算子：`time_view`、`time_display`、`time_key`、`time_frame`、`time_cell`、`play`（`beat_viewport` 不在这一份，按 tech lead 2026-11-16 的补充归 03 的 `interface_viewport.cpp`） |
| `src/gui_next/qml/TimeViewPanel.qml` | 面板：播放键、帧框、两行读数、三个过滤器、标尺、行 `ListView`、当前帧线、数据行 |
| `src/gui_next/qml/TimeRow.qml` | 行委托：底色、行名栏、名字、一块 `Canvas` 批量画菱形/分隔/当前帧线 |
| `src/gui_next/palette.h` / `palette.cpp` | 裁决 1 之后新加的 `the_row_band_colour()`：隔行底由 `Base` 按旧代码自己的系数 1.03 派生（深色调色板的 `AlternateBase` 是强调色派生的，不是灰） |
| `src/gui_next/window.h` | 裁决 1 同意的那一格：`Q_PROPERTY(QColor colorRowBand)` 与它的一行 getter（就这一处，别的一行没动） |

没有动、也不该动的文件：`window.cpp`、`rows_model.*`、`Main.qml`、`interface_viewport.cpp`、`viewport.*`、`structure_view.*`、`src/gui/**`。

## 1. 算子表

`api-compare.py`（旧 `build/mmdm_gui.exe` 对新的 `mmdm_gui_next.exe`，本工作树）：

```
operators: old=114 new=81
missing in the new front end: 33        (含 beat_viewport：本树里 03 的那一份还没到)
only in the new front end: 0
declared differently: 0
```

这一票交回的六条，声明与旧表逐字相同（名字、summary、参数、values、写面、数据格）：

1. `time_view`（读，写面空）
2. `time_display`（读，写面空；`filter` 的 values 是 `selected,with_keys,all`）
3. `time_key`（读，写面空；values `delete`）
4. `time_frame`（写 view：光标）
5. `time_cell`（写 view：选择里的 key 与光标）
6. `play`（写 view：光标）

判词逐字照旧，实测三例：

- `time_frame` 打 `abc`：`time_frame: refusing: the frame box holds 'abc', and that is not a whole frame number; the cursor did not move`
- `time_cell` 点没有键的格子：`time_cell: refusing: the row 'bone:1' holds no key on frame 3, so there is no diamond there; nothing was done`
- `time_display` 给 `bogus`：`time_display: refusing: 'bogus' is not a row filter (selected, with_keys, all); nothing was done`

## 2. 真窗口读数（2560x1600 设备像素，1280x800 逻辑）

脚本：`.dsh/scratch/gui-next/round2/g05-time-view.py <exe> windows --shots <dir>`，外面套 `with_window_lock.py`，`MMDM_G05_LOCKED=1` 由锁那一层给。它自己拒绝在没拿锁时开真窗口。`--port 0` + `config/control-port.json`，不带一次合成点击；每张图都是窗口自己的 `screenshot` 算子。退出码 0x0。

| 步骤 | `time_view` 的答案（zoom / scroll / scroll_row / filter / rows / start / end / frame / playing / line_x） |
| --- | --- |
| 空会话 | 8 / 0 / 0 / selected / 0 / 0 / 0 / 0 / false / 168 |
| 载入 pmx（未选骨，选中模型行） | 8 / 0 / 0 / selected / 3 / 0 / 0 / 0 / false / 168，drawn = model:0, group:ungrouped, bone:1 |
| open_motion `append-keys.vmd` | 8 / 0 / 0 / selected / 3 / 0 / 20 / 0 / false / 168 |
| set_frame 12 | 8 / 0 / 0 / selected / 3 / 0 / 20 / 12 / false / 264 |
| 播放中（set_frame 15 之后） | 8 / 0 / 0 / selected / 3 / 0 / 20 / 15 / true / 288 |
| 停 | 8 / 0 / 0 / selected / 3 / 0 / 20 / 0 / false / 168 |
| zoom 24 / zoom 3 / zoom 8 | 24 / 3 / 8，`line_x` 都按 `168 + (frame−scroll)·zoom` 给 |
| filter with_keys | 5 行，drawn 含 model:0, group:ungrouped + 有键的两根骨 |
| filter all | 28 行 |
| filter selected（选 bone:0） | 3 行，drawn = model:0, group:0, bone:0 |
| scroll_row 2（只有 3 行时） | 夹回 0 |
| scroll 4 | scroll 4，`line_x` 136（列左移，游标在名栏里就不画线） |
| zoom 48 + set_frame 19（跟随） | 视口只装得下 11 列，于是 `scroll` 从 0 跟到 **17**、`line_x` 264；标尺随之从 17 起（`13-followed.png`：17/18/19/20 四个刻度、当前帧线在 19、帧 20 的菱形还在） |
| time_frame 7 | `{"text":"7","frame":7}`，接着的读数是 frame 7 |
| time_key delete | `{"key":"delete","presses":1,"landed":"delete_key"}` |
| 再载入同一个 pmx 四份 + filter all | 136 行 |
| scroll_row 40 | 40（136 行的表里夹到 40） |
| open_motion 之后**不 set_frame** 的标签 | `帧 0 / [0..20] t = 0.0 s (30 fps)`（`14-labels-after-motion.png`）——见 §2.1 |

七步脚本（`seven_steps.py … windows`）同一份 exe、同一把窗口锁：`open`/`import_pmx`/`select_bone`/`scrub_frame` 四步都答 ok（第 4 步 `set_frame` 的判词是「the session stands on frame 12 of [0, 20]」），`close` 退出码 `0x0`；`steps.json` 在 `verify-g05-win/`。

行模型给的「有键的行」是 `model:0 [0,20]`、`group:ungrouped [0,20]`、`bone:7 [0,20]`、`bone:8 [0,20]`（`row_model` 读数），全表 8 条键；时间视图画出来的菱形正好落在这些行、这些帧上（截图 `02-motion.png`、`08-all.png` 与像素普查一致）。

### 2.1 复核抓到的缺陷：区间变了而帧没变时标签是旧的（已修）

tech lead 的真窗口探针（`label_stale_probe.py`，图在 `verify-g05-labels/`）：`add_model` + `open_motion`（区间 0..20、30 fps、帧仍 0）之后标签还是 `帧 0 / [0.0] t = 0.0 s (0 fps)`，同一张图里标尺与菱形已经是对的；再 `set_frame(12)` 才跳成 `帧 12 / [0.20] t = 0.4 s (30 fps)`。

根因：`rangeText`/`timeText`/`dataText`/`dataCountsText` 四格的 NOTIFY 都挂在 `frame_changed` 上，而 `show_rows` 在「区间/fps 动了但帧没动」时只发 `range_changed`。旧树的 `refresh_labels()` 在 `show_rows` 里无条件重算，所以旧版不会有这一眼。

修法（选的是第一种形状）：四格有自己的信号 `labels_changed`，由**帧、区间（含 fps）、过滤后行表的形状（行数或键数）、语言**四处都发；`submit_frame_text` 改问题行时也发它。`announce()` 把「行表形状」也比进来（`TimeBefore` 带 `drawn_rows`/`drawn_keys`），`set_marked` 也走一遍 `announce`——所以「任何一格输入变了就重算」对四格都成立。

回归读数（真窗口，`g05-labels.py verify-g05-win`，条带 = 控件那一行 490,340,1500,60）：

```
00-empty.png                     vs 14-labels-after-motion.png       differing pixels: 11971
14-labels-after-motion.png       vs 02-motion.png                    differing pixels: 0
14-labels-after-motion.png       vs 04-stopped.png                   differing pixels: 0
```

- `14-labels-after-motion.png`：`open_motion` 之后**不 set_frame** 直接截的图，标签读作 `帧 0 / [0..20] t = 0.0 s (30 fps)`（放大图 `crop-labels-motion.png`）。
- 与空会话（`帧 0 / [0..0] t = 0.0 s (0 fps)`）的条带差 11971 个像素——修之前这两张是同一张图（tech lead 那张 `verify-g05-labels/a-after-motion-label.png` 就是修前的样子）。
- 与同一状态再截一张（`02-motion.png`）差 0；与「停」之后（帧回到 0、区间仍是 0..20）也差 0——同一状态同一张图。

## 3. 节点数按行，不按键

数法：每行委托 `TimeRow.qml` 在 `Component.onCompleted/onDestruction` 里增减 `TimeView::row_nodes_`（`note_a_row_node`）。这一行怎么读：

```
[OK] time view: <N> row delegate(s) carry <M> row(s) and <K> key(s)
```

- **N** = 现在活着的行委托（`QQuickItem`）个数，也就是 `ListView` 按视口建出来的那些；
- **M** = 过滤之后这张表有几行（与 `time_view` 读数里的 `rows` 同一个数）；
- **K** = 这 M 行握着的键总数（菱形要画的那些点）。

三个数只有**在变了的时候**才打一行（裁决 2）：去抖定时器是 50 ms 且每次变化都重开，所以一次重建只落一行、一次什么都没改的作用域收尾不落行。这一跑的 `gui.log` 里正好 9 行（`grep 'time view:' gui.log`），每一行都是一个落定后的新状态，没有重复、没有过渡值，40 来次算子调用里剩下的都没落行。菱形没有自己的节点：一行的全部键、行分隔、名栏分隔、当前帧线都由该行那**一块** `Canvas` 一次画完；标尺是另一块 `Canvas`。

真窗口一跑的读数（`gui.log`，按时间先后）：

```
[OK] time view: 3 row delegate(s) carry 3 row(s) and 0 key(s)         载入 pmx、选中一行
[OK] time view: 3 row delegate(s) carry 3 row(s) and 4 key(s)         open_motion：3 行、4 条键
[OK] time view: 5 row delegate(s) carry 5 row(s) and 8 key(s)         with_keys：5 行、8 条键
[OK] time view: 28 row delegate(s) carry 28 row(s) and 8 key(s)       all：28 行（视口装得下）
[OK] time view: 3 row delegate(s) carry 3 row(s) and 4 key(s)         selected：3 行、4 条键（model:0 与 ungrouped 各 2）
[OK] time view: 3 row delegate(s) carry 3 row(s) and 2 key(s)         改选 bone:0：3 行、2 条键（只剩 model:0 的）
[OK] time view: 1 row delegate(s) carry 1 row(s) and 0 key(s)         selected 且选中的是最后一个模型：1 行
[OK] time view: 35 row delegate(s) carry 136 row(s) and 8 key(s)      五个模型：136 行只要 35 个委托
[OK] time view: 1 row delegate(s) carry 1 row(s) and 0 key(s)         回到 selected：1 行
```

（空会话那一格被 50 ms 去抖与紧接着的 `add_model` 合成了一行，所以这里没有它；`00-empty.png` 那张图证明没有行的时候场景是空的。）

最后一行是这一票要的那句话：同一份行表里 136 行、8 条键，节点是 35 个（视口能放下的行数），不是 136，也不是 136+8。第一、二行说明首次启动与首次载入就已经是企业家数（不是滚一下才对）：`00-empty.png` 里标尺的 0 与当前帧线都在 x=168 上，`01-imported.png` 三行各自在自己的槽上。

## 4. 配色（界线 c）：截图对截图

旧基线 `baseline-old/2-typed.png` 与新窗口同一批位置的颜色（RGB）：

| 用在何处 | 角色 | 旧（QWidget 风格） | 新（Fusion + 应用调色板） |
| --- | --- | --- | --- |
| 行名、标尺数字 | WindowText | 255,255,255 | 255,255,255 |
| 行分隔、名栏分隔、标尺刻度线外的分隔 | Mid | 40,40,40 | 40,40,40 |
| 菱形（活动区间） | Link | 153,235,255 | 153,235,255 |
| 当前帧线（2 px） | Highlight | 0,120,212 | 0,120,212 |
| 选中行底色 / 主选中 | 选中三格 | 51,77,128 | 51,77,128 |
| 名栏（名字所在的那一列） | Window | — | 30,30,30 |
| 列区（标尺下的画布） | Base | 45,45,45 | 45,45,45 |
| 隔行底（每两行一亮） | Base 派生 | 57→59（`alternateBase.lighter(103)`） | 45→46（`the_row_band_colour()`） |

四个判据色逐字节相同。

**关于 `AlternateBase`（裁决 1 已落）**：旧网格的两块底是 `base()`（名栏）与 `alternateBase()`（列区），旧跑里是 45,45,45 / 57,57,57。新窗口这一跑里 `QPalette::AlternateBase` 是 **0,26,104**（Qt Quick Controls 的 Fusion 深色调色板把它从强调色派生出来，不是灰），照旧铺列区会得到一大块海军蓝，违反 spec 用户故事 3 的「暗底」。所以这一票的底是同一批角色里的另一对：名栏 = `Window`（30,30,30）、列区 = `Base`（45,45,45），关系与旧一致（名栏比列区暗一档）。隔行底那条事实只有一处：`palette.cpp` 的 `the_row_band_colour()`（`Base.lighter(103)`，1.03 是旧代码自己的系数），QML 只绑 `backend.colorRowBand`。若 02 之后把 `AlternateBase` 映射回灰，换回两行绑定即可。

## 5. 逐行清单（旧 `src/gui/time_view.cpp` 793 行 / `time_view.h` 232 行）

### 5.1 有意为之（产品语义，必须保留）

| 旧位置 | 是什么 | 新位置与等价处 |
| --- | --- | --- |
| `TimeGrid::paintEvent` 242 | 网格底 `base()` | `TimeViewPanel.qml` 的 `theGrid`（`colorWindow`，见 §4 的偏离） |
| 245 | 列区 `alternateBase()` | 列区 `Rectangle`（`colorBase`，见 §4） |
| 267-268 | 奇数行整行 `alternateBase().lighter(103)` | `TimeRow.qml` 的底 `Rectangle`：`(index − scrollRow) % 2` 与 `backend.colorRowBand`（派生只有一处：`palette.cpp` 的 `the_row_band_colour`，`Base.lighter(103)`） |
| 249-260 + `ruler_step` 52-60 | 标尺：步长 1/5/10/50、起点是 step 的整数倍、只画 [start,end] 内、x<名栏宽不画、数字左对齐 x+2 垂直居中 | `TimeView::ruler_step()`（同一函数搬到 C++ 并作为 `rulerStep` 属性）与 `TimeViewPanel.qml` 的 `theRuler` 一块 `Canvas`；首帧的取整、范围裁剪、x 裁剪逐条照搬 |
| 250, 281, 284 | 标尺刻度线、行分隔、名栏竖线都用 `Mid`（旧代码如此；spec 的口径以旧代码为准） | 行 Canvas 与背景 `Rectangle`，`colorMid` |
| 276 | 名字与 Main/Member 的字色：不在选中里用 WindowText，选中里用 selection 字色 | `Text.color: marked ? colorSelectionText : colorWindowText` |
| 271-272 | 选中行的名栏底色（Main 亮一档、Member 暗一档）与主选中的粗体 | 名栏 `Rectangle`（`colorSelectionMain/Member`）+ `font.bold: main` |
| 277-279 | 名字 x=4、宽 = 名栏−8、右省略 | `Text`（`elide: Text.ElideRight`） |
| 287-301 | 菱形：`Link` 填充，半宽 `max(2,min(4,zoom/2))`，越界 ±4 不画 | 行 Canvas，同一公式与同一填充色 |
| 303-307 | 当前帧线：`Highlight`、2 px、只在 x 落在 [名栏宽, 右边界] 时画 | 行 Canvas + 标尺 Canvas + 背景 `Rectangle`；x 由 C++ 的 `line_x_`（`lineX` 属性）给，一处算 |
| 174-208 | `rows_on_screen` / `columns_on_screen` / `x_of_frame` / `frame_of_x` / `row_at` / `cell_of` / `identity_of_row`（都用 `floor_divide`） | `TimeView` 里同名同公式；网格的像素尺寸由 QML 的 `set_the_grid_extent` 交进来（旧的是 `resizeEvent`） |
| 310-335 | 按下：名栏不拖帧；行外（标尺/空处）开始拖帧并立刻落一次帧；行内只有按在菱形上才选中（否则什么也不做） | `TimeView::press_the_grid`（同一套分支） |
| 337-349 | 拖动只在按下时报告、同一帧不重复落；松开结束 | `drag_the_grid` / `report_a_dragged_frame` / `release_the_grid` |
| 351-364 | 滚轮：Ctrl 缩放（夹 3..48）、Shift 每格 5 列、否则每格 1 行 | `wheel_the_grid(notches, ctrl, shift)`；修饰键由 QML 的 `wheel.modifiers` 给（旧的是 `QGuiApplication::keyboardModifiers()`） |
| 366-373 | Delete 交给 `delete_pressed_` 并计数 | `send_key` 与 `delete_presses_`（`time_key` 用） |
| 514-531 `show_rows` | 记行/范围/游标/播放/fps，挑行、跟随、只在不聚焦时改帧框、刷读数 | `show_rows` + `announce`（只在格子真动时发信号） |
| 533-542 `show_frame` | 只搬播放头那一路：夹帧、跟随、刷帧框与读数 | `show_frame`——33 ms 的钟走的就是这一条（`window.cpp: beat_once`） |
| 544-551 `set_range` | 范围变了重新夹帧与列 | `set_range` |
| 553-559 `set_marked` | 选中变化重挑行 | `set_marked` + `choose_the_rows` |
| 561-587 `choose_the_rows` | 三个过滤器的语义：Selected = 选中行连同祖先链；WithKeys = 有键的行 ∪ 选择站着的行；All = 全部 | `choose_the_rows` 原样：`the_rows_the_selection_stands_on`、`the_rows_with_their_ancestors`、`is_among` 三个辅助函数逐行照搬；结果同时喂给过滤代理（`drawn_mask_`）与读数（`drawn_`），一处事实 |
| 597-638 `display`/`set_display` | **−1 表示这一格不动**、缩放夹 3..48、scroll 只前进不后退地夹进 [start,end]、scroll_row 夹进 [0, last]、换过滤器要重挑行 | 原样；返回值 = 动了几格 |
| 640-646 `last_scroll_row` | `max(0, 总行 − 视口行数)` | 原样（视口行数来自 `set_the_grid_extent`） |
| 652-662 `follow_the_cursor` | 游标出了可视列就把它挪到「游标 − 列数/4」；同一帧只跟一次 | 原样（`last_followed_frame_` 也在） |
| 699-716 `submit_frame_text` | 空/非整数按原文拒绝、不落帧；整数夹进范围并 `land_a_frame` | 原样（拒绝句逐字，含 `the cursor did not move`） |
| 722-745 `click_cell` | 先找行、再问这格有没有键；`group:`/`model:` 行是聚合行：只跳帧、不选键 | 原样 |
| 751-776 | `range_text` / `time_text` / `data_text`（`cache=none`）/ `data_counts_text` | 原样，同一个 `tr` key |
| 778-790 `refresh_labels` | **无条件**重算播放键字、两行读数、数据行（有拒绝就显示拒绝）、数据行的 tooltip 是计数行 | 属性 + `labels_changed`（帧/区间/fps/行表形状/语言任何一处动了都发；旧版是每次 `show_rows` 都算一遍，新版只在输入变了时算，等价）与 `playing_changed`；数据行的 `ToolTip.text = dataCountsText` |

### 5.2 框架的机械工作（不复刻，理由）

| 旧位置 | 旧框架逼出来的活 | 新版为什么不需要 |
| --- | --- | --- |
| 383-481 | `QWidget` + `QVBoxLayout`/`QHBoxLayout`、`addStretch`、`setFixedWidth`、`setMinimumHeight` | Quick 的 `ColumnLayout`/`Flow` 摆放；尺寸以 Qt Quick Controls 给的为准（界线之外） |
| 425-433, 677-692 | 一对 `QScrollBar` + `syncing_scrollbars_` + page step 互相回写 | 行轴交给 `ListView` 自己的 `ScrollBar`（`contentY` 与 `scrollRow` 两向同步、带守卫）；帧轴没有滚动条，滚动只有滚轮/菜单/`time_display` 三条 |
| 525-528, 536-539 | 聚焦判断 + `QSignalBlocker` 回写帧框 | `Binding { when: !theFrame.activeFocus }` |
| 438-448, 477, 589-595 | `QToolButton` 的 checkable/exclusive 状态由 `sync_filter_buttons()` 手动同步 | `ButtonGroup { exclusive: true }` + 三条 `Binding` |
| 148-241 | `set_rows`/`set_range`/`set_view`/`set_marked` 逐个推给内层控件，`update()` 排重绘 | 一份模型 + 属性通知；行由 `ListView` 虚拟化，一块 `Canvas` 一次画完 |
| 239-308 | `paintEvent` + `QPaintEvent` 脏区、整格重绘 | 每行自己的 `Canvas`，只有该行的输入变了才 `requestPaint()` |
| 366-373 | `keyPressEvent`（控件自己接 Delete） | 面板不接键盘；键从 C++ 那一处进（07 的入口）。`send_key` 仍留给 `time_key` |
| 277-279 | `QFontMetrics::elidedText` | `Text.elide` |
| 351-364 | `QWheelEvent::angleDelta` + 全局修饰键 | QML `WheelHandler` 的 `angleDelta` / `modifiers` |
| 445-476 | 六个 `QObject::connect` 把控件事件接回自己的槽 | QML 直接调同名 `Q_INVOKABLE`（`press_the_grid`/`drag_the_grid`/`release_the_grid`/`wheel_the_grid`/`submit_the_frame`/`play_pause_pressed`/`choose_the_filter`） |

### 5.3 新树里新长出来的（旧树没有对应行）

- `row_is_drawn(row)` / `drawn_mask_`：过滤代理问视图「这一行过不过」，因为祖先链只有视图手里那份带 `parent` 的行表算得出来（`RowsModel` 没有 parent role，也不该为这一票加）。
- `row_nodes_` + `report_the_row_nodes()`：§3 的节点计数（一行日志）。
- `lineX` 属性：把 `line_x_` 交给 QML 与 `time_view` 读数共用一个数。
- `set_the_grid_extent`：QML 把网格像素尺寸交进来（旧的 `resizeEvent`）。这一格是「跟随播放头」与「`scroll_row` 的夹取」的分母，所以 QML 在 `Component.onCompleted` 里也交一次：只挂 `onWidthChanged` 会让 C++ 在窗口摆好版之后仍以为网格是 0 宽，`scroll` 就永远不跟（§2 的跟随那一行是补上之后才有的读数）。

## 6. 复跑

```sh
# 构建 / 快档 / 打包
mise run build
mise run test --tier fast          # 92/92 绿（本工作树，2026-11-16，-j 4）
mise run pack                      # 绿：便携构建 + 包判据 + zip（261 entries / 37855802 B）

# 算子表
python .dsh/scratch/gui-next/api-compare.py build/mmdm_gui.exe build/mmdm_gui_next.exe

# 真窗口：七步
python .dsh/scratch/gui-next/round2/seven_steps.py build/mmdm_gui_next.exe windows --shots <dir>

# 真窗口：时间视图这一票的走法（截图 + 读数 + 节点计数）
MMDM_G05_LOCKED=1 python .dsh/scratch/gui-next/round2/with_window_lock.py -- \
  python .dsh/scratch/gui-next/round2/g05-time-view.py build/mmdm_gui_next.exe windows --shots <dir>

# 同一走法在 offscreen 上（无真窗口，只验流程）
python .dsh/scratch/gui-next/round2/g05-time-view.py build/mmdm_gui_next.exe offscreen --shots <dir>

# 标签那一行（§2.1 的回归读数）
python .dsh/scratch/gui-next/round2/g05-labels.py .dsh/scratch/gui-next/round2/verify-g05-win
```

读数与截图留在（都在主检出的 scratch，工作树外只写这一处）：

- `.dsh/scratch/gui-next/round2/verify-g05-win/`：`walk.json`、`gui.log`、`steps.json`（七步）、15 张真窗口 PNG（`00-empty.png`、`01-imported.png` 到 `13-followed.png`、`14-labels-after-motion.png`，2560x1600）、放大对照 `crop-motion.png`、`crop-all.png`、`crop-follow.png`、`crop-labels-motion.png`
- `.dsh/scratch/gui-next/round2/verify-g05-offscreen/`：同一走法的 offscreen 版（1280x800）
- 脚本：`g05-time-view.py`（这一票的走法）、`g05-labels.py`（§2.1 的条带读数）、`g05-crop.py` / `g05_png.py`（纯标准库看图，供像素普查）、`g05-summarize.py`（把 `walk.json` 摊成 §2 那张表）

## 7. 欠账 / 没能在这一票里证明的

1. **33 ms 的钟只搬播放头**（裁决 3，认这条欠账）：`beat_viewport` 归 03，所以本工作树里 `beat_once` 每天跳过那一次调用，播放时游标不会自己走。这条要在 03 合进来之后用它的读数补成读数。**间接证据（标明是间接的）**：播放的 0.6 s 里 `gui.log` 没有多出一行 `time view:`——场景没被重建；但这条只说明「没重建」，不说明「钟搬了播放头」，后者等 03。
2. **拖帧/滚轮/滚动条拖动**：这台机器不许合成点击，07 的窗口手势入口还没到。按下→拖动→松开已经接到与 `set_frame` 同一条 `land_a_frame`；脚本能走的是同一落点的 `set_frame` 与 `time_frame`。过滤器按钮同理（点它走 `choose_the_filter`，`time_display(filter=…)` 走 `set_display`，两条汇到同一个 `choose_the_rows`）。
3. **网格上的 Delete 键**：面板没有键盘入口（07 的事），`time_key` 仍从 C++ 那一处进。
4. `beat_viewport` 的十一格读数与「一次装配都没有」的账归 03/08。

## 8. 三条裁决的落点

1. **`AlternateBase`**（裁决 1）：不铺海军蓝这一条照办；派生搬进 C++——`palette.cpp` 的 `the_row_band_colour()`（`Base.lighter(103)`，注释说清为什么不是 `AlternateBase`），`window.h` 加一格 `colorRowBand`，QML 只绑这一个属性。`window.cpp` 与别的文件一行没动。
2. **节点计数那行日志**（裁决 2）：留着，但只在这三个数（`rowNodes` / 行数 / 键数）变了的时候打；去抖 50 ms 且每次变化都重开，所以一次重建落一行、什么都没改的作用域收尾不落行。§3 写了这一行怎么读。
3. **钟与播放头**（裁决 3）：认账，等 03 的 `beat_viewport` 合进来补读数；§7 第 1 条留在票面并标明现有的证据是间接的。
