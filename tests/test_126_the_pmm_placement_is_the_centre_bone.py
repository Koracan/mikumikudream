#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""A model stands where its centre bone's own key says: the .pmm's centre track is imported as motion and the
project's instance transform stays identity."""
import json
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
import tracks  # noqa: E402

CENTRE = "\u30bb\u30f3\u30bf\u30fc"
BONES = ["全ての親", "アンカー", "ブロック"]
TOLERANCE = 1e-6
FIRST_AT = (1.5, 2.5, -3.5)
FIRST_TURN = (0.0, 0.0, 0.0, 1.0)
SECOND_AT = (-4.0, 0.5, 6.0)
SECOND_TURN = (0.0, -0.6, 0.0, -0.8)
FIRST_KEY = (10, (2.5, 3.5, -2.5), FIRST_TURN)
SECOND_KEY = (20, (-9.5, 1.5, 15.5), SECOND_TURN)

def _project(name):
    return os.path.join(support.TMP, name)


def _model(name, at, turn, key=None):
    model = pmm_bytes.Model(os.path.join(ROOT, "assets", "fixtures", name), name=name,
                            bone_names=BONES + [CENTRE], morph_names=[])
    model.bone_initial(CENTRE, translation=at, rotation=turn)
    if key is not None:
        model.bone(CENTRE, key[0], translation=key[1], rotation=key[2])
    return model


def _arms():
    places = pmm_bytes.Project()
    places.model(_model("single-joint-pendulum.pmx", FIRST_AT, FIRST_TURN, FIRST_KEY))
    places.model(_model("collision-pair.pmx", SECOND_AT, SECOND_TURN, SECOND_KEY))
    return [{"pmm": support.pmm_file("places.pmm", places), "project": _project("places.project.json")}]


_CACHE = {}


def the_run():
    if "reading" not in _CACHE:
        arms = _arms()
        run = support.import_arms(arms)
        if run.reading is None:
            raise AssertionError("the driver printed no reading (rc=%d): %s" % (run.code, support.fold(run.text)))
        _CACHE["reading"] = {"arms": run.reading["arms"], "project": support.read_project(arms[0]["project"]),
                             "file": arms[0]["pmm"]}
    return _CACHE["reading"]


def _close(one, other, tolerance=TOLERANCE):
    return len(one) == len(other) and all(abs(a - b) <= tolerance for a, b in zip(one, other))


def _identity(transform):
    return _close(transform["translation"], (0.0, 0.0, 0.0), 1e-9) and \
        _close(transform["rotation"], (0.0, 0.0, 0.0, 1.0), 1e-9)


def _rows(model):
    return {row[1]: (row[2], row[3]) for row in tracks.bone_key_rows(model) if row[0] == CENTRE}


def places_problems(reading):
    problems = []
    project = reading["project"]
    models = project["scene"]["models"]
    if len(models) != 2:
        problems.append("the file names two models and the project holds %d" % len(models))
        return problems
    for index, model in enumerate(models):
        if not _identity(model["transform"]):
            problems.append("model %d carries the instance transform %r; a .pmm's place is its centre bone key"
                            % (index, model["transform"]))
    references = [os.path.basename(model["reference"]) for model in models]
    if references != ["single-joint-pendulum.pmx", "collision-pair.pmx"]:
        problems.append("the models are %r, not the file's own order" % (references,))
    if reading["arms"][0]["state"]["instances"] != 2:
        problems.append("two models landed and the scene counts %d"
                        % (reading["arms"][0]["state"]["instances"],))
    document = reading.get("document") or pmm.load(reading["file"])
    wanted = ([(0, FIRST_AT, FIRST_TURN), (FIRST_KEY[0], FIRST_KEY[1], FIRST_KEY[2])],
              [(0, SECOND_AT, SECOND_TURN), (SECOND_KEY[0], SECOND_KEY[1], SECOND_KEY[2])])
    for index, rows in enumerate(wanted):
        got = _rows(document.models[index])
        for frame, translation, rotation in rows:
            if frame not in got:
                problems.append("model %d writes no centre key at frame %d" % (index, frame))
                continue
            if not _close(got[frame][0], translation):
                problems.append("model %d writes the centre key at frame %d at %r instead of the file's %r"
                                % (index, frame, got[frame][0], translation))
            if not _close(got[frame][1], rotation):
                problems.append("model %d writes the centre key at frame %d as %r instead of the file's %r"
                                % (index, frame, got[frame][1], rotation))
    return problems



def doctored(changes):
    import copy
    reading = copy.deepcopy(the_run())
    changes(reading)
    return reading


class ThePlaceIsTheCentreKeyTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.reading = the_run()

    def test_two_models_keep_their_own_places(self):
        problems = places_problems(self.reading)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[PMM] places: %r" % ([(model["reference"], model["transform"])
                                      for model in self.reading["project"]["scene"]["models"]],))
        print("[PMM] centre rows: %r" % ([_rows(pmm.load(self.reading["file"]).models[index])
                                          for index in (0, 1)],))



class TheDoctoredReadingsGoRedTest(unittest.TestCase):

    def setUp(self):
        self.assertEqual(places_problems(the_run()), [], "the control reading is not green")

    def test_an_instance_transform_that_carries_the_place_is_red(self):
        def carry(reading):
            reading["project"]["scene"]["models"][1]["transform"] = {"translation": list(SECOND_AT),
                                                                   "rotation": list(SECOND_TURN)}

        problems = places_problems(doctored(carry))
        self.assertTrue(problems, "a project that places a model through its instance transform was accepted")
        self.assertIn("instance transform", " ".join(problems))
        print("[PMM] counter-proof (instance transform): %s" % problems[0][:200])

    def test_a_centre_key_rebased_onto_the_first_one_is_red(self):
        def rebase(reading):
            document = pmm.load(reading["file"])
            for key in document.models[1].bone_keys:
                key.translation = tuple(value - anchor for value, anchor in zip(key.translation, SECOND_AT))
            reading["document"] = document

        problems = places_problems(doctored(rebase))
        self.assertTrue(problems, "a centre track rebased onto the first key was accepted")
        self.assertIn("instead of the file", " ".join(problems))
        print("[PMM] counter-proof (rebased centre key): %s" % problems[0][:200])

    def test_two_models_in_the_wrong_order_are_red(self):
        def swap(reading):
            reading["project"]["scene"]["models"].reverse()

        problems = places_problems(doctored(swap))
        self.assertTrue(problems, "a project whose models stand in another order was accepted")
        self.assertIn("order", " ".join(problems))
        print("[PMM] counter-proof (models swapped): %s" % problems[0][:200])


if __name__ == "__main__":
    unittest.main(verbosity=2)
