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
from windowless_host_support import PortOnAHostWithNoWindow   # noqa: E402

PHASES_OP = "phases"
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


def witness_problems(label, witness, wanted_changed):
    problems = []
    before = str(witness.get("before") or "")
    after = str(witness.get("after") or "")
    undo_after = int(witness.get("undo") or 0)
    undo_before = int(witness.get("undo_before") or 0)
    if not HEX64.match(before) or not HEX64.match(after):
        problems.append("%s: the two digests this criterion named itself are not two sha256 values"
                        " (%r / %r): without them there is nothing to hold the ledger the product"
                        " keeps against" % (label, witness.get("before"), witness.get("after")))
        return problems
    changed = (before != after)
    recorded = (undo_after > undo_before)
    if changed and not recorded:
        problems.append("%s: the value CHANGED between the two digests this criterion named (%s -> %s),"
                        " yet the product recorded no edit (its own undo ledger stayed at %d): the value"
                        " changed and the product says it wrote nothing"
                        % (label, before[:16], after[:16], undo_after))
    if recorded and not changed:
        problems.append("%s: the product recorded an edit (undo depth %d -> %d), yet the value did not"
                        " change between the two digests this criterion named (both %s): someone says it"
                        " wrote and the value is the same" % (label, undo_before, undo_after, before[:16]))
    if changed != wanted_changed:
        problems.append("%s: this shape is supposed to be %s, and the two named digests say the value %s"
                        " (%s -> %s)"
                        % (label, "a real edit" if wanted_changed else "a no-op",
                           "changed" if changed else "did not change", before[:16], after[:16]))
    return problems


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

        for label, code in (("open_model", "mmdm.invoke_operator('open_model', path=%r)['data']" % cls.model),
                            ("open_motion", "mmdm.invoke_operator('open_motion', path=%r)['data']" % cls.motion)):
            answer = cls.run_command(code)
            if not answer.get("ok"):
                raise AssertionError("%s did not run: %s" % (label, fold(json.dumps(answer))))
        cls.run_command("mmdm.invoke_operator('select_bone', index=%d)['data']" % WARMED_BONE)
        answer = cls.run_command("mmdm.invoke_operator('set_frame', frame=%d)['data']" % WARM_FRAME)
        if not answer.get("ok"):
            raise AssertionError("the warm-up scrub did not run: %s" % fold(json.dumps(answer)))
        cls.undo_depth_before_any_edit = int((answer.get("state") or {}).get("undo_depth") or 0)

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
    def ask(cls, request):
        return cls.port.ask_json(request)

    @classmethod
    def run_command(cls, code):
        return cls.ask({"op": "run_script", "script": "import mmdm\n" + code})

    @classmethod
    def phases(cls):
        block = cls.ask({"op": PHASES_OP})
        answer = block.get(PHASES_OP)
        return answer if isinstance(answer, dict) else {}

    @classmethod
    def bracket(cls, label, code, wanted):
        before_answer = cls.ask({"op": PHASES_OP})
        before = before_answer.get(PHASES_OP) or {}
        answer = cls.run_command(code)
        after_answer = cls.ask({"op": PHASES_OP})
        after = after_answer.get(PHASES_OP) or {}
        delta = delta_of(before, after)
        record = {
            "label": label,
            "code": code,
            "answer": answer,
            "delta": delta,
            "wanted": wanted,
            "duration_ms": answer.get("duration_ms"),
            "digest_calls": calls_of(delta, DIGEST_PHASE),
            "undo_depth_before": int((before_answer.get("state") or {}).get("undo_depth") or 0),
            "undo_depth_after": int((answer.get("state") or {}).get("undo_depth") or 0),
        }
        print("[T104] bracket %s: %s" % (label, code.replace("\n", " | ")))
        print("[T104]   duration_ms=%r queue.waited_ms=%r ok=%r refused=%r"
              % (answer.get("duration_ms"), (answer.get("queue") or {}).get("waited_ms"),
                 answer.get("ok"), answer.get("refused")))
        for phase in (DIGEST_PHASE, ENCODE_PHASE, REPLAY_PHASE):
            reading = delta.get(phase) or {}
            print("[T104]   %-24s calls=%-4s ms=%s"
                  % (phase, reading.get(CALLS_KEY), reading.get(MS_KEY)))
        print("[T104]   undo_depth %d -> %d state.frame=%r"
              % (record["undo_depth_before"], record["undo_depth_after"],
                 (answer.get("state") or {}).get("frame")))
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
        for line in (answer.get("text") or "").splitlines():
            if line.startswith(marker):
                return json.loads(line[len(marker):])
        raise AssertionError("the script printed no %s line: %s" % (marker, fold(json.dumps(answer))))


    def test_a_command_that_changed_nothing_computes_no_digest(self):
        bracket = self.brackets["no change"]
        print("[T104] the premise: %s, %s cpu(s), a host with no window"
              % (platform.platform(), os.cpu_count()))
        problems = edit_digest_count_problems(bracket["label"], bracket["wanted"], bracket["delta"])
        self.assertEqual(problems, [], " | ".join(problems))

    def test_a_real_edit_computes_no_digest_either(self):
        bracket = self.brackets["one edit"]
        problems = edit_digest_count_problems(bracket["label"], bracket["wanted"], bracket["delta"])
        self.assertEqual(problems, [], " | ".join(problems))
        self.assertEqual(calls_of(bracket["delta"], ENCODE_PHASE) or 0, 0,
                         "an ordinary edit command encoded the write-back product: that product is"
                         " supposed to be produced only when a request names it: %s"
                         % json.dumps(bracket["delta"]))
        self.assertGreaterEqual(calls_of(bracket["delta"], REPLAY_PHASE) or 0, 1,
                                "this bracket did not replay the world after the edit, so the edit was"
                                " not visible: %s" % json.dumps(bracket["delta"]))
        self.assertGreater(bracket["undo_depth_after"], bracket["undo_depth_before"],
                           "this edit produced no undo step at all (depth %d -> %d), so it changed"
                           " nothing and the zero above would mean nothing: %s"
                           % (bracket["undo_depth_before"], bracket["undo_depth_after"],
                              fold(json.dumps(bracket["answer"]))))

    def test_the_witness_of_a_real_edit_is_named_by_this_criterion(self):
        label = "one edit"
        bracket = self.witness_brackets[label]
        problems = edit_digest_count_problems(bracket["label"], DIGESTS_PER_NAMED_PAIR, bracket["delta"])
        self.assertEqual(problems, [], " | ".join(problems))
        witness = self.witness[label]
        problems = witness_problems(label, witness, True)
        self.assertEqual(problems, [], " | ".join(problems))

    def test_writing_the_same_value_again_is_a_no_op_on_both_sides(self):
        label = "the same value again"
        bracket = self.brackets[label]
        problems = edit_digest_count_problems(bracket["label"], bracket["wanted"], bracket["delta"])
        self.assertEqual(problems, [], " | ".join(problems))
        self.assertEqual(calls_of(bracket["delta"], ENCODE_PHASE) or 0, 0,
                         "writing the same value again produced a product: the edit data changed, so"
                         " this was a real edit and not the no-change case this bracket is about: %s"
                         % json.dumps(bracket["delta"]))
        self.assertEqual(bracket["undo_depth_after"], bracket["undo_depth_before"],
                         "writing the same value again produced an undo step (depth %d -> %d): the edit"
                         " data changed: %s" % (bracket["undo_depth_before"],
                                                bracket["undo_depth_after"],
                                                fold(json.dumps(bracket["answer"]))))
        witness = self.witness[label]
        problems = witness_problems(label, witness, False)
        self.assertEqual(problems, [], " | ".join(problems))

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

    def test_the_witness_criteria_go_red_when_the_two_sides_disagree(self):
        for label, wanted in (("one edit", True), ("the same value again", False)):
            control = witness_problems(label, self.witness[label], wanted)
            self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        real = dict(self.witness["one edit"])
        told_it_wrote = {"before": real["after"], "after": real["after"],
                         "undo_before": real["undo_before"], "undo": int(real["undo"]) + 1}
        problems = witness_problems("one edit", told_it_wrote, True)
        self.assertTrue(problems, "a reading where the product says it wrote and the value did not"
                                  " change is still judged as fine => this criterion spins on nothing")
        self.assertIn("one edit", " | ".join(problems))
        recorded_nothing = {"before": real["before"], "after": "0" * 64,
                            "undo_before": real["undo_before"], "undo": real["undo_before"]}
        problems = witness_problems("one edit", recorded_nothing, True)
        self.assertTrue(problems, "a reading where the value changed and the product recorded no edit"
                                  " is still judged as fine => this criterion spins on nothing")
        self.assertIn("one edit", " | ".join(problems))
        problems = witness_problems("one edit", {"before": "", "after": ""}, True)
        self.assertTrue(problems, "a reading with no named digests at all is still judged as fine")
        self.assertIn("one edit", " | ".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
