#!/usr/bin/env python3
# SELF-TEST-MODULE: tests/run_all.py -- parallelism does not change the verdicts
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import run_all            # noqa: E402 —— 整跑的码表（票 load/03：未判定 ≠ 判定为否）
import run_all_harness as harness  # noqa: E402


#: [MODULE] 行（块引入之后它带 blocks= 而不是 elapsed=）。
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

#: 一条**故意卡死**的假模块：那条用例阻塞在一个**没有对端的读**上（对端连上了却一个字节也不送），
#: 于是它再也返回不了 —— 它不取时间、也不睡：卡死这件事按构造开出来，不赌任何时间差。
#: 收它的就是整跑里唯一那道界（停滞检测）。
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
    """一个模块一个进程 —— 契约从「一模块一进程」放宽成「一个模块 = 它声明的块」。

    这是**有意识**的语义改动，所以这一族钉的是放宽之后**仍然成立**的那一半：没有声明的模块
    仍然恰好一个进程、恰好一个 pid（声明过的模块 = 声明的块、每块自己的 pid 由
    tests/test_run_all_blocks.py 钉）。放宽的方向只有「更多进程」，不是「更少」。

    [BLOCK] 那一行**取代**了今天的 [WORKER] 行（一个进程就是一个块，[WORKER] 的信息是它的子集）。
    """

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
        #   票 load/03：一个块崩了、另一条用例照旧通过 —— 这一跑一条 fail/error 都没有，它只是
        #   **没判定**那两条，所以走的是「没产出判定」自己的码，不是产品红那个。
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
        """一块卡死 ⇒ 停滞检测到界：那一块被杀、整块记**未判定**（不是「判定为否」），判词点名
        「没有任何新块启动」这件事与那个数。

        界的值由 $MMDM_TEST_STALL_TIMEOUT 调小（**不许**为了测它真等 360 s）：被改过的生效值
        同时出现在结果文件头那一格。一条块跑一块，所以「当时还在运行的块」就是它。
        """
        repo = harness.make_repo("stall", {"test_aaa_hang.py": HANGING})
        env = {"MMDM_TEST_STALL_TIMEOUT": "2"}
        proc = harness.run(repo, "-j", "1", env=env)
        #   票 load/03：被杀的那一块整块记**未判定** ⇒ 「没产出判定」自己的码。
        self.assertEqual(proc.returncode, run_all.RUN_EXIT_NO_VERDICT, proc.stdout + proc.stderr)
        blob = proc.stdout + proc.stderr
        body = harness.result_body(proc)
        self.assertIn("[UNKNOWN] ", proc.stdout)
        self.assertIn("no new block has started", blob)
        self.assertIn("test_hangs", blob)
        self.assertIn("unknown 1", harness.result_line(proc))
        #   整块记未判定：那条用例自己的 [CASE] 行也这么说（与 [RUN] 的五个计数同源）。
        rows = harness.case_rows(body)
        self.assertEqual([row["status"] for row in rows], ["unknown"], rows)
        self.assertIn("no new block has started", rows[0]["reason"], rows)
        #   头部那一格是**生效值**，以及它从哪来。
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
        """名字改过：夹子数的是**工作项**（块），不是模块 —— 块引入之后一个模块可以是好几块。

        夹子的**语义没变**（并发不许超过可派发的工作项数，这是对的），变的是**判词**：
        以前那句 "there are only %d modules" 数的是块数、说的是模块，两份数据。
        这里两个未声明模块（块数 = 模块数 = 2），所以读数与从前逐字相同。
        """
        proc = harness.run(self.repo, "--jobs", "99")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertRegex(harness.result_body(proc), r"(?m)^jobs = 99 \(planned concurrency 2\)$")
        self.assertIn("jobs=2", proc.stdout)

    def test_the_clamp_self_report_counts_work_items_not_modules(self):
        """**缺口 B 的判据**：夹子数的是块，而那句话原来印的是模块数 —— 计数与判词看的是
        两份不同的数据（准则 §3.3）。一个模块、四块、`--jobs 8` ⇒ jobs=4，而那句自报必须
        说的是「4 blocks to hand out, in 1 modules」，不能印 "there are only 4 modules"。
        """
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
        """同一个 pattern、不同的划分 ⇒ 判词里的两个数都跟着变，且都不自相矛盾。"""
        repo = harness.make_repo("jobs-mixed", {
            "test_aaa_blocks.py": harness.blocked_module(
                blocks=(("one", "product paths disjoint, no shared mutable state", 0),
                        ("two", "product paths disjoint, no shared mutable state", 1)),
                cases=2),
            "test_bbb_plain.py": harness.trivial_module(cases=1)})
        proc = harness.run(repo, "--jobs", "8")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        info = next(line for line in harness.stdout_lines(proc) if line.startswith("[INFO] "))
        #   3 块（aaa 两块 + bbb 一块）在 2 个模块里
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
