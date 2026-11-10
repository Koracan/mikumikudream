#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""导出的飞行由判据按住**读它的那一侧**：发起那一次照旧立刻返回，按住的是第一个读到这次导出的读者。

票 19 之前按住的是导出那次调用本身（它在调用里等烘焙）；导出现在是一件作业，所以同一条缝搬到了读数那条
路上，改的是落点，不是判据：缝不改一个答案字节与产物字节，没开缝时什么都没变；飞行还在跑时被按住的那个
读者被 kill 掉，产品自己的取消把飞行停住、不动既有产物。
"""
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
    EXPORT_HOLD_INJECTION, SCRIPT_ANSWER_FIELDS, kill_the_wire, run_code, sha256_file, wait_for_the_export)
from door_support import door_script                                   # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow            # noqa: E402
import ground_truth as gt                                              # noqa: E402

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
TMP = tmp_root.tmp_dir("t139-export-hold")

HELD = "held"
GO = "go"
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


def wait_for_the_seam(root, answer, attempts=WAIT_FOR_THE_SEAM):
    for _ in range(attempts):
        if marked(root, HELD):
            return True
        if "reading" in answer:
            return False
    return marked(root, HELD)


def export_request(product):
    return ("import mmdm\n"
            + door_script(MODEL, MOTION)
            + "mmdm.invoke_operator('export_baked_vmd', path=%r)\n" % product)


def long_export_request(product, model, motion):
    return ("import mmdm\n"
            + door_script(model, motion)
            + "mmdm.invoke_operator('export_baked_vmd', path=%r)\n" % product)


def reading_request():
    """读它的人：第一个读到这次导出的 export_progress 被缝按住，直到判据写 go 或者这次导出被取消。"""
    return "import mmdm\nwhile not mmdm.invoke_operator('export_progress')['data'].get('finished'): pass\n"


def one_export(port, root, request, product, stop_the_flight=False):
    for name in (HELD, GO):
        leftover = os.path.join(root, name)
        if os.path.exists(leftover):
            os.remove(leftover)
    started = run_code(port.port, request)
    seen = {"held_path": os.path.join(root, HELD), "started": started,
            "held_before_the_call_answered": marked(root, HELD)}
    answer = {}

    def ask():
        answer["reading"] = run_code(port.port, reading_request())

    worker = threading.Thread(target=ask, daemon=True)
    worker.start()
    seen["parked"] = wait_for_the_seam(root, answer)
    seen["answered_while_held"] = "reading" in answer
    if seen["parked"]:
        if stop_the_flight:
            seen["kill"] = kill_the_wire(port.port)
        #  取消是宿主那一拍的事（口只在宿主线程上进口），而这一下正把宿主那条线程按在读者里：先放它出来，取消才排得上。
        mark(root, GO)
    worker.join()
    seen["reading_answer"] = answer.get("reading")
    try:
        seen["settled"] = wait_for_the_export(port.port)
    except AssertionError as problem:
        seen["settled"] = None
        seen["settle_problem"] = str(problem)
    seen["product_bytes"] = os.path.getsize(product) if os.path.isfile(product) else 0
    seen["product_sha256"] = sha256_file(product) if os.path.isfile(product) else ""
    return seen


def held_open_problems(seen):
    problems = []
    if not seen.get("parked"):
        problems.append("%s: no %s appeared while a reading of that export was still unanswered, so %s opened"
                        " no window at all (nothing was ever in flight for this criterion to judge)"
                        % (PREMISE, seen.get("held_path"), EXPORT_HOLD_INJECTION))
        return problems
    if seen.get("answered_while_held"):
        problems.append("%s: the reading answered while the seam was supposed to hold it (%s opened nothing:"
                        " the reading was taken before the seam could park it)" % (PREMISE, EXPORT_HOLD_INJECTION))
    if seen.get("held_before_the_call_answered"):
        problems.append("%s: %s was already there when the export call answered, so this run cannot tell the"
                        " call's own wait apart from the reading's park" % (PREMISE, seen.get("held_path")))
    started = seen.get("started") or {}
    if started.get("status") != "ok":
        problems.append("%s: the export call did not answer ok (%r)" % (PREMISE, fold(json.dumps(started))))
    return problems


def answer_problems(seamed, plain):
    problems = []
    left = seamed.get("started") or {}
    right = plain.get("started") or {}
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


class TheSeamChangesNothingTest(unittest.TestCase):
    """缝开着与关着：答案的五个格子一样、产物逐字节一样；没开缝时一个标记都不留。"""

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
            cls.held = one_export(seamed, cls.hold, export_request(os.path.join(TMP, "held-baked.vmd")),
                                  os.path.join(TMP, "held-baked.vmd"))
            cls.plain = one_export(plain, cls.off, export_request(os.path.join(TMP, "plain-baked.vmd")),
                                   os.path.join(TMP, "plain-baked.vmd"))
            print("[T139] the seam parked the reading: %s (the export call had answered before it=%r)"
                  % (cls.held["parked"], not cls.held.get("held_before_the_call_answered")))
            print("[T139] the premise verdict, parked . . . : %r" % (held_open_problems(cls.held),))
            print("[T139] the premise verdict, seam absent : %r" % (held_open_problems(cls.plain),))
            print("[T139] the product bytes: parked-and-released %s (%d bytes), never parked %s (%d bytes)"
                  % (cls.held["product_sha256"][:16], cls.held["product_bytes"],
                     cls.plain["product_sha256"][:16], cls.plain["product_bytes"]))
        except BaseException:
            cls.tearDownClass()
            raise

    @classmethod
    def tearDownClass(cls):
        for port in cls.ports:
            port.close()

    def test_the_reading_was_really_held_open_and_only_the_criterion_let_it_go(self):
        problems = held_open_problems(self.held)
        self.assertEqual(problems, [], "\n".join(problems))
        answer = self.held["reading_answer"] or {}
        self.assertEqual(answer.get("status"), "ok",
                         "the reading that was parked and then released did not finish cleanly: %s"
                         % fold(answer.get("message") or answer.get("stderr")))
        self.assertGreater(self.held["product_bytes"], 0,
                           "the parked-and-released export installed nothing: %s" % self.held["held_path"])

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
        started = self.plain["started"] or {}
        self.assertEqual(started.get("status"), "ok",
                         "the run without the seam did not finish: %s"
                         % fold(started.get("message") or started.get("stderr")))
        self.assertGreater(self.plain["product_bytes"], 0, "the run without the seam installed nothing")


class TheSeamHoldsARealFlightTest(unittest.TestCase):
    """真资产的飞行还在跑时被按住：那个读者被 kill 掉，产品自己的取消把飞行停住，目标一个字节不动。"""

    @classmethod
    def setUpClass(cls):
        cls.model = gt.require_miku()
        cls.motion = gt.require_lamb()
        cls.product = os.path.join(TMP, "real-held.vmd")
        if os.path.isfile(cls.product):
            os.remove(cls.product)
        cls.hold = hold_root("seam-real")
        cls.port = PortOnAHostWithNoWindow("seam-real", env={EXPORT_HOLD_INJECTION: cls.hold})
        request = long_export_request(cls.product, cls.model, cls.motion)
        cls.stopped = one_export(cls.port, cls.hold, request, cls.product, stop_the_flight=True)

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def test_the_reading_was_parked_while_the_flight_was_still_running(self):
        problems = held_open_problems(self.stopped)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertIn("kill", self.stopped, "the kill was never sent (this arm judges nothing)")

    def test_the_kill_stopped_the_flight_through_the_products_own_cancel(self):
        answer = self.stopped["reading_answer"] or {}
        problems = five_cells_problems(answer, "a parked reading a kill stopped")
        self.assertEqual(problems, [], "\n".join(problems))
        blob = "%s\n%s\n%s" % (answer.get("stdout") or "", answer.get("stderr") or "",
                                answer.get("message") or "")
        self.assertTrue(blob.strip(),
                        "the parked request answered with nothing, so whether it was stopped cannot be told "
                        "apart from whether it hung")
        self.assertTrue("CANCELLED" in blob.upper() or "KEYBOARDINTERRUPT" in blob.upper(),
                        "the stopped request does not say it was stopped: %s" % fold(blob))
        self.assertEqual(answer.get("status"), "error",
                         "the stopped request was judged as having run fine: %s" % fold(blob))
        settled = self.stopped["settled"] or {}
        self.assertEqual(settled.get("finished"), True,
                         "the export behind the killed reading never settled: %s"
                         % self.stopped.get("settle_problem"))
        self.assertEqual(settled.get("cancelled"), True,
                         "the kill left the export flying: its reading says %r" % (settled,))
        self.assertLess(settled.get("frame_last", 0), settled.get("frame_total", 0),
                        "the cancel landed only after the whole range: %r" % (settled,))
        self.assertFalse(os.path.isfile(self.product),
                         "the cancelled export left a product behind: %s" % self.product)
        print("[T139] the kill on the parked reading cancelled the real export: %s"
              % (settled.get("problem") or "")[:240])


if __name__ == "__main__":
    unittest.main()
