#!/usr/bin/env python3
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


def module_rows(body):
    return [line for line in body.splitlines() if line.startswith("[MODULE] ")]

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
        lines = harness.stdout_lines(proc)
        unknown = [line for line in lines if line.startswith("[UNKNOWN] ")]
        self.assertEqual(len(unknown), 2, "both slices of cases have to be named one by one: %s" % lines)
        for line in unknown:
            self.assertIn("test_aaa_crash", line)
            self.assertIn("died with rc=3", line)
        self.assertIn("unknown 2", harness.result_line(proc))
        self.assertIn("passed 1", harness.result_line(proc), "the other modules still have to run")
        body = harness.result_body(proc)
        self.assertIn("[UNKNOWN] worker", body)
        self.assertIn("test_before_the_crash", body)

    def test_a_stalled_run_kills_the_hung_block_unknown_and_names_the_stall(self):
        repo = harness.make_repo("stall", {"test_aaa_hang.py": HANGING})
        env = {"MMDM_TEST_STALL_TIMEOUT": "2"}
        proc = harness.run(repo, "-j", "1", env=env)
        self.assertEqual(proc.returncode, run_all.RUN_EXIT_NO_VERDICT, proc.stdout + proc.stderr)
        blob = proc.stdout + proc.stderr
        body = harness.result_body(proc)
        self.assertIn("[UNKNOWN] ", proc.stdout)
        self.assertIn("no new block has started", blob)
        self.assertIn("test_hangs", blob)
        self.assertIn("unknown 1", harness.result_line(proc))
        rows = harness.case_rows(body)
        self.assertEqual([row["status"] for row in rows], ["unknown"], rows)
        self.assertIn("no new block has started", rows[0]["reason"], rows)
        self.assertIn("stall-timeout = 2s (overridden by $MMDM_TEST_STALL_TIMEOUT)", body)

    def test_a_dead_worker_does_not_silently_shrink_the_run(self):
        repo = harness.make_repo("no-silent-shrink", {"test_aaa_crash.py": CRASHING})
        proc = harness.run(repo)
        self.assertEqual(proc.returncode, run_all.RUN_EXIT_NO_VERDICT, proc.stdout + proc.stderr)
        self.assertNotIn("passed 0, failed 0, errored 0, skipped 0, unknown 0", harness.result_line(proc))
        self.assertIn("unknown 2", harness.result_line(proc))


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
            self.assertIn("--jobs", proc.stderr)
            self.assertIn(bad, proc.stderr)
            self.assertNotIn("[RESULT]", proc.stdout, "a bad argument means there must be no summary")

    def test_a_non_numeric_jobs_value_is_refused(self):
        proc = harness.run(self.repo, "--jobs", "many")
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertIn("--jobs", proc.stderr)

    def test_more_jobs_than_work_items_is_clamped_and_still_green(self):
        proc = harness.run(self.repo, "--jobs", "99")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertRegex(harness.result_body(proc), r"(?m)^jobs = 99 \(planned concurrency 2\)$")
        self.assertIn("jobs=2", proc.stdout)

    def test_the_clamp_self_report_counts_work_items_not_modules(self):
        repo = harness.make_repo("jobs-blocks", {
            "test_aaa_blocks.py": harness.blocked_module(
                blocks=(("one", "product paths disjoint, no shared mutable state", 0),
                        ("two", "product paths disjoint, no shared mutable state", 1),
                        ("three", "product paths disjoint, no shared mutable state", 2),
                        ("four", "product paths disjoint, no shared mutable state", 3)),
                cases=4)})
        proc = harness.run(repo, "--jobs", "8")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        info = next(line for line in harness.stdout_lines(proc) if line.startswith("[INFO] "))
        self.assertIn("jobs=4", info)
        self.assertNotIn("there are only 4 modules", info,
                         "the count is blocks but the sentence said modules: %r" % info)
        self.assertRegex(info, r"there are only 4 blocks to hand out, in 1 modules",
                         "the self-report must name both numbers, and they must be the real ones: %r" % info)
        rows = module_rows(harness.result_body(proc))
        self.assertEqual(len(rows), 1, rows)
        self.assertRegex(rows[0], r"blocks=4 ", "the result file agrees with the self-report: %r" % rows[0])

    def test_the_self_report_is_consistent_whatever_the_split_is(self):
        repo = harness.make_repo("jobs-mixed", {
            "test_aaa_blocks.py": harness.blocked_module(
                blocks=(("one", "product paths disjoint, no shared mutable state", 0),
                        ("two", "product paths disjoint, no shared mutable state", 1)),
                cases=2),
            "test_bbb_plain.py": harness.trivial_module(cases=1)})
        proc = harness.run(repo, "--jobs", "8")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        info = next(line for line in harness.stdout_lines(proc) if line.startswith("[INFO] "))
        self.assertIn("jobs=3", info)
        self.assertRegex(info, r"there are only 3 blocks to hand out, in 2 modules", info)




class HelpSurfaceTest(unittest.TestCase):
    def test_the_shard_arguments_stay_out_of_help(self):
        repo = harness.make_repo("help", {"test_aaa.py": harness.trivial_module()})
        proc = harness.run(repo, "--help")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        for hidden in ("--_shard", "--_report", "--_count", "--_pattern-override"):
            self.assertNotIn(hidden, proc.stdout)
        self.assertIn("--tier", proc.stdout)
        self.assertIn("--jobs", proc.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
