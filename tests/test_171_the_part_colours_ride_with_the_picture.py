#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 画面那一臂要一扇窗口（离屏平台）：部位着色只有 gpu 渲染器画得出来。
"""部位着色：一张按材质段染色的渲染帧，颜色与答案里那张对照表逐像素同源。

两个材质各管一条 quad，两条的 normal 与 winding 相同（两块面的色差只可能来自别处），腿面整个落在裙面里、在朝向
这台相机的那一侧挡在裙面前面。判的是三件事：同一帧渲两次逐字节相同；图上出现的每一种颜色都是答案里的一行、
每一行都在图上；把对照表里一行改错，同一个读法必须点名那一行。另外两件：关着的时候答案里没有那一栏；cpu 上带它
是一次具名拒绝，而不带它时 cpu 照旧出图。
"""
import json
import os
import struct
import sys
import unittest
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import tmp_root                                             # noqa: E402
from control_port_support import Port, run_code             # noqa: E402
from gui_shell_support import DISPLAY_PLATFORM             # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402

TMP = tmp_root.tmp_dir("t171-the-part-colours-ride-with-the-picture")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "leg-through-skirt.pmx")
MOTION = os.path.join(FIXTURES, "leg-through-skirt.vmd")
MARK = "[T171] "
FRAME = 0
CANVAS = (320, 240)
#: 两张图各自的背景色（cpu_render::kBackground*）：判"画上的颜色"时它不算一块面。
BACKGROUND = (63, 63, 63)
#: 相机站在法线的另一侧：腿面在裙面之前，两块面因此同时在画上。
LOOK_AT = (0.0, 8.0, 0.0)
ROTATION = (0.0, 1.0, 0.0, 0.0)
DISTANCE = -6.0

SCRIPT = """
import json
import os

import mmdm

MODEL, MOTION, WORK, MARK, FRAME, WIDTH, HEIGHT = __MODEL__, __MOTION__, __WORK__, __MARK__, __FRAME__, __WIDTH__, __HEIGHT__
LOOK_AT, ROTATION, DISTANCE = __LOOK_AT__, __ROTATION__, __DISTANCE__


def call(_operator, **params):
    try:
        answer = mmdm.invoke_operator(_operator, **params)
        return {"ok": True, "data": answer.get("data"), "error": ""}
    except BaseException as exc:
        return {"ok": False, "data": None, "error": str(exc)[:600]}


def shot(tag, **params):
    path = os.path.join(WORK, tag + ".png")
    answer = call("render_frame", output=path, width=WIDTH, height=HEIGHT, **params)
    if not answer["ok"]:
        return {"ok": False, "error": answer["error"]}
    return {"ok": True, "error": "", "path": path, "renderer": answer["data"]["renderer"],
            "data": answer["data"]}


out = {}
call("new_project")
call("switch_physics", on=False)
call("add_model", path=MODEL)
call("select_row", row="model:0")
call("open_motion", path=MOTION)
call("set_frame", frame=FRAME)
call("render_display", grid=False, axes=False, overlay=False, gizmo=False)
call("camera_set_key", frame=0, look_at=list(LOOK_AT), rotation=list(ROTATION), distance=DISTANCE, fov=30.0)
out["first"] = shot("coloured-first", device="gpu", part_colours=True)
out["second"] = shot("coloured-second", device="gpu", part_colours=True)
out["off"] = shot("plain", device="gpu")
out["cpu_coloured"] = call("render_frame", output=os.path.join(WORK, "never-cpu.png"), width=WIDTH,
                           height=HEIGHT, device="cpu", part_colours=True)
out["cpu_plain"] = shot("cpu-plain", device="cpu")
out["gpu_named"] = shot("named-gpu", device="gpu", part_colours=True)
print(MARK + json.dumps(out, ensure_ascii=False, sort_keys=True))
"""

WINDOWLESS_SCRIPT = """
import json
import os

import mmdm

MODEL, MOTION, WORK, MARK, WIDTH, HEIGHT = __MODEL__, __MOTION__, __WORK__, __MARK__, __WIDTH__, __HEIGHT__


def call(_operator, **params):
    try:
        answer = mmdm.invoke_operator(_operator, **params)
        return {"ok": True, "data": answer.get("data"), "error": ""}
    except BaseException as exc:
        return {"ok": False, "data": None, "error": str(exc)[:600]}


out = {}
call("new_project")
call("add_model", path=MODEL)
call("open_motion", path=MOTION)
out["gpu_named"] = call("render_frame", output=os.path.join(WORK, "never-gpu.png"), width=WIDTH, height=HEIGHT,
                        device="gpu", part_colours=True)
out["gpu_plain"] = call("render_frame", output=os.path.join(WORK, "never-gpu-plain.png"), width=WIDTH,
                        height=HEIGHT, device="gpu")
out["cpu_coloured"] = call("render_frame", output=os.path.join(WORK, "never-cpu.png"), width=WIDTH, height=HEIGHT,
                           device="cpu", part_colours=True)
out["cpu_plain"] = call("render_frame", output=os.path.join(WORK, "cpu-plain.png"), width=WIDTH, height=HEIGHT,
                        device="cpu")
print(MARK + json.dumps(out, ensure_ascii=False, sort_keys=True))
"""

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def filled(text):
    for key, value in (("__MODEL__", repr(MODEL)), ("__MOTION__", repr(MOTION)), ("__WORK__", repr(TMP)),
                       ("__MARK__", repr(MARK)), ("__FRAME__", repr(FRAME)), ("__WIDTH__", repr(CANVAS[0])),
                       ("__HEIGHT__", repr(CANVAS[1])), ("__LOOK_AT__", repr(list(LOOK_AT))),
                       ("__ROTATION__", repr(list(ROTATION))), ("__DISTANCE__", repr(DISTANCE))):
        text = text.replace(key, value)
    return text


def read_png(path):
    """那张 PNG 的像素，本文件自己解（IDAT 解压之后逐行去滤波），不 import 产品的任何东西。"""
    with open(path, "rb") as handle:
        data = handle.read()
    if data[:8] != PNG_MAGIC:
        raise AssertionError("this is not a PNG: %s" % path)
    at = 8
    width = height = depth = colour = None
    payload = b""
    while at + 8 <= len(data):
        length = int.from_bytes(data[at:at + 4], "big")
        kind = data[at + 4:at + 8]
        body = data[at + 8:at + 8 + length]
        at += 12 + length
        if kind == b"IHDR":
            width = int.from_bytes(body[0:4], "big")
            height = int.from_bytes(body[4:8], "big")
            depth = body[8]
            colour = body[9]
        elif kind == b"IDAT":
            payload += body
        elif kind == b"IEND":
            break
    if depth != 8 or colour != 2:
        raise AssertionError("this arm reads an 8-bit RGB PNG and this one is depth=%r colour=%r" % (depth, colour))
    raw = zlib.decompress(payload)
    stride = width * 3
    rows = []
    previous = bytearray(stride)
    at = 0
    for _row in range(height):
        kind = raw[at]
        at += 1
        line = bytearray(raw[at:at + stride])
        at += stride
        for index in range(stride):
            left = line[index - 3] if index >= 3 else 0
            above = previous[index]
            corner = previous[index - 3] if index >= 3 else 0
            if kind == 1:
                line[index] = (line[index] + left) & 0xFF
            elif kind == 2:
                line[index] = (line[index] + above) & 0xFF
            elif kind == 3:
                line[index] = (line[index] + ((left + above) >> 1)) & 0xFF
            elif kind == 4:
                estimate = left + above - corner
                best = min((abs(estimate - left), left), (abs(estimate - above), above),
                           (abs(estimate - corner), corner))[1]
                line[index] = (line[index] + best) & 0xFF
            elif kind != 0:
                raise AssertionError("this filter kind is not one a PNG has: %r" % (kind,))
        rows.append([tuple(line[x:x + 3]) for x in range(0, stride, 3)])
        previous = line
    return width, height, rows


def pixels_of(path):
    width, height, rows = read_png(path)
    return [pixel for row in rows for pixel in row]


def colour_of(row):
    return (row["colour"]["red"], row["colour"]["green"], row["colour"]["blue"])


def problems_of(rows, width, height, pixels):
    """图与表互相点名的每一处不对：图上画着的颜色必须在表里，表里每一行都必须在图上，两行不许是同一个颜色，
    而且居中的那一块与周围的不是同一个组。"""
    problems = []
    named = {colour_of(row): row for row in rows}
    painted = {}
    for pixel in pixels:
        if pixel == BACKGROUND:
            continue
        painted[pixel] = painted.get(pixel, 0) + 1
    if not painted:
        problems.append("the picture carries no painted pixel at all")
    for colour, count in sorted(painted.items()):
        if colour not in named:
            problems.append("a painted colour %s (%d px) names no row of the table" % (colour, count))
    for colour, row in sorted(named.items()):
        if colour not in painted:
            problems.append("row group %s (%s) is not in the picture at all"
                            % (row.get("group"), row.get("material")))
    for at, row in enumerate(rows):
        for other in rows[at + 1:]:
            if colour_of(row) == colour_of(other):
                problems.append("row group %s (%s) and row group %s (%s) carry one colour %s"
                                % (row.get("group"), row.get("material"), other.get("group"),
                                   other.get("material"), colour_of(row)))
    centre = pixels[(height // 2) * width + width // 2]
    if centre == BACKGROUND:
        problems.append("the centre pixel is background: the two patches are not where this arm stands them")
    elif centre in named and len(named) > 1:
        inner = painted.get(centre, 0)
        outer = sum(count for colour, count in painted.items() if colour != centre)
        if not inner < outer:
            problems.append("the patch the centre pixel holds is not the smaller one (%d px against %d px)"
                            % (inner, outer))
    return problems


def the_row(rows, group):
    for row in rows or []:
        if row.get("group") == group:
            return row
    raise AssertionError("the table carries no row for group %r: %r" % (group, rows))


_ARM = {}


def the_gpu_drew_now(arm):
    """这一跑画得出 gpu 吗：产品自己那一句说了算（没有绘制设备、或只有软件光栅器时它就拒绝）。"""
    if not arm["first"]["ok"]:
        raise unittest.SkipTest("this run cannot draw with the gpu renderer right now, said by the product itself: %s"
                                % arm["first"]["error"])


def the_mark(answer, what):
    if answer.get("status") != "ok":
        raise AssertionError("%s did not run: %s" % (what, json.dumps(answer)[-1500:]))
    for line in (answer.get("stdout") or "").splitlines():
        if line.startswith(MARK):
            return json.loads(line[len(MARK):])
    raise AssertionError("%s printed no reading line: %s" % (what, json.dumps(answer)[-1500:]))


def the_window_arm():
    """真窗口：gpu 那一格要有绘制设备可问，离屏平台交不出 VkInstance（产品自己会这么说）。"""
    if "window" in _ARM:
        return _ARM["window"]
    if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        raise unittest.SkipTest("this machine names no display (neither $DISPLAY nor $WAYLAND_DISPLAY), and these"
                                " pictures are a real window's: offscreen hands out no VkInstance, so nothing here can"
                                " be drawn")
    os.makedirs(TMP, exist_ok=True)
    window = Port(label="t171-the-part-colours-ride-with-the-picture",
                  env={"QT_QPA_PLATFORM": DISPLAY_PLATFORM})
    if window.port is None:
        raise AssertionError("the window opened no control port at all: %s" % " / ".join(window.lines[-20:]))
    try:
        answer = run_code(window.port, filled(SCRIPT))
    finally:
        window.close()
    _ARM["window"] = the_mark(answer, "the window script")
    return _ARM["window"]


def the_windowless_arm():
    if "host" in _ARM:
        return _ARM["host"]
    os.makedirs(TMP, exist_ok=True)
    with PortOnAHostWithNoWindow(label="t171-a-host-with-no-window") as host:
        answer = run_code(host.port, filled(WINDOWLESS_SCRIPT))
    _ARM["host"] = the_mark(answer, "the windowless script")
    return _ARM["host"]


class ThePartColoursRideWithThePicture(unittest.TestCase):

    def test_the_same_frame_twice_is_the_same_bytes(self):
        arm = the_window_arm()
        the_gpu_drew_now(arm)
        self.assertTrue(arm["first"]["ok"], arm["first"]["error"])
        self.assertTrue(arm["second"]["ok"], arm["second"]["error"])
        with open(arm["first"]["path"], "rb") as handle:
            first = handle.read()
        with open(arm["second"]["path"], "rb") as handle:
            second = handle.read()
        self.assertEqual(first, second, "the same call twice drew two different pictures")

    def test_the_table_and_the_pixels_name_one_another(self):
        arm = the_window_arm()
        the_gpu_drew_now(arm)
        self.assertTrue(arm["first"]["ok"], arm["first"]["error"])
        data = arm["first"]["data"]
        rows = data.get("part_colours")
        self.assertIsInstance(rows, list, "a part-coloured answer carries the table: %r" % (data,))
        self.assertEqual([row["group"] for row in rows], sorted(row["group"] for row in rows),
                         "one row per material segment, in the order the renderer draws them: %r" % (rows,))
        self.assertEqual(len(rows), 2, "this fixture carries two materials: %r" % (rows,))
        with open(MODEL, "rb") as handle:
            asset = handle.read()
        codec = "utf-16-le" if asset[9] == 0 else "utf-8"
        for row in rows:
            self.assertTrue(row["material"], "a row names the material the asset carries: %r" % (row,))
            self.assertIn(row["material"].encode(codec), asset,
                          "the material a row names is the asset's own: %r" % (row,))
        width, height, rows_of_pixels = read_png(arm["first"]["path"])
        self.assertEqual((width, height), CANVAS, "the picture is drawn at the size the call names")
        problems = problems_of(rows, width, height, [pixel for row in rows_of_pixels for pixel in row])
        self.assertEqual(problems, [], "the picture and the table disagree: %s" % (problems,))

    def test_a_wrong_row_is_named(self):
        arm = the_window_arm()
        the_gpu_drew_now(arm)
        rows = json.loads(json.dumps(arm["first"]["data"]["part_colours"]))
        width, height, rows_of_pixels = read_png(arm["first"]["path"])
        pixels = [pixel for row in rows_of_pixels for pixel in row]
        self.assertEqual(problems_of(rows, width, height, pixels), [])
        broken = rows[1]
        broken["colour"] = dict(rows[0]["colour"])
        problems = problems_of(rows, width, height, pixels)
        self.assertEqual(len(problems) > 0, True, "a table with one row made wrong passed the same reading")
        named = [line for line in problems if str(broken["group"]) in line and str(broken["material"]) in line]
        self.assertTrue(named, "the reading named no row: %s" % (problems,))

    def test_off_carries_no_table_and_paints_no_group(self):
        arm = the_window_arm()
        the_gpu_drew_now(arm)
        self.assertTrue(arm["off"]["ok"], arm["off"]["error"])
        self.assertNotIn("part_colours", arm["off"]["data"],
                         "a picture drawn without the parameter carries no table: %r" % (arm["off"]["data"],))
        with open(arm["off"]["path"], "rb") as handle:
            plain = handle.read()
        with open(arm["first"]["path"], "rb") as handle:
            coloured = handle.read()
        self.assertNotEqual(plain, coloured, "the parameter did not change the picture at all")

    def test_the_cpu_raster_refuses_a_cell_it_cannot_read(self):
        arm = the_window_arm()
        refused = arm["cpu_coloured"]
        self.assertFalse(refused["ok"], "the cpu raster drew a part-coloured picture: %r" % (refused,))
        self.assertIn("part_colours", refused["error"], "the refusal names the cell: %r" % (refused["error"],))
        self.assertIn("'cpu'", refused["error"], "the refusal names the renderer: %r" % (refused["error"],))
        self.assertTrue(arm["cpu_plain"]["ok"], arm["cpu_plain"]["error"])
        self.assertNotIn("part_colours", arm["cpu_plain"]["data"], "%r" % (arm["cpu_plain"]["data"],))
        self.assertTrue(os.path.isfile(arm["cpu_plain"]["path"]), "the cpu raster drew no picture at all")

    def test_a_named_gpu_still_answers_the_gpu_it_draws_with(self):
        arm = the_window_arm()
        the_gpu_drew_now(arm)
        self.assertTrue(arm["gpu_named"]["ok"], arm["gpu_named"]["error"])
        self.assertEqual(arm["gpu_named"]["data"].get("renderer"), "gpu",
                         "an explicit device=gpu draws with the gpu renderer: %r" % (arm["gpu_named"],))

    def test_a_build_with_no_gpu_refuses_the_name_before_the_cell(self):
        arm = the_windowless_arm()
        for key, also in (("gpu_named", True), ("gpu_plain", False)):
            held = arm[key]
            self.assertFalse(held["ok"], "%s drew a picture on a build with no gpu renderer: %r" % (key, held))
            self.assertIn("'gpu'", held["error"], "the refusal names the renderer: %r" % (held["error"],))
            self.assertNotIn("part_colours", held["error"],
                             "the device is answered before the cell: %r" % (held["error"],))
        refused = arm["cpu_coloured"]
        self.assertFalse(refused["ok"], "%r" % (refused,))
        self.assertIn("part_colours", refused["error"], "the refusal names the cell: %r" % (refused["error"],))
        self.assertTrue(arm["cpu_plain"]["ok"], arm["cpu_plain"]["error"])
        self.assertNotIn("part_colours", arm["cpu_plain"]["data"], "%r" % (arm["cpu_plain"]["data"],))


if __name__ == "__main__":
    unittest.main()
