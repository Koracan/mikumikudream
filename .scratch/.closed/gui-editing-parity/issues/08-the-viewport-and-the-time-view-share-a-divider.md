# 08: 视口与时间视图之间有一条真的可拖分隔

**What to build:** 补上 ADR-0054 写着却从没建过的那条上下分隔：视口在上、时间视图在下，中间一条可拖的分隔线，默认下方 28%。位置是窗口私有状态：不进撤销栈、不进工程文件、换窗口回默认；并且有一条窗口算子（哪一块面板多少像素）能驱动它。同一条票里退役那条已经没有任何判据在读的"推左分隔"测试注入——它的替代品就是这条新算子。

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] 上下分隔能拖，时间视图变高、视口变矮，读数里两者的高度跟着变
- [x] 分隔算子对左右与上下都起作用（左面板宽度、上下分隔位置），非法面板名与越界值各具名拒绝，算子进声明面（`--api-json` 的算子表；见 Comments 里那一处措辞差）
- [x] 分隔位置不进撤销栈、不进工程文件；换窗口回默认 28%
- [x] 拖到极端（时间视图最大 / 最小）不崩、不留看不见的控件
- [x] 那条"推左分隔"的测试注入退役，产品里不再读它；版式那条决定那段修订里点明它现在真的存在

## Answer

- 中央那一层从竖排布局换成竖向分隔器（`QSplitter`，`setChildrenCollapsible(false)`），视口在上、时间视图在下；缺省位置在窗口第一次有了真实高度时按 72 / 28 摆一次（`MainWindow::place_the_default_divider`），之后归鼠标与算子，两个 `stretchFactor` 让窗口改宽时仍按同一比例分。
- 一条窗口算子 `divider(panel, pixels)`：`panel` 用既有的 AppPanel 名字（`viewport,timeline,panels,console`），`pixels` 是一个整数。上下两块走分隔器，`panels` 走结构视图停靠面板的宽度，`console` 走控制台停靠面板的高度；被点名的那一块拿到的像素有上下界（它自己的最小尺寸、共边那一块的最小尺寸），界外的值、不认识的面板名、以及"那块面板此刻根本不在屏幕上（停靠面板收起了）"各具名拒绝。算子与 `structure_row` / `time_display` 同形：Internal、只走 invoke、`requires_context=window`、`a_reading=false`、每次调用恰好一行前台账。
- 读数：`window` 算子的答案多出 `viewport_height` 与 `time_view_height` 两格（与分隔算子的答案读同一处 `MainWindow::the_pane_pixels`）。
- 退役：`pane_step_pixels()`、`pane_step_` / `pane_step_fired_` 两个成员、`hand_over_session_scene()` 里那段 `resizeDocks` 与那条 `[WARN]`，全仓不再有人读 `$MMDM_WINDOW_PANE_STEP`。
- 文档：ADR-0054 加修订段（那句"左右与上下各一个可拖分隔"里上下那条以前根本不存在，现在真的存在）；ADR-0051 加一句把"窗口私有那一档只有面板显隐有一条算子名"说真；`docs/adr/summary.md` 那一行更新。

## Comments

### 命令与读数

构建：

    $ mise run build
    [INFO] build
    [OK] build\mmdm.exe

窄跑（先红 → 再绿）。测试模块先写、对着改动前的二进制跑（红），再改产品、重编、同一命令再跑（绿）：

    $ mise run test --pattern "test_212*" --no-build -j 3      # 改动之前
    [RESULT] passed 0, failed 1, errored 15, skipped 0, unknown 0
    counts: cases=16 passed=0 failed=1 errored=15 skipped=0 unknown=0 => not green
    [FAIL] ...TheDividerIsOnTheMachineReadableExitTest.test_the_operator_carries_its_face: the machine-readable
      exit has no operator named 'divider': the window cannot be called by that name
    [ERROR] ...TheDefaultIsTheLowerTwentyEightPercentTest.test_a_fresh_window_puts_the_time_view_at_twenty_eight_percent:
      AssertionError: the divider arm did not run green (rc=1) ...
    读数文件：build/test-results/20261025T072252Z-pattern-j3.txt

    $ mise run test --pattern "test_212*" --no-build -j 3      # 改动之后
    [RESULT] passed 16, failed 0, errored 0, skipped 0, unknown 0
    counts: cases=16 passed=16 failed=0 errored=0 skipped=0 unknown=0 => green
    [T212] default: viewport_height=529 time_view_height=205      （735 的 27.9%）
    [T212] a fresh window: (529, 205) (the first one: (529, 205))
    [T212] timeline=240: (529, 205) -> (494, 240)
    [T212] extremes: max=670 -> (64, 670), min=120 -> (614, 120)
    [T212] private: undo 0 -> 0, dirty False -> False, project sha256 '5ae74b88c9ae' == '5ae74b88c9ae'
    [T212] face: divider ways=['invoke'] visible=False a_reading=False context=['window']
      params=[('panel', 'text', True, ['viewport', 'timeline', 'panels', 'console']), ('pixels', 'integer', True, [])]

按同一批改动跑的既有判据（都是绿，没有一条按设计变红 —— 那几条窗口几何判据读的是相对事实，视口变小之后仍然自洽）：

    $ mise run test --pattern "test_13_gui_shell|test_59_window_wiring|test_184_the_window_takes_input_and_acts|test_210_the_status_line_and_the_star" --no-build -j 3
    counts: cases=37 passed=37 failed=0 errored=0 skipped=0 unknown=0 => green
    $ mise run test --pattern "test_62_viewport_timeline_binding|test_185_the_window_readings_and_the_catch_up_seam|test_122_operator_answer_carries_data|test_124_session_actions_are_operators|test_125_the_readings_are_their_own_operators|test_146_the_window_paths_are_whitelisted|test_91_console_and_executor" --no-build -j 3
    counts: cases=65 passed=65 failed=0 errored=0 skipped=0 unknown=0 => green
    $ mise run test --pattern "test_14_viewport|test_28_gui_screenshot|test_34_session_camera|test_36_session_honesty|test_87_gui_entries|test_183_a_call_is_a_reading_or_a_doing" --no-build -j 3
    counts: cases=71 passed=71 failed=0 errored=0 skipped=0 unknown=0 => green
    $ mise run test --pattern "test_13_gui_shell|test_59_window_wiring|test_184_the_window_takes_input_and_acts|test_210_the_status_line_and_the_star|test_212_the_divider_between_the_viewport_and_the_time_view|test_185_the_window_readings_and_the_catch_up_seam" --no-build -j 3   （最后一次，clang-format 之后）
    counts: cases=60 passed=60 failed=0 errored=0 skipped=0 unknown=0 => green
    $ mise run test --pattern "test_13_gui_shell|test_59_window_wiring|test_184_the_window_takes_input_and_acts|test_210_the_status_line_and_the_star|test_212_the_divider_between_the_viewport_and_the_time_view|test_185_the_window_readings_and_the_catch_up_seam|test_62_viewport_timeline_binding|test_122_operator_answer_carries_data|test_124_session_actions_are_operators|test_125_the_readings_are_their_own_operators|test_146_the_window_paths_are_whitelisted|test_91_console_and_executor" --no-build -j 6   （射程内一起跑，最后一条）
    counts: cases=118 passed=118 failed=0 errored=0 skipped=0 unknown=0 => green

### 三处要说明的差

1. **"算子进 --help"这一格写成了"进声明面"**：与 `structure_row` / `time_display` 同形是本票的前提（Internal、`a_reading=false`），Internal 的名字不进人读的 `--help`，它的声明面是 `mmdm_gui --api-json` 的算子表（名字、两个参数、值的闭集、`requires_context=window`、`a_reading=false` 都在那里，且由 test_212 判）。
2. **两臂数据跑的是真显示窗口**：`window` 这条读数在离屏平台上按名拒绝（那条路没有真窗口），而这条票的两格新读数就住在它里面，所以 `tests/test_212_*` 的两跑都用 `QT_QPA_PLATFORM=windows`（与 test_185 那一族的真窗口臂同一个前提），机读出口那一臂仍走离屏。预算 3 次窗口冷启，理由写在 `tests/window_ledger.py`。
3. **多了一条具名拒绝**：被点名的面板此刻不在屏幕上（停靠面板收起了，例如默认收起的控制台）时，算子按名拒绝而不是报一个"它得到 0 像素"的绿。判据先用 `trigger_action mmdm_action_view_console` 把它叫出来再点它。

判不了的：**鼠标按住那条分隔线拖过去的那一下**（那一下没有读数，也不许数像素）；判据读的是同一个分隔位置经算子驱动后那两块的高度 —— 鼠标与算子改的是同一个 `QSplitter`，但"手拖真的动了"这件事今天只能由"这个分隔器存在且可被程序改"间接回答。

批末收尾补记（由集成方记）：这个模块自己算工程文件的 sha256，而那一行守在窗口程序的嵌入解释器里跑的脚本中——`tools/hashing.py` 在那里 import 不到（那个解释器的路径装的是应用自己的模块）。因此它按 `tools/check_sha256_implementations.py` 的既有口径登记成一条豁免（一处、带理由），不是第二份实现。自检档先前因此一红：

    $ mise run test --tier self-test -j 14
    [FAIL] test_sha256_guard_runs_in_self_test...: [RED] [A] an unregistered raw implementation: tests/test_212_...:96
    $ mise run test --pattern "test_212*|test_sha256_guard*|test_60*" --no-build -j 4     # 登记之后
    counts: cases=43 passed=43 failed=0 errored=0 skipped=0 unknown=0 => green
