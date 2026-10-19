#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from test_124_session_actions_are_operators import TABLE as DECLARATION_SOURCE  # noqa: E402
from test_124_session_actions_are_operators import parse_rows  # noqa: E402

SRC = os.path.join(ROOT, "src")
TESTS = HERE
ROWS_HEADER = os.path.join(SRC, "session", "session_rows.h")
ROWS_SOURCE = os.path.join(SRC, "session", "session_rows.cpp")
FRONT_MODULES = (
    os.path.join(SRC, "cli", "embedded_python.cpp"),
    os.path.join(SRC, "cli", "embedded_python_module.cpp"),
    os.path.join(SRC, "gui", "session_executor.cpp"),
    os.path.join(SRC, "gui", "control_port.cpp"),
    os.path.join(SRC, "control", "control_port_dispatch.cpp"),
)
GUEST_OPERATORS = os.path.join(SRC, "gui", "interface_layer_operators.cpp")

GATE_SYMBOLS = (
    "SessionActions", "SessionActionAnswer", "SessionActionHost", "WindowSessionActions",
    "SessionCaller", "session_action_host", "session_actions", "session_action_refusal",
    "run_session_action", "use_the_session_actions", "fold_line",
)
GATE_PATTERN = re.compile(r"(?<![A-Za-z0-9_])(" + "|".join(GATE_SYMBOLS) + r")(?![A-Za-z0-9_])")
MODULE_NAME = "test_124_session_actions_are_operators"
OWN_PARSING = ("collect(", "value_of(", "refused(", "parse_int", "parse_double")

SOURCE_SUFFIXES = (".cpp", ".h")
THE_ONE_WAY = "Way::Invoke"
BEFORE_THE_RUN = "sync_viewport_size()"
AFTER_THE_RUN = "sync_resident_beat()"
HAND_THE_SESSION_OVER = "show_the_session_now()"
PUMP_THE_EVENTS = "processEvents("
PAY_THE_NAMING = "the_naming_is_paid()"
ROW_SYMBOL = re.compile(r"k[A-Za-z0-9_]*Row")
ROW_DECLARED = re.compile(r"extern const SessionDeclImpl (k[A-Za-z0-9_]*Row);")
ROW_DEFINED = re.compile(r"const SessionDeclImpl (k[A-Za-z0-9_]*Row)\{")


def read(path):
    with open(path, encoding="utf-8", errors="replace", newline="") as handle:
        return handle.read()


def sources(root):
    found = {}
    for base, _dirs, names in os.walk(root):
        for name in sorted(names):
            if not name.endswith(SOURCE_SUFFIXES):
                continue
            path = os.path.join(base, name)
            found[os.path.relpath(path, ROOT).replace(os.sep, "/")] = read(path)
    return found


def gate_problems(corpus):
    problems = []
    if not corpus:
        return ["not one source file was read: this criterion judged an empty set"]
    for path in sorted(corpus):
        for number, line in enumerate(corpus[path].splitlines(), start=1):
            line = line.replace(MODULE_NAME, "")
            for match in GATE_PATTERN.finditer(line):
                problems.append("%s:%d: the string gate's symbol %r is still here (%s)"
                                % (path, number, match.group(1), line.strip()[:120]))
    return problems


def own_parsing_problems(texts):
    problems = []
    if not texts:
        return ["not one implementation file was read: this criterion judged an empty set"]
    for path in sorted(texts):
        for number, line in enumerate(texts[path].splitlines(), start=1):
            for token in OWN_PARSING:
                if token in line:
                    problems.append("%s:%d: this family parses a parameter value itself (%r): the value"
                                    " comes from the framework's declaration, in one place only (%s)"
                                    % (path, number, token, line.strip()[:120]))
    return problems


def row_implementation_problems(rows, header_text, source_text):
    problems = []
    if not rows:
        return ["not one row was read out of the declaration table: this criterion judged an empty set"]
    declared = set(ROW_DECLARED.findall(header_text))
    defined = set(ROW_DEFINED.findall(source_text))
    wanted = set()
    for row in rows:
        symbol = row.get("impl") or ""
        if not ROW_SYMBOL.fullmatch(symbol):
            problems.append("the row %r names no implementation symbol as its last cell (%r), so a row"
                            " can be added without anything saying what it does"
                            % (row["name"], symbol))
            continue
        wanted.add(symbol)
    for symbol in sorted(wanted - declared):
        problems.append("src/session/session_rows.h: the row implementation %s is used by the"
                        " declaration table and declared nowhere in the header" % symbol)
    for symbol in sorted(declared - wanted):
        problems.append("src/session/session_rows.h: %s is declared as a row implementation and no row"
                        " of the declaration table names it (a row was renamed or dropped)" % symbol)
    for symbol in sorted(wanted - defined):
        problems.append("src/session/session_rows.cpp: the row implementation %s has no definition"
                        " there (the row says what it does and nothing does it)" % symbol)
    for symbol in sorted(defined - wanted):
        problems.append("src/session/session_rows.cpp: %s is defined and no row names it" % symbol)
    if len(defined) != len(ROW_DEFINED.findall(source_text)):
        problems.append("src/session/session_rows.cpp: an implementation symbol is defined twice")
    return problems


def lines_with(text, token):
    return [number for number, line in enumerate(text.splitlines(), start=1) if token in line]


def chore_problems(fronts, guest_text):
    problems = []
    if not fronts:
        return ["not one front module was read: this criterion judged an empty set"]
    hits = [(path, lines_with(text, THE_ONE_WAY)) for path, text in sorted(fronts.items())]
    hits = [(path, at) for path, at in hits if at]
    if len(hits) != 1:
        problems.append("the one way an operator is invoked shows up in %d place(s): %r (it must be"
                        " exactly one: borrowing the context and the one call_operator call)"
                        % (len(hits), hits))
    for token, what in ((BEFORE_THE_RUN, "the pixels are handed over before the run"),
                        (AFTER_THE_RUN, "the resident beat is asked again after the run")):
        found = [(path, lines_with(text, token)) for path, text in sorted(fronts.items())]
        found = [(path, at) for path, at in found if at]
        if len(found) != 1:
            problems.append("%s in %d place(s) of the front modules: %r (exactly one: the window's own"
                            " chores are asked next to that one way)" % (what, len(found), found))
    for token in (HAND_THE_SESSION_OVER, PUMP_THE_EVENTS, PAY_THE_NAMING):
        at = lines_with(guest_text, token)
        if len(at) != 1:
            problems.append("%s appears %d time(s) in src/gui/interface_layer_operators.cpp (%r): the"
                            " screenshot's own handover is one place" % (token, len(at), at))
    return problems

class TheStringGateIsGoneTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.corpus = dict(sources(SRC))
        cls.corpus.update(sources(TESTS))
        print("[T145] source files read: %d" % len(cls.corpus))

    def test_no_symbol_of_that_family_survives(self):
        self.assertEqual(gate_problems(self.corpus), [])

    def test_a_reappearing_symbol_is_named_with_its_file_and_line(self):
        self.assertEqual(gate_problems(self.corpus), [], "the control group is red to begin with")
        doctored = dict(self.corpus)
        doctored["src/session/pretend.cpp"] = "// a" + chr(10) + "auto x = SessionActionAnswer{};" + chr(10)
        problems = gate_problems(doctored)
        self.assertTrue(problems, "a re-grown string gate went green")
        self.assertIn("src/session/pretend.cpp:2", " ".join(problems))

    def test_an_empty_corpus_turns_it_red(self):
        self.assertTrue(gate_problems({}), "an empty scan went green: then this criterion judged nothing")

    def test_the_implementation_parses_no_parameter_itself(self):
        texts = {path: read(path) for path in (ROWS_SOURCE, DECLARATION_SOURCE)}
        self.assertEqual(own_parsing_problems(texts), [])

    def test_a_second_parser_is_named(self):
        texts = {ROWS_SOURCE: read(ROWS_SOURCE) + chr(10) + "bool parse_int(const std::string& text,"
                                                                 " int* out);" + chr(10)}
        problems = own_parsing_problems(texts)
        self.assertTrue(problems, "a second parser in this family went green")
        self.assertIn("parse_int", " ".join(problems))

    def test_an_empty_implementation_turns_it_red(self):
        self.assertTrue(own_parsing_problems({}),
                        "an empty implementation scan went green: then this criterion judged nothing")


class EveryRowCarriesItsImplementationTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.rows = parse_rows()
        cls.header = read(ROWS_HEADER)
        cls.source = read(ROWS_SOURCE)
        print("[T145] rows: %d, row implementations defined: %d"
              % (len(cls.rows), len(set(ROW_DEFINED.findall(cls.source)))))

    def test_every_row_has_its_two_cells(self):
        self.assertEqual(row_implementation_problems(self.rows, self.header, self.source), [])

    def test_a_row_whose_implementation_is_gone_is_named(self):
        self.assertEqual(row_implementation_problems(self.rows, self.header, self.source), [],
                         "the control group is red to begin with")
        victim = self.rows[0]["impl"]
        stripped = self.source.replace("const SessionDeclImpl %s{" % victim,
                                       "const SessionDeclImpl not_%s{" % victim)
        problems = row_implementation_problems(self.rows, self.header, stripped)
        self.assertTrue(problems, "a row with no implementation went green")
        self.assertIn(victim, " ".join(problems))

    def test_a_row_with_no_implementation_cell_is_named(self):
        rows = [dict(row) for row in self.rows]
        rows[0]["impl"] = ""
        problems = row_implementation_problems(rows, self.header, self.source)
        self.assertTrue(problems, "a row with no implementation cell went green")
        self.assertIn(rows[0]["name"], " ".join(problems))

    def test_an_empty_table_turns_it_red(self):
        self.assertTrue(row_implementation_problems([], self.header, self.source),
                        "an empty declaration table went green: then this criterion judged nothing")


class TheWindowChoresLiveInOnePlaceTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.fronts = {path: read(path) for path in FRONT_MODULES}
        cls.guest = read(GUEST_OPERATORS)
        print("[T145] front modules: %d" % len(cls.fronts))

    def test_the_chores_are_in_exactly_one_place(self):
        self.assertEqual(chore_problems(self.fronts, self.guest), [])

    def test_a_second_copy_of_a_chore_is_named(self):
        self.assertEqual(chore_problems(self.fronts, self.guest), [],
                         "the control group is red to begin with")
        fronts = dict(self.fronts)
        fronts[FRONT_MODULES[1]] = (fronts[FRONT_MODULES[1]]
                                    + chr(10) + "void extra() { window->sync_viewport_size();"
                                      " window->sync_resident_beat(); }" + chr(10))
        problems = chore_problems(fronts, self.guest)
        self.assertTrue(problems, "a second copy of the window's chores went green")
        self.assertIn(os.path.basename(FRONT_MODULES[1]), " ".join(problems))

    def test_a_second_way_to_invoke_is_named(self):
        fronts = dict(self.fronts)
        fronts[FRONT_MODULES[2]] = fronts[FRONT_MODULES[2]] + chr(10) + \
            "auto again = call_operator(name, params, out, Way::Invoke, context, problem);" + chr(10)
        problems = chore_problems(fronts, self.guest)
        self.assertTrue(problems, "a second way to invoke an operator went green")
        self.assertIn("one way an operator is invoked", " ".join(problems))

    def test_an_empty_front_set_turns_it_red(self):
        self.assertTrue(chore_problems({}, self.guest),
                        "an empty front set went green: then this criterion judged nothing")


if __name__ == "__main__":
    unittest.main()
