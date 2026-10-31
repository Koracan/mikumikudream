# 03: 这一批收尾

**Status:** resolved

01、02 落地之后：整档三趟（快档、自检档、全量档）、与起点读数的对照、以及"剩下没被证明的"集中一处。

## 要做的

1. 起点：`4ef1d862`（这一批开工前的 main）；它的快档整跑是 `build/test-results/20261030T232342Z-fast-j14.txt`（票 13 跑的，2458 例）。三趟整跑各记例数与结果文件名。
2. `mise run readings compare` 起点快档 ↔ 收尾快档，分"只有旧文件里有的"（改形/改名/删，逐条指到票）与"只有新文件里有的"。
3. 把"剩下没被证明的"写在一处：至少要有 —— 身份语法没给第一号模型加前缀（多模型可见时的歧义是刻意保留的）、`state.current_model` 仍只指一份（大纲的形状不改变选中语义）、折叠状态不持久化、以及 01/02 各自 Report 里列的边界。
4. 不改产品、不改既有判据（除了本批 01、02 已经在各自票里改过的那些）。

## 判据

这一票不新增判据；它的守门人是 01、02 的那四条与整档本身。

## 验收

三趟整跑绿（除久知的负载型 `test_110`，那一臂由另一张票负责修，落地后这里就不再提它）；Report 写清两张清单与"剩下没被证明的"。

## Report

分支 `outline-close`，基点 `2d53061d`（`main` 上 01、02 都已合入）；开工前没有 merge，也没有 stash、没有 worktree。
这一票只动了本目录下的文本（本页 Report，外加 01、02 两页末尾各一段补记），产品与既有判据一个字节没动。

### 三趟整跑（外加一次快档重跑）

这台机器独占。先 `mise run build`（`build/mmdm.exe`）与 `mise run portable-build`
（`build/portable-build/mmdm.exe`，便携那份不带编译缓存、整棵重编），三趟都 `--no-build -j 14`。
读数都在这一棵树的 `build/test-results/` 下。

| 趟 | `counts:` 原样 | 结果文件 | 这一趟 |
| --- | --- | --- | --- |
| 快档（第一次） | `counts: cases=2466 passed=2465 failed=1 errored=0 skipped=0 unknown=0 => not green` | `20261031T024151Z-fast-j14.txt` | `[RUN] elapsed=252.1s` |
| 快档（重跑） | `counts: cases=2466 passed=2466 failed=0 errored=0 skipped=0 unknown=0 => green` | `20261031T025802Z-fast-j14.txt` | `[RUN] elapsed=275.9s` |
| 自检档 | `counts: cases=401 passed=401 failed=0 errored=0 skipped=0 unknown=0 => green` | `20261031T024401Z-self-test-j14.txt` | `[RUN] elapsed=118.3s` |
| 全量档 | `counts: cases=2641 passed=2641 failed=0 errored=0 skipped=0 unknown=0 => green` | `20261031T025256Z-full-j14.txt` | `[RUN] elapsed=441.9s` |

四份读数都是 `skipped=0 unknown=0`：便携产物在位，`test_379` 判交付产物的那几条真的跑了（02 那一趟的 6 条 skip 是
那一棵树缺 `build/portable-build/mmdm.exe` 的样子，这里没有了）。久知的负载型 `test_110_first_press_shows_the_session`
这三趟都绿（7 例，模块 10.7s / 11.4s / 15.1s）。全量档 2641 例 = 快档 2466 例 + 快档 header 里记的 `full tier 175 cases`。

**快档第一次那一条红**：`test_148_the_session_actions_are_the_library_private.TheCompilerTestifiesTest.test_01_not_one_session_action_is_reachable_from_outside`，
`reason=` 只有一句 `step_frame: this witness does not name it at all, so the compile says nothing about it`。
那一趟的模块转录里 36 个会话动作一个也没被编译器点名（`[T148] the session actions read out of the declaration table: 36 (...)`
之后 36 条同一个形状的问题）：witness 那一次编译整只没起来，不是哪一扇门开着。同一条判据在 02 落地那一趟
（`20261031T022925Z-fast-j12.txt`，j12）是绿的；在这一棵树的全量档里也是绿的（`status=pass elapsed=5.826s`）；
快档重跑绿。所以它是这台机器上的一次性失败（编译进程没起来），不是这一批的形状——判据那一侧读不出"编译根本没跑起来"
这件事，记在新问题 C 里。

### 与起点快档的对照

票面点名的 `build/test-results/20261030T232342Z-fast-j14.txt` 已经不在这台机器上：整棵仓库（含 `.dsh/wt/` 下每一棵树）
按名字找过一遍，零命中。`main` 的 `build/test-results/` 里 46 趟快档，最接近的三趟是
`20261030T223934Z-fast-j12.txt`（`89e0f3c3`）、`20261030T231529Z-fast-j12.txt`（`cd98d7f7`）、
`20261031T005203Z-fast-j12.txt`（`ef2c4acd`），三趟的 `counts:` 都是
`cases=2458 passed=2458 failed=0 errored=0 skipped=0 unknown=0 => green`。

拿 `20261031T005203Z-fast-j12.txt` 顶替它（head `ef2c4acd` 正是 02 落地提交 `db15aa16` 的直接父）。顶替不改变两张清单，
先证过：它与 `20261030T231529Z-fast-j12.txt` 的 compare 是"2458 例全同、0 只在旧、0 只在新"，差的只有 PERF 那一类不进判定的数；
同一个 2458 的平地上每一趟都是同一套用例。

`mise run readings -- compare 20261031T005203Z-fast-j12.txt 20261031T025802Z-fast-j14.txt`：
`counts: a[passed=2458 failed=0 errored=0 skipped=0 unknown=0] -> b[passed=2466 failed=0 errored=0 skipped=0 unknown=0]`，
`value: different (2458 case(s) identical and folded; 0 case(s) only in a; 8 only in b)`。

**只有旧文件里有的：0 条。**

**只有新文件里有的：8 条，逐条归 02：**

- `test_370_the_line_and_the_indicator.TheIndicatorAndTheLine.test_1_the_line_the_name_and_the_expander_share_no_pixel` —— 02（370 第一条：三格矩形互不相交且说的是同一行）
- `test_370_the_line_and_the_indicator.TheIndicatorAndTheLine.test_2_three_presses_on_the_indicator_flip_the_group_three_times` —— 02（370 第二条：连按三次、两个计数器各 3）
- `test_371_the_forged_boxes_go_red.TheForgedReadingGoesRedTest.test_1_the_clean_reading_is_green_on_both_judgements` —— 02（371 的正控）
- `test_371_the_forged_boxes_go_red.TheForgedReadingGoesRedTest.test_2_a_line_drawn_into_the_expanders_cell_is_red` —— 02（371：线挪进符号那一格）
- `test_371_the_forged_boxes_go_red.TheForgedReadingGoesRedTest.test_3_a_name_that_grows_left_onto_the_line_is_red` —— 02（371：文字往左长到线上）
- `test_371_the_forged_boxes_go_red.TheForgedReadingGoesRedTest.test_4_a_line_with_no_pixels_is_red` —— 02（371：线是空的）
- `test_371_the_forged_boxes_go_red.TheForgedReadingGoesRedTest.test_5_a_toggle_count_of_one_is_red_and_names_the_expectation` —— 02（371：`indicator_toggles` 写成 1）
- `test_371_the_forged_boxes_go_red.TheForgedReadingGoesRedTest.test_6_a_press_count_of_one_is_red` —— 02（371：`indicator_presses` 写成 1）

01 一条也没有，这不是漏了：`4ef1d862` 的树里已经有 `tests/test_368_the_outline_holds_every_model.py` 与
`tests/test_369_the_forged_reading_goes_red.py`，01 的实现提交 `92298cca` 就是 `4ef1d862` 的父；顶替的那份读数里
368 三条、369 六条都在（与 02 那一趟逐条同名）。**起点这一侧已经带着 01**，所以 01 的改形 / 改名 / 删在这个对照里对自己不可见——
这个对照只照得出 02。01 的 136 例（190/191/194/204/254/255/263/264/273/277/285/286/355/356/368/369）在今天这份读数里逐条对得上，
总数也是 136。另外，快档第一次那一趟的对照多出一条 `test_148` 的 `status: pass -> fail`，就是上面那条一次性失败，不进两张清单。

### 剩下没被证明的

01 的边界：

1. **树只靠 `parent` 为空判顶级。** `src/gui/structure_view.cpp` 建树那一句是
   `row.parent.empty() ? nullptr : by_identity.value(...)`：一行漏填 `parent` 会悄悄成顶级，不报错、也不进任何读数。
   368/369 盯的是行模型读数（`roots` 与每一行自己的 `parent`），没有一条判据从外面把"漏填 parent"造出来给结构视图看。
2. **跨模型行按名拒绝是森林带来的新行为。** `src/session/app_session_rows.cpp` 里 bone / ik / morph / controller 四种行
   按 `found->identity.model != standing.index` 拒绝并点名两份模型号；模型行自己走 `select_model`（允许站到另一份），
   镜头行回一句"选中里没有相机的位置"，组行只展开。`state.current_model` 与选中那一族照旧只指一份，一位没动。
3. **`i18n/catalog.tsv` 里 `structure.kind.project` 两行（384/385）今天没有读者，也没删。** `structure_view.cpp` 的
   kind 标签 switch 里已经没有 project 这一支；`tests/test_82_i18n_catalog.py` 只判"被问到的 key 都有行"这一向
   （`test_every_asked_key_has_an_english_row`），孤儿行谁也读不到也不会有判据红。删它要动 i18n，不在本批的可动面上。
4. **身份语法没给第一号模型加前缀。** `row_identity_text` 在 `model == 0` 时不加前缀，多份模型同时可见时
   `bone:3` 只指 model 0 那一根；`model:0/bone:3` 这种写法解析得动、归一成 `bone:3`。这份歧义是刻意留的，
   没有判据判它，也没有判据判"归一化不丢信息"。

02 的边界：

5. **`WM_LBUTTONDBLCLK` 那条真平台路判据投不出来。** 370 的三次按下走产品自己的
   `StructureTree::click_the_indicator`，它照 `QGuiApplication::styleHints()` 的 `mouseDoubleClickInterval` /
   `mouseDoubleClickDistance` 把同一个格子上的第二次快按交成 `QEvent::MouseButtonDblClick` 再 `sendEvent`。
   双击那一条路被经过、被数到、被切换；"平台真的把它翻成双击时也就是这样"这一步没有判据证。
6. **不判颜色 / 主题 / 字体 / 列宽。** 370/371 只读 `indicator_rect` / `text_rect` / `selection_rect` / `indent_px` 与两个计数器：
   选中那条线的颜色、底色的深浅一格都不进读数；列宽仍由 `test_211` 判；`text_rect` 的左沿跟着样式的
   `PM_FocusFrameHMargin` 走，换样式这条读数会动（量的是画出来的东西，这是有意的）。
7. **370 只在一台机器的 Windows 11 样式下量过一次。** 换成别的样式，"选中行由样式画"那一层代理可能白挡、那一笔可能画回来，
   那时 370 会红；但"别的样式下也一定是这个形状"没有被证明。

这一批还留着的三件（票面点名）：

8. **`state.current_model` 仍只指一份。** `AppState` 与 `SessionState` 里各一格 `CurrentModel`，大纲摆出全部模型
   不改变选中语义：选中永远是"一份模型上的骨 / ik / 形态 / 控制器"。
9. **折叠状态不持久化。** `StructureView::refresh` 在自己的重建里把"收起过的那些行"按身份放回去（键是行身份），
   但会话、工程文件、读数里都没有它：换一份行模型（身份变了）、换一个进程，就回到全展开。
10. **文档自称与产品事实不符的地方，这一批没有谁去改**（别人的票只读）：01 的 Report 里
    "369 6/9 红"的 9 是这一对判据的例数之和（368 三条 + 369 六条，369 自己是六条全红）；01 的 Report 风险最后一条里
    "本机 fast tier 里 24 failed + 5 errored"是 01 落地提交 `92298cca` 当天的读数
    （`20261030T185224Z-fast-j12.txt`：`failed=24 errored=5 unknown=5`），注入开关那批清完之后今天两格都是 0；
    这两处都还挂在 01 的 Report 上。01、02 两页的 `Status` 仍是 `ready-for-agent`，而两张票都已合入 main。
    02 的 Report 里 `skipped=6` 是那一棵树缺便携产物的样子（这一棵树上 0）。票 03 自己第 1 条把起点说成
    "这一批开工前的 main"，事实不是（见新问题 B）。

### 新问题

- **A：票面点名的起点快档不在了。** `20261030T232342Z-fast-j14.txt` 在这台机器上零命中（整棵仓库按名字找过），
  只能拿同一平地（2458 例、同一套用例）的 `20261031T005203Z-fast-j12.txt` 顶替。若以后还要按这个方式对照，
  收尾要读的那份读数得留着，或者先搬到 `.dsh/` 里再清理 `build/test-results/`。
- **B：起点 `4ef1d862` 不是"这一批开工前的 main"。** 01 的实现提交 `92298cca` 是它的父，`tests/test_368`、`tests/test_369`
  在它的树里已经在。于是"起点快档 ↔ 收尾快档"这个对照里 01 是不可见的（写成数字就是只有旧 = 0 条）；
  01 的足迹要么读它自己票里的读数，要么另找一份真在 01 之前的快档——这台机器上一份都没有。
- **C：`test_148` 把"编译整只没起来"读成 36 条"这个名字编译一个字也没提"。** 那一次红就是这种形状，`reason`
  只点了 `step_frame` 一条，读起来像"门开了一半"。`family_problems` 里没有一条臂专门判"编译器根本没跑起来"
  （`returncode` 非零、输出里一个名字都不提时，应报"这次编译什么都没说"而不是逐个名字报）。产品无关，但下一次
  有人看到同一条红会按"某一扇门开着"去查。
- **D：快档第一次的那条红只在快档出现。** 同一条判据在同一棵树的同一个 exe 上，全量档绿、02 那趟 j12 绿、快档重跑绿；
  `build/test-results/` 从 10 月 24 日到今天没有第二份 `step_frame: this witness does not name it at all`。
  这台机器上 `-j 14` 的编译进程一次性没起来，判据把它记成产品红。

### 验收

- `mise run build`、`mise run portable-build`：绿（`build/mmdm.exe`、`build/portable-build/mmdm.exe` 都在）。
- 三趟整跑：自检档与全量档绿，快档重跑绿；快档第一次那一条红是一次性失败，证据在上一节。
- `mise run lint`：绿（这一票只动了 `.scratch/` 下的 `.md`，lint 扫的是 `src/` 与 `fixtures/specs/`）。
- 产品与既有判据：一个字节没动（`git status` 里只有本目录的三份文本）。
