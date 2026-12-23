#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""morph 有自己的单键删除门：一帧一条键，其余不动，最后一条带走整条轨道。"""
import json
import os
import subprocess
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
for _path in (TESTS, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import operator_call_support  # noqa: E402
import product_exe  # noqa: E402
import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t92-morph-delete-door")
MMDM = product_exe.cli()
MODEL = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")
MORPH = "\u30c6\u30b9\u30c8\u62bc\u4e0a"

SCRIPT = operator_call_support.prelude() + """
import json
import sys

import mmdm

MODEL, MORPH = sys.argv[1], sys.argv[2]


def identity():
    return call("digest", scope="edit_data")["data"]


def morph_row():
    for row in call("row_model")["data"]:
        if row["kind"] == "morph":
            return row
    return None


def fresh():
    call("new_project")
    call("add_model", path=MODEL)
    call("row_model")


report = {}
fresh()
before_any = identity()
call("motion_set_morph_key", morph=MORPH, frame=10, weight=0.5)
call("motion_set_morph_key", morph=MORPH, frame=20, weight=0.7)
two_keys = morph_row()["key_frames"]
first = call("motion_delete_morph_key", morph=MORPH, frame=10)
after_first = morph_row()["key_frames"]
at_10 = call("motion_morph_key", morph=MORPH, frame=10)["data"]
at_missing = identity()
missing = call("motion_delete_morph_key", morph=MORPH, frame=30)
missing_moved = identity() != at_missing
unknown = call("motion_delete_morph_key", morph="no-such-morph", frame=20)
unknown_moved = identity() != at_missing
last = call("motion_delete_morph_key", morph=MORPH, frame=20)
report["door"] = {"two_keys": two_keys, "after_first": after_first, "at_10": at_10,
                  "after_last": morph_row()["key_frames"],
                  "first": first, "last": last, "missing": missing, "missing_moved": missing_moved,
                  "unknown": unknown, "unknown_moved": unknown_moved,
                  "track_gone": identity() == before_any}

fresh()
call("motion_set_morph_key", morph=MORPH, frame=40, weight=0.4)
call("motion_set_morph_key", morph=MORPH, frame=50, weight=0.6)
selected = call("_select_key", row="model:0/morph:0", frame=40)["data"]
deleted = call("_delete_key")
by_selection = identity()
keys_after_selection = morph_row()["key_frames"]
call("motion_set_morph_key", morph=MORPH, frame=40, weight=0.4)
direct = call("motion_delete_morph_key", morph=MORPH, frame=40)
report["selection"] = {"keys": selected["keys"], "deleted": deleted, "direct": direct,
                       "same_identity": identity() == by_selection,
                       "keys_after_selection": keys_after_selection,
                       "keys_after": morph_row()["key_frames"]}

fresh()
report["bone"] = {"missing": call("motion_delete_key", name="no-such-bone", frame=10)}
report["camera"] = {"missing": call("camera_delete_key", frame=10)}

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

    def test_one_key_goes_and_every_other_stays(self):
        door = self.report["door"]
        self.assertEqual(door["two_keys"], [10, 20], "two keys were not on the frames the script wrote")
        self.assertTrue(door["first"]["ok"], "deleting one of two keys: %r" % (door["first"]["error"],))
        self.assertIsNone(door["first"]["data"], door["first"]["data"])
        self.assertEqual(door["after_first"], [20], "the key that was not named did not stay")
        self.assertEqual(door["at_10"], [], "the named frame still reads a morph key")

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
        self.assertIsNone(door["last"]["data"], door["last"]["data"])
        self.assertEqual(door["after_last"], [], "the morph track still carries key frames")
        self.assertTrue(door["track_gone"], "the value did not come back to the one before the track existed")

    def test_the_selected_key_and_the_door_land_the_same_value(self):
        selection = self.report["selection"]
        self.assertEqual(selection["keys"], 1)
        self.assertTrue(selection["deleted"]["ok"], selection["deleted"]["error"])
        self.assertIsNone(selection["deleted"]["data"], selection["deleted"]["data"])
        self.assertTrue(selection["direct"]["ok"], selection["direct"]["error"])
        self.assertIsNone(selection["direct"]["data"], selection["direct"]["data"])
        self.assertTrue(selection["same_identity"],
                        "_delete_key and the door left different values behind")
        self.assertEqual(selection["keys_after_selection"], [50],
                         "the unselected key did not stay after the selection delete")
        self.assertEqual(selection["keys_after"], [50])

    def test_the_bone_and_camera_doors_kept_their_answer(self):
        self.assertFalse(self.report["bone"]["missing"]["ok"], "the bone door answered a missing key yes")
        self.assertFalse(self.report["camera"]["missing"]["ok"], "the camera door answered a missing key yes")


if __name__ == "__main__":
    unittest.main()
