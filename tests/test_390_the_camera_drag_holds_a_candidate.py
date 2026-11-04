#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 这条手势与它那两条键在界面层（window_key / gizmo_mouse / camera_gizmo 都只有链了界面层的那个
#   程序才有），所以本模块起一次窗口进程（一次脚本走完整串），预算在 tests/window_ledger.py 里。
"""g 与 r 抓场景相机：拖动只持候选，松手什么都不写，Esc 丢掉，回车才落一条键。

一次窗口进程（一次脚本）走完整串：装一份镜头轨、把编辑器相机转开（不然视口正看着那台相机自己时它不画也不可点）、
选中相机那一行，然后

一、g + 指针移动：这一帧的取景被持成候选 —— 相机图形那一条读数（camera_gizmo）说相机来源换成了候选、注视点
   与它落在的那个像素都跟着动了，而图形仍然画着（它就是拿这条读数画的）。
二、松手：什么都不写 —— 撤销栈不动、行模型里镜头那一行的 key_frames 不动，候选还在手里。
三、Esc：候选丢掉，读数回到镜头轨给出的那一份（来源、注视点、像素都回到按下之前那一格），撤销栈仍不动。
四、g + 移动 + 回车：四条 key_frames 变成五条（第 20 帧多一条），撤销栈涨一格，候选没了而取景停在候选摆到的
   那一处 —— 因为现在这一帧的键说的就是它；一条撤销之后那一条键消失、取景回到它之前的插值。

期望值来自资产与规范：镜头轨那三帧来自 camera-only.vmd 自己的字节（tests/fixture_bytes.py 读出来）；"拖动持候选、
松手不写、Esc 丢掉、回车一条键一条撤销"是票面与 ADR 0044 说的。判据里没有一条读 src/ 下的文本，不取时间，
不看这台机器当时多忙；它也不判任何像素（视锥画在哪个像素是 test_388 的射程，这里判的是"画它的那一份几何
跟着候选走"）。

判不了：附着时画面跟着候选走（那时的画面相机就是场景相机自己，见另一张票）；这一帧的键与它的插值曲线的字节
（那是 test_389 的射程）。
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
from test_13_gui_shell import gui_environment, text_of  # noqa: E402

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t390-camera-drag")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
CAMERA = os.path.join(FIXTURES, "camera-only.vmd")

#: 这一臂落键的那一帧：夹具自己的三个键在 0 / 15 / 30，所以 20 上本来没有键。
KEYED = 20
#: 指针的两次落点：G 的起点就是指针停的那一处（窗口刚起来时是左上角那一格），第一次拖到（320,260），
#: 第二次从那一点拖到（380,300）—— 两次都真的挪了指针，候选才不是空的。
FIRST_DRAG = (320.0, 260.0)
SECOND_DRAG = (380.0, 300.0)

MARK = "[[T390]] "

SCRIPT = r'''
import json
import mmdm


def say(tag, payload):
    print("[[T390]] " + json.dumps({"tag": tag, "cells": payload}, ensure_ascii=False, sort_keys=True), flush=True)


def named(the_operator, **params):
    try:
        answer = mmdm.invoke_operator(the_operator, **params)
    except BaseException as exc:
        return {"__refused__": type(exc).__name__ + ": " + str(exc)}
    data = answer.get("data")
    return data if isinstance(data, dict) else {"__refused__": "the answer carried no data block"}


def cells(tag):
    gizmo = named("camera_gizmo")
    state = named("state")
    rows = named("row_model").get("rows") or []
    camera = None
    for row in rows:
        if str(row.get("identity")) == "camera:0":
            camera = row
    say(tag, {"source": gizmo.get("camera"), "drawn": gizmo.get("drawn"), "selected": gizmo.get("selected"),
              "px": gizmo.get("pixel_x"), "py": gizmo.get("pixel_y"),
              "look_at": [gizmo.get("look_at_x"), gizmo.get("look_at_y"), gizmo.get("look_at_z")],
              "eye": [gizmo.get("eye_x"), gizmo.get("eye_y"), gizmo.get("eye_z")],
              "undo_depth": state.get("undo_depth"), "undo_cursor": state.get("undo_cursor"),
              "selected_camera": state.get("selected_camera"),
              "camera_keys": (camera or {}).get("key_frames"), "refused": gizmo.get("__refused__"),
              "state_refused": state.get("__refused__")})


named("open_camera", path=@CAMERA@)
named("set_frame", frame=@KEYED@)
#   编辑器相机转开一点：视口那一台不是场景相机自己时它才画、也才点得中（ADR 0044）。
named("move_view", gesture="orbit", dx="120", dy="40")
#   叠加层那个开关管着相机图形：不开它，图形不画、注视点也点不中。
named("render_display", overlay="on")
named("select_row", row="camera:0")
cells("start")

named("window_key", key="g")
named("gizmo_mouse", phase="move", x=@X1@, y=@Y1@)
cells("held")
named("gizmo_mouse", phase="release", x=@X1@, y=@Y1@)
cells("released")
named("window_key", key="escape")
cells("cancelled")

named("window_key", key="g")
named("gizmo_mouse", phase="move", x=@X2@, y=@Y2@)
named("window_key", key="return")
cells("keyed")
named("undo")
cells("undone")
'''


def the_fixture_frames():
    with open(CAMERA, "rb") as handle:
        return [int(record["frame"]) for record in fb.vmd(handle.read())["camera_records"]]


_LAUNCH = []


def run_the_window():
    """一次窗口进程：同一份脚本，读它自己印的那几行。"""
    if _LAUNCH:
        return _LAUNCH[0]
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    if not os.path.isdir(TMP):
        os.makedirs(TMP)
    script = os.path.join(TMP, "t390-script.py")
    with open(script, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(SCRIPT.replace("@CAMERA@", repr(CAMERA))
                           .replace("@KEYED@", str(KEYED))
                           .replace("@X1@", repr(FIRST_DRAG[0])).replace("@Y1@", repr(FIRST_DRAG[1]))
                           .replace("@X2@", repr(SECOND_DRAG[0])).replace("@Y2@", repr(SECOND_DRAG[1])))
    proc = subprocess.run([environment.exe, "python", "--script", script], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env=env, cwd=ROOT)
    blob = text_of(proc)
    read = {}
    for line in blob.splitlines():
        if not line.startswith(MARK):
            continue
        said = json.loads(line[len(MARK):])
        read[said["tag"]] = said["cells"]
    _LAUNCH.append({"proc": proc, "blob": blob, "read": read})
    return _LAUNCH[0]


def fold(text, limit=900):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def number(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def framing_problems(reading):
    """这一格读数说得成一句话吗：来源、注视点、像素都在，图形画着。空 = 是。"""
    problems = []
    if not isinstance(reading, dict):
        return ["the window printed no cells for this step at all: %r" % (reading,)]
    for name in ("source", "px", "py", "look_at", "eye"):
        if reading.get(name) in (None, ""):
            problems.append("the step carries no %s: %r" % (name, reading))
    if reading.get("drawn") is not True:
        problems.append("the scene camera's gizmo is not drawn at this step (%r): nothing was judged about where"
                        " the frustum is" % (reading.get("drawn"),))
    if reading.get("selected") is not True:
        problems.append("the scene camera is not the selection at this step (%r)" % (reading.get("selected"),))
    if reading.get("selected_camera") is not True:
        problems.append("the state reading does not say the camera is selected (%r)"
                        % (reading.get("selected_camera"),))
    return problems


def followed_problems(start, held):
    """这一下真的持了候选，而图形跟着它走：空 = 都对。"""
    problems = framing_problems(held)
    if problems:
        return problems
    if held.get("source") == start.get("source"):
        problems.append("the camera source of the dragged framing is still %r: this drag holds no candidate"
                        % (held.get("source"),))
    moved_pixel = (number(held["px"]) - number(start["px"]), number(held["py"]) - number(start["py"]))
    if moved_pixel == (0.0, 0.0):
        problems.append("the gaze dot did not move a pixel while the pointer moved to %r: the frustum did not"
                        " follow the candidate" % (FIRST_DRAG,))
    moved_look_at = [number(held["look_at"][axis]) - number(start["look_at"][axis]) for axis in range(0, 3)]
    if moved_look_at == [0.0, 0.0, 0.0]:
        problems.append("the framing at this frame is still the one the key gives: the candidate moved nothing")
    return problems


def wrote_nothing_problems(before, after):
    """松手（或 Esc）不写任何东西：空 = 一个字节都不写。"""
    problems = []
    if after.get("undo_depth") != before.get("undo_depth"):
        problems.append("the undo stack moved from depth %r to %r without a Return"
                        % (before.get("undo_depth"), after.get("undo_depth")))
    if after.get("undo_cursor") != before.get("undo_cursor"):
        problems.append("the undo stack moved from cursor %r to %r without a Return"
                        % (before.get("undo_cursor"), after.get("undo_cursor")))
    if after.get("camera_keys") != before.get("camera_keys"):
        problems.append("the camera row's key frames moved from %r to %r without a Return"
                        % (before.get("camera_keys"), after.get("camera_keys")))
    return problems


def came_back_problems(start, undone):
    """一条撤销之后又站回写之前那一格：撤销栈的游标回到原处、键帧表回到原样。空 = 是。"""
    problems = []
    if undone.get("undo_cursor") != start.get("undo_cursor"):
        problems.append("one undo left the undo stack's cursor at %r and the write started from %r"
                        % (undone.get("undo_cursor"), start.get("undo_cursor")))
    if undone.get("camera_keys") != start.get("camera_keys"):
        problems.append("one undo left the camera row's key frames at %r and the write started from %r"
                        % (undone.get("camera_keys"), start.get("camera_keys")))
    return problems


def same_framing_problems(left, right, what):
    """两处说的是同一份取景：来源、注视点、注视点那个像素。空 = 是。"""
    problems = framing_problems(right)
    if problems:
        return problems
    if left.get("source") != right.get("source"):
        problems.append("%s: the camera source is %r against %r" % (what, right.get("source"), left.get("source")))
    if [number(value) for value in right.get("look_at") or ()] != [number(value) for value in left.get("look_at") or ()]:
        problems.append("%s: the look-at is %r against %r" % (what, right.get("look_at"), left.get("look_at")))
    for axis in ("px", "py"):
        if number(right.get(axis)) != number(left.get(axis)):
            problems.append("%s: the gaze dot's %s is %r against %r" % (what, axis, right.get(axis), left.get(axis)))
    return problems


def one_more_key_problems(before_frames, after_frames, depth_before, depth_after):
    """回车写下的正是一条键：帧表多出这一帧、撤销栈涨一格。空 = 是。"""
    problems = []
    wanted = sorted(list(before_frames or []) + [KEYED])
    if list(after_frames or []) != wanted:
        problems.append("the camera row's key frames are %r after the Return and this frame's key makes them %r"
                        % (after_frames, wanted))
    if not isinstance(depth_before, int) or not isinstance(depth_after, int) or depth_after != depth_before + 1:
        problems.append("one Return moved the undo stack from depth %r to %r" % (depth_before, depth_after))
    return problems


class TheCameraDragHoldsACandidateTest(unittest.TestCase):
    """g 抓相机：候选、松手不写、Esc 丢掉、回车一条键、一条撤销。"""

    @classmethod
    def setUpClass(cls):
        cls.launch = run_the_window()
        cls.read = cls.launch["read"]

    def cells(self, tag):
        if tag not in self.read:
            raise AssertionError("this run printed no cells for the step %r (it printed %r):\n%s"
                                 % (tag, sorted(self.read), fold(self.launch["blob"], 3000)))
        return self.read[tag]

    def test_A_the_whole_run_is_green(self):
        self.assertEqual(self.launch["proc"].returncode, 0,
                         "the window program did not finish green:\n%s" % fold(self.launch["blob"], 3000))
        self.assertNotIn("[FAIL]", self.launch["blob"],
                         "the window judged itself red:\n%s" % fold(self.launch["blob"], 3000))
        for tag in ("start", "held", "released", "cancelled", "keyed", "undone"):
            self.cells(tag)
        print("[t390] the fixture's own camera key frames: %r" % (the_fixture_frames(),))
        print("[t390] the camera row's key frames at every step: %r"
              % dict((tag, self.cells(tag).get("camera_keys")) for tag in sorted(self.read)))

    def test_B_the_grab_holds_a_candidate_and_the_frustum_follows_it(self):
        start, held = self.cells("start"), self.cells("held")
        print("[t390] from %r to %r" % ((start.get("source"), start.get("look_at"), start.get("px"), start.get("py")),
                                        (held.get("source"), held.get("look_at"), held.get("px"), held.get("py"))))
        self.assertEqual(framing_problems(start), [],
                         "the reading before the grab:\n" + "\n".join(framing_problems(start)))
        self.assertEqual(start.get("camera_keys"), the_fixture_frames(),
                         "the camera row does not carry the fixture track's frames before the grab: %r"
                         % (start.get("camera_keys"),))
        problems = followed_problems(start, held)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_C_the_release_writes_nothing(self):
        start, released = self.cells("start"), self.cells("released")
        held = self.cells("held")
        problems = wrote_nothing_problems(start, released)
        print("[t390] the release: depth %r -> %r, key frames %r -> %r, source %r"
              % (start.get("undo_depth"), released.get("undo_depth"), start.get("camera_keys"),
                 released.get("camera_keys"), released.get("source")))
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(released.get("source"), held.get("source"),
                         "the candidate left the camera when the pointer was released (%r -> %r): the release ends"
                         " the drag, the Return is what writes"
                         % (held.get("source"), released.get("source")))
        self.assertEqual(released.get("look_at"), held.get("look_at"),
                         "the framing moved back to the key on the release (%r -> %r)"
                         % (held.get("look_at"), released.get("look_at")))

    def test_D_the_escape_drops_the_candidate(self):
        start, cancelled = self.cells("start"), self.cells("cancelled")
        problems = wrote_nothing_problems(start, cancelled)
        problems += same_framing_problems(start, cancelled, "after the Esc")
        print("[t390] after the Esc: %r" % (cancelled,))
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertNotEqual(self.cells("held").get("look_at"), cancelled.get("look_at"),
                            "the framing the Esc left is the one the candidate had, so this arm judged nothing:"
                            " %r" % (cancelled.get("look_at"),))

    def test_E_the_return_writes_exactly_one_key(self):
        start, keyed = self.cells("start"), self.cells("keyed")
        held = self.cells("held")
        problems = one_more_key_problems(start.get("camera_keys"), keyed.get("camera_keys"),
                                         start.get("undo_depth"), keyed.get("undo_depth"))
        print("[t390] after the Return: key frames %r -> %r, depth %r -> %r, look-at %r -> %r"
              % (start.get("camera_keys"), keyed.get("camera_keys"), start.get("undo_depth"),
                 keyed.get("undo_depth"), start.get("look_at"), keyed.get("look_at")))
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertNotEqual(keyed.get("source"), held.get("source"),
                            "after the Return the camera source is still the candidate's (%r): the write did not"
                            " take the candidate over" % (keyed.get("source"),))
        self.assertNotEqual(keyed.get("look_at"), start.get("look_at"),
                            "the frame's framing after the Return is the one the key already gave (%r): the key"
                            " does not say what the candidate said" % (keyed.get("look_at"),))

    def test_F_one_undo_takes_that_key_away_again(self):
        start, keyed, undone = self.cells("start"), self.cells("keyed"), self.cells("undone")
        problems = came_back_problems(start, undone)
        problems += same_framing_problems(start, undone, "after one undo")
        print("[t390] after one undo: key frames %r -> %r, depth %r -> %r, look-at %r"
              % (keyed.get("camera_keys"), undone.get("camera_keys"), keyed.get("undo_depth"),
                 undone.get("undo_depth"), undone.get("look_at")))
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertNotEqual(keyed.get("camera_keys"), undone.get("camera_keys"),
                            "the key the Return wrote is still in the camera row after one undo: %r"
                            % (undone.get("camera_keys"),))

    def test_G_the_same_judgement_turns_red_on_forged_cells(self):
        start, held = self.cells("start"), self.cells("held")
        released, keyed = self.cells("released"), self.cells("keyed")
        self.assertEqual(followed_problems(start, held), [], "the control reading about the grab is already red")
        self.assertNotEqual(followed_problems(start, start), [],
                            "the framing before the grab was accepted as the candidate the drag holds: a drag that"
                            " moved nothing would pass this judgement")
        self.assertEqual(wrote_nothing_problems(start, released), [],
                         "the control reading about the release is already red")
        self.assertNotEqual(wrote_nothing_problems(start, keyed), [],
                            "a step that wrote a key was accepted as a step that wrote nothing (%r against %r)"
                            % (start.get("camera_keys"), keyed.get("camera_keys")))
        self.assertNotEqual(same_framing_problems(start, held, "the candidate against the key"), [],
                            "the framing the candidate holds was accepted as the one the key gives")
        self.assertNotEqual(one_more_key_problems(start.get("camera_keys"), start.get("camera_keys"),
                                                  start.get("undo_depth"), start.get("undo_depth")), [],
                            "a Return that wrote no key at all was accepted as one key and one undo entry")
        twice = dict(keyed)
        twice["camera_keys"] = start.get("camera_keys")
        self.assertNotEqual(one_more_key_problems(start.get("camera_keys"), twice.get("camera_keys"),
                                                  start.get("undo_depth"), twice.get("undo_depth")), [],
                            "the frames the Return produced were fed back in as if the Return had produced"
                            " nothing")
        print("[t390] five forged readings each went red on the same judgement")


if __name__ == "__main__":
    unittest.main()
