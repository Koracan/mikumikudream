# 13: 形态行点得中，形态键删得掉

**What to build:** 结构视图里点形态行会选中它（与骨同一套"一组加一个主选中"的语义），属性面板对选中的形态给一格权重；时间视图里形态键能被选中、被 Delete 删掉。删除仍是一次事务。

**Blocked by:** 12

**Status:** resolved

- [x] 结构视图里点一行形态：读数报出选中的是哪个形态，属性面板显示它的当前权重
- [x] 在属性面板里改权重并回车：那一帧多一条形态键（与 12 同一处写回，不是第二份）
- [x] 时间视图里选中一条形态键并按 Delete：那条键消失，撤销栈 +1
- [x] 撤销一次：那条键回来，值与之前逐位相同
- [x] 骨与形态混在一组里时 Delete 只删被选中的键，另一边的键一个字节没动
- [x] 点不存在的形态行、或形态行不在当前模型里：具名拒绝

## 今天的样子

形态行在结构视图里有、但点不中（`src/session/app_session_rows.cpp:48-52`）；`delete_key` 对非骨行拒绝（`app_session_keys.cpp:159-165`）；属性面板只有骨的数值字段（`src/gui/properties_panel.h:35-45`）。三处都是"主动拒绝"，不是没接线。

## 判不了什么

- 形态的类别分组（眼睛、嘴、眉）已经在行模型里，本票不判分组是否好看，只判行点得中。

## Comments

### 做了什么

选中那一格长出一组形态。`GizmoSelection` 多一格 `morphs`（名字即身份，最后一个就是主选中，与 `bones` 同一套语义），一次点击只有一个主语：点形态清掉骨与控制器，点骨/控制器清掉形态（`src/session/gizmo_session.{h,cpp}`）。`select_row` 的 `RowKind::Morph` 那一支不再是拒绝，它把那一行的名字交给这一格（`src/session/app_session_rows.cpp`）。机读状态因此多两格：`selected_morphs`（整组，按点击顺序）与 `selected_morph`（主选中），与 `selected_bones` / `selected_bone_name` 同形；窗口那一侧另有一格 `selected_morph_indices`（`AppState`，不进机读状态），结构视图与时间视图用它把名字翻成行身份，于是选中的形态行在两块视图里都是选中的那一行（`src/gui/structure_view.cpp`、`src/gui/time_view.cpp`）。

属性面板多一格 `mmdm_prop_morph`：主语是主选中的那条形态，数取求值交出来的那一份权重（`AppSession::morph_weight()`，这一帧没算过就答"还没算"、绝不为读它推世界），所以它显示的就是画面读的那个数（`src/gui/properties_panel.{h,cpp}`、`src/session/app_session_edit.cpp`）。`widgets` 那一条读数多三格 `has_morph` / `morph` / `morph_weight`（`src/gui/live_widgets_json.cpp`）。那一格的预览走 `edit_morph` 的 `phase=preview`（握着候选，与 12 同一条手势覆盖），回车走 `phase=commit`：同一个写回缝函数 `apply_morph_edit_request`（= 票 12 回车用的 `motion_set_morph_key`）在一个 `EditGesture` 里写下这一帧的形态键，一条撤销项，候选随之交出去（`src/gui/shell.cpp` 只决定"哪一格走哪条算子"）。

`delete_key` 的形态那一支：形态键的"拿掉一条记录"只有一处实现（`apply_morph_key_restore` 的 `record_present=false` 那一支，撤销一次写入走的就是它），所以删除复用它：`apply_morph_restore_request` 多一个 `an_edit` 开关，为真时这一笔记到撤销栈上（删除是一次编辑），为假时什么都不记（撤销 / 重做自己那一趟）。删掉之后空掉的那条轨道一起拿掉，于是动作回到写这条键之前的那一份（`src/session/edit_seam.{h,cpp}`、`src/session/app_session_keys.cpp`）。

面与声明：`edit_morph` 多一格 `phase`（`preview` 是缺省，`commit` 落笔），`properties_field` 的 `component` 取值多一个 `morph`，两条都在声明表里（`src/session/session_decls.cpp`、`src/gui/interface_input_operators.cpp`）；能力表那两行改说形态（`src/gui/capability_table.cpp`）；i18n 目录多一格 `prop.component.morph`。

### 判据在哪

`tests/test_264_the_morph_rows_can_be_selected_and_their_keys_deleted.py`（7 例，两个窗口进程：一条完整串 + 一条只跑反证）。样机 `assets/fixtures/single-leg-ik.pmx` 自带的那一条顶点型形态（名字从资产读），动作 `single-leg-ik.vmd` 一个形态键都没有，所以打开时面板那一格是 0。

1. 一格（点形态行）→ `test_a_morph_row_is_selected_and_the_panel_gives_it_a_weight`：`selected_morph` / `selected_morphs` 点名那条形态，`selected_bone=-1`；结构视图读数把 `morph:0` 报成当前行、会话选中的那一行与主选中那一行；面板那一格是 0。接着点模型行，形态那一格又空掉（同一套语义）。
2. 二格（面板改权重并按回车）→ `test_typing_holds_the_candidate_and_the_return_writes_one_morph_key`：打字期间 `candidate_morphs=1`、撤销栈两格不动、形态行还是空的、编辑数据摘要一个字节没变而画面摘要变了；回车之后形态行多出那一帧、游标与深度各 +1、候选交出去、画面摘要等于打字时那一份、编辑数据摘要变了；烘焙产物里那一条形态键的名字 / 帧 / 权重与面板写下的数逐字段相同（同一条写回缝，不是第二份）。
3. 三/四格（时间视图选中形态键按 Delete，撤销一次）→ `test_the_delete_takes_the_key_and_the_undo_brings_it_back_bit_for_bit`：`select_key` 把 `morph:0` 的那一帧选上；Delete 之后那条键消失、游标 +1、面板那一格回到 0、编辑数据摘要与画面摘要都回到打开时那一份；撤销一次那条键回来、游标回到删除之前、面板那一格回到 1、两份摘要逐位回到删除之前；再导出一次的形态键记录与删除之前那一份逐字段相同，两份产物逐字节相同。
4. 五格（骨与形态同一帧都有键）→ `test_the_group_that_holds_both_kinds_loses_only_the_selected_key`：删骨那一支，形态那一支的 `key_frames` 一个字节没动；撤销一次两支都在；删形态那一支，骨那一支一个字节没动；再撤销两支都在，游标回到原处。
5. 六格（具名拒绝 + 正控）→ `test_a_morph_row_that_is_not_there_or_not_in_this_model_is_refused_by_name`：`morph:9` 被拒且答案点名它；两模型工程里 `model:1/morph:0` 被拒且点名它，选中格没被它改动；同一个 `morph:0` 在当前模型里照样点得中（正控）。
6. 反证一（产品级）→ `test_a_write_that_bypasses_the_seam_is_named`：`$MMDM_EDIT_BYPASS=direct-write` 之上回车，答案点名 bypassed 而 `ok=0`，撤销栈一格不涨，键是那次直接写落下的。
7. 反证二（读数）→ `test_the_two_edit_digests_cannot_be_swapped_for_one_another`：删除前后两份编辑数据摘要本来就不同；把它们当作彼此的期望值喂进同一台判据必须红。

顺带削了 `tests/test_191_the_structure_view_selects_only.py` 的那一条"形态行被拒"（它现在是选中，由 test_264 判），并在 `tests/window_ledger.py` 里给本模块记两个窗口的预算与理由。

### 先红后绿

三份原始输出都是真跑，都是整份模块。

一、红（产品今天的样子：`select_row` 的形态行照旧拒绝、`delete_key` 对非骨行照旧拒绝，重编，跑模块，跑完还原）：

    $ mise run build && mise run test --no-build --pattern test_264_the_morph_rows_can_be_selected_and_their_keys_deleted -j 3
    [RESULT] passed 0, failed 7, errored 0, skipped 0, unknown 0
    [FAIL] ...test_a_morph_row_is_selected_and_the_panel_gives_it_a_weight: AssertionError: False is not True :
      ContextRefusedError: [FAIL] select_row: the row 'morph:0' is a morph row and the session's selection holds a
      bone or the model: a morph is neither, so there is nothing to put the selection on and it is unchanged
    [FAIL] ...test_typing_holds_the_candidate_and_the_return_writes_one_morph_key: AssertionError: 0 != 1 : typing
      into the panel's morph field held no candidate weight: {'candidate_morphs': 0, ... 'selected_morph': '', ...}
    [FAIL] ...test_the_delete_takes_the_key_and_the_undo_brings_it_back_bit_for_bit: AssertionError: False is not
      True : ContextRefusedError: [FAIL] time cell (row 'morph:0', frame 0): the live time view draws NO diamond
      there (it draws 13 diamond(s) on 18 row(s))
    [FAIL] ...test_the_group_that_holds_both_kinds_loses_only_the_selected_key: AssertionError: False is not True :
      ContextRefusedError: [FAIL] delete_key: refusing: the selected key is on the row 'morph:0', and this layer has
      two key writers only ...
    [FAIL] ...test_two_edit_digests...: AssertionError: 'e2d239f1...' == 'e2d239f1...' : the two readings this arm
      compares are the same digest (e2d239f1...): it judges nothing
    counts: cases=7 passed=0 failed=7 errored=0 skipped=0 unknown=0 => not green

  - 判什么：点一行形态会把它选中、面板给出它的权重。期望 `selected_morph` 是那条形态；实际是拒绝（今天的样子）。
  - 判什么：面板里打字握着候选。期望 `candidate_morphs=1`；实际选中格是空的，候选一格都没有。
  - 判什么：形态行的那一帧有菱形、点得中、删得掉。期望时间视图在那个格子上画出菱形；实际它一个键都没有。
  - 判什么：删掉骨那一支不动形态那一支。期望形态键还在；实际删除进门就被拒（非骨行）。
  - 判什么：反证那一台判据的前提（两份摘要必须不同）。实际两份相同，于是它拒绝在空转上给绿。

二、红（产品级反证：让属性面板那一格的回车**不经过写回缝**，直接落进 motion 且不记账，重编，跑模块，跑完还原）：

    $ mise run build && mise run test --no-build --pattern test_264_the_morph_rows_can_be_selected_and_their_keys_deleted -j 3
    [RESULT] passed 4, failed 3, errored 0, skipped 0, unknown 0
    [FAIL] ...test_a_write_that_bypasses_the_seam_is_named: AssertionError: True is not False : a write that bypassed
      the seam answered ok=1: {'ok': True, 'said': "[OK] key morph weight ('テスト押上' = 1) written directly
      (injected); nothing went through the write-back seam"}
    [FAIL] ...test_typing_holds_the_candidate_and_the_return_writes_one_morph_key: AssertionError: 0 != 1 : one
      Return is one edit: the undo cursor moved 0 -> 0
    [FAIL] ...test_the_delete_takes_the_key_and_the_undo_brings_it_back_bit_for_bit: AssertionError: 1.0 != 0.0 :
      after the Delete this frame reads weight 0 and the panel has to show that number ({'has_morph': True,
      'morph': 'テスト押上', 'weight': 1})
    counts: cases=7 passed=4 failed=3 errored=0 skipped=0 unknown=0 => not green

  - 判什么：这一笔形态写是经写回缝落下的。期望绕开写回缝时答案点名 bypassed 而 `ok=0`；实际 `ok=1`、一个字都没提缝。
  - 判什么：一次回车一条撤销项。期望游标 +1；实际一次都没记。

三、绿（还原之后 `mise run build`）：

    $ mise run test --no-build --pattern test_264_the_morph_rows_can_be_selected_and_their_keys_deleted -j 3
    counts: cases=7 passed=7 failed=0 errored=0 skipped=0 unknown=0 => green

    相邻面（撤销 / 关键帧 / 工程 / 导出 / 写回）：
    $ mise run test --no-build --pattern 'test_17_undo*|test_18_keyframing*|test_20_project_file*|test_63_export*|test_33_write_back*|test_190*|test_121*|test_124*|test_127*|test_132*' -j 3
    counts: cases=87 passed=87 failed=0 errored=0 skipped=0 unknown=0 => green
    相邻面（结构视图 / 属性面板 / 时间视图 / 选中 / 状态格 / API / 能力表 / i18n / 行模型）：
    $ mise run test --no-build --pattern 'test_191*|test_194*|test_197*|test_202*|test_203*|test_204*|test_249*|test_250*|test_251*|test_252*|test_254*|test_257*|test_262*|test_123_session_state_shape|test_61*|test_64*|test_82_i18n_catalog|test_84_api_json|test_180*|test_182*' -j 3
    counts: cases=177 passed=177 failed=0 errored=0 skipped=0 unknown=0 => green
    `mise run lint` 静默放行。

    动了测试机器那一半（`tests/window_ledger.py` 多一个预算条目），所以另跑自检档：

    $ mise run test --no-build --tier self-test -j 3
    counts: cases=393 passed=392 failed=1 errored=0 skipped=0 unknown=0 => not green
    [FAIL] ...test_159_the_source_tree_is_formatted...test_the_committed_src_tree_is_formatted_and_reports_its_surface:
      [T159] 1 of 371 committed C/C++ files under src/ in HEAD 41e5cc08 would be reformatted: a commit that
      bypassed the pre-commit hook carried them in
      src/session/timeline_gesture.cpp:19:36: error: code should be clang-formatted [-Wclang-format-violations]

  这一条是基线就有的（`src/session/timeline_gesture.cpp` 不属于本票，HEAD 41e5cc08 上就那样），本票没有碰它，
  也没有为了让它绿去改别人的文件。第一次跑自检档时另有一条属于本票的红（新模块里一处裸 `hashlib.sha256`，
  `test_sha256_guard_runs_in_self_test` 点名 `UNREG tests/test_264_...py 1 hit(s)`）：改成走 `tools/hashing.py`
  那唯一一处实现之后转绿。

### 判不了什么（补）

- 骨与形态不能同时被选中成一组：一次点击只有一个主语（与控制器那一格同形），所以"混在一组"判的是"同一个动作里两支都有这一帧的键"。
- 形态键删除时答案里的写算子名是 `motion_restore_morph_record`（形态键的"拿掉一条记录"与撤销共用一处实现，区别只在它把这一笔记到撤销栈上）；判据不判那个名字，只判键消失、撤销 +1、撤销之后记录逐位回来。
- 面板那一格只覆盖主选中的那一条形态；整份形态表的滑块是 14 的那一格读数与面板的消费者，不在本票。

### 全量档收尾抓到的一条（本票引入的 GUI 回归，已修）

主检出 9d5534fd 跑 `--tier full` 时 `test_212_the_divider_between_the_viewport_and_the_time_view` 红了一条：

    [FAIL] ...TheSameOperatorDrivesTheLeftPanelTest.test_the_console_dock_takes_the_pixels_it_is_given:
      - 'not get the pixels it was asked for'] : divider(panel='console', pixels=180) reports pane_pixels=163:
      that panel did not get the pixels it was asked for

这是本票给属性面板加那一格（`mmdm_prop_morph`）带来的：那一格面板的 widget 原本就是面板本体，它这一格的最小高度
= 里头每一格的高度之和；`QMainWindowLayout` 为了同时满足右侧那一格（整个窗口高度方向）的最小高度，把底下那一条
控制台的高度的上界压掉了面板长高的那一段。量到的数：控制台自己报的 `maximum` 是 546，可请求 164 / 170 / 180 /
200 / 240 全都只拿到 163（`divider` 答案 ok=1、`pane_pixels=163`），也就是控制台的像素由"属性面板有几格数"决定。
把这一格的最小高度临时压到 1（诊断注入）之后同一个请求立刻拿到 180、200、240 —— 约束是面板的最小高度，不是判据
那个数。**所以这是产品缺陷（一格面板的内容长度决定另一格面板的像素），不是判据的口径过期：`180` 不改。**

修的是产品：属性面板的停靠格现在装一个 `QScrollArea`（`widgetResizable`，最小宽度仍取面板自己的 320），面板的内容
比这一格高时由它自己滚动，于是这一格的最小高度是滚动区的最小高度、与里头有几格数无关。顺带按概念拆了两处：
停靠区与它那三格回调（预览 / 落笔 / 取消）搬进 `src/gui/properties_dock.cpp`（`MainWindow::build_the_properties_dock`），
"一个数进参数表的那串文本"搬到 `src/gui/parameter_text.{h,cpp}`（一处实现，窗口与面板那两处读同一份）—— 加滚动区之后
`shell.cpp` 一度是 1508 行（上限 1500），现在是 1434 行。

红转绿的原始输出（同一条命令，同一个样机）：

    $ mise run test --no-build --pattern 'test_212_*' -j 2
    （注入：停靠格直接装面板本体，不套滚动区）
    [RESULT] passed 15, failed 1, errored 0, skipped 0, unknown 0
    [FAIL] ...test_the_console_dock_takes_the_pixels_it_is_given: divider(panel='console', pixels=180) reports
      pane_pixels=163: that panel did not get the pixels it was asked for
    counts: cases=16 passed=15 failed=1 errored=0 skipped=0 unknown=0 => not green

    $ mise run test --no-build --pattern 'test_212_*' -j 2
    （还原之后）
    [RESULT] passed 16, failed 0, errored 0, skipped 0, unknown 0
    counts: cases=16 passed=16 failed=0 errored=0 skipped=0 unknown=0 => green

    $ mise run test --no-build --pattern 'test_212_*|test_211_*|test_213_*|test_214_*|test_264_*' -j 3
    counts: cases=70 passed=70 failed=0 errored=0 skipped=0 unknown=0 => green
    面板那一族（属性面板 / 结构视图 / i18n / 焦点 / 行模型 / 状态格 / API）：
    $ mise run test --no-build --pattern 'test_197_*|test_61_*|test_64_*|test_82_*|test_252_*|test_249_*|test_251_*|test_184_*|test_186_*|test_254_*|test_257_*|test_204_*|test_191_*|test_123_session_state_shape|test_180_*|test_182_*|test_84_api_json' -j 3
    counts: cases=129 passed=129 failed=0 errored=0 skipped=0 unknown=0 => green

这一条判不了什么：面板内容比这一格高时滚不滚、滚到哪儿，没有读数看着（判的是"控制台拿到它要的那些像素"与面板自己
那几格读数）。这一条判据的射程是"面板长高一次不少于 17 像素"之内（它请求 180，多出来的每一格都会把上界压下去）；
更小的挤压它看不见，也不该由它管。

### 越界与跨票

- `src/gui/shell.cpp` 现在 1434 行：本票的修复把属性面板的装配搬进了 `src/gui/properties_dock.cpp`（那是本票自己动出来的
  一处，已过 1500 上限一次，所以按概念拆开了）。
- 机读出口的 schema 号仍是这一批的 `mmdm.api/16`（票 12 加了格也没动它）：本票只加格与一个可选参数，读 `/16` 的人按名字读那几格，不会读错。
- 动了测试机器那一半（`tests/window_ledger.py` 多一个预算条目），所以另跑了自检档；自检档剩下的一条红是基线的
  `src/session/timeline_gesture.cpp` 格式问题（不在本票的改动里，见上）。
