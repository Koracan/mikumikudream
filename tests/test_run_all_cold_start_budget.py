#!/usr/bin/env python3
"""原来这里还判 runner 的 stdout 点名了越预算的模块；现在同一件事读 kind=run 的 unknown 计数，
模块名由读数里的 [MODULE] / kind=module 记录与 header 的 collected 担着。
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

    def test_a_budget_with_no_reason_is_refused(self):
        table = dict(run_all.WINDOW_COLD_START_BUDGETS)
        name = sorted(table)[0]
        table[name] = (table[name][0], "   ")
        saved = run_all.WINDOW_COLD_START_BUDGETS
        run_all.WINDOW_COLD_START_BUDGETS = table
        try:
            problems = run_all.cold_start_budget_problems()
        finally:
            run_all.WINDOW_COLD_START_BUDGETS = saved
        self.assertTrue(any(name in problem and "the reason is empty" in problem for problem in problems),
                        problems)

    def test_a_module_that_starts_windows_without_a_budget_is_refused(self):
        saved = run_all.WINDOW_COLD_START_BUDGETS
        dropped = sorted(saved)[0]
        run_all.WINDOW_COLD_START_BUDGETS = {name: value for name, value in saved.items()
                                             if name != dropped}
        try:
            problems = run_all.cold_start_budget_problems()
        finally:
            run_all.WINDOW_COLD_START_BUDGETS = saved
        self.assertTrue(any(dropped in problem for problem in problems),
                        "after deleting one budget this criterion is still green => it spins on nothing: %s" % problems)


class HostDistributionTableTest(unittest.TestCase):

    def test_the_two_tables_cover_the_budget_table_both_ways(self):
        self.assertEqual(run_all.host_distribution_problems(), [],
                         "the host-distribution table and the cold-start budget table do not agree "
                         "(one module, one host)")

    def test_a_module_that_moved_and_kept_its_budget_is_refused(self):
        moved = sorted(run_all.WINDOWLESS_HOST_MODULES)[0]
        saved = run_all.WINDOW_COLD_START_BUDGETS
        table = dict(saved)
        table[moved] = (1, "a budget a module that moved to the host with no window must not have")
        run_all.WINDOW_COLD_START_BUDGETS = table
        try:
            problems = run_all.host_distribution_problems()
        finally:
            run_all.WINDOW_COLD_START_BUDGETS = saved
        self.assertTrue(any(moved in problem for problem in problems),
                        "a module registered on both hosts is still green: %s" % problems)

    def test_a_reason_that_is_empty_is_refused(self):
        stayed = sorted(run_all.WINDOW_HOST_REASONS)[0]
        saved = run_all.WINDOW_HOST_REASONS
        table = dict(saved)
        table[stayed] = "   "
        run_all.WINDOW_HOST_REASONS = table
        try:
            problems = run_all.host_distribution_problems()
        finally:
            run_all.WINDOW_HOST_REASONS = saved
        self.assertTrue(any(stayed in problem and "the reason is empty" in problem for problem in problems),
                        problems)

    def test_a_module_the_table_forgets_is_refused(self):
        saved = run_all.WINDOW_HOST_REASONS
        dropped = sorted(saved)[0]
        run_all.WINDOW_HOST_REASONS = dict((name, why) for name, why in saved.items() if name != dropped)
        try:
            problems = run_all.host_distribution_problems()
        finally:
            run_all.WINDOW_HOST_REASONS = saved
        self.assertTrue(any(dropped in problem for problem in problems), problems)

    def test_a_reason_without_a_class_tag_is_refused(self):
        stayed = sorted(run_all.WINDOW_HOST_REASONS)[0]
        saved = run_all.WINDOW_HOST_REASONS
        table = dict(saved)
        table[stayed] = "some prose with no class tag at all"
        run_all.WINDOW_HOST_REASONS = table
        try:
            problems = run_all.host_distribution_problems()
        finally:
            run_all.WINDOW_HOST_REASONS = saved
        self.assertTrue(any(stayed in problem and "known host classes" in problem for problem in problems),
                        problems)

    def test_a_class_that_no_reason_uses_is_refused(self):
        saved = window_ledger.WINDOW_HOST_CLASSES
        table = dict(saved)
        table["script-blocked"] = "a class that no reason on the window side carries any more"
        window_ledger.WINDOW_HOST_CLASSES = table
        try:
            problems = run_all.host_distribution_problems()
        finally:
            window_ledger.WINDOW_HOST_CLASSES = saved
        self.assertTrue(any("script-blocked" in problem and "no reason uses it" in problem
                            for problem in problems),
                        "a class with no row is still green => the two-way check is missing: %s" % problems)
        self.assertEqual(run_all.host_distribution_problems(), [],
                         "the control group (the untouched table) is red to begin with")

    def test_a_reason_that_is_only_a_tag_is_refused(self):
        stayed = sorted(run_all.WINDOW_HOST_REASONS)[0]
        saved = run_all.WINDOW_HOST_REASONS
        table = dict(saved)
        table[stayed] = "[window-run] "
        run_all.WINDOW_HOST_REASONS = table
        try:
            problems = run_all.host_distribution_problems()
        finally:
            run_all.WINDOW_HOST_REASONS = saved
        self.assertTrue(any(stayed in problem and "only the class tag" in problem for problem in problems),
                        problems)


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

    def test_the_budget_is_a_ceiling_not_a_target(self):
        repo = window_repo("under-budget", ONE_WINDOW_PER_ASSERTION, budget=99)
        proc = harness.run(repo, "-j", "1")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertNotIn("[OVER-BUDGET]", harness.result_body(proc))


class TheCounterIsOnTheProcessSeamTest(unittest.TestCase):

    def test_the_counter_notices_a_window_launch_only(self):
        counter = run_all.WindowColdStartCounter()
        counter.note([os.path.join("somewhere", run_all.WINDOW_BINARY_NAME), "--help", "x"])
        counter.note(["C:\\elsewhere\\mmdm.exe", "--version"])
        counter.note("not a list")
        counter.note([42])
        self.assertEqual(counter.count, 1)
        self.assertTrue(counter.commands and run_all.WINDOW_BINARY_NAME in counter.commands[0])

    def test_the_counter_takes_a_relative_path_too(self):
        counter = run_all.WindowColdStartCounter()
        counter.note([run_all.WINDOW_BINARY_NAME])
        self.assertEqual(counter.count, 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
