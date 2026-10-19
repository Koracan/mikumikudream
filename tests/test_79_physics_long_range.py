#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""预算：越界样本 <= 400（实测 340 的 1.18 倍）、最坏 <= 125 度（实测 96.215 的 1.30 倍）；这一模块不取时间。"""
import json
import math
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for extra in (HERE, os.path.join(ROOT, "tools")):
    if extra not in sys.path:
        sys.path.insert(0, extra)

import ground_truth as gt  # noqa: E402
import pmx_limits  # noqa: E402
import test_73_mode2_angular_guard as t73  # noqa: E402

import tmp_root

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
PROFILE = "stable"
SUBSTEPS = 2
TMP = tmp_root.tmp_dir("t79-long-range")

START = 0
END = 3000
EVERY = 30

VIOLATION_BUDGET = 400
WORST_BUDGET_DEG = 125.0

CONTROL_END = 120
CONTROL_PREROLL = "0,0"


def run_bake(tag, end, preroll=None, substeps=SUBSTEPS, profile=None):
    directory = os.path.join(TMP, tag)
    os.makedirs(directory, exist_ok=True)
    truth = os.path.join(directory, "gt.jsonl")
    if os.path.isfile(truth):
        os.remove(truth)
    argv = [MMDM, "bake", "--model", gt.require_miku(), "--output-dir", directory, "--start", str(START),
            "--end", str(end), "--physics", "on", "--profile", profile or PROFILE,
            "--substeps", str(substeps), "--ground-truth", truth, "--motion", gt.require_lamb()]
    if preroll is not None:
        argv += ["--preroll", preroll]
    proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          cwd=ROOT)
    if proc.returncode != 0:
        raise AssertionError("bake %s failed (rc=%d):\n%s\n%s" % (tag, proc.returncode, proc.stdout, proc.stderr))
    return proc, read_sampled(truth, END if end == END else end)


def read_sampled(truth, end, every=EVERY):
    wanted = set(range(START, end + 1, every))
    frames = {}
    with open(truth, encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            at = line.find('"frame":')
            record = json.loads(line) if int(line[at + 8:line.find(',', at)]) in wanted else None
            if record is None:
                continue
            frames.setdefault(int(record["frame"]), {})[int(record["idx"])] = record
    return frames


class LongRangeTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.model = pmx_limits.read(gt.require_miku())
        cls.proc, cls.frames = run_bake("long", END)
        cls.result = t73.measure(cls.model, cls.frames)
        cls.worst = cls.result["worst"]
        cls.blocks = [t73.measure(cls.model, cls.frames, window=(low, min(low + 300, END)))
                      for low in range(START, END + 1, 300)]

    def test_the_inputs_and_the_span_are_the_recorded_ones(self):
        expected = list(range(START, END + 1, EVERY))
        self.assertEqual(sorted(self.frames), expected,
                         "the sampled frames are not %d..%d every %d frames: %r" % (START, END, EVERY, sorted(self.frames)[:8]))
        self.assertEqual(101, len(expected))
        bone_count = len(self.model["bones"])
        self.assertEqual({bone_count}, {len(frame) for frame in self.frames.values()},
                         "some sampled frame has a bone count other than %d" % bone_count)
        with open(os.path.join(TMP, "long", "manifest.json"), encoding="utf-8") as handle:
            manifest = json.load(handle)
        inputs = manifest["physics_inputs"]
        self.assertEqual(inputs["profile_name"], PROFILE, inputs)
        self.assertEqual(inputs["substeps"], SUBSTEPS, inputs)
        self.assertEqual([inputs["preroll_blend_steps"], inputs["preroll_hold_steps"]], [20, 200], inputs)
        self.assertEqual(inputs["preroll_source"], "profile", inputs)
        self.assertEqual(END - START + 1, manifest["timeline"]["frames"], manifest["timeline"])
        self.assertEqual([START, END], [manifest["timeline"]["start"], manifest["timeline"]["end"]],
                         manifest["timeline"])
        print("[T79] span %d..%d every %d frames, %d bones, profile=%s substeps=%d preroll=%d+%d (source %s)"
              % (START, END, EVERY, bone_count, inputs["profile_name"], inputs["substeps"],
                 inputs["preroll_blend_steps"], inputs["preroll_hold_steps"], inputs["preroll_source"]))

    def test_the_sampled_violations_stay_inside_the_registered_budget(self):
        judged = len(t73.angle_joints(self.model))
        self.assertEqual(judged, self.result["judged"], "the number of judged joints is not the mode 2 batch: %r" % self.result)
        self.assertEqual(len(self.frames) * judged, self.result["measured"],
                         "the sample count is not sampled frames x judgeable joints: %r" % self.result)
        worst_deg = math.degrees(self.worst["excess"])
        violations = len(self.result["violations"])
        print("[T79] 0..%d: out-of-range samples %d/%d (budget %d), worst %.3f degrees @ %s frame %d (budget %.0f degrees), worst per 300-frame block %s"
              % (END, violations, self.result["measured"], VIOLATION_BUDGET, worst_deg,
                 self.worst["joint"]["name"], self.worst["frame"], WORST_BUDGET_DEG,
                 " ".join("%.1f" % math.degrees(block["worst"]["excess"]) for block in self.blocks)))
        self.assertLessEqual(violations, VIOLATION_BUDGET,
                             "out-of-range samples %d exceed the budget %d (340 today): the long range is getting worse" % (violations, VIOLATION_BUDGET))
        self.assertLessEqual(worst_deg, WORST_BUDGET_DEG,
                             "the worst %.3f degrees exceeds the budget %.0f degrees (96.215 degrees @ アホ毛１ frame 1860 today)"
                             % (worst_deg, WORST_BUDGET_DEG))
        self.assertGreater(worst_deg, t73.ANGLE_ALLOWANCE_DEG,
                           "the worst value landed inside the %.0f degree allowance => this reading measured nothing at all" % t73.ANGLE_ALLOWANCE_DEG)


    def test_the_same_reading_turns_red_on_the_known_bad_seeding(self):
        _proc, frames = run_bake("control", CONTROL_END, preroll=CONTROL_PREROLL)
        result = t73.measure(self.model, frames)
        worst_deg = math.degrees(result["worst"]["excess"])
        print("[T79] the instrument proves itself (0..%d + --preroll %s): out-of-range samples %d/%d, worst %.3f degrees @ %s frame %d"
              % (CONTROL_END, CONTROL_PREROLL, len(result["violations"]), result["measured"], worst_deg,
                 result["worst"]["joint"]["name"], result["worst"]["frame"]))
        self.assertGreater(len(result["violations"]), 0,
                           "the run that is known to be worse has not one out-of-range sample => the reading is vacuous")
        self.assertGreater(worst_deg, t73.ANGLE_ALLOWANCE_DEG,
                           "the worst value %.3f degrees of the run that is known to be worse landed inside the %.0f degree allowance => the reading has no resolving power"
                           % (worst_deg, t73.ANGLE_ALLOWANCE_DEG))
        self.assertLess(result["measured"], self.result["measured"],
                        "the self-proving run is longer than the main criterion, so it cannot prove that the short window goes red too")
        with self.assertRaises(AssertionError):
            self.assertLessEqual(worst_deg, t73.ANGLE_ALLOWANCE_DEG)


if __name__ == "__main__":
    unittest.main(verbosity=2)
