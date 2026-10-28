# 02: 时间视图里整组选中的行都高亮

**What to build:** 时间视图现在只把选中的那几行**显示出来**（票 06 的行集合），行本身没有高亮，看不出哪几行是选中的。要改成：这一批留在屏上的行里，凡是会话选中集合里那一组骨，行名都带一处看得见的选中标记；主选中那一行再格外一格。行集合、行序、身份都不动。

**Status:** resolved

- [x] 屏上那几行里，选中集合中每一根骨的行都被标成选中；不是的有多少就不标多少
- [x] 主选中那一行另有一处可见差别（与其它选中行不同）
- [x] 读数里能数出"画成选中"的行数，并且等于屏上属于那份集合的行数（集合里有一根不在当前的过滤档里时，这一格按"屏上的"数，读法要在票里写清）
- [x] 行集合、行序、行的身份、点菱形 / 跳帧 / 删键一件都没变（票 05 与 06 的判据一条都不许按别的理由改红）
- [x] 集合清空之后没有一行画成选中
- [x] 词汇表的时间视图那一条跟着改，ADR 索引摘要加一句

## Comments

### 状态

`Status` 从 `ready-for-agent` 落到 `resolved`：这一票只交一个提交，`claimed` 那一步没有单独的一次提交
（动手之前先读了这一批的 spec 与本票；工作树从 `main ee785b5d` 起，中途没有 merge main、没有 rebase）。

### 做了什么

- 格子：`TimeGrid` 多一格"这一行画成什么样"（不在集合里 / 是集合的一员 / 是当家的那一行），**画与读数读的是同一处判定**；
  行名那一列在集合里的行带一档选中底色、字色换成选中字色，当家那一行再换粗一格的字——与结构视图那一档字重同一个形状。
  行集合、行序、身份、菱形位置、点击与滚动一格都没动：这一票只往行名那一列加了两笔。
- 会话到格子：`TimeView::refresh` 从会话状态那一格身份数组取整组，主选中读同一份状态里的那格单值。
  `selected_rows_`（行过滤读的那一份，没有选中任何骨时是模型行）照旧，它与"画成选中"是两件事：
  一根骨都没选中时行集合里还有模型行，但画成选中的一行都没有。
- 读数（`time_view` 这条算子）多出五格；原有的 `selected_row` 仍是会话的主选中那一行。
- 判据：新模块 `tests/test_214_the_time_view_draws_the_whole_selection.py`（一扇窗口一次进程），
  `tests/window_ledger.py` 里预算 1 与 `[window-run]` 理由都登记了。
- 文档：`docs/glossary/interface.md` 的时间视图那一条加三句；`docs/adr/summary.md` 的 0054 补一句。
- 没有加算子、没有动 `mmdm.api`、没有加字符串（所以文案目录与它那几条判据一个字节都没动）。

### 与结构视图同形（同一件事在两块视图里说同一个词）

结构视图那一条读数已经有的名字，这里照抄同一套读法：

| 同一件事 | 结构视图 | 时间视图（这一票） |
| --- | --- | --- |
| 画成选中的行数 | `selected_rows` | `selected_rows` |
| 那几行是谁 | `selected_row_identities` | `selected_row_identities` |
| 主选中那一档落在几行 | `main_mark_rows` | `main_mark_rows` |
| 那一档落在哪一行 | `main_mark_identity` | `main_mark_identity` |
| 会话那一格整组身份数组 | `selected_identities` | `selected_identities` |
| 主选中那一行（会话那一格单值） | `selected_identity`（控件当前行） | `selected_row`（已有的一格，没改名） |

读法也同形：两边都按**控件自己持有的那一份行**数（结构视图按整棵树的行，时间视图按这一档过滤之后的行），
都不按"这一刻滚到哪一页"；主选中那一档在集合为空时一次都不出现。区别只有一处并且是本票面写下的：
结构视图的"选中"是控件自己的 selection 状态，时间视图没有行控件，选中是画出来的那一笔本身。
主选中那一行在结构视图是"当前行 + 粗一格"，在这里是"粗一格"（时间视图没有当前行这一格）。

### 读数格怎么读（"按屏上的算"）

`selected_rows` 数的是**这一档过滤之后格子持有的那一份行**（读数里的 `identities`，即行模型里被这一档留下的那几行）
与会话那一格身份数组的交集：不是会话集合的大小，也不是视口那一页。

- 集合里如果有一根不在当前档里，这一格按交集数、不算它。今天三档都保证选中的行一定在格子这一档里
  （只看选中的档是"选中的那几行 + 祖先链"，看有键的档是"选中的或有键的"，看全部是整份行模型），
  所以活窗口上这一格恒等于集合大小；交集那一半由下面的坏读数用例判（"多出一行不在集合里"/"行数比集合少"）。
- 集合空时 `selected_rows=0`、`selected_row_identities=[]`、`main_mark_rows=0`、`main_mark_identity=""`。

### 先红（旧产品上，同一份判据）

```
mise run test --no-build --pattern 'test_214*' -j 3
counts: cases=17 passed=9 failed=8 errored=0 skipped=0 unknown=0 => not green
[FAIL] ...TheWholeSelectionTest.test_three_bones_in_two_groups_are_three_rows_drawn_as_selected:
    -  "reading=[] session=['bone:2', 'bone:4', 'bone:5']"]
[FAIL] ...TheWholeSelectionTest.test_the_main_selection_is_the_row_that_carries_its_own_mark:
    -  'the marked row None is not one of the rows drawn as selected: []'
[FAIL] ...TheWholeSelectionTest.test_one_bone_alone_is_both_selected_and_the_main_one:
    -  "reading=[] session=['bone:2']"]
[FAIL] ...TheWholeSelectionTest.test_the_widest_level_marks_only_the_rows_of_the_set:
    -  'the widest level does not mark the session's rows and only them'
[FAIL] ...TheWholeSelectionTest.test_the_rows_with_keys_level_marks_the_same_rows:
    -  "reading=[] session=['bone:2', 'bone:4', 'bone:5']"]
[FAIL] ...TheWholeSelectionTest.test_a_bone_taken_out_of_the_set_stops_being_drawn_as_selected:
    +  ['bone:2', 'bone:5'] : taking one bone out of the set left other rows drawn as selected
[FAIL] ...TheWholeSelectionTest.test_an_empty_set_draws_no_row_as_selected:
    -  "in the session's set (of 0 bone(s)): rows=['model:0']"]
[FAIL] ...TheJudgementItselfTest.test_a_row_drawn_that_the_grid_does_not_hold_is_named
```

旧产品那条读数里 `selected_rows` / `selected_row_identities` / `main_mark_rows` / `main_mark_identity` /
`selected_identities` 五格都不存在（脚本读回来是 `None`），而 `identities` 与 `selected_row` 两格已经是老答案——
红点名的正是"画出来的那几行"这一半。第八条在旧产品上红是顺带的（坏读数里那几行形状不同，它先红在别的一句上）。

### 再绿（同一份判据，同一台机器）

```
CMAKE_BUILD_PARALLEL_LEVEL=3 mise run build            # [OK] build\mmdm.exe
mise run test --no-build --pattern 'test_214*' -j 3
counts: cases=17 passed=17 failed=0 errored=0 skipped=0 unknown=0 => green
```

提交之后同一棵树（读数头里 `dirty=no`，也就是这一票唯一的那个提交）再跑一次：
`mise run test --no-build --pattern 'test_214*|test_204*|test_194*' -j 4` →
`counts: cases=59 passed=59 failed=0 errored=0 skipped=0 unknown=0 => green`。

### 读数（同一扇窗口跑一遍印出来的那几行）

```
nothing  rows=1  selected_rows=0 drawn=[]            mark_rows=0 mark=""      session_set=[]           session_main=model:0
single   rows=3  selected_rows=1 drawn=['bone:2']    mark_rows=1 mark=bone:2  session_set=['bone:2']   session_main=bone:2
group    rows=6  selected_rows=3 drawn=bone:2,4,5    mark_rows=1 mark=bone:5  session_set=bone:2,4,5   session_main=bone:5
all      rows=24 selected_rows=3 drawn=bone:2,4,5    mark_rows=1 mark=bone:5  session_set=bone:2,4,5   session_main=bone:5
keys     rows=12 selected_rows=3 drawn=bone:2,4,5    mark_rows=1 mark=bone:5  session_set=bone:2,4,5   session_main=bone:5
removed  rows=5  selected_rows=2 drawn=bone:2,5      mark_rows=1 mark=bone:5  session_set=bone:2,5     session_main=bone:5
cleared  rows=1  selected_rows=0 drawn=[]            mark_rows=0 mark=""      session_set=[]           session_main=model:0
```

（`drawn` 是 `selected_row_identities`，`mark` 是 `main_mark_identity`，`rows` 是 `identities` 的条数。）
那三根骨是 `bone:2`（体 / 左腕）、`bone:4`、`bone:5`（足），跨"体"与"足"两个表示枠组。

- 整组：三根骨画成三行选中，与会话那一格身份数组逐个对上；移掉一根就只剩两行。
- 最宽那一档：格子上摆着 24 行、画成选中的仍只有那 3 行——"整组"与"整份行模型"在这条读数上是两件事
  （这一臂就是防"把整档都画成选中"那种坏法）。
- 主选中：整组里恰好一行带那一档粗体，它就是会话那格单值说的那一根；集合空时这一档一次都不出现。

### 成对（反证都是产品级：改答案里的值）

`TheJudgementItselfTest` 有十一条，把同一份判断函数喂给它自己的坏读数，各红一句：画成选中的行数比集合少 /
多出一行不在集合里 / 画成选中的行不在这档持有的行里 / 读数自己那份会话集合短了一根 / 两行带主选中那一档 /
那一档挪到别的行 / 那一档挪到集合外的行 / 集合空却有一行画成选中 / 集合空却有一档粗体 / 读数里根本没有这几格。
正控是同一条判断函数在活窗口那七个臂上的绿。这些反证动的都是产品自报答案里的值，没有一条靠拆 helper 或改声明形状变红。

### 既有判据（票 05 / 06 那两族）

- **一条期望都没改**，改完照样绿：
  `mise run test --no-build --pattern 'test_194*|test_204*|test_61*|test_62*' -j 3` →
  `counts: cases=69 passed=69 failed=0 errored=0 skipped=0 unknown=0 => green`
  （`test_204` 是行集合与三档过滤，`test_194` 是菱形选键 / 跳帧 / 删键 / 撤销，`test_61` 与 `test_62` 是结构视图与视口-时间视图的绑定。）
- 邻近那几族也一条没改、跑完是绿的：
  `mise run test --no-build --pattern 'test_71*|test_212*|test_213*|test_185*|test_191*|test_190*' -j 3` →
  `counts: cases=61 passed=61 failed=0 errored=0 skipped=0 unknown=0 => green`
  （`test_212` 是那根分隔条与两块面板的高度、`test_213` 是结构视图那一族、`test_185` 读 `widgets` 那一块里的时间视图格、`test_71` 是文本卫生。）
- 结构视图的文件一个字节都没动。
- 没有一条既有判据因为这一票按设计变红，所以没有改任何旧期望。

### 判不了什么

- 真画出来的像素（那一档底色、加粗在屏幕上长什么样）判不了：离屏窗口不画像素给人看，这一条读的是控件自己那一处标记判定
  （画与读数共用它）。"人一眼看得出来"不是这一条能判的，像素那一半归截图与视口那几条。
- 鼠标真的点在哪一行上判不了：无头那一路没有把鼠标交给格子行名的缝（与结构视图那一条同一个形状），
  这里走的是行身份那一条入口（`structure_row`），与鼠标点击落到同一个选择算子。
- "集合里有一根不在当前这一档里"这一半活窗口上造不出来（三档都保证选中的行在档里），只能由坏读数那几条判。
- "读数按整档的行数、不按视口那一页"这一句是读法声明，不是判据：最宽那一档 24 行里只有 8 行真的摆在视口上，
  读数仍按 24 行那一份算（与结构视图按整棵树数同形）。滚到哪一页是滚动条那一族的事。
- 行名一列宽度没变（168 像素），粗一格的字更宽，长名字更早被省略成"…"；省略与否由字宽量出来的那几格读数说，
  这一票没有把它变成判据。
