# 22: 键的菱形压在竖线上，且选中的键看不出来

**What to build:** 时间视图的键标记。

1. **菱形要叠在播放头竖线之上**。现在竖线画在所有行之后（票 17 为了让它是一整条），于是它压在键上，键被切一半。要的顺序是：行底色 → 竖线 → 菱形。竖线仍必须是一整条（票 17 的判据不许回退）。
2. **选中的键变红**（RGB 224,32,64，用户从 MMD 量的）。现在选中键没有任何变化，看不出选了哪个。

**现状**：`qml/TimeRow.qml` 的 `Canvas` 在第 39 行起画菱形（`backend.colorLink`），竖线是 `TimeViewPanel.qml` 里 `ListView` 之后的一个 `Rectangle`。

**Blocked by:** 21

**Status:** done（读数在下面）

## 要判清的第一件事：「选中的键」是什么

会话里现在有没有「哪个键被选中」这一格？没有的话，定义要写进票面并让它唯一：例如「播放头所在帧、且落在选中行上的那个键」。**不要**为这个在 QML 里另存一份状态——它必须来自投影。

**答案：这一格已经有了，不用另立定义。** 它就是 `session::Selection::key`（`src/session/view.h`）：
`present`、`row`（行身份文本）、`frame`。写它的只有 `select_key` 与 `time_cell` 两条算子调用，读它的是
`delete_key`。它跟视图的其余格子一起进投影（`TheProjection::selected_key`），发布时落成行模型的
`selectedKeyFrame` 一格；QML 里没有第二份。

- 被画成红色的那一个菱形：`present` 为真、行的身份等于 `key.row`、键的帧等于 `key.frame`。
- `present` 为假时一个都不红，即使 `row`/`frame` 还记着刚点过的那个菱形（点整组、整模型那一档时就是这样）。
- 播放头移动不移动选中的键：`set_frame` 不碰这一格；换选中的键只有再选一次。

## 判据

- [x] 键与竖线的前后关系：沿竖线所在列扫，键的菱形像素**完整**（不被竖线切断）；给 2 倍放大图（一个键正好压在播放头上）。
- [x] 竖线仍是一条：票 17 的扫描判据（连续段数 1）照旧跑。
- [x] 选中键的颜色：取那个菱形的像素 RGB = (224,32,64)（允许 ±1 四舍五入）；未选中的键仍是原来的颜色；两种状态各给 2 倍放大图与读数。
- [x] 换一行、换一帧，「选中的那个键」跟着走到正确的键上（三条读数）。
- [x] `readings/16`–`21` 六套仍全过；像素基线不变。

## 不许碰

时间视图的另外五件（票 17）、属性格手感、面板开合、算子表（不新增算子）。

## 29 之后：聚合行的菱形是空心

29 把模型/组行的菱形改成空心。播放头仍画在每行的地面上、键的下面；实心键仍挡住它，空心只在两个顶点打断它，空心里看得见线。`readings/22` 的「线只被键打断」按此改了期望（实心挡住、空心穿过），叠放顺序没有变。

## 落地记录（分支 `gui-next/22-the-key-you-can-see`，从 `integrate` 起）

一条命令重跑四条读数（21 条判据）：

    python .scratch/gui-next/readings/22/the_readings.py build/mmdm_gui.exe .scratch/gui-next/readings/22

一个真窗口（1280×800 逻辑，DPR 2），content-rich.pmx + append-keys.vmd，`with_keys` 筛出四行
（`model:0`、`group:ungrouped`、`bone:7`、`bone:8`，都在第 0 帧与第 20 帧有键）。放大图与
`the_readings.json` 在同目录；「改前」那一份在 `before/`（同一支脚本跑在 `integrate` 的构建上，13 条红）。

### 一、菱形叠在竖线之上

改法：竖线那个 `Rectangle` 从 `ListView` 之后挪到之前（网格里只此一处，仍是行区全高），行委托的
`Canvas` 画完自己的两条细线之后、画键之前，沿 `lineX` 补一条同色同宽同高的竖线。于是每一行里都是
行底色 → 竖线 → 菱形；行委托之外的那一段（标尺、最后一行以下的空白）仍由那个 `Rectangle` 覆盖。
竖线的位置、宽、色只有一处来源（`time_view.lineX` 与 `colorHighlight`），行只把它在自己那一格里重描一遍。

读数（第 20 帧，竖线 `line_x` = 328，设备列 1148..1151；取 `bone:7` 那一行菱形的正中）：

| | 改前 | 改后 |
| --- | --- | --- |
| 竖线所在列上键色的连续段数 | `[0]`（键色一个像素都不剩，整条被竖线盖住） | `[1]` |
| 该菱形键色像素数 / 同一行第 0 帧（不在竖线上） | 58 / 74 | 98 / 98 |
| 菱形自己那一段里竖线色的像素数 | —（键色没有一段可量） | 0 |

图 `the_key_on_the_playhead_at_2x.png`（四行、竖线、四个菱形）、`the_key_on_the_playhead_at_4x.png`；
改前同一块：`before/the_key_on_the_playhead_at_2x.png`、`before/the_key_on_the_playhead_at_4x.png`。

### 二、竖线仍是一条

票 17 的判据照跑：第 12 帧（没有键落在竖线上）沿竖线四列逐像素扫行区全高，设备列 `1020..1023`
各 **298/298 像素、1 段**。

第 20 帧有四个键压在竖线上，那时竖线自己那一条必然被分成 `1 + 4` 段——这正是判据一要的，不是接缝：
设备列 `1148..1151` 各 **5 段**、230/238/246/254 像素，缺的正好是四个菱形各自挡掉的那几粒，
段数只比键数多一，此外没有任何断点。

### 三、选中的键是红色

- 选中的菱形 `[224, 32, 64]`（±1 全过），同一帧下一行的键仍是 `[153, 235, 255]`（调色板的 link 角色）。
- 这个红只有一处：`selection_paint.h` 的 `selected_key_fill()`（224,32,64 照抄），经 `palette.cpp` 的
  `the_selected_key_fill()` 与窗口的 `colorSelectedKey` 到 QML；两个 QML 文件里没有任何颜色字面量。
- 图：`the_selected_key_at_2x.png` / `the_unselected_key_at_2x.png`（4 倍的在同目录）；改前那一个
  是竖线的蓝：`before/the_selected_key_at_2x.png`。

### 四、换一行、换一帧，红跟着走

`time_view` 的读数新增三格：`selected_key_present` / `selected_key_row` / `selected_key_frame`，
读的是会话那一格（不是场景自己记的）。三次点击都走 `window_pointer`，最后一次走算子 `time_cell`：

| 点在哪 | 读数（present, row, frame） | 点到的菱形 | 它离开的那一个 |
| --- | --- | --- | --- |
| `bone:7` @ 20（同一帧的另一行） | `true, bone:7, 20` | `[224,32,64]` | — |
| `bone:8` @ 20（换一行） | `true, bone:8, 20` | `[224,32,64]` | `[153,235,255]` |
| `bone:8` @ 0（换一帧，播放头跟到 0） | `true, bone:8, 0` | `[224,32,64]` | `[153,235,255]` |
| `model:0` @ 20（整模型那一档） | `false, model:0, 20` | `[153,235,255]` | 不红 |

最后一行是「选中的键」与「最后点过的菱形」的分界：整模型那一档只把播放头落在帧上，`present` 为假，一个都不红。

票 30 改了这条的主语：点实心菱形只选键，播放头留在原处，只有视图头（和框选、scrub）改帧。上表 `bone:8 @ 0` 那一行的
「播放头跟到 0」不再成立，`readings/22` 的那条期望已改成「播放头仍停在点之前的那一帧」。

### 五、绿

- `mise run build` 绿；`mise run test --tier fast` passed 89 / failed 0；`mise run lint` 退出码 0。
- `python .scratch/gui-next/harness/window.py walk build/mmdm_gui.exe`：七步全 ok，`EXITCODE: 0 (0x0)`。
- `python .scratch/gui-next/harness/window.py pictures build/mmdm_gui.exe`：`empty 6dbc050f… same`、`posed 8cad552d… same`。
- 六套旧读数各跑一遍（跑进 `build/readings/N`，入库的截图没有动，也就不需要复原）：16 的 22 条、
  17 的 20 条、18 的 201 条、19 的 16 条、20 的 11 条、21 的 22 条，各 0 失败、`EXITCODE: 0 (0x0)`。
- 算子表没有新增：`mmdm_gui.exe --api-json` 仍是 115 条。改动只在两个 QML、`rows_model.*`（多一格）、
  `window.*`（投影多一格）、`interface_time.cpp`（读数多三格）、`palette.*` 与 `selection_paint.h`（一个颜色）、
  `session/view.h`（给 `SelectedKey` 一个默认比较，投影的门要用它）。

### 顺带看到的一处，没动

用指针点「整模型 / 整组」那一行的菱形，走的是 `press_the_grid` → `cell_clicked_` → 算子 `select_key`，
而 `select_key` 对这类行是拒绝的（`the row … has no key at frame …`）：那一下什么都没做，还写一行 FAIL。
同一格走算子 `time_cell` 是正常的（把播放头落在帧上，`present` 为假）。这是既有形状，在「时间视图另外五件」
之外，本票没碰；要修的话是把指针那条接到 `click_cell` 上。
