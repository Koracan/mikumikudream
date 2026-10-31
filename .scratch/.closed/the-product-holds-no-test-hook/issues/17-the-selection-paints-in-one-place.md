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


## Report

状态：完成。分支 `view-paint`，基点 `9dcc81d5`（与 `main` 同一个提交），一个提交。产品只动 `src/gui/structure_view.{h,cpp}`；判据动 `tests/window_ledger.py`、`tests/test_370*`、`tests/test_371*`（两支按新主题改了名：`test_370_the_two_blues_and_the_indicator`、`test_371_the_forged_paints_go_red`）。产品里没有新增任何 `$MMDM_*` 开关或 `TEST INJECTION` 字面量。

### 一、删掉的，逐条

1. `TheStructureRowsStyle` 整个类（含 `PE_PanelItemViewRow` 那一整段）与构造函数里的 `setStyle(new TheStructureRowsStyle(style()))`，连 `<QtWidgets/QProxyStyle>`：样式不再替这棵树画任何一笔。
2. `drawRow` 里那次整行 `fillRect`（22% 掺出来的底色）：同一个函数里画的是两档蓝。
3. `sync_selection` 里逐条目三个格的 `setBackground`。
4. `sync_selection` 里逐条目三个格的 `setFont(bold)`：字重只在画家那一处交给基类。
5. `the_selection_line()`（连同头文件里的声明）、`kSelectionLineWidth`、`kSelectionLineMargin`、`kSelectionFillPercent`、`the_selected_row_fill()`。
6. 读数里的 `selection_rect` 那一格（随竖线一起没了），由每行的 `row_paints` 取代。

一处有意的补强：控件自己的选中表留空（`selectionCommand` 一律 `NoUpdate`，落完当前行再 `clearSelection()`）。原来那个样式代理只压掉整行带子，条目面板与缩进条上那一笔没人压：把选中表填上时，Qt 的样式会在我们铺的底色上再压一层半透明白（内缩 2px），并在缩进条上再画一条 2px 的强调色竖条；清空选中表之后整行是纯的一个色。这条是在真窗口截图上量到的（见第三节），不是读数。

### 二、留下来的是 drawRow，不是条目代理

- `drawRow` 拿得到整行的矩形（连缩进条与展开符号那一格）。条目代理一次只拿到一格：缩进条与符号那一格就没人为它铺底色，选中行最左边会缺一段（做代理那一臂时量到 x=0..6 还是背景色）。
- 白字与加粗也由这一处交给基类：`QTreeView::drawRow` 把这一格 `QStyleOptionViewItem` 交给每一格，所以"底色、白的字、加粗的字重"三件事在同一个函数里定完（截图上 `bone:4` 那一行的字明显比 `bone:1`/`bone:2` 粗）。
- `QStyledItemDelegate` 一条都没加，树用的仍是 Qt 自己的代理；树里唯一的 `fillRect` 就是这一处。

### 三、"一个地方画完"靠什么保证

不是靠报告，靠代码里三件看得见的事：

1. 底色只有一个画家：`StructureTree::drawRow`，全树唯一的 `fillRect`。
2. 条目自己不带底色与字重：`setBackground` / `setFont` 全树零处（原来那两处在 `sync_selection` 里，已删）。
3. 控件自己没有选中态可画：`selectionCommand` 一律 `NoUpdate`，`sync_selection` 落完当前行再 `clearSelection()`。这一条不是推理：临时把选中表填上、把底色铺成纯红，行内像素从 `(255,0,0)` 变成 `(255,15,15)`（5% 白），缩进条上还多一条 `(87,198,255)` 的竖条；把选中表留空之后整行是纯的 `(71,114,179)`（成员）与 `(90,144,214)`（主选中），从左到右一个色，缩进条也在内。

判据不看这些像素（本票不判像素），它们是我在真窗口截图上核对的。

### 四、两种蓝

| 用途 | 色值 | 依据 |
| --- | --- | --- |
| 集合成员（普通选中） | `#4772B3`（RGB 71,114,179） | Blender 默认深色主题里那一档经典选中蓝：`tui.wcol_regular.inner_sel = RGBA(0x4772b3ff)`（同一份默认主题里 `tui.wcol_list_item` 等几档用的也是它） |
| 主选中 | `#5A90D6`（RGB 90,144,214） | 同一色相再亮一档：相对亮度 0.27 对 0.17，白字仍然压得住（对比 3.3:1 对 4.8:1） |

两处都压白字 `#FFFFFF`。Blender 默认主题里没有现成的"更亮一档的选中蓝"（`space_outliner.selected_highlight = #1D314D` 反而更暗），所以主选中这一档是按同一色相往上提的，不假装它是 Blender 的某个色号。

### 五、370 / 371 的新读数与伪造臂

370 新增一格：`row_paints: [{identity, paint, bold}]`，`paint` 是 `main` / `member` / `none`，`bold` 说这一行的字加不加粗。给出这一格的是 `StructureTree::paint_of`：画家写底色、写白字、改字重问的都是它，读数这里没有第二份规则。`main_mark_rows` / `main_mark_identity` / `selected_rows` / `selected_row_identities` 四格照旧（213 / 214 / 264 读它们），来源从"条目的字重与选中态"换成了同一句 `paint_of`。

370 的四条与这一趟的读数：

- 一（符号格与文字不相交）：`indent_px=6`，符号那一格 `{x=0, y=18, 6x18}`，文字 `{x=9, y=18, 90x18}`；原来第三对（竖线）连它的正控一起删了。
- 二（恰好一行 main）：会话握着 `['bone:2','bone:1','bone:4']`、主选中 `bone:4`；读数里 `bone:1`/`bone:2` 是 `member`、`bone:4` 是 `main`、其余 21 行 `none`。
- 三（字重）：`bone:4` 那一行 `bold=True`，别的一行都是 `False`。
- 四（连点三次）：`presses [0,1,2,3]`、`toggles [0,1,2,3]`、`folded [[], ['group:1'], [], ['group:1']]`。

371 的五条（一臂正控 + 四条伪造 + 一条"文字长到符号格上"）：

| 臂 | 改哪一格 | 红说什么 |
| --- | --- | --- |
| A | 把一行 `none`（`camera:0`）写成 `main` | `the rows painted as the main selection are ['bone:4','camera:0'] while one row is the main selection 'bone:4' (expected exactly one, got 2)` |
| B | 把一个成员（`bone:2`）写成 `main` | 同一句点名 `['bone:2','bone:4']`，另有一句 `is painted 'main' (expected 'member')` |
| C | 把 `main`（`bone:4`）写成不加粗 | `the main selection's row 'bone:4' carries bold=False and that row's text is the one that is bold (expected True, got False)` |
| D | `indicator_toggles=1` | `press 3: indicator_toggles=1 and 3 press(es) on the expander's cell have landed (expected 3, got 1)` |
| E | 文字那一格往左长到符号格上 | `the expander's cell (x=0,y=18,6x18) and the name (x=0,y=18,99x18) share pixels` |

原来针对竖线的两条伪造臂（线挪进符号格、线宽 0）整条删掉；"文字往左长"那一臂从"长到线上"改成"长到符号格上"（370 保下来的那一对）。

### 六、验收读数

| 项 | 命令 | 读数 |
| --- | --- | --- |
| 开发版构建 | `mise run build` | rc 0，`build/mmdm.exe` 在位 |
| 便携构建 | `mise run portable-build` | rc 0，`build/portable-build/mmdm.exe` 在位 |
| 370/371 | `mise run test --tier fast --no-build --pattern 'test_37[01]*' -j 4` | `counts: cases=10 passed=10 failed=0 errored=0 skipped=0 unknown=0 => green` |
| 整档快档 | `mise run test --tier fast --no-build -j 4` | `counts: cases=2470 passed=2470 failed=0 errored=0 skipped=0 unknown=0 => green`（`build/test-results/20261031T044023Z-fast-j4.txt`，header `@9dcc81d5 … branch=view-paint exe-sha256=4bda19b3… stale=no`） |
| lint | `mise run lint` | rc 0，无输出 |

同一天更早的整档跑（同一份源码、还没建便携包时）是 `failed=1`：`test_92_kill_and_the_control_class` 的"窗口线程真的被卡住了"那一臂报 `spinning.marker did not appear`。那一条单独重跑 89 例全绿，与这次改动无关（它量的是另一个进程什么时候被卡住，机器忙时就会红）；收尾这一次整档里它是绿的，`skipped=0` 也回来了（先前那 6 个 skip 全是 `test_379` 等便携包的那几臂）。

### 七、判不了什么

- "只有一个画家"没有读数盯着：`row_paints` 是画家自己的判定交给读数的那一格，370 判的是"判定只有一份"，判不出"Qt 有没有在旁边又画一遍"。后者靠的是选中表留空 + 全树一个 `fillRect`（代码事实），只有截图核对过，没有判据。
- 像不像 Blender：两种蓝的深浅、白字压在上面的对比度，一格读数都没有；也没有截图进提交。
- 字真的画成粗体：`bold` 与画家同源，所以 371 的 C 臂只能证明"报的粗与画的粗对不上就红"，证明不了字形真的是粗的。
- 集合为空时的"主选中"：集合空时 `paint_of` 对每一行都说 `none`（当家的那一行也是 `none`，因为它不在这份集合里），所以模型行当当前行时不会被画成 `main`；213 的空集合两臂守着这一条。而"集合非空、当前行不在集合里"那一档今天画 `none`、没有判据（它只在刷新的一瞬出现）。
- 缩进条与符号那一格：370 判的是这一格的几何（符号格与文字不相交），判不出它的底色现在也跟着整行走（那是截图上的事）。
