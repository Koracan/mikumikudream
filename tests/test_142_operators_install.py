#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""削过（票 12）：删掉的是行读取器的九条自我反证、模块表与出口名字的四条同义对账（收拢成「这张表声明的名字就是出口列的名字」那一条）、以及两个 CanGoRed 类。重新立：声明表与出口的名字不再由那一条对账，或某条事实答不出误咬。"""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import instrument_self_report as instrument  # noqa: E402
from api_json_support import WAYS_KEY, api_json_payload  # noqa: E402

BUILD = os.environ.get("MMDM_BUILD") or os.path.join(ROOT, "build")
UNIT = os.path.join(BUILD, "operators_install_test.exe")
UNIT_HINT = ("build first (or set MMDM_BUILD): the target is operators_install_test,"
             " declared in src/registration/CMakeLists.txt")


def read_unit():
    if not os.path.isfile(UNIT):
        raise AssertionError("%s was not built (%s)" % (UNIT, UNIT_HINT))
    return instrument.read(UNIT, cwd=ROOT)


def ways_by_name(declarations):
    union = {}
    for row in declarations:
        union[row["name"]] = union.get(row["name"], frozenset()) | row["ways"]
    return union


def installed_ways(operators):
    return dict((row["name"], row["ways"]) for row in operators)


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
        if "invoke" not in row["ways"]:
            continue
        if row["context"] == 0:
            problems.append("%s: it carries the interactive way and declares no context requirement at all"
                            " (context_requirements = 0)" % row["name"])
    return problems


def wayless(operators):
    return sorted(row["name"] for row in operators if not row["ways"])


def exit_ways_problems(operators, payload):
    """装出来的那一位（哪些前端叫得到它）与产品自己报的那一格逐条对账。"""
    installed = installed_ways(operators)
    reported = dict((str(entry.get("name", "")), set(str(way) for way in entry.get(WAYS_KEY) or []))
                    for entry in payload.get("operators") or [])
    if not reported:
        return ["the shipped exit reports no operator at all => this pair judges nothing"]
    problems = []
    for name in sorted(set(installed) - set(reported)):
        problems.append("the install carries %s and the shipped exit does not list it" % name)
    for name in sorted(set(installed) & set(reported)):
        if reported[name] != installed[name]:
            problems.append("the shipped exit says %s is reachable over %s and the install put %s on it"
                            " (the callable face moved between the two readings)"
                            % (name, sorted(reported[name]) or "no way",
                               sorted(installed[name]) or "no way"))
    return problems


def table_vs_exit_problems(declarations, payload):
    """表里声明的那批名字与产品自己那份机读出口点名的名字：两个独立编出来的读数。"""
    mine = sorted(set(row["name"] for row in declarations))
    theirs = sorted(set(str(entry.get("name", "")) for entry in payload.get("operators") or []))
    if not mine:
        return ["the table declares nothing at all => this pair judges nothing"]
    if not theirs:
        return ["the shipped exit lists no operator at all => this pair judges nothing"]
    problems = []
    for name in sorted(set(mine) - set(theirs)):
        problems.append("the table declares %s and the shipped exit does not list it (the product this"
                        " table is installed into does not carry it)" % name)
    for name in sorted(set(theirs) - set(mine)):
        problems.append("the shipped exit lists %s and no module of this table declares it (the exit and"
                        " the install read two different tables)" % name)
    return problems


def param_count_problems(operators, params):
    problems = []
    counted = {}
    for row in params:
        counted[row["operator"]] = counted.get(row["operator"], 0) + 1
    for row in operators:
        mine = counted.get(row["name"], 0)
        if row["params"] != mine:
            problems.append("%s: its row says params=%d and %d parameter row(s) carry it"
                            % (row["name"], row["params"], mine))
    for name in sorted(set(counted) - set(row["name"] for row in operators)):
        problems.append("%s: parameter rows carry this name and no operator row does" % name)
    return problems


def fold(text, limit=1600):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


class TheInstallReadingTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.reading = read_unit()
        cls.declarations = cls.reading.declarations()
        cls.operators = cls.reading.operators()

    def test_the_problem_list_is_empty(self):
        self.assertEqual(self.reading.problems, [],
                         "the install reported problems: nothing may be installed half-way, so this list has"
                         " to be empty (it is what a front end turns into [FAIL] lines and an abort)")

    def test_the_instrument_reports_nothing_but_its_readings(self):
        self.assertNotIn("[FAIL]", self.reading.all_text,
                         "the instrument is not a criterion: problems come out as PROBLEM lines only:\n%s"
                         % fold(self.reading.text))


class TheLinesHaveOneShapeTest(unittest.TestCase):
    """行形是约定：一行一件事实，带名字与格数；读者整份认得或整份拒绝，不悄悄少读一格。"""

    @classmethod
    def setUpClass(cls):
        cls.reading = read_unit()
        cls.lines = [line for line in cls.reading.text.splitlines() if line.strip()]
        cls.first = cls.reading.modules()[0]["line"]

    def doctored(self, change):
        return "\n".join(change(line) if line == self.first else line for line in self.lines) + "\n"

    def test_the_reading_this_tree_printed_is_read_back_whole(self):
        again = instrument.parse(self.reading.text)
        self.assertEqual(len(again.rows_all), len(self.reading.rows_all),
                         "the same bytes read twice gave two different readings")
        self.assertEqual(again.version, instrument.LINE_VERSION)


class TheWaysAreTheFunctionPointersTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.reading = read_unit()
        cls.declarations = cls.reading.declarations()
        cls.operators = cls.reading.operators()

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


class TheModuleTableTest(unittest.TestCase):
    """这张表是这一次安装的起点：它报的那几行与产品自己那份机读出口是两个独立编出来的读数。"""

    @classmethod
    def setUpClass(cls):
        cls.reading = read_unit()
        cls.modules = cls.reading.modules()
        cls.declarations = cls.reading.declarations()
        cls.operators = cls.reading.operators()
        cls.payload = api_json_payload()

    def test_the_names_this_table_declares_are_the_names_the_shipped_exit_lists(self):
        problems = table_vs_exit_problems(self.declarations, self.payload)
        self.assertEqual(problems, [], "\n".join(problems))


class TheShippedExitNamesTheSameOperatorsTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.reading = read_unit()
        cls.operators = cls.reading.operators()
        cls.params = cls.reading.params()
        cls.payload = api_json_payload()

    def test_the_exit_reports_the_ways_the_install_put_on_each_entry(self):
        problems = exit_ways_problems(self.operators, self.payload)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_parameter_rows_are_the_parameters_the_operator_rows_count(self):
        problems = param_count_problems(self.operators, self.params)
        self.assertEqual(problems, [], "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
