#!/usr/bin/env python3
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
        raise unittest.SkipTest("缺 build/portable-build/mmdm.exe（它不在）\n"
                                "  找过的候选：build/portable-build（不存在）\n"
                                "  取回：mise run portable-build")

    def test_still_runs(self):
        self.assertTrue(True)
'''

FAILING = '''import unittest


class FailingProbeTest(unittest.TestCase):
    def test_case_0(self):
        self.fail("故意红：这条就该失败")

    def test_case_1(self):
        self.assertTrue(True)
'''

HEADER_KEYS = ("tier", "jobs", "pattern", "exe", "exe-mtime", "stale", "utc", "load")

#: 一条 [CASE] 行的形状：稳定前缀 + 模块 + 用例名 + 判决 + 耗时（+ 可选的第一条理由）。
CASE_ROW = re.compile(r"^\[CASE\] module=(?P<module>\S+) case=(?P<case>\S+) status=(?P<status>\S+) "
                      r"elapsed=(?P<elapsed>\S*)(?: reason=(?P<reason>.*))?$")
MODULE_ROW = re.compile(r"^\[MODULE\] module=(?P<module>\S+) cases=(?P<cases>\d+) "
                        r"elapsed=(?P<elapsed>\S+) window_cold_starts=(?P<cold>\d+) "
                        r"window_cold_start_budget=(?P<budget>\S+)$")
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


def case_row_problems(rows, expected_total):
    """「一条用例一行、带稳定前缀、带耗时」那条判定。**反证就是从这里抽掉一个字段。**

    它同时覆盖三件事，缺一条都红：行数 == 收集到的条数（一条用例恰好一行，不多不少）、
    每行能被那个正则整个解析（稳定前缀）、耗时那一格在。`elapsed=unknown` 也算「在」——
    worker 崩了就是没有真耗时，编一个数才是错的（那正是今天缺的东西）。
    """
    problems = []
    if len(rows) != expected_total:
        problems.append("文件里 %d 行 [CASE]，收集到的是 %d 条用例（一条用例要恰好一行）"
                        % (len(rows), expected_total))
    for row in rows:
        if "raw" in row:
            problems.append("这一行不是「[CASE] module=… case=… status=… elapsed=…」那个形状：%s" % row["raw"])
            continue
        if not row.get("elapsed"):
            problems.append("%s / %s：耗时那一格是空的" % (row["module"], row["case"]))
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
        self.assertTrue(body, "没有结果文件：%r" % (proc.stdout,))

        lines = harness.stdout_lines(proc)
        summary = [line for line in lines if line.startswith(("[INFO] ", "[RESULT] ", "[FILE] "))]
        self.assertEqual(len(summary), 4, "stdout 只该有汇总那几行（两份文件各一行）：%s" % lines)
        for line in lines:
            if line in summary:
                continue
            self.assertTrue(line.startswith(("[FAIL] ", "[ERROR] ", "[UNKNOWN] ")),
                            "汇总之外只允许点名行：%r" % line)

        for key in HEADER_KEYS:
            self.assertRegex(body, r"(?m)^%s = " % re.escape(key))

        counts = harness.result_line(proc)
        self.assertIn("通过 4", counts)
        self.assertIn("失败 1", counts)
        self.assertIn("跳过 1", counts)
        self.assertIn("逐条理由在结果文件里", counts)

        self.assertEqual(harness.section_names(body),
                         ["test_aaa_green", "test_bbb_skip", "test_ccc_fail"],
                         "文件体必须按模块名排序")
        self.assertIn("[SKIP-CENSUS] 跳过 1 条", harness.module_text(body, "test_bbb_skip"))
        self.assertIn('取回：mise run portable-build', body,
                      "skip 的理由（含取回命令）必须留在文件里")
        self.assertIn("test_needs_a_missing_thing", body)
        self.assertIn("Traceback (most recent call last)", body,
                      "失败与出错的完整 traceback 要在文件里")
        self.assertIn("故意红：这条就该失败", body)

    def test_the_failing_case_is_named_on_stdout_with_its_first_reason_line(self):
        repo = harness.make_repo("named-failure", {"test_aaa_fail.py": FAILING})
        proc = harness.run(repo)
        fail_lines = [line for line in harness.stdout_lines(proc) if line.startswith("[FAIL] ")]
        self.assertEqual(len(fail_lines), 1, fail_lines)
        self.assertIn("test_case_0", fail_lines[0])
        self.assertIn("故意红：这条就该失败", fail_lines[0])

    def test_sections_stay_sorted_when_modules_finish_out_of_order(self):
        repo = harness.make_repo("sorted", {
            "test_aaa_slow.py": harness.trivial_module(cases=1, sleep=1.2),
            "test_mmm_mid.py": harness.trivial_module(cases=1, sleep=0.3),
            "test_zzz_fast.py": harness.trivial_module(cases=1),
        })
        proc = harness.run(repo, "-j", "3")
        names = harness.section_names(harness.result_body(proc))
        self.assertEqual(names, sorted(names), "并发完成的次序不许漏进文件体")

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
        self.assertEqual(case_row_problems(rows, 5), [], "见上")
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
        self.assertIn("故意红：这条就该失败", failed[0]["reason"],
                      "失败的第一条理由要落在那**一行**上（不是只在 traceback 里）")

    def test_dropping_one_case_elapsed_makes_the_shape_judgement_red_and_names_it(self):
        """反证：把某条用例的耗时字段抽掉 ⇒ 那条判定必须红，并点名是哪个模块哪条用例。"""
        proc = harness.run(self.green_repo(), "-j", "1")
        rows = case_rows(harness.result_body(proc))
        self.assertEqual(case_row_problems(rows, 5), [], "正控：改之前是绿的")
        victim = next(row for row in rows if row["status"] == "pass")
        #   抽掉那一格的**值**（`elapsed=` 后面空了）—— 与「字段被摘掉」同一种坏法。
        broken = [dict(row, elapsed="") if row is victim else row for row in rows]
        problems = case_row_problems(broken, 5)
        self.assertTrue(problems, "抽掉一条用例的耗时之后这条判定还是绿的 ⇒ 它是空转的")
        self.assertIn(victim["module"], " ".join(problems))
        self.assertIn(victim["case"], " ".join(problems))
        #   整行被摘掉也是同一种坏法（一条用例不再有一行）：行数对不上，同样红。
        self.assertTrue(case_row_problems([row for row in rows if row is not victim], 5),
                        "少一行 [CASE] 也必须红")


class TimingsAreAllInTheFileTest(unittest.TestCase):
    """整跑 / 逐模块 / 前置阶段三档耗时**都在文件里**（今天整跑那一个数只在 stdout）。"""

    def test_the_run_the_modules_and_the_stage_all_carry_their_elapsed(self):
        repo = harness.make_repo("elapsed", {"test_aaa.py": harness.trivial_module(cases=2),
                                              "test_zzz.py": harness.trivial_module(cases=1)})
        proc = harness.run(repo, "-j", "2")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        body = harness.result_body(proc)

        run_rows = [RUN_ROW.match(line) for line in body.splitlines() if line.startswith("[RUN] ")]
        self.assertEqual(len(run_rows), 1, "整跑自己要有且只有一行 [RUN]")
        self.assertEqual(run_rows[0].group("cases"), "3")
        self.assertTrue(run_rows[0].group("elapsed").endswith("s"))

        modules = module_rows(body)
        self.assertEqual([row["module"] for row in modules], ["test_aaa", "test_zzz"])
        for row in modules:
            self.assertTrue(row["elapsed"].endswith("s"), row)
            self.assertEqual(row["cold"], "0", "假模块不起窗口")

        stages = [STAGE_ROW.match(line) for line in body.splitlines() if line.startswith("[STAGE] ")]
        self.assertEqual(len(stages), 1, "前置阶段不管跑没跑都要有一行")
        self.assertEqual(stages[0].group("ran"), "0")
        self.assertEqual(stages[0].group("elapsed"), "0.0s", "没跑就是 0.0s，不许编一个数")
        self.assertIn("没有需要打包产物", stages[0].group("why"))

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
        self.assertEqual(len(stage), 1, "前置阶段跑过 ⇒ [RUN] 之后恰好一行记录它的 [STAGE]")
        self.assertEqual(stage[0].group("ran"), "1")
        self.assertEqual(stage[0].group("rc"), "0")
        self.assertTrue(stage[0].group("elapsed").endswith("s"))
        self.assertGreater(float(stage[0].group("elapsed")[:-1]), 0.0,
                           "跑过的那一次必须记下它自己的耗时")


class OneRecorderTwoProductsTest(unittest.TestCase):
    """机器可读的那一份与给人看的那一份由**同一个记录器**产出（不许两处各拼一份字符串）。"""

    def test_the_jsonl_is_the_same_run_and_agrees_row_for_row(self):
        repo = harness.make_repo("two-products", {
            "test_aaa.py": harness.trivial_module(cases=2),
            "test_bbb_fail.py": FAILING,
        })
        proc = harness.run(repo, "-j", "1")
        path = harness.result_path(proc)
        jsonl = run_all.jsonl_path(path)
        self.assertTrue(os.path.isfile(jsonl), jsonl)
        self.assertEqual(os.path.splitext(jsonl)[0], os.path.splitext(path)[0],
                         "两份必须指着同一次运行（同一个 UTC 戳 / 档 / 并发度）")
        records = records_of(proc)
        self.assertEqual({record["kind"] for record in records},
                         {"header", "run", "stage", "module", "case"})

        text_cases = [(row["module"], row["case"], row["status"])
                      for row in case_rows(harness.result_body(proc))]
        jsonl_cases = [(record["module"], record["case"], record["status"])
                       for record in records if record["kind"] == "case"]
        self.assertEqual(text_cases, jsonl_cases,
                         "两份的逐用例判决必须逐条一致（它们出自同一个记录器）")
        text_modules = [row["module"] for row in module_rows(harness.result_body(proc))]
        jsonl_modules = [record["module"] for record in records if record["kind"] == "module"]
        self.assertEqual(text_modules, jsonl_modules)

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
        self.assertIn("故意红", bad[0][1])
        #   ③ 逐模块耗时
        per_module = {record["module"]: record["elapsed"] for record in records
                      if record["kind"] == "module"}
        self.assertEqual(sorted(per_module), ["test_aaa", "test_bbb_fail", "test_zzz"])
        self.assertGreaterEqual(per_module["test_aaa"], per_module["test_zzz"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
