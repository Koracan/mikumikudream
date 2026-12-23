#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""The motion of a .pmm lands with its interpolation curves, its morph weights and its IK switches; a bone name the
VMD cannot hold is counted before the track is written."""
import os
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
for _path in (TESTS, os.path.join(ROOT, "tools"), os.path.join(ROOT, "plugins")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from mmd_pmm import pmm  # noqa: E402
import pmm_bytes  # noqa: E402
import pmm_import_support as support  # noqa: E402

MODEL = os.path.join(ROOT, "assets", "fixtures", "collision-pair.pmx")
BONES = ["全ての親", "アンカー", "ブロック"]
MORPH = "にっこり"
CURVE = (10, 20, 30, 40)
TRANSLATION = (0.5, 1.5, 0.25)
ROTATION = (0.1, 0.2, 0.3, 0.9273619)
TOLERANCE = 1e-5


def _project(name):
    return os.path.join(support.TMP, name)


def _model(name):
    return pmm_bytes.Model(MODEL, name=name, bone_names=list(BONES), morph_names=[MORPH])


def _arms():
    motion = pmm_bytes.Project()
    moving = _model("motion")
    moving.bone_initial("アンカー", translation=(0.0, 1.0, 0.0))
    moving.bone("ブロック", 20, translation=TRANSLATION, rotation=ROTATION, curves=CURVE)
    moving.morph_initial(MORPH, 0.0)
    moving.morph(MORPH, 10, 0.5)
    moving.morph(MORPH, 20, 1.0)
    motion.model(moving)

    switches = pmm_bytes.Project()
    sw = pmm_bytes.Model(MODEL, name="ik", bone_names=list(BONES), morph_names=[], constraints=[1, 2])
    sw.model_key(30, True, [True, False])
    sw.model_key(60, True, [False, True])
    switches.model(sw)

    arms = [{"pmm": support.pmm_file("motion.pmm", motion), "project": _project("motion.project.json")},
            {"pmm": support.pmm_file("ik.pmm", switches), "project": _project("ik.project.json")}]
    return arms


_CACHE = {}


def the_run():
    if "reading" not in _CACHE:
        run = support.import_arms(_arms())
        if run.reading is None:
            raise AssertionError("the driver printed no reading (rc=%d): %s" % (run.code, support.fold(run.text)))
        projects = {name: support.read_project(_project(name + ".project.json"))
                    for name in ("motion", "ik")}
        _CACHE["reading"] = {"arms": run.reading["arms"], "projects": projects}
    return _CACHE["reading"]


def _motion_read(reading):
    return reading["projects"]["motion"]["scene"]["models"][0]["motion"]


def _call(arm, name):
    return [entry for entry in arm["calls"] if entry["name"] == name]


def _close(one, other):
    return len(one) == len(other) and all(abs(a - b) <= TOLERANCE for a, b in zip(one, other))


def motion_problems(reading):
    problems = []
    arm = reading["arms"][0]
    motion = _motion_read(reading)
    tracks = {track["name"]: track for track in motion["bone_tracks"]}
    if "ブロック" not in tracks:
        problems.append("the file carries a key for ブロック and the project holds no such track")
        return problems
    track = tracks["ブロック"]
    if support.frames(track) != [0, 20]:
        problems.append("ブロック carries keys at frames %r while the file carries them at 0 and 20"
                        % (support.frames(track),))
    else:
        key = support.key_at(track, 20)
        if not _close(key["translation"], TRANSLATION):
            problems.append("the key at frame 20 carries translation %r while the file says %r"
                            % (key["translation"], TRANSLATION))
        if not _close(key["rotation"], ROTATION):
            problems.append("the key at frame 20 carries rotation %r while the file says %r"
                            % (key["rotation"], ROTATION))
        if key["ix"] != list(CURVE):
            problems.append("the key at frame 20 carries the x curve %r while the file says %r"
                            % (key["ix"], CURVE))
        initial = support.key_at(track, 0)
        if initial["ix"] != [20, 20, 107, 107]:
            problems.append("the initial key's curve is %r, not the one the file carries" % (initial["ix"],))
    morphs = {track["name"]: track for track in motion["morph_tracks"]}
    if MORPH not in morphs:
        problems.append("the file carries morph keys and the project holds no %r track" % (MORPH,))
    else:
        weights = [(key["frame"], key["weight"]) for key in morphs[MORPH]["keys"]]
        if weights != [(0, 0.0), (10, 0.5), (20, 1.0)]:
            problems.append("the morph track carries %r" % (weights,))
    answers = _call(arm, "open_motion")
    if len(answers) != 1:
        problems.append("%d open_motion calls for one model" % (len(answers),))
    else:
        data = answers[0]["data"]
        wanted = {"bone_keys": 4, "morph_keys": 3, "ik_keys": 0}
        for name, count in wanted.items():
            if data.get(name) != count:
                problems.append("the answer says %s=%r while the file carries %d" % (name, data.get(name), count))
        if arm.get("timeline", {}).get("max_key_frame") != 20:
            problems.append("the scene's last key sits at %r while the file carries 20"
                            % (arm.get("timeline", {}).get("max_key_frame"),))
    return problems


def ik_problems(reading):
    problems = []
    arm = reading["arms"][1]
    motion = reading["projects"]["ik"]["scene"]["models"][0]["motion"]
    tracks = {track["name"]: track for track in motion["ik_tracks"]}
    wanted = {"アンカー": [(0, True), (30, True), (60, False)],
              "ブロック": [(0, True), (30, False), (60, True)]}
    for name, keys in wanted.items():
        if name not in tracks:
            problems.append("the file switches %r and the project holds no such IK track" % (name,))
            continue
        got = [(key["frame"], key["enabled"]) for key in tracks[name]["keys"]]
        if got != keys:
            problems.append("the %r track carries %r while the file says %r" % (name, got, keys))
    answers = _call(arm, "open_motion")
    if not answers:
        problems.append("the model's motion was never opened")
    elif answers[0]["data"].get("ik_keys") != 6:
        problems.append("the answer counts %r IK keys while the file carries six (three records of two switches)"
                        % (answers[0]["data"].get("ik_keys"),))
    return problems


class TheMotionLandsTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.reading = the_run()

    def test_bone_keys_land_with_their_values_and_curves(self):
        problems = motion_problems(self.reading)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[PMM] motion: %r" % ([entry["data"] for entry in self.reading["arms"][0]["calls"] if entry["name"] == "open_motion"],))

    def test_the_ik_switches_land_on_their_frames(self):
        problems = ik_problems(self.reading)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[PMM] ik: %r" % ({track["name"]: [(key["frame"], key["enabled"]) for key in track["keys"]]
                                 for track in self.reading["projects"]["ik"]["scene"]["models"][0]["motion"][
                                     "ik_tracks"]},))

if __name__ == "__main__":
    unittest.main(verbosity=2)
