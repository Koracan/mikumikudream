#!/usr/bin/env python3
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
import json
import os
import re
import struct
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _extra in (HERE, TOOLS):
    if _extra not in sys.path:
        sys.path.insert(0, _extra)

import hashing  # noqa: E402
from account_declaration_support import accounting_line_problems, declared_a_reading  # noqa: E402
from test_13_gui_shell import gui_environment  # noqa: E402
from api_json_support import entry_listing_text, entry_page_text  # noqa: E402

import tmp_root

FIXTURE_MODEL = "assets/fixtures/single-joint-pendulum.pmx"
FIXTURE_MOTION = "assets/fixtures/single-joint-pendulum.vmd"
FIXTURE_BONES = 4
BONE_PIVOT = 1

PICK_MODEL = "assets/fixtures/pendulum-free.pmx"
PICK_MOTION = "assets/fixtures/pendulum-free.vmd"
PICK_BONE = 1
PICK_BONE_NAME = "支点"
OTHER_BONE_NAME = "棒"

TMP = tmp_root.tmp_dir("t64-window-input-parity")

INJECTIONS = ("MMDM_FILE_DIALOG_ANSWERS", "MMDM_TIMELINE_SHRINK_LAST_FRAME",
              "MMDM_TIMELINE_CACHE_CORRUPT", "MMDM_TIMELINE_TIME_BASE",
              "MMDM_TIMELINE_WRITE_EDIT", "MMDM_EDIT_BYPASS", "MMDM_RESTORE_BYPASS",
              "MMDM_TAKEOVER_BYPASS", "MMDM_VIEWPORT_CORRUPT_VERTEX", "MMDM_RHI_BACKEND",
              "MMDM_WINDOW_NO_FRAME_CACHE", "MMDM_WINDOW_ZERO_VIEWPORT")

HEX64 = r"[0-9a-f]{64}"

# [STEP] 里那一格是"这一次输入怎么写的"：--op 那条路交一个动词串，脚本那条路交算子名加参数（可能带空格）。
STEP = re.compile(
    r"^\[STEP\] window op (?P<index>[0-9]+) (?P<op>.+?) ok=(?P<ok>[01]) status=(?P<status>[^ ]+) "
    r"action=(?P<action>[^ ]+) command=(?P<command>[^ ]+) account_delta=(?P<account_delta>-?[0-9]+) "
    r"account_lines=(?P<account_lines>[0-9]+) record_delta=(?P<record_delta>-?[0-9]+) "
    r"record_lines=(?P<record_lines>[0-9]+) upload=(?P<upload>[^ ]+) viewport=(?P<viewport>[^ ]+) "
    r"upload_vertices=(?P<upload_vertices>[0-9]+) upload_indices=(?P<upload_indices>[0-9]+) "
    r"upload_frame=(?P<upload_frame>-?[0-9]+) state=(?P<state>.*?) "
    r"upload_error=(?P<upload_error>.*?) message=(?P<message>.*)$")
PIXELS = re.compile(
    r"^\[PIXELS\] window op (?P<index>[0-9]+) widget=(?P<widget_w>[0-9]+)x(?P<widget_h>[0-9]+) "
    r"assembly=(?P<assembly_w>[0-9]+)x(?P<assembly_h>[0-9]+) "
    r"picking=(?P<picking_w>[0-9]+)x(?P<picking_h>[0-9]+) matched=(?P<matched>[01]) "
    r"assembly_aspect=(?P<assembly_aspect>[^ ]+) picking_aspect=(?P<picking_aspect>[^ ]+)$")
TIMELINE = re.compile(
    r"^\[TIMELINE\] window op (?P<index>[0-9]+) slider=(?P<slider>-?[0-9]+) frame=(?P<frame>-?[0-9]+) "
    r"session_frame=(?P<session_frame>-?[0-9]+) matched=(?P<matched>[01]) start=(?P<start>-?[0-9]+) "
    r"end=(?P<end>-?[0-9]+) load_end=(?P<load_end>-?[0-9]+) playing=(?P<playing>[01]) "
    r"has_session=(?P<has_session>[01]) cache=(?P<cache>[^ ]+) error=(?P<error>.*)$")
TIMELINE_LIVE = re.compile(
    r"^\[TIMELINE-LIVE\] window op (?P<index>[0-9]+) no_session=(?P<no_session>[01]) "
    r"frame_label=(?P<frame_label>.*?) time_label=(?P<time_label>.*?) "
    r"data_label=(?P<data_label>.*?) slider=(?P<slider>-?[0-9]+) "
    r"range=(?P<range_start>-?[0-9]+)[.][.](?P<range_end>-?[0-9]+)$")
PROPS = re.compile(
    r"^\[PROPS\] window op (?P<index>[0-9]+) bone=(?P<bone>-?[0-9]+) name='(?P<name>[^']*)' "
    r"frame=(?P<frame>-?[0-9]+) has_bone=(?P<has_bone>[01]) fields=(?P<fields>[0-9]+) "
    r"matched=(?P<matched>[01]) live=\[(?P<live>[^\]]*)\] conclusion=\[(?P<conclusion>[^\]]*)\] "
    r"pose_line=(?P<pose_line>.*)$")
OUTLINE = re.compile(
    r"^\[OUTLINE\] window op (?P<index>[0-9]+) rows=(?P<rows>[0-9]+) session_bones=(?P<session_bones>[0-9]+) "
    r"rows_matched=(?P<rows_matched>[01]) selected_row=(?P<selected_row>-?[0-9]+) "
    r"row_bone=(?P<row_bone>-?[0-9]+) conclusion_bone=(?P<conclusion_bone>-?[0-9]+) "
    r"selected_name='(?P<selected_name>[^']*)' matched=(?P<matched>[01])$")
SHOT = re.compile(
    r"^\[OK\] gui screenshot: path=(?P<path>.+?) size=(?P<width>[0-9]+)x(?P<height>[0-9]+) "
    r"requested=(?P<req_w>[0-9]+)x(?P<req_h>[0-9]+) bytes=(?P<bytes>[0-9]+) sha256=(?P<sha256>[0-9a-f]{64}) "
    r"colors=(?P<colors>[0-9]+) nonblank=(?P<nonblank>true|false) scaled=(?P<scaled>[01]) "
    r"platform=(?P<platform>[^ ]+) fontdir=(?P<fontdir>.+)$")
PROBE_INFO = re.compile(
    r"^\[INFO\] gui window probe: platform=(?P<platform>[^ ]+) window=(?P<window>[^ ]+) "
    r"viewport=(?P<width>[0-9]+)x(?P<height>[0-9]+) ")
SMOKE_VIEWPORT = re.compile(
    r"^\[OK\]\s+mmdm_viewport \[[^\]]*\]: visible=1 size=(?P<width>[0-9]+)x(?P<height>[0-9]+)$")
ACTION_LINE = re.compile(r"^\[OK\]\s+window action (?P<name>[^ ]+) ")
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def call(the_operator, **params):
    """脚本里一条算子调用的实参：算子名加参数，参数照声明点名。"""
    return ", ".join(["%r" % the_operator] + ["%s=%r" % (key, value) for key, value in sorted(params.items())])


def script_file(ops):
    """同一串调用落同一份脚本：同一串调用因此仍只起一次窗口（预算那头也不动）。"""
    key = tuple(ops)
    path = SCRIPTS.get(key)
    if ops and path is None:
        if not os.path.isdir(TMP):
            os.makedirs(TMP)
        path = os.path.join(TMP, "script-%d-%02d.py" % (os.getpid(), len(SCRIPTS)))
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("import mmdm\n" + "".join("mmdm.invoke_operator(%s)\n" % op for op in ops))
        SCRIPTS[key] = path
    return path


PRODUCT_OPS = ("'save_project'", "'export_baked_vmd'", "'dump_bones'")
PRODUCT_MODES = ("--shot", "--screenshot", "--viewport-dump", "--project-save")
LAUNCHES = {}
SCRIPTS = {}


def launch_key(program, argv, env):
    knobs = tuple(sorted((name, value) for name, value in env.items()
                         if name.startswith("MMDM_")))
    return (program, tuple(argv), knobs, env.get("QT_QPA_PLATFORM"))


def reusable(argv, ops):
    if any(op.startswith(PRODUCT_OPS) for op in ops):
        return False
    return not any(arg in PRODUCT_MODES for arg in argv)


def launch(program, argv, env, ops):
    key = launch_key(program, argv, env)
    for recorded, proc in LAUNCHES.get(key, ()):
        if recorded == ops:
            return proc
    proc = subprocess.run([program, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env=env, cwd=ROOT)
    if reusable(argv, ops):
        LAUNCHES.setdefault(key, []).append((ops, proc))
    return proc


def probe_env(platform, extra):
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = platform
    for name in INJECTIONS:
        env.pop(name, None)
    for name, value in extra.items():
        env[name] = value
    return environment.exe, env


def run_probe(*ops, **kwargs):
    platform = kwargs.pop("platform", "offscreen")
    extra = kwargs.pop("env", None) or {}
    shot = kwargs.pop("shot", None)
    profile = kwargs.pop("profile", None)
    if kwargs:
        raise TypeError("run_probe got surplus keyword arguments: %r" % (kwargs,))
    argv = ["window_probe"]
    if profile is not None:
        argv += ["--profile", profile]
    if ops:
        argv += ["--script", script_file(ops)]
    if shot is not None:
        argv += ["--shot", shot]
    program, env = probe_env(platform, extra)
    return launch(program, argv, env, tuple(ops))


def run_cli(*argv, **kwargs):
    if kwargs:
        raise TypeError("run_cli got an unexpected keyword argument: %r" % (kwargs,))
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    for name in INJECTIONS:
        env.pop(name, None)
    return subprocess.run([os.path.join(ROOT, "build", "mmdm.exe"), *argv], capture_output=True,
                          text=True, encoding="utf-8", errors="replace", env=env, cwd=ROOT)


def run_gui(*argv, **kwargs):
    platform = kwargs.pop("platform", "offscreen")
    if kwargs:
        raise TypeError("run_gui got surplus keyword arguments: %r" % (kwargs,))
    program, env = probe_env(platform, {})
    return launch(program, argv, env, ())


def text_of(proc):
    return proc.stdout + proc.stderr


def _line_map(proc, pattern):
    out = {}
    for line in proc.stdout.splitlines():
        match = pattern.match(line.strip())
        if match:
            fields = match.groupdict()
            fields["raw"] = line.strip()
            out[int(fields["index"])] = fields
    return out


def steps(proc):
    return _line_map(proc, STEP)


def pixels_lines(proc):
    return _line_map(proc, PIXELS)


def timelines(proc):
    return _line_map(proc, TIMELINE)


def timeline_live(proc):
    return _line_map(proc, TIMELINE_LIVE)


def props(proc):
    return _line_map(proc, PROPS)


def outlines(proc):
    return _line_map(proc, OUTLINE)


def probe_info(proc):
    for line in proc.stdout.splitlines():
        match = PROBE_INFO.match(line.strip())
        if match:
            return match.groupdict()
    return None


def smoke_viewport_size(proc):
    for line in proc.stdout.splitlines():
        match = SMOKE_VIEWPORT.match(line.strip())
        if match:
            return int(match.group("width")), int(match.group("height"))
    return None


def shot_line_of(proc):
    for line in proc.stdout.splitlines():
        match = SHOT.match(line.strip())
        if match:
            return match.groupdict()
    return None


def png_ihdr(path):
    with open(path, "rb") as handle:
        head = handle.read(33)
    if head[:8] != PNG_MAGIC:
        raise AssertionError("%s is not a PNG (the first 8 bytes = %r)" % (path, head[:8]))
    length, chunk = struct.unpack(">I4s", head[8:16])
    if chunk != b"IHDR":
        raise AssertionError("the first chunk of %s is not IHDR (%r)" % (path, chunk))
    if length != 13:
        raise AssertionError("the IHDR length of %s is not 13 (%d)" % (path, length))
    return struct.unpack(">IIBB", head[16:26])


def sha256_of(path):
    return hashing.sha256_file(path)


def tmp_path(name):
    if not os.path.isdir(TMP):
        os.makedirs(TMP)
    return os.path.join(TMP, name)


def _rm(path):
    try:
        os.remove(path)
    except OSError:
        pass


NO_WORLD = "none"


def viewport_size_of(platform, profile=None):
    proc = run_probe(*(FIXTURE + [call("set_frame", frame=5)]), platform=platform, profile=profile)
    if proc.returncode != 0:
        raise AssertionError("the probe that measures the viewport went red:\n%s" % text_of(proc))
    boxes = re.findall(r"viewport=(\d+)x(\d+)", proc.stdout)
    if not boxes:
        raise AssertionError("the probe has no viewport=WxH on its [VIEWPORT] line:\n%s" % text_of(proc))
    width, height = boxes[-1]
    return (int(width), int(height))


def pick_pixel(platform, profile=None):
    width, height = viewport_size_of(platform, profile=profile)
    dump = tmp_path("pick-pixel-%dx%d.json" % (width, height))
    argv = ["gizmo_dump", "--output", dump, "--model", PICK_MODEL, "--motion", PICK_MOTION]
    if profile is not None:
        argv += ["--profile", profile]
    proc = run_cli(*(argv + ["--viewport-size", "%dx%d" % (width, height),
                             "--op", "select:%d" % PICK_BONE, "--op", "hit:translate:0,0"]))
    if proc.returncode != 0:
        raise AssertionError("gizmo_dump went red (no projected pixel for that bone):\n%s" % text_of(proc))
    with open(dump, encoding="utf-8") as handle:
        data = json.load(handle)
    hit = data["results"][1]["handle_hit"]
    px, py = hit["pivot_screen"]
    return (int(round(px)), int(round(py))), (width, height)


def field_map(text):
    out = {}
    for piece in text.split(","):
        if ":" not in piece:
            continue
        key, value = piece.split(":", 1)
        out[key.strip()] = value.strip()
    return out


def account_line_of_a_step(step):
    """这一次调用该落几行会话账：读的是产品那条算子的声明（读一次一行都不写，做一次恰好一行）；
    名字不是一条算子（窗口自己的 pointer_* / playback_ticks 那几条）就只动前台记录，会话账不动。"""
    if step["ok"] != "1":
        return 0
    name = step["command"]
    reading = declared_a_reading(name)
    if reading is None or reading:
        return 0
    return 1


FIXTURE = [call("open_model", path=FIXTURE_MODEL), call("open_motion", path=FIXTURE_MOTION)]


class ProbeCase(unittest.TestCase):
    def assert_window_input_invariant(self, proc, index, *, ok=True, status=None, account_delta=None,
                                      words=(), expected_pick=None, pick_pixel_used=None,
                                      timeline_matched=None, timeline_has_session=None,
                                      pixels_pair=None, pixels_matched=True, no_session_labels=False):
        blob = text_of(proc)
        step = steps(proc).get(index)
        self.assertIsNotNone(step, "the probe printed no [STEP] line for op #%d:\n%s" % (index, blob))
        px = pixels_lines(proc).get(index)
        self.assertIsNotNone(px, "op #%d is missing its [PIXELS] line (one of the two newer evidence lines):\n%s"
                             % (index, blob))
        expected = account_line_of_a_step(step) if account_delta is None else account_delta
        problems = accounting_line_problems(step)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(int(step["account_delta"]) + int(step["record_delta"]), 1,
                         "op '%s' wrote %s session-account line(s) and %s front-end-record line(s) (expected"
                         " exactly ONE line altogether) - was this one not wired to the session?:\n%s"
                         % (step["op"], step["account_delta"], step["record_delta"], step["raw"]))
        self.assertEqual(step["account_delta"], str(expected),
                         "op '%s' grew the session account by %s lines (expected %s; the front-end record took"
                         " %s) - the account is what the session records about itself\n%s"
                         % (step["op"], step["account_delta"], expected, step["record_delta"], step["raw"]))
        self.assertEqual(step["ok"], "1" if ok else "0", step["raw"])
        if status is not None:
            self.assertEqual(step["status"], status, step["raw"])
        for word in words:
            self.assertIn(word, step["message"],
                          "the wording of op '%s' does not name '%s':\n%s" % (step["op"], word, step["raw"]))
        if expected_pick is not None:
            selected = step["state"].split("selected_bone=")[1].split(" ")[0]
            selected_name = step["state"].split("selected_name=")[1].split(" ")[0]
            actual = int(selected)
            where = ("%d, %d" % pick_pixel_used) if pick_pixel_used is not None else "?"
            if actual != expected_pick:
                self.fail("picking on the **projected pixel** (%s) of bone #%d '%s' hit #%d %s instead - "
                          "the pixel used for picking is not the pair used for assembly (the painted image and the ray "
                          "that was clicked do not come from the same camera).\n%s\n%s"
                          % (where, expected_pick, PICK_BONE_NAME, actual, selected_name,
                             px["raw"], step["raw"]))
            self.assertIn(PICK_BONE_NAME, step["message"], step["raw"])
            self.assertIn("bones / hit", step["message"], step["raw"])
        widget = (px["widget_w"], px["widget_h"])
        assembly = (px["assembly_w"], px["assembly_h"])
        picking = (px["picking_w"], px["picking_h"])
        if pixels_matched:
            self.assertEqual(px["matched"], "1",
                             "the pixel used for assembly (%s) and the pixel used for picking (%s) are not the same pair (widget=%s): "
                             "is that constant back again?\n%s"
                             % ("x".join(assembly), "x".join(picking), "x".join(widget), px["raw"]))
            self.assertEqual(assembly, widget, px["raw"])
            self.assertEqual(picking, widget,
                             "the pixel used for **picking** (%s) is not the pair of the viewport widget (%s) - the ray that was "
                             "clicked and the painted image do not come from the same camera:\n%s"
                             % ("x".join(picking), "x".join(widget), px["raw"]))
            self.assertNotEqual(widget, ("0", "0"), px["raw"])
            if pixels_pair is not None:
                self.assertEqual(widget, ("%d" % pixels_pair[0], "%d" % pixels_pair[1]), px["raw"])
        else:
            self.assertEqual(px["matched"], "0",
                             "when the size is zero matched must not be 1 (that would take 'no pixel' for green):\n%s" % px["raw"])
            self.assertEqual(picking, ("0", "0"), px["raw"])
        timeline = timelines(proc).get(index)
        self.assertIsNotNone(timeline, "op #%d is missing its [TIMELINE] line:\n%s" % (index, blob))
        if timeline_matched is not None:
            self.assertEqual(timeline["matched"], "1" if timeline_matched else "0", timeline["raw"])
        if timeline_has_session is not None:
            self.assertEqual(timeline["has_session"], "1" if timeline_has_session else "0",
                             timeline["raw"])
        if no_session_labels:
            live = timeline_live(proc).get(index)
            self.assertIsNotNone(live, "op #%d is missing its [TIMELINE-LIVE] line:\n%s" % (index, blob))
            self.assertEqual(live["no_session"], "1",
                             "the session is already empty but the live label of the timeline widget does not say 'no session': %s" % live["raw"])
            self.assertTrue(live["frame_label"].strip(),
                            "the session is already empty but the frame-number field is blank: %s" % live["raw"])
            self.assertEqual(live["slider"], "0",
                             "the session is already empty but the slider is still parked at the old position: %s" % live["raw"])
            self.assertEqual((live["range_start"], live["range_end"]), ("0", "0"), live["raw"])
            self.assertEqual(timeline["has_session"], "0", timeline["raw"])
            self.assertEqual(timeline["matched"], "1", timeline["raw"])
        return step, px, timeline


class PixelsOneSourceTest(ProbeCase):
    @classmethod
    def setUpClass(cls):
        cls.pixel, cls.size = pick_pixel("offscreen")
        cls.ops = [call("open_model", path=PICK_MODEL), call("open_motion", path=PICK_MOTION),
                   call("pick", x=cls.pixel[0], y=cls.pixel[1])]
        cls.proc = run_probe(*cls.ops)
        cls.blob = text_of(cls.proc)

    def test_the_probe_is_green(self):
        self.assertEqual(self.proc.returncode, 0, self.blob)

    def test_every_op_keeps_the_assembly_and_the_picking_pixels_identical(self):
        for index in range(len(self.ops)):
            self.assert_window_input_invariant(self.proc, index, pixels_pair=self.size)

    def test_the_pixels_are_not_the_old_constant(self):
        self.assertNotEqual(self.size, (1280, 800),
                            "the viewport widget happens to be exactly 1280x800 in offscreen mode: the criterion of this case becomes vacuous")
        px = pixels_lines(self.proc)[0]
        self.assertNotEqual((px["picking_w"], px["picking_h"]), ("1280", "800"), px["raw"])

    def test_the_known_bone_is_picked_at_the_pixel_it_projects_to(self):
        step, px, _ = self.assert_window_input_invariant(
            self.proc, 2, expected_pick=PICK_BONE, pick_pixel_used=self.pixel,
            timeline_matched=True, timeline_has_session=True)
        self.assertIn("pixel (%d, %d)" % self.pixel, step["message"], step["raw"])
        self.assertEqual(px["matched"], "1", px["raw"])


class NewProjectResetTest(ProbeCase):
    @classmethod
    def setUpClass(cls):
        cls.ops = FIXTURE + [call("select_bone", index=BONE_PIVOT), call("set_frame", frame=5),
                             call("trigger_action", action="mmdm_action_new_project")]
        cls.proc = run_probe(*cls.ops)
        cls.blob = text_of(cls.proc)

    def test_the_probe_is_green(self):
        self.assertEqual(self.proc.returncode, 0, self.blob)

    def test_the_timeline_control_shows_no_session_after_new_project(self):
        step, px, timeline = self.assert_window_input_invariant(
            self.proc, 4, timeline_matched=True, timeline_has_session=False,
            no_session_labels=True, pixels_pair=None)
        self.assertEqual(step["command"], "new_project", step["raw"])
        self.assertEqual(timeline["frame"], "0", timeline["raw"])
        self.assertEqual(timeline["slider"], "0", timeline["raw"])
        self.assertIn("has_session=0", step["state"], step["raw"])
        before = timelines(self.proc)[3]
        self.assertEqual((before["matched"], before["has_session"], before["frame"]),
                         ("1", "1", "5"), before["raw"])

    def test_the_panels_go_back_to_no_session(self):
        panel = props(self.proc)[4]
        outline = outlines(self.proc)[4]
        self.assertEqual(panel["has_bone"], "0", panel["raw"])
        self.assertIn("no session yet", panel["pose_line"], panel["raw"])
        for key, value in field_map(panel["live"]).items():
            self.assertEqual(float(value), 0.0,
                             "the panel is still repeating the numbers of the previous bone (%s=%s): %s" % (key, value, panel["raw"]))
        self.assertEqual(outline["rows"], "0", outline["raw"])
        self.assertEqual(outline["row_bone"], "-1", outline["raw"])

    def test_the_session_and_the_viewport_are_really_empty(self):
        step, px, _ = self.assert_window_input_invariant(self.proc, 4, timeline_has_session=False)
        self.assertEqual(step["upload"], "-", step["raw"])
        self.assertEqual(px["assembly_w"], px["widget_w"], px["raw"])
        self.assertEqual(px["picking_w"], px["widget_w"], px["raw"])


class RealWindowPickTest(ProbeCase):
    @classmethod
    def setUpClass(cls):
        cls.pixel, cls.size = pick_pixel("windows", profile=NO_WORLD)
        cls.ops = [call("open_model", path=PICK_MODEL), call("open_motion", path=PICK_MOTION),
                   call("pick", x=cls.pixel[0], y=cls.pixel[1])]
        cls.proc = run_probe(*cls.ops, platform="windows", profile=NO_WORLD)
        cls.blob = text_of(cls.proc)

    def test_the_probe_is_green_and_it_is_a_real_window(self):
        self.assertEqual(self.proc.returncode, 0, self.blob)
        info = probe_info(self.proc)
        self.assertIsNotNone(info, self.blob)
        self.assertEqual(info["platform"], "windows", info)
        self.assertIn("[OK] gui viewport: requested=d3d11 backend=D3D11", self.blob, self.blob)

    def test_the_known_bone_is_picked_at_the_pixel_it_projects_to(self):
        step, px, _ = self.assert_window_input_invariant(
            self.proc, 2, expected_pick=PICK_BONE, pick_pixel_used=self.pixel,
            timeline_matched=True, timeline_has_session=True, pixels_pair=self.size)
        self.assertIn("pixel (%d, %d)" % self.pixel, step["message"], step["raw"])
        self.assertIn("verdict bone", step["message"], step["raw"])
        self.assertIn("hit 1 bones", step["message"], step["raw"])

    def test_the_pixel_comes_from_the_projection_and_lives_inside_the_widget(self):
        width, height = self.size
        px, py = self.pixel
        self.assertTrue(0 <= px < width and 0 <= py < height,
                        "the pixel the criterion uses %r is not inside the %dx%d viewport - it is not 'the point you can see'"
                        % (self.pixel, width, height))
        self.assertNotEqual(self.size, (1280, 800), self.blob)


class WindowShotTest(ProbeCase):
    @classmethod
    def setUpClass(cls):
        cls.out = tmp_path("window-shot-frame5.png")
        _rm(cls.out)
        cls.ops = FIXTURE + [call("set_frame", frame=5)]
        cls.proc = run_probe(*cls.ops, platform="windows", profile=NO_WORLD, shot=cls.out)
        cls.blob = text_of(cls.proc)

    def test_the_real_window_shot_is_written_and_the_report_matches_the_file(self):
        self.assertEqual(self.proc.returncode, 0, self.blob)
        fields = shot_line_of(self.proc)
        self.assertIsNotNone(fields, "there is no [OK] gui screenshot: ... line:\n%s" % self.blob)
        self.assertIn("[SHOT] --shot", self.blob, self.blob)
        self.assertTrue(os.path.isfile(self.out), "the PNG never landed on disk:\n%s" % self.blob)
        self.assertEqual(os.path.normcase(os.path.normpath(fields["path"])),
                         os.path.normcase(os.path.normpath(self.out)), fields)
        self.assertEqual(int(fields["bytes"]), os.path.getsize(self.out), fields)
        self.assertEqual(fields["sha256"], sha256_of(self.out), fields)
        width, height, _depth, _color = png_ihdr(self.out)
        self.assertEqual((width, height), (int(fields["width"]), int(fields["height"])), fields)
        self.assertEqual(fields["platform"], "windows", fields)
        self.assertGreater(int(fields["colors"]), 1, fields)
        self.assertEqual(fields["nonblank"], "true", fields)

    def test_the_shot_is_not_a_judgement_and_not_a_baseline(self):
        self.assertIn(tmp_root.TEST_TMP, os.path.abspath(self.out), self.out)
        tracked = subprocess.run(["git", "ls-files", "--error-unmatch", os.path.relpath(self.out, ROOT)],
                                 capture_output=True, text=True, encoding="utf-8", cwd=ROOT)
        self.assertNotEqual(tracked.returncode, 0,
                            "the product is tracked by git after all (that makes it the baseline): %s" % self.out)

    def test_the_shot_without_a_session_is_refused_by_name(self):
        out = tmp_path("must-not-exist-no-session.png")
        _rm(out)
        proc = run_probe(call("trigger_action", action="mmdm_action_new_project"), platform="windows", shot=out)
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 1, blob)
        self.assertIn("--shot", blob, blob)
        self.assertIn("no session yet", blob, blob)
        self.assertFalse(os.path.exists(out), "a refusal still wrote a file: %s" % out)

    def test_the_shot_offscreen_is_refused_by_name(self):
        out = tmp_path("must-not-exist-offscreen.png")
        _rm(out)
        proc = run_probe(*(FIXTURE + [call("set_frame", frame=5)]), shot=out)
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 1, blob)
        self.assertIn("needs a REAL WINDOW", blob, blob)
        self.assertIn("offscreen", blob, blob)
        self.assertFalse(os.path.exists(out), "a refusal still wrote a file: %s" % out)

    def test_the_shot_with_a_zero_viewport_is_refused_by_name(self):
        out = tmp_path("must-not-exist-zero-size.png")
        _rm(out)
        proc = run_probe(*(FIXTURE + [call("set_frame", frame=5)]), shot=out, platform="windows",
                         env={"MMDM_WINDOW_ZERO_VIEWPORT": "1"})
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 1, blob)
        self.assertIn("size zero", blob, blob)
        self.assertIn("--shot", blob, blob)
        self.assertFalse(os.path.exists(out), "a refusal still wrote a file: %s" % out)


class FailurePathTest(ProbeCase):
    def test_picking_without_a_session_is_refused_by_name(self):
        proc = run_probe(call("pick", x=10, y=10))
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        step, px, _ = self.assert_window_input_invariant(
            proc, 0, ok=False, status="refused",
            words=("carries no scene", "no session to act on"), timeline_has_session=False)
        self.assertEqual(step["command"], "pick", step["raw"])
        self.assertIn("pick", step["message"], step["raw"])
        self.assertEqual(px["matched"], "1", px["raw"])

    def test_a_zero_viewport_size_is_refused_by_name_and_never_silently_greened(self):
        proc = run_probe(call("open_model", path=PICK_MODEL), call("appearance"),
                         env={"MMDM_WINDOW_ZERO_VIEWPORT": "1"})
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        self.assertIn("[WARN] $MMDM_WINDOW_ZERO_VIEWPORT=1 is injected", blob, blob)
        step, px, _ = self.assert_window_input_invariant(
            proc, 0, ok=False, status="refused",
            words=("real widget pixels", "0x0"), pixels_matched=False)
        self.assertEqual(step["command"], "open_model", step["raw"])
        self.assertEqual((px["picking_w"], px["picking_h"]), ("0", "0"), px["raw"])

    def test_the_shot_without_a_script_is_refused_by_name(self):
        alone = tmp_path("alone.png")
        proc = run_gui("window_probe", "--shot", alone)
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 2, blob)
        self.assertIn("window_probe", blob, blob)
        self.assertIn("--script", blob,
                      "the refusal of a run with no input has to name the one input this entry takes: %s" % blob)
        self.assertNotIn("--op", blob, "the refusal still speaks of the retired input: %s" % blob)
        self.assertFalse(os.path.exists(alone), "a refusal still wrote a file: %s" % alone)

    def test_a_shot_without_a_path_is_refused(self):
        proc = run_gui("window_probe", "--script", script_file([call("appearance")]),
                       "--shot")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 2, blob)
        self.assertIn("--shot", blob, blob)


class ContractTest(ProbeCase):
    def test_the_key_widget_contract_is_untouched(self):
        proc = run_gui("--smoke-test")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        self.assertIn("key widgets=15/15", blob)
        self.assertIn("size + visibility checked on 8 of them", blob)
        self.assertTrue(all(n in blob for n in ("mmdm_menu_file", "mmdm_menu_edit", "mmdm_menu_view", "mmdm_menu_help")), "all four menus are there by objectName (the interface text goes through the language catalogue, the criterion does not judge the wording): %s" % blob)

    def test_the_action_list_is_untouched(self):
        proc = run_probe(call("trigger_action", action="mmdm_action_new_project"))
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        found = {}
        for line in proc.stdout.splitlines():
            match = ACTION_LINE.match(line.strip())
            if match:
                found[match.group("name")] = line.strip()
        self.assertEqual(len(found), 23, sorted(found))
        self.assertIn("mmdm_action_view_gizmo", found, sorted(found))
        self.assertIn("mmdm_action_view_grid", found, sorted(found))
        self.assertIn("mmdm_action_view_axes", found, sorted(found))
        self.assertIn("mmdm_action_view_align_camera", found, sorted(found))
        self.assertIn("mmdm_action_view_physics", found, sorted(found))
        self.assertIn("key widgets=15/15", blob, blob)
        self.assertIn("mmdm_action_export_baked_vmd", found, sorted(found))

    def test_the_entry_help_names_the_shot_and_says_it_is_not_a_judgement(self):
        proc = run_gui("--help", "window_probe")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        page = entry_page_text(proc, "window_probe")
        for word in ("--shot", "not a judgement"):
            self.assertIn(word, page, blob)
        listed = entry_listing_text(run_gui("--help"))
        self.assertNotIn("window_probe", listed, listed)


if __name__ == "__main__":
    unittest.main(verbosity=2)
