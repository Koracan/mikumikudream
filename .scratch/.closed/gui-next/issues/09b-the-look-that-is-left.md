# 09b: 剩下的观感差额（界线 c 的最后一格 + 三处可见差别）

**What to build:** 把「新树与旧树肉眼可见不一样」的那几处收掉。这不是新功能：旧 GUI 长这样，新树长那样，用户第一轮抱怨的就是观感，所以这几处必须对上，每一处都要并排截图。

三件：

1. **勾选按钮的配色**（界线 c 的调色板角色缺一格）。旧图「选中的行」是亮蓝底 + 深字；新图是灰底 + 浅字。未选中的按钮旧图是深底细边，新图是中灰实底。
   要求：这一格颜色在 C++ 里给出（QML 里**不许**出现十六进制），并且两处勾选控件（时间视图的三个筛选按钮、属性面板的 perspective 勾选框）都走同一个角色。旧的取值以平台自己的样式**实际读的那个角色**为准，别凭截图猜色号。
2. **菜单行旁的快捷键**。旧图菜单展开后每行右边写着快捷键；`menu_model` 的 `shortcut` 一格（票 07 的键表填的）已经在，缺的是 `ShellMenuBar.qml` 的 delegate 只画 `model.label`。
3. **菜单行高**（票面原先写成「结构/时间视图行高」，那是我的错，已按实测更正）。实测 2560×1600 图：结构视图选中行**两棵树都是 36 设备像素**（y 380..415）、时间视图行距两棵树都是 32 设备像素，所以那两处没有差额；46 / 56 是**菜单行**（旧 = 字体高 + 8，WinUI3 的算法；新 = Fusion 的 6 内边距）。一处调完（菜单只有一个 delegate）。

**Blocked by:** 02（调色板）、04（结构视图）、05（时间视图）、07（菜单模型的快捷键字）

**Status:** resolved

- [x] 上面三件各自成立，每件给一张「旧 / 新」同区域并排截图（放大两倍），落在 `.dsh/scratch/gui-next/round2/09b/`
- [x] QML 里仍然零十六进制颜色（`grep -n '#[0-9a-fA-F]\{3,8\}' src/gui_next/qml/*.qml` 为空）
- [x] 勾选控件的取值来自 C++ 的一个角色，两处都走它（`palette.h` 的 `the_check_paint()` 一处；`window.h` 两个属性把它的两格交给 QML）
- [x] 快档 92/92；`api-compare` 三行不变（本票不注册任何算子）
- [x] 真窗口七步 `EXITCODE: 0 (0x0)`
- [x] 票面含「有意为之 / 框架机械工作」清单

**边界的边界：** 这一票只碰画与量的东西（`palette.cpp/.h`、`qml/ShellMenuBar.qml`、`qml/TimeViewPanel.qml`），外加 lead 为这一票放宽的两处：`window.h` 的 4 行、`qml/PropertiesPanel.qml` 里那一个勾选框。`qml/StructurePanel.qml` **不需要**改动：行高实测已与旧树相同。
不许碰 `interface_*.cpp`、`window.cpp`、`keymap.*`、`action_table.*`、`window_gesture.*`、`viewport.*`、`properties_panel.*`、`structure_view.*`、`time_view.*`、`rows_model.*`、`src/gpu_render/**`、`src/host/**`、`src/operators/**`、`src/gui/**`（只读）、`test/**`。

## Comments

### 1. 第一件：那一格是 `QPalette::Accent`，不是 `Highlight`

读法不是猜色号，是两条独立的证据：

- 旧树没有任何主题代码（`grep setStyle/setPalette/QPalette src/gui` 只命中它自己画的几处），旧控件的样式是平台的 WinUI3 样式。扒 6.11.2 的源码：`qwindows11style.cpp:3099-3107` 的 `controlFillBrush`：`isChecked(option)` → `calculateAccentColor(option)` → `option->palette.accent().color()`；`:3127-3143` 的 `controlTextColor`：checked 那一列是 `textOnAccentPrimary`，暗色主题里是纯黑。
- 真窗口进程里读出来的调色板（临时把整张表打了一遍，读完即撤）：`Highlight #0078d4`、`Accent #4cc2ff`、`HighlightedText #ffffff`、`Base #2d2d2d`、`Mid #282828`、`Window #1e1e1e`。旧图选中筛选按钮的底色量得 `(76,194,255)` = `#4cc2ff`，与 `Accent` 逐字节相等；旧图当前帧线量得 `#0078d4`，与 `Highlight` 相等。两格是两件事，不能互相顶替。

所以：

- `palette.h/.cpp` 出 `the_check_paint()`：`fill = the_application_colour(QPalette::Accent)`；`text` 按旧样式的规则给（暗色主题黑、亮色主题白）。
- **压在 Accent 上的墨不是调色板角色**，是 WinUI3 样式里的常量（`textOnAccentPrimary`，`qwindows11style.cpp:3127-3143`）。我们给它一个角色（`CheckPaint::text`）只是为了 QML 读得到，不声称它是主题语义——所以它不走 `colorHighlightedText`（那一格是选中行的白字，语义不同）。
- `window.h` 加 4 行把这两格交给 QML：`colorCheckFill` / `colorCheckText`。
- 未勾选那一档：旧树是 WinUI3 的 `fillControlDefault`（≈ `#2b2b2b`，量得 `(43,43,43)`）与 `frameColorStrong`（量得 `(46,46,46)`），都不是角色；调色板里最近的两格是 `Base` 与 `Mid`，QML 用这两格，未勾选因此是深底 + 一像素细边。
- 时间视图三个筛选按钮收成一个 `Repeater` + 一个 delegate（同一对角色只写一遍；三个 `objectName`、三个注册名、三档 filter 名逐字保留）。属性面板的 perspective `CheckBox` 换掉 indicator 走同一对角色——Fusion 的 `CheckIndicator` 读的是 `base`/`text`，不读这一对，所以那一处不是字面一行，是那一个勾选框的 indicator。

### 2. 第二件：快捷键列

`menu_model` 的 `shortcut` 一格（`keymap.cpp` 的 `key_combination_text`）本来就有值，缺的只有 delegate。`ShellMenuBar.qml` 把四个 Instantiator 的 delegate 收成一个共享 `Component`，行里左边是 `model.label`、右边是 `model.shortcut`（右对齐、与行字同色、空串不占位）。**不设 `Action.shortcut`**：键位仍然只从 C++ 那一处进（界线 b，注册一条快捷键就会绕过焦点规则）。

### 3. 第三件：菜单行高与内边距

- 行高按平台的算式给：`implicitHeight: FontMetrics.height + 8`（`qwindows11style.cpp:2445` 的 `menuItem->fontMetrics.height() + 8`，QML 里用的是同一个 `QFontMetrics` 度量对象）。落地值 23 逻辑像素 = 46 设备像素，图上也量得 46；改之前是 Fusion 的 `max(20, 字高 + 12)` = 28 逻辑像素 = 56 设备像素。
- 内边距按旧样式的 `contentHMargin = 6`（`qwindows11style.cpp:53-54`）：上下各 4（就是那个 `+8`），左右各 6。
- 一处调完：菜单行只有一个 delegate，四个菜单共用。

### 4. 截图（`.dsh/scratch/gui-next/round2/09b/`）

- `item1-checked-filter-old-left-new-right.png`：左 = 旧基线 `baseline-old/1-imported.png`，右 = 新树同一场景（`new-final/1-imported.png`，走完 open / import_pmx / select_bone / scrub_frame 之后由窗口自己的 `screenshot` 拍的），都是 2 倍。选中 = 亮蓝底 + 黑字，未选中 = 深底 + 细边，两边同一个关系。
- `item2-menu-shortcuts.png`：新树编辑菜单展开（2 倍）：撤销 `Ctrl+Z`、重做 `Ctrl+Shift+Z`、打关键帧 `Return`，与旧键表逐字相同；`old-keymap.txt` 是旧 exe 的 `--call keymap` 读数（18 行里 10 行的 landing 是 menu_row）。
- `item3-menu-row-height.png`：新树视图菜单 2 倍；行距量得 46 设备像素。
- 旧侧为什么没有菜单展开的图：旧树的菜单是 QMenu，一个独立的顶层窗口，而旧树的 `screenshot` 算子抓的是 `window.grab()`（控件树），所以旧基线图从来没有菜单展开的样子，这一票也拍不出来。第二、三件的「旧侧」因此是**读数**（旧 keymap 的十行组合串）与**旧样式的算式**（引到行号），新侧是图；第一件两边都是图。
- 拍菜单的做法（**测试手法，产品路径里没有合成点击**）：给本进程自己的窗口句柄 `PostMessage(WM_LBUTTONDOWN/UP)`，坐标是菜单栏那一格的客户区坐标；不 `SetCursorPos`、不 `SendInput`、不 `mouse_event`，桌面指针一动不动。脚本 `09b/menu_shot.py`，拍完立刻点一下空白处把菜单关掉。

### 5. 读数

- `mise run test --tier fast` → 92/92 绿（`#20261116T151931Z-fast-j8`，branch `gui-next/09b-the-look-that-is-left`，exe-sha256=`4c16e8f4…`）
- `python .dsh/scratch/gui-next/api-compare.py build/mmdm_gui.exe <worktree>/build/mmdm_gui_next.exe` → `operators: old=114 new=100` / `missing in the new front end: 14` / `only in the new front end: 0` / `declared differently: 0`
- `python .dsh/scratch/gui-next/round2/seven_steps.py <exe> windows --shots …` → 六步走完（`play` 这一步脚本自己的 `WALKED` 还没收），`EXITCODE: 0 (0x0)`
- `grep -n '#[0-9a-fA-F]\{3,8\}' src/gui_next/qml/*.qml` → 空

### 6. 有意为之 / 框架机械工作

有意为之（产品语义，保留）：

- 勾选控件的底色 = `QPalette::Accent`（旧样式读的就是这一格）；墨 = WinUI3 的 `textOnAccentPrimary`（暗色黑 / 亮色白），在 C++ 里给它一个名字，但不冒充主题角色。
- 未勾选 = `Base` 底 + `Mid` 一像素边（旧树那两格是样式常量，调色板里最近的两格）。
- 三个筛选按钮是一个控件的三种状态：一个 Repeater、一个 delegate、三个名字逐字保留（`mmdm_time_view_filter`、`…_with_keys`、`…_all`），`filterName` 的绑定也只写一遍。
- 菜单行高 = 字体高 + 8；左右内边距 = 6（旧的算式与常量，引到行号）。
- 快捷键只是**行旁的提示**：不注册 `Action.shortcut`，键盘仍只从 C++ 的键表进。
- 属性面板的勾选框走同一对角色（窗口里第二个勾选控件）。

框架机械工作（不复刻，理由）：

- QMenu 的 `menuHasCheckableItems`（只要菜单里有可勾行，整个菜单都留出打勾那一列）：QML 的 `MenuItem` 按行留列。于是视图菜单里两行不可勾的行（重置物理、播放/暂停…）比旧图偏左 20 逻辑像素，其余三个菜单（没有可勾行）与旧图一致。复刻它要 `menu_model` 再多给一格（「本菜单有没有可勾行」），不在本票边界内。
- WinUI3 的圆角高亮、分隔线画法、勾选框的圆角：控件级外观，规格里明说不在 1:1 之内。
- 旧树把组合串塞进 `QAction` 由 QMenu 画：新树是模型的一格文本 + delegate 自己画（`QAction` 不存在了）。
- 三个筛选按钮的宽高仍是 Fusion 的（80×24 逻辑像素），旧树是随字收的（约 59×17）。本票只改配色；尺寸属于控件级外观。
