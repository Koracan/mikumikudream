# 18: 面板的叉点了没反应

**What to build:** 结构视图与属性视图标题栏上的 ✕ 点了窗口没有反应。会话那边其实已经关掉了——是窗口自己没听。

**Evidence（我自己跑的，真窗口，窗口逻辑坐标）**：

```
点之前  panel_switches: viewport, timeline, structure, properties
在 226,30 上 press/release（window_pointer 答 item=mmdm_dock_close_structure）
点之后  panel_switches: viewport, timeline, properties      ← 会话说结构面板已关
同一时刻的 screenshot：结构面板仍然画在左边，宽度 240 不变
widgets 花名册：mmdm_dock_structure (240, 0) 仍在
```

**Root cause（已定位）**：`src/gui/qml/Main.qml` 里只有 `ConsolePanel` 与 `HelpPanel` 绑了 `visible: backend.consoleVisible / helpVisible`；`StructurePanel`、`ViewportPanel`、`TimeViewPanel`、`PropertiesPanel` **一行 visible 都没有**，所以这四块永远显示。`window.h` 里六个属性（`viewportVisible`/`timelineVisible`/`structureVisible`/`propertiesVisible`/`consoleVisible`/`helpVisible`，都是 `NOTIFY panels_changed`）早就齐了。

**Blocked by:** 17

**Status:** resolved

- [x] 四块面板的 `visible` 都绑到对应的属性（不是另加一套状态）。
- [x] 关掉结构面板之后：截图里它不在；花名册里它的宽度为 0 或不在；中间那一栏补上它让出的像素；`panel_switches` 与窗口一致。
- [x] 再从「视图」菜单把它开回来：回到原来那一栏的位置与宽度，菜单勾选状态与之一致。
- [x] 属性面板同样一遍。
- [x] 六个面板各开各关一轮的读数（不只是这两个）：至少证明隐藏/显示不会把别的面板挤没。

## 判据

- 每一步给 `panel_switches`、`widgets` 花名册里那一块的 (x, width)、以及一张窗口自己的 `screenshot`。
- 关闭后 `mmdm_viewport` 的宽度应等于它加上结构栏让出的像素（现在 716，结构 240 + 分隔条 6）。
- 不许把可见性做成第二份状态（投影里那六格就是来源）。

## 落地记录（分支 `gui-next/18-the-cross-does-nothing`，从 `integrate` 起）

### 一、四行

`src/gui/qml/Main.qml` 的 `StructurePanel` / `ViewportPanel` / `TimeViewPanel` / `PropertiesPanel` 各加一行
`visible:`，读 `window.h` 里早就有的那四个 `*Visible`（`NOTIFY panels_changed`）。没有第二份状态：投影里那六格
就是来源。`ConsolePanel` / `HelpPanel` 本来绑的就是这一条信号，六块现在同一条路。

### 二、隐藏不该丢尺寸，也确实没丢

上一棒留话说「重新显示时尺寸回不去，中间那栏占满 1280，说明 SplitView 把隐藏项移出后 preferredWidth 丢了」。
拿窗口自己的花名册逐段量过，没有丢：结构栏 240 → 关 → 开，回来 240；先用 `divider` 拉到 300 → 关 → 开，
回来 300；右栏 360 同样；两块都关掉再按两种顺序分别开，先开的那块占 240/360、另一块补剩下的；六块全开时
再把结构栏关了开，240 与 716 都回来。

那条 FAIL 的来源不是布局，是脚本：第七步关掉结构栏之后直接点「视图」菜单那一行，可菜单根本没打开（第 234 行
点行之前第 224 行开过菜单，第七步少了这一下），点击落在了视口上，面板一直关着；于是末尾那次的 1280 是「两块
侧栏都关着」的正确宽度，不是「显示后回不去」。脚本补上开菜单那一下，同一条判据就回 716。所以这一票没有加
`onVisibleChanged` 去重给 preferred 值：那行代码在这里是空的，而按一个记下来的常数去重给，反而会把 `divider`
刚量到 300 的那一栏弹回 240。

### 三、菜单行是开关

`trigger_action action='mmdm_action_view_structure'` 落到 `switch_panel`，`on` 那一格来自
`ArgFrom::PanelSwitch`：读面板当前那一格，给它的反面。所以一行只翻它自己那一块，✕ 也只关它自己那一块。
脚本里原来把「关掉 A 之后 B、C 也该开着」「关掉 D 之后 A 仍然开着」当成了期望，现在每条期望都写整张六格盘。

### 四、四条读数（`the_readings.py`，一个真窗口，201 条判据全过）

| 动作 | `panel_switches` | 花名册 | 视口 / 中间栏 |
| --- | --- | --- | --- |
| 点结构栏 ✕（之前 240，视口 716） | 只剩 viewport, timeline, properties | `mmdm_dock_structure` `visible=false`，几何留着隐藏前的 0,28 240x746 | 中间栏 0,28 958x746，视口 958 = 716 + 240 + 2 |
| 视图菜单那一行 | viewport, timeline, structure, properties | `visible=true`，回到 0,28 240x746 | 中间栏 242,28 716x746，视口 716 |
| 点属性栏 ✕（之前 320） | 只剩 viewport, timeline, structure | `mmdm_dock_properties` `visible=false`，留着 960,28 320x746 | 中间栏 242,28 1038x746，视口 1038 = 716 + 320 + 2 |
| 视图菜单那一行 | 四块又都在 | `visible=true`，回到 960,28 320x746 | 中间栏 242,28 716x746，视口 716 |

「花名册里宽度 0 或不在」这一条，产品给的是第三种：项还在名册里、`visible=false`，宽高是隐藏前那一对（Qt 不
把已隐藏项的几何清零，没显示过的才报 0，比如开窗时的 console/help）。面板真的没了这一件事由截图与
`panel_switches` 说；名册这一格说「它不在可见的那一份里」。要让名册把隐藏项的宽高清零，就是改 `widgets` 那条
读数本身，不在这一票里。

菜单勾选：结构栏关着时它的行是空方块（复选框里 0 个亮像素），视口那一行仍是勾（>20 个）；开回来之后结构行
又是勾。属性栏同样。

六块各开各关一轮（视口、时间视图、控制台、帮助页各走一遍菜单行或 ✕）：关掉的那块在画面里没有、`panel_switches`
里是 false，让出的像素被同栏的另一块接走；六块全开时

    viewport 242,28 716x275   timeline 242,307 716x102   central 242,28 716x382
    structure 0,28 240x382    properties 960,28 320x382   console 0,412 1280x200   help 0,614 1280x160

没有一块被挤掉（每块宽高都为正），中间栏 382、控制台 200、视口 716 与开窗时同一组数。

### 五、绿

- `mise run build`：绿。
- `mise run test --tier fast`：`counts: cases=89 passed=89 failed=0 errored=0 skipped=0 unknown=0 => green`。
- `mise run lint`：无命中。
- 七步（`python .scratch/gui-next/harness/window.py walk build/mmdm_gui.exe`）：7/7 ok，`EXITCODE: 0 (0x0)`。
- 像素基线（`window.py --shots build/pictures pictures build/mmdm_gui.exe`）：`empty 6dbc050f… same`、
  `posed 8cad552d… same`。
- 票 16 的读数（`python .scratch/gui-next/readings/16/the_readings.py …`）：22 条全过，`EXITCODE: 0 (0x0)`。
  那一份读数目录留着票 16 自己的提交，没有被这一票的重跑覆盖。

### 六、边界

改了 `src/gui/qml/Main.qml`（四行）、`src/gui/key_widgets.cpp`（一行：帮助页进名册，否则第六条面板没有自己
的矩形可读）、票的读数脚本与票面。没有加算子，没有动 `TimeViewPanel.qml`（票 17 在改）、没有动 `window.{h,cpp}`。
