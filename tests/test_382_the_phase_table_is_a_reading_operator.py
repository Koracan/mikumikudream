#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""The phase table is a reading operator: the module entry answers it on both hosts.

On both hosts (the window program and the background host through its own port) the table is read through
mmdm.invoke_operator('phases'), and the two readings have to name the same phases with the same two cells:
one ledger, two hosts. The second family judges what the same exit and the same help say about that entry.
The port's own phases request is gone with the rest of the old shape, so this criterion no longer brackets
the module entry with it.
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
from control_port_support import run_cli, run_code     # noqa: E402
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
           "print(%r + json.dumps(mmdm.invoke_operator(%r)['data'], sort_keys=True))\n" % (PRINTED, OP_NAME))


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


def same_names_problems(tables):
    """Every host answers the one ledger: the same phases, and the same two cells for each."""
    problems = []
    labels = sorted(tables)
    first = labels[0]
    for label in labels[1:]:
        for name in sorted(set(tables[first]) ^ set(tables[label])):
            problems.append("%s names %s and %s does not: the two hosts are reading two different ledgers (%s vs %s)"
                            % (label, name, first, sorted(tables[label]), sorted(tables[first])))
        for name in sorted(set(tables[first]) & set(tables[label])):
            one = sorted(tables[first][name]) if isinstance(tables[first][name], dict) else tables[first][name]
            other = sorted(tables[label][name]) if isinstance(tables[label][name], dict) else tables[label][name]
            if one != other:
                problems.append("%s carries %r through %s and %r through %s" % (name, one, first, other, label))
    return problems


def entry_table(answer, label):
    for line in (answer.get("stdout") or "").splitlines():
        if line.startswith(PRINTED):
            return json.loads(line[len(PRINTED):])
    raise AssertionError("%s: the script printed no %r line, so 'the module entry answered' cannot be"
                         " told apart from 'the script did not run': status=%r message=%r %s"
                         % (label, PRINTED, answer.get("status"), answer.get("message"),
                            fold(answer.get("message") or answer.get("stdout"))))


def answered_problems(answer, label):
    problems = []
    if answer.get("status") != "ok":
        problems.append("%s: the request itself did not run: status=%r %s"
                        % (label, answer.get("status"), fold(answer.get("message") or answer.get("stdout"))))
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
        if not entry.get("readonly"):
            problems.append("the exit does not call %r readonly (readonly=%r): reading a ledger changes"
                            " nothing on the session" % (OP_NAME, entry.get("readonly")))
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
            WINDLESS: run_code(cls.windowless.port, READ_IT),
            WINDOWED: run_code(cls.port.port, READ_IT),
        }
        for label in sorted(cls.readings):
            print("[T382] %s prints %s" % (label, fold(cls.readings[label].get("stdout"), 400)))

    def test_the_module_entry_answers_on_both_hosts(self):
        problems = []
        for label in sorted(self.readings):
            answer = self.readings[label]
            problems.extend("%s: %s" % (label, problem) for problem in answered_problems(answer, label))
            problems.extend("%s: %s" % (label, problem) for problem in table_problems(entry_table(answer, label),
                                                                                     label))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_two_hosts_read_one_and_the_same_ledger(self):
        tables = dict((label, entry_table(self.readings[label], label)) for label in sorted(self.readings))
        problems = same_names_problems(tables)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_that_judgement_goes_red_on_a_doctored_reading(self):
        entry = entry_table(self.readings[WINDOWED], WINDOWED)
        name = sorted(entry)[0]
        moved = json.loads(json.dumps(entry))
        moved[name][CALLS] = "many"
        problems = table_problems(moved, WINDOWED)
        self.assertTrue(problems, "a reading that is not a count is judged as fine => this criterion spins on"
                                  " nothing")
        self.assertIn(name, "\n".join(problems),
                      "when it goes red it has to name the phase that moved: %s" % problems)
        other = dict((label, entry_table(self.readings[label], label)) for label in sorted(self.readings))
        other[WINDOWED] = dict((phase, value) for phase, value in other[WINDOWED].items() if phase != name)
        problems = same_names_problems(other)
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

    def test_the_help_lists_no_operator_at_all(self):
        self.assertEqual(self.help_proc.returncode, 0,
                         "mmdm --help is not green: rc=%d stderr=%r"
                         % (self.help_proc.returncode, fold(self.help_proc.stderr)))
        names = set(str(row.get("name")) for row in self.payload.get("operators") or [])
        self.assertTrue(names, "the exit reports no operator at all => this reading has no name to look for")
        self.assertEqual(sorted(self.listed & names), [],
                         "the command line's help lists these operators: %s -- this version's command line"
                         " has no operator listing at all: %s"
                         % (sorted(self.listed & names), fold(self.help_proc.stdout)))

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
