#!/usr/bin/env python3
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import run_all_harness as harness  # noqa: E402

SKIPPING = r'''import unittest


class SkipProbeTest(unittest.TestCase):
    def test_needs_a_missing_thing(self):
        raise unittest.SkipTest("缺 build/portable-build/mmdm.exe（它不在）\n"
                                "  找过的候选：build/portable-build（不存在）\n"
                                "  取回：cmd //c \"tools\\pack.bat\" --build-only")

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
        self.assertEqual(len(summary), 3, "stdout 只该有三行汇总：%s" % lines)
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
        self.assertIn('取回：cmd //c "tools\\pack.bat" --build-only', body,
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


if __name__ == "__main__":
    unittest.main(verbosity=2)
