#!/usr/bin/env python3
"""原来这里还判 runner 的 stdout 点名了越预算的模块；现在同一件事读 kind=run 的 unknown 计数，
模块名由读数里的 [MODULE] / kind=module 记录与 header 的 collected 担着。
票 18 削过：八条把预算表 / 宿主表在进程里改一格（空理由、抽掉一条、挪一个模块、多一个类、只留标签）的反证 —— 那是弄坏一份声明的形状才红（裁定 A）；两条 WindowColdStartCounter 的单元用例判的是 runner 内部那个类的形状。坏法记成票面一次注入（改副本里的 window_ledger 一行）。重新立的条件：窗口冷启预算进 runner 自己写下的读数行（今天它在 [MODULE] 行里）。
"""
# SELF-TEST-MODULE: tests/run_all.py -- the window cold-start budget
import os
import re
import shutil
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import run_all            # noqa: E402
import run_all_harness as harness  # noqa: E402
import window_ledger      # noqa: E402

FIDEL_BINARY = os.path.join(os.environ.get("WINDIR", "C:/Windows"), "System32", "where.exe")


def install_fake_window(repo):
    gui = os.path.join(repo, "build", run_all.WINDOW_BINARY_NAME)
    shutil.copyfile(FIDEL_BINARY, gui)
    return repo

COUNTS_MODULE = """import os
import subprocess
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FAKE = os.path.join(HERE, "build", "%s")


def window():
    \"\"\"一次窗口调用。夹具里那个「窗口」是改名后的 where.exe，所以读数就是它自己的输出。\"\"\"
    return subprocess.run([FAKE, "setup"], capture_output=True, text=True)
""" % "mmdm_gui.exe"

ONE_WINDOW_THEN_MANY_ASSERTIONS = COUNTS_MODULE + '''
# 一次窗口调用跑完那一串读数，断言逐条读它（票 18 第 1 项的做法）。逐字一样的**只读**
# 命令行只起一次窗口 —— 夹具里那本记忆就是全仓那份做法（test_13_gui_shell.py）的形状。
_MEMO = {}


def window():
    if "reading" not in _MEMO:
        _MEMO["reading"] = subprocess.run([FAKE, "setup"], capture_output=True, text=True).stdout
    return _MEMO["reading"]


class BatchedProbeTest(unittest.TestCase):
    """三条断言读同一串读数，而那一串只起了一次窗口。"""

    def test_first_reading(self):
        self.assertIsInstance(window(), str)

    def test_second_reading(self):
        self.assertEqual(window(), window())

    def test_third_reading(self):
        self.assertEqual(window(), window())
'''

ONE_WINDOW_PER_ASSERTION = COUNTS_MODULE + '''

class PerAssertionProbeTest(unittest.TestCase):
    """反证那一臂：每条断言各起一次窗口（票 18 要换掉的那种写法）。"""

    def test_first(self):
        self.assertIsInstance(window().returncode, int)

    def test_second(self):
        self.assertIsInstance(window().returncode, int)

    def test_third(self):
        self.assertIsInstance(window().returncode, int)
'''

OVER_BUDGET_REASON = re.compile(r"^\[OVER-BUDGET\]   (?P<name>\S+) started (?P<cold>\d+) windows"
                                r" \(budget (?P<budget>\d+)\)", re.M)
MODULE_ROW = re.compile(r"^\[MODULE\] module=(?P<module>\S+) cases=\d+ blocks=(?P<blocks>\d+) "
                        r"window_cold_starts=(?P<cold>\d+) window_cold_start_budget=(?P<budget>\S+)$")


def window_repo(name, module_text, budget):
    registry = {"WINDOW_COLD_START_BUDGETS": {"test_zzz_window": (budget, "the budget the fixture gives")},
                "WINDOW_HOST_REASONS": {"test_zzz_window": "[window-run] the fixture keeps this module on the window host, and it says so here"},
                "WINDOW_HOST_CLASSES": {"window-run": "the fixture's only host class: what it judges is a window"}}
    repo = harness.make_repo(name, {"test_zzz_window.py": module_text}, registries=registry,
                             ninja=None)
    return install_fake_window(repo)


class BudgetTableShapeTest(unittest.TestCase):

    def test_the_table_itself_has_no_problems(self):
        self.assertEqual(run_all.cold_start_budget_problems(), [])

    def test_every_window_module_is_covered_and_every_budget_is_a_real_module(self):
        table = set(run_all.WINDOW_COLD_START_BUDGETS)
        declared = set(run_all.declared_window_modules())
        self.assertTrue(declared, "not a single module declares that it starts windows => that table is judging something that never happens")
        self.assertEqual(sorted(table - declared), [],
                         "the budget table holds a module that does not declare that it starts windows (either the declaration is missing or that entry is obsolete)")
        self.assertEqual(sorted(declared - table), [],
                         "these modules declare that they start windows and have no budget => nobody judges their cold-start count")


class HostDistributionTableTest(unittest.TestCase):

    def test_the_two_tables_cover_the_budget_table_both_ways(self):
        self.assertEqual(run_all.host_distribution_problems(), [],
                         "the host-distribution table and the cold-start budget table do not agree "
                         "(one module, one host)")


class ColdStartIsCountedNotEstimatedTest(unittest.TestCase):

    def test_a_module_inside_its_budget_is_green_and_the_count_is_in_the_file(self):
        repo = window_repo("inside-budget", ONE_WINDOW_THEN_MANY_ASSERTIONS, budget=1)
        proc = harness.run(repo, "-j", "1")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        body = harness.result_body(proc)
        rows = [MODULE_ROW.match(line) for line in body.splitlines()
                if line.startswith("[MODULE] ")]
        self.assertEqual(len(rows), 1, body)
        self.assertEqual(rows[0].group("module"), "test_zzz_window")
        self.assertEqual(rows[0].group("budget"), "1")
        self.assertEqual(rows[0].group("cold"), "1",
                         "the three assertions read one string of readings, and that string started only one window (what is counted here are real process launches)")
        self.assertNotIn("[OVER-BUDGET]", body)

    def test_per_assertion_window_starts_go_over_budget_and_the_run_names_the_module(self):
        repo = window_repo("over-budget", ONE_WINDOW_PER_ASSERTION, budget=1)
        proc = harness.run(repo, "-j", "1")
        self.assertEqual(proc.returncode, run_all.RUN_EXIT_NO_VERDICT,
                         "going over budget voids the module's verdict, so this run produced no verdict"
                         " (its own code, not the product-red one):\n%s" % (proc.stdout + proc.stderr))
        body = harness.result_body(proc)
        named = OVER_BUDGET_REASON.search(body)
        self.assertIsNotNone(named, "the result file does not name the module that went over budget:\n%s" % body)
        self.assertEqual(named.group("name"), "test_zzz_window")
        self.assertGreater(int(named.group("cold")), int(named.group("budget")))
        self.assertGreater(harness.run_record(proc).get("unknown") or 0, 0,
                           "going over budget leaves the module's cases undetermined: %s"
                           % harness.run_record(proc))


if __name__ == "__main__":
    unittest.main(verbosity=2)
