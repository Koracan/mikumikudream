#!/usr/bin/env python3
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import run_all_harness as harness  # noqa: E402

CRASHING = '''import os
import unittest


class CrashProbeTest(unittest.TestCase):
    def test_before_the_crash(self):
        self.assertTrue(True)

    def test_crash(self):
        os._exit(3)
'''

HANGING = '''import time
import unittest


class HangProbeTest(unittest.TestCase):
    def test_hangs(self):
        time.sleep(60)
'''


class OneProcessPerModuleTest(unittest.TestCase):
    def test_every_module_gets_its_own_process_and_the_pids_differ(self):
        modules = {"test_aaa_%s.py" % tag: harness.trivial_module(cases=1, pid=True)
                   for tag in ("one", "two", "three")}
        repo = harness.make_repo("pids", modules)
        proc = harness.run(repo, "-j", "3")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        body = harness.result_body(proc)
        names = harness.section_names(body)
        self.assertEqual(len(names), 3, names)
        worker_pids = {}
        for line in body.splitlines():
            if line.startswith("[WORKER] "):
                module = re.search(r"module=(\S+)", line).group(1)
                worker_pids[module] = re.search(r"pid=(\d+)", line).group(1)
        printed = {}
        for name in names:
            found = re.findall(r"\[PID\] (\d+)", harness.module_text(body, name))
            self.assertTrue(found, "%s 没打印自己的 pid" % name)
            printed[name] = found[0]
        self.assertEqual(len(set(printed.values())), 3,
                         "一个模块一个进程：pid 必须互不相同 %s" % printed)
        self.assertEqual(printed, worker_pids, "模块打印的 pid 就是它那个 worker 的")


class ParallelAgreementTest(unittest.TestCase):
    def test_one_job_and_many_jobs_reach_the_same_conclusion(self):
        modules = {
            "test_aaa_green.py": harness.trivial_module(cases=2),
            "test_bbb_skip.py": "import unittest\n\n\nclass S(unittest.TestCase):\n"
                                "    def test_s(self):\n        raise unittest.SkipTest('缺件：取回 x')\n",
            "test_ccc_fail.py": "import unittest\n\n\nclass F(unittest.TestCase):\n"
                                "    def test_f(self):\n        self.fail('故意红')\n",
            "test_zzz_green.py": harness.trivial_module(cases=3),
        }
        repo = harness.make_repo("agree", modules)
        one = harness.run(repo, "-j", "1")
        many = harness.run(repo, "-j", "4")
        self.assertEqual(one.returncode, many.returncode)
        self.assertEqual(harness.result_line(one), harness.result_line(many),
                         "汇总行必须与并行度无关")
        self.assertEqual(harness.normalise(harness.result_body(one)),
                         harness.normalise(harness.result_body(many)),
                         "两份结果文件除头与耗时外，按模块名排序后必须等价")


class CrashAndTimeoutTest(unittest.TestCase):
    def test_a_crashed_worker_is_unknown_named_and_makes_the_run_red(self):
        repo = harness.make_repo("crash", {
            "test_aaa_crash.py": CRASHING,
            "test_bbb_green.py": harness.trivial_module(cases=1),
        })
        proc = harness.run(repo, "-j", "2")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        lines = harness.stdout_lines(proc)
        unknown = [line for line in lines if line.startswith("[UNKNOWN] ")]
        self.assertEqual(len(unknown), 2, "两片用例都要逐条点名：%s" % lines)
        for line in unknown:
            self.assertIn("test_aaa_crash", line)
            self.assertIn("死于 rc=3", line)
        self.assertIn("未判定 2", harness.result_line(proc))
        self.assertIn("通过 1", harness.result_line(proc), "别的模块该跑还是跑")
        body = harness.result_body(proc)
        self.assertIn("[UNKNOWN] worker", body)
        self.assertIn("test_before_the_crash", body)

    def test_a_hung_worker_times_out_and_is_unknown_named(self):
        repo = harness.make_repo("timeout", {"test_aaa_hang.py": HANGING})
        env = {"MMDM_TEST_WORKER_TIMEOUT": "3"}
        proc = harness.run(repo, "-j", "1", env=env)
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        blob = proc.stdout + proc.stderr
        self.assertIn("[UNKNOWN] ", proc.stdout)
        self.assertIn("超时", blob)
        self.assertIn("test_hangs", blob)
        self.assertIn("未判定 1", harness.result_line(proc))

    def test_a_dead_worker_does_not_silently_shrink_the_run(self):
        repo = harness.make_repo("no-silent-shrink", {"test_aaa_crash.py": CRASHING})
        proc = harness.run(repo)
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertNotIn("通过 0，失败 0，出错 0，跳过 0，未判定 0", harness.result_line(proc))
        self.assertIn("未判定 2", harness.result_line(proc))


class JobsArgumentTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.repo = harness.make_repo("jobs", {
            "test_aaa.py": harness.trivial_module(),
            "test_bbb.py": harness.trivial_module(),
        })

    def test_zero_and_negative_jobs_are_refused_by_name(self):
        for bad in ("0", "-3"):
            proc = harness.run(self.repo, "--jobs", bad)
            self.assertEqual(proc.returncode, 2, "%s：%s" % (bad, proc.stdout + proc.stderr))
            self.assertIn("--jobs", proc.stderr)
            self.assertIn(bad, proc.stderr)
            self.assertNotIn("[RESULT]", proc.stdout, "参数错了就不该有汇总")

    def test_a_non_numeric_jobs_value_is_refused(self):
        proc = harness.run(self.repo, "--jobs", "many")
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertIn("--jobs", proc.stderr)

    def test_more_jobs_than_modules_is_clamped_and_still_green(self):
        proc = harness.run(self.repo, "--jobs", "99")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertRegex(harness.result_body(proc), r"(?m)^jobs = 99（计划并发 2）$")
        self.assertIn("jobs=2", proc.stdout)


class HelpSurfaceTest(unittest.TestCase):
    def test_the_shard_arguments_stay_out_of_help(self):
        repo = harness.make_repo("help", {"test_aaa.py": harness.trivial_module()})
        proc = harness.run(repo, "--help")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        for hidden in ("--_shard", "--_report", "--_count"):
            self.assertNotIn(hidden, proc.stdout)
        self.assertIn("--tier", proc.stdout)
        self.assertIn("--jobs", proc.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
