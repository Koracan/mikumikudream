#!/usr/bin/env python3
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
#   冷启的数是 worker 里真的数出来的（数在 subprocess.Popen 那条缝上），不是按耗时估的。
import os
import re
import struct
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _path in (HERE, TOOLS):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from test_13_gui_shell import gui_environment  # noqa: E402
import hashing  # noqa: E402
from test_59_window_wiring import account_line_of  # noqa: E402 —— 那一行账落在哪一列（唯一一张逐 op 表）
import window_batch  # noqa: E402 —— 那批字节的两格（身份 / 内容摘要）只有一份解析实现
import portable_common as common  # noqa: E402 —— 那一节散文的 key 与按语言取法（唯一一份）

import tmp_root

FIXTURE_MODEL = "assets/fixtures/single-joint-pendulum.pmx"
FIXTURE_MOTION = "assets/fixtures/single-joint-pendulum.vmd"
PICK_MODEL = "assets/fixtures/pendulum-free.pmx"
PICK_MOTION = "assets/fixtures/pendulum-free.vmd"
PICK_BONE = 1
PICK_BONE_NAME = "支点"

ORBIT_RADIANS_PER_PIXEL = 0.01
PITCH_LIMIT = 1.5
MIN_DISTANCE = 5.0
MAX_DISTANCE = 400.0
ZOOM_STEP_RATIO = 1.2

TMP = tmp_root.tmp_dir("t66-viewport-navigation")

INJECTIONS = ("MMDM_FILE_DIALOG_ANSWERS", "MMDM_TIMELINE_SHRINK_LAST_FRAME",
              "MMDM_TIMELINE_CACHE_CORRUPT", "MMDM_TIMELINE_TIME_BASE",
              "MMDM_TIMELINE_WRITE_EDIT", "MMDM_EDIT_BYPASS", "MMDM_RESTORE_BYPASS",
              "MMDM_TAKEOVER_BYPASS", "MMDM_VIEWPORT_CORRUPT_VERTEX", "MMDM_RHI_BACKEND",
              "MMDM_WINDOW_NO_FRAME_CACHE", "MMDM_WINDOW_ZERO_VIEWPORT")

HEX64 = r"[0-9a-f]{64}"

STEP = re.compile(
    r"^\[STEP\] window op (?P<index>[0-9]+) (?P<op>[^ ]+) ok=(?P<ok>[01]) status=(?P<status>[^ ]+) "
    r"action=(?P<action>[^ ]+) command=(?P<command>[^ ]+) account_delta=(?P<account_delta>-?[0-9]+) "
    r"account_lines=(?P<account_lines>[0-9]+) record_delta=(?P<record_delta>-?[0-9]+) "
    r"record_lines=(?P<record_lines>[0-9]+) upload=(?P<upload>[^ ]+) viewport=(?P<viewport>[^ ]+) "
    r"upload_vertices=(?P<upload_vertices>[0-9]+) upload_indices=(?P<upload_indices>[0-9]+) "
    r"upload_frame=(?P<upload_frame>-?[0-9]+) state=(?P<state>.*?) "
    r"upload_error=(?P<upload_error>.*?) message=(?P<message>.*)$")
NAV = re.compile(
    r"^\[NAV\] window op (?P<index>[0-9]+) has_session=(?P<has_session>[01]) active=(?P<active>[01]) "
    r"source=(?P<source>[^ ]+) session_source=(?P<session_source>[^ ]+) frame=(?P<frame>-?[0-9]+) "
    r"pivot=\((?P<pivot>[^)]*)\) yaw=(?P<yaw>\S+) pitch=(?P<pitch>\S+) distance=(?P<distance>\S+) "
    r"gesture=(?P<gesture>[^ ]+) phase=(?P<phase>[^ ]+) button=(?P<button>[^ ]+) dx=(?P<dx>\S+) "
    r"dy=(?P<dy>\S+) steps=(?P<steps>-?[0-9]+) clamped=(?P<clamped>[01]) clamp=(?P<clamp>[^ ]+) "
    r"assembly=(?P<assembly>[^ ]+) picking=(?P<picking>[^ ]+) session=(?P<session>[^ ]+) "
    r"cameras_matched=(?P<cameras_matched>[01]) upload=(?P<upload>[^ ]+) "
    r"widget_camera=(?P<widget_camera>[^ ]+) nav_events=(?P<nav_events>-?[0-9]+) "
    r"handled=(?P<handled>-?[0-9]+) fell_through=(?P<fell_through>-?[0-9]+) "
    r"delivery_failures=(?P<delivery_failures>[0-9]+) undo_depth=(?P<undo_depth>[0-9]+) "
    r"undo_cursor=(?P<undo_cursor>[0-9]+) digest=(?P<digest>\S+)$")
PIXEL_OF = re.compile(
    r"^\[PIXEL-OF\] window op (?P<index>[0-9]+) ok=(?P<ok>[01]) bone=(?P<bone>-?[0-9]+) "
    r"name='(?P<name>[^']*)' frame=(?P<frame>-?[0-9]+) size=(?P<width>[0-9]+)x(?P<height>[0-9]+) "
    r"world=\((?P<world>[^)]*)\) pixel=\((?P<px>[^,]+),(?P<py>[^)]*)\) "
    r"look_at=\((?P<look_at>[^)]*)\) look_at_pixel=\((?P<lx>[^,]+),(?P<ly>[^)]*)\) "
    r"camera=(?P<camera>[^ ]+) view=\[(?P<view>[^\]]*)\] projection=\[(?P<projection>[^\]]*)\] "
    r"error=(?P<error>.*)$")
PHYSICS = re.compile(
    r"^\[PHYSICS\] window op (?P<index>[0-9]+) has_session=(?P<has_session>[01]) profile=(?P<profile>[^ ]+) "
    r"origin=(?P<origin>[^ ]+) substeps=(?P<substeps>-?[0-9]+) step_seconds=(?P<step_seconds>[^ ]+) "
    r"stepper=(?P<stepper>[01]) advanced=(?P<advanced>[01]) frame=(?P<frame>-?[0-9]+) "
    r"bones=(?P<bones>[0-9]+) world_sha256=(?P<world_sha256>[^ ]+) bone_sha256=(?P<bone_sha256>[^ ]+) "
    r"pose_sha256=(?P<pose_sha256>[^ ]+) vertex_sha256=(?P<vertex_sha256>[^ ]+)$")
PIXELS = re.compile(
    r"^\[PIXELS\] window op (?P<index>[0-9]+) widget=(?P<widget_w>[0-9]+)x(?P<widget_h>[0-9]+) "
    r"assembly=(?P<assembly_w>[0-9]+)x(?P<assembly_h>[0-9]+) "
    r"picking=(?P<picking_w>[0-9]+)x(?P<picking_h>[0-9]+) matched=(?P<matched>[01]) "
    r"assembly_aspect=(?P<assembly_aspect>[^ ]+) picking_aspect=(?P<picking_aspect>[^ ]+)$")
SHOT = re.compile(
    r"^\[OK\] gui screenshot: path=(?P<path>.+?) size=(?P<width>[0-9]+)x(?P<height>[0-9]+) "
    r"requested=(?P<req_w>[0-9]+)x(?P<req_h>[0-9]+) bytes=(?P<bytes>[0-9]+) sha256=(?P<sha256>[0-9a-f]{64}) "
    r"colors=(?P<colors>[0-9]+) nonblank=(?P<nonblank>true|false) scaled=(?P<scaled>[01]) "
    r"platform=(?P<platform>[^ ]+) fontdir=(?P<fontdir>.+)$")
PROBE_INFO = re.compile(
    r"^\[INFO\] gui window probe: platform=(?P<platform>[^ ]+) window=(?P<window>[^ ]+) "
    r"viewport=(?P<width>[0-9]+)x(?P<height>[0-9]+) ")
ACTION_LINE = re.compile(r"^\[OK\]\s+window action (?P<name>[^ ]+) ")
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def run_probe(*ops, **kwargs):
    platform = kwargs.pop("platform", "offscreen")
    extra = kwargs.pop("env", None) or {}
    shot = kwargs.pop("shot", None)
    if kwargs:
        raise TypeError("run_probe got extra keyword arguments: %r" % (kwargs,))
    argv = ["window_probe"]
    for op in ops:
        argv += ["--op", op]
    if shot is not None:
        argv += ["--shot", shot]
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = platform
    for name in INJECTIONS:
        env.pop(name, None)
    for name, value in extra.items():
        env[name] = value
    # 界面语言在这里点名：这一族判据读的是像素与几何，
    # 而窗口的布局会随文案长度不同而不同（中文一句、英文一句）。
    # 判据不许跟着跑它那台机器的区域走，所以这一族统一在中文下量；
    # 文案本身由 tests/test_82_i18n_catalog.py 那一族按语言分别判。
    return subprocess.run([environment.exe, *argv], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env=env, cwd=ROOT)


def run_gui(*argv, **kwargs):
    platform = kwargs.pop("platform", "offscreen")
    if kwargs:
        raise TypeError("run_gui got extra keyword arguments: %r" % (kwargs,))
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = platform
    for name in INJECTIONS:
        env.pop(name, None)
    return subprocess.run([environment.exe, *argv], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env=env, cwd=ROOT)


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


def navs(proc):
    return _line_map(proc, NAV)


def pixel_ofs(proc):
    return _line_map(proc, PIXEL_OF)


def physics(proc):
    return _line_map(proc, PHYSICS)


def batch_digest(proc, index):
    """那一条 op 的**内容摘要**（探针自己点名算出来的那 64 位），按 op 序号取。


    为什么不是 [STEP] 行的 upload=（或同一行上的 viewport=）：那几格是这一批字节的**身份**
    （帧号 / 起始帧 / 预览态 / 会话侧序号 / 编辑版本号 / 条数）—— 两个只增的序号在里面，每个会话还不一样，
    拿它判"字节是不是同一批"会恒真或恒假。读不到那一格就是一个失败：缺格不许读成"通过"。
    """
    row = window_batch.parse_batches(text_of(proc)).get(index) or {}
    value = row.get("conclusion_batch_sha256") or "-"
    if value == "-":
        raise AssertionError("the probe printed no content digest for op #%d (the reading is"
                             " conclusion_batch_sha256 on the [VIEWPORT] row):\n%s"
                             % (index, text_of(proc)[-400:]))
    return value


def pixels_lines(proc):
    return _line_map(proc, PIXELS)


def probe_info(proc):
    for line in proc.stdout.splitlines():
        match = PROBE_INFO.match(line.strip())
        if match:
            return match.groupdict()
    return None


def action_names(proc):
    found = {}
    for line in proc.stdout.splitlines():
        match = ACTION_LINE.match(line.strip())
        if match:
            found[match.group("name")] = line.strip()
    return found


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
    if chunk != b"IHDR" or length != 13:
        raise AssertionError("the first chunk of %s is not IHDR/13 (%r/%d)" % (path, chunk, length))
    return struct.unpack(">IIBB", head[16:26])


def sha256_of(path):
    #   盘上那些字节的 sha256（唯一一份实现在 tools/hashing.py；只算字节，不做行尾归一化）。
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


def numbers(text):
    return tuple(float(piece.strip()) for piece in text.split(","))


FIXTURE = ["open-model:" + PICK_MODEL, "open-motion:" + PICK_MOTION]


class ProbeCase(unittest.TestCase):
    def assert_view_navigation_invariant(self, proc, index, *, ok=True, status=None, account_delta=None,
                                        gesture=None, active=None, source=None, phase=None, button=None,
                                        words=(), cameras_matched=True, cameras_differ_from_session=None,
                                        nav_events=None, handled=None, fell_through=None,
                                        delivery_failures="0", camera_changed=None, distance=None,
                                        clamped=None, clamp=None, digest=None, pixel_bone=None):
        blob = text_of(proc)
        step = steps(proc).get(index)
        self.assertIsNotNone(step, "the probe printed no [STEP] line for op %d:\n%s" % (index, blob))
        nav = navs(proc).get(index)
        self.assertIsNotNone(nav, "op %d has no [NAV] line (the ticket 10 evidence):\n%s" % (index, blob))
        #   这一条 op 的那一行账落在哪一列（**计数差**，不读行文本）：会话账那一列说的是会话真的发生过
        #   什么，窗口自己的事进前端记录；期望值来自 test_59 那张逐 op 的表，不来自实现。
        expected = account_line_of(step["op"], step["ok"] == "1") if account_delta is None else account_delta
        self.assertEqual(int(step["account_delta"]) + int(step["record_delta"]), 1,
                         "op '%s' wrote %s session-account line(s) and %s front-end-record line(s) (expected"
                         " exactly ONE line altogether) - was this one not wired to the session?:\n%s"
                         % (step["op"], step["account_delta"], step["record_delta"], step["raw"]))
        self.assertEqual(step["account_delta"], str(expected),
                         "op '%s' grew the session account by %s lines (expected %s; the front-end record took"
                         " %s) - the account is what the session records about itself (the view is the window's own business)\n%s"
                         % (step["op"], step["account_delta"], expected, step["record_delta"], step["raw"]))
        self.assertEqual(step["ok"], "1" if ok else "0", step["raw"])
        if status is not None:
            self.assertEqual(step["status"], status, step["raw"])
        for word in words:
            self.assertIn(word, step["message"],
                          "op '%s' does not name '%s' in its naming:\n%s" % (step["op"], word, step["raw"]))
        assembly = nav["assembly"]
        picking = nav["picking"]
        session = nav["session"]
        if cameras_matched:
            self.assertEqual(nav["cameras_matched"], "1",
                             "the camera used for assembly (%s) and the camera used for picking (%s) are not the same one "
                             "(session camera %s): the picture that gets drawn and the ray that gets clicked are not from the "
                             "same camera — the headline criterion of ticket 10.\n%s"
                             % (assembly, picking, session, nav["raw"]))
            self.assertNotEqual(assembly, "-", nav["raw"])
            self.assertNotEqual(picking, "-", nav["raw"])
            self.assertEqual(assembly, picking, nav["raw"])
            if cameras_differ_from_session:
                self.assertNotEqual(assembly, session,
                                    "the editor camera is not the one that wins (assembly == session == %s) => the "
                                    "'one camera' criterion would **run vacuously** (the two were the same to begin with): %s" % (assembly, nav["raw"]))
        else:
            self.assertEqual(nav["cameras_matched"], "0",
                             "when the cameras used for assembly and for picking are **not** the same one, cameras_matched must be 0 "
                             "(treating the two as green is the worst kind of false green):\n%s" % nav["raw"])
        if cameras_matched and nav["has_session"] == "1" and nav["widget_camera"] != "-":
            self.assertEqual(nav["widget_camera"], assembly,
                             "the camera the widget holds (%s) and the one in the conclusion (%s) are not the same one — the "
                             "picture will not follow the camera (the set_scene de-duplication of ticket 04 has to count the "
                             "camera matrix digest):\n%s"
                             % (nav["widget_camera"], assembly, nav["raw"]))
        if gesture is not None:
            self.assertEqual(nav["gesture"], gesture,
                             "the gesture of op '%s' is %s (expected %s) — there is exactly one truth table for which key is "
                             "which gesture (session/editor_camera.h)\n%s" % (step["op"], nav["gesture"], gesture, nav["raw"]))
        if active is not None:
            self.assertEqual(nav["active"], "1" if active else "0", nav["raw"])
        if source is not None:
            self.assertEqual(nav["source"], source, nav["raw"])
        if phase is not None:
            self.assertEqual(nav["phase"], phase, nav["raw"])
        if button is not None:
            self.assertEqual(nav["button"], button, nav["raw"])
        if nav_events is not None:
            self.assertEqual(nav["nav_events"], str(nav_events),
                             "the number of events the widget handed over this time is wrong (expected %s):\n%s" % (nav_events, nav["raw"]))
        if handled is not None:
            self.assertEqual(nav["handled"], str(handled),
                             "the number of events navigation consumed is wrong (expected %s) — 'the left button is not orbit' / "
                             "'the middle button is navigation' grow out of exactly this cell:\n%s" % (handled, nav["raw"]))
        if fell_through is not None:
            self.assertEqual(nav["fell_through"], str(fell_through), nav["raw"])
        self.assertEqual(nav["delivery_failures"], delivery_failures,
                         "Qt delivered the synthesised mouse events to the widget %s times (expected %s) — the delivery path "
                         "must not fall back silently:\n%s"
                         % (nav["delivery_failures"], delivery_failures, nav["raw"]))
        self.assertEqual(nav["undo_depth"], "0", nav["raw"])
        self.assertEqual(nav["undo_cursor"], "0", nav["raw"])
        if digest is not None:
            self.assertEqual(nav["digest"], digest,
                             "navigation changed the session's edit digest (it is **not** an edit): %s" % nav["raw"])
        if distance is not None:
            self.assertAlmostEqual(float(nav["distance"]), distance, delta=1e-4, msg=nav["raw"])
        if clamped is not None:
            self.assertEqual(nav["clamped"], "1" if clamped else "0", nav["raw"])
            self.assertEqual(nav["clamp"], clamp if clamped else "-", nav["raw"])
        if pixel_bone is not None:
            pixel = pixel_ofs(proc).get(index)
            self.assertIsNotNone(pixel, "op %d has no [PIXEL-OF] line:\n%s" % (index, blob))
            self.assertEqual(pixel["ok"], "1", pixel["raw"])
            self.assertEqual(int(pixel["bone"]), pixel_bone, pixel["raw"])
            self.assertEqual(pixel["camera"], assembly,
                             "the camera the bone pixel used (%s) and the one used for assembly (%s) are not the same one:\n%s"
                             % (pixel["camera"], assembly, pixel["raw"]))
        return step, nav

    def assert_camera_changed(self, proc, index, previous_index, *, changed):
        current = navs(proc).get(index)
        previous = navs(proc).get(previous_index)
        self.assertIsNotNone(current, "entry %d has no [NAV] line" % index)
        self.assertIsNotNone(previous, "entry %d has no [NAV] line" % previous_index)
        if changed:
            self.assertNotEqual(current["assembly"], previous["assembly"],
                                "after op %d not one byte of the camera matrix changed (it was expected to change) — is navigation not wired up?\n%s\n%s"
                                % (index, previous["raw"], current["raw"]))
        else:
            self.assertEqual(current["assembly"], previous["assembly"],
                             "after op %d the camera matrix changed (not one byte was expected to change):\n%s\n%s"
                             % (index, previous["raw"], current["raw"]))


class GestureTest(ProbeCase):
    @classmethod
    def setUpClass(cls):
        cls.ops = FIXTURE + ["orbit:40,-20", "pan:30,-10", "zoom:3", "align-camera", "pixel-of:1"]
        cls.proc = run_probe(*cls.ops)
        cls.blob = text_of(cls.proc)

    def test_the_probe_is_green(self):
        self.assertEqual(self.proc.returncode, 0, self.blob)

    def test_the_default_is_the_session_camera(self):
        for index in (0, 1):
            step, nav = self.assert_view_navigation_invariant(
                self.proc, index, active=False, cameras_matched=True, nav_events=0, handled=0,
                fell_through=0)
            self.assertEqual(nav["source"], nav["session_source"], nav["raw"])
            self.assertNotEqual(nav["source"], "editor-camera", nav["raw"])
            self.assertEqual(nav["gesture"], "-", nav["raw"])

    def test_orbit_turns_the_camera_and_keeps_the_object_still(self):
        step, nav = self.assert_view_navigation_invariant(
            self.proc, 2, gesture="orbit", active=True, source="editor-camera",
            cameras_matched=True, cameras_differ_from_session=False, nav_events=0, handled=0)
        seeded = navs(self.proc)[1]
        self.assertAlmostEqual((float(nav["yaw"]) - float(seeded["yaw"]))
                               - 40 * ORBIT_RADIANS_PER_PIXEL, 0.0, delta=1e-4, msg=nav["raw"])
        # 上下与左右**同号**（同一套手感）：dy 是控件局部像素（y 向下），往下拖（dy > 0）= 看到顶面
        # ⇒ pitch 变大；这里 dy = -20（往上拖）⇒ pitch 走 -20 * 0.01 —— 一横一竖反号就是
        # "上下拖动的效果是反的"。
        self.assertAlmostEqual((float(nav["pitch"]) - float(seeded["pitch"]))
                               - (-20) * ORBIT_RADIANS_PER_PIXEL, 0.0, delta=1e-4,
                               msg="the vertical direction of orbit has the same sign as dy (dragging down = pitch grows):\n%s\n%s"
                                   % (nav["raw"], seeded["raw"]))
        self.assertAlmostEqual(float(nav["distance"]), float(navs(self.proc)[1]["distance"]),
                               delta=1e-4, msg="orbiting must not change the distance: %s" % nav["raw"])
        self.assert_camera_changed(self.proc, 2, 1, changed=True)
        self.assertEqual(physics(self.proc)[2]["world_sha256"], physics(self.proc)[1]["world_sha256"],
                         "the camera was turned yet the bone's world matrix changed (is the object moving?): %s" % self.blob)
        self.assertRegex(steps(self.proc)[2]["upload"], window_batch.IDENTITY_RE,
                         "the batch cell is not an identity: %s" % self.blob)
        self.assertEqual(batch_digest(self.proc, 2), batch_digest(self.proc, 1),
                         "the camera was turned yet the bytes to be uploaded changed (the camera is not part of"
                         " the batch): %s" % self.blob)

    def test_pan_moves_the_pivot_and_keeps_the_angles(self):
        before = navs(self.proc)[2]
        step, nav = self.assert_view_navigation_invariant(
            self.proc, 3, gesture="pan", active=True, source="editor-camera", cameras_matched=True,
            cameras_differ_from_session=True)
        self.assertNotEqual(nav["pivot"], before["pivot"],
                            "after the pan not one number of the pivot moved: %s" % nav["raw"])
        self.assertAlmostEqual(float(nav["yaw"]), float(before["yaw"]), delta=1e-6, msg=nav["raw"])
        self.assertAlmostEqual(float(nav["pitch"]), float(before["pitch"]), delta=1e-6, msg=nav["raw"])
        self.assertAlmostEqual(float(nav["distance"]), float(before["distance"]), delta=1e-6, msg=nav["raw"])
        self.assert_camera_changed(self.proc, 3, 2, changed=True)
        self.assertEqual(physics(self.proc)[3]["world_sha256"], physics(self.proc)[2]["world_sha256"],
                         self.blob)

    def test_pan_moves_the_projected_pixel_by_exactly_the_mouse_delta(self):
        ops = FIXTURE + ["pixel-of:1", "pan:30,-10", "pixel-of:1"]
        proc = run_probe(*ops)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        first = pixel_ofs(proc)[2]
        second = pixel_ofs(proc)[4]
        self.assertEqual(first["ok"], "1", first["raw"])
        self.assertEqual(second["ok"], "1", second["raw"])
        dx = float(second["px"]) - float(first["px"])
        dy = float(second["py"]) - float(first["py"])
        self.assertAlmostEqual(dx, 30.0, delta=0.5,
                              msg="after panning 30 pixels, the pixel that bone projects to moved only %.3f pixels:\n%s\n%s"
                                  % (dx, first["raw"], second["raw"]))
        self.assertAlmostEqual(dy, -10.0, delta=0.5,
                              msg="after panning -10 pixels, the pixel that bone projects to moved only %.3f pixels:\n%s\n%s"
                                  % (dy, first["raw"], second["raw"]))

    def test_zoom_changes_only_the_distance(self):
        before = navs(self.proc)[3]
        step, nav = self.assert_view_navigation_invariant(
            self.proc, 4, gesture="zoom", active=True, source="editor-camera", cameras_matched=True,
            cameras_differ_from_session=True, clamped=False)
        expected = float(before["distance"]) / (ZOOM_STEP_RATIO ** 3)
        self.assertAlmostEqual(float(nav["distance"]), expected, delta=1e-4,
                              msg="after zoom:3 the distance is not distance/1.2^3:\n%s" % nav["raw"])
        self.assertGreater(float(nav["distance"]), 0.0, nav["raw"])
        self.assertEqual(nav["pivot"], before["pivot"], nav["raw"])
        self.assertAlmostEqual(float(nav["yaw"]), float(before["yaw"]), delta=1e-6, msg=nav["raw"])
        self.assert_camera_changed(self.proc, 4, 3, changed=True)
        self.assertEqual(physics(self.proc)[4]["world_sha256"], physics(self.proc)[3]["world_sha256"],
                         self.blob)

    def test_align_camera_goes_back_to_the_session_camera_byte_for_byte(self):
        before = navs(self.proc)[1]
        after = navs(self.proc)[4]
        step, nav = self.assert_view_navigation_invariant(
            self.proc, 5, gesture="align", active=False, cameras_matched=True)
        self.assertNotEqual(before["assembly"], after["assembly"], self.blob)
        self.assertEqual(nav["assembly"], before["assembly"],
                         "after 'align to the session camera' the camera matrix is **not** identical to the one before navigation:\n%s\n%s"
                         % (before["raw"], nav["raw"]))
        self.assertEqual(nav["source"], nav["session_source"], nav["raw"])
        seeded = pixel_ofs(self.proc)[6]
        self.assertEqual(seeded["ok"], "1", seeded["raw"])
        self.assertEqual(numbers(nav["pivot"]), numbers(seeded["look_at"]),
                         "after the alignment the pivot was not seeded with the session camera's look-at point:\n%s\n%s" % (nav["raw"], seeded["raw"]))
        for index in (1, 2, 3, 4, 5):
            self.assertEqual(navs(self.proc)[index]["session"], before["session"],
                             "the session camera (the export-contract end of it) was polluted by the editor camera:\n%s"
                             % navs(self.proc)[index]["raw"])

    def test_zoom_hits_the_limits_by_name_and_never_crosses_them(self):
        ops = FIXTURE + ["zoom:100", "zoom:-100", "zoom:100"]
        proc = run_probe(*ops)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        near = self.assert_view_navigation_invariant(proc, 2, gesture="zoom", clamped=True,
                                                    clamp="distance-near", distance=MIN_DISTANCE)[1]
        self.assertIn("at the limit", steps(proc)[2]["message"], steps(proc)[2]["raw"])
        far = self.assert_view_navigation_invariant(proc, 3, gesture="zoom", clamped=True,
                                                    clamp="distance-far", distance=MAX_DISTANCE)[1]
        self.assertIn("at the limit", steps(proc)[3]["message"], steps(proc)[3]["raw"])
        again = self.assert_view_navigation_invariant(proc, 4, gesture="zoom", clamped=True,
                                                     clamp="distance-near", distance=MIN_DISTANCE)[1]
        self.assertGreater(float(near["distance"]), 0.0, near["raw"])
        self.assertEqual(again["distance"], near["distance"], again["raw"])
        self.assert_camera_changed(proc, 4, 2, changed=False)


class OneCameraTest(ProbeCase):
    @classmethod
    def setUpClass(cls):
        cls.prelude = FIXTURE + ["orbit:60,30", "pan:20,10", "pixel-of:%d" % PICK_BONE]
        cls.first = run_probe(*cls.prelude)
        cls.blob = text_of(cls.first)
        if cls.first.returncode != 0:
            raise AssertionError("the probe went red on the run that took the bone projection pixel:\n%s" % cls.blob)
        pixel = pixel_ofs(cls.first)[4]
        cls.pixel = (int(round(float(pixel["px"]))), int(round(float(pixel["py"]))))
        cls.size = (int(pixel["width"]), int(pixel["height"]))
        cls.ops = cls.prelude + ["pick:%d,%d" % cls.pixel]
        cls.proc = run_probe(*cls.ops)
        cls.blob = text_of(cls.proc)

    def test_the_probe_is_green(self):
        self.assertEqual(self.proc.returncode, 0, self.blob)

    def test_the_assembly_camera_and_the_picking_camera_are_one_and_the_same(self):
        for index in range(len(self.ops)):
            nav = self.assert_view_navigation_invariant(self.proc, index, cameras_matched=True)[1]
            if index >= 2:
                self.assertEqual(nav["source"], "editor-camera", nav["raw"])
        nav = navs(self.proc)[4]
        self.assertNotEqual(nav["assembly"], nav["session"],
                            "the editor camera is not the one that wins (assembly == session) => this criterion would run vacuously: %s" % nav["raw"])

    def test_the_known_bone_is_picked_at_the_pixel_it_projects_to(self):
        step, nav = self.assert_view_navigation_invariant(
            self.proc, 5, cameras_matched=True, cameras_differ_from_session=True)
        self.assertEqual(step["command"], "pick", step["raw"])
        selected = step["state"].split("selected_bone=")[1].split(" ")[0]
        selected_name = step["state"].split("selected_name=")[1].split(" ")[0]
        self.assertEqual(selected, str(PICK_BONE),
                         "picking at the pixel bone #%d '%s' **projects to**, %s, hit #%s %s — "
                         "the camera used for picking is not the one used for assembly (the two cameras drifted apart after navigation):\n%s\n%s"
                         % (PICK_BONE, PICK_BONE_NAME, self.pixel, selected, selected_name,
                            nav["raw"], step["raw"]))
        self.assertIn(PICK_BONE_NAME, step["message"], step["raw"])
        self.assertIn("bones / hit", step["message"], step["raw"])
        width, height = self.size
        self.assertTrue(0 <= self.pixel[0] < width and 0 <= self.pixel[1] < height,
                        "the pixel this criterion uses, %r, is not inside the %dx%d viewport — it is not 'the point that is visible'"
                        % (self.pixel, width, height))

    def test_the_pixel_comes_from_the_projection_and_can_be_recomputed(self):
        pixel = pixel_ofs(self.first)[4]
        view = [float(x) for x in pixel["view"].split(",")]
        projection = [float(x) for x in pixel["projection"].split(",")]
        world = numbers(pixel["world"])
        self.assertEqual(len(view), 16, pixel["raw"])
        self.assertEqual(len(projection), 16, pixel["raw"])
        width, height = int(pixel["width"]), int(pixel["height"])
        def transform(m, p):
            return tuple(m[r * 4 + 0] * p[0] + m[r * 4 + 1] * p[1] + m[r * 4 + 2] * p[2] + m[r * 4 + 3]
                         for r in range(3))
        camera = transform(view, world)
        p00, p11, p15 = projection[0], projection[5], projection[15]
        if p15 != 0.0:
            ndc_x, ndc_y = p00 * camera[0], p11 * camera[1]
        else:
            ndc_x, ndc_y = p00 * camera[0] / camera[2], p11 * camera[1] / camera[2]
        px = (ndc_x + 1.0) * 0.5 * width
        py = (1.0 - ndc_y) * 0.5 * height
        self.assertAlmostEqual(px, float(pixel["px"]), delta=0.01, msg=pixel["raw"])
        self.assertAlmostEqual(py, float(pixel["py"]), delta=0.01, msg=pixel["raw"])
        self.assertAlmostEqual(float(pixel["lx"]), width / 2.0, delta=0.5, msg=pixel["raw"])
        self.assertAlmostEqual(float(pixel["ly"]), height / 2.0, delta=0.5, msg=pixel["raw"])


class OrbitKeepsThePivotCentredTest(ProbeCase):
    @classmethod
    def setUpClass(cls):
        cls.ops = FIXTURE + ["pixel-of:1", "orbit:0,60", "pixel-of:1"]
        cls.proc = run_probe(*cls.ops)
        cls.blob = text_of(cls.proc)

    def test_the_probe_is_green(self):
        self.assertEqual(self.proc.returncode, 0, self.blob)

    def test_the_pivot_stays_centred_and_the_bone_moves(self):
        before = pixel_ofs(self.proc)[2]
        after = pixel_ofs(self.proc)[4]
        for pixel in (before, after):
            width, height = int(pixel["width"]), int(pixel["height"])
            self.assertAlmostEqual(float(pixel["lx"]), width / 2.0, delta=0.5, msg=pixel["raw"])
            self.assertAlmostEqual(float(pixel["ly"]), height / 2.0, delta=0.5, msg=pixel["raw"])
        moved = abs(float(after["px"]) - float(before["px"])) + abs(float(after["py"]) - float(before["py"]))
        self.assertGreater(moved, 5.0,
                           "after turning 80 pixels around the pivot, the projected pixel of that bone barely moved (%.3f pixels) — "
                           "this is not an orbit:\n%s\n%s" % (moved, before["raw"], after["raw"]))
        self.assertEqual(navs(self.proc)[2]["session"], navs(self.proc)[1]["session"], self.blob)


class LeftButtonIsNotNavigationTest(ProbeCase):
    @classmethod
    def setUpClass(cls):
        cls.ops = FIXTURE + ["view-mouse:press:middle:300,250", "view-mouse:move:400,300",
                             "view-mouse:release:middle", "view-mouse:press:left:300,250"]
        cls.proc = run_probe(*cls.ops)
        cls.blob = text_of(cls.proc)

    def test_the_probe_is_green(self):
        self.assertEqual(self.proc.returncode, 0, self.blob)

    def test_the_middle_button_is_navigation_and_it_really_turns_the_camera(self):
        press = self.assert_view_navigation_invariant(
            self.proc, 2, gesture="orbit", phase="press", button="middle", active=True,
            source="editor-camera", nav_events=1, handled=1, fell_through=0)[1]
        moved = self.assert_view_navigation_invariant(
            self.proc, 3, gesture="orbit", phase="drag", button="middle", nav_events=1, handled=1,
            fell_through=0)[1]
        released = self.assert_view_navigation_invariant(
            self.proc, 4, gesture="orbit", phase="release", button="middle", nav_events=1, handled=1,
            fell_through=0)[1]
        self.assert_camera_changed(self.proc, 3, 2, changed=True)
        self.assert_camera_changed(self.proc, 4, 3, changed=False)
        self.assertNotEqual(moved["assembly"], press["assembly"], moved["raw"])
        self.assertEqual(released["distance"], moved["distance"], released["raw"])

    def test_the_left_button_is_not_orbit(self):
        step, nav = self.assert_view_navigation_invariant(
            self.proc, 5, gesture="select", phase="press", button="left", nav_events=1, handled=0,
            fell_through=1, cameras_matched=True)
        self.assertIn("is NOT navigation", step["message"], step["raw"])
        self.assertIn("left button", step["message"], step["raw"])
        self.assert_camera_changed(self.proc, 5, 4, changed=False)
        self.assertEqual(nav["active"], "1",
                         "the left button **switched the editor camera off** (it must not change anything): %s" % nav["raw"])

    def test_a_plain_wheel_event_is_navigation_too(self):
        proc = run_probe(*(FIXTURE + ["view-mouse:wheel:2:359,332"]))
        self.assertEqual(proc.returncode, 0, text_of(proc))
        step, nav = self.assert_view_navigation_invariant(
            proc, 2, gesture="zoom", phase="wheel", button="other", nav_events=1, handled=1,
            fell_through=0, distance=None)
        self.assertAlmostEqual(float(nav["distance"]),
                               float(navs(proc)[1]["distance"]) / (ZOOM_STEP_RATIO ** 2),
                               delta=1e-4, msg=nav["raw"])
        self.assertIn("wheel", step["message"], step["raw"])

    def test_shift_middle_is_pan(self):
        proc = run_probe(*(FIXTURE + ["view-mouse:press:middle:shift:300,250",
                                      "view-mouse:move:420,280", "view-mouse:release:middle"]))
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assert_view_navigation_invariant(proc, 2, gesture="pan", phase="press", button="middle",
                                              handled=1)[1]
        moved = self.assert_view_navigation_invariant(proc, 3, gesture="pan", phase="drag",
                                                     handled=1)[1]
        self.assertNotEqual(moved["pivot"], navs(proc)[2]["pivot"], moved["raw"])
        self.assert_camera_changed(proc, 3, 2, changed=True)


class NavigationIsNotAnEditTest(ProbeCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.plain = tmp_path("no-navigation.project.json")
        cls.navigated = tmp_path("with-navigation.project.json")
        for path in (cls.plain, cls.navigated):
            _rm(path)
        cls.before = run_probe(*(FIXTURE + ["save-project:" + _rel(cls.plain)]))
        cls.after = run_probe(*(FIXTURE + ["orbit:40,-20", "pan:12,7", "zoom:2",
                                          "align-camera", "orbit:5,5",
                                          "save-project:" + _rel(cls.navigated)]))
        cls.blob = text_of(cls.after)

    def test_both_probes_are_green(self):
        self.assertEqual(self.before.returncode, 0, text_of(self.before))
        self.assertEqual(self.after.returncode, 0, self.blob)

    def test_the_project_file_is_byte_identical_with_and_without_navigation(self):
        self.assertTrue(os.path.isfile(self.plain), text_of(self.before))
        self.assertTrue(os.path.isfile(self.navigated), self.blob)
        self.assertEqual(sha256_of(self.plain), sha256_of(self.navigated),
                         "the project file saved after navigating is **not** the same as the one saved without navigating — "
                         "the editor camera got into the project file (it is 'a way of looking', it must not get in):\n%s\n%s"
                         % (self.plain, self.navigated))

    def test_the_undo_stack_and_the_edit_digest_never_move(self):
        digest = navs(self.before)[1]["digest"]
        self.assertNotEqual(digest, "-", navs(self.before)[1]["raw"])
        for index in range(1, 6):
            nav = self.assert_view_navigation_invariant(self.after, index, digest=digest)[1]
            self.assertEqual(nav["undo_depth"], "0", nav["raw"])
            self.assertEqual(nav["undo_cursor"], "0", nav["raw"])

    def test_a_new_session_starts_on_the_session_camera_again(self):
        proc = run_probe(*(FIXTURE + ["orbit:40,-20", "trigger:mmdm_action_new_project"]
                           + FIXTURE))
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertEqual(navs(proc)[2]["active"], "1", navs(proc)[2]["raw"])
        self.assertEqual(navs(proc)[5]["active"], "0", navs(proc)[5]["raw"])
        self.assertEqual(navs(proc)[5]["source"], navs(proc)[5]["session_source"], navs(proc)[5]["raw"])


class FailurePathTest(ProbeCase):
    def test_navigating_without_a_session_is_refused_by_name(self):
        #   没有会话时那一条拒绝问的是**会话那一族的同一句**（"要一个现成会话"那一位的唯一实现：
        #   src/operators/registry.cpp 的 missing_context_reason）—— 票 08 之后相机也是会话上的一条
        #   算子，所以它说的是家族那一句，而不是它自己另拼一句。
        proc = run_probe("orbit:10,0")
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        step, nav = self.assert_view_navigation_invariant(
            proc, 0, ok=False, status="refused", words=("move_camera", "no session"),
            cameras_matched=False)
        self.assertEqual(step["command"], "move_camera", step["raw"])
        self.assertEqual(nav["active"], "0", nav["raw"])

    def test_a_zero_viewport_is_refused_by_name(self):
        proc = run_probe("open-model:" + PICK_MODEL, "orbit:10,0",
                         env={"MMDM_WINDOW_ZERO_VIEWPORT": "1"})
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        self.assertIn("[WARN] $MMDM_WINDOW_ZERO_VIEWPORT=1 is injected", blob, blob)
        step, nav = self.assert_view_navigation_invariant(
            proc, 0, ok=False, status="refused", words=("real widget pixels", "0x0"),
            cameras_matched=False)
        self.assertEqual(step["command"], "open_model", step["raw"])

    def test_zoom_at_zero_or_a_bad_op_is_refused_at_parse_time(self):
        for op, word in (("zoom:0", "NO-OP"), ("orbit", "orbit"), ("pan:1", "pan"),
                         ("view-mouse:press:nope", "left"), ("view-mouse:wheel:0", "NON-ZERO")):
            proc = run_gui("window_probe", "--op", op)
            blob = text_of(proc)
            self.assertEqual(proc.returncode, 2, "%s was not refused at parse time:\n%s" % (op, blob))
            self.assertIn(word, blob, blob)

    def test_a_drag_without_a_press_is_refused_by_name(self):
        proc = run_probe(*(FIXTURE + ["view-mouse:move:400,300"]))
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        self.assertIn("not part of a drag", blob, blob)
        self.assertIn("drag:middle", blob, blob)
        nav = navs(proc)[2]
        self.assertIsNotNone(nav, blob)
        self.assertEqual(nav["assembly"], navs(proc)[1]["assembly"],
                         "a refused move nevertheless changed the camera: %s" % nav["raw"])

    def test_the_refusal_names_the_new_ops_and_the_help_does_not(self):
        #   同上：op 语法在解析期的点名拒绝里（内部入口），不在面向用户的帮助里。
        refused = run_gui("window_probe", "--op", "no-such-op:text")
        blob = text_of(refused)
        self.assertEqual(refused.returncode, 2, blob)
        for word in ("orbit:<dx>,<dy>", "pan:<dx>,<dy>", "zoom:<notches>", "align-camera", "pixel-of",
                     "view-mouse:press"):
            self.assertIn(word, blob, "the error for an unknown op has to give the **complete** syntax: %s" % blob)
        helped = run_gui("--help")
        self.assertEqual(helped.returncode, 0, text_of(helped))
        self.assertNotIn("window_probe", helped.stdout, helped.stdout)


class ContractTest(ProbeCase):
    def test_the_key_widget_contract_is_untouched(self):
        proc = run_gui("--smoke-test")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        self.assertIn("key widgets=15/15", blob)
        self.assertTrue(all(n in blob for n in ("mmdm_menu_file", "mmdm_menu_edit", "mmdm_menu_view", "mmdm_menu_help")), "all four menus are there by objectName (the interface text goes through the language catalog, this criterion does not judge wording): %s" % blob)

    def test_the_action_list_grew_by_exactly_one(self):
        proc = run_probe("trigger:mmdm_action_new_project")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        found = action_names(proc)
        #   20 = 19 + 1（来历与 test_61 / test_62 / test_63 同一份口径；每一截都逐个 commit 量过，
        #   本文件自己那条链是）：
        #     * 19：16（本模块建起来时就是它，gui-wiring 10 的 51b73c2e —— 物理预览那一行更早就已经在
        #       里面了：test_61 / test_62 是在 gui-wiring 09 的 48b721b7 上把它从 14 改到 15 的）-> 18
        #       （预览那两格，real-time-preview 04 的 cff1a9be）-> 19（重置物理，real-time-preview 05 的
        #       64cb775a）；
        #     * +1：菜单改接线那一票把“导入 PMX · VMD”拆成两项（open_model / open_motion，
        #       session-command-layer-removal 06 的 cbc15fd0）—— 本模块由同一 feature 的票 08（66cabea9）
        #       跟着它补齐，test_61 / test_62 / test_63 在 green/full-tier 上补齐。
        #   （这一句原来把 +1 说成物理预览那一行：不是 —— 那一行早在 19 里，见上面那几个 commit。）
        self.assertEqual(len(found), 20, sorted(found))
        line = found.get("mmdm_action_view_align_camera")
        self.assertIsNotNone(line, sorted(found))
        self.assertIn("menu=mmdm_menu_view", line, line)
        self.assertIn("command=move_camera", line, line)
        self.assertIn("ticket=0", line, line)

    def test_the_alignment_action_is_the_same_command_as_the_op(self):
        proc = run_probe(*(FIXTURE + ["orbit:40,-20", "trigger:mmdm_action_view_align_camera"]))
        self.assertEqual(proc.returncode, 0, text_of(proc))
        step, nav = self.assert_view_navigation_invariant(proc, 3, gesture="align", active=False)
        self.assertEqual(step["command"], "move_camera", step["raw"])
        self.assertEqual(nav["assembly"], navs(proc)[1]["assembly"], nav["raw"])

    def test_the_walkthrough_notes_name_the_navigation(self):
        """这个动作在「怎么用」那一节里有它自己那一句话（票 02 起那一族文案住在目录里）。

        原来这一条读的是 tools/portable_common.py 的 WALKTHROUGH_NOTES（键是稳定名）；票 02 把那些
        句子按语言搬进 i18n/catalog.tsv，键仍从**稳定名**长出来。判的还是同一件事：少一句 ⇒ 打包红
        （pack_portable 的 walkthrough_notes_problems），而这里点的是这个动作那一句在不在。
        """
        key = common.walkthrough_note_key("mmdm_action_view_align_camera")
        for language in common.package_languages():
            with self.subTest(language=language):
                note = common.catalog_text(key, language)
                self.assertTrue(str(note or "").strip(),
                                "the prose of the portable package section did not keep up (%s has no %s row; "
                                "one more entry in the manifest => packaging goes red)" % (key, language))


class RealWindowTest(ProbeCase):
    #: 这一串 op 的下标（0 起）：0 = open-model、1 = open-motion、2 = 声明导出预览、3..7 = 五个鼠标动作。
    OPEN_MOTION, DECLARE, PRESS, MOVE, RELEASE, WHEEL, LEFT_PRESS = 1, 2, 3, 4, 5, 6, 7
    @classmethod
    def setUpClass(cls):
        cls.out = tmp_path("navigation-frame.png")
        _rm(cls.out)
        #   这一族要读的是**导出那一份**，显式说出来、不靠缺省值（real-time-preview 票 07 的规矩）：
        #   这是一台**真窗口**，它缺省跑实时预览 —— 那一份的世界按节拍自己交给窗口，于是"op 说该上传的
        #   那一批"与"窗口此刻真的攥着的那一批"可以在一拍之间错开（下面那条一致性判据要的是同一批字节）：
        #   实测这一串 op 在实时预览下稳定红（窗口 0caae47b… vs 判词 ec1b0af6…），而在这一条点名要
        #   set_preview（控制台那条 console: 路，走的是算子面）之后两次都绿。声明**排在装载之后** ——
        #   每一次装载都会把那一格翻回缺省。
        cls.ops = FIXTURE + ['console:import mmdm;mmdm.invoke_operator("set_preview", name="export")["data"]',
                             "view-mouse:press:middle:320,260", "view-mouse:move:430,290",
                             "view-mouse:release:middle", "view-mouse:wheel:3:400,330",
                             "view-mouse:press:left:320,260"]
        cls.proc = run_probe(*cls.ops, platform="windows", shot=cls.out)
        cls.blob = text_of(cls.proc)

    def test_the_real_window_probe_is_green_and_it_is_a_real_window(self):
        self.assertEqual(self.proc.returncode, 0, self.blob)
        info = probe_info(self.proc)
        self.assertIsNotNone(info, self.blob)
        self.assertEqual(info["platform"], "windows", info)
        self.assertIn("[OK] gui viewport: requested=d3d11 backend=D3D11", self.blob, self.blob)

    def test_the_real_mouse_events_really_reach_the_widget(self):
        self.assertIn("ledger=real", self.blob, self.blob)
        #   op 号是**下标**（0 起、含装载与那一条声明）：0 = open-model、1 = open-motion、
        #   2 = 声明导出预览、3..7 = 五个鼠标动作。按名字取，别拿手数出来的数当常量。
        press = self.assert_view_navigation_invariant(
            self.proc, self.PRESS, gesture="orbit", phase="press", button="middle", handled=1,
            delivery_failures="0", cameras_matched=True)[1]
        moved = self.assert_view_navigation_invariant(
            self.proc, self.MOVE, gesture="orbit", phase="drag", button="middle", handled=1,
            delivery_failures="0", cameras_matched=True)[1]
        self.assert_view_navigation_invariant(self.proc, self.RELEASE, gesture="orbit", phase="release",
                                             handled=1, delivery_failures="0")[1]
        wheeled = self.assert_view_navigation_invariant(self.proc, self.WHEEL, gesture="zoom", phase="wheel",
                                                      handled=1, delivery_failures="0")[1]
        left = self.assert_view_navigation_invariant(self.proc, self.LEFT_PRESS, gesture="select", phase="press",
                                                   button="left", handled=0, fell_through=1)[1]
        self.assertNotEqual(press["assembly"], moved["assembly"], moved["raw"])
        self.assertNotEqual(moved["assembly"], wheeled["assembly"], wheeled["raw"])
        self.assertEqual(wheeled["assembly"], left["assembly"], left["raw"])
        #   这一按把视口切到编辑器相机（source=editor-camera），而**会话自己那一份**没被动过：
        #   所以拿它跟声明那一笔的 source（还停在会话那一份上）比。
        self.assertEqual(navs(self.proc)[self.PRESS]["session_source"], navs(self.proc)[self.DECLARE]["source"],
                         navs(self.proc)[self.PRESS]["raw"])

    def test_the_shot_is_written_and_the_report_matches_the_file(self):
        fields = shot_line_of(self.proc)
        self.assertIsNotNone(fields, "there is no [OK] gui screenshot: ... line:\n%s" % self.blob)
        self.assertIn("[SHOT] --shot", self.blob, self.blob)
        self.assertTrue(os.path.isfile(self.out), "the PNG did not land on disk:\n%s" % self.blob)
        self.assertEqual(int(fields["bytes"]), os.path.getsize(self.out), fields)
        self.assertEqual(fields["sha256"], sha256_of(self.out), fields)
        width, height, _depth, _color = png_ihdr(self.out)
        self.assertEqual((width, height), (int(fields["width"]), int(fields["height"])), fields)
        self.assertEqual(fields["platform"], "windows", fields)
        self.assertGreater(int(fields["colors"]), 1, fields)
        self.assertEqual(fields["nonblank"], "true", fields)
        tracked = subprocess.run(["git", "ls-files", "--error-unmatch",
                                  os.path.relpath(self.out, ROOT)],
                                 capture_output=True, text=True, encoding="utf-8", cwd=ROOT)
        self.assertNotEqual(tracked.returncode, 0,
                            "the artifact is tracked by git after all (then it is the baseline): %s" % self.out)


def _rel(path):
    try:
        return os.path.relpath(path, ROOT)
    except ValueError:
        return path


if __name__ == "__main__":
    unittest.main(verbosity=2)
