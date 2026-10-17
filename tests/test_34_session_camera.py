#!/usr/bin/env python3
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
#   冷启的数是 worker 里真的数出来的（数在 subprocess.Popen 那条缝上），不是按耗时估的。
import hashlib
import json
import os
import struct
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from test_13_gui_shell import gui_environment, text_of  # noqa: E402

import tmp_root

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
AUTHORED = os.path.join(ROOT, "assets", "mmd-authored")


def mmd_authored(name):
    path = os.path.join(AUTHORED, name)
    if not os.path.isfile(path):
        raise AssertionError(
            "the real MMD product is not in the repository: %s -- it travels with the repository (assets/mmd-authored/, committed under ticket 48, read from there by the consumers since ticket 52"
            " instead of .dsh/ground/collect2/). Missing it = this tree is incomplete => **red** (not a skip)."
            % path)
    return path


MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MODEL_NO_TRACK = os.path.join(FIXTURES, "pendulum-tilt.pmx")
CAM_MOTION = os.path.join(FIXTURES, "camera-only.vmd")
NO_CAM_MOTION = os.path.join(FIXTURES, "pendulum-tilt.vmd")
TMP = tmp_root.tmp_dir("t34-session-camera")
CLI = os.path.join(ROOT, "build", "mmdm.exe")
CLI_ENV = "MMDM_CLI_EXE"
BUILD = 'set MMDM_QT_ROOT=<Qt root> && mise run build'

TIMELINE_SCHEMA = "mmdm_gui.timeline.dump/1"
VIEWPORT_SCHEMA = "mmdm_gui.viewport.dump/1"
GIZMO_SCHEMA = "mmdm_gui.gizmo.dump/1"

INJECTIONS = ("MMDM_TIMELINE_CACHE_CORRUPT", "MMDM_TIMELINE_TIME_BASE", "MMDM_TIMELINE_WRITE_EDIT",
              "MMDM_VIEWPORT_CORRUPT_VERTEX", "MMDM_EDIT_BYPASS", "MMDM_PICK_IGNORE_BOUNDS",
              "MMDM_PICK_NEAREST_BONE", "MMDM_GIZMO_FLIP_AXIS", "MMDM_GIZMO_IGNORE_CONSTRAINT",
              "MMDM_GIZMO_WIDGET_CORRUPT")

ASPECT_TEXT = "1.6"
CAM_FRAMES = [0, 5, 15, 22, 30]
DEFAULT_CAMERA = {"look_at": [0.0, 10.0, 0.0], "angle": [0.0, 0.0, 0.0], "distance": -45.0,
                  "fov": 30.0, "perspective": True, "eye": [0.0, 10.0, -45.0]}


def require_fixture(path):
    if not os.path.isfile(path):
        raise AssertionError("the in-repository asset %s is missing (it is in git, so only a broken tree can lack it)" % path)
    return path


def resolve_cli_exe():
    explicit = os.environ.get(CLI_ENV)
    candidates = []
    if explicit:
        candidates.append((explicit, "$%s (given explicitly)" % CLI_ENV, True))
    candidates.append((CLI, "<tree root>/build/mmdm.exe (the product of mise run build)", False))
    for path, note, was_explicit in candidates:
        if os.path.isfile(path):
            return path
        if was_explicit:
            raise AssertionError("$%s was given explicitly but it is not a file: %s\n"
                                 "**an explicit value that points at nothing = red** (not a skip). Fetch it back with: %s" % (CLI_ENV, path, BUILD))
    raise unittest.SkipTest(
        "%s is missing (camera_dump is the **independent** producer of this ticket: the matrices of the session camera are checked against it, self-certification is not allowed).\n"
        "the candidates that were looked for (in lookup order): %s; fetch it back with: %s"
        % (CLI, "; ".join("%s -> %s (does not exist)" % (note, path) for path, note, _ in candidates), BUILD))


def run_gui(*argv, **kwargs):
    platform = kwargs.pop("platform", "offscreen")
    extra = kwargs.pop("env", None) or {}
    if kwargs:
        raise TypeError("run_gui received surplus keyword arguments: %r" % (kwargs,))
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    for name in INJECTIONS:
        env.pop(name, None)
    if platform:
        env["QT_QPA_PLATFORM"] = platform
    else:
        env.pop("QT_QPA_PLATFORM", None)
    for name, value in extra.items():
        if value is None:
            env.pop(name, None)
        else:
            env[name] = value
    return subprocess.run([environment.exe, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT, env=env)


def run_cli(*argv, **kwargs):
    """起一次命令行那个程序。注入那一族由调用方点名，别的从环境里摘掉（一个残留的注入不改读数）。"""
    extra = kwargs.pop("env", None) or {}
    if kwargs:
        raise TypeError("run_cli received surplus keyword arguments: %r" % (kwargs,))
    exe = resolve_cli_exe()
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    for name in INJECTIONS:
        env.pop(name, None)
    for name, value in extra.items():
        if value is None:
            env.pop(name, None)
        else:
            env[name] = value
    return subprocess.run([exe, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT, env=env)


def load_json_text(text):
    return json.loads(text, parse_int=float)


def read_json(path):
    if not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8") as handle:
        return load_json_text(handle.read())


def timeline_dump(name, *argv, **kwargs):
    """时间轴那条读数（**算子面**，一次命令行进程）：它从前是窗口程序的一条内部入口 ——
    换的是启动器，不是判据（同一个名字、同一份声明、同一组具名拒绝，产物一个字节不变）。"""
    path = os.path.join(TMP, name)
    proc = run_cli("timeline_dump", "--output", path, "--model", kwargs.pop("model", MODEL),
                   "--motion", kwargs.pop("motion", CAM_MOTION), *argv, env=kwargs.pop("env", None))
    return proc, read_json(path)


def viewport_dump(name, *argv, **kwargs):
    """视口那一批字节的**读数**（**算子面**，一次命令行进程）：它从前是窗口程序的一条内部入口 ——
    换的是启动器，不是判据（同一个名字、同一份声明、同一组具名拒绝，产物一个字节不变）。"""
    path = os.path.join(TMP, name)
    proc = run_cli("viewport_dump", "--output", path, "--model", kwargs.pop("model", MODEL),
                   "--viewport-size", "1280x800", *argv, env=kwargs.pop("env", None))
    return proc, read_json(path)


def gizmo_dump(name, ops, *argv, **kwargs):
    path = os.path.join(TMP, name)
    argv2 = ["gizmo_dump", "--output", path, "--model", kwargs.pop("model", MODEL),
             "--viewport-size", "1280x800"]
    for op in ops:
        argv2 += ["--op", op]
    argv2 += list(argv)
    #   票 05：手柄那条读数是 mmdm.exe 的算子面（换的是启动器，不是判据）。
    proc = run_cli(*argv2, env=kwargs.pop("env", None))
    return proc, read_json(path)


def camera_dump(name, motion, frames, aspect=ASPECT_TEXT):
    out = os.path.join(TMP, name)
    proc = run_cli("camera_dump", "--motion", motion, "--start", "0", "--end", str(max(frames)),
                   "--aspect", aspect, "--output", out)
    rows = {}
    if os.path.isfile(out):
        with open(out, encoding="utf-8") as handle:
            for line in handle:
                if line.strip():
                    row = load_json_text(line)
                    rows[int(row["frame"])] = row
    return proc, rows


def packed(values):
    return [struct.pack("<f", float(v)) for v in values]


def camera_fov(camera):
    return camera["fov"] if "fov" in camera else camera["fov_degrees"]


def camera_matrix_sha256(view, projection):
    payload = b"".join(packed(view)) + b"".join(packed(projection))
    return hashlib.sha256(payload).hexdigest()


class CameraComparison(unittest.TestCase):
    def assert_same_matrix(self, mine, theirs, what, context):
        self.assertEqual(len(mine), 16, "%s does not have 16 components (%s)" % (what, context))
        self.assertEqual(len(theirs), 16, "%s does not have 16 components (%s)" % (what, context))
        for index, (left, right) in enumerate(zip(mine, theirs)):
            self.assertEqual(struct.pack("<f", float(left)), struct.pack("<f", float(right)),
                             "%s component %d is **not bit-identical**: %r vs %r (%s)"
                             % (what, index, left, right, context))

    def assert_same_camera(self, mine, theirs, context):
        for key in ("frame", "distance", "fov", "perspective"):
            self.assertEqual(mine[key], theirs[key], "the %s of %s differs (%s)" % (context, key, key))
        for key in ("look_at", "angle", "eye"):
            self.assertEqual(packed(mine[key]), packed(theirs[key]),
                             "the %s of %s is not bit-identical: %r vs %r" % (context, key, mine[key], theirs[key]))
        self.assert_same_matrix(mine["view"], theirs["view"], "the view of %s" % context, context)
        self.assert_same_matrix(mine["projection"], theirs["projection"], "the projection of %s" % context, context)


class SessionCameraMatchesCameraDump(CameraComparison):
    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        require_fixture(MODEL)
        require_fixture(CAM_MOTION)
        cls.proc, cls.data = timeline_dump("cam-dump.json", "--scrub",
                                           ",".join(str(f) for f in CAM_FRAMES),
                                           "--camera-aspect", ASPECT_TEXT)
        cls.cli_proc, cls.rows = camera_dump("cam-dump-ref.jsonl", CAM_MOTION, CAM_FRAMES)

    def test_dump_is_green_and_schema_is_pinned(self):
        self.assertEqual(self.proc.returncode, 0, text_of(self.proc))
        self.assertEqual(self.data["schema"], TIMELINE_SCHEMA)
        self.assertEqual(self.data["camera_keyframes"], 3, "camera-only.vmd has 3 camera keys")
        self.assertEqual(self.data["camera_track_source"], "motion(%s)" % CAM_MOTION)
        self.assertEqual(struct.pack("<f", self.data["camera_aspect"]),
                         struct.pack("<f", float(ASPECT_TEXT)))
        self.assertEqual([s["frame"] for s in self.data["requests"]], CAM_FRAMES)
        for sample in self.data["requests"]:
            self.assertIn("camera", sample, "the request is missing camera")
            for key in ("source", "from_track", "frame", "look_at", "angle", "distance", "fov",
                        "perspective", "eye", "aspect", "view", "projection", "matrix_sha256"):
                self.assertIn(key, sample["camera"], "the session camera is missing %s" % key)
            self.assertEqual(sample["camera"]["source"], "motion(%s)" % CAM_MOTION)
            self.assertTrue(sample["camera"]["from_track"], "when there is a camera track from_track must be true")
            self.assertEqual(sample["camera"]["frame"], sample["frame"],
                             "the frame number of the session camera must be exactly the one that was requested")

    def test_camera_dump_is_green(self):
        self.assertEqual(self.cli_proc.returncode, 0, text_of(self.cli_proc))
        for frame in CAM_FRAMES:
            self.assertIn(frame, self.rows, "camera_dump is missing frame %d" % frame)

    def test_every_frame_matches_the_camera_dump_export_path(self):
        for sample in self.data["requests"]:
            frame = sample["frame"]
            context = "frame %d (timeline_dump vs camera_dump --aspect %s)" % (frame, ASPECT_TEXT)
            print("[INFO] t34 frame=%d session camera eye=%r distance=%r"
                  % (frame, sample["camera"]["eye"], sample["camera"]["distance"]))
            print("[INFO] t34 frame=%d session view      =%r" % (frame, sample["camera"]["view"]))
            print("[INFO] t34 frame=%d camera_dump view=%r" % (frame, self.rows[frame]["view"]))
            self.assert_same_camera(sample["camera"], self.rows[frame], context)

    def test_the_printed_digest_is_the_sha256_of_the_printed_matrices(self):
        for sample in self.data["requests"]:
            self.assertEqual(sample["camera"]["matrix_sha256"],
                             camera_matrix_sha256(sample["camera"]["view"], sample["camera"]["projection"]),
                             "the camera matrix digest of frame %d is not the sha256 of the two matrices it printed itself"
                             % sample["frame"])


class RealMmdProductSessionCameraTest(CameraComparison):
    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        require_fixture(MODEL)
        cls.motion = mmd_authored("cam-authored.vmd")
        cls.frames = [0, 5, 15, 26, 30]
        cls.proc, cls.data = timeline_dump("cam-authored.json", "--scrub",
                                           ",".join(str(f) for f in cls.frames),
                                           "--camera-aspect", ASPECT_TEXT, motion=cls.motion)
        cls.cli_proc, cls.rows = camera_dump("cam-authored-ref.jsonl", cls.motion, cls.frames)

    def test_every_frame_matches_the_camera_dump_export_path(self):
        self.assertEqual(self.proc.returncode, 0, text_of(self.proc))
        self.assertEqual(self.cli_proc.returncode, 0, text_of(self.cli_proc))
        for sample in self.data["requests"]:
            frame = sample["frame"]
            self.assert_same_camera(sample["camera"], self.rows[frame],
                                    "frame %d (real MMD product cam-authored.vmd)" % frame)

    def test_the_camera_actually_moves_between_those_frames(self):
        eyes = packed(self.data["requests"][0]["camera"]["eye"])
        self.assertTrue(any(packed(s["camera"]["eye"]) != eyes for s in self.data["requests"]),
                        "the camera does not move on any of the 5 frames of this real camera motion => that control is vacuous")


class CameraAspectTest(CameraComparison):
    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        require_fixture(MODEL)
        require_fixture(CAM_MOTION)
        cls.wide_proc, cls.wide = timeline_dump("aspect-wide.json", "--scrub", "15",
                                                "--camera-aspect", ASPECT_TEXT)
        cls.tall_proc, cls.tall = timeline_dump("aspect-tall.json", "--scrub", "15",
                                                "--camera-aspect", "0.75")
        cls.tall_ref, cls.tall_rows = camera_dump("aspect-tall-ref.jsonl", CAM_MOTION, [0, 15],
                                                  aspect="0.75")

    def test_the_aspect_reaches_the_projection_and_the_reference_path(self):
        self.assertEqual(self.wide_proc.returncode, 0, text_of(self.wide_proc))
        self.assertEqual(self.tall_proc.returncode, 0, text_of(self.tall_proc))
        wide = self.wide["requests"][0]["camera"]
        tall = self.tall["requests"][0]["camera"]
        self.assertEqual(packed(wide["eye"]), packed(tall["eye"]),
                         "with a changed aspect the semantic parameters (eye) must not change (it belongs to the matrix only)")
        self.assertEqual(packed(wide["look_at"]), packed(tall["look_at"]))
        self.assertNotEqual(packed(wide["projection"]), packed(tall["projection"]),
                            "with a changed aspect the projection matrix must change too -- otherwise this parameter carries nothing")
        self.assert_same_matrix(tall["projection"], self.tall_rows[15]["projection"],
                                "the projection at aspect=0.75", "(timeline_dump vs camera_dump)")

    def test_a_bad_aspect_is_refused_by_name(self):
        proc = run_cli("timeline_dump", "--output", os.path.join(TMP, "bad-aspect.json"), "--model", MODEL,
                       "--motion", CAM_MOTION, "--camera-aspect", "0")
        self.assertEqual(proc.returncode, 2, text_of(proc))
        self.assertIn("--camera-aspect", text_of(proc))
        self.assertIn("> 0", text_of(proc))


class DefaultCameraFallbackTest(CameraComparison):
    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        require_fixture(MODEL_NO_TRACK)
        require_fixture(NO_CAM_MOTION)
        cls.proc, cls.data = timeline_dump("no-track.json", "--scrub", "0,3", "--end", "3",
                                           "--camera-aspect", ASPECT_TEXT, model=MODEL_NO_TRACK,
                                           motion=NO_CAM_MOTION)

    def test_the_session_says_there_is_no_camera_track(self):
        self.assertEqual(self.proc.returncode, 0, text_of(self.proc))
        self.assertEqual(self.data["camera_keyframes"], 0)
        self.assertEqual(self.data["camera_track_source"], "",
                         "when there is no camera track camera_track_source must be the empty string (it is not the default camera)")
        for sample in self.data["requests"]:
            self.assertEqual(sample["camera"]["source"], "vmd-key-defaults")
            self.assertFalse(sample["camera"]["from_track"])
        blob = text_of(self.proc)
        self.assertIn("NOT ONE camera key", blob,
                      "falling back to the default camera has to be stated in the log (the same bookkeeping as ticket 14 section 13.7):\n%s" % blob)

    def test_the_fallback_is_exactly_the_vmd_key_defaults(self):
        for sample in self.data["requests"]:
            camera = sample["camera"]
            for key in ("look_at", "angle", "eye"):
                self.assertEqual(packed(camera[key]), packed(DEFAULT_CAMERA[key]),
                                 "at frame %d the default camera %s is not the default of ticket 14: %r vs %r"
                                 % (sample["frame"], key, camera[key], DEFAULT_CAMERA[key]))
            for key in ("distance", "fov", "perspective"):
                self.assertEqual(camera[key], DEFAULT_CAMERA[key],
                                 "at frame %d the default camera %s is not the default of ticket 14" % (sample["frame"], key))

    def test_without_a_track_the_camera_does_not_move_with_the_frame(self):
        first, second = self.data["requests"]
        self.assertNotEqual(first["camera"]["frame"], second["camera"]["frame"])
        self.assertEqual(packed(first["camera"]["view"]), packed(second["camera"]["view"]))
        self.assertEqual(packed(first["camera"]["projection"]), packed(second["camera"]["projection"]))
        self.assertEqual(first["camera"]["matrix_sha256"], second["camera"]["matrix_sha256"])


class ViewportEqualsPickingTest(CameraComparison):
    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        require_fixture(MODEL)
        require_fixture(CAM_MOTION)
        cls.vp_proc, cls.vp = viewport_dump("vp-track.json", "--motion", CAM_MOTION, "--frame", "15")
        cls.pick_proc, cls.pick = gizmo_dump("pick-track.json", ["pick:640,400"], "--motion",
                                             CAM_MOTION, "--frame", "15")
        cls.ref_proc, cls.rows = camera_dump("vp-pick-ref.jsonl", CAM_MOTION, [0, 15])

    def test_both_dumps_are_green(self):
        self.assertEqual(self.vp_proc.returncode, 0, text_of(self.vp_proc))
        self.assertEqual(self.pick_proc.returncode, 0, text_of(self.pick_proc))
        self.assertEqual(self.vp["schema"], VIEWPORT_SCHEMA)
        self.assertEqual(self.pick["schema"], GIZMO_SCHEMA)
        self.assertEqual(self.vp["camera_source"], "motion(%s)" % CAM_MOTION)
        self.assertEqual(self.pick["camera_source"], "motion(%s)" % CAM_MOTION)
        self.assertTrue(self.vp["camera_from_track"])
        self.assertTrue(self.pick["camera_from_track"])

    def test_viewport_and_picking_camera_matrices_are_bit_identical(self):
        print("[INFO] t34 viewport view = %r" % (self.vp["view"],))
        print("[INFO] t34 picking view = %r" % (self.pick["camera"]["view"],))
        self.assert_same_matrix(self.vp["view"], self.pick["camera"]["view"], "view",
                                "viewport (--viewport-dump) vs picking (gizmo_dump)")
        self.assert_same_matrix(self.vp["projection"], self.pick["camera"]["projection"], "projection",
                                "viewport (--viewport-dump) vs picking (gizmo_dump)")
        for key in ("distance", "perspective"):
            self.assertEqual(self.vp["camera"][key], self.pick["camera"][key], key)
        self.assertEqual(struct.pack("<f", camera_fov(self.vp["camera"])),
                         struct.pack("<f", camera_fov(self.pick["camera"])), "fov")
        for key in ("look_at", "angle", "eye"):
            self.assertEqual(packed(self.vp["camera"][key]), packed(self.pick["camera"][key]), key)

    def test_both_halves_agree_with_the_camera_dump_and_with_each_other(self):
        row = self.rows[15]
        for label, camera in (("viewport", self.vp["camera"]), ("picking", self.pick["camera"])):
            for key in ("look_at", "angle", "eye"):
                self.assertEqual(packed(camera[key]), packed(row[key]), "the %s of %s" % (label, key))
        self.assert_same_matrix(self.vp["projection"], row["projection"], "the projection of the viewport",
                                "vs camera_dump")
        self.assert_same_matrix(self.pick["camera"]["projection"], row["projection"],
                                "the projection of the picking", "vs camera_dump")
        self.assertEqual(self.vp["camera_matrix_sha256"], self.pick["camera_matrix_sha256"],
                         "the viewport and the picking report different camera matrix digests => they are not the same camera")
        self.assertEqual(self.vp["camera_matrix_sha256"],
                         camera_matrix_sha256(self.vp["view"], self.vp["projection"]))

    def test_picking_with_a_camera_track_is_not_the_default_camera(self):
        row = self.rows[15]
        self.assertNotEqual(packed(self.pick["camera"]["eye"]), packed(DEFAULT_CAMERA["eye"]),
                            "the picking used the eye of the default camera => it does not consume the camera track of the motion")
        self.assertNotEqual(self.pick["camera"]["distance"], DEFAULT_CAMERA["distance"],
                            "the picking used the distance of the default camera (-45) => it does not consume the camera track of the motion")
        self.assertEqual(self.pick["camera"]["distance"], row["distance"])


class ViewportEqualsPickingWithoutTrackTest(CameraComparison):
    def test_both_halves_fall_back_to_the_same_default_camera(self):
        os.makedirs(TMP, exist_ok=True)
        require_fixture(MODEL_NO_TRACK)
        require_fixture(NO_CAM_MOTION)
        vp_proc, vp = viewport_dump("vp-notrack.json", "--motion", NO_CAM_MOTION, "--frame", "0",
                                    model=MODEL_NO_TRACK)
        pick_proc, pick = gizmo_dump("pick-notrack.json", ["pick:640,400"], "--motion", NO_CAM_MOTION,
                                     "--frame", "0", model=MODEL_NO_TRACK)
        self.assertEqual(vp_proc.returncode, 0, text_of(vp_proc))
        self.assertEqual(pick_proc.returncode, 0, text_of(pick_proc))
        for label, data in (("viewport", vp), ("picking", pick)):
            self.assertEqual(data["camera_source"], "vmd-key-defaults", label)
            self.assertFalse(data["camera_from_track"], label)
        for key in ("look_at", "angle", "eye"):
            self.assertEqual(packed(vp["camera"][key]), packed(DEFAULT_CAMERA[key]), key)
            self.assertEqual(packed(vp["camera"][key]), packed(pick["camera"][key]), key)
        self.assert_same_matrix(vp["view"], pick["camera"]["view"], "view",
                                "with no camera track: viewport vs picking")
        self.assertEqual(vp["camera_matrix_sha256"], pick["camera_matrix_sha256"])


class CameraFollowsTheFrameTest(CameraComparison):
    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        require_fixture(MODEL)
        require_fixture(CAM_MOTION)
        cls.proc, cls.data = timeline_dump("frames-5-9.json", "--scrub", "5,9",
                                           "--camera-aspect", ASPECT_TEXT)
        cls.cli_proc, cls.rows = camera_dump("frames-5-9-ref.jsonl", CAM_MOTION, [0, 5, 9, 15])

    def test_scrubbing_moves_the_session_camera(self):
        self.assertEqual(self.proc.returncode, 0, text_of(self.proc))
        five, nine = self.data["requests"]
        self.assertEqual([five["frame"], nine["frame"]], [5, 9])
        print("[INFO] t34 frame 5 view = %r" % (five["camera"]["view"],))
        print("[INFO] t34 frame 9 view = %r" % (nine["camera"]["view"],))
        self.assertNotEqual(packed(five["camera"]["view"]), packed(nine["camera"]["view"]),
                            "the camera of frame 5 and the camera of frame 9 are identical => the session camera does not follow the frame")
        self.assertNotEqual(packed(five["camera"]["eye"]), packed(nine["camera"]["eye"]))
        self.assertNotEqual(five["camera"]["matrix_sha256"], nine["camera"]["matrix_sha256"])
        for sample in (five, nine):
            self.assert_same_camera(sample["camera"], self.rows[sample["frame"]],
                                    "frame %d (scrubbing)" % sample["frame"])

    def test_play_and_scrub_give_the_same_camera_at_every_frame(self):
        play_proc, play = timeline_dump("frames-play.json", "--play", "0-9",
                                        "--camera-aspect", ASPECT_TEXT)
        scrub_proc, scrub = timeline_dump("frames-scrub.json", "--scrub",
                                          ",".join(str(f) for f in range(10)),
                                          "--camera-aspect", ASPECT_TEXT)
        self.assertEqual(play_proc.returncode, 0, text_of(play_proc))
        self.assertEqual(scrub_proc.returncode, 0, text_of(scrub_proc))
        self.assertEqual([s["kind"] for s in play["requests"]], ["play"] * 10)
        for left, right in zip(play["requests"], scrub["requests"]):
            self.assertEqual(left["frame"], right["frame"])
            self.assertEqual(left["camera"]["source"], right["camera"]["source"])
            self.assertEqual(packed(left["camera"]["view"]), packed(right["camera"]["view"]),
                             "frame %d: playing and scrubbing give different cameras" % left["frame"])
            self.assertEqual(left["camera"]["matrix_sha256"], right["camera"]["matrix_sha256"])


class NoSecondCameraCopyTest(CameraComparison):
    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        require_fixture(MODEL)
        require_fixture(CAM_MOTION)
        cls.sequence = "0,1,2,1"
        cls.on_proc, cls.on = timeline_dump("cache-on.json", "--scrub", cls.sequence,
                                            "--camera-aspect", ASPECT_TEXT)
        cls.off_proc, cls.off = timeline_dump("cache-off.json", "--scrub", cls.sequence,
                                              "--no-frame-cache", "--camera-aspect", ASPECT_TEXT)
        cls.ref_proc, cls.rows = camera_dump("cache-ref.jsonl", CAM_MOTION, [0, 1, 2])

    def test_cache_off_is_bit_identical_for_the_camera_too(self):
        self.assertEqual(self.on_proc.returncode, 0, text_of(self.on_proc))
        self.assertEqual(self.off_proc.returncode, 0, text_of(self.off_proc))
        self.assertTrue(any(s["cache"] == "hit" for s in self.on["requests"]),
                        "this sequence must really contain one cache hit, otherwise this comparison is vacuous: %r"
                        % [s["cache"] for s in self.on["requests"]])
        self.assertEqual([s["cache"] for s in self.off["requests"]], ["off"] * 4)
        self.assertEqual([s["frame"] for s in self.on["requests"]], [0, 1, 2, 1])
        self.assertEqual([s["cache"] for s in self.on["requests"]][-1], "hit",
                         "the repeated frame at the end must really hit the cache: %r" % [s["cache"] for s in self.on["requests"]])
        for left, right in zip(self.on["requests"], self.off["requests"]):
            self.assertEqual(left["camera"]["source"], right["camera"]["source"])
            self.assertEqual(packed(left["camera"]["view"]), packed(right["camera"]["view"]),
                             "frame %d: cache on and cache off give different cameras" % left["frame"])
            self.assertEqual(left["camera"]["matrix_sha256"], right["camera"]["matrix_sha256"])

    def test_the_camera_does_not_come_from_the_cache(self):
        proc, data = timeline_dump("cache-corrupt.json", "--scrub", self.sequence,
                                   "--camera-aspect", ASPECT_TEXT,
                                   env={"MMDM_TIMELINE_CACHE_CORRUPT": "off-by-one"})
        self.assertEqual(proc.returncode, 1, "the cache guard of ticket 15 must still be red: %s" % text_of(proc))
        self.assertTrue(any(s["cache_mismatch"] for s in data["requests"]),
                        "the injection did not take effect (not one cache_mismatch) => this control is vacuous")
        for sample in data["requests"]:
            self.assert_same_camera(sample["camera"], self.rows[sample["frame"]],
                                    "frame %d (the session camera when the cache was injected with the previous frame)" % sample["frame"])
            self.assertIn("$MMDM_TIMELINE_CACHE_CORRUPT=off-by-one", text_of(proc))

    def test_asking_the_same_frame_twice_gives_the_same_camera(self):
        first, second = self.on["requests"][1], self.on["requests"][3]
        self.assertEqual(first["frame"], second["frame"])
        self.assertEqual(second["cache"], "hit")
        self.assertEqual(packed(first["camera"]["view"]), packed(second["camera"]["view"]))
        self.assertEqual(packed(first["camera"]["projection"]), packed(second["camera"]["projection"]))
        self.assertEqual(first["camera"]["matrix_sha256"], second["camera"]["matrix_sha256"])


class ShellContractTest(unittest.TestCase):
    def test_smoke_test_still_reports_the_13_key_widgets(self):
        proc = run_gui("--smoke-test")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        self.assertIn("key widgets=15/15", blob)
        self.assertTrue(all(n in blob for n in ("mmdm_menu_file", "mmdm_menu_edit", "mmdm_menu_view", "mmdm_menu_help")), "all four menus are there by objectName (the interface copy goes through the language catalog, the criterion does not judge the wording): %s" % blob)


if __name__ == "__main__":
    unittest.main()
