#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 一个臂判窗口里的属性面板那一格：打字只举候选，视口的回车才落键。
"""三条 edit 算子只举候选：编辑数据不动、撤销不动，落键只有 keypose；拒绝语只报自己的名字。"""
import json
import os
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
for _path in (TESTS, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import product_exe  # noqa: E402
import tmp_root  # noqa: E402
from control_port_support import Port, run_code  # noqa: E402
from window_face_support import prelude as face_prelude  # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402

TMP = tmp_root.tmp_dir("t96-edit-holds-candidates")
MMDM = product_exe.cli()
MODEL = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")
MORPH = "\u30c6\u30b9\u30c8\u62bc\u4e0a"
DOORS = ("edit_pose", "edit_morph", "edit_camera")
MARK = "[T496] "

PREAMBLE = face_prelude() + """
import json
import mmdm
from mmdm import ui

MODEL = %r
MORPH = %r


def call(_operator, **params):
    try:
        answer = mmdm.invoke_operator(_operator, **params)
        return {"ok": True, "data": answer.get("data"), "error": ""}
    except BaseException as exc:
        return {"ok": False, "data": None, "error": str(exc)}


def state():
    return mmdm.invoke_operator("state")["data"]


def properties():
    return mmdm.invoke_operator("properties")["data"]


def rows(kind):
    return [row for row in mmdm.invoke_operator("row_model")["data"]["rows"] if row["kind"] == kind]


def key_frames(kind):
    return [frame for row in rows(kind) for frame in row["key_frames"]]


def fresh():
    mmdm.invoke_operator("new_project")
    mmdm.invoke_operator("add_model", path=MODEL)
    mmdm.invoke_operator("select_row", row="model:0")


def say(report):
    print(%r + json.dumps(report, sort_keys=True))
""" % (MODEL, MORPH, MARK)

HOLDS = PREAMBLE + """
report = {}
fresh()
mmdm.invoke_operator("select_row", row="bone:0")
base = {"identity": state()["edit_identity"], "undo": state()["undo_depth"]}
held = call("edit_pose", component="py", value=5.0)
report["edit_pose"] = {"answer": held, "base": base, "after": {"identity": state()["edit_identity"],
                                                              "undo": state()["undo_depth"]},
                       "candidate": state()["candidate_poses"], "shown": properties()["pose"]["translation"][1]}
fresh()
mmdm.invoke_operator("select_row", row="morph:0")
base = {"identity": state()["edit_identity"], "undo": state()["undo_depth"]}
held = call("edit_morph", morph=MORPH, weight=0.5)
report["edit_morph"] = {"answer": held, "base": base, "after": {"identity": state()["edit_identity"],
                                                               "undo": state()["undo_depth"]},
                        "candidate": state()["candidate_morphs"], "shown": properties()["morph"]["weight"]}
fresh()
mmdm.invoke_operator("select_row", row="camera:0")
base = {"identity": state()["edit_identity"], "undo": state()["undo_depth"]}
held = call("edit_camera", component="camera_fov", value=40.0)
report["edit_camera"] = {"answer": held, "base": base, "after": {"identity": state()["edit_identity"],
                                                                "undo": state()["undo_depth"]},
                         "shown": properties()["camera"]}
say(report)
"""

LANDED = PREAMBLE + """
report = {}
fresh()
mmdm.invoke_operator("select_row", row="bone:0")
call("edit_pose", component="py", value=5.0)
landed = call("keypose", bone=None, frame=0)
report["edit_pose"] = {"held": 5.0, "landed": landed, "keys": [row["key_frames"] for row in rows("bone") if row["key_frames"]],
                       "shown": properties()["pose"]["translation"][1], "candidate": state()["candidate_poses"]}
fresh()
mmdm.invoke_operator("select_row", row="morph:0")
call("edit_morph", morph=MORPH, weight=0.5)
landed = call("keypose", bone=None, frame=0)
report["edit_morph"] = {"held": 0.5, "landed": landed, "keys": [row["key_frames"] for row in rows("morph") if row["key_frames"]],
                        "shown": properties()["morph"]["weight"], "candidate": state()["candidate_morphs"]}
fresh()
mmdm.invoke_operator("select_row", row="camera:0")
call("edit_camera", component="camera_fov", value=40.0)
landed = call("keypose", bone=None, frame=0)
report["edit_camera"] = {"held": 40.0, "landed": landed, "keys": mmdm.invoke_operator("timeline")["data"]["camera_keys"],
                         "shown": properties()["camera"]}
say(report)
"""

REFUSALS = PREAMBLE + """
report = {}
fresh()
mmdm.invoke_operator("select_row", row="bone:0")
report["edit_pose"] = call("edit_pose", component="no-such-component", value=1.0)
report["edit_morph"] = call("edit_morph", morph="no-such-morph", weight=0.5)
report["edit_camera"] = call("edit_camera", component="no-such-number", value=1.0)
say(report)
"""

WINDOW = PREAMBLE + """
def typed(text):
    for char in text:
        ui.press_key(key=char)


def typed_number(text):
    for char in text:
        ui.press_key(key="period" if char == "." else char)


mmdm.invoke_operator("new_project")
mmdm.invoke_operator("add_model", path=MODEL)
mmdm.invoke_operator("select_row", row="model:0")
mmdm.invoke_operator("select_row", row="morph:0")
ui.refresh_widgets()
report = {"before": {"identity": state()["edit_identity"], "undo": state()["undo_depth"],
                     "keys": key_frames("morph"), "focus": face.data("window")["focus"]}}
face.data("window_focus", widget="mmdm_prop_morph")
report["focused"] = face.data("window")["focus"]
typed_number("0.5")
ui.refresh_widgets()
report["typed"] = {"identity": state()["edit_identity"], "undo": state()["undo_depth"],
                   "keys": key_frames("morph"),
                   "candidate": state()["candidate_morphs"], "shown": properties()["morph"]["weight"],
                   "focus": face.data("window")["focus"]}
ui.press_key(key="return")
ui.refresh_widgets()
report["confirmed"] = {"identity": state()["edit_identity"], "undo": state()["undo_depth"],
                       "keys": key_frames("morph"), "shown": properties()["morph"]["weight"]}
face.data("window_focus", widget="mmdm_viewport")
ui.press_key(key="return")
ui.refresh_widgets()
report["landed"] = {"identity": state()["edit_identity"], "undo": state()["undo_depth"],
                    "keys": key_frames("morph"), "candidate": state()["candidate_morphs"],
                    "shown": properties()["morph"]["weight"], "frame": state()["frame"]}
say(report)
"""


def fold(text, limit=1200):
    return " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())[:limit]


def answer_of(block, code, what):
    answer = run_code(block, code)
    if answer.get("status") != "ok":
        raise AssertionError("%s did not run: %s" % (what, fold(json.dumps(answer))))
    for line in (answer.get("stdout") or "").splitlines():
        if line.startswith(MARK):
            return json.loads(line[len(MARK):])
    raise AssertionError("%s printed no reading line: %s" % (what, fold(json.dumps(answer))))


_WINDOWLESS = {}


def on_a_host_with_no_window():
    if "run" not in _WINDOWLESS:
        with PortOnAHostWithNoWindow(label="t496-holds") as port:
            held = answer_of(port.port, HOLDS, "the holds arm")
            landed = answer_of(port.port, LANDED, "the landing arm")
            refused = answer_of(port.port, REFUSALS, "the refusal arm")
        _WINDOWLESS["run"] = {"holds": held, "landed": landed, "refused": refused}
    return _WINDOWLESS["run"]


_WINDOW = {}


def on_a_real_window():
    if "run" not in _WINDOW:
        window = Port(label="t496-window")
        if window.port is None:
            raise AssertionError("the window opened no control port at all: %s" % fold("\n".join(window.lines[-20:])))
        try:
            _WINDOW["run"] = answer_of(window.port, WINDOW, "the window arm")
        finally:
            window.close()
    return _WINDOW["run"]


def table():
    import subprocess
    done = subprocess.run([MMDM, "--api-json"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    return json.loads(done.stdout)


class TheThreeEditDoorsHoldCandidatesOnly(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.table = table()

    def declared(self, name):
        found = [one for one in self.table["operators"] if one["name"] == name]
        self.assertEqual(len(found), 1, name)
        return found[0]

    def test_no_phase_is_left_and_the_doors_write_the_view_only(self):
        for name in DOORS:
            door = self.declared(name)
            self.assertEqual([param["name"] for param in door["params"] if param["name"] == "phase"], [], name)
            self.assertEqual(door["writes"], ["view"], name)

    def test_a_hold_moves_the_candidate_and_no_other_cell(self):
        holds = on_a_host_with_no_window()["holds"]
        for name in DOORS:
            arm = holds[name]
            self.assertTrue(arm["answer"]["ok"], "%s refused: %r" % (name, arm["answer"]["error"]))
            self.assertTrue(arm["answer"]["data"].get("held"), "%s did not answer held: %r" % (name, arm["answer"]["data"]))
            self.assertEqual(arm["after"]["identity"], arm["base"]["identity"], "%s moved the edit data" % name)
            self.assertEqual(arm["after"]["undo"], arm["base"]["undo"], "%s moved the undo depth" % name)
        self.assertEqual(holds["edit_pose"]["candidate"], 1, "the pose candidate is not the one the call held")
        self.assertAlmostEqual(holds["edit_pose"]["shown"], 5.0, places=5)
        self.assertEqual(holds["edit_morph"]["candidate"], 1, "the morph candidate is not the one the call held")
        self.assertAlmostEqual(holds["edit_morph"]["shown"], 0.5, places=6)
        self.assertEqual(holds["edit_camera"]["shown"]["source"], "candidate",
                         "the camera reading is not the framing the candidate holds")
        self.assertAlmostEqual(holds["edit_camera"]["shown"]["fov_degrees"], 40.0, places=6)

    def test_the_key_lands_on_the_number_the_candidate_shows(self):
        landed = on_a_host_with_no_window()["landed"]
        for name in DOORS:
            self.assertTrue(landed[name]["landed"]["ok"], "%s: keypose refused: %r" % (name, landed[name]["landed"]))
        self.assertEqual(landed["edit_pose"]["keys"], [[0]], "the pose key did not land on the held frame")
        self.assertAlmostEqual(landed["edit_pose"]["shown"], 5.0, places=5)
        self.assertEqual(landed["edit_pose"]["candidate"], 0, "the pose candidate survived the key")
        self.assertEqual(landed["edit_morph"]["keys"], [[0]], "the morph key did not land on the held frame")
        self.assertAlmostEqual(landed["edit_morph"]["shown"], landed["edit_morph"]["held"], places=6)
        self.assertEqual(landed["edit_morph"]["candidate"], 0, "the morph candidate survived the key")
        self.assertEqual(landed["edit_camera"]["keys"], 1, "the camera key was not written")
        self.assertAlmostEqual(landed["edit_camera"]["shown"]["fov_degrees"], landed["edit_camera"]["held"], places=6)

    def test_a_refusal_names_only_the_door_that_was_called(self):
        refused = on_a_host_with_no_window()["refused"]
        for name in DOORS:
            error = refused[name]["error"]
            self.assertFalse(refused[name]["ok"], "%s answered a refuse-shaped call yes" % name)
            self.assertIn(name + ": refusing:", error)
            self.assertNotIn("was refused:", error, "%s glues two sentences together" % name)
            for other in DOORS:
                if other != name:
                    self.assertNotIn(other, error, "%s reports %s's name" % (name, other))

    def test_the_panel_holds_while_typing_and_the_viewport_return_lands_it(self):
        arm = on_a_real_window()
        self.assertEqual(arm["focused"], "mmdm_prop_morph", "the morph cell never took the keyboard")
        self.assertEqual(arm["typed"]["keys"], [], "typing into the panel wrote a key")
        self.assertEqual(arm["typed"]["identity"], arm["before"]["identity"], "typing into the panel moved the edit data")
        self.assertEqual(arm["typed"]["undo"], arm["before"]["undo"], "typing into the panel moved the undo depth")
        self.assertEqual(arm["typed"]["candidate"], 1, "typing into the panel held no candidate")
        self.assertAlmostEqual(arm["typed"]["shown"], 0.5, places=6)
        self.assertEqual(arm["confirmed"]["keys"], [], "the panel's Enter wrote a key")
        self.assertEqual(arm["confirmed"]["identity"], arm["before"]["identity"], "the panel's Enter moved the edit data")
        self.assertEqual(arm["landed"]["keys"], [arm["landed"]["frame"]],
                         "the viewport's Return wrote no key at this frame")
        self.assertAlmostEqual(arm["landed"]["shown"], 0.5, places=6)
        self.assertEqual(arm["landed"]["candidate"], 0, "the candidate survived the key")

    def test_the_window_arm_is_what_the_operator_arm_says(self):
        landed = on_a_host_with_no_window()["landed"]
        arm = on_a_real_window()
        self.assertEqual(arm["landed"]["keys"], [0], "the window landed the key on another frame than the operator arm")
        self.assertAlmostEqual(arm["landed"]["shown"], landed["edit_morph"]["shown"], places=6)


if __name__ == "__main__":
    unittest.main()
