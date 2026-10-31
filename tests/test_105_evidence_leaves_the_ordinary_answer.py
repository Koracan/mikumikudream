#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""削过（票 12）：删掉的是四处同一件事的重演（普通答案不带、具名请求带回）与一条反证。重新立：具名与普通两条臂不再由留下的一条对判。"""
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import ground_truth                                   # noqa: E402
from door_support import door_script                  # noqa: E402
from control_port_support import run_code             # noqa: E402
from test_92_control_port import Port                 # noqa: E402

import tmp_root                                       # noqa: E402

TMP = tmp_root.tmp_dir("t105-evidence-leaves")

ENCODE_PHASE = "motion_encode"

EVIDENCE_COMMAND = "evidence"
DIGEST_CELL = "edit_digest"
BYTES_CELL = "product_bytes"
SHA_CELL = "product_sha256"
EVIDENCE_CELLS = (BYTES_CELL, SHA_CELL)
DIGEST_COMMAND = "digest"
DIGEST_SCOPE = "edit_data"
HEX64 = r"^[0-9a-f]{64}$"

WARM_FRAME = 5
WARMED_BONE = 0


def setUpModule():
    os.makedirs(TMP, exist_ok=True)


def fold(text, limit=1200):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


class TheEvidenceLeavesTheOrdinaryAnswerTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.model = ground_truth.require_miku()
        cls.motion = ground_truth.require_lamb()
        cls.port = Port(label="t105-evidence")
        if cls.port.port is None:
            raise AssertionError("the window opened no control port at all: %s"
                                 % fold("\n".join(cls.port.lines)))
        opened = cls.run_script(door_script(cls.model, cls.motion))
        if opened.get("status") != "ok":
            raise AssertionError("the door did not run: %s" % fold(json.dumps(opened)))
        cls.run_script("mmdm.invoke_operator('select_bone', index=%d)['data']" % WARMED_BONE)
        cls.run_script("mmdm.invoke_operator('set_frame', frame=%d)['data']" % WARM_FRAME)

        cls.named_answer = cls.answer_object("mmdm.invoke_operator('%s')['data']" % EVIDENCE_COMMAND)

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "port", None) is not None:
            cls.port.close()

    @classmethod
    def run_script(cls, code):
        return run_code(cls.port.port, "import mmdm\n" + code)

    @classmethod
    def answer_object(cls, code):
        answer = cls.run_script("result['answer'] = %s" % code)
        seen = answer.get("result") or {}
        if answer.get("status") != "ok" or "answer" not in seen:
            raise AssertionError("the command did not run: %s" % fold(json.dumps(answer)))
        return seen["answer"]

    def test_the_named_request_answers_with_the_product_and_not_with_the_digest(self):
        reading = self.named_answer
        print("[T105] the evidence request answered: %s"
              % json.dumps({name: reading.get(name) for name in EVIDENCE_CELLS}, sort_keys=True))
        self.assertRegex(str(reading.get(SHA_CELL)), HEX64,
                         "the named request product sha256 is not a sha256: %r" % (reading.get(SHA_CELL),))
        self.assertGreater(int(reading.get(BYTES_CELL) or 0), 0,
                           "the named request reports a product of zero bytes: %r" % (reading,))
        self.assertNotIn(DIGEST_CELL, reading,
                         "the evidence request handed out the edit-data digest: that 64-bit value belongs"
                         " to the request that names it (%s)" % DIGEST_COMMAND)


if __name__ == "__main__":
    unittest.main(verbosity=2)
