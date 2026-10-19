#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import json
import os
import re
import shutil
import sys
import threading
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import tmp_root                                                        # noqa: E402
from control_port_support import EXPORT_HOLD_INJECTION, sha256_file     # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow            # noqa: E402

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
TMP = tmp_root.tmp_dir("t139-export-hold")

HELD = "held"
GO = "go"
PRODUCT = os.path.join(TMP, "held-baked.vmd")
# pid / port / duration_ms / queue 本来就随进程与连接变，整格不比
PER_PROCESS_CELLS = ("duration_ms", "pid", "port", "queue")
# 每次运行自己那份临时目录名出现在结论里，比之前归一掉它，别的字节照比
PER_RUN_SCRATCH = re.compile(r"mmdm-export-baked-vmd-[0-9a-f]{16}-run-\d+-\d+")
SCRATCH_MARK = "<this run's own temporary directory>"
SEAM = "$MMDM_EXPORT_HOLD (the first frame progress boundary of an export)"
PREMISE = "the premise was not met"


def fold(text, limit=400):
    return " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())[:limit]


def hold_root(label):
    path = os.path.join(TMP, label)
    shutil.rmtree(path, ignore_errors=True)
    os.makedirs(path)
    return path


def marked(root, name):
    return os.path.exists(os.path.join(root, name))


def mark(root, name):
    with open(os.path.join(root, name), "w", encoding="utf-8") as handle:
        handle.write(name)


def export_request(product):
    return {"op": "run_script",
            "script": ("import mmdm\n"
                       "mmdm.invoke_operator('open_model', path=%r)\n"
                       "mmdm.invoke_operator('open_motion', path=%r)\n"
                       "mmdm.invoke_operator('export_baked_vmd', path=%r)\n" % (MODEL, MOTION, product))}


def wait_for_a_judgeable_event(root, answer):
    while not marked(root, HELD):
        if "answer" in answer:
            return False
    return True


def one_export(port, root, product, stop_the_flight=False):
    for name in (HELD, GO):
        leftover = os.path.join(root, name)
        if os.path.exists(leftover):
            os.remove(leftover)
    answer = {}

    def ask():
        answer["answer"] = port.ask_json(export_request(product))

    worker = threading.Thread(target=ask, daemon=True)
    worker.start()
    seen = {"held_path": os.path.join(root, HELD)}
    seen["parked"] = wait_for_a_judgeable_event(root, answer)
    if seen["parked"]:
        status = port.ask_json({"op": "status"})
        seen["running_op"] = ((status.get("control") or {}).get("running") or {}).get("op")
        seen["answered_while_held"] = "answer" in answer
        if stop_the_flight:
            seen["kill"] = port.ask_json({"op": "kill"})
        else:
            mark(root, GO)
    worker.join()
    seen["answer"] = answer.get("answer")
    seen["product_bytes"] = os.path.getsize(product) if os.path.isfile(product) else 0
    seen["product_sha256"] = sha256_file(product) if os.path.isfile(product) else ""
    return seen




def held_open_problems(seen):
    problems = []
    if not seen.get("parked"):
        problems.append("%s: no %s appeared while that export was still unanswered, so %s opened no window "
                        "at all (nothing was ever in flight for this criterion to judge)"
                        % (PREMISE, seen.get("held_path"), SEAM))
        return problems
    if seen.get("answered_while_held"):
        problems.append("%s: the request answered while the seam was supposed to hold it ("
                        "%s opened nothing: the flight was already over)" % (PREMISE, SEAM))
    if seen.get("running_op") != "run_script":
        problems.append("%s: the port does not name that request as the one running (%r), so 'this thing is "
                        "really in flight right now' is not what was observed"
                        % (PREMISE, seen.get("running_op")))
    return problems


def comparable(cell_value):
    return PER_RUN_SCRATCH.sub(SCRATCH_MARK, json.dumps(cell_value, sort_keys=True))


def answer_problems(seamed, plain):
    problems = []
    left = seamed.get("answer") or {}
    right = plain.get("answer") or {}
    if not left or not right:
        problems.append("one of the two runs answered nothing (parked-and-released: %s; never parked: %s)"
                        % (fold(json.dumps(left)), fold(json.dumps(right))))
        return problems
    for cell in sorted(set(list(left) + list(right))):
        if cell in PER_PROCESS_CELLS:
            continue
        one = comparable(left.get(cell))
        two = comparable(right.get(cell))
        if one != two:
            problems.append("the answer cell %r is not the same in the two runs: parked-and-released %s vs "
                            "never parked %s" % (cell, fold(one), fold(two)))
    return problems




class TheFlightCanBeHeldOpenTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.ports = []
        try:
            cls.hold = hold_root("seam-on")
            cls.off = hold_root("seam-off")
            seamed = PortOnAHostWithNoWindow("seam-on", env={EXPORT_HOLD_INJECTION: cls.hold})
            cls.ports.append(seamed)
            plain = PortOnAHostWithNoWindow("seam-off")
            cls.ports.append(plain)
            cls.held = one_export(seamed, cls.hold, PRODUCT)
            cls.stopped = one_export(seamed, cls.hold, PRODUCT, stop_the_flight=True)
            cls.plain = one_export(plain, cls.off, PRODUCT)
            print("[T139] the seam parked the flight: %s (running=%r, answered while held=%r)"
                  % (cls.held["parked"], cls.held.get("running_op"), cls.held.get("answered_while_held")))
            print("[T139] the premise verdict, parked . . . : %r" % (held_open_problems(cls.held),))
            print("[T139] the premise verdict, held + kill  : %r" % (held_open_problems(cls.stopped),))
            print("[T139] the premise verdict, seam absent : %r" % (held_open_problems(cls.plain),))
            print("[T139] the product bytes: parked-and-released %s (%d bytes), never parked %s (%d bytes), "
                  "after the kill %s" % (cls.held["product_sha256"][:16], cls.held["product_bytes"],
                                         cls.plain["product_sha256"][:16], cls.plain["product_bytes"],
                                         cls.stopped["product_sha256"][:16]))
        except BaseException:
            cls.tearDownClass()
            raise

    @classmethod
    def tearDownClass(cls):
        for port in cls.ports:
            port.close()


    def test_the_flight_was_really_held_open_and_only_the_criterion_let_it_go(self):
        problems = held_open_problems(self.held)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(self.held["answer"].get("exit_code"), 0,
                         "the export that was parked and then released did not finish cleanly: %s"
                         % fold(json.dumps(self.held["answer"].get("traceback")
                                           or self.held["answer"].get("text") or "")))
        self.assertGreater(self.held["product_bytes"], 0,
                           "the parked-and-released export installed nothing: %s" % PRODUCT)


    def test_the_seam_changes_no_answer_and_no_product_byte(self):
        problems = answer_problems(self.held, self.plain)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertGreater(len(self.held["product_sha256"]), 0,
                           "neither run installed a product, so 'the same product byte for byte' judges nothing")
        self.assertEqual(self.held["product_sha256"], self.plain["product_sha256"],
                         "the two runs wrote two different batches of bytes (%s vs %s): the seam changed a "
                         "product byte" % (self.held["product_sha256"], self.plain["product_sha256"]))
        self.assertEqual(self.held["product_bytes"], self.plain["product_bytes"], "two different product sizes")

    def test_the_answer_comparison_has_teeth(self):
        broken = dict(self.held)
        answer = dict(broken["answer"])
        answer["exit_code"] = 7
        broken["answer"] = answer
        problems = answer_problems(broken, self.plain)
        self.assertTrue(any("exit_code" in line for line in problems),
                        "changing a cell of the answer leaves the comparison green: it compares nothing: %s"
                        % "\n".join(problems))
        torn = dict(self.held)
        answer = dict(torn["answer"])
        log = list(answer["log"])
        log[-1] = log[-1] + " "
        answer["log"] = log
        torn["answer"] = answer
        problems = answer_problems(torn, self.plain)
        self.assertTrue(any("'log'" in line for line in problems),
                        "one byte changed inside the export's own conclusion line is not caught: %s"
                        % "\n".join(problems))

    def test_without_the_seam_the_window_is_never_opened(self):
        self.assertFalse(marked(self.off, HELD),
                         "the seam reported itself although %s was not set: unset must be byte-for-byte the "
                         "product that was there before" % EXPORT_HOLD_INJECTION)
        self.assertEqual(self.plain["answer"].get("exit_code"), 0,
                         "the run without the seam did not finish: %s"
                         % fold(json.dumps(self.plain["answer"].get("traceback")
                                           or self.plain["answer"].get("text") or "")))
        self.assertGreater(self.plain["product_bytes"], 0, "the run without the seam installed nothing")


    def test_a_parked_export_is_still_stopped_by_the_products_own_cancel(self):
        problems = held_open_problems(self.stopped)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertIn("kill", self.stopped, "the kill was never sent (this arm judges nothing)")
        blob = "%s\n%s\n%s" % (self.stopped["answer"].get("text") or "",
                               self.stopped["answer"].get("traceback") or "",
                               self.stopped["answer"].get("refusal") or "")
        self.assertTrue(blob.strip(),
                        "the parked request answered with nothing, so whether it was stopped cannot be told "
                        "apart from whether it hung")
        self.assertTrue("CANCELLED" in blob.upper() or "KEYBOARDINTERRUPT" in blob.upper(),
                        "the stopped export does not say it was stopped: %s" % fold(blob))
        self.assertNotEqual(self.stopped["answer"].get("exit_code"), 0,
                            "the stopped export was judged as having run fine: %s" % fold(blob))
        self.assertEqual(self.stopped["product_sha256"], self.held["product_sha256"],
                         "the cancelled run touched the product that was already there (it was %s, it is now "
                         "%s)" % (self.held["product_sha256"], self.stopped["product_sha256"]))


    def test_the_same_judgement_names_the_premise_when_the_seam_is_absent(self):
        problems = held_open_problems(self.plain)
        self.assertTrue(problems,
                        "the judgement is green on a run where the flight was never parked: it judges nothing")
        for line in problems:
            self.assertIn(PREMISE, line, "this red does not name the premise: %s" % line)
        self.assertEqual(self.plain["answer"].get("exit_code"), 0)
        self.assertGreater(self.plain["product_bytes"], 0)

    def test_the_judgement_has_teeth(self):
        broken = dict(self.held)
        broken["parked"] = False
        problems = held_open_problems(broken)
        self.assertTrue(problems, "flipping 'it was parked' leaves the judgement green: it has no teeth")
        self.assertTrue(all(PREMISE in line for line in problems),
                        "that red does not name the premise: %s" % "\n".join(problems))
        self.assertEqual(held_open_problems(self.held), [])


if __name__ == "__main__":
    unittest.main()
