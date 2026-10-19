#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import json
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from api_json_support import WAYS_KEY, api_json_payload  # noqa: E402

BUILD = os.environ.get("MMDM_BUILD") or os.path.join(ROOT, "build")
MMDM = os.environ.get("MMDM_EXE") or os.path.join(BUILD, "mmdm.exe")
UNIT = os.path.join(BUILD, "operators_install_test.exe")
UNIT_HINT = ("build first (or set MMDM_BUILD): the target is operators_install_test,"
             " declared in src/registration/CMakeLists.txt")

#: 模块表的唯一来源。器械打出来的 MODULE 行与它两向对账 —— 添一份清单忘了登记、删了清单忘了收账，
#: 两个方向都要红。没有它，一张空了半边的表与一张全的表在这里读数一样。
MODULE_TABLE_SOURCE = "src/registration/registration.cpp"
MODULE_TABLE_HEAD = "const std::vector<OperatorModule>& operator_modules() {"
MODULE_TABLE_ROW = re.compile(r'\{\s*"(?P<name>[a-z_]+)"\s*,\s*[a-z_][a-z0-9_]*_operators\s*\}')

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


def read(path):
    with open(path, encoding="utf-8", errors="replace", newline="") as handle:
        return handle.read()


def module_table_names(source_text):
    at = source_text.find(MODULE_TABLE_HEAD)
    if at < 0:
        return None
    return [match.group("name") for match in MODULE_TABLE_ROW.finditer(source_text[at:])]


def module_table_problems(printed, declared):
    if declared is None:
        return ["%s no longer holds %r: this criterion would then judge an empty list of lists"
                % (MODULE_TABLE_SOURCE, MODULE_TABLE_HEAD)]
    if not declared:
        return ["%s declares no module list at all (%s): the table this registry is grown from is gone"
                % (MODULE_TABLE_SOURCE, MODULE_TABLE_ROW.pattern)]
    problems = []
    for name in sorted(set(declared) - set(printed)):
        problems.append("%s declares the module list %s and the install printed no row for it"
                        % (MODULE_TABLE_SOURCE, name))
    for name in sorted(set(printed) - set(declared)):
        problems.append("the install printed a row for the module list %s, which %s no longer declares"
                        " (a list was removed and its row was left behind)" % (name, MODULE_TABLE_SOURCE))
    return problems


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
        declared = ways_by_name(self.declarations)
        self.assertTrue(declared,
                        "the declaration reading names nothing => the way check above spins on nothing")
        self.assertEqual(sorted(declared), sorted(installed_ways(self.operators)),
                         "the two readings of this install do not cover the same names (declarations: %d,"
                         " installed entries: %d)" % (len(declared), len(self.operators)))


class TheModuleTableTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.proc, cls.text = read_unit()
        cls.modules = rows(cls.text, MODULE_TAG)
        cls.declarations = rows(cls.text, DECLARATION_TAG)
        cls.operators = rows(cls.text, OPERATOR_TAG)
        cls.declared_modules = module_table_names(read(os.path.join(ROOT, MODULE_TABLE_SOURCE)))

    def test_the_module_rows_are_the_lists_the_registration_source_declares(self):
        #   其中一行不是模块：界面层交进来的那份算子清单（"哪一份进来"由链接决定，见
        #   operators/interface_layer_operators.h）。它照样占一行 —— 装一次就把它一起装上。
        printed = [str(row.get("name")) for row in self.modules]
        self.assertEqual(len(set(printed)), len(printed),
                         "two module rows share a name: %s" % sorted(printed))
        problems = module_table_problems(printed, self.declared_modules)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_declaration_rows_are_the_rows_the_module_table_adds_up_to(self):
        added = sum(int(row.get("declarations") or 0) for row in self.modules)
        self.assertEqual(added, len(self.declarations),
                         "the module table adds up to %d declarations and the instrument printed %d"
                         " declaration rows (the lists are: %s)"
                         % (added, len(self.declarations),
                            ", ".join("%s=%s" % (row.get("name"), row.get("declarations"))
                                      for row in self.modules)))
        for row in self.modules:
            mine = [decl for decl in self.declarations if decl.get("module") == row.get("name")]
            self.assertEqual(int(row.get("declarations") or 0), len(mine),
                             "the module row %s counts %s declarations and printed %d rows under that"
                             " module" % (row.get("name"), row.get("declarations"), len(mine)))

    def test_the_declarations_installed_as_the_operators(self):
        names = ways_by_name(self.declarations)
        self.assertEqual(sorted(names), sorted(installed_ways(self.operators)),
                         "%d distinct names come out of %d declarations and the registry carries %d"
                         " entries" % (len(names), len(self.declarations), len(self.operators)))
        halves = dict((name, sum(1 for row in self.declarations if row.get("name") == name))
                      for name in names)
        self.assertTrue(any(count > 1 for count in halves.values()),
                        "not one name is declared twice => the one-name-two-ways case judges nothing")


class TheShippedExitNamesTheSameOperatorsTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.proc, cls.text = read_unit()
        cls.operators = rows(cls.text, OPERATOR_TAG)
        cls.payload = api_json_payload()

    def test_the_two_readings_name_the_same_operators(self):
        mine = sorted(row.get("name", "") for row in self.operators)
        theirs = sorted(str(entry.get("name", "")) for entry in (self.payload.get("operators") or []))
        self.assertEqual(sorted(set(theirs) - set(mine)), [],
                         "the shipped exit lists entries the instrument's registry does not carry: the two"
                         " front ends and this instrument do not read the same install")
        self.assertEqual(sorted(set(mine) - set(theirs)), [],
                         "the instrument's registry carries entries the shipped exit does not list")

    def test_the_exit_reports_the_ways_the_install_put_on_each_entry(self):
        problems = exit_ways_problems(self.operators, self.payload)
        self.assertEqual(problems, [], "\n".join(problems))


class TheRegisterCanGoRedTest(unittest.TestCase):
    """与产品读数对账的那几条各有一条会红的路径（判据自己那一半的反证）。"""

    @classmethod
    def setUpClass(cls):
        cls.proc, cls.text = read_unit()
        cls.operators = rows(cls.text, OPERATOR_TAG)
        cls.printed = [str(row.get("name")) for row in rows(cls.text, MODULE_TAG)]
        cls.declared = module_table_names(read(os.path.join(ROOT, MODULE_TABLE_SOURCE)))
        cls.payload = api_json_payload()

    def test_a_row_the_source_no_longer_declares_is_red_and_names_it(self):
        self.assertEqual(module_table_problems(self.printed, self.declared), [],
                         "the control arm (this tree's own reading) is red to begin with")
        problems = module_table_problems(self.printed + ["a_list_nobody_declares"], self.declared)
        self.assertTrue(problems, "a module row with no list behind it stayed green")
        self.assertIn("a_list_nobody_declares", "\n".join(problems))

    def test_a_list_whose_row_was_not_printed_is_red_and_names_it(self):
        victim = sorted(self.declared)[0]
        problems = module_table_problems([name for name in self.printed if name != victim], self.declared)
        self.assertTrue(problems, "a declared list that printed no row stayed green")
        self.assertIn(victim, "\n".join(problems))

    def test_a_source_that_stopped_carrying_the_table_is_red(self):
        self.assertTrue(module_table_problems(self.printed, None),
                        "a registration source that no longer holds the table went green")
        self.assertTrue(module_table_problems(self.printed, []), "an empty module table went green")

    def test_a_way_the_exit_dropped_is_red_and_names_it(self):
        self.assertEqual(exit_ways_problems(self.operators, self.payload), [],
                         "the control arm is red to begin with")
        doctored = json.loads(json.dumps(self.payload))
        victim = doctored["operators"][0]
        victim[WAYS_KEY] = []
        problems = exit_ways_problems(self.operators, doctored)
        self.assertTrue(problems, "an operator the exit reports no way for stayed green")
        self.assertIn(str(victim.get("name")), "\n".join(problems))

    def test_an_exit_that_reports_nothing_is_red(self):
        self.assertTrue(exit_ways_problems(self.operators, {"operators": []}),
                        "an exit with no operator at all went green => the pair judges nothing")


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
