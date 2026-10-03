#!/usr/bin/env python3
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

MARKING_MODULE = '''import os
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class MarkingTest(unittest.TestCase):
    def test_ran(self):
        with open(os.path.join(REPO, "ran.txt"), "a", encoding="utf-8") as handle:
            handle.write(os.path.basename(__file__) + chr(10))
        self.assertTrue(True)
'''

FAKE_PACK = '''import os
import sys

REPO = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(REPO, "pack-invocations.txt"), "a", encoding="utf-8") as handle:
    handle.write("%d" % os.getpid() + chr(10))
print("[FAKE-PACK] staged")
sys.exit(0)
'''

FAKE_PACK_FAIL = '''import os
import sys

REPO = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(REPO, "pack-invocations.txt"), "a", encoding="utf-8") as handle:
    handle.write("fail" + chr(10))
print("[FAKE-PACK] boom: 假打包脚本故意失败")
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
    path = os.path.join(repo, "pack-invocations.txt")
    if not os.path.isfile(path):
        return []
    with open(path, "r", encoding="utf-8") as handle:
        return [line for line in handle.read().splitlines() if line.strip()]


def ran_modules(repo):
    path = os.path.join(repo, "ran.txt")
    if not os.path.isfile(path):
        return []
    with open(path, "r", encoding="utf-8") as handle:
        return [line for line in handle.read().splitlines() if line.strip()]


class PackagingHappensOnceTest(unittest.TestCase):
    def test_the_pack_runs_once_for_the_whole_run(self):
        repo = consumer_repo("pack-once")
        pack = write_script(repo, "fake_pack.py", FAKE_PACK)
        proc = harness.run(repo, "-j", "4", env={"MMDM_TEST_PACK": pack})
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(len(invocations(repo)), 1,
                         "一次整跑里打包只许发生一次：%s" % invocations(repo))
        self.assertEqual(len(ran_modules(repo)), len(run_all.PACKAGE_STAGE_CONSUMERS),
                         "消费者模块自己还是要跑到：%s" % ran_modules(repo))
        body = harness.result_body(proc)
        self.assertEqual(body.count("[STAGE] 打包只发生在这一次"), 1, body[:2000])
        self.assertIn("[FAKE-PACK] staged", body)
        self.assertIn("prestage = 已跑一次：%s" % pack, body)
        # 计数取自那张表本身：消费者模块一个用例，正好是「每一个都跑到了」那一行的计数。
        self.assertIn("通过 %d" % len(run_all.PACKAGE_STAGE_CONSUMERS), harness.result_line(proc))

    def test_a_failing_prestage_short_circuits_the_whole_run_and_names_itself(self):
        repo = consumer_repo("pack-fail")
        pack = write_script(repo, "fake_pack.py", FAKE_PACK_FAIL)
        proc = harness.run(repo, "-j", "4", env={"MMDM_TEST_PACK": pack})
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn("rc=7", proc.stdout + proc.stderr)
        self.assertIn(pack, proc.stderr, "短路要点名失败的那条命令")
        self.assertIn("[FAKE-PACK] boom", proc.stderr)
        self.assertEqual(ran_modules(repo), [], "前置阶段失败 ⇒ 一个模块都不许跑")
        body = harness.result_body(proc)
        self.assertEqual(harness.section_names(body), [], "短路时没有模块小节")
        self.assertIn("[STAGE] 前置阶段失败 ⇒ 整跑短路：rc=7 命令=%s" % pack, body)
        self.assertIn("未跑 全部", harness.result_line(proc))
        self.assertIn("prestage = 失败 ⇒ 短路整跑", body)
        self.assertEqual(len(invocations(repo)), 1)

    def test_no_consumer_means_no_pack(self):
        repo = harness.make_repo("pack-unneeded", {"test_aaa.py": MARKING_MODULE})
        pack = write_script(repo, "fake_pack.py", FAKE_PACK)
        proc = harness.run(repo, env={"MMDM_TEST_PACK": pack})
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(invocations(repo), [], "没人要包就不该打包")
        self.assertIn("prestage = 未跑（本次没有需要打包产物的模块）", harness.result_body(proc))
        self.assertEqual(ran_modules(repo), ["test_aaa.py"])


class ConsumerListIsRealTest(unittest.TestCase):
    def test_the_consumer_list_matches_the_real_call_sites(self):
        found = set()
        for path in glob.glob(os.path.join(HERE, "test_*.py")):
            with open(path, "r", encoding="utf-8") as handle:
                if re.search(r"support\.package(_once)?\(", handle.read()):
                    found.add(os.path.splitext(os.path.basename(path))[0])
        self.assertEqual(found, set(run_all.PACKAGE_STAGE_CONSUMERS),
                         "名单与真正的调用点对不上：多的是 %s，少的是 %s"
                         % (sorted(found - set(run_all.PACKAGE_STAGE_CONSUMERS)),
                            sorted(set(run_all.PACKAGE_STAGE_CONSUMERS) - found)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
