#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import json
import os
import re
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import tmp_root

BUILD = os.environ.get("MMDM_BUILD") or os.path.join(ROOT, "build")
UNIT = os.path.join(BUILD, "session_state_shape_test.exe")
UNIT_HINT = ("build first (or set MMDM_BUILD): the target is session_state_shape_test,"
             " declared in src/operators/CMakeLists.txt")
DECLARATION = os.path.join(ROOT, "src", "session", "session_state.cpp")
FRONT_END = os.path.join(ROOT, "src", "session", "session_state_json.cpp")
TMP = tmp_root.tmp_dir("t123-session-state-shape")

ROW = re.compile(r'\{\s*SessionCell::(?P<cell>[A-Za-z0-9_]+),\s*"(?P<name>[a-z0-9_]+)",'
                 r'\s*SessionCellWhen::(?P<when>[A-Za-z0-9_]+)\s*\}')
ROW_START = re.compile(r'^\s*\{SessionCell::')
ALWAYS = "Always"
WITH_THE_SESSION = "WithTheSession"
WHEN_EVIDENCE = "WhenEvidenceIsNamed"
WHEN_APPEARANCE = "WhenAppearanceIsNamed"
WHEN_DIGEST = "WhenDigestIsNamed"
WHEN_ABOUT_A_FRAME = "WhenTheDigestIsAboutAFrame"
TIMINGS = (ALWAYS, WITH_THE_SESSION, WHEN_EVIDENCE, WHEN_APPEARANCE, WHEN_DIGEST, WHEN_ABOUT_A_FRAME)
SESSION_CELLS = 26
ENVELOPE_CELLS = 2
EVIDENCE_CELLS = 2
APPEARANCE_CELLS = 5
DIGEST_CELLS = 3
TEXTS = (("the ordinary answer", "SHAPE-FULL", True, False, False, False, False),
         ("no session object", "SHAPE-NO-SESSION", False, False, False, False, False),
         ("only the evidence named", "SHAPE-EVIDENCE-ONLY", True, True, False, False, False),
         ("only the appearance named", "SHAPE-APPEARANCE-ONLY", True, False, True, False, False),
         ("only the digest named", "SHAPE-DIGEST-ONLY", True, False, False, True, False),
         ("every reading named, about a frame", "SHAPE-NAMED", True, True, True, True, True),
         ("every reading named, not about a frame", "SHAPE-NAMED-NOT-ABOUT-A-FRAME", True, True, True, True, False))
UNIT_CHECKS = 3
DECL_PREFIX = "decl: "
EXPECTED_DECL_LINES = (
    "the typed source declares the cells of this document",
    "not one cell name is declared twice",
    "the no-session answer is still exactly those two cells",
)


def read(path):
    with open(path, encoding="utf-8", errors="replace", newline="") as handle:
        return handle.read()


def fold(text, limit=1200):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def run_unit():
    if not os.path.isfile(UNIT):
        raise AssertionError("%s was not built (%s)" % (UNIT, UNIT_HINT))
    proc = subprocess.run([UNIT], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT)
    return proc, proc.stdout + proc.stderr


def read_declared_cells(path=DECLARATION):
    body = read(path)
    block = body.split("const std::vector<SessionCellDecl>& session_state_cells()", 1)[1]
    block = block.split("\n};", 1)[0]
    rows = []
    for line in block.split("\n"):
        if not ROW_START.match(line):
            continue
        found = ROW.search(line)
        rows.append((None, None, line.strip()) if found is None
                    else (found.group("name"), found.group("when"), line.strip()))
    return rows


def expected_cells(table, has_a_session_object, evidence, appearance, digest, about_a_frame):
    out = []
    for name, when, _line in table:
        if name is None:
            raise AssertionError("a declaration row could not be read")
        if when == ALWAYS:
            out.append(name)
        elif when == WITH_THE_SESSION:
            if has_a_session_object:
                out.append(name)
        elif when == WHEN_EVIDENCE:
            if evidence:
                out.append(name)
        elif when == WHEN_APPEARANCE:
            if appearance:
                out.append(name)
        elif when == WHEN_DIGEST:
            if digest:
                out.append(name)
        elif when == WHEN_ABOUT_A_FRAME:
            if digest and about_a_frame:
                out.append(name)
        else:
            raise AssertionError("the typed source declares a timing this criterion does not know: %r" % when)
    return out


def shape_problems(label, emitted, wanted):
    problems = []
    got = list(emitted)
    missing = [name for name in wanted if name not in got]
    extra = [name for name in got if name not in wanted]
    if missing:
        problems.append("%s: the declaration names %d cell(s) the text does not carry: %s"
                        % (label, len(missing), ", ".join(missing)))
    if extra:
        problems.append("%s: the text carries %d cell(s) the declaration does not name: %s"
                        % (label, len(extra), ", ".join(extra)))
    if not missing and not extra and got != wanted:
        problems.append("%s: the same cells in another order (declared: %s / emitted: %s)"
                        % (label, ", ".join(wanted), ", ".join(got)))
    return problems


def declared_lines(text):
    out = []
    for line in text.splitlines():
        stripped = line.strip()
        for tag in ("[ ok ] ", "[FAIL] "):
            if stripped.startswith(tag + DECL_PREFIX):
                out.append(stripped[len(tag) + len(DECL_PREFIX):])
                break
    return out


def printed_texts(text):
    out = dict((label, None) for label, _marker, _s, _e, _a, _d, _f in TEXTS)
    for line in text.splitlines():
        for label, marker, _s, _e, _a, _d, _f in TEXTS:
            if line.startswith(marker + " "):
                out[label] = json.loads(line[len(marker) + 1:])
    return out


def hand_built_cells(path, names):
    """判据只认没转义的那种键写法：手拼一份文档时键就是那么写的，带转义的不算"""
    body = read(path)
    return [name for name in names if '"%s"' % name in body]


class TheShapeLivesInOnePlaceTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.proc, cls.text = run_unit()
        cls.decl = declared_lines(cls.text)
        cls.table = read_declared_cells()
        cls.emitted = printed_texts(cls.text)

    def test_the_instrument_ran_every_check(self):
        print("[T123] the instrument's verdict: %s" % fold(self.text))
        self.assertEqual(self.proc.returncode, 0, fold(self.text))
        self.assertIn("%d/%d 检查通过" % (UNIT_CHECKS, UNIT_CHECKS), self.text,
                      "the instrument ran %r checks and this criterion expects %d (fix whichever moved)"
                      % ([line for line in self.text.splitlines() if "检查通过" in line], UNIT_CHECKS))
        for needle in EXPECTED_DECL_LINES:
            with self.subTest(check=needle):
                self.assertTrue(any(needle in line for line in self.decl),
                                "the criterion never reached %r:\n%s" % (needle, fold(self.text)))

    def test_the_declaration_is_readable_and_is_not_empty(self):
        self.assertTrue(self.table, "no cell was read out of the typed source => this criterion spins on nothing"
                                    " (looking for rows like {SessionCell::Frame, \"frame\", SessionCellWhen::WithTheSession})")
        unread = [row[2] for row in self.table if row[0] is None]
        self.assertEqual(unread, [], "the declaration table has %d row(s) this criterion cannot read (a skipped"
                         " row would leave those cells judged by nobody): %s" % (len(unread), unread))
        self.assertEqual(sorted(set(when for _name, when, _line in self.table)), sorted(TIMINGS),
                         "the declaration table does not use exactly those timings: %s"
                         % sorted(set(when for _name, when, _line in self.table)))
        self.assertEqual(len(set(name for name, _when, _line in self.table)), len(self.table),
                         "a cell name is declared twice")

    def test_every_answer_has_exactly_the_declared_cells(self):
        problems = []
        for label, _marker, has_session, evidence, appearance, digest, about_a_frame in TEXTS:
            with self.subTest(answer=label):
                self.assertIsNotNone(self.emitted[label], "the instrument printed no %r text:\n%s"
                                     % (label, fold(self.text)))
                wanted = expected_cells(self.table, has_session, evidence, appearance, digest, about_a_frame)
                problems += shape_problems(label, self.emitted[label], wanted)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_reading_nobody_named_is_absent_and_the_ones_named_are_there(self):
        cases = (("only the evidence named", ("product_bytes", "product_sha256"),
                  ("upload_identity", "upload_batch_sha256", "upload_frame", "upload_vertices",
                   "upload_indices", "digest_scope", "digest_value", "digest_frame")),
                 ("only the appearance named", ("upload_identity", "upload_batch_sha256", "upload_frame",
                                                "upload_vertices", "upload_indices"),
                  ("product_bytes", "product_sha256", "digest_scope", "digest_value", "digest_frame")),
                 ("only the digest named", ("digest_scope", "digest_value"),
                  ("product_bytes", "product_sha256", "upload_identity", "upload_batch_sha256",
                   "upload_frame", "upload_vertices", "upload_indices", "digest_frame")))
        for label, there, absent in cases:
            reading = self.emitted[label]
            self.assertIsNotNone(reading, "the instrument printed no %r text" % label)
            with self.subTest(answer=label):
                for cell in there:
                    self.assertIn(cell, reading, "%s: the named reading's own cell %s is missing" % (label, cell))
                for cell in absent:
                    self.assertNotIn(cell, reading, "%s: a reading nobody named answered with %s"
                                     % (label, cell))
        self.assertNotIn("digest_frame", self.emitted["only the digest named"])
        self.assertIn("digest_frame", self.emitted["every reading named, about a frame"])
        self.assertNotIn("digest_frame", self.emitted["every reading named, not about a frame"])

    def test_the_document_is_those_25_cells(self):
        full = self.emitted["the ordinary answer"]
        self.assertIsNotNone(full)
        self.assertEqual(len(full), SESSION_CELLS, "the ordinary answer is not %d cells (the document grew"
                         " by the save point cell; fix whichever of the two moved): %s"
                         % (SESSION_CELLS, sorted(full)))
        self.assertEqual(len(self.emitted["no session object"]), ENVELOPE_CELLS,
                         "the no-session answer is not the envelope's %d cells: %s"
                         % (ENVELOPE_CELLS, sorted(self.emitted["no session object"])))
        named = self.emitted["every reading named, about a frame"]
        self.assertEqual(len(named) - len(full), EVIDENCE_CELLS + APPEARANCE_CELLS + DIGEST_CELLS,
                         "the three named readings do not add exactly those cells: %s"
                         % (sorted(set(named) - set(full))))

    def test_the_front_end_no_longer_assembles_that_document(self):
        names = [name for name, _when, _line in self.table]
        found = hand_built_cells(FRONT_END, names)
        self.assertEqual(found, [], "src/session/session_state_json.cpp still writes %d of those cells by "
                         "hand: %s" % (len(found), ", ".join(found)))


class TheShapeCriterionCanGoRedTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        _proc, cls.text = run_unit()
        cls.table = read_declared_cells()
        cls.emitted = printed_texts(cls.text)
        cls.full = cls.emitted["the ordinary answer"]

    def control(self, table=None):
        return expected_cells(table if table is not None else self.table, True, False, False, False, False)

    def test_the_control_arm_is_silent(self):
        self.assertEqual(shape_problems("the control arm", self.full, self.control()), [])
        self.assertTrue(self.control(), "the control group declared nothing at all => the counter-evidence spins on nothing")

    def test_dropping_one_declared_cell_turns_it_red_and_names_it(self):
        trimmed = [row for row in self.table if row[0] != "undo_cursor"]
        self.assertEqual(len(trimmed), len(self.table) - 1,
                         "the control group: undo_cursor is not declared exactly once")
        problems = shape_problems("the dropped declaration", self.full, self.control(trimmed))
        self.assertTrue(problems, "a declared cell was dropped and the criterion is still green")
        self.assertIn("undo_cursor", "\n".join(problems))

    def test_adding_one_declared_cell_turns_it_red_and_names_it(self):
        grown = self.table + [("a_cell_nobody_emits", WITH_THE_SESSION, "injected")]
        problems = shape_problems("the added declaration", self.full, self.control(grown))
        self.assertTrue(problems, "a cell was declared and nothing emits it, and the criterion is still green")
        self.assertIn("a_cell_nobody_emits", "\n".join(problems))

    def test_swapping_two_declared_cells_turns_it_red(self):
        swapped = list(self.table)
        first = [index for index, row in enumerate(swapped) if row[0] == "undo_depth"][0]
        second = [index for index, row in enumerate(swapped) if row[0] == "undo_cursor"][0]
        swapped[first], swapped[second] = swapped[second], swapped[first]
        problems = shape_problems("the swapped declaration", self.full, self.control(swapped))
        self.assertTrue(problems, "two declared cells were swapped and the criterion is still green (it judges the"
                                  " sets, not the order)")
        self.assertIn("another order", "\n".join(problems))

    def test_a_cell_of_a_family_nobody_named_turns_it_red(self):
        wrong = [(name, ALWAYS if when == WHEN_EVIDENCE else when, line)
                 for name, when, line in self.table]
        self.assertNotEqual(wrong, self.table, "the control group: no cell declares the evidence family")
        wanted = expected_cells(wrong, True, False, True, False, False)
        problems = shape_problems("a family declared as always there", self.emitted["only the appearance named"],
                                  wanted)
        self.assertTrue(problems, "a cell of a family nobody named was declared always-there and the criterion is"
                                  " still green")
        self.assertIn("product_bytes", "\n".join(problems))

    def test_a_cell_written_by_hand_in_the_front_end_is_caught(self):
        stage = os.path.join(TMP, "src-copy")
        shutil.rmtree(stage, ignore_errors=True)
        os.makedirs(stage)
        copy = os.path.join(stage, "session_state_json.cpp")
        shutil.copyfile(FRONT_END, copy)
        names = [name for name, _when, _line in self.table]
        victim = "preview"
        self.assertIn(victim, names, "the control group: %r is not declared at all, so this counter-evidence"
                                     " changes nothing" % victim)
        self.assertEqual(hand_built_cells(copy, names), [],
                         "the control group (an unmodified copy) is red to begin with: this criterion has no"
                         " resolving power")
        with open(copy, "a", encoding="utf-8", newline="\n") as handle:
            handle.write('\nvoid hand_built_again(std::string& out, const AppState& state) {\n'
                         '    out += json::quote("' + victim + '");\n}\n')
        found = hand_built_cells(copy, names)
        self.assertIn(victim, found,
                      "a cell written by hand in the front end is not caught (looking for a %r literal): %s"
                      % (victim, found))


if __name__ == "__main__":
    unittest.main(verbosity=2)
