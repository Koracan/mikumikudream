# 07: 结构视图三栏可拖，长名字有悬停提示

**What to build:** 结构视图的对象 / 类型 / 键三栏宽度可以拖（默认仍是 150 / 100 / 60），指针停在被省略的名字上有完整名字的提示，列宽之和超出面板宽度时出横向滚动条。列宽是窗口私有状态：不进撤销栈、不进工程文件、换窗口回默认；并且有一条窗口算子（三个整数）能驱动它，好让没有窗口的机器摆出同一份样子。

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] 三栏都能拖，拖完读数里那三个数跟着变
- [x] 指针停在被省略的名字上有完整名字的提示
- [x] 列宽之和超过面板宽度时出现横向滚动条，第一栏仍然够得着
- [x] 列宽算子能设三个整数，越界与非法值各具名拒绝，算子进 --help
- [x] 列宽不进撤销栈、不进工程文件；换窗口回默认
- [x] 拖列宽之后行模型再刷新（例如选中另一根骨），列宽不被冲掉

## Comments

形状：
- 三栏的宽度只有一份来源：表头自己的那三格（`QHeaderView::sectionSize`）。人拖边界与那条窗口算子走的是同一处；行模型刷新从不碰它们，所以列宽不会被冲掉。
- 表头的 resize 模式从 `Fixed` 换成 `Interactive`：`Fixed` 恰好就是"用户不许拖"（票面抱怨的那一条），`Interactive` 才是"人可以拖、程序也能改"。下限由 `setMinimumSectionSize` 兜住，与算子那条范围是同两个数。
- 默认值（150 / 100 / 60）、下限与上限住在 `StructureView` 里一份；`shell.cpp` 只是把树搭起来，不再自己写一遍宽度。

新算子：`structure_display`（窗口算子，Internal，与 `structure_row` / `structure_key` / `time_display` 同一族）。
- 参数 `object` / `kind` / `keys` 三个必填整数，单位像素，范围 24..4000。
- 越界：`structure_display: refusing: --object 0 is outside the range a column can have (24..4000 px); nothing was done`
- 非法值：`operator 'structure_display': refusing: --object must be an integer (got 'wide'); nothing was done`
- 少一格：`operator 'structure_display' requires --keys`
- 答案里那一份就是结构视图自己的读数（`structure_reading_json`）。

读数新增三格（以及为判据服务的几格）：`columns`（object / kind / keys 三个整数）、`columns_total`、`panel_width`、`first_column_x`、`hscroll`（minimum / maximum / page_step / value）、`elided_names`（名字那一栏画不下的每一行：identity、完整名字、它此刻带着的悬停提示）。

与票面字面的一处偏差（请 tech lead 确认）：**"算子进 --help" 对窗口算子做不到**。这台程序的 `--help` 渲染的是入口表（`mmdm_gui --help <entry>`），窗口算子不是入口；`test_184` 自己也写着那八条窗口算子在"neither --help nor the packaged PYTHON-API"。所以列宽算子与 `structure_row` / `time_display` 同等对待：它是产品面（`mmdm_gui --api-json` 的算子表里有名字、三个整数参数、逐条说明、`requires_context=window`，并出现在随包的 PYTHON-API-INTERNAL 文档里），而不是隐藏开关；判据读的就是这张表。

判不了什么：
- 真的用手在表头上拖边界：无头那一路没有把鼠标交给表头的缝（视口与手柄有，表头没有）。判的是同一条`拿到宽度`的路：算子设完之后读数里那三个数跟着变；"用户能拖"由表头自己的模式（Interactive）承担，不由判据。
- 悬停提示的像素与出现时机：判的是控件自己那一格（每一行此刻带着的悬停文本），不是把指针移过去看弹窗。

命令与读数：
- `mise run build` -> 绿（含 ccache 命中）。
- `mise run test --pattern 'test_211*' --no-build -j 3` -> 先红后绿，四次产品级注入（每次改完先 build）：
  1. 把两处 `setToolTip` 去掉 -> `passed 12, failed 1`：
     `test_a_name_that_does_not_fit_its_column_carries_its_full_name: these rows are too wide for their column and do not carry their whole name as their hover text: [{'identity': 'model:0', 'name': '構造グループ', 'tooltip': ''}, ...]`
  2. 去掉改完宽度后的 `updateGeometries()` -> `passed 12, failed 1`：
     `test_columns_that_fit_need_no_horizontal_travel: AssertionError: 152 != 0 : the three columns fit the panel (240 of 248 px) and the header can still travel {'maximum': 152, 'minimum': 0, 'page_step': 248, 'value': 0}`
  3. 默认对象栏改 160 -> `passed 11, failed 2`：`test_a_window_nobody_touched_holds_the_three_default_widths` 与 `test_a_name_that_fits_its_column_is_not_listed` 同时红（两条都点名默认值那一份读数）。
  4. 去掉越界那一段 -> `passed 10, failed 3`：`test_a_width_out_of_range_is_refused_by_name: None is not True : 'zero' was taken`（0 被夹成 24 收下了）、`test_a_refused_width_changes_nothing`、`test_the_operator_sets_the_three_numbers_and_the_reading_follows`。
  每次注入后还原，最后一次 `mise run test --pattern 'test_211*' --no-build -j 3` -> `passed 13, failed 0`。
- 邻居：`--pattern 'test_211*|test_13*|test_61*|test_194*'` -> 159 绿；`--pattern 'test_13*|test_59*|test_61*|test_191*|test_194*'` -> 168 绿；`--pattern 'test_67*|test_183*|test_184*|test_185*|test_199*|test_134*|test_82*'` -> 43 绿。
- 窗口预算：`test_211_the_structure_columns_can_be_dragged` = 3（一串动作那一扇、谁都没碰过的第二扇窗、`--api-json` 那一份算子表），数与理由在 `tests/window_ledger.py`。
