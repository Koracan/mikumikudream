# 26: 菱形的中心与竖线不在一条线上

**What to build:** 时间视图里，键的菱形中心与播放头竖线的中心必须重合。

**Evidence（我从票 22 的 4 倍放大图 `readings/22/the_key_on_the_playhead_at_4x.png` 量的，裁切像素）**：竖线占 36..47（中心 41.5），菱形的列直方图在 32..35 处最高（中心约 33.5）——**偏约 8 裁切像素 = 2 设备像素 = 1 逻辑像素**。这正是"线宽 2、画在 `x: lineX`，菱形的笔尖也在 `lineX`"的半个线宽。

**Blocked by:** 25

**Status:** done（读数在下面）

## 做法

一个锚点，两个画者，谁都不许再自己算一半：

- `lineX` 的定义就是**这一帧列的几何中心**；
- 竖线画在 `lineX - width/2`（或宽 1 直接画在 `lineX`，你判，但要说清为什么）；
- 菱形画的中心也在 `lineX`（现在它把 `lineX` 当左沿还是笔尖，先读清再改）。

行里那段重画（票 22 为了不透明底色）必须用同一个锚点，否则行内行外会错半像素。

## 判据

- [x] 同一行里，竖线的**中心列**与菱形的**中心列**：设备像素差 ≤ 1（给改前改后两组数，改前应是 2）。
- [x] 四行都量（不同缩进/不同类型的行），不是只量一行。
- [x] 缩放到 8 倍看两张图：`the_line_and_the_key_at_8x_before/after.png`。
- [x] 票 22 的判据仍全过：竖线整列连续段数 1、菱形像素完整（横竖两个方向都不被切）。
- [x] `readings/16`–`25` 十套仍全过；像素基线不变。

## 不许碰

票 22 的颜色与叠放顺序、票 25 正在改的选中集合与红色上色、`time_view.*` 里帧与像素的换算规则（只许改"画在哪"，不许改"这一帧在哪"）。

## 落地记录（分支 `gui-next/26-the-key-off-its-line`，从 `integrate` 起，已 rebase 到带票 25 的 `fe0a645a`）

一条命令重跑读数（8 条判据）：

    python .scratch/gui-next/readings/26/the_readings.py build/mmdm_gui.exe .scratch/gui-next/readings/26

一个真窗口（1280×800 逻辑，DPR 2），content-rich.pmx + append-keys.vmd，`with_keys` 筛出四行
（`model:0`、`group:ungrouped`、`bone:7`、`bone:8`，四种行型/缩进），播放头在第 20 帧，
`line_x` = 328，网格在 (246, 601)，8 像素一帧。

### 一、一个锚点，两个画者

竖线仍宽 2，但左沿退半个线宽：面板那个 `Rectangle` 的 `x: backend.timeView.lineX - width / 2`，
行委托里 `ctx.fillRect(lineX - lineWidth / 2, 0, lineWidth, height)`。菱形不动——它的四个顶点本来
就以 `lineX` 为心，只有线自己多算了半个线宽。

为什么保留 2 宽、没改成 1 宽画在 `lineX`：1 宽线的中心落在 `lineX + 0.5`，DPR 2 下与菱形中心差
1 设备像素，正好压在判据的边界上；2 宽退半格后差 0。线的颜色、宽度与叠放顺序都是票 22 落下的样子，
这次只动它画在哪。

读数（设备像素，列的半开区间 `[first, last+1)`，中心 = `(first + last + 1) / 2`）：

改前（`before/`，同一支脚本跑在父提交的构建上，5 条红）：

| 行 | 竖线所在列 | 中心 | 菱形所在列 | 中心 | 差 |
| --- | --- | --- | --- | --- | --- |
| `model:0` | 1148..1151 | 1150.0 | 1141..1154 | 1148.0 | 2 |
| `group:ungrouped` | 1148..1151 | 1150.0 | 1141..1154 | 1148.0 | 2 |
| `bone:7` | 1148..1151 | 1150.0 | 1141..1154 | 1148.0 | 2 |
| `bone:8` | 1148..1151 | 1150.0 | 1141..1154 | 1148.0 | 2 |

改后（同目录，8 条全过）：

| 行 | 竖线所在列 | 中心 | 菱形所在列 | 中心 | 差 |
| --- | --- | --- | --- | --- | --- |
| `model:0` | 1146..1149 | 1148.0 | 1141..1154 | 1148.0 | 0 |
| `group:ungrouped` | 1146..1149 | 1148.0 | 1141..1154 | 1148.0 | 0 |
| `bone:7` | 1146..1149 | 1148.0 | 1141..1154 | 1148.0 | 0 |
| `bone:8` | 1146..1149 | 1148.0 | 1141..1154 | 1148.0 | 0 |

图：改后 `the_line_and_the_key_at_8x.png`，改前 `before/the_line_and_the_key_at_8x.png`（都是同一块、
逻辑坐标 60×64 的裁切放大 8 倍）；整窗 `the_line_and_the_key.png`。竖线扫列的高度 6/6 与菱形的列
直方图都在 `the_readings.json`。

### 二、票 22 的判据仍全过

同一支票 22 的脚本 21 条全过（`build/readings/22`）：

- 第 12 帧无键落在竖线上：设备列 1018..1021 各 298/298 像素、**1 段**；
- 第 20 帧四个键压在上面：设备列 1146..1149 各 **5 段**（1 + 4 个键），没有别的断点；
- 菱形整块落在竖线上：键色 98 像素，同一行第 0 帧的键也是 98；菱形那一段里竖线色 0 像素。

### 三、绿

- `mise run build` 绿；`mise run test --tier fast` passed 89 / failed 0；`mise run lint` 退出码 0。
- `window.py walk`：七步全 ok，`EXITCODE: 0 (0x0)`。
- `window.py pictures`：`empty 6dbc050f… same`、`posed 8cad552d… same`。
- 十套旧读数各跑一遍（跑进 `build/readings/N`）：16 的 22 条、17 的 20 条、18 的 201 条、19 的 16 条、
  20 的 11 条、21 的 22 条、22 的 21 条、23 的 25 条、24 的 16 条、25 的 25 条，各 0 失败、
  `EXITCODE: 0 (0x0)`。
- 只改了两个 QML 的几何：`TimeRow.qml`（`lineWidth` 与竖线起点）、`TimeViewPanel.qml`（竖线
  `Rectangle` 的 `x`）。没有新算子，没有改 `time_view.*` 的换算。

### 四、与票 25 的交界

rebase 撞在 `TimeRow.qml` 的 `onPaint` 里。按交界取：上色整块保留它的（`selectedFrames` 集合、
`indexOf` 命中才红），几何只把两行挪上去（`const lineWidth = 2`，`fillRect(lineX - lineWidth / 2, …)`）。
相对 `integrate` 的差只有三行：`TimeRow.qml` 的 `lineWidth` 与 `fillRect` 起点、`TimeViewPanel.qml`
的 `x`。
