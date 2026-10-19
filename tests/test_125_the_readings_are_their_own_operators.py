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
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import ground_truth                                   # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow   # noqa: E402
from test_124_session_actions_are_operators import parse_rows as declaration_rows  # noqa: E402
from api_json_support import operator_face  # noqa: E402
from test_123_session_state_shape import (             # noqa: E402
    ALWAYS, WHEN_ABOUT_A_FRAME, WHEN_APPEARANCE, WHEN_DIGEST, WHEN_EVIDENCE, WITH_THE_SESSION,
    read_declared_cells,
)

BUILD = os.environ.get("MMDM_BUILD") or os.path.join(ROOT, "build")
MMDM = os.environ.get("MMDM_EXE") or os.path.join(BUILD, "mmdm.exe")

READING_KIND = "NamedReading"
STATE_READING = "state"
PHASES_OP = "phases"
CALLS_KEY = "calls"
WORK_PHASE = {"evidence": "motion_encode", "appearance": "viewport_assembly", "digest": "edit_digest"}
EXPENSIVE_PHASES = ("motion_encode", "viewport_assembly", "edit_digest")
DIGEST_SCOPE_PARAM = "scope"
DIGEST_SCOPE_CELL = "digest_scope"
ABOUT_A_FRAME_SCOPE = "frame"
ACTIONS = (("select_bone", {"index": "2"}), ("set_frame", {"frame": "5"}))
WARM_BONE = 0
WARM_FRAME = 5
HEX64 = re.compile(r"^[0-9a-f]{64}$")
ANSWER_MARK = "ANSWER"


def read(path):
    with open(path, encoding="utf-8", errors="replace", newline="") as handle:
        return handle.read()


def fold(text, limit=1400):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]



def reading_names(rows):
    return [row["name"] for row in rows if row["kind"] == READING_KIND]


def timing_owners(rows, table):
    names = reading_names(rows)
    owners = {ALWAYS: STATE_READING, WITH_THE_SESSION: STATE_READING}
    problems = []
    for name, when, line in table:
        if when in owners:
            continue
        matched = [reading for reading in names if reading in when.lower()]
        if len(matched) != 1:
            problems.append("this criterion cannot tell which reading the timing %s belongs to (%s): it is"
                            " claimed by %r and the readings this table declares are %r"
                            % (when, line, matched, names))
            owners[when] = None
            continue
        owners[when] = matched[0]
    for reading in names:
        if reading not in owners.values():
            problems.append("the reading %s is declared with an operator face and no cell belongs to it (a"
                            " reading that carries no cell is not a reading)" % reading)
    return names, owners, problems


def family_cells(owners, table, reading, about_a_frame=True):
    out = []
    for name, when, _line in table:
        if owners.get(when) != reading:
            continue
        if when == WHEN_ABOUT_A_FRAME and not about_a_frame:
            continue
        out.append(name)
    return out


def cell_owner(owners, table, cell):
    for name, when, _line in table:
        if name == cell:
            return owners.get(when)
    return None



def reading_answer_problems(label, cells, wanted, owners, table, shared=STATE_READING):
    got = set(cells)
    wanted_set = set(wanted)
    problems = []
    missing = [name for name in wanted if name not in got]
    if missing:
        problems.append("%s: this request named one reading and its answer is missing %d of that family's"
                        " cell(s): %s" % (label, len(missing), ", ".join(missing)))
    stray = []
    for name in sorted(got):
        if name in wanted_set:
            continue
        where = cell_owner(owners, table, name)
        if where in (label, shared):
            continue
        stray.append("%s (%s)" % (name, where or "no reading at all"))
    if stray:
        problems.append("%s: this answer carries cells of a reading this request did not name: %s - naming"
                        " one reading must not drag another one in" % (label, ", ".join(stray)))
    return problems


def phase_problems(label, delta, wanted):
    problems = []
    for phase, (low, high) in sorted(wanted.items()):
        reading = delta.get(phase)
        calls = reading.get(CALLS_KEY) if isinstance(reading, dict) else None
        if isinstance(calls, bool) or not isinstance(calls, int):
            problems.append("%s: this bracket carries no call count for %s (the reading is %r)"
                            % (label, phase, delta.get(phase)))
            continue
        if low is not None and calls < low:
            problems.append("%s: %s ran %d time(s) inside this bracket; naming this reading is what pays for"
                            " that work, so it is supposed to run at least %d (%s)"
                            % (label, phase, calls, low, json.dumps(reading)))
        if high is not None and calls > high:
            problems.append("%s: %s ran %d time(s) inside this bracket; that work belongs to another"
                            " reading's request, so it is supposed to run at most %d (%s)"
                            % (label, phase, calls, high, json.dumps(reading)))
    return problems


def quiet_phases(working=None, exact=None):
    wanted = dict((phase, (0, 0)) for phase in EXPENSIVE_PHASES)
    if working is not None:
        wanted[working] = exact if exact is not None else (1, None)
    return wanted


def same_cells_problems(label, one, other, names, left, right):
    problems = []
    for name in names:
        if one.get(name) != other.get(name):
            problems.append("%s: the %s answer says %s=%r and the %s answer says %r - the two faces run the"
                            " same one implementation, so the cells this request named cannot be two"
                            " different readings" % (label, left, name, one.get(name), right, other.get(name)))
    return problems


class TheReadingDeclarationIsOneTableTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.rows = declaration_rows()
        cls.table = read_declared_cells()
        cls.names, cls.owners, cls.problems = timing_owners(cls.rows, cls.table)
        proc = subprocess.run([MMDM, "--api-json"], capture_output=True, text=True, encoding="utf-8",
                              errors="replace", cwd=ROOT)
        cls.rc, cls.payload = proc.returncode, json.loads(proc.stdout)

    def test_the_declaration_has_exactly_four_readings_and_each_has_a_face(self):
        print("[T125] the readings this declaration table names: %r" % (self.names,))
        self.assertEqual(len(self.names), 4,
                         "the session declaration table names %d row(s) as a named reading: %r"
                         % (len(self.names), self.names))
        faces = dict((row["name"], row["face"]) for row in self.rows if row["kind"] == READING_KIND)
        for reading in self.names:
            with self.subTest(reading=reading):
                self.assertEqual(faces.get(reading), reading,
                                 "the reading %s does not declare its own name as its operator face (%r):"
                                 " naming a reading is naming that operator" % (reading, faces.get(reading)))

    def test_the_reading_rows_do_not_carry_the_face_note_any_more(self):
        for row in self.rows:
            if row["kind"] != READING_KIND:
                continue
            with self.subTest(reading=row["name"]):
                self.assertEqual(row["face_note"], "",
                                 "the reading %s still declares a face note (%r) while its face %s is"
                                 " registered: that cell is 'why this row has no face'"
                                 % (row["name"], row["face_note"][:60], row["face"] or "(none)"))

    def test_every_cell_of_the_state_document_belongs_to_exactly_one_reading(self):
        print("[T125] the readings and the timings they own: %r" % (self.owners,))
        self.assertEqual(self.problems, [], "\n".join(self.problems))
        for reading in self.names:
            with self.subTest(reading=reading):
                self.assertTrue(family_cells(self.owners, self.table, reading),
                                "the reading %s owns no cell of the state document" % reading)
        self.assertEqual(sorted(family_cells(self.owners, self.table, STATE_READING, True)),
                         sorted(name for name, when, _line in self.table
                                if when in (ALWAYS, WITH_THE_SESSION)),
                         "the state reading does not own the cells every answer carries")

    def test_the_exit_reports_those_faces_and_their_data_declaration(self):
        self.assertEqual(self.rc, 0, "mmdm --api-json is not green (rc=%d)" % self.rc)
        listed = dict((entry["name"], entry) for entry in self.payload.get("operators") or [])
        for reading in self.names:
            with self.subTest(reading=reading):
                entry = listed.get(reading)
                self.assertIsNotNone(entry, "the exit does not report the operator %s at all" % reading)
                self.assertIs(entry.get("answer_carries_data"), True,
                              "the operator %s does not declare that its answer carries data, and the cells of a"
                              " named reading travel in that half" % reading)
                self.assertTrue(entry.get("visible"),
                                "the operator %s is not visible: a named reading is a name a caller names"
                                % reading)


class TheReadingsAnswerThroughTheOperatorFaceTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.model = ground_truth.require_miku()
        cls.motion = ground_truth.require_lamb()
        cls.rows = declaration_rows()
        cls.face = operator_face()
        cls.table = read_declared_cells()
        cls.names, cls.owners, cls.problems = timing_owners(cls.rows, cls.table)
        cls.base = family_cells(cls.owners, cls.table, STATE_READING, True)
        cls.port = PortOnAHostWithNoWindow(label="t125-readings")
        if cls.port.port is None:
            raise AssertionError("the host opened no control port at all: %s"
                                 % fold(" | ".join(cls.port.lines)))
        cls.empty = {"operator": cls.operator_answer("state"),
                     "script": cls.script_face_answer(cls.script_face_call("state"))}
        cls.load(cls.model, cls.motion)
        cls.run_script("mmdm.invoke_operator('select_bone', index=%d)['data']\nmmdm.invoke_operator('set_frame', frame=%d)['data']"
                       % (WARM_BONE, WARM_FRAME))
        cls.script_face = {}
        cls.readings = {}
        for reading in cls.names:
            params = cls.params_of(reading)
            about_a_frame = params.get(DIGEST_SCOPE_PARAM) == ABOUT_A_FRAME_SCOPE
            cls.readings[reading] = cls.bracket(reading, reading, params, about_a_frame)
            if reading == STATE_READING:
                cls.script_face[reading] = cls.script_face_answer(cls.script_face_call(reading))
        cls.about_a_frame = cls.bracket("digest (about a frame)", "digest",
                                        cls.params_of("digest", ABOUT_A_FRAME_SCOPE), True)
        cls.actions = dict((name, cls.bracket(name, name, params, False)) for name, params in ACTIONS)
        for reading in cls.names:
            if reading in cls.script_face:
                continue
            cls.script_face[reading] = cls.script_face_answer(cls.script_face_call(reading))

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "port", None) is not None:
            cls.port.close()


    @classmethod
    def ask(cls, request):
        return cls.port.ask_json(request)

    @classmethod
    def run_script(cls, code):
        return cls.ask({"op": "run_script", "script": "import mmdm\n" + code})

    @classmethod
    def load(cls, model, motion):
        answer = cls.run_script("mmdm.invoke_operator('open_model', path=%r)['data']\nmmdm.invoke_operator('open_motion', path=%r)['data']"
                                % (model, motion))
        if answer.get("exit_code") != 0:
            raise AssertionError("the fixtures did not load: %s" % fold(json.dumps(answer)))

    @classmethod
    def params_of(cls, reading, scope="edit_data"):
        entry = cls.face.get(reading) or {}
        names = [str(param.get("name", "")) for param in entry.get("params") or []]
        return dict((name, scope if name == DIGEST_SCOPE_PARAM else "None") for name in names)

    @classmethod
    def printed(cls, answer, marker):
        for line in (answer.get("text") or "").splitlines():
            if line.startswith(marker + " "):
                return json.loads(line[len(marker) + 1:])
        raise AssertionError("the script printed no %s line: %s" % (marker, fold(json.dumps(answer))))

    @classmethod
    def script_face_call(cls, reading):
        params = cls.params_of(reading)
        rendered = "".join(", %s=%r" % (name, params[name]) for name in sorted(params))
        return "mmdm.invoke_operator(%r%s)['data']" % (reading, rendered)

    @classmethod
    def script_face_answer(cls, call):
        answer = cls.run_script("import json\nprint(%r, json.dumps(%s, sort_keys=True))"
                                % (ANSWER_MARK, call))
        return cls.printed(answer, ANSWER_MARK)

    @classmethod
    def operator_answer(cls, reading, params=None):
        answer = cls.ask({"op": "run_operator", "operator": reading, "params": params or {},
                          "context": "invoke"})
        if answer.get("exit_code") != 0:
            raise AssertionError("the operator %s did not run: %s" % (reading, fold(json.dumps(answer))))
        data = answer.get("data")
        if not isinstance(data, dict):
            raise AssertionError("the operator %s answered no data cell at all: %s"
                                 % (reading, fold(json.dumps(answer))))
        return {"answer": answer, "cells": sorted(data), "data": data}

    @classmethod
    def calls(cls):
        block = cls.ask({"op": PHASES_OP}).get(PHASES_OP) or {}
        return dict((name, (reading or {}).get(CALLS_KEY)) for name, reading in block.items())

    @classmethod
    def bracket(cls, label, reading, params, about_a_frame):
        before = cls.calls()
        found = cls.operator_answer(reading, params)
        after = cls.calls()
        delta = dict((name, {CALLS_KEY: (after.get(name) or 0) - (before.get(name) or 0)})
                     for name in sorted(set(before) | set(after)))
        record = {"label": label, "reading": reading, "params": params, "about_a_frame": about_a_frame,
                  "operator": found, "delta": delta}
        print("[T125] bracket %s: %s" % (label, json.dumps(params, sort_keys=True)))
        print("[T125]   exit_code=%r cells=%s"
              % (found["answer"].get("exit_code"), json.dumps(found["cells"])))
        print("[T125]   %s" % json.dumps(dict((name, reading[CALLS_KEY])
                                              for name, reading in sorted(delta.items())
                                              if reading[CALLS_KEY])))
        return record

    def family_of_everyone(self):
        out = []
        for reading in self.names:
            out += family_cells(self.owners, self.table, reading, True)
        return sorted(set(out) - set(self.base))


    def test_the_state_reading_answers_on_a_session_with_nothing_loaded(self):
        operator = self.empty["operator"]
        script_face = self.empty["script"]
        print("[T125] an empty session: the operator says has_session=%r and the script face says %r"
              % (operator["data"].get("has_session"), script_face.get("has_session")))
        self.assertEqual(operator["cells"], sorted(script_face),
                         "the state reading answers a different document on a session with nothing loaded than"
                         " the script face does: %r vs %r" % (operator["cells"], sorted(script_face)))
        self.assertIs(operator["data"].get("has_session"), False,
                      "the premise of this criterion is a session with nothing loaded: %s"
                      % json.dumps(operator["data"])[:400])
        problems = reading_answer_problems("the state reading on an empty session", operator["cells"],
                                           self.base, self.owners, self.table)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_each_reading_answers_with_exactly_its_own_family(self):
        problems = []
        for reading in self.names:
            record = self.readings[reading]
            wanted = family_cells(self.owners, self.table, reading, record["about_a_frame"])
            print("[T125] the %s reading answered %s" % (reading, json.dumps(record["operator"]["cells"])))
            self.assertTrue(wanted, "the reading %s owns no declared cell" % reading)
            problems += reading_answer_problems(reading, record["operator"]["cells"], wanted,
                                                self.owners, self.table)
        for name, record in sorted(self.actions.items()):
            problems += reading_answer_problems(name, record["operator"]["cells"], self.base,
                                                self.owners, self.table)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_naming_a_reading_pays_for_that_family_s_work_and_nothing_else(self):
        problems = []
        for reading in self.names:
            record = self.readings[reading]
            print("[T125] the %s bracket: %s" % (reading, json.dumps(record["delta"])))
            problems += phase_problems("naming the %s reading" % reading, record["delta"],
                                       quiet_phases(WORK_PHASE.get(reading)))
        for name, record in sorted(self.actions.items()):
            problems += phase_problems("naming the action %s" % name, record["delta"], quiet_phases(None))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_named_work_is_really_done_and_once_per_request(self):
        evidence = self.readings["evidence"]["operator"]["data"]
        print("[T125] the evidence reading: %r bytes sha256=%s"
              % (evidence.get("product_bytes"), evidence.get("product_sha256")))
        self.assertGreater(int(evidence.get("product_bytes") or 0), 0,
                           "the evidence reading answered a product of zero bytes: %s"
                           % json.dumps(evidence)[:400])
        self.assertRegex(str(evidence.get("product_sha256")), HEX64,
                         "the evidence reading answered no sha256: %r" % evidence.get("product_sha256"))
        appearance = self.readings["appearance"]["operator"]["data"]
        print("[T125] the appearance reading: %s batch_sha256=%s"
              % (appearance.get("upload_identity"), appearance.get("upload_batch_sha256")))
        self.assertRegex(str(appearance.get("upload_batch_sha256")), HEX64,
                         "the appearance reading answered no sha256 for the batch: %r"
                         % appearance.get("upload_batch_sha256"))
        self.assertGreater(int(appearance.get("upload_vertices") or 0), 0,
                           "the appearance reading answered a batch with no vertex in it: %s"
                           % json.dumps(appearance)[:400])
        self.assertEqual(int(appearance.get("upload_frame")), WARM_FRAME,
                         "the assembly the appearance reading answered is not for the frame the session"
                         " stands on: %s" % json.dumps(appearance)[:400])
        arm = self.readings["digest"]
        problems = phase_problems("naming the digest reading (edit_data)", arm["delta"],
                                  quiet_phases(WORK_PHASE["digest"], exact=(1, 1)))
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertRegex(str(arm["operator"]["data"].get("digest_value")), HEX64,
                         "the digest reading answered no sha256: %s"
                         % json.dumps(arm["operator"]["data"])[:400])

    def test_the_digest_arm_about_a_frame_carries_the_frame_it_is_about(self):
        about = self.about_a_frame
        not_about = self.readings["digest"]
        with_frame = family_cells(self.owners, self.table, "digest", True)
        without_frame = family_cells(self.owners, self.table, "digest", False)
        conditional = [name for name in with_frame if name not in without_frame]
        print("[T125] the digest arms: about a frame -> %s; edit data -> %s"
              % (json.dumps(about["operator"]["cells"]), json.dumps(not_about["operator"]["cells"])))
        self.assertTrue(conditional, "the digest family declares no cell that only applies to a frame")
        problems = reading_answer_problems("the digest reading (frame)", about["operator"]["cells"],
                                           with_frame, self.owners, self.table)
        problems += reading_answer_problems("the digest reading (edit_data)",
                                            not_about["operator"]["cells"], without_frame,
                                            self.owners, self.table)
        self.assertEqual(problems, [], "\n".join(problems))
        for name in conditional:
            with self.subTest(cell=name):
                self.assertIn(name, about["operator"]["cells"],
                              "the arm about a frame does not carry %s" % name)
                self.assertNotIn(name, not_about["operator"]["cells"],
                                 "the arm about the edit data carries %s: that cell is 'which frame this"
                                 " digest is about' and this digest is not about a frame" % name)
        self.assertEqual(int(about["operator"]["data"].get(conditional[-1])), WARM_FRAME,
                         "the digest about a frame does not say the frame the session stands on: %s"
                         % json.dumps(about["operator"]["data"])[:400])
        self.assertEqual(about["operator"]["data"].get(DIGEST_SCOPE_CELL), ABOUT_A_FRAME_SCOPE,
                         "the digest answered another scope than the one this request named: %s"
                         % json.dumps(about["operator"]["data"])[:400])

    def test_the_script_face_and_the_operator_face_answer_the_same_cells(self):
        per_reading = {
            "state": ("frame", "world_frame", "has_session", "has_model", "has_motion", "end_frame",
                      "undo_depth", "preview"),
            "evidence": ("product_bytes", "product_sha256"),
            "appearance": ("upload_batch_sha256", "upload_frame", "upload_vertices", "upload_indices"),
            "digest": ("digest_scope", "digest_value"),
        }
        problems = []
        for reading in self.names:
            names = per_reading.get(reading, ())
            self.assertTrue(names, "this criterion has nothing to compare for %s" % reading)
            here = self.readings[reading]["operator"]["data"]
            other = self.script_face[reading]
            print("[T125] %s: the operator face %s | the script face %s"
                  % (reading, json.dumps(dict((name, here.get(name)) for name in names)),
                     json.dumps(dict((name, other.get(name)) for name in names))))
            problems += same_cells_problems(reading, here, other, names, "operator", "script")
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_envelope_state_never_carries_a_named_family(self):
        problems = []
        for reading in self.names:
            envelope = self.readings[reading]["operator"]["answer"].get("state") or {}
            problems += reading_answer_problems("the envelope state of the %s request" % reading,
                                                sorted(envelope), self.base, self.owners, self.table)
        for name, record in sorted(self.actions.items()):
            envelope = record["operator"]["answer"].get("state") or {}
            problems += reading_answer_problems("the envelope state of the %s request" % name,
                                                sorted(envelope), self.base, self.owners, self.table)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_putting_every_family_into_every_answer_turns_that_criterion_red(self):
        for reading in self.names:
            record = self.readings[reading]
            wanted = family_cells(self.owners, self.table, reading, record["about_a_frame"])
            control = reading_answer_problems(reading, record["operator"]["cells"], wanted,
                                              self.owners, self.table)
            self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
            everything = sorted(set(record["operator"]["cells"]) | set(self.family_of_everyone()))
            problems = reading_answer_problems(reading, everything, wanted, self.owners, self.table)
            self.assertTrue(problems, "an answer that carries every family is still judged as fine => this"
                                      " criterion spins on nothing")
            stray = [name for name in self.family_of_everyone()
                     if cell_owner(self.owners, self.table, name) != reading
                     and name not in record["operator"]["cells"]]
            self.assertTrue(stray, "this reading's answer already carries every other family's cell, so the"
                                   " counter-evidence below would spin on nothing")
            for name in stray[:3]:
                self.assertIn(name, "\n".join(problems),
                              "when it goes red it has to name the cell it judged: %s" % problems)

    def test_a_reading_that_did_not_pay_turns_the_phase_criterion_red(self):
        for reading in ("evidence", "appearance", "digest"):
            record = self.readings[reading]
            wanted = quiet_phases(WORK_PHASE[reading])
            control = phase_problems(reading, record["delta"], wanted)
            self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
            nothing = dict((phase, {CALLS_KEY: 0}) for phase in EXPENSIVE_PHASES)
            problems = phase_problems(reading, nothing, wanted)
            self.assertTrue(problems, "a request that paid for nothing is still judged as fine => this"
                                      " criterion spins on nothing")
            self.assertIn(WORK_PHASE[reading], "\n".join(problems))
            somebody_else = dict(nothing)
            for phase in EXPENSIVE_PHASES:
                if phase != WORK_PHASE[reading]:
                    somebody_else[phase] = {CALLS_KEY: 3}
            problems = phase_problems(reading, somebody_else, wanted)
            self.assertTrue(problems, "a request that paid for another family's work is still judged as fine"
                                      " => this criterion spins on nothing")
            self.assertIn(WORK_PHASE[reading], "\n".join(problems))

    def test_two_digests_in_one_request_turn_that_criterion_red(self):
        arm = self.readings["digest"]
        wanted = quiet_phases(WORK_PHASE["digest"], exact=(1, 1))
        control = phase_problems("the digest reading (edit_data)", arm["delta"], wanted)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        twice = dict((phase, {CALLS_KEY: 0}) for phase in EXPENSIVE_PHASES)
        twice["edit_digest"] = {CALLS_KEY: 2}
        problems = phase_problems("the digest reading (edit_data)", twice, wanted)
        self.assertTrue(problems, "a request that computed the digest twice is still judged as fine => this"
                                  " criterion spins on nothing")
        self.assertIn("edit_digest", "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
