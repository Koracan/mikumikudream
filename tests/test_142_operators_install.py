#!/usr/bin/env python3
# -*- coding: utf-8 -*-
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


def module_table_problems(modules, declarations):
    """模块表那一份读数自己跟自己两向对账：行数、每行数的格数、行与声明行谁也说不上对方。"""
    printed = [row["name"] for row in modules]
    if not printed:
        return ["the instrument printed no module row at all: the table this install is grown from is the"
                " thing this criterion judges, so an empty table is a red and not a pass"]
    problems = []
    for name in sorted(set(printed)):
        if printed.count(name) > 1:
            problems.append("%s: two module rows share this name (one row per list)" % name)
    counted = {}
    for row in declarations:
        counted[row["module"]] = counted.get(row["module"], 0) + 1
    for name in sorted(set(counted) - set(printed)):
        problems.append("the module %s: %d declaration row(s) carry it and the table printed no module row"
                        " for it (the table's own count lost a row)" % (name, counted[name]))
    for row in modules:
        mine = counted.get(row["name"], 0)
        if row["declarations"] != mine:
            problems.append("the module %s: its row says declarations=%d and %d declaration row(s) carry"
                            " that module (the same table read twice disagrees with itself)"
                            % (row["name"], row["declarations"], mine))
    added = sum(row["declarations"] for row in modules)
    if added != len(declarations):
        problems.append("the module rows add up to %d declarations and the instrument printed %d"
                        " declaration row(s)" % (added, len(declarations)))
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


def param_face_problems(params, payload):
    """参数表：器械报的那一份与出口报的那一份逐条对账（名字、必填、类型）。"""
    mine = {}
    for row in params:
        mine.setdefault(row["operator"], []).append(row)
    theirs = dict((str(entry.get("name", "")), entry.get("params") or [])
                  for entry in payload.get("operators") or [])
    if not theirs:
        return ["the shipped exit reports no operator at all => this pair judges nothing"]
    problems = []
    for name in sorted(set(mine) & set(theirs)):
        my_rows = mine[name]
        their_rows = theirs[name]
        if [row["name"] for row in my_rows] != [str(entry.get("name", "")) for entry in their_rows]:
            problems.append("%s: the install carries the parameters %s and the shipped exit lists %s"
                            % (name, [row["name"] for row in my_rows],
                               [str(entry.get("name", "")) for entry in their_rows]))
            continue
        for row, entry in zip(my_rows, their_rows):
            label = "the parameter %s of %s" % (row["name"], name)
            if bool(row["required"]) != bool(entry.get("required")):
                problems.append("%s: the install says required=%d and the shipped exit says %r"
                                % (label, row["required"], entry.get("required")))
            if row["type"] != str(entry.get("type", "")):
                problems.append("%s: the install says the type %r and the shipped exit says %r"
                                % (label, row["type"], entry.get("type")))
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

    def test_the_instrument_ran_and_printed_both_readings(self):
        print("[T142] the instrument's verdict: %s" % fold(self.reading.text))
        self.assertEqual(self.reading.returncode, 0,
                         "the instrument did not finish (it only reads the registry):\n%s"
                         % fold(self.reading.text))
        self.assertTrue(self.declarations,
                        "the declaration reading is empty => this criterion would spin on nothing:\n%s"
                        % fold(self.reading.text))
        self.assertTrue(self.operators,
                        "the registry reading is empty => this criterion would spin on nothing:\n%s"
                        % fold(self.reading.text))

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

    def test_a_line_whose_cell_count_lies_is_red_and_names_the_line(self):
        broken = self.doctored(lambda line: line + " cells=9")
        with self.assertRaises(AssertionError) as caught:
            instrument.parse(broken)
        message = str(caught.exception)
        self.assertIn("cells=9", message, message)
        self.assertIn(self.first, message, message)

    def test_a_line_with_a_cell_this_reader_does_not_know_is_red_and_names_it(self):
        broken = self.doctored(lambda line: line.replace(" cells=", " extra=1 cells=")
                               .replace("cells=2", "cells=3"))
        with self.assertRaises(AssertionError) as caught:
            instrument.parse(broken)
        self.assertIn("extra", str(caught.exception), str(caught.exception))

    def test_a_line_that_is_not_key_value_is_red_and_names_the_token(self):
        broken = self.doctored(lambda line: line.replace("name=", "name", 1))
        with self.assertRaises(AssertionError) as caught:
            instrument.parse(broken)
        self.assertIn("key=value", str(caught.exception), str(caught.exception))

    def test_a_reading_that_came_back_short_is_red_and_names_the_count(self):
        broken = "\n".join(self.lines[:-1]) + "\n"
        with self.assertRaises(AssertionError) as caught:
            instrument.parse(broken)
        message = str(caught.exception)
        self.assertIn("lines=%d" % (len(self.lines) - 1), message, message)
        self.assertIn("short", message, message)

    def test_a_version_this_reader_does_not_read_is_red_and_names_both(self):
        broken = "\n".join(line.replace("version=1", "version=99") for line in self.lines) + "\n"
        with self.assertRaises(AssertionError) as caught:
            instrument.parse(broken)
        message = str(caught.exception)
        self.assertIn("version 99", message, message)
        self.assertIn("version %d" % instrument.LINE_VERSION, message, message)

    def test_an_empty_output_is_red_and_says_so(self):
        with self.assertRaises(AssertionError) as caught:
            instrument.parse("")
        self.assertIn("printed nothing", str(caught.exception), str(caught.exception))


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

    def test_the_two_readings_really_cover_the_whole_registry(self):
        declared = ways_by_name(self.declarations)
        self.assertTrue(declared,
                        "the declaration reading names nothing => the way check above spins on nothing")
        self.assertEqual(sorted(declared), sorted(installed_ways(self.operators)),
                         "the two readings of this install do not cover the same names (declarations: %d,"
                         " installed entries: %d)" % (len(declared), len(self.operators)))


class TheModuleTableTest(unittest.TestCase):
    """这张表是这一次安装的起点：它报的那几行与产品自己那份机读出口是两个独立编出来的读数。"""

    @classmethod
    def setUpClass(cls):
        cls.reading = read_unit()
        cls.modules = cls.reading.modules()
        cls.declarations = cls.reading.declarations()
        cls.operators = cls.reading.operators()
        cls.payload = api_json_payload()

    def test_the_module_rows_are_the_table_this_install_is_grown_from(self):
        problems = module_table_problems(self.modules, self.declarations)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_declaration_rows_are_the_rows_the_module_table_adds_up_to(self):
        added = sum(row["declarations"] for row in self.modules)
        self.assertEqual(added, len(self.declarations),
                         "the module table adds up to %d declarations and the instrument printed %d"
                         " declaration rows (the lists are: %s)"
                         % (added, len(self.declarations),
                            ", ".join("%s=%d" % (row["name"], row["declarations"])
                                      for row in self.modules)))
        for row in self.modules:
            mine = [decl for decl in self.declarations if decl["module"] == row["name"]]
            self.assertEqual(row["declarations"], len(mine),
                             "the module row %s counts %d declarations and printed %d rows under that"
                             " module" % (row["name"], row["declarations"], len(mine)))

    def test_the_declarations_installed_as_the_operators(self):
        names = ways_by_name(self.declarations)
        self.assertEqual(sorted(names), sorted(installed_ways(self.operators)),
                         "%d distinct names come out of %d declarations and the registry carries %d"
                         " entries" % (len(names), len(self.declarations), len(self.operators)))
        halves = dict((name, sum(1 for row in self.declarations if row["name"] == name))
                      for name in names)
        self.assertTrue(any(count > 1 for count in halves.values()),
                        "not one name is declared twice => the one-name-two-ways case judges nothing")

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

    def test_the_two_readings_name_the_same_operators(self):
        mine = sorted(row["name"] for row in self.operators)
        theirs = sorted(str(entry.get("name", "")) for entry in (self.payload.get("operators") or []))
        self.assertEqual(sorted(set(theirs) - set(mine)), [],
                         "the shipped exit lists entries the instrument's registry does not carry: the two"
                         " front ends and this instrument do not read the same install")
        self.assertEqual(sorted(set(mine) - set(theirs)), [],
                         "the instrument's registry carries entries the shipped exit does not list")

    def test_the_exit_reports_the_ways_the_install_put_on_each_entry(self):
        problems = exit_ways_problems(self.operators, self.payload)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_parameter_rows_are_the_parameters_the_operator_rows_count(self):
        problems = param_count_problems(self.operators, self.params)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_exit_reports_the_parameter_table_the_install_carries(self):
        problems = param_face_problems(self.params, self.payload)
        self.assertEqual(problems, [], "\n".join(problems))


class TheRegisterCanGoRedTest(unittest.TestCase):
    """与产品读数对账的那几条各有一条会红的路径（判据自己那一半的反证）。"""

    @classmethod
    def setUpClass(cls):
        cls.reading = read_unit()
        cls.modules = cls.reading.modules()
        cls.declarations = cls.reading.declarations()
        cls.operators = cls.reading.operators()
        cls.params = cls.reading.params()
        cls.payload = api_json_payload()

    def test_the_control_arm_is_silent(self):
        self.assertEqual(module_table_problems(self.modules, self.declarations), [])
        self.assertEqual(table_vs_exit_problems(self.declarations, self.payload), [])
        self.assertEqual(param_count_problems(self.operators, self.params), [])
        self.assertEqual(param_face_problems(self.params, self.payload), [])

    def test_a_module_row_the_table_lost_is_red_and_names_it(self):
        victim = next(row["name"] for row in self.modules
                      if any(decl["module"] == row["name"] for decl in self.declarations))
        pruned = [row for row in self.modules if row["name"] != victim]
        problems = module_table_problems(pruned, self.declarations)
        self.assertTrue(problems, "a module row that stopped being printed stayed green")
        self.assertIn(victim, "\n".join(problems))

    def test_a_module_row_counting_the_wrong_number_is_red_and_names_it(self):
        doctored = [dict(row) for row in self.modules]
        victim = next(row for row in doctored
                      if any(decl["module"] == row["name"] for decl in self.declarations))
        victim["declarations"] = victim["declarations"] + 1
        problems = module_table_problems(doctored, self.declarations)
        self.assertTrue(problems, "a module row counting one declaration too many stayed green")
        self.assertIn(victim["name"], "\n".join(problems))

    def test_a_table_that_printed_no_module_row_is_red(self):
        self.assertTrue(module_table_problems([], self.declarations),
                        "an empty module table went green: then this criterion judges nothing")

    def test_a_way_the_exit_dropped_is_red_and_names_it(self):
        doctored = json.loads(json.dumps(self.payload))
        victim = doctored["operators"][0]
        victim[WAYS_KEY] = []
        problems = exit_ways_problems(self.operators, doctored)
        self.assertTrue(problems, "an operator the exit reports no way for stayed green")
        self.assertIn(str(victim.get("name")), "\n".join(problems))

    def test_an_exit_that_reports_nothing_is_red(self):
        self.assertTrue(exit_ways_problems(self.operators, {"operators": []}),
                        "an exit with no operator at all went green => the pair judges nothing")

    def test_a_module_the_exit_left_out_is_red_and_names_it(self):
        doctored = json.loads(json.dumps(self.payload))
        victim = self.declarations[0]["name"]
        doctored["operators"] = [entry for entry in doctored["operators"]
                                 if str(entry.get("name")) != victim]
        problems = table_vs_exit_problems(self.declarations, doctored)
        self.assertTrue(problems, "a declared name the exit stopped listing stayed green")
        self.assertIn(victim, "\n".join(problems))

    def test_a_parameter_row_that_lost_its_name_is_red_and_names_it(self):
        victim = self.params[0]
        doctored = [dict(row) for row in self.params]
        doctored[0]["name"] = "renamed"
        problems = param_face_problems(doctored, self.payload)
        self.assertTrue(problems, "a renamed parameter stayed green")
        self.assertIn(victim["operator"], "\n".join(problems))

    def test_a_parameter_the_operator_row_stopped_counting_is_red_and_names_it(self):
        victim = next(row for row in self.operators if row["params"] > 0)
        problems = param_count_problems(self.operators, [row for row in self.params
                                                        if row["operator"] != victim["name"]])
        self.assertTrue(problems, "an operator whose parameter rows vanished stayed green")
        self.assertIn(victim["name"], "\n".join(problems))


class TheAgreementCanGoRedTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.reading = read_unit()
        cls.declarations = cls.reading.declarations()
        cls.operators = cls.reading.operators()

    def test_the_control_arm_is_silent(self):
        self.assertEqual(way_problems(self.operators, self.declarations), [])

    def test_dropping_one_half_of_a_two_way_name_turns_it_red_and_names_it(self):
        declared = ways_by_name(self.declarations)
        victim = next(name for name, ways in declared.items()
                      if len(ways) > 1
                      and sum(1 for row in self.declarations if row["name"] == name) > 1)
        pruned = list(self.declarations)
        for index, row in enumerate(pruned):
            if row["name"] == victim:
                del pruned[index]
                break
        problems = way_problems(self.operators, pruned)
        self.assertTrue(problems, "%s lost one of its two declarations and the criterion is still green" % victim)
        self.assertIn(victim, "\n".join(problems))

    def test_a_way_the_declarations_do_not_give_turns_it_red_and_names_it(self):
        rows_copy = [dict(row) for row in self.operators]
        victim = next(row for row in rows_copy if row["ways"] == frozenset({"execute"}))
        victim["ways"] = frozenset({"execute", "invoke"})
        problems = way_problems(rows_copy, self.declarations)
        self.assertTrue(problems, "an entry gained a way its declarations never gave and the criterion is"
                                  " still green => it spins on nothing")
        self.assertIn(victim["name"], "\n".join(problems))

    def test_the_context_check_goes_red_on_an_interactive_entry_without_one(self):
        rows_copy = [dict(row) for row in self.operators]
        victim = next(row for row in rows_copy if "invoke" in row["ways"])
        victim["context"] = 0
        problems = context_problems(rows_copy)
        self.assertTrue(problems, "an interactive entry declaring no context requirement passed the check")
        self.assertIn(victim["name"], "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
