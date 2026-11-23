#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""The motion of a .pmm lands with its interpolation curves, its morph weights and its IK switches; a bone name the
VMD cannot hold is counted before the track is written."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools"), os.path.join(ROOT, "plugins", "mmd_pmm")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import pmm  # noqa: E402
import pmm_bytes  # noqa: E402
import pmm_import_support as support  # noqa: E402
import vmd  # noqa: E402

MODEL = os.path.join(ROOT, "assets", "fixtures", "collision-pair.pmx")
BONES = ["全ての親", "アンカー", "ブロック"]
MORPH = "にっこり"
LONG = "とても長い名前の骨"
CURVE = (10, 20, 30, 40)
OTHER = (5, 6, 7, 8)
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

    long_names = pmm_bytes.Project()
    long_model = pmm_bytes.Model(MODEL, name="long", bone_names=BONES + [LONG], morph_names=[])
    long_model.bone("ブロック", 5, translation=(1.0, 0.0, 0.0), curves=OTHER)
    long_model.bone(LONG, 5, translation=(2.0, 0.0, 0.0))
    long_names.model(long_model)

    arms = [{"pmm": support.pmm_file("motion.pmm", motion), "project": _project("motion.project.json")},
            {"pmm": support.pmm_file("ik.pmm", switches), "project": _project("ik.project.json")},
            {"pmm": support.pmm_file("long.pmm", long_names), "project": _project("long.project.json")}]
    return arms


_CACHE = {}


def the_run():
    if "reading" not in _CACHE:
        run = support.import_arms(_arms())
        if run.reading is None:
            raise AssertionError("the driver printed no reading (rc=%d): %s" % (run.code, support.fold(run.text)))
        projects = {name: support.read_project(_project(name + ".project.json"))
                    for name in ("motion", "ik", "long")}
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
        wanted = {"bone_keys": 4, "morph_keys": 3, "ik_keys": 0, "max_key_frame": 20}
        for name, count in wanted.items():
            if data.get(name) != count:
                problems.append("the answer says %s=%r while the file carries %d" % (name, data.get(name), count))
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


def long_name_problems(reading):
    problems = []
    arm = reading["arms"][2]
    said = arm["printed"] + "".join(arm["said"])
    if "1 bone name" not in said:
        problems.append("the line counts no bone name over the field: %r" % (said,))
    if MODEL not in said:
        problems.append("the line does not name the model: %r" % (said,))
    motion = reading["projects"]["long"]["scene"]["models"][0]["motion"]
    tracks = {track["name"]: track for track in motion["bone_tracks"]}
    if "ブロック" in tracks and support.frames(tracks["ブロック"]) != [0, 5]:
        problems.append("the key of the bone that fits the field did not land: %r"
                        % (support.frames(tracks["ブロック"]),))
    cut = vmd.cut(LONG, vmd.NAME_BYTES)
    if len(cut) > vmd.NAME_BYTES:
        problems.append("the cut name is %d bytes wide" % (len(cut),))
    if cut != vmd.encoded(LONG)[:len(cut)]:
        problems.append("the cut name is not a prefix of the whole name")
    half = vmd.cut("あ" * 8, vmd.NAME_BYTES)
    if len(half) != 14:
        problems.append("eight two-byte characters cut to 15 bytes give %d bytes, not 14" % (len(half),))
    return problems


def all_problems(reading):
    return motion_problems(reading) + ik_problems(reading) + long_name_problems(reading)


def doctored(changes):
    import copy
    reading = copy.deepcopy(the_run())
    changes(reading)
    return reading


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

    def test_a_bone_name_the_field_cannot_hold_is_counted(self):
        problems = long_name_problems(self.reading)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[PMM] long names: %r" % ((self.reading["arms"][2]["printed"]
                                         + "".join(self.reading["arms"][2]["said"])).strip(),))


class TheRealProjectKeepsItsMotionTest(unittest.TestCase):

    def test_the_fixture_motion_counts_and_a_sample_key(self):
        fixture = support.real_fixture()
        if fixture is None:
            self.skipTest(support.fixture_skip_reason())
        run = support.import_arms([{"pmm": fixture, "project": _project("fixture.project.json")}])
        arm = run.arm(0)
        self.assertIsNone(arm["failure"], arm["failure"])
        document = pmm.load(fixture)
        model = document.models[0]
        project = support.read_project(_project("fixture.project.json"))
        motion = project["scene"]["models"][0]["motion"]
        bone_tracks = {track["name"]: track for track in motion["bone_tracks"]}
        problems = []
        wanted_bones = len(model.initial_bone_keys) + len(model.bone_keys)
        got_bones = sum(len(track["keys"]) for track in bone_tracks.values())
        if got_bones != wanted_bones:
            problems.append("the file carries %d bone keys and the project holds %d" % (wanted_bones, got_bones))
        wanted_morphs = len(model.initial_morph_keys) + len(model.morph_keys)
        got_morphs = sum(len(track["keys"]) for track in motion["morph_tracks"])
        if got_morphs != wanted_morphs:
            problems.append("the file carries %d morph keys and the project holds %d" % (wanted_morphs, got_morphs))
        answers = _call(arm, "open_motion")
        if not answers:
            problems.append("the model's motion was never opened")
        else:
            data = answers[0]["data"]
            for name, count in (("bone_keys", wanted_bones), ("morph_keys", wanted_morphs), ("ik_keys", 10)):
                if data.get(name) != count:
                    problems.append("the answer says %s=%r while the file carries %d" % (name, data.get(name), count))
        if arm["state"]["max_key_frame"] != model.last_frame:
            problems.append("the last key sits at %r while the file's last frame is %d"
                            % (arm["state"]["max_key_frame"], model.last_frame))
        sample_bone = "上半身"
        index = model.bone_names.index(sample_bone)
        regular = [key for key in model.bone_keys if key.frame > 0]
        total = len(model.initial_bone_keys)
        everything = model.initial_bone_keys + model.bone_keys
        picked = None
        for key in regular:
            walk = key.previous
            last = 0
            while 0 < walk < len(everything) and walk != last:
                last = walk
                walk = everything[walk].previous
            if last == index:
                picked = key
                break
        if picked is None:
            problems.append("no regular key of %r was found in the file" % (sample_bone,))
        else:
            track = bone_tracks.get(sample_bone)
            if track is None:
                problems.append("the project holds no %r track" % (sample_bone,))
            else:
                key = support.key_at(track, picked.frame)
                if key is None:
                    problems.append("%r carries no key at frame %d" % (sample_bone, picked.frame))
                else:
                    if not _close(key["translation"], picked.translation):
                        problems.append("the key at frame %d carries translation %r while the file says %r"
                                        % (picked.frame, key["translation"], picked.translation))
                    if not _close(key["rotation"], picked.rotation):
                        problems.append("the key at frame %d carries rotation %r while the file says %r"
                                        % (picked.frame, key["rotation"], picked.rotation))
                    curves = [list(curve.as_tuple()) for curve in picked.curves]
                    if [key["ix"], key["iy"], key["iz"], key["irotation"]] != curves:
                        problems.append("the key at frame %d carries the curves %r while the file says %r"
                                        % (picked.frame, [key["ix"], key["iy"], key["iz"], key["irotation"]], curves))
        self.assertEqual(problems, [], "\n".join(problems))
        print("[PMM] fixture motion: bone_keys=%d morph_keys=%d ik_keys=%r max=%r sample=%r@%r"
              % (got_bones, got_morphs, (answers[0]["data"].get("ik_keys") if answers else None),
                 arm["state"]["max_key_frame"], sample_bone, (picked.frame if picked else None)))


class TheDoctoredReadingsGoRedTest(unittest.TestCase):

    def setUp(self):
        self.assertEqual(all_problems(the_run()), [], "the control reading is not green")

    def test_a_key_with_a_linear_curve_is_red(self):
        def flatten(reading):
            track = [one for one in _motion_read(reading)["bone_tracks"] if one["name"] == "ブロック"][0]
            support.key_at(track, 20)["ix"] = [20, 20, 107, 107]

        problems = motion_problems(doctored(flatten))
        self.assertTrue(problems, "a key whose curve was flattened was accepted")
        self.assertIn("curve", " ".join(problems))
        print("[PMM] counter-proof (flat curve): %s" % problems[0][:200])

    def test_an_ik_switch_on_the_wrong_frame_is_red(self):
        def move(reading):
            tracks = {one["name"]: one for one in reading["projects"]["ik"]["scene"]["models"][0]["motion"][
                "ik_tracks"]}
            tracks["アンカー"]["keys"][1]["frame"] = 31

        problems = ik_problems(doctored(move))
        self.assertTrue(problems, "an IK switch that moved a frame was accepted")
        self.assertIn("アンカー", " ".join(problems))
        print("[PMM] counter-proof (ik frame moved): %s" % problems[0][:200])

    def test_a_morph_weight_off_by_one_is_red(self):
        def weight(reading):
            tracks = {one["name"]: one for one in _motion_read(reading)["morph_tracks"]}
            tracks[MORPH]["keys"][1]["weight"] = 0.25

        problems = motion_problems(doctored(weight))
        self.assertTrue(problems, "a morph track with another weight was accepted")
        self.assertIn("morph", " ".join(problems))
        print("[PMM] counter-proof (morph weight): %s" % problems[0][:200])


if __name__ == "__main__":
    unittest.main(verbosity=2)
