#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""导出的飞行真的被按住、再由判据放开：缝不改一个答案字节与产物字节，没开缝时什么都没变，而被 kill 的
那次导出不动既有产物。"""
import json
import os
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
from control_port_support import (                                    # noqa: E402
    EXPORT_HOLD_INJECTION, SCRIPT_ANSWER_FIELDS, kill_the_wire, run_code, sha256_file)
from door_support import door_script                                   # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow            # noqa: E402

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
TMP = tmp_root.tmp_dir("t139-export-hold")

HELD = "held"
GO = "go"
PRODUCT = os.path.join(TMP, "held-baked.vmd")
SEAM = "$MMDM_EXPORT_HOLD (the first frame progress boundary of an export)"
PREMISE = "the premise was not met"
WAIT_FOR_THE_SEAM = 2000000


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
    return ("import mmdm\n"
            + door_script(MODEL, MOTION)
            + "mmdm.invoke_operator('export_baked_vmd', path=%r)\n" % product)


def wait_for_the_seam(root, answer, attempts=WAIT_FOR_THE_SEAM):
    for _ in range(attempts):
        if marked(root, HELD):
            return True
        if "answer" in answer:
            return False
    return marked(root, HELD)


def one_export(port, root, product, stop_the_flight=False):
    for name in (HELD, GO):
        leftover = os.path.join(root, name)
        if os.path.exists(leftover):
            os.remove(leftover)
    answer = {}

    def ask():
        answer["answer"] = run_code(port.port, export_request(product))

    worker = threading.Thread(target=ask, daemon=True)
    worker.start()
    seen = {"held_path": os.path.join(root, HELD), "answered_while_held": False}
    seen["parked"] = wait_for_the_seam(root, answer)
    seen["answered_while_held"] = "answer" in answer
    if seen["parked"]:
        if stop_the_flight:
            seen["kill"] = kill_the_wire(port.port)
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
    return problems


def answer_problems(seamed, plain):
    problems = []
    left = seamed.get("answer") or {}
    right = plain.get("answer") or {}
    if not left or not right:
        problems.append("one of the two runs answered nothing (parked-and-released: %s; never parked: %s)"
                        % (fold(json.dumps(left)), fold(json.dumps(right))))
        return problems
    for cell in sorted(set(left) | set(right)):
        if left.get(cell) != right.get(cell):
            problems.append("the answer cell %r is not the same in the two runs: parked-and-released %s vs "
                            "never parked %s" % (cell, fold(json.dumps(left.get(cell))),
                                                fold(json.dumps(right.get(cell)))))
    return problems


def five_cells_problems(answer, what):
    problems = []
    if not isinstance(answer, dict):
        return ["%s: the answer is not one JSON object: %r" % (what, answer)]
    missing = [name for name in SCRIPT_ANSWER_FIELDS if name not in answer]
    if missing:
        problems.append("%s: the five cells are not all there (missing %s): %r"
                        % (what, missing, sorted(answer)))
    extra = sorted(name for name in answer if name not in SCRIPT_ANSWER_FIELDS)
    if extra:
        problems.append("%s: it carries cells this shape does not have: %s" % (what, extra))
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
            print("[T139] the seam parked the flight: %s (answered while held=%r)"
                  % (cls.held["parked"], cls.held.get("answered_while_held")))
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
        answer = self.held["answer"] or {}
        self.assertEqual(answer.get("status"), "ok",
                         "the export that was parked and then released did not finish cleanly: %s"
                         % fold(answer.get("message") or answer.get("stderr")))
        self.assertEqual(answer.get("message"), "",
                         "a run with nothing wrong carries a message: %r" % (answer.get("message"),))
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

    def test_without_the_seam_the_window_is_never_opened(self):
        self.assertFalse(marked(self.off, HELD),
                         "the seam reported itself although %s was not set: unset must be byte-for-byte the "
                         "product that was there before" % EXPORT_HOLD_INJECTION)
        answer = self.plain["answer"] or {}
        self.assertEqual(answer.get("status"), "ok",
                         "the run without the seam did not finish: %s"
                         % fold(answer.get("message") or answer.get("stderr")))
        self.assertGreater(self.plain["product_bytes"], 0, "the run without the seam installed nothing")

    def test_a_parked_export_is_still_stopped_by_the_products_own_cancel(self):
        problems = held_open_problems(self.stopped)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertIn("kill", self.stopped, "the kill was never sent (this arm judges nothing)")
        answer = self.stopped["answer"] or {}
        problems = five_cells_problems(answer, "a parked export a kill stopped")
        self.assertEqual(problems, [], "\n".join(problems))
        blob = "%s\n%s\n%s" % (answer.get("stdout") or "", answer.get("stderr") or "",
                                answer.get("message") or "")
        self.assertTrue(blob.strip(),
                        "the parked request answered with nothing, so whether it was stopped cannot be told "
                        "apart from whether it hung")
        self.assertTrue("CANCELLED" in blob.upper() or "KEYBOARDINTERRUPT" in blob.upper(),
                        "the stopped export does not say it was stopped: %s" % fold(blob))
        self.assertEqual(answer.get("status"), "error",
                         "the stopped export was judged as having run fine: %s" % fold(blob))
        self.assertEqual(self.stopped["product_sha256"], self.held["product_sha256"],
                         "the cancelled run touched the product that was already there (it was %s, it is now "
                         "%s)" % (self.held["product_sha256"], self.stopped["product_sha256"]))


if __name__ == "__main__":
    unittest.main()
