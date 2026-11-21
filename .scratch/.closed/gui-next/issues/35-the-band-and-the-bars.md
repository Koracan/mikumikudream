# 35: 滚动之后隔行底走样，以及要回滚动条（竖的和横的）

**What to build:** 三件，一件是缺陷，两件是要回来的东西。

1. **滚轮滚动之后隔行底不对**：用户看到「上半边全是深色底」，继续滚「整页都是深色底」。
2. **竖向滚动条**：要能拖，拖到底就是最后一行。票 31 把它删了（那时它是第二个写页面的入口）；要回来，但只能是**让 TimeView 改 scroll_row 的请求者**，不是第二个写者。
3. **横向滚动条**：帧方向也要能拖到底。
4. **菱形太小（用户在本票中途追加的）**：对角线从行高的一半长到行高的约 2/3，画多大就命中多大，密帧不许糊成一条。

**Evidence**：用户截图（滚轮滚过之后，行区的上半部分没有交替底色）。

**Blocked by:** 31

**Status:** done（读数在下面）

## 先造仪器，再复现

滚轮现在只有 QML 一条路（`TimeRow/TimeViewPanel` 的 `onWheel` → `backend.timeView.wheel_the_grid`），**脚本送不进去**，所以这一票的第一件事是给 `window_pointer` 补一个 `phase='wheel'`（带 `notches`、`ctrl`、`shift`）。它是仪器的相位，不是新算子。

然后复现：把隔行底画错的那一刻截下来，并读 `time_view` 的 `scroll_row`、行数与每行画出来的底色。

## 我的猜测（不许当结论，已量过，见下）

`TimeRow.qml:20` 现在是 `(index - backend.timeView.scrollRow) % 2 === 1`。这是一个**相对**奇偶：它等于绝对奇偶当且仅当两者在同一个坐标系里。票 31 之后列表只装一页，`index` 是页内槽位，`scrollRow` 是行表下标——两者**不一定同坐标系**；而 JS 的 `%` 保留符号，负数永远不等于 1，于是某些页的上半部分整片丢掉交替底。先量，再改。


## 再加一件：菱形要更大（用户提的）

现在对角线只有行高的一半（`TimeRow.qml` 的 `half` 上限 4，行高 16 → 对角线 8 px）。调到**约 2/3**（对角线 10–11 px）。

两条约束：画的大小与命中范围必须是**同一个数**（票 29 的规矩）；帧密时（`zoom=8` 时相邻帧相距 8 px）菱形会重叠，你要交代是回收还是允许重叠、为什么。读数：对角线设备像素 / 行高 / 比值，外加帧疏与帧密各一张 4 倍图。

## 判据

- [x] `window_pointer` 的 `wheel` 相位：一次滚动前后 `scroll_row` 变了、画面变了（两条读数 + 一张图）。读数：`notches=-3` 让 `scroll_row` 0 → 3，行区像素的 sha256 变了；`ctrl` 的 `notches=-4` 让 zoom 48 → 44 而 `scroll_row` 不动；`shift` 一格是五列（`scroll` 0 → 5）而 `scroll_row` 不动；`phase='tick'` 被按名字拒绝，拒绝里列出 `press, move, release, wheel`。
- [x] 隔行底：**任意**滚动位置下，相邻两行的底色必须不同（给滚动 0 / 中途 / 末尾三处的像素读数，改前应红）。读数（行区里一个没有键、没有播放头的列）：改后 0 / 10 / 20 三处都是 45,56,45,56,45,56,45,56；同一行换页后底色不变（0 处漂移）。
- [x] 同一条判据在**改前**的构建上必须是红的：同一支脚本跑改前的构建，0 处交替，10 与 20 处八行全 45——14 对相邻同色。`EXITCODE: 1`。
- [x] 竖向滚动条：拖到最下 = 最后一行（`scroll_row` 20 = 28 行减 8 行）；拖到最上 = 第一行（0）；拖动过程中行区跟着走（半条轨道 = 14）；滚轮仍工作（滚 2 格后 2，把手落在他该在的位置 0.072，等于 2/28）；它写 scroll_row 只经过一次调用：`TimeView::slide_to_row` → `TimeView::set_display`。
- [x] 横向滚动条：拖到最右 = 最后一帧（`scroll` 10 = 21 帧减 11 列，最后一列正好是最末帧）；拖到最左 = 第一帧（0）；不影响行方向（两次拖动前后 `scroll_row` 与 `drawn` 都没动）。
- [x] 滚动条在不需要时不占地方：三行装进八行的页时竖向不画、zoom 3 时横向不画；网格的框始终是 `246,601,708,149`（两条都是浮在网格上的）。
- [x] `readings/16`–`32` 仍全过；像素基线不变（基线是视口，不受影响）：`6dbc050f…` / `8cad552d…` 两份都 same。
- [x] 菱形：对角线约 2/3 行高，画与命中一个数，密帧回收在列宽以内（读数与理由见下）。

## 落地记录（分支 `gui-next/35-the-band-and-the-bars`，从 `main` 起）

一条命令重跑读数（57 条判据）：

    python .scratch/gui-next/readings/35/the_readings.py build/mmdm_gui.exe build/readings/35 build/readings/35/data \
        <改前那个构建>/mmdm_gui.exe

前四步的截图与读数在 `build/readings/35/`，不进仓库。

### 仪器：`window_pointer` 的 wheel 相位

参数表多两处：`phase` 的取值变成 `press,move,release,wheel`，多一个 `notches`（正 = 往远处滚，一格 = 120）。它送的是一个真的 `QWheelEvent`（angleDelta 由 notches 算，没有按键），走窗口自己的投递，和 press/move/release 同一条路。算子名与形状都没变，所以不换 `mmdm.api/*`；声明随参数表一起改了。

### 隔行底：原因是两个坐标系

`TimeRow.qml:20` 拿页内槽位减去 `scroll_row` 再取奇偶。票 31 之后列表只装一页，`index` 是页内坐标、`scrollRow` 是列表坐标；而 JS 的 `%` 保号，负数永远不等于 1——页首的 `scroll_row` 行整片丢掉交替底，滚到后面整页都丢。改成 `(index + scrollRow) % 2`：和是同坐标系的绝对槽位。

### 两条滚动条：请求者，不是写者

新的 `TimeScrollBar.qml` 只画把手、只报「手把它拖到了哪」，一个 backend 调用都没有（脚本扫源码判定）。它报给谁：

- 竖：`backend.timeView.slide_to_row(position)` → `set_display(-1, -1, lround(position × 总行数), -1)`。
- 横：`backend.timeView.slide_to_frame(position)` → `set_display(-1, 起始帧 + lround(position × 帧数), -1, -1)`。

`set_display` 仍是唯一写 `scroll_row`/`scroll_frame` 的地方（票 31 的规矩），QML 里没有一处写 `scrollRow`/`scrollFrame`/`contentY`。两条都浮在网格上，所以任何时候都不占格子的地方；把手的位置与长度来自 `TimeView` 的两个分数（位置、长度），和滚动条那一个约定一致（位置从 0 到 1 减长度）。

横向的「最后一帧」要了一个顺带收紧：`clamp_scroll_frame` 的上限从 `end` 收到「最后一列正好是最末帧」，和竖的「最后一页贴底」同一条规矩。不收紧的话拖到最右会给出一片空网格。

两个把手也进了键控件花名册（`mmdm_time_view_vscroll` / `mmdm_time_view_hscroll`），读数才量得到它们的框。

### 菱形：行给大小，列给上限

`diamond_half` 现在是 `min(kRowHeight/3, px_per_frame/2)`：行高 16 给出 5（对角线 10，0.625 行高，离 2/3 最近的那个整数半宽），列宽把它压回去。QML 不再自己算一遍（原来 `min(4, floor(zoom/2))` 是第二个来源），画和命中都读 `backend.timeView.diamondHalf`。

密帧怎么办：**列宽是上限，允许相接，不许重叠**。zoom 8 时列宽 8，对角线就是 8——和改前一样，两个相邻帧的菱形尖端正好相接（改前也已经是这样）；zoom 10 起才吃到 10 px。理由是票 29 的那条判据：菱形比它的列还宽就会盖到隔壁键上，于是「点在菱形上」会选中另一个键。宁可密帧不长大，也不让画出来的形状和命中对不上。

读数（同一支脚本，同一个键，同一处缩放）：

| | 对角线（设备像素） | 行高（设备像素） | 比值 |
| --- | --- | --- | --- |
| 改前 zoom 48 | 15 | 32 | 0.469 |
| 改后 zoom 48 | 19 | 32 | 0.594 |
| 改前 zoom 8 | 15 | 32 | 0.469 |
| 改后 zoom 8 | 15 | 32 | 0.469 |

改后那 19 是画出来的像素（形状自身是 10/16 = 0.625，两个尖端是混色，量到的少一个）；zoom 8 的两行一样高，因为列宽把它压住了。命中：中心与最后一个画出来的像素都选中 bone:7 的 frame 10，再往外 3 px 选不中（清空）。四倍图：`build/readings/35/the_diamond_at_48_4x.png`（帧疏）、`the_dense_marks_4x.png`（帧密，三帧连成一串但每个都还在自己的列里）。

### 整套读数

- `readings/35`：57 条判据，0 红，`EXITCODE: 0 (0x0)`。
- 同一支脚本跑改前的构建：36 条判据，11 条红（隔行底 14 对相邻同色、两条滚动条不在、菱形只有半行），`EXITCODE: 1`。
- `readings/16`–`32`：17 个脚本全过。数据根都是新目录；只有 21 按它自己的文档用 `build`，因为那份读数的三条菜单行要跑 app 的 `python_scripts`，而它们就在 exe 旁边。
- 七步走查：七个 STEP 全 ok，`EXITCODE: 0 (0x0)`。
- 像素基线：`6dbc050f3c6bb9ff…` 与 `8cad552d22db0dbc…` 两份都 same。
- 构建绿；`mise run test --tier fast` 89 过 0 红；`mise run lint` 干净（63 处 backend 调用都真能调用）。
