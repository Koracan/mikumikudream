#!/usr/bin/env python3
# SELF-TEST-MODULE: tests/run_all_worker.py -- a criterion that says "I cannot judge this run" has its own cell
"""逐用例的「这一次判不了」出口（票 14 第二笔）：判据说不出「我判不了」曾是一处口径缺件。

判的是 runner 自己的三半，都不是产品：

* **接线**（进程内）：判据抛 `NotJudged`（那条信号的家在同层的 `not_judged.py`）⇒ 它落进
  `TimedTextResult.not_judged` 那一格，**不进** failures / errors —— 那两格会被数成「判定为否」，
  而这一票要的正是把「这一次判不了」与「判定为否」分开（票 03 的码表）。
* **那一格的形状**（纯函数）：`run_all_report.block_case_verdicts` 把那一格记成 `status=unknown`
  并**整句**留下它自己的理由；同一条用例的失败排在它前面（**出口不许吃掉红**）。
* **端到端**（假仓库 + 真 runner）：一个假模块里有一条用例抛 `NotJudged` ⇒ 那一块照跑、那**一条**
  用例记 unknown 且理由逐字落在它自己的 [CASE] 行上、[RUN] 的五个计数与 `cases=` 对得上、头部那一格
  是 `verdict = no-verdict`，整跑走码表的「没产出判定」（`run_all.RUN_EXIT_NO_VERDICT` = 3），
  stdout 那句说的是「这一次没有判定」而不是「判定为否」。

反证两条：①同一趟里另有一条真失败的用例 ⇒ 整跑是 **product-red**（1），那条红不许被未判定那格吃掉；
②一趟里没有人说「判不了」⇒ 照旧绿、没有 [NOT-JUDGED] 行、没有那个码（控制组）。

**为什么不取时间**：这条判据只喂数据、只读结果文件；假仓库那一趟由 runner 自己那道停滞检测兜着
（`run_all_harness.run` 没有超时），所以它住在自检档也不读钟 —— 票 11 那条结构判据扫的就是这一层。
"""
import io
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import run_all                              # noqa: E402
import run_all_harness as harness           # noqa: E402
from not_judged import NotJudged            # noqa: E402 —— 那条信号的**一个家**（判据从这里抛）
from run_all_collect import TimedTextResult  # noqa: E402 —— 它接住那一条（机器那半从同一个家读它）
from run_all_report import block_case_verdicts  # noqa: E402 —— 那一格怎么变成 [CASE] 行

#: 判据给的那一句理由（两行：第一行说这一趟是什么，第二行说缺了什么）。整句都要落到 [CASE] 行上。
REASON = ("this run's premise came back short: --help report -> rc=0, 0 character(s) came back"
          " / the rows the exit declares are missing: --stamp, --verify")

#: 一条假用例的**身份**（接线那一半只按它记账，不跑它）。这里**不用**真的 TestCase 子类：假仓库里的
#: 那两条端到端臂用的是真用例，而这一份的 fixtures 只在进程内。
PROBE_CASE = "test_aaa_not_judged.ProbeTest.test_a_says_it_cannot_judge"


class _ProbeCase(object):
    """一条用例的身份：`case_name()` 认的就是 `id()` 这个方法。"""

    def __init__(self, name):
        self.name = name

    def id(self):
        return self.name

    def __str__(self):
        return self.name


def one_case_block(**fields):
    """一份最小的「一块的账」：`block_case_verdicts` 读的那几格。"""
    block = {"cases": [PROBE_CASE], "case_times": {}, "status": "ran",
             "failures": [], "errors": [], "skipped": [], "not_judged": []}
    block.update(fields)
    return block


#: 一个假模块：一条用例说「这一次判不了」（借的是那份共享的家），另一条照旧通过。
def not_judged_module():
    return ("import unittest\n"
            "\n"
            "from not_judged import NotJudged\n"
            "\n"
            "\n"
            "class ProbeTest(unittest.TestCase):\n"
            "    def test_a_says_it_cannot_judge(self):\n"
            "        raise NotJudged(%r)\n"
            "\n"
            "    def test_b_still_runs(self):\n"
            "        self.assertTrue(True)\n" % REASON)


#: 一个假模块：一条用例**真失败**（产品被判为否那一格）。
def failing_module():
    return ("import unittest\n"
            "\n"
            "\n"
            "class ProbeTest(unittest.TestCase):\n"
            "    def test_c_the_product_really_disagrees(self):\n"
            "        self.assertEqual(\"rendered\", \"declared\")\n")


class TheCellIsItsOwnTest(unittest.TestCase):
    """接线与那一格的形状（进程内，纯函数）：它落进哪一格、那一格怎么念。"""

    def test_the_exit_records_the_case_as_undetermined_and_not_as_an_error(self):
        """判据抛 `NotJudged` ⇒ 那一条用例落进 `not_judged` 那一格，**不进** failures / errors。"""
        result = TimedTextResult(io.StringIO(), True, 1)
        probe = _ProbeCase(PROBE_CASE)
        result.addError(probe, (NotJudged, NotJudged(REASON), None))
        self.assertEqual([test for test, _exc in result.not_judged], [probe])
        self.assertEqual(result.errors, [], "an undetermined case may not be recorded as an error")
        self.assertEqual(result.failures, [], "an undetermined case may not be recorded as a failure")
        self.assertEqual(result.skipped, [], "and it is not a skip either")

    def test_a_subtest_that_says_it_cannot_judge_is_recorded_too(self):
        """子测试那一层同一个形状：收进来的是**那条子测试**（判决随后按名字并回外层用例）。"""
        result = TimedTextResult(io.StringIO(), True, 1)
        probe = _ProbeCase(PROBE_CASE)
        subtest = _ProbeCase("%s (operator='collapse')" % PROBE_CASE)
        result.addSubTest(probe, subtest, (NotJudged, NotJudged(REASON), None))
        self.assertEqual([test for test, _exc in result.not_judged], [subtest])
        self.assertEqual(result.errors, [], "a subtest that cannot judge is not an error either")

    def test_an_undetermined_case_is_one_unknown_row_with_its_own_reason(self):
        """那一条用例在 [CASE] 行上是 `status=unknown`，理由就是判据给的那一句（**整句**留下）。"""
        rows = block_case_verdicts(one_case_block(not_judged=[{"case": PROBE_CASE, "subtest": "",
                                                              "reason": REASON}]), "")
        self.assertEqual(rows, [{"case": PROBE_CASE, "status": "unknown", "reason": REASON,
                                 "elapsed": None}],
                         "an undetermined case has to be exactly one unknown row carrying its reason")

    def test_a_failure_on_the_same_case_still_wins_over_the_undetermined_cell(self):
        """**出口不许吃掉红**：同一条用例既有失败又有「判不了」时，那一行是失败。"""
        rows = block_case_verdicts(one_case_block(
            failures=[{"case": PROBE_CASE, "subtest": "", "reason": "the product really disagreed"}],
            not_judged=[{"case": PROBE_CASE, "subtest": "", "reason": REASON}]), "")
        self.assertEqual([row["status"] for row in rows], ["fail"],
                         "a red has to stay red: the undetermined cell may never eat it")
        self.assertIn("the product really disagreed", rows[0]["reason"])


class AFakeRepoRunSaysNoVerdictTest(unittest.TestCase):
    """端到端：假仓库 + 真 runner —— 那**一条**用例记未判定，整跑走「没产出判定」那个码。"""

    def test_the_one_case_is_unknown_with_its_reason_and_the_run_says_no_verdict(self):
        repo = harness.make_repo("not-judged", {"test_aaa_not_judged.py": not_judged_module()})
        proc = harness.run(repo, "-j", "2")
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, run_all.RUN_EXIT_NO_VERDICT,
                         "a run in which one case says 'I cannot judge this run' is **no verdict**,"
                         " not a product red:\n%s" % blob)
        body = harness.result_body(proc)
        rows = harness.case_rows(body)
        by_status = {}
        for row in rows:
            by_status.setdefault(row["status"], []).append(row)
        self.assertEqual(sorted(by_status), ["pass", "unknown"],
                         "that one case is undetermined while the others are still judged:\n%s" % body)
        self.assertEqual(len(by_status["unknown"]), 1, body)
        unknown = by_status["unknown"][0]
        self.assertEqual(unknown["case"], "test_aaa_not_judged.ProbeTest.test_a_says_it_cannot_judge")
        self.assertIn(REASON, unknown["reason"],
                      "the [CASE] row has to carry the criterion's own sentence whole: %r" % unknown["reason"])
        self.assertEqual(harness.account(body)["problems"], [],
                         "the five counts and cases= have to close over that row:\n%s" % body)
        self.assertIn("verdict = no-verdict", body)
        self.assertIn("[NOT-JUDGED]   %s" % unknown["case"], body,
                      "the transcript has to read the same sentence as the [CASE] row")
        line = harness.result_line(proc)
        self.assertIn("unknown 1", line, line)
        self.assertIn("this run produced no verdict", line,
                      "the run-level sentence has to say 'this run produced no verdict': %s" % line)
        self.assertNotIn("failed 1", line, line)


class ARedIsNotEatenByThatCellTest(unittest.TestCase):
    """反证：同一趟里有一条真失败 ⇒ 整跑是 product-red（1），未判定那一格照旧是 unknown。"""

    def test_a_red_alongside_an_undetermined_case_is_still_a_product_red(self):
        repo = harness.make_repo("not-judged-and-a-red", {
            "test_aaa_not_judged.py": not_judged_module(),
            "test_bbb_fails.py": failing_module()})
        proc = harness.run(repo, "-j", "2")
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, run_all.RUN_EXIT_PRODUCT_RED, blob)
        body = harness.result_body(proc)
        counts = harness.account(body)["counts"]
        self.assertEqual((counts["fail"], counts["unknown"]), ("1", "1"), body)
        self.assertEqual(harness.account(body)["problems"], [], body)
        self.assertIn("verdict = product-red", body)
        line = harness.result_line(proc)
        self.assertNotIn("produced no verdict", line,
                         "a run with a real failure is not a 'no verdict' run: %s" % line)


class AnOrdinaryRunIsNotTouchedTest(unittest.TestCase):
    """控制组：没有人说「判不了」的跑照旧绿，也没有那一组 [NOT-JUDGED] 行。"""

    def test_a_run_with_no_such_case_stays_green(self):
        repo = harness.make_repo("not-judged-quiet",
                                 {"test_aaa_plain.py": harness.trivial_module(cases=2)})
        proc = harness.run(repo, "-j", "2")
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, run_all.RUN_EXIT_OK, blob)
        body = harness.result_body(proc)
        self.assertNotIn("[NOT-JUDGED]", body)
        self.assertIn("verdict = green", body)
        self.assertEqual(harness.account(body)["problems"], [], body)


if __name__ == "__main__":
    unittest.main(verbosity=2)
