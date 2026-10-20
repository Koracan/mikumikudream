#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import json
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import instrument_self_report as instrument  # noqa: E402

BUILD = os.environ.get("MMDM_BUILD") or os.path.join(ROOT, "build")
UNIT = os.path.join(BUILD, "session_state_shape_test.exe")
UNIT_HINT = ("build first (or set MMDM_BUILD): the target is session_state_shape_test,"
             " declared in the test tier of src/operators/CMakeLists.txt")
TMP = None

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
ANSWERS = "answers"
TEXTS = (("the ordinary answer", "SHAPE-FULL", True, False, False, False, False),
         ("no session object", "SHAPE-NO-SESSION", False, False, False, False, False),
         ("only the evidence named", "SHAPE-EVIDENCE-ONLY", True, True, False, False, False),
         ("only the appearance named", "SHAPE-APPEARANCE-ONLY", True, False, True, False, False),
         ("only the digest named", "SHAPE-DIGEST-ONLY", True, False, False, True, False),
         ("every reading named, about a frame", "SHAPE-NAMED", True, True, True, True, True),
         ("every reading named, not about a frame", "SHAPE-NAMED-NOT-ABOUT-A-FRAME", True, True, True, True, False))
# 这一次的器械自报三条自检，名字按这条判据认的那三件事写
EXPECTED_CHECKS = ("cells-declared", "cells-unique", "no-session-answer")


def fold(text, limit=1200):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def read_unit():
    """器械自报的那一份读数：会话状态那一格的声明表（判据不再打开 src/ 下的任何文件）。"""
    if not os.path.isfile(UNIT):
        raise AssertionError("%s was not built (%s)" % (UNIT, UNIT_HINT))
    return instrument.read(UNIT, cwd=ROOT)


def read_answers():
    """同一支器械用 --answers 只打那几份文档：判据读的是产品自己那几份 JSON。"""
    if not os.path.isfile(UNIT):
        raise AssertionError("%s was not built (%s)" % (UNIT, UNIT_HINT))
    proc = subprocess.run([UNIT, "--" + ANSWERS], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT)
    if proc.returncode != 0:
        raise AssertionError("the instrument printed no answers (rc=%d): %s"
                             % (proc.returncode, fold(proc.stdout + proc.stderr)))
    return printed_texts(proc.stdout)


def declared_cells(reading):
    return [(row["name"], row["when"]) for row in reading.session_cells()]


def read_declared_cells(path=None):
    """会话状态那一格的声明表：器械自报的 SESSIONCELL 行，判据不打开 src/ 下的任何文件。

    形状与从前一样，(名字, 什么时候在, 那一行读数)，别的几族（test_125 / test_135 /
    test_141_a_run_keeps_no_window）按这个形状读它。path 收下不看：这张表现在只有一个来源。"""
    return [(row["name"], row["when"], row["line"]) for row in read_unit().session_cells()]


def read_declaration_rows(text=None):
    """会话声明表：器械自报的 SESSIONDECL 行。

    旧的读法打开 src/session/session_decls.cpp 读文本 —— 那是读源码（ADR-0045），票 12 把读者搬到这份
    自报上，形状尽量不变：name / kind / context / creates / face / params（这一行有几个参数）/ impl /
    face_note。face 那一格报算子面名，没有面时报 '-'，而那样它必须写一句为什么 —— 所以 face_note 在这一份
    读数里就是「有没有那句话」。doc / face_kind / 每个参数各自的路径这几列器械不报，靠它们的判据在票 12
    里删掉并留了话。text 收一份 SESSIONDECL 读数原文（反证在一份读数上动一格，不去动源码）。"""
    reading = read_unit() if text is None else instrument.parse(text)
    rows = []
    for row in reading.session_decls():
        face = "" if row["face"] == "-" else row["face"]
        rows.append({"name": row["name"], "kind": row["kind"], "context": row["context"],
                     "creates": bool(row["creates"]), "face": face,
                     "face_note": "" if face else "no operator face, and the row says why",
                     "params": row["params"], "impl": row["impl"]})
    return rows


def declaration_reading_text():
    """同一份读数的原文：反证要动的那一格在这一份自报里，不在任何源码里。"""
    return read_unit().text


def expected_cells(table, has_a_session_object, evidence, appearance, digest, about_a_frame):
    out = []
    for row in table:
        name, when = row[0], row[1]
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
            raise AssertionError("the instrument reports a timing this criterion does not know: %r" % when)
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


def printed_texts(text):
    out = dict((label, None) for label, _marker, _s, _e, _a, _d, _f in TEXTS)
    for line in text.splitlines():
        for label, marker, _s, _e, _a, _d, _f in TEXTS:
            if line.startswith(marker + " "):
                out[label] = json.loads(line[len(marker) + 1:])
    return out


class TheShapeLivesInOnePlaceTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.reading = read_unit()
        cls.table = declared_cells(cls.reading)
        cls.emitted = read_answers()

    def test_the_instrument_ran_every_check(self):
        print("[T123] the instrument's verdict: %s" % fold(self.reading.all_text))
        self.assertEqual(self.reading.returncode, 0,
                         "the instrument did not finish:\n%s" % fold(self.reading.all_text))
        checked = [row["name"] for row in self.reading.session_checks()]
        self.assertEqual(sorted(checked), sorted(EXPECTED_CHECKS),
                         "the instrument self-reported %r and this criterion judges %r (fix whichever moved):\n%s"
                         % (checked, list(EXPECTED_CHECKS), fold(self.reading.all_text)))
        failed = [row["name"] for row in self.reading.session_checks() if not row["ok"]]
        self.assertEqual(failed, [], "the instrument's own checks failed: %r\n%s"
                         % (failed, fold(self.reading.all_text)))
        self.assertEqual(self.reading.problems, [],
                         "the instrument reported %d problem(s): %r"
                         % (len(self.reading.problems), self.reading.problems))

    def test_the_declaration_is_readable_and_is_not_empty(self):
        self.assertTrue(self.table, "not one cell came out of the instrument's reading => this criterion"
                                    " spins on nothing:\n%s" % fold(self.reading.all_text))
        self.assertEqual(sorted(set(when for _name, when in self.table)), sorted(TIMINGS),
                         "the declaration does not use exactly those timings: %s"
                         % sorted(set(when for _name, when in self.table)))
        self.assertEqual(len(set(name for name, _when in self.table)), len(self.table),
                         "a cell name is declared twice: %s" % [name for name, _w in self.table])

    def test_every_answer_has_exactly_the_declared_cells(self):
        problems = []
        for label, _marker, has_session, evidence, appearance, digest, about_a_frame in TEXTS:
            with self.subTest(answer=label):
                self.assertIsNotNone(self.emitted[label], "the instrument printed no %r text:\n%s"
                                     % (label, fold(self.reading.all_text)))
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


class TheShapeCriterionCanGoRedTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.reading = read_unit()
        cls.table = declared_cells(cls.reading)
        cls.emitted = read_answers()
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
        grown = self.table + [("a_cell_nobody_emits", WITH_THE_SESSION)]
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
        wrong = [(name, ALWAYS if when == WHEN_EVIDENCE else when)
                 for name, when in self.table]
        self.assertNotEqual(wrong, self.table, "the control group: no cell declares the evidence family")
        wanted = expected_cells(wrong, True, False, True, False, False)
        problems = shape_problems("a family declared as always there", self.emitted["only the appearance named"],
                                  wanted)
        self.assertTrue(problems, "a cell of a family nobody named was declared always-there and the criterion is"
                                  " still green")
        self.assertIn("product_bytes", "\n".join(problems))


#  这一格判不了的事（2026-10，判据不读源码之后）：
#  「前端不再自己拼这份文档」原来靠读 src/session/session_state_json.cpp 里有没有出现这些格名来判。
#  那是源码文本：一份实现搬了家、改了写法都会红，产品行为一个字节没变。换成读数之后没有一条读数能
#  回答「某个格名没有被第二个地方写一遍」——「这里只写了一份」只有编译期/链接期说得出，而这一族没有
#  那两样可用的事实。所以这条判据删掉：这里从此没人守「前端不再手拼这份文档」。
#  仍然由读数守着的那半：声明表与答案的格子逐格对上（上面 TheShapeLivesInOnePlaceTest）。


if __name__ == "__main__":
    unittest.main(verbosity=2)
