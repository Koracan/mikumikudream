#!/usr/bin/env python3
# SELF-TEST-MODULE: tests/run_all.py -- the shared packaging prestage
import glob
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

#: 每个模块落**自己那一份**文件：一个写入者一个文件，并发下不会丢行。
#: （曾经是往同一个 ran.txt 追加行 —— 那是拿"共享文件的追加"当并发计数器，
#:  -j 4 下真的丢过行，判据以 6 != 7 红过一次。见 docs/agents/test-disciplines.md §1.4。）
MARKING_MODULE = '''import os
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class MarkingTest(unittest.TestCase):
    def test_ran(self):
        name = os.path.basename(__file__)
        with open(os.path.join(REPO, "ran-" + name + ".txt"), "w", encoding="utf-8") as handle:
            handle.write(name + chr(10))
        self.assertTrue(True)
'''

FAKE_PACK = '''import os
import sys

REPO = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(REPO, "pack-invocation-%d.txt" % os.getpid()), "w", encoding="utf-8") as handle:
    handle.write("%d" % os.getpid() + chr(10))
print("[FAKE-PACK] staged")
sys.exit(0)
'''

FAKE_PACK_FAIL = '''import os
import sys

REPO = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(REPO, "pack-invocation-%d.txt" % os.getpid()), "w", encoding="utf-8") as handle:
    handle.write("fail" + chr(10))
print("[FAKE-PACK] boom: the fake packaging script fails on purpose")
sys.exit(7)
'''


def consumer_modules():
    return {name + ".py": MARKING_MODULE for name in run_all.PACKAGE_STAGE_CONSUMERS}


def consumer_repo(name):
    # 消费者名单要真的在起作用：把它装回副本里（假仓库里的模块名与真名单同名）。
    return harness.make_repo(name, consumer_modules(),
                             registries={"PACKAGE_STAGE_CONSUMERS":
                                         run_all.PACKAGE_STAGE_CONSUMERS})


def write_script(repo, name, text):
    path = os.path.join(repo, name)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
    return '"%s" "%s"' % (PYTHON, path)


def invocations(repo):
    """打包脚本被调了几次 —— 按**文件个数**数，不按共享文件里的行数（一行一个写入者）。"""
    return sorted(os.path.basename(p) for p in glob.glob(os.path.join(repo, "pack-invocation-*.txt")))


def ran_modules(repo):
    """自己跑过的那几个消费模块 —— 同样是**一个模块一份文件**，并发下不会丢。"""
    names = []
    for path in glob.glob(os.path.join(repo, "ran-*.txt")):
        names.append(os.path.basename(path)[len("ran-"):-len(".txt")])
    return sorted(names)


class PackagingHappensOnceTest(unittest.TestCase):
    def test_the_pack_runs_once_for_the_whole_run(self):
        repo = consumer_repo("pack-once")
        pack = write_script(repo, "fake_pack.py", FAKE_PACK)
        proc = harness.run(repo, "-j", "4", env={"MMDM_TEST_PACK": pack})
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(len(invocations(repo)), 1,
                         "packaging may happen exactly once in one whole run: %s" % invocations(repo))
        self.assertEqual(len(ran_modules(repo)), len(run_all.PACKAGE_STAGE_CONSUMERS),
                         "the consuming modules still have to run themselves: %s" % ran_modules(repo))
        body = harness.result_body(proc)
        self.assertEqual(body.count("[STAGE] packaging happens exactly once"), 1, body[:2000])
        self.assertIn("[FAKE-PACK] staged", body)
        self.assertIn("prestage = ran once: %s" % pack, body)
        # 计数取自那张表本身：消费者模块一个用例，正好是「每一个都跑到了」那一行的计数。
        self.assertIn("passed %d" % len(run_all.PACKAGE_STAGE_CONSUMERS), harness.result_line(proc))

    def test_a_failing_prestage_short_circuits_the_whole_run_and_names_itself(self):
        """前置阶段失败 ⇒ 整跑短路、具名。

        退出码是**没产出判定**那个（票 load/03）：它**不**借产品红那个码（1）—— 一个只看退出码的
        调用者不该被告知「产品红了」，而这一跑**没有一条用例被判定过**（文件头那一格写的是事实
        verdict = nothing-ran）。它也不是拒跑（2）：前置阶段**跑了**，结论是「这一次没有判定」。
        """
        repo = consumer_repo("pack-fail")
        pack = write_script(repo, "fake_pack.py", FAKE_PACK_FAIL)
        proc = harness.run(repo, "-j", "4", env={"MMDM_TEST_PACK": pack})
        self.assertEqual(proc.returncode, run_all.RUN_EXIT_NO_VERDICT, proc.stdout + proc.stderr)
        self.assertNotEqual(proc.returncode, run_all.RUN_EXIT_PRODUCT_RED,
                            "nothing was judged here: the product-red code would be a lie")
        self.assertNotEqual(proc.returncode, run_all.RUN_EXIT_REFUSED,
                            "the prestage did run; this is not a refusal")
        self.assertIn("rc=7", proc.stdout + proc.stderr)
        self.assertIn(pack, proc.stderr, "the short circuit has to name the command that failed")
        self.assertIn("[FAKE-PACK] boom", proc.stderr)
        self.assertEqual(ran_modules(repo), [], "the prestage failed => not a single module may run")
        body = harness.result_body(proc)
        self.assertEqual(harness.section_names(body), [], "a short-circuited run has no module sections")
        self.assertIn("[STAGE] prestage failed => short-circuiting the whole run: rc=7 command=%s" % pack, body)
        self.assertIn("not run everything", harness.result_line(proc))
        self.assertIn("prestage = failed => short-circuiting the whole run", body)
        #   文件头那一格说的是同一个事实：一个模块都没跑、没判过任何东西（与那个码同源）。
        self.assertIn("verdict = nothing-ran", body, body[:1500])
        self.assertEqual(len(invocations(repo)), 1)

    def test_no_consumer_means_no_pack(self):
        repo = harness.make_repo("pack-unneeded", {"test_aaa.py": MARKING_MODULE})
        pack = write_script(repo, "fake_pack.py", FAKE_PACK)
        proc = harness.run(repo, env={"MMDM_TEST_PACK": pack})
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(invocations(repo), [], "if nobody wants the package it must not be packaged")
        self.assertIn("prestage = not run (this run has no module that needs packaged artifacts)", harness.result_body(proc))
        self.assertEqual(ran_modules(repo), ["test_aaa.py"])


class ConsumerListIsRealTest(unittest.TestCase):
    def test_the_consumer_list_matches_the_real_call_sites(self):
        found = set()
        for path in glob.glob(os.path.join(HERE, "test_*.py")):
            with open(path, "r", encoding="utf-8") as handle:
                if re.search(r"support\.package(_once)?\(", handle.read()):
                    found.add(os.path.splitext(os.path.basename(path))[0])
        self.assertEqual(found, set(run_all.PACKAGE_STAGE_CONSUMERS),
                         "the registry does not line up with the real call sites: extra %s, missing %s"
                         % (sorted(found - set(run_all.PACKAGE_STAGE_CONSUMERS)),
                            sorted(set(run_all.PACKAGE_STAGE_CONSUMERS) - found)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
