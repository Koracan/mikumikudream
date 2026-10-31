#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Ticket 16: importing a motion replaces the current model's motion, not the session.

The motion already lives on each ModelInstance; the defect is the entry point. A two-model
session must keep both models and both motions when one VMD is imported, and a project-opened
session must import onto the model it is standing on (not rebuild from model 0's path).

Judged from the product's own cells (state: instances / model_index / model_identity /
model_reference / undo_depth / undo_cursor / end_frame / model_order / selected_bone_name) and
from the project file the product writes (each scene.models segment, and scene.camera_keys).

Arms:
1. A two-model project with two different motions: import onto model 1. Model count stays 2,
   model 1's motion becomes the imported one, model 0's segment is byte-identical.
2. A project-opened session imports onto the model it stands on, not model 0.
3. A two-model session switches profile: both models, both motions, both identities, the scene
   order, the undo stack and the selection stay. Judged twice: on a session opened through the
   door (models, motions, identities) and on one opened from a project file (order, identity,
   selection, undo stack, the two model segments).
4. A 0-model project refuses an import by name (the scene has no model to hang it on).
5. The motion door takes bone and morph keys and leaves the scene's camera track alone, and the
   answer names how many camera keys of the file it did not load.
6. The current model stays the same instance by identity, and the import adds no undo entry.

Not judged here: the physics/render difference between two motions (assembly/physics modules
own that), dragging or multi-select import, whether an import should be undoable (not in this
ticket), and the door that installs a camera track (it does not exist yet: until it does, a file
that carries nothing but camera keys has no door of its own).
"""
import json
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import fixture_bytes as fb  # noqa: E402
from door_support import door  # noqa: E402
from test_248_a_multi_model_project_survives_the_round_trip import (  # noqa: E402
    model_segments, with_second_model)
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402
from control_port_support import run_code  # noqa: E402

import tmp_root  # noqa: E402


def run_operator(port, name, params=None):
    named = "".join(", %s=%r" % (key, str(value)) for key, value in sorted((params or {}).items()))
    answer = run_code(port.port, "import mmdm\n"
                            "try:\n"
                            "    result['answer'] = mmdm.invoke_operator(%r%s)\n"
                            "except Exception as exc:\n"
                            "    code = getattr(exc, 'exit_code', 1)\n"
                            "    lines = list((getattr(exc, 'result', None) or {}).get('log') or [])\n"
                            "    result.update(ok=False, exit_code=code, refused=code == 2, log=lines, text=str(exc),\n"
                            "                  refusal=str(exc), exception=type(exc).__name__)\n" % (name, named))
    seen = answer.get("result") or {}
    if "answer" in seen:
        ran = dict(seen["answer"])
        ran["text"] = "\n".join(ran.get("log") or [])
        ran["exit_code"] = 0
        ran["refused"] = False
        return ran
    seen.setdefault("exit_code", 1)
    seen.setdefault("refused", False)
    if seen.get("log"):
        seen["text"] = "\n".join(seen["log"])
    seen.setdefault("text", answer.get("message") or "")
    return seen


TMP = tmp_root.tmp_dir("t282-motion-to-current-model")
CLI = os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
PAIR = os.path.join(FIXTURES, "collision-pair.pmx")
PAIR_B = os.path.join(FIXTURES, "collision-pair.b.pmx")
MOTION = os.path.join(FIXTURES, "collision-pair.vmd")
BONE = "全ての親"
EXTRA_FRAMES = (50, 60)
EDIT_FRAME = 60

INJECTIONS = ("MMDM_TIMELINE_TIME_BASE",)


def work(name):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name)
    if os.path.isfile(path):
        os.remove(path)
    return path


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def read_text(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def read_json(path):
    return json.loads(read_text(path))


def run_cli(*argv):
    if not os.path.isfile(CLI):
        raise unittest.SkipTest("the command line program %s is missing; add it with: mise run build" % CLI)
    env = dict(os.environ)
    for name in INJECTIONS:
        env.pop(name, None)
    return subprocess.run([CLI, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT, env=env)


def save_one_model_project(model, motion, name):
    path = work(name + ".project.json")
    report = work(name + ".json")
    proc = run_cli("timeline_dump", "--model", model, "--motion", motion, "--profile", "none",
                   "--scrub", "0", "--output", report, "--project-save", path)
    if proc.returncode != 0 or not os.path.isfile(path):
        raise AssertionError("cannot build the one-model project this module's setup needs:\n%s\n%s"
                             % (proc.stdout, proc.stderr))
    return path


def with_a_different_second_motion(source, target, extra_frames):
    """Give the copied second model a motion whose largest key frame differs from the first's.

    This edits the product's own saved model segment; the expectation is then taken from those
    bytes, not from a hand-written parser of the product's internals.
    """
    text = read_text(source)
    segments = model_segments(source)
    if len(segments) != 2:
        raise AssertionError("the setup project %s holds %d model object(s), not 2" % (source, len(segments)))
    second = json.loads(segments[1])
    tracks = second["motion"]["bone_tracks"]
    keys = [key for track in tracks for key in track.get("keys") or []]
    if not keys:
        raise AssertionError("the setup second model carries no bone key: there is no motion to make different")
    last = max(keys, key=lambda key: key["frame"])
    for frame in extra_frames:
        extra = dict(last)
        extra["frame"] = frame
        tracks[0].setdefault("keys", []).append(extra)
    replacement = json.dumps(second, ensure_ascii=False, separators=(",", ":"))
    at = text.index(segments[1])
    with open(target, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text[:at] + replacement + text[at + len(segments[1]):])
    return target


def array_end(text, start):
    """The index just past the ']' that closes the array opening at start (strings are skipped)."""
    depth = 0
    in_string = False
    escaped = False
    for pos in range(start, len(text)):
        char = text[pos]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == "[":
            depth += 1
        elif char == "]":
            depth -= 1
            if depth == 0:
                return pos + 1
    raise AssertionError("the array that opens at %d never closes" % start)


def with_a_different_camera_track(source, target, frame=77):
    """Give the setup project a scene camera track that no imported fixture carries.

    Only that one array's text is rewritten: every model segment keeps the bytes the product wrote,
    so the byte-for-byte arms of this module stay comparable. The model-side "camera_keys" arrays
    are empty (a model carries no camera track), so the non-empty one is the scene's.
    """
    text = read_text(source)
    marker = '"camera_keys": ['
    at = text.find(marker)
    while at >= 0:
        start = at + len(marker) - 1
        end = array_end(text, start)
        keys = json.loads(text[start:end])
        if not keys:
            at = text.find(marker, end)
            continue
        moved = dict(keys[0])
        moved["frame"] = frame
        moved["distance"] = -99
        text = text[:start] + json.dumps([moved], ensure_ascii=False, separators=(", ", ": ")) + text[end:]
        with open(target, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        return target
    raise AssertionError("the setup project %s has no scene camera key to move" % source)


def camera_frames(camera_keys):
    return [key.get("frame") for key in camera_keys or []]


def motion_counts(segment):
    motion = json.loads(segment).get("motion") or {}
    counts = {}
    for kind in ("bone_tracks", "morph_tracks", "ik_tracks", "controller_tracks"):
        counts[kind] = sum(len(track.get("keys") or []) for track in motion.get(kind) or [])
    return counts


def motion_frames(segment):
    motion = json.loads(segment).get("motion") or {}
    frames = []
    for kind in ("bone_tracks", "morph_tracks", "ik_tracks", "controller_tracks"):
        for track in motion.get(kind) or []:
            frames += [key["frame"] for key in track.get("keys") or []]
    return frames


def vmd_counts(document):
    return {
        "bone_tracks": len(document.get("bone_keys") or []),
        "morph_tracks": len(document.get("morph_keys") or []),
        "ik_tracks": len(document.get("ik_keys") or []),
        "controller_tracks": 0,
    }


def vmd_frames(document):
    frames = [key["frame"] for key in document.get("bone_keys") or []]
    frames += [key["frame"] for key in document.get("morph_keys") or []]
    frames += [key["frame"] for key in document.get("ik_keys") or []]
    frames += list(document.get("camera_keys") or [])
    return frames


def identity_at(port, position):
    """点名用的是身份，不是位置：位置 -> 此刻读数报出的那个身份（越界由它自己说，这里不猜）。"""
    answer = run_operator(port, "state")
    order = (answer.get("data") or {}).get("model_order") or []
    if position >= len(order):
        raise AssertionError("the scene's order cell holds %d identities %r, and this call names position %d"
                             % (len(order), order, position))
    return order[position]


class TheMotionLandsOnTheCurrentModel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.one_model = save_one_model_project(PAIR, MOTION, "one-model")
        cls.two_model_same_motion = with_second_model(cls.one_model, work("two-model-same.project.json"))
        cls.two_model = with_a_different_second_motion(
            cls.two_model_same_motion, work("two-model.project.json"), EXTRA_FRAMES)
        cls.two_model_own_camera = with_a_different_camera_track(
            cls.two_model, work("two-model-own-camera.project.json"))
        cls.references = [json.loads(segment)["reference"] for segment in model_segments(cls.two_model)]
        cls.identities = [json.loads(segment)["identity"] for segment in model_segments(cls.two_model)]
        if len(cls.references) != 2 or cls.references[0] == cls.references[1]:
            raise AssertionError("the setup project does not name two different references: %r" % (cls.references,))
        if len(cls.identities) != 2 or cls.identities[0] == cls.identities[1]:
            raise AssertionError("the setup project does not carry two different identities: %r" % (cls.identities,))
        cls.imported = fb.vmd(read_bytes(MOTION))
        cls.imported_counts = vmd_counts(cls.imported)
        cls.imported_frames = vmd_frames(cls.imported)
        cls.imported_motion = json.loads(model_segments(cls.one_model)[0])["motion"]
        cls.imported_camera_frames = list(cls.imported.get("camera_keys") or [])
        cls.own_camera_frames = camera_frames(read_json(cls.two_model_own_camera)["scene"]["camera_keys"])
        if not cls.imported_frames or not cls.imported_counts["bone_tracks"]:
            raise AssertionError("the imported fixture has no key: this setup cannot tell an import from a no-op")
        if not cls.imported_camera_frames:
            raise AssertionError("the imported fixture has no camera key: this setup cannot judge the half that is"
                                 " left out")
        if not cls.own_camera_frames or cls.own_camera_frames == [int(frame) for frame in cls.imported_camera_frames]:
            raise AssertionError("the setup project's scene camera track is %r and the imported VMD's is %r: with the"
                                 " same frames the arm cannot tell an install from no-op"
                                 % (cls.own_camera_frames, cls.imported_camera_frames))

    # ---- product surface: one windowless session, one command -> one answer --------------------

    def a_session(self, project):
        port = PortOnAHostWithNoWindow("t282-" + os.path.basename(project))
        port.__enter__()
        self.addCleanup(port.close)
        answer = self.ask(port, "open_project", path=project)
        self.assertTrue(answer["ok"], "the project %s cannot be opened: %r" % (project, answer.get("text")))
        return port

    def ask(self, port, operator, **params):
        return run_operator(port, operator, params)

    def state(self, port):
        answer = self.ask(port, "state")
        self.assertTrue(answer["ok"], "the state reading was refused: %r" % (answer.get("text"),))
        return answer["data"]

    def switch_to(self, port, model):
        answer = self.ask(port, "select_bone", index=0, model=identity_at(port, model))
        self.assertTrue(answer["ok"], "the selection cannot land on model %d: %r" % (model, answer.get("text")))
        return answer

    def import_motion(self, port, path=MOTION):
        answer = self.ask(port, "open_motion", path=path)
        self.assertTrue(answer["ok"], "importing the motion %s was refused: %r" % (path, answer.get("text")))
        return answer

    def save(self, port, name):
        path = work(name + ".project.json")
        answer = self.ask(port, "save_project", path=path)
        self.assertTrue(answer["ok"], "the session cannot be saved: %r" % (answer.get("text"),))
        return path

    def the_current_model_is(self, state, index):
        self.assertEqual(state.get("instances"), 2,
                         "the session reports instances=%r after standing on model %d"
                         % (state.get("instances"), index))
        self.assertEqual(state.get("model_index"), index,
                         "the state reading reports model_index=%r, and the session stands on model %d"
                         % (state.get("model_index"), index))
        self.assertEqual(state.get("model_reference"), self.references[index],
                         "the state reading reports model_reference=%r, and model %d's reference is %r"
                         % (state.get("model_reference"), index, self.references[index]))
        self.assertEqual(state.get("model_identity"), "#%d" % self.identities[index],
                         "the state reading reports model_identity=%r, and model %d's identity is #%d"
                         % (state.get("model_identity"), index, self.identities[index]))

    # ---- 1 / 2 / 6: the import lands on the model the session stands on -------------------------

    def test_an_import_replaces_the_current_models_motion_and_leaves_the_other_segment_alone(self):
        port = self.a_session(self.two_model)
        self.switch_to(port, 1)
        before = self.state(port)
        before_segments = model_segments(self.two_model)
        self.import_motion(port)
        after = self.state(port)
        self.the_current_model_is(after, 1)
        self.assertEqual(after.get("model_identity"), before.get("model_identity"),
                         "the import changed the current model's identity: %r -> %r"
                         % (before.get("model_identity"), after.get("model_identity")))
        self.assertEqual((after.get("undo_depth"), after.get("undo_cursor")),
                         (before.get("undo_depth"), before.get("undo_cursor")),
                         "the import added an undo entry: %r/%r -> %r/%r"
                         % (before.get("undo_depth"), before.get("undo_cursor"),
                            after.get("undo_depth"), after.get("undo_cursor")))
        self.assertEqual(after.get("end_frame"), max(self.imported_frames),
                         "the state reading reports end_frame=%r after importing a motion whose largest key is %d"
                         % (after.get("end_frame"), max(self.imported_frames)))

        saved = self.save(port, "imported")
        written = model_segments(saved)
        self.assertEqual(len(written), 2,
                         "the saved session holds %d model object(s), and the scene held 2" % len(written))
        self.assertEqual(written[0], before_segments[0],
                         "model 0's segment changed while the motion was imported onto model 1:\n before %r\n  after %r"
                         % (before_segments[0][:300], written[0][:300]))
        self.assertEqual(motion_counts(written[1]), self.imported_counts,
                         "model 1's motion key counts after the import are %r, and the imported VMD declares %r"
                         % (motion_counts(written[1]), self.imported_counts))
        self.assertEqual(max(motion_frames(written[1])), max(self.imported_frames),
                         "model 1's largest key frame after the import is %d, and the imported VMD's is %d"
                         % (max(motion_frames(written[1])), max(self.imported_frames)))
        self.assertEqual(json.loads(written[1]).get("motion"), self.imported_motion,
                         "model 1's motion is not the motion the product loads from the imported VMD")

    def test_a_project_opened_session_imports_onto_the_model_it_stands_on(self):
        port = self.a_session(self.two_model)
        self.switch_to(port, 1)
        self.import_motion(port)
        state = self.state(port)
        self.the_current_model_is(state, 1)
        saved = self.save(port, "project-opened")
        written = model_segments(saved)
        self.assertEqual(len(written), 2,
                         "a project-opened session fell back to %d model object(s) after an import" % len(written))
        self.assertEqual(motion_counts(written[1]), self.imported_counts,
                         "the imported motion did not land on the model the session stood on: %r"
                         % (motion_counts(written[1]),))

    # ---- 3: switching profile keeps the whole scene ---------------------------------------------

    def test_switching_profile_keeps_both_models_and_both_motions(self):
        port = PortOnAHostWithNoWindow("t282-profile")
        port.__enter__()
        self.addCleanup(port.close)
        for operator, params in door(PAIR, MOTION):
            self.assertTrue(self.ask(port, operator, **params)["ok"],
                            "the %s call of the door was refused: %r" % (operator, params))
        self.assertTrue(self.ask(port, "add_model", path=PAIR_B)["ok"], "the second model cannot be added")
        key = self.ask(port, "set_controller_value", name=BONE, frame=EDIT_FRAME, position="0,0,0")
        self.assertTrue(key["ok"], "a key cannot be written on the second model: %r" % (key.get("text"),))
        before = self.state(port)
        baseline = self.save(port, "profile-before")
        before_segments = model_segments(baseline)
        self.assertEqual(len(before_segments), 2,
                         "the setup did not reach a two-model session (%d model object(s))" % len(before_segments))

        switch = self.ask(port, "toggle_physics")
        self.assertTrue(switch["ok"], "switching the profile was refused: %r" % (switch.get("text"),))
        after = self.state(port)
        self.assertEqual(after.get("instances"), 2,
                         "switching the profile collapsed the scene to %r model instance(s)" % (after.get("instances"),))
        self.assertEqual(after.get("profile"), "none" if before.get("physics") else "stable",
                         "the profile did not really switch: %r -> %r" % (before.get("profile"), after.get("profile")))
        self.assertEqual(after.get("model_identity"), before.get("model_identity"),
                         "the current model's identity changed over the profile switch: %r -> %r"
                         % (before.get("model_identity"), after.get("model_identity")))
        saved = self.save(port, "profile-after")
        written = model_segments(saved)
        self.assertEqual(len(written), 2,
                         "the saved session holds %d model object(s) after the profile switch" % len(written))
        self.assertEqual([json.loads(segment)["identity"] for segment in written], self.identities,
                         "the two model identities changed over the profile switch: %r -> %r"
                         % (self.identities, [json.loads(segment)["identity"] for segment in written]))
        for index, (one, other) in enumerate(zip(before_segments, written)):
            self.assertEqual(one, other,
                             "model %d's segment changed over the profile switch:\n before %r\n  after %r"
                             % (index, one[:300], other[:300]))

    # ---- 4: a scene with no model refuses by name -----------------------------------------------

    def test_a_zero_model_project_refuses_an_import_by_name(self):
        port = PortOnAHostWithNoWindow("t282-empty")
        port.__enter__()
        self.addCleanup(port.close)
        self.assertTrue(self.ask(port, "new_project")["ok"], "a new project cannot be opened")
        before = self.state(port)
        self.assertEqual(before.get("instances"), 0, "the new project is not empty: %r" % (before,))
        refused = self.ask(port, "open_motion", path=MOTION)
        self.assertFalse(refused["ok"], "an empty scene accepted a motion: %r" % (refused.get("text"),))
        text = (refused.get("text") or "").lower()
        self.assertIn("model", text,
                      "the refusal does not say the scene has no model to hang the motion on: %r"
                      % (refused.get("text"),))
        self.assertNotIn("no session", text,
                         "the refusal reads like there is no session, not like the scene has no model: %r"
                         % (refused.get("text"),))
        after = self.state(port)
        self.assertEqual((after.get("instances"), after.get("has_model")), (0, False),
                         "the refused import changed the empty scene: %r -> %r" % (before, after))

    # ---- 5: the motion door takes the model half and names the half it leaves out ----------------

    def test_a_motion_import_leaves_the_scene_camera_track_alone_and_names_the_half_it_leaves_out(self):
        port = self.a_session(self.two_model_own_camera)
        self.switch_to(port, 1)
        before_segments = model_segments(self.two_model_own_camera)
        before_camera = read_json(self.two_model_own_camera)["scene"]["camera_keys"]
        answer = self.import_motion(port)
        state = self.state(port)
        self.assertEqual(state.get("instances"), 2,
                         "importing a motion collapsed the scene to %r model instance(s)" % (state.get("instances"),))
        saved = self.save(port, "camera-kept")
        written = model_segments(saved)
        self.assertEqual(written[0], before_segments[0],
                         "model 0's segment changed while a motion was imported onto model 1")
        after_camera = read_json(saved)["scene"]["camera_keys"]
        self.assertEqual(after_camera, before_camera,
                         "the scene's camera track is not the one the project carried across a motion import"
                         " (frames %r -> %r): the camera track belongs to the scene, and the motion door installs"
                         " bone and morph keys into one model"
                         % (camera_frames(before_camera), camera_frames(after_camera)))
        named = re.search(r"(\d+) camera key", answer.get("text") or "")
        self.assertIsNotNone(named, "the answer does not say how many camera keys of the file it left out: %r"
                             % (answer.get("text"),))
        self.assertEqual(int(named.group(1)), len(self.imported_camera_frames),
                         "the answer names %s camera key(s) left out, and the imported VMD declares %d"
                         % (named.group(1), len(self.imported_camera_frames)))
        self.assertEqual(motion_counts(written[1]), self.imported_counts,
                         "model 1's motion after the import is %r, and the imported VMD's bone/morph/IK keys are %r"
                         % (motion_counts(written[1]), self.imported_counts))

    # ---- 3b: a project-opened session switches profile without losing the scene -----------------

    def test_switching_profile_on_a_project_opened_session_keeps_the_scene(self):
        port = self.a_session(self.two_model)
        self.switch_to(port, 1)
        key = self.ask(port, "set_controller_value", name=BONE, frame=EDIT_FRAME, position="0,0,0")
        self.assertTrue(key["ok"], "a key cannot be written on the second model: %r" % (key.get("text"),))
        before = self.state(port)
        self.assertTrue(before.get("undo_depth"), "the setup left no undo entry: the undo arm would judge nothing")
        self.assertTrue(before.get("selected_bone_name"),
                        "the setup selected no bone: the selection arm would judge nothing")
        before_segments = model_segments(self.save(port, "project-profile-before"))

        switch = self.ask(port, "toggle_physics")
        self.assertTrue(switch["ok"], "switching the profile was refused: %r" % (switch.get("text"),))
        after = self.state(port)
        self.assertEqual(after.get("profile"), "none" if before.get("physics") else "stable",
                         "the profile did not really switch: %r -> %r" % (before.get("profile"), after.get("profile")))
        self.assertEqual(after.get("instances"), 2,
                         "switching the profile collapsed a project-opened scene to %r model instance(s)"
                         % (after.get("instances"),))
        self.assertEqual(after.get("model_order"), before.get("model_order"),
                         "the scene order changed over the profile switch: %r -> %r"
                         % (before.get("model_order"), after.get("model_order")))
        self.assertEqual(after.get("model_identity"), before.get("model_identity"),
                         "the current model's identity changed over the profile switch: %r -> %r"
                         % (before.get("model_identity"), after.get("model_identity")))
        self.assertEqual(after.get("selected_bone_name"), before.get("selected_bone_name"),
                         "the selection moved over the profile switch: %r -> %r"
                         % (before.get("selected_bone_name"), after.get("selected_bone_name")))
        self.assertEqual((after.get("undo_depth"), after.get("undo_cursor")),
                         (before.get("undo_depth"), before.get("undo_cursor")),
                         "the undo stack moved over the profile switch: %r/%r -> %r/%r"
                         % (before.get("undo_depth"), before.get("undo_cursor"),
                            after.get("undo_depth"), after.get("undo_cursor")))
        written = model_segments(self.save(port, "project-profile-after"))
        self.assertEqual(len(written), 2,
                         "the saved session holds %d model object(s) after the profile switch" % len(written))
        for index, (one, other) in enumerate(zip(before_segments, written)):
            self.assertEqual(one, other,
                             "model %d's segment changed over the profile switch:\n before %r\n  after %r"
                             % (index, one[:300], other[:300]))


if __name__ == "__main__":
    unittest.main()
