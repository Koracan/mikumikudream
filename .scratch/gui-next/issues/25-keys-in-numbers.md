# 25: 键的多选：ctrl / shift / 跨帧跨行，且删键不再清掉选中

**What to build:** 时间视图里键的多选，与随之而来的删除语义。

1. **菱形要能 ctrl / shift 选**，像结构视图的行那样：ctrl 加/减一个，shift 从锚点铺到点中的那一格（**行与帧都铺**，所以是矩形），不按修饰键就是替换。要能**跨帧、跨行**。
2. **选中菱形后按 delete 只删键，不取消选中**：现在 `delete_key` 写的是 `session::the_selection_cleared(view.selection())`，把骨/表情/控制器的选中也一起清了。删完之后选中该留在原处（键的那一格按新规则走）。

**现状**：`session::Selection::key` 是**一个** `SelectedKey{present,row,frame}`（`src/session/view.h:20`）；`delete_key` 在 `src/operators/key_writes.cpp:288` 起，它同时写编辑数据与视图。

**Blocked by:** 24

**Status:** ready-for-agent

## 这一票的核心是"一格变成一组"

- `Selection::key` 要变成一组键（集合，顺序稳定、去重），并带一个**锚点**（shift 铺范围要用）。形状由你定，理由写进票面。
- 门：`select_key` 要有 `mode`（与 `select_row` 的 `values::select_mode_name` 同一套词，别另造）。
- 投影：这一格整体比对（像现在的 `SelectedKey` 那样有 `operator==`）；`RowsModel` 每行给的是**帧的集合**而不是一帧，QML 只读它。红色只上在集合里的键上。
- `delete_key`：删掉**选中的每一个**键（各自行自己的写者），一次调用 = 一次编辑；**只清键的那一格**，骨/表情/控制器/模型的选中原样不动。
- `time_cell`（指针那条门）仍走同一处，聚合行的规则不变。

## 判据

- [ ] ctrl：点 A、ctrl 点 B → 两个都红；ctrl 再点 B → 只剩 A。
- [ ] shift：点 A（第 20 帧、bone:7），shift 点 D（第 30 帧、bone:9）→ A..D 之间**行×帧**的每个存在的键都红，给集合读数与截图。
- [ ] 跨行跨帧的组合（不同行、不同帧各至少两个）一条读数。
- [ ] 删：三个键选中，delete 之后三个键都没了、`undo_depth` 只加 1、**选中行仍在**（`structure_view.marked` 与之前相同）、键那一格为空。
- [ ] 撤销一次把三个键一起还回来，选中也回来。
- [ ] 结构视图的 ctrl/shift 行为一个字不许变（它的读数照旧）。
- [ ] `readings/16`–`24` 九套仍全过；像素基线不变。

## 不许碰

结构视图的选择语义、属性格、面板开合、时间视图的绘制顺序（票 22）、`g`/`r` 的连续性（票 23）。不新增算子（`select_key` 加参数不算新算子，但要同步声明）。

