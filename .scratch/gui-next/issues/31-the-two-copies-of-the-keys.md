# 31: 菱形的显示与命中来自两份数据，会走散

**What to build:** 时间视图「画出来的键」与「点得到的键」必须是同一份数据。

**Status:** done

## 量到的，先把票面的猜测证伪

活窗口（port 12842，dev build，Nov 19 21:49 那份）：

- `row_model` 里 `bone:36` 只有帧 0 一个键，所以「菱形在帧约 30」是读错了 x：帧 0 正好在逻辑 x=414（246 + 168，zoom 8）。
- 于是 `time_cell(row='bone:36', frame=30)` 答 ok、`aggregate=false`、又不选中，是空白格子的正确回答；那一刻的锚点就是 `bone:36@30`（`selected_key_anchor_row/frame`），正是空白点击写下的。它不是缺陷。
- 真正的偏差在 y。截图里 5 个菱形在逻辑 y 511.75 / 527.75 / 544 / 560 / 576，也就是列表第 2..6 槽；同时 `time_view` 说 `scroll_row=0`、5 行，按 `row_at` 第 0 槽在 472。画比命中低两行。
- 点 (414,576)（画在 `bone:36` 行上的那颗）：`row_at` 得第 6 槽，而列表只有 5 行，于是无名之格，`selected_keys=[]`、锚点 `("",0)`。点 (414,544)（画在 `bone:33` 行上）选中的是 `bone:36@0`。
- 同一刻 `drawn_` 的键与 `RowsModel` 的 `keyFrames` 是一致的（都来自同一次发布）：票面猜的「只带行、不带键」没有发生。

## 机制

显示窗口有两份。QML 的 `ListView` 自己持有 `contentY` 与 `originY`，C++ 的 `TimeView::scroll_row_` 是另一份，命中拿它算行号；两者又互相写（`show_the_scroll_row()` 往下写 `contentY`，`onContentYChanged` 往上写 `scroll_row`）。行集合一缩，Qt 会把 `originY` 顶到非零，写回去的 `contentY` 被它再顶回来：

    show wanted=0 contentY=80 scrollRow=0 count=8 contentHeight=144 height=135
    count -> 8 contentY=0 contentHeight=144          <- 我们的写落地
    contentY changed -> 80 ours=true contentHeight=128    <- Qt 又顶回 80
    tick contentY=80 originY=80 contentHeight=16 height=135 count=1 scrollRow=0

委托站在 `originY + index*rowHeight - contentY`，画读的就是这份副本；而 `scroll_row_` 已经被钳到 0，`display_changed` 不会为一个它没做的移动再发一次，于是没人把列表写回去。

数据侧是同一形状：一次发布里行与键进两次——`RowsModel::show_rows(the_rows_of(edit), ...)`（委托照它画）与 `TimeView::show_rows(the_timeline_rows(now), ...)`（命中照它读）。`MainWindow::the_timeline_rows` 只是把会话行表再抄一遍。

## 修法：行只有一个来源，被删的那一份是 TimeView 的副本

唯一的来源是会话的行表 `RowsModel`（`the_rows_of(edit)`）：身份、父行、键、聚合标记都只在它身上，一次发布由 `MainWindow::tell_the_rows` 调一次 `RowsModel::show_rows` 写全。行与键同进同出就是这一处。

`TimeView` 退化成只持「过滤器的答案」：`drawn_` 是按行表顺序排的**行表下标**，`drawn_at_` 是每个行表行在其中的位置（-1 表示过滤器不要它）。身份、键、聚合、父行一律回问 `RowsModel`（`identity_of` / `parent_of` / `key_frames_of` / `row_is_aggregate`）。`TimelineRow` 与 `MainWindow::the_timeline_rows` 删除。

显示窗口也不再是第二份：网格的 `ListView` 只装**一页**——过滤器要的行里，从 `scroll_row_` 起装得下多少装多少（`TimeView::row_is_drawn` 的回答就是这一页）。列表内容永远不超过它的高度，于是 Qt 没有可滚的，`contentY`/`originY` 只能停在 0，QML 里 `show_the_scroll_row` / `the_scroll_is_ours` / `onContentYChanged` / `Connections` 连同 C++ 的 `scroll_the_rows` 一起删除。滚动行只有一处写：`TimeView`（`time_display`、滚轮、以及钳制）。

`row_at(y)` 仍是 `scroll_row_ + (y - ruler) / rowHeight`，而画的第 i 行就是 `drawn_[scroll_row_ + i]`：两边是同一条式子的两个方向。

`time_view.rows` 与 `time_view.drawn` 仍答「过滤器放过的行」（不是这一页），声明的说明改成这么写。

## 判据

- [x] 复现：`.scratch/gui-next/readings/31/the_readings.py`。每轮「标 20 行 → 页滚到第 3 行 → `select_row ... mode='replace'` 收回到一行」，每轮都判「页面里每一格的菱形就在命中读到的那粒像素上」，并判「点那粒像素选中的就是那一格」。
  改前红在第 68 步（第一轮收回之后）：那一刻 `time_view` 说 9 行、`scroll_row=1`，窗口却仍从列表顶部画——帧 0 这一列上，第 623 与 639 两槽站的是两行聚合的空心菱形（只剩两端的尖端），`bone:7` 的实心菱形在 655，比命中给它的 639 低一行。第一处「菱形不在命中像素上」就是 `bone:7@0` 的 (414,639)：那一点是播放头的竖线 `(0,120,212)`，同一 y 上 494 与 574 两格是行底色 `(45,45,45)`。最后对页面每一格各点一次时同样红（第 215 步起）。
- [x] 修后同一脚本：4 轮之后、以及最后对页面 23 格各点一次，93 项全过；同一时刻 `bone:7@0` 的实心菱形就在 639。
- [x] 写入口只有一个：`RowsModel::show_rows`，由一次发布里的 `MainWindow::tell_the_rows` 调用（发布表里在 timeline 之前，所以 `TimeView` 读到的就是这一次写下的行与键）。`TimeView` 不再持有任何行或键的副本。
- [x] `readings/16`–`30` 全过（各 `EXITCODE: 0 (0x0)`）；像素基线两份 sha256 不变；七步走 `0 (0x0)`。

## 给后一票的

命中回答（今天的 `TimeView::click_cell`，将来的 `time_gesture`）现在与绘制读同一张表：它答「这一格有没有键」时问的就是画出那颗菱形的那一行，`key_at` / `cell_of` / 聚合标记都不再有自己的拷贝。`time_cell` 被拆成「只答的算子 + 一段脚本」时，这份数据不用再动；要拆的只是谁去写会话。

## 不许碰

票 25 的集合语义、票 27 的时序、票 29 的命中范围与空心、结构视图、属性格、算子表（不新增算子）。
