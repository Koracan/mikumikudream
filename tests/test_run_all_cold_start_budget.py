#!/usr/bin/env python3
# SELF-TEST-MODULE: tests/run_all.py -- the window cold-start budget
"""窗口冷启**预算**这条判据：数是被**判**出来的，不是被写出来的。

一个「窗口冷启」= 一次窗口二进制（mmdm_gui.exe）的进程启动。它不是按耗时估的：worker 进程里
数的是**真的** launch 次数（钩子就在 subprocess.Popen 那条缝上，也就是窗口二进制被 spawn 的
那一刻），父进程拿这个数与 run_all.WINDOW_COLD_START_BUDGETS 里那个数比。认的是**可执行文件名**，
所以这条判据不依赖跑它那台机器的 PATH / 环境变量 —— 在任何机器上数的是同一件事。

为什么要有它：争用来自反复起**短命窗口进程**（进程创建 + 映像加载 ≈ 0.1-1.2s），不是 CPU 核数
（-j 8 与 -j 4 的实测有效并行度只有 ~4.2，差的那部分正是这个）。「一次窗口调用跑一串 op，
断言读那一串的逐 op 读数」是省掉它的办法，而这条判据就是让那个办法不退回去的牙。

正控：一个起窗口但**在预算内**的模块 ⇒ 整跑绿、它的冷启次数与预算都落在结果文件里。
反证：把那个模块改回「每条断言起一次窗口」⇒ 起得比预算多 ⇒ **整跑红 + 那个模块的结论作废 +
结果文件点名是哪个模块、起了几次、预算是几次**。
"""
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
#   窗口那一侧的账（含类别表）住在 tests/window_ledger.py，run_all_collect 只是把名字再导出一次：
#   反证要替换的是**持有它的那一层**上的名字，所以下面直接对着那一份打补丁。
import window_ledger      # noqa: E402

#: 一份改名后仍能启动的最小可执行文件（Windows 自带；不依赖本仓的构建，也不需要真 Qt）。
FIDEL_BINARY = os.path.join(os.environ.get("WINDIR", "C:/Windows"), "System32", "where.exe")


def install_fake_window(repo):
    """在假仓库里放一份叫那个名字的「窗口二进制」：一份改名后仍能启动的小程序。

    钩子只按**可执行文件名**数，所以起的是不是产品在这一族判据里不重要 —— 重要的是
    「一次窗口调用 = 一次进程启动」这条等式在夹具里也成立，于是反证不用真窗口就能跑。
    """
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
#: 模块行**没有** elapsed（块并发之后它不再是一个时长），它带的是**块数**。
MODULE_ROW = re.compile(r"^\[MODULE\] module=(?P<module>\S+) cases=\d+ blocks=(?P<blocks>\d+) "
                        r"window_cold_starts=(?P<cold>\d+) window_cold_start_budget=(?P<budget>\S+)$")


def window_repo(name, module_text, budget):
    """一个假仓库：模块起「窗口」，而 runner 的副本里给它装上那一笔预算。"""
    registry = {"WINDOW_COLD_START_BUDGETS": {"test_zzz_window": (budget, "the budget the fixture gives")},
                "WINDOW_HOST_REASONS": {"test_zzz_window": "[window-run] the fixture keeps this module on the window host, and it says so here"},
                #   这份账只带它自己用的那一类：类词表与理由表两向对账（定义了没人用也红）。
                "WINDOW_HOST_CLASSES": {"window-run": "the fixture's only host class: what it judges is a window"}}
    #   ninja=None：不要那份假构建图 —— 它会把夹具里那个「窗口」认成**异配置产物**，
    #   于是这一个模块的结论先被 [NOT-RUN] 作废（另一条守卫在起作用，与本族无关）。
    repo = harness.make_repo(name, {"test_zzz_window.py": module_text}, registries=registry,
                             ninja=None)
    return install_fake_window(repo)


class BudgetTableShapeTest(unittest.TestCase):
    """这张表自己：模块真实存在、预算是非负整数、理由非空，外加**双向**（不只查表里的）。"""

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
        """反向那一半的反证：表里删掉一个真的在起窗口的模块 ⇒ 那条判定必须红并点名它。"""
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
    """判据的**宿主分布**（票 08 的迁移清单）：两张表与预算表逐键对上，理由逐条非空。

    这张表是那一票的结论（哪些模块改走没有窗口的宿主、哪些留下），所以它自己也要会红：光写在注释里的
    清单会漂，而"哪个模块开在哪台宿主上"是判出来的。
    """

    def test_the_two_tables_cover_the_budget_table_both_ways(self):
        self.assertEqual(run_all.host_distribution_problems(), [],
                         "the host-distribution table and the cold-start budget table do not agree "
                         "(one module, one host)")

    def test_a_module_that_moved_and_kept_its_budget_is_refused(self):
        """反证：改走没有窗口的宿主那个模块又拿到一条窗口冷启预算 ⇒ 红并点名它（一句话两个去向）。"""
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
        """反证：把留下那一份里的一条理由抹空 ⇒ 红并点名那一条（与预算表同一个口径）。"""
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
        """反证：从「留下」那一份里删掉一个模块 ⇒ 红并点名它（迁移清单不许悄悄少一条）。"""
        saved = run_all.WINDOW_HOST_REASONS
        dropped = sorted(saved)[0]
        run_all.WINDOW_HOST_REASONS = dict((name, why) for name, why in saved.items() if name != dropped)
        try:
            problems = run_all.host_distribution_problems()
        finally:
            run_all.WINDOW_HOST_REASONS = saved
        self.assertTrue(any(dropped in problem for problem in problems), problems)

    def test_a_reason_without_a_class_tag_is_refused(self):
        """反证：把留下那一份里的一条理由的**类别**抹掉 ⇒ 红并点名（一份说不出类别的清单读不出结论）。"""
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
        """反证：类别表里加一条**没有任何理由用**的类别 ⇒ 红并点名它（没有行的类是对世界的一句假话）。

        这是那两向里**反向**那一半：用了没定义的类由 test_a_reason_without_a_class_tag_is_refused 判，
        定义了却没有理由用由这一条判。两条一起才钉住"类词与实际用词逐字对上"。
        """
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
        """反证：一条理由只写了类别、什么都没说 ⇒ 红并点名。"""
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
    """那个数是**真的数出来的**：正控（预算内 ⇒ 绿且数落在文件里）+ 反证（超预算 ⇒ 红并点名）。"""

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
        """反证：改回「每条断言起一次窗口」⇒ 结论作废，并点名是哪个模块、起了几次、预算是几次。

        退出码是**未判定那个**（票 load/03）：超预算作废的是**结论**，这一跑一条 fail/error 都没有。
        """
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
        self.assertIn("unknown", harness.result_line(proc))
        self.assertIn("test_zzz_window", proc.stdout,
                      "the naming has to land on stdout (that is where a human looks first)")

    def test_the_budget_is_a_ceiling_not_a_target(self):
        """预算是**上限**：起得比预算少不许红（少起窗口是这一项的目的，不是回归）。"""
        repo = window_repo("under-budget", ONE_WINDOW_PER_ASSERTION, budget=99)
        proc = harness.run(repo, "-j", "1")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertNotIn("[OVER-BUDGET]", harness.result_body(proc))


class TheCounterIsOnTheProcessSeamTest(unittest.TestCase):
    """那个钩子数的是**进程启动**这条缝，不是 stdout 里的一行、也不是按耗时估的。"""

    def test_the_counter_notices_a_window_launch_only(self):
        counter = run_all.WindowColdStartCounter()
        counter.note([os.path.join("somewhere", run_all.WINDOW_BINARY_NAME), "--help", "x"])
        counter.note(["C:\\elsewhere\\mmdm.exe", "--version"])
        counter.note("not a list")
        counter.note([42])
        self.assertEqual(counter.count, 1)
        self.assertTrue(counter.commands and run_all.WINDOW_BINARY_NAME in counter.commands[0])

    def test_the_counter_takes_a_relative_path_too(self):
        """认的是**文件名**，不是那条路径：相对路径的调用点也算一次（因此不依赖 PATH）。"""
        counter = run_all.WindowColdStartCounter()
        counter.note([run_all.WINDOW_BINARY_NAME])
        self.assertEqual(counter.count, 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
