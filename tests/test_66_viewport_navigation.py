#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""票 10（.scratch/gui-wiring/issues/10-viewport-mouse-navigation.md）：视口的**鼠标导航**（对标 Blender）。

用户报的是"预览窗口一点都动不了"：会话相机（动作里的相机轨 / 默认相机，票 34）只能**读**。
本票加上**编辑器相机**（gui/editor_camera.{h,cpp}：中键轨道 / Shift+中键平移 / 滚轮推拉），
左键仍然是选中 / 操作器（票 16 的 press/move/release 一个字节没动）。

判据全部落在探针**新**的一行 [NAV] 上（老行的 schema 一个字没动）：
  * **一台相机**（头号判据）：assembly=（装配：相机矩阵的 aspect）与 picking=（拾取：像素 -> 射线）
    两个矩阵指纹**并排**打出来，判据是**逐字相同**；而且导航之后 session=（会话相机**自己**那一台）
    必须**没变**（编辑器相机不许污染会话相机 —— 导出用的仍然是它）；
  * **转 / 推 / 缩**：gesture=orbit/pan/zoom + active=1 + source=editor-camera + 前后值的差；
    到界（俯仰上下限、距离上下限）**夹取并点名**（clamped=1 + clamp=distance-near/…）—— 不许静默夹取；
  * **物体不动**：orbiting 之后 [PHYSICS] 的 world_sha256 与 [VIEWPORT] 的上传指纹都必须**逐字不变**
    （是相机在动，不是物体在动）；
  * **左键没有变成 orbit**：view-mouse:press:left ⇒ gesture=select handled=0 fell_through=+1 而且相机的
    指纹**一个字节都不变**；
  * **导航不是编辑**：undo_depth / undo_cursor / edit_digest 全程不动；存出来的工程文件在导航前后
    **逐字节相同**（编辑器相机不进工程文件 —— 它是"看的方式"）。

真窗口（QT_QPA_PLATFORM=windows）：真鼠标事件（中键 / Shift+中键 / 滚轮）走通（交付的**是**一次
QMouseEvent/QWheelEvent，投影到 Qt 的投递链上），并在票面里贴一张给眼睛的 PNG（★ 不是判据 ★：
不比对像素、不存基线；这里只钉接口成立）。

反证（**真做**：改源码 -> 重建 -> 红 -> 还原 -> 重建 -> 绿；原始输出记在票面 Comments）：
  A 让**拾取**回退到会话相机（装配用编辑器相机）⇒「同一台」那条红（cameras_matched=0，
    而且"在骨投影到的像素上拾取"命中的不再是那根骨）；
  B 让**中键**走左键那条路（view_navigation_gesture 把 Middle 判成 Select）⇒ 导航判据红且点名
    （gesture 不是 orbit / handled=0 / 相机没动）。
  两条反证走**同一个**判据函数（assert_view_navigation_invariant）。

跳过与红的分界（与票 13/61/62/64 **同一份定位实现**，不抄第二份）：
  * build/mmdm_gui.exe 或它要的 <Qt>/bin 不在 ⇒ **skip**（理由里给全部候选与取回命令）；
  * **显式指定**了 $MMDM_GUI_EXE / $MMDM_QT_ROOT 却指空 ⇒ **红**；
  * 真窗口那几条**不是 skip**：起不来（没有桌面会话 / 没有 windows 平台插件）就是**红**。
"""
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

from test_13_gui_shell import gui_environment  # noqa: E402  （定位只有一份：票 13 的实现）

# 会话夹具（随仓库走；缺了是 repo 坏了 ⇒ 红）。
FIXTURE_MODEL = "assets/fixtures/single-joint-pendulum.pmx"
FIXTURE_MOTION = "assets/fixtures/single-joint-pendulum.vmd"
# ★ 导航那条路的夹具（与票 07 同一份理由）★：这个模型的骨头投影在视口**里面**
# （単関節振り子那 4 根骨在 718x665 下落在视口下沿之外 ⇒ 拿不到"骨投影到的像素"）。
PICK_MODEL = "assets/fixtures/pendulum-free.pmx"
PICK_MOTION = "assets/fixtures/pendulum-free.vmd"
PICK_BONE = 1
PICK_BONE_NAME = "支点"

# ★ 手势的量（**声明**在 gui/editor_camera.h 里；这里抄一份当"外部期望值"，
#   与实现在一个数上漂了就红 —— test_66 的 test_the_declared_constants_are_the_documented_ones ★）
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
    """跑一次 --window-probe（与票 01/02/03/04/07 同一份形状：<Qt>/bin 前置、清注入、按 platform 设平台）。"""
    timeout = kwargs.pop("timeout", 900)
    platform = kwargs.pop("platform", "offscreen")
    extra = kwargs.pop("env", None) or {}
    shot = kwargs.pop("shot", None)
    if kwargs:
        raise TypeError("run_probe 收到多余的关键字参数：%r" % (kwargs,))
    argv = ["--window-probe"]
    for op in ops:
        argv += ["--window-op", op]
    if shot is not None:
        argv += ["--window-shot", shot]
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = platform
    for name in INJECTIONS:
        env.pop(name, None)
    for name, value in extra.items():
        env[name] = value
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
    """'0, 10, 0' -> (0.0, 10.0, 0.0)"""
    return tuple(float(piece.strip()) for piece in text.split(","))


FIXTURE = ["open-model:" + PICK_MODEL, "open-motion:" + PICK_MOTION]


class ProbeCase(unittest.TestCase):
    """判据函数住在这里（正控与两条反证 A / B 都调它 —— 票面要求「共用同一个判据函数」）。"""

    def assert_view_navigation_invariant(self, proc, index, *, ok=True, status=None, log_delta="1",
                                        gesture=None, active=None, source=None, phase=None, button=None,
                                        words=(), cameras_matched=True, cameras_differ_from_session=None,
                                        nav_events=None, handled=None, fell_through=None,
                                        delivery_failures="0", camera_changed=None, distance=None,
                                        clamped=None, clamp=None, digest=None, pixel_bone=None):
        """票 10 对**一条 op 之后**的判据（每一条都是会红的路）：

          ① log_delta == 1 —— 这一条真的走了一条命令（控件那条鼠标路也是命令）；
          ② ok / status / 点名（words 每一句都逐字在 message 里）；
          ③ ★ 一台相机 ★ assembly == picking（逐字，而且都非空）——
             反证 A（拾取回退到会话相机）红的正是这一句；
             cameras_differ_from_session=True 时还要求 assembly != session（否则这一条会**空转**：
             编辑器相机没在赢的时候两台本来就是同一台）；
          ④ 控件手里那份相机 == 结论里那份（widget_camera == assembly）；
          ⑤ 手势 / 被导航吃掉了吗 / 控件那一侧的计数（nav_events / handled / fell_through）——
             反证 B（中键走了左键那条路）红的正是这一组；
          ⑥ Qt 投递失败必须是 0（真窗口那条路；不许静默退回直接调用）；
          ⑦ 导航**不是编辑**：undo_depth / undo_cursor 恒为 0，edit_digest 全程同一个；
          ⑧ 可选：相机变了没有（与上一条 op 的 assembly 比）、distance、到界点名、pixel-of 的骨。
        """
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
        # ③ 一台相机（**先判后果 / 病根**，两条都在同一个判据函数里）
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
        # ⑦ 导航不是编辑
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
        """与上一条 op 的 assembly 指纹比：相机变了没有（转/推/缩必须变；左键那条路必须不变）。"""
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
    """★ 转 / 推 / 缩 ★：三条手势真的改了相机，而且**物体不动**（是相机在动）。"""

    @classmethod
    def setUpClass(cls):
        cls.ops = FIXTURE + ["orbit:40,-20", "pan:30,-10", "zoom:3", "align-camera", "pixel-of:1"]
        cls.proc = run_probe(*cls.ops)
        cls.blob = text_of(cls.proc)

    def test_the_probe_is_green(self):
        self.assertEqual(self.proc.returncode, 0, self.blob)

    def test_the_default_is_the_session_camera(self):
        """没导航过：**会话相机在赢**（active=0、source 是会话相机的来源），装配与拾取仍然是同一台。"""
        for index in (0, 1):
            step, nav = self.assert_view_navigation_invariant(
                self.proc, index, active=False, cameras_matched=True, nav_events=0, handled=0,
                fell_through=0)
            self.assertEqual(nav["source"], nav["session_source"], nav["raw"])
            self.assertNotEqual(nav["source"], "editor-camera", nav["raw"])
            self.assertEqual(nav["gesture"], "-", nav["raw"])

    def test_orbit_turns_the_camera_and_keeps_the_object_still(self):
        """中键轨道：yaw/pitch 按声明的比例变（dx=40, dy=-20）、物体一个顶点都不动。"""
        step, nav = self.assert_view_navigation_invariant(
            self.proc, 2, gesture="orbit", active=True, source="editor-camera",
            cameras_matched=True, cameras_differ_from_session=False, nav_events=0, handled=0)
        self.assertAlmostEqual((float(nav["yaw"]) - float(navs(self.proc)[1]["yaw"]))
                               - 40 * ORBIT_RADIANS_PER_PIXEL, 0.0, delta=1e-4, msg=nav["raw"])
        self.assertAlmostEqual((float(navs(self.proc)[1]["pitch"]) - float(nav["pitch"]))
                               - (-20) * ORBIT_RADIANS_PER_PIXEL, 0.0, delta=1e-4, msg=nav["raw"])
        self.assertAlmostEqual(float(nav["distance"]), float(navs(self.proc)[1]["distance"]),
                               delta=1e-4, msg="轨道旋转不该改距离：%s" % nav["raw"])
        self.assert_camera_changed(self.proc, 2, 1, changed=True)
        # 物体不动：骨级指纹与"要上传的那批字节"都必须**逐字不变**
        self.assertEqual(physics(self.proc)[2]["world_sha256"], physics(self.proc)[1]["world_sha256"],
                         "转了一下相机，骨骼的世界矩阵却变了（是物体在动？）：%s" % self.blob)
        self.assertEqual(steps(self.proc)[2]["upload"], steps(self.proc)[1]["upload"],
                         "转了一下相机，要上传的那批字节却变了：%s" % self.blob)

    def test_pan_moves_the_pivot_and_keeps_the_angles(self):
        """Shift+中键平移：pivot 变、角度与距离不变；投影出来的像素位移 == 鼠标位移（独立实现）。"""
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
        """★ 平移的方向与比例 ★：同一根骨投影到的像素位移必须 == 鼠标位移 (dx, dy)。

        生产者是**投影**（gui/gizmo.h 的 project_world_to_pixel，探针在 [PIXEL-OF] 里把 view/projection
        也打出来了），消费方是**平移的数学**（gui/editor_camera.cpp）—— 两支独立实现，一个符号搞反就红。
        """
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
        """滚轮推拉：distance 按声明的比例变（3 格），pivot / 角度不变，**不翻转**（distance > 0）。"""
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
        """★ 回到会话相机 ★：按一下之后相机矩阵与**导航之前**逐字相同（round-trip），而且 active=0。"""
        before = navs(self.proc)[1]      # 导航之前那一份（会话相机）
        after = navs(self.proc)[4]       # 导航之后（编辑器相机；已确认不同）
        step, nav = self.assert_view_navigation_invariant(
            self.proc, 5, gesture="align", active=False, cameras_matched=True)
        self.assertNotEqual(before["assembly"], after["assembly"], self.blob)
        self.assertEqual(nav["assembly"], before["assembly"],
                         "「对齐会话相机」之后相机矩阵与导航之前**不一致**：\n%s\n%s"
                         % (before["raw"], nav["raw"]))
        self.assertEqual(nav["source"], nav["session_source"], nav["raw"])
        # "重新播种"：对齐之后编辑器相机的那几个数 = **会话相机此刻**看的那些（下一次导航不跳变）。
        # 判据不是拿一个魔法数比，而是拿"装配用的那台相机"（[PIXEL-OF] 的 look_at）比。
        seeded = pixel_ofs(self.proc)[6]
        self.assertEqual(seeded["ok"], "1", seeded["raw"])
        self.assertEqual(numbers(nav["pivot"]), numbers(seeded["look_at"]),
                         "对齐之后 pivot 没有播种成会话相机的注视点：\n%s\n%s" % (nav["raw"], seeded["raw"]))
        # 会话相机**自己**那一台全程不变（编辑器相机没污染它）
        for index in (1, 2, 3, 4, 5):
            self.assertEqual(navs(self.proc)[index]["session"], before["session"],
                             "会话相机（导出契约那一头）被编辑器相机污染了：\n%s"
                             % navs(self.proc)[index]["raw"])

    def test_zoom_hits_the_limits_by_name_and_never_crosses_them(self):
        """★ 到界要点名 ★：推到最近 / 拉到最远 —— 夹取 + clamped=1 + clamp=distance-*（不许静默夹取）。"""
        ops = FIXTURE + ["zoom:100", "zoom:-100", "zoom:100"]
        proc = run_probe(*ops)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        near = self.assert_view_navigation_invariant(proc, 2, gesture="zoom", clamped=True,
                                                    clamp="distance-near", distance=MIN_DISTANCE)[1]
        self.assertIn("到界", steps(proc)[2]["message"], steps(proc)[2]["raw"])
        far = self.assert_view_navigation_invariant(proc, 3, gesture="zoom", clamped=True,
                                                    clamp="distance-far", distance=MAX_DISTANCE)[1]
        self.assertIn("到界", steps(proc)[3]["message"], steps(proc)[3]["raw"])
        again = self.assert_view_navigation_invariant(proc, 4, gesture="zoom", clamped=True,
                                                     clamp="distance-near", distance=MIN_DISTANCE)[1]
        self.assertGreater(float(near["distance"]), 0.0, near["raw"])
        self.assertEqual(again["distance"], near["distance"], again["raw"])
        self.assert_camera_changed(proc, 4, 2, changed=False)   # 已经到界 ⇒ 相机一个字节都没动


class OneCameraTest(ProbeCase):
    """★★ 票 10 的头号判据：一台相机 ★★

    导航之后：装配用的与拾取用的必须是**同一台**（探针并排打印，判据逐字相同），
    而且在"某根骨投影到的像素"上拾取必须命中**那根骨**（票 07 的判据，相机换成导航之后的）。
    """

    @classmethod
    def setUpClass(cls):
        # 像素由**前一条 op**（pixel-of:1）算出来：[PIXEL-OF] 里那个像素是**投影**
        #（gui/gizmo.h）算的，拾取是**反解**（gui/selection.h）算的 —— 两支独立实现。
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
        """★ 导航之后在"骨投影到的像素"上拾取 ⇒ 必须命中那根骨（票 07 的判据，相机换了）★"""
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
        self.assertIn("命中", step["message"], step["raw"])
        width, height = self.size
        self.assertTrue(0 <= self.pixel[0] < width and 0 <= self.pixel[1] < height,
                        "判据用的像素 %r 不在视口 %dx%d 里 —— 它不是「看得见的那一点」"
                        % (self.pixel, width, height))

    def test_the_pixel_comes_from_the_projection_and_can_be_recomputed(self):
        """那个像素是**投影**算出来的，而且判据能拿 [PIXEL-OF] 打出来的矩阵**独立重算**一遍。"""
        pixel = pixel_ofs(self.first)[4]
        view = [float(x) for x in pixel["view"].split(",")]
        projection = [float(x) for x in pixel["projection"].split(",")]
        world = numbers(pixel["world"])
        self.assertEqual(len(view), 16, pixel["raw"])
        self.assertEqual(len(projection), 16, pixel["raw"])
        width, height = int(pixel["width"]), int(pixel["height"])
        # 与 gui/gizmo.cpp 的 project_world_to_pixel 同一组项（m[0]/m[5]/m[15]，行主序 M*v）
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
        # 注视点（轨道中心）投影在视口中心：轨道/推拉是"绕 pivot"转/推的
        self.assertAlmostEqual(float(pixel["lx"]), width / 2.0, delta=0.5, msg=pixel["raw"])
        self.assertAlmostEqual(float(pixel["ly"]), height / 2.0, delta=0.5, msg=pixel["raw"])


class OrbitKeepsThePivotCentredTest(ProbeCase):
    """轨道旋转 = 绕 pivot 转：pivot 一直投影在视口中心，而**别的骨**的像素会动。

    这是"转"这件事的形状判据（与符号无关的那一半）：只判"相机动了 + 物体没动"会漏掉
    "把 pivot 也一起搬走了"那种坏法（那样就不是轨道旋转了）。
    """

    @classmethod
    def setUpClass(cls):
        # 为什么是俯仰（orbit:0,60）而不是偏航：这个夹具的骨头（含 #1 支点）都落在**偏航轴**上
        # （x=z=0 = pivot 的 x/z）⇒ 绕世界 Y 轴转不会让它们动一个像素（**这是对的**，不是缺陷）；
        # 要让"骨投影到的像素"动起来，得绕枢轴**俯仰**。这一条正是"绕 pivot 转"那个形状的判据。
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
    """★ 左键仍然是选中 / 操作器（不是导航）★：judged 在中键拖的那条路上 —— 同一个控件、同一个真值表。"""

    @classmethod
    def setUpClass(cls):
        # 真鼠标的形状：按下（中键）-> 拖动 -> 松开；然后左键按下（**不是**导航）。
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
        self.assert_camera_changed(self.proc, 4, 3, changed=False)   # 松开不改相机
        self.assertNotEqual(moved["assembly"], press["assembly"], moved["raw"])
        self.assertEqual(released["distance"], moved["distance"], released["raw"])

    def test_the_left_button_is_not_orbit(self):
        """左键按下：gesture=select / handled=0 / fell_through=+1，而且相机的指纹**一个字节都不变**。"""
        step, nav = self.assert_view_navigation_invariant(
            self.proc, 5, gesture="select", phase="press", button="left", nav_events=1, handled=0,
            fell_through=1, cameras_matched=True)
        self.assertIn("不是", step["message"], step["raw"])
        self.assertIn("左键", step["message"], step["raw"])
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
        self.assertIn("滚轮", step["message"], step["raw"])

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
    """★ 导航不是编辑 ★：不进撤销栈、不进编辑摘要、不进工程文件（它是"看的方式"）。"""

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
        """编辑器相机**不进工程文件**：同一份会话，导航过与没导航过存出来的字节**逐字节相同**。"""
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
        """「不跨会话」：换一份会话（新建工程 + 重新导入）⇒ 相机回到会话相机（active=0）。"""
        proc = run_probe(*(FIXTURE + ["orbit:40,-20", "trigger:mmdm_action_new_project"]
                           + FIXTURE))
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertEqual(navs(proc)[2]["active"], "1", navs(proc)[2]["raw"])
        self.assertEqual(navs(proc)[5]["active"], "0", navs(proc)[5]["raw"])
        self.assertEqual(navs(proc)[5]["source"], navs(proc)[5]["session_source"], navs(proc)[5]["raw"])


class FailurePathTest(ProbeCase):
    """失败路径：没有会话就导航 / 零尺寸视口 / 未知 op / 没按下就拖 —— 一律**点名**。"""

    def test_navigating_without_a_session_is_refused_by_name(self):
        proc = run_probe("orbit:10,0")
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        step, nav = self.assert_view_navigation_invariant(
            proc, 0, ok=False, status="refused", words=("还没有会话",), cameras_matched=False)
        self.assertEqual(step["command"], "orbit", step["raw"])
        self.assertEqual(nav["active"], "0", nav["raw"])

    def test_a_zero_viewport_is_refused_by_name(self):
        proc = run_probe("open-model:" + PICK_MODEL, "orbit:10,0",
                         env={"MMDM_WINDOW_ZERO_VIEWPORT": "1"})
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        self.assertIn("[WARN] $MMDM_WINDOW_ZERO_VIEWPORT=1 已注入", blob, blob)
        step, nav = self.assert_view_navigation_invariant(
            proc, 0, ok=False, status="refused", words=("真控件像素", "0x0"),
            cameras_matched=False)
        self.assertEqual(step["command"], "open_model", step["raw"])

    def test_zoom_at_zero_or_a_bad_op_is_refused_at_parse_time(self):
        for op, word in (("zoom:0", "空操作"), ("orbit", "orbit"), ("pan:1", "pan"),
                         ("view-mouse:press:nope", "left"), ("view-mouse:wheel:0", "非零")):
            proc = run_gui("--window-probe", "--window-op", op)
            blob = text_of(proc)
            self.assertEqual(proc.returncode, 2, "%s 在解析期没有被拒绝：\n%s" % (op, blob))
            self.assertIn(word, blob, blob)

    def test_a_drag_without_a_press_is_refused_by_name(self):
        """没有按下就拖 ⇒ **点名叫停**（先拒的是**控件**那一层：它才知道"现在有没有一次拖拽"；
        AppSession 那一层 / 的那一句是**第二道**守卫 —— 谁直接驱动命令面也会被点名叫停）。"""
        proc = run_probe(*(FIXTURE + ["view-mouse:move:400,300"]))
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        self.assertIn("不在一次拖拽里", blob, blob)
        self.assertIn("drag:middle", blob, blob)
        nav = navs(proc)[2]
        self.assertIsNotNone(nav, blob)
        self.assertEqual(nav["assembly"], navs(proc)[1]["assembly"],
                         "被拒绝的一次 move 却把相机改了：%s" % nav["raw"])

    def test_the_help_names_the_new_ops(self):
        proc = run_gui("--help")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        for word in ("orbit:<dx>,<dy>", "pan:<dx>,<dy>", "zoom:<格数>", "align-camera", "pixel-of",
                     "view-mouse:press"):
            self.assertIn(word, blob, blob)


class ContractTest(ProbeCase):
    def test_the_key_widget_contract_is_untouched(self):
        """票 13 的键位契约（13 条）本票**一条都没加** —— 导航不新建控件（都在视口那个控件身上）。"""
        proc = run_gui("--smoke-test")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        self.assertIn("key widgets=13/13", blob)
        self.assertIn("menus=File,Edit,View,Help", blob)

    def test_the_action_list_grew_by_exactly_one(self):
        """动作清单**只增**：+「对齐会话相机」（View 菜单）—— 旧 15 项一个字没动。"""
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
        """菜单那一项与 --window-op align-camera 走**同一条**命令（同一个结论形状）。"""
        proc = run_probe(*(FIXTURE + ["orbit:40,-20", "trigger:mmdm_action_view_align_camera"]))
        self.assertEqual(proc.returncode, 0, text_of(proc))
        step, nav = self.assert_view_navigation_invariant(proc, 3, gesture="align", active=False)
        self.assertEqual(step["command"], "align_camera", step["raw"])
        self.assertEqual(nav["assembly"], navs(proc)[1]["assembly"], nav["raw"])

    def test_the_docs_and_the_walkthrough_notes_name_the_navigation(self):
        path = os.path.join(ROOT, "docs", "build", "qt-gui.md")
        with open(path, encoding="utf-8") as handle:
            docs = handle.read()
        self.assertIn("票 10", docs, path)
        for word in ("编辑器相机", "中键", "Shift", "滚轮", "对齐会话相机", "[NAV]"):
            self.assertIn(word, docs, "%s 里没有 '%s'（票 10 的键位表要写在文档里）" % (path, word))
        with open(os.path.join(ROOT, "CONTEXT.md"), encoding="utf-8") as handle:
            context = handle.read()
        self.assertIn("编辑器相机", context)
        with open(os.path.join(ROOT, "tools", "portable_common.py"), encoding="utf-8") as handle:
            notes = handle.read()
        self.assertIn("mmdm_action_view_align_camera", notes,
                      "便携包那一节的人话没跟上（清单里多了一项 ⇒ 打包会红）")


class RealWindowTest(ProbeCase):
    """★ 真窗口（QT_QPA_PLATFORM=windows）：真鼠标事件走通（中键 / Shift+中键 / 滚轮）+ 一张给眼睛的 PNG ★

    事件是**真的** QMouseEvent / QWheelEvent，走 Qt 自己的投递链到控件（delivery_failures 必须是 0）。
    PNG **不是判据**（不比对像素、不存基线）—— 这里只钉"接口成立"（rc / 产物在 / PNG 魔数与 IHDR 宽高）。
    """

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
        """三个手势在真窗口里都走通（Qt 投递零失败），而且真上传账本是真的（ledger=real）。"""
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
        """★ 那张 PNG 只给眼睛 ★（不比对像素、不进 tools\test.bat 的判定）；钉的是接口与产物一致。"""
        fields = shot_line_of(self.proc)
        self.assertIsNotNone(fields, "没有 [OK] gui screenshot: … 那一行：\n%s" % self.blob)
        self.assertIn("[SHOT] --window-shot", self.blob, self.blob)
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
