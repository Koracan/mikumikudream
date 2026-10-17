#!/usr/bin/env python3
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
#   冷启的数是 worker 里真的数出来的（数在 subprocess.Popen 那条缝上），不是按耗时估的。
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
    r"^\[OK\] gui timeline panel: slider=(?P<slider>\d+) value=(?P<value>-?\d+) frame=(?P<frame>-?\d+) "
    r"start=(?P<start>-?\d+) end=(?P<end>-?\d+) playing=(?P<playing>\d) "
    r"interval_ms=(?P<interval_ms>\d+\.\d+) beat_count=(?P<beat_count>-?\d+) "
    r"schedule_lag_ms=(?P<schedule_lag_ms>-?\d+) "
    r"time=(?P<time>\S+) seconds=(?P<seconds>\S+) cache=(?P<cache>\S+) has_session=(?P<has_session>\d) "
    r"edit_records=(?P<edit_records>\d+) bone=(?P<bone>\S*) vertex=(?P<vertex>\S*) "
    r"digest=(?P<digest>\S*) error=(?P<error>.*?) load_end=(?P<load_end>-?\d+) "
    r"identity=(?P<identity>\S*) ?$")
INJECTIONS = ("MMDM_TIMELINE_SHRINK_LAST_FRAME", "MMDM_TIMELINE_WRITE_EDIT", "MMDM_EDIT_BYPASS",
              "MMDM_TIMELINE_CACHE_CORRUPT", "MMDM_TIMELINE_TIME_BASE", "MMDM_GIZMO_FLIP_AXIS",
              "MMDM_GIZMO_IGNORE_CONSTRAINT", "MMDM_GIZMO_WIDGET_CORRUPT", "MMDM_PICK_IGNORE_BOUNDS",
              "MMDM_PICK_NEAREST_BONE")
CAM_BONE = "センター"
CAM_EDIT = "setkey:%s:0:1,2,3:0,0,0,1" % CAM_BONE
SHRINK = "MMDM_TIMELINE_SHRINK_LAST_FRAME"


def run_gui(*argv, **kwargs):
    """起一次窗口进程。**只读**命令逐字一样就只起一次窗口（记忆是全仓唯一一份，在
    `test_13_gui_shell` 里；票 18 第 1 项）：读数只由被测二进制与那一行 argv 决定。"""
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
    """起一次命令行那个程序（mmdm.exe 不链 Qt，所以它一次窗口冷启都不占）：时间轴那条读数走这一条缝。"""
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
    """时间轴那条读数（**算子面**，一次命令行进程）：它从前是窗口程序的一条内部入口 ——
    换的是启动器，不是判据（同一个名字、同一份声明、同一组具名拒绝，产物一个字节不变）。"""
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
    """手柄那条读数（**算子面**，一次命令行进程）：与时间轴那条同一个理由 —— 换的是启动器，不是判据。"""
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
        self.assertIn("first difference is at byte", carrier["problem"],
                      "the name is not shaped like the sentence of the CLI: %r" % (carrier["problem"],))
        self.assertTrue(any(line.startswith("[WARN] motion_edit.source_not_reproducible")
                            for line in log_lines(data)),
                        "that WARN is not in the load log (the verdict did not stay in the session): %r" % (log_lines(data),))

    def test_write_back_names_it_loudly_and_still_saves(self):
        proc, data = gizmo_dump("carrier-write", self.model, self.cam, CAM_EDIT)
        self.assertEqual(proc.returncode, 0,
                         "the GUI **does not** refuse to save (deliberately unlike the CLI execute): rc has to be 0, got %d\n%s"
                         % (proc.returncode, text_of(proc)))
        self.assertIsNotNone(data, "it did not land as JSON: %s" % text_of(proc))
        edits = [r["edit"] for r in data["results"] if r.get("edit", {}).get("attempted")]
        self.assertEqual(len(edits), 1, "this run should have exactly one edit request: %r" % (data["results"],))
        edit = edits[0]
        self.assertEqual(edit["status"], "ok", "the write-back was refused? %r" % (edit,))
        self.assertTrue(edit["ok"], "%r" % (edit,))
        self.assertTrue(edit["wrote_edit"], "not one byte of the edited data changed: %r" % (edit,))
        self.assertGreater(edit["product_bytes"], 0, "the product bytes were not produced: %r" % (edit,))
        self.assertTrue(edit["carrier_checked"], "the seam did not get the self-check verdict of the session: %r" % (edit,))
        self.assertTrue(edit["carrier_not_reproducible"], "it is not reproducible but was not named: %r" % (edit,))
        problem = edit["carrier_problem"]
        self.assertIn("motion_edit.source_not_reproducible", problem, "%r" % (problem,))
        for number in (str(CAM_REENCODED_BYTES), str(CAM_SOURCE_BYTES), str(CAM_FIRST_DIFFERENCE)):
            self.assertIn(number, problem, "the name is missing the number %s: %r" % (number, problem))
        self.assertIn("does NOT refuse", problem,
                      "it does not state the deliberate difference \"the GUI does not refuse to save\": %r" % (problem,))
        self.assertIn("motion_edit.source_not_reproducible", text_of(proc),
                      "that name is not on the console (a silent write-back): %s" % text_of(proc))

    def test_reproducible_write_back_is_not_noisy(self):
        proc, data = gizmo_dump("carrier-write-prototype", self.model, self.source,
                                "setkey:%s:0:1,2,3:0,0,0,1" % self.bone)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        edit = [r["edit"] for r in data["results"] if r.get("edit", {}).get("attempted")][0]
        self.assertEqual(edit["status"], "ok", "%r" % (edit,))
        self.assertTrue(edit["carrier_checked"], "the seam did not get the self-check verdict of the session: %r" % (edit,))
        self.assertFalse(edit["carrier_not_reproducible"], "a reproducible file was named as not reproducible: %r" % (edit,))
        self.assertIn("motion_edit.carrier", edit["carrier_problem"], "%r" % (edit,))


class LiveEndBoundaryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = require_miku()
        cls.tail = TAIL_MOTION

    def test_play_refused_only_outside_the_live_end(self):
        proc_clean, data_clean = timeline_dump("live-clean-play", self.model, self.tail,
                                               "--play", "614-616")
        self.assertEqual(proc_clean.returncode, 0,
                         "without an edit the live range == the load record, so this playback segment should have been green: %s" % text_of(proc_clean))
        self.assertEqual(data_clean["end_frame"], data_clean["live_end_frame"],
                         "without an edit the two end frames have to be equal: end=%r live=%r"
                         % (data_clean["end_frame"], data_clean["live_end_frame"]))
        proc, data = timeline_dump("live-shrunk-play", self.model, self.tail,
                                   "--play", "614-616", env={SHRINK: "1"})
        self.assertEqual(proc.returncode, 1,
                         "the injection shrinks the live range to 615 and the playback still has to name the refusal of frame 616: %s" % text_of(proc))
        text = text_of(proc)
        self.assertIn("play went past the last frame", text, text)
        self.assertIn("end=615", text, "the name carries no **live** end frame: %s" % text)
        self.assertIn("the load record is 620", text, "the name carries no load record (the one of the diagnostic): %s" % text)
        self.assertIsNotNone(data, "on red the JSON has to stay (it is the written evidence of where the red is)")
        self.assertEqual(data["end_frame"], 620, "the load record must not be changed by the injection: %r" % (data["end_frame"],))
        self.assertEqual(data["live_end_frame"], 615, "the live range should be 615: %r" % (data["live_end_frame"],))
        self.assertEqual(data["edit_records_after"], 2,
                         "the injection has to go through the **one and only write-back seam** (the edit records of the session +2), not straight into the data: %r"
                         % (data["edit_records_after"],))
        self.assertTrue(any("MMDM_TIMELINE_SHRINK_LAST_FRAME" in line and "TEST INJECTION" in line
                            for line in log_lines(data)),
                        "when the injection takes effect not one line names \"this is a test injection\" (it has to be loud): %r" % (log_lines(data),))
        self.assertTrue(any("timeline_end 620 -> 615" in line for line in log_lines(data)),
                        "the log carries no recomputation of the live range: %r" % (log_lines(data),))

    def test_scrub_refused_only_outside_the_live_end(self):
        proc_clean, data_clean = timeline_dump("live-clean-scrub", self.model, self.tail,
                                               "--scrub", "616")
        self.assertEqual(proc_clean.returncode, 0,
                         "without an edit the live range == the load record and 616 is inside the range: %s" % text_of(proc_clean))
        self.assertEqual(data_clean["live_end_frame"], 620, "%r" % (data_clean["live_end_frame"],))
        proc, data = timeline_dump("live-shrunk-scrub", self.model, self.tail,
                                   "--scrub", "616", env={SHRINK: "1"})
        self.assertEqual(proc.returncode, 1,
                         "the injection shrinks the live range to 615; scrubbing to 616 has to be named out (silent clamping is not allowed): %s"
                         % text_of(proc))
        text = text_of(proc)
        self.assertIn("is not in [start, end]", text, text)
        self.assertIn("[start, end] = [0, 615]", text, "the end in the name is not the **live** range: %s" % text)
        self.assertIn("the load record is 620", text, "the name carries no load record (the one of the diagnostic): %s" % text)
        self.assertIsNotNone(data, "on red the JSON has to stay (it is the written evidence of where the red is)")
        self.assertEqual(data["end_frame"], 620, "the load record must not be changed by the injection: %r" % (data["end_frame"],))
        self.assertEqual(data["live_end_frame"], 615, "the live range should be 615: %r" % (data["live_end_frame"],))
        self.assertEqual(data["edit_records_after"], 2, "the injection has to go through the one and only write-back seam: %r"
                         % (data["edit_records_after"],))

    def test_probe_play_stops_at_the_live_end(self):
        proc, data = timeline_dump("live-dump", self.model, self.tail, "--scrub", "0",
                                   env={SHRINK: "1"})
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertEqual(data["live_end_frame"], 615, "%r" % (data["live_end_frame"],))
        self.assertEqual(data["edit_records_after"], 2, "the injection has to go through the one and only write-back seam: %r"
                         % (data["edit_records_after"],))
        probe = run_gui("timeline_probe", "--model", self.model, "--motion", self.tail,
                        "--scrub", "614", env={SHRINK: "1"})
        self.assertEqual(probe.returncode, 0, text_of(probe))
        states = panel_states(text_of(probe))
        self.assertGreaterEqual(len(states), 6, "every step of the probe has to produce one report line: %r" % (text_of(probe),))
        for state in states:
            self.assertEqual(state["end"], "615",
                             "the end frame of the panel is not the **live** range (is it the load record again?): %r" % (state,))
            self.assertEqual(state["load_end"], "620",
                             "the load record has to stay visible (diagnostic): %r" % (state,))
            self.assertLessEqual(int(state["frame"]), 615,
                                 "the playback went past the live range (onto a frame that has no keys): %r" % (state,))
        frames = [int(state["frame"]) for state in states]
        playing = [state["playing"] for state in states]
        self.assertIn(615, frames, "the playback never reached the end of the live range: %r" % (frames,))
        self.assertEqual(max(frames), 615, "the playback went past the live range: %r" % (frames,))
        arrived = frames.index(615)
        self.assertEqual(playing[arrived], "1",
                         "it should still be playing before the end frame is reached: %r / %r" % (frames, playing))
        self.assertEqual(playing[arrived + 1], "0",
                         "it has to pause at the end of the live range: %r / %r" % (frames, playing))
        self.assertTrue(all(state == "0" for state in playing[arrived + 1:]),
                        "after the pause it must not advance any more (and must not wrap around either): %r / %r" % (frames, playing))
        self.assertTrue(any("timeline_end 620 -> 615" in line for line in log_lines(data)),
                        "the log carries no recomputation of the live range: %r" % (log_lines(data),))

    def test_probe_without_the_injection_keeps_the_record_end(self):
        probe = run_gui("timeline_probe", "--model", self.model, "--motion", self.tail,
                        "--scrub", "614")
        self.assertEqual(probe.returncode, 0, text_of(probe))
        states = panel_states(text_of(probe))
        self.assertGreaterEqual(len(states), 6, "%r" % (text_of(probe),))
        for state in states:
            self.assertEqual(state["end"], "620", "%r" % (state,))
            self.assertEqual(state["load_end"], "620", "%r" % (state,))
        frames = [int(state["frame"]) for state in states]
        self.assertIn(616, frames, "without the injection playback must not be stopped at 615 (live range == load record 620): %r" % (frames,))


if __name__ == "__main__":
    unittest.main(verbosity=2)
