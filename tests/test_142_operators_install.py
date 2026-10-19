#!/usr/bin/env python3
# -*- coding: utf-8 -*-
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

#: 这一份交付的注册表（11 / 51 / 50）：模块表十一行、声明 51 条、装成 50 条算子（一个名字两条路
#: 那一条由两份声明给）。加一条算子要连这三行一起看 —— 这个数是这一票交付的注册表本身，不是从别处
#: 抄的期望值。界面层那一条在这个器械里交的是空表（它链的是没有界面层的那个前端），所以它那 0 条
#: 同样是一个读数：那一份清单在这张表里，只是这一版没有东西可交。
MODULE_COUNT = 11
DECLARATION_COUNT = 51
OPERATOR_COUNT = 50

WAY_TOKENS = ("execute", "invoke")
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
    if text_value is None:
        return None
    if text_value == "none":
        return set()
    return set(text_value.split(","))


def ways_by_name(declarations):
    union = {}
    for row in declarations:
        name = row.get("name", "")
        union.setdefault(name, set()).update(way_set(row.get("ways")) or set())
    return union


def installed_ways(operators):
    return dict((row.get("name", ""), way_set(row.get("ways")) or set()) for row in operators)


def way_problems(operators, declarations):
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
        self.assertNotIn("[FAIL]", self.text,
                         "the instrument is not a criterion: problems come out as %r lines only:\n%s"
                         % (PROBLEM_TAG, fold(self.text)))


class TheReadingsSayWhatTheyLeaveOutTest(unittest.TestCase):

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
        self.assertEqual(len(self.operators), OPERATOR_COUNT,
                         "the registry reading covers %d entries and the registry has %d"
                         % (len(self.operators), OPERATOR_COUNT))
        self.assertTrue(ways_by_name(self.declarations),
                        "the declaration reading names nothing => the way check above spins on nothing")


class TheModuleTableTest(unittest.TestCase):
    """模块表：十一行、声明 51 条、装成 50 条算子。"""

    @classmethod
    def setUpClass(cls):
        cls.proc, cls.text = read_unit()
        cls.modules = rows(cls.text, MODULE_TAG)
        cls.declarations = rows(cls.text, DECLARATION_TAG)
        cls.operators = rows(cls.text, OPERATOR_TAG)

    def test_the_table_is_the_ten_modules(self):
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

    @classmethod
    def setUpClass(cls):
        cls.proc, cls.text = read_unit()
        cls.declarations = rows(cls.text, DECLARATION_TAG)
        cls.operators = rows(cls.text, OPERATOR_TAG)

    def test_the_control_arm_is_silent(self):
        self.assertEqual(way_problems(self.operators, self.declarations), [])

    def test_dropping_one_half_of_a_two_way_name_turns_it_red_and_names_it(self):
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
