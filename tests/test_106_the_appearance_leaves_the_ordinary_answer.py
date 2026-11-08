#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""削过（票 12）：删掉的是「没被问之后它不在」这条重演与一条反证。重新立：那件事实在留下的那一条之外没有红路。"""
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
import json
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import ground_truth                                   # noqa: E402
from control_port_support import run_code             # noqa: E402
from test_92_control_port import Port                 # noqa: E402
from door_support import door_script                  # noqa: E402

APPEARANCE_COMMAND = "appearance"
IDENTITY_CELL = "upload_identity"
BATCH_CELL = "upload_batch_sha256"
FRAME_CELL = "upload_frame"
VERTICES_CELL = "upload_vertices"
INDICES_CELL = "upload_indices"
APPEARANCE_CELLS = (IDENTITY_CELL, BATCH_CELL, FRAME_CELL, VERTICES_CELL, INDICES_CELL)
HEX64 = r"^[0-9a-f]{64}$"
BATCH_IDENTITY = re.compile(
    r"^frame:-?\d+/start:-?\d+/preview:[a-z-]+/pose:\d+/edit:[0-9a-f]{64}/instances:\d+"
    r"/vertices:\d+/indices:\d+/poses:(?:-|\d+=\d+(?:,\d+=\d+)*)$")

WARM_FRAME = 5
WARMED_BONE = 0
NAMED_COMMAND = "mmdm.invoke_operator('%s')['data']" % APPEARANCE_COMMAND


def fold(text, limit=1200):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def ran(answer):
    return answer.get("status") == "ok"


class TheAppearanceLeavesTheOrdinaryAnswerTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.model = ground_truth.require_miku()
        cls.motion = ground_truth.require_lamb()
        cls.port = Port(label="t106-appearance")
        if cls.port.port is None:
            raise AssertionError("the window opened no control port at all: %s"
                                 % fold("\n".join(cls.port.lines)))
        opened = cls.run_script(door_script(cls.model, cls.motion))
        if not ran(opened):
            raise AssertionError("the door did not run: %s" % fold(json.dumps(opened)))
        cls.run_script("mmdm.invoke_operator('select_bone', index=%d)['data']" % WARMED_BONE)
        cls.run_script("mmdm.invoke_operator('set_frame', frame=%d)['data']" % WARM_FRAME)
        cls.named_answer = cls.answer_object(NAMED_COMMAND)

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "port", None) is not None:
            cls.port.close()

    @classmethod
    def run_script(cls, code):
        return run_code(cls.port.port, "import mmdm\n" + code)

    @classmethod
    def printed(cls, answer, marker):
        for line in (answer.get("stdout") or "").splitlines():
            if line.startswith(marker + " "):
                return json.loads(line[len(marker) + 1:])
        raise AssertionError("the script printed no %s line: %s" % (marker, fold(json.dumps(answer))))

    @classmethod
    def answer_object(cls, code):
        answer = cls.run_script("import json\nprint('ANSWER', json.dumps(%s, sort_keys=True))" % code)
        if not ran(answer):
            raise AssertionError("the command did not run: %s" % fold(json.dumps(answer)))
        return cls.printed(answer, "ANSWER")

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
