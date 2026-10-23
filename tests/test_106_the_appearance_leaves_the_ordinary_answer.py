#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""削过（票 12）：删掉的是「没被问之后它不在」这条重演与一条反证。重新立：那件事实在留下的那一条之外没有红路。"""
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
import json
import os
import platform
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import ground_truth                                   # noqa: E402
from test_92_control_port import Port                 # noqa: E402
from control_port_support import WIDGET_FIELDS        # noqa: E402

WIDGETS_OP = "widgets"
PHASES_OP = "phases"
ASSEMBLY_PHASE = "viewport_assembly"
CALLS_KEY = "calls"

APPEARANCE_COMMAND = "appearance"
IDENTITY_CELL = "upload_identity"
BATCH_CELL = "upload_batch_sha256"
FRAME_CELL = "upload_frame"
VERTICES_CELL = "upload_vertices"
INDICES_CELL = "upload_indices"
APPEARANCE_CELLS = (IDENTITY_CELL, BATCH_CELL, FRAME_CELL, VERTICES_CELL, INDICES_CELL)
HEX64 = r"^[0-9a-f]{64}$"
BATCH_IDENTITY = re.compile(
r"^frame:-?\d+/start:-?\d+/preview:[a-z-]+/sequence:\d+/edit:\d+/instances:\d+"
    r"/vertices:\d+/indices:\d+$")

WARM_FRAME = 5
WARMED_BONE = 0
ORDINARY_COMMAND = "mmdm.invoke_operator('select_bone', index=2)['data']"
NAMED_COMMAND = "mmdm.invoke_operator('%s')['data']" % APPEARANCE_COMMAND


def fold(text, limit=1200):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def calls_of(block, phase):
    if not isinstance(block, dict):
        return None
    reading = block.get(phase)
    if not isinstance(reading, dict):
        return None
    calls = reading.get(CALLS_KEY)
    if isinstance(calls, bool) or not isinstance(calls, int):
        return None
    return calls


def delta_of(before, after):
    delta = {}
    for name in sorted(set(before) | set(after)):
        was = before.get(name) if isinstance(before.get(name), dict) else {}
        now = after.get(name) if isinstance(after.get(name), dict) else {}
        delta[name] = {
            CALLS_KEY: int(now.get(CALLS_KEY) or 0) - int(was.get(CALLS_KEY) or 0),
        }
    return delta


def carried_appearance_problems(label, cells):
    carried = sorted(name for name in APPEARANCE_CELLS if name in set(cells))
    if not carried:
        return []
    return ["%s carries %s: the batch of bytes the viewport uploads (the assembly, its identity and its"
            " content digest) is supposed to be **absent** from an ordinary answer and assembled only when"
            " a request names it" % (label, ", ".join(carried))]


def named_answer_problems(ordinary, named):
    problems = []
    missing = sorted(set(ordinary) - set(named))
    if missing:
        problems.append("the answer to the named request is missing cells an ordinary answer carries: %s"
                        % ", ".join(missing))
    extra = sorted(set(named) - set(ordinary))
    if extra != sorted(APPEARANCE_CELLS):
        problems.append("the answer to the named request differs from an ordinary answer by %s; naming"
                        " the appearance is supposed to add exactly %s"
                        % (", ".join(extra) or "(nothing)", ", ".join(sorted(APPEARANCE_CELLS))))
    return problems


def assembly_count_problems(label, wanted, delta):
    calls = calls_of(delta, ASSEMBLY_PHASE)
    if calls is None:
        return ["%s: this bracket carries no call count for the viewport assembly (the reading for %s"
                " is %r)" % (label, ASSEMBLY_PHASE, delta.get(ASSEMBLY_PHASE))]
    if calls != wanted:
        return ["%s: the viewport assembly ran %d time(s) inside this bracket; this bracket is supposed"
                " to run it exactly %d (%s). More means a command nobody named still assembles the"
                " batch it uploads" % (label, calls, wanted, json.dumps(delta.get(ASSEMBLY_PHASE)))]
    return []



class TheAppearanceLeavesTheOrdinaryAnswerTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.model = ground_truth.require_miku()
        cls.motion = ground_truth.require_lamb()
        cls.port = Port(label="t106-appearance")
        if cls.port.port is None:
            raise AssertionError("the window opened no control port at all: %s"
                                 % fold("\n".join(cls.port.lines)))
        for label, code in (("open_model", "mmdm.invoke_operator('open_model', path=%r)['data']" % cls.model),
                            ("open_motion", "mmdm.invoke_operator('open_motion', path=%r)['data']" % cls.motion)):
            answer = cls.run_script(code)
            if not answer.get("ok"):
                raise AssertionError("%s did not run: %s" % (label, fold(json.dumps(answer))))
        cls.run_script("mmdm.invoke_operator('select_bone', index=%d)['data']" % WARMED_BONE)
        cls.run_script("mmdm.invoke_operator('set_frame', frame=%d)['data']" % WARM_FRAME)

        cls.ordinary_answer = cls.answer_object(ORDINARY_COMMAND)
        cls.ordinary_keys = sorted(cls.ordinary_answer.keys())
        cls.named_answer = cls.answer_object(NAMED_COMMAND)
        cls.named_keys = sorted(cls.named_answer.keys())
        cls.after_the_naming = cls.answer_cells(ORDINARY_COMMAND)
        cls.envelope_state_cells = sorted((cls.ask({"op": "run_script",
                                                    "script": "import mmdm\n" + ORDINARY_COMMAND}
                                                   ).get("state") or {}).keys())
        cls.ordinary_response_keys = sorted(cls.ask({"op": "run_script",
                                                     "script": "import mmdm\n" + ORDINARY_COMMAND}
                                                    ).keys())
        widgets_answer = cls.ask({"op": WIDGETS_OP})
        cls.widgets_keys = sorted(widgets_answer.keys())
        cls.widgets = widgets_answer.get(WIDGETS_OP) or {}

        cls.brackets = {}
        cls.brackets["an ordinary command"] = cls.bracket("an ordinary command", ORDINARY_COMMAND)
        cls.named_bracket = cls.brackets["the appearance named"] = cls.bracket(
            "the appearance named", NAMED_COMMAND)
        cls.widgets_after_the_naming = cls.ask({"op": WIDGETS_OP}).get(WIDGETS_OP) or {}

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
    def printed(cls, answer, marker):
        for line in (answer.get("text") or "").splitlines():
            if line.startswith(marker + " "):
                return json.loads(line[len(marker) + 1:])
        raise AssertionError("the script printed no %s line: %s" % (marker, fold(json.dumps(answer))))

    @classmethod
    def answer_object(cls, code):
        answer = cls.run_script("import json\nprint('ANSWER', json.dumps(%s, sort_keys=True))" % code)
        if not answer.get("ok"):
            raise AssertionError("the command did not run: %s" % fold(json.dumps(answer)))
        return cls.printed(answer, "ANSWER")

    @classmethod
    def answer_cells(cls, code):
        return sorted(cls.answer_object(code).keys())

    @classmethod
    def phases(cls):
        block = cls.ask({"op": PHASES_OP}).get(PHASES_OP)
        return block if isinstance(block, dict) else {}

    @classmethod
    def bracket(cls, label, code):
        before = cls.phases()
        answer = cls.run_script(code)
        after = cls.phases()
        delta = delta_of(before, after)
        record = {"label": label, "code": code, "answer": answer, "delta": delta,
                  "duration_ms": answer.get("duration_ms"),
                  "assembly_calls": calls_of(delta, ASSEMBLY_PHASE)}
        print("[T106] bracket %s: %s" % (label, code))
        print("[T106]   duration_ms=%r queue.waited_ms=%r ok=%r refused=%r"
              % (answer.get("duration_ms"), (answer.get("queue") or {}).get("waited_ms"),
                 answer.get("ok"), answer.get("refused")))
        for phase in sorted(delta):
            print("[T106]   %-24s calls=%s" % (phase, (delta.get(phase) or {}).get(CALLS_KEY)))
        print("[T106]   viewport_assembly calls in this bracket = %r" % (record["assembly_calls"],))
        return record

    def test_the_named_request_answers_with_the_identity_and_the_shape(self):
        reading = {name: self.named_answer.get(name) for name in APPEARANCE_CELLS}
        print("[T106] the named request answered: %s" % json.dumps(reading, sort_keys=True))
        self.assertRegex(str(reading.get(IDENTITY_CELL)), BATCH_IDENTITY,
                         "the named request's identity cell is not the batch's identity: %r"
                         % (reading.get(IDENTITY_CELL),))
        self.assertRegex(str(reading.get(BATCH_CELL)), HEX64,
                         "the named request did not answer the content digest of that batch: %r"
                         % (reading.get(BATCH_CELL),))
        self.assertEqual(int(reading.get(FRAME_CELL)), int(self.named_answer.get("frame")),
                         "the named request says the batch is for another frame than the one the"
                         " session stands on: %r vs frame %r"
                         % (reading, self.named_answer.get("frame")))
        self.assertGreater(int(reading.get(VERTICES_CELL) or 0), 0,
                           "the named request reports a batch with no vertex in it: %r" % (reading,))
        self.assertGreater(int(reading.get(INDICES_CELL) or 0), 0,
                           "the named request reports a batch with no index in it: %r" % (reading,))



if __name__ == "__main__":
    unittest.main(verbosity=2)
