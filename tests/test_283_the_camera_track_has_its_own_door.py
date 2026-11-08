#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: the last arm starts one window program (one launch, one script), because the pick's
#   own camera is a reading only that program prints; the rest of the module runs on a host with no
#   interface layer at all. Its budget is in tests/window_ledger.py.
"""The scene's camera track has a door of its own.

A VMD carries two halves: the keys of one model (bones, morphs) and a camera track. The motion
door takes the model half and names the camera keys it left out; this module judges the other
door, the one that takes the camera half and names the model keys it left out. The camera track
belongs to the scene, so that door works in a scene that holds no model at all.

Arms:
1. Two models, each with its own motion, and a scene camera track that is not the file's: the
   camera door replaces the track, and both model segments of the saved project stay byte for
   byte where they were - together with every state cell about the models, their identity,
   their order, their motions and the undo stack.
2. A session with 0 model instances takes a track. The door is green, its two counters say what
   it left out, and the state reading still says 0 instances. The picture follows that track:
   three frames of it are three cameras, three different pictures, and the viewport's own
   camera-source cell names the file.
3. The two doors each take half of one mixed VMD: the motion door names the camera keys it left
   out, the camera door names the bone and morph keys it left out, and both numbers are the ones
   the file's own bytes carry.
4. The camera-source cell says which VMD the track came from, and loading another VMD says the
   other name.
5. The door refuses a path that is not there and a call that names no path, and the track stays
   where it was: a refusal is not a half load.
6. The viewport and the pick sample that one track: the window's own reading names the file as
   the camera source, reports assembly = picking = scene camera, and puts all three on a
   different camera than the one the session had before the door.

Not judged here: editing a camera key (there is no door for that), a second camera track (a
scene has one), and whether the track lands in a model's product (the export door's business).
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
import hashing  # noqa: E402
from door_support import door  # noqa: E402
from test_13_gui_shell import gui_environment, text_of  # noqa: E402
from two_model_project_support import model_segments  # noqa: E402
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


TMP = tmp_root.tmp_dir("t283-camera-door")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")

PAIR = os.path.join(FIXTURES, "collision-pair.pmx")
PAIR_B = os.path.join(FIXTURES, "collision-pair.b.pmx")
MIXED = os.path.join(FIXTURES, "collision-pair.vmd")
CAMERA = os.path.join(FIXTURES, "camera-only.vmd")
OTHER_CAMERA = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
PENDULUM = os.path.join(FIXTURES, "single-joint-pendulum.pmx")

#: The three frames this module renders: the camera fixture carries keys at 0 / 15 / 30 and the other VMD
#: at 0 / 20 / 40 (both read out of the fixtures' own bytes, not written down twice).
TRACK_FRAMES = (0, 15, 30)
OTHER_TRACK_FRAMES = (0, 20, 40)

#: The cells a load must not move: what the readings say about the models and their motions. The undo stack is
#: not in this list: a load IS one step, so those two cells move by one (the test below says so).
MODEL_CELLS = ("instances", "has_model", "model_index", "model_identity", "model_reference", "model_order",
               "has_motion", "motion_path", "model_path", "model_name", "bones", "selected_bones",
               "selected_bone_name")

SOURCE_LINE = re.compile(r"\[INFO\] viewport\(session\): camera source=(?P<source>\S+) from_track=(?P<from_track>true|false)"
                         r" aspect=(?P<aspect>\S+) camera_matrix_sha256=(?P<sha>[0-9a-f]{64})")
NAV_LINE = re.compile(r"^\[NAV\] window op (?P<index>\d+) .*?source=(?P<source>.*?) scene_source=(?P<scene_source>\S+)"
                      r" .*?assembly=(?P<assembly>\S+) picking=(?P<picking>\S+) scene=(?P<scene>\S+)"
                      r" cameras_matched=(?P<matched>[01])")


def work(name):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name)
    if os.path.isfile(path):
        os.remove(path)
    return path


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def read_json(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def camera_frames(document):
    return [int(key.get("frame")) for key in document.get("scene", {}).get("camera_keys") or ()]


def segment_digests(path):
    """One sha256 per model segment of the saved project: the bytes on disk, not a number the product reports."""
    return [hashing.sha256_bytes(segment.encode("utf-8")) for segment in model_segments(path)]


def ask(port, operator, **params):
    return run_operator(port, operator, params)


def refused_or_ok(test, label, answer):
    if answer.get("exit_code") != 0:
        test.fail("%s was refused: %s" % (label, fold(text_of_the_answer(answer))))
    return answer


def text_of_the_answer(answer):
    return str(answer.get("text") or "")


def fold(text, limit=900):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def a_count_in(text, what):
    """One of the counts the answer carries: "the 3 camera key(s)" / "the 2 bone key(s) and 1 morph key(s)"."""
    found = re.search(r"(\d+) " + what, text or "")
    if found is None:
        raise AssertionError("the answer does not name how many %s it left out: %r" % (what, fold(text)))
    return int(found.group(1))


def source_line_of(answer):
    """视口那一份读数（装配自己那一行）里的镜头来源那一格。"""
    for line in text_of_the_answer(answer).splitlines():
        found = SOURCE_LINE.search(line.strip())
        if found is not None:
            return found.groupdict()
    raise AssertionError("this answer carries no viewport camera line at all: %r" % fold(text_of_the_answer(answer)))


def state_of(port):
    answer = ask(port, "state")
    if answer.get("exit_code") != 0:
        raise AssertionError("the state reading was refused: %s" % fold(text_of_the_answer(answer)))
    return answer.get("data") or {}


class TheCameraDoorTouchesOnlyTheSceneTest(unittest.TestCase):
    """Two models with one motion each: the camera door replaces the scene's track and no model moves."""

    @classmethod
    def setUpClass(cls):
        cls.vmd = fb.vmd(read_bytes(CAMERA))
        cls.track_frames = sorted(cls.vmd["camera_keys"])
        cls.port = PortOnAHostWithNoWindow(label="t283-two-models")
        if cls.port.port is None:
            raise AssertionError("the background host opened no control port at all")
        for name, params in door(PAIR):
            ask(cls.port, name, **params)
        ask(cls.port, "add_model", path=PAIR_B)
        ask(cls.port, "open_motion", path=MIXED)
        cls.before_project = work("two-models-before.project.json")
        ask(cls.port, "save_project", path=cls.before_project)
        cls.before_state = state_of(cls.port)
        cls.before_segments = segment_digests(cls.before_project)
        cls.before_camera = camera_frames(read_json(cls.before_project))
        cls.installed = ask(cls.port, "open_camera", path=CAMERA)
        cls.after_project = work("two-models-after.project.json")
        ask(cls.port, "save_project", path=cls.after_project)
        cls.after_state = state_of(cls.port)
        cls.after_segments = segment_digests(cls.after_project)
        cls.after_camera = camera_frames(read_json(cls.after_project))

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def test_the_door_is_green_and_names_the_two_halves(self):
        refused_or_ok(self, "open_camera", self.installed)
        text = text_of_the_answer(self.installed)
        print("[T283-install] %s" % fold(text, 700))
        self.assertEqual(a_count_in(text, r"camera key\(s\)"), len(self.track_frames),
                         "the answer does not name the %d camera key(s) of the file it loaded: %r"
                         % (len(self.track_frames), fold(text)))
        self.assertEqual(a_count_in(text, r"bone key\(s\)"), len(self.vmd["bone_keys"]),
                         "the answer does not name the %d bone key(s) of the file it left out: %r"
                         % (len(self.vmd["bone_keys"]), fold(text)))
        self.assertEqual(a_count_in(text, r"morph key\(s\)"), len(self.vmd["morph_keys"]),
                         "the answer does not name the %d morph key(s) of the file it left out: %r"
                         % (len(self.vmd["morph_keys"]), fold(text)))

    def test_the_motion_door_left_the_scene_track_where_it_was(self):
        print("[T283-two-doors] the scene track before the camera door: %r (the setup loaded the mixed VMD"
              " through the motion door)" % (self.before_camera,))
        self.assertEqual(self.before_camera, [],
                         "the scene's camera track is %r before the camera door ran, and the motion door of the"
                         " setup was supposed to leave it where it was (empty: nothing loaded a track there): a"
                         " track in the scene has exactly one door that writes it" % (self.before_camera,))

    def test_the_scene_camera_track_becomes_the_files_track(self):
        self.assertEqual(len(self.track_frames), 3,
                         "the camera fixture does not carry three keys (it carries %r): this arm judges a track"
                         " against a track" % (self.track_frames,))
        self.assertEqual(self.after_camera, self.track_frames,
                         "the scene's camera track after the door holds the frames %r, and the file's bytes say %r"
                         % (self.after_camera, self.track_frames))
        print("[T283-track] the scene camera track %r -> %r (the file's bytes %r)"
              % (self.before_camera, self.after_camera, self.track_frames))

    def test_not_one_model_segment_moved(self):
        self.assertEqual(len(self.before_segments), 2,
                         "the setup holds %d model segment(s) in the saved project, not the two this arm judges"
                         % len(self.before_segments))
        print("[T283-models] the two segments' sha256 before %r after %r"
              % (self.before_segments, self.after_segments))
        self.assertEqual(self.after_segments, self.before_segments,
                         "loading a camera track moved a model's segment of the project file: the track is the"
                         " scene's and not one key of a model may change with it")

    def test_no_state_cell_about_a_model_moved(self):
        moved = dict((cell, (self.before_state.get(cell), self.after_state.get(cell)))
                     for cell in MODEL_CELLS
                     if self.before_state.get(cell) != self.after_state.get(cell))
        print("[T283-cells] instances=%r (before %r) / undo_depth=%r model_order=%r"
              % (self.after_state.get("instances"), self.before_state.get("instances"),
                 self.after_state.get("undo_depth"), self.after_state.get("model_order")))
        self.assertEqual(moved, {},
                         "loading a camera track moved these state cells: %r (the track is the scene's: not one"
                         " model cell may follow it)" % (moved,))

    def test_the_load_is_one_step_on_the_undo_stack(self):
        before = (self.before_state.get("undo_depth"), self.before_state.get("undo_cursor"))
        after = (self.after_state.get("undo_depth"), self.after_state.get("undo_cursor"))
        self.assertEqual(after, (before[0] + 1, before[1] + 1),
                         "loading a camera track left the undo stack at depth %r / cursor %r where a load is one"
                         " step (it was at %r / %r)" % (after[0], after[1], before[0], before[1]))
        print("[T283-step] undo stack depth/cursor %r -> %r" % (before, after))


class AZeroModelSessionTakesATrackTest(unittest.TestCase):
    """A session with no model at all takes a track, and the picture follows that track."""

    @classmethod
    def setUpClass(cls):
        cls.vmd = fb.vmd(read_bytes(CAMERA))
        cls.track_frames = sorted(cls.vmd["camera_keys"])
        cls.port = PortOnAHostWithNoWindow(label="t283-zero-models")
        if cls.port.port is None:
            raise AssertionError("the background host opened no control port at all")
        ask(cls.port, "new_project")
        cls.before_state = state_of(cls.port)
        cls.installed = ask(cls.port, "open_camera", path=CAMERA)
        cls.after_state = state_of(cls.port)
        cls.frames = {}
        for frame in TRACK_FRAMES:
            ask(cls.port, "set_frame", frame=frame)
            path = work("zero-model-%d.png" % frame)
            answer = ask(cls.port, "render_frame", output=path)
            cls.frames[frame] = {"answer": answer, "path": path}

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def test_the_scene_holds_no_model_and_the_door_still_opens(self):
        refused_or_ok(self, "open_camera on a 0-model session", self.installed)
        print("[T283-zero] before %r after %r"
              % (dict((name, self.before_state.get(name)) for name in ("instances", "has_model", "end_frame")),
                 dict((name, self.after_state.get(name)) for name in ("instances", "has_model", "end_frame"))))
        self.assertEqual(self.after_state.get("instances"), 0,
                         "the session reports %r model instance(s) after a load that touched no model"
                         % (self.after_state.get("instances"),))
        self.assertFalse(self.after_state.get("has_model"),
                         "the session reports a current model in a scene that holds none: %r" % (self.after_state,))
        self.assertEqual(a_count_in(text_of_the_answer(self.installed), r"camera key\(s\)"),
                         len(self.track_frames),
                         "the answer does not name the keys it loaded: %r" % fold(text_of_the_answer(self.installed)))

    def test_the_live_range_covers_the_tracks_last_key(self):
        end = self.after_state.get("end_frame")
        print("[T283-range] end_frame %r -> %r, the track's last key is %d"
              % (self.before_state.get("end_frame"), end, self.track_frames[-1]))
        self.assertEqual(end, self.track_frames[-1],
                         "the session's end frame is %r and the loaded track's last key is at %d: the end is"
                         " derived from the keys, so a track that reaches further has to reach there"
                         % (end, self.track_frames[-1]))

    def test_the_picture_follows_the_track(self):
        sources = {}
        shas = {}
        for frame in TRACK_FRAMES:
            answer = self.frames[frame]["answer"]
            refused_or_ok(self, "render_frame at frame %d" % frame, answer)
            cells = source_line_of(answer)
            sources[frame] = cells["source"]
            shas[frame] = cells["sha"]
        print("[T283-picture] camera source %r, matrix sha256 %r" % (sorted(set(sources.values())), shas))
        self.assertEqual(set(sources.values()), {"camera(" + CAMERA + ")"},
                         "the viewport's camera source cell says %r, and this scene's track came from %r"
                         % (sorted(set(sources.values())), CAMERA))
        self.assertEqual(len(set(shas.values())), len(TRACK_FRAMES),
                         "two frames of the track gave the same camera matrix %r: the picture cannot follow a"
                         " track it does not sample" % (shas,))

    def test_three_frames_of_the_track_are_three_pictures(self):
        pixels = dict((frame, self.frames[frame]["path"]) for frame in TRACK_FRAMES)
        same = []
        for index, left in enumerate(TRACK_FRAMES):
            for right in TRACK_FRAMES[index + 1:]:
                if read_bytes(pixels[left]) == read_bytes(pixels[right]):
                    same.append((left, right))
        print("[T283-frames] the pictures: %r" % dict((frame, os.path.basename(path)) for frame, path in pixels.items()))
        self.assertEqual(same, [],
                         "these pairs drew the very same bytes: %r - the camera track is what makes one frame"
                         " differ from another here, and every frame of it has to land in the picture" % (same,))


class TheTwoDoorsEachTakeHalfTest(unittest.TestCase):
    """One mixed VMD: the motion door names the camera keys it drops, the camera door the model keys."""

    @classmethod
    def setUpClass(cls):
        cls.vmd = fb.vmd(read_bytes(MIXED))
        cls.port = PortOnAHostWithNoWindow(label="t283-two-doors")
        if cls.port.port is None:
            raise AssertionError("the background host opened no control port at all")
        for name, params in door(PAIR):
            ask(cls.port, name, **params)
        cls.motion_answer = ask(cls.port, "open_motion", path=MIXED)
        cls.camera_answer = ask(cls.port, "open_camera", path=MIXED)

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def test_the_motion_door_names_the_camera_keys_it_leaves_out(self):
        refused_or_ok(self, "open_motion", self.motion_answer)
        text = text_of_the_answer(self.motion_answer)
        print("[T283-motion-door] %s" % fold(text, 700))
        self.assertTrue(self.vmd["camera_keys"],
                        "the mixed fixture carries no camera key, so this arm would judge an emptiness")
        self.assertEqual(a_count_in(text, r"camera key\(s\)"), len(self.vmd["camera_keys"]),
                         "the motion door names %d camera key(s) left out, and the file's bytes carry %d"
                         % (a_count_in(text, r"camera key\(s\)"), len(self.vmd["camera_keys"])))

    def test_the_camera_door_names_the_model_keys_it_leaves_out(self):
        refused_or_ok(self, "open_camera", self.camera_answer)
        text = text_of_the_answer(self.camera_answer)
        print("[T283-camera-door] %s" % fold(text, 700))
        self.assertEqual(a_count_in(text, r"bone key\(s\)"), len(self.vmd["bone_keys"]),
                         "the camera door names %d bone key(s) left out, and the file's bytes carry %d"
                         % (a_count_in(text, r"bone key\(s\)"), len(self.vmd["bone_keys"])))
        self.assertEqual(a_count_in(text, r"morph key\(s\)"), len(self.vmd["morph_keys"]),
                         "the camera door names %d morph key(s) left out, and the file's bytes carry %d"
                         % (a_count_in(text, r"morph key\(s\)"), len(self.vmd["morph_keys"])))


class TheSourceCellNamesTheFileTest(unittest.TestCase):
    """The camera-source cell says which VMD the track came from."""

    @classmethod
    def setUpClass(cls):
        cls.port = PortOnAHostWithNoWindow(label="t283-source")
        if cls.port.port is None:
            raise AssertionError("the background host opened no control port at all")
        ask(cls.port, "new_project")
        cls.answers = {}
        for path in (CAMERA, OTHER_CAMERA):
            ask(cls.port, "open_camera", path=path)
            picture = work("source-%s.png" % os.path.basename(path))
            cls.answers[path] = ask(cls.port, "render_frame", output=picture)

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def test_the_cell_is_the_file_the_track_came_from(self):
        sources = {}
        for path, answer in self.answers.items():
            refused_or_ok(self, "render_frame after loading %s" % os.path.basename(path), answer)
            sources[path] = source_line_of(answer)["source"]
        print("[T283-source] %r" % sources)
        for path, source in sources.items():
            self.assertEqual(source, "camera(" + path + ")",
                             "the camera source cell says %r after the track came from %r: a track that does not"
                             " say which file it came from is a second fact without a name" % (source, path))
        self.assertEqual(len(set(sources.values())), len(sources),
                         "two different VMD files left the very same camera source cell: %r" % (sources,))


class TheDoorRefusesByNameTest(unittest.TestCase):
    """A path that is not there and a call that names none are both refused, and the track stays."""

    @classmethod
    def setUpClass(cls):
        cls.port = PortOnAHostWithNoWindow(label="t283-refusals")
        if cls.port.port is None:
            raise AssertionError("the background host opened no control port at all")
        ask(cls.port, "new_project")
        ask(cls.port, "open_camera", path=CAMERA)
        cls.before = work("refusals-before.project.json")
        ask(cls.port, "save_project", path=cls.before)
        cls.missing = ask(cls.port, "open_camera", path=os.path.join(FIXTURES, "there-is-no-such.vmd"))
        cls.unnamed = ask(cls.port, "open_camera", path="")
        cls.after = work("refusals-after.project.json")
        ask(cls.port, "save_project", path=cls.after)

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def test_a_path_that_is_not_there_is_refused_and_names_it(self):
        print("[T283-missing] exit=%r %s" % (self.missing.get("exit_code"), fold(text_of_the_answer(self.missing), 400)))
        self.assertEqual(self.missing.get("exit_code"), 2,
                         "a VMD that is not there was not refused: %r" % (self.missing,))
        self.assertIn("there-is-no-such.vmd", text_of_the_answer(self.missing),
                      "the refusal does not name the file it could not read: %r"
                      % fold(text_of_the_answer(self.missing)))

    def test_a_call_that_names_no_path_is_refused(self):
        print("[T283-unnamed] exit=%r %s" % (self.unnamed.get("exit_code"),
                                             fold(text_of_the_answer(self.unnamed), 400)))
        self.assertEqual(self.unnamed.get("exit_code"), 2,
                         "a camera import that names no file was not refused: %r" % (self.unnamed,))

    def test_a_refusal_leaves_the_track_where_it_was(self):
        self.assertEqual(camera_frames(read_json(self.after)), camera_frames(read_json(self.before)),
                         "the two refused calls moved the scene's camera track: %r -> %r"
                         % (camera_frames(read_json(self.before)), camera_frames(read_json(self.after))))


def write_script(lines):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, "camera-door-window.py")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("import mmdm\n" + "".join(line + "\n" for line in lines))
    return path


def run_python_entry(script):
    """One real-window run: the probe prints a reading after every call, keyed by op number."""
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    for name in ("MMDM_FILE_DIALOG_ANSWERS", "MMDM_UI_LANG", "MMDM_UI_LANG_CLICKS"):
        env.pop(name, None)
    return subprocess.run([environment.exe, "python", "--profile", "none", "--script", script],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          env=env, cwd=ROOT)


def navigation_at(blob, index):
    for line in (blob or "").splitlines():
        found = NAV_LINE.search(line.strip())
        if found is not None and int(found.group("index")) == index:
            return found.groupdict()
    return None


class TheViewportAndThePickSampleTheSameTrackTest(unittest.TestCase):
    """The window's own reading: the assembly and the pick sample one camera, and it is this track."""

    @classmethod
    def setUpClass(cls):
        calls = ["mmdm.invoke_operator('new_project')",
                 "mmdm.invoke_operator('add_model', path=%r)" % PENDULUM,
                 "mmdm.invoke_operator('open_camera', path=%r)" % CAMERA]
        cls.proc = run_python_entry(write_script(calls))
        cls.blob = text_of(cls.proc)

    def op(self, index):
        found = navigation_at(self.blob, index)
        if found is None:
            raise AssertionError("the window run printed no [NAV] line for op %d:\n%s" % (index, fold(self.blob, 1500)))
        return found

    def test_the_window_run_is_green(self):
        self.assertEqual(self.proc.returncode, 0,
                         "the window run did not end green, so no reading below is a reading:\n%s"
                         % fold(self.blob, 1500))

    def test_the_viewport_and_the_pick_sample_the_same_camera_and_it_is_the_tracks(self):
        before = self.op(1)
        after = self.op(2)
        print("[T283-nav] before %r" % {name: before[name] for name in ("source", "assembly", "picking", "matched")})
        print("[T283-nav] after  %r" % {name: after[name] for name in ("source", "scene_source", "assembly",
                                                                       "picking", "scene", "matched")})
        self.assertEqual(before["scene_source"], "vmd-key-defaults",
                         "before the door the scene camera is not the default one: %r" % (before,))
        self.assertIn(os.path.basename(CAMERA), after["scene_source"],
                      "the scene camera source after the door does not name the file it came from: %r"
                      % (after["scene_source"],))
        self.assertEqual(after["picking"], after["assembly"],
                         "the pick's camera %r and the viewport's assembly camera %r are two cameras: the pick"
                         " does not sample the track the picture samples" % (after["picking"], after["assembly"]))
        self.assertEqual(after["scene"], after["assembly"],
                         "the scene's own camera %r is not the assembly's %r" % (after["scene"], after["assembly"]))
        self.assertEqual(after["matched"], "1",
                         "the window's own reading says the two cameras do not match after the door: %r" % (after,))
        self.assertNotEqual(after["assembly"], before["assembly"],
                            "the camera did not move at all across the door (%r): this arm would judge nothing"
                            % (after["assembly"],))


if __name__ == "__main__":
    unittest.main()
