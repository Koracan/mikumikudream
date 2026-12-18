#!/usr/bin/env python3
import glob
import os
import re
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if TESTS not in sys.path:
    sys.path.insert(0, TESTS)

import run_all            # noqa: E402
import run_all_harness as harness  # noqa: E402
import run_all_collect  # noqa: E402

PYTHON = sys.executable

MARKING_MODULE = '''import os
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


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
    return {name + ".py": MARKING_MODULE for name in run_all.PACKAGE_CONSUMERS}


def consumer_repo(name):
    return harness.make_repo(name, {}, full=consumer_modules(),
                             package_consumers=run_all.PACKAGE_CONSUMERS)


def write_script(repo, name, text):
    path = os.path.join(repo, name)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
    return '"%s" "%s"' % (PYTHON, path)


def invocations(repo):
    return sorted(os.path.basename(p) for p in glob.glob(os.path.join(repo, "pack-invocation-*.txt")))


def ran_modules(repo):
    names = []
    for path in glob.glob(os.path.join(repo, "ran-*.txt")):
        names.append(os.path.basename(path)[len("ran-"):-len(".txt")])
    return sorted(names)


class PackagingHappensOnceTest(unittest.TestCase):
    def test_the_pack_runs_once_for_the_whole_run(self):
        repo = consumer_repo("pack-once")
        pack = write_script(repo, "fake_pack.py", FAKE_PACK)
        proc = harness.run(repo, "--tier", "full", "-j", "4", env={"MMDM_TEST_PACK": pack})
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(len(invocations(repo)), 1,
                         "packaging may happen exactly once in one whole run: %s" % invocations(repo))
        self.assertEqual(len(ran_modules(repo)), len(run_all.PACKAGE_CONSUMERS),
                         "the consuming modules still have to run themselves: %s" % ran_modules(repo))
        body = harness.result_body(proc)
        stages = harness.records(proc, "stage")
        self.assertEqual(len(stages), 1, body[:2000])
        self.assertEqual(stages[0].get("name"), "package", stages)
        self.assertIs(stages[0].get("ran"), True, stages)
        self.assertEqual(stages[0].get("rc"), 0, stages)
        self.assertEqual(stages[0].get("command"), pack, stages)
        self.assertEqual(harness.run_record(proc).get("passed"), len(run_all.PACKAGE_CONSUMERS))

    def test_a_failing_prestage_short_circuits_the_whole_run_and_names_itself(self):
        repo = consumer_repo("pack-fail")
        pack = write_script(repo, "fake_pack.py", FAKE_PACK_FAIL)
        proc = harness.run(repo, "--tier", "full", "-j", "4", env={"MMDM_TEST_PACK": pack})
        self.assertEqual(proc.returncode, run_all.RUN_EXIT_NO_VERDICT, proc.stdout + proc.stderr)
        self.assertNotEqual(proc.returncode, run_all.RUN_EXIT_PRODUCT_RED,
                            "nothing was judged here: the product-red code would be a lie")
        self.assertNotEqual(proc.returncode, run_all.RUN_EXIT_REFUSED,
                            "the prestage did run; this is not a refusal")
        stages = harness.records(proc, "stage")
        self.assertEqual(len(stages), 1, stages)
        self.assertEqual([row.get("rc") for row in stages], [7],
                         "the stage record has to carry the real pack exit code: %r" % stages)
        self.assertEqual(stages[0].get("command"), pack, stages)
        self.assertEqual(ran_modules(repo), [], "the prestage failed => not a single module may run")
        self.assertEqual(harness.records(proc, "module"), [], "a short-circuited run has no module records")
        self.assertEqual(harness.records(proc, "case"), [], "a short-circuited run has no case records")
        self.assertEqual(harness.header_cell(proc, "verdict"), "no-verdict")
        self.assertTrue(harness.header_cell(proc, "collected").startswith("0 cases"),
                        harness.header_cell(proc, "collected"))
        self.assertEqual(len(invocations(repo)), 1)

    def test_no_consumer_means_no_pack(self):
        repo = harness.make_repo("pack-unneeded", {"test_aaa.py": MARKING_MODULE})
        pack = write_script(repo, "fake_pack.py", FAKE_PACK)
        proc = harness.run(repo, env={"MMDM_TEST_PACK": pack})
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(invocations(repo), [], "if nobody wants the package it must not be packaged")
        stages = harness.records(proc, "stage")
        self.assertEqual(len(stages), 1, stages)
        self.assertIs(stages[0].get("ran"), False, stages)
        self.assertIn("no module that needs packaged artifacts", str(stages[0].get("why")), stages)
        self.assertEqual(ran_modules(repo), ["test_aaa.py"])


class ConsumerListIsRealTest(unittest.TestCase):
    def test_the_consumer_list_matches_the_real_call_sites(self):
        found = set()
        for directory in run_all_collect.MODULE_DIRS:
            for path in glob.glob(os.path.join(directory, "test_*.py")):
                with open(path, "r", encoding="utf-8") as handle:
                    if re.search(r"support\.package(_once)?\(", handle.read()):
                        found.add(os.path.splitext(os.path.basename(path))[0])
        self.assertEqual(found, set(run_all.PACKAGE_CONSUMERS),
                         "the registry does not line up with the real call sites: extra %s, missing %s"
                         % (sorted(found - set(run_all.PACKAGE_CONSUMERS)),
                            sorted(set(run_all.PACKAGE_CONSUMERS) - found)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
