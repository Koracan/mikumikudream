#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""读数成为自己的算子。

原来 test_the_reading_rows_do_not_carry_the_face_note_any_more 判旧 face_note 单元格已空，是旧物已删；
今天由“每个 reading 行声明自己的 face、答案带着自己的 family”判。
重新立 face_note 判据：声明表把它作为一格读数。
票 18 削过：三条「把别的 family 的格子塞进来 / 一分钱不付 / 一次请求算两遍」是喂合成读数给同一个判定函数，靠弄坏内部写法才红（裁定 A），坏法记成票面一次注入。重新立的条件：产品自报里出现「这次请求付了哪几笔」这类形状读数的新格子。
票 12 削过：删了「恰好五个具名读数」（读数有几个不是产品目标，逐名判面那一条还在）、按名字配 timing 的自检（器械自己的命名约定，产品合法改一次 timing 名就红）与 state 家族的同义反复（两侧是同一张声明表）；手抄的 per_reading 名单改成从声明表取该读数自己的族，两张面比整族。重新立同义反复的条件：族的归属有第二份独立维护的源。
"""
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
from api_json_support import operator_face  # noqa: E402
from test_123_session_state_shape import (             # noqa: E402
    ALWAYS, WHEN_ABOUT_A_FRAME, WHEN_APPEARANCE, WHEN_DIGEST, WHEN_EVIDENCE, WHEN_THE_CURRENT_MODEL,
    WITH_THE_SESSION, read_declaration_rows as declaration_rows, read_declared_cells,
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


#   票 03 给"当前模型"这一档：有当前模型时那两格在，没有时它们**缺席**。它们不属于任何一条具名读数
#   （没有任何 ThatReading 的名字叫 current model），它们属于状态文档自己——与 Always / WithTheSession 同一族。
WHEN_CURRENT_MODEL_NAMED = "WhenTheCurrentModelIsNamed"


def timing_owners(rows, table):
    """每一次「什么时候在」归哪个读数：格名不带归属，守着这条归属的是那条命名约定（When<Reading>IsNamed）。"""
    names = reading_names(rows)
    owners = {ALWAYS: STATE_READING, WITH_THE_SESSION: STATE_READING,
              #  这一档不是"另一个读数"：它是 state 家族里"会话有当前模型时才有"的那两格
              #  （0 份模型的会话里它们缺席），归属仍在这一族。
              WHEN_THE_CURRENT_MODEL: STATE_READING}
    for _name, when, _line in table:
        if when in owners:
            continue
        matched = [reading for reading in names if reading.replace("_", "") in when.lower()]
        owners[when] = matched[0] if len(matched) == 1 else None
    return names, owners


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
        cls.names, cls.owners = timing_owners(cls.rows, cls.table)
        proc = subprocess.run([MMDM, "--api-json"], capture_output=True, text=True, encoding="utf-8",
                              errors="replace", cwd=ROOT)
        cls.rc, cls.payload = proc.returncode, json.loads(proc.stdout)

    def test_each_named_reading_declares_its_own_name_as_its_face(self):
        print("[T125] the readings this declaration table names: %r" % (self.names,))
        faces = dict((row["name"], row["face"]) for row in self.rows if row["kind"] == READING_KIND)
        for reading in self.names:
            with self.subTest(reading=reading):
                self.assertEqual(faces.get(reading), reading,
                                 "the reading %s does not declare its own name as its operator face (%r):"
                                 " naming a reading is naming that operator" % (reading, faces.get(reading)))

    def test_every_reading_owns_at_least_one_cell_of_the_state_document(self):
        print("[T125] the readings and the timings they own: %r" % (self.owners,))
        self.assertTrue(self.names, "the declaration table names no reading at all => this criterion judges nothing")
        for reading in self.names:
            with self.subTest(reading=reading):
                self.assertTrue(family_cells(self.owners, self.table, reading),
                                "the reading %s owns no cell of the state document" % reading)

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
        cls.names, cls.owners = timing_owners(cls.rows, cls.table)
        #  当前模型那一档的两格在"什么都没装"的会话里缺席（0 份模型就是没有当前模型）：它们不属于
        #  空会话那一臂的期望，而是那一臂要判"确实不出现"的两格。
        cls.conditional = [name for name, when, _line in cls.table if when == WHEN_THE_CURRENT_MODEL]
        cls.base = [name for name in family_cells(cls.owners, cls.table, STATE_READING, True)
                    if name not in cls.conditional]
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
        #   票 04：程序一起来就有一份空工程，所以"什么都没装载"今天是"有会话、0 份模型、没有当前模型"，
        #   不再是"没有会话"（那件事只留给命令行不带会话的场合）。
        self.assertIs(operator["data"].get("has_session"), True,
                      "the premise of this criterion is a session with nothing loaded (a session with no model):"
                      " %s" % json.dumps(operator["data"])[:400])
        self.assertEqual(operator["data"].get("instances"), 0,
                         "the premise of this criterion is a session that holds no model: %s"
                         % json.dumps(operator["data"])[:400])
        self.assertIs(operator["data"].get("has_model"), False,
                      "the premise of this criterion is a session that holds no model: %s"
                      % json.dumps(operator["data"])[:400])
        self.assertNotIn("model_index", operator["data"],
                         "a session that holds no model answers a current-model cell (%r): the cell is absent: %s"
                         % (operator["data"].get("model_index"), json.dumps(operator["data"])[:400]))
        #   这一档的格子按它自己的条件缺席（没有当前模型就没有那两格）：所以这一臂要的族是状态那一族
        #   去掉"当前模型"那两格——缺席由上面那三条判，不由"缺了哪几格"判。
        absent_by_tier = [name for name, when, _line in self.table if when == WHEN_CURRENT_MODEL_NAMED]
        wanted = [name for name in self.base if name not in absent_by_tier]
        problems = reading_answer_problems("the state reading on an empty session", operator["cells"],
                                           wanted, self.owners, self.table)
        present = [name for name in self.conditional if name in operator["cells"]]
        if present:
            problems.append("the state reading on an empty session answers %s: a session with no model has no"
                            " current model to name, so those cells are absent, not a 0 standing for nothing"
                            % ", ".join(present))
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
        problems = []
        for reading in self.names:
            record = self.readings[reading]
            names = family_cells(self.owners, self.table, reading, record["about_a_frame"])
            self.assertTrue(names, "this criterion has nothing to compare for %s" % reading)
            here = record["operator"]["data"]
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


if __name__ == "__main__":
    unittest.main(verbosity=2)
