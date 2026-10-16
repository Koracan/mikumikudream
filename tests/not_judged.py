#!/usr/bin/env python3
"""逐用例的「这一次判不了」：这条信号的**一个家**（票 14 第二笔）。

它住在这一份里、不住 runner 里，是因为这条信号有**两个说话人**：

  * **判据**（`tests/` 里那些用例）**抛**它：「这一趟的前提不可信，这一格我没有结论」；
  * **机器那半**（`run_all_collect` 的 `TimedTextResult`）**接住**它，把那一格记成
    `[CASE] … status=unknown reason=…`，整跑于是落到码表上的「没产出判定」（runner 3 / 入口 7）。

箭头只有这一个方向：判据 → **这一份** ← 机器那半。**判据不许 import 机器那半** —— runner 的代码
不进产品判据的 import 闭包，所以这条信号不许住在 `run_all_*.py` 里；机器那半要接住它时从这一份
import（方向是这一边）。

`NotJudged` 的**唯一**用途是「这一趟的读数 / 证据不可信」。它**不许**用来表达「产品看起来不对、
而我不确定」：那正是判据该红的地方（红是要人看的东西），一个能把红吃掉的出口会把这一族变成永远
不会红。判据说不出「这一次判不了」是一处口径缺件（这条信号就是补它）；判据滥用它是另一处 ——
两侧的反证分别在 tests/test_run_all_not_judged.py（出口自己那一半）与
tests/test_84_api_json_exit.py / tests/test_132_typed_operator_parameters.py（那几条
「成形检查不许吃掉真红」的臂）。

这一份**只有这一格**：没有逻辑、不读任何东西、不取时间 —— 所以它在票 11 那条结构判据的扫描面里
也是干净的（借给判据的东西不许把钟从后门带回来）。
"""


class NotJudged(Exception):
    """**这一条用例这一次判不了** —— 判决那一格的第三种结局（票 14；口径：未判定不是判定为否）。

    那一格的形状是 `[CASE] … status=unknown reason=<这一句>`，于是整跑落到 `run_all_collect`
    那张码表的「没产出判定」（`RUN_EXIT_NO_VERDICT` = 3 / 入口 7）—— 与「判定为否」在**码上**
    就分得开（票 03 要的正是这件事）。

    逐条用例的这个结局由 `run_all_collect.TimedTextResult` 收进它自己那一格（**不进** failures /
    errors：那两格会被数成「判定为否」），由 `run_all_report` 记成 `unknown` 那一行 ——
    **没有第二套账**。理由整句留下（判词常常是两行：第一行说这一趟是什么，第二行说缺了什么）。
    """

    def __init__(self, reason):
        super().__init__(str(reason))
