#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""A switch of the real-time preview walks one frame, however far the cursor moved.

The real-time preview is not reproducible by design, so nothing here compares poses to the last bit: what a switch
costs is the whole of the defect - a jump of seven thousand frames walked every frame in between, and that is the
stall the cursor showed. The export rule is the other half: it still replays the gap, because it is the one that has
to answer with the same bytes twice.
"""
import copy
import json
import os
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
for _path in (TESTS, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import tmp_root  # noqa: E402
from control_port_support import run_code  # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402

TMP = tmp_root.tmp_dir("t103-a-switch-walks-one-frame")
MODEL = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")
PIVOT = "\u652f\u70b9"
MARK = "[T103] "

#: The far frame the real-time session jumps to, and the far frame the export session lands on: both are past anything
#: the pendulum does in one frame, so a walk over the gap is told apart from a single step by its cost alone.
FAR = 7000
EXPORT_FAR = 300

CALLS = """
import json
import mmdm


def call(verb, **params):
    try:
        answer = mmdm.invoke_operator(verb, **params)
        return {"ok": True, "data": answer.get("data"), "error": ""}
    except BaseException as exc:
        return {"ok": False, "data": None, "error": str(exc)[:400]}
"""

SESSION = CALLS + """
call("new_project")
call("add_model", path=__MODEL__)
call("switch_physics", on=True)
call("set_preview", name=__PREVIEW__)
call("select_row", row="model:0")
call("motion_set_key", name=__PIVOT__, frame=0, translation=[0.0, 0.0, 0.0])
call("motion_set_key", name=__PIVOT__, frame=__SECOND_KEY__, translation=[0.3, 0.0, 0.0])
reading = {"start": call("set_frame", frame=0)}
for name, frame in __MOVES__:
    reading[name] = call("set_frame", frame=frame)
reading["world"] = call("world_diagnostics")
print(__MARK__ + json.dumps(reading))
"""

REAL_TIME = (("far", 7000), ("back", 0), ("near", 1), ("same", 1))


def script_of(**values):
    body = SESSION.replace("__MODEL__", repr(MODEL)).replace("__PIVOT__", repr(PIVOT))
    body = body.replace("__MARK__", repr(MARK))
    for name, value in values.items():
        body = body.replace("__%s__" % name, repr(value))
    return body


def a_session(label, preview, second_key, moves):
    if not os.path.isdir(TMP):
        os.makedirs(TMP)
    with PortOnAHostWithNoWindow(label=label) as host:
        answer = run_code(host.port, script_of(PREVIEW=preview, SECOND_KEY=second_key, MOVES=moves))
    if answer.get("status") != "ok":
        raise AssertionError("the %s session did not run: %s" % (preview, json.dumps(answer)[-1500:]))
    for line in (answer.get("stdout") or "").splitlines():
        if line.startswith(MARK):
            return json.loads(line[len(MARK):])
    raise AssertionError("the %s session printed no reading line: %s" % (preview, json.dumps(answer)[-1500:]))


_ARMS = {}


def the_two_rules():
    if "run" not in _ARMS:
        _ARMS["run"] = {
            "real-time": a_session("a-real-time", "real-time", FAR, REAL_TIME),
            "export": a_session("an-export", "export", EXPORT_FAR, (("far", EXPORT_FAR),)),
        }
    return _ARMS["run"]


def cost_of(reading, name):
    answer = reading.get(name) or {}
    data = answer.get("data") or {}
    return {"ok": answer.get("ok"), "walked": data.get("walked_frames"), "substeps": data.get("substeps"),
            "hit": data.get("hit"), "error": answer.get("error") or ""}


def real_time_problems(reading):
    problems = []
    far, back, near, same = (cost_of(reading, name) for name in ("far", "back", "near", "same"))
    for name, cost in (("the frame the session starts on", cost_of(reading, "start")),
                       ("a jump of %d frames" % FAR, far), ("a jump back to the start frame", back),
                       ("one frame on", near), ("the frame it already stands on", same)):
        if cost["ok"] is not True:
            problems.append("%s could not be reached: %s" % (name, cost["error"]))
    if problems:
        return problems
    for name, cost in (("the jump of %d frames" % FAR, far), ("the jump back", back), ("one frame on", near)):
        if cost["walked"] != 1 or not cost["substeps"]:
            problems.append("%s walked %r frame(s) and took %r substep(s): a switch of the real-time preview walks"
                            " the frame it lands on and no frame in between, however far the cursor moved"
                            % (name, cost["walked"], cost["substeps"]))
    if far["substeps"] != near["substeps"]:
        problems.append("the jump of %d frames took %r substep(s) where one frame on takes %r: its cost grows with"
                        " the distance the cursor moved" % (FAR, far["substeps"], near["substeps"]))
    if same["hit"] is not True or same["substeps"] != 0:
        problems.append("the frame the world already stands on answered hit=%r and took %r substep(s): a switch that"
                        " lands where the world stands walks nothing" % (same["hit"], same["substeps"]))
    return problems


def export_problems(reading):
    problems = []
    far = cost_of(reading, "far")
    real_time = cost_of(the_two_rules()["real-time"], "far")
    if far["ok"] is not True:
        return ["the export session could not land on frame %d: %s" % (EXPORT_FAR, far["error"])]
    if (far["walked"] or 0) < EXPORT_FAR or (far["substeps"] or 0) < EXPORT_FAR * (real_time["substeps"] or 1):
        problems.append("the export preview landed on frame %d having walked %r frame(s) and taken %r substep(s):"
                        " it walks the frames between the start frame and the one it lands on, one step a frame"
                        % (EXPORT_FAR, far["walked"], far["substeps"]))
    return problems


class ASwitchWalksOneFrameTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.arm = the_two_rules()

    def test_the_real_time_switch_walks_one_frame_either_way(self):
        problems = real_time_problems(self.arm["real-time"])
        self.assertEqual(problems, [], "\n".join(problems))
        far, near = cost_of(self.arm["real-time"], "far"), cost_of(self.arm["real-time"], "near")
        print("[T103] real-time: a jump of %d frames walked %r frame(s) and took %r substep(s); one frame on walked"
              " %r and took %r" % (FAR, far["walked"], far["substeps"], near["walked"], near["substeps"]))

    def test_the_export_rule_still_replays_the_gap(self):
        problems = export_problems(self.arm["export"])
        self.assertEqual(problems, [], "\n".join(problems))
        far = cost_of(self.arm["export"], "far")
        print("[T103] export: landing on frame %d walked %r frame(s) and took %r substep(s)"
              % (EXPORT_FAR, far["walked"], far["substeps"]))


class TheDoctoredReadingGoesRedTest(unittest.TestCase):
    """Counter-proof: a jump that reports the gap as walked must turn the criterion red."""

    def test_a_jump_that_walked_the_gap_is_red(self):
        arm = copy.deepcopy(the_two_rules())
        arm["real-time"]["far"]["data"]["walked_frames"] = FAR
        arm["real-time"]["far"]["data"]["substeps"] = FAR * 2
        problems = real_time_problems(arm["real-time"])
        self.assertTrue(problems, "a jump that walked every frame in between was accepted as a switch")
        print("[T103] counter-proof (the jump walked the gap): %s" % problems[0][:200])

    def test_an_export_that_walked_one_frame_is_red(self):
        arm = copy.deepcopy(the_two_rules())
        arm["export"]["far"]["data"]["walked_frames"] = 1
        problems = export_problems(arm["export"])
        self.assertTrue(problems, "the export rule that stopped replaying the gap was accepted")
        print("[T103] counter-proof (the export walked one frame): %s" % problems[0][:200])


if __name__ == "__main__":
    unittest.main(verbosity=2)
