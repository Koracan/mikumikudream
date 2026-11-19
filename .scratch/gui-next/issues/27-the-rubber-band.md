# 27: 时间视图里按住左键拖出矩形，框选键

**What to build:** 在时间视图的网格里按住左键拖出一个矩形，松手时把**矩形内所有存在的键**选中。

**Blocked by:** 25, 26

**Status:** done（读数在下面）


## 点击与拖动的时序（用户定的，两票共用）

- **按下**：只记起点（哪个格），什么都不改——不改选中、不挪播放头。
- **移动超过阈值**（建议 3–4 逻辑像素）：进入框选，画橡皮筋；期间不改选中。
- **松开**：
  - 从未超过阈值 → **点击**：实心菱形 = 选中/切换/扩展；空白或空心菱形 = 清空键选中、播放头不动。
  - 超过过阈值 → **框选**：矩形内的键整体选中。

所以「点空白清选中」发生在**松开且没拖动**时，不能在按下时清——否则起手落在空白上就再也拖不出框选。

## 判据（重点在"两条路给出同一份选择"）

- [x] 从 (行 A, 帧 a) 拖到 (行 D, 帧 d)，松手后选中的键集合 = **矩形内所有存在的键**；给集合读数与红色截图。
- [x] 同一块矩形，用"点 A、shift 点 D"也能得到**同一个集合**（逐个比较，不是只看条数）。两条路必须是同一个来源。
- [x] 拖动过程中显示矩形（橡皮筋），松手即消失；给拖动中的截图。
- [x] 拖出网格外：矩形夹在网格边界内，不选到不存在的键，不崩。
- [x] 拖回起点附近（矩形高度或宽度为 0）：等价于一次点击（不留下空集合的怪状态）。
- [x] 拖到聚合行（模型/组）上：聚合行不参与（与票 25 一致）。
- [x] 拖过键之间没有键的格子：只有存在的键被选中。
- [x] `readings/16`–`26` 十一套仍全过；像素基线不变。

## 不许碰

票 25 的选择集合与删除语义、票 22 的叠放顺序与颜色、票 26 的几何锚点、结构视图、属性格、面板开合。不新增算子（若必须给 `select_key`/`time_cell` 加参数，同步声明并说清为什么非它不可）。

## 落地记录（分支 `gui-next/27-the-rubber-band`，从 `integrate` 起）

一条命令重跑 27 的读数（图片、JSON、日志只落在本地、不入库；要图就重跑这一条）：

    python .scratch/gui-next/readings/27/the_readings.py build/mmdm_gui.exe build/readings/27 build/readings/27/data

### 手势：按下只记，松开才决定

`press_the_grid` 只记起点格、按下像素与修饰键，不改选中、不挪播放头（标尺那一行仍照旧 scrub，按下即走）。`drag_the_grid` 把指针位置夹进网格，只有离开按下点超过 4 逻辑像素才画橡皮筋；这期间不写任何选择。`release_the_grid`：

- 从未越过阈值 → 一次点击：走票 25 的 `time_cell`（ctrl/shift 照旧）。落点用按下那一格，两像素的手抖不换格。
- 越过过阈值（粘性）→ 一次框选：把起点格与松开格交给一次 `time_cell`，即便拖回起点也算矩形。

「点空白/空心菱形清选中、播放头不动」是票 29 的规则，实现不在本分支。本分支的松开分支就是它要加清空的地方：`release_the_grid` 的 `!band_moved_` 一支，不能回到按下那一步。

### 一处算键，一处写选择

`time_cell` 加两个可选参数 `to_row` / `to_frame`（不是新算子）。理由：矩形两角就是指针手势的两个格，角上不必有键，而 `select_key` 按设计拒绝没有键的格；并且 `select_key` 的锚点取的是选择里已有的那一格、不是手势起点，所以矩形只能走指针这道门。两个参数在算子表里同步声明；只给一个会被按名字拒绝。

矩形路径与 shift 点击走同两处：`values::the_keys_between(rows, 起点, 终点)` 算集合，`session::the_selection_after_a_key_click(..., replace, extend=true)` 写集合；聚合行在 `the_keys_between` 里本来就不参与。写完后光标落在松开那一帧（与 shift 点击一致）。两个角是同一格也按矩形算（一格的矩形）；「一格 = 一次点击」的判断在指针那一层（阈值），不在门里。

### 夹取

帧夹到 `[scroll_frame, 最后一列可见帧]`，行夹到 `[scroll_row, 最后一行画出来的行]`。行的 y 不经过 `row_at`（它用 -1 表示越界，分不清上下），直接由 `scroll_row + floor((y - 标尺高) / 行高)` 算完再夹；行模型里被过滤掉的行既不画也点不到，拖出网格也不会被捞进来。

### 投影与绘制

`TimeView` 多两格：`bandActive` 与 `bandRect`（网格坐标）。QML 只在 `TimeViewPanel.qml` 的 grid 里加一个 Rectangle（声明在 ListView 之后，所以盖在行上），`visible` 读 `bandActive`，四边读 `bandRect`，填色是高亮色 15%、描边是高亮色本身。没有第二份选择状态，QML 里不遍历键。`time_view` 读数多 `band_active / band_x / band_y / band_width / band_height` 五格。

### 读数（47 条判据，0 失败，窗口退出码 0）

| 判据 | 读数 |
| --- | --- |
| 矩形选中 | A=(bone:7,20)、D=(bone:9,30)：held 六个 `[[bone:7,20],[bone:7,30],[bone:8,20],[bone:8,30],[bone:9,20],[bone:9,30]]`；栅格 708x149、zoom 8、scroll 0、drawn 5 行 |
| 矩形里/外 | 三个键像素 `[224,32,64]`；矩形外的 bone:7@10 是 `[153,235,255]`，不在集合里 |
| 拖动中 | `band_active=true`，band `x=328 y=46 w=88 h=48`（帧 20..30 × 行 bone:7..bone:9）；描边 `[0,120,212]` = 播放头 `[0,120,212]`；填色 `[48,66,80]`，拖前同一点 `[56,56,56]`；框里的键还不是红（`[130,218,249]` = 键色被 15% 高亮盖住）；held 仍是拖前那一个 `[[bone:7,10]]` |
| 同一个集合（关键那条） | 点 A + shift 点 D 的 held 与矩形逐项相同（六项、同顺序）；anchor 都是 `(bone:9,30)`，光标都是 30 |
| 一行/一列矩形（高或宽 0） | 高 0：band 16 高、168 宽；选中 `[[bone:7,10],[bone:7,20],[bone:7,30]]`，与 shift 点 10→30 相同。宽 0：band 8 宽、48 高；选中 `[[bone:7,20],[bone:8,20],[bone:9,20]]`，与 shift 点 (bone:7,20)→(bone:9,20) 相同 |
| 空格子起手 | 起点落在 bone:7@15（没有键）照样起框；矩形 15..25 只选中 `[[bone:7,20],[bone:8,20],[bone:9,20]]` |
| 聚合行 | 起点 model:0@20 → 终点 bone:9@30：六个键，没有一个 model:0；终点在 model:0 时只选 bone:7 的三个；整个矩形留在 model:0 上 → 空集合、不崩，橡皮筋照画 |
| 拖出网格 | 向右下：band 右边 708 = 网格宽，下边 94 = 最后一行底（14+5×16）；held 九个，行都在 drawn、帧都 ≤ 67（最后一列）；向左上：band 夹到 x=168、y=14，held 十一个（含帧 0 的两个） |
| 阈值 | 按下不动 = 点击 `[[bone:8,20]]`、光标 20；抖 2 像素 = 同一份、`band_active=false`；拖出去再拖回（越过阈值）= 仍按矩形，一格矩形得到同一份；起点在空格、越阈值后拖回 = 空集合、光标从 10 到 25（点击不挪光标） |
| 一格的矩形（门） | `time_cell(row=bone:8, frame=20, to_row=bone:8, to_frame=20)` → `[[bone:8,20]]`、光标 20 |
| 日志 | gui.log 131 行，0 条 `[FAIL]` |

截图（本地，重跑上面那条命令即可）：`build/readings/27/the_band_during.png`（拖动中）、`the_rectangle.png`（松手后六个红菱形）、`the_shift_block.png`（同一条路的两次点击）、`the_one_row_rectangle.png`、`the_one_column_rectangle.png`、`the_sparse_rectangle.png`、`the_aggregate_rectangle.png`、`the_outside_drag.png`、`the_threshold.png`，各带 `_at_2x` 的网格裁切。

### 验收

- `mise run build` 绿；`mise run test --tier fast` 89 passed / 0 failed；`mise run lint` rc=0。
- 七步（`harness/window.py walk`）：七步全 ok，`EXITCODE: 0 (0x0)`。
- 像素基线：`empty` = `6dbc050f…`、`posed` = `8cad552d…`，两例 same。
- `readings/16`–`26` 重跑全过：16 22 条、17 20 条、18 201 条、19 16 条、20 11 条、21 22 条（data root 用 `build`，菜单脚本在那）、22 21 条、23 25 条、24 16 条、25 25 条、26 8 条，各 0 失败。输出在 `build/readings/N`，入库截图没有动。
- 算子表：`time_cell` 只加 `to_row`/`to_frame` 两个可选参数并同步声明，没有新增算子。
- 注释：只在 `time_view.cpp` 的阈值常量上留一句（为什么是像素阈值、为什么它决定点击还是矩形），其余没有新增注释。


