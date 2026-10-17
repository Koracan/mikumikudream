#!/usr/bin/env python3
# SELF-TEST-MODULE: tests/run_all.py -- the result file shape
"""结果文件里**有什么**：一条用例一行 + 稳定前缀 + 耗时，外加一份机器可读的（同源）。

这一族钉的是**用户看得见的契约**（文件里那几段、那几行长什么样），所以「钉旧形状」的那几条在
票 18 里被改成钉新形状，而不是另起一套 —— 两套形状必然漂。

正控：一次正常的跑（绿 / 跳 / 红各一条）产出下面这些形状。
反证：
  * 把某条用例的耗时字段抽掉 ⇒ 读那个字段的判定必须**红**并点名是哪个模块哪条用例；
  * 某个模块的窗口冷启次数被抬过预算 ⇒ 整跑红、那个模块的结论作废、结果文件点名它
    （那一族在 test_run_all_cold_start_budget.py 里）。

**[CASE] 行的账与 [RUN] 的五个计数是同一份账**（TheCaseAccountIsTheRunCountsTest）：按 [CASE] 行
grep 判决不会漏、也不会多。子测试的判决属于**外层用例**（它自己那一行），块/模块的结论作废时块内
用例逐条记 not-run / unknown，异配置产物那一块的行记 not-run —— 一条用例的判决**只**由这两件事决定。

**死得看得见**（票 load/02，ADeadBlockLeavesAReadableSceneTest）：一个块非零退出 / 被杀 / 连用例清单
都没交回来时，结果文件里留下能查的现场 —— 退出码、**捕获到的输出**、死在**哪一例**、以及那一块的
**转录**（落点是唯一那个 scratch 根，整跑不删它）。现场不是问出来的：块自己**边跑边写**（[BLOCK-DEATH]
紧跟在它自己的 [BLOCK] 行后面，人读与机读孪生两份里是同一批字段），所以被硬杀的那一块也点得出死在
哪一例。反证按**构造的死法**做（自杀 / 硬杀 / 普通退出 / 未捕获异常 / 丢了清单各一种），不靠造负载。

**现场那条写盘的路**（这条线的回归修复）：现场**就地**写（截断 + 一次写 + flush），不 tmp + os.replace ——
MoveFileEx(REPLACE_EXISTING) 要目标名字的 delete 权限，而 build/test-tmp/run-all/ 这种**长期**目录里
indexer / AV 随手一按就给它 PermissionError: [WinError 5]；现场每跑一条用例重写一次（一趟几千次），
撞上一次就把整块带走（那次自检档与快档的回归就是这个）。写盘失败**不杀块**（那件事不许变成判决），
但要被点名（[BLOCK-SCENE] / scene_problems）；而「块交回它那份账」的唯一通道就是这份现场，所以父进程
还**只认带着这一趟身份的那一份**（run_token）—— 否则上一趟留在同一个名字上的现场会被当成这一趟的账，
那是一条**假绿**。两条各有自己的反证，就在下面那两条判据里（把旧写法 / 那把守卫注入回去 ⇒ 红）。

这一份判的是文件里**有什么**。「写这份读数的那一趟跑自己的形状与身份」（头部那几格、跑标签与射程、
这一次产出了什么、模块与块那两笔账）是另一半，住在 tests/test_run_all_result_file_header.py；夹具
（读那几行 / 造那棵树 / 那两条注入臂）两半共用，住在 tests/run_all_result_file_support.py。
"""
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
from run_all import block  # noqa: E402 —— 块声明的唯一入口（声明住在模块源码里）
import run_all_harness as harness  # noqa: E402
import tmp_root           # noqa: E402 —— 那个 scratch 根的唯一实现（票 load/02 的落点判据读它）

from run_all_result_file_support import (  # noqa: E402 —— 夹具只有那一份实现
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


#: 一条 [RUN] 行：**形状没变**（票 load/03 没往这一行加格子 —— 它的七个格子是两个独立读者按行首
#: 行尾锚定的字段表：tests/run_all_harness.py 数五个计数，tools/test_readings.py 另有一份）。
#: 「这一次产出了什么」住在**头部**那一格 verdict = （见 HEADER_VERDICT 与 header_verdict）。
RUN_ROW = re.compile(r"^\[RUN\] tier=(?P<tier>\S+) jobs=(?P<jobs>\S+) elapsed=(?P<elapsed>\S+) "
                     r"cases=(?P<cases>\d+) pass=(?P<pass>\d+) fail=(?P<fail>\d+) "
                     r"error=(?P<error>\d+) skip=(?P<skip>\d+) unknown=(?P<unknown>\d+)$")
STAGE_ROW = re.compile(r"^\[STAGE\] name=(?P<name>\S+) ran=(?P<ran>[01]) rc=(?P<rc>\S+) "
                       r"elapsed=(?P<elapsed>\S+) command=(?P<command>.*?) why=(?P<why>.*)$")


#: 反证臂：把「只认这一趟写的现场」那一步拿掉（注入）—— 于是上一趟留下那份账会被照单收下。
NO_RUN_TOKEN_CHECK = (
    '    if report and report.get("run_token") != run_token:',
    '    if False:      # 反证臂：不认这一趟的身份')


#: 反证臂：把**旧的**写法（tmp + os.replace）注入回假仓库里那份 runner —— 它正是那次自检档回归。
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
        """反证（票 load/04）：把「load= 由人写一句」那一格注入回文件头 ⇒ 判据必须红并点名它。

        负载声明退场之后，结果文件头里**不许**再有那样一格 —— 这一条就是那句话的会红路径：
        注入回去的那一格还是 runner 自己渲染的（改的是它自己那一行），不是本模块拼的文本。
        """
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
        fail_lines = [line for line in harness.stdout_lines(proc) if line.startswith("[FAIL] ")]
        self.assertEqual(len(fail_lines), 1, fail_lines)
        self.assertIn("test_case_0", fail_lines[0])
        self.assertIn("deliberately red: this case is supposed to fail", fail_lines[0])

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
    """第 2 项的正控 + 反证：一条用例一行、带稳定前缀、**带耗时**。"""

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
        #   三个问题里最容易答的那个：这次哪条用例最慢 —— 按那一行里的耗时就能排出来。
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
        """反证：把某条用例的耗时字段抽掉 ⇒ 那条判定必须红，并点名是哪个模块哪条用例。"""
        proc = harness.run(self.green_repo(), "-j", "1")
        rows = case_rows(harness.result_body(proc))
        self.assertEqual(case_row_problems(rows, 5), [], "positive control: it was green before the change")
        victim = next(row for row in rows if row["status"] == "pass")
        #   抽掉那一格的**值**（`elapsed=` 后面空了）—— 与「字段被摘掉」同一种坏法。
        broken = [dict(row, elapsed="") if row is victim else row for row in rows]
        problems = case_row_problems(broken, 5)
        self.assertTrue(problems, "after removing one case\'s elapsed this criterion is still green => it spins on nothing")
        self.assertIn(victim["module"], " ".join(problems))
        self.assertIn(victim["case"], " ".join(problems))
        #   整行被摘掉也是同一种坏法（一条用例不再有一行）：行数对不上，同样红。
        self.assertTrue(case_row_problems([row for row in rows if row is not victim], 5),
                        "one [CASE] line short must go red too")


#: 一个用例里带子测试的假模块：子测试的失败 / 出错 / 跳过都是**外层用例**的判决，各一条 [CASE] 行。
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

#: 一条用例里**两个**子测试失败（i=1 那条是真的过的）：它仍然只是**一条**失败的用例
#: （一行、一个计数），而两条失败各自那句理由照旧在转录里（证据不许因为并账就少一条）。
SUBTEST_FAILS_THREE_TIMES = '''import unittest


class ManySubTestsTest(unittest.TestCase):
    def test_case_0(self):
        for i in (1, 2, 3):
            with self.subTest(i=i):
                self.assertEqual(i, 1)

    def test_case_1(self):
        self.assertTrue(True)
'''

#: 一层的**前提**不在：unittest 把 setUpClass / setUpModule 的结论也当一条判决交回来，
#: 名字是 `setUpClass (mod.Class)` 这种 holder —— 它管的是那一层的**所有**用例（那一层整个没跑）。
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

#: 模块级的前提（setUpModule）：unittest 的 holder 管的是这个模块的**所有**用例。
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
    """**按 [CASE] 行 grep 判决不会漏**：[CASE] 的账与 [RUN] 的五个计数是同一份账。

    这一族钉的是那条 bug：一个用例里的子测试失败时，worker 记下的名字是子测试的名字
    （外层用例名 + 「 (i=2)」），而那个名字不在收集名单里 —— 按名字查判决的那一层于是把它当成
    「没有判决的用例 = 通过」，[RUN] 说 fail=1 而 2365 条 [CASE] 行里 0 条 status=fail。
    同样的形态还有：一条用例里多个子测试失败（计数按子测试数、行只有一条）、一层的 setUpClass /
    setUpModule 的结论（holder 的名字不是用例名，它管的是那一层的**所有**用例）、块/模块的结论作废
    （unknown 涨、行却说通过）、worker 崩了（行却说通过）、以及一条**落不到任何用例上**的判决。
    """

    def assert_account_closes(self, proc):
        """[RUN] 数出来的每一个判决都要有它自己的一行，一行也不许多、取值也不能是别的词。"""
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
        #   出错与跳过同样落在外层用例上（同一条缝上的另外两半）。
        self.assertEqual(rows["test_aaa_subtests.SubTestProbeTest.test_case_errors_inside_a_subtest"]["status"],
                         "error", rows)
        self.assertEqual(rows["test_aaa_subtests.SubTestProbeTest.test_case_skips_inside_a_subtest"]["status"],
                         "skip", rows)
        self.assertEqual(rows["test_aaa_subtests.SubTestProbeTest.test_case_is_plainly_green"]["status"],
                         "pass", rows)
        #   子测试的那句理由照旧逐条在转录里点名（账并回了外层用例，证据一条不少）。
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
        #   票 load/03：这一跑**没有判定过**那两条用例，也没有一条 fail/error ⇒ 「没产出判定」自己的码。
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
        """一条用例一行的账只有在「每条记下的判决都属于某条用例」时才闭合。

        这一条是那条 bug 的**通用形态**（子测试的名字、虚构用例的名字都曾落在这里）：判决既不许被
        悄悄丢掉，也不许凭空多出一行。它让**那一块**的结论作废，并逐条点名 —— 名字与理由都在。
        """
        repo = harness.make_repo("account-unattributed", {"test_aaa_subtests.py": SUBTEST_VERDICTS},
                                 edits=[('        return [verdict_record(subtest[0], subtest[1], reason)]',
                                         '        return [verdict_record("test_aaa_subtests.SubTestProbeTest.test_nobody",'
                                         ' subtest[1], reason)]')])
        proc = harness.run(repo, "-j", "1")
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, run_all.RUN_EXIT_NO_VERDICT, blob)
        self.assertIn("test_aaa_subtests.SubTestProbeTest.test_nobody", blob,
                      "the verdict that landed on no case has to be named: %s" % blob)
        self.assertIn("2 != 1", blob, "its own reason has to be named too: %s" % blob)
        rows = self.rows_of(proc)
        self.assertEqual({row["status"] for row in rows.values()}, {"unknown"},
                         "the block whose account cannot be closed is void, case by case: %s" % rows)
        self.assert_account_closes(proc)


class TimingsAreAllInTheFileTest(unittest.TestCase):
    """整跑 / 逐**块** / 前置阶段三档耗时都在文件里。

    模块行**不带**耗时 —— 这是本票一处**有意的契约改动**：块并发之后「模块耗时」不再是一个
    时长（是 max？是 span？是求和？都没有意义），所以耗时归到每块那一行，模块行改成带块数。
    """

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
        #   名单要与那一行 [STAGE] 同源：消费者模块名取自 runner 自己那张表
        #   （不是这里手抄一份），否则这条判据在判一份副本）。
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


#: 一个**在收到用例清单之前**就死掉的假模块：import 时先往 **stdout** 打一行（父进程捕获到的
#: 那一份输出里就该有它 —— stdout 今天从来没用过），然后立刻 os._exit(4)（连 flush 都不做）。
#: 走的就是**今天零覆盖**的那条路：`--_report` 从来没被写过。
LOST_CASE_LIST = '''import os
import sys

print("this module dies before the runner can hand back any case list")
sys.stdout.flush()
os._exit(4)
'''

#: 两条**注入的死法**（改假仓库里 runner 的副本）：块把用例清单交出去**之后**，一次走普通退出
#: （rc=7、什么也不打印），一次抛一个没人接的异常（rc=1、traceback 落在 stderr 上）。
#: 为什么要注入：这两条路在真实模块里就是「交完清单之后、跑用例之前」死掉，而那条缝没有别的
#: 构造办法 —— 注入的是**死法**，判据判的仍然是 runner 对这一死法的记录。
NORMAL_EXIT_AFTER_THE_SCENE = (
    "    scene.start(payload)\n",
    "    scene.start(payload)\n"
    "    #   反证臂：清单已经交出去了，然后这一块走**普通退出**这条路死掉。\n"
    "    import sys as _the_arm\n"
    "    _the_arm.exit(7)\n")

#: 反证臂：这一块**一起来就死**（连自己那份现场都还没开出来）—— 注入到 worker 的第一行。
DIES_AT_ITS_VERY_START = (
    "def worker_main(args):\n    index, total = parse_shard(args._shard)",
    "def worker_main(args):\n"
    "    #   反证臂：这一块在写下任何东西之前就死。\n"
    "    raise SystemExit(9)\n"
    "    index, total = parse_shard(args._shard)")

UNCAUGHT_AFTER_THE_SCENE = (
    "    scene.start(payload)\n",
    "    scene.start(payload)\n"
    "    #   反证臂：清单已经交出去了，然后这一块抛一个**没人接的异常**。\n"
    "    raise RuntimeError(\"this block dies right after it handed back its case list\")\n")


class ADeadBlockLeavesAReadableSceneTest(unittest.TestCase):
    """非零退出 / 被杀 / 丢了清单 ⇒ 结果文件里留下**能查的现场**（票 load/02）。

    **不看负载**：这里的死法全是**按构造**开出来的 —— 一条用例自己 os._exit、停滞检测到界把卡住的
    那一块收走（在 test_run_all_blocks 那一族里）、把 runner 的副本改成「交完清单就普通退出 / 抛异常」、
    一条 import 到一半就死的假模块；没有一条判据掐时间，也没有一条要机器忙起来才红。

    每一臂读的都是**同一份东西**：真 runner 落下的两份结果文件（人读的那份 + .jsonl 那份），加上块
    自己写在**唯一那个 scratch 根**下的现场（.json 与人读的 .transcript.txt）。现场不是问出来的：块
    边跑边写，所以被硬杀的那一块也点得出死在哪一例。

    这五臂各自把「把新代码拿掉会怎样」说清：没有这一族的实现时，[BLOCK-DEATH] 那一行、块自己那份
    现场文件、以及「它死在哪一例」都不存在 ⇒ 这几条当场红并点名缺的是哪一样。**正控**是另一头：
    一次好好的跑**不许**留下这一行（否则这一族只是在数一行总会出现的字）。
    """

    def assert_death_row(self, body, module):
        rows = death_row_of(body, module)
        self.assertEqual(len(rows), 1,
                         "a block that died needs exactly one [BLOCK-DEATH] row: %s" % body[-3000:])
        self.assertNotIn("raw", rows[0], "this row is not shaped like a [BLOCK-DEATH] row: %s" % rows[0])
        return rows[0]

    def assert_the_run_is_not_green(self, proc):
        """这一跑不许看起来像绿。

        **退出码的取值**不在这里判：把「一次没有人判过」与「判出产品红」在码上分开是票 load/03 的
        事（它会多给一个自己的码）。这一族只要求它不是 0，并且汇总行里真的数出了未判定。
        """
        self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("unknown ", harness.result_line(proc), harness.result_line(proc))

    def test_a_case_it_died_in_names_the_case_the_code_and_the_transcript(self):
        """自杀：一条用例里 os._exit ⇒ 退出码、死在**哪一例**、以及那一块的转录都在。"""
        repo = harness.make_repo("death-selfkill", {"test_aaa_crash.py": CRASHING_CASE})
        proc = harness.run(repo, "-j", "1")
        self.assert_the_run_is_not_green(proc)
        body = harness.result_body(proc)
        row = self.assert_death_row(body, "test_aaa_crash")
        self.assertEqual(row["rc"], "3", row)
        self.assertEqual(row["block"], run_all.WHOLE_MODULE_BLOCK, row)
        self.assertEqual(row["died_on"], "test_aaa_crash.CrashProbeTest.test_case_1",
                         "the block's own scene says which case it was on when it died: %s" % row)
        #   转录：落点在**唯一那个 scratch 根**下、跑完之后**还在**，而且里面就是它死前写下的东西。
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
        #   人读那份里贴了转录的尾巴，并点名它死在哪一例（同一句话也是 [CASE] 行上的那个理由）。
        self.assertIn("[BLOCK-TRANSCRIPT]", body, body[-3000:])
        naming = "worker 1 died with rc=3; it died while it was on test_aaa_crash.CrashProbeTest.test_case_1"
        self.assertIn(naming, body, body[-3000:])
        self.assertIn(naming, proc.stdout, proc.stdout)
        #   账照旧闭合：清单交回来了 ⇒ 那两条用例逐条记未判定（一条也不许说「通过」）。
        self.assertEqual(harness.account(body)["problems"], [])
        self.assertEqual([item["status"] for item in harness.case_rows(body)], ["unknown", "unknown"])

    def test_a_block_that_never_hands_back_its_case_list_is_named(self):
        """**今天零覆盖**的那条路：块在交出用例清单之前就死（--_report 从来没被写过）。

        它留下的四样：退出码、**捕获到的输出**（stdout 上那一行 —— stdout 今天从来不用）、「没有清单」
        这件事的点名、以及「一例都点不了名」（died_on=none）。
        """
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
        #   文件里点名「没有清单」这件事（这一块的用例一条都没有 —— 不是「零条通过」）。
        self.assertIn("the case list was not handed back", body, body[-3000:])
        #   转录的**落点**照旧在：块一起来就把它建出来了（哪怕这一块死在收到清单之前，那时它是空的）。
        self.assertTrue(os.path.isfile(row["transcript"]), row)
        #   这一块**不许**长得像一块跑过的块：一条用例都没交回来的模块不是绿的。
        self.assertNotIn("status=pass", harness.module_text(body, "test_aaa_gonepy"), body[-2000:])
        #   **丢了清单也要记账闭合**（票 load/03）：那一条未判定有它自己的 [CASE] 行（名字点的是
        #   这一块与「没有清单」这件事），于是 [RUN] cases= 与五个计数对得上 —— 从前 cases=0 而
        #   unknown=1，读文件的人会把这笔不对称当成产品问题查。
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
        #   而**这一跑产出了什么**在文件里与 stdout 上都说得出来（票 load/03）。
        self.assertIn("verdict = no-verdict", body, body[:2000])
        self.assertIn("this run produced no verdict", harness.result_line(proc), harness.result_line(proc))

    def test_a_normal_exit_after_the_case_list_is_recorded_as_a_death(self):
        """普通退出（rc=7）：清单交出去了，死在两条用例之间 —— 现场照旧有，一例都没开始。"""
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
        #   清单交回来了 ⇒ 那两条用例逐条记未判定（不是 not-run、更不是通过）。
        self.assertEqual([item["status"] for item in harness.case_rows(body)], ["unknown", "unknown"])
        self.assertIn("worker 1 died with rc=7", body, body[-2000:])

    def test_an_uncaught_exception_keeps_its_traceback_and_the_case_list(self):
        """未捕获的异常：rc 与 traceback（**stderr** 上那一份）都留在文件里。

        这一臂判的正是「捕获到的输出」里 stderr 那一股：它死在用例之外，所以那一块自己的转录是空的，
        现场只剩父进程手上这一份。
        """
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
        """人读与机读**孪生**两份里是同一批字段（同一个 record() 的两种渲染）。"""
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
        """盲区：**上一趟**留下的同名转录不许被当成这一趟的现场（指针不许撒谎）。

        第一趟：好好的跑，于是 <那个落点>.transcript.txt 留在磁盘上。
        第二趟：**同一个假仓库、同一个落点名**，只是 runner 的副本被改成「这一块一起来就死」
        （它连自己那份现场都没开出来）⇒ 结果文件里那一格必须是「没有」，而不是上一趟那个文件。
        """
        repo = harness.make_repo("death-stale", {"test_aaa_green.py": harness.trivial_module(cases=1)})
        first = harness.run(repo, "-j", "1")
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        blocks = [record for record in records_of(first) if record["kind"] == "block"]
        self.assertEqual(len(blocks), 1, blocks)
        stale = blocks[0]["transcript"]
        self.assertTrue(os.path.isfile(stale), "positive control: the first run left that file: %s" % blocks)
        #   第二次跑之前，把那个文件的内容改掉：这一趟要是又把它当现场，下面读得出来。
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
        """「留下了什么」不跟并行度变：同一个块，-j 1 与 -j 2 下留下同一份现场。

        （一个块**在什么时候**被杀当然与负载有关 —— 那是停滞检测判的事；而它**留下了什么**：退出码、
        死在哪一例、捕获到的输出、转录的落点，都是那个块自己的事实，不许跟着 -j 走。）
        """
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
        """把现场那个文件**按住**（像 indexer / AV：允许读允许写、就是不给 delete）—— 块照旧跑完。

        这一臂是那次自检档回归的**构造版**：那时用的是 tmp + os.replace，而
        MoveFileEx(REPLACE_EXISTING) 要拿到目标名字的 delete 权限，一个普通 open(..., "rb") 的
        持有者恰好不给它 ⇒ PermissionError: [WinError 5]；而这条腿每跑一条用例走一次（一趟几千次），
        于是「这台机器上谁按着那个文件」变成了这一块的判决。

        **反证就在这条判据里**：同一个假仓库、同一个持有者，把 tmp + os.replace 注入回 runner 的
        副本 ⇒ 那一块必须当场死（rc≠0、判词里是 WinError 5、落点旁边留下 .tmp）—— 于是这一条判据
        真能红，且红的就是那次回归的形状。
        """
        module = "test_aaa_green"
        repo = harness.make_repo("scene-held", {module + ".py": harness.trivial_module(cases=2)})
        directory, scene_path, _transcript = scene_landing_for(repo, module)
        with open(scene_path, "w", encoding="utf-8") as handle:
            handle.write('{"status": "stale"}')
        holder = open(scene_path, "rb")          # 允许读允许写、不给 delete：watcher / AV 的普通持有
        self.addCleanup(holder.close)
        proc = harness.run(repo, "-j", "1")
        self.assertEqual(proc.returncode, 0,
                         "who is holding that file is not this block's verdict: %s" % (proc.stdout + proc.stderr))
        body = harness.result_body(proc)
        self.assertEqual(death_rows(body), [], body[-2000:])
        self.assertEqual(harness.account(body)["problems"], [])
        #   现场**就地**写成了这一块最后的账（一个 tmp + rename 的写法在这里根本写不动）。
        with open(scene_path, "r", encoding="utf-8") as handle:
            scene = json.load(handle)
        self.assertEqual(scene["status"], "done", scene.keys())
        self.assertEqual(scene["run"], 2, scene)
        self.assertEqual(len(scene["cases"]), 2, scene)
        self.assertEqual(scene["scene_problems"], [], scene)
        self.assertEqual([name for name in os.listdir(directory) if name.endswith(".tmp")], [],
                         "an atomic replace would have left its staging file behind")
        #   ---- 反证：把旧的写法注入回去 ⇒ 同一臂必须红 ----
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
        """转录那个落点写不进去 ⇒ 块照旧跑、那些用例的判决照旧算它自己的，而这件事被**点名**。

        今天结果文件里那句是 [BLOCK-SCENE]（人读那份）与 block 记录上的 scene_problems（机读那份）：
        「一台机器当时按着哪个文件」是这台机器的事，不是这些用例判什么 —— 所以它不改变任何判决，
        也不许无声无息（这一条就是那句话会红的反证）。
        """
        module = "test_aaa_green"
        repo = harness.make_repo("scene-transcript-locked",
                                 {module + ".py": harness.trivial_module(cases=2)})
        _directory, _scene_path, transcript = scene_landing_for(repo, module)
        os.makedirs(transcript, exist_ok=True)      # 用**目录**占住那个落点：一个字节也写不进去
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
        #   那份转录**没有被丢掉**：它照旧从交回去的那份账里进结果文件（只是没有流式落盘那一半）。
        self.assertIn("... ok", harness.module_text(body, module), body[-2000:])
        #   孪生那份带着同一个事实（同一个 record() 的两种渲染）。
        blocks = [record for record in records_of(proc) if record["kind"] == "block"]
        self.assertEqual(len(blocks), 1, blocks)
        self.assertEqual(len(blocks[0]["scene_problems"]), 1, blocks[0])
        self.assertIn(os.path.basename(transcript), blocks[0]["scene_problems"][0], blocks[0])

    def test_a_scene_that_cannot_be_written_is_named_before_the_verdict_disappears(self):
        """现场那个落点一个字节也写不进去（最坏的一格）：判决确实没了，但**原因被点名**。

        这一格的边界要写清楚：块交回它那份账的**唯一**通道就是这份现场，所以它写不出去时这一块确实
        没有判决（记未判定、整跑红）—— 那是诚实的，不许编一个判决出来。这一条判的是**不许静默**：
        结果文件里读得到是谁、哪个落点、哪一个 OSError。
        """
        module = "test_aaa_green"
        repo = harness.make_repo("scene-locked", {module + ".py": harness.trivial_module(cases=2)})
        _directory, scene_path, _transcript = scene_landing_for(repo, module)
        os.makedirs(scene_path, exist_ok=True)      # 现场那个落点被一个**目录**占着
        proc = harness.run(repo, "-j", "1")
        self.assertNotEqual(proc.returncode, 0, proc.stdout)
        body = harness.result_body(proc)
        row = self.assert_death_row(body, module)
        self.assertEqual(row["died_on"], "none", row)
        self.assertIn("[WARN]", row["output"], "the reason has to travel with the block: %s" % row)
        self.assertIn(os.path.basename(scene_path), row["output"], row)
        self.assertIn("could not be written", row["output"], row)
        #   同一句话在那一块那一段里也读得到（捕获到的输出整段贴在 [BLOCK-OUTPUT] 下）。
        self.assertIn("[BLOCK-OUTPUT]", body, body[-2000:])
        self.assertIn(os.path.basename(scene_path), harness.module_text(body, module), body[-2000:])

    def test_a_scene_left_by_another_run_is_not_taken_as_this_blocks_account(self):
        """上一趟留在同一个名字上的现场**不许**被当成这一趟的账 —— 那是**假绿**（别人那一趟的判决）。

        构造（不靠撞时机）：第一趟好好的跑，落点上就是它那份账 ⇒ 把那个文件设成**只读**
        （这一趟写不进去、也删不掉，可是**读**得出来 —— 与「有人按着那个名字」同形）⇒ 第二趟：
        这一块必须按「什么都没交回来」记（未判定），并点名说清「磁盘上那一份不是这一趟写的」。

        **反证就在这条判据里**：同一个假仓库、同一个只读文件，把「只认这一趟写的现场」那一步拿掉
        （注入）⇒ 这一趟就把上一趟那份账照单收下、报出 2 条通过；而磁盘上那个文件从头到尾没被这一趟
        写过（下面断言它的 run token 一字未变）—— 那正是这条守卫要拦住的东西。
        """
        module = "test_aaa_green"
        repo = harness.make_repo("scene-stale", {module + ".py": harness.trivial_module(cases=2)})
        _directory, scene_path, _transcript = scene_landing_for(repo, module)
        first = harness.run(repo, "-j", "1")
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        with open(scene_path, "r", encoding="utf-8") as handle:
            first_scene = json.load(handle)
        first_token = first_scene["run_token"]
        self.assertTrue(first_token, "the first run stamped its scene: %s" % first_scene.keys())
        os.chmod(scene_path, stat.S_IREAD)          # 只读：写得进不来、删不掉、读得到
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
        #   ---- 反证：把「只认这一趟的身份」拿掉 ⇒ 上一趟那份账被照单收下（假绿）----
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
        """正控：一次**好好的跑**没有 [BLOCK-DEATH] 那一行，而每一块的那几格都是「没死」的形状。

        这一半是这一族有牙的前提：那一行只在块真的死掉时出现，不是每块都印一遍的装饰。
        """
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
        #   而它自己那份现场与转录**照旧**在（活着的块也把现场留在那儿：死法是**跑的时候**才发生的）。
        self.assertTrue(os.path.isfile(blocks[0]["transcript"]), blocks[0])
        with open(blocks[0]["transcript"], "r", encoding="utf-8") as handle:
            self.assertIn("... ok", handle.read(),
                          "a block that ran to the end has its whole transcript on disk")

    def test_the_block_scene_lands_under_the_one_scratch_root(self):
        """落点与既有那**唯一**一处 scratch 根一致：tests/tmp_root.py 是它的唯一实现。"""
        self.assertEqual(run_all.scene_dir(), tmp_root.tmp_dir(run_all.SCENE_DIRNAME))
        self.assertTrue(run_all.scene_dir().startswith(tmp_root.TEST_TMP + os.sep), run_all.scene_dir())
        scene, transcript = run_all.block_scene_paths(7, "test_aaa_x", "b/2")
        self.assertTrue(scene.startswith(run_all.scene_dir() + os.sep), scene)
        self.assertEqual(run_all.transcript_of(scene), transcript)
        self.assertTrue(os.path.basename(scene).startswith("007-test_aaa_x-"), scene)
        self.assertNotIn("/", os.path.basename(scene).replace("\\", "/"),
                         "a block name may not smuggle a path separator into the landing: %s" % scene)


class OneRecorderTwoProductsTest(unittest.TestCase):
    """机器可读的那一份与给人看的那一份由**同一个记录器**产出（不许两处各拼一份字符串）。"""

    def test_the_jsonl_is_the_same_run_and_agrees_row_for_row(self):
        repo = harness.make_repo("two-products", {
            "test_aaa.py": harness.trivial_module(cases=2),
            "test_bbb_fail.py": FAILING,
        })
        #   票 06 有意同步：把目标调到 1ms，让这一次**真的**出 PERF 记录，于是「记录种类集合」
        #   （它钉的是**精确**集合，不是一份拷贝）也顺带钉住 kind:"perf" 这一个新种类。
        #   没有这一步，这一族里唯一会看见 [PERF] 的一次运行根本不存在（默认门槛下假模块
        #   永远不超），新种类就永远钉不到。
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
        #   块行同样对称：[BLOCK] 与 JSONL 的 block 记录是同一批 record() 的两种渲染。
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
        #   ① 这次哪 10 条用例最慢
        slowest = sorted((record for record in records if record["kind"] == "case"),
                         key=lambda record: -(record["elapsed"] or 0.0))[:3]
        self.assertEqual(len(slowest), 3)
        self.assertGreaterEqual(slowest[0]["elapsed"], slowest[-1]["elapsed"])
        #   ② 哪些用例失败/跳过、第一条理由是什么
        bad = [(record["case"], record["reason"]) for record in records
               if record["kind"] == "case" and record["status"] in ("fail", "error", "skip")]
        self.assertEqual(len(bad), 1, bad)
        self.assertIn("test_case_0", bad[0][0])
        self.assertIn("deliberately red", bad[0][1])
        #   ③ 逐**块**耗时（模块行不再有耗时：块并发之后它不再是一个时长）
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
    """本模块的 35 条用例划成六块（一个类一块）：读数文件里**有什么**。

    这份声明只说**独立性**（哪些用例可以重叠），不说调度 —— 块数固定是六、不跟随 -j。
    它跑在规划阶段，所以**纯且廉价**：没有进程、没有文件，只有方法对象引用（改名 / 删用例会在这里
    当场炸）与每块一条理由。

    六块为什么彼此独立：每一条用例自己造**一棵**假仓库（build/test-tmp/run-all 下按用例名分的
    子目录，见 harness.make_repo），点在它自己那棵树上跑一趟整跑，读那棵树自己写下的两份读数；
    本模块没有 setUpClass / setUpModule，也没有模块级的可变缓存，两个用例之间没有同名的那棵树。
    整跑的锁认的是**那棵假仓库自己**的 build/test-tmp，所以每棵假仓库一把锁、互不相干。最贵的那块
    （块死掉留下的现场那十三条）自己那十几棵树各是各的，彼此与其余五块都不相交。
    """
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
