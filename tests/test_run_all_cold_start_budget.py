#!/usr/bin/env python3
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

OVER_BUDGET_REASON = re.compile(r"^\[OVER-BUDGET\]   (?P<name>\S+) 起了 (?P<cold>\d+) 次窗口"
                                r"（预算 (?P<budget>\d+) 次）", re.M)
MODULE_ROW = re.compile(r"^\[MODULE\] module=(?P<module>\S+) cases=\d+ elapsed=\S+ "
                        r"window_cold_starts=(?P<cold>\d+) window_cold_start_budget=(?P<budget>\S+)$")


def window_repo(name, module_text, budget):
    """一个假仓库：模块起「窗口」，而 runner 的副本里给它装上那一笔预算。"""
    registry = {"WINDOW_COLD_START_BUDGETS": {"test_zzz_window": (budget, "夹具给的预算")}}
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
        self.assertTrue(declared, "一个声明起窗口的模块都没有 ⇒ 那张表在判一件不发生的事")
        self.assertEqual(sorted(table - declared), [],
                         "预算表里有模块没声明它起窗口（要么声明漏了，要么表里那条已经不用了）")
        self.assertEqual(sorted(declared - table), [],
                         "这些模块声明起窗口却没有预算 ⇒ 它们的冷启次数无人判")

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
        self.assertTrue(any(name in problem and "理由为空" in problem for problem in problems),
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
                        "删掉一个预算之后这条判定还是绿的 ⇒ 它是空转的：%s" % problems)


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
                         "三条断言读同一串读数，而那一串只起了一次窗口（这里数的是真的进程启动）")
        self.assertNotIn("[OVER-BUDGET]", body)

    def test_per_assertion_window_starts_go_over_budget_and_the_run_names_the_module(self):
        """反证：改回「每条断言起一次窗口」⇒ 红，并点名是哪个模块、起了几次、预算是几次。"""
        repo = window_repo("over-budget", ONE_WINDOW_PER_ASSERTION, budget=1)
        proc = harness.run(repo, "-j", "1")
        self.assertEqual(proc.returncode, 1,
                         "超预算必须让整跑红：\n%s" % (proc.stdout + proc.stderr))
        body = harness.result_body(proc)
        named = OVER_BUDGET_REASON.search(body)
        self.assertIsNotNone(named, "结果文件里没有点名超预算的模块：\n%s" % body)
        self.assertEqual(named.group("name"), "test_zzz_window")
        self.assertGreater(int(named.group("cold")), int(named.group("budget")))
        self.assertIn("未判定", harness.result_line(proc))
        self.assertIn("test_zzz_window", proc.stdout,
                      "点名要落在 stdout 上（那里才是人先看到的地方）")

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
        counter.note("不是列表")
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
