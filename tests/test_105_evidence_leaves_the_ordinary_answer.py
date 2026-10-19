#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
import json
import os
import platform
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import ground_truth                                   # noqa: E402
from test_92_control_port import Port, run_cli, sha256_file   # noqa: E402

import tmp_root                                       # noqa: E402

TMP = tmp_root.tmp_dir("t105-evidence-leaves")

PHASES_OP = "phases"
ENCODE_PHASE = "motion_encode"
CALLS_KEY = "calls"
MS_KEY = "ms"

EVIDENCE_COMMAND = "evidence"
DIGEST_CELL = "edit_digest"
BYTES_CELL = "product_bytes"
SHA_CELL = "product_sha256"
EVIDENCE_CELLS = (BYTES_CELL, SHA_CELL)
DIGEST_COMMAND = "digest"
DIGEST_VALUE_CELL = "digest_value"
DIGEST_SCOPE = "edit_data"
HEX64 = r"^[0-9a-f]{64}$"

WARM_FRAME = 5
WARMED_BONE = 0
EDIT_COMPONENT = "py"
EDIT_VALUE = 12.3456789

SHIPPED_SOURCE = os.path.join(ROOT, "assets", "fixtures", "shrinkable-tail.vmd")
PRODUCT_BONE = "\u30bb\u30f3\u30bf\u30fc"
PRODUCT_FRAME = 7
PRODUCT_TRANSLATION = "1,2,3"
PRODUCT_ROTATION = "0,0,0,1"
SET_OPERATOR = "motion_set_key"


def setUpModule():
    os.makedirs(TMP, exist_ok=True)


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


def carried_evidence_problems(label, cells):
    carried = sorted(name for name in EVIDENCE_CELLS if name in set(cells))
    if not carried:
        return []
    return ["%s carries %s: the evidence about the write-back product (the delivered bytes and their sha)"
            " is supposed to be **absent** from an ordinary answer and produced only when a request names it"
            % (label, ", ".join(carried))]


def carried_digest_problems(label, cells):
    if DIGEST_CELL not in set(cells):
        return []
    return ["%s carries %s: the edit data content digest belongs to the request that names it (the %s"
            " command); the evidence request is about the product the motion encodes to"
            % (label, DIGEST_CELL, DIGEST_COMMAND)]


def named_answer_problems(ordinary, named):
    problems = []
    missing = sorted(set(ordinary) - set(named))
    if missing:
        problems.append("the answer to the named request is missing cells an ordinary answer carries: %s"
                        % ", ".join(missing))
    extra = sorted(set(named) - set(ordinary))
    if extra != sorted(EVIDENCE_CELLS):
        problems.append("the answer to the named request differs from an ordinary answer by %s; naming the"
                        " evidence is supposed to add exactly %s"
                        % (", ".join(extra) or "(nothing)", ", ".join(sorted(EVIDENCE_CELLS))))
    return problems


def encode_count_problems(label, wanted, delta):
    calls = calls_of(delta, ENCODE_PHASE)
    if calls is None:
        return ["%s: this bracket carries no call count for the whole-motion encode (the reading for %s is"
                " %r)" % (label, ENCODE_PHASE, delta.get(ENCODE_PHASE))]
    if calls != wanted:
        return ["%s: the whole-motion encode ran %d time(s) inside this bracket; this bracket is supposed to"
                " run it exactly %d (%s). More means the product is still being encoded for a command that"
                " nobody asked; fewer means the request that named the evidence did not produce it"
                % (label, calls, wanted, json.dumps(delta.get(ENCODE_PHASE)))]
    return []


class TheEvidenceLeavesTheOrdinaryAnswerTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.model = ground_truth.require_miku()
        cls.motion = ground_truth.require_lamb()
        cls.port = Port(label="t105-evidence")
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

        cls.ordinary_answer = cls.answer_object("mmdm.invoke_operator('set_frame', frame=%d)['data']" % WARM_FRAME)
        cls.ordinary_keys = sorted(cls.ordinary_answer.keys())
        cls.named_answer = cls.answer_object("mmdm.invoke_operator('%s')['data']" % EVIDENCE_COMMAND)
        cls.named_keys = sorted(cls.named_answer.keys())
        cls.digest_answer = cls.answer_object(
            "mmdm.invoke_operator('%s', scope=%r, frame='None', start_frame='None', preview='None')['data']"
            % (DIGEST_COMMAND, DIGEST_SCOPE))
        cls.digest_keys = sorted(cls.digest_answer.keys())
        cls.after_the_naming = cls.answer_cells("mmdm.invoke_operator('set_frame', frame=%d)['data']" % WARM_FRAME)
        cls.envelope_cells = sorted((cls.ask({"op": "run_script",
                                              "script": "import mmdm\nmmdm.invoke_operator('set_frame', frame=%d)['data']"
                                                        % WARM_FRAME}).get("state") or {}).keys())

        cls.brackets = {}
        cls.brackets["one edit"] = cls.bracket(
            "one edit", "mmdm.invoke_operator('edit_pose', component=%r, value=%r)['data']" % (EDIT_COMPONENT, EDIT_VALUE))
        cls.brackets["the evidence named"] = cls.bracket(
            "the evidence named",
            "import json\nprint(json.dumps(mmdm.invoke_operator('%s')['data']))" % EVIDENCE_COMMAND)

        cls.product_edit = {"bone": PRODUCT_BONE, "frame": str(PRODUCT_FRAME),
                            "translation": PRODUCT_TRANSLATION, "rotation": PRODUCT_ROTATION}
        answer = cls.run_script("mmdm.invoke_operator('open_motion', path=%r)['data']" % SHIPPED_SOURCE)
        if not answer.get("ok"):
            raise AssertionError("the reproducible fixture did not load: %s" % fold(json.dumps(answer)))
        cls.invoke = cls.ask({"op": "run_operator", "operator": SET_OPERATOR, "context": "invoke",
                              "params": cls.product_edit})
        cls.product_named = cls.answer_object("mmdm.invoke_operator('%s')['data']" % EVIDENCE_COMMAND)
        cls.cli_product = os.path.join(TMP, "cli-product.vmd")
        if os.path.isfile(cls.cli_product):
            os.remove(cls.cli_product)
        argv = ["--model", cls.model, "--motion", SHIPPED_SOURCE, "--output", cls.cli_product]
        for name, value in sorted(cls.product_edit.items()):
            argv += ["--" + name, value]
        cls.cli = run_cli(SET_OPERATOR, *argv)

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
        before_answer = cls.ask({"op": PHASES_OP})
        before = before_answer.get(PHASES_OP) or {}
        answer = cls.run_script(code)
        after = cls.ask({"op": PHASES_OP}).get(PHASES_OP) or {}
        delta = delta_of(before, after)
        record = {"label": label, "code": code, "answer": answer, "delta": delta,
                  "duration_ms": answer.get("duration_ms"),
                  "encode_calls": calls_of(delta, ENCODE_PHASE),
                  "undo_depth_before": int((before_answer.get("state") or {}).get("undo_depth") or 0),
                  "undo_depth_after": int((answer.get("state") or {}).get("undo_depth") or 0)}
        print("[T105] bracket %s: %s" % (label, code))
        print("[T105]   duration_ms=%r queue.waited_ms=%r ok=%r refused=%r"
              % (answer.get("duration_ms"), (answer.get("queue") or {}).get("waited_ms"),
                 answer.get("ok"), answer.get("refused")))
        for phase in sorted(delta):
            reading = delta.get(phase) or {}
            print("[T105]   %-24s calls=%-4s ms=%s"
                  % (phase, reading.get(CALLS_KEY), reading.get(MS_KEY)))
        print("[T105]   motion_encode calls in this bracket = %r; undo_depth %d -> %d"
              % (record["encode_calls"], record["undo_depth_before"], record["undo_depth_after"]))
        return record


    def test_an_ordinary_answer_carries_neither_the_digest_nor_the_product(self):
        print("[T105] the premise: %s, %s cpu(s), offscreen window"
              % (platform.platform(), os.cpu_count()))
        print("[T105] an ordinary answer's cells: %s" % json.dumps(self.ordinary_keys))
        print("[T105] the evidence request cells: %s" % json.dumps(self.named_keys))
        print("[T105] the digest request cells:   %s" % json.dumps(self.digest_keys))
        problems = carried_evidence_problems("an ordinary operator answer", self.ordinary_keys)
        problems += carried_evidence_problems("the port answer state block", self.envelope_cells)
        problems += carried_digest_problems("an ordinary operator answer", self.ordinary_keys)
        problems += carried_digest_problems("the evidence request answer", self.named_keys)
        self.assertEqual(problems, [], "\n".join(problems))
        problems = named_answer_problems(self.ordinary_keys, self.named_keys)
        self.assertEqual(problems, [], "\n".join(problems))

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

    def test_the_digest_comes_from_the_request_that_names_it(self):
        value = str(self.digest_answer.get(DIGEST_VALUE_CELL) or "")
        print("[T105] the digest request answered scope=%r value=%s"
              % (self.digest_answer.get("digest_scope"), value))
        self.assertEqual(self.digest_answer.get("digest_scope"), DIGEST_SCOPE,
                         "the digest request answered for another scope: %r" % (self.digest_answer,))
        self.assertRegex(value, HEX64,
                         "the digest request value is not a sha256: %r" % (value,))
        self.assertNotIn(DIGEST_VALUE_CELL, self.named_keys,
                         "the evidence request carries the digest value cell, so the two requests are not"
                         " two requests after all")

    def test_the_named_request_returns_the_product_the_operator_path_produces(self):
        self.assertEqual(self.invoke.get("exit_code"), 0,
                         "the session-side edit did not run: %s"
                         % fold(self.invoke.get("refusal") or self.invoke.get("text")))
        self.assertEqual(self.cli.returncode, 0,
                         "the command-line side did not run: %s" % fold(self.cli.stdout + self.cli.stderr))
        self.assertTrue(os.path.isfile(self.cli_product),
                        "the command-line side wrote no product: %s" % fold(self.cli.stdout))
        on_disk = sha256_file(self.cli_product)
        named = str(self.product_named.get(SHA_CELL))
        named_bytes = int(self.product_named.get(BYTES_CELL) or 0)
        print("[T105] the named request: %s bytes sha256=%s" % (named_bytes, named))
        print("[T105] the operator path:   %d bytes sha256=%s (%s)"
              % (os.path.getsize(self.cli_product), on_disk, self.cli_product))
        self.assertEqual(named, on_disk,
                         "the product the named request reports is not the bytes the operator path produces:"
                         " %s vs %s" % (named, on_disk))
        self.assertEqual(named_bytes, os.path.getsize(self.cli_product),
                         "the two sides disagree about how many bytes the product is")

    def test_an_ordinary_edit_encodes_no_product(self):
        bracket = self.brackets["one edit"]
        problems = encode_count_problems(bracket["label"], 0, bracket["delta"])
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T105] the edit bracket moved the undo depth %d -> %d"
              % (bracket["undo_depth_before"], bracket["undo_depth_after"]))
        self.assertGreater(bracket["undo_depth_after"], bracket["undo_depth_before"],
                           "the edit in this bracket produced no undo step at all, so the zero above means"
                           " nothing: %s" % fold(json.dumps(bracket["answer"])))

    def test_naming_the_evidence_encodes_the_product(self):
        bracket = self.brackets["the evidence named"]
        calls = bracket["encode_calls"]
        print("[T105] the evidence bracket ran the whole-motion encode %r time(s)" % (calls,))
        self.assertTrue((calls or 0) > 0,
                        "naming the evidence did not produce the product (the whole-motion encode ran %r"
                        " time(s)): %s" % (calls, json.dumps(bracket["delta"])))

    def test_the_evidence_is_absent_after_it_was_not_asked_for(self):
        print("[T105] the ordinary answer asked after the naming: %s" % json.dumps(self.after_the_naming))
        problems = carried_evidence_problems("the ordinary answer asked after the evidence was named",
                                             self.after_the_naming)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_putting_the_evidence_back_into_every_answer_turns_that_criterion_red(self):
        control = carried_evidence_problems("an ordinary operator answer", self.ordinary_keys)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        control = carried_evidence_problems("the ordinary answer asked after the evidence was named",
                                            self.after_the_naming)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)

        every_answer = set(self.ordinary_keys) | set(EVIDENCE_CELLS)
        problems = carried_evidence_problems("an ordinary operator answer", every_answer)
        self.assertTrue(problems, "an answer that carries the product is still judged as fine =>"
                                  " this criterion spins on nothing")
        for name in EVIDENCE_CELLS:
            self.assertIn(name, "\n".join(problems),
                          "when it goes red it has to name the cell it judged: %s" % problems)
        with_the_digest = set(self.named_keys) | {DIGEST_CELL}
        problems = carried_digest_problems("the evidence request answer", with_the_digest)
        self.assertTrue(problems, "an evidence answer that carries the edit-data digest is still judged as"
                                  " fine => this criterion spins on nothing")
        self.assertIn(DIGEST_CELL, "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
