# 25: 键的多选：ctrl / shift / 跨帧跨行，且删键不再清掉选中

**What to build:** 时间视图里键的多选，与随之而来的删除语义。

1. **菱形要能 ctrl / shift 选**，像结构视图的行那样：ctrl 加/减一个，shift 从锚点铺到点中的那一格（**行与帧都铺**，所以是矩形），不按修饰键就是替换。要能**跨帧、跨行**。
2. **选中菱形后按 delete 只删键，不取消选中**：现在 `delete_key` 写的是 `session::the_selection_cleared(view.selection())`，把骨/表情/控制器的选中也一起清了。删完之后选中该留在原处（键的那一格按新规则走）。

**现状**：`session::Selection::key` 是**一个** `SelectedKey{present,row,frame}`（`src/session/view.h:20`）；`delete_key` 在 `src/operators/key_writes.cpp:288` 起，它同时写编辑数据与视图。

**Blocked by:** 24

**Status:** done（读数在下面）

## 这一票的核心是"一格变成一组"

- `Selection::key` 要变成一组键（集合，顺序稳定、去重），并带一个**锚点**（shift 铺范围要用）。形状由你定，理由写进票面。
- 门：`select_key` 要有 `mode`（与 `select_row` 的 `values::select_mode_name` 同一套词，别另造）。
- 投影：这一格整体比对（像现在的 `SelectedKey` 那样有 `operator==`）；`RowsModel` 每行给的是**帧的集合**而不是一帧，QML 只读它。红色只上在集合里的键上。
- `delete_key`：删掉**选中的每一个**键（各自行自己的写者），一次调用 = 一次编辑；**只清键的那一格**，骨/表情/控制器/模型的选中原样不动。
- `time_cell`（指针那条门）仍走同一处，聚合行的规则不变。

## 判据

- [x] ctrl：点 A、ctrl 点 B → 两个都红；ctrl 再点 B → 只剩 A。
- [x] shift：点 A（第 20 帧、bone:7），shift 点 D（第 30 帧、bone:9）→ A..D 之间**行×帧**的每个存在的键都红，给集合读数与截图。
- [x] 跨行跨帧的组合（不同行、不同帧各至少两个）一条读数。
- [x] 删：三个键选中，delete 之后三个键都没了、`undo_depth` 只加 1、**选中行仍在**（`structure_view.marked` 与之前相同）、键那一格为空。
- [x] 撤销一次把三个键一起还回来，选中也回来。
- [x] 结构视图的 ctrl/shift 行为一个字不许变（它的读数照旧）。
- [x] `readings/16`–`24` 九套仍全过；像素基线不变。

## 不许碰

结构视图的选择语义、属性格、面板开合、时间视图的绘制顺序（票 22）、`g`/`r` 的连续性（票 23）。不新增算子（`select_key` 加参数不算新算子，但要同步声明）。

## 落地记录（分支 `gui-next/25-keys-in-numbers`，从 `integrate` 起）

一条命令重跑 25 条判据：

    python .scratch/gui-next/readings/25/the_readings.py build/mmdm_gui.exe .scratch/gui-next/readings/25 build/readings/25

### 一格变成一组：形状与理由

`SelectedKey` 只剩 `row` 与 `frame`；`Selection::key` 换成 `KeySelection`：

    struct KeySelection {
        std::vector<SelectedKey> keys;   // 取键顺序，去重；最后一个是主选中
        SelectedKey anchor;              // 最后一次点中的那一格
    };

- 键序就是取键序；同一个键再点一次不会多出一份，点中的那个被挪到末尾（主选中）。
- 锚点是**值的格子**，不是 QML 的格子：shift 的范围从它铺，撤销/重做与窗口投影都只搬值。集合为空时锚点仍记着最后点的那一格，所以聚合行的旧读数（`present=false`、row/frame 有值）不变。
- 门：`select_key(row, frame, mode, extend)`。`mode` 就是 `replace/add/remove`（`values::select_mode_list()`）；`extend` 是开关，on 时把锚点到本格之间**行×帧**的每一个存在的键加进来（默认 off）。矩形由 `values::the_keys_between` 算：行模型顺序里的行、闭区间帧；模型行/组行这类折叠键的行不参与；锚点所在行不在了就只铺本格。
- `time_cell(row, frame, ctrl, shift)` 走同一个 `session::the_selection_after_a_key_click`：ctrl 是"已在集合里就移除、否则加入"，shift 是 `add + extend`；聚合行仍清空键集合并把锚点留在那一格，播放头照旧移动。

### 投影：红色只上在还存在的键上

`RowsModel` 的 `selectedKeyFrame` 一格换成 `selectedKeyFrames`：一行给**帧的集合**，而且是"选择持有 ∩ 这一行现在的键"。QML 的 `TimeRow` 只读这个集合，遍历自己的键、命中就画 `colorSelectedKey`（224,32,64），没有第二份选择状态。`time_view` 的读数保留旧三元组（主选中 = 集合最后一个，集合为空时是锚点），另加 `selected_keys`（持有的集合）、`selected_keys_shown`（网格真正画红的集合）与锚点两格。

### 删除：只写编辑数据，选择留在原处

`delete_key` 现在先校验整个集合（骨/表情/相机各自的写者，任何一个不在就整次拒绝，不会删一半），再逐个删；返回类型改成 `AnswerWith<EditData>`，静态断言从 `{true,true,false}` 变成 `{true,false,false}`。旧注释"被删的键不是视图还持有的那个键"在新的集合形状下不成立：视图仍持有用户点的那一组键，所以那句连同"清空键格"的写法一起删掉，换成"删键不是另选一个键"。

判据里"键那一格为空"读的是**网格画出来的那一格**：`selected_keys_shown` 为空、三个菱形消失。**持有的集合仍然在**（`selected_keys` 还是那三个），因为 `undo` 按设计不写视图；这样"撤销一次把三个键一起还回来，选中也回来"才成立——键回来之后同一组选择立刻重新上红。如果 delete 把持有集合清掉，undo 就没有任何东西能把红色带回来。

### 读数

| 判据 | 读数 |
| --- | --- |
| ctrl 加/减 | 点 A `bone:7@20`，ctrl 点 B `bone:8@20`：held `[[bone:7,20],[bone:8,20]]`，两个菱形 `[224,32,64]`；ctrl 再点 B：held `[[bone:7,20]]`，A `[224,32,64]`、B `[153,235,255]` |
| shift 矩形 | A `bone:7@20`，shift D `bone:9@30`：held 六个 `[[bone:7,20],[bone:7,30],[bone:8,20],[bone:8,30],[bone:9,20],[bone:9,30]]`，六个菱形全 `[224,32,64]`；矩形外的 `bone:7@10` 仍是 `[153,235,255]`；`select_key(..., extend='on')` 从同一个锚点铺出同一组 |
| 跨行跨帧 | ctrl 组合 `[[bone:7,10],[bone:8,30],[bone:9,20],[bone:7,30]]`：3 行、3 帧（10/20/30） |
| 删前 | held 三个 `[[bone:7,10],[bone:8,20],[bone:9,30]]`，`structure_view.marked=["bone:7"]`，`undo_depth=10` |
| 删后 | 三个键从 `row_model` 消失；`undo_depth=11`（+1）；`marked` 仍是 `["bone:7"]`；held 仍是那三个；`selected_keys_shown=[]`；三个位置像素 `[45,45,45]/[56,56,56]/[0,120,212]`（行底色与播放头，不是红） |
| 撤销一次 | 三个键回到 `row_model`；held 不变；`selected_keys_shown` 回到三个；三个像素全 `[224,32,64]` |

截图：`the_ctrl_set.png` / `the_ctrl_removed.png`（2x 同目录）、`the_shift_block.png` 与 `the_shift_block_at_2x.png`（六个红菱形）、`the_shift_target_at_4x.png`、`the_delete_before.png` / `the_delete_after.png` / `the_delete_undone.png`（各带 2x 网格图）。`the_readings.json` 与 `gui.log` 在同目录；25 条判据 0 失败，`EXITCODE: 0 (0x0)`，日志 83 行 0 FAIL。

### 验收

- `mise run build` 绿；`mise run test --tier fast` 89 passed / 0 failed；`mise run lint` rc=0；`clang-format --dry-run --Werror` 对改动的 C++ 文件干净。
- 七步（`harness/window.py walk`）：七步全 ok，`EXITCODE: 0 (0x0)`。
- 像素基线：`empty` = `6dbc050f…`、`posed` = `8cad552d…`，两例 same。
- `readings/16`–`24` 重跑全过：16 22 条、17 20 条、18 201 条、19 16 条、20 11 条、21 22 条、22 21 条、23 25 条、24 16 条，各 0 失败。输出在 `build/readings/N`，入库截图没有动。
- 算子表没有新增（`select_key` 只加 `mode`/`extend` 两个参数并同步声明；`time_cell` 只加 `ctrl`/`shift`）。
- 测试适配：`tests/test_52_the_readings_the_door_answers.py` 里"delete_key 必须移动 picture key"的那条特例删掉——那句话的主语已不存在，delete_key 现在与别的编辑写者一样只写编辑数据。

票 32 又改了 `select_key` 的形状：它不再有 `extend`，也不再挪光标。本页「`select_key(..., extend='on')` 从同一个锚点铺出同一组」那条读数，按新形状改成「先 `replace` 锚点、其余逐键 `add`」，仍是同一组 6 个键、同一个主键；`readings/25` 已照此改，25 条仍全过。

票 42 第 3 条收窄了本页「`time_cell(row, frame, ctrl, shift)` 走同一个 `session::the_selection_after_a_key_click`：… 聚合行仍清空键集合并把锚点留在那一格」里那句清空：清空现在只属于**无修饰**的那一次点击，带 ctrl 或 shift 点空白格、空心菱形、行下空处**什么都不做**（`readings/42` 第三节三条读数）。`select_key` 与键集合的形状一个字没动，本页 25 条判据照旧全过。
