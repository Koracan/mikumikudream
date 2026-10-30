#!/usr/bin/env python3
"""票 19：删了 3 条（写回「不吵」的对照臂、scrub 与 play 同事实（留 play）、无注入时 probe 仍到 620 的那条是 probe 那条的另一半），并删了三处句子断言（「first difference is at byte」「play went past…」「timeline_end 620 -> 615」）。重新立的条件：写回出现第二条不经过 carrier 结论的路。"""
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
import json
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from test_13_gui_shell import (gui_environment, launch_key, produces_product,  # noqa: E402
                                text_of, SAME_COMMAND)
from ground_truth import require_miku  # noqa: E402

import tmp_root

TMP = tmp_root.tmp_dir("t36-session-honesty")
CLI = os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
CONTENT_MOTION = os.path.join(FIXTURES, "content-rich.vmd")
TAIL_MOTION = os.path.join(FIXTURES, "shrinkable-tail.vmd")
AUTHORED = os.path.join(ROOT, "assets", "mmd-authored")
CAM_REL = ("cam-authored.vmd",)


def mmd_authored(*relparts):
    path = os.path.join(AUTHORED, *relparts)
    if not os.path.isfile(path):
        raise AssertionError(
            "the real MMD product is not in the repository: %s -- it travels with the repository (assets/mmd-authored/, committed under ticket 48, read from there by the consumers since ticket 52"
            " instead of .dsh/ground/collect2/). Missing it = this tree is incomplete => **red** (not a skip)."
            % path)
    return path


CAM_REENCODED_BYTES = 379
CAM_SOURCE_BYTES = 416
CAM_FIRST_DIFFERENCE = 367
PANEL_LINE = re.compile(
    r"^\[OK\] gui time view: rows=(?P<rows>\d+) zoom=(?P<zoom>\d+) scroll=(?P<scroll>-?\d+) "
    r"scroll_row=(?P<scroll_row>-?\d+) filter_all=(?P<filter_all>\d) line_x=(?P<line_x>-?\d+) "
    r"frame=(?P<frame>-?\d+) "
    r"start=(?P<start>-?\d+) end=(?P<end>-?\d+) playing=(?P<playing>\d) "
    r"interval_ms=(?P<interval_ms>\d+\.\d+) beat_count=(?P<beat_count>-?\d+) "
    r"schedule_lag_ms=(?P<schedule_lag_ms>-?\d+) "
    r"time=(?P<time>\S+) seconds=(?P<seconds>\S+) cache=(?P<cache>\S+) has_session=(?P<has_session>\d) "
    r"edit_records=(?P<edit_records>\d+) error=(?P<error>.*?) load_end=(?P<load_end>-?\d+) "
    r"identity=(?P<identity>\S*) frame_error=(?P<frame_error>.*)$")
INJECTIONS = ("MMDM_TIMELINE_SHRINK_LAST_FRAME", "MMDM_TIMELINE_WRITE_EDIT", "MMDM_EDIT_BYPASS",
              "MMDM_TIMELINE_CACHE_CORRUPT", "MMDM_TIMELINE_TIME_BASE", "MMDM_GIZMO_FLIP_AXIS",
              "MMDM_GIZMO_IGNORE_CONSTRAINT", "MMDM_GIZMO_WIDGET_CORRUPT", "MMDM_PICK_IGNORE_MARKER",
              "MMDM_PICK_NEAREST_BONE")
CAM_BONE = "センター"
CAM_EDIT = "setkey:%s:0:1,2,3:0,0,0,1" % CAM_BONE


def run_gui(*argv, **kwargs):
    extra = kwargs.pop("env", None) or {}
    if kwargs:
        raise TypeError("run_gui received surplus keyword arguments: %r" % (kwargs,))
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    for name in INJECTIONS:
        env.pop(name, None)
    env["QT_QPA_PLATFORM"] = "offscreen"
    for name, value in extra.items():
        env[name] = value
    key = launch_key(environment.exe, argv, env)
    if key in SAME_COMMAND:
        return SAME_COMMAND[key]
    proc = subprocess.run([environment.exe, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT, env=env)
    if not produces_product(argv):
        SAME_COMMAND[key] = proc
    return proc


def work_path(name):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name)
    if os.path.isfile(path):
        os.remove(path)
    return path


def run_cli(*argv, **kwargs):
    extra = kwargs.pop("env", None) or {}
    if kwargs:
        raise TypeError("run_cli received surplus keyword arguments: %r" % (kwargs,))
    if not os.path.isfile(CLI):
        raise unittest.SkipTest("%s is missing; build it: mise run build" % CLI)
    env = dict(os.environ)
    for name in INJECTIONS:
        env.pop(name, None)
    for name, value in extra.items():
        env[name] = value
    return subprocess.run([CLI, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT, env=env)


def timeline_dump(name, model, motion, *argv, **kwargs):
    path = work_path(name + ".json")
    full = ["timeline_dump", "--output", path, "--model", model, "--motion", motion]
    full.extend(argv)
    proc = run_cli(*full, env=kwargs.pop("env", None))
    if kwargs:
        raise TypeError("timeline_dump received surplus keyword arguments: %r" % (kwargs,))
    data = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data


def gizmo_dump(name, model, motion, *ops, **kwargs):
    path = work_path(name + ".json")
    full = ["gizmo_dump", "--output", path, "--model", model, "--motion", motion,
            "--frame", "0"]
    env = kwargs.pop("env", None)
    for op in ops:
        full.extend(["--op", op])
    proc = run_cli(*full, env=env)
    if kwargs:
        raise TypeError("gizmo_dump received surplus keyword arguments: %r" % (kwargs,))
    data = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data


def panel_states(text):
    states = []
    for line in text.splitlines():
        match = PANEL_LINE.match(line)
        if match:
            states.append(match.groupdict())
    return states


def log_lines(data):
    return data.get("log", []) if data else []


class CarrierSelfCheckTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = require_miku()
        cls.source = CONTENT_MOTION
        cls.cam = mmd_authored(*CAM_REL)
        cls.bone = CAM_BONE

    def test_reproducible_source_says_identical(self):
        proc, data = timeline_dump("carrier-prototype", self.model, self.source, "--scrub", "0")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertIsNotNone(data, "it did not land as JSON: %s" % text_of(proc))
        carrier = data["carrier"]
        size = os.path.getsize(self.source)
        self.assertTrue(carrier["checked"], "the carrier self check did not run at load time: %r" % (carrier,))
        self.assertTrue(carrier["ok"], "the re-encoding failed: %r" % (carrier,))
        self.assertTrue(carrier["matches_source"], "content-rich.vmd has to be reproducible byte for byte: %r" % (carrier,))
        self.assertFalse(carrier["not_reproducible"], "self-contradictory: %r" % (carrier,))
        self.assertEqual(carrier["source_bytes"], size,
                         "the source length is not the actual length of the file on disk (the criterion was led astray): %r" % (carrier,))
        self.assertEqual(carrier["reencoded_bytes"], size, "if it is reproducible the lengths have to match: %r" % (carrier,))
        self.assertIn("motion_edit.carrier", text_of(proc), "even when it is reproducible that INFO line has to be there (the other half of the criterion)")
        self.assertNotIn("source_not_reproducible", text_of(proc),
                         "a reproducible file was named as not reproducible (over-reporting red): %s" % text_of(proc))

    def test_not_reproducible_source_is_named_with_offset_and_both_lengths(self):
        proc, data = timeline_dump("carrier-cam", self.model, self.cam, "--scrub", "0")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertIsNotNone(data, "it did not land as JSON: %s" % text_of(proc))
        carrier = data["carrier"]
        text = text_of(proc)
        self.assertTrue(carrier["checked"], "the carrier self check did not run at load time: %r" % (carrier,))
        self.assertTrue(carrier["ok"], "the re-encoding itself should have succeeded (an encoding failure is the other path): %r" % (carrier,))
        self.assertFalse(carrier["matches_source"], "this file cannot possibly be reproduced byte for byte: %r" % (carrier,))
        self.assertTrue(carrier["not_reproducible"], "the session did not record the verdict as not reproducible: %r" % (carrier,))
        self.assertEqual(carrier["source_bytes"], os.path.getsize(self.cam),
                         "the source length is not the actual length of the file on disk: %r" % (carrier,))
        self.assertEqual(carrier["first_difference"], CAM_FIRST_DIFFERENCE,
                         "the first differing offset disagrees with the measurement table of ticket 32: %r" % (carrier,))
        self.assertEqual(carrier["reencoded_bytes"], CAM_REENCODED_BYTES,
                         "the number of re-encoded bytes disagrees with the measurement table of ticket 32: %r" % (carrier,))
        self.assertEqual(carrier["source_bytes"], CAM_SOURCE_BYTES,
                         "the number of source bytes disagrees with the measurement table of ticket 32: %r" % (carrier,))
        self.assertIn("motion_edit.source_not_reproducible", text, "at load time it was not named out loud: %s" % text)
        for number in (str(CAM_REENCODED_BYTES), str(CAM_SOURCE_BYTES), str(CAM_FIRST_DIFFERENCE)):
            self.assertIn(number, carrier["problem"], "the name is missing the number %s: %r" % (number, carrier["problem"]))
        self.assertTrue(any(line.startswith("[WARN] motion_edit.source_not_reproducible")
                            for line in log_lines(data)),
                        "that WARN is not in the load log (the verdict did not stay in the session): %r" % (log_lines(data),))

    def test_write_back_names_the_carrier_verdict_and_still_saves(self):
        proc, data = gizmo_dump("carrier-write", self.model, self.cam, CAM_EDIT)
        self.assertEqual(proc.returncode, 0,
                         "the GUI does not refuse to save: rc has to be 0, got %d\n%s"
                         % (proc.returncode, text_of(proc)))
        self.assertIsNotNone(data, "it did not land as JSON: %s" % text_of(proc))
        edits = [r["edit"] for r in data["results"] if r.get("edit", {}).get("attempted")]
        self.assertEqual(len(edits), 1, "this run should have exactly one edit request: %r" % (data["results"],))
        edit = edits[0]
        self.assertEqual(edit["status"], "ok", "the write-back was refused? %r" % (edit,))
        self.assertTrue(edit["wrote_edit"], "not one byte of the edited data changed: %r" % (edit,))
        self.assertGreater(edit["product_bytes"], 0, "the product bytes were not produced: %r" % (edit,))
        self.assertTrue(edit["carrier_checked"], "the seam did not get the self-check verdict: %r" % (edit,))
        self.assertTrue(edit["carrier_not_reproducible"], "it is not reproducible but was not named: %r" % (edit,))
        self.assertIn("motion_edit.source_not_reproducible", edit["carrier_problem"],
                      "the write-back does not carry the name: %r" % (edit["carrier_problem"],))


if __name__ == "__main__":
    unittest.main(verbosity=2)


