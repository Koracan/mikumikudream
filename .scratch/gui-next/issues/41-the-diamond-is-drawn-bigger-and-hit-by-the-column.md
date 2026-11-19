# 41: 菱形画到行高的 2/3，命中仍按列宽

**What to build:** 用户选了三条路里的**第 2 条**：**画大、命中仍按列宽**。

- 画：对角线约行高的 2/3（行高 16 → 约 10–11 px，即 half = 5）。**只跟行高走**，不再被列宽压住。
- 命中：仍按**列**归属（`half_hit = min(half, 列宽/2)`），所以帧密时点空白照样有地方点，相邻键也不会互相抢点击。
- 后果要写进票面：菱形最外那一圈像素**点不动**（它属于隔壁列），这是选这条路的代价，是设计而不是缺陷。

**Evidence（票 35 的读数）**：`zoom 48` 时 19/32 = 0.594 行高；`zoom 8` 时 15/32 = 0.469（被 `min(行高/3, 列宽/2)` 压住，没变大）。用户要的是默认视图下也大。

**Blocked by:** 35

**Status:** done（读数在下面）

## 判据

- [x] `zoom 8`（默认）与 `zoom 48` 两处，对角线 / 行高都约 0.63：两处都是 19/32 设备像素 = 0.594 量出来的（形状自身 10/16 = 0.625，两个尖端是混色）；改前 `zoom 8` 是 15/32 = 0.469。
- [x] (a) 命中不跟着画变大。帧密（bone:7 在 10、11、12）、`zoom 8`：菱形中心选中它自己（11）；两键正中选中前一个（10，平票取较小的 frame，只选一个）；菱形伸进**隔壁有键**那一列的那一角选中隔壁（11）；伸进**隔壁没键**那一列的那一角什么都不选。`zoom 48`（列比菱形宽）：中心与最后一个画出来的像素都选中它，再外 1 px 清空——画与命中在那里是一个数。
- [x] (b) 清空落在真的空白上：帧密行的第 9 列与第 13 列清空；稀疏行（bone:8 只有 0 与 20）的第 11 列清空；同一列在帧密行选中 11——清空是列的事实，不跨行、不跨列漏。
- [x] 画与命中的两个数各有名字、都在一处算：`TimeView::diamond_paint_half()` 与 `TimeView::diamond_hit_half()`；QML 只读 `backend.timeView.diamondPaintHalf`，自己不算任何 half（脚本扫源码判定）。
- [x] 票面写清「最外一圈点不动」以及为什么这比「允许重叠」好（下面「代价」一节）。
- [x] `readings/16`–`32` 与 `35` 全过；像素基线 `6dbc050f…` / `8cad552d…` 不变；`readings/35` 的相应期望按新尺寸改了（下面注明）。

## 不许碰

行与键的唯一来源（票 31）、命中语义（票 29，本票只把「命中多大」从菱形换成列）、`select_key`（票 32）、滚动条与隔行底（票 35）。

## 落地记录（分支 `gui-next/41-the-diamond-is-bigger`，从 `main` 起）

一条命令重跑读数（29 条判据）：

    python .scratch/gui-next/readings/41/the_readings.py build/mmdm_gui.exe build/readings/41 build/readings/41/data \
        <改前那个构建>/mmdm_gui.exe

### 两个数，两个名字，一处算

`src/gui/time_view.cpp`：

    int TimeView::diamond_paint_half() const { return kRowHeight / 3; }
    int TimeView::diamond_hit_half() const { return std::min(diamond_paint_half(), px_per_frame_ / 2); }

- 画（`diamondPaintHalf`，Q_PROPERTY → `TimeRow.qml` 的 `theHalf`）：只跟行高走，16 → 5，对角线 10。
- 命中（`key_at`）：`diamond_hit_half() + 0.5`，半像素是给行的中心落在两个设备像素之间留的（`zoom 8` 实测：列的整宽 8 px 都点得到，边界那一像素不会掉进「谁都点不到」的缝里）。列比菱形宽时它就是菱形本身（`zoom 48` 实测：尖端点得到，再外 1 px 点不到）。

QML 里没有第二个来源：`TimeRow.qml` 只写 `property int theHalf: backend.timeView.diamondPaintHalf`，`onPaint` 用 `const half = theHalf`，原来那句 `Math.max(2, Math.min(4, Math.floor(zoom / 2)))` 已经不在。

### 代价：最外那一圈点不动

菱形画出去的部分（伸进隔壁列的那一角）**不是这个键的目标**：那一像素属于它站的那一列，所以它选中隔壁键，隔壁没键就清空。`zoom 8` 时菱形宽 10、列宽 8，左右各 1 px 是这样；上下也一样（行高 16、菱形高 10，命中按 `hit_half` 算，所以纵向也少一圈）。这是这条路买来的东西：**画得大，归属不变**。

为什么它比「允许重叠」好：允许重叠是把命中也放大到画那么大，于是帧密时两个键的命中区在列边界上互相盖住——同一个像素既是 A 的也是 B 的，用户点在两个菱形之间就不知道该选谁（我们的规则只能靠「更近」和「更小的 frame」这种补丁说话），而且密集行里**再也没有一处空白能点掉选择**。现在这条路把两个问题分开：看得见的是行高，归属的是列，清空永远有地方。

### readings/29 与 35 的期望改了（本票注明）

`readings/35` 里原来那条「密集缩放下菱形守在自己的列里」（`dense["down_device"] <= zoom × ratio + 1`）是本票之前的事实，现在它反了：菱形**比列宽**。改成：

    judge("at a dense zoom the mark is wider than its column, so it is the paint and not the target",
          dense["down_device"] > DENSE_ZOOM * grid.ratio, True)

它的「画与命中是一个数」那一节也改了标题，写明只在列比菱形宽时成立（密集缩放下命中按列，由 `readings/41` 读）。其余 56 条判据原样通过，包括那条在改前构建上为真的隔行底对照。

`readings/29` 红了一条，是它自己的算术：它用 `half = max(2, min(4, zoom // 2))` 既当探针点又当取色的 ink box，菱形画大到 5 之后 box 太小，中空菱形的描边落到 box 外，取到的是行底色。改法是把两个数分开，判据一条没动：探针点仍用列的那一半（`±(half-1)`，这样「左半边」不会落在隔壁帧的平票上），取色与 4 倍图改用**从画面量出来的**墨（`note_the_paint`：沿这一列的键扫它的菱形，量到 19 设备像素 → 半宽 5）。脚本里因此不再有第二个「菱形多大」的来源。

### 读数

- `readings/41`：29 条判据，0 红，`EXITCODE: 0 (0x0)`；带改前构建跑时它自己量出 0.469 → 0.594，并量出上面那四条命中。
- `readings/35`：57 条判据，0 红（改了两处期望，见上）；改前构建仍红 11 条（隔行底那 14 对）。
- `readings/29`：36 条判据，0 红（取色的那一半改成量出来的墨，见上）。
- `readings/16`–`32`：17 个脚本全过，逐个数是 22、20、201、16、11、22、22、25、16、25、8、47、20、36、15、93、28 条判据，0 红（数据根都是新目录；21 按它自己的文档用 `build`）。
- 七步走查：七个 STEP 全 ok，`EXITCODE: 0 (0x0)`。
- 像素基线：`6dbc050f3c6bb9ff…` 与 `8cad552d22db0dbc…` 两份都 same。
- 构建绿；`mise run test --tier fast` 89 过 0 红；`mise run lint` 干净（63 处 backend 调用都真能调用）。
