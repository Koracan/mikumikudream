#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""视角附着不改导出面：同一次跑里，渲染帧与无头读数报的是同一台相机，附着前后逐位相同。

一台没有界面层的宿主（mmdm.exe --session start，不链 Qt）上一次跑完整串：装一份模型、装镜头轨、
擦到第 0 帧，然后在三个时刻各读一对：

* 默认：视口就是场景相机（编辑器相机没被拨过）—— render_frame 答案里那一行 INFO 报的相机矩阵摘要，
  与 appearance（手里那一批字节，也就是无头视口装出来的那一份）报的那一格；
* 编辑器相机转过之后：这一对换成了编辑器相机那一台（摘要与来源都换），于是"这一对会跟着视口相机走"
  不是一句空话；
* 附着之后：这一对回到镜头轨那一台，与默认那一对逐位相同（同一份场景相机、同一批字节）。

期望值来自资产与规范：镜头轨来自 camera-only.vmd 的字节，那个帧是它自己的一个键；摘要不做逐条比较，
判的是"两条读数说的是不是同一台"与"附着前后是不是同一台"，这四格都由产品自己报。反证从外面伪造：
把一对里的一格换成另一格、把一个十六进制位改掉、把附着前后的两格换成不同帧的读数。

判不了：窗口里那一批字节（票 01 的射程）；镜头键的字节（票 03 的射程）。
"""
import json
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import hashing  # noqa: E402
from test_153_the_session_frame_and_its_device import camera_of, fold, the_entry  # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t395-attach-export-face")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
CAMERA = os.path.join(FIXTURES, "camera-only.vmd")
FRAME = 0

SOURCE = re.compile(r"viewport\(session\): camera source=(?P<source>\S+) from_track=(?P<track>true|false)")
HEX64 = re.compile(r"^[0-9a-f]{64}$")


def a_picture(name):
    return os.path.join(TMP, name)


def source_of(answer):
    for line in str(answer.get("text") or "").splitlines():
        found = SOURCE.search(line)
        if found is not None:
            return found.group("source")
    return ""


def one_reading(port, label):
    """这一时刻的那一对：渲染帧报的相机摘要，与手里那一批字节的相机摘要。"""
    path = a_picture(label + ".png")
    picture = the_entry(port, "render_frame", {"output": path, "device": "cpu"})
    held = the_entry(port, "appearance", {})
    return {"label": label, "exit_code": picture.get("exit_code"), "path": path,
            "render_camera": camera_of(picture), "source": source_of(picture),
            "appearance_camera": (held.get("data") or {}).get("upload_camera_matrix_sha256") or "",
            "appearance_exit": held.get("exit_code"), "text": str(picture.get("text") or "")}


def pair_problems(reading):
    """渲染帧与无头读数说的是同一台相机，逐位相同。"""
    problems = []
    if reading.get("exit_code") != 0:
        return ["%s: render_frame was refused: %s" % (reading.get("label"), fold(reading.get("text")))]
    if reading.get("appearance_exit") != 0:
        problems.append("%s: appearance was refused, so there is no headless reading to compare"
                        % (reading.get("label"),))
    render_camera = reading.get("render_camera") or ""
    appearance_camera = reading.get("appearance_camera") or ""
    if not HEX64.match(render_camera):
        problems.append("%s: the rendered frame names no camera (%r)" % (reading.get("label"), render_camera))
    if not HEX64.match(appearance_camera):
        problems.append("%s: the headless reading names no camera (%r)" % (reading.get("label"),
                                                                          appearance_camera))
    if render_camera != appearance_camera:
        problems.append("%s: the rendered frame names %r and the headless reading names %r - the picture and"
                        " the reading are not one camera" % (reading.get("label"), render_camera,
                                                             appearance_camera))
    return problems


def follows_the_viewport_problems(before, away):
    """编辑器相机转过之后，这一对跟着换人（否则"这一对读的是视口相机"没有判到）。"""
    problems = []
    if away.get("source") != "editor-camera":
        problems.append("the navigation did not put the viewport camera on the editor camera (source=%r):"
                        " the arm below would judge nothing" % (away.get("source"),))
    if away.get("render_camera") == before.get("render_camera"):
        problems.append("the navigation left the rendered frame on the same camera")
    return problems


def export_face_problems(default, attached, attached_state):
    """附着把视口带回场景相机，却没改渲染帧那一台：与默认那一对逐位相同，来源是镜头轨。"""
    problems = []
    if attached.get("source") == "editor-camera" or not attached.get("source"):
        problems.append("the viewport still looks through the editor camera after attaching (source=%r)"
                        % (attached.get("source"),))
    if default.get("source") != attached.get("source"):
        problems.append("attaching changed the camera the rendered frame is drawn with (%r -> %r)"
                        % (default.get("source"), attached.get("source")))
    if default.get("render_camera") != attached.get("render_camera"):
        problems.append("attaching changed the rendered frame's camera (%r -> %r)"
                        % (default.get("render_camera"), attached.get("render_camera")))
    if attached_state.get("view_attached") is not True:
        problems.append("the session cell does not say the view is attached after the row ran (%r)"
                        % (attached_state.get("view_attached"),))
    return problems


class TheAttachedViewLeavesTheExportFaceAloneTest(unittest.TestCase):
    """一台没有窗口的宿主上，一次跑：渲染帧与无头读数在附着前后都说同一台相机。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.port = PortOnAHostWithNoWindow(label="t395-export-face")
        if cls.port.port is None:
            raise AssertionError("the background host opened no control port at all")
        loaded = the_entry(cls.port, "add_model", {"path": MODEL})
        if loaded.get("exit_code") != 0:
            raise AssertionError("the model never got loaded: %s" % fold(loaded.get("text")))
        track = the_entry(cls.port, "open_camera", {"path": CAMERA})
        if track.get("exit_code") != 0:
            raise AssertionError("the camera track never got loaded: %s" % fold(track.get("text")))
        the_entry(cls.port, "set_frame", {"frame": FRAME})
        cls.default = one_reading(cls.port, "default")
        the_entry(cls.port, "move_view", {"gesture": "orbit", "dx": "120", "dy": "40"})
        cls.away = one_reading(cls.port, "away")
        attached = the_entry(cls.port, "attach_view", {})
        cls.attached_state = attached.get("data") or {}
        cls.attached = one_reading(cls.port, "attached")

    @classmethod
    def tearDownClass(cls):
        port = getattr(cls, "port", None)
        if port is not None:
            port.close()

    def test_the_rendered_frame_and_the_headless_reading_name_one_camera(self):
        problems = pair_problems(self.default) + pair_problems(self.attached)
        print("[T395-pair] default render=%s appearance=%s source=%s"
              % (self.default.get("render_camera"), self.default.get("appearance_camera"),
                 self.default.get("source")))
        print("[T395-pair] attached render=%s appearance=%s source=%s"
              % (self.attached.get("render_camera"), self.attached.get("appearance_camera"),
                 self.attached.get("source")))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_pair_follows_the_viewport_camera(self):
        problems = follows_the_viewport_problems(self.default, self.away) + pair_problems(self.away)
        print("[T395-moved] render=%s appearance=%s source=%s"
              % (self.away.get("render_camera"), self.away.get("appearance_camera"), self.away.get("source")))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_attaching_does_not_change_the_camera_the_export_face_uses(self):
        problems = export_face_problems(self.default, self.attached, self.attached_state)
        print("[T395-export] default %s / attached %s (cell attached=%r)"
              % (self.default.get("render_camera"), self.attached.get("render_camera"),
                 self.attached_state.get("view_attached")))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_two_pictures_are_the_same_bytes(self):
        problems = []
        for reading in (self.default, self.attached):
            if not os.path.isfile(reading["path"]):
                problems.append("%s: render_frame wrote no picture at all" % reading["label"])
        if not problems:
            with open(self.default["path"], "rb") as handle:
                default_bytes = handle.read()
            with open(self.attached["path"], "rb") as handle:
                attached_bytes = handle.read()
            if hashing.sha256_bytes(default_bytes) != hashing.sha256_bytes(attached_bytes):
                problems.append("attaching changed the rendered picture (the same scene camera must draw the"
                                " same frame)")
        print("[T395-bytes] %s"
              % ", ".join("%s=%s" % (reading["label"], os.path.basename(reading["path"]))
                          for reading in (self.default, self.attached)))
        self.assertEqual(problems, [], "\n".join(problems))


class TheCriterionCanGoRedTest(unittest.TestCase):
    """把从外面改坏的读数喂进同一对判定函数。"""

    def reading(self, render_camera="a" * 64, appearance_camera="a" * 64, source="camera(track.vmd)",
                label="arm", exit_code=0):
        return {"label": label, "exit_code": exit_code, "path": "", "render_camera": render_camera,
                "source": source, "appearance_camera": appearance_camera, "appearance_exit": 0, "text": ""}

    def test_two_cameras_are_red(self):
        self.assertNotEqual(pair_problems(self.reading(render_camera="a" * 64, appearance_camera="b" * 64)), [],
                            "two different cameras were accepted as one")

    def test_one_flipped_hex_digit_is_red(self):
        mine = "0" + "a" * 63
        theirs = "1" + "a" * 63
        self.assertNotEqual(pair_problems(self.reading(render_camera=mine, appearance_camera=theirs)), [],
                            "a single differing hex digit was accepted as bit-for-bit identical")

    def test_an_empty_reading_is_red(self):
        self.assertNotEqual(pair_problems(self.reading(render_camera="", appearance_camera="")), [],
                            "two empty readings were accepted as a camera")

    def test_a_pair_that_does_not_follow_the_viewport_is_red(self):
        before = self.reading()
        away = self.reading(source="editor-camera")
        self.assertNotEqual(follows_the_viewport_problems(before, away), [],
                            "a navigation that stayed on the same camera was accepted as moving it")

    def test_attaching_that_moves_the_export_camera_is_red(self):
        default = self.reading(render_camera="a" * 64, appearance_camera="a" * 64)
        attached = self.reading(render_camera="c" * 64, appearance_camera="c" * 64)
        self.assertNotEqual(export_face_problems(default, attached, {"view_attached": True}), [],
                            "attaching that moved the rendered camera was accepted")
        self.assertNotEqual(export_face_problems(default, default, {"view_attached": False}), [],
                            "a session cell that says nothing was accepted as attached")


if __name__ == "__main__":
    unittest.main(verbosity=2)
