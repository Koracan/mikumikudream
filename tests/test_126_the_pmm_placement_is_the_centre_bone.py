#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""A model keeps the place the .pmm gives it: the centre bone's initial key becomes the instance transform verbatim,
the centre track is written relative to it, and a model whose transform is refused is named and left out."""
import os
import struct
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
import tracks  # noqa: E402

SECOND = os.path.join(ROOT, "assets", "fixtures", "collision-pair.pmx")
BONES = ["全ての親", "アンカー", "ブロック"]
TOLERANCE = 1e-6
FIRST_AT = (1.5, 2.5, -3.5)
FIRST_TURN = (0.0, 0.0, 0.0, 1.0)
SECOND_AT = (-4.0, 0.5, 6.0)
SECOND_TURN = (0.0, -0.6, 0.0, -0.8)
SPIN = (0.70710678, 0.0, 0.0, 0.70710678)


def _project(name):
    return os.path.join(support.TMP, name)


def _placed(name, at, turn, keys=()):
    model = pmm_bytes.Model(os.path.join(ROOT, "assets", "fixtures", name), name=name, bone_names=BONES + ["センター"])
    model.bone_initial("センター", translation=at, rotation=turn)
    for frame, translation, rotation in keys:
        model.bone("センター", frame, translation=translation, rotation=rotation)
    return model


def _arms():
    placed = pmm_bytes.Project()
    placed.model(_placed("single-joint-pendulum.pmx", FIRST_AT, FIRST_TURN,
                         [(10, (2.5, 3.5, -2.5), FIRST_TURN)]))
    placed.model(_placed("collision-pair.pmx", SECOND_AT, SECOND_TURN,
                         [(20, (-9.5, 1.5, 15.5), tracks._quaternion(SECOND_TURN, SPIN))]))

    refused = pmm_bytes.Project()
    refused.model(_placed("single-joint-pendulum.pmx", (10.0, 0.0, 0.0), FIRST_TURN))
    refused.model(_placed("collision-pair.pmx", (float("nan"), 0.0, 0.0), FIRST_TURN))

    arms = [{"pmm": support.pmm_file("placed.pmm", placed), "project": _project("placed.project.json")},
            {"pmm": support.pmm_file("refused.pmm", refused), "project": _project("refused.project.json")}]
    return arms, {"placed": support.relative_model(os.path.join(ROOT, "assets", "fixtures",
                                                                "single-joint-pendulum.pmx"))}


_CACHE = {}


def the_run():
    if "reading" not in _CACHE:
        arms, extra = _arms()
        run = support.import_arms(arms)
        if run.reading is None:
            raise AssertionError("the driver printed no reading (rc=%d): %s" % (run.code, support.fold(run.text)))
        _CACHE["reading"] = {
            "arms": run.reading["arms"],
            "projects": {name: support.read_project(_project(name + ".project.json")) for name in ("placed", "refused")},
            "files": {"placed": arms[0]["pmm"], "refused": arms[1]["pmm"]},
        }
    return _CACHE["reading"]


def _close(one, other, tolerance=TOLERANCE):
    return len(one) == len(other) and all(abs(a - b) <= tolerance for a, b in zip(one, other))


def placement_problems(reading):
    problems = []
    arm = reading["arms"][0]
    project = reading["projects"]["placed"]
    models = project["scene"]["models"]
    if len(models) != 2:
        problems.append("the file names two models and the project holds %d" % len(models))
        return problems
    wanted = [(FIRST_AT, FIRST_TURN), (SECOND_AT, SECOND_TURN)]
    for index, (translation, rotation) in enumerate(wanted):
        transform = models[index]["transform"]
        if not _close(transform["translation"], translation):
            problems.append("model %d stands at %r while the file puts it at %r"
                            % (index, transform["translation"], translation))
        if not _close(transform["rotation"], rotation):
            problems.append("model %d turns by %r while the file says %r"
                            % (index, transform["rotation"], rotation))
    references = [os.path.basename(model["reference"]) for model in models]
    if references != ["single-joint-pendulum.pmx", "collision-pair.pmx"]:
        problems.append("the models are %r, not the file's own order" % (references,))
    if arm["state"]["instances"] != 2:
        problems.append("two models landed and the scene counts %d" % (arm["state"]["instances"],))
    return problems


def _rows(model):
    rows = [row for row in tracks.bone_key_rows(model) if row[0] == "センター"]
    return {row[1]: (row[2], row[3]) for row in rows}


def relative_problems(reading):
    problems = []
    document = reading.get("documents", {}).get("placed")
    if document is None:
        document = pmm.load(reading["files"]["placed"])
    rows = _rows(document.models[1])
    if sorted(rows) != [0, 20]:
        problems.append("the centre track carries frames %r instead of 0 and 20" % (sorted(rows),))
        return problems
    expected = {0: ((0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0)),
                20: ((-5.5, 1.0, 9.5), SPIN)}
    for frame, (translation, rotation) in expected.items():
        if not _close(rows[frame][0], translation):
            problems.append("the centre key at frame %d is written at %r instead of %r"
                            % (frame, rows[frame][0], translation))
        if not _close(rows[frame][1], rotation):
            problems.append("the centre key at frame %d is written as %r instead of %r"
                            % (frame, rows[frame][1], rotation))
    first = _rows(document.models[0])
    if not _close(first[10][0], (1.0, 1.0, 1.0)):
        problems.append("a model whose centre stands at frame 0 keeps a key written %r" % (first[10][0],))
    return problems


def refusal_problems(reading):
    problems = []
    arm = reading["arms"][1]
    project = reading["projects"]["refused"]
    models = project["scene"]["models"]
    if arm["state"]["instances"] != 1 or len(models) != 1:
        problems.append("one of two placements is refused and the scene holds %d model(s)" % (len(models),))
    elif os.path.basename(models[0]["reference"]) != "single-joint-pendulum.pmx":
        problems.append("the model that survived is %r" % (models[0]["reference"],))
    said = arm["printed"] + "".join(arm["said"])
    if "its transform was refused" not in said:
        problems.append("nothing says the transform was refused: %r" % (said,))
    if "collision-pair.pmx" not in said:
        problems.append("the refused model is not named: %r" % (said,))
    if "single-joint-pendulum.pmx" in said:
        problems.append("the model that landed is reported as left out: %r" % (said,))
    return problems


def all_problems(reading):
    return placement_problems(reading) + relative_problems(reading) + refusal_problems(reading)


def doctored(changes):
    import copy
    reading = copy.deepcopy({key: value for key, value in the_run().items() if key != "files"})
    reading["files"] = the_run()["files"]
    changes(reading)
    return reading


class ThePlacementLandsTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.reading = the_run()

    def test_each_model_keeps_the_place_the_file_gives_it(self):
        problems = placement_problems(self.reading)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[PMM] placed: %r" % ([(model["reference"], model["transform"])
                                      for model in self.reading["projects"]["placed"]["scene"]["models"]],))

    def test_the_centre_track_is_written_relative_to_the_placement(self):
        problems = relative_problems(self.reading)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[PMM] centre rows: %r" % (_rows(pmm.load(self.reading["files"]["placed"]).models[1]),))

    def test_a_refused_transform_leaves_the_model_out_by_name(self):
        problems = refusal_problems(self.reading)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[PMM] refused: %r" % ((self.reading["arms"][1]["printed"]
                                      + "".join(self.reading["arms"][1]["said"])).strip(),))


class TheRealProjectStandsWhereItsCentreSaysTest(unittest.TestCase):

    def test_the_fixtures_centre_becomes_the_transform_and_a_relative_track(self):
        fixture = support.real_fixture()
        if fixture is None:
            self.skipTest(support.fixture_skip_reason())
        run = support.import_arms([{"pmm": fixture, "project": _project("fixture.project.json")}])
        arm = run.arm(0)
        self.assertIsNone(arm["failure"], arm["failure"])
        document = pmm.load(fixture)
        model = document.models[0]
        centre = model.initial_bone_keys[model.bone_index(tracks.CENTRE)]
        project = support.read_project(_project("fixture.project.json"))
        problems = []
        transform = project["scene"]["models"][0]["transform"]
        if not _close(transform["translation"], centre.translation):
            problems.append("the instance stands at %r while the file's centre sits at %r"
                            % (transform["translation"], centre.translation))
        if not _close(transform["rotation"], centre.rotation):
            problems.append("the instance turns by %r while the file's centre turns by %r"
                            % (transform["rotation"], centre.rotation))
        motion = project["scene"]["models"][0]["motion"]
        track = [one for one in motion["bone_tracks"] if one["name"] == tracks.CENTRE]
        if not track:
            problems.append("the project holds no %r track" % (tracks.CENTRE,))
        else:
            keys = track[0]["keys"]
            zero = support.key_at(track[0], 0)
            if not _close(zero["translation"], (0.0, 0.0, 0.0)) or not _close(zero["rotation"], (0.0, 0.0, 0.0, 1.0)):
                problems.append("the centre key at frame 0 is %r/%r, not the identity the transform carries"
                                % (zero["translation"], zero["rotation"]))
            initial, regular = tracks.bone_tracks(model)[model.bone_index(tracks.CENTRE)]
            regular = sorted(regular, key=lambda one: one.frame)
            if not regular:
                problems.append("the file carries no regular centre key")
            else:
                sample = regular[0]
                landed = support.key_at(track[0], sample.frame)
                if landed is None:
                    problems.append("the project carries no centre key at frame %d" % (sample.frame,))
                else:
                    wanted = tuple(value - anchor for value, anchor in zip(sample.translation, centre.translation))
                    if not _close(landed["translation"], wanted):
                        problems.append("the centre key at frame %d is written at %r instead of %r"
                                        % (sample.frame, landed["translation"], wanted))
                    wanted_turn = tracks._quaternion(tracks._conjugate(centre.rotation), sample.rotation)
                    if not _close(landed["rotation"], wanted_turn, 1e-5):
                        problems.append("the centre key at frame %d is written as %r instead of %r"
                                        % (sample.frame, landed["rotation"], wanted_turn))
                print("[PMM] fixture centre: transform=%r keys=%d first=%d"
                      % (transform, len(keys), sample.frame))
        self.assertEqual(problems, [], "\n".join(problems))


class TheDoctoredReadingsGoRedTest(unittest.TestCase):

    def setUp(self):
        self.assertEqual(all_problems(the_run()), [], "the control reading is not green")

    def test_a_transform_that_lost_its_translation_is_red(self):
        def flatten(reading):
            reading["projects"]["placed"]["scene"]["models"][1]["transform"]["translation"] = [0, 0, 0]

        problems = placement_problems(doctored(flatten))
        self.assertTrue(problems, "a model that lost its place was accepted")
        self.assertIn("stands at", " ".join(problems))
        print("[PMM] counter-proof (place lost): %s" % problems[0][:200])

    def test_a_centre_track_that_keeps_the_absolute_key_is_red(self):
        def absolute(reading):
            document = pmm.load(reading["files"]["placed"])
            for key in document.models[1].bone_keys:
                key.translation = tuple(value + anchor for value, anchor in zip(key.translation, SECOND_AT))
                key.rotation = tracks._quaternion(SECOND_TURN, key.rotation)
            reading["documents"] = {"placed": document}

        problems = relative_problems(doctored(absolute))
        self.assertTrue(problems, "a centre track written in absolute coordinates was accepted")
        self.assertIn("centre key", " ".join(problems))
        print("[PMM] counter-proof (absolute centre key): %s" % problems[0][:200])

    def test_a_refusal_nobody_reports_is_red(self):
        def quiet(reading):
            reading["arms"][1]["printed"] = ""

        problems = refusal_problems(doctored(quiet))
        self.assertTrue(problems, "a refused transform nobody named was accepted")
        self.assertIn("refused", " ".join(problems))
        print("[PMM] counter-proof (silent refusal): %s" % problems[0][:200])


if __name__ == "__main__":
    unittest.main(verbosity=2)
