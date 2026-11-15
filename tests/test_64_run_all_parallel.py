#!/usr/bin/env python3
"""原来这里判 [INFO] 那几句自报与 [UNKNOWN] 行上的死因；现在读 header 的 jobs 格子、
kind=run 的计数与 kind=case 的 status/reason（死因由 runner 搬进 reason）。
--help 那一条原来只判隐藏参数不出现在用法里：用法是措辞，机器没有孪生，整条删掉。

票 17：删了 4 条。「一个死掉的 worker 不会悄悄让整跑变小」与「崩掉的 worker 记成 unknown 并让整跑红」是同一件；「非数字的 --jobs 被拒」与「0 与负数被拒」是同一个参数闸的第二个样本；「clamp 的自报数的是工作项不是模块」与「工作项比 --jobs 少时被 clamp 且仍绿」是同一件；「自报怎么切都一致」判的是那行自报的措辞。重新立的条件：产品把「这一次怎么切的」做成读数里的一格。"""
# SELF-TEST-MODULE: tests/run_all.py -- parallelism does not change the verdicts
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import run_all            # noqa: E402
import run_all_harness as harness  # noqa: E402

CRASHING = '''import os
import unittest


class CrashProbeTest(unittest.TestCase):
    def test_before_the_crash(self):
        self.assertTrue(True)

    def test_crash(self):
        os._exit(3)
'''

# 卡死的假模块阻塞在没有对端的读上，不取时间也不睡；收它的只有停滞检测那一道界
HANGING = '''import socket
import unittest


class HangProbeTest(unittest.TestCase):
    def test_hangs(self):
        listener = socket.socket()
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        peer = socket.socket()
        peer.connect(listener.getsockname())
        conn, _ = listener.accept()
        conn.recv(1)
'''


class OneProcessPerModuleTest(unittest.TestCase):

    def test_an_undeclared_module_is_still_exactly_one_process_with_one_pid(self):
        modules = {"test_aaa_%s.py" % tag: harness.trivial_module(cases=1, pid=True)
                   for tag in ("one", "two", "three")}
        repo = harness.make_repo("pids", modules)
        proc = harness.run(repo, "-j", "3")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        body = harness.result_body(proc)
        names = harness.section_names(body)
        self.assertEqual(len(names), 3, names)
        block_rows = [line for line in body.splitlines() if line.startswith("[BLOCK] ")]
        self.assertEqual(len(block_rows), 3,
                         "a module that declares no block partition is exactly one block: %s" % block_rows)
        for line in block_rows:
            self.assertRegex(line, r"(?m)^\[BLOCK\] module=\S+ block=whole-module pid=\d+ rc=\S+ "
                                   r"elapsed=\S+ cases=1$",
                             "the implicit block of an undeclared module is named whole-module: %r" % line)
        worker_pids = {}
        for line in block_rows:
            module = re.search(r"module=(\S+)", line).group(1)
            worker_pids[module] = re.search(r"pid=(\d+)", line).group(1)
        self.assertEqual(sorted(worker_pids), sorted(names), worker_pids)
        printed = {}
        for name in names:
            found = re.findall(r"\[PID\] (\d+)", harness.module_text(body, name))
            self.assertTrue(found, "%s did not print its own pid" % name)
            printed[name] = found[0]
        self.assertEqual(len(set(printed.values())), 3,
                         "one module, one process: the pids must all differ %s" % printed)
        self.assertEqual(printed, worker_pids, "the pid the module prints is the one of its own block worker")


class ParallelAgreementTest(unittest.TestCase):
    def test_one_job_and_many_jobs_reach_the_same_conclusion(self):
        modules = {
            "test_aaa_green.py": harness.trivial_module(cases=2),
            "test_bbb_skip.py": "import unittest\n\n\nclass S(unittest.TestCase):\n"
                                "    def test_s(self):\n        raise unittest.SkipTest('missing asset: fetch x back')\n",
            "test_ccc_fail.py": "import unittest\n\n\nclass F(unittest.TestCase):\n"
                                "    def test_f(self):\n        self.fail('deliberately red')\n",
            "test_zzz_green.py": harness.trivial_module(cases=3),
        }
        repo = harness.make_repo("agree", modules)
        one = harness.run(repo, "-j", "1")
        many = harness.run(repo, "-j", "4")
        self.assertEqual(one.returncode, many.returncode)
        self.assertEqual(harness.result_line(one), harness.result_line(many),
                         "the summary line must not depend on the degree of parallelism")
        self.assertEqual(harness.normalise(harness.result_body(one)),
                         harness.normalise(harness.result_body(many)),
                         "apart from the header and the elapsed fields, the two result files must be equivalent once sorted by module name")


class CrashAndTimeoutTest(unittest.TestCase):
    def test_a_crashed_worker_is_unknown_named_and_makes_the_run_red(self):
        repo = harness.make_repo("crash", {
            "test_aaa_crash.py": CRASHING,
            "test_bbb_green.py": harness.trivial_module(cases=1),
        })
        proc = harness.run(repo, "-j", "2")
        self.assertEqual(proc.returncode, run_all.RUN_EXIT_NO_VERDICT, proc.stdout + proc.stderr)
        reasons = " ".join(str(row.get("reason") or "") for row in harness.case_records(proc))
        self.assertEqual(len([row for row in harness.case_records(proc)
                              if row.get("status") == "unknown"]), 2,
                         "both slices of cases have to be named one by one: %s" % reasons)
        self.assertIn("test_aaa_crash", reasons)
        self.assertIn("died with rc=3", reasons)
        run = harness.run_record(proc)
        self.assertEqual(run.get("unknown"), 2, run)
        self.assertEqual(run.get("passed"), 1, "the other modules still have to run: %r" % run)
        body = harness.result_body(proc)
        self.assertIn("[UNKNOWN] worker", body)
        self.assertIn("test_before_the_crash", body)

    def test_a_stalled_run_kills_the_hung_block_unknown_and_names_the_stall(self):
        repo = harness.make_repo("stall", {"test_aaa_hang.py": HANGING})
        env = {"MMDM_TEST_STALL_TIMEOUT": "2"}
        proc = harness.run(repo, "-j", "1", env=env)
        self.assertEqual(proc.returncode, run_all.RUN_EXIT_NO_VERDICT, proc.stdout + proc.stderr)
        body = harness.result_body(proc)
        self.assertEqual(harness.run_record(proc).get("unknown"), 1)
        rows = harness.case_rows(body)
        self.assertEqual([row["status"] for row in rows], ["unknown"], rows)
        self.assertIn("no new block has started", rows[0]["reason"], rows)
        self.assertIn("stall-timeout = 2s (overridden by $MMDM_TEST_STALL_TIMEOUT)", body)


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
            self.assertEqual(proc.returncode, 2, "%s: %s" % (bad, proc.stdout + proc.stderr))
            self.assertIsNone(harness.result_path(proc),
                              "a bad argument means the run never happens: no reading may be written")

    def test_more_jobs_than_work_items_is_clamped_and_still_green(self):
        proc = harness.run(self.repo, "--jobs", "99")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(harness.header_cell(proc, "jobs"), "99 (planned concurrency 2)")




# 原来这里还有 HelpSurfaceTest.test_the_shard_arguments_stay_out_of_help：判 --help 里不出现
# 四个内部参数。--help 的文本是措辞，读数里没有孪生，整条删掉。若哪天 --help 有了机读面，再重新立。


if __name__ == "__main__":
    unittest.main(verbosity=2)
