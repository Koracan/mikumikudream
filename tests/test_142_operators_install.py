#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""安装期那组不变量：问题清单为空、路与实现函数一致、交互路必带上下文（票 03）。

判的是**集合与结论**，不判措辞、不判清单的书写顺序、不判安装函数怎么写：

* **问题清单为空**：器械把安装函数交回来的那份清单逐行打出来（PROBLEM <一句>）。空 = 全装上了。
* **路与实现一致**：器械打了两份读数 —— **声明那一侧**（每份清单里的每一条：名字 + 它自己填了哪几条
  路）与**装完之后注册表那一侧**（每条算子：名字 + 哪几条路真的有实现函数）。一个名字的声明并起来
  必须**正好**是注册表里那一条的路，名字集合也两向相等。两份都是进程里读出来的事实：判据不读源码里
  的清单（那会把书写顺序钉成契约）。
* **每条算子至少有一条路**：none 是一条会被判到的读数，不是"这一行没打出来"。
* **交互路必带上下文**：含 invoke 的算子其 context_requirements 非零 —— 一条要交互上下文的入口
  说不出它要哪几样，前端就只能反推。
* **模块表**：十份清单（九个模块 + 界面层交进来的那一条）、声明合计 50 条、装成 49 条算子（02 的
  事实：一个名字两条路那一条由两份声明给；pick 那一条是票 04 加上的，它只加了一行）。界面层那一条在**这个器械**里是**空的** —— 它链的是
  没有界面层的那个前端，所以那一份清单一条都不交（它有两条的那一版是窗口那个程序）。
* **与随包那个二进制对账**：mmdm.exe --api-json 报的名字集合与本器械读到的注册表**两向相等** ——
  两个读数对账，不抄第三份名单。
* **它的牙自己证明一次**：同一份对账喂给一份被改动过的读数，必须红并点名是哪一个（控制臂先自证真读数
  是绿的）。

射程：这组不变量只覆盖"装完之后注册表里那 49 条算子"。它不判某条算子的行为（那是每条算子自己的判据
与 tests/test_32 那条安全网），不判帮助与机读出口的字节（前六票另有判据钉着），也不判问题的措辞 ——
只判"有没有"，不判它怎么说。
"""
import json
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

BUILD = os.environ.get("MMDM_BUILD") or os.path.join(ROOT, "build")
MMDM = os.environ.get("MMDM_EXE") or os.path.join(BUILD, "mmdm.exe")
UNIT = os.path.join(BUILD, "operators_install_test.exe")
UNIT_HINT = ("build first (or set MMDM_BUILD): the target is operators_install_test,"
             " declared in src/registration/CMakeLists.txt")

#: 02 的事实（此后是 50 / 49：pick 那一条只加了一行、一个新名字；视图状态那两条也各是一行一个名字）：
#: 模块表十行（九个模块 +
#: 界面层那一条）、声明 50 条、装成 49 条算子（一个名字两条路那一条由两份声明给）。加一条算子要连
#: 这三行一起看 —— 这个数是"这一票交付的注册表"本身，不是从别处抄的期望值。界面层那一条在这个器械里交的是**空表**（它链的是没有界面层的那个前端），所以它
#: 那 0 条同样是一个读数：那一份清单**在**这张表里，只是这一版没有东西可交。
MODULE_COUNT = 10
DECLARATION_COUNT = 50
OPERATOR_COUNT = 49

#: 两条路那一位的序列化（器械与这一份判据只认这几个取值；别的写法让读数先红）。
WAY_TOKENS = ("execute", "invoke")
#: 可见性那一格的取值。
VISIBILITY_TOKENS = ("visible", "internal")

PROBLEM_TAG = "PROBLEM "
MODULE_TAG = "MODULE "
DECLARATION_TAG = "DECLARATION "
OPERATOR_TAG = "OPERATOR "


def read_unit():
    if not os.path.isfile(UNIT):
        raise AssertionError("%s was not built (%s)" % (UNIT, UNIT_HINT))
    proc = subprocess.run([UNIT], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT)
    return proc, proc.stdout + proc.stderr


def fold(text, limit=1600):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def rows(text, tag):
    """<tag>k=v k=v ... 的行，逐行读成一份 dict（按键读，不按位置读）。

    一行里没有 key=value 形状的 token 会让那份 dict 少一格 —— 形状由
    TheReadingsSayWhatTheyLeaveOutTest 判，这里不替它编一个缺省值。
    """
    found = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped.startswith(tag):
            continue
        row = {}
        for token in stripped[len(tag):].split():
            key, sep, value = token.partition("=")
            if sep:
                row[key] = value
        found.append(row)
    return found


def way_set(text_value):
    """execute,invoke / execute / invoke / none -> 一组路的 token（None = 这一格根本没打出来）。"""
    if text_value is None:
        return None
    if text_value == "none":
        return set()
    return set(text_value.split(","))


def ways_by_name(declarations):
    """声明那一侧：一个名字的几条声明并起来，得到"这个名字声明了哪几条路"。"""
    union = {}
    for row in declarations:
        name = row.get("name", "")
        union.setdefault(name, set()).update(way_set(row.get("ways")) or set())
    return union


def installed_ways(operators):
    return dict((row.get("name", ""), way_set(row.get("ways")) or set()) for row in operators)


def way_problems(operators, declarations):
    """声明并起来的那一份 == 注册表里那一条（两向，名字集合也两向）。空列表 = 两份说的是同一件事。"""
    problems = []
    declared = ways_by_name(declarations)
    installed = installed_ways(operators)
    for name in sorted(set(declared) - set(installed)):
        problems.append("%s: a declaration names it and the installed registry does not carry it" % name)
    for name in sorted(set(installed) - set(declared)):
        problems.append("%s: the installed registry carries it and no declaration names it" % name)
    for name in sorted(set(declared) & set(installed)):
        if declared[name] != installed[name]:
            problems.append("%s: the declarations say it has the ways %s and the installed entry carries %s"
                            % (name, sorted(declared[name]) or "none", sorted(installed[name]) or "none"))
    return problems


def context_problems(operators):
    """含交互路的算子必须声明它要的上下文那几位（非零）。"""
    problems = []
    for row in operators:
        ways = way_set(row.get("ways")) or set()
        if "invoke" not in ways:
            continue
        if row.get("context", "0") == "0":
            problems.append("%s: it carries the interactive way and declares no context requirement at all"
                            " (context_requirements = 0)" % row.get("name", ""))
    return problems


def wayless(operators):
    return sorted(row.get("name", "") for row in operators
                  if not (way_set(row.get("ways")) or set()))


class TheInstallReadingTest(unittest.TestCase):
    """这一趟读回来的两份读数 + 那份问题清单。"""

    @classmethod
    def setUpClass(cls):
        cls.proc, cls.text = read_unit()
        cls.problems = [line.strip()[len(PROBLEM_TAG):] for line in cls.text.splitlines()
                        if line.strip().startswith(PROBLEM_TAG)]
        cls.modules = rows(cls.text, MODULE_TAG)
        cls.declarations = rows(cls.text, DECLARATION_TAG)
        cls.operators = rows(cls.text, OPERATOR_TAG)

    def test_the_instrument_ran_and_printed_both_readings(self):
        print("[T142] the instrument's verdict: %s" % fold(self.text))
        self.assertEqual(self.proc.returncode, 0,
                         "the instrument did not finish (it only reads the registry):\n%s" % fold(self.text))
        self.assertTrue(self.declarations,
                        "the declaration reading is empty => this criterion would spin on nothing:\n%s"
                        % fold(self.text))
        self.assertTrue(self.operators,
                        "the registry reading is empty => this criterion would spin on nothing:\n%s"
                        % fold(self.text))

    def test_the_problem_list_is_empty(self):
        self.assertEqual(self.problems, [],
                         "the install reported problems: nothing may be installed half-way, so this list has"
                         " to be empty (it is what a front end turns into [FAIL] lines and an abort)")

    def test_the_instrument_reports_nothing_but_its_readings(self):
        #   器械只在自己的那份问题清单里说问题：一行 [FAIL] 意味着"这份读数不成立"。
        self.assertNotIn("[FAIL]", self.text,
                         "the instrument is not a criterion: problems come out as %r lines only:\n%s"
                         % (PROBLEM_TAG, fold(self.text)))


class TheReadingsSayWhatTheyLeaveOutTest(unittest.TestCase):
    """读数先证明自己的形状：一格不缺、取值是那几个 token。它不判产品的对错（那在下面几个用例里）。"""

    @classmethod
    def setUpClass(cls):
        cls.proc, cls.text = read_unit()
        cls.modules = rows(cls.text, MODULE_TAG)
        cls.declarations = rows(cls.text, DECLARATION_TAG)
        cls.operators = rows(cls.text, OPERATOR_TAG)

    def test_every_module_row_carries_a_name_and_a_count(self):
        for row in self.modules:
            with self.subTest(module=row.get("name")):
                self.assertTrue(row.get("name"), "a module row has no name: %r" % row)
                self.assertTrue((row.get("declarations") or "").isdigit(),
                                "a module row has no declaration count: %r" % row)

    def test_every_declaration_row_carries_a_name_and_its_ways(self):
        for row in self.declarations:
            with self.subTest(declaration=row.get("name")):
                self.assertTrue(row.get("module"), "a declaration row names no module: %r" % row)
                self.assertTrue(row.get("name"), "a declaration row has no operator name: %r" % row)
                ways = row.get("ways")
                self.assertTrue(ways == "none" or (ways and set(ways.split(",")) <= set(WAY_TOKENS)),
                                "a declaration row's ways is not %s (or none): %r" % (list(WAY_TOKENS), row))

    def test_every_operator_row_carries_the_cells_a_reader_needs(self):
        for row in self.operators:
            with self.subTest(operator=row.get("name")):
                self.assertTrue(row.get("name"), "an operator row has no name: %r" % row)
                ways = row.get("ways")
                self.assertTrue(ways == "none" or (ways and set(ways.split(",")) <= set(WAY_TOKENS)),
                                "an operator row's ways is not %s (or none): %r" % (list(WAY_TOKENS), row))
                self.assertTrue((row.get("context") or "").isdigit(),
                                "an operator row's context is not a number: %r" % row)
                self.assertIn(row.get("visibility"), VISIBILITY_TOKENS,
                              "an operator row's visibility is not %s: %r" % (list(VISIBILITY_TOKENS), row))
                for cell in ("writes_edit_data", "answer_carries_data"):
                    self.assertIn(row.get(cell), ("0", "1"),
                                  "an operator row's %s is not 0/1: %r" % (cell, row))
                self.assertTrue((row.get("params") or "").isdigit(),
                                "an operator row's param count is not a number: %r" % row)


class TheWaysAreTheFunctionPointersTest(unittest.TestCase):
    """路与实现：至少一条路、声明并起来 == 装完那一条、交互路必带上下文。"""

    @classmethod
    def setUpClass(cls):
        cls.proc, cls.text = read_unit()
        cls.declarations = rows(cls.text, DECLARATION_TAG)
        cls.operators = rows(cls.text, OPERATOR_TAG)

    def test_every_operator_carries_at_least_one_way(self):
        self.assertEqual(wayless(self.operators), [],
                         "these entries have neither execute nor invoke: a name registered without a way is"
                         " an entry nothing can call")

    def test_the_installed_ways_are_the_ways_the_declarations_give(self):
        problems = way_problems(self.operators, self.declarations)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_an_interactive_way_comes_with_a_context_declaration(self):
        problems = context_problems(self.operators)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_two_readings_really_cover_the_whole_registry(self):
        #   两份读数都要真的覆盖到"49 条"这个数上：一份短了的读数不许被读成"没有反例"。
        self.assertEqual(len(self.operators), OPERATOR_COUNT,
                         "the registry reading covers %d entries and the registry has %d"
                         % (len(self.operators), OPERATOR_COUNT))
        self.assertTrue(ways_by_name(self.declarations),
                        "the declaration reading names nothing => the way check above spins on nothing")


class TheModuleTableTest(unittest.TestCase):
    """模块表：十行、声明 50 条、装成 49 条算子（02 的事实 + 后续那几条各一行）。"""

    @classmethod
    def setUpClass(cls):
        cls.proc, cls.text = read_unit()
        cls.modules = rows(cls.text, MODULE_TAG)
        cls.declarations = rows(cls.text, DECLARATION_TAG)
        cls.operators = rows(cls.text, OPERATOR_TAG)

    def test_the_table_is_the_nine_modules(self):
        #   其中一行不是模块：界面层交进来的那份算子清单（"哪一份进来"由链接决定，见
        #   operators/interface_layer_operators.h）。它照样占一行 —— 装一次就把它一起装上。
        self.assertEqual(len(self.modules), MODULE_COUNT,
                         "the module table has %d rows and the registry is grown from %d lists"
                         % (len(self.modules), MODULE_COUNT))
        names = [row.get("name") for row in self.modules]
        self.assertEqual(len(set(names)), len(names), "two module rows share a name: %s" % sorted(names))

    def test_the_declaration_count_is_the_fact_the_install_was_built_from(self):
        added = sum(int(row.get("declarations") or 0) for row in self.modules)
        self.assertEqual(added, DECLARATION_COUNT,
                         "the module table adds up to %d declarations (the lists are: %s)"
                         % (added, ", ".join("%s=%s" % (row.get("name"), row.get("declarations"))
                                            for row in self.modules)))
        self.assertEqual(len(self.declarations), DECLARATION_COUNT,
                         "the instrument printed %d declaration rows and the table adds up to %d"
                         % (len(self.declarations), DECLARATION_COUNT))

    def test_the_declarations_installed_as_the_operators(self):
        #   50 条声明 -> 49 条算子：恰好一个名字由两份声明给（一个名字两条路那一条）。
        names = ways_by_name(self.declarations)
        self.assertEqual(len(names), OPERATOR_COUNT,
                         "%d distinct names come out of %d declarations" % (len(names), DECLARATION_COUNT))
        two_halves = sorted(name for name in names
                            if sum(1 for row in self.declarations if row.get("name") == name) > 1)
        self.assertEqual(len(two_halves), DECLARATION_COUNT - OPERATOR_COUNT,
                         "the names carrying more than one declaration are %s" % two_halves)
        self.assertEqual(len(self.operators), OPERATOR_COUNT,
                         "the installed registry carries %d operators" % len(self.operators))


class TheShippedExitNamesTheSameOperatorsTest(unittest.TestCase):
    """随包那个二进制（build/mmdm.exe）与器械读到的注册表：名字集合两向相等。"""

    @classmethod
    def setUpClass(cls):
        cls.proc, cls.text = read_unit()
        cls.operators = rows(cls.text, OPERATOR_TAG)
        cls.exit_proc = subprocess.run([MMDM, "--api-json"], capture_output=True, text=True,
                                       encoding="utf-8", errors="replace", cwd=ROOT)
        cls.payload = json.loads(cls.exit_proc.stdout) if cls.exit_proc.returncode == 0 else None

    def test_the_exit_ran(self):
        self.assertEqual(self.exit_proc.returncode, 0,
                         "mmdm --api-json did not run:\n%s"
                         % fold(self.exit_proc.stdout + self.exit_proc.stderr))

    def test_the_two_readings_name_the_same_operators(self):
        self.assertIsNotNone(self.payload,
                             "the shipped exit produced no reading at all, so the two reads cannot be"
                             " reconciled:\n%s" % fold(self.exit_proc.stdout + self.exit_proc.stderr))
        mine = sorted(row.get("name", "") for row in self.operators)
        theirs = sorted(str(entry.get("name", "")) for entry in (self.payload.get("operators") or []))
        self.assertEqual(sorted(set(theirs) - set(mine)), [],
                         "the shipped exit lists entries the instrument's registry does not carry: the two"
                         " front ends and this instrument do not read the same install")
        self.assertEqual(sorted(set(mine) - set(theirs)), [],
                         "the instrument's registry carries entries the shipped exit does not list")


class TheAgreementCanGoRedTest(unittest.TestCase):
    """反证：那条对账真的判得动（控制臂先自证真读数是绿的，再各注入一次坏）。"""

    @classmethod
    def setUpClass(cls):
        cls.proc, cls.text = read_unit()
        cls.declarations = rows(cls.text, DECLARATION_TAG)
        cls.operators = rows(cls.text, OPERATOR_TAG)

    def test_the_control_arm_is_silent(self):
        self.assertEqual(way_problems(self.operators, self.declarations), [])

    def test_dropping_one_half_of_a_two_way_name_turns_it_red_and_names_it(self):
        #   一个名字两条路那一条的两份声明里摘掉一份 => 声明并起来少一条路，注册表那一条还带着。
        declared = ways_by_name(self.declarations)
        victim = next(name for name, ways in declared.items()
                      if len(ways) > 1
                      and sum(1 for row in self.declarations if row.get("name") == name) > 1)
        pruned = list(self.declarations)
        for index, row in enumerate(pruned):
            if row.get("name") == victim:
                del pruned[index]
                break
        problems = way_problems(self.operators, pruned)
        self.assertTrue(problems, "%s lost one of its two declarations and the criterion is still green" % victim)
        self.assertIn(victim, "\n".join(problems))

    def test_a_way_the_declarations_do_not_give_turns_it_red_and_names_it(self):
        rows_copy = [dict(row) for row in self.operators]
        victim = next(row for row in rows_copy if row.get("ways") == "execute")
        victim["ways"] = "execute,invoke"
        problems = way_problems(rows_copy, self.declarations)
        self.assertTrue(problems, "an entry gained a way its declarations never gave and the criterion is"
                                  " still green => it spins on nothing")
        self.assertIn(victim["name"], "\n".join(problems))

    def test_the_context_check_goes_red_on_an_interactive_entry_without_one(self):
        rows_copy = [dict(row) for row in self.operators]
        victim = next(row for row in rows_copy if "invoke" in (way_set(row.get("ways")) or set()))
        victim["context"] = "0"
        problems = context_problems(rows_copy)
        self.assertTrue(problems, "an interactive entry declaring no context requirement passed the check")
        self.assertIn(victim["name"], "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
