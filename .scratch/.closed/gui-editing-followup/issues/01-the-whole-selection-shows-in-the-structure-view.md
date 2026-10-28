# 01: 结构视图里看得见整组选中，一级缩进压到四分之一到三分之一

**What to build:** 结构视图现在只把**主选中**那一行画成选中（控件当前行跟的是会话的 `selected_bone`）。要改成：会话里那一整组选中的骨，在结构视图里**每一行都看得出被选中**；主选中再格外一格（它是控件当前行、颜色/字重与其它选中行不同）。同一条票里把三级树的缩进压下来：现在用的是 Qt 缺省（一级 20 px，模型→表示枠→骨 三级 = 60 px），改成一级 **5–7 px**（今天的四分之一到三分之一），并且这一格能从读数里读到。

**Status:** resolved

- [x] 一整组选中的骨在结构视图里每一行都被标成选中；主选中那一行另有一格（当前行 + 与其它选中行不同的一处可见差别）
- [x] 读数里能数出"画成选中"的行数（"几行"），并且它等于会话状态里那份集合的大小；主选中的身份单独一格
- [x] 一次只选一根时，行为与今天逐格相同（那一行既选中又是主选中）
- [x] 集合清空之后没有一行画成选中
- [x] 一级缩进从 20 px 压到 5–7 px，读数里能读到这一格的像素值（模型行 / 组行 / 骨行的缩进差是它的整数倍）
- [x] 缩进改了之后三栏（对象 / 类型 / 键）仍然对齐：列宽、表头、拖动那三套判据一条都不许红
- [x] 词汇表的结构视图那一条跟着改（"整组都看得见，主选中格外一格"），ADR 索引摘要加一句

## Comments

### 状态

`Status` 从 `ready-for-agent` 落到 `resolved`：这一票只交一个提交，`claimed` 那一步没有单独的一次提交
（动手之前先读了这一批的 spec 与本票，工作树从 `main c5cc5105` 起）。

### 做了什么

- 控件：`StructureTree` 走 `QTreeWidget` 自己的 selection（`ExtendedSelection`），一级缩进由 `StructureView::kIndentation = 6` 定；
  `sync_selection` 先落当前行（主选中，落当前行会清掉别的选中），再按会话那一格身份数组把整组画成选中；
  主选中那一行另给一档字重（三栏一起加粗），集合为空时没有这一档（没有"当家的那一行"）。
- 读数（`structure_view` 这条算子）多出五格：`selected_rows`（控件画成选中的行数）、`selected_row_identities`（那几行是谁）、
  `main_mark_rows` / `main_mark_identity`（那一档字重落在几行、哪一行）、`indentation`（一级多少像素）、
  `row_indents`（每一行真的退了多少像素；折起来的组里那些行控件没摆出来，报 -1）。
  量缩进用的是 `QTreeView::visualRect` 的横坐标，不是把层级再算一遍；量名字宽度改用这一行自己的字（主选中那一行重一格）。
- 判据：新模块 `tests/test_213_the_structure_view_shows_the_whole_selection.py`（一扇窗口一次进程，`tests/window_ledger.py` 里
  预算 1 与 `[window-run]` 理由都登记了）。词汇表 `docs/glossary/interface.md` 的结构视图那一条与 `docs/adr/summary.md` 的 0054 各加一句。

### 先红（旧产品上）

```
mise run test --no-build --pattern 'test_213*' -j 4
counts: cases=17 passed=11 failed=6 errored=0 skipped=0 unknown=0 => not green
[FAIL] ...TheWholeSelectionTest.test_three_bones_in_two_groups_are_three_rows_drawn_as_selected: -  "set names: drawn=[] session=['bone:2', 'bone:1', 'bone:4']"]
[FAIL] ...TheWholeSelectionTest.test_the_main_selection_is_the_current_row_and_carries_its_own_cell: -  'the marked row None is not one of the rows drawn as selected: []']
[FAIL] ...TheWholeSelectionTest.test_one_bone_alone_is_both_selected_and_the_main_one: -  "set names: drawn=[] session=['bone:2']"]
[FAIL] ...TheWholeSelectionTest.test_a_bone_taken_out_of_the_set_stops_being_drawn_as_selected: + ['bone:2', 'bone:4']
[FAIL] ...TheWholeSelectionTest.test_an_empty_set_draws_no_row_as_selected: -  'in its own set']
[FAIL] ...TheWholeSelectionTest.test_one_level_of_the_three_level_tree_is_a_quarter_to_a_third_of_the_old_default: -  'three levels deep and one level is 5..7 pixel(s)']
```

旧产品那条读数里 `selected_rows` / `selected_row_identities` / `main_mark_rows` / `indentation` / `row_indents` 都不存在
（脚本读回来是 `None`），`selected_identities` 那一格今天已经是三个身份——所以红点名的正是"控件画出来的那几行"这一半。

### 再绿（同一份判据，同一台机器）

```
CMAKE_BUILD_PARALLEL_LEVEL=4 mise run build            # [OK] build\mmdm.exe
mise run test --no-build --pattern 'test_213*' -j 4
counts: cases=17 passed=17 failed=0 errored=0 skipped=0 unknown=0 => green
```

### 读数（同一扇窗口，同一个脚本跑一遍印出来的那几行）

```
opened   selected_rows=0 drawn=[]                    mark_rows=0 mark=       current=model:0  session_set=[]                     session_main=-1
         indentation=6  indents model/group/bone = 6 / 12 / 18
single   selected_rows=1 drawn=['bone:2']            mark_rows=1 mark=bone:2 current=bone:2   session_set=['左腕']                session_main=2
group    selected_rows=3 drawn=['bone:2','bone:1','bone:4'] mark_rows=1 mark=bone:4 current=bone:4 session_set=['左腕','上半身','左足'] session_main=4
removed  selected_rows=2 drawn=['bone:2','bone:4']   mark_rows=1 mark=bone:4 current=bone:4   session_set=['左腕','左足']          session_main=4
cleared  selected_rows=0 drawn=[]                    mark_rows=0 mark=       current=model:0  session_set=[]                     session_main=-1
```

- 缩进：一级 6 px（旧缺省 20 px 的 0.3，落在票面要求的 1/4–1/3 之间）；模型行 6、组行 12、骨行 18，逐级差 6 = 一级的整数倍
  （旧产品上是 20 / 40 / 60）。模型行是三行里最左的那一行。
- 整组：三根骨（跨"体"与"足"两个表示枠组）画成三行选中，与会话那一格身份数组的三个名字逐个对上。
- 主选中：整组里恰好一行带那一档字重，它就是控件的当前行、也是会话那格单值说的那一根；集合为空时这一档一次都不出现。

### 成对（反证都是产品级）

`TheJudgementItselfTest` 把同一份判断函数喂给它自己的坏读数，十一条各红一句：画成选中的行数比集合少 / 多出一行不在集合里 /
两行带主选中那一档 / 那一档挪到别的行 / 那一档挪到集合外的行 / 一级回到 20 px / 某一行差半格 / 某一行量不到缩进 /
集合空却有一行画成选中 / 集合空却有一档字重 / 读数里根本没有这几格。正控是同一条判断函数在活窗口那五个臂上的绿。
缩进那一条的坏读数按票面那个旧缺省 20 px 造，不是把产品的写法抄一份。

### 既有判据

- 票 07 那三套（列宽 / 表头拖动 / 横滚条，`tests/test_211_the_structure_columns_can_be_dragged.py`）**一条期望都没改**，改完照样绿：
  `mise run test --no-build --pattern 'test_191*|test_202*|test_204*|test_211*|test_61_*|test_64_*|test_190*' -j 4` →
  `counts: cases=76 passed=76 failed=0 errored=0 skipped=0 unknown=0 => green`。
- 没有一条既有判据因为这一票按设计变红，因此没有改任何旧期望。
- `mmdm.api` 没动（批末由集成方统一升号）：这一票只给 `structure_view` 这条读数加格，没加算子、没改已有格的名字或意思。

### 判不了什么

- 真画出来的像素（选中底色、加粗在屏幕上长什么样）判不了：离屏窗口不画像素，这一条读的是控件自己的 selection 状态与那一行自己的字，
  像素那一半归截图与视口那几条。字重这一格是"这一行与其它选中行不同"的一处可见差别，但"人一眼看得出来"不是这一条能判的。
- 鼠标真的点在那一行上判不了：无头那一路没有把鼠标交给结构视图的缝（与票 07 表头那一条同一个形状），
  这里走的是行身份那一条入口（`structure_row`），与鼠标点击落到同一个 `select_row` 算子。
- Shift 连选那一段"哪几行"由控件自己的当前行算出来，这里判的是同一个集合读数的三条入口之一（add 一行一行给下去），
  不是那一段的边界。
