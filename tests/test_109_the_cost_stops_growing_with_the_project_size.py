#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import json
import os
import platform
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import ground_truth                                   # noqa: E402
import tmp_root                                       # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow   # noqa: E402
from mmd_harness import scale_motion                   # noqa: E402

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")

PHASE_NAMES = ("edit_digest", "motion_encode", "viewport_assembly", "evaluation_replay",
               "state_and_log", "outline_and_live_range", "real_time_world_advance",
               "viewport_beat_hand_over", "viewport_beat_upload_and_draw")
SIZE_PHASES = ("edit_digest", "motion_encode", "viewport_assembly", "outline_and_live_range")
CALLS_KEY = "calls"
MS_KEY = "ms"

SCALES = scale_motion.DEFAULT_SCALES
KEYS_PER_TRACK = scale_motion.DEFAULT_KEYS_PER_TRACK
SPAN = scale_motion.DEFAULT_SPAN
READ_SCRIPT = "mmdm.invoke_operator('select_bone', index=0)['data']\nmmdm.invoke_operator('set_frame', frame=0)['data']"
EDIT_COMPONENT = "py"
READ_REPEATS = 3
EDIT_REPEATS = 2
EDIT_VALUE_STEP = 0.0001


def edit_value(repeat):
    return scale_motion.PROBE_VALUE + repeat * EDIT_VALUE_STEP


BEFORE_SIZE_PHASE_CALLS = {"edit_digest": 1, "motion_encode": 0, "viewport_assembly": 3,
                           "outline_and_live_range": 1}


def fold(text, limit=1200):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def size_phase_problems(label, delta, phases):
    problems = []
    for phase in phases:
        reading = delta.get(phase) if isinstance(delta, dict) else None
        calls = reading.get(CALLS_KEY) if isinstance(reading, dict) else None
        if calls is None:
            problems.append("%s: this bracket carries no call count for %s (the reading is %r)"
                            % (label, phase, reading))
            continue
        if int(calls) != 0:
            problems.append("%s: %s ran %d time(s) inside an ordinary command; this phase is supposed to"
                            " run exactly 0 (the data it recomputes is not what this command changed,"
                            " and it used to be recomputed on every command): %s"
                            % (label, phase, int(calls), json.dumps(reading)))
    return problems


def delta_of(before, after):
    delta = {}
    for name in sorted(set(before) | set(after)):
        was = before.get(name) if isinstance(before.get(name), dict) else {}
        now = after.get(name) if isinstance(after.get(name), dict) else {}
        delta[name] = {CALLS_KEY: int(now.get(CALLS_KEY) or 0) - int(was.get(CALLS_KEY) or 0),
                       MS_KEY: round(float(now.get(MS_KEY) or 0.0) - float(was.get(MS_KEY) or 0.0), 6)}
    return delta


class TheCostStopsGrowingWithTheProjectSizeTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.model = ground_truth.require_miku()
        cls.probe = cls.inspect_bones(cls.model)
        cls.sample_dir = os.path.join(
            tmp_root.tmp_dir("test_109_the_cost_stops_growing_with_the_project_size"), "samples")
        if os.path.isdir(cls.sample_dir):
            shutil.rmtree(cls.sample_dir)
        cls.family = scale_motion.build_scales(cls.sample_dir, cls.probe["names"],
                                               model_name=cls.probe["model_name"])
        cls.port = PortOnAHostWithNoWindow(label="t109-cost-stops-growing")
        if cls.port.port is None:
            raise AssertionError("the host opened no control port at all: %s"
                                 % fold("\n".join(cls.port.lines)))
        cls.scales = []
        for record in cls.family:
            cls.scales.append(cls.measure_one_scale(record))

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "port", None) is not None:
            cls.port.close()


    @classmethod
    def inspect_bones(cls, model):
        proc = subprocess.run([MMDM, "inspect", "--model", model, "--format", "json"],
                              capture_output=True, text=True, encoding="utf-8", errors="replace")
        if proc.returncode != 0:
            raise AssertionError("inspecting the real model failed (%d): %s"
                                 % (proc.returncode, fold(proc.stderr or proc.stdout)))
        entry = json.loads(proc.stdout)["models"][0]
        return {"model_name": entry["name"], "names": [bone["name"] for bone in entry["bones"]],
                "bones": len(entry["bones"]), "vertices": entry["counts"]["vertices"]}

    @classmethod
    def ask(cls, request):
        return cls.port.ask_json(request)

    @classmethod
    def run_command(cls, code):
        return cls.ask({"op": "run_script", "script": "import mmdm\n" + code})

    @classmethod
    def phases(cls):
        block = cls.ask({"op": "phases"}).get("phases")
        return block if isinstance(block, dict) else {}

    @classmethod
    def bracket(cls, label, code):
        before = cls.phases()
        answer = cls.run_command(code)
        after = cls.phases()
        delta = delta_of(before, after)
        record = {"label": label, "code": code, "duration_ms": answer.get("duration_ms"),
                  "waited_ms": (answer.get("queue") or {}).get("waited_ms"),
                  "ok": answer.get("ok"),
                  "undo_depth": (answer.get("state") or {}).get("undo_depth"),
                  "frame": (answer.get("state") or {}).get("frame"),
                  "world_frame": (answer.get("state") or {}).get("world_frame"),
                  "delta": delta,
                  "digest_ms": float((delta.get("edit_digest") or {}).get(MS_KEY) or 0.0),
                  "replay_ms": float((delta.get("evaluation_replay") or {}).get(MS_KEY) or 0.0)}
        print("[T109] bracket %s: %s" % (label, code.replace("\n", " | ")))
        print("[T109]   duration_ms=%r queue.waited_ms=%r ok=%r undo_depth=%r frame=%r world_frame=%r"
              % (record["duration_ms"], record["waited_ms"], record["ok"], record["undo_depth"],
                 record["frame"], record["world_frame"]))
        for phase in PHASE_NAMES:
            reading = delta.get(phase) or {}
            print("[T109]   %-24s calls=%-4s ms=%s"
                  % (phase, reading.get(CALLS_KEY), reading.get(MS_KEY)))
        return record

    @classmethod
    def measure_one_scale(cls, record):
        label = record["label"]
        for code in ("mmdm.invoke_operator('open_model', path=%r)['data']" % cls.model,
                     "mmdm.invoke_operator('open_motion', path=%r)['data']" % record["path"]):
            answer = cls.run_command(code)
            if not answer.get("ok"):
                raise AssertionError("%s did not run: %s" % (code, fold(json.dumps(answer))))
        print("[T109] scale %s: keys=%d tracks=%d keys/track=%d bytes=%d span=%d"
              % (label, record["keys"], record["tracks"], record["keys_per_track"], record["bytes"],
                 record["span"]))
        cls.run_command("mmdm.invoke_operator('select_bone', index=0)['data']")
        cls.run_command("mmdm.invoke_operator('set_frame', frame=0)['data']")
        reads = [cls.bracket("%s read[%d]" % (label, i), READ_SCRIPT) for i in range(READ_REPEATS)]
        edits = [cls.bracket("%s edit[%d]" % (label, i),
                             "mmdm.invoke_operator('edit_pose', component=%r, value=%r)['data']" % (EDIT_COMPONENT, edit_value(i)))
                 for i in range(EDIT_REPEATS)]
        return {"label": label, "record": record, "reads": reads, "edits": edits}


    def test_the_readings_come_from_one_real_run_on_the_real_fixtures(self):
        print("[T109] the premise: %s, %s cpu(s), a host with no window, an awake machine"
              % (platform.platform(), os.cpu_count()))
        print("[T109] the fixed point on the geometry axis: %s (%d bones, %d vertices)"
              % (self.model, self.probe["bones"], self.probe["vertices"]))
        for scale in self.scales:
            record = scale["record"]
            print("[T109] sample %s: keys=%d tracks=%d keys/track=%d bytes=%d path=%s"
                  % (scale["label"], record["keys"], record["tracks"], record["keys_per_track"],
                     record["bytes"], record["path"]))
            self.assertEqual(record["keys_per_track"], KEYS_PER_TRACK * record["scale"],
                             "sample %s carries %d keys per track, not the %d the scale knob asks for"
                             % (scale["label"], record["keys_per_track"],
                                KEYS_PER_TRACK * record["scale"]))
            self.assertEqual(record["span"], SPAN,
                             "sample %s spans 0..%d, not the frame domain 0..%d the family shares"
                             % (scale["label"], record["span"], SPAN))
        spans = sorted(set(scale["record"]["span"] for scale in self.scales))
        self.assertEqual(len(spans), 1,
                         "the three scales do not share one frame domain (%s), so a difference between"
                         " two of them mixes in the frame depth" % spans)
        keys = sorted(scale["record"]["keys"] for scale in self.scales)
        self.assertEqual(len(set(keys)), len(keys),
                         "two scales have the same key count (%s), so the key-count axis is not scaled at"
                         " all and the slope would be divided by zero" % keys)
        for scale in self.scales:
            depth = 0
            for bracket in scale["edits"]:
                self.assertTrue(bracket["ok"], "an edit in %s did not run: %s"
                                % (scale["label"], fold(json.dumps(bracket))))
                self.assertGreater(int(bracket["undo_depth"] or 0), depth,
                                   "an edit in %s produced no undo step (depth %r -> %r): the value it"
                                   " wrote was already there, so this bracket is the short-circuit and"
                                   " not an edit" % (scale["label"], depth, bracket["undo_depth"]))
                depth = int(bracket["undo_depth"] or 0)
                self.assertEqual(int((bracket["delta"].get("edit_digest") or {}).get(CALLS_KEY) or 0), 0,
                                 "an edit in %s digested the edit data %r time(s); an ordinary edit"
                                 " command computes none (the digest is computed on request only, and the"
                                 " criterion that names it pays for it): %s"
                                 % (scale["label"],
                                    (bracket["delta"].get("edit_digest") or {}).get(CALLS_KEY),
                                    json.dumps(bracket["delta"])))
        self.assertEqual(len(self.scales), len(SCALES), "not every scale was measured")

    def test_the_phases_that_used_to_grow_do_not_move_on_an_ordinary_command(self):
        problems = []
        for scale in self.scales:
            for bracket in scale["reads"]:
                print("[T109] %s: %s"
                      % (bracket["label"],
                         "  ".join("%s=%s" % (phase, (bracket["delta"].get(phase) or {}).get(CALLS_KEY))
                                   for phase in SIZE_PHASES)))
                problems += size_phase_problems(bracket["label"], bracket["delta"], SIZE_PHASES)
        self.assertEqual(problems, [], "\n".join(problems))


    def test_the_phase_criterion_is_red_on_the_shape_it_replaced(self):
        control = []
        for scale in self.scales:
            for bracket in scale["reads"]:
                control += size_phase_problems(bracket["label"], bracket["delta"], SIZE_PHASES)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        before = dict((phase, {CALLS_KEY: calls, MS_KEY: 1.0})
                      for phase, calls in BEFORE_SIZE_PHASE_CALLS.items())
        problems = size_phase_problems("a command from before the change", before, SIZE_PHASES)
        self.assertTrue(problems, "an ordinary command that still digests the whole edit data is judged"
                                  " as fine => this criterion spins on nothing")
        self.assertIn("edit_digest", "\n".join(problems),
                      "when it goes red it has to name the phase it judged: %s" % problems)


if __name__ == "__main__":
    unittest.main(verbosity=2)
