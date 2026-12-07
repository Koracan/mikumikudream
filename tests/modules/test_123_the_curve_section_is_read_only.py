#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块只起一扇窗口（离屏平台），因为曲线段落是那扇窗口属性面板里的一段。
"""票 05：只读的插值曲线段落。

选中骨键或相机键时，属性面板顶部出现“插值曲线”一段：标题、通道行、正方形图、四个数、读数行，另有空、段外、无曲线、
两条记录各有说明。这一段只读：All 开关可见但不写键，Linear/Copy/Paste 不落笔。同一次窗口也量这一段的排版与整块面板的
滚动：内容高于视口时滚轮一格就动、到底停住、最后那个属性格整块进入视口，四个数字格容得下三位数，通道行与“全部”开关
的两端站在图的左右边界上。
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

TMP = tmp_root.tmp_dir("t491-the-curve-section-is-read-only")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
BONE = "\u652f\u70b9"
MORPH = "\u30c6\u30b9\u30c8\u62bc\u4e0a"
BONE_ROW = "bone:1"
CAMERA_ROW = "camera:0"
MORPH_ROW = "morph:0"
FIRST, SECOND, THIRD = 0, 40, 100
INSIDE = 20
AFTER = 80
CAMERA_FIRST, CAMERA_SECOND = 60, 120
TWICE = 40
#: 英寸以外的那条通道：这个夹具的第一条键上，Y 平移的曲线不是 MMD 的线性曲线。
BENT = "translation_y"
#: VMD 把一条曲线的控制点量化成 0..127 的一档：图和求值器都按它读。
BYTES = 127
#: 四条数都在那一档之内，且首端与末端各有自己的切线。
KNOWN = [25, 125, 40, 125]
#: MMD 的线性曲线：两个控制点都落在对角线上。
LINEAR = [20, 20, 107, 107]
MARK = "[T491] "
CHANNEL_KEYS = ("translation_x", "translation_y", "translation_z", "rotation", "look_at_x", "look_at_y",
                "look_at_z", "distance", "fov")

SCRIPT = """
import json

import mmdm
from PySide6.QtCore import QObject
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickWindow


def call(_operator, **params):
    try:
        answer = mmdm.invoke_operator(_operator, **params)
        return {"ok": True, "data": answer.get("data"), "error": answer.get("error") or ""}
    except BaseException as exc:
        held = getattr(exc, "result", None)
        return {"ok": False, "data": None, "text": str(exc)[:400],
                "error": (held or {}).get("error") if isinstance(held, dict) else None}


def widgets():
    call("refresh_widgets")
    return call("widgets")["data"] or {}


def a_curve():
    data = widgets()
    return {"curve": data.get("curve") or {}, "main_row": data.get("main_key_row"),
            "main_frame": data.get("main_key_frame")}


def a_channel_box(shot, name):
    for channel in shot["curve"].get("curves") or []:
        if channel.get("name") == name:
            return channel
    return {}


def the_drawn_plot():
    # 场景的 Canvas 手里的那一份：绘图矩形、两个手柄，以及它一步一步走的折线，都在图的自己的像素里。
    window = [one for one in QGuiApplication.topLevelWindows() if isinstance(one, QQuickWindow)][0]
    curve = window.findChild(QObject, "mmdm_curve_page").property("curve")
    area = curve.property("plotRect")
    rect = [area.x(), area.y(), area.width(), area.height()]

    def in_bytes(point):
        return [(point.x() - rect[0]) / rect[2] * __BYTES__,
                (rect[1] + rect[3] - point.y()) / rect[3] * __BYTES__]

    return {"rect": rect,
            "point1": in_bytes(curve.property("point1")),
            "point2": in_bytes(curve.property("point2")),
            "points": [in_bytes(point) for point in curve.property("curvePoints") or []]}


def a_click(box):
    x = int(box.get("x", 0) + box.get("width", 0) / 2)
    y = int(box.get("y", 0) + box.get("height", 0) / 2)
    call("window_pointer", at="%d,%d" % (x, y), phase="move")
    call("window_pointer", at="%d,%d" % (x, y), phase="press", button="left")
    call("window_pointer", at="%d,%d" % (x, y), phase="release", button="left")
    return {"x": x, "y": y}


def a_session(model, motion):
    # 导入把每个键挪到游标站的那一帧上，所以游标先回到 0：这些键的帧就是文件里的帧。
    call("new_project")
    call("add_model", path=model)
    call("select_row", row="model:0")
    call("set_frame", frame=0)
    if motion is not None:
        call("open_motion", path=motion)


out = {}
a_session(__MODEL__, __MOTION__)
call("motion_set_key", name=__BONE__, frame=__THIRD__, translation=[0.2, 0.0, 0.0])
out["bone_select"] = call("select_key", row=__BONE_ROW__, frame=__SECOND__)
call("set_frame", frame=__INSIDE__)
out["bone"] = a_curve()
out["bone_key"] = call("motion_key", name=__BONE__, frame=__SECOND__)["data"]

call("select_key", row=__BONE_ROW__, frame=__FIRST__)
call("set_frame", frame=__INSIDE__)
out["first"] = a_curve()

call("select_key", row=__BONE_ROW__, frame=__SECOND__)
call("set_frame", frame=__INSIDE__)
out["before_channel"] = a_curve()
out["channel_click"] = a_click(a_channel_box(out["before_channel"], __BENT__))
out["after_channel"] = a_curve()
out["all_click"] = a_click(out["after_channel"]["curve"].get("switch") or {})
out["after_all"] = a_curve()
out["key_after_all"] = call("motion_key", name=__BONE__, frame=__SECOND__)["data"]

call("set_frame", frame=__AFTER__)
out["outside"] = a_curve()
call("set_frame", frame=__INSIDE__)

out["to_english"] = call("set_language", language="en")
out["english"] = a_curve()
out["to_chinese"] = call("set_language", language="zh")
out["chinese"] = a_curve()

out["camera_first"] = call("camera_set_key", frame=__CAMERA_FIRST__)
out["camera_second"] = call("camera_set_key", frame=__CAMERA_SECOND__, fov=45)
out["camera_select"] = call("select_key", row=__CAMERA_ROW__, frame=__CAMERA_SECOND__)
call("set_frame", frame=__CAMERA_SECOND__ - 30)
out["camera"] = a_curve()
out["camera_key"] = call("camera_key", frame=__CAMERA_SECOND__)["data"]

out["remove"] = call("select_key", row=__CAMERA_ROW__, frame=__CAMERA_SECOND__, mode="remove")
out["nothing"] = a_curve()

call("motion_set_morph_key", morph=__MORPH__, frame=10, weight=0.25)
out["morph_select"] = call("select_key", row=__MORPH_ROW__, frame=10)
out["morph"] = a_curve()

# ---- 一条已知的四条数：手柄站在求值器读的那一档上，曲线两端的切线与两条手柄的线是同一条 ----------
out["known_select"] = call("select_key", row=__BONE_ROW__, frame=__SECOND__)
call("set_frame", frame=__INSIDE__)
out["known_write"] = call("motion_set_key", name=__BONE__, frame=__SECOND__,
                          interpolation={"translation_x": __KNOWN__})
out["known_key"] = call("motion_key", name=__BONE__, frame=__SECOND__)["data"]
out["known_before"] = a_curve()
out["known_channel_click"] = a_click(a_channel_box(out["known_before"], "translation_x"))
out["known_curve"] = a_curve()
out["known_drawn"] = the_drawn_plot()

# ---- 一条线性曲线：四个数落在对角线上，画出来的折线也就落在对角线上 ----------------------------------
out["linear_write"] = call("motion_set_key", name=__BONE__, frame=__SECOND__,
                           interpolation={"translation_x": __LINEAR__})
call("refresh_widgets")
out["linear_curve"] = a_curve()
out["linear_drawn"] = the_drawn_plot()

a_session(__MODEL__, __TWICE_PATH__)
out["twice_select"] = call("select_key", row=__BONE_ROW__, frame=__TWICE__)
out["twice"] = a_curve()

out["focus"] = call("window_focus", widget="mmdm_curve_plot")
out["window"] = call("window")["data"]
out["roster"] = [item.get("name") for item in widgets().get("roster") or []]


# ---- 滚动与排版：整块内容滚得动，四个数字格容得下三位数，通道行站在图的左右边界上 ------------------
def a_box(one):
    if not one:
        return {}
    return {"x": one.get("x"), "y": one.get("y"), "width": one.get("width"), "height": one.get("height"),
            "visible": one.get("visible")}


def a_layout():
    data = widgets()
    curve = data.get("curve") or {}
    scroll = data.get("properties_scroll") or {}
    return {
        "panel": {"x": scroll.get("x"), "y": scroll.get("y"), "width": scroll.get("width"),
                  "height": scroll.get("height"), "content_y": scroll.get("content_y"),
                  "content_height": scroll.get("content_height")},
        "bar": a_box(scroll.get("bar")),
        "cells": {cell.get("component"): a_box(cell) for cell in scroll.get("cells") or []},
        "curve_cells": [dict(a_box(cell), component=cell.get("component"), text=cell.get("text"))
                        for cell in curve.get("cells") or []],
        "channels": [dict(a_box(channel), name=channel.get("name")) for channel in curve.get("curves") or []],
        "plot": a_box(curve.get("plot")),
        "switch": a_box(curve.get("switch")),
        "camera_values": ((data.get("properties") or {}).get("camera") or {}).get("values") or [],
        "curve_visible": curve.get("visible"),
    }


def a_turn(box, notches):
    at = "%d,%d" % (int(box.get("x", 0) + box.get("width", 0) / 2), int(box.get("y", 0) + box.get("height", 0) / 2))
    return call("window_pointer", at=at, phase="wheel", notches=notches)


call("new_project")
call("add_model", path=__MODEL__)
call("select_row", row="model:0")
call("set_frame", frame=0)
call("open_motion", path=__MOTION__)
call("select_row", row=__BONE_ROW__)
call("select_key", row=__BONE_ROW__, frame=__SECOND__)
call("set_frame", frame=__INSIDE__)
out["layout"] = a_layout()
out["layout_up"] = a_turn(out["layout"]["plot"], 2)
out["layout_after_up"] = a_layout()
out["layout_plot_turn"] = a_turn(out["layout"]["plot"], -1)
out["layout_after_plot"] = a_layout()
out["layout_back_turn"] = a_turn(out["layout"]["plot"], 8)
out["layout_back"] = a_layout()
out["layout_cell_turn"] = a_turn(out["layout_after_plot"]["curve_cells"][0], -1)
out["layout_after_cell"] = a_layout()
out["layout_end_turn"] = a_turn(out["layout"]["plot"], -40)
out["layout_at_end"] = a_layout()
out["layout_past_turn"] = a_turn(out["layout"]["plot"], -1)
out["layout_still_end"] = a_layout()
out["layout_last_press"] = a_click(out["layout_at_end"]["cells"].get("rw") or {})
out["layout_last_focus"] = call("window")["data"].get("focus")

call("camera_set_key", frame=__CAMERA_FIRST__)
call("camera_set_key", frame=__CAMERA_SECOND__, fov=45)
call("select_row", row=__CAMERA_ROW__)
call("select_key", row=__CAMERA_ROW__, frame=__CAMERA_SECOND__)
call("set_frame", frame=__CAMERA_SECOND__ - 30)
out["layout_camera"] = a_layout()
out["layout_camera_turn"] = a_turn(out["layout_camera"]["plot"], -40)
out["layout_camera_end"] = a_layout()
out["layout_camera_last"] = out["layout_camera_end"]["cells"].get("camera_fov")
# 滚进来的格照常收键盘：点进去打一个数，Enter 落笔
out["layout_camera_fov_click"] = a_click(out["layout_camera_last"] or {})
for char in "30":
    call("window_key", key=char)
out["layout_camera_fov_return"] = call("window_key", key="return")
out["layout_camera_fov"] = [one.get("value") for one in a_layout()["camera_values"]
                            if one.get("component") == "camera_fov"]

call("motion_set_morph_key", morph=__MORPH__, frame=10)
call("select_row", row=__MORPH_ROW__)
out["layout_fits"] = a_layout()

out["layout_floor_set"] = call("divider", panel="properties", pixels=200)
call("select_row", row=__BONE_ROW__)
call("select_key", row=__BONE_ROW__, frame=__SECOND__)
call("set_frame", frame=__INSIDE__)
out["layout_floor"] = a_layout()
out["layout_floor_end"] = a_turn(out["layout_floor"]["plot"], -40)
out["layout_floor_at_end"] = a_layout()
out["divider_back"] = call("divider", panel="properties", pixels=320)
print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""


def twice_a_record():
    os.makedirs(TMP, exist_ok=True)
    data = open(MOTION, "rb").read()
    count = struct.unpack_from("<I", data, 50)[0]
    at = 54
    records = [data[at + index * 111: at + (index + 1) * 111] for index in range(count)]
    repeated = [record for record in records if struct.unpack_from("<I", record, 15)[0] == TWICE]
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
            .replace("__MORPH_ROW__", repr(MORPH_ROW)).replace("__FIRST__", str(FIRST))
            .replace("__SECOND__", str(SECOND)).replace("__THIRD__", str(THIRD))
            .replace("__INSIDE__", str(INSIDE)).replace("__AFTER__", str(AFTER))
            .replace("__CAMERA_FIRST__", str(CAMERA_FIRST)).replace("__CAMERA_SECOND__", str(CAMERA_SECOND))
            .replace("__TWICE__", str(TWICE)).replace("__TWICE_PATH__", repr(twice_a_record()))
            .replace("__BENT__", repr(BENT)).replace("__MARK__", repr(MARK))
            .replace("__KNOWN__", repr(KNOWN)).replace("__BYTES__", repr(BYTES))
            .replace("__LINEAR__", repr(LINEAR)))
    return body


def fold(value, limit=900):
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, sort_keys=True)
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def the_reading():
    if "run" in _READING:
        return _READING["run"]
    os.makedirs(TMP, exist_ok=True)
    window = Port(label="t491-window")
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


def numbers_of(channel):
    return [channel.get(one) for one in ("x1", "y1", "x2", "y2")]


def a_cubic(first, second, t):
    """VMD 那一条三次曲线在一根轴上的读数：端点 0 与 1，两个控制点是 first 与 second。"""
    rest = 1.0 - t
    return 3 * t * rest * rest * first + 3 * t * t * rest * second + t * t * t


def a_time_map(curve):
    """Where the time axis of the plot stands, as the plot's own width: the left end and the pixels per number.

    Solved from the two handles of the active channel, so a plot drawn at any margin passes; two keys whose numbers
    differ still answer the same pair when the picture is drawn from those numbers.
    """
    plot = curve.get("plot") or {}
    width = float(plot.get("width", 0) or 1)
    active = [channel for channel in curve.get("curves") or [] if channel.get("active")][0]
    if active.get("x1") == active.get("x2"):
        return None
    first = (curve.get("point1") or {}).get("x", 0.0) - plot.get("x", 0)
    second = (curve.get("point2") or {}).get("x", 0.0) - plot.get("x", 0)
    scale = (second - first) / (active.get("x2") - active.get("x1")) / width
    return first / width - active.get("x1") * scale, scale


def plot_problems(curve):
    """The plot is a square of the numbers: the handles sit where the four numbers say and the cells stand inside."""
    problems = []
    plot = curve.get("plot") or {}
    page = curve.get("page") or {}
    if plot.get("visible") is not True:
        problems.append("the plot is not shown for an editable key: %r" % plot)
        return problems
    if plot.get("width") != plot.get("height"):
        problems.append("the plot is not square: %rx%r" % (plot.get("width"), plot.get("height")))
    if not 0 < plot.get("width", 0) <= 240:
        problems.append("the plot is %r pixels wide and the section draws at most 240" % plot.get("width"))
    if not (page.get("visible") is True and page.get("x", 0) <= plot.get("x", 0)
            and page.get("y", 0) <= plot.get("y", 0)
            and page.get("x", 0) + page.get("width", 0) >= plot.get("x", 0) + plot.get("width", 0)):
        problems.append("the plot does not stand inside the section's page: page=%r plot=%r" % (page, plot))
    channels = curve.get("curves") or []
    if len(channels) < 2:
        problems.append("the section carries %d channels, so the handles cannot be checked" % len(channels))
        return problems
    one = curve.get("point1") or {}
    two = curve.get("point2") or {}
    left = plot.get("x", 0)
    top = plot.get("y", 0)
    right = left + plot.get("width", 0)
    bottom = top + plot.get("height", 0)
    for name, point in (("point1", one), ("point2", two)):
        if not (left <= point.get("x", -1) <= right and top <= point.get("y", -1) <= bottom):
            problems.append("%s stands at %r, outside the plot %r" % (name, point, plot))
    #   The handles are the active channel's four numbers, read as a curve: time runs right and value runs up, so
    #   x1 before x2 puts the first handle left of the second and y1 below y2 puts it lower. Nothing here pins a margin
    #   or a scale: a plot drawn any other way still passes while the numbers land where they say.
    active = [channel for channel in channels if channel.get("active")]
    if len(active) != 1:
        problems.append("exactly one channel is the active one: %r" % [channel.get("name") for channel in channels])
        return problems
    numbers = numbers_of(active[0])
    if numbers[0] is not None and numbers[2] is not None:
        if numbers[0] < numbers[2] and not one.get("x", 0.0) <= two.get("x", 0.0):
            problems.append("x1=%r is before x2=%r, and the first handle stands to the right of the second: %r/%r"
                            % (numbers[0], numbers[2], one, two))
        if numbers[0] == numbers[2] and abs(one.get("x", 0.0) - two.get("x", 0.0)) > 0.5:
            problems.append("x1 == x2, and the two handles do not stand on one column: %r/%r" % (one, two))
    if numbers[1] is not None and numbers[3] is not None:
        if numbers[1] < numbers[3] and not one.get("y", 0.0) >= two.get("y", 0.0):
            problems.append("y1=%r is below y2=%r, and the first handle stands under the second: %r/%r"
                            % (numbers[1], numbers[3], one, two))
    if one == two and numbers[0] != numbers[2]:
        problems.append("the two handles stand on one pixel: %r" % one)
    cells = curve.get("cells") or []
    if [cell.get("component") for cell in cells] != ["curve_x1", "curve_y1", "curve_x2", "curve_y2"]:
        problems.append("the four number cells are %r" % [cell.get("component") for cell in cells])
    for cell in cells:
        if cell.get("visible") is not True:
            problems.append("the cell %r is not shown beside a plot" % cell.get("component"))
        if not (left <= cell.get("x", -1) and cell.get("y", -1) >= top):
            problems.append("the cell %r stands at %r, off the section" % (cell.get("component"), cell))
    return problems


class TheCurveSectionIsReadOnlyTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reading = the_reading()

    def test_the_section_shows_the_main_key_and_leaves_when_it_does(self):
        reading = self.reading
        self.assertTrue(reading["bone_select"].get("ok"), fold(reading["bone_select"]))
        shot = reading["bone"]
        curve = shot["curve"]
        self.assertIs(curve.get("visible"), True, fold(curve))
        self.assertEqual(curve.get("subject"), "bone", fold(curve))
        self.assertEqual((curve.get("key_frame"), curve.get("row")), (SECOND, BONE_ROW), fold(curve))
        self.assertEqual((shot["main_row"], shot["main_frame"]), (BONE_ROW, SECOND), fold(shot))
        self.assertTrue(curve.get("title"), "标题说了这是哪一条键: %s" % fold(curve))
        self.assertEqual([channel.get("name") for channel in curve.get("curves") or []],
                         [name for name in ("translation_x", "translation_y", "translation_z", "rotation")],
                         fold(curve))
        wanted = (reading["bone_key"] or {}).get("interpolation") or {}
        for channel in curve.get("curves") or []:
            self.assertEqual(numbers_of(channel), wanted.get(channel.get("name")),
                             "通道 %r 的四个数与 motion_key 一致: %s" % (channel.get("name"), fold(curve)))
        self.assertEqual(curve.get("previous_key_frame"), FIRST, fold(curve))
        self.assertTrue(curve.get("reading"), "读数行有话: %s" % fold(curve))
        self.assertIs((reading["nothing"]["curve"] or {}).get("visible"), False,
                      "没有选中键时整段不出现: %s" % fold(reading["nothing"]["curve"]))
        self.assertIs((reading["nothing"]["curve"] or {}).get("plot", {}).get("visible"), False,
                      fold(reading["nothing"]["curve"]))
        first = reading["first"]["curve"]
        self.assertEqual(first.get("key_frame"), FIRST, fold(first))
        self.assertNotEqual(first.get("title"), curve.get("title"), "换主键时标题跟着换: %r vs %r"
                            % (curve.get("title"), first.get("title")))
        camera = reading["camera"]["curve"]
        self.assertNotEqual(camera.get("title"), curve.get("title"), "相机那一条有它自己的标题: %r" % (camera.get("title"),))
        print("[T491] bone: title=%r state=%r reading=%r"
              % (curve.get("title"), curve.get("state_line"), curve.get("reading")))

    def test_the_plot_is_the_four_numbers_and_the_cursor_is_inside_the_segment(self):
        reading = self.reading
        problems = plot_problems(reading["bone"]["curve"])
        self.assertEqual(problems, [], "\n".join(problems))
        bone_map = a_time_map(reading["bone"]["curve"])
        camera_map = a_time_map(reading["camera"]["curve"])
        self.assertIsNotNone(bone_map, "the bone key's first channel has x1 == x2")
        self.assertIsNotNone(camera_map, "the camera key's first channel has x1 == x2")
        self.assertGreater(bone_map[1], 0.0, "时间轴向右: %r" % (bone_map,))
        self.assertGreaterEqual(bone_map[0], 0.0, "时间轴的零落在图里: %r" % (bone_map,))
        self.assertLess(bone_map[0] + BYTES * bone_map[1], 1.0 + 1e-6,
                        "时间轴的第 %d 档落在图里: %r" % (BYTES, bone_map))
        self.assertAlmostEqual(bone_map[0], camera_map[0], places=3,
                               msg="两条键的四个数不同，画出来的轴却是同一条: %r vs %r" % (bone_map, camera_map))
        self.assertAlmostEqual(bone_map[1], camera_map[1], places=4,
                               msg="两条键的像素/数比不同: %r vs %r" % (bone_map, camera_map))
        self.assertIs((reading["bone"]["curve"].get("cursor") or {}).get("shown"), True,
                      "游标落在段内时出现: %s" % fold(reading["bone"]["curve"].get("cursor")))
        outside = reading["outside"]["curve"]
        self.assertIs((outside.get("cursor") or {}).get("shown"), False,
                      "第 %d 帧在段外，游标不出现: %s" % (AFTER, fold(outside.get("cursor"))))
        self.assertTrue(outside.get("reading"), "段外有说明: %s" % fold(outside))
        self.assertNotEqual(outside.get("reading"), reading["bone"]["curve"].get("reading"),
                            "段外那一句和段内那一句不是同一句")
        self.assertIs((reading["first"]["curve"].get("cursor") or {}).get("shown"), False,
                      "第一条键没有区间，游标不出现: %s" % fold(reading["first"]["curve"].get("cursor")))
        print("[T491] plot: %r handles=%r/%r cursor=%r outside=%r"
              % (reading["bone"]["curve"].get("plot"), reading["bone"]["curve"].get("point1"),
                 reading["bone"]["curve"].get("point2"), reading["bone"]["curve"].get("cursor"),
                 outside.get("reading")))

    def test_a_channel_can_be_chosen_and_a_bent_one_says_so(self):
        reading = self.reading
        before = reading["before_channel"]["curve"]
        after = reading["after_channel"]["curve"]
        self.assertEqual(before.get("active"), "translation_x", fold(before))
        self.assertEqual(after.get("active"), BENT, "点那条通道的按钮，段落换到它: %s" % fold(after))
        chosen = [channel for channel in after.get("curves") or [] if channel.get("name") == BENT][0]
        self.assertEqual([after.get("x1"), after.get("y1"), after.get("x2"), after.get("y2")], numbers_of(chosen),
                         "四个格跟着换到那条通道: %s" % fold(after))
        bent = [channel.get("name") for channel in after.get("curves") or [] if not channel.get("linear")]
        self.assertIn(BENT, bent, "这条通道的曲线不是线性的，所以按钮上带点: %s" % fold(after.get("curves")))
        self.assertTrue([channel for channel in reading["first"]["curve"].get("curves") or []
                         if channel.get("linear")], "第一条键上有线性的通道，所以线性/自定义两种都出现过")
        print("[T491] channels: active=%r bent=%r" % (after.get("active"), bent))

    def test_all_is_visible_and_writes_nothing(self):
        reading = self.reading
        switch = reading["before_channel"]["curve"].get("switch") or {}
        self.assertIs(switch.get("visible"), True, "All 开关在通道行末尾看得见: %s" % fold(switch))
        self.assertIs(reading["before_channel"]["curve"].get("all"), False, fold(switch))
        self.assertTrue(reading["all_click"]["x"] > 0, fold(reading["all_click"]))
        self.assertIs(reading["after_all"]["curve"].get("all"), True, "点在 All 上，它自己的格子翻了: %s"
                      % fold(reading["after_all"]["curve"].get("all")))
        before = (reading["bone_key"] or {}).get("interpolation") or {}
        after = (reading["key_after_all"] or {}).get("interpolation") or {}
        self.assertEqual(after, before, "All 开关不写键: %s" % fold(after))
        print("[T491] all: visible=%r after=%r key untouched=%r"
              % (switch.get("visible"), reading["after_all"]["curve"].get("all"), after == before))

    def test_a_handle_stands_on_its_byte_and_the_drawn_curve_leaves_at_that_tangent(self):
        """手柄画在 byte/127 上，曲线的两端切线就是手柄那两条线：255 的一档会让手柄离开曲线。"""
        reading = self.reading
        self.assertTrue((reading.get("known_write") or {}).get("ok"), fold(reading.get("known_write")))
        self.assertEqual((reading.get("known_key") or {}).get("interpolation", {}).get("translation_x"), KNOWN,
                         "motion_set_key 没有把这条已知曲线写到键上：%s" % fold(reading.get("known_key")))
        curve = (reading.get("known_curve") or {}).get("curve") or {}
        self.assertEqual(curve.get("active"), "translation_x", "段落站在写着这条曲线的那条通道上：%s" % fold(curve))
        self.assertEqual([curve.get("x1"), curve.get("y1"), curve.get("x2"), curve.get("y2")], KNOWN, fold(curve))
        drawn = reading.get("known_drawn") or {}
        rect = drawn.get("rect") or []
        points = drawn.get("points") or []
        self.assertEqual(len(rect), 4, "没有读到绘图矩形：%r" % (drawn,))
        self.assertGreater(rect[2], 0.0, "绘图矩形没有宽度：%r" % (rect,))
        self.assertGreater(len(points), 2, "没有读到画出来的折线：%r" % (drawn,))
        one = drawn.get("point1") or []
        two = drawn.get("point2") or []
        self.assertEqual([int(round(one[0])), int(round(one[1]))], [KNOWN[0], KNOWN[1]],
                         "第一个手柄站在 (%.3f, %.3f) 个字节上，而键上是 %r：手柄不是画在 byte/%d 上"
                         % (one[0], one[1], KNOWN, BYTES))
        self.assertEqual([int(round(two[0])), int(round(two[1]))], [KNOWN[2], KNOWN[3]],
                         "第二个手柄站在 (%.3f, %.3f) 个字节上，而键上是 %r：手柄不是画在 byte/%d 上"
                         % (two[0], two[1], KNOWN, BYTES))
        #   窗口坐标里的那两个点就是绘图矩形里的那两个点：读窗口的人和画图的人看的是同一份几何。
        plot = curve.get("plot") or {}
        for name, handle in (("point1", one), ("point2", two)):
            at = curve.get(name) or {}
            self.assertAlmostEqual(at.get("x", 0.0),
                                   plot.get("x", 0) + rect[0] + handle[0] / BYTES * rect[2], delta=1.0,
                                   msg="%s 在窗口坐标里是 %r，而图里的那一份画在 %r" % (name, at, handle))
        #   折线的两端是图的两个角，中间的每一段的斜率就是这条曲线在那个时刻的斜率。
        self.assertAlmostEqual(points[0][0], 0.0, delta=1.0, msg="折线没有从左下角起：%r" % (points[0],))
        self.assertAlmostEqual(points[-1][0], BYTES, delta=1.0, msg="折线没有走到右上角：%r" % (points[-1],))
        first = (points[1][1] - points[0][1]) / (points[1][0] - points[0][0])
        last = (points[-1][1] - points[-2][1]) / (points[-1][0] - points[-2][0])
        wanted_first = float(KNOWN[1]) / KNOWN[0]
        wanted_last = float(BYTES - KNOWN[3]) / (BYTES - KNOWN[2])
        #   折线的每一段都是四个数定义的那条参数曲线的割线，所以两端那两段几乎是切线本身（残差是曲率）。
        self.assertAlmostEqual(first, wanted_first, delta=abs(wanted_first) * 0.02,
                               msg="第一段的斜率是 %.4f，而 y1/x1 = %.4f：曲线起点不在左手柄那条线上"
                                   % (first, wanted_first))
        self.assertAlmostEqual(last, wanted_last, delta=abs(wanted_last) * 0.02,
                               msg="最后一段的斜率是 %.4f，而 (127-y2)/(127-x2) = %.4f：曲线末端不在右手柄那条线上"
                                   % (last, wanted_last))
        self.assertAlmostEqual(one[1] / one[0], first, delta=abs(first) * 0.02,
                               msg="左手柄那条线的斜率是 %.4f，曲线起点是 %.4f" % (one[1] / one[0], first))
        self.assertAlmostEqual((BYTES - two[1]) / (BYTES - two[0]), last, delta=abs(last) * 0.02,
                               msg="右手柄那条线的斜率是 %.4f，曲线末端是 %.4f"
                                   % ((BYTES - two[1]) / (BYTES - two[0]), last))
        #   横轴是曲线自己的 x，不是参数 t：中间那一点的横坐标是 x(1/2)，而不是时间的一半。
        middle = points[len(points) // 2]
        wanted_middle = [a_cubic(KNOWN[0] / float(BYTES), KNOWN[2] / float(BYTES), 0.5) * BYTES,
                         a_cubic(KNOWN[1] / float(BYTES), KNOWN[3] / float(BYTES), 0.5) * BYTES]
        self.assertAlmostEqual(middle[0], wanted_middle[0], delta=0.5,
                               msg="折线中间的横坐标是 %.3f 个字节，而 x(1/2) = %.3f：横轴不是曲线自己的 x"
                                   % (middle[0], wanted_middle[0]))
        self.assertAlmostEqual(middle[1], wanted_middle[1], delta=0.5,
                               msg="折线中间的纵坐标是 %.3f 个字节，而 y(1/2) = %.3f"
                                   % (middle[1], wanted_middle[1]))
        self.assertGreater(abs(middle[0] - BYTES / 2.0), 5.0,
                           "中间那一点落在时间的一半（%.1f）上：折线的横轴还是参数 t，而不是曲线的 x"
                           % (BYTES / 2.0,))
        print("[T491] known: bytes %r/%r first=%.4f (want %.4f) last=%.4f (want %.4f) middle=%.3f/%.3f rect=%r"
              % ([int(round(one[0])), int(round(one[1]))], [int(round(two[0])), int(round(two[1]))],
                 first, wanted_first, last, wanted_last, middle[0], middle[1], rect))

    def test_a_linear_key_is_drawn_on_the_diagonal(self):
        """MMD 的线性曲线 (20,20,107,107) 两个控制点都在对角线上，所以画出来就是那条对角线。"""
        reading = self.reading
        self.assertTrue((reading.get("linear_write") or {}).get("ok"), fold(reading.get("linear_write")))
        curve = (reading.get("linear_curve") or {}).get("curve") or {}
        self.assertIs(curve.get("linear"), True, "这一条键的四个数不是 MMD 的线性曲线：%s" % fold(curve))
        self.assertEqual([curve.get("x1"), curve.get("y1"), curve.get("x2"), curve.get("y2")], LINEAR, fold(curve))
        drawn = reading.get("linear_drawn") or {}
        points = drawn.get("points") or []
        self.assertGreater(len(points), 8, "没有读到画出来的折线：%r" % (drawn,))
        off = [(at, point) for at, point in enumerate(points) if abs(point[0] - point[1]) > BYTES * 1e-3]
        self.assertEqual(off, [], "linear 的折线有 %d 个点不在对角线上，头一个是第 %r 个 %r"
                         % (len(off), off[0][0] if off else None, off[0][1] if off else None))
        print("[T491] linear: %r points on the diagonal, last=%r" % (len(points), points[-1]))

    def test_the_camera_key_reads_its_six_channels(self):
        reading = self.reading
        self.assertTrue(reading["camera_select"].get("ok"), fold(reading["camera_select"]))
        curve = reading["camera"]["curve"]
        self.assertIs(curve.get("visible"), True, fold(curve))
        self.assertEqual(curve.get("subject"), "camera", fold(curve))
        self.assertEqual(curve.get("channels"), 6, fold(curve))
        wanted = (reading["camera_key"] or {}).get("interpolation") or {}
        for channel in curve.get("curves") or []:
            self.assertEqual(numbers_of(channel), wanted.get(channel.get("name")), fold(curve))
        self.assertEqual(plot_problems(curve), [], fold(curve))
        print("[T491] camera: title=%r channels=%r state=%r"
              % (curve.get("title"), curve.get("channels"), curve.get("state_line")))

    def test_a_row_without_a_curve_and_a_frame_with_two_records_say_why(self):
        reading = self.reading
        self.assertTrue(reading["morph_select"].get("ok"), fold(reading["morph_select"]))
        morph = reading["morph"]["curve"]
        self.assertIs(morph.get("visible"), True, "形态行仍有说明: %s" % fold(morph))
        self.assertEqual(morph.get("subject"), "no_curve", fold(morph))
        self.assertIs(morph.get("editable"), False, fold(morph))
        self.assertTrue(morph.get("problem"), "这一行没有曲线: %s" % fold(morph))
        self.assertIs((morph.get("plot") or {}).get("visible"), False, fold(morph.get("plot")))
        self.assertIs((morph.get("switch") or {}).get("visible"), False, fold(morph.get("switch")))

        self.assertTrue(reading["twice_select"].get("ok"), fold(reading["twice_select"]))
        twice = reading["twice"]["curve"]
        self.assertIs(twice.get("visible"), True, fold(twice))
        self.assertEqual(twice.get("records"), 2, fold(twice))
        self.assertIs(twice.get("editable"), False, "两条记录不算一条键，段落不可编辑: %s" % fold(twice))
        self.assertTrue(twice.get("problem"), "两条记录时留一行歧义说明: %s" % fold(twice))
        self.assertIs((twice.get("plot") or {}).get("visible"), False, "图不画: %s" % fold(twice.get("plot")))
        for cell in twice.get("cells") or []:
            self.assertIs(cell.get("visible"), False, "四个格不填: %r" % cell)
        print("[T491] notes: morph=%r twice=%r" % (morph.get("problem"), twice.get("problem")))

    def test_the_language_moves_the_words_and_never_the_key_names(self):
        reading = self.reading
        english = reading["english"]["curve"]
        chinese = reading["chinese"]["curve"]
        self.assertTrue(english.get("visible") is True and chinese.get("visible") is True,
                        fold(english.get("visible")))
        self.assertNotEqual(english.get("title"), chinese.get("title"), "标题跟着语言换: %r vs %r"
                            % (chinese.get("title"), english.get("title")))
        self.assertNotEqual(english.get("state_line"), chinese.get("state_line"), "状态那一句跟着语言换: %r vs %r"
                            % (chinese.get("state_line"), english.get("state_line")))
        for language, curve in (("en", english), ("zh", chinese)):
            shown = [channel.get("label") for channel in curve.get("curves") or []] +                     [channel.get("full") for channel in curve.get("curves") or []]
            for word in shown:
                self.assertNotIn(word, CHANNEL_KEYS, "%s 的按钮露出英文键名 %r" % (language, word))
            for channel in curve.get("curves") or []:
                self.assertNotEqual(channel.get("label"), channel.get("name"),
                                    "%s 的按钮不是键名本身: %r" % (language, channel))
                self.assertNotEqual(channel.get("full"), channel.get("name"),
                                    "%s 的悬停全名不是键名本身: %r" % (language, channel))
        english_full = sorted(channel.get("full") for channel in english.get("curves") or [])
        chinese_full = sorted(channel.get("full") for channel in chinese.get("curves") or [])
        self.assertNotEqual(english_full, chinese_full, "通道的全名也换: %r vs %r" % (chinese_full, english_full))
        print("[T491] language: zh=%r/%r en=%r/%r"
              % (chinese.get("title"), chinese.get("state_line"), english.get("title"), english.get("state_line")))

    def test_the_section_is_an_item_the_window_can_reach(self):
        reading = self.reading
        self.assertIn("mmdm_curve_page", reading["roster"], "键控件清单里有页: %r" % reading["roster"])
        self.assertIn("mmdm_curve_plot", reading["roster"], "键控件清单里有图: %r" % reading["roster"])
        self.assertTrue(reading["focus"].get("ok"), "键盘能点到图: %s" % fold(reading["focus"]))
        self.assertEqual((reading["focus"].get("data") or {}).get("focus"), "mmdm_curve_plot",
                         fold(reading["focus"]))
        curve = reading["twice"]["curve"]
        window = reading["window"]
        for name in ("page", "plot", "switch"):
            box = curve.get(name) or {}
            self.assertGreaterEqual(box.get("x", -1), 0, "%s 的左上角在窗口坐标里: %r" % (name, box))
            self.assertLessEqual(box.get("x", 0) + box.get("width", 0), window.get("width", 0),
                                 "%s 落在窗口里: %r" % (name, box))
        for point in ("point1", "point2", "cursor"):
            at = curve.get(point) or {}
            self.assertGreater(at.get("x", -1), 0, "%s 是窗口坐标: %r" % (point, at))
            self.assertLess(at.get("x", 0), window.get("width", 0), "%s 落在窗口里: %r" % (point, at))
        for cell in curve.get("cells") or []:
            self.assertGreater(cell.get("x", -1), 0, "%r 的矩形是窗口坐标" % cell.get("component"))
        print("[T491] items: roster has page and plot, focus=%r window=%rx%r"
              % (reading["focus"].get("data"), window.get("width"), window.get("height")))


def a_panel_box(shot):
    panel = shot.get("panel") or {}
    return (panel.get("x", 0), panel.get("y", 0), panel.get("width", 0), panel.get("height", 0))


def inside(one, panel):
    """Whether a box stands whole inside the panel's own viewport: a press or a wheel aimed at it lands there."""
    if not one:
        return False
    return (one.get("x", -1) >= panel[0] and one.get("y", -1) >= panel[1]
            and one.get("x", 0) + one.get("width", 0) <= panel[0] + panel[2]
            and one.get("y", 0) + one.get("height", 0) <= panel[1] + panel[3])


def overlaps(one, other):
    return (one.get("x", 0) < other.get("x", 0) + other.get("width", 0)
            and other.get("x", 0) < one.get("x", 0) + one.get("width", 0)
            and one.get("y", 0) < other.get("y", 0) + other.get("height", 0)
            and other.get("y", 0) < one.get("y", 0) + one.get("height", 0))


class ThePropertiesPanelScrollsAndLinesUpTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reading = the_reading()

    def test_the_wheel_scrolls_the_whole_panel_and_stops_at_the_two_ends(self):
        reading = self.reading
        shot = reading["layout"]
        panel = shot["panel"]
        self.assertGreater(panel["content_height"], panel["height"],
                           "这次的前提是内容高于视口: %r" % (panel,))
        self.assertIs(shot["bar"]["visible"], True, "内容高于视口时滚动条在: %s" % fold(shot["bar"]))
        top = reading["layout_after_up"]["panel"]
        self.assertEqual(top["content_y"], 0, "已经在顶上，再往上滚不动: %r" % (top,))
        plot = reading["layout_after_plot"]["panel"]
        self.assertGreater(plot["content_y"], 0, "在图上滚一格，整块内容跟着动: %r" % (plot,))
        back = reading["layout_back"]["panel"]
        self.assertEqual(back["content_y"], 0, "往回滚就回到顶上: %r" % (back,))
        cell = reading["layout_after_cell"]["panel"]
        self.assertGreater(cell["content_y"], 0, "数字格上滚一格也一样: %r" % (cell,))
        end = reading["layout_at_end"]["panel"]
        self.assertLessEqual(abs(end["content_y"] - max(0, end["content_height"] - end["height"])), 2,
                             "滚到底就停在那里: %r" % (end,))
        still = reading["layout_still_end"]["panel"]
        self.assertLessEqual(abs(still["content_y"] - end["content_y"]), 2, "到底以后再滚一格也不动: %r" % (still,))
        last = reading["layout_at_end"]["cells"].get("rw")
        self.assertTrue(inside(last, a_panel_box(shot)),
                        "滚到底后最后一个属性格整块在视口里: %r / %r" % (last, panel))
        self.assertEqual(reading["layout_last_focus"], "mmdm_prop_rw",
                         "滚进来的格照常接住键盘: %r" % (reading["layout_last_focus"],))
        camera = reading["layout_camera_end"]
        self.assertTrue(inside(reading["layout_camera_last"], a_panel_box(camera)),
                        "相机页滚到底，最后那个格也整块在视口里: %r / %r"
                        % (reading["layout_camera_last"], camera["panel"]))
        self.assertEqual(reading["layout_camera_fov"], [30.0],
                         "滚进来的格照常收键盘、照常落笔: %r" % (reading["layout_camera_fov"],))
        self.assertIs(reading["layout_fits"]["bar"]["visible"], False,
                      "内容不满一屏时没有滚动条: %s" % fold(reading["layout_fits"]["bar"]))
        floor = reading["layout_floor_at_end"]
        self.assertTrue(inside(floor["cells"].get("rw"), a_panel_box(reading["layout_floor"])),
                        "面板到最窄时同样能滚到最后那个格: %r" % (floor["cells"].get("rw"),))
        print("[T491] scroll: content %r / viewport %r, plot turn %r, cell turn %r, end %r, last cell %r, bar %r/%r"
              % (panel["content_height"], panel["height"], plot["content_y"], cell["content_y"], end["content_y"],
                 last, shot["bar"]["visible"], reading["layout_fits"]["bar"]["visible"]))

    def test_the_four_curve_numbers_fit_three_digits(self):
        reading = self.reading
        for name in ("layout", "layout_floor", "layout_camera"):
            shot = reading[name]
            cells = shot["curve_cells"]
            self.assertEqual([cell.get("component") for cell in cells],
                             ["curve_x1", "curve_y1", "curve_x2", "curve_y2"], fold(cells))
            panel = a_panel_box(shot)
            for cell in cells:
                self.assertIs(cell.get("visible"), True, "%s 的四个格都画着: %s" % (name, fold(cell)))
                self.assertGreaterEqual(cell.get("width", 0), 36,
                                        "%s 的 %r 容得下三位数: %s" % (name, cell.get("component"), fold(cell)))
                self.assertTrue(inside(cell, panel), "%s 的 %r 在面板里: %s" % (name, cell.get("component"),
                                                                              fold(cell)))
                for other in cells:
                    if other is not cell:
                        self.assertFalse(overlaps(cell, other), "%s 的格重叠了: %r / %r"
                                         % (name, cell, other))
            self.assertTrue(all(cell.get("text") is not None for cell in cells), fold(cells))
        print("[T491] cells: %r at 320, %r at the floor"
              % ([cell.get("width") for cell in reading["layout"]["curve_cells"]],
                 [cell.get("width") for cell in reading["layout_floor"]["curve_cells"]]))

    def test_the_channel_row_keeps_the_plots_two_edges(self):
        reading = self.reading
        for name in ("layout", "layout_camera", "layout_floor"):
            shot = reading[name]
            plot = shot["plot"]
            channels = shot["channels"]
            switch = shot["switch"]
            self.assertGreaterEqual(len(channels), 2, "%s 有通道: %s" % (name, fold(channels)))
            left = plot.get("x", 0)
            right = plot.get("x", 0) + plot.get("width", 0)
            self.assertLessEqual(abs(channels[0].get("x", 0) - left), 2,
                                 "%s 的第一个通道站在图的左边界: %r / %r" % (name, channels[0], plot))
            self.assertLessEqual(abs(switch.get("x", 0) + switch.get("width", 0) - right), 2,
                                 "%s 的“全部”站在图的右边界: %r / %r" % (name, switch, plot))
            panel = a_panel_box(shot)
            for one in channels + [switch]:
                self.assertTrue(inside(one, panel), "%s 的通道行没有越出面板: %r / %r" % (name, one, panel))
            for index, one in enumerate(channels):
                for other in channels[index + 1:]:
                    self.assertFalse(overlaps(one, other), "%s 的两个通道按钮叠在一起: %r / %r"
                                     % (name, one, other))
        camera = reading["layout_camera"]
        self.assertEqual(len(camera["channels"]), 6, "相机键有六条通道: %s" % fold(camera["channels"]))
        print("[T491] channels: bone %r/%r, camera %r/%r, plot edges %r..%r"
              % (reading["layout"]["channels"][0]["x"], reading["layout"]["switch"],
                 camera["channels"][0]["x"], camera["switch"]["x"] + camera["switch"]["width"],
                 camera["plot"]["x"], camera["plot"]["x"] + camera["plot"]["width"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
