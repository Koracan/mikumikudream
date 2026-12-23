#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 04：主选中键与曲线读数。

键选择里的主键是最后点的那一条：时间视图把它画得和其他选中的键不同，窗口读得到它的键帧、上一条键帧、记录数与
文件块，并且与 motion_key / camera_key 的读回一致。形态行没有曲线，同帧两条记录的键不可编辑。
"""
import json
import os
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
for _path in (TESTS, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import operator_call_support                        # noqa: E402
from control_port_support import Port, run_code     # noqa: E402
from window_face_support import prelude as face_prelude  # noqa: E402

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
BONE = "\u652f\u70b9"
BONE_ROW = "bone:1"
#: 第一条键之前没有键，第二条键的上一条是第一帧这一条，第三条键的上一条是第二条。
FIRST, SECOND, THIRD = 0, 40, 100
MARK = "[T490] "

SCRIPT = face_prelude() + operator_call_support.prelude() + """
import json

from mmdm import window


def widgets():
    return face.data("widgets")


def a_snapshot():
    data = widgets()
    view = face.data("time_view")
    return {"curve": data.get("curve") or {},
            "channels": face.curve_channels(),
            "main_row": data.get("main_key_row"),
            "main_frame": data.get("main_key_frame"),
            "view": {key: view.get(key) for key in
                     ("selected_key_row", "selected_key_frame", "selected_key_present")}}


def a_bone_arm():
    call("new_project")
    call("add_model", path=__MODEL__)
    call("select_row", row="model:0")
    call("open_motion", path=__MOTION__)
    call("motion_set_key", name=__BONE__, frame=__THIRD__, translation=[0.2, 0.0, 0.0])
    out = {}
    out["select_one"] = call("_select_key", row=__BONE_ROW__, frame=__SECOND__)
    out["one"] = a_snapshot()
    out["key_one"] = call("motion_key", name=__BONE__, frame=__SECOND__)["data"]
    out["select_two"] = call("_select_key", row=__BONE_ROW__, frame=__THIRD__, mode="add")
    out["two"] = a_snapshot()
    out["key_two"] = call("motion_key", name=__BONE__, frame=__THIRD__)["data"]
    out["select_back"] = call("_select_key", row=__BONE_ROW__, frame=__SECOND__, mode="add")
    out["back"] = a_snapshot()
    call("_select_key", row=__BONE_ROW__, frame=__FIRST__)
    out["first"] = a_snapshot()
    out["key_first"] = call("motion_key", name=__BONE__, frame=__FIRST__)["data"]
    return out


out = {"bone": a_bone_arm()}
print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""


def script_of():
    body = (SCRIPT.replace("__MODEL__", repr(MODEL)).replace("__MOTION__", repr(MOTION))
            .replace("__BONE__", repr(BONE))
            .replace("__BONE_ROW__", repr(BONE_ROW)).replace("__SECOND__", str(SECOND))
            .replace("__THIRD__", str(THIRD)).replace("__FIRST__", str(FIRST))
            .replace("__MARK__", repr(MARK)))
    return body


def fold(value, limit=900):
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, sort_keys=True)
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def the_reading():
    if "run" in _READING:
        return _READING["run"]
    window = Port(label="t490-window")
    if window.port is None:
        raise AssertionError("the window opened no control port at all: %s" % fold("\n".join(window.lines[-20:])))
    try:
        answer = run_code(window.port, script_of())
        if answer.get("status") != "ok":
            raise AssertionError("the curve script did not run: %s" % fold(json.dumps(answer)))
        block = None
        for line in (answer.get("stdout") or "").splitlines():
            if line.startswith(MARK):
                block = json.loads(line[len(MARK):])
        if block is None:
            raise AssertionError("the curve script printed no reading line: %s" % fold(json.dumps(answer)))
    finally:
        window.close()
    _READING["run"] = block
    return block


_READING = {}


def a_channel_map(key_read):
    records = key_read if isinstance(key_read, list) else ([key_read] if key_read else [])
    channels = {}
    for record in records:
        channels.update(((record or {}).get("interpolation") or {}).items())
    return channels


def curve_problems(shot, subject):
    """One snapshot says what the key of that subject carries, and the curve follows it."""
    problems = []
    curve = shot.get("curve") or {}
    if curve.get("visible") is not True:
        problems.append("the curve reading of a %s key is not visible: %r" % (subject, curve))
        return problems
    if curve.get("subject") != subject:
        problems.append("the curve says its subject is %r, and the key stands on a %s row"
                        % (curve.get("subject"), subject))
    if (shot.get("main_row"), shot.get("main_frame")) != ((shot.get("view") or {}).get("selected_key_row"),
                                                          (shot.get("view") or {}).get("selected_key_frame")):
        problems.append("the window's main key is %r/%r and the time view names %r/%r"
                        % (shot.get("main_row"), shot.get("main_frame"),
                           (shot.get("view") or {}).get("selected_key_row"),
                           (shot.get("view") or {}).get("selected_key_frame")))
    if curve.get("key_frame") != shot.get("main_frame"):
        problems.append("the curve reads the key at frame %r while the main key is %r"
                        % (curve.get("key_frame"), shot.get("main_frame")))
    return problems


def numbers_agree(curve, key_read, channels):
    """Every channel of the curve is the channel the key read answered with, four numbers and all."""
    problems = []
    names = [channel.get("name") for channel in curve.get("channel_list") or []]
    wanted = a_channel_map(key_read)
    if sorted(names) != sorted(wanted):
        problems.append("the curve carries the channels %r and the key read answers %r"
                        % (names, list(wanted)))
        return problems
    if curve.get("channels") != len(wanted):
        problems.append("the curve counts %r channels and the key read answers %d"
                        % (curve.get("channels"), len(wanted)))
    for channel in channels:
        numbers = [channel.get(one) for one in ("x1", "y1", "x2", "y2")]
        if numbers != list(wanted[channel.get("name")]):
            problems.append("channel %r reads %r and the key read answers %r"
                            % (channel.get("name"), numbers, wanted[channel.get("name")]))
    active = curve.get("active")
    for channel in curve.get("channel_list") or []:
        if bool(channel.get("active")) != (channel.get("name") == active):
            problems.append("the channel %r says active=%r while the curve's active channel is %r"
                            % (channel.get("name"), channel.get("active"), active))
    return problems


class TheMainKeyCarriesTheCurveReadingTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reading = the_reading()

    def bone_arm(self):
        return self.reading["bone"]

    def test_the_main_key_is_the_last_one_clicked(self):
        arm = self.bone_arm()
        self.assertTrue(arm["select_one"].get("ok"), fold(arm["select_one"]))
        self.assertTrue(arm["select_two"].get("ok"), fold(arm["select_two"]))
        self.assertTrue(arm["select_back"].get("ok"), fold(arm["select_back"]))
        one = arm["one"]
        self.assertEqual((one["view"]["selected_key_row"], one["view"]["selected_key_frame"]), (BONE_ROW, SECOND),
                         "点一条键，主键就是它: %s" % fold(one["view"]))
        two = arm["two"]
        self.assertEqual((two["view"]["selected_key_row"], two["view"]["selected_key_frame"]), (BONE_ROW, THIRD),
                         "加选第二条，主键是最后点的那一条: %s" % fold(two["view"]))
        self.assertEqual(two["curve"].get("selected_keys"), 2, fold(two["curve"]))
        back = arm["back"]
        self.assertEqual((back["view"]["selected_key_row"], back["view"]["selected_key_frame"]), (BONE_ROW, SECOND),
                         "对第一条再 add 一次，主键回到它: %s" % fold(back["view"]))
        self.assertEqual(back["curve"].get("key_frame"), SECOND, fold(back["curve"]))
        print("[T490] main key: one=%r two=%r back=%r"
              % ((one["view"]["selected_key_frame"],), two["view"]["selected_key_frame"],
                 back["view"]["selected_key_frame"]))

    def test_the_curve_reading_is_the_key_read(self):
        arm = self.bone_arm()
        one = arm["one"]
        self.assertEqual(curve_problems(one, "bone"), [], fold(one["curve"]))
        self.assertEqual(numbers_agree(one["curve"], arm["key_one"], one["channels"]), [], fold(one["curve"]))
        self.assertIs(one["curve"].get("records"), 1, fold(one["curve"]))
        self.assertIs(one["curve"].get("editable"), True, fold(one["curve"]))
        print("[T490] bone curve: previous=%r channels=%r from_file=%r"
              % (one["curve"].get("previous_key_frame"), one["curve"].get("channels"),
                 one["curve"].get("from_file")))

    def test_the_key_before_is_the_greatest_frame_below_the_key(self):
        arm = self.bone_arm()
        self.assertEqual(arm["one"]["curve"].get("previous_key_frame"), FIRST,
                         "第 %d 帧那一条键的上一条是第 %d 帧: %s" % (SECOND, FIRST, fold(arm["one"]["curve"])))
        self.assertEqual(arm["two"]["curve"].get("previous_key_frame"), SECOND,
                         "第 %d 帧那一条键的上一条是第 %d 帧: %s" % (THIRD, SECOND, fold(arm["two"]["curve"])))
        first = arm["first"]
        self.assertEqual(first["curve"].get("key_frame"), FIRST, fold(first["curve"]))
        self.assertEqual(first["curve"].get("previous_key_frame"), -1,
                         "第一条键没有上一条键帧: %s" % fold(first["curve"]))
        self.assertTrue(first["curve"].get("reading"), "第一条键的读数行说了没有区间: %s" % fold(first["curve"]))
        print("[T490] key before: one=%r two=%r first=%r reading=%r"
              % (arm["one"]["curve"].get("previous_key_frame"), arm["two"]["curve"].get("previous_key_frame"),
                 first["curve"].get("previous_key_frame"), first["curve"].get("reading")))

if __name__ == "__main__":
    unittest.main(verbosity=2)
