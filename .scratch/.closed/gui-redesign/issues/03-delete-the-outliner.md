# 03: 删大纲

**What to build:** 旧大纲面板整个退役，结构视图占据它的位置。大纲的部件名、词条、窗口契约行、按行选中的那条入口一并消失，不保留别名；探针与脚本改用结构视图那条按身份选中的入口。删完之后没有任何能力因此丢失：从列表按身份选中骨与模型仍然做得到。

**Blocked by:** 02 结构视图与行模型

**Status:** done（实现 commit `bf5f59b5`）

- [x] 大纲面板与其部件名从窗口契约里消失，左侧只剩结构视图
- [x] 旧的按行选中入口被删除，没有别名；脚本与探针改用结构视图那条
- [x] 指向大纲的词条、契约行、读数与用例一并迁移或删除，快速档全绿
- [x] 从列表选中骨与模型这条能力仍在（按身份寻址，不依赖像素）

## Comments

验收要点（逐条对着上面四个框）：

1. 窗口契约：`mmdm_gui.exe --smoke-test` 的键控件表 15/15（删之前 17 条），逐行点名
   `mmdm_dock_structure` 与 `mmdm_structure_tree`（visible=1 size=250x742）；`mmdm_dock_outliner` /
   `mmdm_outliner_tree` 一行都不剩。`grep -rn 'outliner\|大纲' src/ i18n/ tests/ tools/` 为空。
2. 入口：`--api-json` 的算子表里没有 `outline_row`，`structure_row` 在；那个名字与它的实现（含它的
   读数与用例）整段删掉，不留别名。探针那一行 `[OUTLINE]`（按行号报 selected_row / row_bone）换成
   `[STRUCTURE]`（按身份报 selected_identity / session_identity / selection_matches），t61 / t64 / t184 /
   t186 改读它。
3. 快档：`20261024T082603Z-fast-j8` —— cases=1463 passed=1463 failed=0 errored=0 skipped=0 unknown=0 =>
   green（160.6s，perf=0）。收工那一次在同一棵树上不带 `--pattern` 重跑，读数见回报。
4. 能力仍在（两条，都不看像素）：`structure_row(row='bone:2')` 落到 selected_bone=2，
   `structure_row(row='model:0')` 落到 selected_bone=-1（模型本身）；两次答案的 `landed=select_row`，
   探针 `[STRUCTURE]` 那一行 `selected_identity == session_identity == 被点的那一行`、`selection_matches=1`。
   判据在 t61 的 `StructureViewTest`（bone:2 / bone:0 / model:0 三行 + 真角色 206 骨的 bone:6）与 t184 的
   `test_the_click_lands_on_the_row_that_really_is_there`（model:0 / bone:2 / bone:3）。

一并迁掉的那些读者：`i18n/catalog.tsv` 里 dock.outliner / outliner.column.* / outliner.row.* 十条删除，
`action_tip.view_panels` 与三条 readme walkthrough 改成结构视图；`live_widgets_json` 的 `outline` 块、
控制端口 `widgets` 的 `outline` 字段声明、`window_i18n_report` 的 dock 标题与 `outliner_kind`（改成
`structure_kind`，读 mmdm_structure_tree）；`app_session_edit.cpp` 六处产品话术里"点大纲那一行 / 第 0
行是大纲的模型行"改成按身份的结构视图；`$MMDM_WINDOW_PANE_STEP` 那条注入把分隔条从大纲 dock 换到结构视图
dock。纯重排（两个面板宽度常量的改名）单独一条 commit：`2efa2751`。

判不了的 / 没动的：

- `Phase::OutlineAndLiveRange`（端口 `phases` 那一格叫 `outline_and_live_range`）没改名：那一格今天仍由
  真正的 live-range 重算（`TimelineSession::true_max_key_frame`）记时，名字属于端口协议，改名字要换
  `mmdm.control` 的号，不是这一票。只把它在 `control_port_declaration` 里的说明从"大纲树重建 + live
  range"收成"live range"。
- 两处 ADR 里的字样没动：ADR-0007 的补记列的是当时还没有算子名的窗口动作（"点大纲那一行"），ADR-0049 的
  是一份实测记录（"cc-c 的 outliner.cpp.obj"）。ADR 是记录不是承诺，改写它等于篡改当时的事实；要清掉这两行，
  先得定"ADR 允许被追溯改写"。
- `widgets` 那条读数不再有左面板那一族（同一件事已经由 `structure_view` 这条算子答），于是 test_185 的
  "控件那一侧 vs 状态那一侧"少了 `outline.rows` 那一格，反证改点名 `timeline.frame`
  （`$MMDM_WINDOW_SYNC_HALF=off` 那一臂仍然红，而且点名它）。
