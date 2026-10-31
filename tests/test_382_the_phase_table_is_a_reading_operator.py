#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""The phase table is a reading operator: the module entry and the port's own request answer one ledger.

On both hosts (the window program through its control port, and the background host through its own) the
table is read through mmdm.execute_operator('phases'), bracketed by the port's own phases request. The
second family judges what the same exit and the same help say about that entry.
"""
# WINDOW-MODULE: this module starts the window program, so it has a budget in tests/window_ledger.py.

import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import api_doc                                         # noqa: E402
import api_doc_internal                                # noqa: E402
import tmp_root                                        # noqa: E402
from control_port_support import run_cli               # noqa: E402
from test_92_control_port import Port                  # noqa: E402
import test_135_the_windowless_host_edits as windowless  # noqa: E402

TMP = tmp_root.tmp_dir("t382-the-phase-table")
WINDLESS = "the host with no window"
WINDOWED = "the host with a window"

OP_NAME = "phases"
CALLS = "calls"
MS = "ms"
PRINTED = "PHASES "
SECTION = "### "
READ_IT = ("import json, mmdm\n"
           "print(%r + json.dumps(mmdm.execute_operator(%r)['data'], sort_keys=True))\n" % (PRINTED, OP_NAME))


def fold(text, limit=800):
    return " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())[:limit]


def is_count(value):
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def is_a_total(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and value >= 0


def table_problems(block, label):
    problems = []
    if not isinstance(block, dict) or not block:
        return ["%s carries no table of phases at all (%r)" % (label, block)]
    for name in sorted(block):
        reading = block[name]
        if not isinstance(reading, dict):
            problems.append("%s: the reading of %s is not an object (%r)" % (label, name, reading))
            continue
        if not is_count(reading.get(CALLS)):
            problems.append("%s: %s says %r calls, which is not a count of runs" % (label, name, reading.get(CALLS)))
        if not is_a_total(reading.get(MS)):
            problems.append("%s: %s says %r milliseconds, which is not a total" % (label, name, reading.get(MS)))
    return problems


def same_names_problems(before, entry, after, label):
    problems = []
    for side, block in (("the port's request, read before", before),
                        ("the module entry", entry),
                        ("the port's request, read after", after)):
        if not isinstance(block, dict) or not block:
            problems.append("%s: %s carries no table (%r)" % (label, side, block))
    if problems:
        return problems
    for name in sorted(set(before) ^ set(entry)):
        problems.append("%s: %s names %s and the module entry does not (the two entries answer %s vs %s)"
                        % (label, "the port's request" if name in before else "the module entry", name,
                           sorted(before), sorted(entry)))
    for name in sorted(set(entry) ^ set(after)):
        problems.append("%s: the module entry and the port's request read after it name different phases"
                        " (%s vs %s)" % (label, sorted(entry), sorted(after)))
    for name in sorted(set(before) & set(entry)):
        cells_before = sorted(before[name]) if isinstance(before[name], dict) else before[name]
        cells_entry = sorted(entry[name]) if isinstance(entry[name], dict) else entry[name]
        if cells_before != cells_entry:
            problems.append("%s: %s carries %r through the port's request and %r through the module entry"
                            % (label, name, cells_before, cells_entry))
    return problems


def one_ledger_problems(before, entry, after, label):
    """The middle reading has to be a reading of the ledger the two port readings bracket.

    Where the port's own two readings agree, the ledger stood still around the module entry, so the
    module entry has to carry that very number; where they moved, it has to fall between them.
    """
    problems = same_names_problems(before, entry, after, label)
    if problems:
        return problems
    for name in sorted(before):
        for cell in (CALLS, MS):
            was = before[name].get(cell)
            now = entry[name].get(cell)
            later = after[name].get(cell)
            if not (is_count(was) or is_a_total(was)) or not (is_count(now) or is_a_total(now)) \
                    or not (is_count(later) or is_a_total(later)):
                continue
            if was == later:
                if now != was:
                    problems.append("%s: the port's own two readings of %s.%s both say %r and the module"
                                    " entry reads %r: the two entries are not reading one ledger"
                                    % (label, name, cell, was, now))
                continue
            if not (was <= now <= later):
                problems.append("%s: the port read %s.%s as %r before and %r after, and the module entry"
                                " reads %r in between: that reading is not off the ledger the port reads"
                                % (label, name, cell, was, later, now))
    return problems


def read_the_table_three_times(ask):
    before = ask({"op": OP_NAME})
    answered = ask({"op": "run_script", "script": READ_IT})
    after = ask({"op": OP_NAME})
    return {"before": before, "entry_answer": answered, "after": after}


def port_table(answer, label):
    return answer.get(OP_NAME)


def entry_table(answer, label):
    for line in (answer.get("text") or "").splitlines():
        if line.startswith(PRINTED):
            return json.loads(line[len(PRINTED):])
    raise AssertionError("%s: the script printed no %r line, so 'the module entry answered' cannot be"
                         " told apart from 'the script did not run': exit_code=%r refused=%r %s"
                         % (label, PRINTED, answer.get("exit_code"), answer.get("refused"),
                            fold(answer.get("refusal") or answer.get("text"))))


def answered_problems(answer, label):
    problems = []
    if answer.get("refused"):
        problems.append("%s: the request itself was refused: %s"
                        % (label, fold(answer.get("refusal") or answer.get("text"))))
    if answer.get("exit_code") != 0:
        problems.append("%s: it did not run (exit_code=%r): %s"
                        % (label, answer.get("exit_code"), fold(answer.get("refusal") or answer.get("text"))))
    return problems


def section_names(text):
    return [line[len(SECTION):].strip() for line in (text or "").splitlines() if line.startswith(SECTION)]


def help_names(text):
    return set(line[2:].strip() for line in (text or "").splitlines()
               if line.startswith("  ") and not line.startswith("   "))


def public_face_problems(payload, listed, internal_text, public_text):
    problems = []
    entry = next((row for row in payload.get("operators") or [] if row.get("name") == OP_NAME), None)
    if entry is None:
        problems.append("the exit reports no operator named %r at all: a script has no way to ask for it"
                        % OP_NAME)
    else:
        if entry.get("visible"):
            problems.append("the exit calls %r visible: it would enter the help and the public Python API"
                            " document, which are a promise this entry does not make" % OP_NAME)
        if not entry.get("answer_carries_data"):
            problems.append("the exit says %r answers without data: a script that calls it would get no"
                            " table back" % OP_NAME)
        if not entry.get("a_reading"):
            problems.append("the exit does not call %r a reading (a_reading=%r): it would be asked to write"
                            " an accounting line for reading a ledger" % (OP_NAME, entry.get("a_reading")))
    if OP_NAME in listed:
        problems.append("mmdm --help lists %r: an internal entry is not a promise and does not belong in"
                        " the list a user reads" % OP_NAME)
    if OP_NAME not in section_names(internal_text):
        problems.append("the internal operator list carries no section named %r although the exit reports"
                        " that operator" % OP_NAME)
    if OP_NAME in section_names(public_text):
        problems.append("the public Python API document carries a section named %r: that document is the"
                        " public promise, and this entry is internal" % OP_NAME)
    return problems


class TheTableIsOneReadingOnBothHostsTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.windowless = windowless.WindowlessHost("t382-phases").start()
        cls.addClassCleanup(cls.windowless.stop)
        cls.port = Port(label="t382-phases")
        cls.addClassCleanup(cls.port.close)
        if cls.port.port is None:
            raise AssertionError("the window opened no control port at all: %s"
                                 % fold("\n".join(cls.port.lines)))
        cls.readings = {
            WINDLESS: read_the_table_three_times(cls.windowless.ask),
            WINDOWED: read_the_table_three_times(cls.port.ask_json),
        }
        for label in sorted(cls.readings):
            reading = cls.readings[label]
            print("[T382] %s: the port reads %s, the module entry reads %s, the port reads again %s"
                  % (label, fold(json.dumps(port_table(reading["before"], label), sort_keys=True), 400),
                     fold(reading["entry_answer"].get("text"), 400),
                     fold(json.dumps(port_table(reading["after"], label), sort_keys=True), 400)))

    def test_the_module_entry_answers_on_both_hosts(self):
        problems = []
        for label in sorted(self.readings):
            reading = self.readings[label]
            for side, answer in (("the port's request, read before", reading["before"]),
                                 ("the port's request, read after", reading["after"]),
                                 ("the module entry", reading["entry_answer"])):
                problems.extend("%s: %s" % (label, problem)
                                for problem in answered_problems(answer, side))
            for side, block in (("the port's request, read before", port_table(reading["before"], label)),
                                ("the module entry", entry_table(reading["entry_answer"], label)),
                                ("the port's request, read after", port_table(reading["after"], label))):
                problems.extend("%s: %s" % (label, problem) for problem in table_problems(block, side))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_two_entries_name_the_same_phases_and_cells(self):
        problems = []
        for label in sorted(self.readings):
            reading = self.readings[label]
            problems.extend(one_ledger_problems(port_table(reading["before"], label),
                                                entry_table(reading["entry_answer"], label),
                                                port_table(reading["after"], label), label))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_that_judgement_goes_red_on_a_doctored_reading(self):
        for label in sorted(self.readings):
            with self.subTest(host=label):
                reading = self.readings[label]
                before = port_table(reading["before"], label)
                entry = entry_table(reading["entry_answer"], label)
                after = port_table(reading["after"], label)
                name = sorted(entry)[0]
                moved = json.loads(json.dumps(entry))
                moved[name][CALLS] = int(before[name][CALLS]) + int(after[name][CALLS]) + 1000
                problems = one_ledger_problems(before, moved, after, label)
                self.assertTrue(problems, "a reading %r above both port readings is judged as fine => this"
                                          " criterion spins on nothing" % moved[name])
                self.assertIn(name, "\n".join(problems),
                              "when it goes red it has to name the phase that moved: %s" % problems)
                dropped = dict((phase, value) for phase, value in entry.items() if phase != name)
                problems = one_ledger_problems(before, dropped, after, label)
                self.assertTrue(problems, "a table without %r is judged as fine => this criterion spins on"
                                          " nothing" % name)
                self.assertIn(name, "\n".join(problems),
                              "when it goes red it has to name the phase that is missing: %s" % problems)


class TheTableStaysOffThePublicFaceTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.help_proc = run_cli("--help")
        cls.exit_proc = run_cli("--api-json")
        if cls.exit_proc.returncode != 0:
            raise AssertionError("mmdm --api-json is not green (rc=%d): %s"
                                 % (cls.exit_proc.returncode, fold(cls.exit_proc.stderr)))
        cls.payload = json.loads(cls.exit_proc.stdout)
        cls.listed = help_names(cls.help_proc.stdout)
        cls.internal_text = api_doc_internal.api_doc_internal_text(cls.payload)
        cls.public_text = api_doc.api_doc_text(cls.payload)
        print("[T382] the internal list carries %s; the public document carries %s"
              % (OP_NAME in section_names(cls.internal_text), OP_NAME in section_names(cls.public_text)))

    def test_the_entry_is_an_internal_reading_reachable_by_name(self):
        problems = public_face_problems(self.payload, self.listed, self.internal_text, self.public_text)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_help_reading_really_reads_the_list(self):
        self.assertEqual(self.help_proc.returncode, 0,
                         "mmdm --help is not green: rc=%d stderr=%r"
                         % (self.help_proc.returncode, fold(self.help_proc.stderr)))
        self.assertIn("version", self.listed,
                      "the help carries no operator named 'version', so this reading is not reading the"
                      " listing: %s" % fold(self.help_proc.stdout))

    def test_that_judgement_goes_red_on_a_doctored_exit(self):
        problems = public_face_problems(self.payload, self.listed | {OP_NAME}, self.internal_text,
                                        self.public_text)
        self.assertTrue(problems, "a help listing that carries the internal entry is judged as fine => this"
                                  " criterion spins on nothing")
        self.assertIn(OP_NAME, "\n".join(problems),
                      "when it goes red it has to name the entry: %s" % problems)
        doctored = json.loads(json.dumps(self.payload))
        for row in doctored.get("operators") or []:
            if row.get("name") == OP_NAME:
                row["visible"] = True
        problems = public_face_problems(doctored, self.listed,
                                        api_doc_internal.api_doc_internal_text(doctored),
                                        api_doc.api_doc_text(doctored))
        self.assertTrue(problems, "an exit that calls the entry visible is judged as fine => this criterion"
                                  " spins on nothing")
        self.assertIn(OP_NAME, "\n".join(problems),
                      "when it goes red it has to name the entry: %s" % problems)


if __name__ == "__main__":
    unittest.main(verbosity=2)
