#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""A .pmm becomes the scene: its models in file order through their own files, its camera track from the start camera
the file keeps beside the keyframes it counts, its physics switch, and an empty project path on a dirty session; a path
nobody can read and a .pmd are named and skipped; a project a machine with another ANSI code page wrote still finds its
model."""
import os
import shutil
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

SECOND = os.path.join(ROOT, "assets", "fixtures", "two-material-faces.pmx")
MISSING = "models/not-here.pmx"
PMD = "stage.pmd"
CURVES = (10, 20, 30, 40)
START_CURVES = (11, 12, 13, 14)
START_CAMERA = dict(distance=-33.0, look_at=(7.0, 8.0, 9.0), angle=(0.05, 0.06, 0.07), curves=START_CURVES, fov=37)
ELSEWHERE = "雨竹"


def _project(name):
    return os.path.join(support.TMP, name)


def _elsewhere_model():
    copy = os.path.join(support.TMP, ELSEWHERE + ".pmx")
    shutil.copyfile(support.PENDULUM, copy)
    return support.relative_model(copy)


def _arms():
    two = pmm_bytes.Project(width=16, height=9)
    first = pmm_bytes.Model(support.PENDULUM, name="first", bone_names=["全ての親"])
    second = pmm_bytes.Model(support.relative_model(SECOND), name="second", bone_names=["全ての親"])
    two.model(first)
    two.model(second)

    naming = pmm_bytes.Project(width=4, height=3, physics=0)
    naming.model(pmm_bytes.Model(MISSING, name="gone", bone_names=["全ての親"]))
    naming.model(pmm_bytes.Model(PMD, name="pmd", bone_names=["全ての親"]))
    naming.model(pmm_bytes.Model(support.PENDULUM, name="here", bone_names=["全ての親"]))

    camera = pmm_bytes.Project(width=16, height=9, physics=2)
    camera.model(pmm_bytes.Model(support.PENDULUM, name="one", bone_names=["全ての親"]))
    camera.camera_initial(**START_CAMERA)
    camera.camera(3, distance=-42.0, look_at=(1.0, 2.0, 3.0), angle=(0.1, 0.2, 0.3), curves=CURVES, fov=41)
    camera.camera(77, distance=-50.0, look_at=(4.0, 5.0, 6.0), angle=(0.4, 0.5, 0.6), curves=(5, 6, 7, 8), fov=42)

    bare = pmm_bytes.Project(width=16, height=9)
    bare.model(pmm_bytes.Model(support.PENDULUM, name="bare", bone_names=["全ての親"]))
    bare.camera_initial(distance=-21.0, look_at=(2.0, 3.0, 4.0), fov=39)

    elsewhere = pmm_bytes.Project(width=16, height=9)
    elsewhere.model(pmm_bytes.Model(_elsewhere_model().encode("gbk"), name=ELSEWHERE.encode("gbk"),
                                    bone_names=["全ての親"]))

    with open(os.path.join(support.TMP, PMD), "wb") as handle:
        handle.write(b".pmd bytes that must never be read as a PMX")
    paths = {
        "two": support.pmm_file("two-models.pmm", two),
        "naming": support.pmm_file("naming.pmm", naming),
        "camera": support.pmm_file("camera.pmm", camera),
        "bare": support.pmm_file("bare.pmm", bare),
        "elsewhere": support.pmm_file("elsewhere.pmm", elsewhere),
    }
    arms = [{"pmm": paths["two"], "project": _project("two.project.json")},
            {"pmm": paths["naming"], "project": _project("naming.project.json")},
            {"pmm": paths["camera"], "project": _project("camera.project.json")},
            {"pmm": paths["bare"], "project": _project("bare.project.json")},
            {"pmm": paths["elsewhere"], "project": _project("elsewhere.project.json")}]
    return paths, arms


_CACHE = {}


def the_run():
    if "reading" not in _CACHE:
        paths, arms = _arms()
        run = support.import_arms(arms)
        if run.reading is None:
            raise AssertionError("the driver printed no reading (rc=%d): %s" % (run.code, support.fold(run.text)))
        projects = {}
        for name in ("two", "naming", "camera", "bare", "elsewhere"):
            projects[name] = support.read_project(_project(name + ".project.json"))
        _CACHE["reading"] = {"arms": run.reading["arms"], "paths": paths, "projects": projects}
    return _CACHE["reading"]


def _resolved(project_path, reference):
    return os.path.normcase(os.path.normpath(os.path.join(os.path.dirname(project_path), reference)))


def scene_problems(reading):
    problems = []
    two = reading["projects"]["two"]
    if two is None:
        return ["the two-model import saved no project"]
    models = two["scene"]["models"]
    if len(models) != 2:
        problems.append("the file names two models and the saved project holds %d" % len(models))
        return problems
    wanted = [os.path.normcase(os.path.normpath(path)) for path in (support.PENDULUM, SECOND)]
    got = [_resolved(_project("two.project.json"), model["reference"]) for model in models]
    if got != wanted:
        problems.append("the models are %r and the file names them in the order %r" % (got, wanted))
    aspect = two["viewport"]["camera_aspect"]
    if abs(aspect - 16.0 / 9.0) > 1e-4:
        problems.append("the header says 16 by 9 and the project's camera aspect is %r" % (aspect,))
    return problems


def _near(one, other):
    return len(one) == len(other) and all(abs(a - b) <= 1e-4 for a, b in zip(one, other))


def camera_problems(reading):
    problems = []
    camera = reading["projects"]["camera"]
    keys = camera["scene"]["camera_keys"]
    if [key["frame"] for key in keys] != [0, 3, 77]:
        problems.append("the camera keys sit at %r while the file carries the start key at frame 0 and keys at 3"
                        " and 77" % ([key["frame"] for key in keys],))
        return problems
    start = keys[0]
    for name, wanted in (("distance", START_CAMERA["distance"]), ("fov", START_CAMERA["fov"])):
        if abs(start[name] - wanted) > 1e-4:
            problems.append("the key at frame 0 holds %s=%r while the file's start camera says %r"
                            % (name, start[name], wanted))
    if not _near(start["look_at"], START_CAMERA["look_at"]):
        problems.append("the key at frame 0 looks at %r while the file's start camera looks at %r"
                        % (start["look_at"], START_CAMERA["look_at"]))
    if start["ix"] != list(START_CURVES):
        problems.append("the key at frame 0 carries the x curve %r while the file says %r"
                        % (start["ix"], START_CURVES))
    first = keys[1]
    for name, wanted in (("distance", -42.0), ("fov", 41)):
        if abs(first[name] - wanted) > 1e-4:
            problems.append("the first camera key holds %s=%r while the file says %r" % (name, first[name], wanted))
    if [round(value, 4) for value in first["look_at"]] != [1.0, 2.0, 3.0]:
        problems.append("the first camera key looks at %r" % (first["look_at"],))
    if first["ix"] != list(CURVES):
        problems.append("the first camera key's x curve is %r while the file carries %r" % (first["ix"], CURVES))
    if reading["arms"][2]["state"]["max_key_frame"] != 77:
        problems.append("the scene's last key sits at %r" % (reading["arms"][2]["state"]["max_key_frame"],))
    bare = reading["projects"]["bare"]["scene"]["camera_keys"]
    if [key["frame"] for key in bare] != [0]:
        problems.append("a file with no camera keyframe and its start camera at frame 0 left %r in the scene"
                        % ([key["frame"] for key in bare],))
    elif abs(bare[0]["distance"] + 21.0) > 1e-4 or not _near(bare[0]["look_at"], [2.0, 3.0, 4.0]):
        problems.append("the start camera of a file with no camera keyframe landed as distance=%r look_at=%r"
                        % (bare[0]["distance"], bare[0]["look_at"]))
    return problems


def naming_problems(reading):
    problems = []
    arm = reading["arms"][1]
    if arm["state"]["instances"] != 1:
        problems.append("one of the three models can be read and the scene holds %d" % (arm["state"]["instances"],))
    said = arm["printed"]
    if MISSING not in said:
        problems.append("the model whose file is missing is not named (%r)" % (said,))
    if PMD not in said or ".pmd" not in said:
        problems.append("the .pmd model is not named as one (%r)" % (said,))
    if support.PENDULUM in said:
        problems.append("the model that did land is reported as not imported (%r)" % (said,))
    return problems


def state_problems(reading):
    problems = []
    for index, name in ((0, "two"), (2, "camera")):
        state = reading["arms"][index]["state"]
        if state["project_path"]:
            problems.append("the %s import left the project path %r instead of empty" % (name, state["project_path"]))
        if not state["dirty"]:
            problems.append("the %s import left the session clean" % (name,))
    if reading["arms"][0]["state"]["instances"] != 2:
        problems.append("two models landed and the state counts %d" % (reading["arms"][0]["state"]["instances"],))
    if reading["arms"][0]["state"]["physics"] is not True:
        problems.append("the file's physics mode is on and the scene says %r"
                        % (reading["arms"][0]["state"]["physics"],))
    if reading["arms"][1]["state"]["physics"] is not False:
        problems.append("the file's physics mode is off and the scene says %r"
                        % (reading["arms"][1]["state"]["physics"],))
    return problems


def code_page_problems(reading):
    problems = []
    arm = reading["arms"][4]
    if arm["state"]["instances"] != 1:
        problems.append("the project another code page wrote imported %d model(s)" % arm["state"]["instances"])
        return problems
    parsed = pmm.load(reading["paths"]["elsewhere"])
    if parsed.models[0].name_ja != ELSEWHERE or parsed.models[0].path != ELSEWHERE + ".pmx":
        problems.append("the project's own bytes read back as %r and %r"
                        % (parsed.models[0].name_ja, parsed.models[0].path))
    project = reading["projects"]["elsewhere"]
    wanted = os.path.normcase(os.path.normpath(os.path.join(support.TMP, ELSEWHERE + ".pmx")))
    got = _resolved(_project("elsewhere.project.json"), project["scene"]["models"][0]["reference"])
    if got != wanted:
        problems.append("the model landed as %r while the project names %r" % (got, wanted))
    return problems


def all_problems(reading):
    return (scene_problems(reading) + camera_problems(reading) + naming_problems(reading) + state_problems(reading)
            + code_page_problems(reading))


def doctored(changes):
    import copy
    reading = copy.deepcopy(the_run())
    changes(reading)
    return reading


class TheProjectBuildsTheSceneTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.reading = the_run()

    def test_the_models_land_in_file_order(self):
        problems = scene_problems(self.reading)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[PMM] two models: %r" % ([model["reference"] for model in
                                         self.reading["projects"]["two"]["scene"]["models"]],))

    def test_the_camera_track_lands_with_its_frames_and_curves(self):
        problems = camera_problems(self.reading)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[PMM] camera: %r" % (self.reading["projects"]["camera"]["scene"]["camera_keys"][0],))

    def test_a_missing_file_and_a_pmd_are_named_not_read(self):
        problems = naming_problems(self.reading)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[PMM] not imported: %r" % (self.reading["arms"][1]["printed"].strip(),))

    def test_the_project_path_is_empty_and_the_session_dirty(self):
        problems = state_problems(self.reading)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[PMM] state: instances=%r dirty=%r physics=%r"
              % (self.reading["arms"][0]["state"]["instances"], self.reading["arms"][0]["state"]["dirty"],
                 self.reading["arms"][0]["state"]["physics"]))

    def test_a_project_saved_under_another_code_page_finds_its_model(self):
        problems = code_page_problems(self.reading)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[PMM] elsewhere: %r" % (self.reading["projects"]["elsewhere"]["scene"]["models"][0]["reference"],))


class TheDoctoredReadingsGoRedTest(unittest.TestCase):

    def setUp(self):
        self.assertEqual(all_problems(the_run()), [], "the control reading is not green")

    def test_two_models_in_the_wrong_order_are_red(self):
        def swap(reading):
            models = reading["projects"]["two"]["scene"]["models"]
            models.reverse()

        problems = scene_problems(doctored(swap))
        self.assertTrue(problems, "a project whose models stand in another order was accepted")
        self.assertIn("order", " ".join(problems))
        print("[PMM] counter-proof (models swapped): %s" % problems[0][:200])

    def test_a_camera_key_at_another_frame_is_red(self):
        def move(reading):
            reading["projects"]["camera"]["scene"]["camera_keys"][1]["frame"] = 78

        problems = camera_problems(doctored(move))
        self.assertTrue(problems, "a camera track with another frame was accepted")
        self.assertIn("camera keys", " ".join(problems))
        print("[PMM] counter-proof (camera frame moved): %s" % problems[0][:200])

    def test_a_start_camera_that_did_not_land_is_red(self):
        def lose(reading):
            reading["projects"]["bare"]["scene"]["camera_keys"] = []

        problems = camera_problems(doctored(lose))
        self.assertTrue(problems, "a scene that lost the file's start camera was accepted")
        self.assertIn("start camera", " ".join(problems))
        print("[PMM] counter-proof (start camera lost): %s" % problems[0][:200])

    def test_a_start_camera_with_another_value_is_red(self):
        def replace(reading):
            reading["projects"]["camera"]["scene"]["camera_keys"][0]["distance"] = -45.0

        problems = camera_problems(doctored(replace))
        self.assertTrue(problems, "a frame 0 key that is not the file's start camera was accepted")
        self.assertIn("start camera", " ".join(problems))
        print("[PMM] counter-proof (start camera replaced): %s" % problems[0][:200])

    def test_a_silent_missing_model_is_red(self):
        def quiet(reading):
            reading["arms"][1]["printed"] = ""

        problems = naming_problems(doctored(quiet))
        self.assertTrue(problems, "a skipped model that nobody named was accepted")
        self.assertIn("missing", " ".join(problems))
        print("[PMM] counter-proof (missing model unnamed): %s" % problems[0][:200])

    def test_a_model_that_stayed_out_of_the_elsewhere_import_is_red(self):
        def drop(reading):
            reading["arms"][4]["state"]["instances"] = 0

        problems = code_page_problems(doctored(drop))
        self.assertTrue(problems, "an import that landed no model was accepted")
        self.assertIn("imported 0 model(s)", " ".join(problems))
        print("[PMM] counter-proof (elsewhere model dropped): %s" % problems[0][:200])

    def test_a_dirty_flag_that_stays_clean_is_red(self):
        def clean(reading):
            reading["arms"][0]["state"]["dirty"] = False

        problems = state_problems(doctored(clean))
        self.assertTrue(problems, "an import that left the session clean was accepted")
        self.assertIn("clean", " ".join(problems))
        print("[PMM] counter-proof (clean session): %s" % problems[0][:200])


if __name__ == "__main__":
    unittest.main(verbosity=2)
