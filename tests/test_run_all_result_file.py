#!/usr/bin/env python3
# SELF-TEST-MODULE: tests/run_all.py -- the result file shape
"""结果文件的形状：**一条用例一行 + 稳定前缀 + 耗时**，外加一份机器可读的（同源）。

这一族钉的是**用户看得见的契约**（文件里那几段、那几行长什么样），所以「钉旧形状」的那几条在
票 18 里被改成钉新形状，而不是另起一套 —— 两套形状必然漂。

正控：一次正常的跑（绿 / 跳 / 红各一条）产出下面这些形状。
反证：
  * 把某条用例的耗时字段抽掉 ⇒ 读那个字段的判定必须**红**并点名是哪个模块哪条用例；
  * 某个模块的窗口冷启次数被抬过预算 ⇒ 整跑红、那个模块的结论作废、结果文件点名它
    （那一族在 test_run_all_cold_start_budget.py 里）。
"""
import json
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import run_all            # noqa: E402
import run_all_harness as harness  # noqa: E402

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

FAILING = '''import unittest


class FailingProbeTest(unittest.TestCase):
    def test_case_0(self):
        self.fail("deliberately red: this case is supposed to fail")

    def test_case_1(self):
        self.assertTrue(True)
'''

HEADER_KEYS = ("tier", "jobs", "pattern", "exe", "exe-mtime", "stale", "utc", "load")

#: 一条 [CASE] 行的形状：稳定前缀 + 模块 + 用例名 + 判决 + 耗时（+ 可选的第一条理由）。
CASE_ROW = re.compile(r"^\[CASE\] module=(?P<module>\S+) case=(?P<case>\S+) status=(?P<status>\S+) "
                      r"elapsed=(?P<elapsed>\S*)(?: reason=(?P<reason>.*))?$")
#: 一条 [MODULE] 行的形状：模块 + 条数 + **块数** + 窗口冷启次数与预算。
#: 它**没有** elapsed：块并发之后「模块耗时」不再是一个时长（max？span？求和？都没有意义），
#: 耗时归到每块那一行。
MODULE_ROW = re.compile(r"^\[MODULE\] module=(?P<module>\S+) cases=(?P<cases>\d+) "
                        r"blocks=(?P<blocks>\d+) window_cold_starts=(?P<cold>\d+) "
                        r"window_cold_start_budget=(?P<budget>\S+)$")
#: 一条 [BLOCK] 行的形状：模块 / 块名 / pid / rc / 耗时 / 用例数。**取代**今天的 [WORKER] 行。
BLOCK_ROW = re.compile(r"^\[BLOCK\] module=(?P<module>\S+) block=(?P<block>\S+) pid=(?P<pid>\S+) "
                       r"rc=(?P<rc>\S+) elapsed=(?P<elapsed>\S+) cases=(?P<cases>\d+)$")
RUN_ROW = re.compile(r"^\[RUN\] tier=(?P<tier>\S+) jobs=(?P<jobs>\S+) elapsed=(?P<elapsed>\S+) "
                     r"cases=(?P<cases>\d+) pass=(?P<pass>\d+) fail=(?P<fail>\d+) "
                     r"error=(?P<error>\d+) skip=(?P<skip>\d+) unknown=(?P<unknown>\d+)$")
STAGE_ROW = re.compile(r"^\[STAGE\] name=(?P<name>\S+) ran=(?P<ran>[01]) rc=(?P<rc>\S+) "
                       r"elapsed=(?P<elapsed>\S+) command=(?P<command>.*?) why=(?P<why>.*)$")


def case_rows(body):
    """结果文件里那几行 [CASE]（形状不对的那一行照样给出来，让判据能点名它长什么样）。"""
    rows = []
    for line in body.splitlines():
        if not line.startswith("[CASE] "):
            continue
        match = CASE_ROW.match(line)
        rows.append(match.groupdict() if match else {"raw": line})
    return rows


def module_rows(body):
    rows = []
    for line in body.splitlines():
        if not line.startswith("[MODULE] "):
            continue
        match = MODULE_ROW.match(line)
        rows.append(match.groupdict() if match else {"raw": line})
    return rows


def block_rows(body):
    """结果文件里那几行 [BLOCK]（形状不对的那一行照样给出来，让判据能点名它长什么样）。"""
    rows = []
    for line in body.splitlines():
        if not line.startswith("[BLOCK] "):
            continue
        match = BLOCK_ROW.match(line)
        rows.append(match.groupdict() if match else {"raw": line})
    return rows


def case_row_problems(rows, expected_total):
    """「一条用例一行、带稳定前缀、带耗时」那条判定。**反证就是从这里抽掉一个字段。**

    它同时覆盖三件事，缺一条都红：行数 == 收集到的条数（一条用例恰好一行，不多不少）、
    每行能被那个正则整个解析（稳定前缀）、耗时那一格在。`elapsed=unknown` 也算「在」——
    worker 崩了就是没有真耗时，编一个数才是错的（那正是今天缺的东西）。
    """
    problems = []
    if len(rows) != expected_total:
        problems.append("the file holds %d [CASE] lines while %d cases were collected (a case needs exactly one line)"
                        % (len(rows), expected_total))
    for row in rows:
        if "raw" in row:
            problems.append("this line is not shaped like [CASE] module=... case=... status=... elapsed=...: %s" % row["raw"])
            continue
        if not row.get("elapsed"):
            problems.append("%s / %s: the elapsed field is empty" % (row["module"], row["case"]))
    return problems


def records_of(proc):
    path = run_all.jsonl_path(harness.result_path(proc))
    with open(path, "r", encoding="utf-8") as handle:
        return [json.loads(line) for line in handle.read().splitlines()]


def consumer_modules():
    return {name + ".py": 'import unittest\n\n\nclass P(unittest.TestCase):\n'
                           '    def test_p(self):\n        self.assertTrue(True)\n'
            for name in run_all.PACKAGE_STAGE_CONSUMERS}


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

        for key in HEADER_KEYS:
            self.assertRegex(body, r"(?m)^%s = " % re.escape(key))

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


#: 一个带 SELF-TEST-MODULE: 标记的假模块（标记在**注释**里；扫描只认注释 token，正文里再出现不算）。
SELF_TEST_MARKED = ("# SELF-TEST-MODULE: tests/run_all.py -- the fixture" + chr(10)
                    + harness.trivial_module(cases=2))


def header_keys(body):
    '''结果文件头部那一格的键（判「某一格在不在」用它，不拿正则啃散文）。'''
    keys = []
    for line in body.split("[RESULT-BEGIN]", 1)[0].splitlines():
        if " = " in line:
            keys.append(line.split(" = ", 1)[0].strip())
    return keys


class RunLabelAndScopePerModeTest(unittest.TestCase):
    '''跑标签按模式分：pattern 覆盖时 tier = pattern 且多一行 tier-requested；不覆盖时那一行不出现。

    射程自报也按模式分：self-test 与 pattern 三处都不报 —— 头部**没有** not-run 那一格（不是空值），
    [RESULT] 从句里整段 not-run 尾句不出现（不能留一个悬空的分号），--list 没有桶行。
    '''

    def plain_repo(self, name):
        return harness.make_repo(name, {"test_aaa_green.py": harness.trivial_module(cases=2)})

    def self_test_repo(self, name):
        return harness.make_repo(name, {
            "test_aaa_green.py": SELF_TEST_MARKED,
            "test_bbb_plain.py": harness.trivial_module(cases=1),
        }, registries={"SELF_TEST_ONLY": {"test_aaa_green": "the fixture self-test module"}})

    def test_a_pattern_run_says_the_collection_came_from_the_pattern(self):
        proc = harness.run(self.plain_repo("pattern-label"), "--pattern", "test_aaa_green.py")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        body = harness.result_body(proc)
        self.assertIn("tier", header_keys(body))
        self.assertIn("tier-requested", header_keys(body))
        self.assertIn("tier = pattern", body)
        self.assertIn("tier-requested = fast", body,
                      "a pattern run has to say which tier decided what to build")
        run_row = [line for line in body.splitlines() if line.startswith("[RUN] ")][0]
        self.assertIn("tier=pattern", run_row)
        self.assertIn("-pattern-j", harness.result_path(proc),
                      "the result file name carries the same label as the header")

    def test_the_reported_pattern_is_the_one_that_was_really_used(self):
        '''报出来的 pattern 是**真的拿去收集**的那一个（归一化之后的），不是用户敲的那个半截串。

        已经带 .py 的输入报出来的字节**逐字不变**（归一化对它恒等）；少写后缀的那个报的是补全之后
        的串 —— 读的人于是看得出这次到底拿什么去收集了。
        '''
        repo = self.plain_repo("pattern-reported")
        given = harness.run(repo, "--pattern", "test_aaa_green.py")
        without = harness.run(repo, "--pattern", "test_aaa_green")
        for label, proc in (("with the .py suffix", given), ("without it", without)):
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            body = harness.result_body(proc)
            self.assertIn("pattern = test_aaa_green.py", body,
                          "%s: the header has to carry the pattern that was really used: %s" % (label, body))
            self.assertIn("collected = 2 cases (tier=pattern; 1 modules)", body)
            self.assertIn("pattern=test_aaa_green.py", proc.stdout,
                          "%s: the [INFO] line has to carry the pattern that was really used" % label)

    def test_a_pattern_that_collects_nothing_still_says_which_pattern_it_used(self):
        '''0 个模块不是绿：文件头与 [INFO] 行都写着真的拿去找的那个 pattern（补过 .py 的那一个）。

        rc 仍是 0：既有判据（tests/test_run_all_stale_guard.py 那条用不存在的 pattern 判陈旧守卫）
        钉着「命中 0 个模块不改变退出码」，所以「看起来像绿」只能靠「打出来的是实际用的那个串」治。
        '''
        repo = self.plain_repo("pattern-nothing")
        proc = harness.run(repo, "--pattern", "test_zzz_nothing")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        body = harness.result_body(proc)
        self.assertIn("pattern = test_zzz_nothing.py", body)
        self.assertIn("collected = 0 cases (tier=pattern; 0 modules)", body)
        self.assertIn("pattern=test_zzz_nothing.py", proc.stdout)

    def test_a_plain_run_carries_no_tier_requested_line(self):
        # 反证：不给 pattern 时 tier 是档名、tier-requested 那一格**不出现**。
        proc = harness.run(self.plain_repo("plain-label"))
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        body = harness.result_body(proc)
        self.assertIn("tier = fast", body)
        self.assertNotIn("tier-requested", header_keys(body))

    def test_a_self_test_run_reports_no_scope(self):
        proc = harness.run(self.self_test_repo("scope-self-test"), "--tier", "self-test")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        body = harness.result_body(proc)
        self.assertIn("tier = self-test", body)
        self.assertNotIn("not-run", header_keys(body),
                         "a self-test run is an explicitly narrow run: it must not report a scope")
        self.assertNotIn("not run", harness.result_line(proc),
                         "the [RESULT] clause must not keep a dangling not-run tail")
        self.assertNotIn("more modules belong to", proc.stdout)

    def test_a_pattern_run_reports_no_scope_either(self):
        proc = harness.run(self.self_test_repo("scope-pattern"), "--pattern", "test_aaa_green.py")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        body = harness.result_body(proc)
        self.assertNotIn("not-run", header_keys(body))
        self.assertNotIn("not run", harness.result_line(proc))

    def test_a_fast_run_still_reports_its_scope(self):
        # 正控：同一份仓库（自检表非空）改成普通 fast 跑 ⇒ not-run 那一格**在**，且报的是自检桶。
        proc = harness.run(self.self_test_repo("scope-fast"), "--tier", "fast")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        body = harness.result_body(proc)
        self.assertIn("not-run", header_keys(body))
        self.assertIn("not-run = self-test tier 2 cases (modules: test_aaa_green)"
                      " (run them with: mise run test --tier self-test); foreign build 0 cases", body)
        self.assertIn("not run self-test tier 2 cases", harness.result_line(proc))


if __name__ == "__main__":
    unittest.main(verbosity=2)
