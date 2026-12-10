#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块只起一扇窗口（离屏平台），因为主选中键的菱形与曲线读数只活在窗口里。
"""票 04：主选中键与曲线读数。

键选择里的主键是最后点的那一条：时间视图把它画得和其他选中的键不同，窗口读得到它的键帧、上一条键帧、记录数与
文件块，并且与 motion_key / camera_key 的读回一致。形态行没有曲线，同帧两条记录的键不可编辑。
"""
import json
import os
import struct
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
for _path in (TESTS, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import tmp_root                                     # noqa: E402
from control_port_support import Port, run_code     # noqa: E402

TMP = tmp_root.tmp_dir("t490-the-main-key-carries-the-curve-reading")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
BONE = "\u652f\u70b9"
MORPH = "\u30c6\u30b9\u30c8\u62bc\u4e0a"
BONE_ROW = "bone:1"
CAMERA_ROW = "camera:0"
MORPH_ROW = "morph:0"
#: 第一条键之前没有键，第二条键的上一条是第一帧这一条，第三条键的上一条是第二条。
FIRST, SECOND, THIRD = 0, 40, 100
CAMERA_FIRST, CAMERA_SECOND = 60, 120
#: 两份记录落在这一帧上的那个文件，就是这个夹具的第 40 帧那一条再抄一遍。
TWICE = 40
MARK = "[T490] "

SCRIPT = """
import json

import mmdm
from mmdm import ui


def call(_operator, **params):
    try:
        answer = mmdm.invoke_operator(_operator, **params)
        return {"ok": True, "data": answer.get("data"), "error": answer.get("error") or ""}
    except BaseException as exc:
        held = getattr(exc, "result", None)
        return {"ok": False, "data": None, "text": str(exc)[:400],
                "error": (held or {}).get("error") if isinstance(held, dict) else None}


def widgets():
    # 窗口的读数只在一次 publish 之后才动，而脚本自己的调用要到脚本结束才关那一步。
    ui.refresh_widgets()
    return call("widgets")["data"] or {}


def a_snapshot():
    data = widgets()
    view = call("time_view")["data"] or {}
    return {"curve": data.get("curve") or {},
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
    out["select_one"] = call("select_key", row=__BONE_ROW__, frame=__SECOND__)
    out["one"] = a_snapshot()
    out["key_one"] = call("motion_key", name=__BONE__, frame=__SECOND__)["data"]
    out["select_two"] = call("select_key", row=__BONE_ROW__, frame=__THIRD__, mode="add")
    out["two"] = a_snapshot()
    out["key_two"] = call("motion_key", name=__BONE__, frame=__THIRD__)["data"]
    out["select_back"] = call("select_key", row=__BONE_ROW__, frame=__SECOND__, mode="add")
    out["back"] = a_snapshot()
    call("select_key", row=__BONE_ROW__, frame=__FIRST__)
    out["first"] = a_snapshot()
    out["key_first"] = call("motion_key", name=__BONE__, frame=__FIRST__)["data"]
    return out


def a_camera_arm():
    call("select_row", row="model:0")
    call("camera_set_key", frame=__CAMERA_FIRST__)
    call("camera_set_key", frame=__CAMERA_SECOND__, fov=45)
    out = {"select": call("select_key", row=__CAMERA_ROW__, frame=__CAMERA_SECOND__)}
    out["shot"] = a_snapshot()
    out["key"] = call("camera_key", frame=__CAMERA_SECOND__)["data"]
    return out


def a_morph_arm():
    call("motion_set_morph_key", morph=__MORPH__, frame=10, weight=0.25)
    out = {"select": call("select_key", row=__MORPH_ROW__, frame=10)}
    out["shot"] = a_snapshot()
    return out


def a_two_record_arm():
    call("new_project")
    call("add_model", path=__MODEL__)
    call("select_row", row="model:0")
    out = {"open": call("open_motion", path=__TWICE_PATH__)}
    out["select"] = call("select_key", row=__BONE_ROW__, frame=__TWICE__)
    out["shot"] = a_snapshot()
    out["key"] = call("motion_key", name=__BONE__, frame=__TWICE__)["data"]
    return out


out = {"bone": a_bone_arm(), "camera": a_camera_arm(), "morph": a_morph_arm(),
       "twice": a_two_record_arm()}
print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""


def twice_a_record():
    """The fixture's 40th frame, written a second time into a copy: two records on one frame."""
    os.makedirs(TMP, exist_ok=True)
    data = open(MOTION, "rb").read()
    count = struct.unpack_from("<I", data, 50)[0]
    at = 54
    records = [data[at + index * 111: at + (index + 1) * 111] for index in range(count)]
    repeated = [record for record in records
                if struct.unpack_from("<I", record, 15)[0] == TWICE]
    if not repeated:
        raise AssertionError("the fixture %s carries no bone record at frame %d: this module's premise did not hold"
                             % (MOTION, TWICE))
    body = data[:50] + struct.pack("<I", count + 1) + b"".join(records) + repeated[0] + data[at + count * 111:]
    path = os.path.join(TMP, "two-records-at-one-frame.vmd")
    with open(path, "wb") as handle:
        handle.write(body)
    return path


def script_of():
    body = (SCRIPT.replace("__MODEL__", repr(MODEL)).replace("__MOTION__", repr(MOTION))
            .replace("__BONE__", repr(BONE)).replace("__MORPH__", repr(MORPH))
            .replace("__BONE_ROW__", repr(BONE_ROW)).replace("__CAMERA_ROW__", repr(CAMERA_ROW))
            .replace("__MORPH_ROW__", repr(MORPH_ROW)).replace("__SECOND__", str(SECOND))
            .replace("__THIRD__", str(THIRD)).replace("__FIRST__", str(FIRST))
            .replace("__CAMERA_FIRST__", str(CAMERA_FIRST)).replace("__CAMERA_SECOND__", str(CAMERA_SECOND))
            .replace("__TWICE__", str(TWICE)).replace("__TWICE_PATH__", repr(twice_a_record()))
            .replace("__MARK__", repr(MARK)))
    return body


def fold(value, limit=900):
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, sort_keys=True)
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def the_reading():
    if "run" in _READING:
        return _READING["run"]
    os.makedirs(TMP, exist_ok=True)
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
    return {name: curve for name, curve in ((key_read or {}).get("interpolation") or {}).items()}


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


def numbers_agree(curve, key_read):
    """Every channel of the curve is the channel the key read answered with, four numbers and all."""
    problems = []
    channels = curve.get("curves") or []
    wanted = a_channel_map(key_read)
    if [channel.get("name") for channel in channels] != list(wanted):
        problems.append("the curve carries the channels %r and the key read answers %r"
                        % ([channel.get("name") for channel in channels], list(wanted)))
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
    for channel in channels:
        if channel.get("active") is (channel.get("name") == active):
            continue
        problems.append("the channel %r says active=%r while the curve's active channel is %r"
                        % (channel.get("name"), channel.get("active"), active))
    for one in ("x1", "y1", "x2", "y2"):
        if curve.get(one) != (next((channel.get(one) for channel in channels
                                    if channel.get("name") == active), None)):
            problems.append("the curve's own %s is %r and the active channel's is not"
                            % (one, curve.get(one)))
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
        self.assertNotEqual(two["curve"].get("title"), one["curve"].get("title"),
                            "多选时标题说了正在编辑主键: %r vs %r" % (one["curve"].get("title"), two["curve"].get("title")))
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
        self.assertEqual(numbers_agree(one["curve"], arm["key_one"]), [], fold(one["curve"]))
        self.assertEqual(one["curve"].get("name"), BONE, fold(one["curve"]))
        self.assertIs(one["curve"].get("records"), 1, fold(one["curve"]))
        self.assertIs(one["curve"].get("editable"), True, fold(one["curve"]))
        self.assertIs(one["curve"].get("has_file_block"), True,
                      "骨键带文件插值块这一格: %s" % fold(one["curve"]))
        self.assertIs(one["curve"].get("from_file"), True,
                      "这条键就是文件里那一条记录，块还在: %s" % fold(one["curve"]))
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
        self.assertNotEqual(first["curve"].get("reading"), arm["one"]["curve"].get("reading"),
                            "第一条键的读数和中间那一条不是同一句")
        print("[T490] key before: one=%r two=%r first=%r reading=%r"
              % (arm["one"]["curve"].get("previous_key_frame"), arm["two"]["curve"].get("previous_key_frame"),
                 first["curve"].get("previous_key_frame"), first["curve"].get("reading")))

    def test_the_camera_key_reads_its_six_channels(self):
        arm = self.reading["camera"]
        self.assertTrue(arm["select"].get("ok"), fold(arm["select"]))
        shot = arm["shot"]
        self.assertEqual(curve_problems(shot, "camera"), [], fold(shot["curve"]))
        self.assertEqual(numbers_agree(shot["curve"], arm["key"]), [], fold(shot["curve"]))
        self.assertEqual(shot["curve"].get("channels"), 6, fold(shot["curve"]))
        self.assertEqual(shot["curve"].get("previous_key_frame"), CAMERA_FIRST, fold(shot["curve"]))
        self.assertIs(shot["curve"].get("has_file_block"), False,
                      "相机键没有文件插值块这一格: %s" % fold(shot["curve"]))
        self.assertIs(shot["curve"].get("from_file"), False, fold(shot["curve"]))
        print("[T490] camera curve: channels=%r previous=%r file_block=%r"
              % (shot["curve"].get("channels"), shot["curve"].get("previous_key_frame"),
                 shot["curve"].get("has_file_block")))

    def test_a_row_without_a_curve_says_so(self):
        arm = self.reading["morph"]
        self.assertTrue(arm["select"].get("ok"), fold(arm["select"]))
        curve = arm["shot"]["curve"]
        self.assertIs(curve.get("visible"), True, "形态行仍然有一段说明: %s" % fold(curve))
        self.assertEqual(curve.get("subject"), "no_curve", fold(curve))
        self.assertIs(curve.get("editable"), False, fold(curve))
        self.assertTrue(curve.get("problem"), "这一行没有曲线，问题行说了原因: %s" % fold(curve))
        self.assertEqual(curve.get("channels"), 0, fold(curve))
        print("[T490] no curve: subject=%r problem=%r" % (curve.get("subject"), curve.get("problem")))

    def test_two_records_on_one_frame_are_not_editable(self):
        arm = self.reading["twice"]
        self.assertTrue(arm["open"].get("ok"), fold(arm["open"]))
        self.assertTrue(arm["select"].get("ok"), fold(arm["select"]))
        self.assertEqual(arm["key"].get("records"), 2,
                         "这一帧上真的是两条记录: %s" % fold(arm["key"]))
        curve = arm["shot"]["curve"]
        self.assertIs(curve.get("visible"), True, fold(curve))
        self.assertEqual(curve.get("records"), 2, fold(curve))
        self.assertIs(curve.get("editable"), False, "两条记录不算一条键，读数是不可编辑: %s" % fold(curve))
        self.assertTrue(curve.get("problem"), "两条记录时问题行说了歧义: %s" % fold(curve))
        print("[T490] two records: records=%r editable=%r problem=%r"
              % (curve.get("records"), curve.get("editable"), curve.get("problem")))


if __name__ == "__main__":
    unittest.main(verbosity=2)
