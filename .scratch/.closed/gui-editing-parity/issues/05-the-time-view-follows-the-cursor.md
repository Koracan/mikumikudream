# 05: 时间视图跟着游标走，并给两条滚动条

**What to build:** 时间视图不再需要人靠键盘修饰键去摸。游标列在可视范围内时一个字节都不动；跑出去才翻页，把游标停在靠左约四分之一处；手动滚开之后它就待在原处，直到游标下一次跑出去。格子下面一条真的横向滚动条（覆盖整条时间轴，位置反映"停在整段的哪里"），另一条纵向滚动条；纵向的行滚动夹紧改成"最后一页停在底部"，不再允许滚到最后一根骨、下面留一片空白。缩放与 Ctrl / Shift + 滚轮照旧。

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] 走到游标跑出可视范围的帧：横滚跟着翻页，游标列落在可视范围内
- [x] 游标在可视范围内时，手动滚开之后不再自己走回
- [x] 横向滚动条能拖、能点槽，读数里的横滚帧跟着变；它同时说得出现在停在整条时间轴的哪一段
- [x] 纵向滚动条能拖；滚到底时最后一页停在底部，下面不再出现空白
- [x] 缩放、Ctrl / Shift + 滚轮的行为与今天一致
- [x] 换会话之后横滚与纵滚回默认，跟随规则照旧
- [x] 这两条滚动条的位置与跟随都不进撤销栈、不进工程文件

## Comments

### 做了什么

- `src/gui/time_view.{h,cpp}`：格子两侧各一条真的 `QScrollBar`（`mmdm_time_view_hscroll` / `mmdm_time_view_vscroll`），
  横向那条的起止即会话的时间轴（`start_frame` / `end_frame`）、一页 = 当前屏上的列数、位置 = `scroll_frame`；
  纵向那条 `[0, 最后一页]`、一页 = 屏上的行数、位置 = `scroll_row`。两条各自 `valueChanged` 回到 `set_display`，
  与算子那一侧是同一条路（`syncing_scrollbars_` 挡住回环）。
- 跟随：`follow_the_cursor()` 只在游标**真的换了一帧**时判一次（`last_followed_frame_`），在可视列内就原样不动，
  跑出去才把 `scroll_frame` 翻到 `cursor - 列数/4`（夹在时间轴内）。挂在 `apply_frame` / `show_frame` / `tick` 三处。
- 纵向夹紧：`last_scroll_row()` = `max(0, 可见行数 - 屏上行数)`，`clamp_scroll_row` 与纵向滚动条共用它。
  `set_display` 里行过滤挪到行夹紧**之前**（过滤换掉的是可见行的集合，"最后一页"要按换完之后的集合算）。
- 读数：`time_view` 那条答案多出 `hscroll` / `vscroll` 两个对象（`minimum` / `maximum` / `page_step` / `value`），
  四格直接读控件自己；"停在时间轴哪一段"由既有的 `scroll_frame` + `columns_on_screen` + `start_frame` /
  `end_frame` 说清，没有另立一格。
- 缩放与 Ctrl / Shift + 滚轮那一段一个字节没动。

### 没有判到的一处（换形次序第 4 步，写清而不是假装）

"滚动条能拖、能点槽"这一句判不了：窗口这一族的缝里没有"把一次指针事件交给某条滚动条"的口子，新增一条就是
隐藏开关。今天判到的是它的产品面：这两条真是面板里的 `QScrollBar`（`children` 读数点名类名）、它的四个数
就是时间轴 / 一页 / 当前位置，而且驱动那一格（`time_display`）之后控件里的数跟着变。要真判拖动，得先有一条
"把指针事件交给具名控件"的产品面。

### 跑过的命令与读数

`mise run build` 绿。

先红（既有判据按新期望）：
```
mise run test --pattern 'test_194*' --no-build -j 4
[RESULT] passed 18, failed 1 ...
[FAIL] test_194_the_time_view.TheKeyUnderTheDiamondTest.test_one_undo_puts_that_key_back_and_nothing_else_changes:
  + ('model:0', 30)] : one undo did not put back exactly the keys the delete removed
```
改的是那一条的**形状**而不是期望：它原来比两份读数**各自看得见的**菱形，而跟随现在会让两份读数露出不同的窗口。
就地改成"两份共同看得见的那一段帧上比一遍 + 两份的 `cells_total` 比一遍"，判的还是"一次撤销原样放回"。

再红（新判据自己先红一次，证明它们撞得响）：
```
# 注入一：clamp_scroll_row 退回 total-1（票要删掉的那个行为）
[RESULT] passed 28, failed 1
[FAIL] ...test_the_vertical_scrollbar_stops_with_the_last_page_at_the_bottom: AssertionError: 23 != 20 :
  scrolled all the way down the grid stops at row 23 of 24 with 4 row(s) on screen: the last page is not at the
  bottom (that leaves -3 blank row(s) below)
# 注入二：follow_the_cursor 整个短路成 return
[RESULT] passed 26, failed 3
[FAIL] ...test_the_cursor_that_runs_out_of_view_turns_the_page_and_lands_inside_it: AssertionError: 22 not less
  than 21 : the cursor stands on frame 22 while the visible columns are [0..21): the page did not bring it into view
[FAIL] ...test_a_manual_scroll_away_stays_put_while_the_cursor_is_in_view: AssertionError: 22 not less than 22 :
  the manual scroll pushed the cursor out of view, so this arm judges no follow
[FAIL] ...test_the_horizontal_scrollbar_follows_the_frame_it_is_driven_to: AssertionError: 0 == 0 : the page
  never turned, so this reading judges no scrollbar
```
两次注入都已还原（`grep -c INJECTION src/gui/time_view.cpp` = 0）。

转绿：
```
mise run test --pattern 'test_194*' --no-build -j 4
[RESULT] passed 29, failed 0, errored 0, skipped 0, unknown 0
mise run test --pattern 'test_184*|test_185*|test_198*' --no-build -j 4
[RESULT] passed 29, failed 0, errored 0, skipped 0, unknown 0
mise run test --pattern 'test_59_*|test_197*|test_199*|test_195*' --no-build -j 4
[RESULT] passed 36, failed 0, errored 0, skipped 0, unknown 0
mise run test --pattern 'test_61_the_structure*|test_65_*|test_184*|test_185*' --no-build -j 4
[RESULT] passed 41, failed 0, errored 0, skipped 0, unknown 0
mise run test --pattern 'test_192*|test_189*|test_190*|test_48*' --no-build -j 4
[RESULT] passed 29, failed 0, errored 0, skipped 0, unknown 0
```

`tests/test_194_the_time_view.py` 扩在**同一扇窗口**里（窗口启动数仍是 1，`tests/window_ledger.py` 那条预算的
理由跟着补了一句），新增两条用例族：`TheTimeViewFollowsTheCursorTest`、`TheTwoScrollbarsTest`。判据的期望值全部
来自产品自报的读数（时间视图读数、会话状态、面板的 children 列表），不读 `src/`。工程文件那一条沿用既有的
字节比较（它自带"一次真编辑会换字节"的那一半，所以不是永远绿）。
