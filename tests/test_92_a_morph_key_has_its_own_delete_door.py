#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""morph 有自己的单键删除门：一帧一条键，其余不动，最后一条带走整条轨道。"""
import json
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t92-morph-delete-door")
MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
MODEL = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")
MORPH = "\u30c6\u30b9\u30c8\u62bc\u4e0a"

SCRIPT = """
import json
import sys

import mmdm

MODEL, MORPH = sys.argv[1], sys.argv[2]


def call(name, **params):
    try:
        answer = mmdm.invoke_operator(name, **params)
        return {"ok": True, "data": answer.get("data"), "error": ""}
    except BaseException as exc:
        return {"ok": False, "data": None, "error": str(exc)}


def identity():
    return mmdm.invoke_operator("state")["data"]["edit_identity"]


def morph_row():
    for row in mmdm.invoke_operator("row_model")["data"]["rows"]:
        if row["kind"] == "morph":
            return row
    return None


def fresh():
    mmdm.invoke_operator("new_project")
    mmdm.invoke_operator("add_model", path=MODEL)
    mmdm.invoke_operator("row_model")


report = {}
fresh()
before_any = identity()
call("motion_set_morph_key", morph=MORPH, frame=10, weight=0.5)
call("motion_set_morph_key", morph=MORPH, frame=20, weight=0.7)
two_keys = morph_row()["key_frames"]
first = call("motion_delete_morph_key", morph=MORPH, frame=10)
after_first = morph_row()["key_frames"]
at_missing = identity()
missing = call("motion_delete_morph_key", morph=MORPH, frame=30)
missing_moved = identity() != at_missing
unknown = call("motion_delete_morph_key", morph="no-such-morph", frame=20)
unknown_moved = identity() != at_missing
last = call("motion_delete_morph_key", morph=MORPH, frame=20)
report["door"] = {"two_keys": two_keys, "after_first": after_first, "first": first, "last": last,
                  "missing": missing, "missing_moved": missing_moved, "unknown": unknown,
                  "unknown_moved": unknown_moved, "track_gone": identity() == before_any}

fresh()
call("motion_set_morph_key", morph=MORPH, frame=40, weight=0.4)
call("motion_set_morph_key", morph=MORPH, frame=50, weight=0.6)
call("select_key", row="model:0/morph:0", frame=40)
selected = mmdm.invoke_operator("delete_key")["data"]
by_selection = identity()
call("motion_set_morph_key", morph=MORPH, frame=40, weight=0.4)
direct = call("motion_delete_morph_key", morph=MORPH, frame=40)
report["selection"] = {"rows": selected["rows"], "direct": direct, "same_identity": identity() == by_selection,
                       "keys_after": morph_row()["key_frames"]}

fresh()
report["bone"] = {"missing": call("motion_delete_key", bone="no-such-bone", frame=10)}
report["camera"] = {"missing": call("motion_delete_camera_key", frame=10)}

print("REPORT " + json.dumps(report, sort_keys=True))
"""


def run_script():
    path = os.path.join(TMP, "morph-delete-door.py")
    os.makedirs(TMP, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(SCRIPT)
    return subprocess.run([MMDM, "python", path, "--", MODEL, MORPH], capture_output=True, text=True,
                          encoding="utf-8", errors="replace")


def table():
    done = subprocess.run([MMDM, "--api-json"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    return json.loads(done.stdout)


class TheMorphDeleteDoor(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        done = run_script()
        if done.returncode != 0:
            raise AssertionError("the script did not run (rc=%d): %s"
                                 % (done.returncode, (done.stderr or done.stdout)[-1500:]))
        report = None
        for line in (done.stdout or "").splitlines():
            if line.startswith("REPORT "):
                report = json.loads(line[len("REPORT "):])
        if report is None:
            raise AssertionError("the script printed no report: %s" % (done.stderr or done.stdout)[-1500:])
        cls.report = report
        cls.table = table()

    def declared(self, name):
        found = [one for one in self.table["operators"] if one["name"] == name]
        self.assertEqual(len(found), 1, "%s is not exactly once in the table" % name)
        return found[0]

    def test_the_door_is_in_the_table_and_visible(self):
        door = self.declared("motion_delete_morph_key")
        self.assertTrue(door["visible"], "the morph delete door is not visible")
        params = ["%s:%s:%d" % (param["name"], param["type"], 1 if param["required"] else 0)
                  for param in door["params"]]
        self.assertEqual(params, ["morph:text:1", "frame:integer:1"])
        self.assertEqual([field["name"] for field in door["data"]["fields"]], ["morph", "frame", "keys_left"])

    def test_one_key_goes_and_every_other_stays(self):
        door = self.report["door"]
        self.assertEqual(door["two_keys"], [10, 20], "two keys were not on the frames the script wrote")
        self.assertTrue(door["first"]["ok"], "deleting one of two keys: %r" % (door["first"]["error"],))
        self.assertEqual(door["after_first"], [20], "the key that was not named did not stay")
        self.assertEqual(door["first"]["data"]["keys_left"], 1)
        self.assertEqual(door["first"]["data"]["morph"], MORPH)
        self.assertEqual(door["first"]["data"]["frame"], 10)

    def test_a_frame_with_no_key_is_refused_by_name_and_writes_nothing(self):
        door = self.report["door"]
        self.assertFalse(door["missing"]["ok"], "a frame with no key was answered yes")
        self.assertIn("motion_delete_morph_key", door["missing"]["error"])
        self.assertFalse(door["missing_moved"], "a refused deletion moved the edit data")
        self.assertFalse(door["unknown"]["ok"], "a morph the model does not carry was answered yes")
        self.assertFalse(door["unknown_moved"], "a refused deletion moved the edit data")

    def test_the_last_key_takes_the_whole_track_away(self):
        door = self.report["door"]
        self.assertTrue(door["last"]["ok"], "deleting the last key: %r" % (door["last"]["error"],))
        self.assertEqual(door["last"]["data"]["keys_left"], 0)
        self.assertTrue(door["track_gone"], "the value did not come back to the one before the track existed")

    def test_the_selected_key_and_the_door_land_the_same_value(self):
        selection = self.report["selection"]
        self.assertEqual([row["kind"] for row in selection["rows"]], ["morph"])
        self.assertTrue(selection["direct"]["ok"], selection["direct"]["error"])
        self.assertEqual(selection["direct"]["data"]["keys_left"], 1)
        self.assertTrue(selection["same_identity"],
                        "delete_key and the door left different values behind")
        self.assertEqual(selection["keys_after"], [50])

    def test_the_bone_and_camera_doors_kept_their_answer(self):
        self.assertEqual([field["name"] for field in self.declared("motion_delete_key")["data"]["fields"]],
                         ["bone", "frame", "keys_left"])
        self.assertEqual([field["name"] for field in self.declared("motion_delete_camera_key")["data"]["fields"]],
                         ["frame", "keys_left"])
        self.assertFalse(self.report["bone"]["missing"]["ok"], "the bone door answered a missing key yes")
        self.assertFalse(self.report["camera"]["missing"]["ok"], "the camera door answered a missing key yes")


if __name__ == "__main__":
    unittest.main()
