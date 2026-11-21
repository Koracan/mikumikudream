# 17: 时间视图的五处：方向键、按钮靠右、竖线、失焦、隔行底色

**What to build:** 时间视图（`qml/TimeViewPanel.qml`、`time_view.*`、行 delegate）的五件事，一处做完：

1. **左右方向键要能调帧位置**。现在按左右没有任何反应。旧实现里是**焦点决定**：树的控件拿到焦点时左右归它（折叠），其余时候左右落到步帧。今天结构视图的键盘入口（票 04b 的 `handle_the_key`）把这两颗键全吃了，时间视图永远看不到。
2. **三个筛选按钮靠右**。「选中的行 / 有键的行 / 全部行」在旧图里贴在行的右端；现在跟在帧标签后面。
3. **播放头那条蓝线必须是一整条**。现在看得出是分行画的（行与行之间有缝、粗细不匀）。画的时候可以分段，但看上去必须是一条。
4. **点空白处帧输入框要失焦**。与票 15 给属性格做的那套一致（点面板空白 → 键盘离开 → 该确认的确认）。
5. **隔行底色对比不够**。用户给了旧实现的图作参照：交替行一眼能分出来。

**Blocked by:** 15, 16

**Status:** ready-for-agent

## 每一件的判据（读数进票面）

1. 焦点在结构树时按左右 → 折叠/展开、帧不动；焦点在时间视图（或窗口自己）时按左右 → 帧 ±1、折叠不动。四条读数并排。
2. 三个按钮的右边缘与行区右边缘的距离（像素），并给一张截图。
3. 沿播放头那一列逐像素扫：线色的**连续段数必须是 1**（现在会是多段），并给放大截图（2 倍）。
4. 点面板空白（用票 16 的 `window_pointer`）前后：`window.focus`、帧输入框的文本与 `time_frame` 的相位。确认规则与票 15 一致。
5. 交替两行的底色（RGB）与差值；给一张截图，与用户参照的观感一致。

## 器具

- 指针：`window_pointer`（票 16，窗口逻辑坐标）。
- 窗口：`python .scratch/gui-next/harness/window.py walk <exe>`。
- 像素：`render_frame` 只画视口，时间视图要读像素就用窗口自己的 `screenshot`（2560x1600）再裁。

## 不许碰

属性格的手感（票 15/16 刚定的）、结构视图的折叠语义（只允许改「谁先拿到这两颗键」）、视口渲染、算子表（不新增算子）。


## 落地记录（分支 `gui-next/17-the-time-view-five`，从 `integrate` 起）

一条命令重跑五条读数：

    python .scratch/gui-next/readings/17/the_readings.py build/mmdm_gui.exe .scratch/gui-next/readings/17

一个真窗口（1280×800 逻辑，DPR 2），content-rich.pmx + append-keys.vmd，骨 #1，第 12 帧；20 条判据全过，退出码 0。

### 一、左右键归谁：焦点

缺陷在哪里：04b 之后左右只归**拿到键盘的树**，而时间视图里会把键盘接过去的只有按钮——指针按在帧格与行上时键盘仍留在原处，于是一次按过结构树之后，左右永远在折树，帧再也不动。

改法只动「谁先拿到」，折叠语义一行没动：

- 面板铺一层空白 `MouseArea`（控件以外的地方：边距、读数行右边、数据行左边），按下即 `panel.forceActiveFocus()`，与属性面板空白处同一形。
- 网格的指针层（`thePointer`）按下也先 `panel.forceActiveFocus()`，再交给 `press_the_grid`：按在帧格里既落帧、也把键盘从结构树接到时间视图。
- `StructurePanel.qml` 与 `structure_view.*` 没动。

读数（键盘先到哪，用 `window_pointer` 按出来；帧读 `time_view.frame`，折叠读 `structure_view.visible_rows / folded`）：

| 按之前键盘在哪 | `window.focus` | 键 | 帧 | visible_rows | folded |
| --- | --- | --- | --- | --- | --- |
| 结构树（按 model:0 行） | `mmdm_structure_tree` | left | 12 → 12 | 28 → 2 | [] → ["model:0"] |
| 结构树 | `mmdm_structure_tree` | right | 12 → 12 | 2 → 28 | ["model:0"] → [] |
| 时间视图（按网格名栏空白 300,700） | `mmdm_time_view` | left | 12 → 11 | 28 → 28 | [] → [] |
| 时间视图 | `mmdm_time_view` | right | 11 → 12 | 28 → 28 | [] → [] |

四条并排在同一份 `the_readings.json` 的 `numbers.arrows`。

时间视图里的按钮本来就会拿键盘（按播放键后 `window.focus` = `mmdm_time_view_play`，按第一枚筛选后 = `mmdm_time_view_filter`），它们不接左右：那时按 left 的答案是 `focus_before` = `mmdm_time_view_filter`、`landed` = `step_frame`。

### 二、三个筛选按钮贴右

控件行从一条 `Flow` 改成 `RowLayout`：左边仍是 `Flow`（播放、帧框、两条读数），右边一条 `Row` 装三个按钮，`Layout.fillWidth` 只给左边那条，于是按钮组的右边缘就是控件行的右边缘，也就是行区的右边缘。

`widgets.roster`：面板 242,569 为 716×204，行区 246,601 为 708×149，行区右边缘 x=954。三个按钮的右边缘用指针门的 move 扫出来（落在按钮上的最后一个逻辑像素 + 1）：702..782、788..868、874..954。最后一枚的右边缘 = 954，**距离 0 像素**。

截图 `the_time_view.png`（三个按钮贴在行区右端）。

### 三、播放头是一条线

之前是三处笔画：网格里的一块 `Rectangle`（在行 `ListView` 之下，被隔行底和选择底整块盖住）、标尺 `Canvas` 的一条（覆盖 lineX−1..lineX+1）、每个行委托 `Canvas` 的一条（同一位置）。位置差一像素，隔行行与选择行盖掉底下的那条，所以看上去是分段的。

现在只有一处：网格里的一个 `Rectangle`（`x = lineX`、2 像素宽、网格全高），声明在 `ListView` 之后即画在最上面；标尺与行委托里那两条笔画删掉。

读数：`line_x` = 264（帧 12），设备 x = 1020..1023。沿这一列逐像素扫网格全高（298 设备像素）：1020/1021/1022/1023 各是 **1 段**、298/298 像素同色 `[0,120,212]`；两侧 1014..1019、1024..1029 一个像素都不沾。放大 2 倍的截图 `the_playhead_at_2x.png`。

### 四、点空白，帧框失焦并确认

与票 15 给属性格的那套同形：键盘离开格子就是确认。

- 帧框的 `onAccepted` 换成 `onEditingFinished`（Return 与失焦都走这一条）：把框里的文本交给 `submit_the_frame`，随后让框重新显示 `frameText`（被拒绝的数因此也回到帧上）。
- 拿键盘时 `selectAll()`：框里只有一个整数，下一个数字是替换而不是插入。

| 动作 | `window.focus` | 框里的文本 | `time_view.frame` |
| --- | --- | --- | --- |
| `window_focus widget='mmdm_time_view_frame'`，再按 `7` | `mmdm_time_view_frame` | 7（未确认） | 12 |
| `window_pointer` press+release 面板空白 798,765 | `mmdm_time_view` | 7 | 7 |

框本身的前后 2 倍截图：`the_box_before.png` / `the_box_after.png`。

### 五、隔行底

`palette.cpp` 的 `the_row_band_colour()` 从 `Base.lighter(103)` 到 `lighter(125)`：这块调色板的 Base 是 45,45,45，1.03 取整只到 +1（46），和画布分不出来；1.25 取整到 56，+11。

读数（`time_display filter='all'`，同一列、相邻两行）：`[45,45,45]` 与 `[56,56,56]`，差 `[11,11,11]`。截图 `the_band_rows.png`（前四行）与 `the_band.png`。

这一条是判出来的，不是量出来的：仓库里没有用户那张参照图，旧实现的 scratch 也已经不在了。取 +11 的理由是这档调色板自己的一步——旧窗口的画布比名栏亮 12，那一步是看得见的。若参照图要求的更强或更弱，改的是 `palette.cpp` 里的一个数。

### 六、绿

- `mise run build` 绿；`mise run test --tier fast` passed 89 / failed 0；`mise run lint` 退出码 0。
- `python .scratch/gui-next/harness/window.py walk build/mmdm_gui.exe`：七步全 ok，`EXITCODE: 0 (0x0)`。
- `python .scratch/gui-next/harness/window.py pictures build/mmdm_gui.exe`：`empty 6dbc050f… same`、`posed 8cad552d… same`。
- 票 16 的 22 条：`python .scratch/gui-next/readings/16/the_readings.py build/mmdm_gui.exe .scratch/gui-next/readings/16` 全过，退出码 0。
- 算子表没有新增：`--api-json` 仍是 115 条；本票只动两个 QML 文件与 `palette.cpp/.h` 的一个系数与一句注释。
- 顺带：网格指针层的 `onPressed` / `onPositionChanged` 改成用形参接 `mouse`，去掉一条 QML 弃用警告（运行日志里不再有 `Parameter "mouse" is not declared`）。
