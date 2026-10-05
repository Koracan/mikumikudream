#!/usr/bin/env python3
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
#   冷启的数是 worker 里真的数出来的（数在 subprocess.Popen 那条缝上），不是按耗时估的。
import hashlib
import os
import re
import struct
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from test_13_gui_shell import gui_environment  # noqa: E402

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

TMP = os.path.join(ROOT, "build", "test-tmp", "t66-viewport-navigation")

INJECTIONS = ("MMDM_FILE_DIALOG_ANSWERS", "MMDM_TIMELINE_SHRINK_LAST_FRAME",
              "MMDM_TIMELINE_CACHE_CORRUPT", "MMDM_TIMELINE_TIME_BASE",
              "MMDM_TIMELINE_WRITE_EDIT", "MMDM_EDIT_BYPASS", "MMDM_RESTORE_BYPASS",
              "MMDM_TAKEOVER_BYPASS", "MMDM_VIEWPORT_CORRUPT_VERTEX", "MMDM_RHI_BACKEND",
              "MMDM_WINDOW_NO_FRAME_CACHE", "MMDM_WINDOW_ZERO_VIEWPORT")

HEX64 = r"[0-9a-f]{64}"

STEP = re.compile(
    r"^\[STEP\] window op (?P<index>[0-9]+) (?P<op>[^ ]+) ok=(?P<ok>[01]) status=(?P<status>[^ ]+) "
    r"action=(?P<action>[^ ]+) command=(?P<command>[^ ]+) log_delta=(?P<log_delta>-?[0-9]+) "
    r"log_lines=(?P<log_lines>[0-9]+) upload=(?P<upload>[^ ]+) viewport=(?P<viewport>[^ ]+) "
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
    timeout = kwargs.pop("timeout", 900)
    platform = kwargs.pop("platform", "offscreen")
    extra = kwargs.pop("env", None) or {}
    shot = kwargs.pop("shot", None)
    if kwargs:
        raise TypeError("run_probe 收到多余的关键字参数：%r" % (kwargs,))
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
                          encoding="utf-8", errors="replace", timeout=timeout, env=env, cwd=ROOT)


def run_gui(*argv, **kwargs):
    timeout = kwargs.pop("timeout", 600)
    platform = kwargs.pop("platform", "offscreen")
    if kwargs:
        raise TypeError("run_gui 收到多余的关键字参数：%r" % (kwargs,))
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = platform
    for name in INJECTIONS:
        env.pop(name, None)
    return subprocess.run([environment.exe, *argv], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout, env=env, cwd=ROOT)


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
        raise AssertionError("%s 不是 PNG（头 8 字节 = %r）" % (path, head[:8]))
    length, chunk = struct.unpack(">I4s", head[8:16])
    if chunk != b"IHDR" or length != 13:
        raise AssertionError("%s 的第一个 chunk 不是 IHDR/13（%r/%d）" % (path, chunk, length))
    return struct.unpack(">IIBB", head[16:26])


def sha256_of(path):
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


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
    def assert_view_navigation_invariant(self, proc, index, *, ok=True, status=None, log_delta="1",
                                        gesture=None, active=None, source=None, phase=None, button=None,
                                        words=(), cameras_matched=True, cameras_differ_from_session=None,
                                        nav_events=None, handled=None, fell_through=None,
                                        delivery_failures="0", camera_changed=None, distance=None,
                                        clamped=None, clamp=None, digest=None, pixel_bone=None):
        blob = text_of(proc)
        step = steps(proc).get(index)
        self.assertIsNotNone(step, "探针没有打出第 %d 条 op 的 [STEP] 行：\n%s" % (index, blob))
        nav = navs(proc).get(index)
        self.assertIsNotNone(nav, "第 %d 条 op 少了 [NAV] 行（票 10 的字据）：\n%s" % (index, blob))
        self.assertEqual(step["log_delta"], log_delta,
                         "op '%s' 让命令日志长了 %s 行（期望 %s 行）—— 这一条没接到会话上？：\n%s"
                         % (step["op"], step["log_delta"], log_delta, step["raw"]))
        self.assertEqual(step["ok"], "1" if ok else "0", step["raw"])
        if status is not None:
            self.assertEqual(step["status"], status, step["raw"])
        for word in words:
            self.assertIn(word, step["message"],
                          "op '%s' 的点名里没有 '%s'：\n%s" % (step["op"], word, step["raw"]))
        assembly = nav["assembly"]
        picking = nav["picking"]
        session = nav["session"]
        if cameras_matched:
            self.assertEqual(nav["cameras_matched"], "1",
                             "装配用的相机（%s）与拾取用的相机（%s）不是同一台（会话相机 %s）："
                             "画出来的画面与点下去的射线不是同一台相机 —— 票 10 的头号判据。\n%s"
                             % (assembly, picking, session, nav["raw"]))
            self.assertNotEqual(assembly, "-", nav["raw"])
            self.assertNotEqual(picking, "-", nav["raw"])
            self.assertEqual(assembly, picking, nav["raw"])
            if cameras_differ_from_session:
                self.assertNotEqual(assembly, session,
                                    "编辑器相机没有在赢（assembly == session == %s）⇒ 「一台相机」这条"
                                    "判据会**空转**（两台本来就是同一台）：%s" % (assembly, nav["raw"]))
        else:
            self.assertEqual(nav["cameras_matched"], "0",
                             "装配与拾取用的**不是**同一台相机时 cameras_matched 必须是 0"
                             "（把两台当成绿是最坏的一种假绿）：\n%s" % nav["raw"])
        if cameras_matched and nav["has_session"] == "1" and nav["widget_camera"] != "-":
            self.assertEqual(nav["widget_camera"], assembly,
                             "控件手里那份相机（%s）与结论里那份（%s）不是同一台 —— 画面不会跟着"
                             "相机动（票 04 的 set_scene 去重要把相机矩阵指纹算进去）：\n%s"
                             % (nav["widget_camera"], assembly, nav["raw"]))
        if gesture is not None:
            self.assertEqual(nav["gesture"], gesture,
                             "op '%s' 的手势是 %s（期望 %s）—— 哪个键是什么手势只有一份真值表"
                             "（gui/editor_camera.h）\n%s" % (step["op"], nav["gesture"], gesture, nav["raw"]))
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
                             "控件这一次交出去的事件数不对（期望 %s）：\n%s" % (nav_events, nav["raw"]))
        if handled is not None:
            self.assertEqual(nav["handled"], str(handled),
                             "导航吃掉的事件数不对（期望 %s）—— 「左键不是 orbit」/「中键是导航」"
                             "就长在这一格上：\n%s" % (handled, nav["raw"]))
        if fell_through is not None:
            self.assertEqual(nav["fell_through"], str(fell_through), nav["raw"])
        self.assertEqual(nav["delivery_failures"], delivery_failures,
                         "Qt 没有把合成的鼠标事件投递给控件 %s 次（期望 %s）—— 投递方式不许静默退回：\n%s"
                         % (nav["delivery_failures"], delivery_failures, nav["raw"]))
        self.assertEqual(nav["undo_depth"], "0", nav["raw"])
        self.assertEqual(nav["undo_cursor"], "0", nav["raw"])
        if digest is not None:
            self.assertEqual(nav["digest"], digest,
                             "导航把会话的编辑摘要改了（它**不是**编辑）：%s" % nav["raw"])
        if distance is not None:
            self.assertAlmostEqual(float(nav["distance"]), distance, delta=1e-4, msg=nav["raw"])
        if clamped is not None:
            self.assertEqual(nav["clamped"], "1" if clamped else "0", nav["raw"])
            self.assertEqual(nav["clamp"], clamp if clamped else "-", nav["raw"])
        if pixel_bone is not None:
            pixel = pixel_ofs(proc).get(index)
            self.assertIsNotNone(pixel, "第 %d 条 op 少了 [PIXEL-OF] 行：\n%s" % (index, blob))
            self.assertEqual(pixel["ok"], "1", pixel["raw"])
            self.assertEqual(int(pixel["bone"]), pixel_bone, pixel["raw"])
            self.assertEqual(pixel["camera"], assembly,
                             "骨像素用的相机（%s）与装配用的（%s）不是同一台：\n%s"
                             % (pixel["camera"], assembly, pixel["raw"]))
        return step, nav

    def assert_camera_changed(self, proc, index, previous_index, *, changed):
        current = navs(proc).get(index)
        previous = navs(proc).get(previous_index)
        self.assertIsNotNone(current, "缺少第 %d 条的 [NAV] 行" % index)
        self.assertIsNotNone(previous, "缺少第 %d 条的 [NAV] 行" % previous_index)
        if changed:
            self.assertNotEqual(current["assembly"], previous["assembly"],
                                "第 %d 条 op 之后相机矩阵一个字节都没变（期望变）—— 导航没接上？\n%s\n%s"
                                % (index, previous["raw"], current["raw"]))
        else:
            self.assertEqual(current["assembly"], previous["assembly"],
                             "第 %d 条 op 之后相机矩阵变了（期望一个字节都不变）：\n%s\n%s"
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
                               msg="orbit 的竖直方向与 dy 同号（往下拖 = pitch 变大）：\n%s\n%s"
                                   % (nav["raw"], seeded["raw"]))
        self.assertAlmostEqual(float(nav["distance"]), float(navs(self.proc)[1]["distance"]),
                               delta=1e-4, msg="轨道旋转不该改距离：%s" % nav["raw"])
        self.assert_camera_changed(self.proc, 2, 1, changed=True)
        self.assertEqual(physics(self.proc)[2]["world_sha256"], physics(self.proc)[1]["world_sha256"],
                         "转了一下相机，骨骼的世界矩阵却变了（是物体在动？）：%s" % self.blob)
        self.assertEqual(steps(self.proc)[2]["upload"], steps(self.proc)[1]["upload"],
                         "转了一下相机，要上传的那批字节却变了：%s" % self.blob)

    def test_pan_moves_the_pivot_and_keeps_the_angles(self):
        before = navs(self.proc)[2]
        step, nav = self.assert_view_navigation_invariant(
            self.proc, 3, gesture="pan", active=True, source="editor-camera", cameras_matched=True,
            cameras_differ_from_session=True)
        self.assertNotEqual(nav["pivot"], before["pivot"],
                            "pan 之后 pivot 一个数都没动：%s" % nav["raw"])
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
                              msg="平移 30 像素之后，那根骨投影到的像素只走了 %.3f 像素：\n%s\n%s"
                                  % (dx, first["raw"], second["raw"]))
        self.assertAlmostEqual(dy, -10.0, delta=0.5,
                              msg="平移 -10 像素之后，那根骨投影到的像素只走了 %.3f 像素：\n%s\n%s"
                                  % (dy, first["raw"], second["raw"]))

    def test_zoom_changes_only_the_distance(self):
        before = navs(self.proc)[3]
        step, nav = self.assert_view_navigation_invariant(
            self.proc, 4, gesture="zoom", active=True, source="editor-camera", cameras_matched=True,
            cameras_differ_from_session=True, clamped=False)
        expected = float(before["distance"]) / (ZOOM_STEP_RATIO ** 3)
        self.assertAlmostEqual(float(nav["distance"]), expected, delta=1e-4,
                              msg="zoom:3 之后的 distance 不是 distance/1.2^3：\n%s" % nav["raw"])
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
                         "「对齐会话相机」之后相机矩阵与导航之前**不一致**：\n%s\n%s"
                         % (before["raw"], nav["raw"]))
        self.assertEqual(nav["source"], nav["session_source"], nav["raw"])
        seeded = pixel_ofs(self.proc)[6]
        self.assertEqual(seeded["ok"], "1", seeded["raw"])
        self.assertEqual(numbers(nav["pivot"]), numbers(seeded["look_at"]),
                         "对齐之后 pivot 没有播种成会话相机的注视点：\n%s\n%s" % (nav["raw"], seeded["raw"]))
        for index in (1, 2, 3, 4, 5):
            self.assertEqual(navs(self.proc)[index]["session"], before["session"],
                             "会话相机（导出契约那一头）被编辑器相机污染了：\n%s"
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
            raise AssertionError("拿到骨投影像素那一次探针就红了：\n%s" % cls.blob)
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
                            "编辑器相机没有在赢（assembly == session）⇒ 这条判据会空转：%s" % nav["raw"])

    def test_the_known_bone_is_picked_at_the_pixel_it_projects_to(self):
        step, nav = self.assert_view_navigation_invariant(
            self.proc, 5, cameras_matched=True, cameras_differ_from_session=True)
        self.assertEqual(step["command"], "pick", step["raw"])
        selected = step["state"].split("selected_bone=")[1].split(" ")[0]
        selected_name = step["state"].split("selected_name=")[1].split(" ")[0]
        self.assertEqual(selected, str(PICK_BONE),
                         "在骨 #%d '%s' **投影到的像素** %s 上拾取，命中的却是 #%s %s —— "
                         "拾取用的相机不是装配用的那一台（导航之后两台相机漂了）：\n%s\n%s"
                         % (PICK_BONE, PICK_BONE_NAME, self.pixel, selected, selected_name,
                            nav["raw"], step["raw"]))
        self.assertIn(PICK_BONE_NAME, step["message"], step["raw"])
        self.assertIn("bones / hit", step["message"], step["raw"])
        width, height = self.size
        self.assertTrue(0 <= self.pixel[0] < width and 0 <= self.pixel[1] < height,
                        "判据用的像素 %r 不在视口 %dx%d 里 —— 它不是「看得见的那一点」"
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
                           "绕 pivot 转 80 像素之后，那根骨的投影像素几乎没动（%.3f 像素）—— "
                           "这不是轨道旋转：\n%s\n%s" % (moved, before["raw"], after["raw"]))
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
                         "左键把编辑器相机**关掉**了（它什么都不该改）：%s" % nav["raw"])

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
                         "导航过之后存出来的工程文件与没导航过的那一份**不一样** —— "
                         "编辑器相机进了工程文件（它是「看的方式」，不该进去）：\n%s\n%s"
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
        proc = run_probe("orbit:10,0")
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        step, nav = self.assert_view_navigation_invariant(
            proc, 0, ok=False, status="refused", words=("no session yet",), cameras_matched=False)
        self.assertEqual(step["command"], "orbit", step["raw"])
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
            self.assertEqual(proc.returncode, 2, "%s 在解析期没有被拒绝：\n%s" % (op, blob))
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
                         "被拒绝的一次 move 却把相机改了：%s" % nav["raw"])

    def test_the_refusal_names_the_new_ops_and_the_help_does_not(self):
        #   同上：op 语法在解析期的点名拒绝里（内部入口），不在面向用户的帮助里。
        refused = run_gui("window_probe", "--op", "no-such-op:text")
        blob = text_of(refused)
        self.assertEqual(refused.returncode, 2, blob)
        for word in ("orbit:<dx>,<dy>", "pan:<dx>,<dy>", "zoom:<notches>", "align-camera", "pixel-of",
                     "view-mouse:press"):
            self.assertIn(word, blob, "未知 op 的报错里要给出**完整**语法：%s" % blob)
        helped = run_gui("--help")
        self.assertEqual(helped.returncode, 0, text_of(helped))
        self.assertNotIn("window_probe", helped.stdout, helped.stdout)


class ContractTest(ProbeCase):
    def test_the_key_widget_contract_is_untouched(self):
        proc = run_gui("--smoke-test")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        self.assertIn("key widgets=15/15", blob)
        self.assertTrue(all(n in blob for n in ("mmdm_menu_file", "mmdm_menu_edit", "mmdm_menu_view", "mmdm_menu_help")), "四个菜单按 objectName 都在（界面文案走语言目录，判据不判措辞）：%s" % blob)

    def test_the_action_list_grew_by_exactly_one(self):
        proc = run_probe("trigger:mmdm_action_new_project")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        found = action_names(proc)
        self.assertEqual(len(found), 16, sorted(found))
        line = found.get("mmdm_action_view_align_camera")
        self.assertIsNotNone(line, sorted(found))
        self.assertIn("menu=mmdm_menu_view", line, line)
        self.assertIn("command=align_camera", line, line)
        self.assertIn("ticket=0", line, line)

    def test_the_alignment_action_is_the_same_command_as_the_op(self):
        proc = run_probe(*(FIXTURE + ["orbit:40,-20", "trigger:mmdm_action_view_align_camera"]))
        self.assertEqual(proc.returncode, 0, text_of(proc))
        step, nav = self.assert_view_navigation_invariant(proc, 3, gesture="align", active=False)
        self.assertEqual(step["command"], "align_camera", step["raw"])
        self.assertEqual(nav["assembly"], navs(proc)[1]["assembly"], nav["raw"])

    def test_the_walkthrough_notes_name_the_navigation(self):
        with open(os.path.join(ROOT, "tools", "portable_common.py"), encoding="utf-8") as handle:
            notes = handle.read()
        self.assertIn("mmdm_action_view_align_camera", notes,
                      "the prose of the portable package section did not keep up (one more entry in the manifest => packaging goes red)")


class RealWindowTest(ProbeCase):
    @classmethod
    def setUpClass(cls):
        cls.out = tmp_path("navigation-frame.png")
        _rm(cls.out)
        cls.ops = FIXTURE + ["view-mouse:press:middle:320,260", "view-mouse:move:430,290",
                             "view-mouse:release:middle", "view-mouse:wheel:3:400,330",
                             "view-mouse:press:left:320,260"]
        cls.proc = run_probe(*cls.ops, platform="windows", shot=cls.out, timeout=900)
        cls.blob = text_of(cls.proc)

    def test_the_real_window_probe_is_green_and_it_is_a_real_window(self):
        self.assertEqual(self.proc.returncode, 0, self.blob)
        info = probe_info(self.proc)
        self.assertIsNotNone(info, self.blob)
        self.assertEqual(info["platform"], "windows", info)
        self.assertIn("[OK] gui viewport: requested=d3d11 backend=D3D11", self.blob, self.blob)

    def test_the_real_mouse_events_really_reach_the_widget(self):
        self.assertIn("ledger=real", self.blob, self.blob)
        press = self.assert_view_navigation_invariant(
            self.proc, 2, gesture="orbit", phase="press", button="middle", handled=1,
            delivery_failures="0", cameras_matched=True)[1]
        moved = self.assert_view_navigation_invariant(
            self.proc, 3, gesture="orbit", phase="drag", button="middle", handled=1,
            delivery_failures="0", cameras_matched=True)[1]
        self.assert_view_navigation_invariant(self.proc, 4, gesture="orbit", phase="release",
                                             handled=1, delivery_failures="0")[1]
        wheeled = self.assert_view_navigation_invariant(self.proc, 5, gesture="zoom", phase="wheel",
                                                      handled=1, delivery_failures="0")[1]
        left = self.assert_view_navigation_invariant(self.proc, 6, gesture="select", phase="press",
                                                   button="left", handled=0, fell_through=1)[1]
        self.assertNotEqual(press["assembly"], moved["assembly"], moved["raw"])
        self.assertNotEqual(moved["assembly"], wheeled["assembly"], wheeled["raw"])
        self.assertEqual(wheeled["assembly"], left["assembly"], left["raw"])
        self.assertEqual(navs(self.proc)[2]["session_source"], navs(self.proc)[1]["source"],
                         navs(self.proc)[2]["raw"])

    def test_the_shot_is_written_and_the_report_matches_the_file(self):
        fields = shot_line_of(self.proc)
        self.assertIsNotNone(fields, "没有 [OK] gui screenshot: … 那一行：\n%s" % self.blob)
        self.assertIn("[SHOT] --shot", self.blob, self.blob)
        self.assertTrue(os.path.isfile(self.out), "PNG 没有落盘：\n%s" % self.blob)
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
                            "产物居然被 git 跟踪了（那就是基线了）：%s" % self.out)


def _rel(path):
    try:
        return os.path.relpath(path, ROOT)
    except ValueError:
        return path


if __name__ == "__main__":
    unittest.main(verbosity=2)
