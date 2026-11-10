#!/usr/bin/env python3
# -*- coding: utf-8 -*-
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
from control_port_support import run_code             # noqa: E402
from door_support import door_script                  # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow   # noqa: E402

STATE_READ = "\nresult = mmdm.invoke_operator('state')['data']\n"
PHASES_READ = "import mmdm\nresult = mmdm.invoke_operator('phases')['data']\n"
DIGEST_PHASE = "edit_digest"
ENCODE_PHASE = "motion_encode"
REPLAY_PHASE = "evaluation_replay"
CALLS_KEY = "calls"
MS_KEY = "ms"

DIGESTS_PER_DEFAULT_PATH = 0
DIGESTS_PER_NAMED_PAIR = 2

WITNESS_MARK = "WITNESS "
WITNESS_SCRIPT = """import json
import mmdm
before = mmdm.invoke_operator('digest', scope=%(scope)r, frame='None', start_frame='None', preview='None')['data']['digest_value']
edit = mmdm.invoke_operator('edit_pose', component=%(component)r, value=%(value)r)['data']
after = mmdm.invoke_operator('digest', scope=%(scope)r, frame='None', start_frame='None', preview='None')['data']['digest_value']
print(%(mark)r + json.dumps({'before': before, 'after': after, 'undo': edit['undo_depth']},
                            sort_keys=True))
"""
EDIT_SCOPE = "edit_data"
HEX64 = re.compile(r"^[0-9a-f]{64}$")

WARM_FRAME = 5
WARMED_BONE = 0
READ_BRACKET_BONE = 1
EDIT_COMPONENT = "py"
EDIT_VALUE = 12.3456789
EDIT_VALUE_AGAIN = 12.3457789


def ran(answer):
    return answer.get("status") == "ok"


def state_of(answer):
    block = answer.get("result")
    return block if isinstance(block, dict) else {}


def fold(text, limit=1200):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def reading_of(block, phase):
    if not isinstance(block, dict):
        return None
    reading = block.get(phase)
    return reading if isinstance(reading, dict) else None


def calls_of(block, phase):
    reading = reading_of(block, phase)
    if reading is None:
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
            MS_KEY: round(float(now.get(MS_KEY) or 0.0) - float(was.get(MS_KEY) or 0.0), 6),
        }
    return delta


def edit_digest_count_problems(label, wanted, delta):
    calls = calls_of(delta, DIGEST_PHASE)
    if calls is None:
        return ["%s: this bracket carries no call count for the edit-data digest (the reading for %s is %r)"
                % (label, DIGEST_PHASE, delta.get(DIGEST_PHASE))]
    if calls != wanted:
        return ["%s: the edit-data digest was computed %d time(s) inside this bracket; this bracket is"
                " supposed to see exactly %d (%s). More means a command computed a digest nobody asked"
                " it for (a digest is computed on request only - never as a side effect of another"
                " command); fewer means the requests that named it did not compute it at all"
                % (label, calls, wanted, json.dumps(delta.get(DIGEST_PHASE)))]
    return []


class OneEditDigestsTheSameDataOnceTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.model = ground_truth.require_miku()
        cls.motion = ground_truth.require_lamb()
        cls.port = PortOnAHostWithNoWindow(label="t104-digest-once")
        if cls.port.port is None:
            raise AssertionError("the host opened no control port at all: %s"
                                 % fold(" | ".join(cls.port.lines)))
        cls.brackets = {}
        cls.witness = {}
        cls.witness_brackets = {}

        answer = cls.run_command(door_script(cls.model, cls.motion))
        if not ran(answer):
            raise AssertionError("the door did not open: %s" % fold(json.dumps(answer)))
        cls.run_command("mmdm.invoke_operator('select_bone', index=%d)['data']" % WARMED_BONE)
        answer = cls.run_command("mmdm.invoke_operator('set_frame', frame=%d)['data']" % WARM_FRAME)
        if not ran(answer):
            raise AssertionError("the warm-up scrub did not run: %s" % fold(json.dumps(answer)))
        cls.undo_depth_before_any_edit = int(state_of(answer).get("undo_depth") or 0)

        cls.brackets["no change"] = cls.bracket(
            "no change",
            "mmdm.invoke_operator('select_bone', index=%d)['data']\nmmdm.invoke_operator('set_frame', frame=%d)['data']" % (READ_BRACKET_BONE, WARM_FRAME),
            DIGESTS_PER_DEFAULT_PATH)
        cls.brackets["one edit"] = cls.bracket(
            "one edit",
            "mmdm.invoke_operator('edit_pose', component=%r, value=%r)['data']" % (EDIT_COMPONENT, EDIT_VALUE),
            DIGESTS_PER_DEFAULT_PATH)
        cls.witness["one edit"] = cls.named_witness("one edit", EDIT_VALUE_AGAIN)
        cls.brackets["the same value again"] = cls.bracket(
            "the same value again",
            "mmdm.invoke_operator('edit_pose', component=%r, value=%r)['data']" % (EDIT_COMPONENT, EDIT_VALUE_AGAIN),
            DIGESTS_PER_DEFAULT_PATH)
        cls.witness["the same value again"] = cls.named_witness("the same value again", EDIT_VALUE_AGAIN)

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "port", None) is not None:
            cls.port.close()


    @classmethod
    def run_command(cls, code):
        return run_code(cls.port.port, "import mmdm\n" + code + STATE_READ)

    @classmethod
    def state(cls):
        return state_of(run_code(cls.port.port, "import mmdm\n" + STATE_READ))

    @classmethod
    def phases(cls):
        block = run_code(cls.port.port, PHASES_READ).get("result")
        return block if isinstance(block, dict) else {}

    @classmethod
    def bracket(cls, label, code, wanted):
        before_state = cls.state()
        before = cls.phases()
        answer = cls.run_command(code)
        after = cls.phases()
        delta = delta_of(before, after)
        #   一次编辑的撤销格在它那一层作用域收尾时压上去（推检查点），于是深度要在接着的那一次里读：
        #   同一条脚本里读到的是还没压的那一份。
        after_state = cls.state()
        record = {
            "label": label,
            "code": code,
            "answer": answer,
            "delta": delta,
            "wanted": wanted,
            "digest_calls": calls_of(delta, DIGEST_PHASE),
            "undo_depth_before": int(before_state.get("undo_depth") or 0),
            "undo_depth_after": int(after_state.get("undo_depth") or 0),
        }
        print("[T104] bracket %s: %s" % (label, code.replace("\n", " | ")))
        print("[T104]   status=%r message=%r" % (answer.get("status"), answer.get("message")))
        for phase in (DIGEST_PHASE, ENCODE_PHASE, REPLAY_PHASE):
            reading = delta.get(phase) or {}
            print("[T104]   %-24s calls=%-4s ms=%s"
                  % (phase, reading.get(CALLS_KEY), reading.get(MS_KEY)))
        print("[T104]   undo_depth %d -> %d state.frame=%r"
              % (record["undo_depth_before"], record["undo_depth_after"], after_state.get("frame")))
        return record

    @classmethod
    def named_witness(cls, label, value):
        code = WITNESS_SCRIPT % {"scope": EDIT_SCOPE, "component": EDIT_COMPONENT, "value": value,
                                 "mark": WITNESS_MARK}
        record = cls.bracket(label + " (named twice)", code, DIGESTS_PER_NAMED_PAIR)
        cls.witness_brackets[label] = record
        witness = cls.printed(record["answer"], WITNESS_MARK)
        witness["undo_before"] = record["undo_depth_before"]
        print("[T104]   witness: before=%s after=%s undo_depth %d -> %d"
              % (str(witness.get("before"))[:16], str(witness.get("after"))[:16],
                 record["undo_depth_before"], int(witness.get("undo") or 0)))
        return witness

    @classmethod
    def printed(cls, answer, marker):
        for line in (answer.get("stdout") or "").splitlines():
            if line.startswith(marker):
                return json.loads(line[len(marker):])
        raise AssertionError("the script printed no %s line: %s" % (marker, fold(json.dumps(answer))))


    def test_a_real_edit_computes_no_digest_either(self):
        bracket = self.brackets["one edit"]
        problems = edit_digest_count_problems(bracket["label"], bracket["wanted"], bracket["delta"])
        self.assertEqual(problems, [], " | ".join(problems))
        self.assertEqual(calls_of(bracket["delta"], ENCODE_PHASE) or 0, 0,
                         "an ordinary edit command encoded the write-back product: that product is"
                         " supposed to be produced only when a request names it: %s"
                         % json.dumps(bracket["delta"]))
        #   编辑这一条命令自己一格世界都不重放：它写下的是一份值。画面由读者按键取（"取画面"那一条
        #   判据与 192 / 197 判的就是它），于是"编辑命令重放了世界"今天恰好是旧路的那一笔开销。
        self.assertEqual(calls_of(bracket["delta"], REPLAY_PHASE) or 0, 0,
                         "an ordinary edit command replayed the world %r time(s): an edit writes the value and"
                         " the frame it stands on is derived again by whoever reads it: %s"
                         % (calls_of(bracket["delta"], REPLAY_PHASE), json.dumps(bracket["delta"])))
        self.assertGreater(bracket["undo_depth_after"], bracket["undo_depth_before"],
                           "this edit produced no undo step at all (depth %d -> %d), so it changed"
                           " nothing and the zero above would mean nothing: %s"
                           % (bracket["undo_depth_before"], bracket["undo_depth_after"],
                              fold(json.dumps(bracket["answer"]))))

    def test_a_bracket_that_digested_anyway_turns_that_criterion_red(self):
        for label in ("no change", "one edit", "the same value again"):
            control = edit_digest_count_problems(self.brackets[label]["label"],
                                                 DIGESTS_PER_DEFAULT_PATH,
                                                 self.brackets[label]["delta"])
            self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)

        for label in ("no change", "one edit", "the same value again"):
            reading = {DIGEST_PHASE: {CALLS_KEY: 1, MS_KEY: 1.0}}
            problems = edit_digest_count_problems(label, DIGESTS_PER_DEFAULT_PATH, reading)
            self.assertTrue(problems, "%s: a bracket that digested the edit data once is still judged"
                                      " as fine => this criterion spins on nothing" % label)
            self.assertIn(label, " | ".join(problems),
                          "when it goes red it has to name the bracket it judged: %s" % problems)
            self.assertIn("exactly 0", " | ".join(problems),
                          "when it goes red it has to say how many it expected: %s" % problems)


if __name__ == "__main__":
    unittest.main(verbosity=2)
