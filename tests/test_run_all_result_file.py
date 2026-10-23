#!/usr/bin/env python3
"""这份模块判的是读数文件本身（人读 + 机读孪生），所以其中「stdout 只许有那几行摘要 / --verbose 把
转录留在 stdout」两条是搬运事实，照旧留着；原来那条 [FAIL] 行上逐字找首行理由的用例，现在读
kind=case 的 status/reason；块死亡那一句 stdout 命名改读读数里的 [BLOCK-DEATH] 行（同一句已被搬进去）。
"""
# SELF-TEST-MODULE: tests/run_all.py -- the result file shape
import json
import os
import re
import stat
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)
if os.path.join(ROOT, "tools") not in sys.path:
    sys.path.insert(0, os.path.join(ROOT, "tools"))

import run_all            # noqa: E402
from run_all import block  # noqa: E402
import run_all_harness as harness  # noqa: E402
import tmp_root           # noqa: E402

from run_all_result_file_support import (  # noqa: E402
    CRASHING_CASE,
    FAILING,
    block_rows,
    case_row_problems,
    case_rows,
    consumer_modules,
    death_row_of,
    death_rows,
    header_cell_problems,
    module_rows,
    records_of,
    scene_landing_for,
    scratch_root_for,
)

PYTHON = sys.executable


SKIPPING = r'''import unittest


class SkipProbeTest(unittest.TestCase):
    def test_needs_a_missing_thing(self):
        raise unittest.SkipTest("build/portable-build/mmdm.exe is missing (it is not there)\n"
                                "  candidates searched: build/portable-build (missing)\n"
                                "  fetch back with: mise run portable-build")

    def test_still_runs(self):
        self.assertTrue(True)
'''


RUN_ROW = re.compile(r"^\[RUN\] tier=(?P<tier>\S+) jobs=(?P<jobs>\S+) elapsed=(?P<elapsed>\S+) "
                     r"cases=(?P<cases>\d+) pass=(?P<pass>\d+) fail=(?P<fail>\d+) "
                     r"error=(?P<error>\d+) skip=(?P<skip>\d+) unknown=(?P<unknown>\d+)$")
STAGE_ROW = re.compile(r"^\[STAGE\] name=(?P<name>\S+) ran=(?P<ran>[01]) rc=(?P<rc>\S+) "
                       r"elapsed=(?P<elapsed>\S+) command=(?P<command>.*?) why=(?P<why>.*)$")


NO_RUN_TOKEN_CHECK = (
    '    if report and report.get("run_token") != run_token:',
    '    if False:      # 反证臂：不认这一趟的身份')


RENAME_THE_SCENE_AGAIN = (
    '    with open(path, "w", encoding="utf-8", newline="\\n") as handle:\n'
    '        handle.write(json.dumps(payload, ensure_ascii=False))\n'
    '        handle.flush()',
    '    tmp = path + ".tmp"\n'
    '    with open(tmp, "w", encoding="utf-8", newline="\\n") as handle:\n'
    '        json.dump(payload, handle, ensure_ascii=False)\n'
    '    os.replace(tmp, path)')


class ResultFileContractTest(unittest.TestCase):
    def test_stdout_is_three_summary_lines_and_the_file_carries_the_rest(self):
        repo = harness.make_repo("contract", {
            "test_aaa_green.py": harness.trivial_module(cases=2),
            "test_bbb_skip.py": SKIPPING,
            "test_ccc_fail.py": FAILING,
        })
        proc = harness.run(repo, "-j", "2")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        body = harness.result_body(proc)
        self.assertTrue(body, "there is no result file: %r" % (proc.stdout,))

        lines = harness.stdout_lines(proc)
        summary = [line for line in lines if line.startswith(("[INFO] ", "[RESULT] ", "[FILE] "))]
        self.assertEqual(len(summary), 4, "stdout may only hold the summary lines (one per file): %s" % lines)
        for line in lines:
            if line in summary:
                continue
            self.assertTrue(line.startswith(("[FAIL] ", "[ERROR] ", "[UNKNOWN] ")),
                            "apart from the summary only naming lines are allowed: %r" % line)

        self.assertEqual(header_cell_problems(body), [], "the file header is not the one this"
                         " criterion says a run leaves behind (a missing cell, or a cell that asks a"
                         " human to declare something): %s" % body.split("[RESULT-BEGIN]")[0])

        counts = harness.result_line(proc)
        self.assertIn("passed 4", counts)
        self.assertIn("failed 1", counts)
        self.assertIn("skipped 1", counts)
        self.assertIn("per-item reasons are in the result file", counts)

        self.assertEqual(harness.section_names(body),
                         ["test_aaa_green", "test_bbb_skip", "test_ccc_fail"],
                         "the file body has to be sorted by module name")
        self.assertIn("[SKIP-CENSUS] skipped 1", harness.module_text(body, "test_bbb_skip"))
        self.assertIn('fetch back with: mise run portable-build', body,
                      "the skip reason (with the fetch-back command) has to stay in the file")
        self.assertIn("test_needs_a_missing_thing", body)
        self.assertIn("Traceback (most recent call last)", body,
                      "the full tracebacks of failures and errors have to be in the file")
        self.assertIn("deliberately red: this case is supposed to fail", body)

    def test_a_hand_written_load_cell_in_the_header_is_red_and_named(self):
        repo = harness.make_repo("header-load", {"test_aaa_green.py": harness.trivial_module()},
                                 edits=[('        ("stale", stale_reason),\n'
                                         '        ("utc", utc_stamp()),',
                                         '        ("stale", stale_reason),\n'
                                         '        ("utc", utc_stamp()), ("load", "one bench run alone"),')])
        proc = harness.run(repo)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        body = harness.result_body(proc)
        self.assertIn("load = one bench run alone", body,
                      "the injected cell is not in the file header, so this falsification proves"
                      " nothing: %s" % body.split("[RESULT-BEGIN]")[0])
        problems = header_cell_problems(body)
        self.assertTrue(any("load" in problem for problem in problems),
                        "a header carrying a hand-written load cell has to be judged red and named:"
                        " %s" % problems)

    def test_the_failing_case_is_named_on_stdout_with_its_first_reason_line(self):
        repo = harness.make_repo("named-failure", {"test_aaa_fail.py": FAILING})
        proc = harness.run(repo)
        rows = [row for row in harness.case_records(proc, "test_aaa_fail")
                if row.get("status") == "fail"]
        self.assertEqual(len(rows), 1, harness.case_records(proc))
        self.assertIn("deliberately red: this case is supposed to fail", rows[0].get("reason") or "")

    def test_sections_stay_sorted_when_modules_finish_out_of_order(self):
        repo = harness.make_repo("sorted", {
            "test_aaa_slow.py": harness.trivial_module(cases=1, sleep=1.2),
            "test_mmm_mid.py": harness.trivial_module(cases=1, sleep=0.3),
            "test_zzz_fast.py": harness.trivial_module(cases=1),
        })
        proc = harness.run(repo, "-j", "3")
        names = harness.section_names(harness.result_body(proc))
        self.assertEqual(names, sorted(names), "the order in which parallel workers finished must not leak into the file body")

    def test_the_result_file_is_utc_named_under_build_test_results(self):
        repo = harness.make_repo("utc-name", {"test_aaa.py": harness.trivial_module()})
        proc = harness.run(repo)
        path = harness.result_path(proc)
        self.assertTrue(os.path.isfile(path), path)
        self.assertRegex(path.replace("\\", "/"),
                         r"/build/test-results/\d{8}T\d{6}Z-fast-j\d+\.txt$")
        stamp = path.replace("\\", "/").split("/")[-1]
        self.assertRegex(stamp, r"^\d{8}T\d{6}Z-")
        day = "%s-%s-%s" % (stamp[:4], stamp[4:6], stamp[6:8])
        self.assertIn("utc = %s" % day, harness.result_body(proc))

    def test_verbose_keeps_the_transcript_on_stdout(self):
        repo = harness.make_repo("verbose", {"test_aaa.py": harness.trivial_module()})
        proc = harness.run(repo, "--verbose")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("test_case_0 (test_aaa.ProbeTest.test_case_0) ... ok", proc.stdout)
        self.assertIn("[FILE] ", proc.stdout)

    def test_a_module_that_leaves_the_environment_changed_is_a_named_failure(self):
        module = '''import os
import unittest


class LeakyTest(unittest.TestCase):
    def test_leaks(self):
        os.environ["MMDM_HARNESS_LEAK"] = "1"
        self.assertTrue(True)
'''
        repo = harness.make_repo("env-leak", {"test_aaa_leak.py": module})
        proc = harness.run(repo)
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn("MMDM_HARNESS_LEAK", harness.result_body(proc))


class OneLinePerCaseWithAnElapsedTest(unittest.TestCase):

    def green_repo(self):
        return harness.make_repo("case-rows", {
            "test_aaa_green.py": harness.trivial_module(cases=3),
            "test_bbb_fail.py": FAILING,
        })

    def test_every_case_is_one_line_with_a_stable_prefix_and_its_own_elapsed(self):
        proc = harness.run(self.green_repo(), "-j", "2")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        rows = case_rows(harness.result_body(proc))
        self.assertEqual(case_row_problems(rows, 5), [], "see above")
        self.assertTrue(all(row["elapsed"].endswith("s") for row in rows), rows)
        self.assertTrue(all(float(row["elapsed"][:-1]) >= 0.0 for row in rows), rows)
        self.assertEqual(sorted({row["status"] for row in rows}), ["fail", "pass"])

    def test_a_failure_and_its_first_reason_are_greppable_on_that_one_line(self):
        proc = harness.run(self.green_repo(), "-j", "1")
        failed = [row for row in case_rows(harness.result_body(proc)) if row["status"] == "fail"]
        self.assertEqual(len(failed), 1, failed)
        self.assertEqual(failed[0]["module"], "test_bbb_fail")
        self.assertIn("test_case_0", failed[0]["case"])
        self.assertIn("deliberately red: this case is supposed to fail", failed[0]["reason"],
                      "the first reason of a failure has to land on that **line** (not only inside the traceback)")

    def test_dropping_one_case_elapsed_makes_the_shape_judgement_red_and_names_it(self):
        proc = harness.run(self.green_repo(), "-j", "1")
        rows = case_rows(harness.result_body(proc))
        self.assertEqual(case_row_problems(rows, 5), [], "positive control: it was green before the change")
        victim = next(row for row in rows if row["status"] == "pass")
        broken = [dict(row, elapsed="") if row is victim else row for row in rows]
        problems = case_row_problems(broken, 5)
        self.assertTrue(problems, "after removing one case\'s elapsed this criterion is still green => it spins on nothing")
        self.assertIn(victim["module"], " ".join(problems))
        self.assertIn(victim["case"], " ".join(problems))
        self.assertTrue(case_row_problems([row for row in rows if row is not victim], 5),
                        "one [CASE] line short must go red too")


SUBTEST_VERDICTS = '''import unittest


class SubTestProbeTest(unittest.TestCase):
    def test_case_fails_inside_a_subtest(self):
        with self.subTest(i=2):
            self.assertEqual(2, 1)

    def test_case_errors_inside_a_subtest(self):
        with self.subTest(i=3):
            raise RuntimeError("the subtest blew up")

    def test_case_skips_inside_a_subtest(self):
        with self.subTest(i=4):
            raise unittest.SkipTest("not here")

    def test_case_is_plainly_green(self):
        self.assertTrue(True)
'''

SUBTEST_FAILS_THREE_TIMES = '''import unittest


class ManySubTestsTest(unittest.TestCase):
    def test_case_0(self):
        for i in (1, 2, 3):
            with self.subTest(i=i):
                self.assertEqual(i, 1)

    def test_case_1(self):
        self.assertTrue(True)
'''

CLASS_LEVEL_SKIP = '''import unittest


class SkippedTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raise unittest.SkipTest("build/portable-build is missing; paths searched: nowhere;"
                                " fetch back with: mise run portable-build")

    def test_case_0(self):
        self.assertTrue(True)

    def test_case_1(self):
        self.assertTrue(True)


class RunsTest(unittest.TestCase):
    def test_case_2(self):
        self.assertTrue(True)
'''

MODULE_LEVEL_SKIP = '''import unittest


def setUpModule():
    raise unittest.SkipTest("the module's premise is missing; paths searched: nowhere")


class ATest(unittest.TestCase):
    def test_case_0(self):
        self.assertTrue(True)


class BTest(unittest.TestCase):
    def test_case_1(self):
        self.assertTrue(True)
'''

CLASS_LEVEL_ERROR = '''import unittest


class ExplodingTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raise RuntimeError("the fixture blew up before any case ran")

    def test_case_0(self):
        self.assertTrue(True)

    def test_case_1(self):
        self.assertTrue(True)
'''


class TheCaseAccountIsTheRunCountsTest(unittest.TestCase):

    def assert_account_closes(self, proc):
        account = harness.account(harness.result_body(proc))
        self.assertEqual(account["problems"], [],
                         "the [CASE] rows and the [RUN] counts are not one account: %s"
                         % account["problems"])
        return account

    def rows_of(self, proc):
        return {row["case"]: row for row in harness.case_rows(harness.result_body(proc))}

    def test_a_normal_run_has_exactly_one_line_per_verdict(self):
        repo = harness.make_repo("account-plain", {
            "test_aaa_green.py": harness.trivial_module(cases=2),
            "test_bbb_skip.py": SKIPPING,
            "test_ccc_fail.py": FAILING,
        })
        proc = harness.run(repo, "-j", "1")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        account = self.assert_account_closes(proc)
        self.assertEqual(account["counts"]["cases"], "6", account["counts"])
        self.assertEqual(sorted(account["rows"][0]), ["case", "elapsed", "module", "reason", "status"])

    def test_a_subtest_failure_lands_on_its_own_cases_line(self):
        repo = harness.make_repo("account-subtests", {"test_aaa_subtests.py": SUBTEST_VERDICTS})
        proc = harness.run(repo, "-j", "1")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        rows = self.rows_of(proc)
        failing = "test_aaa_subtests.SubTestProbeTest.test_case_fails_inside_a_subtest"
        self.assertEqual(rows[failing]["status"], "fail",
                         "a verdict born inside a subTest belongs to the case that ran it: %s" % rows)
        self.assertIn("(i=2)", rows[failing]["reason"],
                      "the line has to say **which** subTest: %s" % rows[failing])
        self.assertIn("2 != 1", rows[failing]["reason"], rows[failing])
        self.assertEqual(rows["test_aaa_subtests.SubTestProbeTest.test_case_errors_inside_a_subtest"]["status"],
                         "error", rows)
        self.assertEqual(rows["test_aaa_subtests.SubTestProbeTest.test_case_skips_inside_a_subtest"]["status"],
                         "skip", rows)
        self.assertEqual(rows["test_aaa_subtests.SubTestProbeTest.test_case_is_plainly_green"]["status"],
                         "pass", rows)
        body = harness.result_body(proc)
        for needle in ("[FAIL] test_aaa_subtests.SubTestProbeTest.test_case_fails_inside_a_subtest (i=2):",
                       "[ERROR] test_aaa_subtests.SubTestProbeTest.test_case_errors_inside_a_subtest (i=3):",
                       "[SKIP-CENSUS]   test_aaa_subtests.SubTestProbeTest.test_case_skips_inside_a_subtest (i=4) ::"):
            self.assertIn(needle, body, "the subTest itself still has to be named in full: %s" % body)
        self.assert_account_closes(proc)

    def test_two_failing_subtests_are_one_failing_case(self):
        repo = harness.make_repo("account-many-subtests",
                                 {"test_aaa_subtests.py": SUBTEST_FAILS_THREE_TIMES})
        proc = harness.run(repo, "-j", "1")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        account = self.assert_account_closes(proc)
        self.assertEqual(account["counts"]["fail"], "1",
                         "one case is one verdict, however many of its subTests failed: %s"
                         % account["counts"])
        self.assertEqual(account["counts"]["pass"], "1", account["counts"])
        body = harness.result_body(proc)
        self.assertEqual(body.count("[FAIL] test_aaa_subtests.ManySubTestsTest.test_case_0 (i="), 2,
                         "every failing subTest still gets its own naming line: %s" % body)

    def test_a_case_nobody_judged_does_not_pose_as_a_pass(self):
        repo = harness.make_repo("account-crash", {"test_aaa_crash.py": CRASHING_CASE})
        proc = harness.run(repo, "-j", "1")
        self.assertEqual(proc.returncode, run_all.RUN_EXIT_NO_VERDICT, proc.stdout + proc.stderr)
        rows = self.rows_of(proc)
        self.assertEqual([row["status"] for row in rows.values()], ["unknown", "unknown"], rows)
        self.assertIn("worker 1 died with rc=3", rows["test_aaa_crash.CrashProbeTest.test_case_0"]["reason"],
                      "the line has to say why it was not judged: %s" % rows)
        self.assert_account_closes(proc)

    def test_a_class_level_skip_lands_on_every_case_of_that_class(self):
        repo = harness.make_repo("account-class-skip", {"test_aaa_holder.py": CLASS_LEVEL_SKIP})
        proc = harness.run(repo, "-j", "1")
        self.assertEqual(proc.returncode, 0,
                         "a missing premise is a skip, not a failure: %s" % (proc.stdout + proc.stderr))
        rows = self.rows_of(proc)
        self.assertEqual([rows[name]["status"] for name in sorted(rows)],
                         ["pass", "skip", "skip"],
                         "the skipped class's cases have to say so one by one: %s" % rows)
        for name in ("test_aaa_holder.SkippedTest.test_case_0",
                     "test_aaa_holder.SkippedTest.test_case_1"):
            self.assertIn("paths searched", rows[name]["reason"],
                          "the skip reason (with the paths searched) has to land on the line: %s" % rows[name])
        self.assertIn("[SKIP-CENSUS] skipped 2", harness.result_body(proc),
                      "the census has to list the two skipped cases")
        self.assert_account_closes(proc)

    def test_a_module_level_skip_lands_on_every_case_of_that_module(self):
        repo = harness.make_repo("account-module-skip", {"test_aaa_module.py": MODULE_LEVEL_SKIP})
        proc = harness.run(repo, "-j", "1")
        self.assertEqual(proc.returncode, 0,
                         "a missing premise is a skip, not a failure: %s" % (proc.stdout + proc.stderr))
        rows = self.rows_of(proc)
        self.assertEqual(sorted(rows), ["test_aaa_module.ATest.test_case_0",
                                        "test_aaa_module.BTest.test_case_1"], rows)
        self.assertEqual({row["status"] for row in rows.values()}, {"skip"}, rows)
        self.assert_account_closes(proc)

    def test_a_class_level_error_lands_on_every_case_of_that_class(self):
        repo = harness.make_repo("account-class-error", {"test_aaa_holder.py": CLASS_LEVEL_ERROR})
        proc = harness.run(repo, "-j", "1")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        rows = self.rows_of(proc)
        self.assertEqual([rows[name]["status"] for name in sorted(rows)], ["error", "error"], rows)
        self.assertIn("the fixture blew up", rows["test_aaa_holder.ExplodingTest.test_case_0"]["reason"], rows)
        self.assert_account_closes(proc)

    def test_a_verdict_that_belongs_to_no_case_is_named_and_voids_that_block(self):
        repo = harness.make_repo("account-unattributed", {"test_aaa_subtests.py": SUBTEST_VERDICTS},
                                 edits=[('        return [verdict_record(subtest[0], subtest[1], reason)]',
                                         '        return [verdict_record("test_aaa_subtests.SubTestProbeTest.test_nobody",'
                                         ' subtest[1], reason)]')])
        proc = harness.run(repo, "-j", "1")
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, run_all.RUN_EXIT_NO_VERDICT, blob)
        reasons = " ".join(str(row.get("reason") or "") for row in harness.case_records(proc))
        self.assertIn("test_aaa_subtests.SubTestProbeTest.test_nobody", reasons,
                      "the verdict that landed on no case has to be named: %s" % reasons)
        self.assertIn("2 != 1", reasons, "its own reason has to be named too: %s" % reasons)
        rows = self.rows_of(proc)
        self.assertEqual({row["status"] for row in rows.values()}, {"unknown"},
                         "the block whose account cannot be closed is void, case by case: %s" % rows)
        self.assert_account_closes(proc)


class TimingsAreAllInTheFileTest(unittest.TestCase):

    def test_the_run_the_blocks_and_the_stage_all_carry_their_elapsed(self):
        repo = harness.make_repo("elapsed", {"test_aaa.py": harness.trivial_module(cases=2),
                                              "test_zzz.py": harness.trivial_module(cases=1)})
        proc = harness.run(repo, "-j", "2")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        body = harness.result_body(proc)

        run_rows = [RUN_ROW.match(line) for line in body.splitlines() if line.startswith("[RUN] ")]
        self.assertEqual(len(run_rows), 1, "the whole run itself needs exactly one [RUN] line")
        self.assertEqual(run_rows[0].group("cases"), "3")
        self.assertTrue(run_rows[0].group("elapsed").endswith("s"))

        modules = module_rows(body)
        self.assertEqual([row["module"] for row in modules], ["test_aaa", "test_zzz"])
        for row in modules:
            self.assertEqual(row["blocks"], "1", "an undeclared module is exactly one block: %s" % row)
            self.assertEqual(row["cold"], "0", "the fake modules start no windows")
            self.assertNotIn("elapsed", row, "the module row must not carry an elapsed any more: %s" % row)

        blocks = block_rows(body)
        self.assertEqual([(row["module"], row["cases"]) for row in blocks],
                         [("test_aaa", "2"), ("test_zzz", "1")],
                         "one block row per block, with its own case count and elapsed")
        for row in blocks:
            self.assertTrue(row["elapsed"].endswith("s"), row)
            self.assertRegex(row["pid"], r"^\d+$", row)

        stages = [STAGE_ROW.match(line) for line in body.splitlines() if line.startswith("[STAGE] ")]
        self.assertEqual(len(stages), 1, "the prestage needs a line whether it ran or not")
        self.assertEqual(stages[0].group("ran"), "0")
        self.assertEqual(stages[0].group("elapsed"), "0.0s", "not run means 0.0s, never an invented number")
        self.assertIn("needs packaged artifacts", stages[0].group("why"))

    def test_the_stage_row_keeps_its_elapsed_when_the_stage_actually_ran(self):
        repo = harness.make_repo(
            "elapsed-stage", consumer_modules(),
            registries={"PACKAGE_STAGE_CONSUMERS": run_all.PACKAGE_STAGE_CONSUMERS})
        proc = harness.run(repo, "-j", "1",
                           env={"MMDM_TEST_PACK": '"%s" -c "pass"' % PYTHON})
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        stage = [match for match in
                 (STAGE_ROW.match(line) for line in harness.result_body(proc).splitlines()
                  if line.startswith("[STAGE] ")) if match is not None]
        self.assertEqual(len(stage), 1, "the prestage ran => exactly one [STAGE] line records it after [RUN]")
        self.assertEqual(stage[0].group("ran"), "1")
        self.assertEqual(stage[0].group("rc"), "0")
        self.assertTrue(stage[0].group("elapsed").endswith("s"))
        self.assertGreater(float(stage[0].group("elapsed")[:-1]), 0.0,
                           "the run that actually ran has to record its own elapsed")


LOST_CASE_LIST = '''import os
import sys

print("this module dies before the runner can hand back any case list")
sys.stdout.flush()
os._exit(4)
'''

NORMAL_EXIT_AFTER_THE_SCENE = (
    "    scene.start(payload)\n",
    "    scene.start(payload)\n"
    "    #   反证臂：清单已经交出去了，然后这一块走**普通退出**这条路死掉。\n"
    "    import sys as _the_arm\n"
    "    _the_arm.exit(7)\n")

DIES_AT_ITS_VERY_START = (
    "def worker_main(args):\n    audit = src_read_audit.install(ROOT)\n",
    "def worker_main(args):\n"
    "    #   反证臂：这一块在写下任何东西之前就死。\n"
    "    raise SystemExit(9)\n"
    "    audit = src_read_audit.install(ROOT)\n")

UNCAUGHT_AFTER_THE_SCENE = (
    "    scene.start(payload)\n",
    "    scene.start(payload)\n"
    "    #   反证臂：清单已经交出去了，然后这一块抛一个**没人接的异常**。\n"
    "    raise RuntimeError(\"this block dies right after it handed back its case list\")\n")


class ADeadBlockLeavesAReadableSceneTest(unittest.TestCase):

    def assert_death_row(self, body, module):
        rows = death_row_of(body, module)
        self.assertEqual(len(rows), 1,
                         "a block that died needs exactly one [BLOCK-DEATH] row: %s" % body[-3000:])
        self.assertNotIn("raw", rows[0], "this row is not shaped like a [BLOCK-DEATH] row: %s" % rows[0])
        return rows[0]

    def assert_the_run_is_not_green(self, proc):
        self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("unknown ", harness.result_line(proc), harness.result_line(proc))

    def test_a_case_it_died_in_names_the_case_the_code_and_the_transcript(self):
        repo = harness.make_repo("death-selfkill", {"test_aaa_crash.py": CRASHING_CASE})
        proc = harness.run(repo, "-j", "1")
        self.assert_the_run_is_not_green(proc)
        body = harness.result_body(proc)
        row = self.assert_death_row(body, "test_aaa_crash")
        self.assertEqual(row["rc"], "3", row)
        self.assertEqual(row["block"], run_all.WHOLE_MODULE_BLOCK, row)
        self.assertEqual(row["died_on"], "test_aaa_crash.CrashProbeTest.test_case_1",
                         "the block's own scene says which case it was on when it died: %s" % row)
        transcript = row["transcript"]
        self.assertTrue(os.path.isfile(transcript), "the transcript has to survive the run: %r" % row)
        self.assertTrue(os.path.normcase(transcript).startswith(
            os.path.normcase(scratch_root_for(repo)) + os.sep),
            "the transcript has to land under the one scratch root: %s" % transcript)
        with open(transcript, "r", encoding="utf-8") as handle:
            text = handle.read()
        self.assertIn("test_case_1 (test_aaa_crash.CrashProbeTest.test_case_1)", text,
                      "the transcript has to show the case it died in: %r" % text)
        self.assertIn("test_case_0 (test_aaa_crash.CrashProbeTest.test_case_0) ... ok", text,
                      "case 0 really finished before it, and the transcript says so: %r" % text)
        self.assertNotIn("test_case_1 (test_aaa_crash.CrashProbeTest.test_case_1) ... ok", text,
                         "it died **inside** case 1: that line never got its verdict: %r" % text)
        self.assertIn("[BLOCK-TRANSCRIPT]", body, body[-3000:])
        naming = "worker 1 died with rc=3; it died while it was on test_aaa_crash.CrashProbeTest.test_case_1"
        self.assertIn(naming, body, body[-3000:])
        reasons = " ".join(str(item.get("reason") or "") for item in harness.case_records(proc))
        self.assertIn(naming, reasons, "the block death reason has to reach the case records: %s" % reasons)
        self.assertEqual(harness.account(body)["problems"], [])
        self.assertEqual([item["status"] for item in harness.case_rows(body)], ["unknown", "unknown"])

    def test_a_block_that_never_hands_back_its_case_list_is_named(self):
        repo = harness.make_repo("death-no-list", {"test_aaa_gonepy.py": LOST_CASE_LIST})
        proc = harness.run(repo, "-j", "1")
        self.assert_the_run_is_not_green(proc)
        body = harness.result_body(proc)
        row = self.assert_death_row(body, "test_aaa_gonepy")
        self.assertEqual(row["rc"], "4", row)
        self.assertEqual(row["died_on"], "none",
                         "no case list came back, so no case can be named: %s" % row)
        self.assertIn("dies before the runner can hand back any case list", row["output"],
                      "the line this block printed on **stdout** has to be captured: %s" % row)
        self.assertIn("the case list was not handed back", body, body[-3000:])
        self.assertTrue(os.path.isfile(row["transcript"]), row)
        self.assertNotIn("status=pass", harness.module_text(body, "test_aaa_gonepy"), body[-2000:])
        self.assertEqual(proc.returncode, run_all.RUN_EXIT_NO_VERDICT, proc.stdout + proc.stderr)
        account = harness.account(body)
        self.assertEqual(account["problems"], [],
                         "the [CASE] rows and the [RUN] counts are not one account: %s"
                         % account["problems"])
        counted = sum(int(account["counts"][key]) for key in ("pass", "fail", "error", "skip", "unknown"))
        self.assertEqual(int(account["counts"]["cases"]), counted,
                         "the books have to close: cases= has to be the five counts, got %s"
                         % account["counts"])
        self.assertEqual(counted, 1, "that module has exactly one thing nobody judged: %s" % account["counts"])
        rows = harness.case_rows(body)
        self.assertEqual([row["case"] for row in rows], ["whole-module.no-case-list"], rows)
        self.assertEqual(rows[0]["status"], "unknown", rows)
        self.assertIn("never handed back its case list", rows[0]["reason"],
                      "the missing case list has to be named on that line: %s" % rows)
        self.assertIn("verdict = no-verdict", body, body[:2000])
        self.assertIn("this run produced no verdict", harness.result_line(proc), harness.result_line(proc))

    def test_a_normal_exit_after_the_case_list_is_recorded_as_a_death(self):
        repo = harness.make_repo("death-normal-exit",
                                 {"test_aaa_green.py": harness.trivial_module(cases=2)},
                                 edits=[NORMAL_EXIT_AFTER_THE_SCENE])
        proc = harness.run(repo, "-j", "1")
        self.assert_the_run_is_not_green(proc)
        body = harness.result_body(proc)
        row = self.assert_death_row(body, "test_aaa_green")
        self.assertEqual(row["rc"], "7", row)
        self.assertEqual(row["died_on"], "-", "it died before any case started: %s" % row)
        self.assertEqual(row["output"], "-", "it printed nothing at all: %s" % row)
        self.assertEqual([item["status"] for item in harness.case_rows(body)], ["unknown", "unknown"])
        self.assertIn("worker 1 died with rc=7", body, body[-2000:])

    def test_an_uncaught_exception_keeps_its_traceback_and_the_case_list(self):
        repo = harness.make_repo("death-uncaught",
                                 {"test_aaa_green.py": harness.trivial_module(cases=1)},
                                 edits=[UNCAUGHT_AFTER_THE_SCENE])
        proc = harness.run(repo, "-j", "1")
        self.assert_the_run_is_not_green(proc)
        body = harness.result_body(proc)
        row = self.assert_death_row(body, "test_aaa_green")
        self.assertEqual(row["rc"], "1", row)
        self.assertIn("this block dies right after it handed back its case list", row["output"], row)
        self.assertIn("Traceback (most recent call last)", row["output"],
                      "the traceback is the whole point of that cell: %s" % row)
        self.assertIn("[BLOCK-OUTPUT]", body, "the captured output has to be readable in the file: %s" % body)
        self.assertEqual([item["status"] for item in harness.case_rows(body)], ["unknown"])

    def test_both_result_files_carry_the_same_death_scene(self):
        repo = harness.make_repo("death-twins", {"test_aaa_crash.py": CRASHING_CASE})
        proc = harness.run(repo, "-j", "1")
        body = harness.result_body(proc)
        row = self.assert_death_row(body, "test_aaa_crash")
        blocks = [record for record in records_of(proc) if record["kind"] == "block"]
        self.assertEqual(len(blocks), 1, blocks)
        record = blocks[0]
        self.assertEqual((record["module"], record["block"]), ("test_aaa_crash", row["block"]))
        self.assertTrue(record["dead"], "the machine readable twin has to carry the same fact: %s" % record)
        self.assertEqual(int(row["rc"]), record["rc"])
        self.assertEqual(row["died_on"], record["died_on"])
        self.assertEqual(row["output"], record["output"])
        self.assertEqual(row["transcript"], record["transcript"])
        self.assertTrue(os.path.isfile(record["transcript"]), record)

    def test_a_block_that_dies_before_writing_anything_is_not_given_a_stale_scene(self):
        repo = harness.make_repo("death-stale", {"test_aaa_green.py": harness.trivial_module(cases=1)})
        first = harness.run(repo, "-j", "1")
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        blocks = [record for record in records_of(first) if record["kind"] == "block"]
        self.assertEqual(len(blocks), 1, blocks)
        stale = blocks[0]["transcript"]
        self.assertTrue(os.path.isfile(stale), "positive control: the first run left that file: %s" % blocks)
        with open(stale, "w", encoding="utf-8") as handle:
            handle.write("evidence from a previous run, not from this one" + chr(10))
        harness.patch_repo(repo, [DIES_AT_ITS_VERY_START])
        proc = harness.run(repo, "-j", "1")
        self.assert_the_run_is_not_green(proc)
        body = harness.result_body(proc)
        row = self.assert_death_row(body, "test_aaa_green")
        self.assertEqual(row["rc"], "9", row)
        self.assertEqual(row["transcript"], "-",
                         "a block that died before opening its own scene may not be handed the"
                         " transcript of the previous run: %s" % row)
        self.assertEqual(row["died_on"], "none",
                         "it died before it could name any case, and the previous run's scene may not"
                         " be read as this run's: %s" % row)
        self.assertNotIn("evidence from a previous run", body,
                         "the previous run bytes may not leak into this run result file: %s"
                         % body[-2000:])

    def test_the_death_scene_does_not_change_with_the_job_count(self):
        repo = harness.make_repo("death-parallel", {
            "test_aaa_crash.py": CRASHING_CASE,
            "test_zzz_green.py": harness.trivial_module(cases=1)})
        one = harness.run(repo, "-j", "1")
        first_body = harness.result_body(one)
        many = harness.run(repo, "-j", "2")
        self.assertEqual(harness.normalise(first_body), harness.normalise(harness.result_body(many)),
                         "apart from the [BLOCK] rows and the elapsed fields, the two runs have to agree")
        self.assertEqual(death_row_of(first_body, "test_aaa_crash"),
                         death_row_of(harness.result_body(many), "test_aaa_crash"),
                         "the death scene is a fact about that block, not about the job count")

    def test_a_holder_that_denies_delete_does_not_kill_the_block(self):
        module = "test_aaa_green"
        repo = harness.make_repo("scene-held", {module + ".py": harness.trivial_module(cases=2)})
        directory, scene_path, _transcript = scene_landing_for(repo, module)
        with open(scene_path, "w", encoding="utf-8") as handle:
            handle.write('{"status": "stale"}')
        holder = open(scene_path, "rb")
        self.addCleanup(holder.close)
        proc = harness.run(repo, "-j", "1")
        self.assertEqual(proc.returncode, 0,
                         "who is holding that file is not this block's verdict: %s" % (proc.stdout + proc.stderr))
        body = harness.result_body(proc)
        self.assertEqual(death_rows(body), [], body[-2000:])
        self.assertEqual(harness.account(body)["problems"], [])
        with open(scene_path, "r", encoding="utf-8") as handle:
            scene = json.load(handle)
        self.assertEqual(scene["status"], "done", scene.keys())
        self.assertEqual(scene["run"], 2, scene)
        self.assertEqual(len(scene["cases"]), 2, scene)
        self.assertEqual(scene["scene_problems"], [], scene)
        self.assertEqual([name for name in os.listdir(directory) if name.endswith(".tmp")], [],
                         "an atomic replace would have left its staging file behind")
        harness.patch_repo(repo, [RENAME_THE_SCENE_AGAIN])
        broken = harness.run(repo, "-j", "1")
        self.assertNotEqual(broken.returncode, 0,
                            "with tmp+os.replace back, a held destination has to take the whole block down: %s"
                            % broken.stdout)
        broken_body = harness.result_body(broken)
        self.assertEqual(len(death_row_of(broken_body, module)), 1, broken_body[-2000:])
        self.assertIn("WinError 5", broken_body, broken_body[-2000:])
        self.assertIn("written by another run", broken_body, broken_body[-2000:])
        self.assertTrue([name for name in os.listdir(directory) if name.endswith(".tmp")],
                        "the failed replace leaves its staging file behind: %s" % os.listdir(directory))

    def test_a_transcript_that_cannot_be_streamed_is_named_and_the_verdict_stands(self):
        module = "test_aaa_green"
        repo = harness.make_repo("scene-transcript-locked",
                                 {module + ".py": harness.trivial_module(cases=2)})
        _directory, _scene_path, transcript = scene_landing_for(repo, module)
        os.makedirs(transcript, exist_ok=True)
        proc = harness.run(repo, "-j", "1")
        self.assertEqual(proc.returncode, 0,
                         "a transcript nobody can stream is not this block's verdict: %s"
                         % (proc.stdout + proc.stderr))
        body = harness.result_body(proc)
        self.assertEqual([row["status"] for row in harness.case_rows(body)], ["pass", "pass"], body[-2000:])
        self.assertEqual(harness.account(body)["problems"], [])
        self.assertEqual(death_rows(body), [], body[-2000:])
        named = [line for line in body.splitlines() if line.startswith("[BLOCK-SCENE]")]
        self.assertEqual(len(named), 1, "this block's scenery problem has to be named once: %s" % body[-2000:])
        self.assertIn(module, named[0], named)
        self.assertIn(os.path.basename(transcript), named[0], named)
        self.assertIn("... ok", harness.module_text(body, module), body[-2000:])
        blocks = [record for record in records_of(proc) if record["kind"] == "block"]
        self.assertEqual(len(blocks), 1, blocks)
        self.assertEqual(len(blocks[0]["scene_problems"]), 1, blocks[0])
        self.assertIn(os.path.basename(transcript), blocks[0]["scene_problems"][0], blocks[0])

    def test_a_scene_that_cannot_be_written_is_named_before_the_verdict_disappears(self):
        module = "test_aaa_green"
        repo = harness.make_repo("scene-locked", {module + ".py": harness.trivial_module(cases=2)})
        _directory, scene_path, _transcript = scene_landing_for(repo, module)
        os.makedirs(scene_path, exist_ok=True)
        proc = harness.run(repo, "-j", "1")
        self.assertNotEqual(proc.returncode, 0, proc.stdout)
        body = harness.result_body(proc)
        row = self.assert_death_row(body, module)
        self.assertEqual(row["died_on"], "none", row)
        self.assertIn("[WARN]", row["output"], "the reason has to travel with the block: %s" % row)
        self.assertIn(os.path.basename(scene_path), row["output"], row)
        self.assertIn("could not be written", row["output"], row)
        self.assertIn("[BLOCK-OUTPUT]", body, body[-2000:])
        self.assertIn(os.path.basename(scene_path), harness.module_text(body, module), body[-2000:])

    def test_a_scene_left_by_another_run_is_not_taken_as_this_blocks_account(self):
        module = "test_aaa_green"
        repo = harness.make_repo("scene-stale", {module + ".py": harness.trivial_module(cases=2)})
        _directory, scene_path, _transcript = scene_landing_for(repo, module)
        first = harness.run(repo, "-j", "1")
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        with open(scene_path, "r", encoding="utf-8") as handle:
            first_scene = json.load(handle)
        first_token = first_scene["run_token"]
        self.assertTrue(first_token, "the first run stamped its scene: %s" % first_scene.keys())
        os.chmod(scene_path, stat.S_IREAD)
        self.addCleanup(os.chmod, scene_path, stat.S_IWRITE)
        proc = harness.run(repo, "-j", "1")
        self.assert_the_run_is_not_green(proc)
        body = harness.result_body(proc)
        row = self.assert_death_row(body, module)
        self.assertEqual(row["died_on"], "none", row)
        self.assertFalse([item for item in harness.case_rows(body) if item.get("status") == "pass"],
                         "the previous run's account may not become this run's verdict: %s" % body[-2000:])
        self.assertIn("unknown 1", harness.result_line(proc), harness.result_line(proc))
        self.assertIn("passed 0", harness.result_line(proc), harness.result_line(proc))
        named = [line for line in body.splitlines() if line.startswith("[BLOCK-SCENE]")]
        self.assertEqual(len(named), 1, body[-2000:])
        self.assertIn("written by another run", named[0], named)
        self.assertIn(os.path.basename(scene_path), named[0], named)
        with open(scene_path, "r", encoding="utf-8") as handle:
            self.assertEqual(json.load(handle)["run_token"], first_token,
                             "positive control: that file really was never written by this run")
        blocks = [record for record in records_of(proc) if record["kind"] == "block"]
        self.assertEqual(len(blocks), 1, blocks)
        self.assertIn("written by another run", " ".join(blocks[0]["scene_problems"]), blocks[0])
        harness.patch_repo(repo, [NO_RUN_TOKEN_CHECK])
        broken = harness.run(repo, "-j", "1")
        self.assertEqual(broken.returncode, 0,
                         "without the token check this run takes the previous account as its own: %s"
                         % (broken.stdout + broken.stderr))
        broken_body = harness.result_body(broken)
        self.assertEqual([item.get("status") for item in harness.case_rows(broken_body)], ["pass", "pass"],
                         "the stale account is accepted as this run's (that is the false green): %s"
                         % broken_body[-2000:])
        self.assertIn("passed 2", harness.result_line(broken), harness.result_line(broken))
        self.assertIn("unknown 0", harness.result_line(broken), harness.result_line(broken))
        with open(scene_path, "r", encoding="utf-8") as handle:
            self.assertEqual(json.load(handle)["run_token"], first_token,
                             "the false green came from that stale account: it was never rewritten")

    def test_a_healthy_run_leaves_no_death_row(self):
        repo = harness.make_repo("death-control", {"test_aaa_green.py": harness.trivial_module(cases=2)})
        proc = harness.run(repo, "-j", "2")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        body = harness.result_body(proc)
        self.assertEqual(death_rows(body), [], "a run where nothing died may not leave a death row: %s" % body)
        self.assertNotIn("[BLOCK-DEATH]", body)
        self.assertNotIn("it died", body,
                         "and no naming line may claim a death that did not happen: %s" % body)
        blocks = [record for record in records_of(proc) if record["kind"] == "block"]
        self.assertEqual(len(blocks), 1, blocks)
        self.assertFalse(blocks[0]["dead"], blocks[0])
        self.assertEqual(blocks[0]["died_on"], "-", blocks[0])
        self.assertEqual(blocks[0]["output"], "-", blocks[0])
        self.assertEqual(blocks[0]["scene_problems"], [],
                         "a healthy run really wrote its scenery: %s" % blocks[0])
        self.assertNotIn("[BLOCK-SCENE]", body)
        self.assertTrue(os.path.isfile(blocks[0]["transcript"]), blocks[0])
        with open(blocks[0]["transcript"], "r", encoding="utf-8") as handle:
            self.assertIn("... ok", handle.read(),
                          "a block that ran to the end has its whole transcript on disk")

    def test_the_block_scene_lands_under_the_one_scratch_root(self):
        self.assertEqual(run_all.scene_dir(), tmp_root.tmp_dir(run_all.SCENE_DIRNAME))
        self.assertTrue(run_all.scene_dir().startswith(tmp_root.TEST_TMP + os.sep), run_all.scene_dir())
        scene, transcript = run_all.block_scene_paths(7, "test_aaa_x", "b/2")
        self.assertTrue(scene.startswith(run_all.scene_dir() + os.sep), scene)
        self.assertEqual(run_all.transcript_of(scene), transcript)
        self.assertTrue(os.path.basename(scene).startswith("007-test_aaa_x-"), scene)
        self.assertNotIn("/", os.path.basename(scene).replace("\\", "/"),
                         "a block name may not smuggle a path separator into the landing: %s" % scene)


class OneRecorderTwoProductsTest(unittest.TestCase):

    def test_the_jsonl_is_the_same_run_and_agrees_row_for_row(self):
        repo = harness.make_repo("two-products", {
            "test_aaa.py": harness.trivial_module(cases=2),
            "test_bbb_fail.py": FAILING,
        })
        # 目标调到 1 ms 是为了真的出一次 PERF 记录，否则默认门槛下永远不超。
        proc = harness.run(repo, "-j", "1", env={"MMDM_TEST_PERF_TARGET": "0.001"})
        path = harness.result_path(proc)
        jsonl = run_all.jsonl_path(path)
        self.assertTrue(os.path.isfile(jsonl), jsonl)
        self.assertEqual(os.path.splitext(jsonl)[0], os.path.splitext(path)[0],
                         "both files have to point at the same run (same UTC stamp / tier / job count)")
        records = records_of(proc)
        self.assertEqual({record["kind"] for record in records},
                         {"header", "run", "stage", "module", "block", "perf", "case"})

        text_cases = [(row["module"], row["case"], row["status"])
                      for row in case_rows(harness.result_body(proc))]
        jsonl_cases = [(record["module"], record["case"], record["status"])
                       for record in records if record["kind"] == "case"]
        self.assertEqual(text_cases, jsonl_cases,
                         "the per-case verdicts of the two files have to agree case by case (they come out of the same recorder)")
        text_modules = [row["module"] for row in module_rows(harness.result_body(proc))]
        jsonl_modules = [record["module"] for record in records if record["kind"] == "module"]
        self.assertEqual(text_modules, jsonl_modules)
        text_blocks = [(row["module"], row["block"], int(row["cases"]))
                       for row in block_rows(harness.result_body(proc))]
        jsonl_blocks = [(record["module"], record["block"], record["cases"])
                        for record in records if record["kind"] == "block"]
        self.assertEqual(text_blocks, jsonl_blocks,
                         "the per-block rows of the two files have to agree (they come out of the same recorder)")

    def test_the_three_questions_are_answerable_by_reading_the_jsonl(self):
        repo = harness.make_repo("three-questions", {
            "test_aaa.py": harness.trivial_module(cases=3, sleep=0.4),
            "test_zzz.py": harness.trivial_module(cases=1),
            "test_bbb_fail.py": FAILING,
        })
        proc = harness.run(repo, "-j", "2")
        records = records_of(proc)
        slowest = sorted((record for record in records if record["kind"] == "case"),
                         key=lambda record: -(record["elapsed"] or 0.0))[:3]
        self.assertEqual(len(slowest), 3)
        self.assertGreaterEqual(slowest[0]["elapsed"], slowest[-1]["elapsed"])
        bad = [(record["case"], record["reason"]) for record in records
               if record["kind"] == "case" and record["status"] in ("fail", "error", "skip")]
        self.assertEqual(len(bad), 1, bad)
        self.assertIn("test_case_0", bad[0][0])
        self.assertIn("deliberately red", bad[0][1])
        per_block = {(record["module"], record["block"]): record["elapsed"] for record in records
                     if record["kind"] == "block"}
        self.assertEqual(sorted(per_block),
                         [("test_aaa", run_all.WHOLE_MODULE_BLOCK),
                          ("test_bbb_fail", run_all.WHOLE_MODULE_BLOCK),
                          ("test_zzz", run_all.WHOLE_MODULE_BLOCK)])
        self.assertGreaterEqual(per_block[("test_aaa", run_all.WHOLE_MODULE_BLOCK)],
                                 per_block[("test_zzz", run_all.WHOLE_MODULE_BLOCK)])

# BLOCK-MODULE: block_partition


def block_partition():
    return (
        block("the-file-contract",
              "读数文件的形状那 7 条：contract / header-load / named-failure / sorted / utc-name / "
              "verbose / env-leak 各一棵自己的假仓库，读的是那棵树写下的两份文件；与其余十块不相交。",
              ResultFileContractTest.test_stdout_is_three_summary_lines_and_the_file_carries_the_rest,
              ResultFileContractTest.test_a_hand_written_load_cell_in_the_header_is_red_and_named,
              ResultFileContractTest.test_the_failing_case_is_named_on_stdout_with_its_first_reason_line,
              ResultFileContractTest.test_sections_stay_sorted_when_modules_finish_out_of_order,
              ResultFileContractTest.test_the_result_file_is_utc_named_under_build_test_results,
              ResultFileContractTest.test_verbose_keeps_the_transcript_on_stdout,
              ResultFileContractTest.test_a_module_that_leaves_the_environment_changed_is_a_named_failure),

        block("one-line-per-case",
              "一条用例一行那 3 条：case-rows 那一棵树上跑一趟，另外两条把那一行的形状弄坏（注入的写入端）"
              "—— 都在自己那棵树上，与其余十块不相交。",
              OneLinePerCaseWithAnElapsedTest.test_every_case_is_one_line_with_a_stable_prefix_and_its_own_elapsed,
              OneLinePerCaseWithAnElapsedTest.test_a_failure_and_its_first_reason_are_greppable_on_that_one_line,
              OneLinePerCaseWithAnElapsedTest.test_dropping_one_case_elapsed_makes_the_shape_judgement_red_and_names_it),

        block("the-case-account",
              "逐条判决那本账那 8 条：account-<形状> 各一棵自己的假仓库（普通 / 子测试 / 类级跳过 / "
              "模块级跳过 / 类级出错 / 崩了 / 归不到用例的那一条），彼此不相交，与其余十块也不相交。",
              TheCaseAccountIsTheRunCountsTest.test_a_normal_run_has_exactly_one_line_per_verdict,
              TheCaseAccountIsTheRunCountsTest.test_a_subtest_failure_lands_on_its_own_cases_line,
              TheCaseAccountIsTheRunCountsTest.test_two_failing_subtests_are_one_failing_case,
              TheCaseAccountIsTheRunCountsTest.test_a_case_nobody_judged_does_not_pose_as_a_pass,
              TheCaseAccountIsTheRunCountsTest.test_a_class_level_skip_lands_on_every_case_of_that_class,
              TheCaseAccountIsTheRunCountsTest.test_a_module_level_skip_lands_on_every_case_of_that_module,
              TheCaseAccountIsTheRunCountsTest.test_a_class_level_error_lands_on_every_case_of_that_class,
              TheCaseAccountIsTheRunCountsTest.test_a_verdict_that_belongs_to_no_case_is_named_and_voids_that_block),

        block("the-elapsed-fields",
              "耗时那两格（整跑 / 块 / 前置阶段都带自己的耗时，前置阶段真跑时那一格不许被抹掉）："
              "elapsed 与 elapsed-stage 两棵自己的假仓库，与其余十块不相交。",
              TimingsAreAllInTheFileTest.test_the_run_the_blocks_and_the_stage_all_carry_their_elapsed,
              TimingsAreAllInTheFileTest.test_the_stage_row_keeps_its_elapsed_when_the_stage_actually_ran),

        block("the-death-scene",
              "块死掉留下的现场那 13 条：death-<形状> / scene-<形状> 各一棵自己的假仓库（死在某一例、"
              "没交回清单、正常退出但没写、未捕获异常、并发两趟的同一份现场、不许删的持有者、写不进去的"
              "现场、上一次跑留下的现场不许冒领），一条一树，与其余十块不相交。",
              ADeadBlockLeavesAReadableSceneTest.test_a_case_it_died_in_names_the_case_the_code_and_the_transcript,
              ADeadBlockLeavesAReadableSceneTest.test_a_block_that_never_hands_back_its_case_list_is_named,
              ADeadBlockLeavesAReadableSceneTest.test_a_normal_exit_after_the_case_list_is_recorded_as_a_death,
              ADeadBlockLeavesAReadableSceneTest.test_an_uncaught_exception_keeps_its_traceback_and_the_case_list,
              ADeadBlockLeavesAReadableSceneTest.test_both_result_files_carry_the_same_death_scene,
              ADeadBlockLeavesAReadableSceneTest.test_a_block_that_dies_before_writing_anything_is_not_given_a_stale_scene,
              ADeadBlockLeavesAReadableSceneTest.test_the_death_scene_does_not_change_with_the_job_count,
              ADeadBlockLeavesAReadableSceneTest.test_a_holder_that_denies_delete_does_not_kill_the_block,
              ADeadBlockLeavesAReadableSceneTest.test_a_transcript_that_cannot_be_streamed_is_named_and_the_verdict_stands,
              ADeadBlockLeavesAReadableSceneTest.test_a_scene_that_cannot_be_written_is_named_before_the_verdict_disappears,
              ADeadBlockLeavesAReadableSceneTest.test_a_scene_left_by_another_run_is_not_taken_as_this_blocks_account,
              ADeadBlockLeavesAReadableSceneTest.test_a_healthy_run_leaves_no_death_row,
              ADeadBlockLeavesAReadableSceneTest.test_the_block_scene_lands_under_the_one_scratch_root),

        block("two-products-one-recorder",
              "同一批记录器调用渲染的两份产物（two-products / three-questions 各一棵自己的树），与其余"
              "十块不相交。",
              OneRecorderTwoProductsTest.test_the_jsonl_is_the_same_run_and_agrees_row_for_row,
              OneRecorderTwoProductsTest.test_the_three_questions_are_answerable_by_reading_the_jsonl),
    )


if __name__ == "__main__":
    unittest.main(verbosity=2)
