# 17: 选中只分两种，一个地方画完，那条竖线删掉

**Status:** claimed

用户看了现在的结构视图，判了死刑：竖线删掉；选中只分两种——**普通选中只有蓝色背景**，**主选中是更亮的蓝色背景 + 字体加粗**；**不许分层绘制，一个地方画完**；两种蓝色参考 Blender 的颜色。

## 现在这套为什么该删（描述已给用户确认过）

同一个"选中"被四个地方各画一遍：样式代理压掉整行带子（`TheStructureRowsStyle`，`structure_view.cpp:60-71`）、`drawRow` 里整行 `fillRect`（`:212`）、每个条目自己的 `setBackground`（`:380`）、当前行那一格由样式再画一遍（`PE_PanelItemViewItem` 没被压）、外加 2px `Accent` 竖线（`:218`）与加粗（`:386`）。
用户看到的"浅色叠加层有时有、有时没有"，就是当前行多吃了样式那一格面板。

## 要做

1. **删**：`TheStructureRowsStyle`（整个样式代理，含 `PE_PanelItemViewRow` 那一整段）、`StructureTree::drawRow` 里那次整行 `fillRect`、`sync_selection` 里的 `setBackground` 那一遍、`the_selection_line()` 与 `kSelectionLineWidth` / `kSelectionLineMargin` / `kSelectionFillPercent` / `the_selected_row_fill()`、以及 `setStyle(new TheStructureRowsStyle(...))`。
2. **只留一个画家**：结构视图的一个 `QStyledItemDelegate`（或 `StructureTree` 自己那一个 `drawRow`，二者只许选一个，别两个都在），按"这一行是主选中 / 是集合成员 / 都不是"画：
   - 主选中：更亮的蓝底 + **加粗**（字体由这一个地方改，不许再往条目里 `setFont`）；
   - 集合成员：暗一档的蓝底，不加粗；
   - 其余：不画底。
   文字颜色跟着底色走（蓝底上白字），也在同一个地方定。**控件自己的选中态一律不许再画**（`State_Selected` 在交给基类之前清掉，或者 selection model 不再用它来画）。
3. 两种蓝色取 Blender 默认深色主题那两档（普通选中是那一档经典选中蓝，主选中更亮一档）；具体色值由实现定，写进 Report，**不判像素**。
4. 读数跟着改：`selection_rect` 随竖线一起删；新增每行一格"这一行被画成什么"（`main` / `member` / `none`，由**同一个判定函数**给出，不许在读数里另写一份规则）与"这一行的字是不是加粗"。
5. 判据 `tests/test_370*` / `tests/test_371*` 跟着改：
   - 370：`indicator_rect` 与 `text_rect` 不相交（原来第三对 `selection_rect` 的那一半随竖线删掉，**连它的正控一起删**）；连点符号三次 `presses == 3` 且 `toggles == 3`；**恰好一行是 `main`（就是当前行），集合其余成员是 `member`，不在集合里的是 `none`**；`main` 那一行加粗、`member` 不加粗。
   - 371：反证只能从外面伪造读数——把两行同时写成 `main`、把成员写成 `main`、把 `main` 写成不加粗、把 `toggles` 写成 1，每种都必须红并点名；原来针对竖线的伪造臂（线挪进符号格、线宽 0）**整条删掉**。
6. 不许在产品里加任何 `$MMDM_*` 开关或 `TEST INJECTION` 字面量（三份交付产物由 `test_379` 的 A2 守着）。

## 边界

- 工作目录 `.dsh/wt/view-paint`（分支 `view-paint`，基于最新 main）。
- 可动：`src/gui/structure_view.{h,cpp}`、`tests/window_ledger.py`、`tests/test_370*`、`tests/test_371*`。别的一律不动。
- 判据不读 `src/` 文本、不取钟、不 sleep、不判像素颜色；`mise run lint` 绿；`-j 4`。
- 一次提交（实现 + 判据 + 票面 Report；Report 只追加，不改 Status）。

## 验收

`mise run build` 绿；`mise run portable-build` 绿；`370/371` 绿；整档 `mise run test --tier fast --no-build -j 4` 绿且 `skipped=0 unknown=0`；`mise run lint` 绿。

## 判不了什么

写清：颜色只由一个人在画这件事靠什么保证（删干净了吗，还是靠报告）；肉眼看到的两个蓝色与 Blender 像不像没有判据；以及"主选中"在集合为空时的行为。
