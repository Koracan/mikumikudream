#!/usr/bin/env python3
# SELF-TEST-MODULE: tests/run_all_worker.py -- a criterion that says "I cannot judge this run" has its own cell
"""判据抛 NotJudged 记 status=unknown 并整句留理由；同一用例的失败排在它前面，出口不许吃掉红。"""
import io
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import run_all                              # noqa: E402
import run_all_harness as harness           # noqa: E402
from not_judged import NotJudged            # noqa: E402
from run_all_collect import TimedTextResult  # noqa: E402
from run_all_report import block_case_verdicts  # noqa: E402

REASON = ("this run's premise came back short: --help report -> rc=0, 0 character(s) came back"
          " / the rows the exit declares are missing: --stamp, --verify")

PROBE_CASE = "test_aaa_not_judged.ProbeTest.test_a_says_it_cannot_judge"


class _ProbeCase(object):

    def __init__(self, name):
        self.name = name

    def id(self):
        return self.name

    def __str__(self):
        return self.name


def one_case_block(**fields):
    block = {"cases": [PROBE_CASE], "case_times": {}, "status": "ran",
             "failures": [], "errors": [], "skipped": [], "not_judged": []}
    block.update(fields)
    return block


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


def failing_module():
    return ("import unittest\n"
            "\n"
            "\n"
            "class ProbeTest(unittest.TestCase):\n"
            "    def test_c_the_product_really_disagrees(self):\n"
            "        self.assertEqual(\"rendered\", \"declared\")\n")


class TheCellIsItsOwnTest(unittest.TestCase):

    def test_the_exit_records_the_case_as_undetermined_and_not_as_an_error(self):
        result = TimedTextResult(io.StringIO(), True, 1)
        probe = _ProbeCase(PROBE_CASE)
        result.addError(probe, (NotJudged, NotJudged(REASON), None))
        self.assertEqual([test for test, _exc in result.not_judged], [probe])
        self.assertEqual(result.errors, [], "an undetermined case may not be recorded as an error")
        self.assertEqual(result.failures, [], "an undetermined case may not be recorded as a failure")
        self.assertEqual(result.skipped, [], "and it is not a skip either")

    def test_a_subtest_that_says_it_cannot_judge_is_recorded_too(self):
        result = TimedTextResult(io.StringIO(), True, 1)
        probe = _ProbeCase(PROBE_CASE)
        subtest = _ProbeCase("%s (operator='collapse')" % PROBE_CASE)
        result.addSubTest(probe, subtest, (NotJudged, NotJudged(REASON), None))
        self.assertEqual([test for test, _exc in result.not_judged], [subtest])
        self.assertEqual(result.errors, [], "a subtest that cannot judge is not an error either")

    def test_an_undetermined_case_is_one_unknown_row_with_its_own_reason(self):
        rows = block_case_verdicts(one_case_block(not_judged=[{"case": PROBE_CASE, "subtest": "",
                                                              "reason": REASON}]), "")
        self.assertEqual(rows, [{"case": PROBE_CASE, "status": "unknown", "reason": REASON,
                                 "elapsed": None}],
                         "an undetermined case has to be exactly one unknown row carrying its reason")

    def test_a_failure_on_the_same_case_still_wins_over_the_undetermined_cell(self):
        rows = block_case_verdicts(one_case_block(
            failures=[{"case": PROBE_CASE, "subtest": "", "reason": "the product really disagreed"}],
            not_judged=[{"case": PROBE_CASE, "subtest": "", "reason": REASON}]), "")
        self.assertEqual([row["status"] for row in rows], ["fail"],
                         "a red has to stay red: the undetermined cell may never eat it")
        self.assertIn("the product really disagreed", rows[0]["reason"])


class AFakeRepoRunSaysNoVerdictTest(unittest.TestCase):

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
